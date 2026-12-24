"""Offline tests of tools/mplus-ref/burst.py and tools/lib/burst_spells.py: made-up presses, no network, no client data.

Run: tools/mplus-ref/tests/selftest.sh
"""
import sys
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
    new = bst.with_burst(text, "blood", ["burst boss blood/10 +0 spec 65 | haste@0.0"], "h")
    assert new == ("dungeon X\nburst route 4 +0 spec 250 | haste@0.0\n\n# burst windows of route blood: h\n"
                   "burst boss blood/10 +0 spec 65 | haste@0.0\n")
    assert bst.with_burst(new, "blood", ["burst boss blood/10 +0 spec 65 | haste@0.0"], "h") == new


def spell(cooldown=90, effects=(6,), auras=(108,), potion=False, trinket=False):
    return bs.Spell("n", cooldown, 1, set(effects), set(auras), potion, trinket)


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
