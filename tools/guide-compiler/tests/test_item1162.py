#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1162 offline tests: dungeon rows carry their floor, Zygor `path` waypoints compile, a floorless goto is
floor 1, `|only if` reaches dungeon rows, differing faction copies compile as two.

Run: `uv run --script tools/guide-compiler/tests/test_item1162.py`. Synthetic guide text, no DB, no client,
no model call.
"""

import importlib.util
import os
import re
import sys
from collections import Counter

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

MAP = 900
# Two floors of "Test Keep" on instance map 900: (map, uiMin x/y, uiMax x/y, region min x/y, region max x/y).
FLOOR1 = (MAP, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 1000.0, 1000.0)
FLOOR2 = (MAP, 0.0, 0.0, 1.0, 1.0, 100.0, 100.0, 600.0, 600.0)
UIMAP = {
    "by_name": {"Test Keep": [101, 102]},
    "by_map": {MAP: [101, 102]},
    "by_id": {101: FLOOR1, 102: FLOOR2},
    "by_uid_map": {(101, MAP): FLOOR1, (102, MAP): FLOOR2},
    "lfg_by_id": {},
    "lfg_by_name": {},
}


def guide(faction="Both", name="Dungeon Guides\\Test Keep"):
    return {"source": "zygor", "guide": name, "display_name": "Test Keep", "ui_map": 101, "lfg_id": None,
            "faction": faction, "level_min": 10, "level_max": 20}


def world(floor_row, xpct, ypct):
    return cg.uimap_world(UIMAP, 101 if floor_row == FLOOR1 else 102, xpct, ypct, MAP)


# Step 1: a goto with a floor. Step 2: a path on two floors, then a goto. Step 3: a goto with no floor.
# Step 4: only a path (no row). Step 5: a boss after it. Step 6: a heroic-only tip.
BODY = """step
kill 1 First Boss##9001
Defeat First Boss |scenariogoal 1 |goto Test Keep/2 50.00,50.00
step
map Test Keep/1
path follow loose; loop off; ants curved
path	10.00,10.00	20.00,20.00
path	Test Keep/2 30.00,30.00
Walk to the lord |goto Test Keep/2 40.00,40.00 < 5
confirm
step
talk Quest Giver##9002
accept Test Quest##9100 |goto Test Keep 60.00,60.00
|only if not completedq(9100)
step
map Test Keep/2
path	70.00,70.00	80.00,80.00
confirm
step
kill 1 Last Boss##9003 |goto Test Keep/1 90.00,90.00
step
kill 1 Heroic Boss##9004
|tip Heroic only advice |only if heroic_dung()
|tip Normal only advice |only if not heroic_dung()
"""


def compile_body(body=BODY, stats=None, g=None):
    stats = stats if stats is not None else Counter()
    recs, row = cg.parse_zygor_dungeon_steps(g or guide(), body, UIMAP, None, stats)
    return recs, row, stats


def test_goto_row_carries_map_floor_and_zone_source():
    recs, row, _ = compile_body()
    assert row["instance_map"] == MAP
    boss = next(r for r in recs if r["action"] == "kill" and r["npc_id"] == 9001)
    assert (boss["map_id"], boss["loc_uimap"], boss["loc_source"]) == (MAP, 102, "zone")
    assert (boss["world_x"], boss["world_y"]) == tuple(world(FLOOR2, 50.0, 50.0)[1:])
    last = next(r for r in recs if r.get("npc_id") == 9003)
    assert (last["map_id"], last["loc_uimap"], last["loc_source"]) == (MAP, 101, "zone")


def test_row_with_no_point_keeps_a_null_place():
    recs, _row, _ = compile_body()
    tip = next(r for r in recs if r["action"] == "tip")
    assert tip["world_x"] is None
    assert (tip["map_id"], tip["loc_uimap"], tip["loc_source"]) == (None, None, None)


def test_floorless_goto_is_floor_one():
    ctx = cg.dungeon_block_context(["accept Test Quest##9100 |goto Test Keep 60.00,60.00"])
    assert ctx[:4] == ("Test Keep", 1, 60.0, 60.0)
    recs, _row, _ = compile_body()
    quest = next(r for r in recs if r["action"] == "accept")
    assert quest["world_x"] is not None and quest["loc_uimap"] == 101 and quest["floor"] == 1


def test_map_line_with_a_space_in_the_zone_name_matches():
    m = cg.ZYP_MAP_LINE_RE.match("map Shadowfang Keep/2")
    assert m and m.group(1) == "Shadowfang Keep" and m.group(2) == "2"


def test_path_points_resolve_per_floor_in_order_on_the_goto_row():
    recs, _row, stats = compile_body()
    holder = next(r for r in recs if r.get("path_points") and r["order"] == 1)
    pts = holder["path_points"]
    assert [(p["loc_uimap"]) for p in pts] == [101, 101, 102]          # the point's own floor stays in force
    assert (pts[0]["x"], pts[0]["y"]) == tuple(world(FLOOR1, 10.0, 10.0)[1:])
    assert (pts[2]["x"], pts[2]["y"]) == tuple(world(FLOOR2, 30.0, 30.0)[1:])
    assert all(p["map_id"] == MAP for p in pts)
    assert holder["world_x"] is not None             # the goto row: the walk comes before its goto
    assert stats["dungeon_path_points"] == 5 and stats["dungeon_path_steps"] == 2


def test_a_path_only_block_hands_its_points_to_the_next_row():
    recs, _row, stats = compile_body()
    holder = next(r for r in recs if r.get("npc_id") == 9003)
    assert [p["loc_uimap"] for p in holder["path_points"]] == [102, 102]
    assert stats["dungeon_path_points_carried"] == 2 and stats["dungeon_path_points_dropped"] == 0


def test_a_path_with_no_map_line_and_no_goto_uses_the_guides_zone_floor_one():
    body = "step\nkill 1 Entry Boss##9005 |goto Test Keep/2 50.00,50.00\nstep\npath\t10.00,10.00\t20.00,20.00\n" \
           "step\nkill 1 Next Boss##9006 |goto Test Keep/2 60.00,60.00\n"
    recs, _row, stats = compile_body(body)
    holder = next(r for r in recs if r.get("npc_id") == 9006)
    assert [p["loc_uimap"] for p in holder["path_points"]] == [101, 101]
    assert stats["dungeon_path_points_unresolved"] == 0


def test_path_hint_lines_hold_no_point():
    assert cg.dungeon_block_paths(["path follow loose; loop off; ants curved"], "Test Keep", 1) == []
    assert cg.dungeon_block_paths(["path\t1.5,2.5\tTest Keep/2 3.5,4.5"], "Test Keep", 1) == [
        ("Test Keep", 1, 1.5, 2.5), ("Test Keep", 2, 3.5, 4.5)]


def test_only_if_reaches_dungeon_rows():
    recs, _row, _ = compile_body()
    tips = [r for r in recs if r["action"] == "tip"]
    heroic = next(r for r in tips if "Heroic only" in r["tip"])
    normal = next(r for r in tips if "Normal only" in r["tip"])
    assert [(c["kind"], c["negate"]) for c in heroic["conditions"]] == [("heroic_dung", 0)]
    assert [(c["kind"], c["negate"]) for c in normal["conditions"]] == [("heroic_dung", 1)]
    quest = next(r for r in recs if r["action"] == "accept")
    assert [(c["kind"], c["arg1"], c["negate"]) for c in quest["conditions"]] == [("quest_completed", 9100, 1)]
    boss = next(r for r in recs if r.get("npc_id") == 9001)
    assert not boss["conditions"]


def test_sql_columns_for_a_dungeon_row_and_the_condition_ids():
    recs, _row, _ = compile_body()
    lines = list(cg.routes_sql_lines(recs, {}, [], []))
    inserts = [l for l in lines if l.startswith("INSERT INTO bot_guide_step ")]
    assert len(inserts) == len(recs)
    boss = next(l for l in inserts if "9001" in l)
    assert ",map_id,loc_source,loc_uimap,only_cond)" in boss
    assert ",%d,'zone',102,NULL)" % MAP in boss
    heroic = next(l for l in inserts if "Heroic only" in l)
    assert re.search(r",NULL,NULL,NULL,\d+\);\n$", heroic)         # no place, an only_cond id
    conds = [l for l in lines if l.startswith("INSERT INTO bot_condition ")]
    assert any("'heroic_dung'" in l for l in conds)


def test_paths_file_has_the_truncate_and_ordered_rows():
    recs, _row, _ = compile_body()
    lines = list(cg.paths_sql_lines(recs))
    assert lines[1] == "DELETE FROM bot_guide_step_path WHERE step_id < 1000000000;\n"
    rows = [l for l in lines if l.startswith("INSERT INTO bot_guide_step_path ")]
    assert len(rows) == 5
    ids = {recs.index(r) for r in recs if r.get("path_points")}
    first = next(l for l in rows if "VALUES (%d,0," % min(ids) in l)
    assert "(step_id,idx,map_id,x,y,loc_uimap)" in first and first.rstrip().endswith(",101);")


def test_identical_faction_copies_compile_once():
    a, b = dict(guide("Both"), file_faction="Alliance", file="a.lua"), dict(guide("Both"), file_faction="Horde", file="h.lua")
    stats = Counter()
    plan = cg.dungeon_copy_plan([(a, BODY), (b, "  " + BODY.replace("\n", "\n  "))], stats)
    assert plan == [(a, BODY)] and stats["dungeon_copy_dropped"] == 1 and stats["dungeon_faction_copies"] == 0


def test_differing_faction_copies_compile_as_two():
    a, b = dict(guide("Both"), file_faction="Alliance", file="a.lua"), dict(guide("Both"), file_faction="Horde", file="h.lua")
    stats = Counter()
    n = len(cg.DUNGEON_FACTION_COPIES)
    plan = cg.dungeon_copy_plan([(a, BODY), (b, BODY.replace("9002", "9202"))], stats)
    assert [(g["faction"], bb == BODY) for g, bb in plan] == [("Alliance", True), ("Horde", False)]
    assert stats["dungeon_faction_copies"] == 1 and len(cg.DUNGEON_FACTION_COPIES) == n + 1
    recs, _row, _ = compile_body(plan[1][1], g=plan[1][0])
    assert {r["faction"] for r in recs} == {"Horde"}


def test_leveling_insert_is_unchanged():
    rec = {"source": "zygor", "guide": "G", "order": 0, "action": "talk", "npc_id": 5, "instance_map": None}
    sql = cg.step_insert_sql(0, rec)
    assert ",map_id,area_id,loc_source," in sql and "only_cond,complete_cond" in sql
    assert ",map_id,loc_source,loc_uimap,only_cond)" not in sql


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
