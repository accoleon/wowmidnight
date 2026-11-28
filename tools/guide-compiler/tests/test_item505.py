#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "hypothesis>=6,<7"]
# ///
"""Item 505 offline tests for the guide compiler's ahead-of-time location pass.

Run: `uv run --script tools/guide-compiler/tests/test_item505.py` (or `pytest` on this file).
No DB, no client and no model call: the LibRover lines, the UiMap index and the spawns are
synthetic or come from tests/fixtures/game_facts.json (game facts only, no guide rows).
"""

import importlib.util
import json
import math
import os
import sys

import pytest
from hypothesis import assume, given, strategies as st

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "compile_guides.py")
spec = importlib.util.spec_from_file_location("compile_guides", SRC)
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

FACTS = json.load(open(os.path.join(HERE, "fixtures", "game_facts.json")))


def index_from_facts():
    by_id, by_uid_map, area_id, area_uid_map = {}, {}, {}, {}
    for uid, a in FACTS["assignments"].items():
        uid = int(uid)
        row = (a["map"], *a["box"])
        by_id[uid] = row
        by_uid_map[(uid, a["map"])] = row
        area_id[uid] = a["area"]
        area_uid_map[(uid, a["map"])] = a["area"]
    return {"by_id": by_id, "by_uid_map": by_uid_map, "area_by_id": area_id, "area_by_uid_map": area_uid_map}


IDX = index_from_facts()


def rec(**kw):
    base = {"source": "zygor", "guide": "G\\One", "faction": "Both", "order": 0, "action": "accept",
            "instance_map": None, "coords": None, "quest_id": None, "npc_id": None, "npc_name": None}
    base.update(kw)
    return base


def goto(zone, floor, x=50.0, y=50.0):
    return {"frame": "zone", "zone": zone, "map_hint": floor, "x": x, "y": y}


# --- LibRover parser ---------------------------------------------------------------------------

def test_librover_lines():
    assert cg.parse_librover_line('["The Frozen Throne"] = {[0]=1602},') == ("The Frozen Throne", {0: 1602})
    assert cg.parse_librover_line('["The War Creche"]={[0]=2102, [1]=2373, },') == \
        ("The War Creche", {0: 2102, 1: 2373})
    assert cg.parse_librover_line('["Mardum, the Shattered Abyss C"] = {[0]=672, [1]=673, [2]=674, [3]=675},')[0] \
        == "Mardum, the Shattered Abyss C"
    assert cg.parse_librover_line("['Dreadscar Rift Warlock Intro'] = {[0]=718},\t-- Warlock") == \
        ("Dreadscar Rift Warlock Intro", {0: 718})
    assert cg.parse_librover_line('["Dalaran L"] = {[4]=626, [10]=627,default=10},')[1] == \
        {4: 626, 10: 627, "default": 10}


@pytest.mark.parametrize("line", [
    '["Foo"] = {hostile=false},', '["Foo/1"] = {[1]=5, hostile=true},', "-- comment", "",
    '["Foo"] = {},', "local x = {[1]=2}",
])
def test_librover_rejects_other_shapes(line):
    assert cg.parse_librover_line(line) is None


@given(st.dictionaries(st.integers(0, 20), st.integers(1, 9999), min_size=1, max_size=6),
       st.text(alphabet="abcdefg ,'-", min_size=1, max_size=20).filter(lambda s: s.strip() == s and s))
def test_librover_round_trip(floors, zone):
    body = ", ".join(f"[{k}]={v}" for k, v in floors.items())
    assert cg.parse_librover_line(f'["{zone}"] = {{{body}, }},') == (zone, floors)


def test_librover_first_duplicate_wins():
    z = cg.parse_librover(['["A"] = {[0]=1},', '["A"] = {[0]=2},'])
    assert z == {"A": {0: 1}}


# --- resolution order --------------------------------------------------------------------------

LR = {"Dalaran": {1: 125, 2: 126}, "Dalaran L": {4: 626, 10: 627, "default": 10},
      "Foo": {0: 10}, "Foo A": {0: 20}, "Solo": {3: 33}, "Two": {1: 41, 2: 42},
      "Mardum, the Shattered Abyss C": {0: 672}, "Mardum, the Shattered Abyss": {0: 999}}


def test_exact_key_beats_strip():
    assert cg.resolve_zone("Foo A", 0, "G", LR, []) == (20, "zone")
    assert cg.resolve_zone("Mardum, the Shattered Abyss C", 0, "G", LR, []) == (672, "zone")


