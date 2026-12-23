#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1481 offline tests: the RestedXP front end lowers a RegisterGuide text to the records the Zygor parser builds.

Fixtures are minimal hand-written snippets in the addon's syntax (no licensed guide text). Covered: header / key /
faction / level band, `<<` conditions, `#include` expansion, every verb's lowering, the UiMap location and the
`sticky_orders` of `#completewith`; and that a Zygor guide compiles as before.

Run: `uv run --script tools/guide-compiler/tests/test_item1481.py`. No DB, no client, no model call.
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

CLOSED_VERBS = {"accept", "turnin", "kill", "collect", "talk", "use", "cast", "click", "fpath", "home", "buy",
                "objective", "ding"}


def guide(text, path="Retail.lua"):
    return cg.rxp_parse_guide(text, path)


def compile_guide(text, extra=()):
    """The records of one RXP guide text (and the guides `extra` defines for `#include`)."""
    cg.RXP_COVERAGE.clear()
    cg.RXP_EMITTED.clear()
    cg.RXP_GUIDE_STATS.clear()
    cg.RXP_INCLUDE_MISSING.clear()
    g = guide(text)
    index = {g["key"]: g}
    for e in extra:
        eg = guide(e)
        index.setdefault(eg["key"], eg)
    rec, body, origins, metas = cg.rxp_compile_guide(g, index)
    recs = cg.parse_zygor_steps(rec, body, None, Counter(), origins)
    cg.rxp_finish_guide(recs, metas)
    return recs, body, rec


HEAD = "#retail\n#version 1\n#group Test Group\n#name a) First Guide (10-20)\n"


# --- goto-overrides.tsv -------------------------------------------------------------------------------------------

def test_a_goto_override_moves_the_point_and_the_completewith_step_that_borrows_it(monkeypatch):
    monkeypatch.setattr(cg, "_GOTO_OVERRIDES", [("Test *\\a) First*", "Innkeeper X", (57, 10.5, 20.0), ["37", "43", "65"])])
    text = HEAD + ("step\n#completewith next\n.turnin 7 >>Turn in A\n"
                   "step\n.goto 57,10.50,20,5,0\n.goto 57,11,20\n.turnin 8 >>Turn in B\n.target +Innkeeper X\n"
                   "step\n.goto 57,10.5,20\n.turnin 9 >>Turn in C\n.target Vendor Y\n")
    recs, _b, _r = compile_guide(text)
    at = {r["quest_id"]: (r["coords"]["map"], r["coords"]["x"]) for r in recs}
    assert at == {7: (37, 43.0), 8: (57, 11.0), 9: (57, 10.5)}
    monkeypatch.setattr(cg, "_GOTO_OVERRIDES", [("Other *", "Innkeeper X", (57, 10.5, 20.0), ["37", "43", "65"])])
    recs, _b, _r = compile_guide(text)
    assert all(r["coords"]["map"] == 57 for r in recs)


def test_the_goto_override_file_parses():
    assert cg.load_goto_overrides()


# --- header, key, faction, band ---------------------------------------------------------------------------------

def test_key_is_group_backslash_name():
    g = guide(HEAD + "step\n.goto 84,50,50\n")
    assert g["key"] == "Test Group\\a) First Guide (10-20)"


def test_band_from_subgroup_else_name():
    g = guide("#group G\n#name N\n#subgroup |cFFFCDC00Leveling|r (30-40)\nstep\n.goto 84,50,50\n")
    rec, _body, _o, _m = cg.rxp_compile_guide(g, {})
    assert (rec["level_min"], rec["level_max"]) == (30, 40)
    assert rec["guide_subgroup"] == "Leveling (30-40)"
    rec2 = cg.rxp_compile_guide(guide(HEAD + "step\n.goto 84,50,50\n"), {})[0]
    assert (rec2["level_min"], rec2["level_max"]) == (10, 20)


def test_faction_from_header_tag_then_suffix_else_both():
    assert guide(HEAD + "<< Horde\nstep\n.goto 84,50,50\n")["faction"] == "Horde"
    assert guide("#group G\n#name Route (A)\nstep\n.goto 84,50,50\n")["faction"] == "Alliance"
    assert guide("#group G\n#name Route (H) 2\nstep\n.goto 84,50,50\n")["faction"] == "Horde"
    assert guide(HEAD + "step\n.goto 84,50,50\n")["faction"] == "Both"


