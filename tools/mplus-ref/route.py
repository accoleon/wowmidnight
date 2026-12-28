"""The keystone route a logged run played, as pulls of a dungeon guide (`mplus-ref route`).

A creature of the log is a `Creature`: its first and last blow, where it was first seen and when it died, in key seconds and world
yards. Each is paired to a creature spawn, the packs of the spawns that died are the route's pulls in the order of their first blows,
and the pulls fought at one stand of the tank are one gather. No file, network or database is read here.
"""
import math
import re
from collections import Counter, defaultdict, namedtuple

import corridor as cor
from ways import AGGRO_YD, segment_distance, way_distance

Creature = namedtuple("Creature", "key entry t x y last died")          # died: the second of its death, None when the log has none
Boss = namedtuple("Boss", "entry first last")
Pull = namedtuple("Pull", "number spawns first last into lives extra")  # last: of the pack's first blows; lives: its last blow; extra: not in the log
Gather = namedtuple("Gather", "pulls first came stand until")           # stand (x, y); the tank is there from `came` to `until`
Lust = namedtuple("Lust", "t spell pull boss after")                    # after: seconds from the pull's (the boss's) first blow
Built = namedtuple("Built", "pulls gathers lusts left lost passages forces elsewhere", defaults=((),))

DRAG_YD = 200.0        # a creature dragged with a pack is first struck at most this far from its spawn
SAME_FIGHT_S = 120.0   # and at most this long before or after a creature of that pack
HALF = .5              # the share of a pack that has to be paired for a dragged creature to be one of it
SAME_WALK_S = 35.0     # a pull struck this soon after the last first blow of a gather that still lives is drawn to it
CARRY_KEYS = 20        # the key level from which a carried pull is carried
CONCEAL_S = 15.0       # Shroud of Concealment
BESIDE_YD = 45.0       # a tank this near the first and the last point of a passage may be walking it: it is when its way comes within `cor.SAME_WAY_YD` of every point
WALK_S = 90.0          # from the first point to the last within this time

LUSTS = {2825: "Bloodlust", 32182: "Heroism", 80353: "Time Warp", 264667: "Primal Rage", 390386: "Fury of the Aspects"}
CONCEAL = 114018


# ---------------------------------------------------------------- creatures and spawns

def paired(creatures, spawns):
    """{spawn id: Creature}. First each creature is the spawn of its entry nearest to where it was first seen (`cor.match_spawns`). A creature
    that was dragged before its first blow is then the free spawn of its entry in a pack the same fight holds at least half of, and one
    without such a pack the nearest free spawn of its entry within DRAG_YD."""
    out = cor.match_spawns(creatures, spawns)
    spot = {s.id: s for s in spawns}
    pack_of = {s.id: n for n, pack in enumerate(cor.packs(spawns)) for s in pack}
    size, by_entry = Counter(pack_of.values()), defaultdict(list)
    for s in spawns:
        by_entry[s.entry].append(s.id)
    far = lambda c, sp: math.dist((c.x, c.y), spot[sp][2:4])

    def beside(c, sp):
        """The share of the other creatures of sp's pack that are paired and were struck about when c was."""
        others = size[pack_of[sp]] - 1
        same = sum(pack_of[o] == pack_of[sp] and o != sp and abs(d.t - c.t) <= SAME_FIGHT_S for o, d in out.items())
        return same / others if others else 0

    for alone in (False, True):
        placed = {id(c): sp for sp, c in out.items()}
        loose = [c for c in creatures if id(c) not in placed or not alone and far(c, placed[id(c)]) > cor.PACK_YD and beside(c, placed[id(c)]) < HALF]
        while loose:
            best = min(((far(c, sp), sp, i) for i, c in enumerate(loose) for sp in by_entry[c.entry]
                        if sp not in out and far(c, sp) <= DRAG_YD and (alone or beside(c, sp) >= HALF)), default=None)
            if not best:
                break
            c = loose.pop(best[2])
            if had := next((sp for sp, d in out.items() if d is c), None):
                del out[had]
            out[best[1]] = c
    return out


# ---------------------------------------------------------------- the route

