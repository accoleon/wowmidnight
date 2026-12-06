#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1482 offline tests: the RestedXP front end's hunt points, `.chromietime`, and the rxp `bot_guide_map` rows.

Fixtures are minimal hand-written snippets in the addon's syntax (no licensed guide text). Covered: a step's extra
`.goto` points become `hunt_raw` of its kill / collect / objective rows only; `.chromietime N` lowers to Chromie's
timeline-choice talk row gated by a `chromie_policy` condition; the starter and band selection rows and the routes.sql
statements around them; the importer's compile passes both sources.

Run: `uv run --script tools/guide-compiler/tests/test_item1482.py`. No DB, no client, no model call.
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


def compile_guide(text):
    cg.RXP_COVERAGE.clear()
    cg.RXP_EMITTED.clear()
    cg.RXP_GUIDE_STATS.clear()
    cg.RXP_INCLUDE_MISSING.clear()
    g = cg.rxp_parse_guide(text, "Retail.lua")
    rec, body, origins, metas = cg.rxp_compile_guide(g, {g["key"]: g})
    recs = cg.parse_zygor_steps(rec, body, None, Counter(), origins)
    cg.rxp_finish_guide(recs, metas)
    return recs


def outcomes(command):
    return {o: n for (c, o), n in cg.RXP_COVERAGE.items() if c == command}


# --- hunt points ------------------------------------------------------------------------------------------------

def test_extra_gotos_of_a_kill_step_become_hunt_points_of_its_kill_row():
    recs = compile_guide(HEAD + "step\n.goto 84,50,50\n.goto 84,51,52\n.goto 84,60,61\n.complete 100,1\n.mob Wolf\n")
    kill = [r for r in recs if r["action"] == "kill"]
    assert len(kill) == 1
    assert kill[0]["hunt_raw"] == [{"zone": "@uimap:84", "floor": None, "x": 51.0, "y": 52.0},
                                   {"zone": "@uimap:84", "floor": None, "x": 60.0, "y": 61.0}]
    assert outcomes("goto")["row hunt point (a path point of the step's kill / collect / objective rows)"] == 2
    assert not any(o.startswith("dropped") for o in outcomes("goto"))


def test_a_collect_row_takes_the_points_too():
    recs = compile_guide(HEAD + "step\n.goto 84,50,50\n.goto 84,55,55\n.collect 777,5,100,1\n")
    collect = [r for r in recs if r["action"] == "collect"]
    assert collect and collect[0]["hunt_raw"][0]["x"] == 50.0     # the row starts at the nearest goto before it


def test_a_step_of_accept_turnin_talk_rows_keeps_no_point():
    recs = compile_guide(HEAD + "step\n.goto 84,50,50\n.goto 84,51,51\n.turnin 100 >>Turn in Foo\n")
    assert not any(r.get("hunt_raw") for r in recs)
    assert outcomes("goto") == {"row point (the |goto of the step's rows)": 1,
                                "dropped: a path point of a step with no kill / collect / objective row": 1}


def test_apply_hunt_points_locates_a_uimap_point_and_drops_the_row_point_duplicate():
    index = {"by_id": {84: (0,)}}
    rec = {"source": "rxp", "guide": "G", "action": "kill", "hunt_raw": [
        {"zone": "@uimap:84", "floor": None, "x": 10.0, "y": 10.0}, {"zone": "@uimap:84", "floor": None, "x": 50.0, "y": 50.0}],
        "map_id": 0, "world_x": 0.0, "world_y": 0.0, "instance_map": None}
    saved = cg.uimap_world
    cg.uimap_world = lambda idx, ui, x, y: (0, x * 10.0, y * 10.0) if ui == 84 else None
    try:
        counts = cg.apply_hunt_points([rec], index, {}, [])
    finally:
        cg.uimap_world = saved
    assert counts["zygor"] == 2 and counts["unresolved"] == 0
    assert [(p["idx"], p["map_id"], p["x"], p["y"]) for p in rec["hunt_points"]] == [(0, 0, 100.0, 100.0), (1, 0, 500.0, 500.0)]


def test_a_zygor_row_without_a_bound_flag_still_gets_no_points():
    rec = {"source": "zygor", "guide": "G", "action": "kill", "map_id": 0, "world_x": 1.0, "world_y": 1.0,
           "instance_map": None}
    cg.apply_hunt_points([rec], {"by_id": {}}, {}, [])
    assert not rec.get("hunt_points")