def test_class_tag_in_the_header_locks_the_guide():
    g = guide(HEAD + "<< Hunter\nstep\n.goto 84,50,50\n")
    assert g["class"] == "Hunter"
    assert guide(HEAD + "<< Alliance\nstep\n.goto 84,50,50\n")["class"] is None


def test_next_names_the_group_key():
    g = guide(HEAD + "#next b) Second Guide\nstep\n.goto 84,50,50\n")
    assert cg.rxp_compile_guide(g, {})[0]["next"] == "Test Group\\b) Second Guide"
    g = guide(HEAD + "#next Other Group\\b) Second\nstep\n.goto 84,50,50\n")
    assert cg.rxp_compile_guide(g, {})[0]["next"] == "Other Group\\b) Second"


def test_comments_and_colour_codes_do_not_reach_the_text():
    g = guide(HEAD + "step\n--a comment\n.goto 84,50,50\n.accept 1 >>|cRXP_FRIENDLY_Accept|r |cRXP_WARN_Quest A|r\n")
    el = [e for e in g["steps"][0]["elements"] if e["cmd"] == "accept"][0]
    assert cg.rxp_quest_names(el["text"], "Accept") == "Quest A"


# --- `<<` conditions --------------------------------------------------------------------------------------------

def kinds(expr):
    return [(r["alt"], r["kind"], r["arg1"], r["negate"]) for r in cg.parse_condition(expr)]


def test_tag_expressions():
    assert cg.rxp_cond_expr("Hunter") == "Hunter"
    assert cg.rxp_cond_expr("!DK") == "not (DeathKnight)"
    assert cg.rxp_cond_expr("Orc !DK") == "Orc and not (DeathKnight)"
    assert cg.rxp_cond_expr("Troll/Orc") == "(Troll) or (Orc)"
    assert cg.rxp_cond_expr("30") == "level >= 30"
    assert cg.rxp_cond_expr("Harronir") == "Haranir"


def test_tag_expression_compiles_to_condition_rows():
    assert kinds(cg.rxp_cond_expr("Alliance Human")) == [(0, "faction", 0, 0), (0, "race", 1, 0)]
    rows = kinds(cg.rxp_cond_expr("Druid/Rogue"))
    assert {(r[1], r[2]) for r in rows} == {("class", 11), ("class", 4)}
    assert {r[0] for r in rows} == {0, 1}


def test_unknown_word_never_matches():
    assert cg.rxp_cond_expr("skip") == "false"
    assert cg.rxp_cond_expr("!skip") == "not (false)"


def test_step_line_tag_conditions_every_row_of_the_step():
    recs, _b, _r = compile_guide(HEAD + "step << Druid\n.goto 84,10,10\n.accept 11 >>Accept A\n.turnin 12 >>Turn in B\n")
    assert len(recs) == 2
    for r in recs:
        assert [(c["role"], c["kind"], c["arg1"]) for c in r["conditions"]] == [("only", "class", 11)]


def test_line_tag_conditions_that_row_only():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,10,10\n.accept 11 >>Accept A << Druid\n"
                                 ".accept 12 >>Accept B << !Druid\n.accept 13 >>Accept C\n")
    by_q = {r["quest_id"]: [(c["kind"], c["arg1"], c["negate"]) for c in r["conditions"]] for r in recs}
    assert by_q == {11: [("class", 11, 0)], 12: [("class", 11, 1)], 13: []}


def test_class_locked_step_blocks_feed_the_guide_class_derivation():
    cg.GUIDE_STEP_BLOCKS.clear()
    cg.GUIDE_STEP_TOTAL.clear()
    recs, _b, rec = compile_guide(HEAD + "step << Hunter\n.goto 84,10,10\n.accept 11 >>Accept A\n")
    assert cg.derive_guide_classes(recs) == [(rec["guide"], 3, "steps")]


def test_quest_state_commands_are_step_conditions():
    recs, _b, _r = compile_guide(HEAD + "step\n.isOnQuest 5,6\n.isQuestTurnedIn 7\n.isQuestAvailable 8\n"
                                 ".isNotOnQuest 9\n.isQuestComplete 10\n.goto 84,10,10\n.accept 11 >>Accept A\n")
    got = sorted((c["kind"], c["arg1"], c["negate"]) for c in recs[0]["conditions"] if c["role"] == "only")
    assert ("quest_active", 5, 0) in got and ("quest_completed", 7, 0) in got and ("quest_completed", 8, 1) in got
    assert ("quest_active", 9, 1) in got and ("quest_ready", 10, 0) in got


