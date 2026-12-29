"""`mplus-compare timeline`: each member of our keys beside the logged member of its specialization, on the key's clock, by phase.

A log and a key of ours are read into the same rows, frames of Polars, and every number is counted from those by one rule (`plan`). A key is
compared with the log `mplus-run report` compares it with. A phase begins and ends with an event: a gather's `draw` runs from its begin to its
stand, `stand` from there to its end, `walk` from there to the next phase's begin (phases.py); a boss is one phase. A phase our key ends early,
by a death or the end of the archive, is compared with as many seconds of the log's phase.

What the two sources hold differs, and the reading levels it: a log has a member's place only at its casts, so ours is read at casts too; a
log's `cast` events hold casts that other abilities make, which `made_casts` leaves out, and item effects, so idle seconds and casts count the spells both sides cast; our movement abilities are
`encounter.move_ability` rows, our offerings `gate` and `boon` rows; an event without a health value has no health, which is not zero; a dead
member's seconds are left out of its idle seconds.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import importlib.machinery
import importlib.util
import multiprocessing
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import polars as pl
from polars import col, lit, when

HERE = Path(__file__).resolve().parent
RUN_DIR = HERE.parent / "mplus-run"
if str(RUN_DIR) not in sys.path:
    sys.path.append(str(RUN_DIR))

import archive as arc  # noqa: E402
import behind  # noqa: E402  (the casts the dungeon puts on a player)
import frames  # noqa: E402
import places  # noqa: E402
import phases as route_phases  # noqa: E402  (the phases of a side by its route's `phase` lines)
import sides  # noqa: E402
from frames import shared  # noqa: E402

MC = None
CAST_S = 2.5         # a member is without a cast from this long after its last one
MIN_PLACES = 3       # a distance from fewer casts is none
MIN_S = 8            # a phase with fewer seconds on either side is not compared
TANK_S = 2           # the tank's cast nearest to a member's gives the distance when it is at most this far off
FAR_YD = 30
STEP_S = 2           # yards moved are the chords between the places of every so many seconds
JUMP_YD = 60         # a longer chord is a teleport
SAME_S = .35         # one spell of one member this close together is one press
ROWS_S = 3           # rows of two features about one press lie this close together
STAY_S = 3.5         # hits of one ability on one member this close together are one landing
CAST_LEAD_S = 3      # the creature's cast that made a landing is this close before its first hit
STOP_S = 12          # an interrupt belongs to a cast begun at most this long before
AFTER_S = 6          # the casts this long after an ability landed on a member are read as the party's answer
LIFT = 2.5           # a spell answers an ability when it comes so many times its usual rate
MIN_CASTS = 3        # from at least so many casts of the logs, in as many windows on either side
WITH_S = .05         # a cast this close to another of the member is one the game made with it
BESIDE_S = 5         # what the others do is read this long before and after a click
MOVE_WORTH_S = 3     # a movement ability, an interrupt or an answer counts as so many member seconds in the ranking
DISTANCE_YD = 40     # a member this much farther or nearer counts as wholly elsewhere in the ranking
PARTS = ("draw", "stand", "walk", "boss")
MOVES = {"Roll", "Chi Torpedo", "Tiger's Lust", "Charge", "Heroic Leap", "Intervene", "Sprint", "Shadowstep", "Grappling Hook", "Blink", "Shimmer",
         "Divine Steed", "Wild Charge", "Stampeding Roar", "Dash", "Tiger Dash", "Ghost Wolf", "Feral Lunge", "Gust of Wind", "Spirit Walk",
         "Angelic Feather", "Wind Rush Totem", "Death's Advance", "Wraith Walk", "Aspect of the Cheetah", "Disengage", "Harpoon", "Burning Rush",
         "Demonic Circle: Teleport", "Blessing of Freedom", "Fel Rush", "Vengeful Retreat", "Infernal Strike", "Hover", "Leap of Faith",
         "Demonic Gateway"}
CLICKS = {"Placing Offering": "offering", "Gather Berries": "gather", "Burn Incense": "incense"}   # the logs' casts of a use
DISPEL_TYPES = {1: "magic", 2: "curse", 3: "disease", 4: "poison", 9: "enrage", 11: "bleed"}
MELEE = (0, 1)
TOTEMS = {5394, 1267068, 108280, 98008}     # Healing Stream, Stormstream, Healing Tide, Spirit Link: each makes a free Chain Heal (Lively Totems)
# casts without a cost that another ability makes and a log does not mark `fake`, by specialization: {spell: the casts beside which it is one, None: always}
MADE = {"Shaman-Restoration": {1064: TOTEMS}, "Warrior-Arms": {12294: None}, "Rogue-Outlaw": {185763: None}, "Rogue-Subtlety": {282449: None},
        "DemonHunter-Havoc": {185123: None}, "Paladin-Retribution": {408385: None}}
# 1261781 is a Defensive Stance that members of every class cast
ENVIRONMENT = behind.ENVIRONMENT | {1261781}


# ---------------------------------------------------------------- pure counting

def union(spans, lo, hi):
    """The length of the union of [(from, to)] inside [lo, hi]."""
    total, at = 0.0, lo
    for a, b in sorted(spans):
        a, b = max(a, at), min(b, hi)
        if b > a:
            total += b - a
            at = b
    return total


def cut_phases(read, end):
    """(phases, events) of one side from `phases.read`. A gather's `draw` runs from its begin to its stand, its `stand` to its end; without
    a stand it has neither. A `walk` is a way of the route, or else what follows a phase to the next begin."""
    out, events = [], []
    add = lambda name, part, a, b, running=False: out.append(dict(place=name, part=part, a=a, b=b, running=running)) if a is not None and b > a else None  # noqa: E731
    next_of = {name: b for name, _, b in route_phases.bounds(read)}
    for i, x in enumerate(read):
        a, name = x["begin"], x["name"]
        if a is None:
            continue
        after = next_of[name]
        b = end if after is None else after
        if x["kind"] == "way":
            add(name, "walk", a, b)
            continue
        done = x["end"] if x["died"] else None
        if x["kind"] == "boss":
            add(name, "boss", a, b if done is None else done, done is None and after is None)
        else:
            if x["stand"] is not None:
                add(name, "draw", a, x["stand"])
                add(name, "stand", x["stand"], b if done is None else done, done is None and after is None)
            events.append((name, a, x["stand"], done))
        if done is not None and not (i + 1 < len(read) and read[i + 1]["kind"] == "way"):
            add(name, "walk", done, b)
    return sorted(out, key=lambda p: p["a"]), events


def phase_at(side, t):
    return next((f"{p['place']}: {p['part']}" for p in side["phases"] if p["a"] <= t < p["b"]), "-")


def first_death(side):
    return min((a for v in side["dead"].values() for a, _ in v), default=float("inf"))


# ---------------------------------------------------------------- what no player pressed

def made_casts(casts, spec):
    """The indices of [cast event] of one logged member, in the order of time, that it did not press: marked `fake`, put on it by the dungeon, or
    made by another of its abilities (MADE)."""
    out, table_ = set(), MADE.get(spec, {})
    for i, e in enumerate(casts):
        spell = e["abilityGameID"]
        if e.get("fake") or spell in ENVIRONMENT:
            out.add(i)
        elif spell in table_ and not any(x.get("cost") for x in e.get("classResources") or []):
            beside = (x["abilityGameID"] for x in casts if abs(x["timestamp"] - e["timestamp"]) <= 1000 * WITH_S)
            if table_[spell] is None or any(x in table_[spell] for x in beside):
                out.add(i)
    return out


def cast_key(e):
    return e["timestamp"], e["sourceID"], e["abilityGameID"]


def made_of(r):
    """{`cast_key`} of the casts in a log that no player pressed."""
    players, by = r.players(), defaultdict(list)
    for e in r.events("Casts", "Friendlies", check=False):
        if e["type"] == "cast" and e.get("sourceID") in players:
            by[e["sourceID"]].append(e)
    return {cast_key(v[i]) for g, v in by.items() for i in made_casts(v, players[g]["spec"])}


# ---------------------------------------------------------------- frames

# the rows of a side. `grp`, `rank`, `nth`, `id` put casts of the same moment in the order of their sources; `seq` is the place of a row among its side's
RAW = dict(member=pl.Int64, t=pl.Float64, spell=pl.Int64, target=pl.Int64, source=pl.String, grp=pl.Int64, rank=pl.Int64, nth=pl.Int64, id=pl.Int64)
SIDE_ROWS = {"raw": RAW, "track": dict(member=pl.Int64, t=pl.Float64, x=pl.Float64, y=pl.Float64, h=pl.Float64), "hits": dict(t=pl.Float64, member=pl.Int64, spell=pl.Int64),
             "enemy": dict(t=pl.Float64, begin=pl.Boolean, spell=pl.Int64, caster=pl.String, target=pl.Int64, seq=pl.Int64),
             "stops": dict(t=pl.Float64, caster=pl.String, spell=pl.Int64, who=pl.Int64, kick=pl.Int64),
             "applied": dict(t=pl.Float64, member=pl.Int64, spell=pl.Int64, dtype=pl.String, seq=pl.Int64),
             "clicks": dict(t=pl.Float64, member=pl.Int64, what=pl.String, entry=pl.Int64, boon=pl.Boolean, seq=pl.Int64),
             "asked": dict(t=pl.Float64, member=pl.Int64, what=pl.String, why=pl.String, seq=pl.Int64), "auras": dict(member=pl.Int64, spell=pl.Int64),
             "names": dict(spell=pl.Int64, name=pl.String, seq=pl.Int64)}
ORDERS = {"raw": ("member", "grp", "t", "rank", "nth", "id"), "track": ("member", "t"), "applied": ("seq",), "clicks": ("seq",), "asked": ("seq",), "names": ("seq",),
          "enemy": ("seq",), "hits": ("t", "member", "spell"), "stops": ("t", "caster", "spell", "who", "kick"), "auras": ("member", "spell"), "freed": ("member", "t", "spell")}
TAKEN = dict(t=pl.Float64, guid=pl.Int64, source=pl.String, entry=pl.Int64, name=pl.String, spell=pl.Int64, hp=pl.Int64, max_hp=pl.Int64, lost=pl.Int64, killed=pl.Boolean,
             original=pl.Int64, absorbed=pl.Int64)
ENEMY_TYPES = ("enemy_cast_begin", "enemy_cast")
ORDERED = ("dispel_cast", "external_cast", "after_tank_cast", "stop_cast")


def empty(shape):
    return pl.LazyFrame(schema=shape)


def divided(c, by):
    """A column divided by a constant the way Python divides: Polars takes such a division as a product with the inverse."""
    return c / (c * 0 + by)


def power(x, k):
    """x ** k as Python's float has it: Polars takes a constant exponent as a square root or a product."""
    return x.pow(pl.repeat(float(k), pl.len()))


