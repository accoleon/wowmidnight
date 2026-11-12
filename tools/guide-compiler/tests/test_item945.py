#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 945 offline tests: a leveling arrival row whose own `|goto` carries `< N` stores N as `arrive_radius`
(`|c` and `|noway` lines kept; an unresolved interaction line, a row with an objective index, an npc, an
object or an item, and a dungeon row get none).

Run: `uv run --script tools/guide-compiler/tests/test_item945.py`. No DB, no client, no model call.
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


def compile_lines(*lines):
    body = "step\n" + "\n".join(lines) + "\n"
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, body, None, None)
    cg.assign_arrive_radius(recs)
    return recs


def test_the_goto_regex_with_and_without_a_radius():
    a = cg.ZYP_GOTO_RE.search("Arrive at X |goto Zone/0 31.5,44.2 < 20 |noway |c")
    assert (a.group(1), a.group(2), a.group(3), a.group(4)) == ("Zone/0", "31.5", "44.2", "20")
    b = cg.ZYP_GOTO_RE.search("Go |goto Zone/0 31.5,44.2 |c")
    assert (b.group(2), b.group(3), b.group(4)) == ("31.5", "44.2", None)
    assert cg.ZYP_GOTO_RE.search("x |goto Zone 1,2<7.5").group(4) == "7.5"
    assert cg.parse_zygor_goto("Arrive |goto Zone/0 31.5,44.2 < 20") == cg.parse_zygor_goto("Arrive |goto Zone/0 31.5,44.2")


def test_a_c_line_keeps_the_radius():
    (r,) = compile_lines("Arrive at Death's Breach |goto Zone/0 31.5,44.2 < 20 |noway |c")
    assert r["arrive_radius"] == 20
    (r,) = compile_lines("Go to the gate |goto Zone/0 31.5,44.2 < 12.5 |c")
    assert r["arrive_radius"] == 12.5


def test_a_noway_line_keeps_the_radius():
    (r,) = compile_lines("Ride the boat to Darkshore |goto Zone/0 31.5,44.2 < 15 |noway")
    assert r["arrive_radius"] == 15 and r["no_walk"] == 1


def test_an_arrival_line_without_a_radius_gets_none():
    (r,) = compile_lines("Go to the gate |goto Zone/0 31.5,44.2 |c")
    assert r.get("arrive_radius") is None


def test_an_unresolved_click_is_excluded():
    (r,) = compile_lines("click the Strange Lever |goto Zone/0 31.5,44.2 < 10")
    assert r["action"] == "objective" and r.get("arrive_radius") is None
    assert cg.arrive_radius_class(r) == ("interaction_excluded", 10.0)


def test_an_other_arrival_row_is_kept_and_classed():
    (r,) = compile_lines("Run up the hill |goto Zone/0 31.5,44.2 < 30")
    assert r["arrive_radius"] == 30
    assert cg.arrive_radius_class(r) == ("other", 30.0)


def test_rows_with_an_objective_index_npc_or_item_get_none():
    base = {"action": "objective", "raw": "Go |goto Zone/0 1,2 < 20", "objective_index": None}
    assert cg.arrive_radius_class(base) == ("other", 20.0)
    assert cg.arrive_radius_class(dict(base, objective_index=1)) is None
    assert cg.arrive_radius_class(dict(base, npc_id=5)) is None
    assert cg.arrive_radius_class(dict(base, gameobject_id=5)) is None
    assert cg.arrive_radius_class(dict(base, item_id=5)) is None
    assert cg.arrive_radius_class(dict(base, action="kill")) is None
    (r,) = compile_lines("kill Boar##123 |q 5/1 |goto Zone/0 31.5,44.2 < 20")
    assert r.get("arrive_radius") is None


def test_a_dungeon_row_is_untouched():
    r = {"action": "objective", "raw": "Go |goto Zone/1 1,2 < 20 |c", "instance_map": 36}
    assert cg.arrive_radius_class(r) is None
    recs = [dict(r, arrive_radius=7.0, guide="D", order=1)]
    cg.assign_arrive_radius(recs)
    assert recs[0]["arrive_radius"] == 7.0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