# --- class variants, on-the-way kills, gear --------------------------------------------------------------------------------

VARIANTS = HEAD + """step
.xp >10,1
.goto 84,50,50
>>Kill Wolves
.complete 100,1 << Warrior
.complete 101,1 << Mage
.complete 102,1 << !Warrior !Mage
.mob Worg
.use 555
"""


def test_each_class_variant_is_its_own_row_with_its_own_quest_and_class_condition():
    recs = compile_guide(VARIANTS)
    kills = [r for r in recs if r["action"] == "kill"]
    assert [(r["quest_id"], r["objective_index"]) for r in kills] == [(100, 1), (101, 1), (102, 1)]
    assert not any(r.get("bound") for r in recs)
    by_q = {r["quest_id"]: {(c["kind"], c["arg1"], c["negate"]) for c in r["conditions"] if c["role"] == "only"} for r in kills}
    assert ("class", 1, 0) in by_q[100] and ("class", 8, 0) in by_q[101]
    assert {("class", 1, 1), ("class", 8, 1)} <= by_q[102] or {("class", 1, 1), ("class", 8, 1)} <= {k[:3] for k in by_q[102]}
    assert not any(c["kind"] == "objective_remaining" for r in recs for c in r["conditions"])
    uses = [r for r in recs if r["action"] == "use"]
    assert [r["quest_id"] for r in uses] == [100, 101, 102]
    assert not any(r["action"] == "objective" for r in recs)         # no Complete row beside the action rows


def test_variant_complete_lines_with_no_action_row_keep_their_class_condition():
    recs = compile_guide(HEAD + "step\n.goto 84,50,50\n.complete 100,1 << Warrior\n.complete 101,1 << Mage\n")
    assert [r["quest_id"] for r in recs] == [100, 101]
    assert all(any(c["kind"] == "class" for c in r["conditions"]) for r in recs)


def test_unconditioned_complete_lines_still_bind_one_row():
    recs = compile_guide(HEAD + "step\n.goto 84,50,50\n.complete 100,1\n.complete 100,2\n.mob Worg\n")
    kills = [r for r in recs if r["action"] == "kill"]
    assert len(kills) == 1 and kills[0].get("bound")


def test_an_on_the_way_kill_of_a_completewith_step_is_dropped():
    recs = compile_guide(HEAD + "step\n.xp >10,1\n#completewith Fires\n.goto 84,50,50,60 >>Kill monsters while travelling\n"
                         ".mob Worg\nstep\n#label Fires\n.goto 84,60,60\n.complete 100,1\n")
    assert not any(r["action"] == "kill" for r in recs)
    assert [r["raw"].split(" |")[0] for r in recs if r["order"] == 0] == ["Go there"]   # the step is its walk
    assert not any(c["kind"] == "level" for r in recs for c in r["conditions"] if c["role"] == "complete")
    assert outcomes("mob") == {"dropped: an on-the-way kill of a #completewith step (no objective)": 1}


def test_a_kill_only_step_keeps_its_kill_with_no_level_goal():
    recs = compile_guide(HEAD + "step\n.xp >10,1\n.goto 84,50,50 >>Kill monsters\n.mob Worg\n")
    kill = recs[0]
    assert kill["action"] == "kill" and kill["quest_id"] is None
    assert not any(c["role"] == "complete" for c in kill["conditions"])
    assert [(c["kind"], c["arg2"], c["op"]) for c in kill["conditions"] if c["role"] == "only"] == [("level", 10, "<")]


def test_use_of_gear_with_no_objective_is_dropped(monkeypatch):
    monkeypatch.setattr(cg, "_RXP_EQUIPPABLE", frozenset({11192}))
    recs = compile_guide(HEAD + "step\n.goto 84,50,50\n.accept 26391 >>Accept A\n.use 11192\n.use 58362\n")
    assert [(r["action"], r.get("item_id")) for r in recs if r["action"] == "use"] == [("use", 58362)]
    assert outcomes("use") == {"dropped: equips gear or a bag (the bot's gear logic)": 1, "row use": 1}


def test_a_kill_with_a_quest_keeps_no_level_goal():
    recs = compile_guide(HEAD + "step\n.xp >10,1\n.goto 84,50,50\n.complete 100,1\n.mob Worg\n")
    assert not any(c["kind"] == "level" for r in recs for c in r["conditions"] if c["role"] == "complete")