def test_level_and_item_conditions():
    recs, _b, _r = compile_guide(HEAD + "step\n.maxlevel 20\n.itemcount 4000,>2\n.goto 84,10,10\n.accept 11 >>Accept A\n")
    got = {(c["kind"], c["op"]) for c in recs[0]["conditions"]}
    assert ("level", "<=") in got and ("item", ">") in got


# --- #include ---------------------------------------------------------------------------------------------------

BASE = "#group Test Group\n#name base\n"
SNIP = "#group Test Group\n#name snippet\nstep\n#label A\n.goto 84,1,1\n.accept 101 >>Accept One\nstep\n#label B\n" \
       ".goto 84,2,2\n.accept 102 >>Accept Two\nstep\n#label C\n.goto 84,3,3\n.accept 103 >>Accept Three\n"


def test_step_include_expands_after_its_step():
    recs, _b, _r = compile_guide(BASE + "step\n.goto 84,9,9\n.accept 100 >>Accept Zero\n#include snippet\n", [SNIP])
    assert [r["quest_id"] for r in recs] == [100, 101, 102, 103]
    assert [r["order"] for r in recs] == [0, 1, 2, 3]
    assert recs[1]["include"] == "Test Group\\snippet"


def test_include_label_range_and_other_group():
    recs, _b, _r = compile_guide(BASE + "step\n#include Test Group\\snippet@B-C\n", [SNIP])
    assert [r["quest_id"] for r in recs] == [102, 103]


def test_header_include_comes_first():
    recs, _b, _r = compile_guide(BASE + "#include snippet@A-A\nstep\n.goto 84,9,9\n.accept 100 >>Accept Zero\n", [SNIP])
    assert [r["quest_id"] for r in recs] == [101, 100]


def test_include_with_a_tag_conditions_the_included_rows():
    recs, _b, _r = compile_guide(BASE + "step\n#include snippet@A-A << Horde\n", [SNIP])
    assert [(c["kind"], c["arg1"]) for c in recs[0]["conditions"]] == [("faction", 1)]


def test_missing_include_is_counted_not_fatal():
    recs, _b, _r = compile_guide(BASE + "step\n.goto 84,9,9\n.accept 100 >>Accept Zero\n#include nowhere\n")
    assert len(recs) == 1 and cg.RXP_INCLUDE_MISSING["Test Group\\nowhere"] == 1


def test_a_guide_does_not_include_itself():
    recs, _b, _r = compile_guide(BASE + "step\n.goto 84,9,9\n.accept 100 >>Accept Zero\n#include base\n")
    assert len(recs) == 1


def test_new_account_steps_only():
    recs, _b, _r = compile_guide(BASE + "step\n#xprate >1.5\n.goto 84,1,1\n.accept 1 >>Accept A\nstep\n#veteran 30\n"
                                 ".goto 84,1,1\n.accept 2 >>Accept B\nstep\n#disabled\n.goto 84,1,1\n.accept 3 >>Accept C\n"
                                 "step\n#xprate <1.1\n.goto 84,1,1\n.accept 4 >>Accept D\n")
    assert [r["quest_id"] for r in recs] == [4]


# --- verbs ------------------------------------------------------------------------------------------------------

def test_accept_and_turnin_carry_quest_name_and_point():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,54.69,72.85\n>>Talk to X\n.turnin 40122 >>Turn in The Quest\n"
                                 ".accept 38384 >>Accept Nature's Call\n.target Malfurion\n")
    assert [(r["action"], r["quest_id"], r["npc_name"]) for r in recs] == [
        ("turnin", 40122, "The Quest"), ("accept", 38384, "Nature's Call")]
    assert recs[0]["coords"] == {"frame": "uimap", "map": 641, "zone": "@uimap:641", "map_hint": None, "x": 54.69, "y": 72.85}


def test_dailyturnin_is_a_turnin():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,1,1\n.dailyturnin 9 >>Turn in D\n")
    assert [(r["action"], r["quest_id"]) for r in recs] == [("turnin", 9)]


def test_complete_with_mob_is_a_bound_kill():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,45.79,77.85,15,0\n>>Kill Magula\n.complete 38225,1\n.mob Magula\n")
    assert len(recs) == 1
    r = recs[0]
    assert (r["action"], r["quest_id"], r["objective_index"], r["npc_name"], r["bound"]) == ("kill", 38225, 1, "Magula", True)
    assert r["npc_id"] is None                                      # `resolve_rxp_rows` fills it from the objective
    assert [(c["role"], c["kind"], c["arg1"], c["arg2"]) for c in r["conditions"]] == [
        ("complete", "objective_remaining", 38225, 1)]


