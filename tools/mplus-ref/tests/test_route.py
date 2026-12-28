"""Offline tests of tools/mplus-ref/route.py and the `route` command's text: made-up logs, no network, no database.

Run: tools/mplus-ref/tests/selftest.sh
"""
import re
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "lib")]
import corridor as cor  # noqa: E402
import route as rte  # noqa: E402

GUARD, ARCHER, BOSS = 1, 2, 90
FORCES = {GUARD: 5, ARCHER: 7}
NAMES = {GUARD: "Guard", ARCHER: "Archer", BOSS: "Chief"}
# Three packs along a line and one beside the way.
SPAWNS = [cor.Spawn(101, GUARD, 30, 0, 0), cor.Spawn(102, GUARD, 32, 0, 0), cor.Spawn(201, ARCHER, 80, 0, 0), cor.Spawn(301, GUARD, 300, 0, 0),
          cor.Spawn(401, ARCHER, 200, 5, 0)]
BOSSES = [rte.Boss(BOSS, 100, 160)]


def creature(key, entry, t, x, last, died=True):
    return rte.Creature(key, entry, t, x, 0, last, last if died else None)


CREATURES = [creature("a", GUARD, 10, 30, 40), creature("b", GUARD, 11, 32, 40), creature("c", ARCHER, 20, 80, 42), creature("d", GUARD, 90, 300, 120)]
# The tank walks to x 80, stands there until second 45, and goes on to x 320.
TRACK = [(t, min(80, 8.0 * t), 0) for t in range(0, 45)] + [(t, min(320, 80 + 6.0 * (t - 45)), 0) for t in range(45, 160)]


def log():
    return cor.Log("run", list(TRACK), [], [])


def route(**kw):
    return rte.built(log(), CREATURES, SPAWNS, BOSSES, FORCES, **kw)


def test_pulls_stand_in_the_order_of_the_log_with_their_forces():
    got = route()
    assert [(p.number, p.spawns, p.into) for p in got.pulls] == [(1, [101, 102], 0), (2, [201], 0), (3, [301], BOSS)]
    assert got.forces == 22 and not got.lost and not got.left


def test_packs_struck_together_are_one_gather_and_a_carried_pack_is_none():
    (gather,) = route().gathers
    assert gather.pulls == [1, 2] and abs(gather.stand[0] - 80) < 3 and gather.until <= 90


def test_a_creature_dragged_before_its_first_blow_is_of_the_pack_it_fights_beside():
    spawns = [cor.Spawn(1, GUARD, 0, 0, 0), cor.Spawn(2, GUARD, 2, 0, 0), cor.Spawn(3, GUARD, 4, 0, 0), cor.Spawn(9, GUARD, 75, 0, 0)]
    pairs = rte.paired([creature("a", GUARD, 5, 0, 30), creature("b", GUARD, 5, 2, 30), creature("c", GUARD, 9, 50, 30)], spawns)
    assert {sp: c.key for sp, c in pairs.items()} == {1: "a", 2: "b", 3: "c"}


def test_a_creature_without_a_spawn_is_lost_when_it_is_worth_forces():
    got = rte.built(log(), [*CREATURES, creature("e", ARCHER, 50, 9000, 60)], SPAWNS, BOSSES, FORCES)
    assert [c.key for c in got.lost] == ["e"]


def test_a_creature_the_party_leaves_alive_is_no_pull():
    got = rte.built(log(), [*CREATURES, creature("e", ARCHER, 66, 200, 70, died=False)], SPAWNS, BOSSES, FORCES)
    assert len(got.pulls) == 3 and list(got.left) == [401]


def test_an_added_pack_stands_where_the_tank_comes_past_it():
    got = route(also=[401])
    assert [(p.spawns, p.extra) for p in got.pulls] == [([101, 102], False), ([201], False), ([401], True), ([301], False)]
    assert got.forces == 29


def test_the_nearest_approach_lies_between_the_samples():
    assert rte.passed_at([(0, 0, 0), (10, 100, 0), (20, 100, 100)], [(50, 3)], 99) == 5
    assert rte.passed_at([(0, 0, 0), (10, 100, 0), (30, 50, 3)], [(50, 3)], 20) == 5


def test_a_lust_belongs_to_the_boss_or_the_last_pull_begun():
    pulls = route().pulls
    assert rte.lust(25, 2825, pulls, BOSSES)[2:] == (2, None, 5)
    assert rte.lust(110, 2825, pulls, BOSSES)[2:] == (None, BOSS, 10)


