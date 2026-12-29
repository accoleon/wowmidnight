"""The phases of one side, a log or a key of ours, by the `phase` lines of its route in the dungeon guide (RULE).

A side is read into its creatures {creature: (entry, first blow, died or None, x, y, spawn or 0)} in key seconds and the places of its
tank [(second, x, y)]; `read` cuts both by one rule. A key's route is the one its party was given, a log's is `log-<run id>`. A creature
is the spawn the party's own rows name (ours `pull engaged`), else the spawn of its entry nearest to where it was first seen
(`<guide>.spawns.tsv`, mplus-ref's pairing). The controller's `stand` row of our chain is its own order: `order`, compared with no log.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
import hashlib
import math
import os
import pickle
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
for folder in ("mplus-run", "mplus-ref", "dungeon-guide"):
    if str(HERE.parent / folder) not in sys.path:
        sys.path.append(str(HERE.parent / folder))

import archive as arc  # noqa: E402
import compile_dungeon_guide as cdg  # noqa: E402
import places  # noqa: E402
import route as rte  # noqa: E402

MC = None
RADIUS_YD = 10.0        # a tank this near the marked stand point is at it, where the phase line holds no radius
HALT_YD, HALT_S = 5.0, 2.0      # PACKED: a tank that moves less than this in this long has stopped
STAY_YD, STAY_S = 20.0, 10.0    # and stands there when it stays this near for this long: it shifts as it fights, a halt of the way ends in a walk
ON_TANK, ON_TANK_YD = 2 / 3, 10.0      # the pack is at the tank when this share of its living creatures is this near it
SEEN_S = 2.0            # a creature's place is its sample at most this far from the second asked for
RULE = (f"phases: the route's `phase` lines in the dungeon guide. A phase begins at the first blow on a creature it marks and ends at the last death of "
        f"one; a gather's stand begins at the first second from its begin at which the tank is within the marked radius of the marked "
        f"stand point ({RADIUS_YD:g} yd where the line holds none), also while packs still arrive; a way runs from the end before it to the next begin")
PACKED = (f"pack at the tank: from the gather's begin to the first second the tank stops (under {HALT_YD:g} yd in the next {HALT_S:g} s, within {STAY_YD:g} yd for "
          f"{STAY_S:g} s or until the pack is dead) with two thirds of the gather's living creatures within {ON_TANK_YD:g} yd of it; the stand and every other figure leave it out")


# ---------------------------------------------------------------- the guide

@functools.lru_cache(maxsize=8)
def _guide(path, stamp):
    problems = cdg.Problems()
    with open(path, encoding="utf-8") as f:
        guide = cdg.parse_text(f.read(), path, problems)
    if guide is None:
        raise MC.Fail(f"{path} does not parse: " + "; ".join(f"{line}: {what}" for _, line, what in problems.items[:3]))
    return guide


@functools.lru_cache(maxsize=8)
def _spawns(path, stamp):
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            spawn, entry, x, y, z = line.split("\t")[:5]
            out[int(spawn)] = rte.cor.Spawn(int(spawn), int(entry), float(x), float(y), float(z))
    return out


def files(layout):
    """(the guide, the spawns beside it) of a data file; None for one it has not."""
    path = layout.path("guide")
    if not path or not path.is_file():
        return None, None
    table = path.with_suffix(".spawns.tsv")
    return path, table if table.is_file() else None


@functools.cache
def _code():
    """The state of everything that reads a guide: this file, the guide's compiler and what that imports."""
    state = hashlib.sha256(repr(sys.version_info[:2]).encode())
    for f in (Path(__file__).resolve(), *(p for folder in ("dungeon-guide", "guide-compiler", "mplus-ref", "lib") for p in sorted((HERE.parent / folder).glob("*.py")))):
        state.update(f"{f.name} {f.stat().st_size} ".encode() + f.read_bytes())
    return state.digest()


