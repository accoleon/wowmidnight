#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Offline tests: a Zygor collect line naming its objective's item under a wrong id takes the objective's item.

Run: `uv run --script tools/guide-compiler/tests/test_item901.py`. No DB, no DB2: the fix data is built here.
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

ITEM, MONSTER = 1, 0
OBJECTIVES = {
    24492: [(ITEM, 49754), (ITEM, 49755), (ITEM, 49756)],        # Pack Your Bags: flagon, cloak, boar meat
    86: [(ITEM, 60401)],                                          # Tender Boar Meat, cooked from Chunk of Boar Meat
    12456: [(ITEM, 37880)],
    500: [(MONSTER, 1234), (ITEM, 600)],
}
NAMES = {
    49754: "Coldridge Beer Flagon", 49755: "Ragged Wolf-Hide Cloak", 49756: "Leftover Boar Meat",
    57541: "Ragged Wolf Hide Cloak", 60401: "Tender Boar Meat", 769: "Chunk of Boar Meat",
    37880: "The Plume of Alystros", 600: "Thing", 601: "Thing",
}
FIX = (OBJECTIVES, NAMES, set(NAMES))


@pytest.mark.parametrize("item,quest,objective,want", [
    # the Dwarf Starter line: same name, wrong id -> the objective's item
    (57541, 24492, 2, (49755, "same_name")),
    # the right id stays
    (49755, 24492, 2, (49755, None)),
    # another ITEM objective of the quest under the wrong index stays (Zygor's index, not its item, is off)
    (49754, 24492, 2, (49754, None)),
    # a differently named source item stays (item 706's source-item collects)
    (769, 86, 1, (769, None)),
    # an id that is no item at all (12456 is the quest id) -> the objective's item
    (12456, 12456, 1, (37880, "not_an_item")),
    # the objective is not an ITEM objective
    (601, 500, 1, (601, None)),
    # the index is past the quest's objectives, or the quest is unknown
    (57541, 24492, 4, (57541, None)),
    (57541, 99999, 1, (57541, None)),
])
def test_collect_objective_item(item, quest, objective, want):
    assert cg.collect_objective_item(item, quest, objective, FIX) == want


def test_no_fix_data_keeps_the_line():
    assert cg.collect_objective_item(57541, 24492, 2, None) == (57541, None)


def test_fix_collect_line_rewrites_only_the_item_id():
    stats = Counter()
    line = "collect Ragged Wolf-Hide Cloak##57541 |q 24492/2 | goto Coldridge Valley/0 62.21,23.98"
    assert cg.fix_collect_line(line, FIX, stats) == \
        "collect Ragged Wolf-Hide Cloak##49755 |q 24492/2 | goto Coldridge Valley/0 62.21,23.98"
    assert stats["collect_item_swapped"] == 1
    # a click line, a source-item collect and a line with no |q are untouched
    for s in ("click Wolf-Hide Cloaks##201705", "collect Chunk of Boar Meat##769 |q 86/1",
              "collect Ragged Wolf-Hide Cloak##57541"):
        assert cg.fix_collect_line(s, FIX, stats) == s


BODY = """step
click Wolf-Hide Cloaks##201705
collect Ragged Wolf-Hide Cloak##57541 |q 24492/2 |goto Coldridge Valley/0 62.21,23.98
"""


def _rows(collect_fix):
    guide = {"source": "zygor", "guide": "Leveling Guides\\\\Starter Guides\\\\Dwarf Starter", "faction": "Alliance"}
    go_index = ({201705}, {"wolfhide cloak": {201705}}, {201705: "Wolf-Hide Cloaks"}, {}, {201705})
    return cg.parse_zygor_steps(guide, BODY, go_index, Counter(), None, {201705: {49755}}, collect_fix)


def test_chest_click_pairs_with_the_corrected_item():
    rows = _rows(FIX)
    click = next(r for r in rows if r.get("action") == "click")
    collect = next(r for r in rows if r.get("action") == "collect")
    assert collect["item_id"] == 49755
    assert collect["raw"].startswith("collect Ragged Wolf-Hide Cloak##57541 ")   # Zygor's own line
    assert not click.get("bound") and click.get("quest_id") == 24492 and click.get("objective_index") == 2


def test_without_the_fix_the_click_stays_bound():
    rows = _rows(None)
    click = next(r for r in rows if r.get("action") == "click")
    collect = next(r for r in rows if r.get("action") == "collect")
    assert collect["item_id"] == 57541 and click.get("bound")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
