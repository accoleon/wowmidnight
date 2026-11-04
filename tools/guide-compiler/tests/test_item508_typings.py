#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "hypothesis>=6,<7"]
# ///
"""Item 508 (typings) offline tests: the new condition kinds, `default`/`ditto`, `|sticky`, the name resolver.

Run: `uv run --script tools/guide-compiler/tests/test_item508_typings.py`. No DB, no client, no model call.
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


def make_resolver(overrides=()):
    return cg.CondResolver(
        zones={"stormwind city": [1519], "skyhold": [7813, 13637], "dalaran": [4395]},
        subzones={"shal'aran": [3600], "twice": [1, 2]},
        factions={"the aldor": [932], "the scryers": [934], "dup": [1, 2]},
        skills={"fishing": [356], "shadowlands jewelcrafting": [2750]},
        specs={"frost": [(64, 8), (251, 6)], "blood": [(250, 6)], "augmentation": [(1473, 13)],
               "beastmastery": [(253, 3)]},
        overrides=overrides)


@pytest.fixture(autouse=True)
def resolver():
    r = make_resolver()
    cg.set_cond_resolver(r)
    cg.DEFAULT_TEXTS.clear()
    cg.DEFAULT_OVER_CAP.clear()
    yield r
    cg.set_cond_resolver(None)


def rows(text, ctx=None):
    return [(r["alt"], r["kind"], r["arg1"], r["arg2"], r["arg3"], r["op"], r["negate"], r["raw"])
            for r in cg.parse_condition(text, ctx)]


@pytest.mark.parametrize("text,want", [
    ('zone("Stormwind City")', [(0, "area_zone", 1519, None, None, None, 0, None)]),
    ('subzone("Shal\'Aran")', [(0, "area_sub", 3600, None, None, None, 0, None)]),
    ("hasbuff(1214374)", [(0, "aura", 1214374, None, None, None, 0, None)]),
    ('hasbuff("spell:354870")', [(0, "aura", 354870, None, None, None, 0, None)]),
    ('hasbuff("1226081")', [(0, "aura", 1226081, None, None, None, 0, None)]),
    ("invehicle()", [(0, "in_vehicle", None, None, None, None, 0, None)]),
    ("walking", [(0, "walking", None, None, None, None, 0, None)]),
    ("iswalking()", [(0, "walking", None, None, None, None, 0, None)]),
    ("not walking", [(0, "walking", None, None, None, None, 1, None)]),
    ("indoors()", [(0, "indoors", None, None, None, None, 0, None)]),
    ("_G.IsIndoors()", [(0, "indoors", None, None, None, None, 0, None)]),
    ("completedallq(1,2,3)", [(0, "quest_completed", 1, None, None, None, 0, None),
                              (0, "quest_completed", 2, None, None, None, 0, None),
                              (0, "quest_completed", 3, None, None, None, 0, None)]),
    ("chromietime()", [(0, "chromie_time", None, None, None, None, 0, None)]),
    ("chromietime() == WOTLK", [(0, "chromie_time", 7, None, None, None, 0, None)]),
    ("achieved(42045)", [(0, "achievement", 42045, None, None, None, 0, None)]),
    ("achieved(9,3)", [(0, "achievement", 9, 3, None, None, 0, None)]),
    ("level < 50", [(0, "level", None, 50, None, "<", 0, None)]),
    ("level >= 83", [(0, "level", None, 83, None, ">=", 0, None)]),
    ("""_G['UnitSex']("player")==3""", [(0, "gender", 3, None, None, None, 0, None)]),
    ("""_G['UnitSex']("player")~=2""", [(0, "gender", 2, None, None, None, 1, None)]),
    ('skill("Shadowlands Jewelcrafting") >= 1', [(0, "skill", 2750, 1, None, ">=", 0, None)]),
    ('hasprof("Fishing",1)', [(0, "skill", 356, 1, None, ">=", 0, None)]),
    ('hasprof("Fishing")', [(0, "skill", 356, 0, None, ">", 0, None)]),
    ("countremains(78541,1) <= 3", [(0, "objective_remaining", 78541, 1, 3, "<=", 0, None)]),
    ("questpossible(63545)", [(0, "quest_active", 63545, None, None, None, 0, None)]),
    ("curmax(1155) >= 400", [(0, "currency_max", 1155, 400, None, ">=", 0, None)]),
    ("factionrenown(2590) < 4", [(0, "renown", 2590, 4, None, "<", 0, None)]),
    ("rep ('The Scryers') >= Neutral", [(0, "reputation_rank", 934, 4, None, ">=", 0, None)]),
    ("rep('The Aldor')<Revered", [(0, "reputation_rank", 932, 7, None, "<", 0, None)]),
    ("ZGV:GetReputation(1691).friendRep>=250", [(0, "reputation_value", 1691, 250, None, ">=", 0, None)]),
    ("Troll Monk", [(0, "race", 8, None, None, None, 0, None), (0, "class", 10, None, None, None, 0, None)]),
    ("Pandaren Monk", [(0, "race", 24, None, None, None, 0, None), (0, "class", 10, None, None, None, 0, None),
                       (1, "race", 25, None, None, None, 0, None), (1, "class", 10, None, None, None, 0, None),
                       (2, "race", 26, None, None, None, 0, None), (2, "class", 10, None, None, None, 0, None)]),
    ("DIDwarf", [(0, "race", 34, None, None, None, 0, None)]),
    ("inscenario", [(0, "in_scenario", None, None, None, None, 0, None)]),
    ("inscenario(1234)", [(0, "in_scenario", 1234, None, None, None, 0, None)]),
    ("not inscenario", [(0, "in_scenario", None, None, None, None, 1, None)]),
    ("questactive(5)", [(0, "unparsed", None, None, None, None, 0, "questactive(5)")]),   # task-quest availability, not haveq
    ("Blood", [(0, "spec", 250, None, None, None, 0, None)]),
    ("Frost", [(0, "spec", 64, None, None, None, 0, None), (1, "spec", 251, None, None, None, 0, None)]),
    # Parser.lua:1549: `Augmentation Evoker` is `(Augmentation and Evoker)`
    ("Augmentation Evoker", [(0, "spec", 1473, None, None, None, 0, None), (0, "class", 13, None, None, None, 0, None)]),
])
def test_new_kinds(text, want):
    assert rows(text) == want


@pytest.mark.parametrize("text", [
    "covenantfeature(\"Covenant Unique\") >= 2", "hasfollower(459)", "torghast(\"Mort'regar\")",
    "garrisonlvl(3)", 'hasbuilding("LumberMill",3)', 'hasblueprint("Barn",3)', "NightFae", "Kyrian", "Venthyr",
    "Necrolord", "false"])
def test_never_kinds_keep_the_raw_text(text):
    # item 745: folded before runtime - never true is one `never` row, its negation no condition at all
    got = cg.parse_condition(text)
    assert [(r["kind"], r["raw"]) for r in got] == [("never", text)]
    assert cg.parse_condition("not " + text) == []
    assert cg.compile_condition(text) is False and cg.compile_condition("not " + text) is True


def test_questpossible_bare_uses_the_records_own_quest():
    assert rows("questpossible", {"quest_id": 77}) == [(0, "quest_active", 77, None, None, None, 0, None)]
    assert rows("questpossible", {"quest_id": None})[0][1] == "unparsed"
    assert rows("questpossible")[0][1] == "unparsed"


def test_phases():
    # item 745: a map-art phase is resolved before runtime to the PhaseIDs UiMapXMapArt gives the art
    # (no resolver here: unparsed); with one, see test_map_art_phase_resolves_to_phase_ids
    assert rows("ZGV.InPhase('Old Silithus')")[0][1] == "unparsed"
    assert rows('ZGV.InPhase("Old Darkshore")') == [(0, "quest_completed", 54411, None, None, None, 0, None)]
    # a quest-defined phase expands to quest rows: not started BFA, or after the timetravel quest
    got = rows('ZGV.InPhase("Old Undercity")')
    assert {r[2] for r in got} == {51443, 60361, 46727, 58983, 52758}
    assert [r[0] for r in got].count(0) == 4 and all(r[6] == 1 for r in got if r[0] == 0)
    # item 745: the addon's quest/POI phases are this same language (ZygorGuidesViewer.lua InPhase)
    # an AreaPOI resolves to the PlayerCondition / WorldStateExpression the client shows it by (no resolver: unparsed)
    assert {r[1] for r in rows('ZGV.InPhase("Old Vale")')} == {"unparsed"}      # the whole phase
    cg.set_cond_resolver(cg.CondResolver(pois={6573: (77279, 0), 6574: (77280, 0)}))
    try:
        assert {(r[1], r[2]) for r in rows('ZGV.InPhase("Old Vale")')} == {
            ("quest_completed", 59024), ("player_condition", 77279), ("player_condition", 77280)}
    finally:
        cg.set_cond_resolver(None)


def test_map_art_phase_resolves_to_phase_ids():
    cg.set_cond_resolver(cg.CondResolver(mapart={81: [(0, 86), (9491, 87)], 62: [(12608, 67), (0, 66)]}))
    try:
        # the art with a phase: that phase; the phase-less (default) art: none of the other arts' phases
        assert rows("ZGV.InPhase('Old Darnassus')") == [(0, "phase", 12608, None, None, None, 0, None)]
        assert rows("ZGV.InPhase('Old Silithus')") == [(0, "phase", 9491, None, None, None, 1, None)]
    finally:
        cg.set_cond_resolver(None)


def test_unresolved_names_are_counted_and_stay_unparsed(resolver):
    assert rows('zone("Nowhere")')[0][1] == "unparsed"
    assert rows("rep('Nobody') >= Friendly")[0][1] == "unparsed"
    assert rows('skill("Underwater Basket Weaving") >= 1')[0][1] == "unparsed"
    assert rows('subzone("Nowhere")')[0][1] == "unparsed"
    assert set(resolver.missing) == {("zone", "Nowhere"), ("faction", "Nobody"),
                                     ("skill", "Underwater Basket Weaving"), ("subzone", "Nowhere")}
    # a faction name two rows share is unresolved too
    assert rows("rep('Dup') >= Friendly")[0][1] == "unparsed"


def test_ambiguous_zone_and_subzone_are_an_or_of_the_areas():
    assert rows('zone("Skyhold")') == [(0, "area_zone", 7813, None, None, None, 0, None),
                                       (1, "area_zone", 13637, None, None, None, 0, None)]
    assert [r[2] for r in rows('subzone("Twice")')] == [1, 2]


def test_zone_lone_capital_strip_only_when_unique():
    assert rows('zone("Dalaran L")') == [(0, "area_zone", 4395, None, None, None, 0, None)]


def test_overrides_supply_ids_none_and_report_stale():
    r = make_resolver([("zone", "Nowhere", [5], "x"), ("subzone", "Gone", [], "no row"),
                       ("skill", "Typo", [356], "typo"), ("zone", "Unused", [9], "stale")])
    cg.set_cond_resolver(r)
    assert rows('zone("Nowhere")') == [(0, "area_zone", 5, None, None, None, 0, None)]
    assert rows('subzone("Gone")')[0][1] == "unparsed"      # `none`: stays unparsed on purpose
    assert rows('hasprof("Typo",1)')[0][:3] == (0, "skill", 356)
    assert not r.missing
    assert [row[1] for row in r.stale()] == ["Unused"]


def test_override_file_format(tmp_path):
    f = tmp_path / "o.tsv"
    f.write_text("# c\nzone\tOrgrimmar\t1637\twhy\nsubzone\tX\tnone\tno row\nsubzone\tY\t1,2\tz\n")
    assert cg.load_name_overrides(str(f)) == [("zone", "Orgrimmar", [1637], "why"), ("subzone", "X", [], "no row"),
                                              ("subzone", "Y", [1, 2], "z")]
    f.write_text("zone\tOrgrimmar\tabc\twhy\n")
    with pytest.raises(SystemExit):
        cg.load_name_overrides(str(f))


def test_repo_override_file_parses():
    assert cg.load_name_overrides()


def test_no_resolver_leaves_names_unparsed():
    cg.set_cond_resolver(None)
    for t in ('zone("Stormwind City")', "rep('The Aldor') >= Neutral", "Frost", 'skill("Fishing") >= 1'):
        assert rows(t)[0][1] == "unparsed"
    assert rows("walking") == [(0, "walking", None, None, None, None, 0, None)]


# --- default / ditto / sticky -----------------------------------------------------------------------

STEP = """step
accept A##1 |q 1 |only if Horde
accept B##2 |q 2 |only if haveq(5) or completedq(6)
accept C##3 |q 3 |only if default
"""


def conds_by_quest(body):
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, body)
    return {r["quest_id"]: r["conditions"] for r in recs}


def shape(conds):
    return [(c["role"], c["alt"], c["kind"], c["arg1"], c["negate"]) for c in conds]


def test_default_is_not_of_every_sibling_condition():
    got = conds_by_quest(STEP)
    # not (Horde) and not (haveq(5) or completedq(6)): ONE alt of three negated tests
    assert shape(got[3]) == [("only", 0, "faction", 1, 1), ("only", 0, "quest_active", 5, 1),
                             ("only", 0, "quest_completed", 6, 1)]
    assert shape(got[1]) == [("only", 0, "faction", 1, 0)]


def test_default_with_no_conditioned_sibling_has_no_rows():
    assert conds_by_quest("step\naccept A##1 |q 1\naccept C##3 |q 3 |only if default\n")[3] == []


def test_default_too_wide_is_one_unparsed_row_and_counted():
    sib = "\n".join(f"accept S{i}##{i} |q {i} |only if haveq({i}) and completedq({i}) or readyq({i})"
                    for i in range(1, 10))
    body = "step\n" + sib + "\naccept D##99 |q 99 |only if default\n"
    got = conds_by_quest(body)[99]
    assert [(c["kind"], c["raw"]) for c in got] == [("unparsed", "default")]
    assert cg.DEFAULT_OVER_CAP["default"] == 1


def test_ditto_copies_the_goal_above_and_chains():
    body = """step