def test_strip_one_lone_capital():
    lr = {"Dalaran": {1: 125}}
    assert cg.resolve_zone("Dalaran L", 1, "G", lr, []) == (125, "zone")
    assert cg.resolve_zone("Dalaran LM", 1, "G", lr, []) == (None, None)
    assert cg.resolve_zone("DalaranL", 1, "G", lr, []) == (None, None)
    assert cg.strip_lone_capital("Dalaran L") == "Dalaran"
    assert cg.strip_lone_capital("Dalaran LL") is None
    assert cg.strip_lone_capital("A") is None


def test_floor_rules():
    assert cg.resolve_zone("Dalaran L", None, "G", LR, [])[0] == 627       # default floor
    assert cg.resolve_zone("Solo", 0, "G", LR, [])[0] == 33                # single floor, floor absent
    assert cg.resolve_zone("Solo", None, "G", LR, [])[0] == 33
    assert cg.resolve_zone("Two", 0, "G", LR, []) == (None, None)          # ambiguous -> unresolved
    assert cg.resolve_zone("Two", None, "G", LR, []) == (None, None)
    assert cg.resolve_zone("Two", 2, "G", LR, []) == (42, "zone")


def test_overrides_after_keys_and_stale():
    ov = [("Leveling*", "Two", None, 77, "r"), ("Other*", "Two", 0, 78, "r"), ("*", "Foo", None, 5, "r")]
    used = set()
    assert cg.resolve_zone("Two", 0, "Leveling\\X", LR, ov, used) == (77, "manual")
    assert cg.resolve_zone("Foo", 0, "Leveling\\X", LR, ov, used) == (10, "zone")   # key wins, row unused
    assert used == {0}
    assert cg.stale_overrides(ov, used) == [ov[1], ov[2]]


def test_override_file(tmp_path):
    f = tmp_path / "o.tsv"
    f.write_text("# header\n\nLeveling*\tZ\t*\t12\twhy\nG\tY\t3\t13\t\n")
    assert cg.load_zone_overrides(str(f)) == [("Leveling*", "Z", None, 12, "why"), ("G", "Y", 3, 13, "")]
    assert cg.load_zone_overrides(str(tmp_path / "missing")) == []


def test_shipped_override_file_parses():
    assert isinstance(cg.load_zone_overrides(), list)


@given(st.text(alphabet="abcXYZ ", min_size=1, max_size=12))
def test_resolve_is_deterministic(zone):
    a = cg.resolve_zone(zone, 0, "G", LR, [])
    assert a == cg.resolve_zone(zone, 0, "G", LR, [])


# --- uimap_world regression ----------------------------------------------------------------------

@pytest.mark.parametrize("p", FACTS["points"], ids=lambda p: p["name"])
def test_uimap_world_points(p):
    map_id, x, y = cg.uimap_world(IDX, p["uimap"], p["x"], p["y"])
    if "spawn" in p:
        assert map_id == p["spawn"]["map"]
        assert math.hypot(x - p["spawn"]["x"], y - p["spawn"]["y"]) <= p["max_yards"]
    else:
        assert map_id == p["golden"]["map"]
        assert (x, y) == pytest.approx((p["golden"]["x"], p["golden"]["y"]), abs=0.01)


def test_area_is_none_for_whole_map_boxes():
    assert cg.uimap_area(IDX, 1602, 2297) is None
    assert cg.uimap_area(IDX, 23, 0) == 139


# --- locate + inherit ----------------------------------------------------------------------------

def located(records, lr=LR, ov=()):
    return cg.locate_records(records, IDX, lr, list(ov))


def test_locate_zone_step():
    lr = {"The Frozen Throne": {0: 1602}}
    r = rec(coords=goto("The Frozen Throne", 0, 50.7, 71.16))
    counts, unresolved, _ = located([r], lr)
    assert counts["zone"] == 1 and not unresolved
    assert (r["map_id"], r["loc_source"], r["area_id"]) == (2297, "zone", None)
    assert r["world_x"] == pytest.approx(466.676, abs=0.01)


def test_locate_unresolved_and_dungeon_untouched():
    bad = rec(coords=goto("Nowhere", 0))
    dung = rec(coords=goto("Foo", 0), instance_map=90, world_x=1.5)
    counts, unresolved, _ = located([bad, dung])
    assert bad["loc_source"] == "unresolved" and "map_id" not in bad
    assert unresolved[("G\\One", "Nowhere", 0)] == 1
    assert "loc_source" not in dung and dung["world_x"] == 1.5


