"""Offline tests of tools/mplus-ref/burst.py and tools/lib/burst_spells.py: made-up presses, no network, no client data.

Run: tools/mplus-ref/tests/selftest.sh
"""
import importlib.machinery
import importlib.util
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "lib")]
import burst as bst  # noqa: E402
import burst_spells as bs  # noqa: E402

TANK, HEAL, ROGUE = 250, 65, 261


def press(t, spec, action="potion", how=bs.WINDOW):
    return bst.Press(t, spec, action, how, "n")


def times(found):
    return [[(p.t, p.spec) for p in w] for w in found]


def test_a_group_over_the_span_is_cut_at_its_largest_gap():
    groups = bst.grouped([press(t, TANK) for t in (0, 8, 16, 27, 37)])
    assert [[p.t for p in g] for g in groups] == [[0, 8, 16], [27, 37]]


def test_a_use_outside_every_window_joins_the_nearest_or_is_left_out():
    presses = [press(100, TANK), press(102, HEAL),
               press(112, ROGUE, 1, bs.MEMBER),     # 10 s after the window
               press(160, HEAL, 2, bs.MEMBER)]      # far from it: the member's rotation
    assert times(bst.windows(presses)) == [[(100, TANK), (102, HEAL), (112, ROGUE)]]


def test_a_window_needs_three_members_or_a_potion_or_haste():
    three = [press(100, TANK, 1), press(101, HEAL, 2), press(103, ROGUE, 3)]
    assert len(bst.windows(three)) == 1
    assert bst.windows(three[:2]) == []
    assert len(bst.windows([press(50, HEAL, "haste")])) == 1


def test_a_second_use_in_a_window_is_the_rotations():
    presses = [press(100, TANK), press(101, ROGUE, 7, bs.FOLLOW), press(106, ROGUE, 7, bs.FOLLOW)]
    assert times(bst.windows(presses)) == [[(100, TANK), (101, ROGUE)]]


def test_two_waves_further_apart_than_the_gap_are_two_windows():
    presses = [press(100, TANK), press(101, HEAL), press(118, TANK), press(119, ROGUE, 2)]
    assert [len(w) for w in bst.windows(presses)] == [2, 2]


def test_a_follow_spell_is_listed_only_beside_a_window():
    presses = [press(100, TANK), press(101, HEAL), press(105, ROGUE, 1, bs.FOLLOW), press(200, ROGUE, 1, bs.FOLLOW)]
    assert times(bst.windows(presses)) == [[(100, TANK), (101, HEAL), (105, ROGUE)]]


def test_anchors_on_the_stand_of_the_pull_fought_and_on_a_boss_first_blow():
    presses = [press(48, TANK), press(52.4, HEAL), press(305, TANK), press(307, HEAL)]
    found, notes = bst.anchored(presses, [bst.Boss(10, 300, 400)], [bst.Gather([3, 4], 50.0)],
                                [(47, 3, 10), (49, 4, 500)])
    assert [(w.anchor, w.anchor_id, w.anchor_s, w.start) for w in found] == [("route", 4, 0, 50.0), ("boss", 10, 5, 305)]
    assert "2.0 s before its anchor" in notes[0]
    assert bst.guide_lines("blood", found) == [
        "burst route blood/4 +0 spec 250 | potion@0.0  # log 50.0 s; potion n",
        "burst route blood/4 +0 spec 65 | potion@2.4  # log 50.0 s; potion n",
        "burst boss blood/10 +5 spec 250 | potion@0.0  # log 305.0 s; potion n",
        "burst boss blood/10 +5 spec 65 | potion@2.0  # log 305.0 s; potion n"]


def test_a_window_with_no_pull_fought_is_left_out_with_a_note():
    found, notes = bst.anchored([press(10, TANK), press(11, HEAL)], [], [], [])
    assert not found and "no blow on a route pull" in notes[0]


