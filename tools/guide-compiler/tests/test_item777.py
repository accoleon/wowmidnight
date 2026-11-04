#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 777 offline tests: Zygor's `|ding N` / `ding N` level gate compiles to a `ding` step with
`ding_level`, and `#include "<name>", param="v"` is expanded in place before parsing.

Run: `uv run --script tools/guide-compiler/tests/test_item777.py`. No DB, no client, no model call.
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

G = {"source": "zygor", "guide": "G\\Ding", "faction": "Alliance", "level_min": 80, "level_max": 90}

KILL_STEP = """step
kill Void Lurker##12345 |q 900/1 |goto Voidstorm/0 40.00,50.00
"""

GUIDE = """step
Reach Level 86 |ding 86
|tip To start Voidstorm, you need to be level 86+.
step
ding 50
step
Reach level 88 |ding 88 |goto Voidstorm/0 12.30,45.60
step
Reach level 70 |ding 70 |only if completedq(77)
""" + KILL_STEP


def ding_rows(recs):
    return [r for r in recs if r["action"] == "ding"]


def test_ding_lines_become_ding_steps_in_order():
    recs = cg.parse_zygor_steps(G, GUIDE)
    assert [(r["order"], r["action"], r.get("ding_level")) for r in recs] == [
        (0, "ding", 86), (1, "ding", 50), (2, "ding", 88), (3, "ding", 70), (4, "kill", None)]


def test_ding_without_point_is_kept_and_with_goto_carries_it():
    d = ding_rows(cg.parse_zygor_steps(G, GUIDE))
    assert d[0]["coords"] is None and d[1]["coords"] is None
    assert (d[2]["coords"]["x"], d[2]["coords"]["y"]) == (12.30, 45.60)


def test_ding_takes_the_blocks_goto_when_the_line_has_none():
    recs = cg.parse_zygor_steps(G, "step\nReach Level 20 |ding 20\nTravel here |goto Elwynn Forest 40,40\n")
    d = ding_rows(recs)[0]
    assert d["ding_level"] == 20 and d["coords"]["x"] == 40.0


def test_ding_keeps_its_only_if():
    d = ding_rows(cg.parse_zygor_steps(G, GUIDE))
    assert any(c["role"] == "only" for c in d[3]["conditions"])
    assert not any(c["role"] == "only" for c in d[0]["conditions"])


def test_kill_row_is_unchanged_and_sql_ding_level_null():
    alone = cg.parse_zygor_steps(G, KILL_STEP)[0]
    mixed = [r for r in cg.parse_zygor_steps(G, GUIDE) if r["action"] == "kill"][0]
    assert {k: v for k, v in mixed.items() if k != "order"} == {k: v for k, v in alone.items() if k != "order"}
    assert "ding_level" not in mixed
    sql = cg.step_insert_sql(1, mixed)
    assert sql.split("(")[1].split(")")[0].split(",")[-11:] == ["ding_level", "respawn_s", "bound", "sticky_orders", "event_trigger", "event_trigger_id", "event_hold_ms", "event_hold_src", "event_end", "event_ref", "spell_id"]
    assert sql.rstrip().endswith(",NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);")
    ding_sql = cg.step_insert_sql(2, ding_rows(cg.parse_zygor_steps(G, GUIDE))[0])
    assert "'ding'" in ding_sql and ding_sql.rstrip().endswith(",86,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);")


def test_ding_word_in_prose_is_not_a_gate():
    recs = cg.parse_zygor_steps(G, "step\nKeep dinging the bell |goto Elwynn Forest 40,40\n")
    assert [r["action"] for r in recs] == ["objective"]


INCLUDES = {
    "Alliance": {"Garrison_Medium_Building": (
        "\t\t%action% |goto Lunarfall/0 34.20,48.90 |only if ZGV.Garrison_GetBuildingLocation(\"%building%\")==22\n"
        "\t\t%action% |goto Lunarfall/0 34.20,48.90 |only if default\n")},
    None: {"Outer": "\t\t#include \"Inner\"\n", "Inner": "\t\ttalk Inner Npc##42 |goto Elwynn Forest 40,40\n"},
}

INC_GUIDE = """step
#include "Garrison_Medium_Building", action="talk Akanja##87305", building="Inn"
accept Inn Quest##100
step
#include "Outer"
step
#include "No_Such_Include"
turnin Inn Quest##100
"""


def test_include_expands_in_place_with_params_and_only_if():
    cg.INCLUDE_MISSING.clear()
    stats = cg.Counter()
    lines, origins = cg.expand_zygor_includes(INC_GUIDE, INCLUDES, "Alliance", stats)
    recs = cg.parse_zygor_steps(G, "\n".join(lines), stats=stats, origins=origins)
    got = [(r["order"], r["action"], r.get("npc_id"), r.get("include")) for r in recs]
    assert got == [(0, "talk", 87305, "Garrison_Medium_Building"), (0, "talk", 87305, "Garrison_Medium_Building"),
                   (0, "accept", None, None), (1, "talk", 42, "Outer"), (2, "turnin", None, None)]
    assert 'GetBuildingLocation("Inn")==22' in recs[0]["raw"]
    assert any(c["role"] == "only" for c in recs[0]["conditions"])
    assert stats["include_lines_expanded"] == 2 and stats["include_rows"] == 3


def test_undefined_include_is_reported_and_left_as_before():
    cg.INCLUDE_MISSING.clear()
    lines, _ = cg.expand_zygor_includes(INC_GUIDE, INCLUDES, "Alliance")
    assert '#include "No_Such_Include"' in lines
    assert cg.INCLUDE_MISSING == {"No_Such_Include": 1}


def test_faction_include_is_not_visible_to_the_other_faction():
    cg.INCLUDE_MISSING.clear()
    cg.expand_zygor_includes(INC_GUIDE, INCLUDES, "Horde")
    assert cg.INCLUDE_MISSING == {"Garrison_Medium_Building": 1, "No_Such_Include": 1}


def test_include_call_parsing_matches_the_viewer():
    assert cg.zygor_include_call('"A_B", action="talk X\\, Y##1", building="Inn" // c') == (
        "A_B", {"action": "talk X, Y##1", "building": "Inn"})


def test_load_includes_reads_the_faction_guard(tmp_path):
    (tmp_path / "A.lua").write_text('if UnitFactionGroup("player")~="Alliance" then return end\n'
                                    'ZygorGuidesViewer:RegisterInclude("X",[[\n\tding 10\n]])\n')
    (tmp_path / "N.lua").write_text('ZygorGuidesViewer:RegisterInclude("Y",[[\n\tding 20\n]])\n')
    assert cg.load_zygor_includes(str(tmp_path)) == {"Alliance": {"X": "\n\tding 10\n"}, None: {"Y": "\n\tding 20\n"}}


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", *sys.argv[1:]]))
