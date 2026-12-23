#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Offline tests: Zygor's `|q Q/N |count K` completes a row at progress K, not at the full objective.

Run: `uv run --script tools/guide-compiler/tests/test_item1103.py`. No DB, no client, no model call.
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
WEAPONS = "".join("""step
click Weapon Object %d##%d
Collect the Weapon |q 86848/1 |goto Isle of Quel Danas (Intro)/0 44.80,24.20 |count %d hidden
""" % (k, 1000 + k, k) for k in range(1, 8))


def compiled(body, amounts):
    recs = cg.parse_zygor_steps(G, body, None, Counter())
    stats = Counter()
    cg.apply_objective_counts(recs, amounts, stats)
    return recs, stats


def complete(rec):
    return sorted((c["alt"], c["kind"], c["arg1"], c["arg2"], c["arg3"], c["op"])
                  for c in rec["conditions"] if c["role"] == "complete")


def full(q, n):
    return [(0, "objective_remaining", q, n, 0, "==")]


def test_the_lights_arsenal_block_is_done_at_each_count():
    recs, stats = compiled(WEAPONS, {86848: [7]})
    bound = [r for r in recs if r.get("bound")]
    assert len(bound) == 7
    assert [complete(r) for r in bound] == [
        [(0, "objective_remaining", 86848, 1, left, "<=" if left else "==")] for left in (6, 5, 4, 3, 2, 1, 0)]
    assert (stats["count_rows"], stats["count_full_rows"], stats["count_no_objective_rows"]) == (6, 1, 0)
    assert all("count_goals" not in r for r in recs)


def test_amounts_reader_skips_hidden_objectives(monkeypatch):
    rows = [["9", "5", "8", "0"], ["9", "7", "0", "0"], ["9", "3", "64", "2"]]
    monkeypatch.setattr(cg, "_db_rows", lambda db, sql, width: rows)
    assert cg.load_objective_amounts("db", [9]) == {9: [7, 3]}
    monkeypatch.setattr(cg, "_db_rows", lambda db, sql, width: None)
    assert cg.load_objective_amounts("db", [9]) is None


def test_a_progress_bar_count_is_a_percent_of_the_bar(monkeypatch):
    rows = [["9", "4", "0", "0"], ["9", "1", "28", "0"], ["9", "1", "0", "15"], ["9", "7", "92", "2"]]
    monkeypatch.setattr(cg, "_db_rows", lambda db, sql, width: rows)
    amounts = cg.load_objective_amounts("db", [9])
    assert amounts == {9: [4, 100]}
    body = "".join("step\nclick Clue %d##%d\nFind the Clue |q 9/2 |goto Elwynn Forest/0 40,41 |count %d hidden\n"
                   % (k, 1000 + k, k) for k in (15, 90, 100))
    recs, stats = compiled(body, amounts)
    assert [complete(r) for r in recs if r.get("bound")] == [
        [(0, "objective_remaining", 9, 2, left, "<=" if left else "==")] for left in (85, 10, 0)]
    assert (stats["count_rows"], stats["count_full_rows"]) == (2, 1)


def test_non_bound_count_row_gets_a_count_complete():
    recs, stats = compiled("""step
kill Wolf##123 |q 100/1 |goto Elwynn Forest/0 40,41 |count 3
""", {100: [10]})
    assert complete(recs[0]) == [(0, "objective_remaining", 100, 1, 7, "<=")]
    assert stats["count_rows"] == 1


def test_non_bound_count_is_an_alternative_of_its_own_complete():
    recs, _ = compiled("""step
kill Wolf##123 |q 100/1 |goto Elwynn Forest/0 40,41 |count 3 |complete itemcount(5) >= 1
""", {100: [10]})
    got = complete(recs[0])
    assert (1, "objective_remaining", 100, 1, 7, "<=") in got
    assert {a for a, *_ in got} == {0, 1}


def test_count_at_or_over_the_amount_is_remaining_zero():
    recs, stats = compiled("""step
kill Wolf##123 |q 100/1 |goto Elwynn Forest/0 40,41 |count 12
""", {100: [10]})
    assert complete(recs[0]) == full(100, 1)
    assert (stats["count_rows"], stats["count_full_rows"]) == (0, 1)


def test_no_objective_row_keeps_the_old_condition_and_is_counted():
    recs, stats = compiled(WEAPONS, {})
    assert all(complete(r) == full(86848, 1) for r in recs if r.get("bound"))
    assert stats["count_no_objective_rows"] == 7
    recs, stats = compiled(WEAPONS.replace("86848/1", "86848/2"), {86848: [7]})
    assert stats["count_no_objective_rows"] == 7


def test_no_db_leaves_conditions_and_drops_the_field():
    recs, stats = compiled(WEAPONS, None)
    assert all(complete(r) == full(86848, 1) for r in recs if r.get("bound"))
    assert all("count_goals" not in r for r in recs)
    assert sum(stats.values()) == 0


def test_a_row_without_count_is_untouched():
    recs, stats = compiled("""step
kill Wolf##123 |q 100/1 |goto Elwynn Forest/0 40,41
""", {100: [10]})
    assert complete(recs[0]) == []
    assert sum(stats.values()) == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"] + sys.argv[1:]))
