"""Offline tests of tools/mplus-ref/corridor.py and the `corridor` command's text: made-up logs, no network, no database.

Run: tools/mplus-ref/tests/selftest.sh
"""
import importlib.machinery
import importlib.util
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "lib")]
import corridor as cor  # noqa: E402

GUARD, ARCHER, LONER = 1, 2, 3
SPAWNS = [cor.Spawn(101, GUARD, 30, 0, 0), cor.Spawn(102, GUARD, 60, 0, 0), cor.Spawn(201, ARCHER, 200, 0, 0), cor.Spawn(301, LONER, 100, 40, 0)]
PULLS = {1: [101], 2: [102], 3: [201]}


def track(*way, t=0.0, speed=7.0):
    """Samples each half second along points; a third number is the seconds stood there."""
    out = []
    for a, b in zip(way, way[1:] + way[-1:]):
        stay = a[2] if len(a) > 2 else 0
        out += [(t + n / 2, *a[:2]) for n in range(int(stay * 2))]
        t += stay
        steps = max(1, round(math.dist(a[:2], b[:2]) / speed * 2))
        out += [(t + n / 2, a[0] + (b[0] - a[0]) * n / steps, a[1] + (b[1] - a[1]) * n / steps) for n in range(steps)]
        t += steps / 2
    return [*out, (t, *way[-1][:2])]


def when(points, x):
    return next(t for t, u, _ in points if u >= x)


def log(name, y=0.0, order=(1, 2, 3)):
    """Pulls 1 and 2 gathered and fought at (80, y), then pull 3 at (200, y)."""
    points = track((0, y), (80, y, 30), (200, y, 20))
    a, b, c = when(points, 25), when(points, 55), when(points, 190)
    contacts = [cor.Contact(GUARD, a, 30, y, b + 25), cor.Contact(GUARD, b, 60, y, b + 25), cor.Contact(ARCHER, c, 200, y, c + 15)]
    return cor.Log(name, points, [contacts[n - 1] for n in order], SPAWNS)


def by_kind(rows):
    return {(pull, kind): points for pull, kind, points in rows}


def test_pulls_of_one_gather_share_the_stand_and_the_last_has_the_drag():
    rows, notes = cor.corridor([log("a")], PULLS)
    got = by_kind(rows)
    assert not notes
    assert set(got) == {(1, "to"), (1, "stand"), (2, "to"), (2, "drag"), (2, "stand"), (3, "to"), (3, "stand")}
    assert got[1, "stand"][0][:2] == got[2, "stand"][0][:2] == (80, 0)
    assert got[1, "to"][0][:2] == (0, 0) and got[2, "drag"][-1][:2] == (80, 0)
    assert math.dist(got[3, "to"][0][:2], (80, 0)) < 1
    for points in got.values():
        assert all(math.dist(a[:2], b[:2]) <= cor.STEP_YD + .01 for a, b in zip(points, points[1:]))
    assert {p.half_width for p in got[1, "to"]} == {cor.LONE_WIDTH}


def test_half_width_comes_from_the_other_logs():
    got = by_kind(cor.corridor([log("a"), log("b", 6), log("c", 8)], PULLS)[0])
    p = got[3, "to"][3]
    assert p.logs == 2 and 7.5 < p.half_width <= 8.1
    far = by_kind(cor.corridor([log("a"), log("b", 30)], PULLS)[0])
    assert far[3, "to"][3].half_width == cor.LONE_WIDTH and far[3, "to"][3].logs == 0


def test_a_log_of_another_order_is_matched_by_pull():
    points = track((200, 4, 20), (80, 4, 5), (0, 4), (80, 4, 30))
    back = next(t for t, x, _ in points if x < 5)
    t = lambda x: next(s for s, u, _ in points if s > back and u >= x)
    other = cor.Log("b", points, [cor.Contact(ARCHER, 1, 200, 4, 15), cor.Contact(GUARD, t(25), 30, 4, t(75) + 20),
                                  cor.Contact(GUARD, t(55), 60, 4, t(75) + 20)], SPAWNS)
    assert [v.pull for v in other.visits(PULLS)] == [3, 1, 2]
    got = by_kind(cor.corridor([log("a"), other], PULLS)[0])
    assert got[1, "to"][1].logs == 1 and abs(got[1, "to"][1].half_width - 4) < .6


