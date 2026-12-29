"""The damage the members take from creatures, each key beside the log its route was read from, split into factors that multiply up to it:
the seconds the creature is alive, its hits (or swings) a second alive, the share of them that lands and the size of one that lands. Beside
them the size of a hit before armor and every reduction, and the creature an ability comes from on each side.

Damage is before absorbs and after armor and every other reduction (a log's amount + overkill + absorbed + blocked, ours `original`), so what
a shield or Stagger takes counts alike on both sides; Stagger's own ticks have no creature as their source and are no part of it. A creature is
alive in its spans of `places.Side`. A difference in damage is shared among the factors by their logarithms: the shares add up to it exactly.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import math
from collections import Counter, defaultdict
from pathlib import Path

import castclock
import frames
import phases
import polars as pl
import timeline
from frames import seconds, zero
from polars import col, lit, when

arc, places = phases.arc, phases.places
MC = None
FACTORS = ("alive", "hits", "lands", "size")
WHO = ("tank", "others")
SWING = 0
LANDS_WCL = (1, 2, 3, 4, 5, 6)      # hit, critical, absorbed, blocked, critically blocked, glancing
OUTCOMES = ("hit", "dodge", "parry", "miss")
BRAWLER = 195630                    # Elusive Brawler
BANDS = ((0, 0, "0"), (1, 2, "1-2"), (3, 5, "3-5"), (6, 10, "6-10"), (11, math.inf, "11 and more"))
SOURCE_SHARE = 0.1                  # a creature with this share of an ability's hits on one side and none on the other makes a difference
BEHIND_S = 1.0                      # a log's creature and tank are placed by samples at most this far from the swing
UNIT = 1e6
STACKS = ("applybuff", "removebuff", "applybuffstack", "removebuffstack")
HITS = dict(t=pl.Float64, member=pl.Int64, unit=pl.String, name=pl.String, spell=pl.Int64, how=pl.String, size=pl.Int64, behind=pl.Boolean, whole=pl.Float64, entry=pl.Int64)
STACKED = dict(t=pl.Float64, n=pl.Int64)
LOOSE = dict(t=pl.Float64, size=pl.Int64)
ROW = ["n", "i", "place"]     # a pair of a key and its log, the side of it (0 the log, 1 the key), a place


# ---------------------------------------------------------------- pure counting

def worth(a, b):
    """The difference in damage from side a to side b, by factor. Each side is (seconds alive, hits, hits that land, damage). Without damage on
    a side the first factor that is missing there has all of it."""
    factors = [(s, n / s if s else 0, l / n if n else 0, d / l if l else 0) for s, n, l, d, *_ in (a, b)]
    out = [0.0] * len(FACTORS)
    if a[3] and b[3]:
        mean = a[3] if a[3] == b[3] else (b[3] - a[3]) / math.log(b[3] / a[3])
        return [mean * math.log(y / x) for x, y in zip(*factors)]
    if a[3] or b[3]:
        out[next(i for i, v in enumerate(factors[bool(a[3])]) if not v)] = b[3] - a[3]
    return out


def unreduced(original, clean, versatility, auras):
    """A swing's damage before armor and every reduction, from our row: `original` is after both, `clean` what armor (and a block) took,
    `versatility` and `auras` ("spell:percent,...") the factors ahead of armor. Null without a factor to undo by."""
    def percent(x):     # divided as Python divides: by a column, never by a constant
        return 1 + x / (x * 0 + 100)
    each = pl.element()
    factors = auras.str.split(",").list.eval(when(each != "").then(percent(each.str.split(":").list.get(1, null_on_oob=True).cast(pl.Int64))).otherwise(1.0))
    factor = pl.concat_list(1 - versatility / (versatility * 0 + 100), factors).list.eval(each.cum_prod().last()).list.first()
    return when(factor > 0).then((original + clean) / factor)


def whose(a, b):
    """How the creatures {(name, entry): hits} an ability comes from differ between the two sides: "differs" (none in common), "in part" (one with
    SOURCE_SHARE of a side's hits has none on the other), "" (not at all, or it hits on one side only)."""
    if not a or not b:
        return ""
    if not set(a) & set(b):
        return "differs"
    alone = [n / sum(x.values()) for x, y in ((a, b), (b, a)) for k, n in x.items() if k not in y]
    return "in part" if max(alone, default=0) >= SOURCE_SHARE else ""


def near(samples, rows, key, tol):
    """`rows` (with `t`) with the x, y, facing of the sample of the actor named by the column `key` nearest to it, the earlier one of two as near;
    nulls when none is within `tol` s."""
    out = rows.with_row_index("_row").sort("t")
    for side, strategy, exact in (("_a", "backward", False), ("_b", "forward", True)):
        got = samples.rename({c: c + side for c in ("at", "x", "y", "facing")}).rename({"actor": key}).sort("at" + side)
        out = out.join_asof(got, left_on="t", right_on="at" + side, by=key, strategy=strategy, allow_exact_matches=exact, check_sortedness=False)
    a, b = (col("at_a") - col("t")).abs(), (col("at_b") - col("t")).abs()
    later = (b <= tol) & ((a > tol).fill_null(True) | (b < a).fill_null(True))
    earlier = (a <= tol).fill_null(False) & ~later.fill_null(False)
    return (out.with_columns(**{c: when(later).then(c + "_b").when(earlier).then(c + "_a") for c in ("x", "y", "facing")}).sort("_row")
            .drop("_row", *(c + side for c in ("at", "x", "y", "facing") for side in ("_a", "_b"))))


# ---------------------------------------------------------------- reading

def finished(read):
    """{place: (from, to)} of the phases a side is done with: another follows, or its creatures are dead."""
    ended = {x["name"]: x["end"] for x in read if x["died"]}
    return {name: (a, ended[name] if b is None else b) for name, a, b in phases.bounds(read) if b is not None or name in ended}


def a_side(label, log, tank, members, read, fight, hits, creature, stacks, loose, names, clock=None, casts=(), direct=(), wipes=()):
    """`hits`: a frame of HITS (`behind` whether the creature is behind the tank, `whole` the damage before every reduction, null where unknown);
    `stacks` of STACKED, `loose` of LOOSE (damage that names no creature); `casts`: [(s, creature, spell, whether it begins)]; `direct`: [(s,
    creature, spell)] of the hits that are no ticks."""
    return dict(label=label, log=log, tank=tank, members=members, places=finished(read), order=[x["name"] for x in read], hits=hits.sort("t", maintain_order=True),
                lives=[(creature[g], v) for g, v in fight.life.items() if creature.get(g)], stacks=stacks, loose=loose, names=names, clock=clock,
                casts=casts, direct=direct, wipes=wipes, fights={g: (creature[g], v) for g, v in fight.life.items() if creature.get(g) and v})


def read_log(selector, layout_path, cache_dir):
    layout, r = places.Layout(Path(layout_path)), MC.resolve_ref(selector, MC.WclCache(cache_dir))
    players, owner, (actors, abilities) = r.players(), r.owner(), r.master()
    try:
        damage, _, fight = places.log_side(MC, layout, r)
    except places.Fail as e:
        raise MC.Fail(str(e))
    read, _, why = phases.of_log(layout, r, fight)
    if why:
        raise MC.Fail(f"log {selector} has no phases: {why}")
    tank = next(iter(r.by_role("tank")), None)
    for kind in (("DamageTaken", "Friendlies"), ("Casts", "Enemies")):
        r.events(*kind)      # raises where no page covers the fight
    r.events("Buffs", "Friendlies", check=False)
    of_fight = lambda *kind: frames.log_events(r, *kind).filter(col("ts").is_between(r.start_ms, r.end_ms or 10 ** 15))  # noqa: E731
    s, instance = seconds(col("ts") - r.zero_ms), zero("source_instance")
    creature_key = pl.format("{}.{}", col("source").cast(pl.String).fill_null("None"), instance)
    spell = zero("ability")
    avoided = col("hit_type").replace_strict(list(MC.AVOID_WCL), list(MC.AVOID_WCL.values()), default="other", return_dtype=pl.String)
    taken = (of_fight("DamageTaken", "Friendlies")
             .filter(col("type") == "damage", col("target").is_in(list(players)), ~col("source").is_in([*players, *owner]).fill_null(False),
                     ~spell.is_in(list(MC.REDIRECTS)))
             .join(frames.log_actors(r).select(source="actor", entry="entry", name="name"), on="source", how="left")
             .with_columns(t=s, size=zero("amount") + zero("overkill") + zero("absorbed") + zero("blocked"), entry=zero("entry")))
    hits = taken.filter(col("entry") != 0).select(
        "id", "t", member="target", unit=creature_key, name=col("name").fill_null(""), spell=when(spell.is_in(list(timeline.MELEE))).then(SWING).otherwise(spell),
        how=when(col("hit_type").is_in(list(LANDS_WCL))).then(lit("hit")).otherwise(avoided), size="size",
        whole=when(zero("unmitigated") != 0).then("unmitigated").cast(pl.Float64), entry="entry", tick=zero("tick") != 0)
    kind = col("type")
    stacks = (of_fight("Buffs", "Friendlies").filter(col("ability") == BRAWLER, col("target").eq_missing(tank), kind.is_in(STACKS))
              .select("id", t=s, n=when(kind.str.ends_with("stack")).then("stack").otherwise((kind == "applybuff").cast(pl.Int64))))
    casts = (of_fight("Casts", "Enemies").filter(kind.is_in(["begincast", "cast"]), ~col("ability").is_in(list(timeline.MELEE)).fill_null(False))
             .select("id", s, creature_key, "ability", kind == "begincast"))
    direct = hits.filter(col("spell") != SWING, ~col("tick")).select("id", "t", "unit", "spell").sort("id").drop("id")
    got = frames.results(dict(hits=hits.sort("id").drop("id"), loose=taken.filter(col("entry") == 0).select("t", "size"), stacks=stacks.sort("id").drop("id"),
                              casts=casts.sort("id").drop("id"), direct=direct))
    hits, loose, stacks, casts, direct = got.values()
    swung = (col("member") == tank) & (col("spell") == SWING) if tank is not None else lit(False)
    behind = hits.with_row_index("row").filter(swung).select("row", "t", "unit").with_columns(tank=lit(f"{tank}.0"))
    keys = {f"{tank}.0", *behind.get_column("unit").unique().to_list()} if behind.height else ()
    positions = r.positions() if behind.height else {}
    samples = pl.DataFrame([(key, p[0], p[1], p[2], p[3]) for key in keys for p in positions.get(key, ())],
                           schema=dict(actor=pl.String, at=pl.Float64, x=pl.Float64, y=pl.Float64, facing=pl.Float64), orient="row").lazy()
    found = near(samples, near(samples, behind.lazy(), "tank", BEHIND_S).rename({"x": "tank_x", "y": "tank_y", "facing": "heading"}), "unit", BEHIND_S)
    angle = pl.arctan2(col("y") - col("tank_y"), col("x") - col("tank_x"))
    found = found.select("row", behind=when(col("tank_x").is_not_null() & col("x").is_not_null()).then((angle - col("heading")).cos() < 0))
    placed = hits.lazy().with_row_index("row").join(found, on="row", how="left").sort("row").select(list(HITS))
    hits = frames.results(dict(hits=placed))["hits"]
    actor = lambda g: actors.get(int(g.split(".")[0])) or {}  # noqa: E731
    creature = {g: actor(g).get("name") for g in fight.life}
    return a_side(str(selector), True, tank, {g: dict(spec=p["spec"], role=p["role"]) for g, p in players.items()}, read, fight, hits, creature, stacks, loose,
                  {i: n for i, n in abilities.items() if n}, r.clock(), casts.rows(), direct.rows())


def read_key(path, run, instance, layout_path, label):
    layout, db = places.Layout(Path(layout_path)), arc.Archive(f"{path}:{run}")
    key = next(k for k in db.keys(MC.SPEC_NAMES, layout.mode) if k.instance == instance)
    rows, ours = db.read(key, layout=layout), MC.Ours(str(path))
    fight = rows.side
    read, _, why = phases.of_key(layout, path, key, rows, fight)
    if why:
        raise MC.Fail(f"key {label} has no phases: {why}")
    lo, hi, tank = key.start_ms, key.start_ms + int(rows.end * 1000), key.role("tank")
    if not ours.typed:
        ours.q("select 1 from damage_taken limit 1")     # an archive without the table says so
    held = f"guid in ({', '.join(str(int(g)) for g in key.members)}) and d.run_id = {int(run)} and d.t between {int(lo)} and {int(hi)}"
    got = frames.query(ours.path, "select d.t as t, d.guid as member, coalesce(u.guid, '') as unit, coalesce(u.entry, 0) as entry, coalesce(u.name, '') as name, "
                       "coalesce(d.spell, 0) as spell, coalesce(d.outcome, '') as outcome, coalesce(d.original, 0) as original, coalesce(d.front, -1) as front, "
                       "coalesce(d.kind, '') as kind, coalesce(d.clean, -1) as clean, coalesce(d.vers_dr, 0) / 1000.0 as versatility, "
                       "coalesce(d.taken_auras, '') as auras from damage_taken d left join unit u on u.id=d.source "
                       f"where d.{held} order by d.t")
    s = seconds(col("t") - lo)
    got = got.with_row_index("row").lazy().filter(~col("spell").is_in(list(MC.REDIRECTS))).with_columns(t=s).pipe(frames.shared)
    landed = ~col("outcome").is_in(list(MC.NO_HIT_OURS))
    hits = got.filter(col("unit") != "", col("entry") != 0).with_columns(how=when(landed).then(lit("hit")).otherwise("outcome"))
    # a critical swing is left out: `clean` is what armor took ahead of its doubling
    swing = (col("how") == "hit") & (col("outcome") != "crit") & (col("clean") != -1)
    behind = when((col("front").cast(pl.Int64) != -1) & (col("member").eq_missing(tank)) & (col("spell") == SWING)).then(col("front").cast(pl.Int64) == 0)
    direct = hits.filter(col("spell") != SWING, col("kind") == "spell").sort("row").select("t", "unit", "spell")
    hits = hits.sort("row").select("t", "member", "unit", "name", "spell", "how", size=when(col("how") == "hit").then("original").otherwise(0), behind=behind,
                       whole=when(swing).then(unreduced(col("original"), col("clean"), col("versatility").cast(pl.Float64), col("auras"))), entry="entry")
    hits, loose, direct = frames.results(dict(hits=hits, loose=got.filter(col("unit") == "").select("t", size="original"), direct=direct)).values()
    stacks = [((t - lo) / 1000, 0 if what == 2 else n or 1) for t, what, n in ours.q(
        "select t, what, stacks from member_aura where guid=? and run_id=? and spell=? and t between ? and ? order by id", tank, run, BRAWLER, lo, hi)] \
        if ours.q("select 1 from sqlite_master where name='member_aura'") else []
    creature, low = {}, []
    for unit, name, entry, counter in ours.q("select guid, name, entry, low from unit where entry"):
        creature[unit] = name
        if unit in fight.life:
            low.append((entry, counter, unit))
    fields = pl.Struct(dict(instance_id=pl.Int64, caster_entry=pl.Int64, caster_guid=pl.Int64, spell=pl.Int64))
    types = ("enemy_cast_begin", "enemy_cast")
    casts = frames.query(ours.path, f"select t, type, payload from {ours.events_of('timeline', types)} where subsystem='Combat' and feature='timeline' "
                         f"and type in ({', '.join(map(repr, types))}) and run_id = {int(run)} and t between {int(lo)} and {int(hi)} order by t")
    if casts.height:
        units = pl.LazyFrame(low, schema=dict(caster_entry=pl.Int64, caster_guid=pl.Int64, unit=pl.String), orient="row").unique(["caster_entry", "caster_guid"], keep="last", maintain_order=True)
        casts = (casts.with_row_index("row").lazy().with_columns(payload=col("payload").str.json_decode(fields)).unnest("payload").filter(col("instance_id") == instance)
                 .join(units, on=["caster_entry", "caster_guid"], how="left").sort("row").select(s, "unit", "spell", col("type") == "enemy_cast_begin"))
        casts = frames.results(dict(casts=casts))["casts"]
    return a_side(label, False, tank, {g: dict(spec=m["spec"], role=m["role"]) for g, m in key.members.items()}, read, fight, hits, creature,
                  pl.DataFrame(stacks, schema=STACKED, orient="row"), loose, {}, None, casts.rows(), direct.rows(), rows.wipes)


# ---------------------------------------------------------------- counting

def pooled(pairs):
    """([(pair, side, its dict, the places both sides finished)] with side 0 the log and 1 the key)."""
    out = []
    for n, (key, log) in enumerate(pairs):
        common = set(key["places"]) & set(log["places"])
        out += [(n, i, side, common) for i, side in enumerate((log, key))]
    return out


def plan(pairs, call):
    """The frames of the sums of the pairs of one log: a row a pair and side (0 the log, 1 the key) of each. `call`: a spell's name."""
    hits, lives, loose = [], [], []
    spells = pl.concat([s["hits"].get_column("spell") for pair in pairs for s in pair]).unique().to_list()
    named = {spell: call(spell) for spell in spells}
    for n, i, side, common in pooled(pairs):
        tags = dict(n=lit(n, pl.Int64), i=lit(i, pl.Int64))
        at = sorted((side["places"][p], p) for p in common)
        places = pl.LazyFrame([(a, b, p) for (a, b), p in at], schema=dict(a=pl.Float64, b=pl.Float64, place=pl.String), orient="row").sort("a", "b", "place")
        met = side["stacks"].lazy().rename({"t": "since", "n": "stack"}).with_row_index("row").sort("since", "row").drop("row")
        stacked = when(lit(bool(side["stacks"].height))).then(col("stack").fill_null(0))
        placed = (side["hits"].lazy().with_row_index("order").sort("t", "order").join_asof(places, left_on="t", right_on="a", strategy="backward", check_sortedness=False)
                  .sort("t", "order").join_asof(met, left_on="t", right_on="since", strategy="backward", allow_exact_matches=False, check_sortedness=False)
                  .with_columns(**tags, who=when(col("member").eq_missing(side["tank"])).then(lit("tank")).otherwise(lit("others")),
                                tanked=col("member").eq_missing(side["tank"]), inside=(col("t") < col("b")).fill_null(False), stack=stacked,
                                ability=col("spell").replace_strict(named, default=None, return_dtype=pl.String)))
        hits.append(placed.select("n", "i", "order", "t", "place", "who", "tanked", "inside", "name", "ability", "spell", "how", "size", "behind", "whole", "entry", "stack"))
        spans = [(spawn, name, float(x), float(y)) for spawn, (name, v) in enumerate(side["lives"]) for x, y in v]
        lives.append(places.join(pl.LazyFrame(spans, schema=dict(spawn=pl.Int64, name=pl.String, x=pl.Float64, y=pl.Float64), orient="row"), how="cross")
                     .with_columns(**tags))
        outside = pl.any_horizontal(lit(False), *((col("t") >= a) & (col("t") < b) for (a, b), _ in at))
        loose.append(side["loose"].lazy().filter(outside).select(**tags, size="size"))
    hits, loose = pl.concat(hits).sort("n", "i", "order").with_row_index("seq").pipe(frames.shared), pl.concat(loose)
    there = hits.filter("inside")
    whole = col("whole").filter(col("whole").fill_null(0) != 0)
    landed = col("how") == "hit"
    out = dict(dealt=there.group_by(*ROW, "who", "name", "ability")
               .agg(first=col("seq").min(), hits=pl.len(), lands=landed.sum(), damage=col("size").sum(), whole=whole.sort_by(col("seq").filter(col("whole").fill_null(0) != 0)).cum_sum().last().fill_null(0.0),
                    known=whole.len()).sort("first").drop("first"))
    seconds_in = (pl.min_horizontal("b", "y") - pl.max_horizontal("a", "x")).clip(0.0)
    out["alive"] = (pl.concat(lives).group_by(*ROW, "a", "spawn", "name").agg(s=seconds_in.sort_by("x", "y").sum()).filter(col("s") != 0)
                    .group_by(*ROW, "name").agg(s=col("s").sort_by("a", "spawn").cum_sum().last()))
    used = there.filter(col("spell") != SWING, landed)
    out["origins"] = used.group_by("i", "ability", "name", "entry").agg(first=col("seq").min(), count=pl.len()).sort("first").drop("first")
    out["used"] = used.group_by("i", "ability").agg(ids=col("spell").unique(), hits=pl.len(), damage=col("size").sum(),
                                                  whole=whole.sort_by(col("seq").filter(col("whole").fill_null(0) != 0)).sum(), known=whole.len())
    swung = there.filter(col("tanked"), col("spell") == SWING)
    swung = pl.concat([swung, swung.with_columns(place=lit("all"))])
    band = pl.coalesce(*[when(col("stack").is_between(a, 2 ** 62 if b == math.inf else b)).then(lit(label)) for a, b, label in BANDS])
    out["swings"] = swung.group_by("i", "place", "how").agg(
        swings=pl.len(), placed=col("behind").is_not_null().sum(), behind=col("behind").sum(), avoided=(col("behind").is_not_null() & ~landed).sum(),
        avoided_behind=(col("behind").fill_null(False) & ~landed).sum())
    out["stacks"] = swung.filter(col("stack").is_not_null()).group_by("i", "place", band=band).agg(
        swings=pl.len(), avoided=(~landed).sum(), stack=col("stack").sum())
    out["loose"] = loose.group_by("n", "i").agg(col("size").sum())
    return out


def count(got):
    """({(pair, side): {place: {(who, creature, ability): [hits, hits that land, damage, damage before every reduction, hits it is known of]}}},
    {(pair, side): {place: {creature: seconds alive}}})."""
    dealt, alive = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0] * 5))), defaultdict(lambda: defaultdict(Counter))
    for n, i, place, who, name, ability, *sums in got["dealt"].iter_rows():
        sums[3] = sums[3] if sums[4] else 0
        dealt[n, i][place][who, name, ability] = sums
    for n, i, place, name, s in got["alive"].iter_rows():
        alive[n, i][place][name] += s
    return dealt, alive


