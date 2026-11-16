#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1021 offline tests: Zygor's `collect N <name>##<item>` count is carried into `item_count`.

Run: `uv run --script tools/guide-compiler/tests/test_item1021.py`. Fixtures only: no DB, no client, no model call.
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

MELON = """step
collect 8 Melonfruit##48106 |q 14193 |goto Desolace/0 78.6,18.5
"""

NOCOUNT = """step
collect Melonfruit##48106 |q 14193 |goto Desolace/0 78.6,18.5
"""

# Objective 2 of quest 24492 is 49755; the line names 57541 (the item id is swapped, the count stays).
SWAP = """step
collect 4 Ragged Wolf-Hide Cloak##57541 |q 24492/2 |goto Desolace/0 50,50
"""


def parse(body, stats=None):
    return cg.parse_zygor_steps(G, body, None, stats)


def test_collect_count_is_carried():
    st = Counter()
    (r,) = parse(MELON, st)
    assert (r["action"], r["item_id"], r["item_count"]) == ("collect", 48106, 8)
    assert st["item_count_rows"] == 1


def test_collect_without_count_has_none():
    st = Counter()
    (r,) = parse(NOCOUNT, st)
    assert r["item_id"] == 48106 and "item_count" not in r
    assert st["item_count_rows"] == 0
    assert "NULL" in cg.step_insert_sql(1, r, None, None, None, True).rsplit(",", 1)[1]


def test_sql_writes_item_count_only_behind_the_flag():
    (r,) = parse(MELON)
    assert ",item_count" not in cg.step_insert_sql(1, r)
    flagged = cg.step_insert_sql(1, r, None, None, None, True)
    assert flagged.endswith(",8);\n") and ",item_count)" in flagged


def test_swapped_item_keeps_its_count():
    fix = ({24492: [(1, 1111), (1, 49755)]}, {57541: "Ragged Wolf Hide Cloak", 49755: "Ragged Wolf-Hide Cloak"},
           {57541, 49755})
    st = Counter()
    (r,) = cg.parse_zygor_steps(G, SWAP, None, st, collect_fix=fix)
    assert st["collect_item_swapped"] == 1
    assert r["item_id"] == 49755 and r["item_count"] == 4


def test_loot_and_buy_counts():
    assert cg.item_count_slot("buy 3 Flint and Tinder##4471 |q 1") == 3
    assert cg.item_count_slot("loot 2 Thing##5") == 2
    assert cg.item_count_slot("collect Thing##5") is None
    assert cg.item_count_slot("kill 3 Thing##5") is None


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