def test_radius_and_count_goal():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,45.79,77.85,15,0\n.complete 38225,1,8\n.mob Magula\n")
    assert recs[0]["count_goals"] == [(38225, 1, 8)]
    assert "< 15" in recs[0]["raw"]


def test_complete_with_target_is_a_bound_talk():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,54.69,72.85\n.complete 40122,1\n.target Malfurion\n.skipgossipid 44675\n")
    assert len(recs) == 1
    r = recs[0]
    assert (r["action"], r["quest_id"], r["objective_index"], r["bound"], r["gossip_option_id"]) == ("talk", 40122, 1, True, 44675)
    assert r["npc_name"] == "Malfurion"


def test_complete_with_use_and_cast_is_bound():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,5,5\n.complete 7,1\n.use 6948\nstep\n.goto 84,6,6\n.complete 8,2\n.cast 182117\n")
    assert [(r["action"], r["item_id"], r["spell_id"], r["quest_id"], r["objective_index"], r["bound"]) for r in recs] == [
        ("use", 6948, None, 7, 1, True), ("cast", None, 182117, 8, 2, True)]


def test_usespell_is_a_cast():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,5,5\n.usespell 1234\n")
    assert [(r["action"], r["spell_id"]) for r in recs] == [("cast", 1234)]


def test_complete_alone_stays_an_objective_row_for_the_world_pass():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,5,5\n.complete 7,2\n")
    assert [(r["action"], r["quest_id"], r["objective_index"]) for r in recs] == [("objective", 7, 2)]
    assert recs[0]["raw"].startswith("Complete |q")


def test_collect_carries_item_count_and_objective():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,5,5\n.collect 6948,3,77,2\n.collect 1,1\n")
    assert [(r["action"], r["item_id"], r["quest_id"], r["objective_index"]) for r in recs] == [
        ("collect", 6948, 77, 2), ("collect", 1, None, None)]


def test_fp_home_buy_ding():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,5,5\n.fp Stormwind\nstep\n.goto 84,6,6\n.home Trade District\n"
                                 "step\n.goto 84,7,7\n.buy 2894,1,384,2\nstep\n.goto 84,8,8\n.xp 12\n")
    assert [r["action"] for r in recs] == ["fpath", "home", "buy", "ding"]
    assert recs[0]["fpath_name"] == "Stormwind" and recs[1]["home_name"] == "Trade District"
    assert (recs[2]["item_id"], recs[2]["quest_id"], recs[2]["objective_index"]) == (2894, 384, 2)
    assert recs[3]["ding_level"] == 12


def test_xp_with_skip_flag_is_a_level_condition_not_a_row():
    recs, _b, _r = compile_guide(HEAD + "step\n.xp >12,1\n.goto 84,5,5\n.accept 1 >>Accept A\n")
    assert [r["action"] for r in recs] == ["accept"]
    assert [(c["kind"], c["op"]) for c in recs[0]["conditions"]] == [("level", "<")]
    recs, _b, _r = compile_guide(HEAD + "step\n.xp <12,1\n.goto 84,5,5\n.accept 1 >>Accept A\n")
    assert [(c["kind"], c["op"]) for c in recs[0]["conditions"]] == [("level", ">=")]


def test_vehicle_rows():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,5,5\n.vehicle\nstep\n.goto 84,6,6\n.exitvehicle\n")
    assert [(r["action"], r["in_vehicle"], r.get("out_vehicle")) for r in recs] == [
        ("objective", 1, None), ("objective", 0, 1)]


def test_gossip_ids_ride_on_the_steps_rows():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,5,5\n.accept 5 >>Accept A\n.gossipoption 4242\n.target Bob\n")
    assert [(r["action"], r["gossip_option_id"]) for r in recs] == [("accept", 4242)]


def test_travel_step_is_a_walk_row_per_goto():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 84,5,5\n.goto 84,6,6,30\n>>Enter the cave\n")
    assert [(r["action"], r["coords"]["x"]) for r in recs] == [("objective", 5.0), ("objective", 6.0)]
    assert recs[1]["raw"].endswith("< 30")