@functools.cache
def _kept_route(path, table, name):
    """`_read_route` of a guide, kept under $RUNTIME_ROOT/cache/mplus-compare until the guide, its spawns or the code that reads them changes: a
    guide takes a second to parse. A route without phases is not kept."""
    state = hashlib.sha256(_code() + str(path).encode())
    for f in filter(None, (path, table)):
        state.update(hashlib.sha256(f.read_bytes()).digest())
    kept = MC.runtime_root() / "cache" / "mplus-compare" / f"route-{path.stem}-{name.replace('/', '-')}-{state.hexdigest()[:24]}.pickle"
    try:
        return pickle.loads(kept.read_bytes()), None
    except Exception:       # no entry, or one that cannot be read
        pass
    way, why = _read_route(path, table, name)
    if way:
        try:
            kept.parent.mkdir(parents=True, exist_ok=True)
            part = kept.with_suffix(f".{os.getpid()}")
            part.write_bytes(pickle.dumps(way))
            part.replace(kept)
        except OSError:
            pass
    return way, why


def route(layout, name):
    """(SimpleNamespace(name, phases [dict(kind, name, chain, spawns, point, radius, entry)], spawns {id: Spawn}), None), or (None, why it has no phases)."""
    path, table = files(layout)
    if path is None:
        return None, f"the data file {layout.file.name} names no guide"
    way, why = _kept_route(path, table, name)
    # the caller names each boss phase's creature in its own copy
    return way and SimpleNamespace(name=way.name, phases=[dict(p) for p in way.phases], spawns=way.spawns), why


def _read_route(path, table, name):
    guide = _guide(str(path), path.stat().st_mtime_ns)
    routes = {"default": 0} | {r.name: r.id for r in guide.named_routes}
    if name not in routes:
        return None, f"{path.name} has no route {name}"
    rid = routes[name]
    mine = [p for p in guide.phases if p.route == rid and p.kind != "boss_phase"]
    if not mine:
        return None, f"{path.name} marks no phases of route {name}"
    pulls = {r.number: r.spawns for r in guide.routes if r.route == rid and r.difficulty == cdg.ROUTE_DIFFICULTIES["keystone"]}
    on_route = {s for v in pulls.values() for s in v}
    chains = {p.chain: p.spawns for p in guide.pulls if p.route == rid}
    out = []
    for p in mine:
        got = [s for s in chains.get(p.chain, ()) if s in on_route] if p.chain else [s for n in p.pulls for s in pulls.get(n, ())]
        point = cdg.gather_point(guide, p) if p.kind == "gather" else None
        out.append(dict(kind=p.kind, name=p.name, chain=p.chain, spawns=frozenset(got), point=point and tuple(point[:2]), radius=p.radius or RADIUS_YD, entry=p.entry))
    return SimpleNamespace(name=name, phases=out, spawns=_spawns(str(table), table.stat().st_mtime_ns) if table else {}), None


# ---------------------------------------------------------------- the rule

def identify(way, creatures):
    """{creature: spawn} of the creatures that are spawns a phase marks, and of the others of the route's spawns table."""
    marked = {s for p in way.phases for s in p["spawns"]}
    out = {k: c[5] for k, c in creatures.items() if c[5]}
    taken = set(out.values())
    loose = [SimpleNamespace(key=k, entry=c[0], t=c[1], x=c[3], y=c[4]) for k, c in sorted(creatures.items(), key=lambda x: (x[1][1], str(x[0])))
             if k not in out and c[3] is not None]
    spawns = [way.spawns[s] for s in sorted(marked - taken) if s in way.spawns]
    for spawn, c in rte.paired(loose, [s for s in spawns if s.entry in {c.entry for c in loose}]).items():
        out[c.key] = spawn
    return out


def arrival(track, point, radius, lo, hi):
    """(the first second from `lo` to `hi` at which the tank is within `radius` of `point`, its nearest distance in them or None
    without a place of it then)."""
    track = [list(p) for p in track]
    start = MC.near_sample(track, lo, 1.0)
    held = ([(lo, start[1], start[2])] if start else []) + [p for p in track if lo <= p[0] <= hi]
    near = None
    for p in held:
        d = math.dist((p[1], p[2]), point)
        if d <= radius:
            return p[0], d
        near = d if near is None else min(near, d)
    return None, near


