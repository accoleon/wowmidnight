#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 616 offline tests: NEXT_OVERRIDES gives the Demon Hunter starter a `bot_guide_next` row.

Run: `uv run --script tools/guide-compiler/tests/test_item616_next_override.py`. No DB, no client.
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

P = "Leveling Guides\\Starter Guides\\"
DH, CHROMIE = P + "Demon Hunter Starter", P + "Chromie Time"


def next_rows(records):
    return [l for l in cg.next_sql_lines(records)]


def test_dh_starter_without_next_gets_chromie_time():
    rows = next_rows([{"source": "zygor", "guide": DH, "next": None}])
    assert rows == ["INSERT INTO bot_guide_next (source,guide,next_guide) VALUES (%s,%s,%s);\n"
                    % (cg.sqlq("zygor"), cg.sqlq(DH), cg.sqlq(CHROMIE))]


def test_own_next_wins():
    other = "Leveling Guides\\Classic (1-70)\\Kalimdor\\Darkshore (5-70)"
    assert cg.guide_next({"source": "zygor", "guide": DH, "next": other}) == other


def test_override_is_zygor_only():
    assert cg.guide_next({"source": "rxp", "guide": DH, "next": None}) is None
    assert next_rows([{"source": "rxp", "guide": DH, "next": None}]) == []


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
