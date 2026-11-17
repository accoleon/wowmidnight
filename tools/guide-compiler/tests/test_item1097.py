#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1097 offline tests: a `use` row whose quest POI is on another map than its anchor is placed 'stand'.

A POI on the anchor's map still wins, other actions keep the POI, a `use` row with no anchor keeps the POI.

Run: `uv run --script tools/guide-compiler/tests/test_item1097.py`. Fixtures only: no DB, no client, no model call.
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

POIS = {88719: {1: [(1, 2552, 2813.0, -2462.0)]}}
POIS_BOTH = {88719: {1: [(1, 2552, 2813.0, -2462.0), (2, 0, -8900.0, 600.0)]}}


def rows(action="use", with_anchor=True):
    base = {"source": "zygor", "guide": "G", "faction": None}
    out = []
    if with_anchor:
        out.append(dict(base, order=7, action="talk", loc_source="zone", map_id=0, world_x=-8800.0, world_y=600.0))
    out.append(dict(base, order=8, action=action, quest_id=88719, objective_index=2, loc_source=None))
    return out


def run(records, pois=POIS):
    cg.is_leveling_step = lambda r: True
    return cg.fallback_locations(records, {}, {}, pois), records[-1]


def test_use_on_other_map_is_stand():
    counts, rec = run(rows())
    assert rec["loc_source"] == "stand" and rec.get("map_id") is None
    assert counts["stand_use_other_map"] == 1 and counts["stand"] == 1 and counts["poi"] == 0


def test_poi_on_anchor_map_still_wins():
    _, rec = run(rows(), POIS_BOTH)
    assert rec["loc_source"] == "poi" and rec["map_id"] == 0


def test_other_action_keeps_poi():
    _, rec = run(rows("kill"))
    assert rec["loc_source"] == "poi" and rec["map_id"] == 2552


def test_use_without_anchor_keeps_poi():
    _, rec = run(rows(with_anchor=False))
    assert rec["loc_source"] == "poi" and rec["map_id"] == 2552


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
