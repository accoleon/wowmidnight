#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 791 offline tests: one (guide, faction) route holds each Zygor step once.

A leveling title's faction is its file's `UnitFactionGroup` guard; its copies resolve to one route per
faction (a faction copy beats the shared one); same-faction race/class variants merge into one route whose
variants are skipped on entry by their `hideif`; a dungeon title compiles its first copy only. The census
(`route_copy_census`) finds every route the runtime would load with a step in more than one run.

Run: `uv run --script tools/guide-compiler/tests/test_item791.py`. No DB, no client, no model call.
"""

import importlib.util
import os
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

TITLE = "Daily Guides\\\\Argent\\\\Valiant"
KEY = "Daily Guides\\Argent\\Valiant"


def zygor_file(guard, guides):
    head = "local ZygorGuidesViewer=ZygorGuidesViewer\nif not ZygorGuidesViewer then return end\n"
    if guard:
        head += 'if UnitFactionGroup("player")~="%s" then return end\n' % guard
    return head + "".join('ZygorGuidesViewer:RegisterGuide("%s",{\n%s\n},[[\n%s\n]])\n' % g for g in guides)


def parse(text, name="ZygorDailiesAllianceCATA.lua"):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, name)
        with open(path, "w") as fh:
            fh.write(text)
        return list(cg.parse_zygor_file(path))


VARIANT = """step
label "Start"
talk Arcanist Taelis##33625
accept A Valiant Of {city}##{q}
step
turnin A Valiant Of {city}##{q}
|next "Start" |only if not completedq({q})
"""


def variant(races, city, q):
    meta = 'hideif=function() return not raceclass{%s} end,' % ",".join('"%s"' % r for r in races)
    return (TITLE, meta, VARIANT.format(city=city, q=q))


def compile_title(copies):
    recs = []
    for guide, body in cg.resolve_zygor_copies(copies):
        recs += cg.parse_zygor_steps(guide, body)
    return recs


def test_guarded_file_takes_its_guard_faction():
    # The header mentions neither faction, which the old text guess read as `Both`.
    (g, _b), = parse(zygor_file("Alliance", [(TITLE, "", "step\ntalk Taelis##33625\n")]))
    assert g["faction"] == "Alliance" and g["file_faction"] == "Alliance"
    (g, _b), = parse(zygor_file(None, [(TITLE, "", "step\ntalk Taelis##33625\n")]), "ZygorDailiesCommonBFA.lua")
    assert g["faction"] == "Both" and g["file_faction"] is None


def test_shared_copy_is_dropped_when_each_faction_has_its_own():
    a = parse(zygor_file("Alliance", [(TITLE, "", "step\ntalk A##1\n")]))
    n = parse(zygor_file(None, [(TITLE, "", "step\ntalk N##3\n")]), "ZygorDailiesCommonBFA.lua")
    h = parse(zygor_file("Horde", [(TITLE, "", "step\ntalk H##2\n")]), "ZygorDailiesHordeBFA.lua")
    routes = cg.resolve_zygor_copies(a + n + h)
    assert sorted((g["faction"], g["file"]) for g, _b in routes) == [
        ("Alliance", "ZygorDailiesAllianceCATA.lua"), ("Horde", "ZygorDailiesHordeBFA.lua")]


def test_shared_copy_serves_the_faction_without_one():
    a = parse(zygor_file("Alliance", [(TITLE, "", "step\ntalk A##1\n")]))
    n = parse(zygor_file(None, [(TITLE, "", "step\ntalk N##3\n")]), "ZygorDailiesCommonBFA.lua")
    routes = cg.resolve_zygor_copies(a + n)
    assert sorted((g["faction"], g["file"]) for g, _b in routes) == [
        ("Alliance", "ZygorDailiesAllianceCATA.lua"), ("Horde", "ZygorDailiesCommonBFA.lua")]
    assert all(r["faction"] != "Both" for r in compile_title(a + n))


def test_shared_only_title_stays_both():
    n = parse(zygor_file(None, [(TITLE, "", "step\ntalk N##3\n")]), "ZygorDailiesCommonBFA.lua")
    assert [g["faction"] for g, _b in cg.resolve_zygor_copies(n)] == ["Both"]


def test_variants_merge_into_one_route_each_step_once():
    copies = parse(zygor_file("Alliance", [variant(["Human", "Worgen"], "Stormwind", 13593),
                                           variant(["NightElf"], "Darnassus", 13706)]))
    assert len(copies) == 2
    (guide, _body), = cg.resolve_zygor_copies(copies)
    recs = compile_title(copies)
    assert sorted({r["order"] for r in recs}) == [0, 1, 2, 3]
    assert [(r["order"], r["action"], r.get("quest_id")) for r in recs if r["action"] != "talk"] == [
        (0, "accept", 13593), (1, "turnin", 13593), (2, "accept", 13706), (3, "turnin", 13706)]
    assert cg.route_copy_census(recs) == []


def test_variant_entry_jumps_skip_the_variants_a_bot_is_hidden_from():
    copies = parse(zygor_file("Alliance", [variant(["Human", "Worgen"], "Stormwind", 13593),
                                           variant(["NightElf"], "Darnassus", 13706)]))
    recs = compile_title(copies)
    entry = {r["order"]: [j for j in r.get("jumps") or () if j["on_complete"] == 0] for r in recs}
    (j0,), (j2,) = entry[0], entry[2]
    assert j0["target_order"] == 2 and j2["target_order"] == cg.JUMP_END_ORDER
    # The skip test is the hideif itself - one alternative of negated races, never unparsed.
    assert {(c["kind"], c["arg1"], c["negate"]) for c in j0["cond_rows"]} == {("race", 1, 1), ("race", 22, 1)}
    assert {(c["kind"], c["arg1"], c["negate"]) for c in j2["cond_rows"]} == {("race", 4, 1)}
    assert not any(c["kind"] == "unparsed" for r in recs for c in r.get("conditions") or ())
    # The rows keep exactly the conditions each copy compiles to alone.
    alone = cg.parse_zygor_steps(copies[1][0], copies[1][1])
    merged = [r for r in recs if r["order"] >= 2]
    assert [r.get("conditions") for r in merged] == [r.get("conditions") for r in alone]


def test_variant_labels_stay_inside_their_variant():
    copies = parse(zygor_file("Alliance", [variant(["Human"], "Stormwind", 13593),
                                           variant(["NightElf"], "Darnassus", 13706)]))
    recs = compile_title(copies)
    done = {r["order"]: [j for j in r.get("jumps") or () if j["on_complete"] == 1] for r in recs}
    assert [j["target_order"] for j in done[1]] == [0]
    assert [j["target_order"] for j in done[3]] == [2]
    assert done[3][0]["label"] == "Start~variant1"


def test_variants_without_hideif_keep_the_first_copy():
    copies = parse(zygor_file("Alliance", [(TITLE, "", "step\naccept First##1\n"),
                                           (TITLE, "", "step\naccept Second##2\n")]))
    recs = compile_title(copies)
    assert [r.get("quest_id") for r in recs] == [1]


def test_census_finds_the_doubled_routes():
    def rec(fac, order, guide="G"):
        return {"source": "zygor", "guide": guide, "faction": fac, "order": order}
    assert cg.route_copy_census([rec("Alliance", 0), rec("Alliance", 1), rec("Horde", 0)]) == []
    doubled = cg.route_copy_census([rec("Alliance", 0), rec("Alliance", 1), rec("Alliance", 0)])
    assert doubled == [(("zygor", "G", "Alliance"), "step_order(s) in more than one run: 0")]
    mixed = cg.route_copy_census([rec("Both", 0), rec("Both", 1), rec("Horde", 0), rec("Horde", 1)])
    assert mixed[0] == (("zygor", "G", "Both"), "shared rows beside Horde rows")
    assert (("zygor", "G", "Horde"), "step_order(s) in more than one run: 0, 1") in mixed
    dungeon = "Dungeon Guides\\X"
    assert cg.route_copy_census([rec("Both", 0, dungeon), rec("Both", 1, dungeon), rec("Both", 0, dungeon)])


def test_load_order_follows_autoload():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "Autoload.xml"), "w") as fh:
            fh.write('<Script file="Dungeons\\ZygorDungeonAllianceMOP.lua"/>\n'
                     '<Script file="Dungeons\\ZygorDungeonAllianceBFA.lua"/>\n')
        assert cg.zygor_load_order(d) == {"ZygorDungeonAllianceMOP.lua": 0, "ZygorDungeonAllianceBFA.lua": 1}


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"] + sys.argv[1:]))
