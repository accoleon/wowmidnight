"""Offline tests of the counting of `mplus-compare taken`, and of the casts a log holds that no player pressed."""
import math

import pytest

from test_mplus_compare import env, mc  # noqa: F401  (fixtures)


def test_the_factors_share_the_difference(mc):  # noqa: F811
    # twice the seconds, half the hits a second, twice the share that lands, the same size: 100 -> 200
    got = mc.taken.worth((10, 20, 5, 100), (20, 20, 10, 200))
    assert sum(got) == pytest.approx(100)
    assert got == pytest.approx([100, -100, 100, 0])


def test_damage_of_one_side_alone_goes_to_the_factor_that_is_missing(mc):  # noqa: F811
    assert mc.taken.worth((0, 0, 0, 0), (5, 4, 2, 90)) == [90, 0, 0, 0]
    assert mc.taken.worth((5, 0, 0, 0), (5, 4, 2, 90)) == [0, 90, 0, 0]
    assert mc.taken.worth((5, 4, 2, 90), (5, 4, 0, 0)) == [0, 0, -90, 0]


def side(places, hits, lives):
    return dict(tank=1, places=places, hits=hits, lives=lives, stacks=[(0, 1), (4, 0)])


def test_only_places_both_finished_and_creatures_alive_there_count(mc):  # noqa: F811
    log = side({"a": (0, 10), "b": (10, 30)}, [(1, 1, "u", "Wolf", 0, "hit", 50, False, 120), (4, 1, "u", "Wolf", 0, "dodge", 0, True, None), (12, 2, "u", "Wolf", 7, "hit", 9, None, 10)],
               [("Wolf", [(0, 14)])])
    key = side({"a": (100, 120)}, [(101, 1, "v", "Wolf", 0, "hit", 30, True, 80), (119, 2, "w", "Bear", 7, "hit", 4, None, None), (125, 1, "v", "Wolf", 0, "hit", 99, False, 200)],
               [("Wolf", [(100, 105), (118, 125)])])
    found, n, never = mc.taken.compare([(key, log)], str)
    assert n == {"a": 1}
    assert found["a"]["tank", "Wolf", "0"] == ([10, 2, 1, 50, 120, 1], [7, 1, 1, 30, 80, 1])
    assert found["a"]["others", "Bear", "7"] == ([10, 0, 0, 0, 0, 0], [20, 1, 1, 4, 0, 0]) and never == {("Bear", "7")}   # no life: the place's seconds
    a, b = mc.taken.swings([(key, log)])["all"]
    assert a["how"] == {"hit": 1, "dodge": 1} and (a["placed"], a["behind"]) == (2, 1) and a["stacks"] == [1, 1]   # the aura ends with the second swing
    assert b["how"] == {"hit": 1}


def test_a_swing_before_armor_and_every_reduction(mc):  # noqa: F811
    # 1000, a fifth less by versatility, a tenth less by an aura, then half of it taken by armor
    assert mc.taken.unreduced(360, 360, 20, "465:-10,48263:0") == pytest.approx(1000)
    assert mc.taken.unreduced(360, 360, 0, "") == 720
    assert mc.taken.unreduced(0, 0, 0, "642:-100") is None


def test_the_creature_an_ability_comes_from(mc):  # noqa: F811
    log = side({"a": (0, 10)}, [(1, 1, "c", "Core", 7, "hit", 50, None, 90), (2, 2, "c", "Core", 7, "miss", 0, None, None), (12, 2, "x", "Bear", 7, "hit", 9, None, 9)], [])
    key = side({"a": (50, 60)}, [(51, 1, "s", "Sentinel", 7, "hit", 40, None, None), (52, 1, "s", "Sentinel", 0, "hit", 40, None, 80)], [])
    log["entry"], key["entry"] = {"c": 11, "x": 12}, {"s": 13}
    got = mc.taken.origins([(key, log)], str)
    assert set(got) == {"7"}                                                 # a swing is its own creature's
    a, b = got["7"]
    assert a["from"] == {("Core", 11): 1} and a["sums"] == [1, 50, 90, 1]    # the miss and the hit past the place are left out
    assert b["from"] == {("Sentinel", 13): 1} and b["sums"] == [1, 40, 0, 0]
    assert mc.taken.whose(a["from"], b["from"]) == "differs"
    assert mc.taken.whose({"A": 9, "B": 3}, {"A": 5}) == "in part" and mc.taken.whose({"A": 99, "B": 1}, {"A": 5}) == "" and mc.taken.whose({"A": 1}, {}) == ""


