"""Where a key leaves the corridor of its route, and what woke the packs that are on no pull of it: `mplus-run report`'s "Off the route".

The corridor is the guide's (`corridor` lines, tools/mplus-ref/mplus-ref corridor): per route pull the points of the way with a half width.
"""
import math
import re
from collections import Counter, defaultdict, namedtuple

from ways import AGGRO_YD, JUMP_YD

Woken = namedtuple("Woken", "t spawn entry name creature x y")    # a creature begins to fight, where it stands

STEP_S = 3.0           # two samples further apart in time than this are no step
WALK_YD_S = 2.0        # slower than this the tank does not walk
GAP_S = 4.0            # stretches outside the corridor this near each other are one
CELL_YD = 40.0
PACK_S, PACK_YD = 3.0, 20.0       # creatures woken within this of each other are one pack
SAMPLE_YD = 2.0        # what a member walks between its place in the samples and the moment a creature notices it
HIT_BEFORE_S, HIT_AFTER_S = 1.0, .3     # a hit in the same moment
SHOWN = 12


def corridor_of(text, route):
    """[(route pull, [(x, y, half width)])] of a route's ways and stands in the text of a guide; `default` is the route without a name."""
    kind = "keystone" if route in ("", "default") else f"keystone/{route}"
    found = defaultdict(list)
    for m in re.finditer(rf"^corridor {re.escape(kind)} (\d+) (to|drag|stand) (\d+) (\S+) (\S+) \S+ (\S+)", text, re.M):
        found[int(m[1]), m[2]].append((int(m[3]), float(m[4]), float(m[5]), float(m[6])))
    return [(pull, [p[1:] for p in sorted(points)]) for (pull, _), points in sorted(found.items())]


class Corridor:
    """The corridor as segments in a grid, so that a place is held against the few near it."""

    def __init__(self, ways):
        self.cells, self.parts = defaultdict(list), []
        for pull, points in ways:
            for a, b in zip(points, points[1:] or points):
                n = len(self.parts)
                self.parts.append((pull, a, b))
                r = max(a[2], b[2])
                for i in range(self.cell(min(a[0], b[0]) - r), self.cell(max(a[0], b[0]) + r) + 1):
                    for j in range(self.cell(min(a[1], b[1]) - r), self.cell(max(a[1], b[1]) + r) + 1):
                        self.cells[i, j].append(n)

    @staticmethod
    def cell(v):
        return math.floor(v / CELL_YD)

    @staticmethod
    def over(part, x, y):
        """How far (x, y) is from the middle of a part, and how far outside its half width."""
        _, a, b = part
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = dx * dx + dy * dy
        u = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / n)) if n else 0.0
        d = math.hypot(x - a[0] - u * dx, y - a[1] - u * dy)
        return d - a[2] - u * (b[2] - a[2]), d

    def inside(self, x, y):
        return any(self.over(self.parts[n], x, y)[0] <= 0 for n in self.cells.get((self.cell(x), self.cell(y)), ()))

    def nearest(self, x, y):
        """(yards from the middle, route pull) of the nearest part."""
        return min((self.over(p, x, y)[1], p[0]) for p in self.parts)


def walk_rows(positions, corridor, left_out):
    """The tank's walk against the corridor: {walked, outside: yards, stretches: [...]}. `left_out` [(from, to)] are the seconds the
    corridor says nothing of (a boss fight, the tank dead). A stretch outside before the key first meets the corridor, or that ends at a
    gate, is the way to one."""
    steps, met = [], False
    for (t, x, y), (u, v, w) in zip(positions, positions[1:]):
        yd = math.dist((x, y), (v, w))
        if yd > JUMP_YD:     # a gate or a release: what led to it is no part of the route
            while steps and not steps[-1][3]:
                steps.pop()
            continue
        if u <= t or u - t > STEP_S or yd / (u - t) < WALK_YD_S or any(a <= u <= b for a, b in left_out):
            continue
        ok = corridor.inside(v, w)
        met = met or ok
        if met:
            steps.append((t, u, yd, ok, v, w))
    out = []
    for t, u, yd, ok, x, y in steps:
        if ok:
            continue
        if not out or t - out[-1]["to"] > GAP_S:
            out.append({"from": t, "to": u, "seconds": 0.0, "walked": 0.0, "yd": -1.0})
        s = out[-1]
        s["to"], s["seconds"], s["walked"] = u, s["seconds"] + u - t, s["walked"] + yd
        d, pull = corridor.nearest(x, y)
        if d > s["yd"]:
            s.update(yd=d, pull=pull, x=x, y=y)
    walked, outside = sum(s[2] for s in steps), sum(s[2] for s in steps if not s[3])
    return dict(walked=walked, outside=outside, share=outside / walked if walked else None, stretches=out)


