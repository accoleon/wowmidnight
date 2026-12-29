"""Where a key leaves the corridor of its route, and what woke the packs that are on no pull of it: `mplus-run report`'s "Off the route".

The corridor is the guide's (`corridor` lines, tools/mplus-ref/mplus-ref corridor): per route pull the points of the way with a half width.
"""
import math
import re
from collections import Counter, defaultdict, namedtuple

import polars as pl
from ways import AGGRO_YD, JUMP_YD, segment_distance

Woken = namedtuple("Woken", "t spawn entry name creature x y")    # a creature begins to fight, where it stands

STEP_S = 3.0           # two samples further apart in time than this are no step
WALK_YD_S = 2.0        # slower than this the tank does not walk
GAP_S = 4.0            # stretches outside the corridor this near each other are one
CELL_YD = 40.0
JUMP_YD_S = 30.0       # over JUMP_YD and faster than this is a gate or a release, not a hole in the samples
OFF_YD = 10.0          # a step this near a log's tank way is on a way retail tanks take
KNOWN_YD = 20.0        # two places of a log's way further apart than this are joined by a straight line nobody recorded
THIN_YD, THIN_S = 1.0, .5         # a log's way and samples are read no finer than this
PACK_S, PACK_YD = 3.0, 20.0       # creatures woken within this of each other are one pack
SAMPLE_YD = 2.0        # what a member walks between its place in the samples and the moment a creature notices it
HIT_BEFORE_S, HIT_AFTER_S = 1.0, .3     # a hit in the same moment
PULLED_S = 30.0     # a pack the tank pulls fights at most this long after its choice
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

    def within(self, x, y, yd):
        """Whether the middle of a part is nearer than `yd`."""
        tried = set()
        for i in range(self.cell(x - yd), self.cell(x + yd) + 1):
            for j in range(self.cell(y - yd), self.cell(y + yd) + 1):
                for n in self.cells.get((i, j), ()):
                    if n not in tried:
                        tried.add(n)
                        if self.over(self.parts[n], x, y)[1] < yd:
                            return True
        return False

    def nearest(self, x, y):
        """(yards from the middle, route pull) of the nearest part."""
        return min((self.over(p, x, y)[1], p[0]) for p in self.parts)


class Ways:
    """The ways of the logs' tanks, {log: [[(x, y)]]} as `corridor.walked` fills them. `blind` holds the straight lines of these ways and of
    the corridor that no log's recorded way passes within OFF_YD: nobody knows how a tank walks there."""

    def __init__(self, ways, corridor=None):
        known, lines = [], []
        for pieces in ways.values():
            for piece in pieces:
                thin = piece[:1]
                for p in piece[1:]:
                    if math.dist(p, thin[-1]) >= THIN_YD:
                        thin.append(p)
                for a, b in zip(thin, thin[1:]):
                    (known if math.dist(a, b) <= KNOWN_YD else lines).append((a, b))
        self.near = Corridor([(0, [(*a, OFF_YD), (*b, OFF_YD)]) for a, b in known + lines])
        self.known = Corridor([(0, [(*a, OFF_YD), (*b, OFF_YD)]) for a, b in known])
        lines += [(a[:2], b[:2]) for _, a, b in corridor.parts] if corridor else []
        self.blind = [(a, b) for line in lines for a, b in self.cut(*line) if not self.known.inside((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)]

    @staticmethod
    def cut(a, b):
        n = max(1, math.ceil(math.dist(a, b) / OFF_YD))
        at = [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1)]
        return list(zip(at, at[1:]))

    def unknown(self, x, y):
        """Whether the way nearest to a place is a straight line of every log."""
        d = min((segment_distance((x, y), a, b) for a, b in self.blind), default=math.inf)
        return d <= JUMP_YD and not self.known.within(x, y, d)


def thinned(track):
    """The samples of a log's tank no nearer to each other than the ones of an archive are."""
    out = track[:1]
    for p in track[1:]:
        if p[0] - out[-1][0] >= THIN_S:
            out.append(p)
    return out


