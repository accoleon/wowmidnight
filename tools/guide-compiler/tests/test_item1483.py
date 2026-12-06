#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1483 offline tests: the RestedXP commands the compiler maps to rows and conditions the bot runtime evaluates.

Fixtures are minimal hand-written snippets in the addon's syntax (no licensed guide text). Covered: `.isInScenario`
(plain, with a label, with no id), `.enterScenario`, `.scenario` (the scenario_criteria row, its DB2 resolution and
the unresolved forms), `.zone` / `.zoneskip` / `.subzoneskip` (ui_map, area_zone, area_sub), the achievement
family, `.train`, `.convertquest`, the `#requires` outcomes, `#next` resolution, and the coverage.txt section written
without a database.

Run: `uv run --script tools/guide-compiler/tests/test_item1483.py`. No DB, no client, no model call.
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

HEAD = "#retail\n#version 1\n#group Test Group\n#name a) First Guide (10-20)\n"
GOTO = ".goto 2000,50,50\n"

# ScenarioStep 16133 (Criteriatreeid 900): one criterion tree 901. ScenarioStep 7 (tree 700): a flat tree 701, 702 and a
# nested one 703 whose children 704, 705 take its place.
FAKE_TABLES = ({16133: 900, 7: 700},
               {900: [(0, 901, 11)], 700: [(0, 701, 21), (1, 702, 22), (2, 703, 0)], 703: [(0, 704, 31), (1, 705, 32)]},
               {16133: 3184, 7: 70})


@pytest.fixture(autouse=True)
def fake_scenario_tables(monkeypatch):
    monkeypatch.setattr(cg, "rxp_scenario_tables", lambda: FAKE_TABLES)


def compile_guide(text, keys=()):
    cg.RXP_COVERAGE.clear()
    cg.RXP_EMITTED.clear()
    cg.RXP_GUIDE_STATS.clear()
    cg.RXP_INCLUDE_MISSING.clear()
    cg.RXP_NEXT_LOG.clear()
    cg.RXP_NEXT_KEYS.clear()
    cg.RXP_NEXT_KEYS.update(keys)
    g = cg.rxp_parse_guide(text, "Retail.lua")
    rec, body, origins, metas = cg.rxp_compile_guide(g, {g["key"]: g})
    recs = cg.parse_zygor_steps(rec, body, None, Counter(), origins)
    cg.rxp_finish_guide(recs, metas)
    return recs


def outcomes(command):
    return {o: n for (c, o), n in cg.RXP_COVERAGE.items() if c == command}


def conds(row, role=None):
    """`(kind, arg1, arg2, arg3, op, negate)` of a row's condition rows."""
    return [(c["kind"], c["arg1"], c["arg2"], c["arg3"], c["op"], c["negate"]) for c in row["conditions"]
            if role is None or c["role"] == role]


# --- scenarios ----------------------------------------------------------------------------------------------------------

def test_is_in_scenario_skips_the_step_outside_the_scenario():
    recs = compile_guide(HEAD + "step\n.isInScenario 3184\n" + GOTO + ".accept 100 >>Accept Foo\n")
    assert len(recs) == 1
    assert conds(recs[0], "only") == [("in_scenario", 3184, None, None, None, 0)]
    assert outcomes("isInScenario") == {"condition: skipped outside the scenario": 1}


def test_is_in_scenario_without_an_id_means_any_scenario():
    recs = compile_guide(HEAD + "step\n.isInScenario\n" + GOTO + ".accept 100 >>Accept Foo\n")
    assert conds(recs[0], "only") == [("in_scenario", None, None, None, None, 0)]
    assert outcomes("isInScenario") == {"condition: skipped outside any scenario": 1}


def test_is_in_scenario_label_over_steps_skipped_by_the_same_scenario_is_a_plain_skip():
    text = (HEAD + "step\n.isInScenario 3184,Out\n" + GOTO + ".accept 100 >>Accept A\n"
            "step\n.isInScenario 3184\n" + GOTO + ".accept 101 >>Accept B\n"
            "step\n#label Out\n" + GOTO + ".accept 102 >>Accept C\n")
    recs = compile_guide(text)
    assert [conds(r, "only") for r in recs] == [[("in_scenario", 3184, None, None, None, 0)]] * 2 + [[]]
    assert list(outcomes("isInScenario")) == [
        "condition: skipped outside the scenario (the steps up to the label are skipped outside the same scenario: "
        "the jump is the same walk)", "condition: skipped outside the scenario"]


