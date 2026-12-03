#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1163 offline tests: an id-less `click <name>` line compiles to the spellclick creature of that name when no
selectable gameobject of that name stands near the row's point (Light's Arsenal 86848: the weapon creatures are the
click target, the plaques are not selectable).

Run: `uv run --script tools/guide-compiler/tests/test_item1163.py`. Fixtures only: no DB, no client, no model call.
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

GUIDE = {"source": "zygor", "guide": "Leveling Guides\\G\\One"}
WEAPONS = [("Infinity Blades", 240915, 553835), ("Cosmic Infuser", 240921, 553852), ("Devastation", 240950, 553839),
           ("Netherstrand Longbow", 240958, 553910), ("Staff of Disintegration", 240963, 553848),
           ("Warp Slicer", 240965, 553846), ("Scourgebane", 241012, 553851)]
POINT = (44.80, 24.20)
BODY = "".join("""step
click %s
Collect the Weapon |q 86848/1 |goto Isle of Quel Danas (Intro)/0 44.80,24.20 |count %d hidden
""" % (name, k) for k, (name, _c, _g) in enumerate(WEAPONS, 1))
EMPTY_INDEX = (set(), defaultdict(set), {}, {}, set())


def go_index():
    gos = {go: name for name, _c, go in WEAPONS}
    names = defaultdict(set)
    for entry, name in gos.items():
        names[name].add(entry)
    return set(gos), names, dict(gos), {}, set(gos)


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    for c in (cg.CLICK_SPELLCLICK_ROWS, cg.CLICK_UNSELECTABLE_ROWS, cg.CLICK_NEAREST, cg.CLICK_NAME_AMBIGUOUS):
        c.clear()

    def locate(records, uimap_index, librover, overrides):
        for r in records:
            if r.get("coords"):
                r.update({"map_id": 2858, "world_x": r["coords"]["x"], "world_y": r["coords"]["y"], "loc_source": "zone"})
        return Counter(), Counter(), set()
    monkeypatch.setattr(cg, "locate_records", locate)


def facts(monkeypatch, flags, creatures, go_spawns, creature_spawns):
    monkeypatch.setattr(cg, "load_click_name_facts", lambda db, go, names: (flags, creatures))
    monkeypatch.setattr(cg, "world_points", lambda db, kind, entries: go_spawns if kind == "gameobject" else creature_spawns)


def run(body, index, vehicles=None):
    recs = cg.parse_zygor_steps(GUIDE, body, index, Counter())
    counts = cg.resolve_click_spellclick_creatures(recs, {}, {}, [], "fake-db", vehicles)
    return recs, counts


def weapon_world(selectable):
    flags = {go: 0 if selectable else cg.GO_FLAG_NOT_SELECTABLE for _n, _c, go in WEAPONS}
    creatures = {n.lower(): [c] for n, c, _g in WEAPONS}
    go_spawns = {go: [(2858, *POINT)] for _n, _c, go in WEAPONS}
    c_spawns = {c: [(2858, POINT[0] + 1, POINT[1])] for _n, c, _g in WEAPONS}
    return flags, creatures, go_spawns, c_spawns


def test_lights_arsenal_weapons_are_spellclick_talk_rows(monkeypatch):
    facts(monkeypatch, *weapon_world(selectable=False))
    recs, counts = run(BODY, go_index())
    assert counts == Counter({"spellclick_creature": 7})
    assert [(r["action"], r["npc_id"], r["gameobject_id"], r["quest_id"], r["objective_index"]) for r in recs] == [
        ("talk", c, None, 86848, 1) for _n, c, _g in WEAPONS]
    assert [r["npc_name"] for r in recs] == [n for n, _c, _g in WEAPONS]
    assert not any("_click_name" in r or "gameobject_name" in r for r in recs)
    assert all(r["bound"] for r in recs)
    cg.apply_objective_counts(recs, {86848: [7]}, Counter())
    done = [[(c["kind"], c["arg3"]) for c in r["conditions"] if c["role"] == "complete"] for r in recs]
    assert done == [[("objective_remaining", left)] for left in (6, 5, 4, 3, 2, 1, 0)]
    assert len(cg.CLICK_SPELLCLICK_ROWS) == 7


def test_a_vehicle_creature_boards_like_clicknpc(monkeypatch):
    facts(monkeypatch, *weapon_world(selectable=False))
    recs, _ = run(BODY, go_index(), vehicles={240915: "ride"})
    assert [r["in_vehicle"] for r in recs] == [1, 0, 0, 0, 0, 0, 0]


def test_a_selectable_object_of_the_name_still_wins(monkeypatch):
    facts(monkeypatch, *weapon_world(selectable=True))
    recs, counts = run(BODY, go_index())
    assert counts == Counter({"selectable_object": 7})
    assert [(r["action"], r["gameobject_id"]) for r in recs] == [("click", g) for _n, _c, g in WEAPONS]


def test_a_selectable_object_out_of_reach_does_not_win(monkeypatch):
    flags, creatures, go_spawns, c_spawns = weapon_world(selectable=True)
    far = {go: [(2858, POINT[0] + cg.CLICK_NAME_SPAWN_RADIUS + 5, POINT[1])] for go in go_spawns}
    facts(monkeypatch, flags, creatures, far, c_spawns)
    recs, counts = run(BODY, go_index())
    assert counts == Counter({"spellclick_creature": 7})