def walk_rows(positions, corridor, left_out, ways=None, own=False):
    """The tank's walk: {walked, off, outside, unknown: yards, share, outside_share, stretches: [...]}. A step is `outside` the corridor, and
    `off` the route when it is also over OFF_YD from every log's way; with `own` the corridor was read from this very
    walk, so a step is off by the ways alone; without `ways` a step outside is off. `unknown` are the yards where every log has a straight line, in no other figure. `left_out` [(from, to)] are the seconds
    that say nothing (a boss fight, the tank dead). A stretch off the way before the key first meets it, or that ends at a gate, is the way to one."""
    steps, met, unknown = [], False, 0.0
    for (t, x, y), (u, v, w) in zip(positions, positions[1:]):
        yd = math.dist((x, y), (v, w))
        if yd > JUMP_YD and yd > JUMP_YD_S * (u - t):     # a gate or a release: what led to it is no part of the route
            while steps and not steps[-1][3]:
                steps.pop()
            continue
        if u <= t or u - t > STEP_S or yd / (u - t) < WALK_YD_S or any(a <= u <= b for a, b in left_out):
            continue
        if ways and ways.unknown(v, w):
            unknown += yd
            continue
        inside = corridor.inside(v, w)
        near = ways.near.inside(v, w) if ways else False
        ok = near or inside and not own
        met = met or ok
        if met:
            steps.append((t, u, yd, ok, v, w, inside))
    out = []
    for t, u, yd, ok, x, y, _ in steps:
        if ok:
            continue
        if not out or t - out[-1]["to"] > GAP_S:
            out.append({"from": t, "to": u, "seconds": 0.0, "walked": 0.0, "yd": -1.0})
        s = out[-1]
        s["to"], s["seconds"], s["walked"] = u, s["seconds"] + u - t, s["walked"] + yd
        d, pull = corridor.nearest(x, y)
        if d > s["yd"]:
            s.update(yd=d, pull=pull, x=x, y=y)
    walked, off, outside = sum(s[2] for s in steps), sum(s[2] for s in steps if not s[3]), sum(s[2] for s in steps if not s[6])
    share = lambda yards: yards / walked if walked else None
    return dict(walked=walked, off=off, outside=outside, unknown=unknown, share=share(off), outside_share=share(outside), stretches=out)


def wake_rows(woken, near, hits_on, area_hits, patrols, chosen=()):
    """One row per pack on no pull that began to fight: when, how near each member was to it, and what woke it. `near(t)` gives
    {member guid: (x, y)}; `hits_on` the frame of the party's hits; `area_hits` [(t, member guid, spell, spawn)] of creatures at rest; `patrols` the
    spawns that walk; `chosen` [(t, spawn)] of the packs the tank went to pull: one on no pull shut its way."""
    packs = []
    for w in sorted(woken):
        pack = next((p for p in packs if w.t - p[0].t <= PACK_S and any(math.dist((w.x, w.y), (o.x, o.y)) <= PACK_YD for o in p)), None)
        if pack is None:
            packs.append([w])
        else:
            pack.append(w)
    out = []
    first_hit = dict(hits_on.group_by("target").agg(pl.col("t").min()).rows()) if packs else {}
    for pack in packs:
        t, own, spawns = pack[0].t, {w.creature for w in pack}, {w.spawn for w in pack}
        yards = {g: min(math.dist(p, (w.x, w.y)) for w in pack) for g, p in near(t).items()}
        first = min(yards, key=lambda g: (yards[g], g), default=None)
        row = dict(t=t, spawns=sorted(spawns), names=dict(Counter(w.name for w in pack)), x=pack[0].x, y=pack[0].y, yards=yards,
                   why="unknown", member=None, spell=None, beside=None)
        hits = [(abs(s - t), s, g, spell) for s, g, spell, spawn in area_hits if spawn in spawns and -HIT_BEFORE_S <= s - t <= HIT_AFTER_S]
        around = hits_on.filter(pl.col("t").is_between(t - HIT_BEFORE_S - 1, t + HIT_AFTER_S + 1)).select("t", "guid", "spell", "target").rows()
        hits = hits or [(abs(s - t), s, g, spell) for s, g, spell, target in around if target in own and -HIT_BEFORE_S <= s - t <= HIT_AFTER_S]
        if any(spawn in spawns and 0 <= t - s <= PULLED_S for s, spawn in chosen):
            row.update(why="pulled")
        elif hits:
            _, at, member, spell = min(hits)
            others = {target for s, g, x, target in around if g == member and x == spell and abs(s - at) <= .1 and target not in own}
            row.update(why="hit", member=member, spell=spell, beside=sum(first_hit[x] < at - .1 for x in others))
        elif first is not None and yards[first] <= AGGRO_YD + SAMPLE_YD:
            row.update(why="patrol" if spawns & patrols else "near", member=first)
        out.append(row)
    return out