def test_is_in_scenario_label_over_an_ungated_step_is_reported_not_jumped():
    text = (HEAD + "step\n.isInScenario 3184,Out\n" + GOTO + ".accept 100 >>Accept A\n"
            "step\n" + GOTO + ".accept 101 >>Accept B\n"
            "step\n#label Out\n" + GOTO + ".accept 102 >>Accept C\n")
    compile_guide(text)
    assert list(outcomes("isInScenario")) == ["condition: skipped outside the scenario (the jump to the label is not compiled: "
                                              "steps between are not gated by the scenario)"]


def test_is_in_scenario_label_naming_no_step_is_a_plain_skip():
    compile_guide(HEAD + "step\n.isInScenario 3184,1\n" + GOTO + ".accept 100 >>Accept A\n")
    assert list(outcomes("isInScenario")) == ["condition: skipped outside the scenario (the label names no step: no jump)"]


def test_enter_scenario_skips_the_step_inside_any_listed_scenario():
    recs = compile_guide(HEAD + "step\n.enterScenario 2926,2927 >>Queue\n" + GOTO + ".accept 100 >>Accept A\n")
    assert conds(recs[0], "only") == [("in_scenario", 2926, None, None, None, 1), ("in_scenario", 2927, None, None, None, 1)]
    assert outcomes("enterScenario") == {"condition: skipped inside the scenario": 1}
    assert not outcomes("enterScenario").get("ignored")


def test_enter_scenario_with_one_id():
    recs = compile_guide(HEAD + "step\n.enterScenario 2926 >>Queue\n" + GOTO + ".accept 100 >>Accept A\n")
    assert conds(recs[0], "only") == [("in_scenario", 2926, None, None, None, 1)]


def test_scenario_goal_is_a_scenario_criteria_complete_row():
    recs = compile_guide(HEAD + "step\n" + GOTO + ".scenario 16133,1 >>Talk to Technician Mireille\n")
    assert len(recs) == 1 and recs[0]["action"] == "objective"
    assert conds(recs[0], "complete") == [("scenario_criteria", 16133, 901, None, None, 0)]
    assert conds(recs[0], "only") == [("in_scenario", 3184, None, None, None, 0)]
    assert outcomes("scenario") == {"row scenario (scenario_criteria)": 1}


def test_scenario_goal_row_is_gated_on_its_scenario_and_keeps_its_own_tag():
    recs = compile_guide(HEAD + "step\n" + GOTO + ".scenario 16133,1 << Horde\n")
    only = [c for c in recs[0]["conditions"] if c["role"] == "only"]
    assert {c["alt"] for c in only} == {0}          # one alternative: the tag AND the scenario
    assert ("in_scenario", 3184, 0) in [(c["kind"], c["arg1"], c["negate"]) for c in only]
    assert [c["negate"] for c in only if c["kind"] == "faction"] == [0]


def test_scenario_goal_with_a_quantity_carries_it_in_arg3():
    recs = compile_guide(HEAD + "step\n" + GOTO + ".scenario 16133,1,5\n")
    assert conds(recs[0], "complete") == [("scenario_criteria", 16133, 901, 5, None, 0)]


def test_scenario_criterion_index_walks_the_trees_flattening():
    assert cg.rxp_scenario_criterion(7, 1) == (701, None)
    assert cg.rxp_scenario_criterion(7, 3) == (704, None)        # the nested tree 703 is replaced by its children
    assert cg.rxp_scenario_criterion(7, 4) == (705, None)
    tree, why = cg.rxp_scenario_criterion(7, 5)
    assert tree == 0 and "past" in why
    assert cg.rxp_scenario_criterion(99, 1)[0] == 0


def test_scenario_criterion_not_resolved_tests_the_whole_step():
    recs = compile_guide(HEAD + "step\n" + GOTO + ".scenario 7,9\n")
    assert conds(recs[0], "complete") == [("scenario_criteria", 7, 0, None, None, 0)]
    assert list(outcomes("scenario")) == ["row scenario (scenario_criteria, whole step: criterion 9 is past the step's 4)"]


