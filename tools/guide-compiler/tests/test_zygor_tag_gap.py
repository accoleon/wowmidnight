#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Offline test: a blank between the bar and a Zygor tag's word (`| q 83338/1`) does not hide the tag.

Run: `uv run --script tools/guide-compiler/tests/test_zygor_tag_gap.py`. No DB, no client, no model call.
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
KEYS = ("action", "quest_id", "objective_index", "npc_id", "gossip_option_id", "coord_map", "x", "y")


def rows(body):
    return [{k: r.get(k) for k in KEYS} for r in cg.parse_zygor_steps(G, body, None, Counter())]


@pytest.mark.parametrize("gap", [" ", "  ", "\t"])
def test_gap_reads_as_no_gap(gap):
    body = ("step\nkill Captain Ripsnarl##226298 |q 83338/1 |goto Isle of Dorn/0 44.80,24.20\n"
            "step\ntalk Magni##213624\nTell him _\"Ready.\"_ |gossip 120882 |q 78715/1 |goto Isle of Dorn/0 41.00,20.00\n")
    want = rows(body)
    assert want[0]["quest_id"] == 83338 and want[0]["objective_index"] == 1
    assert rows(body.replace("|", "|" + gap)) == want


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