def test_a_passage_is_taken_over_when_its_creatures_stay_alive():
    passage = SimpleNamespace(spawns=(401,), way=[(190, 0, 0, False), (215, 0, 0, False)], means=[("walk", 0, 0, 0, None)], comment="past the archer")
    ((p, before),) = route(passages=[passage, passage]).passages
    assert p is passage and before == 3
    killed = rte.built(log(), [*CREATURES, creature("e", ARCHER, 62, 200, 80)], SPAWNS, BOSSES, FORCES, passages=[passage])
    assert not killed.passages


def test_a_passage_the_log_walks_around_is_not_taken_over():
    """The passage crosses beside the archer; the log's tank comes within 30 yd of its end by another way and leaves the creature alive too."""
    around = SimpleNamespace(spawns=(401,), way=[(190, 0, 0, False), (200, 60, 0, False), (215, 0, 0, False)], means=[("conceal", 114018, 0, 0, None)], comment="")
    apart = SimpleNamespace(spawns=(401,), way=[(190, 80, 0, False), (215, 30, 0, False)], means=[], comment="")
    got = route(passages=[around, apart])
    assert not got.passages and [(p is around, round(yd)) for p, yd in got.elsewhere] == [(True, 60)]
    back = SimpleNamespace(spawns=(401,), way=[(215, 0, 0, False), (120, 0, 0, False)], means=[], comment="")
    assert not route(passages=[back]).passages      # the tank walks it the other way


def test_of_the_ways_past_one_pack_the_one_the_log_walks_is_taken():
    wide = SimpleNamespace(spawns=(401,), way=[(190, 12, 0, False), (215, 12, 0, False)], means=[], comment="")
    near = SimpleNamespace(spawns=(401,), way=[(190, 2, 0, False), (215, 2, 0, False)], means=[], comment="")
    ((p, _),) = route(passages=[wide, near]).passages
    assert p is near


def test_a_pack_beside_the_way_of_a_concealed_party_is_named():
    ((t, pack, yd),) = rte.concealed(TRACK, [60], SPAWNS[4:], {})
    assert t == 60 and pack[0].id == 401 and yd == 5


def lines(**kw):
    return rte.guide_lines("log-7", 3, route(**kw), SPAWNS, NAMES, FORCES, BOSSES, 20, [(30, "somebody lights a brazier")])[BOSS]


def test_the_lines_of_a_route():
    got = lines(lusts=[(25, 2825)])
    assert got[0] == "pull 3010 of log-7 spawn 101,102,201 | route log-7 pulls 1-2: 3 creatures, 17 forces"
    assert re.match(r"stand chain 3010 tank \| the log's tank stands at \(\d+, 0\) from \d+ to \d+ s; first hit 10 s", got[1])
    assert "22 forces, 22 of 20 so far; the log's boss fight 100-160 s" in got[2]
    assert "route keystone/log-7 1 spawn 101,102 | reference first hit 10-11 s, 10 forces: Guard x2" in got
    assert any(x.startswith("route keystone/log-7 3 spawn 301 into 90 keys 20 | ") for x in got)
    assert "lust route log-7/2 | the log's Bloodlust at 25 s, 5 s after the first hit" in got
    assert got[-1] == "# route log-7: somebody lights a brazier"


def test_a_written_route_replaces_its_own_lines_only():
    text = "dungeon X\nnamed_route 1 log tank 250 | a\nroute keystone/log 1 spawn 5 | a\nkill 90 1 2 3 | Chief\n"
    named = ["named_route 3 log-7 given | b"]
    once = rte.with_route(text, "log-7", named, {BOSS: lines()})
    assert once.index("named_route 3") < once.index("route keystone/log-7 1") < once.index("\nkill 90")
    assert "named_route 1 log tank 250 | a\nroute keystone/log 1 spawn 5 | a\n" in once
    assert rte.with_route(once, "log-7", named, {BOSS: lines()}) == once


def test_ranges():
    assert rte.ranges([1, 2, 3, 5]) == "1-3,5"


def test_a_passage_is_written_as_the_guide_compiler_reads_it():
    sys.path.insert(0, str(HERE.parents[1] / "dungeon-guide"))
    import compile_dungeon_guide as cdg
    text = (HERE.parents[2] / "dungeon_guides" / "den-of-nalorakk.guide").read_text(encoding="utf-8")
    lines = [x for x in text.splitlines() if x.startswith("passage keystone/log-22980036 ")]
    assert {kind for x in lines for kind in re.findall(r" by (\w+)", x)} >= {"conceal", "lure"}
    passages = [p for p in cdg.parse_text(text, "den-of-nalorakk.guide", []).passages if p.route == 16]
    assert [rte.passage_line("log-22980036", p.id, p, p.before_pull) for p in passages] == lines