def test_scenario_goal_of_a_step_missing_from_the_db2s_is_dropped():
    recs = compile_guide(HEAD + "step\n" + GOTO + ".scenario 99,1\n")
    assert not any(c[0] == "scenario_criteria" for r in recs for c in conds(r))
    assert list(outcomes("scenario")) == ["dropped: the ScenarioStep is not in the DB2s, so the runtime reads the goal as unknown"]


def test_plus_stage_scenario_goal_is_dropped():
    recs = compile_guide(HEAD + "step\n" + GOTO + ".scenario +16133,1\n.accept 100 >>Accept A\n")
    assert [r["action"] for r in recs] == ["accept"]
    assert list(outcomes("scenario")) == ["dropped: a +stage goal is complete at once (ignoreProgress)"]


def test_scenario_goal_of_a_step_with_no_point_is_dropped():
    compile_guide(HEAD + "step\n.scenario 16133,1\n.accept 100 >>Accept A\n")
    assert list(outcomes("scenario")) == ["dropped: the step has no .goto, and a row with no point is dropped as prose"]


def test_scenario_criteria_grammar_function():
    rows = cg.parse_condition("scenariocriteria(16133, 901, 3)", {"quest_id": None})
    assert [(r["kind"], r["arg1"], r["arg2"], r["arg3"], r["op"], r["negate"]) for r in rows] == [
        ("scenario_criteria", 16133, 901, 3, None, 0)]


def test_scenario_criterion_of_the_darkway_resolves_from_the_client_db2s():
    root = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
    dbc = os.path.join(root, "data", "dbc", "enUS")
    if not os.path.isfile(os.path.join(dbc, "ScenarioStep.db2")):
        pytest.skip("no client DB2s")
    real = importlib.util.module_from_spec(spec)           # a copy whose reader the fixture has not replaced
    spec.loader.exec_module(real)
    real.WORLD_DBC = dbc
    assert real.rxp_scenario_criterion(16133, 1) == (216937, None)


# --- zones, areas -------------------------------------------------------------------------------------------------------

def test_zone_goal_completes_on_arrival_in_the_ui_map():
    recs = compile_guide(HEAD + "step\n" + GOTO + ".zone 2248 >>Leave the Delve\n")
    assert len(recs) == 1 and recs[0]["action"] == "objective"
    assert conds(recs[0], "complete") == [("ui_map", 2248, None, None, None, 0)]
    assert outcomes("zone") == {"row zone (ui_map arrival)": 1}


def test_zone_goal_of_a_step_with_no_point_is_dropped():
    recs = compile_guide(HEAD + "step\n.zone 2248 >>Leave the Delve\n")
    assert recs == []
    assert list(outcomes("zone")) == ["dropped: the step has no .goto, and a row with no point is dropped as prose"]


def test_zoneskip_skips_the_step_inside_the_ui_maps():
    recs = compile_guide(HEAD + "step\n.zoneskip 650+651\n" + GOTO + ".accept 100 >>Accept A\n")
    assert conds(recs[0], "only") == [("ui_map", 650, None, None, None, 1), ("ui_map", 651, None, None, None, 1)]
    assert outcomes("zoneskip") == {"condition: skipped inside UiMap": 1}


def test_zoneskip_with_flag_1_skips_the_step_outside_the_ui_map():
    recs = compile_guide(HEAD + "step\n.zoneskip 2339,1\n" + GOTO + ".accept 100 >>Accept A\n")
    assert conds(recs[0], "only") == [("ui_map", 2339, None, None, None, 0)]
    assert outcomes("zoneskip") == {"condition: skipped outside UiMap": 1}


def test_subzoneskip_skips_the_step_inside_the_zone_or_subzone():
    recs = compile_guide(HEAD + "step\n.subzoneskip 6292\n" + GOTO + ".accept 100 >>Accept A\n")
    assert conds(recs[0], "only") == [("area_zone", 6292, None, None, None, 1), ("area_sub", 6292, None, None, None, 1)]
    assert outcomes("subzoneskip") == {"condition: skipped inside the area": 1}