def test_not_selectable_object_without_creature_falls_back(monkeypatch):
    flags, _c, go_spawns, _s = weapon_world(selectable=False)
    facts(monkeypatch, flags, {}, go_spawns, {})
    recs, counts = run(BODY, go_index())
    assert counts == Counter({"unselectable_object": 7})
    assert [(r["action"], r["gameobject_id"], r["quest_id"]) for r in recs] == [("objective", None, 86848)] * 7
    assert len(cg.CLICK_UNSELECTABLE_ROWS) == 7


def test_creature_out_of_reach_is_no_match(monkeypatch):
    flags, creatures, go_spawns, _s = weapon_world(selectable=False)
    far = {c: [(2858, POINT[0] + cg.CLICK_NAME_SPAWN_RADIUS + 5, POINT[1])] for c in (x[1] for x in WEAPONS)}
    facts(monkeypatch, flags, creatures, go_spawns, far)
    recs, counts = run(BODY, go_index())
    assert counts == Counter({"unselectable_object": 7})


def test_a_failed_query_leaves_rows_as_clicks_and_removes_markers(monkeypatch):
    monkeypatch.setattr(cg, "load_click_name_facts", lambda *a: None)
    recs = cg.parse_zygor_steps(GUIDE, BODY, go_index(), Counter())
    assert cg.resolve_click_spellclick_creatures(recs, {}, {}, [], "fake-db") is None
    assert all(r["action"] == "click" and "_click_name" not in r for r in recs)


def test_name_unknown_to_gameobjects_with_a_creature_becomes_talk(monkeypatch):
    body = """step
click Warp Slicer |goto Isle of Quel Danas (Intro)/0 44.80,24.20
Pick it up |q 86848/1 |goto Isle of Quel Danas (Intro)/0 44.80,24.20
"""
    facts(monkeypatch, {}, {"warp slicer": [240965]}, {}, {240965: [(2858, *POINT)]})
    recs, counts = run(body, EMPTY_INDEX)
    assert [(r["action"], r["npc_id"]) for r in recs][0] == ("talk", 240965)


def test_a_line_with_an_id_is_untouched(monkeypatch):
    facts(monkeypatch, *weapon_world(selectable=False))
    recs, counts = run("""step
click Staff of Disintegration##553848
Collect the Weapon |q 86848/1 |goto Isle of Quel Danas (Intro)/0 44.80,24.20
""", go_index())
    assert recs[0]["action"] == "click" and recs[0]["gameobject_id"] == 553848


FORENSIC = """step
click Windyfin Gorloc Corpse
Watch the dialogue
Dissect the Windyfin Gorloc Corpse |q 66104/2 |goto The Waking Shores/0 74.47,42.20
step
click Soggymaw Gorloc Corpse
Watch the dialogue
Dissect the Soggymaw Gorloc Corpse |q 66104/1 |goto The Waking Shores/0 74.46,42.21
"""
CORPSES = {"windyfin gorloc corpse": [187883], "soggymaw gorloc corpse": [187882]}
CORPSE_SPAWNS = {187883: [(2858, 74.47, 42.20)], 187882: [(2858, 74.46, 42.21)]}


def test_a_pointless_click_line_takes_its_block_quest_as_a_spellclick_talk(monkeypatch):
    # The click line has no `|q` and no `|goto` of its own: it waits for this pass instead of being dropped.
    facts(monkeypatch, {}, CORPSES, {}, CORPSE_SPAWNS)
    recs, counts = run(FORENSIC, EMPTY_INDEX)
    assert counts["spellclick_creature"] == 2 and counts["bound"] == 2
    assert [(r["action"], r["npc_id"], r["quest_id"], r["objective_index"], r.get("bound")) for r in recs] == [
        ("talk", 187883, 66104, 2, True), ("talk", 187882, 66104, 1, True)]
    assert all(r["raw"].startswith("click ") and r["coords"] for r in recs)
    assert not any(k.startswith(("_click", "_pend")) for r in recs for k in r)


def test_a_pointless_click_line_without_a_creature_is_dropped(monkeypatch):
    facts(monkeypatch, {}, {}, {}, {})
    recs, counts = run(FORENSIC, EMPTY_INDEX)
    assert counts["unresolved_dropped"] == 2
    assert [(r["action"], r["npc_id"], r["quest_id"], r["objective_index"]) for r in recs] == [
        ("objective", None, 66104, 2), ("objective", None, 66104, 1)]
    assert all(r["raw"].startswith("Dissect ") for r in recs)
    assert not any(k.startswith(("_click", "_pend")) for r in recs for k in r)


def test_a_failed_query_drops_the_pointless_click_rows(monkeypatch):
    monkeypatch.setattr(cg, "load_click_name_facts", lambda *a: None)
    recs = cg.parse_zygor_steps(GUIDE, FORENSIC, EMPTY_INDEX, Counter())
    assert cg.resolve_click_spellclick_creatures(recs, {}, {}, [], "fake-db") is None
    assert [r["raw"].split()[0] for r in recs] == ["Dissect", "Dissect"]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
