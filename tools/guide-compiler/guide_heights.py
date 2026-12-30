"""The height (`world_z`) of the leveling rows' points, and the rows whose floor nothing proves.

A row's point is a place on a map picture: (x, y) without a height. Under it the navmesh can have several floors. The
evidence for one of them, best first (`z_source`):

- `spawn`: the target's own spawn within the row's arrive radius (at least SPAWN_REACH yd). `areatrigger`: the areatrigger
  that gives the row's credit.
- `poi`: the client's quest POI height for the objective.
- `spawn_wide`: spawns of the target within WIDE_REACH yd that all stand on the same floor.
- `navmesh`: the point has one floor. `navmesh_water`: a water surface is all it has.
- `step_text`: the point has two floors and the step's own words name one of them.

A height of the first four is that of the navmesh floor next to it. A target that flies, swims or hovers away from every
floor, or stands where the navmesh has none, keeps its own height, and `z_mark` says which.
"""

import glob
import math
import multiprocessing
import os
import re
import struct
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import guide_targets

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "dev-tools", "nav-links"))
from navlinks import mesh  # noqa: E402

SPAWN_REACH, SPAWN_REACH_MAX, WIDE_REACH = 8.0, 40.0, 40.0
SPAWN_FLOOR = 8.0                        # yd between a spawn and the floor it proves
WIDE_CLEAR = 2.0                         # a spawn farther off proves a floor this many times nearer than the next one
POI_FLOOR = 5.0                          # BotGuideMgr: a quest POI height proves a floor this near
POI_POINT, POI_MEAN, POI_SPREAD = 2.0, 1.0, 10.0
AT_FLOOR = 3.0                           # a flyer or swimmer this near a floor stands on it
SAME_FLOOR = 1.5                         # surfaces closer than this are one floor
EDGE_STEPS = (2.0, 4.0)                  # yd round a point outside every polygon where its floor is looked for
AREATRIGGER, AREA_TRIGGER_ENTER, AREA_TRIGGER_EXIT = 10, 19, 20    # QuestObjectiveType
WATER_AREAS = (8, 9)                     # NavArea MAGMA_SLIME, WATER
FLAG_AQUATIC, FLAG_CAN_SWIM, FLAG_FLOATING = 0x40000, 0x10000000, 0x20000000    # creature StaticFlags1
ANIM_TIERS = {1: "swimming", 2: "hovering", 3: "flying", 4: "swimming"}
# Words that name the lower or the upper one of two floors. "Inside the building" and "upstairs" are not among them: a house
# stands on a base, or has a roof, that the navmesh counts as a floor. With three floors or more no word is enough.
LOW_WORDS = re.compile(r"\b(?:inside (?:the|this|a) .{0,8}(?:cave|cavern|mine|tunnel)|downstairs|underground|underwater|under water"
                       r"|basement|cellar|(?:at|on) the (?:very )?bottom)\b", re.I)
HIGH_WORDS = re.compile(r"\b(?:at the (?:very )?top|on (?:the|a) (?:roof|balcony|ledge))\b", re.I)
OTHER_WAY = re.compile(r"\b(?:outside|leave|exit|entrance|out of|in front of|(?:more|others?) (?:inside|around|on|upstairs|downstairs))\b", re.I)


# --- the navmesh ----------------------------------------------------------------------------------------------------

def tile_box(path):
    """`(path, y0, y1, x0, x1)`: the world area of a tile file, from its header alone; None for a file that is no tile."""
    with open(path, "rb") as fh:
        head = fh.read(mesh.TILE_HEADER_SIZE + mesh.MESH_HEADER_SIZE)
    try:
        info = mesh._parse_mesh_header(head[mesh.TILE_HEADER_SIZE:])
    except mesh.MeshFormatError:
        return None
    lo, hi = info["bmin"], info["bmax"]
    return path, lo[0], hi[0], lo[2], hi[2]


