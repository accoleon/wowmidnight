#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1321 offline tests: an id-bearing `click <name>##<id>` line whose gameobject has no spawn near the row's
point, and a same-name spellclick creature near it, compiles to a `talk` on that creature (Death Knight starter:
`click Scarlet Cannon##176216` is a Stratholme object; the cannon on map 609 is creature 28833).

Run: `uv run --script tools/guide-compiler/tests/test_item1321.py`. Fixtures only: no DB, no client, no model call.
"""

import importlib.util
import os
import sys
from collections import Counter, defaultdict

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

GUIDE = {"source": "zygor", "guide": "Leveling Guides\\Starter Guides\\Death Knight Starter"}
BODY = """step
click Scarlet Cannon##176216
Fire the cannon |q 12701/1 |goto Acherus: The Ebon Hold/0 50.00,50.00
"""
GO, CREATURE, MAP = 176216, 28833, 609
POINT = (50.0, 50.0)


def go_index():
    return {GO}, defaultdict(set, {"Scarlet Cannon": {GO}}), {GO: "Scarlet Cannon"}, {}, {GO}


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    for c in (cg.CLICK_SPELLCLICK_ROWS, cg.CLICK_UNSELECTABLE_ROWS, cg.CLICK_NEAREST, cg.CLICK_NAME_AMBIGUOUS):
        c.clear()

    def locate(records, uimap_index, librover, overrides):
        for r in records:
            if r.get("coords"):
                r.update({"map_id": MAP, "world_x": r["coords"]["x"], "world_y": r["coords"]["y"], "loc_source": "zone"})
        return Counter(), Counter(), set()
    monkeypatch.setattr(cg, "locate_records", locate)


def world(monkeypatch, flags, creatures, go_spawns, creature_spawns):
    monkeypatch.setattr(cg, "load_click_name_facts", lambda db, go, names: (flags, creatures))
    monkeypatch.setattr(cg, "world_points", lambda db, kind, entries: go_spawns if kind == "gameobject" else creature_spawns)


def run(vehicles=None):
    recs = cg.parse_zygor_steps(GUIDE, BODY, go_index(), Counter())
    counts = cg.resolve_click_spellclick_creatures(recs, {}, {}, [], "fake-db", vehicles)
    return recs, counts


def test_an_object_spawned_elsewhere_becomes_a_boarding_talk_on_the_creature(monkeypatch):
    world(monkeypatch, {}, {"scarlet cannon": [CREATURE]}, {GO: [(329, 3567.8, -2947.3)]},
          {CREATURE: [(MAP, POINT[0] + 3, POINT[1])]})
    recs, counts = run(vehicles={CREATURE: "ride"})
    assert counts == Counter({"spellclick_creature": 1})
    r = recs[0]
    assert (r["action"], r["npc_id"], r["npc_name"], r["gameobject_id"], r["in_vehicle"]) == ("talk", CREATURE, "Scarlet Cannon", None, 1)
    assert "gameobject_name" not in r and "_click_name" not in r
    assert len(cg.CLICK_SPELLCLICK_ROWS) == 1


def test_an_object_spawned_near_the_point_stays_a_click(monkeypatch):
    # any flags: the object near the point is not required to be selectable
    world(monkeypatch, {GO: cg.GO_FLAG_NOT_SELECTABLE}, {"scarlet cannon": [CREATURE]},
          {GO: [(MAP, POINT[0] + 5, POINT[1])]}, {CREATURE: [(MAP, POINT[0] + 3, POINT[1])]})
    recs, counts = run()
    assert counts == Counter({"id_object_on_map": 1})
    assert (recs[0]["action"], recs[0]["gameobject_id"]) == ("click", GO)


def test_an_object_spawned_far_on_the_same_map_stays_a_click(monkeypatch):
    # Eye of Twilight 206569: the quest ender stands 450 yd from the point; the same-name creature 48116 is at it
    world(monkeypatch, {}, {"scarlet cannon": [CREATURE]}, {GO: [(MAP, POINT[0] + 450, POINT[1])]},
          {CREATURE: [(MAP, POINT[0], POINT[1])]})
    recs, counts = run()
    assert counts == Counter({"id_object_on_map": 1})
    assert (recs[0]["action"], recs[0]["gameobject_id"]) == ("click", GO)


def test_the_same_object_on_another_map_does_not_count_as_near(monkeypatch):
    world(monkeypatch, {}, {"scarlet cannon": [CREATURE]}, {GO: [(329, POINT[0], POINT[1])]},
          {CREATURE: [(MAP, POINT[0], POINT[1])]})
    recs, counts = run()
    assert recs[0]["action"] == "talk"


def test_no_creature_leaves_the_click_unchanged_even_on_a_not_selectable_object(monkeypatch):
    world(monkeypatch, {GO: cg.GO_FLAG_NOT_SELECTABLE}, {}, {GO: [(329, 3567.8, -2947.3)]}, {})
    recs, counts = run()
    assert counts == Counter()
    assert (recs[0]["action"], recs[0]["gameobject_id"], recs[0]["quest_id"]) == ("click", GO, 12701)
    assert not cg.CLICK_UNSELECTABLE_ROWS


def test_a_creature_out_of_reach_leaves_the_click(monkeypatch):
    far = POINT[0] + cg.CLICK_NAME_SPAWN_RADIUS + 5
    world(monkeypatch, {}, {"scarlet cannon": [CREATURE]}, {GO: [(329, 1.0, 1.0)]}, {CREATURE: [(MAP, far, POINT[1])]})
    recs, counts = run()
    assert (recs[0]["action"], recs[0]["gameobject_id"]) == ("click", GO)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