def test_inherit_never_crosses_steps():
    lr = {"The Frozen Throne": {0: 1602}}
    a = rec(order=1, coords=goto("The Frozen Throne", 0, 50.7, 71.16))
    b = rec(order=1, action="talk")
    c = rec(order=2, action="talk")              # another step: stays open
    d = rec(order=1, action="talk", faction="Horde")   # another faction: stays open
    e = rec(order=1, action="talk", guide="G\\Two")
    recs = [b, a, c, d, e]
    located(recs, lr)
    un, inh, steps = cg.inherit_locations(recs)
    assert (un, inh, steps) == (3, 1, 3)
    assert b["loc_source"] == "inherited" and b["map_id"] == 2297 and b["world_x"] == a["world_x"]
    assert all(x.get("loc_source") is None for x in (c, d, e))


def test_inherit_idempotent_and_first_donor_wins():
    lr = {"The Frozen Throne": {0: 1602}, "Eastern Plaguelands": {0: 23}}
    a1 = rec(coords=goto("The Frozen Throne", 0, 50.7, 71.16))
    a2 = rec(coords=goto("Eastern Plaguelands", 0, 71.35, 48.13))
    b = rec(action="kill")
    recs = [a1, a2, b]
    located(recs, lr)
    cg.inherit_locations(recs)
    snap = json.dumps(recs, sort_keys=True)
    assert b["map_id"] == 2297
    assert cg.inherit_locations(recs)[:2] == (0, 0)
    assert json.dumps(recs, sort_keys=True) == snap


def test_unresolved_row_is_not_a_donor():
    a = rec(coords=goto("Nowhere", 0))
    b = rec(action="talk")
    recs = [a, b]
    located(recs)
    assert cg.inherit_locations(recs)[:2] == (1, 0) and b.get("loc_source") is None


# --- markup cleaner ------------------------------------------------------------------------------

TAGS = ["|q 123", "|q 123/4", "|scenariogoal 3/40527", "|scenariostage 7", "|complete hasfollower(178)",
        "|scenarioend", "|scenariostart", "|goto Foo/0 1.0,2.0", "|only if haveq(1)", "|count 3", "|future"]


def test_cleaner_examples():
    assert cg.split_zygor_name("Carrotus Maximus |q 36423/1 |goto Lunarfall/0 57.71,60.13") == ("Carrotus Maximus", None)
    assert cg.split_zygor_name("#15# Podlings |q 34806/1 |goto Foo/0 1,2") == \
        ("Podlings", "#15# Podlings |q 34806/1 |goto Foo/0 1,2")
    n, left = cg.split_zygor_name("Terror |scenariogoal Terror defeated")
    assert n == "Terror" and left == "Terror |scenariogoal Terror defeated"
    assert cg.split_zygor_name("kill the #4# Demons |q 1")[0] == "kill the Demons"
    assert cg.split_zygor_name("Plain Name") == ("Plain Name", None)
    assert cg.split_zygor_name(None) == (None, None)
    assert cg.split_zygor_name("|q 5") == (None, None) or cg.split_zygor_name("|q 5")[0] is None


@given(st.text(alphabet="abc XYZ'", min_size=1, max_size=15).filter(lambda s: s.strip()),
       st.lists(st.sampled_from(TAGS), max_size=4), st.booleans())
def test_cleaner_properties(name, tags, counted):
    raw = ("#7# " if counted else "") + name + "".join(" " + t for t in tags)
    assume("  " not in name)
    clean, left = cg.split_zygor_name(raw)
    assert clean == name.strip()                                  # never empties a real name
    assert "|" not in clean and "#" not in clean
    assert cg.split_zygor_name(clean) == (clean, None)            # idempotent
    for t in tags:
        if not t.startswith(("|q", "|goto")):
            assert left == raw                                    # the datum survives in guide_text
    if left:
        assert left == raw


