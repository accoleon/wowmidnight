#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 757 offline tests: Zygor `home` lines compile to their own `home` step, bound to the block's innkeeper.

Run: `uv run --script tools/guide-compiler/tests/test_item757.py`. No DB, no client, no model call.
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
talk Trader Yula##85968
home Highpass |goto Gorgrond/0 53.23,59.79
step
home Beastwatch |q 35416 |future |goto Gorgrond/0 45.98,69.72
step
accept Bob##100 |q 55 |goto Elwynn Forest 40,40
"""


def test_home_is_its_own_step_bound_to_the_block_innkeeper():
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    got = [(r["order"], r["action"], r.get("npc_id"), r.get("home_name")) for r in recs]
    assert got == [(0, "talk", 85968, None), (0, "home", 85968, "Highpass"),
                   (1, "home", None, "Beastwatch"), (2, "accept", None, None)]
    assert recs[1]["coords"]["x"] == 53.23


def test_innkeeper_does_not_leak_into_the_next_block():
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    assert [r for r in recs if r["action"] == "home"][1]["npc_id"] is None


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
