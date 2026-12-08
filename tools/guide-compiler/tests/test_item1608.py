#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1608 offline tests: a Zygor step's `'|kill A##id, B##id` continuation line gives its ids to the step's kill rows.

Run: `uv run --script tools/guide-compiler/tests/test_item1608.py`. No DB, no client, no model call.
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


def kills(text):
    stats = Counter()
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, text, None, stats)
    return [(r["npc_id"], r.get("npc_ids")) for r in recs if r["action"] == "kill"], stats


def test_continuation_after_idless_kill_row():
    rows, stats = kills("""step
Kill enemies around this area
use Elemental Focus##192479
|tip Use it next to their corpses.
Recover the Primal Energies |q 65958/1 |goto The Azure Span/0 75.49,38.27
'|kill Primal Lava Elemental##186438, Primalist Worshipper##186759
""")
    assert (186438, [186438, 186759]) in rows
    assert stats["kill_continuation_ids"] >= 1


def test_continuation_before_kill_row_and_single_id():
    rows, _ = kills("""step
'|kill Black Dragonspawn##12345
kill Black Dragonspawn in this area. |q 111/1 |goto Westfall/0 50,50
""")
    assert rows == [(12345, None)]


def test_only_idless_rows_take_ids():
    rows, stats = kills("""step
kill General Rik-Rik##55454 |q 5/1 |goto Westfall/0 50,50
Kill the enemies that attack in waves |q 5/2
'|kill Wave Fighter##700, Wave Mage##701
""")
    assert rows == [(55454, None), (700, [700, 701])]
    assert stats["kill_continuation_ids"] == 1


def test_all_rows_named_appends_to_nearest_before():
    rows, _ = kills("""step
kill 6 Mawsworn Harbinger##165983 |q 59754/2 |goto Maldraxxus/0 50,50
'|kill Mawsworn Harbinger##177071
""")
    assert rows == [(165983, [165983, 177071])]


def test_no_kill_row_unchanged():
    rows, stats = kills("""step
talk Someone##100 |goto Westfall/0 50,50
'|kill Thing##200
""")
    assert rows == []
    assert stats["kill_continuation_ids"] == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"] + sys.argv[1:]))