def one_creature(sides):
    """{(who, creature, ability): (who, creatures, ability)}: an ability whose creatures the two sides name differently throughout is one row."""
    held = [defaultdict(set), defaultdict(set)]
    for i, dealt in enumerate(sides):
        for rows in dealt:
            for by in rows.values():
                for _, name, ability in by:
                    held[i][ability].add(name)
    apart = {a: " | ".join(sorted(held[0][a] | held[1][a])) for a in set(held[0]) & set(held[1]) if not held[0][a] & held[1][a]}
    return lambda k: (k[0], apart.get(k[2], k[1]), k[2])


def compare(pairs, got):
    """{place: {(who, creature, ability): (log's sums, our sums)}} over the pairs, each sum (seconds alive, and `count`'s), and
    {place: keys}, and the (creature, ability) without a life to read. The log counts once for each key, in the places that key and the log both
    finished. A creature that is not struck in a place where it hits has no life there: its rows count the seconds of the place on both sides."""
    dealt, alive = count(got)
    read = [[None, None] for _ in pairs]
    for n, i, side, common in pooled(pairs):
        read[n][i] = side, common, dealt[n, i], alive[n, i]
    one = one_creature([[r[i][2] for r in read] for i in (0, 1)])
    never = {one(k)[1:] for sides in read for _, common, dealt, alive in sides for p in common for k in dealt[p] if not sum(alive[p][c] for c in one(k)[1].split(" | "))}
    out, n = defaultdict(lambda: defaultdict(lambda: ([0] * 6, [0] * 6))), Counter()
    for sides in read:
        for place in sides[0][1]:
            n[place] += 1
            merged = [defaultdict(lambda: [0] * 5) for _ in sides]
            named = defaultdict(set)
            for to, (_, _, dealt, _) in zip(merged, sides):
                for k, v in dealt[place].items():
                    named[one(k)].add(k[1])
                    for i, x in enumerate(v):
                        to[one(k)][i] += x
            for k in named:
                for i, (side, _, _, _) in enumerate(sides):
                    a, b = side["places"][place]
                    row = out[place][k][i]
                    row[0] += b - a if k[1:] in never else sum(sides[i][3][place][c] for c in k[1].split(" | "))
                    for j, x in enumerate(merged[i].get(k, (0,) * 5)):
                        row[j + 1] += x
    return out, n, never