def level_rows(keys):
    """What a level's keys have in common: the shares off the route and outside the corridor, and the seconds per place and route pull."""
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
    part = lambda name: sum(w[name] for w in have) / walked if walked else None
    return dict(keys=len(have), share=part("off"), outside_share=part("outside"), unknown=sum(w["unknown"] for w in have), wakes=sum(len(k["off_route"]["wakes"]) for k in keys),
                places=sorted(by.values(), key=lambda r: (-r["seconds"], r["pull"])))


def why_text(row, member, spell):
    who = member(row["member"]) if row["member"] is not None else None
    if row["why"] == "hit":
        beside = f", which also struck {row['beside']} creature{'s' * (row['beside'] != 1)} of the fight" if row["beside"] else ""
        return f"hit by the {who}'s {spell(row['spell'])}{beside}"
    if row["why"] == "pulled":
        return "the tank's own pull: the pack shut its way to the next one"
    if row["why"] == "near":
        return f"the {who} within its aggro radius"
    if row["why"] == "patrol":
        return f"a patrol that came to the {who}"
    return "unknown"


def log_lines(logs, percent):
    """The rows of the logs' tanks beside ours: the corridor's reference, and the least and the largest of the others."""
    rows, others = [], [x for r, x in logs["runs"].items() if r != logs["reference"] and x["walked"]]
    if (x := logs["runs"].get(logs["reference"])) and x["walked"]:
        rows.append([f"log {logs['reference']}, the reference", percent(x["share"]), percent(x["outside_share"]), f"{x['unknown']:.0f}"])
    if others:
        def spread(name, text):
            low, high = text(min(x[name] for x in others)), text(max(x[name] for x in others))
            return low if low == high else f"{low} to {high}"
        rows.append([f"{len(others)} other log{'s' * (len(others) > 1)}", spread("share", percent), spread("outside_share", percent), spread("unknown", lambda v: f"{v:.0f}")])
    return rows


def section(level, sets, main, table, spell, route_logs):
    """The lines of one level. `route_logs`: {route: {reference, runs: {run: its tank's walk}}}."""
    summaries = {n: s["levels"][str(level)]["off_route"] for n, s in sets.items() if str(level) in s["levels"]}
    if main not in summaries:
        return []
    keys = [k for k in sets[main]["keys"] if k["level"] == level]
    if not summaries[main]["keys"] and not summaries[main]["wakes"]:
        return []
    percent = lambda v: "-" if v is None else f"{100 * v:.0f} %"
    out = [f"## Off the route, +{level}", ""]
    if summaries[main]["keys"]:
        routes = sorted({k["route"] for k in keys if k["off_route"]["walk"]})
        logs = {r: route_logs[r] for r in routes if route_logs.get(r)}
        out += [f"Shares of the yards the tank walks, boss fights and death left out. Off the route: outside the corridor and over {OFF_YD:.0f} yd from "
                "every log's way. A log is measured against the other logs; the corridor is the reference's own way, so it counts for its second share alone. Left out of both: "
                "where every log has a straight line.", ""]
        if not logs:
            out += ["No log of the corridor is stored: a step counts by the corridor alone.", ""]
        rows = [[n, percent(s["share"]), percent(s["outside_share"]), f"{s['unknown'] / s['keys']:.0f} a key"] for n, s in summaries.items() if s["keys"]]
        for r, x in logs.items():
            rows += [[(f"{r}: " if len(logs) > 1 else "") + row[0], *row[1:]] for row in log_lines(x, percent)]
        out += table(["", "off the route", "outside the reference's corridor", "yd left out"], rows)
        rows = []
        for k in keys:
            if w := k["off_route"]["walk"]:
                worst = sorted(w["stretches"], key=lambda s: (-s["seconds"], s["from"]))[:3]
                rows.append([k["key"], percent(w["share"]), percent(w["outside_share"]), f"{w['unknown']:.0f}", f"{sum(s['seconds'] for s in w['stretches']):.0f}", "; ".join(
                    f"{s['from']:.0f}-{s['to']:.0f} s by pull {s['pull']}, up to {s['yd']:.0f} yd at ({s['x']:.0f}, {s['y']:.0f})" for s in worst) or "-"])
        out += table(["key", "off the route", "outside the reference's corridor", "yd left out", "s off", "longest stretches off the route"], rows)
        out += table(["place", "nearest route pull", "keys", "s off the route in all", "furthest from the corridor's middle"],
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
