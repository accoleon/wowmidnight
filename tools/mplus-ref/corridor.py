"""How the reference tank walked a keystone route: the corridor per pull and the packs no log's tank goes near (`mplus-ref corridor`).

A log here is a `Log`: the tank's track and the creatures' first contacts, in key seconds and world yards. The guide's route
pulls are found in each log by the creatures' spawns, so logs that fight the pulls in another order are compared pull by pull.
No file, network or database is read here.
"""
import bisect
import functools
import math
import statistics
from collections import defaultdict, namedtuple

from ways import AGGRO_YD, JUMP_YD, segment_distance, way_distance

Spawn = namedtuple("Spawn", "id entry x y z")
Contact = namedtuple("Contact", "entry t x y last")       # first and last second in the fight, where it was first seen
Visit = namedtuple("Visit", "pull first last end")         # a route pull in one log: first contact, last contact, last blow
Gather = namedtuple("Gather", "pulls leave stand came")    # pulls fought at one stand: when the way to it begins, (x, y), when the tank came there
Gate = namedtuple("Gate", "x y to_x to_y")                 # a `use` of the guide that carries the party
Point = namedtuple("Point", "x y half_width logs")

MATCH_YD = 45.0        # a creature is a spawn of its entry when it is first seen this near it (a patrol walks this far)
CONTACT_GAP_S = 12.0   # a creature of a pull that comes this long after the one before it was brought by something else
STAND_YD = 12.0        # the stand is the place with the most seconds of the tank this near it
JUMP_YD_S = 30.0       # faster than this over more than JUMP_YD is a gate or a release, not a walk
GATE_YD = 60.0         # the tank uses a gate of the guide from this near
GAP_YD = 20.0          # two samples further apart than this: the way between them is read from the party or another log
NOTE_YD = 30.0         # a straight line longer than this is named in the output
JOIN_YD = 15.0         # another way fills a gap when it passes this near both ends
DETOUR = 1.6           # and is no longer than this many times the gap
SAME_WAY_YD = 20.0     # a log whose tank is further from a point than this came another way: it says nothing of the width there
STEP_YD = 15.0         # points of a corridor are at most this far apart
BEND_YD = 2.5          # a point that bends the way by less is left out
WIDTH = (3.0, 12.0)    # yd: the least and the largest half width
STAND_WIDTH = (5.0, 15.0)
LONE_WIDTH = 5.0       # the half width where no other log goes the same way
WIDTH_SHARE = .75      # the half width holds this share of the other logs' tanks
PASSED_YD = 5.0        # a creature a tank walks by this near without a fight is none that fights (a scene, a copy)
PACK_YD = 10.0         # creatures this near each other are one pack
AVOID_YD = 45.0        # the largest distance a creature can notice a member from: a pack every log keeps further away needs no line


def quantile(values, share):
    values = sorted(values)
    return values[min(len(values) - 1, int(share * len(values)))]


def between(points, t0, t1):
    """The samples [(t, x, y)] from t0 to t1, both ends within."""
    return points[bisect.bisect_left(points, (t0,)):bisect.bisect_right(points, (t1, math.inf, math.inf))]


def tracks(ref):
    """{player: [(second, x, y, health)]} of a Warcraft Logs fight: x, y of an event are world (y, -x)."""
    positions = ref.positions()
    return {p: [(s[0], s[2], -s[1], s[4]) for s in positions.get(f"{p}.0", [])] for p in ref.players()}


def walked(logs, gates=()):
    """{log name: its tank's way in pieces [[(x, y)]]}, cut at gates and releases. Where a log has no place of its tank the way is the
    party's, another given log's, or a straight line, as in the corridor."""
    return walked_without(logs, [None], gates)[None]


def walked_without(logs, names, gates=()):
    """{name: `walked` of the logs but the one of that name}. A log's own way is cut, and each other way searched for a hole's bridge, once for all."""
    tanks = {log.name: log.way for log in logs}
    party = {log.name: log.party_ways for log in logs}
    own = {log.name: [[p[1:] for p in piece] for piece in pieces(log.track, gates) if piece] for log in logs}
    out = {}
    for left_out in names:
        given = [way for name, way in tanks.items() if name != left_out]
        out[left_out] = {name: [filled(piece, party[name] + given)[0] for piece in own[name]] for name in tanks if name != left_out}
    return out