talk A##1 |q 1 |only if Horde
talk B##2 |q 2 |only if ditto
talk C##3 |q 3 |only if ditto
talk D##4 |q 4
"""
    got = conds_by_quest(body)
    for q in (1, 2, 3):
        assert shape(got[q]) == [("only", 0, "faction", 1, 0)]
    assert got[4] == []


def test_ditto_sees_a_dropped_line_and_skips_non_goal_lines():
    body = """step
Walk to the gate |only if Alliance
|tip hello
talk B##2 |q 2 |only if ditto
"""
    # line 1 is a prose objective dropped from the records, `|tip` is not a goal
    assert shape(conds_by_quest(body)[2]) == [("only", 0, "faction", 0, 0)]


def test_ditto_with_nothing_above_stays_unparsed():
    got = conds_by_quest("step\ntalk B##2 |q 2 |only if ditto\n")[2]
    assert [(c["kind"], c["raw"]) for c in got] == [("unparsed", "ditto")]


def test_ditto_of_an_unconditioned_goal_is_unconditioned():
    assert conds_by_quest("step\ntalk A##1 |q 1\ntalk B##2 |q 2 |only if ditto\n")[2] == []


def test_pipe_only_if_line_gates_the_step():
    # Zygor writes the step gate as `|only if X` on its own line (Parser.lua:2335-2343, chunkcount==1)
    body = "step\ntalk A##1 |q 1\ntalk B##2 |q 2 |only if Horde\n|only if Alliance\nstep\ntalk C##3 |q 3\n"
    got = conds_by_quest(body)
    assert shape(got[1]) == [("only", 0, "faction", 0, 0)]
    assert shape(got[2]) == [("only", 0, "faction", 0, 0), ("only", 0, "faction", 1, 0)]
    assert got[3] == []


def test_sticky_flag_inline_and_block():
    body = "step\ntalk A##1 |q 1 |sticky saved\ntalk B##2 |q 2\nstep\ntalk C##3 |q 3 |sticky\n" \
           "talk D##4 |q 4 |sticky only\nstep\n|sticky\ntalk E##5 |q 5\ntalk F##6 |q 6\nstep\nstickystart \"x\"\ntalk G##7 |q 7\n"
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, body)
    assert {r["quest_id"]: r["sticky"] for r in recs} == {1: 1, 2: 0, 3: 1, 4: 1, 5: 1, 6: 1, 7: 0}
    assert all(not c["kind"] == "unparsed" for r in recs for c in r["conditions"])


def test_sql_carries_sticky_and_arg3_but_dungeon_rows_do_not():
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"},
                                "step\ntalk A##1 |q 1 |sticky saved |complete countremains(7,2) <= 3\n")
    lines = list(cg.routes_sql_lines(recs, {}, [], []))
    step = [l for l in lines if l.startswith("INSERT INTO bot_guide_step ")][0]
    assert ",map_id,area_id,loc_source,sticky,loc_uimap,notravel,travelcfg,only_cond,complete_cond,future,ding_level,respawn_s,bound,sticky_orders,event_trigger,event_trigger_id,event_hold_ms,event_hold_src,event_end,event_ref,spell_id) VALUES" in step
    cid = recs[0]["complete_cond"]
    assert cid and step.rstrip().endswith(",NULL,NULL,NULL,1,NULL,0,NULL,NULL,%d,0,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);" % cid)
    assert ("INSERT INTO bot_condition (owner,cond_id,alt,kind,arg1,arg2,arg3,op,negate,raw) "
            "VALUES ('guide',%d,0,'objective_remaining',7,2,3,'<=',0,NULL);\n" % cid) in lines
    d = {"source": "zygor", "guide": "Dungeon Guides\\D", "order": 0, "action": "kill", "instance_map": 90}
    ins = [l for l in cg.routes_sql_lines([d], {}, [], []) if l.startswith("INSERT INTO bot_guide_step ")][0]
    assert "sticky" not in ins


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