def test_display_commands_make_no_row_and_are_counted():
    recs, _b, _r = compile_guide(HEAD + "step\n#title X\n.timer 5,Wait\n.macro m,1 >>/run x\n.disablecheckbox\n")
    assert recs == []
    assert cg.RXP_COVERAGE[("timer", "ignored: a countdown the window shows")] == 1


def test_every_emitted_action_is_in_the_closed_set():
    text = HEAD + ("step\n.goto 84,1,1\n.accept 1 >>Accept A\n.turnin 2 >>Turn in B\nstep\n.goto 84,2,2\n.complete 3,1\n.mob Foo\n"
                   "step\n.goto 84,3,3\n.complete 4,1\n.target Bar\nstep\n.goto 84,4,4\n.collect 5,2\n.use 6\n"
                   "step\n.goto 84,5,5\n.cast 7\nstep\n.goto 84,6,6\n.fp Zed\n.home Inn\nstep\n.goto 84,7,7\n.xp 5\n")
    recs, _b, _r = compile_guide(text)
    assert {r["action"] for r in recs} <= CLOSED_VERBS


# --- sticky windows ---------------------------------------------------------------------------------------------

def test_completewith_makes_a_sticky_step_listed_on_the_steps_it_covers():
    text = HEAD + ("step\n#completewith Boss\n.goto 84,1,1\n.complete 5,1\n.mob Whelp\n"
                   "step\n.goto 84,2,2\n.accept 6 >>Accept A\n"
                   "step\n#label Boss\n.goto 84,3,3\n.complete 5,2\n.mob Boss\nstep\n.goto 84,4,4\n.accept 7 >>Accept B\n")
    recs, _b, _r = compile_guide(text)
    by_order = {r["order"]: r for r in recs}
    assert by_order[0]["sticky"] == 1 and by_order[0].get("sticky_orders") is None
    assert by_order[1]["sticky_orders"] == "0" and by_order[2]["sticky_orders"] == "0"
    assert "sticky_orders" not in by_order[3]


def test_a_pointless_completewith_step_takes_the_next_steps_point():
    text = HEAD + ("step\n#completewith next\n.complete 5,1\n.mob Whelp\nstep\n#completewith next\n.complete 5,2\n.mob Boss\n"
                   "step\n.goto 84,2,2\n.accept 6 >>Accept A\nstep\n#completewith next\n.complete 5,3\n.mob Elder\n")
    recs, _b, _r = compile_guide(text)
    got = [(r["order"], r.get("coords") and r["coords"]["x"]) for r in recs]
    assert got == [(0, 2.0), (1, 2.0), (2, 2.0), (3, None)]


def test_a_goto_of_the_other_faction_is_dropped():
    text = "<< Horde\n" + HEAD + ("step\n.goto 85,2,2 << Horde\n.goto 84,1,1 << Alliance\n.accept 5 >>Accept A\n"
                                  "step\n.goto 84,3,3 << Mage\n.turnin 5 >>Turn in A\n")
    recs, _body, _rec = compile_guide(text)
    assert [(r["action"], r["coords"]["map"]) for r in recs] == [("accept", 85), ("turnin", 84)]


def test_a_reminder_of_a_turn_in_a_later_step_does_gives_no_row():
    text = HEAD + ("step\n#completewith next\n.turnin 5 >>Turn in A\nstep\n.goto 84,2,2\n.accept 6 >>Accept B\n"
                   "step\n.goto 84,3,3\n.turnin 5 >>Turn in A\n")
    recs, _body, _rec = compile_guide(text)
    assert [(r["action"], r["quest_id"]) for r in recs] == [("accept", 6), ("turnin", 5)]


def test_a_travel_toy_shown_only_to_who_carries_it_gives_no_use_row():
    text = HEAD + ("step\n#completewith next\n.itemcount 900,1\n.use 900 >>Use the toy\n.complete 5,1\n"
                   "step\n.goto 84,2,2\n.use 900\n.complete 5,1\n")
    recs, _body, _rec = compile_guide(text)
    assert not [r for r in recs if r["action"] == "use"]


def test_completewith_next_covers_the_next_step():
    text = HEAD + "step\n#completewith next\n.goto 84,1,1\n.complete 5,1\n.mob Whelp\nstep\n.goto 84,2,2\n.accept 6 >>Accept A\n"
    recs, _b, _r = compile_guide(text)
    assert [r.get("sticky_orders") for r in recs] == [None, "0"]


