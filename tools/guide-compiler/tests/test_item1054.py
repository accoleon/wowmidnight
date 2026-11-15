#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1054 offline tests: a `use <item>` row takes the `|havebuff` aura (and quest) of its own Zygor step.

Run: `uv run --script tools/guide-compiler/tests/test_item1054.py`. Fixtures only: no DB, no client, no model call.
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

G = {"source": "zygor", "guide": "G\\One"}

PAIR = """step
Enter the tower |goto Westfall/0 69.96,74.06 < 10 |walk
use the Potion of Shrouding##58112
|tip Use it inside the tower.
Become Invisible |havebuff Potion of Shrouding##79528 |goto Westfall/0 70.5,74.5 |q 26290
"""

OR = """step
use the Disguise Kit##11111
Become Disguised |havebuff Disguise A##5001 |or |q 777
Become Disguised |havebuff Disguise B##5002 |or |q 777
"""

NO_BUFF = """step
use the Potion of Shrouding##58112
|tip Use it.
"""

OTHER_STEP = """step
use the Potion of Shrouding##58112
step
Become Invisible |havebuff Potion of Shrouding##79528 |goto Westfall/0 70.5,74.5 |q 26290
"""


def parse(body, stats=None):
    return cg.parse_zygor_steps(G, body, None, stats)


def complete_rows(r):
    return [(c["kind"], c["arg1"], c["alt"]) for c in r["conditions"] if c["role"] == "complete"]


def use_row(recs):
    (r,) = [r for r in recs if r["action"] == "use"]
    return r


def test_single_pair_links_aura_and_quest():
    st = Counter()
    u = use_row(parse(PAIR, st))
    assert u["item_id"] == 58112 and u["quest_id"] == 26290
    assert complete_rows(u) == [("aura", 79528, 0)]
    assert st["use_havebuff_linked"] == 1


def test_or_variants_are_alternatives():
    st = Counter()
    u = use_row(parse(OR, st))
    assert u["quest_id"] == 777
    assert sorted(complete_rows(u)) == [("aura", 5001, 0), ("aura", 5002, 1)]
    assert st["use_havebuff_linked"] == 1


def test_use_without_havebuff_is_unchanged():
    st = Counter()
    u = use_row(parse(NO_BUFF, st))
    assert u["quest_id"] is None and complete_rows(u) == []
    assert st["use_havebuff_linked"] == 0


def test_havebuff_in_another_step_is_not_linked():
    st = Counter()
    u = use_row(parse(OTHER_STEP, st))
    assert u["quest_id"] is None and complete_rows(u) == []
    assert st["use_havebuff_linked"] == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
