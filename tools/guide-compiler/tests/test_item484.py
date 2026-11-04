#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Offline tests: a Zygor step is one unit - its action lines bind to the step's `|q` objective.

Run: `uv run --script tools/guide-compiler/tests/test_item484.py`. No DB, no client, no model call.
"""

import importlib.util
import os
import sys
from collections import Counter

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

G = {"source": "zygor", "guide": "G\\One"}


def parse(body, stats=None):
    return cg.parse_zygor_steps(G, body, None, stats)


def complete(rec):
    return sorted((c["alt"], c["kind"], c["arg1"], c["arg2"], c["arg3"], c["op"])
                  for c in rec["conditions"] if c["role"] == "complete")


def remaining(*pairs):
    return sorted((0, "objective_remaining", q, o, 0, "==") for q, o in pairs)


VINEYARD = """step
use the Milly's Fire Extinguisher##58362
|tip Use it on Fires around the area.
Extinguish #8# Vineyard Fires |q 26391/1 |goto Northshire/0 54.4,78.6
"""


def test_vineyard_use_binds_and_the_q_row_is_gone():
    st = Counter()
    recs = parse(VINEYARD, st)
    assert [r["action"] for r in recs] == ["use"]
    r = recs[0]
    assert (r["item_id"], r["quest_id"], r["objective_index"]) == (58362, 26391, 1)
    assert (r["coords"]["zone"], r["coords"]["x"], r["coords"]["y"]) == ("Northshire", 54.4, 78.6)
    assert complete(r) == remaining((26391, 1))
    assert (st["bound_rows"], st["dropped_q_rows"]) == (1, 1)
    assert r["respawn_s"] is None


def test_vineyard_respawn_from_the_objective_creature():
    r = parse(VINEYARD)[0]
    r.update(map_id=0, world_x=-8900.0, world_y=-100.0)
    spawns = {42940: [(0, -8890.0, -90.0, 120), (1, 0.0, 0.0, 999)]}
    assert cg.apply_respawn([r], {26391: [(0, 42940)]}, spawns, {}) == 1
    assert r["respawn_s"] == 120


def test_respawn_prefers_near_spawns_then_the_whole_map_and_skips_item_objectives():
    spawns = [(0, 0.0, 0.0, 60), (0, 1000.0, 0.0, 600)]
    assert cg.respawn_seconds(spawns, 0, 10.0, 10.0) == 60
    assert cg.respawn_seconds(spawns, 0, 5000.0, 0.0) == 600
    assert cg.respawn_seconds(spawns, 1, 0.0, 0.0) is None
    r = parse(VINEYARD)[0]
    r.update(map_id=0, world_x=0.0, world_y=0.0)
    assert cg.apply_respawn([r], {26391: [(1, 42940)]}, {42940: [(0, 0.0, 0.0, 5)]}, {}) == 0
    assert r["respawn_s"] is None


def test_q_line_before_the_action_line():
    recs = parse("""step
Rescue Kelestra |q 100/2 |goto Elwynn Forest/0 40,41
kill Wolf##123
""")
    assert [r["action"] for r in recs] == ["kill"]
    r = recs[0]
    assert (r["npc_id"], r["quest_id"], r["objective_index"]) == (123, 100, 2)
    assert (r["coords"]["x"], r["coords"]["y"]) == (40.0, 41.0)
    assert complete(r) == remaining((100, 2))
    assert r["respawn_target"] == ["creature", 123]


def test_multi_action_rows_bind_in_line_order_and_take_the_kill_target():
    recs = parse("""step
kill Impsy##47366
use the Enchanted Imp Sack##62899
Capture Impsy |q 28000/1 |goto Durotar/0 50,60
""")
    assert [r["action"] for r in recs] == ["kill", "use"]
    assert all((r["quest_id"], r["objective_index"]) == (28000, 1) for r in recs)
    assert all(complete(r) == remaining((28000, 1)) for r in recs)
    use = recs[1]
    use.update(map_id=1, world_x=0.0, world_y=0.0)
    assert cg.apply_respawn(recs, {}, {47366: [(1, 10.0, 10.0, 300)]}, {}) == 1
    assert use["respawn_s"] == 300


def test_multi_q_across_quests_completes_on_every_pair_collect_unchanged():
    recs = parse("""step