def summed(rows):
    return tuple([sum(r[i][j] for r in rows) for j in range(6)] for i in (0, 1))


def origins(got):
    """{ability: (log's, ours)} of the spells that hit a member in the places both sides finished: `from` {(creature's name, entry): hits}, `ids`,
    and the sums of `count` without the hits. The log counts once for each key."""
    out = defaultdict(lambda: tuple({"from": Counter(), "ids": set(), "sums": [0] * 4} for _ in range(2)))
    for i, ability, name, entry, n in got["origins"].iter_rows():
        out[ability][i]["from"][name, entry] += n
    for i, ability, ids, *sums in got["used"].iter_rows():
        x = out[ability][i]
        x["ids"].update(ids)
        x["sums"] = sums
    return out


def swings(got):
    """{place or "all": (log's, ours)} of the tank's swings: Counter of outcomes, `behind` of `placed`, how many stacks were met and their sum,
    {band: (avoided, swings)}."""
    out = defaultdict(lambda: tuple(dict(how=Counter(), placed=0, behind=0, avoided=0, avoided_behind=0, met=0, stacks=0, bands=defaultdict(lambda: [0, 0]))
                                    for _ in range(2)))
    for i, place, how, n, placed, behind, avoided, avoided_behind in got["swings"].iter_rows():
        c = out[place][i]
        c["how"][how] += n
        for name, v in (("placed", placed), ("behind", behind), ("avoided", avoided), ("avoided_behind", avoided_behind)):
            c[name] += v
    for i, place, band, n, avoided, stacks in got["stacks"].iter_rows():
        c = out[place][i]
        c["met"] += n
        c["stacks"] += stacks
        c["bands"][band] = [avoided, n]
    return out