def standing(track, pack, place, lo, hi):
    """The first second from `lo` to `hi` at which the tank of `track` [(s, x, y)] stops with its pack on it (PACKED), or None. `pack`: [(creature,
    died or None)]; `place(creature, s)`: its (x, y) then, None unseen; an unseen creature is not on the tank."""
    held, last = [p for p in track if lo <= p[0] <= hi + STAY_S], 0
    for i, (t, *here) in enumerate(held):
        if t > hi:
            return None
        until, last = max(min(t + STAY_S, hi), t + HALT_S), max(last, i)
        while last + 1 < len(held) and held[last + 1][0] <= until:
            last += 1
        if held[last][0] < t + (until - t) / 2 or \
                any(math.dist(p[1:3], here) > (HALT_YD if p[0] <= t + HALT_S else STAY_YD) for p in held[i + 1:last + 1]):
            continue
        living = [k for k, died in pack if died is None or died > t]
        near = sum((at := place(k, t)) is not None and math.dist(at, here) <= ON_TANK_YD for k in living)
        if living and near >= ON_TANK * len(living) - 1e-9:
            return t
    return None


def read(way, creatures, track, end, place):
    """The phases of one side in the route's order: dict(kind, name, chain, keys, marked, begin, stand, end, died (all of them), nearest,
    why (a gather without a stand), pack_at_tank (the second PACKED is about; `place`: as in `standing`)). A phase nothing of which was struck has no begin."""
    spawn = identify(way, creatures)
    out = []
    for p in way.phases:
        if p["kind"] == "boss":
            keys = [k for k, c in creatures.items() if c[0] == p["creature"]]
        else:
            keys = [k for k, s in spawn.items() if s in p["spawns"]]
        keys.sort(key=lambda k: (creatures[k][1], str(k)))
        deaths = [creatures[k][2] for k in keys if creatures[k][2] is not None]
        out.append(dict(kind=p["kind"], name=p["name"], chain=p["chain"], point=p["point"], radius=p["radius"], keys=keys, marked=1 if p["kind"] == "boss" else len(p["spawns"]),
                        begin=creatures[keys[0]][1] if keys else None, end=max(deaths, default=None), died=bool(keys) and len(deaths) == len(keys),
                        stand=None, nearest=None, why=None, pack_at_tank=None))
    begins = sorted(x["begin"] for x in out if x["begin"] is not None)
    for i, x in enumerate(out):
        if x["kind"] == "way":
            x["begin"] = next((o["end"] for o in reversed(out[:i]) if o["end"] is not None), None)
            later = next((o["begin"] for o in out[i + 1:] if o["begin"] is not None), None)
            x["end"] = later
            continue
        if x["kind"] != "gather" or x["begin"] is None:
            continue
        hi = x["end"] if x["died"] else next((b for b in begins if b > x["begin"]), end)
        at, near = arrival(track, x["point"], x["radius"], x["begin"], hi)
        x["pack_at_tank"] = standing(track, [(k, creatures[k][2]) for k in x["keys"]], place, x["begin"], hi)
        x["stand"], x["nearest"] = at, None if at is not None else near
        if at is None:
            x["why"] = "no positions of the tank" if near is None else f"never at the marked stand, nearest {near:.1f} yd"
    return out


def bounds(read_phases):
    """[(name, from, to)] of the phases a side began, in the order it began them: each runs to the next one's begin."""
    began = sorted((x for x in read_phases if x["begin"] is not None and x["kind"] != "way"), key=lambda x: x["begin"])
    ways = [x for x in read_phases if x["kind"] == "way" and x["begin"] is not None]
    got = sorted(began + ways, key=lambda x: x["begin"])
    return [(x["name"], x["begin"], got[i + 1]["begin"] if i + 1 < len(got) else None) for i, x in enumerate(got)]


# ---------------------------------------------------------------- a log

def world(sample):
    """(x, y) of the world from a sample [s, x, y, ...] of a Warcraft Logs place."""
    return sample[2], -sample[1]


def log_track(r, member):
    """A logged member's places [(second, x, y)] in the world's coordinates, from every cached page with resources."""
    return [[p[0], *world(p)] for p in r.positions().get(f"{member}.0", [])]


