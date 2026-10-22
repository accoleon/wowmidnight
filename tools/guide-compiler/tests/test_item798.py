#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 798 offline tests: Zygor's `stickystart "L"` windows reach the rows as `sticky_orders`.

Run: `uv run --script tools/guide-compiler/tests/test_item798.py`. No DB, no client, no model call.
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

# The Westfall shape (Jangolode Mine): the window opens after step 0, covers step 1, and is closed by
# the labelled step 2. A second window is stopped explicitly before step 4.
GUIDE = """step
accept Livin' the Life##26228 |goto Westfall/0 49.65,19.38
stickystart "Kobold_Diggers"
step
Enter the mine |goto Westfall/0 44.54,25.16
use Two-Shoed Lou's Old House##57761
Learn About Livin' the Life |q 26228/1 |goto Westfall/5 65.05,27.09
step
label "Kobold_Diggers"
kill 12 Kobold Digger##1236+ |q 26229/1 |goto Westfall/0 44.67,25.90
stickystart Coyotes
step
accept Bob##100 |q 55 |goto Westfall/0 40,40
stickystop "Coyotes"
step
accept Carl##300 |q 77 |goto Westfall/0 52,52
step
label "Coyotes"
kill Coyote##834+ |q 26230/1 |goto Westfall/0 50.4,21.1
"""


def parse():
    stats = Counter()
    return cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE, stats=stats), stats


def by_order(recs):
    out = {}
    for r in recs:
        out.setdefault(r["order"], set()).add(r.get("sticky_orders"))
    return out


def test_window_names_the_labelled_later_step():
    recs, stats = parse()
    orders = by_order(recs)
    assert orders[0] == {None}                 # opened after its last line
    assert orders[1] == {"2"}                  # every row of the covered step
    assert orders[2] == {None}                 # the labelled step closes its own window


def test_unquoted_label_and_stickystop():
    recs, _ = parse()
    orders = by_order(recs)
    assert orders[3] == {"5"}                  # `stickystart Coyotes` (unquoted) covers step 3
    assert orders[4] == {None}                 # `stickystop "Coyotes"` ended it
    assert orders[5] == {None}


def test_counted_steps():
    _, stats = parse()
    assert stats["sticky_window_steps"] == 2


def test_cave_floor_goal_is_notravel():
    # UiMap 54 Jangolode Mine is Type 5 (Micro); 52 Westfall is a zone. A goal located on the cave floor
    # gets the `|notravel` Zygor leaves out; one on the zone map keeps its own flag.
    index = {"type_by_id": {52: 3, 54: 5}}
    recs = [{"guide": "G", "source": "zygor", "order": 0, "action": "use", "raw": "use x",
             "coords": {"frame": "zone", "zone": "Westfall", "map_hint": 5, "x": 65.05, "y": 27.09}, "notravel": 0},
            {"guide": "G", "source": "zygor", "order": 0, "action": "objective", "raw": "Enter the mine",
             "coords": {"frame": "zone", "zone": "Westfall", "map_hint": 0, "x": 44.54, "y": 25.16}, "notravel": 0}]
    ui_of = {5: 54, 0: 52}
    cg.resolve_zone = lambda zone, floor, guide, librover, overrides, used=None: (ui_of[floor], "zone")
    cg.uimap_world = lambda uimap_index, ui, x, y, map_id=None: (0, 1.0, 2.0)
    cg.uimap_area = lambda uimap_index, ui, map_id: 40
    counts, _, _ = cg.locate_records(recs, index, None, ())
    assert [r["notravel"] for r in recs] == [1, 0]
    assert counts["micro_notravel"] == 1


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