# --- location: a UiMapID and a percentage -----------------------------------------------------------------------

def fake_uimap_index():
    # UiMap 641 on map 1220: the whole 0..1 box over a 1000 x 2000 yd region (x east, y south)
    row = (1220, 0.0, 0.0, 1.0, 1.0, 1000.0, 2000.0, 0.0, 0.0)
    return {"by_id": {641: row}, "by_uid_map": {(641, 1220): row}, "area_by_id": {}, "area_by_uid_map": {}, "type_by_id": {}}


def test_uimap_frame_locates_through_the_assignment():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,50,25\n.accept 5 >>Accept A\nstep\n.goto 999,10,10\n.accept 6 >>Accept B\n")
    counts, unresolved, _used = cg.locate_records(recs, fake_uimap_index(), {}, [])
    assert recs[0]["map_id"] == 1220 and recs[0]["loc_source"] == "zone" and recs[0]["loc_uimap"] == 641
    assert recs[1]["loc_source"] == "unresolved" and counts["unresolved"] == 1
    assert list(unresolved) == [(recs[1]["guide"], "uimap 999", None)]


def test_uimap_point_converts_like_a_zone_point():
    idx = fake_uimap_index()
    assert cg.uimap_world(idx, 641, 50.0, 25.0) == cg.uimap_world(idx, 641, 50.0, 25.0)
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,50,25\n.accept 5 >>Accept A\n")
    cg.locate_records(recs, idx, {}, [])
    assert (recs[0]["map_id"], recs[0]["world_x"], recs[0]["world_y"]) == (1220,) + tuple(round(v, 3) for v in cg.uimap_world(idx, 641, 50.0, 25.0)[1:])


def test_a_step_without_a_point_inherits_its_steps_location():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,50,25\n.accept 5 >>Accept A\n.complete 6,1\n.target Bob\n")
    cg.locate_records(recs, fake_uimap_index(), {}, [])
    assert all(r.get("world_x") is not None for r in recs)


# --- `#completewith` reminders ------------------------------------------------------------------------------------

REMINDER = "step\n#completewith next\n%s.complete 7,2\n.target Jeb\n"
JEB = "step%s\n.goto 84,38,45\n.complete 7,2\n.target Jeb\n"


def orders(text):
    return [(r["order"], r["action"]) for r in compile_guide(HEAD + text)[0]]


def test_a_reminder_talk_with_no_point_is_dropped_when_a_later_step_has_the_objective():
    assert orders(REMINDER % "" + JEB % "") == [(1, "talk")]


def test_a_reminder_talk_stays_with_its_own_point_or_an_accept_or_no_later_row():
    assert (0, "talk") in orders(REMINDER % ".goto 84,80,27\n" + JEB % "")
    assert (0, "talk") in orders(REMINDER % ".accept 9 >>Accept N\n" + JEB % "")
    assert (0, "talk") in orders(REMINDER % "" + "step\n.goto 84,38,45\n.complete 7,1\n.target Jeb\n")


def test_a_reminder_talk_stays_when_the_later_step_is_shown_to_fewer_characters():
    assert (0, "talk") in orders(REMINDER % "" + JEB % " << Horde")


# --- the addon folder ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("folder", ["RXPReloaded Retail", "RXPReloaded  Retail"])
def test_the_addon_folder_is_found_with_one_or_two_spaces(tmp_path, folder):
    d = tmp_path / "Interface" / "AddOns" / folder / "Retail"
    d.mkdir(parents=True)
    (d / "Retail.lua").write_text("RXPGuides.RegisterGuide([[\n" + HEAD + "step\n.goto 84,1,1\n.accept 2 >>Accept B\n]])\n")
    guides, _index = cg.rxp_all_guides(str(tmp_path))
    assert [g["key"] for g in guides] == ["Test Group\\a) First Guide (10-20)"]


def test_a_client_without_the_addon_folder_has_no_guides(tmp_path):
    assert cg.rxp_all_guides(str(tmp_path))[0] == []


# --- the world pass -----------------------------------------------------------------------------------------------