# --- .chromietime -----------------------------------------------------------------------------------------------

CHROMIE = HEAD + """step
.goto 85,40.82,80.13
>>Talk to Chromie
.accept 65435 >>Accept The Dragon Isles Await
.chromietime 16
.skipgossipid 51901
.skipgossipid 51902
.target Chromie
"""


def test_chromietime_lowers_to_the_timeline_choice_row_before_the_accept():
    recs = compile_guide(CHROMIE)
    assert [r["action"] for r in recs] == ["talk", "accept"]
    talk = recs[0]
    assert (talk["npc_id"], talk["quest_id"], talk["gossip_option_id"]) == (167032, None, 51901)
    assert talk["gossip_option_text"] == "(Recommended) Select a timeline."
    assert [(c["kind"], c["arg1"], c["op"], c["negate"]) for c in talk["conditions"]] == [("chromie_policy", 16, None, 0)]
    assert [(c["kind"], c["arg1"]) for c in recs[1]["conditions"]] == [("chromie_policy", 16)]   # the accept is the timeline's too
    assert outcomes("chromietime") == {"row talk (the Chromie timeline choice, gated by chromie_policy)": 1}


def test_chromietime_row_keeps_the_steps_other_conditions_and_point():
    recs = compile_guide(HEAD + "step << Horde\n.isOnQuest 53502\n.goto 85,40.82,80.13\n.accept 1 >>Accept A\n.chromietime 8\n")
    talk = recs[0]
    assert talk["action"] == "talk" and talk["coords"]["map"] == 85
    kinds = {(c["kind"], c["arg1"]) for c in talk["conditions"]}
    assert ("chromie_policy", 8) in kinds and ("quest_active", 53502) in kinds


def test_chromie_row_in_a_step_with_a_complete_stays_unbound():
    recs = compile_guide(HEAD + "step\n.goto 85,40.82,80.13\n.complete 53502,1\n.accept 65435 >>Accept A\n.chromietime 16\n.target Chromie\n")
    chromie = [r for r in recs if r["action"] == "talk" and r.get("gossip_option_text") == "(Recommended) Select a timeline."]
    assert len(chromie) == 1 and not chromie[0].get("bound") and chromie[0]["quest_id"] is None
    assert not any(c["role"] == "complete" for c in chromie[0]["conditions"])
    assert ("chromie_policy", 16) in {(c["kind"], c["arg1"]) for c in chromie[0]["conditions"]}


def test_chromie_policy_condition_parses_with_the_closed_kind_set():
    rows = cg.parse_condition("chromiepolicy(15)")
    assert [(r["alt"], r["kind"], r["arg1"], r["op"], r["negate"]) for r in rows] == [(0, "chromie_policy", 15, None, 0)]
    assert [r["kind"] for r in cg.parse_condition("chromietime() == WOTLK")] == ["chromie_time"]


# --- bot_guide_map rows -----------------------------------------------------------------------------------------

def meta(group, subgroup="", faction="Both", defaultfor=(), nxt=(), flags=()):
    return {"group": group, "subgroup": subgroup, "faction": faction, "defaultfor": list(defaultfor),
            "next": list(nxt), "flags": set(flags)}


def recs_of(key, n, lo=1, hi=90, faction="Alliance"):
    return [{"source": "rxp", "guide": key, "level_min": lo, "level_max": hi, "faction": faction} for _ in range(n)]


@pytest.fixture
def clean_meta():
    cg.RXP_MAP_META.clear()
    yield cg.RXP_MAP_META
    cg.RXP_MAP_META.clear()


def test_race_starter_excludes_the_classes_the_header_names(clean_meta):
    m = clean_meta
    m["G\\ab) Start"] = meta("G", "(1-90) Default", "Alliance", [("Human !DK", None)], [("ac) Next", None)])
    m["G\\ac) Next"] = meta("G", "(1-90) Default", "Alliance", [("Human !DK", None)])
    rows, stats = cg.rxp_map_rows(recs_of("G\\ab) Start", 5) + recs_of("G\\ac) Next", 7))
    starters = [r for r in rows if r[6] == 100000]
    assert {r[0] for r in starters} == {1} and {r[5] for r in starters} == {"G\\ab) Start"}
    assert 6 not in {r[1] for r in starters} and {1, 2, 3, 4, 5, 7, 8, 9, 10, 11} <= {r[1] for r in starters}
    assert stats["starter_races"] == 1 and stats["starter_chain_hops"] == 1
    assert {(r[3], r[4]) for r in starters} == {(1, 10)}           # the Zygor starters' band, not the label's 1-90