def cast_side(fights, casts, direct=(), wipes=()):
    return dict(fights=fights, casts=list(casts), direct=list(direct), wipes=list(wipes), label="x")


def test_a_cast_is_timed_at_its_begin(mc):  # noqa: F811
    # finished; with casts of its effect at the begin and past the end; cut short and begun again; without a cast bar
    assert mc.castclock.begins([(10, True), (13, False), (20, False), (20, True), (23, False), (23.1, False), (25, False), (30, True), (32, True), (35, False), (60, False)]) == [10, 20, 30, 32, 60]


def test_the_first_cast_and_the_repeat(mc):  # noqa: F811
    log = cast_side({"a": ("Wolf", [(5, 60)]), "b": ("Wolf", [(6, 8)])}, [(15, "a", 7, True), (35, "a", 7, True), (55, "a", 7, True), (9, "z", 7, True)])
    # a wipe at 40: the same creature is fought again, and the time between the two fights is no repeat
    key = cast_side({"v": ("Wolf", [(100, 130), (300, 330)])}, [(104, "v", 7, True), (109, "v", 7, True), (308, "v", 7, True)], wipes=[140])
    (row,), unread = mc.castclock.compare(log, [key], str)
    assert row == ("Wolf", "7", "casts", ([10], [20, 20], 2), ([4, 8], [5], 2)) and not unread


def test_an_ability_ours_has_no_cast_of_is_read_by_its_hits_on_both_sides(mc):  # noqa: F811
    log = cast_side({"a": ("Wolf", [(0, 60)])}, [(4, "a", 7, False), (24, "a", 7, False), (6, "a", 8, False)], [(5, "a", 7), (5.4, "a", 7), (25, "a", 7)])
    key = cast_side({"v": ("Wolf", [(0, 60)])}, [], [(9, "v", 7), (19, "v", 7)])
    (row,), unread = mc.castclock.compare(log, [key], str)
    assert row == ("Wolf", "7", "hits", ([5], [20], 1), ([9], [10], 1)) and unread == [("Wolf", "8")]


def test_behind_is_the_half_circle_the_tank_does_not_face(mc):  # noqa: F811
    assert not mc.taken.from_behind((0, 0, math.pi / 2), (1, 3)) and mc.taken.from_behind((0, 0, math.pi / 2), (1, -3))


def cast(ms, spell, cost=0, **more):
    return dict(timestamp=ms, abilityGameID=spell, classResources=[dict(amount=9, max=9, cost=cost)], **more)


def test_a_free_chain_heal_beside_a_totem_is_no_press(mc):  # noqa: F811
    casts = [cast(0, 5394, 10), cast(20, 1064), cast(3000, 1064, 40), cast(5000, 378081), cast(5400, 1064), cast(6000, 61295, 5, fake=True), cast(7000, 1235841)]
    assert mc.timeline.made_casts(casts, "Shaman-Restoration") == {1, 5, 6}    # the free one after Nature's Swiftness is pressed
    assert mc.timeline.made_casts(casts, "Shaman-Elemental") == {5, 6}


def test_heals_of_one_strike_after_a_totem_are_one_free_cast(mc):  # noqa: F811
    assert mc.topped.made_heals([10.2, 10.2, 10.21, 14, 20.1], [10, 13, 20]) == [10.2, 20.1]