def log_creatures(r, fight, damage, taken_from=None):
    """{creature: (entry, first blow, died, x, y, 0)} of one log. `fight`: places.Side; died: a killing blow or a Deaths event."""
    first = {}
    for x in damage:
        first[x.target] = min(first.get(x.target, x.t), x.t)
    killed = dict(fight.killed)
    for e in r.events("Deaths", "Enemies", check=False):
        if e["type"] == "death":
            killed.setdefault(f"{e['targetID']}.{e.get('targetInstance', 0)}", r.fs(e["timestamp"]))
    positions = r.positions()
    out = {}
    for key, t in first.items():
        at = r.near(key, t, 5.0) or next(iter(positions.get(key) or ()), None)
        out[key] = (fight.entry[key], t, killed.get(key), *(world(at) if at else (None, None)), 0)
    return out


def of_log(layout, r, side=None):
    """(phases, creatures, why none) of one log. `side`: (damage, places.Side) already read."""
    name = f"log-{r.record.get('run_id')}"
    way, why = route(layout, name)
    if way is None:
        return [], {}, why
    if side is None:
        damage, _, fight = places.log_side(MC, layout, r)
    else:
        damage, fight = side
    bosses(way, layout)
    creatures = log_creatures(r, fight, damage)
    tank = next(iter(r.by_role("tank")), None)
    track = log_track(r, tank)
    seen = lambda k, t: world(at) if (at := r.near(k, t, SEEN_S)) else None  # noqa: E731
    return read(way, creatures, track, fight.n, seen), creatures, None


def bosses(way, layout):
    """Sets the creature of each boss phase: its `phase` line names the creature, or the encounter of the data file."""
    for p in way.phases:
        p["creature"] = layout.creature.get(p["entry"], p["entry"])


# ---------------------------------------------------------------- a key

def key_creatures(path, key, rows, fight):
    """{creature: (entry, first blow, died, x, y, spawn)} of one key of ours. died: a killing blow or a `creature_combat` row that
    ended killed or yielded."""
    ours = MC.Ours(str(path))
    second = lambda t: (t - key.start_ms) / 1000  # noqa: E731
    hi = key.start_ms + int(rows.end * 1000)
    first = {}
    for x in rows.damage:
        first[x.target] = min(first.get(x.target, x.t), x.t)
    killed, sampled = dict(fight.killed), {}
    have = {n for n, in ours.q("select name from sqlite_master")}
    if "creature_combat" in have:
        for guid, b, how in ours.q("select u.guid, c.end_ms, c.end_by from creature_combat c join unit u on u.id=c.unit "
                                   "where c.run_id=? and c.instance_id=? and c.begin_ms between ? and ? order by c.begin_ms",
                                   key.run, key.instance, key.start_ms, hi):
            if how in ("killed", "yielded") and b is not None and b <= hi:
                killed.setdefault(guid, second(b))
    if "creature_sample" in have:   # the first sample of each creature: where it was first seen
        for guid, x, y, _ in ours.q("select u.guid, s.x/100.0, s.y/100.0, min(s.t) from creature_sample s join unit u on u.id=s.unit "
                                    "where s.instance_id=? and s.run_id=? and s.t between ? and ? group by s.unit", key.instance, key.run, key.start_ms, hi):
            sampled[guid] = (x, y)
    engaged = {}
    for e in rows.engaged:
        engaged.setdefault(e.creature, e)
    out = {}
    for guid, t in first.items():
        e = engaged.get(guid)
        at = sampled.get(guid) or ((e.x, e.y) if e and e.x is not None else (None, None))
        out[guid] = (fight.entry[guid], t, killed.get(guid), at[0], at[1], e.spawn if e else 0)
    return out