class TileSurface:
    """The polygons of one tile, as the heights they have at (x, y). They are read on demand, through the tile's own bounding
    volume tree: a tile holds thousands and a point lies over a few."""

    def __init__(self, path):
        head, self.blob = mesh.read_tile(path, keep_payload=True)
        sizes = (12 * head["vert_count"], mesh.DT_POLY_SIZE * head["poly_count"], mesh.DT_LINK_SIZE * head["max_link_count"],
                 mesh.DT_POLY_DETAIL_SIZE * head["detail_mesh_count"], 12 * head["detail_vert_count"], 4 * head["detail_tri_count"])
        starts = [mesh.MESH_HEADER_SIZE]
        for size in sizes:
            starts.append(starts[-1] + mesh._align4(size))
        self.verts, self.polys, _links, self.details, self.detail_verts, self.tris, tree = starts
        self.poly_count, self.detail_count = head["poly_count"], head["detail_mesh_count"]
        self.low, self.quant = head["bmin"], struct.unpack_from("<f", self.blob, 96)[0]
        self.tree = list(struct.iter_unpack("<6Hi", self.blob[tree:tree + mesh.DT_BV_NODE_SIZE * head["bv_node_count"]]))

    def near(self, a, b):
        """The polygons whose box holds the Recast point (a, b): every one of a tile without a tree."""
        if not self.tree:
            return range(self.poly_count)
        a, b = (a - self.low[0]) * self.quant, (b - self.low[2]) * self.quant
        out, at, tree, end = [], 0, self.tree, len(self.tree)
        while at < end:
            a0, _y0, b0, a1, _y1, b1, i = tree[at]
            inside = a0 - 1 <= a <= a1 + 1 and b0 - 1 <= b <= b1 + 1
            if inside and i >= 0:
                out.append(i)
            at += 1 if inside or i >= 0 else -i
        return out

    def height(self, corners, i, a, b):
        """The height of polygon `i` at the Recast point (a, b): of its detail triangle there."""
        if i < self.detail_count:
            vert_base, tri_base, _verts, tris = struct.unpack_from("<IIBB", self.blob, self.details + mesh.DT_POLY_DETAIL_SIZE * i)
            for t in range(self.tris + 4 * tri_base, self.tris + 4 * (tri_base + tris), 4):
                points = [corners[v] if v < len(corners) else
                          struct.unpack_from("<3f", self.blob, self.detail_verts + 12 * (vert_base + v - len(corners)))
                          for v in self.blob[t:t + 3]]
                if mesh._point_in_poly(a, b, points):
                    got = mesh._plane_height(a, b, points)
                    if got is not None:
                        return got
        got = mesh._surface_height(a, b, corners)
        return got if got is not None else mesh._plane_height(a, b, corners)

    def at(self, x, y):
        """`[(z, water)]` of the polygons over the world point."""
        out = []
        for i in self.near(y, x):
            poly = struct.unpack_from("<I6H6HHBB", self.blob, self.polys + mesh.DT_POLY_SIZE * i)
            if poly[15] >> 6 or poly[14] < 3:                    # an off-mesh link
                continue
            corners = [struct.unpack_from("<3f", self.blob, self.verts + 12 * v) for v in poly[1:1 + poly[14]]]
            if mesh._point_in_poly(y, x, corners):
                z = self.height(corners, i, y, x)
                if z is not None:
                    out.append((z, poly[15] & 0x3F in WATER_AREAS))
        return out


def merge_floors(found):
    """The surfaces as floors from low to high, those closer than SAME_FLOOR as one: ground wins over water."""
    out = []
    for z, water in sorted(found):
        if out and z - out[-1][0] < SAME_FLOOR:
            if out[-1][1] and not water:
                out[-1] = (z, water)
            continue
        out.append((z, water))
    return tuple((round(z, 2), water) for z, water in out)


def tile_floors(paths, points):
    """`{(x, y): floors}` of points whose surroundings the tiles `paths` cover. A point outside every polygon takes the
    floors of the nearest ring of EDGE_STEPS that has one."""
    tiles, out = [TileSurface(p) for p in paths], {}
    for x, y in points:
        found = [f for t in tiles for f in t.at(x, y)]
        for step in EDGE_STEPS if not found else ():
            found = [f for k in range(8) for t in tiles
                     for f in t.at(x + step * math.cos(k * math.pi / 4), y + step * math.sin(k * math.pi / 4))]
            if found:
                break
        out[x, y] = merge_floors(found)
    return out


def _tile_boxes(paths):
    return [tile_box(p) for p in paths]


def _tile_job(job):
    map_id, paths, points = job
    return map_id, tile_floors(paths, points)


def tile_grid(path):
    """`MMMM_XX_YY.mmtile` -> (XX, YY)."""
    return tuple(os.path.basename(path).rsplit(".", 1)[0].split("_")[1:])


