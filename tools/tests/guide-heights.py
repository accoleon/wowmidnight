#!/usr/bin/env python3
"""Guard: the height of a leveling row comes from the best evidence there is, and from none when nothing proves a floor.

The navmesh tile, the spawns, the quest POIs and the rows are made up in this file: no database, client data or real mmap is
read. Checked: the floors of a point (two levels, a slope, water, a point beside the mesh, a parent map's tile), the order of the
evidence, the marks of a flyer, the step's words, the list of unproven places, the hunt points and the SQL column. Stdlib only.
Exit 1 on any failure.
"""

import struct
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "tools" / "guide-compiler"), str(ROOT / "tools" / "tc-probe")]
import compile_guides as cg  # noqa: E402
import guide_heights as gh  # noqa: E402
import guide_targets as gt  # noqa: E402
import world as tcworld  # noqa: E402

FAILED = []


def check(name, got, want):
    if got != want:
        FAILED.append(name)
        print(f"FAIL {name}\n  got  {got!r}\n  want {want!r}")


GROUND, WATER = 11, 9


def tile(path, squares):
    """Write a tile of rectangles `(x0, y0, x1, y1, z at x0, z at x1, area)` in world coordinates."""
    verts, polys = [], []
    for x0, y0, x1, y1, z0, z1, area in squares:
        first = len(verts)
        verts += [(y0, z0, x0), (y1, z0, x0), (y1, z1, x1), (y0, z1, x1)]
        polys.append(struct.pack("<I6H6HHBB", 0, first, first + 1, first + 2, first + 3, 0, 0, *[0] * 6, 1, 4, area))
    lo, hi = [min(v[i] for v in verts) for i in range(3)], [max(v[i] for v in verts) for i in range(3)]
    head = struct.pack("<6i", gh.mesh.DT_NAVMESH_MAGIC, gh.mesh.DT_NAVMESH_VERSION, 0, 0, 0, 0)
    head += struct.pack("<9i", len(polys), len(verts), 0, 0, 0, 0, 0, 0, 0) + struct.pack("<3f", 0, 0, 0)
    head = head.ljust(72, b"\0") + struct.pack("<6f", *lo, *hi)
    payload = head.ljust(gh.mesh.MESH_HEADER_SIZE, b"\0") + b"".join(struct.pack("<3f", *v) for v in verts) + b"".join(polys)
    path.write_bytes(struct.pack("<4I", gh.mesh.MMAP_MAGIC, gh.mesh.DT_NAVMESH_VERSION, gh.mesh.MMAP_VERSION, len(payload))
                     .ljust(gh.mesh.TILE_HEADER_SIZE, b"\0") + payload)


# A ground with a storey above its west half, a slope east of it and a lake in the north.
with tempfile.TemporaryDirectory() as tmp:
    tile(Path(tmp) / "0000_00_00.mmtile", [(0, 0, 100, 100, 10, 10, GROUND), (0, 0, 50, 100, 30, 30, GROUND), (100, 0, 200, 100, 10, 110, GROUND),
                                           (0, 200, 100, 300, 5, 5, WATER), (0, 200, 50, 300, 4.5, 4.5, GROUND)])
    points = [(0, 25.0, 50.0), (0, 75.0, 50.0), (0, 150.0, 50.0), (0, 75.0, 250.0), (0, 25.0, 250.0), (0, 75.0, 102.0), (0, 75.0, 150.0),
              (7, 75.0, 50.0), (8, 75.0, 50.0)]
    got = gh.map_floors(tmp, points, {7: 0}, workers=2)
check("floors", got, {(0, 25.0, 50.0): ((10.0, False), (30.0, False)), (0, 75.0, 50.0): ((10.0, False),), (0, 150.0, 50.0): ((60.0, False),),
                      (0, 75.0, 250.0): ((5.0, True),), (0, 25.0, 250.0): ((4.5, False),), (0, 75.0, 102.0): ((10.0, False),),
                      (0, 75.0, 150.0): (), (7, 75.0, 50.0): ((10.0, False),)})

# --- evidence ---
TWO = ((10.0, False), (30.0, False))


def spawn(guid, entry, x, z, map_id=0):
    return (guid, entry, map_id, x, 0.0, z, 0, 0, 1)


WORLD = tcworld.World(
    {"creature": [spawn(1, 10, 5, 29), spawn(2, 11, 5, 90), spawn(3, 12, 5, 31), spawn(4, 13, 30, 9), spawn(5, 13, 35, 11),
                  spawn(6, 14, 30, 9), spawn(7, 14, 35, 31), spawn(8, 15, 5, 60), spawn(9, 16, 5, 10, map_id=1)], "gameobject": []},
    {}, [("ender", "creature", 100, 10)], [], [], tcworld.Db2Facts({}, frozenset(), {}))
FACTS = gt.Facts(WORLD, objectives={100: [(0, 20, 0), (0, 21, 0)], 101: [(10, -1, 0), (19, 6, 0)]}, givers={20: [("areatrigger_2", 5, "objective", "areatrigger_2")]})
FLOORS = {(0, 0.0, 0.0): TWO, (0, 1.0, 0.0): ((10.0, False),), (0, 2.0, 0.0): ((5.0, True),), (0, 3.0, 0.0): (), (0, 0.5, 0.0): (*TWO, (50.0, False))}
POIS = {100: [(0, 0, [(0.0, 0.0, 28.0)]), (1, 0, [(0.5, 0.0, 11.0), (-0.5, 0.0, 11.0)]), (-1, 0, [(0.0, 0.0, 0.0)])]}


