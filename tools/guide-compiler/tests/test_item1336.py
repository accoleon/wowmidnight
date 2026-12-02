#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1336 offline tests: a leveling kill row whose npc spawns but cannot credit its objective (Zygor's
`kill 10 Citizen of Havenshire##28660` for 12678/2: the phase-170 copy with no KillCredit, no AI, no script)
takes the same-named creatures that credit the objective.

Run: `uv run --script tools/guide-compiler/tests/test_item1336.py`. No DB, no client, no model call.
"""

import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

MON = cg.QUEST_OBJECTIVE_MONSTER
OBJ = {12678: [(MON, 28763, 0), (MON, 28764, 0)]}
CREDIT = {28764: {28576, 28577}, 28763: {28999}}
NAMES = {28660: "Citizen of Havenshire", 28576: "Citizen of Havenshire", 28577: "Citizen of Havenshire",
         28764: "[Phase 1] Citizen of Havenshire Proxy Creature", 28999: "Other"}
SPAWNS = {28763: [(609, 2150.0, -5763.0)], 28660: [(609, 1675.0, -5940.0)], 28576: [(609, 2150.0, -5745.0)], 28577: [(609, 2200.0, -5760.0)],
          28999: [(609, 2150.0, -5763.0)]}
PLAIN = {28660: ("", "", 0, 0)}


def row(npc=28660, obj=2, at=(609, 2150.35, -5763.57)):
    r = {"guide": "G", "action": "kill", "quest_id": 12678, "objective_index": obj, "npc_id": npc, "npc_name": "n"}
    r["map_id"], r["world_x"], r["world_y"] = at
    return r


def run(r, templates):
    return cg.resolve_unspawned_kill_ids([r], OBJ, CREDIT, SPAWNS, NAMES, templates)


def test_the_28660_row_takes_the_same_named_creditors_nearest_first():
    r = row()
    c = run(r, PLAIN)
    assert c["name_creditor"] == 1
    assert (r["npc_id"], r["npc_ids"], r["npc_id_zygor"], r["kill_id_how"]) == (
        28576, [28576, 28577], 28660, "name_creditor")


def test_a_spawned_npc_with_smartai_or_a_script_is_left_alone():
    for tpl in (("SmartAI", "", 0, 0), ("", "npc_scripted", 0, 0)):
        r = row()
        assert run(r, {28660: tpl}).total() == 0
        assert r["npc_id"] == 28660 and "kill_id_how" not in r


def test_a_crediting_npc_is_left_alone():
    for tpl, npc, obj in ((("", "", 28764, 0), 28660, 2), (("", "", 0, 0), 28763, 1)):
        r = row(npc=npc, obj=obj)
        assert run(r, {npc: tpl}).total() == 0
        assert r["npc_id"] == npc and "kill_id_how" not in r


def test_no_templates_keeps_the_old_behaviour():
    r = row()
    assert cg.resolve_unspawned_kill_ids([r], OBJ, CREDIT, SPAWNS, NAMES).total() == 0
    assert r["npc_id"] == 28660


def test_a_far_creditor_is_listed_and_a_credit_caster_row_is_skipped():
    far = row(at=(609, 0.0, 0.0))
    run(far, PLAIN)
    assert far["npc_id"] == 28660 and far["kill_credit_unresolved"].startswith("nearest_creditor_")
    done = dict(row(), kill_id_how="credit_caster")
    run(done, PLAIN)
    assert done["npc_id"] == 28660


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