def map_floors(mmaps, points, parents=None, workers=None):
    """`{(map, x, y): floors}` of `points`, `[(map, x, y)]`; a floor is (z, water). A map without tiles is left out. A tile a
    map lacks is its parent's, as in MMapManager. The tiles are read in a process pool."""
    by_map, parents = defaultdict(set), parents or {}
    for m, x, y in points:
        by_map[m].add((x, y))
    files = {}
    for m in by_map:
        own = {tile_grid(p): p for q in (parents.get(m), m) if q is not None
               for p in glob.glob(os.path.join(mmaps, "%04d_*.mmtile" % q))}
        if own:
            files[m] = sorted(own.values())
    out = {}
    if not files:
        return out
    margin = EDGE_STEPS[-1]
    with ProcessPoolExecutor(workers or min(16, os.cpu_count() or 1), mp_context=multiprocessing.get_context("fork")) as pool:
        paths = sorted({p for own in files.values() for p in own})
        parts = [paths[i:i + 200] for i in range(0, len(paths), 200)]
        boxes = {b[0]: b for part in pool.map(_tile_boxes, parts) for b in part if b}
        jobs = []
        for m, own in files.items():
            grid, size = defaultdict(list), 32.0
            for x, y in by_map[m]:
                grid[int(x // size), int(y // size)].append((x, y))
            covers = defaultdict(list)
            for p in own:
                if p not in boxes:
                    continue
                _p, y0, y1, x0, x1 = boxes[p]
                for i in range(int((x0 - margin) // size), int((x1 + margin) // size) + 1):
                    for j in range(int((y0 - margin) // size), int((y1 + margin) // size) + 1):
                        for x, y in grid.get((i, j), ()):
                            if x0 - margin <= x <= x1 + margin and y0 - margin <= y <= y1 + margin:
                                covers[x, y].append(p)
            groups = defaultdict(list)
            for point in by_map[m]:
                out[(m, *point)] = ()
                if point in covers:
                    groups[tuple(covers[point])].append(point)
            jobs += [(m, tiles, pts) for tiles, pts in groups.items()]
        # The points of one tile come after each other, so that a worker reads few tiles twice.
        jobs.sort(key=lambda j: (j[0], j[1]))
        for m, got in pool.map(_tile_job, jobs, chunksize=4):
            for point, floors in got.items():
                out[(m, *point)] = floors
    return out


# --- the evidence ---------------------------------------------------------------------------------------------------

def nearest_floor(floors, z, reach):
    """The floor next to height `z`, or None when it is more than `reach` away."""
    best = min(floors, key=lambda f: abs(f[0] - z), default=None)
    return best if best and abs(best[0] - z) <= reach else None


def movement_mark(kind, entry, spawn, moves):
    """flying / swimming / hovering, or None. `moves`: {"template": entry -> (flags, hover, tier), "spawn": guid -> (flags, hover, tier)}."""
    if kind != "creature":
        return None
    own = moves["spawn"].get(spawn.guid, (None, None, None))
    flags, hover, tier = (o if o is not None else t for o, t in zip(own, moves["template"].get(entry, (0, 0, 0))))
    if tier in ANIM_TIERS:
        return ANIM_TIERS[tier]
    return "flying" if flags & FLAG_FLOATING else "hovering" if hover else "swimming" if flags & (FLAG_AQUATIC | FLAG_CAN_SWIM) else None


def spawn_height(kind, entry, spawn, floors, moves):
    """`(z, mark)` a spawn next to the point proves."""
    mark = movement_mark(kind, entry, spawn, moves)
    floor = nearest_floor(floors, spawn.z, AT_FLOOR if mark else SPAWN_FLOOR)
    return (floor[0], None) if floor else (round(spawn.z, 2), mark or "off_mesh")


def wide_floor(spawns, floors):
    """The one ground floor all the spawns clearly stand on, or None."""
    on = set()
    for s in spawns:
        (off, floor), *others = sorted((abs(f[0] - s.z), f) for f in floors)
        clear = off <= SPAWN_FLOOR and not floor[1] and (not others or others[0][0] >= WIDE_CLEAR * off)
        on.add(floor if clear else None)
    return on.pop() if len(on) == 1 else None


def poi_height(blobs, index, map_id, x, y):
    """The height the client's quest POI gives the point (BotGuideMgr's QuestPoiHeight and QuestPoiPointHeight), or None.
    `blobs`: [(ObjectiveIndex, map, [(x, y, z)])]. `index`: the objective's own ObjectiveIndex, asked before the others."""
    ranked = sorted((b for b in blobs if b[1] == map_id and b[2]), key=lambda b: b[0] != index)
    for _i, _m, points in ranked:
        n, zs = len(points), [p[2] for p in points]
        if all(zs) and max(zs) - min(zs) <= POI_SPREAD \
                and math.hypot(sum(p[0] for p in points) / n - x, sum(p[1] for p in points) / n - y) <= POI_MEAN:
            return sum(zs) / n
    for _i, _m, points in ranked:
        near = [(math.hypot(px - x, py - y), pz) for px, py, pz in points if pz and math.hypot(px - x, py - y) <= POI_POINT]
        if near:
            return min(near)[1]
    return None


def text_floor(text, floors):
    """The one of two floors the step's words name, or None."""
    low, high = LOW_WORDS.search(text or ""), HIGH_WORDS.search(text or "")
    if len(floors) != 2 or bool(low) == bool(high) or OTHER_WAY.search(text):
        return None
    return floors[0] if low else floors[1]


def objective_triggers(objective):
    """The `(kind, entry)` of the areatrigger a quest objective `(Type, ObjectID, ...)` names: a client one or a spawned one."""
    typ, entry = objective[:2]
    if entry <= 0:
        return []
    return [("areatrigger_2", entry)] if typ == AREATRIGGER else \
        [("areatrigger_11", entry), ("areatrigger_12", entry)] if typ in (AREA_TRIGGER_ENTER, AREA_TRIGGER_EXIT) else []


class Evidence:
    """`facts` / `spawns`: guide_targets' Facts and Spawns. `floors`: `map_floors`. `pois`: quest -> blobs of `poi_height`.
    `moves`: see `movement_mark`. `triggers`: (kind, entry) -> [(map, x, y, z)] of areatriggers. `texts`: (source, guide,
    order) -> what the addon's step says."""

    def __init__(self, facts, floors, pois, moves, triggers, texts):
        self.facts, self.floors, self.pois, self.moves, self.triggers, self.texts = facts, floors, pois, moves, triggers, texts
        self._on, self._mapped = {}, {}

    def on_map(self, kind, entry, map_id):
        key = (kind, entry, map_id)
        if key not in self._mapped:
            self._mapped[key] = [s for s in self.facts.world.spawns(kind, entry) if s.map == map_id]
        return self._mapped[key]

    def groups(self, r):
        """The entries whose spawns show where the row's target stands, as lists of (kind, entry), the row's own first."""
        if r["action"] in ("accept", "turnin") and r.get("quest_id"):
            _role, first, others = guide_targets.giver_target(r, self.facts)
            return [[first] if first[0] != "quest" else [], others]
        pairs = guide_targets.row_entries(r, self.facts) + guide_targets.objective_entries(r, self.facts)
        out = [[(k, e) for e in entries] for k, entries in pairs if k != "item"]
        items = {i for k, entries in pairs if k == "item" for i in entries}
        out.append([(k, e) for i in sorted(items) for k, e, _how in self.facts.sources.get(i, ())])
        obj = guide_targets.objective_of(r, self.facts)
        if obj and obj[0] == guide_targets.MONSTER:
            out.append([(k, e) for k, e, _action, _how in self.facts.givers.get(obj[1], ())])
        elif obj:
            out.append(objective_triggers(obj) + ([("areatrigger_quest", r["quest_id"])] if obj[0] == AREATRIGGER else []))
        return out

    def height(self, r, shared_text):
        """`(z, source, mark)`; `(None, reason, None)` when nothing proves a floor."""
        m, x, y = r["map_id"], r["world_x"], r["world_y"]
        floors = self.floors.get((m, x, y))
        reach = min(max(r.get("arrive_radius") or 0.0, SPAWN_REACH), SPAWN_REACH_MAX)
        wide = None
        for group in self.groups(r):
            near = []
            for kind, entry in group:
                if kind.startswith("areatrigger"):
                    near += [(math.hypot(tx - x, ty - y), 1, 0, kind, entry, tz) for tm, tx, ty, tz in self.triggers.get((kind, entry), ())
                             if tm == m]
                else:
                    near += [(math.hypot(s.x - x, s.y - y), 0, s.guid, kind, entry, s) for s in self.on_map(kind, entry, m)]
            if not near:
                continue
            near.sort(key=lambda n: n[:3])
            yards, _t, _guid, kind, entry, at = near[0]
            if yards <= reach:
                if kind.startswith("areatrigger"):
                    floor = nearest_floor(floors or (), at, SPAWN_FLOOR)
                    return (floor[0], "areatrigger", None) if floor else (round(at, 2), "areatrigger", "off_mesh")
                z, mark = spawn_height(kind, entry, at, floors or (), self.moves)
                return z, "spawn", mark
            around = [n[5] for n in near if n[0] <= WIDE_REACH and not n[3].startswith("areatrigger")]
            if wide is None and around and floors:
                wide = wide_floor(around, floors)
        if r.get("in_vehicle"):
            return None, "in_vehicle", None
        if floors is None:
            return None, "no_mesh", None
        if not floors:
            return None, "no_floor", None
        index = -1 if r["action"] == "turnin" else r["objective_index"] - 1 if r.get("objective_index") else None
        poi = poi_height(self.pois.get(r.get("quest_id"), ()), index, m, x, y)
        floor = nearest_floor(floors, poi, POI_FLOOR) if poi is not None else None
        if floor:
            return floor[0], "poi", None
        if wide:
            return wide[0], "spawn_wide", None
        if len(floors) == 1:
            return floors[0][0], "navmesh_water" if floors[0][1] else "navmesh", None
        own = r.get("raw") or ""
        floor = text_floor(own + " " + (r.get("guide_text") or ""), floors) or text_floor(shared_text, floors)
        return (floor[0], "step_text", None) if floor else (None, "several_floors", None)


HUNT_POINT = "hunt point"                # stands for the action in the counts of `apply_heights`


def all_points(records):
    """`{(map, x, y)}` of the rows with a point and of their hunt points."""
    rows = [r for r in records if has_point(r)]
    return {(r["map_id"], r["world_x"], r["world_y"]) for r in rows} \
        | {(p["map_id"], p["x"], p["y"]) for r in rows for p in r.get("hunt_points") or () if p.get("z") is None}


def has_point(r):
    return r.get("instance_map") is None and r.get("map_id") is not None and r.get("world_x") is not None \
        and r.get("world_y") is not None


def steps_with_one_point(records):
    """The (source, guide, order) of the steps whose rows all lie within SPAWN_REACH yd: their text speaks of that place."""
    first, spread = {}, set()
    for r in records:
        if has_point(r):
            key, point = (r["source"], r["guide"], r["order"]), (r["map_id"], r["world_x"], r["world_y"])
            at = first.setdefault(key, point)
            if at[0] != point[0] or math.hypot(at[1] - point[1], at[2] - point[2]) > SPAWN_REACH:
                spread.add(key)
    return first.keys() - spread


def apply_heights(records, evidence):
    """Set `world_z`, `z_source` and `z_mark` on the rows with a point, and `z` of their hunt points without one. Returns
    `(counts, unproven)`: rows per (source, action, z_source or reason, z_mark, proven), and one dict per place whose floor
    nothing proves, with its floors and rows."""
    counts, unproven, single, done = Counter(), {}, steps_with_one_point(records), {}

    def height(r, text):
        key = (r["action"], r.get("quest_id"), r.get("objective_index"), r.get("npc_id"), r.get("gameobject_id"), r.get("item_id"),
               tuple(r.get("npc_ids") or ()), tuple(r.get("gameobject_ids") or ()), r["map_id"], r["world_x"], r["world_y"],
               r.get("arrive_radius"), bool(r.get("in_vehicle")), r.get("raw"), r.get("guide_text"), text)
        if key not in done:
            done[key] = evidence.height(r, text)
        return done[key]

    for r in records:
        if not has_point(r):
            continue
        step = (r["source"], r["guide"], r["order"])
        text = evidence.texts.get(step, "") if step in single else ""
        z, source, mark = height(r, text)
        r["world_z"], r["z_source"] = z, source if z is not None else None
        if mark:
            r["z_mark"] = mark
        counts[r["source"], r["action"], source, mark or "", z is not None] += 1
        for p in r.get("hunt_points") or ():
            if p.get("z") is None:
                # The step's words speak of its own point, so they prove nothing here.
                p["z"], source_at, _mark = height({**r, "map_id": p["map_id"], "world_x": p["x"], "world_y": p["y"], "raw": None,
                                                   "guide_text": None}, "")
                counts[r["source"], HUNT_POINT, source_at, "", p["z"] is not None] += 1
        if z is None:
            place = (r["map_id"], r["world_x"], r["world_y"], source)
            line = unproven.setdefault(place, {
                "map": place[0], "point": [place[1], place[2]], "reason": source, "area": r.get("area_id"),
                "floors": [{"z": f, "water": w} for f, w in evidence.floors.get(place[:3]) or ()], "rows": []})
            line["rows"].append({"source": r["source"], "guide": r["guide"], "faction": r.get("faction"), "order": r["order"],
                                 "action": r["action"], "quest": r.get("quest_id"), "objective": r.get("objective_index"),
                                 "npc": r.get("npc_id"), "text": evidence.texts.get(step) or r.get("raw")})
    return counts, list(unproven.values())