class Data:
    """The compile's client and world data, as far as `load_trigger_places` reads it."""

    class Row(dict):
        id = property(lambda self: self["ID"])

    def __init__(self):
        self._tmpl = {"_spawned": {0: [{"smart_type": 11, "at_id": 6, "x": 1.0, "y": 0.0, "z": 29.0}]}}

    def table(self, _name):
        return types.SimpleNamespace(records=[self.Row(ID=i, ContinentID=0, PosX=x, PosY=0.0, PosZ=z) for i, x, z in ((5, 3.0, 11.0), (7, 4.0, 31.0), (8, 0.0, 0.0))])

    def q(self, _sql, _columns):
        return [("7", "101")]

    def spawned_ats(self, _map_id):
        return []


TRIGGERS = cg.load_trigger_places(Data(), FACTS)
check("areatrigger places", TRIGGERS, {("areatrigger_2", 5): [(0, 3.0, 0.0, 11.0)], ("areatrigger_quest", 101): [(0, 4.0, 0.0, 31.0)],
                                       ("areatrigger_11", 6): [(0, 1.0, 0.0, 29.0)]})
EVIDENCE = gh.Evidence(FACTS, FLOORS, POIS, {"template": {11: (gh.FLAG_FLOATING, 0, 0), 12: (0, 0, 3)}, "spawn": {}},
                       TRIGGERS, {})


def row(action="talk", x=0.0, **more):
    return {"source": "rxp", "guide": "G", "faction": "Both", "order": 1, "action": action, "raw": "", "map_id": 0, "world_x": x, "world_y": 0.0, **more}


for name, r, text, want in (
        ("the target's spawn picks its floor", row(npc_id=10), "", (30.0, "spawn", None)),
        ("the ender of a turn-in", row("turnin", quest_id=100), "", (30.0, "spawn", None)),
        ("a flyer keeps its height", row(npc_id=11), "", (90.0, "spawn", "flying")),
        ("a flyer at a floor stands on it", row(npc_id=12), "", (30.0, "spawn", None)),
        ("a target off every floor", row(npc_id=15), "", (60.0, "spawn", "off_mesh")),
        ("an areatrigger", row("objective", quest_id=100, objective_index=1), "", (10.0, "areatrigger", None)),
        ("the quest's areatrigger", row("objective", quest_id=101, objective_index=1), "", (30.0, "areatrigger", None)),
        ("the areatrigger an objective names", row("objective", quest_id=101, objective_index=2), "", (30.0, "areatrigger", None)),
        ("the quest POI of the row's objective", row("objective", quest_id=100, objective_index=2), "", (10.0, "poi", None)),
        ("spawns farther off on one floor", row("kill", npc_id=13), "", (10.0, "spawn_wide", None)),
        ("spawns farther off on two floors", row("kill", npc_id=14), "", (None, "several_floors", None)),
        ("a spawn on another map is none", row(npc_id=16), "", (None, "several_floors", None)),
        ("the only floor", row("objective", 1.0), "", (10.0, "navmesh", None)),
        ("only water", row("objective", 2.0), "", (5.0, "navmesh_water", None)),
        ("no floor", row("objective", 3.0), "", (None, "no_floor", None)),
        ("no mesh", row("objective", 9.0), "", (None, "no_mesh", None)),
        ("a ride", row("objective", 1.0, in_vehicle=True), "", (None, "in_vehicle", None)),
        ("the step's words", row("objective"), "He is downstairs.", (10.0, "step_text", None)),
        ("the row's own words", row("objective", raw="Go inside the cave"), "", (10.0, "step_text", None)),
        ("words for the upper floor", row("objective"), "At the top of the tower.", (30.0, "step_text", None)),
        ("words for both", row("objective"), "Downstairs, at the top of the ramp.", (None, "several_floors", None)),
        ("a building proves no floor", row("objective"), "Inside the building.", (None, "several_floors", None)),
        ("the way out of a cave", row("objective"), "Leave through the entrance inside the cave.", (None, "several_floors", None)),
        ("three floors need more than a word", row("objective", 0.5), "He is downstairs.", (None, "several_floors", None))):
    check(name, EVIDENCE.height(r, text), want)

RECORDS = [row(npc_id=10, hunt_points=[{"map_id": 0, "x": 1.0, "y": 0.0, "z": None}, {"map_id": 0, "x": 0.0, "y": 0.0, "z": 7.0}]),
           row("objective", order=2), row("objective", order=2, guide="H"), row("kill", npc_id=10, instance_map=33), row("objective", map_id=None)]
check("points asked", gh.all_points(RECORDS), {(0, 0.0, 0.0), (0, 1.0, 0.0)})
counts, unproven = gh.apply_heights(RECORDS, EVIDENCE)
check("rows", [(r.get("world_z", "-"), r.get("z_source", "-")) for r in RECORDS], [(30.0, "spawn"), (None, None), (None, None), ("-", "-"), ("-", "-")])
check("hunt points", [p["z"] for p in RECORDS[0]["hunt_points"]], [29.0, 7.0])
check("unproven places", [(u["point"], u["reason"], [f["z"] for f in u["floors"]], [r["guide"] for r in u["rows"]]) for u in unproven],
      [([0.0, 0.0], "several_floors", [10.0, 30.0], ["G", "H"])])
check("counts", counts["rxp", "objective", "several_floors", "", False], 2)

# --- the column ---
check("no column without the flag", "world_z" in cg.step_insert_sql(1, RECORDS[0]), False)
sql = cg.step_insert_sql(1, RECORDS[0], world_z_column=True)
check("column", (",world_z) VALUES" in sql, sql.endswith(",30.0);\n")), (True, True))
check("column NULL", cg.step_insert_sql(1, RECORDS[1], world_z_column=True).endswith(",NULL);\n"), True)
check("a dungeon row has none", "world_z" in cg.step_insert_sql(1, RECORDS[3], world_z_column=True), False)

if FAILED:
    sys.exit(1)
print("guide heights: ok")
