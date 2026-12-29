"""The places of a dungeon, read from its data file, and where each begins in a key of ours or in a log: the one definition
`mplus-run`'s tables and `mplus-compare`'s per-place analyses share."""
import math
import re
import tomllib
from collections import defaultdict
from pathlib import Path

import archive as arc

ROOT = Path(__file__).resolve().parents[2]
GAP_S = 5            # a fight goes on through this many seconds without a blow
LIFE_GAP_S = 20      # a creature leaves the fight when nothing passes between it and the party for longer
MELEE = 1            # Warcraft Logs' ability id of a swing
NEAR_S = 6.0         # a creature's place at its first blow is read from a position sample at most this far from it
# how a place begins in a log, where its creatures' blows tell it
LOG_RULES = ("log_pause", "log_new", "log_creatures", "log_area")


class Fail(Exception):
    pass


class Layout:
    """What a data file says about the places: their order and starts, the bosses' creatures, the creatures that strike
    from afar and the route pulls of the guide."""

    def __init__(self, path):
        self.key, self.file = path.stem, path
        with open(path, "rb") as f:
            d = tomllib.load(f)
        self.data, self.name, self.map, self.mode = d, d["name"], d["map"], d["challenge_mode"]
        self.reference = d.get("reference", self.key)
        self.places, self.afar = d.get("place", []), set(d.get("strikes_from_afar", []))
        self.bosses = [dict(b) for b in d.get("boss", [])]
        self.creature = {b["encounter"]: b.get("creature") for b in self.bosses}
        table = self.path("guide") and self.path("guide").with_suffix(".spawns.tsv")
        # the creature entries of the table beside the guide, the spawns its pulls name; None without one
        self.spawned = tuple(sorted({int(x.split("\t")[1]) for x in table.read_text(encoding="utf-8").splitlines() if x and x[0] != "#"})) if table and table.is_file() else None

    def path(self, field):
        value = self.data.get(field)
        return ROOT / value if value else None

    def route(self, name):
        """{spawn id: route pull} of a keystone route of the guide; `default` is the route without a name."""
        guide = self.path("guide")
        if not guide:
            return {}
        kind = "keystone" if name in ("", "default") else f"keystone/{name}"
        out = {}
        for m in re.finditer(rf"^route {re.escape(kind)} (\d+) spawn ([\d,]+)", guide.read_text(encoding="utf-8"), re.M):
            out.update({int(s): int(m[1]) for s in m[2].split(",") if s})
        return out


def spans(times, gap):
    out = []
    for t in sorted(times):
        if out and t - out[-1][1] <= gap:
            out[-1][1] = t
        else:
            out.append([t, t])
    return out


def side_plan(layout, hits, taken):
    """The frames a `Side` is made of, for every `party` at once. `hits`: party, t, id, target, entry, killed; `taken`: party, t, source."""
    import polars as pl
    from frames import shared
    from polars import col, lit, when
    who, bosses = ["party", "target"], {c: e for e, c in layout.creature.items() if c}
    at = pl.struct("t", "id")
    creatures = hits.group_by(who).agg(first=col("t").min(), last=col("t").max(), entry=col("entry").sort_by(at).last(), killed=col("t").filter("killed").max(), begun=at.min(),
                                       died=at.filter("killed").min()).pipe(shared)
    early = when(col("entry").is_in(sorted(layout.afar))).then(0).otherwise(5)
    alive = (col("t") <= col("killed")).fill_null(True)
    dealt = taken.select("party", "t", target="source").join(creatures, on=who).filter(alive, col("t") >= col("first") - early).select(*who, "t")
    every = pl.concat([hits.select(*who, "t"), dealt]).pipe(shared)

    def stretches(rows, by, gap):       # no gap ends a stretch inside a second, so only the first and the last blow of each are put in order
        return (rows.group_by(*by, second=col("t").floor()).agg(a=col("t").min(), b=col("t").max()).sort(*by, "second")
                .with_columns(n=(col("a") - col("b").shift(1).over(by) > gap).fill_null(True).cum_sum()).group_by(*by, "n").agg(col("a").min(), col("b").max())
                .sort(*by, "a").drop("n"))
    return dict(creatures=creatures.sort("party", "begun").select(*who, "first", "last", "entry", "killed", dead=col("died").rank("ordinal").over("party")),
                life=stretches(every.join(creatures.select(*who, "killed"), on=who).filter(alive).select(*who, "t"), who, LIFE_GAP_S), fights=stretches(every.select("party", "t"), ["party"], GAP_S),
                bosses=hits.filter(col("entry").is_in(sorted(bosses))).group_by("party", "entry").agg(a=col("t").min(), b=col("t").max()).sort("party", "a").with_columns(
                    encounter=col("entry").replace_strict(bosses or {0: 0}, return_dtype=pl.Int64, default=lit(None))))