kill Blackrock Invader##42937+
collect 8 Blackrock Orc Weapon##58361 |q 26389/1 |goto Elwynn Forest/0 10,10
Kill 5 Foo |q 26390/1
""")
    assert [r["action"] for r in recs] == ["kill", "collect", "kill"]
    kill, collect, foo = recs
    assert (kill["quest_id"], kill["objective_index"]) == (26389, 1)
    assert complete(kill) == remaining((26389, 1), (26390, 1))
    assert (collect["quest_id"], collect["objective_index"], collect["item_id"]) == (26389, 1, 58361)
    assert complete(collect) == []
    assert (foo["quest_id"], foo["objective_index"]) == (26390, 1)    # own |q: its own row
    assert (kill["coords"]["x"], kill["coords"]["y"]) == (10.0, 10.0)


def test_talk_pair_keeps_each_lines_own_only_if():
    recs = parse("""step
talk Rokhan##78487 |only if garrisonlvl(1)
talk Other##78488
Converse with them |q 300/1 |goto Draenor/0 30,30
""")
    assert [r["action"] for r in recs] == ["talk", "talk"]
    a, b = recs
    assert all((r["quest_id"], r["objective_index"]) == (300, 1) for r in recs)
    assert [c for c in a["conditions"] if c["role"] == "only"]
    assert not [c for c in b["conditions"] if c["role"] == "only"]
    assert complete(a) == complete(b) == remaining((300, 1))


def test_own_complete_is_anded_with_the_objectives():
    r = parse("""step
use Thing##5 |complete itemcount(5) >= 1
Do it |q 7/1
""")[0]
    assert complete(r) == sorted(remaining((7, 1)) + [(0, "item", 5, 1, None, ">=")])


def test_lone_q_step_is_unchanged():
    st = Counter()
    recs = parse("""step
Walk to the place |q 55/1 |goto Elwynn Forest/0 40,40
""", st)
    assert [(r["action"], r["quest_id"], r["objective_index"]) for r in recs] == [("objective", 55, 1)]
    assert recs[0]["respawn_s"] is None and not recs[0].get("bound")
    assert (st["bound_rows"], st["dropped_q_rows"]) == (0, 0)
    assert complete(recs[0]) == []


def test_action_line_with_its_own_goto_keeps_it():
    recs = parse("""step
use Thing##5 |goto Elwynn Forest/0 20,21
Do it |q 7/1 |goto Elwynn Forest/0 40,41
""")
    assert [r["action"] for r in recs] == ["use"]
    assert (recs[0]["coords"]["x"], recs[0]["coords"]["y"]) == (20.0, 21.0)
    assert recs[0]["quest_id"] == 7


def test_click_keeps_quest_objective_and_point():
    recs = parse("""step
click Kurzen Cage##4154
|tip Upstairs
Rescue Berrin Burnquill |q 26736/1 |goto Northern Stranglethorn/0 56.5,20.3
""", None)
    # with no world data the object id is carried as Zygor wrote it
    click = [r for r in recs if r["action"] == "click"]
    assert len(click) == 1
    assert (click[0]["quest_id"], click[0]["objective_index"]) == (26736, 1)
    assert (click[0]["coords"]["x"], click[0]["coords"]["y"]) == (56.5, 20.3)
    assert [r["action"] for r in recs] == ["click"]
    assert complete(click[0]) == remaining((26736, 1))


def test_complete_cond_lands_in_bot_condition_via_step_conditions():
    r = parse(VINEYARD)[0]
    out = cg.step_conditions(r, {}, set())
    assert r["complete_cond"] and r["only_cond"] is None
    assert any("objective_remaining" in s and "'guide'" in s and "26391" in s for s in out)


def test_item780_idless_talk_and_binding_coexist():
    recs = parse("""step
talk Baros Alexston##79243
Speak with Baros to Build your Garrison |q 34586/1 |goto Draenor/0 30,30
use Thing##5
""")
    assert [r["action"] for r in recs] == ["talk", "talk", "use"]
    assert recs[0]["npc_id"] == 79243 and recs[0]["quest_id"] == 34586     # bound by 484
    assert recs[1]["npc_id"] == 79243 and recs[1]["talk_bound"]           # id-less line bound by 780
    assert recs[1]["quest_id"] == 34586 and not recs[1].get("bound")      # own |q, kept as is
    assert recs[2]["quest_id"] == 34586


def test_respawn_s_and_bound_reach_the_sql():
    r = parse(VINEYARD)[0]
    r["respawn_s"] = 120
    sql = cg.step_insert_sql(1, r)
    assert ",respawn_s,bound,sticky_orders,event_trigger,event_trigger_id,event_hold_ms,event_hold_src,event_end,event_ref,spell_id)" in sql and sql.rstrip().endswith(",120,1,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);")
    r["respawn_s"] = None
    r["bound"] = False
    assert cg.step_insert_sql(1, r).rstrip().endswith(",NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
