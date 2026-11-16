#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1069 offline tests: a map-only `|goto <instance>` line enters the instance at its areatrigger_teleport
target, the rows inside stay on that map (never a quest_poi on another map), and a map-only goto out of the
instance is placed at the instance's exit trigger's target. No DB, no client, no model call.

Run: `uv run --script tools/guide-compiler/tests/test_item1069.py`.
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

G = {"source": "zygor", "guide": "Leveling\\Westfall", "faction": "Alliance"}
BODY = """step
Enter the swirling portal |goto Westfall/17 24.67,50.73 |n
Enter the Deadmines |goto The Deadmines |noway |c |q 26320
step
_Inside the Deadmines:_
|tip At the entrance.
use the Incense Burner##58147
Watch the dialogue
Uncover a Vision of the Past |q 26320/1
step
_Enter the Swirling Portal:_
Leave the Deadmines |goto Westfall/17 |noway |c |q 26320
step
Follow the path |goto Westfall/17 34.89,55.30 < 10 |walk
"""

# (trigger, target map, x, y): 78 is the Deadmines door on map 0; 9 enters map 36 from map 1; 119 leaves 36 for 0;
# 300 leaves another instance (43) for map 0.
TARGETS = [(9, 36, 5.0, 5.0), (78, 36, -14.5732, -385.475), (119, 0, -11000.0, 1700.0), (300, 0, 1.0, 1.0)]
AT_POS = {78: (0, -11207.0, 1684.0), 9: (1, 50.0, 50.0), 119: (36, -14.0, -393.0), 300: (43, 0.0, 0.0)}
LIBROVER = {"Westfall": {0: 52, 17: 55}}
UIMAP = {"by_id": {52: (0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 1000.0, 1000.0), 55: (0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 1000.0, 1000.0)},
         "by_uid_map": {}, "at_pos": AT_POS, "lfg_by_name": {"deadmines": 36}}

_m, _wx, _wy = cg.uimap_world(UIMAP, 55, 24.67, 50.73)       # the portal row's world point
AT_POS[78] = (0, _wx + 2.0, _wy + 1.0)                        # the Deadmines door trigger stands beside it


@pytest.fixture(autouse=True)
def instances():
    cg.set_map_goto_instances(UIMAP)
    yield
    cg.set_map_goto_instances(None)


def compile_body(body=BODY, targets=TARGETS):
    recs = cg.parse_zygor_steps(G, body, None, None)
    cg.locate_records(recs, UIMAP, LIBROVER, [])
    counts = cg.locate_instance_transitions(recs, UIMAP, LIBROVER, [], targets)
    cg.inherit_locations(recs)
    return recs, counts


def by_raw(recs, start):
    return next(r for r in recs if r["raw"].startswith(start))


def test_enter_line_is_kept_and_placed_at_the_entrance_trigger_target():
    recs, counts = compile_body()
    enter = by_raw(recs, "Enter the Deadmines")
    assert (enter["map_id"], enter["world_x"], enter["world_y"]) == (36, -14.573, -385.475)
    assert enter["loc_source"] == "manual" and enter["no_walk"] == 1
    assert enter["instance_transition"]["trigger"] == 78      # the source trigger on the previous row's map
    assert "yd from the previous row" in cg.INSTANCE_TRANSITIONS[0][4]
    assert counts["enter"] == 1
    assert by_raw(recs, "Enter the swirling portal")["map_id"] == 0     # the portal row is unchanged


def test_enter_prefers_the_trigger_on_the_previous_rows_map_and_needs_one_to_the_map():
    t = cg.pick_entrance(TARGETS, AT_POS, 36, (0, _wx, _wy))
    assert t[0][0] == 78
    assert cg.pick_entrance(TARGETS, AT_POS, 36, (1, 0.0, 0.0))[0][0] == 9
    assert cg.pick_entrance(TARGETS, AT_POS, 999, None) == (None, "no_entrance_trigger")


def test_rows_inside_take_the_entrance_not_another_map():
    recs, _ = compile_body()
    use = by_raw(recs, "use the Incense Burner")
    assert (use["map_id"], use["world_x"]) == (36, -14.573) and use["loc_source"] == "inherited"
    assert all(r["map_id"] == 36 for r in recs if r.get("inside_map") == 36 and r["order"] == 1)


def test_leave_line_is_placed_at_the_exit_triggers_target_on_the_destination_map():
    recs, counts = compile_body()
    leave = by_raw(recs, "Leave the Deadmines")
    assert (leave["map_id"], leave["world_x"], leave["world_y"]) == (0, -11000.0, 1700.0)
    assert leave["no_walk"] == 1 and leave["instance_transition"]["trigger"] == 119
    assert counts["leave"] == 1
    after = by_raw(recs, "Follow the path")
    assert after["loc_source"] == "zone" and after["map_id"] == 0      # a later row is untouched and ends the context


