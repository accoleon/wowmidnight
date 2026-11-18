#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1105 offline tests: `bot_instance_route.world_z` for the boss, compiled and entrance sources.

Run: `uv run --script tools/guide-compiler/tests/test_item1105.py`. Fixtures only: no DB, no client, no model call.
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

MAP = 33
GUIDE = {"instance_map": MAP, "source": "zygor", "guide": "G"}


def build(monkeypatch, steps, spawns, anchors):
    monkeypatch.setattr(cg, "world_points_z", lambda db, kind, entries: spawns)
    monkeypatch.setattr(cg, "load_safe_locs", lambda db, maps: anchors)
    recs = [dict(instance_map=MAP, source="zygor", guide="G", **s) for s in steps]
    return cg.build_instance_routes(recs, {("zygor", "G"): GUIDE}, "db")


def test_three_sources_carry_z(monkeypatch):
    steps = [
        {"action": "goto", "world_x": 100.0, "world_y": 100.0, "npc_id": 7, "npc_name": "Guard"},
        {"action": "kill", "world_x": 200.0, "world_y": 200.0, "npc_id": 9, "npc_name": "Boss"},
    ]
    spawns = {7: [(MAP, 103.0, 100.0, 12.5), (MAP, 100.0, 101.0, -40.0)],
              9: [(MAP, 210.0, 205.0, 31.0), (5, 1.0, 1.0, 99.0)]}
    rows = build(monkeypatch, steps, spawns, {MAP: (1.0, 2.0, 3.5)})
    by = {(r[7], r[2]): r for r in rows}
    assert by[("entrance", 1.0)][4] == 3.5
    # the nearest spawn of the named creature, not the other one
    assert by[("compiled", 100.0)][4] == -40.0
    assert by[("boss", 210.0)][4] == 31.0


def test_compiled_null_when_spawn_out_of_radius_or_no_creature(monkeypatch):
    steps = [
        {"action": "goto", "world_x": 100.0, "world_y": 100.0, "npc_id": 7, "npc_name": "Far"},
        {"action": "goto", "world_x": 300.0, "world_y": 300.0},
        {"action": "goto", "world_x": 400.0, "world_y": 400.0, "npc_ids": [8], "npc_name": "Multi"},
    ]
    spawns = {7: [(MAP, 120.0, 100.0, 5.0)], 8: [(MAP, 405.0, 400.0, 8.0)]}
    rows = build(monkeypatch, steps, spawns, {MAP: (1.0, 2.0, None)})
    by = {(r[7], r[2]): r for r in rows}
    assert by[("compiled", 100.0)][4] is None
    assert by[("compiled", 300.0)][4] is None
    assert by[("compiled", 400.0)][4] == 8.0
    assert by[("entrance", 1.0)][4] is None


def test_dedup_keeps_kept_rows_z(monkeypatch):
    steps = [
        {"action": "goto", "world_x": 100.0, "world_y": 100.0, "npc_id": 7, "npc_name": "A"},
        {"action": "goto", "world_x": 102.0, "world_y": 100.0, "npc_id": 8, "npc_name": "B"},
    ]
    spawns = {7: [(MAP, 100.0, 100.0, 1.0)], 8: [(MAP, 102.0, 100.0, 2.0)]}
    rows = [r for r in build(monkeypatch, steps, spawns, {}) if r[7] == "compiled"]
    assert len(rows) == 1 and rows[0][4] == 1.0


def test_sql_null_and_coverage():
    rows = [(MAP, 0, 1.0, 2.0, None, 6.0, "", "entrance"), (MAP, 1, 3.0, 4.0, 5.5, 6.0, "B", "boss")]
    sql = "".join(cg.routes_sql_lines([], {}, rows, []))
    assert "world_y,world_z,arrive_radius" in sql
    ins = [ln for ln in sql.splitlines() if ln.startswith("INSERT INTO bot_instance_route")]
    assert ",NULL," in ins[0] and "5.5" in ins[1]
    cov, line = cg.route_z_coverage(rows)
    assert cov == {"entrance": (0, 1), "boss": (1, 0)}
    assert "boss 1 z / 0 NULL" in line and "entrance 0 z / 1 NULL" in line


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
