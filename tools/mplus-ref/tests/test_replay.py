"""Offline tests of tools/mplus-ref/replay.py: hand-written events, no network, no client data.

Run: tools/mplus-ref/tests/selftest.sh
"""
import importlib.machinery
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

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


def test_a_replay_writes_the_spell_the_log_says_was_cast(monkeypatch):
    """Sacred Weapon 432472 stands on Holy Bulwark's button, a Slayer's Bladestorm 446035 on Bladestorm's: each is a cast of its own."""
    loader = importlib.machinery.SourceFileLoader("mplus_ref_replay", str(Path(__file__).resolve().parent.parent / "mplus-ref"))
    tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_ref_replay", loader))
    loader.exec_module(tool)
    monkeypatch.setattr(tool.rpl, "spell_facts", lambda dbc, ids: {})
    casts = [event(t, spell=spell) for t, spell in ((1000, 432472), (5000, 432459), (9000, 446035))]
    ref = SimpleNamespace(master=lambda: ({}, {}), players=lambda: {PLAYER: dict(spec="Paladin-Holy", role="healer", name="Someone")}, owner=dict,
                          events=lambda kind, side: casts if (kind, side) == ("Casts", "Friendlies") else [], fs=lambda t: t / 1000, zero_ms=0, clock=lambda: "clock")
    lines, _ = tool.replay_file(7, ref, SimpleNamespace(NOT_A_CAST=()), None, 0, 100)
    assert [x for x in lines if x.startswith("cast")] == ["cast 1.00 1 432472 none", "cast 5.00 1 432459 none", "cast 9.00 1 446035 none"]
