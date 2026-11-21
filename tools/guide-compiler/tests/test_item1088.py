#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1088 offline tests: an `accept` row whose quest starters are summons only is placed 'stand'.

A starter with a spawn still places 'npc'; a gameobject starter, a turn-in, or a quest with no creature
starter keeps the POI.

Run: `uv run --script tools/guide-compiler/tests/test_item1088.py`. Fixtures only: no DB, no client, no model call.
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

Q = 28728
POIS = {Q: {-1: [(1, 1, 10545.0, 875.0)]}}
GIVERS = {Q: {"S": {49480}, "E": {49479}}}


def rows(action="accept"):
    base = {"source": "zygor", "guide": "G", "faction": None}
    return [dict(base, order=7, action="talk", loc_source="zone", map_id=1, world_x=10500.0, world_y=800.0),
            dict(base, order=8, action=action, quest_id=Q, loc_source=None)]


def run(records, givers=GIVERS, spawns=None, go=frozenset()):
    cg.is_leveling_step = lambda r: True
    return cg.fallback_locations(records, givers, spawns or {}, POIS, frozenset(), go), records[-1]


def test_summon_only_starter_accept_is_stand():
    counts, rec = run(rows())
    assert rec["loc_source"] == "stand" and rec.get("map_id") is None and rec.get("world_x") is None
    assert counts["stand"] == 1 and counts["stand_giver_unspawned"] == 1 and counts["poi"] == 0


def test_spawned_starter_is_npc():
    counts, rec = run(rows(), spawns={49480: [(1, 10000.0, 700.0)]})
    assert rec["loc_source"] == "npc" and counts["stand_giver_unspawned"] == 0


def test_gameobject_starter_keeps_poi():
    counts, rec = run(rows(), go=frozenset({Q}))
    assert rec["loc_source"] == "poi" and counts["stand_giver_unspawned"] == 0


def test_turnin_with_summon_only_ender_keeps_poi():
    counts, rec = run(rows("turnin"), givers={Q: {"S": set(), "E": {49479}}})
    assert rec["loc_source"] == "poi" and counts["stand_giver_unspawned"] == 0


def test_accept_without_creature_starter_keeps_poi():
    counts, rec = run(rows(), givers={})
    assert rec["loc_source"] == "poi" and counts["stand_giver_unspawned"] == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
