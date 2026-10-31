#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 762 offline tests: tc-probe's checks on the guide steps (event gate, dead givers, phase report).

Run: `uv run --script tools/guide-compiler/tests/test_item762.py`. No DB, no client, no model call: the world
is a tc-probe `World` built from row lists.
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
tcworld = cg.tcworld


def _world():
    spawns = {"gameobject": [(1, 411616, 0, 1.0, 2.0, 3.0, 0, 0), (2, 411616, 1, 4.0, 5.0, 6.0, 0, 0)],
              "creature": [(10, 700, 0, 0.0, 0.0, 0.0, 999, 0), (11, 900, 0, 0.0, 0.0, 0.0, 0, 0),
                           (12, 950, 0, 0.0, 0.0, 0.0, 0, 0)]}
    events = {"gameobject": [(8, 1), (8, 2)], "creature": [(2, 11), (7, 11)]}
    relations = [("starter", "creature", 100, 900), ("ender", "creature", 100, 4242)]
    quests = [(100, 0, 2, 0), (555, 0, 2, 0), (556, 0x80000, 2, 0), (1, 0, 2, 0)]
    return tcworld.World(spawns, events, relations, [], [], quest_rows=quests)


def _rec(action, order, **kw):
    r = {"source": "zygor", "guide": "G", "faction": None, "order": order, "action": action, "raw": action,
         "quest_id": None, "npc_id": None, "gameobject_id": None, "instance_map": None, "conditions": []}
    r.update(kw)
    return r


def test_event_only_target_gets_the_game_event_gate():
    only = cg.line_conditions("click Portal |only if level >= 10 |complete itemcount(5) > 0", ctx={"quest_id": None})
    recs = [_rec("click", 0, gameobject_id=411616, conditions=only),
            _rec("talk", 1, npc_id=900),                                 # two events: an OR
            _rec("talk", 2, npc_id=950)]                                 # not evented: untouched
    found, gated = cg.probe_steps(recs, _world())
    assert gated == 2 and found == []
    gate = [c for c in recs[0]["conditions"] if c["role"] == "only"]
    assert gate[0] == next(c for c in only if c["role"] == "only")              # the guide's own test, unchanged
    assert (gate[1]["alt"], gate[1]["kind"], gate[1]["arg1"], len(gate)) == (0, "game_event", 8, 2)
    assert [c["kind"] for c in recs[0]["conditions"] if c["role"] == "complete"] == ["item"]
    assert sorted((c["alt"], c["arg1"]) for c in recs[1]["conditions"]) == [(0, 2), (1, 7)]
    assert recs[2]["conditions"] == []
    sql = "".join(cg.step_conditions(recs[1], {}, set()))
    assert "'guide'" in sql and "'game_event',2" in sql and "'game_event',7" in sql and recs[1]["only_cond"]


def test_dead_givers_and_phase_report(tmp_path):
    recs = [_rec("accept", 0, quest_id=100), _rec("turnin", 1, quest_id=100), _rec("accept", 2, quest_id=555),
            _rec("kill", 3, npc_id=700), _rec("accept", 4, quest_id=1, instance_map=33),   # a dungeon row: skipped
            _rec("accept", 5, quest_id=556), _rec("turnin", 6, quest_id=777)]
    found, _gated = cg.probe_steps(recs, _world())
    assert [(d.kind, d.ref_id, d.quest, d.entry, d.src_line) for d in found] == [
        ("ender_unspawned", 1, 100, None, "G#1"), ("no_starter", 2, 555, None, "G#2"),
        ("phase_unreached", 3, None, 700, "G#3"), ("no_starter_exempt", 5, 556, None, "G#5"),
        ("quest_missing", 6, 777, None, "G#6")]
    assert found[3].detail == "accept quest 556: auto-accept (Flags 0x80000)"
    cg.write_probe_output(str(tmp_path), found, 0)
    report = (tmp_path / "report.md").read_text()
    assert "## Defects" in report and "| phase_unreached | no | 1 |" in report
    sql = (tmp_path / "characters_bot_guide_step_defect.sql").read_text()
    assert "'ender_unspawned'" in sql and "'no_starter'" in sql and "'quest_missing'" in sql
    assert "phase_unreached" not in sql and "no_starter_exempt" not in sql


def test_world_accessors_keep_the_old_shapes(monkeypatch):
    monkeypatch.setattr(cg, "tc_world", lambda db: _world())
    assert cg.world_points("db", "gameobject", {411616, 5}) == {411616: [(0, 1.0, 2.0), (1, 4.0, 5.0)]}
    assert cg.creature_givers("db", {100, 555}) == {100: {"S": {900}, "E": {4242}}}
    monkeypatch.setattr(cg, "tc_world", lambda db: None)
    assert cg.world_points("db", "creature", {1}) is None and cg.creature_givers("db", {1}) is None
    assert cg.world_points("db", "creature", set()) == {}


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