# ---------------------------------------------------------------- the report

def two(a, b, digits=1):
    return " / ".join("-" if v is None else f"{v:.{digits}f}" for v in (a, b))


def share(a, b):
    return 100 * a / b if b else None


def factor_cells(a, b, n):
    """The four factors and the size before every reduction, log / ours, the seconds a key."""
    return [two(a[0] / n, b[0] / n, 0), two(*(x[1] / x[0] if x[0] else None for x in (a, b)), 3), two(*(share(x[2], x[1]) for x in (a, b)), 0),
            two(*(x[3] / x[2] / 1000 if x[2] else None for x in (a, b)), 0), two(*(x[4] / x[5] / 1000 if x[5] else None for x in (a, b)), 0)]


def section(log, pairs, call, top, got_frames):
    found, n, marked = compare(pairs, got_frames)
    spec = log["members"][log["tank"]]["spec"] if log["tank"] in log["members"] else "no tank"
    sec = MC.Section(f"taken-{log['label']}", f"log {log['label']} ({spec}): the damage the members take from creatures, before absorbs; log / ours over {len(pairs)} keys")
    sec.sources += [phases.RULE, "only places both sides finished; the log counts once for each key, in that key's places; M = millions a key",
                    "difference = ours - log, shared among alive (seconds the creature is alive), hits (hits or swings a second alive), lands (share that is not dodged, "
                    "parried, missed or immune) and size (of a hit that lands); the four add up to it"]
    keys, parts = len(pairs), [f"by {f}" for f in FACTORS]
    whole = defaultdict(list)
    for by in found.values():
        for k, v in by.items():
            whole[k].append(v)
    whole = {k: summed(v) for k, v in whole.items()}
    m = lambda v, k: round(v / UNIT / k, 1) + 0.0  # noqa: E731

    def line(rows, k):
        got = [worth(*v) for v in rows]
        a, b = (sum(v[i][3] for v in rows) for i in (0, 1))
        return [m(a, k), m(b, k), m(b - a, k), *(m(sum(g[i] for g in got), k) for i in range(4))]
    table = [["all", keys, who, *line([v for k, v in whole.items() if who in ("all", k[0])], keys)] for who in ("all", *WHO)]
    for place in [p for p in log["order"] if p in found]:
        table += [[place, n[place], who, *line([v for k, v in found[place].items() if k[0] == who], n[place])] for who in WHO]
    sec.table("By place, M a key", ["place", "keys", "who", "log", "ours", "difference", *parts], table)

    def ranked(items):
        return sorted(items, key=lambda x: -abs(x[3][1][3] - x[3][0][3]) / x[1])[:top]
    cols = ["who", "creature", "ability", "log M", "ours M", "difference", *parts, "s alive a key", "a s alive", "lands %", "size, k", "before reductions, k"]
    row = lambda k, v, x: [k[0], k[1] + (" *" if k[1:] in marked else ""), k[2], *line([v], x), *factor_cells(*v, x)]  # noqa: E731
    sec.table("The largest differences over all places", cols, [row(k, v, x) for _, x, k, v in ranked([("all", keys, k, v) for k, v in whole.items()])],
              "* = never struck on a side: alive counts the seconds of the place")
    sec.table("The largest differences of one place", ["place", *cols],
              [[p, *row(k, v, x)] for p, x, k, v in ranked([(p, n[p], k, v) for p, by in found.items() for k, v in by.items()])])
    said = lambda x: ", ".join(f"{name} {entry} ({n / keys:.0f})" for (name, entry), n in x["from"].most_common(3)) + (f", {len(x['from']) - 3} more" if len(x["from"]) > 3 else "") or "-"  # noqa: E731
    order = {"differs": 0, "in part": 1, "": 2}
    each = sorted(((order[whose(a["from"], b["from"])], -(a["sums"][1] + b["sums"][1]), name, a, b) for name, (a, b) in origins(got_frames).items()), key=lambda r: r[:3])
    shown = [r for i, r in enumerate(each) if r[0] < 2 or i < top]
    sec.table("The creature each ability comes from", ["ability", "spells", "log: creature entry (hits a key)", "ours", "creature", "size, k", "before reductions, k"],
              [[name, "/".join(map(str, sorted(a["ids"] | b["ids"]))), said(a), said(b), next(w for w, n in order.items() if n == how),
                two(*(x["sums"][1] / x["sums"][0] / 1000 if x["sums"][0] else None for x in (a, b)), 0), two(*(x["sums"][2] / x["sums"][3] / 1000 if x["sums"][3] else None for x in (a, b)), 0)]
               for how, _, name, a, b in shown],
              f"differs = no creature in common; in part = a creature with {SOURCE_SHARE:.0%} of a side's hits has none on the other; those first, then by damage")
    sec.notes.append("before reductions: a log's unmitigatedAmount; ours of the swings alone, undone from the row's armor part (`clean`), `vers_dr` and `taken_auras`, critical ones left "
                     "out. A spell's or a tick's `damage_taken` row does not hold it: it would need the damage ahead of the victim's damage-taken modifiers and armor")
    got = swings(got_frames)
    rows = []
    for place in ["all", *(p for p in log["order"] if p in got)]:
        a, b = got[place]
        if a["how"] or b["how"]:
            total = [sum(x["how"].values()) for x in (a, b)]
            rows.append([place, two(*(t / (keys if place == "all" else n[place]) for t in total), 0), *(two(*(share(x["how"][h], t) for x, t in zip((a, b), total))) for h in OUTCOMES),
                         two(*(share(x["behind"], x["placed"]) for x in (a, b))), *([two(*(x["stacks"] / x["met"] if x["met"] else None for x in (a, b)))] if a["met"] and b["met"] else [])])
    if rows:
        brawler = bool(got["all"][0]["met"] and got["all"][1]["met"])
        sec.table("The swings at the tank, log / ours", ["place", "swings a key", *(f"{h} %" for h in OUTCOMES), "from behind %", *(["Elusive Brawler stacks met"] if brawler else [])],
                  [r[:7 + brawler] + [None] * (7 + brawler - len(r)) for r in rows], "hit = also one absorbed or staggered whole")
        if brawler:
            a, b = got["all"]
            sec.table("The swings at the tank by the Elusive Brawler stacks they meet, log / ours", ["stacks", "of the swings %", "avoided %"],
                      [[name, two(*(share(x["bands"][name][1], x["met"]) for x in (a, b))), two(*(share(*x["bands"][name]) for x in (a, b)))] for _, _, name in BANDS])
        a = got["all"][0]
        if a["placed"]:
            sec.notes.append(f"from behind: ours is the server's own flag; the log's is read from the places and the facing within {BEHIND_S:g} s of {a['placed']} of its "
                             f"{sum(a['how'].values())} swings, and is an estimate: {a['avoided_behind']} of the {a['avoided']} avoided ones there read as from behind, which no tank avoids by dodge or parry")
    loose = [0, 0]
    left = {(number, i): size for number, i, size in got_frames["loose"].iter_rows()}
    for number in range(len(pairs)):
        for i in range(2):
            loose[i] += left.get((number, i), 0) / UNIT / keys
    sec.notes.append(f"left out, damage that names no creature: {two(*loose)} M a key")
    return sec


def analyse(pairs, top=30, notes=()):
    logs = list({id(b): b for _, b in pairs}.values())
    spells = MC.Spells(extra={int(i): n for s in logs for i, n in s["names"].items()})
    call = lambda s: "swing" if s == SWING else spells.name(s)  # noqa: E731
    own = [[p for p in pairs if p[1] is log] for log in logs]
    plans = [plan(mine, call) for mine in own]
    got = frames.results({(k, name): f for k, p in enumerate(plans) for name, f in p.items()})
    out = [section(log, mine, call, top, {name: got[k, name] for name in plans[k]}) for k, (log, mine) in enumerate(zip(logs, own))]
    out += [castclock.section(log, [k for k, own in pairs if own is log], call, 2 * top) for log in logs]
    out[0].notes += notes
    return out