def sides_of(layout, got, ends):
    """[`Side`] of the collected frames of `side_plan`, for the parties 0, 1, … that end at `ends`."""
    of = lambda name, i: got[name].filter(got[name]["party"] == i).drop("party").rows(named=True)  # noqa: E731
    return [Side(end, *(of(name, i) for name in ("creatures", "life", "fights", "bosses"))) for i, end in enumerate(ends)]


class Side:
    """What stood in the fight in every second. A creature is in the fight from its first blow taken to its death or its last
    blow, in stretches when nothing passes between it and the party for over LIFE_GAP_S. A blow it deals counts from 5 s before
    the party first strikes it; the blow of a creature that strikes from afar counts only after that. A second is a fight
    second when a blow falls in it, gaps up to GAP_S closed. Made of the rows of `side_plan`'s frames."""

    def __init__(self, end, creatures, life, fights, bosses):
        self.n = int(end) + 1
        self.entry = {c["target"]: c["entry"] for c in creatures}
        self.first, self.last = ({c["target"]: c[name] for c in creatures} for name in ("first", "last"))    # of the party's blows on it
        self.killed = {c["target"]: c["killed"] for c in sorted((c for c in creatures if c["dead"]), key=lambda c: c["dead"])}
        self.life = {g: [] for g in self.entry}
        for x in life:
            self.life[x["target"]].append([x["a"], x["b"]])
        self.blows = [[x["a"], x["b"]] for x in fights]
        self.fight = [False] * self.n
        for a, b in self.blows:
            for i in range(int(a), min(self.n, int(b) + 1)):
                self.fight[i] = True
        self.alive = [set() for _ in range(self.n)]
        for g, v in self.life.items():
            for a, b in v:
                for i in range(int(a), min(self.n, int(b) + 1)):
                    self.alive[i].add(g)
        self.boss = {x["encounter"]: (x["a"], x["b"]) for x in bosses}

    def first_of(self, entries, after):
        return min((v[0][0] for g, v in self.life.items() if self.entry[g] in entries and v[0][0] > after), default=None)

    def span_at(self, t, over=3):
        return next(((a, b) for a, b in self.blows if a <= t <= b + over), None)


