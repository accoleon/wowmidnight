"""`mplus-compare kills`: how long each creature of a dungeon lives, who damages it and the order a gather dies in, over whole keys, every
stored log of about the keys' level beside every key of ours.

Each side, a log or a key, is read into one plain dictionary (`read_log`, `read_key`), all in one plan; `counted` puts what was done
to each creature into it, from one plan over every side; `settle` gives every struck creature the second it appeared, and every number is
counted from those by one rule. What a member does to a creature is the damage it deals to it, whatever deals
it: area damage, cleave, pets (on their owner) and damage over time. The casts that name a creature are a column beside that and judge nothing.

A creature is in the fight from its first blow, dealt or taken (places.Side: a stretch of 20 s without one begins its life anew). A summoned
one appears earlier: at the log's summon event, else as its summoner's cast of the summoning spell ends. The spells that summon a creature
are read from the logs' summon events. An appearance read from neither is approximate and marked `~`; an entry with such a creature on either
side counts from the first blow on both, so that both read one clock.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
import statistics
from collections import Counter, defaultdict
from functools import partial
from pathlib import Path

import byplace
import frames
import phases
import polars as pl
import sides as readers
import timeline
from frames import shared, zero
from polars import col, lit

arc, places = byplace.arc, byplace.places
MC = None
AROUND = 2           # a log is read when its key level is this close to one of ours
SUMMON_S = 10        # a summoning cast belongs to a creature first struck at most this long after it
SAME_S = .3          # the rows of one moment lie this close together
TWIN_S = 3           # two logs of the same players whose lengths differ by less are one key
MIN_LIVES = 3        # a creature is ranked, and a specialization's damage on it compared, from so many killed ones on either side
LEAST = 2            # a gather of fewer creatures has no kill order
CRITTER = 1000       # a creature that dies of less damage is no part of a fight
SHORT_S = .5         # damage a second is not read from a shorter life
SPECS_SHOWN = 3
MELEE = (0, 1)
OVER = ("killed", "yielded")   # how a creature's fight ends for good in creature_combat
ROLES = ("tank", "dps", "healer")
AIMED = ("rotation", "heal", "cooldown", "kick", "item")      # the sources of the casts of ours that name a creature
# the frames a side brings to the plan
HIT = dict(t=pl.Float64, member=pl.Int64, creature=pl.String, amount=pl.Int64)
UNIT = dict(side=pl.Int64, creature=pl.String, first=pl.Float64, died=pl.Float64)
CAST = dict(entry=pl.Int64, spell=pl.Int64)
PLACE = dict(side=pl.Int64, n=pl.Int64, a=pl.Float64, b=pl.Float64)


# ---------------------------------------------------------------- reading a side

def lived(layout, fight, killed, ended):
    """[(creature, entry, the second it was first seen, the second it died)] of the creatures of a fight, in the order of the fight's.
    `killed`: {creature: s}; `ended`: the encounters won, whose boss is dead at its last blow when nothing says so."""
    boss = {c: e for e, c in layout.creature.items() if c}
    out = []
    for key, life in fight.life.items():
        entry = fight.entry[key]
        a, b = life[0][0] if entry in boss else life[-1][0], life[-1][1]
        out.append((key, entry, a, killed.get(key, b if boss.get(entry) in ended else None)))
    return out


def windows(side):
    """[(phase, from, to)] of the gather and boss phases a side began."""
    by_name = {x["name"]: x for x in side["read"]}
    return [(by_name[name], a, side["end"] if b is None else b) for name, a, b in phases.bounds(side["read"]) if by_name[name]["kind"] != "way"]


def by_place(side, dealt):
    """[{place, boss, dps, to_blow, to_stand, to_last, order, deaths, killed [(entry, s after the stand, creature)]}] of the gather and boss
    phases a side began. `dealt`: {phase's number: the damage on creatures in it}."""
    units, fight, deaths, out = side["units"], side["fight"], side["deaths"], []
    died = sorted(u["died"] for u in units.values() if u["died"] is not None)
    for n, (x, a, b) in enumerate(windows(side)):
        stand, keys = x["stand"], [k for k in x["keys"] if k in units]
        killed = [(units[k]["entry"], units[k]["died"] - stand, k) for k in keys if units[k]["died"] is not None] if stand is not None and len(keys) >= LEAST else []
        fought = sum(fight[int(a):int(b)])
        left = max((t for t in died if t < a), default=0.0)
        order = x.get("order")
        out.append(dict(place=x["name"], boss=x["kind"] == "boss", dps=dealt.get(n, 0) / fought if fought else None,
                        deaths=sum(a <= t < b for t in deaths), to_blow=a - left, to_stand=None if stand is None else stand - left,
                        to_last=None if x["end"] is None else x["end"] - a, order=None if order is None or stand is None else order - stand, killed=killed))
    return out


@functools.cache
def opened(selector, cache_dir):
    """A log by its name, one for all who read it."""
    return MC.resolve_ref(selector, MC.log_cache(cache_dir))


@functools.cache
def summons_of(r):
    """{creature: (s, spell, entry)} of the creatures other creatures summon, by the summon events of any cached page: a filtered one tells of
    those it holds."""
    (actors, _), out = r.master(), {}
    ours = lambda i: actors.get(i, {}).get("type") != "NPC" or actors[i].get("petOwner")  # noqa: E731
    for kind in ("Summons", "All"):
        for side in ("Enemies", "Friendlies"):
            for e in r.events(kind, side, extra_ok=True, check=False):
                if e["type"] == "summon" and not ours(e.get("sourceID")):
                    out[f"{e['targetID']}.{e.get('targetInstance', 0)}"] = (r.fs(e["timestamp"]), e.get("abilityGameID"), actors.get(e["targetID"], {}).get("gameID", 0))
    return out


def read_spells(selector, cache_dir):
    """{(creature entry, the spell that summons it)} of one log."""
    return {(entry, spell) for _, spell, entry in summons_of(opened(selector, cache_dir)).values()}


def read_log(selector, layout_path, cache_dir):
    layout, r = places.Layout(Path(layout_path)), opened(selector, cache_dir)
    players, (actors, abilities) = r.players(), r.master()
    try:
        rows, fight = yield from places.read_log_rows(MC, layout, r)
    except places.Fail as e:
        raise MC.Fail(str(e))
    killed = dict(fight.killed)
    second, creatures = frames.seconds(col("ts") - r.zero_ms), {i: a["gameID"] for i, a in actors.items() if i not in players and a.get("gameID")}
    npcs = pl.LazyFrame({"source": list(creatures), "entry": list(creatures.values())}, schema=dict(source=pl.Int64, entry=pl.Int64))
    event = dict(kind=("type", pl.String), ts=("timestamp", pl.Int64), target=("targetID", pl.Int64))
    enemy = (timeline.table(r, "Casts", "Enemies", event | dict(source=("sourceID", pl.Int64), spell=("abilityGameID", pl.Int64)))
             .filter(col("kind").is_in(["begincast", "cast"]), ~col("spell").is_in(list(MELEE)).fill_null(False)).join(npcs, on="source").sort("seq").select("kind", second, "entry", "spell"))
    died = [timeline.table(r, "Deaths", side, event | dict(instance=("targetInstance", pl.Int64)), check=False).filter(col("kind") == "death").sort("seq").select("target", zero("instance"), t=second)
            for side in ("Enemies", "Friendlies")]
    r.events("Casts", "Friendlies")      # raises where no page covers the fight
    got = yield dict(enemy=enemy, fell=died[0], deaths=died[1].filter(col("target").is_in(list(players))), aimed=frames.log_made(r).filter(
        ~col("made"), col("ts").is_between(r.start_ms, r.end_ms or 10 ** 15), col("source").is_in(list(players)), ~col("ability").is_in([*MC.NOT_A_CAST, *MELEE]).fill_null(False),
        col("target").is_in(list(creatures))).select(entry=col("target").replace_strict(creatures, return_dtype=pl.Int64, default=None)))
    begun, casts = (got["enemy"].filter(col("kind") == kind).drop("kind").rows() for kind in ("begincast", "cast"))
    for target, instance, t in got["fell"].rows():
        killed.setdefault(f"{target}.{instance}", t)
    ended = {b["encounter"] for b in layout.bosses}
    name = str(r.record.get("run_id") or r.selector)
    notes = []
    read, _, why = phases.of_log(layout, r, fight)
    if why:
        notes.append(f"log {name} is in no table by phase: {why}")
        read = []
    else:
        notes += phases.said(read, f"log {name}")
    hits = rows.hits.select("t", member="guid", creature="target", amount="amount")
    return dict(label=name, log=True, level=r.record.get("mythic_level"), members={m: dict(spec=p["spec"], role=p["role"]) for m, p in players.items()},
                twin=(sorted(str(p["name"]) for p in players.values()), (r.end_ms or 0) - r.start_ms), life=lived(layout, fight, killed, ended),
                damage=hits.select("t", "creature"), hits=hits, begun=begun, casts=casts, summons={k: v[:2] for k, v in summons_of(r).items()}, combat={}, aimed=got["aimed"]["entry"],
                taken=rows.blows.select("entry", "spell", "original"), read=read, fight=list(fight.fight),
                end=fight.n, deaths=got["deaths"]["t"].to_list(), notes=notes, spells={i: n for i, n in abilities.items() if n},
                names={a["gameID"]: a.get("name") for a in actors.values() if a.get("gameID") and a.get("type") != "Player"})


def our_hits(P, span):
    """The damage of a party's members on creatures as a frame of HIT with what shields took, where the archive tells it; damage thrown back at them left out."""
    if not P.db.typed:
        return None
    return (frames.hits([P], {0: span}).filter(~col("reflected")).sort("t", "id")
            .select(t=frames.seconds(col("t") - P.start), member="guid", creature="target", amount="amount"))


def read_key(db, ours, key, rows, layout, label):
    path, run, instance = str(db.path), key.run, key.instance
    lo, hi, second = key.start_ms, key.start_ms + int(rows.end * 1000), lambda t: (t - key.start_ms) / 1000
    fight = rows.side
    killed, combat = dict(fight.killed), {}
    if ours.q("select 1 from sqlite_master where name='creature_combat'"):
        for guid, a, b, how in ours.q("select u.guid, c.begin_ms, c.end_ms, c.end_by from creature_combat c join unit u on u.id=c.unit "
                                      "where c.run_id=? and c.instance_id=? and c.begin_ms between ? and ? order by c.begin_ms", run, instance, lo, hi):
            combat.setdefault(guid, second(a))
            if how in OVER and b is not None and b <= hi:
                killed.setdefault(guid, second(b))
    begun, casts = [], []
    for t, _, kind, d in ours.kind_rows("Combat", "timeline", ("enemy_cast_begin", "enemy_cast"), lo, hi, run):
        if d.get("instance_id") == instance:
            (begun if kind == "enemy_cast_begin" else casts).append((second(t), d.get("caster_entry"), d.get("spell")))
    ended = {e.encounter for e in rows.encounters if e.result == "kill"}
    read, _, why = phases.of_key(layout, path, key, rows, fight)
    damage = rows.hits.select("t", creature="target")
    P = MC.Party(ours, run, key.group, lo, key.level, instance)
    P.members = key.members
    typed = our_hits(P, (lo, hi))
    hits = rows.hits.select("t", member="guid", creature="target", amount="amount") if typed is None else (yield dict(hits=typed))["hits"]
    return dict(label=label, log=False, level=key.level, members={m: dict(spec=p["spec"], role=p["role"]) for m, p in key.members.items()},
                life=lived(layout, fight, killed, ended), damage=damage, hits=hits,
                party=(path, key.run, key.group, key.start_ms, key.level, key.instance, key.members), span=(lo, hi), begun=begun, casts=casts, summons={},
                combat=combat, spells={}, names={}, notes=phases.said(read, f"key {label}") + ([f"key {label} is in no table by phase: {why}"] if why else []),
                read=[] if why else read, fight=list(fight.fight), end=rows.end, deaths=[t for t, _ in rows.died])


# ---------------------------------------------------------------- counting

def aimed_at(sides):
    """(side, entry) of each cast that names a creature, of every side: a log's from what was read, ours from the members' casts, each press once."""
    out, parties, wins, opened = [], [], [], {}
    for i, side in enumerate(sides):
        if side["log"]:
            out.append(pl.LazyFrame({"entry": side["aimed"]}, schema=dict(entry=pl.Int64)).select(side=lit(i, pl.Int64), entry="entry"))
            continue
        path, *key, members = side["party"]
        P = MC.Party(opened.get(path) or opened.setdefault(path, MC.Ours(path)), *key)
        P.members = members
        parties.append(P)
        wins.append((P, MC.Win(*side["span"]), i))
    if parties:
        ours = readers.Ours(parties)
        cast = ours.spaced(ours.casts([(P, w) for P, w, _ in wins], AIMED), ["party", "guid", "spell"], ["t", "rank", "nth", "id"], 350, 350)
        at = pl.LazyFrame([(n, i) for n, (_, _, i) in enumerate(wins)], schema=dict(party=pl.Int64, side=pl.Int64), orient="row")
        out.append(cast.filter(col("target_entry") != 0).join(at, on="party").select("side", entry="target_entry"))
    return pl.concat(out)


def plan(sides):
    """What is counted over the hits, casts and blows taken of every side."""
    def every(name, shape):
        return pl.concat([s[name].lazy().select(lit(i, pl.Int64).alias("side"), *shape) for i, s in enumerate(sides)])
    units = pl.LazyFrame([(i, c, a, died) for i, s in enumerate(sides) for c, _, a, died in s["life"]], schema=UNIT, orient="row").pipe(shared)
    hits = every("hits", HIT).pipe(shared)
    ever = every("damage", ("t", "creature")).group_by("side", "creature").agg(ever=col("t").min())
    by = (units.join(hits, on=["side", "creature"]).filter(col("t") >= col("first")).group_by("side", "creature", "member")
          .agg(amount=col("amount").sum(), at=col("t").min()))
    # a member's damage from a creature's first blow to its death: the running sum of its damage at the death less the one before the first blow
    running = (hits.group_by("side", "member", "t").agg(col("amount").sum()).sort("side", "member", "t")
               .with_columns(sum=col("amount").cum_sum().over("side", "member")).drop("amount").pipe(shared))
    pairs = units.drop_nulls("died").join(hits.select("side", "member").unique(), on="side")
    own = (pairs.sort("died").join_asof(running, left_on="died", right_on="t", by=["side", "member"], check_sortedness=False).rename({"sum": "to"}).drop("t")
           .sort("first").join_asof(running, left_on="first", right_on="t", by=["side", "member"], allow_exact_matches=False, check_sortedness=False)
           .select("side", "creature", "member", own=col("to").fill_null(0) - col("sum").fill_null(0)))
    places = pl.LazyFrame([(i, n, a, b) for i, s in enumerate(sides) for n, (_, a, b) in enumerate(windows(s))], schema=PLACE, orient="row")
    dealt = places.join(hits, on="side").filter(col("t") >= col("a"), col("t") < col("b")).group_by("side", "n").agg(col("amount").sum())
    cast = pl.concat([pl.LazyFrame([(i, kind, e, sp) for i, s in enumerate(sides) for _, e, sp in s[kind]], schema={"side": pl.Int64, "kind": pl.String, **CAST}, orient="row")
                      for kind in ("begun", "casts")]).group_by("side", "kind", "entry", "spell").len()
    taken = pl.concat([s["taken"].lazy().select(side=lit(i, pl.Int64), entry="entry", spell="spell", original="original") for i, s in enumerate(sides) if s["log"]])
    return dict(ever=ever, by=by, own=own, dealt=dealt, cast=cast, taken=taken.group_by("side", "entry", "spell").agg(col("original").sum()),
                aims=aimed_at(sides).group_by("side", "entry").len())


def counted(sides):
    """Gives every side `units` ({creature: its life and the damage on it}), `places`, and by creature entry `aims`, `dealt` and `counts`. A creature
    that dies of less damage than CRITTER is left out."""
    got = frames.results(plan(sides))
    ever = {(i, c): t for i, c, t in got["ever"].iter_rows()}
    for i, s in enumerate(sides):
        s["units"] = {c: dict(entry=e, ever=ever[i, c], first=a, died=died, by={}, at={}, own={}) for c, e, a, died in s.pop("life")}
        s.update(aims={}, dealt=defaultdict(dict), counts=dict(begun={}, casts={}))
    for i, c, m, amount, at in got["by"].iter_rows():
        u = sides[i]["units"][c]
        u["by"][m], u["at"][m] = amount, at
    for i, c, m, amount in got["own"].iter_rows():
        sides[i]["units"][c]["own"][m] = amount
    for i, entry, n in got["aims"].iter_rows():
        sides[i]["aims"][entry] = n
    for i, entry, spell, amount in got["taken"].iter_rows():
        sides[i]["dealt"][entry][spell] = amount
    for i, kind, entry, spell, n in got["cast"].iter_rows():
        sides[i]["counts"][kind][entry, spell] = n
    dealt = defaultdict(dict)
    for i, n, amount in got["dealt"].iter_rows():
        dealt[i][n] = amount
    for i, s in enumerate(sides):
        s["units"] = {c: u for c, u in s["units"].items() if u["died"] is None or sum(u["by"].values()) >= CRITTER}
        s["places"] = by_place(s, dealt[i])


def one_log_a_fight(logs):
    """(the logs without a second upload of a key already read, notes)."""
    out, notes = [], []
    for s in logs:
        same = next((x for x in out if x["twin"][0] == s["twin"][0] and abs(x["twin"][1] - s["twin"][1]) < TWIN_S * 1000), None)
        if same:
            notes.append(f"log {s['label']} is the key of log {same['label']} and is left out")
        else:
            out.append(s)
    return out, notes


def settle(sides, known, name):
    """Gives every creature `appear` and `how` ("summon", "cast", or "~": approximate, its first blow), and the creatures of an entry that has
    a `~` their first blow as `appear`. `known`: {entry: the spells that summon it}; a cast of another id with such a spell's name is it too.
    Returns {entry: seconds between the summon event and the cast that would stand for it, of each creature with both}."""
    apart, spells, rough = defaultdict(list), {entry: {name(s) for s in ids} for entry, ids in known.items()}, set()
    for side in sides:
        casts = defaultdict(list)
        for t, _, spell in side["casts"]:
            casts[name(spell)].append(t)
        for key, u in side["units"].items():
            seen = min(u["first"], side["combat"].get(key, u["first"])) + SAME_S
            cast = max((t for s in spells.get(u["entry"], ()) for t in casts[s] if seen - SUMMON_S <= t <= seen), default=None)
            event = side["summons"].get(key, (None,))[0]
            if event is not None and cast is not None:
                apart[u["entry"]].append(event - cast)
            u["appear"], u["how"] = (event, "summon") if event is not None else (cast, "cast") if cast is not None else (u["first"], "~")
            u["appear"] = min(u["appear"], u["first"])
            if u["how"] == "~":
                rough.add(u["entry"])
    for side in sides:
        for u in side["units"].values():
            if u["entry"] in rough:
                u["appear"] = u["first"]
    return apart


def lives_of(sides, entry):
    """[(side, creature)] of the killed creatures of an entry."""
    return [(s, u) for s in sides for u in s["units"].values() if u["entry"] == entry and u["died"] is not None and u["died"] >= u["appear"]]


def first_blows(lives):
    """{column: seconds from the appearance} of the tank, the first damage dealer, the last one where all struck, the healer; and the
    dealers that struck a creature, of those in the party."""
    out, struck_by, dealers = defaultdict(list), 0, 0
    for s, u in lives:
        at = defaultdict(list)
        for m, p in s["members"].items():
            at[p["role"]].append(u["at"].get(m))
        for role in ROLES:
            hit = [t - u["appear"] for t in at[role] if t is not None]
            if hit:
                out[role].append(min(hit))
            if role == "dps":
                struck_by, dealers = struck_by + len(hit), dealers + len(at[role])
                if hit and len(hit) == len(at[role]):
                    out["all"].append(max(hit))
    return out, struck_by / dealers if dealers else None


def by_spec(lives):
    """{spec: (lives, damage a second on the creature, share of the party's damage on it, share of the member's own damage from its first blow
    to its death)}, over the summed lives of the parties that hold the specialization."""
    acc = defaultdict(lambda: [0, 0.0, 0, 0, 0])
    for s, u in lives:
        party = sum(u["by"].values())
        for m, p in s["members"].items():
            row = acc[p["spec"]]
            for i, v in enumerate((1, u["died"] - u["appear"], u["by"].get(m, 0), party, u["own"].get(m, 0))):
                row[i] += v
    return {spec: (n, d / secs if secs else None, d / party if party else None, d / own if own else None) for spec, (n, secs, d, party, own) in acc.items()}


def measure(sides, entry, bars):
    """What a creature entry does on one side. `bars`: {name: ids} of its spells with a cast bar; a cast is finished when its `cast` row is there."""
    lives, runs = lives_of(sides, entry), len(sides)
    units = [u for s in sides for u in s["units"].values() if u["entry"] == entry]
    n = len(units)
    per = lambda rows: {b: sum(s["counts"][rows].get((entry, sp), 0) for s in sides for sp in ids) / n if n else None for b, ids in bars.items()}  # noqa: E731
    damage = [sum(u["by"].values()) for _, u in lives]
    long = [(d, u["died"] - u["appear"]) for d, (_, u) in zip(damage, lives) if u["died"] - u["appear"] >= SHORT_S]
    firsts, dealers = first_blows(lives)
    return dict(n=n, a_run=n / runs if runs else 0, killed=len(lives), known=sum(u["how"] != "~" for u in units), life=[u["died"] - u["appear"] for _, u in lives],
                hit=[u["died"] - u["first"] for _, u in lives], damage=damage, dps=[d / t for d, t in long], finished=per("casts"), begun=per("begun"), firsts=firsts,
                dealers=dealers, aims=sum(s["aims"].get(entry, 0) for s in sides) / n if n else None, specs=by_spec(lives),
                seconds=sum((u["died"] if u["died"] is not None else max(u["at"].values(), default=u["first"])) - u["appear"] for u in units))


def creatures(logs, keys, name):
    """{entry: {log, ours, bars, rate, worth}}: `dealt` the damage a second it deals to the party in the logs, `worth` the damage of a
    finished cast of each cast-bar spell there."""
    bars = defaultdict(lambda: defaultdict(set))
    for s in (*logs, *keys):
        for entry, spell in s["counts"]["begun"]:
            bars[entry][name(spell)].add(spell)
    out = {}
    for entry in {u["entry"] for s in (*logs, *keys) for u in s["units"].values()}:
        mine = dict(sorted(bars[entry].items())) if entry in bars else {}
        x = dict(log=measure(logs, entry, mine), ours=measure(keys, entry, mine), bars=mine)
        dealt = Counter()
        for s in logs:
            for spell, amount in s["dealt"].get(entry, {}).items():
                dealt["melee" if spell in MELEE else name(spell)] += amount
        x["dealt"] = sum(dealt.values()) / x["log"]["seconds"] if x["log"]["seconds"] else 0
        x["worth"] = {b: dealt[b] / (x["log"]["finished"][b] * x["log"]["n"]) if x["log"]["finished"][b] else 0 for b in mine}
        out[entry] = x
    return out


def behind(x):
    """[(spec, log's row, our row)] of the specializations on both sides whose damage a second on the creature is below the logged one's,
    the furthest first."""
    a, b = x["log"]["specs"], x["ours"]["specs"]
    got = [(s, a[s], b[s]) for s in a if s in b and a[s][0] >= MIN_LIVES and b[s][0] >= MIN_LIVES and (a[s][1] or 0) > (b[s][1] or 0)]
    return sorted(got, key=lambda r: r[2][1] - r[1][1])


def ranked(found):
    """[(weight, entry, extra seconds)]: the creatures killed MIN_LIVES times on either side that live longer with us."""
    out = []
    for entry, x in found.items():
        if min(x["log"]["killed"], x["ours"]["killed"]) < MIN_LIVES:
            continue
        extra = MC.med(x["ours"]["life"]) - MC.med(x["log"]["life"])
        if extra > 0:
            casts = sum(max(0, x["ours"]["finished"][b] - x["log"]["finished"][b]) * x["worth"][b] for b in x["bars"])
            out.append((x["ours"]["a_run"] * (extra * x["dealt"] + casts), entry, extra))
    return sorted(out, key=lambda r: (-r[0], -r[2], r[1]))


def kill_order(logs, keys, place):
    """[{entry, log, ours (seconds after the stand), log_life, ours_life, log_n, ours_n (kills a run), log_rank, ours_rank, apart}], the largest difference first.
    A rank is the place of the entry's median in the order of its side, over the entries killed there in half its runs or more."""
    seconds, runs, held, lives = [], [], [], []
    for sides in (logs, keys):
        rows = [(s, p["killed"]) for s in sides for p in s["places"] if p["place"] == place and p["killed"]]
        by, present, life = defaultdict(list), Counter(), defaultdict(list)
        for s, killed in rows:
            present.update({e for e, _, _ in killed})
            for e, t, key in killed:
                by[e].append(t)
                life[e].append(s["units"][key]["died"] - s["units"][key]["appear"])
        lives.append(life)
        order = sorted((e for e in by if 2 * present[e] >= len(rows)), key=lambda e: (MC.med(by[e]), e))
        seconds.append(by)
        runs.append(len(rows))
        held.append({e: i for i, e in enumerate(order, 1)})
    out = []
    for e in seconds[0].keys() | seconds[1].keys():
        a, b = (by.get(e, []) for by in seconds)
        out.append(dict(entry=e, log=a, ours=b, log_life=lives[0].get(e, []), ours_life=lives[1].get(e, []), log_n=len(a) / runs[0] if runs[0] else None, ours_n=len(b) / runs[1] if runs[1] else None, log_rank=held[0].get(e),
                        ours_rank=held[1].get(e), apart=MC.med(b) - MC.med(a) if a and b else None))
    return sorted(out, key=lambda r: (r["apart"] is None, -abs(r["apart"] or 0), r["entry"])), runs


# ---------------------------------------------------------------- the tables

def spread(values, scale=1, digits=1):
    """The median and the quartiles as text."""
    v = sorted(x / scale for x in values if x is not None)
    if not v:
        return "-"
    if len(v) == 1:
        return f"{v[0]:.{digits}f}"
    a, b, c = statistics.quantiles(v, n=4, method="inclusive")
    return f"{b:.{digits}f} ({a:.{digits}f}-{c:.{digits}f})"


def share(v):
    return "-" if v is None else f"{v:.0%}"


def thousand(v):
    return "-" if v is None else f"{v / 1000:.{0 if v >= 9950 else 1}f}"


def rate(v):
    return None if v is None else f"{v:.2f}"


def sections(logs, keys, known, notes, top):
    spell_names = {i: n for s in logs for i, n in s["spells"].items()}
    spells = MC.Spells(extra={int(i): n for i, n in spell_names.items()})
    names = {i: n for s in logs for i, n in s["names"].items() if n}
    label = lambda e: f"{names.get(e, 'creature')} {e}"  # noqa: E731
    apart = settle((*logs, *keys), known, spells.name)
    found = creatures(logs, keys, spells.name)
    levels = lambda sides: ", ".join(f"{n} of +{v}" for v, n in sorted(Counter(s["level"] for s in sides).items(), key=lambda x: str(x[0])))  # noqa: E731
    out = []

    sec = MC.Section("kills", "Kills: the creatures that live longer with us, by what their extra life costs")
    sec.sources += [f"logs ({levels(logs)}): " + ", ".join(s["label"] for s in logs), f"ours ({levels(keys)}): " + ", ".join(s["label"] for s in keys),
                    "life s: from the appearance to the death, the median and the quartiles, of the killed ones; ~: approximate, from the first blow on it or by it on both sides",
                    "read from: DamageDone, DamageTaken and Deaths of the whole fight, summon events, Casts/Enemies; ours damage_done, damage_taken, creature_combat, "
                    "Combat.timeline.enemy_cast_begin and enemy_cast. Pets count for their owner, damage thrown back at a creature is left out",
                    "weight a key, thousands of damage: our creatures a key x (extra seconds x the damage a second the creature deals to the party in the logs, all its "
                    "spells, + its extra finished casts a life x the damage of a finished one in the logs)",
                    "furthest below: damage a second on the creature, thousands, over its lives, ours of the log's; in brackets the share of the member's own damage from the creature's first blow to its death"]
    rows = []
    for i, (weight, e, extra) in enumerate(ranked(found)[:top], 1):
        x = found[e]
        casts = "; ".join(f"{b} {x['log']['finished'][b]:.2f}/{x['ours']['finished'][b]:.2f}" for b in x["bars"]) or "-"
        worst = "; ".join(f"{s} {thousand(b[1])} of {thousand(a[1])} ({share(b[3])} of {share(a[3])})" for s, a, b in behind(x)[:SPECS_SHOWN]) or "-"
        mark = "" if all(v["known"] == v["n"] for v in (x["log"], x["ours"])) else "~"
        rows.append([i, label(e), f"{x['ours']['a_run']:.1f}", mark + spread(x["log"]["life"]), mark + spread(x["ours"]["life"]), f"{extra:.1f}", thousand(x["dealt"]), casts, thousand(weight), worst])
    sec.table("Ranked", ["#", "creature", "ours a key", "life s log", "ours", "extra s", "deals k/s", "finished casts a life, log/ours", "weight k", "furthest below the logged ones"], rows)
    sec.notes += notes + [n for s in (*logs, *keys) for n in s["notes"]]
    sec.notes.append(f"not ranked: a creature killed fewer than {MIN_LIVES} times on either side. A cast whose spell deals no damage of its own name adds nothing to the weight; its count stands beside it")
    out.append(sec)

    sec = MC.Section("kills-stage", "By phase: damage, the intervals to the first blow, the stand and the last kill, deaths")
    sec.sources += ["damage a second, thousands: all damage on creatures from the phase's begin to the next one's, over the seconds with a blow (gaps up to 5 s closed)",
                    "s last kill to begin: from the last death before the phase's begin (the first: the key's start) to the begin; s to the stand: from that death to the stand "
                    "(a boss has none); s begin to end: the phase's own length; controller: seconds from the tank's arrival at the marked point to its chain's `stand` row",
                    phases.RULE, "Deaths: Deaths/Friendlies; death.died; those of all runs over the runs"]
    order = list(dict.fromkeys(p["place"] for s in sorted((*logs, *keys), key=lambda s: -len(s["places"])) for p in s["places"]))
    if keys and logs:
        full = max((*logs, *keys), key=lambda s: len(s["places"]))["places"]
        order.sort(key=lambda n: next((i for i, p in enumerate(full) if p["place"] == n), len(full)))
    rows = []
    for name in order:
        a, b = ([p for s in sides for p in s["places"] if p["place"] == name] for sides in (logs, keys))
        col = lambda v, k: spread([p[k] for p in v])  # noqa: E731
        rows.append([name, len(a), len(b), spread([p["dps"] for p in a], 1000, 0), spread([p["dps"] for p in b], 1000, 0),
                     *[col(v, k) for k in ("to_blow", "to_stand", "to_last") for v in (a, b)], col(b, "order"),
                     *[f"{sum(p['deaths'] for p in v)}/{len(v)}" if v else "-" for v in (a, b)]])
    sec.table("Places", ["phase", "logs", "keys", "damage k/s log", "ours", "s last kill to begin log", "ours", "s to the stand log", "ours",
                         "s begin to end log", "ours", "controller's stand order, s after arrival", "deaths log", "ours"], rows)
    out.append(sec)

    sec = MC.Section("kills-order", "Kill order of each gather")
    sec.sources.append("seconds from the stand to the kill, over every creature of the entry; order: the entry's place by its median among the entries killed in half the runs of its side or more; "
                       "a negative second is before the stand. The largest difference first")
    for name in order:
        got, runs = kill_order(logs, keys, name)
        if got:
            sec.table(f"{name} ({runs[0]} logs, {runs[1]} keys)", ["creature", "order log", "ours", "kills a run log", "ours", "s after the stand log", "ours", "later with us", "life s log", "ours"],
                      [[label(r["entry"]), r["log_rank"], r["ours_rank"], *[None if r[k] is None else f"{r[k]:.1f}" for k in ("log_n", "ours_n")], spread(r["log"]), spread(r["ours"]),
                        None if r["apart"] is None else f"{r['apart']:+.1f}", spread(r["log_life"]), spread(r["ours_life"])] for r in got])
    out.append(sec)

    sec = MC.Section("kills-creatures", "Every creature: its life, its casts and who damages it")
    sec.sources += ["count: the creatures a party struck; killed: of them, those that died (the rest despawned, were left or outlived the key) and that the seconds are read from",
                    "appears by: a summon event of the log or its summoner's cast, for so many of the creatures; ~: approximate for the rest, or for all, "
                    "and every creature of the entry then counts from the first blow on it or by it, on both sides",
                    "aimed: the members' casts that name such a creature, a creature; it says nothing of area damage, cleave, pets or damage over time",
                    "cast-bar spells: every spell of the creature with a begincast (a log) or enemy_cast_begin row (ours); finished: its cast row"]
    everyone = sorted(found, key=lambda e: (-max(found[e]["log"]["a_run"], found[e]["ours"]["a_run"]), e))
    said = lambda v: "-" if not v["n"] else "~" if not v["known"] else f"{v['known']}/{v['n']}" + (" ~" if v["known"] < v["n"] else "")  # noqa: E731
    lives, blows, casts, specs = [], [], [], []
    for e in everyone:
        a, b = found[e]["log"], found[e]["ours"]
        lives.append([label(e), *[f"{v['a_run']:.1f}" for v in (a, b)], *[f"{v['killed']}/{v['n']}" for v in (a, b)], said(a), said(b), spread(a["life"]), spread(b["life"]),
                      spread(a["hit"]), spread(b["hit"]), spread(a["damage"], 1000, 0), spread(b["damage"], 1000, 0), spread(a["dps"], 1000, 0), spread(b["dps"], 1000, 0)])
        blows.append([label(e), *[spread(v["firsts"][r]) for r in ("tank", "dps", "all", "healer") for v in (a, b)], share(a["dealers"]), share(b["dealers"]), rate(a["aims"]), rate(b["aims"])])
        casts += [[label(e), s, rate(a["begun"][s]), rate(b["begun"][s]), rate(a["finished"][s]), rate(b["finished"][s]), thousand(found[e]["worth"][s])] for s in found[e]["bars"]]
        for s in sorted(a["specs"].keys() | b["specs"].keys()):
            x, y = a["specs"].get(s, (0, None, None, None)), b["specs"].get(s, (0, None, None, None))
            specs.append([label(e), s, x[0], y[0], thousand(x[1]), thousand(y[1]), share(x[2]), share(y[2]), share(x[3]), share(y[3])])
    sec.table("Life, seconds; damage on it, thousands", ["creature", "a run log", "ours", "killed log", "ours", "appears by log", "ours", "appearance to death log", "ours", "first blow to death log",
                                                         "ours", "damage on it log", "ours", "party k/s log", "ours"], lives)
    sec.table("First damage on it, seconds from its appearance", ["creature", "tank log", "ours", "first dealer log", "ours", "last dealer, all struck log", "ours", "healer log", "ours",
                                                                  "dealers that struck log", "ours", "aimed log", "ours"], blows)
    sec.table("Its cast-bar spells, a creature", ["creature", "spell", "begun log", "ours", "finished log", "ours", "damage k of a finished one, logs"], casts)
    sec.table("Damage on it by specialization, over its killed lives", ["creature", "spec", "lives log", "ours", "k/s log", "ours", "of the party's log", "ours", "of its own log", "ours"], specs)
    if apart:
        sec.notes.append("seconds from the summoner's cast, which stands for a summon event where a log or key has none, to the event, of the creatures with both: "
                         + "; ".join(f"{label(e)} {spread(v, digits=2)}, {len(v)} creatures, {max(v, key=abs):.2f} the farthest" for e, v in sorted(apart.items())))
    out.append(sec)
    return out


# ---------------------------------------------------------------- the inputs

def stored_logs(layout, levels, around):
    """The stored runs of the dungeon with a log at the keys' levels or `around` of one."""
    return [str(d["run_id"]) for d in MC.stored_runs() if (MC.MPLUS_STORE / layout.reference / f"{d['run_id']}.json").is_file() and (d.get("wcl") or {}).get("report")
            and any(abs(d.get("mythic_level", 0) - v) <= around for v in levels)]


def collect(specs, refs=None, dungeon=None, party=None, level=None, around=AROUND, cache=None):
    """(logs, keys, {creature entry: the spells that summon it} by every stored log of the dungeon, notes): every key of the archives and every log of `refs`, else the stored ones of about their level, read in one plan."""
    cache, found, notes = str(cache or MC.runtime_root() / "cache" / "warcraftlogs"), [], []
    for spec in specs:
        try:
            db = arc.Archive(spec, MC.runtime_root())
        except (arc.ArchiveError, RuntimeError) as e:
            raise MC.Fail(str(e))
        found += [(db, k) for k in db.keys(MC.SPEC_NAMES) if (not party or k.label in party) and (not level or k.level == level)]
    if not found:
        raise MC.Fail("no keystone of the archives matches")
    path = timeline.data_file([k for _, k in found], dungeon)
    layout = places.Layout(Path(path))
    found = [(db, k) for db, k in found if k.challenge_mode == layout.mode]
    wanted = list(dict.fromkeys(MC.run_id_of(r) for r in refs)) if refs else stored_logs(layout, {k.level for _, k in found}, around)
    many = len({db.label for db, _ in found}) > 1
    ours = {str(db.path): MC.Ours(str(db.path)) for db, _ in found}
    reads = [partial(read_key, db, ours[str(db.path)], k, rows, layout, f"{db.label} {k.label}" if many else k.label)
             for (db, k), rows in zip(found, arc.read_keys([(db, k, None) for db, k in found], layout, ("hits", "blows")))]
    read = frames.attempted([*reads, *(partial(read_log, run, str(path), cache) for run in wanted)])
    keys, logs, known = read[:len(reads)], [], defaultdict(set)
    for run, log in zip([None] * len(keys) + wanted, read):
        if isinstance(log, MC.Fail):
            if refs or run is None:
                raise log
            notes.append(f"log {run} is not read: {log}")
        elif run is not None:
            logs.append(log)
    for run in dict.fromkeys([*wanted, *(d for d in stored_logs(layout, [0], 99) if d not in wanted)]):
        try:
            for entry, spell in read_spells(run, cache):
                known[entry].add(spell)
        except MC.Fail:      # a stored run without a cached page names no summons
            pass
    if not logs:
        raise MC.Fail("no stored log to compare these keys with: " + "; ".join(notes or [f"none within {around} levels"]))
    logs, twins = one_log_a_fight(logs)
    counted([*logs, *keys])
    return logs, keys, dict(known), notes + twins