def built(log, creatures, spawns, bosses, forces, lusts=(), also=(), passages=(), without=()):
    """The `Built` route of a log. `log`: its `cor.Log`, whose tank gives the stands; `creatures`: those that fight, without the bosses;
    `bosses` [Boss] in the order of the guide; `forces` {entry: enemy forces of one}; `lusts` [(second, spell)]; `also`: spawns the log's
    party passes unfought and ours fights, each pack a pull where the tank came nearest to it; `passages`: the guide's, of any route;
    `without`: spawns left out. `lost`: the creatures that died, are worth forces and have no spawn."""
    spot = {s.id: s for s in spawns}
    pairs = paired(creatures, [s for s in spawns if s.entry in {c.entry for c in creatures}])
    dead = {sp: c for sp, c in pairs.items() if c.died is not None and sp not in without}
    placed = {id(c) for c in pairs.values()}
    lost = [c for c in creatures if c.died is not None and forces.get(c.entry) and id(c) not in placed]
    left = {sp: c for sp, c in pairs.items() if c.died is None}
    fights = {c.entry for c in creatures} | {spot[sp].entry for sp in also}
    rows = []
    for pack in cor.packs([s for s in spawns if s.entry in fights]):
        ids = [s.id for s in pack]
        if extra := [sp for sp in ids if sp in also and sp not in dead]:
            t = passed_at(log.track, [spot[sp][2:4] for sp in extra], bosses[-1].first if bosses else math.inf)
            rows.append((t, t, t, extra, True))
        fought = sorted((sp for sp in ids if sp in dead), key=lambda sp: (dead[sp].t, sp))
        if fought:
            rows.append((dead[fought[0]].t, max(dead[sp].t for sp in fought), max(dead[sp].last for sp in fought), fought, False))
    pulls = []
    for number, (first, last, lives, ids, extra) in enumerate(sorted(rows), 1):
        boss = next((b for b in bosses if b.last > first), None)
        carried = boss and not extra and 2 * sum(dead[sp].last > boss.first for sp in ids) > len(ids)
        pulls.append(Pull(number, ids, first, last, boss.entry if carried else 0, lives, extra))
    log.spawn = {sp: c for sp, c in dead.items()}
    taken, elsewhere = taken_over(passages, pulls, dead, log.track)
    return Built(pulls, gathers(log, pulls), [lust(t, spell, pulls, bosses) for t, spell in lusts], left, lost, taken,
                 sum(forces.get(spot[sp].entry, 0) for p in pulls for sp in p.spawns), elsewhere)


def passed_at(track, places, until):
    """The second before `until` at which a tank came nearest to one of the places, on straight lines between its samples."""
    best = (math.inf, 0.0)
    walked = [p for p in track if p[0] < until]
    for (t, *a), (u, *b) in zip(walked, walked[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = dx * dx + dy * dy
        for x, y in places:
            share = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / n)) if n else 0.0
            best = min(best, (math.hypot(x - a[0] - share * dx, y - a[1] - share * dy), t + share * (u - t)))
    return best[1]


def gathers(log, pulls):
    """The pulls fought together, two or more, without those carried into a boss: fought at one stand (`cor.Log.gathers`), or struck within
    SAME_WALK_S of the last first blow of the ones before while those live, wherever the fight then moves. A pack the log's party passed
    joins the gather it is passed in."""
    fought = [p for p in pulls if not p.extra and not p.into]
    visits = log.visits({p.number: p.spawns for p in fought})
    seen, by_number, groups = {v.pull: v for v in visits}, {p.number: p for p in pulls}, []
    for g in log.gathers(visits):
        first = min(seen[n].first for n in g.pulls)
        if groups and first <= min(max(by_number[n].last for n in groups[-1]) + SAME_WALK_S, max(seen[n].end for n in groups[-1])):
            groups[-1] += g.pulls
        else:
            groups.append(list(g.pulls))
    out, begins = [], [min(seen[n].first for n in group) for group in groups]
    for group, after in zip(groups, [*begins[1:], math.inf]):
        last = max(seen[n].last for n in group)
        end = max(last, max(seen[n].end for n in group))
        end = min(end, after) if after > last else end
        stand, came = log.stand(last, end)
        near = [t for t, x, y in cor.between(log.track, came, end) if math.dist((x, y), stand) <= cor.STAND_YD]
        out.append(Gather(sorted(group), min(seen[n].first for n in group), came, stand, near[-1] if near else end))
    extra = [p.number for p in pulls if p.extra]
    while extra:
        run = [extra.pop(0)]
        while extra and extra[0] == run[-1] + 1:
            run.append(extra.pop(0))
        out.append(Gather(run, next(p.first for p in pulls if p.number == run[0]), None, None, None))
    return sorted((g for g in out if len(g.pulls) > 1), key=lambda g: g.pulls)


def lust(t, spell, pulls, bosses):
    """The fight a raid haste was cast on: the boss that was fought, else the last pull begun before it."""
    if boss := next((b for b in bosses if b.first <= t <= b.last), None):
        return Lust(t, spell, None, boss.entry, t - boss.first)
    begun = [p for p in pulls if p.first <= t and not p.extra]
    return Lust(t, spell, begun[-1].number, None, t - begun[-1].first) if begun else Lust(t, spell, None, None, 0)


