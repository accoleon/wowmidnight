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


def place_bounds(places, side, killed, pulls=None, log=None, shift=0):
    """[(name, from, to)]: a place runs from its first blow to the first blow of the next one. `pulls`: route pull -> second of
    its first engagement (ours); `log`: the reference run id whose `log_fight_s` a place gives."""
    starts, boss_end, last = [], 0, None
    for p in places:
        t = None
        if p.get("boss"):
            t = side.boss.get(p["boss"], (None, None))[0]
            boss_end = last = side.boss[p["boss"]][1] if p["boss"] in killed and p["boss"] in side.boss else None
        elif p.get("after"):
            t = side.boss[p["after"]][1] if p["after"] in killed and p["after"] in side.boss else None
        elif log and log in p.get("log_fight_s", {}):
            t = p["log_fight_s"][log] + shift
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


def log_shift(record):
    """Key seconds of a fight second 0. The stored clock is the clear time less the log's end, and the clear time holds the death
    penalties: the penalty that puts the log's start within 12 s before the key's start is the one that was paid."""
    clock, deaths = record["clock"]["fight_start_minus_run_start_s"], len(record.get("deaths") or [])
    fits = [clock - p * deaths for p in (15, 5, 0) if -12 <= clock - p * deaths <= 0]
    if not fits:
        raise Fail(f"the stored clock of {record['run_id']} ({clock} s, {deaths} deaths) puts no log start before the key's start")
    return fits[0]


def key_bounds(layout, rows, side):
    """(place_bounds of one key of ours from its rows, {route pull: second of its first engagement})."""
    way, killed = layout.route(rows.key.route), {e.encounter for e in rows.encounters if e.result == "kill"}
    first_pull = {}
    for e in rows.engaged:
        if e.spawn in way:
            first_pull.setdefault(way[e.spawn], e.t)
    places = [p | {"pulls": p["pulls"].get(rows.key.route, [])} if "pulls" in p else p for p in layout.places]
    return place_bounds(places, side, killed, pulls=first_pull)


def log_side(mc, layout, r):
    """(shift, damage, taken, Side) of one reference fight in key seconds; `mc` is the mplus-compare module."""
    players, owner, (actors, _) = r.players(), r.owner(), r.master()
    shift = log_shift(r.record) if "clock" in r.record else 0
    who = lambda e, side: f"{e[side + 'ID']}.{e.get(side + 'Instance', 0)}"
    entry = lambda i: actors.get(i, {}).get("gameID", 0)
    damage, taken = [], []
    for e in mc.ref_damage_events(r, 0, None):
        src = e.get("sourceID")
        if e["type"] == "damage" and (src in players or src in owner) and e.get("targetID") not in players and e.get("targetID") not in owner:
            damage.append(arc.Damage(r.fs(e["timestamp"]) + shift, owner.get(src, src), 0, e.get("amount", 0) + e.get("absorbed", 0), False, who(e, "target"), entry(e["targetID"]), bool(e.get("overkill"))))
    for e in r.events("DamageTaken"):
        src = e.get("sourceID")
        if e["type"] == "damage" and e.get("targetID") in players and src not in players and entry(src):
            taken.append(arc.Taken(r.fs(e["timestamp"]) + shift, e["targetID"], who(e, "source"), entry(src), actors[src].get("name", ""),
                                   0 if e.get("abilityGameID") == MELEE else e.get("abilityGameID", 0), 0, 1, 0, False, e.get("amount", 0) + e.get("absorbed", 0), e.get("absorbed", 0)))
    return shift, damage, taken, Side(layout, damage, taken, max(x.t for x in damage))