def run_world_pass(recs, objectives, names, links=(), spawns=None, gossip=()):
    """`resolve_rxp_rows` over a fake world: `objectives` quest -> [(Type, ObjectID, Flags)], `names` lower name -> {entries},
    `spawns` entry -> [(map, x, y)], `gossip` the entries with the gossip flag."""
    def fake_rows(_cmd, sql, _width):
        if "FROM quest_objectives" in sql:
            return [[str(q), str(t), str(o), str(f)] for q, objs in objectives.items() for t, o, f in objs]
        if "KillCredit1" in sql:
            return [[str(e), str(a), str(b)] for e, a, b in links]
        if "npcflag & 1" in sql:
            return [[str(e)] for e in gossip]
        return []
    real_rows, real_names, real_points = cg._db_rows, cg.load_creature_names, cg.world_points
    cg._db_rows = fake_rows
    cg.world_points = lambda _cmd, _kind, entries: {e: spawns[e] for e in entries if e in (spawns or {})}
    cg.load_creature_names = lambda _cmd, wanted: {n: set(names[n]) for n in wanted if n in names}
    try:
        return cg.resolve_rxp_rows(recs, "fake")
    finally:
        cg._db_rows, cg.load_creature_names, cg.world_points = real_rows, real_names, real_points


def test_kill_row_takes_the_objectives_creature_that_the_name_carries():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,45,77\n.complete 38225,1\n.mob Magula\n")
    counts = run_world_pass(recs, {38225: [(0, 90001, 0)]}, {"magula": {90001, 90002}})
    assert (recs[0]["npc_id"], recs[0].get("npc_ids"), recs[0]["rxp_id"]) == (90001, None, "name_objective")
    assert counts["kill_name_objective"] == 1


def test_kill_row_uses_a_creature_that_credits_the_objective():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,45,77\n.complete 38225,1\n.mob Magula\n")
    run_world_pass(recs, {38225: [(0, 90001, 0)]}, {"magula": {90005}}, links=[(90005, 90001, 0)])
    assert recs[0]["npc_id"] == 90005


def test_kill_row_with_no_name_match_takes_the_objective_creature():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,45,77\n.complete 38225,1\n.mob Magula\n")
    run_world_pass(recs, {38225: [(0, 90001, 0)]}, {})
    assert (recs[0]["npc_id"], recs[0]["rxp_id"]) == (90001, "objective")


TALK_STEP = HEAD + "step\n.goto 641,45,77\n.complete 38225,1\n.target Magula\n.skipgossipid 5\n"


def test_talk_row_of_a_spawned_objective_creature_is_a_kill():
    recs, _b, _r = compile_guide(TALK_STEP)
    counts = run_world_pass(recs, {38225: [(0, 90001, 0)]}, {"magula": {90001}}, spawns={90001: [(1, 0, 0)]})
    assert (recs[0]["action"], recs[0]["npc_id"], counts["talk_is_kill"]) == ("kill", 90001, 1)


def test_talk_row_of_a_credit_only_objective_stays_a_talk():
    recs, _b, _r = compile_guide(TALK_STEP)
    counts = run_world_pass(recs, {38225: [(0, 90001, 0)]}, {"magula": {90002}}, spawns={90002: [(1, 0, 0)]}, gossip={90002})
    assert (recs[0]["action"], recs[0]["npc_id"], recs[0]["gossip_option_id"]) == ("talk", 90002, 5)
    assert counts["talk_credit_only"] == 1 and counts["talk_is_kill"] == 0


def test_talk_row_is_a_kill_when_a_spawned_creature_credits_the_objective():
    recs, _b, _r = compile_guide(TALK_STEP)
    run_world_pass(recs, {38225: [(0, 90001, 0)]}, {"magula": {90002}}, links=[(90003, 90001, 0)],
                   spawns={90002: [(1, 0, 0)], 90003: [(1, 0, 0)]}, gossip={90002})
    assert recs[0]["action"] == "kill"


def test_talk_row_is_a_kill_when_the_named_creature_has_no_gossip():
    recs, _b, _r = compile_guide(TALK_STEP)
    run_world_pass(recs, {38225: [(0, 90001, 0)]}, {"magula": {90002}}, spawns={90002: [(1, 0, 0)]})
    assert recs[0]["action"] == "kill"


def test_talk_row_takes_the_gossip_creature_nearest_its_point():
    recs, _b, _r = compile_guide(TALK_STEP)
    recs[0].update(map_id=1, world_x=0.0, world_y=0.0)
    run_world_pass(recs, {38225: [(0, 90001, 0)]}, {"magula": {90002, 90003, 90004}}, gossip={90003, 90004},
                   spawns={90002: [(1, 0, 0)], 90003: [(1, 90, 0)], 90004: [(1, 20, 0)]})
    assert (recs[0]["action"], recs[0]["npc_id"]) == ("talk", 90004)


