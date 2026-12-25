"""Offline tests of tools/mplus-ref/strike.py: made-up attacks, no network, no client data.

Run: tools/mplus-ref/tests/selftest.sh
"""
import sys
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import strike as stk  # noqa: E402

Gather, Boss = namedtuple("Gather", "pulls came"), namedtuple("Boss", "first last")
A, B, C = 11, 12, 13


def attacks(*turns):
    """One attack a second: (entry, from, to)."""
    return [stk.Attack(float(t), entry, 1) for entry, a, b in turns for t in range(a, b)]


def kinds(found):
    return [(s.entry, s.seconds, s.attacks, s.of) for s in found]


def test_each_turn_to_a_kind_is_a_step_until_the_next():
    assert kinds(stk.steps(attacks((A, 0, 10), (B, 10, 30)))) == [(A, 10, 10, 10), (B, 19, 20, 20)]


def test_a_short_turn_is_left_out_and_the_kind_goes_on():
    assert kinds(stk.steps(attacks((A, 0, 10), (B, 10, 12), (A, 12, 20), (C, 20, 30)))) == [(A, 20, 18, 20), (C, 9, 10, 10)]


def test_a_long_turn_with_few_attacks_is_left_out():
    slow = attacks((A, 0, 10)) + [stk.Attack(10.0, B, 1), stk.Attack(20.0, B, 1)]
    assert kinds(stk.steps(slow)) == [(A, 20.0, 10, 12)]


def test_too_few_attacks_have_no_order():
    assert stk.steps(attacks((A, 0, 2))) == [] == stk.steps([])


def test_a_stage_ends_at_the_next_stand_or_a_boss_and_none_begins_in_a_boss_fight():
    gathers = [Gather([1, 2], 40.0), Gather([3], 130.0), Gather([4], 300.0)]
    found = stk.stages(gathers, [Boss(250.0, 400.0)])
    assert [(sorted(s.pulls), s.start, s.end) for s in found] == [([1, 2], 40.0, 130.0), ([3], 130.0, 250.0)]


def test_a_line_names_the_gather_and_each_steps_share():
    stage = stk.Stage(frozenset({1, 2, 3}), 40.0, 130.0)
    found = {71: stk.steps(attacks((A, 0, 10), (B, 10, 30))), 262: []}
    assert stk.guide_lines("log-1", stage, found, {A: "Tender"}) == [
        "strike route log-1/1-3 spec 71 | 11 10.0, 12 19.0  # log 0.0 s; Tender 10 of 10, 12 20 of 20"]


def test_a_turn_from_a_dead_creature_ends_its_step_with_the_death_the_last_step_has_none():
    rows = [a._replace(unit=str(a.entry)) for a in attacks((A, 0, 10), (B, 10, 20), (C, 20, 30))]
    found = stk.steps(rows, {"11": 10.5, "12": 40.0, "13": 30.0})
    assert [s.dead for s in found] == [True, False, False]
    assert "11 10.0 dead, 12 10.0, 13 9.0" in stk.guide_lines("", stk.Stage(frozenset({1}), 0.0, 40.0), {71: found}, {})[0]