def key_places(path, key, rows):
    """`place` of `standing` for one key of ours, from its creature samples."""
    ours, tracks = MC.Ours(str(path)), {}
    if ours.q("select 1 from sqlite_master where name='creature_sample'"):
        for guid, t, x, y in ours.q("select u.guid, (s.t-?)/1000.0, s.x/100.0, s.y/100.0 from creature_sample s join unit u on u.id=s.unit "
                                    "where s.instance_id=? and s.run_id=? and s.t between ? and ? order by s.t",
                                    key.start_ms, key.instance, key.run, key.start_ms, key.start_ms + int(rows.end * 1000)):
            tracks.setdefault(guid, []).append([t, x, y])
    return lambda k, t: (at[1], at[2]) if (at := MC.near_sample(tracks.get(k), t, SEEN_S)) else None


def of_key(layout, path, key, rows, fight=None):
    """(phases, creatures, why none) of one key of ours; each phase of a chain also has `order`, the second of the chain's `stand` row."""
    way, why = route(layout, key.route or "default")
    if way is None:
        return [], {}, why
    fight = fight or places.Side(layout, rows.damage, [x for x in rows.taken if x.entry], rows.end)
    bosses(way, layout)
    creatures = key_creatures(path, key, rows, fight)
    out = read(way, creatures, rows.positions, rows.end, key_places(path, key, rows))
    tank = key.role("tank")
    for x in out:
        x["order"] = next((c.t for c in rows.chains if c.chain == x["chain"] and c.result == "stand" and c.guid == tank), None) if x["chain"] else None
    return out, creatures, None


def said(read_phases, label):
    """The notes of the gathers of a side whose tank is not at its marked stand."""
    return [f"{label}: {x['name']}: {x['why']}" for x in read_phases if x["why"]]


# ---------------------------------------------------------------- the stand points of a guide, from the log of a route

def fought_at(track, deaths, centre):
    """Of the tank's places at the deaths [s] of a gather's creatures, the one with the most of the others within RADIUS_YD, the one
    nearest `centre` among equals."""
    held = [(at[-1][1], at[-1][2]) for t in deaths if (at := [p for p in track if t - 3 <= p[0] <= t])]
    if not held:
        return None
    best = max(held, key=lambda a: (sum(math.dist(a, b) <= RADIUS_YD for b in held), -math.dist(a, centre)))
    near = [b for b in held if math.dist(best, b) <= RADIUS_YD / 2]
    return tuple(sorted(p[i] for p in near)[len(near) // 2] for i in (0, 1))


def propose_points(layout, name, r, every=False):
    """[(phase, (x, y, z), how)] for the gathers of route `name` whose point is 0 0 0 (`every`: all gathers), from the log `r`: where its
    tank stands when the gather's creatures die; for a gather it leaves unfought (under half of them die), its nearest pass by the pack."""
    way, why = route(layout, name)
    if way is None:
        raise MC.Fail(why)
    damage, _, fight = places.log_side(MC, layout, r)
    bosses(way, layout)
    creatures = log_creatures(r, fight, damage)
    spawn = identify(way, creatures)
    tank = next(iter(r.by_role("tank")), None)
    track = log_track(r, tank)
    out = []
    for p in way.phases:
        if p["kind"] != "gather" or not every and p["point"] != (0.0, 0.0):
            continue
        pack = [way.spawns[s] for s in p["spawns"] if s in way.spawns]
        if not pack or not track:
            out.append((p, None, "no spawns of the gather in the table" if not pack else "no positions of the tank"))
            continue
        centre = tuple(sum(getattr(s, a) for s in pack) / len(pack) for a in ("x", "y"))
        mine = [creatures[k] for k, s in spawn.items() if s in p["spawns"]]
        deaths = [c[2] for c in mine if c[2] is not None]
        point = fought_at(track, deaths, centre) if 2 * len(deaths) >= len(pack) else None
        if point:
            how = f"the log's tank at the gather's deaths, {min(deaths):.0f}-{max(deaths):.0f} s"
        else:
            nearest = min(track, key=lambda s: math.dist((s[1], s[2]), centre))
            point = (nearest[1], nearest[2])
            how = f"the log leaves the gather unfought: its tank's nearest pass, {math.dist(point, centre):.0f} yd from the pack's centre"
        out.append((p, (round(point[0], 1), round(point[1], 1), round(min(pack, key=lambda s: math.dist((s.x, s.y), point)).z, 1)), how))
    return out
