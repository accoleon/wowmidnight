#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1067 offline tests: an areatrigger's smart row casts a spell that summons the creature whose JUST_SUMMONED
timed list is the scene (the Moonbrook Rally shape). No DB, no client, no model call.

Run: `uv run --script tools/guide-compiler/tests/test_item1067.py`.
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

LIST = [(i, 0, d, 85, 1, 0) for i, d in enumerate([10000, 15000, 20000])]


class Data:
    def __init__(self, smart, spells):
        self._smart, self._spells = smart, spells

    def smart(self, entry, st):
        return self._smart.get((entry, st), [])

    def spell_table(self):
        return self._spells

    def creatures(self, ids):
        return {i: {"vehicle": 0} for i in ids}

    def conversation_ms(self, cid):
        return None


def smart(cast_action=134, spell=79551):
    return {(5998, 2): [(0, 46, 0, cast_action, spell, 0)],
            (42680, 0): [(0, 54, 0, 80, 4268000, 0)],
            (4268000, 9): LIST}


@pytest.mark.parametrize("act", [11, 85, 86, 134])
def test_cast_summon_resolves_the_just_summoned_list(act):
    data = Data(smart(act), {79551: [(28, 0, 42680, 0)]})
    got = cg._cast_summon_hold(data, 5998)
    assert got == (45000, "smartai", "smartlist:4268000 via spell 79551", "")
    ev = {"event_trigger": "areatrigger:5998", "event_hold_ms": got[0], "event_hold_src": got[1],
          "event_end": "credit", "event_ref": got[2]}
    assert cg.event_in_scope(ev)
    assert cg.event_sql_fields(ev) == ("areatrigger", 5998, 45000, "smartai", "credit", got[2])


def test_force_cast_chain_resolves():
    data = Data(smart(134, 79552), {79552: [(140, 0, 0, 79551)], 79551: [(28, 0, 42680, 0), (64, 0, 0, 0)]})
    assert cg._cast_summon_hold(data, 5998) == (45000, "smartai", "smartlist:4268000 via spell 79552", "")


def test_trigger_chain_is_bounded():
    loop = {1: [(64, 0, 0, 2)], 2: [(64, 0, 0, 1)]}
    assert cg._cast_summon_hold(Data(smart(134, 1), loop), 5998) is None


def test_cast_that_summons_nothing_stays_none():
    data = Data(smart(134, 79551), {79551: [(90, 0, 123, 0)]})
    assert cg._cast_summon_hold(data, 5998) is None
    ev = {"event_trigger": "areatrigger:5998", "event_hold_ms": 0, "event_hold_src": "none", "event_end": "credit"}
    assert not cg.event_in_scope(ev)
    assert cg.event_sql_fields(ev) == cg.EVENT_SQL_NULL


def test_summon_without_just_summoned_list_is_none():
    s = smart()
    s[(42680, 0)] = []
    assert cg._cast_summon_hold(Data(s, {79551: [(28, 0, 42680, 0)]}), 5998) is None


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