def test_a_demon_hunter_exclusion_and_the_elf_only_demon_hunter(clean_meta):
    m = clean_meta
    m["G\\ab) Elf"] = meta("G", "(1-90) Default", "Alliance", [("NightElf !DemonHunter !DK", None)])
    m["G\\ab) Blood"] = meta("G", "(1-90) Default", "Horde", [("BloodElf !DK", None)])
    m["G\\ab) Orc"] = meta("G", "(1-90) Default", "Horde", [("Orc !DK", None)])
    rows, _ = cg.rxp_map_rows(recs_of("G\\ab) Elf", 3) + recs_of("G\\ab) Blood", 3, faction="Horde")
                              + recs_of("G\\ab) Orc", 3, faction="Horde"))
    by_race = {}
    for r in rows:
        by_race.setdefault(r[0], set()).add(r[1])
    assert 12 not in by_race[4] and 12 in by_race[10] and 12 not in by_race[2]
    assert all(6 not in classes for classes in by_race.values())
    assert {r[2] for r in rows if r[0] == 2} == {2}                  # the Horde faction the guide's rows carry


def test_two_races_one_header_and_the_midnight_copy_wins_a_tie(clean_meta):
    m = clean_meta
    for group, suffix in (("RestedXP Speed Leveling", ""), ("RestedXP Midnight", " 2")):
        m["%s\\ab) Valley%s" % (group, suffix)] = meta(group, "(1-90) Default", "Horde", [("Orc !DK/Troll !DK", None)])
    rows, _ = cg.rxp_map_rows(recs_of("RestedXP Speed Leveling\\ab) Valley", 3, faction="Horde")
                              + recs_of("RestedXP Midnight\\ab) Valley 2", 3, faction="Horde"))
    assert {r[0] for r in rows} == {2, 8} and {r[5] for r in rows} == {"RestedXP Midnight\\ab) Valley 2"}


def test_a_copy_whose_next_chain_resolves_beats_the_other(clean_meta):
    m = clean_meta
    m["RestedXP Midnight\\ab) S 2"] = meta("RestedXP Midnight", "(1-90) Default", "Alliance", [("Human !DK", None)],
                                         [("ac) Missing 2", None)])
    m["RestedXP Speed Leveling\\ab) S"] = meta("RestedXP Speed Leveling", "(1-90) Default", "Alliance", [("Human !DK", None)],
                                             [("ac) T", None)])
    m["RestedXP Speed Leveling\\ac) T"] = meta("RestedXP Speed Leveling", "(1-90) Default", "Alliance", [("Human !DK", None)])
    rows, stats = cg.rxp_map_rows(recs_of("RestedXP Midnight\\ab) S 2", 3) + recs_of("RestedXP Speed Leveling\\ab) S", 3)
                                  + recs_of("RestedXP Speed Leveling\\ac) T", 3))
    assert {r[5] for r in rows} == {"RestedXP Speed Leveling\\ab) S"} and stats["starter_chain_hops"] == 1


def test_a_next_entry_for_a_race_word_is_followed_for_that_race_only(clean_meta):
    assert cg.rxp_next_entry([("A", "!Troll"), ("B", "Troll")], "troll", "Horde") == "B"
    assert cg.rxp_next_entry([("A", "!Troll"), ("B", "Troll")], "orc", "Horde") == "A"
    assert cg.rxp_next_entry([("A", "Alliance")], "orc", "Horde") is None
    assert cg.rxp_next_entry([("A", None)], "orc", "Horde") == "A"