def test_a_pull_the_first_log_does_not_fight_is_read_from_the_next():
    rows, notes = cor.corridor([log("a", order=(1, 2)), log("b", 5)], PULLS)
    assert (3, "stand") in by_kind(rows) and any("pull 3: read from log b" in n for n in notes)
    _, notes = cor.corridor([log("a", order=(1, 2))], PULLS)
    assert notes == ["pull 3: no log fights it: no corridor"]


def test_a_gate_starts_a_new_piece_and_a_hole_is_named():
    points = [(0, 0, 0), (1, 5, 0), (2, 500, 0), (3, 505, 0)]
    assert [len(p) for p in cor.pieces(points, [cor.Gate(6, 0, 499, 0)])] == [2, 3]
    way, holes = cor.filled([(0, 0), (60, 0)], [])
    assert way == [(0, 0), (60, 0)] and holes == [((0, 0), (60, 0))]
    way, holes = cor.filled([(0, 0), (60, 0)], [[(x, 3) for x in range(0, 61, 10)]])
    assert not holes and max(math.dist(a, b) for a, b in zip(way, way[1:])) < 15


def test_a_way_without_its_loops_keeps_its_bends():
    way = [(0, 0), (10, 0), (10, 10), (1, 1), (20, 0)]
    assert cor.without_loops(way) == [(0, 0), (1, 1), (20, 0)]
    assert cor.straightened([(0, 0), (10, 1), (20, 0), (20, 20)]) == [(0, 0), (20, 0), (20, 20)]


def test_avoided_packs_hold_the_least_distance_of_every_log():
    logs = [log("a"), log("b", 6)]
    packs = cor.avoided(logs, SPAWNS, {101, 102, 201}, {GUARD, ARCHER, LONER})
    assert [([s.id for s in pack], names) for _, pack, names in packs] == [([301], ["a", "b"])]
    assert abs(packs[0][0] - 34) < .1
    assert not cor.avoided(logs, SPAWNS, {101, 102, 201}, {GUARD})


def test_width_is_cut_beside_a_sleeping_pack():
    rows = [(1, "to", [cor.Point(0, 0, 12, 3), cor.Point(20, 0, 12, 3)])]
    got = cor.narrowed(rows, lambda pull: [cor.Spawn(9, 1, 0, 25, 0)])
    assert [round(p.half_width, 1) for p in got[0][2]] == [8.0, 12]


def test_lines_replace_the_older_ones_of_their_route_only():
    loader = importlib.machinery.SourceFileLoader("mplus_ref_cli", str(HERE.parent / "mplus-ref"))
    mp = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_ref_cli", loader))
    loader.exec_module(mp)
    text = "dungeon X\ncorridor keystone/a 1 to 0 1 1 1 3\ncorridor keystone/ab 1 to 0 1 1 1 3\navoid keystone/a 20 spawn 5\n"
    once = mp.with_corridor(text, "keystone/a", ["corridor keystone/a 1 to 0 2 2 2 3"], "made by x")
    assert once == "dungeon X\ncorridor keystone/ab 1 to 0 1 1 1 3\n\n# corridor of route keystone/a: made by x\ncorridor keystone/a 1 to 0 2 2 2 3\n"
    assert mp.with_corridor(once, "keystone/a", ["corridor keystone/a 1 to 0 2 2 2 3"], "made by x") == once


def test_a_part_read_from_another_tank_has_none_of_its_loops():
    other = [(x, 0) for x in range(0, 41, 4)] + [(x, 0) for x in range(36, 11, -4)] + [(x, 0) for x in range(16, 61, 4)]
    part = cor.bridge((0, 0), (60, 0), [other])
    assert part and [x for x, _ in part] == sorted(x for x, _ in part)


def test_walked_fills_a_log_from_the_given_logs_only():
    hole = cor.Log("a", [(0, 0, 0), (10, 60, 0)], [], [])
    other = cor.Log("b", [(t, 5.0 * t, 3) for t in range(13)], [], [])
    assert cor.walked([hole]) == {"a": [[(0, 0), (60, 0)]]}
    assert len(cor.walked([hole, other])["a"][0]) > 8