def test_parse_zygor_steps_cleans_name_and_keeps_text():
    guide = {"source": "zygor", "guide": "G\\One", "faction": "Both"}
    body = "step\n" \
           "kill #15# Podlings |q 34806/1 |goto Zone/0 46.25,15.41\n" \
           "step\n" \
           "kill Kalisthene on Courage Difficulty |q 60917 |future\n"
    recs = cg.parse_zygor_steps(guide, body, None, None)
    assert [r["npc_name"] for r in recs] == ["Podlings", "Kalisthene on Courage Difficulty"]
    assert recs[0]["quest_id"] == 34806 and recs[0]["objective_index"] == 1
    assert recs[0]["guide_text"].startswith("#15# Podlings")
    assert recs[1]["quest_id"] == 60917
    assert "|" not in "".join(r["npc_name"] for r in recs)


# --- SQL emission --------------------------------------------------------------------------------

def test_sql_emission():
    lr = {"The Frozen Throne": {0: 1602}}
    a = rec(coords=goto("The Frozen Throne", 0, 50.7, 71.16), quest_id=5, npc_name="O'Brien \"x\"", level_min=1,
            level_max=2, no_walk=0, in_vehicle=0)
    b = rec(action="talk", level_min=1, level_max=2)
    dun = rec(instance_map=90, floor=2, world_x=1.5, world_y=2.5, action="kill", guide="Dungeon Guides\\X",
              role="TANK", tip="it's", level_min=1, level_max=2)
    recs = [a, b, dun]
    located(recs, lr)
    cg.inherit_locations(recs)
    lines = list(cg.routes_sql_lines(recs, {}, [], []))
    assert sum(l.startswith("DELETE FROM bot_guide_step WHERE source <> 'native';") for l in lines) == 1
    inserts = [l for l in lines if l.startswith("INSERT INTO bot_guide_step")]
    assert len(inserts) == 3
    assert inserts[0].count("map_id,area_id,loc_source,sticky,loc_uimap,notravel,travelcfg,only_cond,complete_cond,future,ding_level,respawn_s,bound,sticky_orders,event_trigger,event_trigger_id,event_hold_ms,event_hold_src,event_end,event_ref,spell_id) VALUES") == 1
    assert "O''Brien" in inserts[0] or "O\\'Brien" in inserts[0]
    assert inserts[0].rstrip().endswith("2297,NULL,'zone',0,1602,0,NULL,NULL,NULL,0,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);")
    assert inserts[1].rstrip().endswith("2297,NULL,'inherited',0,1602,0,NULL,NULL,NULL,0,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);")
    # a dungeon row has no leveling-only columns
    assert "area_id" not in inserts[2] and inserts[2].rstrip().endswith(");")   # item 1162: place + only_cond only
    assert "'Dungeon Guides\\\\X'" in inserts[2] or "Dungeon Guides" in inserts[2]


# --- cross-checks ---------------------------------------------------------------------------------

def test_check_giver_positions():
    def at(action, quest, map_id, x, y):
        return rec(action=action, quest_id=quest, map_id=map_id, world_x=x, world_y=y, loc_source="zone")
    recs = [at("accept", 1, 0, 100, 100), at("turnin", 2, 0, 100, 100), at("accept", 3, 0, 0, 0),
            at("accept", 4, 0, 0, 0), at("accept", 5, 0, 0, 0)]
    givers = {1: {"S": {10}, "E": set()}, 2: {"S": set(), "E": {20}}, 3: {"S": {30}, "E": set()},
              4: {"S": {40}, "E": set()}}
    spawns = {10: [(0, 103, 104)], 20: [(0, 300, 100), (1, 100, 100)], 30: [(1, 0, 0)]}
    out = cg.check_giver_positions(recs, givers, spawns)
    assert out["compared"] == 2 and out["median"] == pytest.approx(102.5)
    assert out["within"] == {5: 1, 15: 1, 50: 1, 150: 1}
    assert [r["quest_id"] for r in out["other_map"]] == [3]
    assert out["no_spawn"] == 1 and out["no_giver"] == 1


def test_check_target_positions():
    def at(**kw):
        return rec(map_id=0, world_x=0, world_y=0, loc_source="zone", **kw)
    recs = [at(action="kill", npc_id=1), at(action="kill", npc_id=2), at(action="click", gameobject_id=9),
            at(action="use"), at(action="kill", npc_id=3)]
    out = cg.check_target_positions(recs, {1: [(0, 10, 0)], 2: [(0, 400, 0)], 3: [(5, 0, 0)]}, {9: [(0, 0, 1)]})
    assert out["checked"] == 3 and out["unchecked"] == 2
    assert [(r["npc_id"], round(d)) for r, d in out["outliers"]] == [(2, 400)]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