# ---------------------------------------------------------------- one log

class Log:
    """One log: `track` [(second, x, y)] of its tank, `party` the tracks of the others, `contacts` of its creatures."""

    def __init__(self, name, track, contacts, spawns, party=()):
        self.name, self.track, self.party = name, sorted(track), [sorted(p) for p in party]
        self.times = [p[0] for p in self.track]
        self.spawn = match_spawns(contacts, spawns)       # spawn id -> Contact

    @functools.cached_property
    def way(self):
        return Way(p[1:] for p in self.track)

    @functools.cached_property
    def party_ways(self):
        return [Way(p[1:] for p in track) for track in self.party]

    def at(self, t):
        """The tank's place at second t: the sample nearest to it."""
        i = bisect.bisect_left(self.times, t)
        return min(self.track[max(0, i - 1):i + 1], key=lambda p: abs(p[0] - t))[1:3]

    def visits(self, pulls):
        """[Visit] of the pulls {number: spawns} the log fights with a third of their creatures or more (creatures linked to them may be missing), in the order of the contacts."""
        out = []
        for number, spawns in pulls.items():
            here = sorted((self.spawn[s] for s in spawns if s in self.spawn), key=lambda c: c.t)
            if not here or len(here) * 3 < len(spawns):
                continue
            last = here[0].t
            for c in here:
                if c.t - last <= CONTACT_GAP_S:
                    last = c.t
            out.append(Visit(number, here[0].t, last, max(c.last for c in here)))
        return sorted(out, key=lambda v: (v.first, v.pull))

    def stand(self, a, b):
        """((x, y), when it came there): the place with the most seconds of the tank within STAND_YD from second a to b."""
        points = between(self.track, a, b)
        if not points:
            return self.at(a), a
        ends = [p[0] for p in points[1:]] + [b]
        spent = [(x, y, min(e - t, 3.0)) for (t, x, y), e in zip(points, ends)]
        tried = spent[::max(1, len(spent) // 200)]
        x, y, _ = max(tried, key=lambda p: sum(w for u, v, w in spent if math.dist((u, v), p[:2]) <= STAND_YD))
        near = [p for p in spent if math.dist(p[:2], (x, y)) <= STAND_YD]
        middle = statistics.median(p[0] for p in near), statistics.median(p[1] for p in near)
        return middle, next((t for t, u, v in points if math.dist((u, v), middle) <= STAND_YD), a)

    def gathers(self, visits):
        """The visits grouped by the stand they are fought at: a pull begun while the one before it lives, and fought at the same place.
        The stand of a group ends with the next group's first blow, whatever of it still lives."""
        groups = []
        for v in visits:
            place = self.stand(v.last, v.end)[0]
            if groups and v.first <= groups[-1][1] and math.dist(place, groups[-1][2]) <= STAND_YD:
                group = groups[-1][0] + [v]
            else:
                groups.append(None)
                group = [v]
            came, end = max(w.last for w in group), max(w.end for w in group)
            groups[-1] = (group, end, self.stand(came, max(came, end))[0])
        out, leave = [], self.track[0][0]
        for i, (group, end, _) in enumerate(groups):
            came, after = max(v.last for v in group), groups[i + 1][0][0].first if i + 1 < len(groups) else math.inf
            stand, at = self.stand(came, min(max(came, end), after) if after > came else max(came, end))
            out.append(Gather([v.pull for v in group], leave, stand, at))
            near = [t for t, x, y in between(self.track, came, after) if math.dist((x, y), stand) <= STAND_YD]
            leave = near[-1] if near else came
        return out


def match_spawns(contacts, spawns):
    """{spawn id: Contact}: each creature is the spawn of its entry nearest to where it was first seen, nearest pairs first."""
    by_entry = defaultdict(list)
    for s in spawns:
        by_entry[s.entry].append(s)
    pairs = sorted((math.dist((c.x, c.y), (s.x, s.y)), s.id, i) for i, c in enumerate(contacts) for s in by_entry.get(c.entry, ()))
    out, used = {}, set()
    for d, spawn, i in pairs:
        if d <= MATCH_YD and spawn not in out and i not in used:
            out[spawn] = contacts[i]
            used.add(i)
    return out


# ---------------------------------------------------------------- a way

def pieces(points, gates=()):
    """The samples cut at every step no tank walks: a release, or a gate of the guide, whose far side then starts the next piece."""
    out = [list(points[:1])]
    for a, b in zip(points, points[1:]):
        d = math.dist(a[1:], b[1:])
        gate = next((g for g in gates if d > JUMP_YD and math.dist(a[1:], g[:2]) <= GATE_YD and math.dist(b[1:], g[2:]) < math.dist(b[1:], g[:2])), None)
        if gate or d > JUMP_YD and d > JUMP_YD_S * (b[0] - a[0]):
            out.append([(a[0], *gate[2:])] if gate else [])
        out[-1].append(b)
    return out


def after_gate(points, gates=()):
    return pieces(points, gates)[-1]


def without_loops(way, near=5.0, reach=math.inf):
    """The way without the parts that come back to a place it already passed; a part that goes further than `reach` from there stays."""
    out, i = [], 0
    while i < len(way):
        out.append(way[i])
        j = i + 1
        for k in range(i + 1, len(way)):
            d = math.dist(way[i], way[k])
            if d > reach:
                break
            if d <= near:
                j = k
        i = j
    return out


def straightened(way, bend=BEND_YD):
    """Douglas-Peucker: the fewest points of the way that keep every other within `bend` of it."""
    if len(way) < 3:
        return list(way)
    d, i = max((segment_distance(p, way[0], way[-1]), n) for n, p in enumerate(way[1:-1], 1))
    if d <= bend:
        return [way[0], way[-1]]
    return straightened(way[:i + 1], bend)[:-1] + straightened(way[i:], bend)


def stepped(way, step=STEP_YD):
    """The way with points added so that no two are further apart than `step`."""
    out = list(way[:1])
    for a, b in zip(way, way[1:]):
        n = max(1, math.ceil(math.dist(a, b) / step))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    return out


class Way:
    """Points [(x, y)] that can bridge a hole of another way: in a grid, so that a search begins at the few near its end, and with every answer kept."""

    def __init__(self, points):
        self.points, self.cells, self.found = list(points), defaultdict(list), {}
        for i, (x, y) in enumerate(self.points):
            self.cells[math.floor(x / JOIN_YD), math.floor(y / JOIN_YD)].append(i)

    def near(self, p):
        """The indices, in order, of the points in the cells around p: every one within JOIN_YD is among them."""
        x, y = math.floor(p[0] / JOIN_YD), math.floor(p[1] / JOIN_YD)
        return sorted(i for u in (x - 1, x, x + 1) for v in (y - 1, y, y + 1) for i in self.cells.get((u, v), ()))

    def bridge(self, a, b):
        """(largest hole, points) of this way's part from a to b with the smallest hole, the first of equals; None without one."""
        if (a, b) not in self.found:
            self.found[a, b] = self._bridge(a, b)
        return self.found[a, b]

    def _bridge(self, a, b):
        way, best, far, tried = self.points, None, math.dist(a, b), None
        for i in self.near(a):
            p = way[i]
            if math.dist(a, p) > JOIN_YD or i and math.dist(a, way[i - 1]) < math.dist(a, p):
                continue
            again, tried = tried == i - 1 and way[i - 1] == p, i
            if again:       # the tank stands: the part from here is the one from the sample before
                continue
            part, length = [a], 0.0
            for k in range(i, len(way)):
                q = way[k]
                length += math.dist(part[-1], q)
                if length > far * DETOUR + JOIN_YD:
                    break
                part.append(q)
                if math.dist(b, q) <= JOIN_YD:
                    hole = max(math.dist(x, y) for x, y in zip(part, [*part[1:], b]))
                    if hole < far * .7 and (best is None or hole < best[0]):
                        best = (hole, part[1:])
                    break
        return best


def bridge(a, b, ways):
    """The points between a and b read from the ways [Way or [(x, y)]]: the part with the smallest hole that passes both, without its loops, else none."""
    found = [got for way in ways if (got := (way if isinstance(way, Way) else Way(way)).bridge(a, b))]
    return without_loops(min(found, key=lambda x: x[0])[1]) if found else []


def filled(way, ways):
    """(way, holes): each step longer than GAP_YD filled from `ways`; `holes` are the ones (a, b) longer than NOTE_YD that none fills."""
    out, holes = list(way[:1]), []
    for a, b in zip(way, way[1:]):
        if math.dist(a, b) > GAP_YD:
            part = [a, *bridge(a, b, ways), b]
            out += part[1:-1]
            holes += [(p, q) for p, q in zip(part, part[1:]) if math.dist(p, q) > NOTE_YD]
        out.append(b)
    return out, holes


# ---------------------------------------------------------------- the corridor

def read(logs, pulls):
    """{log name: (visits by pull, gathers by pull)}."""
    out = {}
    for log in logs:
        visits = log.visits(pulls)
        out[log.name] = {v.pull: v for v in visits}, {p: g for g in log.gathers(visits) for p in g.pulls}
    return out


def pull_ways(log, seen, number, gates=()):
    """The tank's ways of one pull: `to` as samples, `drag` as samples, both of the log's own order. The way to a pull starts at the
    last contact of the pull before it in the gather, at the stand before for the first."""
    visits, gathers = seen
    v, g = visits[number], gathers[number]
    before = [visits[p].last for p in g.pulls if (visits[p].last, p) < (v.last, number)]
    start = max(before, default=g.leave)
    to = after_gate(between(log.track, start, max(start, v.last)) or [(v.last, *log.at(v.last))], gates)
    drag = []
    if number == last_of(g, visits):
        drag = after_gate(between(log.track, max(start, v.last), g.came))
    return to, drag


def corridor(logs, pulls, gates=()):
    """[(pull, kind, [Point])] and [note] of a route {pull: [spawn id]}. The first log is the reference; a pull it does not fight is
    read from the next log that does. Every pull has a `stand`; the last pull of a gather has the `drag` to it."""
    seen, out, notes, end = read(logs, pulls), [], [], None
    tanks = [Way(p[1:] for p in log.track) for log in logs]
    for number in pulls:
        fought = [log for log in logs if number in seen[log.name][0]]
        if not fought:
            notes.append(f"pull {number}: no log fights it: no corridor")
            continue
        base, others = fought[0], fought[1:]
        if base is not logs[0]:
            notes.append(f"pull {number}: read from log {base.name}, {logs[0].name} does not fight it")
        visits, gathers = seen[base.name]
        visit, gather = visits[number], gathers[number]
        around = [g for g in (seen[logs[0].name][1].get(n) for n in neighbours(number, seen[logs[0].name][1])) if g]
        shared = base is not logs[0] and len(around) == 2 and around[0] is around[1]     # the reference fights the pulls around it at one stand
        ways = [window(log.track, seen[log.name], number, gates) for log in others]
        party = [Way(p[1:] for p in between(track, gather.leave, max(gather.came, visit.last) + 6)) for track in base.party]
        to, drag = pull_ways(base, seen[base.name], number, gates)
        way = without_loops([p[1:] for p in to if p[0] < visit.first]) + without_loops([p[1:] for p in to if p[0] >= visit.first], reach=STAND_YD)
        if end is None:
            way = [g[2:] for g in gates if GAP_YD / 4 < math.dist(g[2:], way[0]) <= JUMP_YD * 2][:1] + way
        elif base is not logs[0]:
            near = min(range(len(way)), key=lambda i: math.dist(end, way[i]))
            way = way[near:]
        if end and 2 < math.dist(end, way[0]) and (math.dist(end, way[0]) <= JUMP_YD or bridge(end, way[0], party + tanks)):
            way = [end, *way]
        kinds, last = [("to", way)], not shared and number == last_of(gather, visits)
        stand = around[0].stand if shared else gather.stand
        if last and any(math.dist(p[1:], stand) > STAND_YD for p in drag):
            kinds.append(("drag", without_loops([way[-1], *(p[1:] for p in drag), stand])))
        for kind, points in kinds:
            points, holes = filled(points, party + tanks)
            notes += [f"pull {number} {kind}: no log has a place of its tank for {math.dist(a, b):.0f} yd from ({a[0]:.0f}, {a[1]:.0f}) to "
                      f"({b[0]:.0f}, {b[1]:.0f}): a straight line" for a, b in holes]
            out.append((number, kind, [Point(*p, *width(p, ways)) for p in stepped(straightened(points))]))
        own = [d for d in (math.dist(p[1:], stand) for p in between(base.track, gather.came, max(visits[p].end for p in gather.pulls)))
               if d <= STAND_YD * 1.5]
        same = [d for d in (math.dist(seen[log.name][1][number].stand, stand) for log in others) if d <= SAME_WAY_YD]
        half = max(quantile(v, WIDTH_SHARE) if v else 0 for v in (own, same))
        out.append((number, "stand", [Point(*stand, min(STAND_WIDTH[1], max(STAND_WIDTH[0], half)), len(same))]))
        end = stand if last else way[-1]
    return out, notes


def neighbours(number, fought):
    """The pulls next to `number` before and after it that the log fights."""
    return [max((n for n in fought if n < number), default=None), min((n for n in fought if n > number), default=None)]


def last_of(gather, visits):
    return max(gather.pulls, key=lambda p: (visits[p].last, p))


def window(track, seen, number, gates):
    """The way of another log's tank to the gather that holds the pull, and to its stand."""
    visits, gathers = seen
    g = gathers[number]
    return [p[1:] for p in after_gate(between(track, g.leave, max(g.came, visits[number].last)), gates)]


def width(p, ways):
    """(half width, logs that go the same way) at a point: it holds WIDTH_SHARE of the other logs' tanks."""
    d = [x for x in (way_distance(p, w) for w in ways) if x <= SAME_WAY_YD]
    return (min(WIDTH[1], max(WIDTH[0], quantile(d, WIDTH_SHARE))) if d else LONE_WIDTH), len(d)


def narrowed(rows, sleeping):
    """The corridor with every half width cut so that its edge stays out of the notice of a creature left asleep; `sleeping(pull)`
    gives those [Spawn]. A point the tank itself walked nearer to one keeps the least width."""
    out = []
    for number, kind, points in rows:
        near = sleeping(number)
        room = [min((math.dist(p[:2], (s.x, s.y)) for s in near), default=math.inf) - AGGRO_YD for p in points]
        out.append((number, kind, [p._replace(half_width=min(p.half_width, max(WIDTH[0], r))) for p, r in zip(points, room)]))
    return out


# ---------------------------------------------------------------- the packs on no pull

def packs(spawns, near=PACK_YD):
    """The spawns grouped by the distance between neighbours, in the order of the lowest id."""
    left, out = sorted(spawns), []
    while left:
        group, rest = [left.pop(0)], None
        while rest is None or rest:
            rest = [s for s in left if any(math.dist((s.x, s.y, s.z), (g.x, g.y, g.z)) <= near for g in group)]
            group += rest
            left = [s for s in left if s not in rest]
        out.append(sorted(group))
    return out


def avoided(logs, spawns, on_route, entries, gates=()):
    """[(keep yd, [Spawn], logs that leave it alone)] of the packs on no pull of the route: the least distance the tanks of those logs have
    from a creature of it, along their ways as `walked` fills them. `entries`: the creatures that fight."""
    ways, out = {name: [stepped(way) for way in parts] for name, parts in walked(logs, gates).items()}, []
    for pack in packs([s for s in spawns if s.entry in entries and s.id not in on_route]):
        passed = [log.name for log in logs if not any(s.id in log.spawn for s in pack)]
        keep = min((way_distance((s.x, s.y), way) for name in passed for way in ways[name] for s in pack), default=math.inf)
        if PASSED_YD < keep <= AVOID_YD:
            out.append((keep, pack, passed))
    return out