def test_subzoneskip_with_flag_1_skips_outside_and_flag_2_is_dropped():
    recs = compile_guide(HEAD + "step\n.subzoneskip 97,1\n" + GOTO + ".accept 100 >>Accept A\n"
                         "step\n.subzoneskip 97,2\n" + GOTO + ".accept 101 >>Accept B\n")
    assert sorted(conds(recs[0], "only")) == [("area_sub", 97, None, None, None, 0), ("area_zone", 97, None, None, None, 0)]
    assert {r["order"] for r in recs} == {0, 1}
    assert conds(recs[1], "only") == []
    assert "dropped: flag 2 applies only where the player has no UiMap" in outcomes("subzoneskip")


# --- achievements, spells -----------------------------------------------------------------------------------------------

def test_achievement_complete_shows_the_step_only_when_earned():
    recs = compile_guide(HEAD + "step\n.achievementComplete 15394,0\n" + GOTO + ".accept 100 >>Accept A\n")
    assert conds(recs[0], "only") == [("achievement", 15394, None, None, None, 0)]


def test_achievement_incomplete_shows_the_step_only_when_not_earned():
    recs = compile_guide(HEAD + "step\n.achievementIncomplete 15394,0\n" + GOTO + ".accept 100 >>Accept A\n")
    assert conds(recs[0], "only") == [("achievement", 15394, None, None, None, 1)]


def test_achievement_forms_with_a_criterion_are_dropped():
    recs = compile_guide(HEAD + "step\n.achievementComplete 40223,1\n.achievementIncomplete 1,3,2\n.achievement 5,2\n"
                         + GOTO + ".accept 100 >>Accept A\n")
    assert [r["action"] for r in recs] == ["accept"] and conds(recs[0], "only") == []
    reason = "dropped: a criterion of the achievement (the runtime reads whole achievements only)"
    assert outcomes("achievementComplete") == {reason: 1} and outcomes("achievementIncomplete") == {reason: 1}
    assert outcomes("achievement") == {reason: 1}


def test_achievement_goal_is_dropped():
    compile_guide(HEAD + "step\n" + GOTO + ".achievement 20005,0 >>Explore\n")
    assert list(outcomes("achievement")) == ["dropped: the runtime has no verb that earns an achievement, so a goal "
                                             "row would wait at its point until the step timeout"]


def test_train_text_only_skips_the_step_once_the_spell_is_known():
    recs = compile_guide(HEAD + "step\n.train 423340,1\n" + GOTO + ".accept 100 >>Accept A\n")
    assert conds(recs[0], "only") == [("spell_known", 423340, None, None, None, 1)]
    assert outcomes("train") == {"condition: step skipped once the spell is known": 1}


def test_train_text_only_reversed_skips_the_step_while_the_spell_is_unknown():
    recs = compile_guide(HEAD + "step\n.train 423340,3\n" + GOTO + ".accept 100 >>Accept A\n")
    assert conds(recs[0], "only") == [("spell_known", 423340, None, None, None, 0)]


def test_train_goal_is_dropped():
    recs = compile_guide(HEAD + "step\n" + GOTO + ".train 53140 >>Train Teleport\n")
    assert not any(c[0] == "spell_known" for r in recs for c in conds(r, "complete"))
    assert list(outcomes("train"))[0].startswith("dropped: bots learn class spells at level-up")


# --- convertquest, requires ---------------------------------------------------------------------------------------------

CONVERT = HEAD + """step
.convertquest 100,200 << Alliance
.goto 2000,50,50
.accept 100 >>Accept A << Horde
.accept 200 >>Accept A << Alliance
step
.isOnQuest 100
.goto 2000,50,50
.turnin 100 >>Turn in A
"""


def test_convertquest_applies_to_the_guides_quest_ids_under_its_tag():
    recs = compile_guide(CONVERT)
    accepts = [(r["quest_id"], conds(r, "only")) for r in recs if r["action"] == "accept"]
    assert accepts == [(100, [("faction", 1, None, None, None, 0), ("faction", 0, None, None, None, 1)]),
                       (200, [("faction", 0, None, None, None, 0)])]
    turnins = [(r["quest_id"], conds(r, "only")) for r in recs if r["action"] == "turnin"]
    assert [q for q, _ in turnins] == [200, 100]
    assert outcomes("convertquest") == {"step: applied to the quest ids of the guide's rows (conditional)": 1}
    assert outcomes("convertquest applied")["ignored: the line's faction tag excludes the conversion's"] == 1


