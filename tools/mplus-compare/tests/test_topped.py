"""Offline tests of the counting of `mplus-compare topped`."""
from test_mplus_compare import env, mc  # noqa: F401  (fixtures)


def side(taken, healed=(), health=((0, 100),)):
    return dict(taken=[(t, 1, v, 7) for t, v in taken], healed=[(t, 2, 1, 9, v, 0) for t, v in healed], health={1: list(health)})


def test_a_series_starts_after_a_pause_and_reads_the_health_before_it(mc):  # noqa: F811
    s = side([(1, 50), (10, 40), (11, 40)], [(5, 20)], [(0, 100), (1, 50), (5, 70), (10, 30), (11, 0)])
    blows, before, low = mc.topped.series(s, 1, 11)
    assert [b[0] for b in blows] == [10, 11] and before == 70 and low == 20


def test_full_health_before_the_last_blows_saves_and_one_blow_over_it_does_not(mc):  # noqa: F811
    assert mc.topped.saved_from(side([(7, 60), (9.5, 30), (10, 30)]), 1, 10) == 2
    assert mc.topped.saved_from(side([(10, 120)]), 1, 10) is None
