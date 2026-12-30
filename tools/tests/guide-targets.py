#!/usr/bin/env python3
"""Guard: the guide compiler's respawn times and target list.

The world, the objectives and the rows are made up in this file: no addon file, database or client data is read. Checked: which
entries a row works on, which spawns count as near and which wait is taken, that a bound row keeps its value, how rows of
several guides become one target, and the givers of accept and turn-in rows. Stdlib only. Exit 1 on any failure.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "tools" / "guide-compiler"), str(ROOT / "tools" / "tc-probe")]
import guide_targets as gt  # noqa: E402
import world as tcworld  # noqa: E402

FAILED = []


def check(name, got, want):
    if got != want:
        FAILED.append(name)
        print(f"FAIL {name}\n  got  {got!r}\n  want {want!r}")


def spawn(guid, entry, x, respawn, map_id=0):
    return (guid, entry, map_id, x, 0.0, 0.0, 0, 0, respawn)


def row(action, order=1, guide="G", **more):
    return {"source": "zygor", "guide": guide, "faction": "Both", "order": order, "action": action, "raw": "", "map_id": 0,
            "world_x": 0.0, "world_y": 0.0, **more}


SPAWNS = {
    "creature": [spawn(1, 10, 50, 300), spawn(2, 10, 60, 120), spawn(3, 10, 200, 5), spawn(4, 11, 250, 90), spawn(5, 12, 900, 40),
                 spawn(6, 12, 2000, 1), spawn(7, 13, 5, 60, map_id=1), spawn(8, 14, 5, 7), spawn(9, 14, 6, 700), spawn(10, 21, 5, 33),
                 spawn(11, 30, 400, 1), spawn(12, 31, 3, 1)],
    "gameobject": [spawn(1, 50, 5, -1), spawn(2, 50, 6, 30), spawn(3, 51, 5, -1)]}
WORLD = tcworld.World(SPAWNS, {"creature": [(9, 8)]}, [("starter", "creature", 100, 30), ("starter", "creature", 100, 31)], [], [],
                      tcworld.Db2Facts({}, frozenset(), {}))
FACTS = gt.Facts(WORLD, objectives={100: [(0, 20, 0), (1, 70, 0), (2, 50, 0), (14, 9, 0)]}, killers={20: {21}},
                 sources={70: [("creature", 10, "loot"), ("creature", 12, "vendor")]},
                 credits={20: [("creature", 40, "talk", "cpp_gossip")]})

# --- entries ---
check("own npc", gt.row_entries(row("kill", npc_id=10, npc_ids=[10, 11]), FACTS), [("creature", (10, 11))])
check("objective creature with its killers", gt.row_entries(row("objective", quest_id=100, objective_index=1), FACTS), [("creature", (20, 21))])
check("objective object", gt.row_entries(row("objective", quest_id=100, objective_index=3), FACTS), [("gameobject", (50,))])
check("objective without a target", gt.row_entries(row("objective", quest_id=100, objective_index=4), FACTS), [])
check("use names its item and works on the objective", gt.row_entries(row("use", item_id=71, quest_id=100, objective_index=1), FACTS),
      [("item", (71,)), ("creature", (20, 21))])
check("a scenario criterion is no creature", gt.row_entries(row("talk", npc_id=1, raw="Speak |scenariogoal Speak with Umbric##1/37328"), FACTS), [])
check("a creature on a scenario line stays", gt.row_entries(row("talk", npc_id=10, raw="talk X##10 |scenariogoal Speak##1/37328"), FACTS),
      [("creature", (10,))])

# --- respawn ---
ROWS = {
    "shortest within 120 yd": (row("kill", npc_id=10), 120),
    "300 yd when none is nearer": (row("talk", npc_id=11), 90),
    "the nearest beyond that": (row("mob", npc_id=12), 40),
    "none on the map": (row("kill", npc_id=13), None),
    "a game event's spawn does not count beside another": (row("kill", npc_id=14), 700),
    "an object that waits for a script does not count": (row("click", gameobject_id=50), 30),
    "only such objects": (row("click", gameobject_id=51), None),
    "an item waits for what drops it": (row("collect", item_id=70), 120),
    "a used item waits for the objective's creature": (row("use", item_id=71, quest_id=100, objective_index=1), 33),
    "an objective row stays": (row("objective", quest_id=100, objective_index=1), None),
    "a bound row stays": (row("kill", npc_id=10, bound=True, respawn_s=300), 300),
    "a bound row without one stays": (row("kill", npc_id=10, bound=True, respawn_s=None), None),
    "a dungeon row stays": (row("kill", npc_id=10, instance_map=33), None)}
got = gt.fill_unbound_respawn([r for r, _want in ROWS.values()], FACTS, gt.Spawns(FACTS))
for name, (r, want) in ROWS.items():
    check(name, r.get("respawn_s"), want)
check("rows filled", got, 7)

# --- targets ---
RECORDS = [
    row("kill", 3, npc_id=10, npc_name="Boar", quest_id=100, objective_index=1, hunt_points=[{"map_id": 0, "x": 9.0, "y": 9.0}]),
    row("kill", 5, guide="H", npc_id=10, quest_id=100, objective_index=1),
    row("kill", 6, npc_id=10, quest_id=100, objective_index=1),
    row("collect", 7, item_id=70, raw="collect 5 Boar Meat##70", quest_id=100, objective_index=2),
    row("accept", 1, quest_id=100, raw="accept Boars##100"), row("turnin", 9, quest_id=100),
    row("cast", 2, npc_id=10), row("kill", 1, npc_id=10, instance_map=33)]
targets = gt.build_targets(RECORDS, FACTS, gt.Spawns(FACTS))
check("one line per target", [(t["role"], t["kind"], t["entry"], t["quest"], t["objective"]) for t in targets],
      [("target", "creature", 10, 100, 1), ("target", "item", 70, 100, 2), ("starter", "creature", 31, 100, None),
       ("ender", "quest", 100, 100, None)])
boar, meat, starter, _ender = targets
check("needs per guide", [(n["guide"], n["orders"], n["points"]) for n in boar["needs"]],
      [("G", [3, 6], [[0.0, 0.0], [9.0, 9.0]]), ("H", [5], [[0.0, 0.0]])])
check("target facts", (boar["name"], boar["spawns_near"], boar["nearest_yd"], boar["respawn_s"], boar["script_credit"]),
      ("Boar", 2, 50.0, 120, [["creature", 40, "talk", "cpp_gossip"]]))
check("item sources, the nearest first", [(f["entry"], f["how"]) for f in meat["from"]], [(10, "loot"), (12, "vendor")])
check("item name", meat["name"], "Boar Meat")
check("the nearest starter leads, the others follow", starter["any_of"], [["creature", 30]])
check("lines are JSON", [json.loads(line)["entry"] for line in gt.target_lines(targets)], [10, 70, 31, 100])

if FAILED:
    sys.exit(1)
print("guide targets: ok")
