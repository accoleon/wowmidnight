#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 890 offline tests: a Zygor quest `buy <item>##<id> |q Q/N` line compiles to a `buy` step at the block's vendor.

Run: `uv run --script tools/guide-compiler/tests/test_item890.py`. No DB, no client, no model call.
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
accept Beer Basted Boar Ribs##384 |goto Dun Morogh/0 53.93,50.68
step
talk Innkeeper Belm##1247
|tip Inside the building.
buy Rhapsody Malt##2894 |q 384/2 |goto Dun Morogh/0 54.49,50.84
step
talk Innkeeper Belm##1247
buy 5 Some Item##159 |goto Dun Morogh/0 54.49,50.84
step
talk Bartender##250495
Buy a Round |q 86903/2 |goto Arcantina/0 62.72,67.02
step
buy 1 Unstable Flask of the Beast##32598 |q 11030/1 |goto Blade's Edge Mountains/0 62.6,40.2
"""


def rows():
    return [(r["order"], r["action"], r["quest_id"], r["objective_index"], r["npc_id"], r["item_id"])
            for r in cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)]


def test_quest_buy_is_a_buy_step_at_the_block_vendor_and_the_vendor_talk_is_dropped():
    assert [r for r in rows() if r[0] == 1] == [(1, "buy", 384, 2, 1247, 2894)]


def test_buy_without_a_quest_objective_compiles_as_before():
    assert [r for r in rows() if r[0] == 2] == [(2, "talk", None, None, 1247, None),
                                               (2, "objective", None, None, None, 159)]


def test_prose_buy_without_an_item_stays_bound_to_the_talk():
    assert [r for r in rows() if r[0] == 3] == [(3, "talk", 86903, 2, 250495, None)]


def test_buy_with_no_talk_in_the_block_has_no_vendor():
    assert [r for r in rows() if r[0] == 4] == [(4, "buy", 11030, 1, None, 32598)]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