def median(x):
    """`statistics.median` of the values that are not null, inside an aggregation; null without one."""
    v = x.drop_nulls().sort()
    n = v.len()
    return (v.get((n - 1) // 2, null_on_oob=True) + v.get(n // 2, null_on_oob=True)) / 2


def walked(x, part, order, free, keep, cols):
    """The rows of `x` a rule keeps, one after the other, each judged against the last kept one of its `part`. `free(prev)`: true where a row is far enough
    from the row before it to be kept whatever came before (`prev` names that row's column); such a row starts a stretch of its own, and the stretches are
    walked side by side. `keep(last)`: whether a row is kept after the last kept one, `last` naming its `cols`."""
    prev = lambda c: col(c).shift(1).over(part)  # noqa: E731
    walk_ = (x.sort(*part, *order).with_columns(_n=pl.int_range(pl.len()).over(part), _free=free(prev).fill_null(True))
             .with_columns(_stretch=col("_free").cum_sum().over(part)))
    key = [*part, "_stretch"]
    found = [walk_.filter("_free")]
    last, rest = found[0], walk_.filter(~col("_free"))
    while last.height:
        last = (rest.join(last.select(*key, _m="_n", **{f"_l_{c}": c for c in cols}), on=key).filter(col("_n") > col("_m"), keep(lambda c: col(f"_l_{c}")))
                .filter(col("_n") == col("_n").min().over(key)).select(walk_.columns))
        found.append(last)
    return pl.concat(found).sort(*part, "_n").select(x.columns)


def walk(x, part, order, free, keep, cols=("t",)):
    """`walked` as a step of a plan."""
    return frames.deferred(x, lambda df: walked(df, part, order, free, keep, cols))


def covered(spans, windows):
    """(w, covered) of the windows (w, lo, hi): the length of the union of the spans (w, a, b) inside each; a window without a span has no row."""
    x = (spans.join(windows.select("w", "lo", "hi"), on="w").with_columns(end=pl.min_horizontal("b", "hi"))
         .with_columns(at=pl.max_horizontal("lo", col("end").cum_max().shift(1).over("w", order_by=["a", "b"]))).with_columns(begin=pl.max_horizontal("a", "at")))
    return (x.with_columns(part=when(col("end") > col("begin")).then(col("end") - col("begin")).otherwise(0.0))
            .group_by("w").agg(covered=col("part").sort_by("a", "b").cum_sum().last()))


def near(rows, track, by, tol, names):
    """`rows` with the sample of `track` nearest in time, at most `tol` s off (the earlier of two as near), as the columns `names` {of the track: new},
    and `found`. `track` is in the order of time within `by`; the result is sorted by `t`."""
    back = track.select(*by, tb="t", **{f"b_{n}": c for c, n in names.items()}).with_columns(at="tb").sort("at", maintain_order=True)
    fore = track.select(*by, tf="t", **{f"f_{n}": c for c, n in names.items()}).with_columns(at="tf").sort("at", maintain_order=True)
    got = (rows.with_columns(at="t").sort("at", maintain_order=True)
           .join_asof(back, on="at", by=by, strategy="backward", allow_exact_matches=False, check_sortedness=False)
           .join_asof(fore, on="at", by=by, strategy="forward", check_sortedness=False))
    late, early = (col("tf") - col("t")).abs(), (col("tb") - col("t")).abs()
    first = (early <= tol).fill_null(False) & ~((late <= tol) & (late < early)).fill_null(False)
    second = ~first & (late <= tol).fill_null(False)
    return got.with_columns(**{n: when(first).then(f"b_{n}").when(second).then(f"f_{n}") for n in names.values()}, found=first | second).drop(
        "at", "tb", "tf", *[f"b_{n}" for n in names.values()], *[f"f_{n}" for n in names.values()])


def named(spells):
    """The expression that names a column of spell ids."""
    def of(ids):
        unique = ids.unique().drop_nulls()
        if not unique.len():
            return pl.Series(ids.name, [None] * ids.len(), dtype=pl.String)
        return ids.replace_strict(unique, pl.Series([spells.name(i) for i in unique], dtype=pl.String), default=None, return_dtype=pl.String)
    return lambda name: col(name).map_batches(of, return_dtype=pl.String)


# ---------------------------------------------------------------- reading a log

def table(events, fields):
    """The events as a frame with the columns {name: (field, type)} and `seq`, their order."""
    return (pl.LazyFrame({n: [e.get(f) for e in events] for n, (f, _) in fields.items()}, schema={n: k for n, (_, k) in fields.items()}, strict=False)
            .with_row_index("seq").with_columns(col("seq").cast(pl.Int64)))


def log_side(selector, layout_path, cache_dir):
    """One log: what `read_log` gives, its rows as the frames `rows` and `freed`."""
    layout, r = places.Layout(Path(layout_path)), MC.resolve_ref(selector, MC.WclCache(cache_dir))
    players, owner, (_, abilities) = r.players(), r.owner(), r.master()
    int_, str_ = pl.Int64, pl.String
    seen = lambda c: col(c).is_in(list(players)).fill_null(False)  # noqa: E731
    second = frames.seconds(col("ts") - r.zero_ms)
    kind, ts, spell = ("type", str_), ("timestamp", int_), ("abilityGameID", int_)
    try:
        damage, taken, fight = places.log_side(MC, layout, r)
        tank = next(iter(r.by_role("tank")), None)
        made = pl.LazyFrame(sorted(made_of(r)), schema=dict(ts=int_, member=int_, spell=int_), orient="row").unique().with_columns(made=lit(True))
        place = dict(kind=kind, member=("sourceID", int_), ts=ts, spell=spell, target=("targetID", int_), x=("x", pl.Float64), y=("y", pl.Float64),
                     actor=("resourceActor", int_), hp=("hitPoints", int_), top=("maxHitPoints", int_))
        casts = (table(r.events("Casts", "Friendlies"), place).filter(col("kind") == "cast", seen("member")).with_columns(t=second)
                 .join(made, on=["ts", "member", "spell"], how="left", nulls_equal=True, maintain_order="left").with_columns(col("made").fill_null(False)))
        track = (casts.filter(col("x").is_not_null(), col("actor").fill_null(1) == 1)
                 .select("seq", "member", "t", x=divided(col("x"), 100), y=divided(col("y"), 100), h=when(col("top") != 0).then(100 * col("hp") / col("top"))))
        freed = casts.filter("made").select("member", "t", "spell")
        raw = (casts.filter(~col("made"), ~col("spell").is_in([*MC.NOT_A_CAST, *MELEE]).fill_null(False))
               .select("member", "t", "spell", target=when(seen("target")).then("target"), source=lit("log"), grp=lit(0, int_), rank=lit(0, int_), nth=lit(0, int_), id="seq"))
        enemy = (table(r.events("Casts", "Enemies"), dict(kind=kind, ts=ts, spell=spell, source=("sourceID", int_), instance=("sourceInstance", int_), target=("targetID", int_)))
                 .filter(col("kind").is_in(["begincast", "cast"]), ~col("spell").is_in(list(MELEE)).fill_null(False))
                 .select(t=second, begin=col("kind") == "begincast", spell="spell", caster=pl.format("{}.{}", col("source"), col("instance").fill_null(0)),
                         target=when(seen("target")).then("target"), seq="seq"))
        owners = pl.LazyFrame({"source": list(owner), "owner": list(owner.values())}, schema=dict(source=int_, owner=int_))
        stops = (table(r.events("Interrupts", "Friendlies"), dict(kind=kind, ts=ts, source=("sourceID", int_), target=("targetID", int_), instance=("targetInstance", int_),
                                                                 extra=("extraAbilityGameID", int_), kick=spell))
                 .filter(col("kind") == "interrupt").join(owners, on="source", how="left", maintain_order="left")
                 .select(t=second, caster=pl.format("{}.{}", col("target"), col("instance").fill_null(0)), spell="extra", who=pl.coalesce("owner", "source"), kick="kick"))
        deaths = (table(r.events("Deaths", "Friendlies", check=False), dict(kind=kind, member=("targetID", int_), ts=ts))
                  .filter(col("kind") == "death", seen("member")).select("member", t=second))
    except places.Fail as e:
        raise MC.Fail(str(e))
    # the dead seconds and the phases are numbers the plan of the comparison is written with
    got = frames.results(dict(deaths=deaths.sort("t", "member"), placed=track.select("member", "t", "seq").sort("seq")))
    dead, placed = defaultdict(list), got["placed"]
    for g, t in got["deaths"].iter_rows():
        later = placed.filter((col("member") == g) & (col("t") > t + 1))["t"]
        dead[g].append((t, later[0] if later.len() else fight.n))
    read, _, why = route_phases.of_log(layout, r, (damage, fight))
    if why:
        raise MC.Fail(f"log {selector} has no phases: {why}")
    phases, events = cut_phases(read, fight.n)
    hits = pl.LazyFrame(taken, schema=TAKEN, orient="row").filter(col("spell") != 0, col("original") != 0).select("t", member="guid", spell="spell")
    rows = {**{name: empty(shape) for name, shape in SIDE_ROWS.items()}, "raw": raw, "track": track, "hits": hits, "enemy": enemy, "stops": stops}
    return dict(label=str(selector), log=True, end=fight.n, tank=tank, members={g: dict(spec=p["spec"], role=p["role"]) for g, p in players.items()},
                dead=dict(dead), phases=phases, events=events, notes=route_phases.said(read, f"log {selector}"), clock=r.clock(),
                names={i: n for i, n in abilities.items() if n}, ref=r, freed=freed, rows=rows)


# ---------------------------------------------------------------- reading a key

def key_side(db, ours, k, rows, layout, label):
    """One key of `archive.read_keys`: what `read_key` gives without its rows, which `key_frames` reads for all keys together."""
    P = MC.Party(ours, k.run, k.group, k.start_ms, k.level, k.instance)
    P.members = k.members
    fight = places.Side(layout, rows.damage, [x for x in rows.taken if x.entry], rows.end)
    dead = {}
    for g in k.members:
        back = sorted(t for t, who in rows.revived if who == g)
        dead[g] = [(t, next((x for x in back if x >= t), rows.end)) for t, who in rows.died if who == g]
    read, _, why = route_phases.of_key(layout, str(db.path), k, rows, fight)
    phases, events = cut_phases(read, rows.end)
    return dict(label=label, log=False, route=k.route, level=k.level, end=rows.end, tank=k.role("tank"),
                members={g: dict(spec=m["spec"], role=m["role"]) for g, m in k.members.items()}, dead={g: v for g, v in dead.items() if v}, phases=phases, events=events,
                notes=route_phases.said(read, f"key {label}") + ([f"key {label} has no phases: {why}"] if why else []), party=P,
                lo=k.start_ms, hi=k.start_ms + int(rows.end * 1000), blows=rows.blows)


def queried(parties, spans, make, shape):
    """The rows of a query of each party (`make(P, its members' rows)`) with the party's number, in the order of the query."""
    return frames.of_parties(parties, spans, shape, lambda P, _, mine: make(P, mine))


def key_frames(keys):
    """{name: the frame of SIDE_ROWS of all keys, `k` the key's place among `keys`}."""
    parties = tuple(s["party"] for s in keys)
    spans = {i: (s["lo"], s["hi"]) for i, s in enumerate(keys)}
    int_, str_ = pl.Int64, pl.String
    K = pl.LazyFrame({"party": range(len(keys)), "start": [s["lo"] for s in keys], "instance": [P.instance for P in parties]}, schema=dict(party=int_, start=int_, instance=int_))
    M = pl.LazyFrame([(i, g, P.members[g]["name"]) for i, P in enumerate(parties) for g in P.members], schema=dict(party=int_, member=int_, name=str_), orient="row")
    mine = M.select("party", "member")
    timed = lambda x: (x.join(K.select("party", "start"), on="party", how="left", maintain_order="left")  # noqa: E731
                       .with_columns(t=frames.seconds(col("t") - col("start"))).rename({"party": "k"}))
    rows = lambda x, name: timed(x).select("k", *SIDE_ROWS[name])  # noqa: E731
    payload = lambda kinds, fields: frames.payload(parties, kinds, fields, spans)  # noqa: E731

    sd = sides.Ours(parties)
    sd.whole = True
    wins = [(P, MC.Win(s["lo"], s["hi"])) for P, s in zip(parties, keys)]
    casts = sd.casts(wins, MC.ALL_SOURCES).filter(col("spell") != 0)
    written = sd.read("events", wins).select("party", "guid", "id", "kind_of", "result", "target_guid")
    row = col("rank") < 9      # an ordered cast (rank 9) is no row of the archive: its `id` is not one of `written`
    casts = (casts.join(written, on=["party", "guid", "id"], how="left", maintain_order="left")
             .select("party", member="guid", t="t", spell="spell",
                     source=when(col("rank") == 5).then(col("kind_of").str.split(".").list.first()).when(col("rank") == 7).then(pl.format("chain_{}", "result")).otherwise("source"),
                     grp=lit(0, int_), rank="rank", nth="nth", id="id", target="target", aim=when(row).then("target_guid")))
    extra = (payload({"encounter": ("gather_speed",), "rotation": ORDERED}, dict(spell=int_, result=str_, target=str_, target_guid=int_))
             .filter(col("spell") != 0, col("result").fill_null("ok") == "ok")
             .select("party", member="guid", t="t", spell="spell", source=pl.format("{}.other", col("kind_of").str.split(".").list.first()),
                     grp=when(col("kind_of").str.starts_with("encounter.")).then(1).otherwise(2).cast(int_), rank=lit(0, int_), nth="t", id="id",
                     target="target", aim="target_guid"))
    # a cast's target: the member of its guid, else of its name
    raw = (pl.concat([casts, extra]).join(mine, on=["party", "member"], how="semi")
           .join(mine.select("party", aim="member", by_id="member"), on=["party", "aim"], how="left")
           .join(M.select("party", target="name", by_name="member").unique(["party", "target"], keep="last"), on=["party", "target"], how="left")
           .with_columns(target=pl.coalesce("by_id", "by_name")))
    raw = timed(raw).select("k", *RAW).pipe(shared)

    def samples(P, where):
        if P.db.sampled:
            return f"select guid, t, x/100.0 as x, y/100.0 as y, hp, max_hp from member_sample where {where} order by t"
        return f"select guid, t, x * 1.0 as x, y * 1.0 as y, null as hp, null as max_hp from event where {where} and x is not null order by t"
    got = queried(parties, spans, samples, dict(guid=int_, t=int_, x=pl.Float64, y=pl.Float64, hp=int_, max_hp=int_)).with_row_index("seq")
    got = timed(got).sort("t", "seq").select("k", member="guid", t="t", x="x", y="y", h=when(col("max_hp") != 0).then(100 * col("hp") / col("max_hp")))
    # the places of a member at the seconds of its casts alone
    track = (near(raw.select("k", "member", "t"), got, ["k", "member"], 1, dict(x="x", y="y", h="h")).filter("found")
             .select("k", "member", "t", "x", "y", "h"))

    taken = pl.concat([s["blows"].lazy().with_columns(k=lit(i, int_)) for i, s in enumerate(keys)])
    hits = taken.filter(col("spell") != 0, col("entry") != 0, (col("original") != 0) | (col("absorbed") != 0)).select("k", "t", member="guid", spell="spell")

    def enemies(P, _):
        types = ", ".join(repr(t) for t in ENEMY_TYPES)
        lo, hi = spans[parties.index(P)]
        return (f"select type, t, payload from {P.db.events_of('timeline', ENEMY_TYPES)} where subsystem='Combat' and feature='timeline' and type in ({types}) "
                f"and run_id={int(P.run)} and t between {int(lo)} and {int(hi)} order by t")
    enemy = (queried(parties, spans, enemies, dict(type=str_, t=int_, payload=str_)).with_row_index("seq")
             .with_columns(col("payload").str.json_decode(pl.Struct(dict(instance_id=int_, spell=int_, cast_id=int_)))).unnest("payload")
             .join(K.select("party", "instance"), on="party", how="left", maintain_order="left").filter(col("instance_id") == col("instance"))
             .with_columns(begin=col("type") == "enemy_cast_begin", caster=col("cast_id").cast(str_), target=lit(None, int_), seq=col("seq").cast(int_)))

    ordered = lambda x, *by: x.sort("party", *by, maintain_order=True).with_row_index("seq").with_columns(col("seq").cast(int_))  # noqa: E731
    stops = (payload({"rotation": ("interrupt_outcome",)}, dict(result=str_, cast=int_, spell=int_, kick_spell=int_)).filter(col("result") == "interrupted")
             .with_columns(caster=col("cast").cast(str_), who="guid", kick="kick_spell"))
    applied = (payload({"dispel": ("applied",)}, dict(target_guid=int_, aura=int_, dispel_type=str_))
               .join(mine.select("party", target_guid="member"), on=["party", "target_guid"], how="semi")
               .with_columns(member="target_guid", spell="aura", dtype="dispel_type"))
    used = (payload({"gate": ("use",), "boon": ("use",)}, dict(result=str_, summary=str_, use_entry=int_)).filter(col("result") == "used")
            .with_columns(member="guid", what=col("summary").str.extract(r"'(.+?)'", 1), entry="use_entry", boon=col("kind_of") == "boon.use"))
    orders = (payload({"controller": ("order",)}, dict(kind=str_, state=str_, step=str_, reason=str_))
              .filter(col("kind").is_in(["gate", "boon"]), col("state").is_in(["refused", "cancelled", "expired"]))
              .with_columns(member="guid", what=pl.format("{} {}", "kind", col("step").fill_null("")).str.strip_chars(),
                            why=when(col("reason").fill_null("") != "").then("reason").otherwise("state")))

    # asked here: a query of a source is written on a thread of Polars, where the connection of `P.db` cannot be used
    recorded = [P for P in parties if P.db.q("select 1 from sqlite_master where name='member_aura'")]

    def auras(P, where):
        return f"select distinct guid, spell from member_aura where {where}" if P in recorded else None
    held = queried(parties, spans, auras, dict(guid=int_, spell=int_)).select(k="party", member="guid", spell="spell")
    said = payload({"consumable": ("used",), "encounter": ("move_ability",)}, dict(spell=int_, name=str_)).filter(col("spell") != 0, col("name") != "")
    return {"raw": raw, "track": track, "hits": hits, "enemy": rows(enemy, "enemy"), "stops": rows(stops, "stops"), "applied": rows(ordered(applied, "t", "guid", "id"), "applied"),
            "clicks": rows(ordered(used, "boon", "t", "guid", "id"), "clicks"), "asked": rows(ordered(orders, "t", "guid", "id"), "asked"), "auras": held,
            "names": ordered(said, "kind_of", "t", "guid", "id").select(k="party", spell="spell", name="name", seq="seq")}


# ---------------------------------------------------------------- one side as plain values

def listed(side, rows):
    """The dictionary `read_key` and `read_log` give, from a side and its collected frames."""
    members, log = side["members"], side["log"]

    def by(name, make):
        out = {g: [] for g in members}
        for g, *rest in rows[name].iter_rows():
            out[g].append(make(rest))
        return out
    plain_ = {k: side[k] for k in ("label", "log", "end", "tank", "members", "phases", "events", "notes", "dead")}
    raw = by("raw", lambda r: tuple(r[:4]))
    track = by("track", list)
    caster = lambda c: c if log or c is None else int(c)  # noqa: E731
    plain_.update(hits=list(rows["hits"].iter_rows()), enemy=[(t, begin, spell, caster(c), target) for t, begin, spell, c, target, _ in rows["enemy"].iter_rows()],
                  stops=[(t, caster(c), spell, who, kick) for t, c, spell, who, kick in rows["stops"].iter_rows()])
    if log:
        freed = defaultdict(list)
        for g, t, s in rows["freed"].iter_rows():
            freed[g].append((t, s))
        plain_.update(raw={g: v for g, v in raw.items() if v}, freed=dict(freed), track={g: v for g, v in track.items() if v}, applied=[], clicks=[], asked=[], auras={},
                      clock=side["clock"], names=side["names"])
        return plain_
    auras = {g: [] for g in members} if side["party"].db.q("select 1 from sqlite_master where name='member_aura'") else {}
    for g, s in rows["auras"].iter_rows():
        if g in auras:
            auras[g].append(s)
    plain_.update(route=side["route"], level=side["level"], raw=raw, track=track, applied=[r[:4] for r in rows["applied"].iter_rows()],
                  clicks=[r[:5] for r in rows["clicks"].iter_rows()], asked=[r[:4] for r in rows["asked"].iter_rows()],
                  auras={g: sorted(v) for g, v in auras.items()}, names={s: n for s, n, _ in rows["names"].iter_rows()})
    return plain_


def plain(side, rows):
    return listed(side, frames.results({name: x.sort(*ORDERS[name], maintain_order=True) for name, x in rows.items()}))


def read_log(selector, layout_path, cache_dir):
    side = log_side(selector, layout_path, cache_dir)
    return plain(side, {**side["rows"], "freed": side["freed"]})


def one_key(path, run, instance, layout_path, label):
    """(one key as `key_side` has it, its rows as the frames `plain` takes)."""
    layout, db = places.Layout(Path(layout_path)), arc.Archive(f"{path}:{run}")
    k = next(k for k in db.keys(MC.SPEC_NAMES, layout.mode) if k.instance == instance)
    side = key_side(db, MC.Ours(str(path)), k, db.read(k), layout, label)
    return side, {name: x.drop("k") for name, x in key_frames([side]).items()}


def read_key(path, run, instance, layout_path, label):
    return plain(*one_key(path, run, instance, layout_path, label))


# ---------------------------------------------------------------- names and what a creature's ability is

def dispel_table(spells):
    """{spell: DispelType} of DB2 SpellCategories; empty without DB2."""
    if not spells._db2():
        return {}
    import wowdb2
    data = os.environ.get("WOWDB2_DATA_DIR") or next(str(d) for d in (MC.ROOT / "data" / "dbc" / "enUS", MC.runtime_root().parent / "wowmidnight" / "data" / "dbc" / "enUS") if d.is_dir())
    return {r["SpellID"]: r["DispelType"] for r in wowdb2.open_table("SpellCategories", directory=data).records if r["DispelType"]}


class Facts:
    """The kinds of a creature's ability by name: every id of a name is one ability. `ids` {name: its ids}, `applied` {name: dispel type}, `stopped` and
    `struck` the names interrupted and put on members on a side."""

    def __init__(self, spells, ids, applied, stopped, struck, dispel_types):
        self.spells, self.ids, self.applied, self.stopped, self.struck, self.by_id = spells, ids, applied, stopped, struck, dispel_types

    def effects(self, name):
        tables = self.spells._db2()
        return {x for i in self.ids.get(name, ()) for x in (tables[1].get(i, ()) if tables else ())}

    def kinds(self, name):
        """{kind: detail} of an ability on members. Interruptible is one that was interrupted on a side."""
        out, effects = {}, self.effects(name)
        if name in self.stopped:
            out["interruptible"] = ""
        if name not in self.struck:
            return out
        school = self.applied.get(name) or next((DISPEL_TYPES[t] for i in sorted(self.ids[name]) if (t := self.by_id.get(i)) in DISPEL_TYPES), None)
        if any(aura in (26, 455) for _, aura in effects):      # MOD_ROOT, MOD_ROOT_2
            out["root"] = ""
        elif school:
            out["dispellable"] = school
        elif any(effect in (27, 179) or aura in (3, 23, 226) for effect, aura in effects):    # a persistent area, an area trigger, a periodic aura
            out["ground area" if any(effect in (27, 179) for effect, _ in effects) else "lasting damage"] = ""
        return out


# ---------------------------------------------------------------- phases and members

def pair_members(key, log):
    """[(our member, logged member, spec, role)]: the same specialization, one of the log for one of ours."""
    free, out = defaultdict(list), []
    for a, m in sorted(log["members"].items()):
        free[m["spec"]].append(a)
    for g, m in sorted(key["members"].items()):
        if free[m["spec"]]:
            out.append((g, free[m["spec"]].pop(0), m["spec"], m["role"]))
    return out


def compared(pairs, number):
    """(the rows of the comparison without their measures, the windows (w, s, member, lo, hi, living) they are measured in): one row for the seconds before the
    party's first death, one for those after it, which are set beside the whole phase of the log. A window in which the member lives for less than MIN_S is none."""
    out, windows, made = [], [], {}

    def window(side, g, lo, hi):
        key = number[id(side)], g, lo, hi
        if key not in made:
            living = hi - lo - union(side["dead"].get(g, []), lo, hi)
            made[key] = None if living < MIN_S else len(windows)
            if made[key] is not None:
                windows.append((len(windows), *key, living))
        return made[key]
    for key, log in pairs:
        of, died = {(p["place"], p["part"]): p for p in log["phases"]}, first_death(key)
        for p in key["phases"]:
            q = of.get((p["place"], p["part"]))
            if not q:
                continue
            for after, lo, hi in ((False, p["a"], min(p["b"], died)), (True, max(p["a"], died), p["b"])):
                if hi - lo < MIN_S:
                    continue
                cut = not after and (hi < p["b"] or p["running"])
                until = min(q["b"], first_death(log), q["a"] + hi - lo if cut else q["b"])
                for g, a, spec, role in pair_members(key, log):
                    x, y = window(key, g, lo, hi), window(log, a, q["a"], until) if until > q["a"] else None
                    if x is not None and y is not None:
                        out.append((x, y, dict(key=key["label"], route=key["route"], log_label=log["label"], place=p["place"], part=p["part"], after_death=after, cut=cut, spec=spec, role=role)))
    return out, windows


def rates(window, m, moves):
    """(living seconds, the measures by the minute of them, the movement abilities) of one window from its measured row."""
    _, _, _, lo, hi, living = window
    k = 60 / living
    enough = m["apart"] >= MIN_PLACES
    return living, dict(idle=(hi - lo - m["covered"]) * k, casts=m["casts"] * k, moves=sum(moves.values()) * k, yards=m["yards"] * k, distance=m["distance"] if enough else None,
                        far=m["far"] if enough else None, health=m["health"]), moves


def measured(windows, M, presses, cast_by_both, dead, track):
    """The plan's frames `measure` (a row a window) and `moves` (its movement abilities in the order first made)."""
    int_, float_ = pl.Int64, pl.Float64
    W = (pl.LazyFrame(windows, schema=dict(w=int_, s=int_, member=int_, lo=float_, hi=float_, living=float_), orient="row")
         .join(M.select("s", "member", "spec", "tank"), on=["s", "member"], how="left").pipe(shared))
    inside = W.join(presses, on=["s", "member"]).filter(col("t") >= col("lo"), col("t") < col("hi")).pipe(shared)
    casts = inside.join(cast_by_both, on=["spec", "name"], how="semi")
    # a cast begun before a window covers its first seconds
    held = (W.join(presses.join(cast_by_both, on=["spec", "name"], how="semi").select("s", "member", a="t", b=col("t") + CAST_S), on=["s", "member"])
            .filter(col("a") < col("hi"), col("b") > col("lo")).select("w", "a", "b"))
    spans = pl.concat([held, W.join(dead, on=["s", "member"]).select("w", "a", "b")])
    moves = inside.filter(col("name").is_in(list(MOVES))).group_by("w", "name").agg(n=pl.len(), first=col("pidx").min()).sort("w", "first").select("w", "name", "n")
    # the yards: the places at every STEP_S seconds from the window's begin, added up as the clock would be
    grid = (W.select("w", "s", "member", "lo", "hi", k=pl.int_ranges(0, ((col("hi") - col("lo")) / STEP_S).floor().cast(int_) + 2)).explode("k")
            .with_columns(t=when(col("k") == 0).then("lo").otherwise(float(STEP_S)).cum_sum().over("w", order_by="k")).filter(col("t") <= col("hi")).sort("t", "w"))
    places_ = track.sort("t", maintain_order=True)
    at = (grid.join_asof(places_.select("s", "member", "t", t0="t", x0="x", y0="y"), on="t", by=["s", "member"], strategy="backward", allow_exact_matches=False, check_sortedness=False)
          .join_asof(places_.select("s", "member", "t", t1="t", x1="x", y1="y"), on="t", by=["s", "member"], strategy="forward", check_sortedness=False)
          .filter(col("t0").is_not_null(), col("t1").is_not_null())
          .with_columns(f=when(col("t1") > col("t0")).then((col("t") - col("t0")) / (col("t1") - col("t0"))).otherwise(0.0))
          .with_columns(px=col("x0") + col("f") * (col("x1") - col("x0")), py=col("y0") + col("f") * (col("y1") - col("y0"))))
    step = power(power(col("px") - col("px").shift(1).over("w", order_by="k"), 2) + power(col("py") - col("py").shift(1).over("w", order_by="k"), 2), .5)
    yards = at.with_columns(d=step).with_columns(d=when(col("d") <= JUMP_YD).then("d").otherwise(0.0)).group_by("w").agg(yards=col("d").sort_by("k").cum_sum().last())
    there = (W.select("w", "s", "member", "lo", "hi", "tank").join(track, on=["s", "member"]).filter(col("t") >= col("lo"), col("t") < col("hi")).pipe(shared))
    tank = track.join(M.filter(col("member") == col("tank")).select("s", "member"), on=["s", "member"], how="semi").select("s", "t", tx="x", ty="y")
    apart = (near(there.filter(col("member") != col("tank")), tank, ["s"], TANK_S, dict(tx="tx", ty="ty")).filter("found")
             .with_columns(d=power(power(col("x") - col("tx"), 2) + power(col("y") - col("ty"), 2), .5))
             .group_by("w").agg(apart=pl.len(), distance=median(col("d")), far=(col("d") > FAR_YD).sum() / pl.len()))
    out = (W.select("w").join(covered(spans, W), on="w", how="left").join(casts.group_by("w").agg(casts=pl.len()), on="w", how="left").join(yards, on="w", how="left")
           .join(apart, on="w", how="left").join(there.group_by("w").agg(health=col("h").min()), on="w", how="left")
           .with_columns(col("covered").fill_null(0.0), col("casts").fill_null(0), col("yards").fill_null(0.0), col("apart").fill_null(0)).sort("w"))
    return out, moves


# ---------------------------------------------------------------- the whole comparison

MEASURES = ("distance", "far", "yards", "idle", "casts", "moves", "health")


def medians(rows):
    """One row per route, phase and specialization: the median of its keys on both sides, the clean seconds and those after a death apart."""
    groups, out = defaultdict(list), []
    for r in rows:
        groups[r["after_death"], r["route"], r["log_label"], r["place"], r["part"], r["spec"], r["role"]].append(r)
    for (after, route, log, place, part, spec, role), v in groups.items():
        row = dict(after_death=after, route=route, log_label=log, place=place, part=part, spec=spec, role=role, keys=len(v), cut=sum(r["cut"] for r in v),
                   ours_s=MC.med([r["ours_s"] for r in v]), log_s=MC.med([r["log_s"] for r in v]))
        for side in ("ours", "log"):
            row[side] = {m: MC.med([r[side][m] for r in v]) for m in MEASURES}
            total = Counter()
            for r in v:
                total.update(r[side + "_moves"])
            row[side + "_moves"] = {n: c / len(v) for n, c in total.most_common()}
        out.append(row)
    return out


def is_staged(key, log):
    """A key that begins at a later place than the log does: its seconds are not the log's."""
    return bool(key["phases"]) and key["phases"][0]["place"] != log["phases"][0]["place"]


def event_rows(pairs):
    """[{route, log, place, event, log second, ours, after_death}]: the seconds of draw, stand and kill of each gather, and a boss's begin and end;
    `ours` {key: second} up to the party's first death, `after_death` those later."""
    seconds, later = defaultdict(dict), defaultdict(dict)

    def events(side):
        for name, *at in side["events"]:
            yield from ((name, e, t) for e, t in zip(("draw", "stand", "kill"), at) if t is not None)
        for p in side["phases"]:
            if p["part"] == "boss":
                yield p["place"], "begin", p["a"]
                if not p["running"]:
                    yield p["place"], "end", p["b"]
    order, logs, staged = [], {}, set()
    for key, log in pairs:
        logs.setdefault((key["route"], log["label"]), log)
        if is_staged(key, log):
            staged.add((key["route"], log["label"]))
        for name, e, t in events(key):
            (seconds if t <= first_death(key) else later)[key["route"], log["label"], name, e][key["label"]] = t
    for (route, label), log in logs.items():
        for name, e, t in sorted(events(log), key=lambda x: x[2]):
            v, dead = seconds.get((route, label, name, e), {}), later.get((route, label, name, e), {})
            if v or dead:
                order.append(dict(route=route, log_label=label, place=name, event=e, log=t, ours=v, after_death=dead, clock=(route, label) not in staged))
    return order


def log_spans(log, keys):
    """The seconds of the log in the phases these keys played, a phase none of them finished as long as the longest of theirs."""
    out = []
    for q in log["phases"]:
        mine = [p for k in keys for p in k["phases"] if (p["place"], p["part"]) == (q["place"], q["part"])]
        if mine:
            out.append((q["a"], min(q["b"], q["a"] + max(p["b"] - p["a"] for p in mine)) if all(p["running"] for p in mine) else q["b"]))
    return out


def plan(sides_, windows, played, spells, asked_spans):
    """{name: LazyFrame} of everything `analyse` prints of the sides' rows. `sides_`: the logs, then the keys; `windows` of `compared`; `played`
    [(s, from, to)]: the seconds of a log its keys played; `asked_spans` [(q, s, from, to)]: the seconds of a side a tally `q` of the harmful abilities counts."""
    int_, float_, str_ = pl.Int64, pl.Float64, pl.String
    n_logs = sum(s["log"] for s in sides_)
    keys = key_frames(sides_[n_logs:])
    every = {}
    for name, shape in SIDE_ROWS.items():
        of_logs = [sides_[i]["rows"][name].with_columns(s=lit(i, int_)).select("s", *shape) for i in range(n_logs)]
        every[name] = pl.concat([*of_logs, keys[name].with_columns(s=col("k") + n_logs).select("s", *shape)]).pipe(shared)
    name_of = named(spells)
    M = pl.LazyFrame([(i, j, g, m["spec"], s["tank"], i < n_logs) for i, s in enumerate(sides_) for j, (g, m) in enumerate(s["members"].items())],
                     schema=dict(s=int_, midx=int_, member=int_, spec=str_, tank=int_, log=pl.Boolean), orient="row")
    fd = pl.LazyFrame({"s": range(len(sides_)), "died": [first_death(s) for s in sides_]}, schema=dict(s=int_, died=float_))
    dead = pl.LazyFrame([(i, g, float(a), float(b)) for i, s in enumerate(sides_) for g, v in s["dead"].items() for a, b in v],
                        schema=dict(s=int_, member=int_, a=float_, b=float_), orient="row")

    # one press: a name again within SAME_S, or from another feature within ROWS_S, is the same press. The source of a logged movement ability is its
    # spell id: a Charge is two spells
    raw = (every["raw"].join(M.select("s", "member", "midx", "spec", "log"), on=["s", "member"]).with_columns(name=name_of("spell"))
           .with_columns(source=when(col("log") & col("name").is_in(list(MOVES))).then(col("spell").cast(str_)).otherwise("source")))
    presses = walk(raw.select("s", "midx", "member", "spec", "log", "t", "name", "source", "grp", "rank", "nth", "id"), ["s", "midx", "name"], ["t", "grp", "rank", "nth", "id"],
                   lambda prev: col("t") - prev("t") >= ROWS_S,
                   lambda last: ~((col("t") - last("t") < SAME_S) | (col("source") != last("source")) & (col("t") - last("t") < ROWS_S)), ("t", "source"))
    # `pidx`: a press's place among its member's; `g`: its place among all, side by side and member by member
    presses = (presses.sort("s", "midx", "t", "grp", "rank", "nth", "id").with_columns(pidx=pl.int_range(pl.len()).over("s", "midx"))
               .with_columns(g=col("s") * 1_000_000_000 + col("midx") * 10_000_000 + col("pidx"))
               .select("s", "midx", "member", "spec", "log", "t", "name", "pidx", "g").pipe(shared))
    counts = presses.group_by("log", "spec", "name").agg(n=pl.len(), g=col("g").min()).pipe(shared)
    cast_by_both = counts.filter("log").join(counts.filter(~col("log")), on=["spec", "name"], how="semi").select("spec", "name").pipe(shared)
    track = every["track"].sort("t", "s", "member").pipe(shared)
    out = {"counts": counts.sort("g").select("log", "spec", "name", "n")}
    out["measure"], out["moves"] = measured(windows, M, presses, cast_by_both, dead, track)

    # the logs' casts of a use are their clicks; ours take the name another use of the same creature gives
    clicked = presses.filter(col("log"), col("name").is_in(list(CLICKS))).select("s", "t", "member", what="name", kind=col("name").replace_strict(CLICKS, default=None, return_dtype=str_))
    used = every["clicks"]
    called = used.filter(col("what").is_not_null()).group_by("entry").agg(called=col("what").sort_by("s", "seq").last())
    ours = (used.join(called, on="entry", how="left", nulls_equal=True).with_columns(what=pl.coalesce("called", pl.format("entry {}", col("entry").cast(str_).fill_null("None"))))
            .with_columns(kind=when("boon").then(lit("incense")).when(col("what").str.contains("Offering", literal=True)).then(lit("offering")).otherwise(lit("gather")))
            .select("s", "t", "member", "what", "kind"))
    clicks = pl.concat([clicked, ours]).sort("s", "t", "member", "what", "kind").with_row_index("c").with_columns(col("c").cast(int_)).pipe(shared)
    out["clicks"] = clicks.sort("c")

    # beside each click: whether another member is dead, its casts around the second and its place beside the tank's
    others = clicks.select("c", "s", "t", by="member").join(M.select("s", "member", "midx", "tank"), on="s").filter(col("member") != col("by")).pipe(shared)
    gone = others.join(dead, on=["s", "member"]).filter(col("a") <= col("t"), col("t") < col("b")).select("c", "member").unique().with_columns(dead=lit(True))
    done = (others.join(presses.select("s", "member", at="t"), on=["s", "member"]).filter((col("at") - col("t")).abs() <= BESIDE_S)
            .group_by("c", "member").agg(casts=pl.len()))
    mine = near(others, track.select("s", "member", "t", "x", "y"), ["s", "member"], BESIDE_S, dict(x="x", y="y")).rename({"found": "has"})
    both = near(mine, track.select("s", "t", "x", "y", tank="member"), ["s", "tank"], BESIDE_S, dict(x="tx", y="ty"))
    out["beside"] = (both.join(gone, on=["c", "member"], how="left").join(done, on=["c", "member"], how="left")
                     .with_columns(col("casts").fill_null(0), col("dead").fill_null(False), placed=col("has") & col("found") & (col("member") != col("tank")))
                     .sort("c", "midx").select("c", "member", "dead", "casts", "placed", "x", "y", "tx", "ty"))
    out["asked"] = every["asked"].group_by("s", "what", "why").agg(n=pl.len(), first=col("seq").min()).sort("s", "first").select("s", "what", "why", "n")
    out["held"] = (every["auras"].join(M.select("s", "member", "spec"), on=["s", "member"]).with_columns(name=name_of("spell")).select("s", "member", "spec", "name").unique()
                   .group_by("spec", "name").agg(n=pl.len()))

    # what a creature's abilities are
    strikes = pl.concat([every[n].select("spell") for n in ("hits", "enemy", "stops", "applied")]).unique()
    ids = strikes.filter(col("spell") != 0, ~col("spell").is_in(list(MELEE))).with_columns(name=name_of("spell")).select("name", "spell").pipe(shared)
    out["ids"] = ids
    applied = every["applied"].filter(col("spell") != 0).with_columns(name=name_of("spell"))
    out["applied"] = applied.group_by("name").agg(dtype=col("dtype").sort_by("s", "seq").last())
    out["stopped"] = every["stops"].filter(col("spell") != 0).select(name=name_of("spell")).unique()
    struck = pl.concat([every["hits"].select("spell"), every["applied"].filter(col("spell") != 0).select("spell"), every["enemy"].filter(col("target") != 0).select("spell")])
    struck = struck.unique().select(name=name_of("spell")).unique().pipe(shared)
    out["struck"] = struck

    # landings: hits closer than STAY_S are one landing, which begins with the creature's cast up to CAST_LEAD_S before the first; an ability that deals
    # no damage lands with its aura or its cast on a member
    part = ["s", "name", "member"]
    hits = every["hits"].join(ids, on="spell")
    hits = (hits.with_columns(new=(col("t") - col("t").shift(1).over(part, order_by="t") > STAY_S).fill_null(True)).with_columns(run=col("new").cum_sum().over(part, order_by="t"))
            .group_by(*part, "run").agg(a=col("t").min(), b=col("t").max()).pipe(shared))
    enemy = every["enemy"].join(ids, on="spell").pipe(shared)
    cast = enemy.filter(~col("begin")).select("s", "name", cast="t", a="t").sort("a", "s", "name")
    led = (hits.sort("a", "s", "name", "member").join_asof(cast, on="a", by=["s", "name"], strategy="backward", check_sortedness=False)
           .select("s", "name", "member", begin=when(col("a") - col("cast") <= CAST_LEAD_S).then("cast").otherwise("a"), end="b"))
    had = hits.select("s", "name").unique()
    aura = every["applied"].join(ids, on="spell").join(had, on=["s", "name"], how="anti").select("s", "name", "member", begin="t", end="t")
    aimed = (enemy.filter(~col("begin"), col("target") != 0).join(had, on=["s", "name"], how="anti").join(aura, on=["s", "name"], how="anti")
             .select("s", "name", member="target", begin="t", end="t"))
    landed = pl.concat([led, aura, aimed]).sort("s", "name", "begin", "member", "end").with_row_index("lid").pipe(shared)
    spans = pl.LazyFrame(asked_spans, schema=dict(q=int_, s=int_, a=float_, b=float_), orient="row")
    of_q = landed.join(spans, on="s").filter(col("a") <= col("begin"), col("begin") < col("b")).unique(["q", "lid"])
    out["held_s"] = of_q.group_by("q", "name").agg(n=pl.len(), held=median(col("end") - col("begin")))

    # every begun cast of an ability, what interrupts it within STOP_S and before the caster's next, and whether it is completed
    who = ["s", "name", "caster"]
    begun = (enemy.filter("begin").with_columns(following=col("t").shift(-1).over(who, order_by="seq"), first=col("seq").min().over(who))
             .with_columns(until=pl.min_horizontal(col("following").fill_null(float("inf")), col("t") + STOP_S)).sort("t", "s", "seq"))
    stops = every["stops"].join(ids, on="spell").sort("t", "kick", "who", "s", "name", "caster").select("s", "name", "caster", "t", stop="t", kick="kick", by="who")
    ends = enemy.filter(~col("begin")).select("s", "name", "caster", "t", ended="t").sort("t", "s", "name", "caster")
    begun = (begun.join_asof(stops, on="t", by=who, strategy="forward", check_sortedness=False)
             .join_asof(ends, on="t", by=who, strategy="forward", check_sortedness=False))
    stopped = (col("stop") < col("until")).fill_null(False)
    begun = (begun.join(M.select("s", by="member", who_spec="spec"), on=["s", "by"], how="left")
             .with_columns(stopped=stopped, secs=when(stopped).then(col("stop") - col("t")), completed=~stopped & (col("ended") < col("until")).fill_null(False),
                           answer=when(stopped).then(pl.format("{} ({})", name_of("kick").fill_null("None"), col("who_spec").fill_null("-")))))
    of_q = (begun.join(spans, on="s").filter(col("a") <= col("t"), col("t") < col("b")).unique(["q", "s", "seq", "name"])
            .sort("q", "s", "t", "first", "seq", "name").with_row_index("pos").pipe(shared))
    out["casts_n"] = of_q.group_by("q", "name").agg(n=pl.len(), stopped=col("stopped").sum(), seconds=median(col("secs")), completed=col("completed").sum())
    out["answers"] = (of_q.filter("stopped").group_by("q", "name", "answer").agg(n=pl.len(), pos=col("pos").min())
                      .sort(["q", "name", "n", "pos"], descending=[False, False, True, False]))

    # what a member casts in the AFTER_S s after an ability lands on the party, the landings within AFTER_S of the last left out
    apart = walk(landed.select("s", "name", start="begin").join(struck.filter(col("name") != "Melee"), on="name", how="semi"), ["s", "name"], ["start"],
                 lambda prev: col("start") > prev("start") + AFTER_S, lambda last: col("start") > last("start") + AFTER_S, ("start",))
    flag = when(col("s") < n_logs).then(lit("log")).when(col("start") < col("died")).then(lit("ours")).otherwise(lit("after"))
    there = apart.join(fd, on="s").with_columns(flag=flag).join(M.select("s", "member", "spec"), on="s")
    down = there.join(dead, on=["s", "member"]).filter(col("a") <= col("start"), col("start") < col("b")).select("s", "name", "member", "start")
    there = there.join(down, on=["s", "name", "member", "start"], how="anti").pipe(shared)
    out["windows"] = there.group_by("flag", "name", "spec").agg(windows=pl.len())
    after = (there.join_where(presses.select(ps="s", pm="member", midx="midx", pidx="pidx", g="g", t="t", spell="name"), col("s") == col("ps"), col("member") == col("pm"),
                              col("t") >= col("start"), col("t") <= col("start") + AFTER_S + 1)
             .with_columns(delta=col("t") - col("start")).filter(col("delta") <= AFTER_S)
             .group_by("flag", "name", "g").agg(spec=col("spec").min(), spell=col("spell").min(), delta=col("delta").sort_by("start").last()))
    out["after"] = after.group_by("flag", "name", "spec", "spell").agg(n=pl.len(), at=median(col("delta")), g=col("g").min())
    out["usual"] = presses.filter(col("log"), col("t") >= 0).group_by("spec", "name").agg(n=pl.len())

    # every press of the logs: in the phases our keys played, and together with another of its member
    near_one = lambda k: (col("t").shift(k).over("s", "midx", order_by="pidx") - col("t")).abs() <= WITH_S  # noqa: E731
    phased = pl.LazyFrame(played, schema=dict(s=int_, a=float_, b=float_), orient="row")
    of_logs = presses.filter("log").with_columns(together=(near_one(1).fill_null(False) | near_one(-1).fill_null(False)))
    in_spans = of_logs.join(phased, on="s").filter(col("a") <= col("t"), col("t") < col("b")).select("s", "midx", "pidx").unique().with_columns(played=lit(True))
    of_logs = of_logs.join(in_spans, on=["s", "midx", "pidx"], how="left").pipe(shared)
    out["never"] = of_logs.group_by("spec", "name").agg(played=col("played").fill_null(False).sum(), together=col("together").sum())
    out["casters"] = of_logs.select("spec", "name").unique().group_by("name").agg(specs=pl.len())
    return out


def mechanic_rows(route, log, keys, facts, q, tallies, minutes):
    """Every harmful ability of a creature on members, and every cast that is interrupted, in the log and in a route's keys: ours before the
    party's first death and after it. `q`: the tallies (number, sides counted) of the log, of ours and of ours after a death."""
    casts, held, answers = tallies
    out = []

    def tally(at, name, kind):
        q_, n_sides = at
        if kind == "interruptible":
            got = casts.get((q_, name))
            if not got:
                return None
            n = got["n"]
            return dict(n=n, per_side=n / n_sides, held=None, answered=got["stopped"] / n, seconds=got["seconds"], completed=got["completed"] / n, answers=answers.get((q_, name), {}))
        got = held.get((q_, name))
        if not got:
            return None
        return dict(n=got["n"], per_side=got["n"] / n_sides, held=got["held"], answered=0 / got["n"], seconds=None, completed=0 / got["n"], answers={})
    for name in sorted(facts.ids):
        for kind, detail in facts.kinds(name).items():
            theirs, ours = tally(q[0], name, kind), tally(q[1], name, kind)
            after = tally(q[2], name, kind) if q[2] else None
            if theirs or ours or after:
                out.append(dict(route=route, log_label=log["label"], ability=name, ids=sorted(facts.ids[name]), kind=kind, detail=detail, log=theirs, ours=ours, after=after,
                                log_min=minutes[0], ours_min=minutes[1], keys=len(keys)))
    return out


def unanswered(found):
    """The rows of `responses` ours do at under half the logs' rate, in enough windows of ours to tell."""
    return [x for x in found if x["ours_windows"] >= MIN_CASTS and x["ours_rate"] < x["log_rate"] / 2]


def responses(logs, facts, got):
    """What the logged members of a specialization cast after an ability landed on the party, by no list of spells: each spell that comes LIFT times its
    usual rate in the AFTER_S seconds after, with ours beside it, over every log and key. `ours_n` counts the windows before the first death."""
    seconds = Counter()
    for side in logs:
        for g, m in side["members"].items():
            seconds[m["spec"]] += side["end"] - union(side["dead"].get(g, []), 0, side["end"])
    usual = {(spec, spell): n / seconds[spec] for spec, spell, n in got["usual"].iter_rows() if seconds[spec]}
    specs = Counter(spell for _, spell in usual)
    windows = {(flag, name, spec): n for flag, name, spec, n in got["windows"].iter_rows()}
    after, order = {}, defaultdict(list)
    for r in got["after"].iter_rows(named=True):
        after[r["flag"], r["name"], r["spec"], r["spell"]] = r
        if r["flag"] == "log":
            order[r["name"]].append(r)
    out = []
    for name in sorted(facts.struck & set(facts.ids) - {"Melee"}):
        for r in sorted(order.get(name, ()), key=lambda r: r["g"]):
            spec, spell, n, at = r["spec"], r["spell"], r["n"], r["at"]
            log_windows = windows.get(("log", name, spec), 0)
            due = usual.get((spec, spell), 0) * log_windows * AFTER_S
            if spell in CLICKS or n < MIN_CASTS or log_windows < MIN_CASTS or not due or n / due < LIFT:
                continue
            mine, late = after.get(("ours", name, spec, spell)), after.get(("after", name, spec, spell))
            ours_n, ours = windows.get(("ours", name, spec), 0), mine["n"] if mine else 0
            out.append(dict(ability=name, kind=", ".join(facts.kinds(name)) or "hit", spec=spec, spell=spell, specs=specs[spell], log_windows=log_windows, log_casts=n, by_chance=due, lift=n / due,
                            log_at=at, log_rate=10 * n / log_windows, ours_windows=ours_n, ours_casts=ours, ours_at=mine["at"] if mine else None,
                            ours_rate=10 * ours / ours_n if ours_n else None, after_windows=windows.get(("after", name, spec), 0), after_casts=late["n"] if late else 0))
    return sorted(out, key=lambda x: (-(x["log_rate"] - (x["ours_rate"] or 0)), x["ability"], x["spell"]))


def click_rows(side, clicks, beside_, until=float("inf")):
    out = []
    for r in clicks:
        if r["t"] > until:
            continue
        said = []
        for x in beside_.get(r["c"], ()):
            spec = side["members"][x["member"]]["spec"]
            if x["dead"]:
                said.append(f"{spec} dead")
                continue
            yd = f", {((x['x'] - x['tx']) ** 2 + (x['y'] - x['ty']) ** 2) ** .5:.0f} yd" if x["placed"] else ""
            said.append(f"{spec} {x['casts']} casts{yd}")
        out.append(dict(side="log" if side["log"] else "ours", label=side["label"], t=r["t"], spec=side["members"][r["member"]]["spec"], what=r["what"], kind=r["kind"],
                        phase=phase_at(side, r["t"]), others="; ".join(said)))
    return out


def never_cast(specs_of, got, held):
    """Every spell the logged members of a specialization cast and ours never do, by any feature's rows: its casts in the whole logs and in the phases our
    keys played; what speaks for a proc or an item's effect is beside it: the share of its casts made together with another, and how many specializations cast it."""
    seen = {(spec, name): (played, together) for spec, name, played, together in got["never"].iter_rows()}
    casters = dict(got["casters"].iter_rows())
    out = [dict(spec=spec, spell=n, casts=c, played=seen[spec, n][0], together=seen[spec, n][1] / c, specs=casters[n], aura_keys=held[spec][n])
           for spec, (only, _) in specs_of.items() for n, c in only.items()]
    return sorted(out, key=lambda x: (-x["played"], -x["casts"], x["spec"], x["spell"]))


def analyse(pairs, notes=(), spells=None, dispel_types=None):
    """The whole result as one dictionary of plain values, from the sides of `log_side` and `key_side`."""
    logs, keys = list({id(b): b for _, b in pairs}.values()), [a for a, _ in pairs]
    spells = spells or MC.Spells(extra={int(i): n for s in logs for i, n in s["names"].items()})
    dispel_types = dispel_table(spells) if dispel_types is None else dispel_types
    every = [*logs, *keys]
    number = {id(s): i for i, s in enumerate(every)}
    compared_, windows = compared(pairs, number)
    played = [(i, float(a), float(b)) for i, log in enumerate(logs) for a, b in log_spans(log, [k for k, x in pairs if x is log])]
    routes = defaultdict(list)
    for key, log in pairs:
        routes[key["route"], log["label"]].append((key, log))

    # the tallies of the harmful abilities of each route: the log's, ours before the party's first death, ours after it
    asked_spans, tallied = [], []

    def ask(q, sides_):
        asked_spans.extend((q, number[id(s)], float(a), float(b)) for s, spans in sides_ for a, b in spans)
        return q, len(sides_)
    for i, ((route, _), v) in enumerate(sorted(routes.items())):
        log, ks = v[0][1], [k for k, _ in v]
        spans = log_spans(log, ks)
        clean = [(k, [(0, min(k["end"], first_death(k)))]) for k in ks]
        dead = [(k, [(first_death(k), k["end"])]) for k in ks if first_death(k) < k["end"]]
        q = ask(3 * i, [(log, spans)]), ask(3 * i + 1, clean), ask(3 * i + 2, dead) if dead else None
        tallied.append((route, log, ks, q, (sum(b - a for a, b in spans) / 60, sum(b - a for _, v in clean for a, b in v) / 60)))

    got = frames.results(plan(every, windows, played, spells, asked_spans))

    measures = got["measure"].to_dicts()
    moves = defaultdict(dict)
    for w, name, n in got["moves"].iter_rows():
        moves[w][name] = n
    rows = []
    for x, y, row in compared_:
        (ours_s, ours, ours_moves), (log_s, theirs, log_moves) = (rates(windows[w], measures[w], moves.get(w, {})) for w in (x, y))
        rows.append(dict(row, ours_s=ours_s, log_s=log_s, ours=ours, log=theirs, ours_moves=ours_moves, log_moves=log_moves))
    middle, events = medians(rows), event_rows(pairs)

    ids = defaultdict(set)
    for name, spell in got["ids"].iter_rows():
        ids[name].add(spell)
    facts = Facts(spells, ids, dict(got["applied"].iter_rows()), set(got["stopped"].to_series()), set(got["struck"].to_series()), dispel_types)
    casts = {(r["q"], r["name"]): r for r in got["casts_n"].iter_rows(named=True)}
    held_s = {(r["q"], r["name"]): r for r in got["held_s"].iter_rows(named=True)}
    answers = defaultdict(dict)
    for q, name, answer, n, _ in got["answers"].iter_rows():
        answers[q, name][answer] = n
    mechanics = [m for route, log, ks, q, minutes in tallied for m in mechanic_rows(route, log, ks, facts, q, (casts, held_s, answers), minutes)]
    found = responses(logs, facts, got)

    clicked, beside_ = defaultdict(list), defaultdict(list)
    for r in got["clicks"].iter_rows(named=True):
        clicked[r["s"]].append(r)
    for r in got["beside"].iter_rows(named=True):
        beside_[r["c"]].append(r)
    for s, side in enumerate(every):
        side["clicks"] = [(r["t"], r["member"], r["what"], r["kind"]) for r in clicked.get(s, ())]
    shown = lambda side, until=float("inf"): click_rows(side, clicked.get(number[id(side)], ()), beside_, until)  # noqa: E731
    clicks = {f"{route} / log {label}": shown(v[0][1], max(k["end"] for k, _ in v)) + [r for k, _ in v for r in shown(k)] for (route, label), v in sorted(routes.items())}

    held = defaultdict(Counter)
    for spec, name, n in got["held"].iter_rows():
        held[spec][name] += n
    count = {True: defaultdict(Counter), False: defaultdict(Counter)}
    for log, spec, name, n in got["counts"].iter_rows():
        count[log][spec][name] = n
    specs_of = {}      # {spec: ({name: casts} of the logs alone, {name: casts} of ours alone)}
    for spec in set(count[True]) & set(count[False]):
        a, b = count[True][spec], count[False][spec]
        specs_of[spec] = Counter({n: c for n, c in a.items() if n not in b and n not in CLICKS}), Counter({n: c for n, c in b.items() if n not in a})
    only_ours = [dict(spec=spec, spell=n, casts=c) for spec, (_, b) in sorted(specs_of.items()) for n, c in b.most_common()]
    counts = click_counts(pairs)
    orders = Counter()
    for s, what, why, n in got["asked"].iter_rows():
        orders[every[s]["route"], what, why] += n
    unpaired = sorted({f"{k['label']}: {m['spec']}" for k, log in pairs for g, m in k["members"].items() if g not in {x[0] for x in pair_members(k, log)}})
    return dict(pairs=[dict(key=k["label"], route=k["route"], level=k["level"], log=log["label"], end=k["end"], first_death=None if first_death(k) == float("inf") else first_death(k))
                       for k, log in pairs], clocks=[c for s in logs if (c := s["clock"])], ranked=ranked(middle, events, mechanics, unanswered(found), counts, len(keys)), events=events, medians=middle, keys=rows,
                clicks=clicks, click_counts=counts, orders_not_done=[dict(route=r, order=w, reason=y, n=n) for (r, w, y), n in orders.most_common()], mechanics=mechanics, responses=found, missing=unanswered(found),
                never_cast=never_cast(specs_of, got, held), only_ours=only_ours, notes=[*notes, *(n for s in every for n in s["notes"]), *([f"members without their specialization in the log: {', '.join(unpaired)}"] if unpaired else [])])


# ---------------------------------------------------------------- the ranking

def ranked(rows, events, mechanics, missing, clicks, n_keys):
    """The differences by member seconds of one key, the largest first. Every kind of difference is put in that one unit: idle seconds as they are; a
    distance as the share of the phase it makes at DISTANCE_YD; a movement ability, an interrupt or an answer ours do not give as MOVE_WORTH_S; an event of
    the clock by how much longer the part before it is."""
    out = []

    def add(score, route, where, who, what, log, ours, keys):
        if score >= 1:
            out.append(dict(score=round(score, 1), route=route, where=where, who=who, what=what, log=log, ours=ours, keys=keys))
    for r in rows:
        if r["after_death"]:
            continue
        a, b, s, base = r["log"], r["ours"], r["ours_s"], (r["route"], f"{r['place']}: {r['part']}", r["spec"])
        add(abs(b["idle"] - a["idle"]) / 60 * s, *base, "seconds without a cast, per minute", a["idle"], b["idle"], r["keys"])
        add(abs(b["moves"] - a["moves"]) / 60 * s * MOVE_WORTH_S, *base, "movement abilities, per minute", a["moves"], b["moves"], r["keys"])
        if a["distance"] is not None and b["distance"] is not None:
            add(min(abs(b["distance"] - a["distance"]) / DISTANCE_YD, 1) * s, *base, "yards to the tank", a["distance"], b["distance"], r["keys"])
    last = {}
    for e in events:
        ours, before = MC.med(e["ours"].values()), last.get((e["route"], e["log_label"]))
        if ours is None:
            continue
        if before:
            both = [(e["ours"][k] - before["ours"][k]) for k in e["ours"] if k in before["ours"]]
            if both:
                add(abs(MC.med(both) - (e["log"] - before["log"])), e["route"], e["place"], "party", f"seconds from {before['place']} {before['event']} to {e['event']}",
                    e["log"] - before["log"], MC.med(both), len(both))
        elif e["clock"]:
            add(abs(ours - e["log"]), e["route"], e["place"], "party", f"second of the {e['event']}", e["log"], ours, len(e["ours"]))
        last[e["route"], e["log_label"]] = e
    for m in mechanics:
        a, b = m["log"], m["ours"]
        if not a or not b:
            continue
        n = b["per_side"]
        if m["kind"] == "interruptible":
            add(abs(b["completed"] - a["completed"]) * n * MOVE_WORTH_S, m["route"], m["ability"], "party", "share of casts completed", a["completed"], b["completed"], m["keys"])
        elif m["kind"] != "interruptible":
            add(abs(b["held"] - a["held"]) * n, m["route"], m["ability"], "party", f"seconds under the {m['kind']}", a["held"], b["held"], m["keys"])
    for x in missing:
        add((x["log_rate"] - x["ours_rate"]) / 10 * x["ours_windows"] / n_keys * MOVE_WORTH_S, "all", x["ability"], x["spec"],
            f"{x['spell']} in the {AFTER_S} s after, in 10 windows ({x['log_casts']} casts in {x['log_windows']}, {x['ours_casts']} in {x['ours_windows']})", x["log_rate"], x["ours_rate"], n_keys)
    for route, kind, log, ours, keys in clicks:
        add(abs(ours - log) * MOVE_WORTH_S, route, "clicks", "party", f"{kind} clicks to the same second", log, ours, keys)
    return sorted(out, key=lambda x: (-x["score"], x["route"], x["where"], x["who"]))


def click_counts(pairs):
    """[(route, kind, clicks of the log, median of ours, keys)], each key against the log to the key's own first death or
    end, a key staged at a later place against the places it played."""
    by = defaultdict(list)
    for key, log in pairs:
        until, spans = min(key["end"], first_death(key)), log_spans(log, [key])
        of_log = [k for t, _, _, k in log["clicks"] if (any(a <= t < b for a, b in spans) if is_staged(key, log) else t <= until)]
        for kind in ("offering", "incense"):
            by[key["route"], kind].append((of_log.count(kind), sum(k == kind and t <= until for t, _, _, k in key["clicks"])))
    return [(route, kind, MC.med([a for a, _ in v]), MC.med([b for _, b in v]), len(v)) for (route, kind), v in by.items() if any(map(any, v))]


# ---------------------------------------------------------------- which log, and the whole

SHARED = ("frames", "sides", "byplace", "align", "swings", "timeline", "gathers", "phases", "pergather", "kills", "stretch", "topped", "taken", "castclock")   # the modules that hold `MC`


def load_run():
    """mplus-run as a module: its choice of the log a key is compared with."""
    if "mplus_run_for_timeline" in sys.modules:
        return sys.modules["mplus_run_for_timeline"]
    loader = importlib.machinery.SourceFileLoader("mplus_run_for_timeline", str(RUN_DIR / "mplus-run"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_run_for_timeline", loader))
    kept = sys.modules.get("mplus_compare")
    sys.modules["mplus_run_for_timeline"] = mod
    # mplus-run loads its own copy of mplus-compare, which points the shared modules at itself: they stay with this one
    shared = {m: m.MC for name in SHARED if (m := sys.modules.get(name))}
    loader.exec_module(mod)
    for m, mc in shared.items():
        m.MC = mc
    if kept:
        sys.modules["mplus_compare"] = kept
    else:
        sys.modules.pop("mplus_compare", None)
    return mod


def data_file(keys, name):
    folder = Path(os.environ.get("MPLUS_RUN_DUNGEONS") or RUN_DIR / "dungeons")
    found = [p for p in sorted(folder.glob("*.toml")) if (p.stem == name if name else places.Layout(p).mode in {k.challenge_mode for k in keys})]
    if not found:
        raise MC.Fail(f"no dungeon data file under {folder} for {name or 'these keys'}")
    return found[0]


def collect(specs, ref=None, dungeon=None, party=None, level=None, cache=None, readers=None):
    """(pairs [(key, log)], notes): every key of the archives beside its log, as `key_side` and `log_side` have them. `readers`: a (read_key, read_log)
    that reads its rows itself, one process a key."""
    cache, found, notes = str(cache or MC.runtime_root() / "cache" / "warcraftlogs"), [], []
    for spec in specs:
        try:
            db = arc.Archive(spec, MC.runtime_root())
        except (arc.ArchiveError, RuntimeError) as e:
            raise MC.Fail(str(e))
        found += [(db, k) for k in db.keys(MC.SPEC_NAMES) if (not party or k.label in party) and (not level or k.level == level)]
    if not found:
        raise MC.Fail("no keystone of the archives matches")
    layout = data_file([k for _, k in found], dungeon)
    dun = load_run().Dungeon(layout)
    found = [(db, k) for db, k in found if k.challenge_mode == dun.mode]
    many = len({db.label for db, _ in found}) > 1
    unread, logs = {}, {}
    specs_of = lambda k: [m["spec"] for m in k.members.values()]  # noqa: E731
    label = lambda db, k: f"{db.label} {k.label}" if many else k.label  # noqa: E731

    def chosen(k):
        if ref:
            return ref
        got = dun.log_beside(k.route, k.level, specs_of(k), unread)
        return got["log"] if got else None

    def read_logs(read):
        while want := {c for _, k in found if (c := chosen(k))} - set(logs):
            for run, got in {run: read(run) for run in sorted(want)}.items():
                try:
                    logs[run] = got()
                except MC.Fail as e:
                    if ref:
                        raise
                    unread[run] = str(e)
                    notes.append(f"log {run} is not read: {e}")

    def deferred(read, *args):
        try:
            value = read(*args)
        except MC.Fail as e:
            error = e

            def fail():
                raise error
            return fail
        return lambda: value
    MC.WclCache(cache)      # the index of the cache is written once, before processes read it
    if readers:
        key_reader, log_reader = readers
        with ProcessPoolExecutor(os.cpu_count() or 4, mp_context=multiprocessing.get_context("fork")) as pool:
            jobs = [pool.submit(key_reader, str(db.path), k.run, k.instance, str(layout), label(db, k)) for db, k in found]
            read_logs(lambda run: pool.submit(log_reader, run, str(layout), cache).result)
            sides_ = [j.result() for j in jobs]
    else:
        read_logs(lambda run: deferred(log_side, run, str(layout), cache))
        route_layout, ours = places.Layout(Path(layout)), {}
        sides_ = [key_side(db, ours.get(db.path) or ours.setdefault(db.path, MC.Ours(str(db.path))), k, rows, route_layout, label(db, k))
                  for (db, k), rows in zip(found, arc.read_keys([(db, k, None) for db, k in found]))]
    pairs = [(s, logs[c]) for s, (_, k) in zip(sides_, found) if (c := chosen(k))]
    if not pairs:
        raise MC.Fail("no stored log to compare these keys with: " + "; ".join(notes or ["mplus-ref list"]))
    notes += [f"key {s['label']}: no stored log" for s, (_, k) in zip(sides_, found) if not chosen(k)]
    for (_, k), s in zip(found, sides_):
        own = dun.own_log(k.route)
        if not ref and own != chosen(k):
            notes.append(f"key {s['label']} (route {k.route}): route's own log {own or 'none'}; compared with {chosen(k)}, the choice of mplus-run report")
    return pairs, notes


# ---------------------------------------------------------------- the report

def counted(by, n=3, digits=0):
    return ", ".join(f"{name} {c:.{digits}f}" for name, c in list(by.items())[:n]) or "-"


def two(a, b, d=0):
    f = lambda x: "-" if x is None else f"{x:.{d}f}"  # noqa: E731
    return f"{f(a)} / {f(b)}"


def member_table(rows):
    cols = ["phase", "member", "keys", "s", "yd to the tank", f"% over {FAR_YD} yd", "yd moved/min", "s without a cast/min", "casts/min", "lowest health %", "movement abilities"]
    pct = lambda x: None if x is None else 100 * x  # noqa: E731
    out = []
    for r in rows:
        a, b = r["log"], r["ours"]
        out.append([f"{r['place']}: {r['part']}", r["spec"], r.get("keys", r.get("key")), two(r["log_s"], r["ours_s"]), two(a["distance"], b["distance"]), two(pct(a["far"]), pct(b["far"])),
                    two(a["yards"], b["yards"]), two(a["idle"], b["idle"], 1), two(a["casts"], b["casts"], 1), two(a["health"], b["health"]),
                    f"{counted(r['log_moves'], digits=1)} / {counted(r['ours_moves'], digits=1)}"])
    return cols, out


def sections(doc, top=30, per_key=True):
    S, out = MC.Section, []
    s = S("ranked", "The largest differences")
    s.sources.append("member seconds of one key: idle seconds as they are; yards to the tank as the share of the phase they make at "
                     f"{DISTANCE_YD} yd; a movement ability, an interrupt or an answer as {MOVE_WORTH_S} s; the clock by the longer or shorter part. Median of a route's keys before "
                     "the party's first death; both directions are listed")
    d = lambda x: f"{x:.2f}" if isinstance(x, float) and abs(x) < 1 else f"{x:.1f}"  # noqa: E731
    s.table(f"The {min(top, len(doc['ranked']))} largest of {len(doc['ranked'])}", ["#", "member s", "route", "where", "who", "what", "log", "ours", "keys"],
            [[i, r["score"], r["route"], r["where"], r["who"], r["what"], d(r["log"]), d(r["ours"]), r["keys"]] for i, r in enumerate(doc["ranked"][:top], 1)])
    s.table("The keys", ["key", "route", "level", "log", "read to s", "first death s"], [[p["key"], p["route"], p["level"], p["log"], round(p["end"]), p["first_death"]] for p in doc["pairs"]])
    s.notes += doc["notes"]
    out.append(s)
    each = lambda by: " ".join(f"{k}:{t:.0f}" for k, t in sorted(by.items())) or "-"  # noqa: E731
    s = S("phases", "Phases by event: log / ours")
    s.sources.append(f"draw: a gather's begin; stand: its stand; kill: its end; {route_phases.RULE}")
    s.table("Seconds of the key", ["route", "place", "event", "log", "ours, median", "keys", "each key", "after a death"],
            [[e["route"], e["place"], e["event"], round(e["log"]), round(MC.med(e["ours"].values())) if e["ours"] else None, len(e["ours"]), each(e["ours"]), each(e["after_death"])]
             for e in doc["events"]])
    out.append(s)
    s = S("members", "Members by phase: log / ours")
    s.sources.append(f"places at casts on both sides; a second counts as without a cast from {CAST_S} s after the last one, over the spells both sides cast; "
                     "a phase our keys end early is compared with as many seconds of the log's; dead seconds left out")
    for route in sorted({r["route"] for r in doc["medians"]}):
        for after in (False, True):
            if rows := [r for r in doc["medians"] if r["route"] == route and r["after_death"] == after]:
                s.table(f"{route}, log {rows[0]['log_label']}: " + ("after the party's first death (the log's whole phase)" if after else "before the party's first death"), *member_table(rows))
    out.append(s)
    s = S("clicks", "Offerings and other clicks")
    s.table("Clicks to the same second (each key's first death or end), median", ["route", "kind", "log", "ours", "keys"], [list(x) for x in doc["click_counts"]])
    if doc["orders_not_done"]:
        s.table("Our orders not carried out", ["route", "order", "reason", "orders"], [[x["route"], x["order"], x["reason"], x["n"]] for x in doc["orders_not_done"]])
    for title, rows in doc["clicks"].items():
        s.table(title, ["side", "key", "second", "who", "what", "phase", f"the others within {BESIDE_S} s"],
                [[r["side"], r["label"], f"{r['t']:.0f}", r["spec"], r["what"], r["phase"], r["others"]] for r in rows])
    s.notes.append("a log holds a gathering only when it is a cast (Gather Berries), so gathers are not counted against each other")
    out.append(s)
    s = S("mechanics", "Harmful abilities: log / ours before the party's first death")
    s.sources.append(f"no list of spells is searched: a row is any spell of a logged member that comes at least {LIFT} times its usual rate of the whole key in the {AFTER_S} s after the ability landed on the "
                     f"party, from at least {MIN_CASTS} casts. A high ratio can be chance or the size of the pack that came with the ability: read it with its windows, its casts and the casts its usual rate "
                     "makes there; a spell many specializations cast is an item's or the place's effect")
    s.table("What the logged members cast after an ability landed and ours cast less than half as often", ["ability", "kind", "member", "spell", "specs of the logs that cast it", "log: casts / windows", "casts by the usual rate", "times usual",
            "log at s", "ours: casts / windows", "ours at s", "in 10 windows, log / ours", "ours after a death"],
            [[x["ability"], x["kind"], x["spec"], x["spell"], x["specs"], f"{x['log_casts']} / {x['log_windows']}", round(x["by_chance"], 1), round(x["lift"], 1), round(x["log_at"], 1),
              f"{x['ours_casts']} / {x['ours_windows']}", x["ours_at"] and round(x["ours_at"], 1), two(x["log_rate"], x["ours_rate"], 1), f"{x['after_casts']} / {x['after_windows']}"] for x in doc["missing"]])
    rest = [x for x in doc["responses"] if x not in doc["missing"]]
    s.notes.append(f"{len(rest)} further such rows are in report.json (`responses`): ours cast the spell about as often, or met the ability in fewer than {MIN_CASTS} windows")
    pct = lambda x, k: None if not x else 100 * x[k]  # noqa: E731
    get = lambda x, k: x[k] if x else None  # noqa: E731
    per_min = lambda m: two(m["log"] and m["log"]["n"] / m["log_min"], m["ours"] and m["ours"]["n"] / m["ours_min"], 1)  # noqa: E731
    s.table("Casts that are interrupted, by route", ["route", "cast", "begun/min", "interrupted %", "s to the interrupt", "completed %", "the log's interrupts", "ours", "ours after a death: n, interrupted %"],
            [[m["route"], m["ability"], per_min(m), two(pct(m["log"], "answered"), pct(m["ours"], "answered")), two(get(m["log"], "seconds"), get(m["ours"], "seconds"), 1),
              two(pct(m["log"], "completed"), pct(m["ours"], "completed")), counted(get(m["log"], "answers") or {}), counted(get(m["ours"], "answers") or {}),
              f"{m['after']['n']}, {100 * m['after']['answered']:.0f}" if m["after"] else "-"] for m in doc["mechanics"] if m["kind"] == "interruptible"])
    s.table("Landings on members, by route", ["route", "ability", "kind", "landings/min", "s from the landing to its last hit", "ours after a death: n, s"],
            [[m["route"], m["ability"], f"{m['kind']} {m['detail']}".strip(), per_min(m), two(get(m["log"], "held"), get(m["ours"], "held"), 1),
              f"{m['after']['n']}, {m['after']['held']:.1f}" if m["after"] else "-"] for m in doc["mechanics"] if m["kind"] != "interruptible"])
    out.append(s)
    s = S("never", "Abilities only one side casts")
    s.sources.append("over every feature's rows of ours, the movement abilities and orders among them, by name. These casts are left out of idle seconds and casts. A log's casts hold procs and item "
                     "effects: one made together with another cast, or by members of many specializations, is likely one. Where our members carried its aura, ours have it "
                     "without a row of the cast")
    s.table("What logged members cast and our members of the specialization never do", ["spec", "spell", "casts in the phases ours played", "in the whole logs", "% together with another cast",
            "specs that cast it", "keys of ours with its aura on the member"],
            [[x["spec"], x["spell"], x["played"], x["casts"], round(100 * x["together"]), x["specs"], x["aura_keys"]] for x in doc["never_cast"]])
    s.table("What only ours cast", ["spec", "spell", "casts"], [[x["spec"], x["spell"], x["casts"]] for x in doc["only_ours"]])
    out.append(s)
    if per_key:
        s = S("keys", "Members by phase, each key: log / ours")
        for after in (False, True):
            for route in sorted({r["route"] for r in doc["keys"]}):
                if rows := [r for r in doc["keys"] if r["route"] == route and r["after_death"] == after]:
                    cols, table = member_table(rows)
                    s.table(f"{route}: " + ("after the party's first death" if after else "before the party's first death"), [c if c != "keys" else "key" for c in cols], table)
        out.append(s)
    return out
