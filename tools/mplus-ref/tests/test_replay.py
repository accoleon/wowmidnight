"""Offline tests of tools/mplus-ref/replay.py: hand-written events, no network, no client data.

Run: tools/mplus-ref/tests/selftest.sh
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import replay as rpl  # noqa: E402

PLAYER, CREATURE, BOLT = 1, 9, 100


def event(t, kind="cast", spell=BOLT, **more):
    return dict(timestamp=t, type=kind, sourceID=PLAYER, targetID=CREATURE, abilityGameID=spell, **more)


def test_a_cast_with_a_bar_has_the_time_it_began():
    facts = {BOLT: rpl.Fact(False, 2000)}
    found, _ = rpl.presses([event(1000, "begincast"), event(2500)], {PLAYER}, facts)
    assert [(p.t, p.done, p.bar) for p in found] == [(1000, 2500, True)]


def test_a_cancelled_bar_gives_no_time_to_a_later_instant_cast():
    facts = {BOLT: rpl.Fact(False, 2000)}
    found, _ = rpl.presses([event(1000, "begincast"), event(9000)], {PLAYER}, facts)
    assert [(p.t, p.bar) for p in found] == [(9000, False)]


def test_a_targets_position_is_never_the_players():
    # `resourceActor` 2: x, y are the target's, whoever the source is
    hit = event(1000, "damage", x=500, y=700, resourceActor=2)
    own = event(2000, "damage", x=100, y=300, resourceActor=1)
    found = rpl.places([hit, own])
    assert found[PLAYER, 0] == [(2000, 3.0, -1.0)]
    assert found[CREATURE, 0] == [(1000, 7.0, -5.0)]