def test_writing_replaces_only_the_route_of_the_lines():
    text = "dungeon X\nburst route 4 +0 spec 250 | haste@0.0\nburst route blood/4 +0 spec 250 | haste@0.0\n"
    new = bst.with_windows(text, "blood", ["burst boss blood/10 +0 spec 65 | haste@0.0"], "h")
    assert new == ("dungeon X\nburst route 4 +0 spec 250 | haste@0.0\n\n# burst windows of route blood: h\n"
                   "burst boss blood/10 +0 spec 65 | haste@0.0\n")
    assert bst.with_windows(new, "blood", ["burst boss blood/10 +0 spec 65 | haste@0.0"], "h") == new


def spell(cooldown=90, effects=(6,), auras=(108,), potion=False, trinket=False, healthpot=False, heals=False):
    return bs.Spell("n", cooldown, 1, set(effects), set(auras), potion, trinket, healthpot, heals)


def test_which_casts_count():
    assert bs.counted(1, spell()) == (1, bs.WINDOW)
    assert bs.counted(1, spell(cooldown=45, effects=(2,), auras=(0,))) == (1, bs.MEMBER)
    assert bs.counted(1, spell(cooldown=20)) is None
    assert bs.counted(1, spell(auras=(118,))) is None                    # a defensive such as Vampiric Blood
    assert bs.counted(1, spell(cooldown=0, trinket=True)) == ("trinket", bs.WINDOW)
    assert bs.counted(1, spell(cooldown=300, potion=True)) == ("potion", bs.WINDOW)
    assert bs.counted(32182, None) == ("haste", bs.WINDOW)
    assert bs.counted(43265, spell()) is None                            # Death and Decay
    assert bs.counted(280719, spell(cooldown=25)) == (280719, bs.FOLLOW)
    assert bs.counted(360194, spell(cooldown=120, effects=(6, 35), auras=(3, 4, 271))) == (360194, bs.WINDOW)      # Deathmark, as DB2 has it
    assert bs.counted(228260, spell(cooldown=120, effects=(3, 6), auras=(0, 4))) == (228260, bs.WINDOW)            # Voidform


def test_which_casts_are_defensives_or_healing_cooldowns():
    for aura in (87, 69, 34, 133, 39, 40, 49, 28):      # damage taken, absorb, maximum health, immunity, dodge, reflection
        assert bs.guarded(1, spell(auras=(aura,))) == 1
    assert bs.guarded(1, spell(cooldown=20, auras=(87,))) is None
    assert bs.guarded(1, spell(effects=(10,), auras=(0,), heals=True)) == 1
    assert bs.guarded(1, spell(effects=(136,), auras=(0,))) is None                 # heals its caster alone
    assert bs.guarded(1, spell(auras=(31,))) is None                                # movement
    assert bs.guarded(1, spell(cooldown=300, effects=(10,), auras=(0,), healthpot=True)) == "healthpot"
    assert bs.guarded(6262, spell(cooldown=60, effects=(136,), auras=(0,))) == "healthstone"
    assert bs.guarded(98008, spell(effects=(28,), auras=())) == 98008               # Spirit Link Totem: listed, a summon in the data
    for listed in (51052, 196718, 62618, 59542, 198103):                            # zones the party stands in, Gift of the Naaru, Earth Elemental
        assert bs.guarded(listed, spell(effects=(179,), auras=())) == listed
    for left_out in (106898, 77761, 212552):                                        # movement
        assert bs.guarded(left_out, spell(auras=(87,), heals=True)) is None
    assert bs.guarded(1, None) is None


def test_a_burst_cast_is_no_guard_cast():
    both = spell(auras=(108, 87))
    assert bs.counted(102558, both) and bs.guarded(102558, both) is None
    assert not bs.GUARD_INCLUDE & (bs.GUARD_EXCLUDE | set(bs.INCLUDE) | bs.HASTE)
    assert all(bs.counted(i, spell(auras=(4,), effects=(3,))) is None for i in bs.GUARD_INCLUDE)


def use(t, spec, action=1, target=0):
    return bst.Press(t, spec, action, bs.MEMBER, "n", target)