def test_convertquest_converts_the_quest_conditions_of_a_step():
    recs = compile_guide(CONVERT)
    for quest in (200, 100):
        turnin = next(r for r in recs if r["action"] == "turnin" and r["quest_id"] == quest)
        assert ("quest_active", quest) in {(c["kind"], c["arg1"]) for c in turnin["conditions"] if c["role"] == "only"}


def test_unconditional_convertquest_replaces_the_id():
    recs = compile_guide(HEAD + "step\n.convertquest 100,200\n" + GOTO + ".accept 100 >>Accept A\n")
    assert [r["quest_id"] for r in recs if r["action"] == "accept"] == [200]
    assert outcomes("convertquest") == {"step: applied to the quest ids of the guide's rows (unconditional)": 1}


def test_requires_outcomes_by_the_labelled_steps_position():
    text = (HEAD + "step\n#completewith next\n#label First\n" + GOTO + ".mob Wolf\n"
            "step\n#requires First\n" + GOTO + ".accept 100 >>Accept A\n"
            "step\n#requires Later;Nothing\n" + GOTO + ".accept 101 >>Accept B\n"
            "step\n#label Later\n" + GOTO + ".accept 102 >>Accept C\n")
    compile_guide(text)
    got = outcomes("#requires")
    assert sum(got.values()) == 3 and all(o.startswith("dropped: ") for o in got)
    assert any("(a sticky step) comes first" in o for o in got)
    assert any("(a plain step) comes later" in o for o in got)
    assert any("names no step" in o for o in got)


# --- #next, coverage.txt ------------------------------------------------------------------------------------------------

def test_next_alternatives_separated_by_a_semicolon_take_the_first_compiled_guide():
    keys = {"G\\b) Two"}
    assert cg.rxp_resolve_next("a) One;b) Two", "G", keys) == "G\\b) Two"
    assert cg.rxp_resolve_next("a) One;H\\b) Two", "G", {"H\\b) Two"}) == "H\\b) Two"
    assert cg.rxp_resolve_next("a) One;b) Two", "G", set()) == "G\\b) Two"      # none compiled: the last stays
    assert cg.rxp_resolve_next("X\\a) One;b) Two", "G", {"X\\b) Two"}) == "X\\b) Two"   # the group carries on
    assert cg.rxp_resolve_next("a) One", "G", keys) == "G\\a) One"


def test_next_links_are_counted_and_the_unresolved_ones_say_why():
    text = HEAD.replace("#name", "#next a) Gone;b) Missing\n#name") + "step\n" + GOTO + ".accept 100 >>Accept A\n"
    recs = compile_guide(text, keys={"Test Group\\a) First Guide (10-20)", "Other\\b) Missing"})
    assert recs[0]["next"] == "Test Group\\b) Missing"
    lines = cg.rxp_next_lines()
    assert lines[0].startswith("rxp #next: 1 link(s)") and "0 name a compiled guide, 1 do not" in lines[0]
    assert "the guide of that name is in group Other" in lines[1]


def test_coverage_written_without_a_database_keeps_the_restedxp_section(tmp_path, monkeypatch):
    recs = compile_guide(HEAD + "step\n.zoneskip 650\n" + GOTO + ".accept 100 >>Accept A\n")
    monkeypatch.setattr(cg, "tc_world", lambda db_cmd: None)
    out = tmp_path / "coverage.txt"
    cg.coverage_report("none", recs, str(out))
    text = out.read_text()
    assert text.startswith("coverage skipped: could not query the database\n")
    assert "== RestedXP (source rxp) ==" in text
    assert "rxp_outcome\tzoneskip\tcondition: skipped inside UiMap\t1" in text


def test_the_lowered_row_kinds_are_counted_in_the_row_table(tmp_path):
    recs = compile_guide(HEAD + "step\n" + GOTO + ".zone 2248 >>Go\n.scenario 16133,1\n.train 5 >>Learn\n"
                         ".achievement 7,0 >>Earn\n")
    lines = "\n".join(cg.rxp_coverage_lines(recs))
    for kind in ("zone", "scenario"):
        assert "rxp_rows\t%s\t1\t1\t0" % kind in lines


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"] + sys.argv[1:]))