def followed(way, track):
    """(yards, second past it) of the time a tank keeps nearest to the way of a passage: the distance of the way's point furthest from the
    tank's own way, on straight lines between its samples, from its approach to the first point to the one to the last; None when it
    never comes near both ends in that order."""
    ends = [approaches(track, way[i][:2]) for i in (0, -1)]
    best = None
    for past in ends[1]:
        begun = [t for t in ends[0] if past - WALK_S <= t < past]
        if not begun:
            continue
        path = [(x, y) for t, x, y in cor.between(track, begun[-1], past)]
        yd = max(min((segment_distance(p[:2], a, b) for a, b in zip(path, path[1:])), default=math.inf) for p in way)
        best = min(best or (yd, past), (yd, past))
    return best


def approaches(track, place):
    """The seconds of the samples at which a tank is nearest to a place, one for each time it comes within BESIDE_YD."""
    out, near = [], []
    for t, x, y in [*track, (math.inf, math.inf, math.inf)]:
        if (yd := math.dist((x, y), place)) <= BESIDE_YD:
            near.append((yd, t))
        elif near:
            out.append(min(near)[1])
            near = []
    return out


def taken_over(passages, pulls, dead, track):
    """([(passage, route pull it comes before)], [(passage, yards)] of those its tank does not walk) of the guide's passages whose
    creatures this log's party also left standing as its tank walked the way of the passage: every point of it within `cor.SAME_WAY_YD`. The
    yards are infinite when it does not come near both its ends. Of the passages past the same creatures, whichever route they were written for,
    it is the one the tank keeps nearest to."""
    fits = defaultdict(list)
    for n, p in enumerate(passages):
        until = min((dead[sp].t for sp in p.spawns if sp in dead), default=math.inf)
        yd, past = followed(p.way, [s for s in track if s[0] < until]) or (math.inf, None)
        fits[tuple(sorted(p.spawns))].append((yd, n, past))
    out, elsewhere = [], []
    for found in fits.values():
        yd, n, past = min(found)
        p = passages[n]
        if yd > cor.SAME_WAY_YD:
            elsewhere.append((p, yd))
            continue
        # The first blow on a pull may come from afar before the tank is past; a pack the log's party passes has its second from the tank's own way.
        before = next((q.number for q in pulls if q.first >= past - (0 if q.extra else cor.CONTACT_GAP_S) and not set(q.spawns) & set(p.spawns)), None)
        if before:
            out.append((p, before))
    return sorted(out, key=lambda row: row[1]), elsewhere


def concealed(track, casts, spawns, dead):
    """[(second, [pack], nearest yards)] of the packs a log's party walked past under a concealment: within the aggro radius of its tank's way from
    8 s before the cast to the concealment's end, and not dead."""
    out = []
    for t in casts:
        way = [p[1:3] for p in cor.between(track, t - 8, t + CONCEAL_S)]
        for pack in cor.packs([s for s in spawns if s.id not in dead or dead[s.id].t > t + CONCEAL_S]):
            yd = min(way_distance((s.x, s.y), way) for s in pack) if way else math.inf
            if yd < AGGRO_YD:
                out.append((t, pack, yd))
    return out


# ---------------------------------------------------------------- the guide's lines

def seconds(a, b):
    a, b = round(a), round(b)
    return f"{a} s" if a == b else f"{a}-{b} s"


def counted(spawns, spot, names):
    n = Counter(names.get(spot[sp].entry, str(spot[sp].entry)) for sp in spawns)
    return ", ".join(f"{name} x{k}" for name, k in sorted(n.items()))