def test_every_guard_use_is_kept_and_a_window_before_its_anchor_has_negative_seconds():
    presses = [use(43.7, TANK), use(47, TANK), use(49, HEAL, 2, TANK), use(298, ROGUE), use(350, HEAL, "healthpot")]
    found, notes = bst.anchored(presses, [bst.Boss(10, 300, 400)], [bst.Gather([4], 50.0)], [(49, 4, 500)], every=True)
    assert not notes
    assert bst.guide_lines("blood", found, "guard") == [
        "guard route blood/4 +-7 spec 250 | 1@0.7, 1@4.0  # log 43.0 s; 1 n",
        "guard route blood/4 +-7 spec 65 | 2@6.0>250  # log 43.0 s; 2 n",
        "guard boss blood/10 +-2 spec 261 | 1@0.0  # log 298.0 s; 1 n",
        "guard boss blood/10 +50 spec 65 | healthpot@0.0  # log 350.0 s; healthpot n"]


def test_a_guard_use_with_no_pull_fought_is_on_the_pull_nearest_in_time():
    gathers = [bst.Gather([3], 10.0), bst.Gather([4], 200.0)]
    found, notes = bst.anchored([use(100, TANK)], [], gathers, [(60, 3, 5), (190, 4, 500)], every=True)
    assert [(w.anchor_id, w.anchor_s) for w in found] == [(3, 90)] and "anchored on pull 3" in notes[0]
    # A pull that is in no gather holds no window.
    found, _ = bst.anchored([use(100, TANK)], [], gathers, [(101, 9, 900), (102, 4, 5)], every=True)
    assert [(w.anchor_id, w.anchor_s) for w in found] == [(4, -100)]
    assert bst.anchored([use(100, TANK)], [], [], [], every=True)[0] == []


def test_a_guard_use_after_the_last_blow_of_the_run_is_left_out():
    found, notes = bst.anchored([use(50, TANK), use(90, TANK)], [], [bst.Gather([4], 50.0)], [(60, 4, 5)], every=True)
    assert [len(w.presses) for w in found] == [1] and "after the party's last blow" in notes[0]


def test_writing_guard_lines_leaves_the_burst_lines():
    text = "burst route blood/4 +0 spec 250 | haste@0.0\nguard route blood/4 +0 spec 250 | 1@0.0\nguard route 4 +0 spec 250 | 1@0.0\n"
    assert bst.with_windows(text, "blood", ["guard boss blood/10 +0 spec 65 | 1@0.0"], "h", "guard") == (
        "burst route blood/4 +0 spec 250 | haste@0.0\nguard route 4 +0 spec 250 | 1@0.0\n\n# guard windows of route blood: h\n"
        "guard boss blood/10 +0 spec 65 | 1@0.0\n")


def test_the_run_names_the_member_a_spell_is_cast_on_and_the_long_cooldowns_in_neither_list(monkeypatch):
    path = str(HERE.parent / "mplus-ref")
    loader = importlib.machinery.SourceFileLoader("mplus_ref_guard", path)
    tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_ref_guard", loader))
    loader.exec_module(tool)
    facts = {6940: spell(cooldown=120, auras=(81,)), 5: spell(cooldown=300, effects=(10,), auras=(0,), healthpot=True),
             7: spell(cooldown=45, auras=(31,)), 8: spell(cooldown=5, auras=(31,)), 31884: spell()}
    monkeypatch.setattr(tool.burst_spells, "load", lambda dbc, ids: {i: facts[i] for i in ids})
    ref = types.SimpleNamespace(players=lambda: {1: {"spec": "Paladin-Holy"}, 2: {"spec": "DeathKnight-Blood"}})
    casts = {1: [(10.0, 6940, 2, {}), (11.0, 6940, 1, {}), (12.0, 6940, 99, {}), (13.0, 31884, None, {})],
             2: [(14.0, 5, 1, {}), (15.0, 7, None, {}), (16.0, 8, None, {})]}
    mpc = types.SimpleNamespace(ref_player_casts=lambda *_: casts)
    presses, neither = tool.cooldown_presses(mpc, ref, "x", "guard")
    assert [(p.t, p.spec, p.action, p.target) for p in presses] == [
        (10.0, 65, 6940, 250), (11.0, 65, 6940, 0), (12.0, 65, 6940, 0), (14.0, 250, "healthpot", 0)]
    assert neither == {(7, "n", 45): {"DeathKnight-Blood": 1}}
    assert [p.action for p in tool.cooldown_presses(mpc, ref, "x", "burst")[0]] == [31884]
