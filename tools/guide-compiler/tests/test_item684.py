#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 684 offline tests: Zygor `fpath` lines compile to their own `fpath` step, in order.

Run: `uv run --script tools/guide-compiler/tests/test_item684.py`. No DB, no client, no model call.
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

GUIDE = """step
talk Thorgrum Borrelson##1572
fpath Thelsamar |goto Loch Modan/0 33.9,50.9
step
fpath Lunarfall Garrison
step
accept Bob##100 |q 55 |goto Elwynn Forest 40,40
"""


def test_fpath_is_its_own_step_after_the_flight_master():
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    got = [(r["order"], r["action"], r.get("npc_id"), r.get("fpath_name")) for r in recs]
    assert got == [(0, "talk", 1572, None), (0, "fpath", None, "Thelsamar"),
                   (1, "fpath", None, "Lunarfall Garrison"), (2, "accept", None, None)]
    assert recs[1]["coords"]["x"] == 33.9


def test_fpath_without_a_point_is_kept():
    # an `objective` with no quest/target/point is dropped; an fpath line still names the node
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    assert [r for r in recs if r["order"] == 1][0]["coords"] is None


def test_fpath_reaches_the_sql():
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    lines = [l for l in cg.routes_sql_lines(recs, {}, [], []) if l.startswith("INSERT INTO bot_guide_step ")]
    assert sum("'fpath'" in l for l in lines) == 2


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
