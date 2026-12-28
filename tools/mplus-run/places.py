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


class Side:
    """What stood in the fight in every second. A creature is in the fight from its first blow taken to its death or its last
    blow, in stretches when nothing passes between it and the party for over LIFE_GAP_S. A blow it deals counts from 5 s before
    the party first strikes it; the blow of a creature that strikes from afar counts only after that. A second is a fight
    second when a blow falls in it, gaps up to GAP_S closed."""

    def __init__(self, dun, damage, taken, end):
        self.n = int(end) + 1
        self.entry, self.killed, times = {}, {}, defaultdict(list)
        for x in damage:
            times[x.target].append(x.t)
            self.entry[x.target] = x.entry
            if x.killed:
                self.killed[x.target] = x.t
        first, blows = {g: min(v) for g, v in times.items()}, [x.t for x in damage]
        for x in taken:
            if x.source in first and x.t <= self.killed.get(x.source, math.inf):
                if x.t >= first[x.source] - (0 if self.entry[x.source] in dun.afar else 5):
                    times[x.source].append(x.t)
                    blows.append(x.t)
        self.life = {g: spans([t for t in v if t <= self.killed.get(g, math.inf)], LIFE_GAP_S) for g, v in times.items()}
        self.blows = spans(blows, GAP_S)
        self.fight = [False] * self.n
        for a, b in self.blows:
            for i in range(int(a), min(self.n, int(b) + 1)):
                self.fight[i] = True
        self.alive = [set() for _ in range(self.n)]
        for g, v in self.life.items():
            for a, b in v:
                for i in range(int(a), min(self.n, int(b) + 1)):
                    self.alive[i].add(g)
        boss = {c: e for e, c in dun.creature.items() if c}
        hits = defaultdict(list)
        for x in damage:
            if x.entry in boss:
                hits[boss[x.entry]].append(x.t)
        self.boss = {e: (min(v), max(v)) for e, v in hits.items()}

    def first_of(self, entries, after):
        return min((v[0][0] for g, v in self.life.items() if self.entry[g] in entries and v[0][0] > after), default=None)

    def span_at(self, t, over=3):
        return next(((a, b) for a, b in self.blows if a <= t <= b + over), None)


def log_starts(layout, side, damage, near=None):
    """({place: second}, {place: why it has none}) of the places a data file begins by a `LOG_RULES` field, from the party's first blow on each
    creature of one log. `near(creature, second)`: its (x, y) at that second, or None.

    `log_pause`: the places before one boss that take a pause each. A pause is over `log_pause_s` without a first blow on a new creature, and
    the log has to make as many of them as there are such places: counted over every creature, else over the kinds the guide's pulls name, for a
    creature summoned in a fight can end a pause. The others count from the boss before them: `log_new` the first blow on a
    creature not struck before, `log_creatures` on one of these entries, `log_area` = [x, y, yards] on one that stands there."""
    first, entry = {}, {}
    for x in damage:
        if x.target not in first or x.t < first[x.target]:
            first[x.target], entry[x.target] = x.t, x.entry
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


def log_side(mc, layout, r):
    """(damage, taken, Side) of one reference fight in key seconds; `mc` is the mplus-compare module."""
    players, owner, (actors, _) = r.players(), r.owner(), r.master()
    who = lambda e, side: f"{e[side + 'ID']}.{e.get(side + 'Instance', 0)}"
    entry = lambda i: actors.get(i, {}).get("gameID", 0)
    damage, taken = [], []
    for e in mc.ref_damage_events(r, None, None):
        src = e.get("sourceID")
        if e["type"] == "damage" and (src in players or src in owner) and e.get("targetID") not in players and e.get("targetID") not in owner:
            damage.append(arc.Damage(r.fs(e["timestamp"]), owner.get(src, src), 0, e.get("amount", 0) + e.get("absorbed", 0), False, who(e, "target"), entry(e["targetID"]), bool(e.get("overkill"))))
    for e in r.events("DamageTaken"):
        src = e.get("sourceID")
        if e["type"] == "damage" and e.get("targetID") in players and src not in players and entry(src):
            taken.append(arc.Taken(r.fs(e["timestamp"]), e["targetID"], who(e, "source"), entry(src), actors[src].get("name", ""),
                                   0 if e.get("abilityGameID") == MELEE else e.get("abilityGameID", 0), 0, 1, 0, False, e.get("amount", 0) + e.get("absorbed", 0), e.get("absorbed", 0)))
    return damage, taken, Side(layout, damage, taken, max(x.t for x in damage))


def log_bounds(layout, r, side, damage):
    """(`place_bounds` of one reference fight, {place: why it has no start}) from what `log_side` read."""
    def near(key, t):
        at = r.near(key, t, NEAR_S)
        return (at[1], at[2]) if at else None
    starts, why = log_starts(layout, side, damage, near)
    return place_bounds(layout.places, side, {b["encounter"] for b in layout.bosses}, log=starts), why


def why_said(why):
    """"second gather, third gather: …" of the reasons of `log_bounds`."""
    by = defaultdict(list)
    for name, reason in why.items():
        by[reason].append(name)
    return "; ".join(f"{', '.join(names)}: {reason}" for reason, names in by.items())
