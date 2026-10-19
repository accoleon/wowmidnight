"""World position -> (AreaID, UiMapID, u, v): what the game picks for a player standing there (item 687).

LibRover routes from and to a UiMap point (`GetBestMapForUnit("player")` + `GetPlayerMapPosition`), never from a bare
world position, and the reverse direction (world -> UiMap) is ambiguous wherever UiMaps overlap. So a case's start and
dest carry the UiMap point the game itself would answer, computed here once from the same data the server reads:

- area: the terrain grid's area cell, `GridMap::getArea` (trinitycore/src/server/game/Maps/GridMap.cpp) over
  `data/maps/MMMM_GX_GY.map` (`TerrainInfo::GetGrid`, TerrainMgr.cpp); 0 falls back to `Map.AreaTableID`. Not ported:
  the vmap WMO area (an indoor area overriding the ground cell), `TerrainInfo::GetAreaId`'s first branch; an area the
  server recorded for the point (`ui_point(recorded=)`) stands in for it.
- UiMap: `FindNearestMapAssignment` + `GetUiMapPosition(..., local=true)` (DB2Stores.cpp), the client's assignment
  rule, in the World system (`UiMap.System` 0; 1 = taxi, 2 = adventure map copies such as 2129 Ohn'ahran Plains).
"""

import os
import struct
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAPS_DIR = ROOT / "data" / "maps"
SIZE_OF_GRIDS = 533.3333
CENTER_GRID_ID = 32
FLT_MAX = 3.4028234663852886e38
WORLD = 0


def _wowdb2():
    sys.path.insert(0, str(ROOT / "dev-tools" / "wowdb2"))
    os.environ.setdefault("WOWDB2_DATA_DIR", str(ROOT / "data" / "dbc" / "enUS"))
    import wowdb2
    return wowdb2


class Db:
    """The four DB2 tables the rule reads, indexed like DB2Manager (by map, by area; one system)."""

    def __init__(self, system=WORLD):
        w = _wowdb2()
        self.uimap = {r.id: r.as_dict() for r in w.open_table("UiMap").records}
        self.area_parent = {r.id: r["ParentAreaID"] for r in w.open_table("AreaTable").records}
        self.maps = {r.id: r.as_dict() for r in w.open_table("Map").records}
        self.by_map, self.by_area = {}, {}
        for r in w.open_table("UiMapAssignment").records:
            a = r.as_dict()
            u = self.uimap.get(a["UiMapID"])
            if not u or u["System"] != system:
                continue
            a["rmin"] = (a["Region1X"], a["Region1Y"], a["Region1Z"])
            a["rmax"] = (a["Region2X"], a["Region2Y"], a["Region2Z"])
            if a["MapID"] >= 0:
                self.by_map.setdefault(a["MapID"], []).append(a)
            if a["AreaID"]:
                self.by_area.setdefault(a["AreaID"], []).append(a)


@lru_cache(maxsize=512)
def _area_grid(map_id, gx, gy):
    """(gridArea, 16x16 cells or None) of one terrain tile, or None when the tile has no file."""
    f = MAPS_DIR / f"{map_id:04d}_{gx:02d}_{gy:02d}.map"
    if not f.exists():
        return None
    b = f.read_bytes()
    area_off = struct.unpack_from("<I", b, 12)[0]  # map_fileheader: magic, version, build, areaMapOffset
    if not area_off:
        return (0, None)
    magic, flags, grid_area = struct.unpack_from("<4sHH", b, area_off)
    if flags & 1:  # map_areaHeaderFlags::NoArea
        return (grid_area, None)
    return (grid_area, struct.unpack_from("<256H", b, area_off + 8))


def area_at(db, map_id, x, y):
    gx = int(CENTER_GRID_ID - x / SIZE_OF_GRIDS)
    gy = int(CENTER_GRID_ID - y / SIZE_OF_GRIDS)
    g = _area_grid(map_id, gx, gy)
    area = 0
    if g:
        grid_area, cells = g
        if cells is None:
            area = grid_area
        else:
            lx = int(16 * (CENTER_GRID_ID - x / SIZE_OF_GRIDS)) & 15
            ly = int(16 * (CENTER_GRID_ID - y / SIZE_OF_GRIDS)) & 15
            area = cells[lx * 16 + ly]
    return area or (db.maps.get(map_id) or {}).get("AreaTableID", 0)


def in_chain(db, area, want):
    """`want` is `area` or one of its parents."""
    while area:
        if area == want:
            return True
        area = db.area_parent.get(area)
    return False