def log_starts(layout, side, near=None):
    """({place: second}, {place: why it has none}) of the places a data file begins by a `LOG_RULES` field, from the party's first blow on each
    creature of one log. `near(creature, second)`: its (x, y) at that second, or None.

    `log_pause`: the places before one boss that take a pause each. A pause is over `log_pause_s` without a first blow on a new creature, and
    the log has to make as many of them as there are such places: counted over every creature, else over the kinds the guide's pulls name, for a
    creature summoned in a fight can end a pause. The others count from the boss before them: `log_new` the first blow on a
    creature not struck before, `log_creatures` on one of these entries, `log_area` = [x, y, yards] on one that stands there."""
    first, entry = side.first, side.entry
    bosses, names = set(layout.creature.values()), {e: f"boss {e}" for e in layout.creature}
    names.update({p["boss"]: p["name"] for p in layout.places if p.get("boss")})
    order = sorted((t, g) for g, t in first.items() if entry[g] not in bosses)
    starts, why, pauses, since, last = {}, {}, [], 0.0, -math.inf

    def paused(before):
        """Gives the collected `log_pause` places their starts: the first blows after the pauses of (since, before)."""
        got = [(t, entry[g]) for t, g in order if since < t < before]
        named = [t for t, e in got if layout.spawned is None or e in layout.spawned]
        for blows in ([t for t, _ in got], named):
            found = [b for a, b in zip(blows, blows[1:]) if b - a > layout.data["log_pause_s"]]
            if len(found) == len(pauses):
                starts.update(zip(pauses, found))
                return
        said = lambda blows: ", ".join(f"{b - a:.1f}" for a, b in sorted(zip(blows, blows[1:]), key=lambda x: x[0] - x[1])[:len(pauses) + 1])  # noqa: E731
        why.update({n: f"{len(found)} pauses over {layout.data['log_pause_s']:g} s between first blows where {len(pauses)} places take one "
                       f"each (longest: {said(named)} s; with the summoned creatures {said([t for t, _ in got])} s)" for n in pauses})

    for p in layout.places:
        name = p["name"]
        if p.get("boss"):
            if pauses:
                if p["boss"] in side.boss:
                    paused(side.boss[p["boss"]][0])
                else:
                    why.update({n: f"no blow on {names[p['boss']]}" for n in pauses})
                pauses = []
            since = side.boss[p["boss"]][1] if p["boss"] in side.boss else None
        elif p.get("after"):
            since = side.boss[p["after"]][1] if p["after"] in side.boss else None
        elif p.get("log_pause"):
            pauses.append(name)
        elif any(rule in p for rule in LOG_RULES):
            if since is None:
                why[name] = "no blow on the boss before it"
                continue
            got = [(t, g) for t, g in order if t > since]
            if "log_creatures" in p:
                got = [(t, g) for t, g in got if entry[g] in p["log_creatures"]]
                lack = "no blow on its creatures"
            elif "log_area" in p:
                x, y, yards = p["log_area"]
                lack = "no creature is first struck in its area (positions cached)"
                got = [(t, g) for t, g in got if near and (at := near(g, t)) and math.dist(at, (x, y)) <= yards]
            else:
                lack = "no creature is first struck after the boss before it"
            if not got:
                why[name] = lack
            elif got[0][0] < last:
                why[name] = f"its first blow at {got[0][0]:.0f} s lies before the start of the place before it"
            else:
                starts[name] = last = got[0][0]
    return starts, why


def place_bounds(places, side, killed, pulls=None, log=None):
    """[(name, from, to)]: a place runs from its first blow to the first blow of the next one. `pulls`: route pull -> second of
    its first engagement (ours); `log`: `log_starts` of a reference log, whose places with a `LOG_RULES` field take their start from it."""
    starts, boss_end, last = [], 0, None
    for p in places:
        t = None
        if p.get("boss"):
            t = side.boss.get(p["boss"], (None, None))[0]
            boss_end = last = side.boss[p["boss"]][1] if p["boss"] in killed and p["boss"] in side.boss else None
        elif p.get("after"):
            t = side.boss[p["after"]][1] if p["after"] in killed and p["after"] in side.boss else None
        elif log is not None and any(rule in p for rule in LOG_RULES):
            t = log.get(p["name"])
        elif pulls is not None and p.get("pulls"):
            t = min((s for n, s in pulls.items() if n in p["pulls"]), default=None)
        elif p.get("creatures"):
            t = side.first_of(set(p["creatures"]), boss_end) if boss_end is not None else None
        elif not starts:
            t = 0
        starts.append(t)
    return [(p["name"], a, b) for p, a, b in zip(places, starts, starts[1:] + [last])]


def reached(bounds, end):
    """(name, from, to, finished) of every place of `bounds` a side has entered; the place it is still in ends at `end`."""
    for name, a, b in bounds:
        if a is None:
            continue
        done = b is not None and b >= a
        if done or not any(s is not None and s > a for _, s, _ in bounds):
            yield name, a, b if done else end, done


def key_bounds(layout, rows, side):
    """(place_bounds of one key of ours from its rows, {route pull: second of its first engagement})."""
    way, killed = layout.route(rows.key.route), {e.encounter for e in rows.encounters if e.result == "kill"}
    first_pull = {}
    for e in rows.engaged:
        if e.spawn in way:
            first_pull.setdefault(way[e.spawn], e.t)
    places = [p | {"pulls": p["pulls"].get(rows.key.route, [])} if "pulls" in p else p for p in layout.places]
    return place_bounds(places, side, killed, pulls=first_pull)


def place_namer(bounds):
    """second -> the place it lies in, of `place_bounds`; "start" before the first."""
    starts = sorted((a, i, n) for i, (n, a, _) in enumerate(bounds) if a is not None)
    return lambda t: next((n for a, _, n in reversed(starts) if a <= t), "start")


