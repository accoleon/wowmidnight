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
    log = side({"a": (0, 10), "b": (10, 30)}, [(1, 1, "u", "Wolf", 0, "hit", 50, False), (4, 1, "u", "Wolf", 0, "dodge", 0, True), (12, 2, "u", "Wolf", 7, "hit", 9, None)],
               [("Wolf", [(0, 14)])])
    key = side({"a": (100, 120)}, [(101, 1, "v", "Wolf", 0, "hit", 30, True), (119, 2, "w", "Bear", 7, "hit", 4, None), (125, 1, "v", "Wolf", 0, "hit", 99, False)],
               [("Wolf", [(100, 105), (118, 125)])])
    found, n, never = mc.taken.compare([(key, log)], str)
    assert n == {"a": 1}
    assert found["a"]["tank", "Wolf", "0"] == ([10, 2, 1, 50], [7, 1, 1, 30])
    assert found["a"]["others", "Bear", "7"] == ([10, 0, 0, 0], [20, 1, 1, 4]) and never == {("Bear", "7")}   # no life: the place's seconds
    a, b = mc.taken.swings([(key, log)])["all"]
    assert a["how"] == {"hit": 1, "dodge": 1} and (a["placed"], a["behind"]) == (2, 1) and a["stacks"] == [1, 1]   # the aura ends with the second swing
    assert b["how"] == {"hit": 1}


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
