#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1059 offline tests: Zygor's `|walk` goal option compiles to `force_walk` (the INSERT column follows
`no_walk`); a line without it gets 0; a leveling `< N` radius lands in `arrive_radius`.

Run: `uv run --script tools/guide-compiler/tests/test_item1059.py`. No DB, no client, no model call.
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

G = {"source": "zygor", "guide": "G\\One"}
BODY = """step
Enter the tower |goto Westfall/0 69.96,74.06 < 10 |walk
step
Go to the barn |goto Westfall/0 60.1,50.2 < 8
step
Leave the tower |goto Westfall/0 69.96,74.06 < 10 |walk
"""


def compile_body(body):
    recs = cg.parse_zygor_steps(G, body, None, None)
    cg.assign_arrive_radius(recs)
    return recs


def split_top(text):
    out, cur, quoted = [], "", False
    for ch in text:
        if ch == "'":
            quoted = not quoted
        if ch == "," and not quoted:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def test_walk_goto_line_sets_force_walk():
    assert [r["force_walk"] for r in compile_body(BODY)] == [1, 0, 1]


def test_line_without_walk_is_zero_and_other_words_do_not_match():
    (r,) = compile_body("step\nWalk to the gate |goto Zone/0 31.5,44.2\n")
    assert r["force_walk"] == 0
    assert cg.ZYP_WALK_RE.search("x |walkthrough") is None


def test_leveling_radius_kept():
    assert [r["arrive_radius"] for r in compile_body(BODY)] == [10, 8, 10]


def test_insert_column_follows_no_walk():
    (r,) = compile_body("step\nEnter the tower |goto Zone/0 31.5,44.2 < 10 |walk\n")
    sql = cg.step_insert_sql(1, r)
    cols = sql.split("(")[1].split(")")[0].split(",")
    assert cols[cols.index("no_walk") + 1] == "force_walk"
    vals = split_top(sql.split("VALUES (")[1].rstrip().rstrip(";").rstrip(")"))
    assert len(vals) == len(cols)
    assert vals[cols.index("force_walk")] == "1"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