def test_band_rows_for_the_leveling_subgroups_only(clean_meta):
    m = clean_meta
    group = "RestedXP Midnight"
    m[group + "\\default"] = meta(group, "(1-90) Default")
    m[group + "\\campaign"] = meta(group, "(80-90) Campaign & Sidequests", "Both")
    m[group + "\\sojourner"] = meta(group, "(80-90) Sojourner", "Both")
    m[group + "\\alt"] = meta(group, "(80-90) Alt Leveling", "Both")
    m[group + "\\delves"] = meta(group, "(80-88) Campaign & Delves")
    m[group + "\\remix"] = meta("RestedXP Speed Leveling", "(10-70) Pandaria Remix")
    m[group + "\\tips"] = meta(group, "(1-90) Tips & Tricks")
    m[group + "\\multi"] = meta("RestedXP Speed Leveling", "(70-80) TWW Multibox")
    m[group + "\\nolabel"] = meta(group, "Sojourner & Storylines")
    m[group + "\\internal"] = meta(group, "(1-90) Default", flags=("internal",))
    m[group + "\\veteran"] = meta(group, "(1-90) Default", flags=("veteran",))
    m[group + "\\other"] = meta("Other Group", "(1-90) Default")
    m[group + "\\race"] = meta(group, "(1-90) Default", defaultfor=[("Human !DK", None)])
    recs = []
    for key in m:
        recs += recs_of(key, 1500 if key.endswith("default") else 4, faction="Both")
    rows, stats = cg.rxp_map_rows(recs)
    bands = {r[5].split("\\")[1]: r for r in rows if r[6] != 100000}
    assert set(bands) == {"default", "campaign", "sojourner", "alt"}
    assert bands["default"] == (0, 0, 0, 1, 90, group + "\\default", 1 * 1000 + 999)         # LEAST(steps, 999)
    assert bands["campaign"][3:5] == (80, 90) and bands["campaign"][6] == 80 * 1000 + 4
    assert stats["skipped_internal"] == 1 and stats["skipped_veteran"] == 1 and stats["skipped_defaultfor"] == 1


def test_band_faction_follows_the_bands_file(clean_meta):
    m = clean_meta
    g = "RestedXP Speed Leveling"
    m[g + "\\a"] = meta(g, "(1-80) Default")
    m[g + "\\b"] = meta(g, "(1-80) Default")
    m[g + "\\c"] = meta(g, "(1-80) Default")
    recs = recs_of(g + "\\a", 2, faction="Horde") + recs_of(g + "\\b", 2, faction="Both") \
        + recs_of(g + "\\c", 1, faction="Alliance") + recs_of(g + "\\c", 1, faction="Horde")
    rows, _ = cg.rxp_map_rows(recs)
    assert {r[5].split("\\")[1]: r[2] for r in rows} == {"a": 2, "b": 0, "c": 0}


def test_routes_sql_deletes_and_inserts_only_the_sources_it_compiled(clean_meta):
    m = clean_meta
    m["RestedXP Midnight\\ab) S 2"] = meta("RestedXP Midnight", "(1-90) Default", "Alliance", [("Human !DK", None)])
    z = {"source": "zygor", "guide": "G", "order": 0, "action": "accept", "raw": "x"}
    r = {"source": "rxp", "guide": "RestedXP Midnight\\ab) S 2", "order": 0, "action": "accept", "raw": "x",
         "level_min": 1, "level_max": 90, "faction": "Alliance"}
    def map_lines(records):
        return [l for l in cg.routes_sql_lines(records, {}, [], []) if "bot_guide_map" in l]
    assert not any("'rxp'" in l for l in map_lines([z]))
    assert map_lines([z])[0].startswith("DELETE FROM bot_guide_map WHERE guide LIKE")
    both = map_lines([z, r])
    assert both.count("DELETE FROM bot_guide_map WHERE source = 'rxp';\n") == 1
    assert any(l.startswith("DELETE FROM bot_guide_map WHERE guide LIKE") for l in both)
    inserts = [l for l in both if "'rxp'" in l and l.startswith("INSERT")]
    assert inserts and all("'rxp'," in l and ",100000,1);" in l for l in inserts)
    only_rxp = map_lines([r])
    assert only_rxp[0] == "DELETE FROM bot_guide_map WHERE source = 'rxp';\n"
    assert not any("'zygor'" in l for l in only_rxp)


def test_zygor_only_output_has_no_rxp_statement():
    z = {"source": "zygor", "guide": "G", "order": 0, "action": "accept", "raw": "x"}
    assert not any("source = 'rxp'" in l for l in cg.routes_sql_lines([z], {}, [], []))


def test_import_script_compiles_both_sources():
    sh = open(os.path.join(HERE, "..", "import-routes.sh")).read()
    assert "--source all" in sh
    assert sh.index("--source all") < sh.index("--out \"$out\" --coverage --sql")
    assert "WHERE source = 'rxp'" in sh


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"] + sys.argv[1:]))