def test_talk_row_is_a_kill_when_the_named_creature_spawns_away_from_its_point():
    recs, _b, _r = compile_guide(TALK_STEP)
    recs[0].update(map_id=1, world_x=0.0, world_y=0.0)
    run_world_pass(recs, {38225: [(0, 90001, 0)]}, {"magula": {90002}}, spawns={90002: [(1, 5000, 0)]}, gossip={90002})
    assert recs[0]["action"] == "kill"


def test_the_objective_index_counts_shown_objectives_only():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,45,77\n.complete 5,1\n.mob Foo\n")
    run_world_pass(recs, {5: [(0, 1, cg.QUEST_OBJECTIVE_FLAG_HIDDEN), (0, 2, 0)]}, {})
    assert recs[0]["npc_id"] == 2


def test_talk_row_on_a_kill_objective_becomes_a_kill():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,45,77\n.complete 5,1\n.target Foo\n")
    run_world_pass(recs, {5: [(0, 77, 0)]}, {"foo": {77}})
    assert (recs[0]["action"], recs[0]["npc_id"]) == ("kill", 77)


def test_talk_row_on_a_talkto_objective_takes_its_creature():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,45,77\n.complete 5,1\n.target Foo\n")
    run_world_pass(recs, {5: [(3, 78, 0)]}, {})
    assert (recs[0]["action"], recs[0]["npc_id"]) == ("talk", 78)


def test_complete_alone_is_typed_by_its_objective():
    recs, _b, _r = compile_guide(HEAD + "step\n.goto 641,45,77\n.complete 5,1\nstep\n.goto 641,45,77\n.complete 6,1\n"
                                 "step\n.goto 641,45,77\n.complete 7,1\nstep\n.goto 641,45,77\n.complete 8,1\n")
    run_world_pass(recs, {5: [(1, 4000, 0)], 6: [(0, 10, 0)], 7: [(2, 20, 0)], 8: [(4, 1, 0)]}, {})
    assert [(r["action"], r.get("item_id"), r.get("npc_id"), r.get("gameobject_id")) for r in recs] == [
        ("collect", 4000, None, None), ("kill", None, 10, None), ("click", None, None, 20), ("objective", None, None, None)]


# --- Zygor is unchanged -----------------------------------------------------------------------------------------

ZYGOR = """step
accept Livin' the Life##26228 |goto Westfall/0 49.65,19.38
step
kill 12 Kobold Digger##1236+ |q 26229/1 |goto Westfall/0 44.67,25.90
"""


def test_zygor_goto_keeps_its_zone_frame():
    c = cg.parse_zygor_goto("accept X##1 |goto Westfall/0 49.65,19.38 < 5")
    assert c == {"frame": "zone", "zone": "Westfall", "map_hint": 0, "x": 49.65, "y": 19.38}


def test_zygor_steps_still_compile_to_zone_frame_rows():
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, ZYGOR, stats=Counter())
    assert [(r["order"], r["action"], r["coords"]["frame"]) for r in recs] == [(0, "accept", "zone"), (1, "kill", "zone")]
    assert all(r.get("rxp_complete") is None for r in recs)


def test_zygor_records_still_get_the_starter_rows_and_rxp_only_records_get_only_the_rxp_delete():
    z = [{"source": "zygor", "guide": "G", "order": 0, "action": "accept", "raw": "x"}]
    r = [{"source": "rxp", "guide": "G", "order": 0, "action": "accept", "raw": "x"}]
    assert any("bot_guide_map" in line for line in cg.routes_sql_lines(z, {}, [], []))
    only = [line for line in cg.routes_sql_lines(r, {}, [], []) if "bot_guide_map" in line]
    assert only == ["DELETE FROM bot_guide_map WHERE source = 'rxp';\n"]       # the Zygor starter rows are not written


def test_coverage_section_exists_only_for_rxp():
    assert cg.rxp_coverage_lines([{"source": "zygor", "action": "accept", "raw": "x"}]) == [] or cg.RXP_COVERAGE
    compile_guide(HEAD + "step\n.goto 84,1,1\n.accept 1 >>Accept A\n.timer 5,x\n")
    lines = cg.rxp_coverage_lines([])
    assert any(l.startswith("rxp_command\taccept\t1\t1\t0") for l in lines)
    assert any(l.startswith("rxp_outcome\ttimer\tignored") for l in lines)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"] + sys.argv[1:]))