def _status(db, x, y, z, map_id, area_id, a):
    """CheckUiMapAssignmentStatus: None when the assignment cannot apply, else its sort status."""
    (x0, y0, z0), (x1, y1, z1) = a["rmin"], a["rmax"]
    s = {"a": a, "in_center": FLT_MAX, "in_bottom": FLT_MAX, "out_edge": FLT_MAX, "out_top": FLT_MAX,
         "out_bottom": FLT_MAX, "map_pri": 3, "area_pri": -1, "wmo_pri": 3}
    if x < x0 or x > x1 or y < y0 or y > y1:
        xd = (x - x0 if x > x1 else 0.0) if x >= x0 else x0 - x
        yd = (y - y0 if y > y1 else 0.0) if y >= y0 else y0 - y
        s["out_edge"] = xd * xd + yd * yd
    else:
        s["in_center"] = (x - (x0 + x1) * 0.5) ** 2 + (y - (y0 + y1) * 0.5) ** 2
        s["out_edge"] = 0.0
    if z is None:  # a guide step has no z: every height band holds it
        s["out_top"] = s["out_bottom"] = 0.0
        s["in_bottom"] = 0.0
    elif z < z0 or z > z1:
        if z < z1:
            if z < z0:
                s["out_bottom"] = min(z0 - z, 10000.0)
        else:
            s["out_top"] = min(z - z1, 10000.0)
    else:
        s["out_top"] = s["out_bottom"] = 0.0
        s["in_bottom"] = min(z0 - z, 10000.0)
    if area_id and a["AreaID"]:
        pri = 0
        while area_id != a["AreaID"]:
            if area_id not in db.area_parent:
                return None
            area_id = db.area_parent[area_id]
            pri += 1
        s["area_pri"] = pri
    elif area_id:
        # Not the server's: there an assignment with no AreaID keeps AreaPriority -1 and so sorts before every area
        # match, which puts all 52 live Dragon Isles bots on the continent 1978 (2026-10-19) - not what
        # GetBestMapForUnit shows a player there. An area match ranks first; a whole-map box only when none applies.
        s["area_pri"] = 127
    if map_id >= 0 and a["MapID"] >= 0:
        if map_id != a["MapID"]:
            m = db.maps.get(map_id)
            if not m:
                return None
            if m["ParentMapID"] == a["MapID"]:
                s["map_pri"] = 1
            elif m["CosmeticParentMapID"] == a["MapID"]:
                s["map_pri"] = 2
            else:
                return None
        else:
            s["map_pri"] = 0
    return s  # no WMO ids for a world position: wmo_pri stays 3, as in the server with wmoGroupId 0


def _inside(s):
    return s["out_edge"] < 1e-7 and abs(s["out_top"]) < 1e-7 and abs(s["out_bottom"]) < 1e-7


def _less(l, r):
    """operator<(UiMapAssignmentStatus, UiMapAssignmentStatus)."""
    li, ri = _inside(l), _inside(r)
    if li != ri:
        return li
    la, ra = l["a"], r["a"]
    if la and ra and la["UiMapID"] == ra["UiMapID"] and la["OrderIndex"] != ra["OrderIndex"]:
        return la["OrderIndex"] < ra["OrderIndex"]
    for k in ("wmo_pri", "area_pri", "map_pri"):
        if l[k] != r[k]:
            return l[k] < r[k]
    if li:
        if l["in_bottom"] != r["in_bottom"]:
            return l["in_bottom"] < r["in_bottom"]
        lw = la["UiMaxX"] - la["UiMinX"] if la else 0.0
        rw = ra["UiMaxX"] - ra["UiMinX"] if ra else 0.0
        if lw > 1e-7 and rw > 1e-7:
            ls, rs = (la["rmax"][0] - la["rmin"][0]) / lw, (ra["rmax"][0] - ra["rmin"][0]) / rw
            if ls != rs:
                return ls < rs
        if l["in_center"] != r["in_center"]:
            return l["in_center"] < r["in_center"]
    else:
        for k in ("out_top", "out_bottom", "out_edge"):
            if l[k] != r[k]:
                return l[k] < r[k]
    return True


def uimap_at(db, map_id, x, y, z, area_id):
    """(UiMapID, u, v) the game assigns to the point, or None. u/v are fractions of that UiMap (local)."""
    best = {"a": None, "in_center": FLT_MAX, "in_bottom": FLT_MAX, "out_edge": FLT_MAX, "out_top": FLT_MAX,
            "out_bottom": FLT_MAX, "map_pri": 3, "area_pri": -1, "wmo_pri": 3}

    def scan(assignments):
        nonlocal best
        for a in assignments:
            s = _status(db, x, y, z, map_id, area_id, a)
            if s and _less(s, best):
                best = s

    a = area_id
    while a in db.area_parent:  # the area and its parents, as FindNearestMapAssignment walks them
        scan(db.by_area.get(a, ()))
        a = db.area_parent[a]
    m = db.maps.get(map_id)
    if m:
        scan(db.by_map.get(map_id, ()))
        if m["ParentMapID"] >= 0:
            scan(db.by_map.get(m["ParentMapID"], ()))
        if m["CosmeticParentMapID"] >= 0:
            scan(db.by_map.get(m["CosmeticParentMapID"], ()))
    a = best["a"]
    if not a:
        return None
    (x0, y0, _), (x1, y1, _) = a["rmin"], a["rmax"]
    rx = (x - x0) / (x1 - x0) if x1 - x0 > 0 else 0.5
    ry = (y - y0) / (y1 - y0) if y1 - y0 > 0 else 0.5
    u = ry * a["UiMinX"] + (1.0 - ry) * a["UiMaxX"]  # x and y are swapped (GetUiMapPosition)
    v = rx * a["UiMinY"] + (1.0 - rx) * a["UiMaxY"]
    return a["UiMapID"], u, v


def ui_point(db, map_id, x, y, z, recorded=None):
    """The case contract's `ui` for a world point: {area, m, x, y} (x/y = UiMap fractions), or None.

    `recorded` is an area the server stored for the point (characters.zone, bot_guide_step.area_id): when the ground
    cell's area chain does not hold it, the point is inside a WMO whose area the grid cannot see (Ironforge 1537 over
    Dun Morogh's cell 1), and the recorded area is the server's own answer, so it is used.
    """
    area = area_at(db, map_id, x, y)
    if recorded and not in_chain(db, area, recorded):
        area = recorded
    r = uimap_at(db, map_id, x, y, z, area)
    if not r:
        return None
    m, u, v = r
    if db.uimap[m]["Type"] <= 1:  # Cosmic/World: no zone or continent holds the point, so no one stands there
        return None
    return {"area": area, "m": m, "x": round(u, 4), "y": round(v, 4)}