def stood_at(db, key, name, second):
    """Where a party stands: the place's name and its tank's x and y at a second, where the archive has them."""
    at = db.places(key, second, 5).get(key.role("tank"))
    return f"{name} ({at[0]:.0f}, {at[1]:.0f})" if at else name


def log_rows(mc, layout, r):
    """What `read_log_rows` returns, read alone."""
    import frames
    return frames.finished(read_log_rows(mc, layout, r))[0]


def read_log_rows(mc, layout, r):
    """(the hits, the hits on members and the heals of one reference fight as `KeyRows` in key seconds, its `Side`), as a generator of its plan (`frames.attempted`);
    `mc` is the mplus-compare module. The heals are None in a log without them."""
    import frames
    import polars as pl
    from polars import col, lit, when
    mc.ref_damage_events(r, None, None)      # raises where no page covers the fight
    side, a = mc.sides.of(r, ()), frames.log_actors(r)
    guid = lambda name: pl.format("{}.{}", name, frames.zero(name + "_instance"))  # noqa: E731
    second, amount = frames.seconds(col("ts") - r.zero_ms), frames.zero("amount") + frames.zero("absorbed")
    r.events("DamageTaken")
    kind = side.log_kind(None)
    hits = (frames.log_events(r, *kind).filter(col("type") == "damage", side.in_window(None)).join(a.filter(col("owner").is_not_null()).select(source="actor", guid="owner"), on="source")
            .join(a.select(target="actor", entry="entry", friend="friend"), on="target", how="left").filter(~col("friend").fill_null(False)).select(
                "id", party=lit(0, pl.Int64), t=second, guid="guid", spell=lit(0, pl.Int64), amount=amount, target=guid("target"), entry=frames.zero("entry"),
                killed=frames.zero("overkill") != 0).pipe(frames.shared))
    taken = (frames.log_events(r, "DamageTaken", "Friendlies").filter(col("type") == "damage", side.in_window(None)).join(a.filter("member").select(target="actor"), on="target")
             .join(a.filter(~col("member"), col("entry") != 0).select("entry", "name", source="actor"), on="source").select(
                 "id", party=lit(0, pl.Int64), t=second, guid="target", source=guid("source"), entry="entry", name=col("name").fill_null(""),
                 spell=when(col("ability") == MELEE).then(0).otherwise(frames.zero("ability")), hp=lit(0, pl.Int64), max_hp=lit(1, pl.Int64), lost=lit(0, pl.Int64), killed=lit(False),
                 original=amount, absorbed=frames.zero("absorbed")).pipe(frames.shared))
    plan = dict(hits=hits.sort("id").select(arc.Damage._fields), blows=taken.sort("id").select(arc.Taken._fields), **side_plan(layout, hits, taken))
    try:
        r.events("Healing")
        plan["heals"] = (frames.log_events(r, "Healing", "Friendlies").filter(col("type") == "heal", side.in_window(None)).join(a.filter("member").select(target="actor"), on="target")
                         .join(a.select(source="actor", owner="owner"), on="source", how="left").select(
                             t=second, target="target", effective=frames.zero("amount"), guid=pl.coalesce("owner", "source"), spell=frames.zero("ability")).sort("t", "guid", "effective", "spell"))
    except mc.Fail:
        pass
    got = yield plan
    rows = arc.KeyRows(None, hits=got["hits"], blows=got["blows"], heals=got.get("heals"))
    return rows, sides_of(layout, got, [got["hits"]["t"].max()])[0]


def log_bounds(layout, r, side):
    """(`place_bounds` of one reference fight, {place: why it has no start}) from what `log_rows` read."""
    def near(key, t):
        at = r.near(key, t, NEAR_S)
        return (at[1], at[2]) if at else None
    starts, why = log_starts(layout, side, near)
    return place_bounds(layout.places, side, {b["encounter"] for b in layout.bosses}, log=starts), why


def why_said(why):
    """"second gather, third gather: …" of the reasons of `log_bounds`."""
    by = defaultdict(list)
    for name, reason in why.items():
        by[reason].append(name)
    return "; ".join(f"{', '.join(names)}: {reason}" for reason, names in by.items())
