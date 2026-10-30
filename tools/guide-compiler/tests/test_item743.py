#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 743 offline tests: a guide's `condition_valid` compiles (raceclass call forms, fractional level)."""

import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)


def rows(text):
    return [(r["alt"], r["kind"], r["arg1"], r["arg2"], r["op"]) for r in cg.parse_condition(text)]


def test_raceclass_race_and_class_calls():
    assert rows("raceclass('Human')") == [(0, "race", 1, None, None)]
    assert rows("raceclass('DeathKnight')") == [(0, "class", 6, None, None)]


def test_raceclass_table_form():
    got = rows("raceclass{'pandaren','voidelf'}")
    assert [(k, a) for _alt, k, a, _b, _o in got] == [("race", 24), ("race", 25), ("race", 26), ("race", 29)]
    assert {alt for alt, *_ in got} == {0, 1, 2, 3}


def test_fractional_level_is_whole_level():
    assert rows("raceclass('Human') and level < 10.50") == [(0, "race", 1, None, None), (0, "level", None, 10, "<=")]


def test_voidstorm_expression():
    got = rows("return (level >= 83 and completedq(86522)) or achieved(42045)")
    assert got == [(0, "level", None, 83, ">="), (0, "quest_completed", 86522, None, None),
                   (1, "achievement", 42045, None, None)]


def test_meta_regex_reads_condition_valid():
    meta = 'condition_valid=function() return (level >= 83 and completedq(86522)) or achieved(42045) end,\ncondition_valid_msg="x",\n'
    assert cg.ZYP_META_VALID_RE.search(meta).group(1).strip().startswith("return (level >= 83")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