def wake_rows(woken, near, damage, area_hits, patrols):
    """One row per pack on no pull that began to fight: when, how near each member was to it, and what woke it. `near(t)` gives
    {member guid: (x, y)}; `damage` the party's hits; `area_hits` [(t, member guid, spell, spawn)] of creatures at rest; `patrols` the
    spawns that walk."""
    packs = []
    for w in sorted(woken):
        pack = next((p for p in packs if w.t - p[0].t <= PACK_S and any(math.dist((w.x, w.y), (o.x, o.y)) <= PACK_YD for o in p)), None)
        if pack is None:
            packs.append([w])
        else:
            pack.append(w)
    out = []
    for pack in packs:
        t, own, spawns = pack[0].t, {w.creature for w in pack}, {w.spawn for w in pack}
        yards = {g: min(math.dist(p, (w.x, w.y)) for w in pack) for g, p in near(t).items()}
        first = min(yards, key=lambda g: (yards[g], g), default=None)
        row = dict(t=t, spawns=sorted(spawns), names=dict(Counter(w.name for w in pack)), x=pack[0].x, y=pack[0].y, yards=yards,
                   why="unknown", member=None, spell=None, beside=None)
        hits = [(abs(s - t), s, g, spell) for s, g, spell, spawn in area_hits if spawn in spawns and -HIT_BEFORE_S <= s - t <= HIT_AFTER_S]
        hits = hits or [(abs(x.t - t), x.t, x.guid, x.spell) for x in damage if x.target in own and -HIT_BEFORE_S <= x.t - t <= HIT_AFTER_S]
        if hits:
            _, at, member, spell = min(hits)
            others = {x.target for x in damage if x.guid == member and x.spell == spell and abs(x.t - at) <= .1 and x.target not in own}
            fought = {x.target for x in damage if x.t < at - .1}
            row.update(why="hit", member=member, spell=spell, beside=len(others & fought))
        elif first is not None and yards[first] <= AGGRO_YD + SAMPLE_YD:
            row.update(why="patrol" if spawns & patrols else "near", member=first)
        out.append(row)
    return out


def level_rows(keys):
    """What a level's keys have in common: the share outside, and the seconds per place and route pull."""
    have = [k["off_route"]["walk"] for k in keys if k["off_route"]["walk"]]
    walked = sum(w["walked"] for w in have)
    by = {}
    for w in have:
        seen = set()
        for s in w["stretches"]:
            r = by.setdefault((s["place"], s["pull"]), dict(place=s["place"], pull=s["pull"], keys=0, seconds=0.0, yd=-1.0, x=None, y=None))
            r["seconds"] += s["seconds"]
            r["keys"] += (s["place"], s["pull"]) not in seen
            seen.add((s["place"], s["pull"]))
            if s["yd"] > r["yd"]:
                r.update(yd=s["yd"], x=s["x"], y=s["y"])
    return dict(keys=len(have), share=sum(w["outside"] for w in have) / walked if walked else None, wakes=sum(len(k["off_route"]["wakes"]) for k in keys),
                places=sorted(by.values(), key=lambda r: (-r["seconds"], r["pull"])))


def why_text(row, member, spell):
    who = member(row["member"]) if row["member"] is not None else None
    if row["why"] == "hit":
        beside = f", which also struck {row['beside']} creature{'s' * (row['beside'] != 1)} of the fight" if row["beside"] else ""
        return f"hit by the {who}'s {spell(row['spell'])}{beside}"
    if row["why"] == "near":
        return f"the {who} within its aggro radius"
    if row["why"] == "patrol":
        return f"a patrol that came to the {who}"
    return "unknown"


def section(level, sets, main, table, spell):
    """The lines of one level."""
    summaries = {n: s["levels"][str(level)]["off_route"] for n, s in sets.items() if str(level) in s["levels"]}
    if main not in summaries:
        return []
    keys = [k for k in sets[main]["keys"] if k["level"] == level]
    if not summaries[main]["keys"] and not summaries[main]["wakes"]:
        return []
    out = [f"## Off the route, +{level}", ""]
    if summaries[main]["keys"]:
        said = "; ".join(f"{n} {100 * s['share']:.0f} %" for n, s in summaries.items() if s["share"] is not None)
        out += [f"Share of the yards the tank walks outside the corridor of its route, boss fights and death left out: {said}.", ""]
        rows = []
        for k in keys:
            if w := k["off_route"]["walk"]:
                worst = sorted(w["stretches"], key=lambda s: (-s["seconds"], s["from"]))[:3]
                rows.append([k["key"], f"{100 * (w['share'] or 0):.0f} %", f"{sum(s['seconds'] for s in w['stretches']):.0f}", "; ".join(
                    f"{s['from']:.0f}-{s['to']:.0f} s by pull {s['pull']}, up to {s['yd']:.0f} yd at ({s['x']:.0f}, {s['y']:.0f})" for s in worst) or "-"])
        out += table(["key", "outside", "s outside", "longest stretches"], rows)
        out += table(["place", "nearest route pull", "keys", "s outside in all", "furthest from the corridor's middle"],
                     [[r["place"], r["pull"], r["keys"], f"{r['seconds']:.0f}", f"{r['yd']:.0f} yd at ({r['x']:.0f}, {r['y']:.0f})"]
                      for r in summaries[main]["places"][:SHOWN]])
    else:
        out += ["The guide has no corridor for the route of these keys (`mplus-ref corridor` writes one).", ""]
    rows = []
    for k in keys:
        for w in k["off_route"]["wakes"]:
            yards = ", ".join(f"{k['off_route']['members'][g]} {d:.0f}" for g, d in sorted(w["yards"].items(), key=lambda x: (x[1], x[0])))
            rows.append([k["key"], f"{w['t']:.0f}", ", ".join(f"{n} x{c}" if c > 1 else n for n, c in w["names"].items()), ", ".join(map(str, w["spawns"])),
                         yards or "-", why_text(w, lambda g: k["off_route"]["members"].get(str(g), "party"), spell)])
    out += ["Packs on no pull of the route that were woken:", ""] + table(["key", "s", "pack", "spawns", "yd of each member", "what woke it"], rows) \
        if rows else ["No pack outside the route was woken.", ""]
    return out