def guide_lines(name, number, built_, spawns, names, forces, bosses, need, offerings=()):
    """{boss entry: [line]}: the lines of the route that stand before each boss's `kill`. `number`: the route's id, whose thousands are its chains."""
    spot, out = {s.id: s for s in spawns}, {}
    pack_of = {s.id: p for p in cor.packs([s for s in spawns if s.entry in forces]) for s in p}
    worth = lambda ids: sum(forces.get(spot[sp].entry, 0) for sp in ids)
    by_number, total = {p.number: p for p in built_.pulls}, 0
    for boss in bosses:
        entry = boss.entry
        before = next((b.last for b in reversed(bosses) if b.last < boss.first), -math.inf)
        mine = [p for p in built_.pulls if before < p.first <= boss.last]
        numbers, lines = {p.number for p in mine}, []
        for g in built_.gathers:
            if g.pulls[0] not in numbers:
                continue
            ids, chain = [sp for n in g.pulls for sp in by_number[n].spawns], number * 1000 + g.pulls[0] * 10
            lines.append(f"pull {chain} of {name} spawn {','.join(map(str, ids))} | route {name} pulls {ranges(g.pulls)}: {len(ids)} creatures, {worth(ids):.0f} forces")
            where = "the log's party leaves the packs alive; they stand on the way" if g.stand is None else \
                f"the log's tank stands at ({g.stand[0]:.0f}, {g.stand[1]:.0f}) from {g.came:.0f} to {g.until:.0f} s; first hit {g.first:.0f} s"
            lines.append(f"stand chain {chain} tank | {where}")
        here = sum(worth(p.spawns) for p in mine)
        total += here
        lines.append(f"# route {name} before kill {entry} ({names.get(entry, entry)}): {here:.0f} forces, {total:.0f} of {need:.0f} so far; the log's boss fight {seconds(boss.first, boss.last)}")
        for p in mine:
            label = "the log's party leaves it alive; it stands on the way" if p.extra else f"reference first hit {seconds(p.first, p.last)}"
            label += f", {worth(p.spawns):.0f} forces: {counted(p.spawns, spot, names)}"
            if p.into:
                label += f"; fought until {p.lives:.0f} s, the boss is pulled at {boss.first:.0f} s"
            if rest := [s.id for s in pack_of.get(p.spawns[0], []) if s.id not in p.spawns]:
                label += f" (of its pack the log does not fight {','.join(map(str, rest))})"
            lines.append(f"route keystone/{name} {p.number} spawn {','.join(map(str, p.spawns))}{f' into {p.into} keys {CARRY_KEYS}' if p.into else ''} | {label}")
        for x in built_.lusts:
            what = f"the log's {LUSTS.get(x.spell, x.spell)} at {x.t:.0f} s, {x.after:.0f} s after the first hit"
            if x.pull in numbers:
                lines.append(f"lust route {name}/{x.pull} | {what}")
            elif x.boss == entry:
                lines.append(f"# route {name}: {what} on {names.get(entry, entry)}: the boss's pull plan casts it")
        for i, (p, pull) in enumerate(built_.passages, 1):
            if pull in numbers:
                lines.append(passage_line(name, i, p, pull))
        lines += [f"# route {name}: the log's party strikes {spot[sp].id} ({names.get(spot[sp].entry, spot[sp].entry)}) at {c.t:.0f} s and leaves it alive"
                  for sp, c in sorted(built_.left.items()) if before < c.t <= boss.last and forces.get(c.entry) and sp not in {s for p in mine for s in p.spawns}]
        lines += [f"# route {name}: {o}" for t, o in offerings if before < t <= boss.last]
        out[entry] = lines
    return out


def ranges(numbers):
    """[1, 2, 3, 5] -> 1-3,5"""
    out = []
    for n in numbers:
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


def passage_line(name, number, p, before):
    num = lambda v: f"{v:g}"
    way = " ".join(f"{'jump' if j else 'way'} {num(x)} {num(y)} {num(z)}" for x, y, z, j in p.way)
    by = []
    for kind, spell, hold, turn, at in p.means:
        if kind == "lure":
            by.append(f"by lure {hold} drop {spell}" + (f" guard {turn}" if turn else ""))
            continue
        by.append("by " + kind + (f" {spell}" if spell else "") + (f" {hold}" if hold else "") + (f" turn {turn} at {' '.join(map(num, at))}" if turn else ""))
    return f"passage keystone/{name} {number} before {before} spawn {','.join(map(str, p.spawns))} {way}{f' calm {p.calm_s}' if p.calm_s else ''} {' '.join(by)} | {p.comment}"


def with_route(text, name, named, by_boss):
    """The guide's text with the lines of the route `name` replaced: `named` (its header comment and `named_route` line) and the first boss's
    lines stand before the first `kill`, every other boss's before its own, each part in a block of its own."""
    word = re.escape(name)
    own = re.compile(rf"(?:named_route \d+ {word} |pull \d+ of {word} |route keystone/{word} |lust route {word}/|passage keystone/{word} |# route {word}(?: |:))")
    chains = {m[1] for m in re.finditer(rf"^pull (\d+) of {word} ", text, re.M)}
    kept = [x for x in text.splitlines() if not own.match(x) and not ((m := re.match(r"stand chain (\d+) ", x)) and m[1] in chains)]
    out, first = [], True
    for x in kept:
        if m := re.match(r"kill (\d+) ", x):
            if lines := by_boss.get(int(m[1])):
                out += [*(named if first else ()), *lines]
                first = False
        out.append(x)
    return "\n".join(out) + "\n"