def test_without_an_instance_name_or_context_a_map_only_goto_is_still_dropped():
    body = "step\nLeave the Lost Isles |goto Durotar |noway |q 25266\nstep\nReturn |goto Durotar |c |noway\n"
    assert cg.parse_zygor_steps(G, body, None, None) == []


def test_without_the_db_every_enter_line_is_dropped_and_the_rest_compiles_as_before():
    recs, counts = compile_body(targets=None)
    assert not any(r.get("map_goto") or r.get("inside_map") for r in recs)
    assert by_raw(recs, "use the Incense Burner").get("map_id") is None
    assert counts["enter_dropped"] == 1


def test_group_finder_enter_with_no_nearby_portal_row_is_dropped():
    body = ("step\nUse the Group Finder for _Heroic Dungeons_:\nEnter the Deadmines |goto The Deadmines |noway |c\n"
            "step\nkill Edwin VanCleef##639 |q 26320/2\nLeave the Deadmines |goto Westfall/17 |noway |c\n"
            "step\nFollow the path |goto Westfall/17 34.89,55.30 < 10 |walk\n")
    recs, counts = compile_body(body)
    assert [r["raw"].split(" |")[0] for r in recs] == ["Use the Group Finder for _Heroic Dungeons_:",
                                                       "kill Edwin VanCleef##639", "Follow the path"]
    assert all("inside_map" not in r and "map_goto" not in r and "instance_transition" not in r for r in recs)
    assert counts["enter_dropped"] == 1 and counts["dropped_leave"] == 1
    assert recs[1].get("loc_source") is None and recs[0].get("map_id") is None


def test_portal_row_far_from_the_trigger_drops_the_enter():
    body = BODY.replace("24.67,50.73", "90.00,10.00")
    recs, counts = compile_body(body)
    assert counts["enter_dropped"] == 1 and not any(r.get("map_goto") for r in recs)


def test_fallback_keeps_an_inside_row_on_the_instance_map():
    recs, _ = compile_body()
    use = by_raw(recs, "use the Incense Burner")
    use.update(map_id=None, world_x=None, world_y=None, loc_source="unresolved")
    # the quest's only POI is on map 0 (the bug), a second one on the instance map 36 is acceptable
    pois = {26320: {-1: [(0, 0, -10509.0, 1045.0)]}}
    cg.fallback_locations(recs, {}, {}, pois)
    assert use["loc_source"] == "stand" and use.get("map_id") is None
    pois = {26320: {-1: [(0, 0, -10509.0, 1045.0), (1, 36, -12.0, -380.0)]}}
    use["loc_source"] = "unresolved"
    cg.fallback_locations(recs, {}, {}, pois)
    assert (use["loc_source"], use["map_id"]) == ("poi", 36)


def test_inside_kill_row_keeps_its_spawn_on_the_instance_map_else_the_entrance():
    body = BODY.replace("use the Incense Burner##58147", "kill Edwin VanCleef##639 |q 26320/2")
    recs, counts = compile_body(body)
    kill = next(r for r in recs if r["action"] == "kill")
    assert kill["inside_entrance"] == [36, -14.5732, -385.475] and kill.get("map_id") is None
    cg.fallback_locations(recs, {}, {639: [(0, 1.0, 2.0), (36, -100.0, -200.0)]}, {})
    assert (kill["map_id"], kill["world_x"], kill["loc_source"]) == (36, -100.0, "npc")
    kill.update(map_id=None, loc_source="unresolved")
    cg.fallback_locations(recs, {}, {639: [(0, 1.0, 2.0)]}, {})
    assert (kill["map_id"], kill["world_x"], kill["loc_source"]) == (36, -14.573, "inherited")


def test_step_mates_of_the_entrance_row_do_not_inherit_it():
    body = ("step\nEnter the swirling portal |goto Westfall/17 24.67,50.73 |n\nUse the Group Finder for _Heroic Dungeons_:\n"
            "Enter the Deadmines |goto The Deadmines |noway |c\n")
    recs, _ = compile_body(body)
    assert by_raw(recs, "Enter the Deadmines")["map_id"] == 36
    assert by_raw(recs, "Use the Group Finder")["map_id"] == 0      # the portal row's point, as before


def test_no_exit_trigger_leaves_the_row_unresolved_and_named():
    recs, counts = compile_body(targets=[t for t in TARGETS if t[0] != 119])
    leave = by_raw(recs, "Leave the Deadmines")
    assert leave["loc_source"] == "unresolved" and leave["instance_transition_unresolved"] == "no_exit_trigger"
    assert counts["leave_unresolved"] == 1
    assert any(t[2] == "leave" and "UNRESOLVED" in t[4] for t in cg.INSTANCE_TRANSITIONS)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
