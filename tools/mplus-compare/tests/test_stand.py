"""A phase is what the route's `phase` lines mark: a log and a key of ours that are the same movement give the same figures in every
command, the stand is the tank stopped with its pack on it, wherever the marked point lies, and a tank that never does is reported."""
import json
import sqlite3

from guides import write_guide

import pytest
from test_mplus_compare import CODE, START, T0, page
from test_timeline import CRITTER, DPS, TANK, mc  # noqa: F401

GATHERS = [dict(struck={**{i: 10 for i in range(8)}, 8: 14, 9: 14}, died=30), dict(struck={i: 40 for i in range(10, 20)}, died=55)]
STANDING = [(11, 13), (18, 40), (46, 80)]      # the tank's halts; the first is on the way, far from the gather's marked point
POINTS = [160, 220]                            # the marked stand points, yd of the world along x


def creatures(k):
    """{spawn: (entry, x, y)} of gather k of GATHERS."""
    return {key + 1: (CRITTER, POINTS[k] + 10, 0) for key in GATHERS[k]["struck"]}


def guide(root, points=POINTS):
    return write_guide(root / "dungeons", "test-halls", [(k + 1, f"gather {k + 1}", creatures(k), (points[k], 0)) for k in range(2)], logs=(7,))


def x_of(t):
    """Yards walked by second t at 10 yd/s outside the halts."""
    return sum(10 for s in range(t) if not any(a <= s < b for a, b in STANDING))


def blows():
    return [(t, key, t == g["died"]) for g in GATHERS for key, first in g["struck"].items() for t in range(first, g["died"] + 1)]


def make_log(root, placed=True, points=POINTS):
    cache, ms = root / "wcl", lambda t: START + int(t * 1000)
    actors = [{"id": 1, "gameID": 1, "name": "T", "type": "Player", "subType": "Monk"}, {"id": 3, "gameID": 3, "name": "D", "type": "Player", "subType": "Warrior"},
              {"id": 10, "gameID": CRITTER, "name": "Critter", "type": "NPC"}]
    head = f'{{ reportData {{ report(code: "{CODE}") {{'
    page(cache, 1, f'{head} masterData {{ actors {{ id }} }} }} }} }}',
         {"reportData": {"report": {"masterData": {"actors": actors, "abilities": [{"gameID": 7, "name": "Slam"}]}}}})
    page(cache, 2, f'{head} playerDetails(fightIDs: [1]) }} }} }}', {"reportData": {"report": {"playerDetails": {"data": {"playerDetails": {
        "tanks": [{"id": 1, "type": "Monk", "specs": [{"spec": "Brewmaster"}]}], "dps": [{"id": 3, "type": "Warrior", "specs": [{"spec": "Arms"}]}]}}}}}})
    casts = [{"timestamp": ms(t), "type": "cast", "sourceID": 1, "abilityGameID": 7} | ({"x": 0, "y": x_of(t) * 100, "resourceActor": 1} if placed else {})
             for t in range(0, 70)]
    hits = [{"timestamp": ms(t), "type": "damage", "sourceID": 3, "targetID": 10, "targetInstance": key, "abilityGameID": 7, "amount": 100,
             **({"overkill": 1} if last else {}), "x": 0, "y": (POINTS[key >= 10] + 10) * 100, "resourceActor": 2}
            for t, key, last in sorted(blows())]
    pages = {("DamageDone", "Friendlies"): hits, ("Casts", "Friendlies"): casts, ("DamageTaken", "Friendlies"): [], ("Casts", "Enemies"): [],
             ("Interrupts", "Friendlies"): [], ("Deaths", "Friendlies"): []}
    for n, ((kind, side), events) in enumerate(pages.items(), 3):
        page(cache, n, f'{head} events(dataType: {kind}, hostilityType: {side}, fightIDs: [1], startTime: {START - 8000}, endTime: {START + 80_000}) {{ data }} }} }} }}',
             {"reportData": {"report": {"events": {"data": events, "nextPageTimestamp": None}}}})
    store = root / "store" / "test-halls"
    store.mkdir(parents=True)
    (store / "7.json").write_text(json.dumps({"run_id": 7, "mythic_level": 10, "clear_time_ms": 80_000, "roster": [{"class": "Monk", "spec": "Brewmaster"}, {"class": "Warrior", "spec": "Arms"}],
                                              "wcl": {"report": CODE, "fight": 1, "report_start_ms": 0, "fight_start_ms": START - 8000, "fight_end_ms": START + 80_000}}))
    path = guide(root, points)
    (root / "dungeons" / "test-halls.toml").write_text(f'name = "Test Halls"\nmap = 77\nchallenge_mode = 9\nlimit_s = 1000\nreference = "test-halls"\n'
                                                       f'guide = "{path}"\n')
    return cache


def make_db(root):
    """The log's fight as ours: the same blows, casts and places; the chain's `stand` row, the controller's order, at another second."""
    p = root / "ours.sqlite"
    con = sqlite3.connect(p)
    con.executescript("""
        create table run (run_id integer primary key, started_ms integer, build text, label text);
        create table bot (guid integer primary key, name text, race integer, class integer);
        create table event (id integer primary key, run_id integer, t integer, guid integer, subsystem text, feature text, type text,
                            by text, map integer, x real, y real, z real, level integer, payload text);
        create index event_guid_t on event (guid, t);
        create table encounter (id integer primary key, run_id integer, map integer, instance_id integer, difficulty integer,
                                encounter_id integer, name text, opened_ms integer, ended_ms integer, result text);
        create table encounter_player (encounter integer, guid integer, spec integer);
        create table member_sample (run_id integer, t integer, guid integer, instance_id integer, x integer, y integer, hp integer, max_hp integer);
        create table unit (id integer primary key, guid text, low integer, entry integer, name text);
        create table creature_sample (run_id integer, t integer, instance_id integer, unit integer, x integer, y integer, hp integer, max_hp integer);
        insert into run values (1, 1, 'abc', '');
        insert into bot values (1, 'Tankqa', 1, 10), (3, 'Dpsqa', 1, 1);
    """)

    def ev(t, guid, name, d):
        con.execute("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,?,?,?,?,?)", (T0 + t * 1000, guid, *name.split("."), json.dumps(d)))
    who = {"group": "Party-1", "instance_id": 7}
    for g, spec in ((1, 268), (3, 71)):
        ev(-10, g, "Combat.spec.spec_set", {"to": spec})
        ev(-5, g, "Group.run.enter", who)
    ev(5, None, "Group.run.keystone", who | {"result": "running", "level": 10, "challenge_mode": 9, "elapsed_ms": 5000})
    ev(8, 1, "Group.pull.chain", {"chain": 1, "result": "begin", "pack": 10})
    ev(25, 1, "Group.pull.chain", {"chain": 1, "result": "stand"})
    ev(38, 1, "Group.pull.chain", {"chain": 2, "result": "begin", "pack": 10})
    for key in sorted({key for _, key, _ in blows()}):
        ev(9, 3, "Group.pull.engaged", {"guid": f"C{key}", "spawn_id": key + 1, "entry": CRITTER})
        con.execute("insert into unit values (?,?,?,?,'Critter')", (key + 1, f"C{key}", key, CRITTER))
    for t, key, last in sorted(blows()):
        ev(t, 3, "Combat.damage.done", {"spell": 7, "amount": 100, "target_entry": CRITTER, "target_guid": f"C{key}", "killed": last})
        con.execute("insert into creature_sample values (1,?,7,?,?,0,50,100)", (T0 + t * 1000, key + 1, (POINTS[key >= 10] + 10) * 100))
    for t in range(0, 70):
        ev(t, 1, "Combat.rotation.cast_verified", {"spell": 7})
        con.execute("insert into member_sample values (1,?,1,7,?,0,50,100)", (T0 + t * 1000, x_of(t) * 100))
        con.execute("update event set x=?, y=0 where guid=1 and type='cast_verified' and t=?", (x_of(t), T0 + t * 1000))
    con.commit()
    con.close()
    return p


def test_the_same_movement_gives_the_same_figures_everywhere(mc, tmp_path):
    cache, db = make_log(tmp_path), make_db(tmp_path)
    ref = mc.resolve_ref("7", mc.WclCache(cache))
    (P,) = mc.Ours(str(db)).parties(level=10)
    second = lambda ms: (ms - P.start) / 1000  # noqa: E731
    mc.gathers._KEYS.clear()
    mc.gathers._LOGS.clear()
    book = mc.gathers.Book(ref, [P])
    # the tank halts at 11-13 on the way: no stand begins there
    assert [(g["place"], g["first"], g["stand"], g["end"]) for g in book.log()] == [("gather 1", 10, 18, 30), ("gather 2", 40, 46, 55)], book.why
    got = book.ours(P)
    assert [(second(got[k]["begin"]), second(got[k]["stand"])) for k in (1, 2)] == [(10, 18), (40, 46)]
    assert second(got[1]["order"]) == 25 and got[2]["order"] is None      # the controller's order is its own column
    # the windows of gather, healer, survival, mana, tank-gather and tank-position
    for spec, k in (("gather:1", 1), ("gather:2", 2), ("chain:2", 2)):
        win = mc.Windows(spec, 3, 29, None, None, None, None)
        win.bind(ref, [P])
        assert second(win.ours(P).stand) == win.ref(ref, [P]).stand == (18, 46)[k - 1]
    logs, keys, _, _ = mc.kills.collect([str(db)], cache=cache)
    figures = lambda side: [(p["place"], p["to_blow"], p["to_stand"], p["to_last"]) for p in side["places"]]  # noqa: E731
    assert figures(logs[0]) == figures(keys[0]) == [("gather 1", 10, 18, 20), ("gather 2", 10, 16, 15)]
    assert [p["order"] for p in keys[0]["places"]] == [7, None] and [p["order"] for p in logs[0]["places"]] == [None, None]
    assert sorted(t for _, t, _ in logs[0]["places"][0]["killed"]) == sorted(t for _, t, _ in keys[0]["places"][0]["killed"])
    doc = mc.timeline.analyse(*mc.timeline.collect([str(db)], cache=cache), spells=None)
    events = [(e["place"], e["event"], e["log"], e["ours"]["qa"]) for e in doc["events"]]
    assert ("gather 1", "stand", 18, 18) in events and ("gather 2", "stand", 46, 46) in events
    assert all(log == ours for _, _, log, ours in events)
    assert {TANK, DPS} == {p["spec"] for p in ref.players().values()}


def test_the_marked_point_plays_no_part_in_the_stand(mc, tmp_path):
    cache, db = make_log(tmp_path, points=[160, 500]), make_db(tmp_path)
    ref = mc.resolve_ref("7", mc.WclCache(cache))
    (P,) = mc.Ours(str(db)).parties(level=10)
    mc.gathers._KEYS.clear()
    mc.gathers._LOGS.clear()
    book = mc.gathers.Book(ref, [P])
    assert [(g["stand"], g["at_point"]) for g in book.log()] == [(18, 17), (46, None)]
    got = book.ours(P)[2]
    assert ((got["stand"] - P.start) / 1000, got["at_point"]) == (46, None)


def test_a_tank_that_never_stops_with_its_pack_is_reported(mc, tmp_path, monkeypatch):
    monkeypatch.setitem(globals(), "POINTS", [160, 400])      # the second pack stands far from where the tank does
    cache, db = make_log(tmp_path), make_db(tmp_path)
    ref = mc.resolve_ref("7", mc.WclCache(cache))
    (P,) = mc.Ours(str(db)).parties(level=10)
    mc.gathers._KEYS.clear()
    mc.gathers._LOGS.clear()
    book = mc.gathers.Book(ref, [P])
    why = "the tank never stops with the pack on it"
    assert [g["stand"] for g in book.log()] == [18, None] and book.log()[1]["how"] == why
    assert (book.ours(P)[2]["stand"], book.ours(P)[2]["why"]) == (None, why)
    win = mc.Windows("gather:2", 3, 29, None, None, None, None)
    win.bind(ref, [P])
    with pytest.raises(mc.Fail, match=why):
        win.ref(ref, [P])
    assert win.ours(P) is None and why in win.lines()[-1]
    logs, keys, _, notes = mc.kills.collect([str(db)], cache=cache)
    assert [s["places"][1]["to_stand"] for s in (logs[0], keys[0])] == [None, None]
    assert any(why in n for n in logs[0]["notes"]) and any(why in n for n in keys[0]["notes"])


def test_where_a_stand_begins(mc):
    """A halt too short, one without the pack, and the stand: the pack comes three seconds after the tank stops."""
    x = lambda t: 0 if t < 6 else 40 if t < 25 else 80  # noqa: E731
    track = [(t, x(t), 0) for t in range(60)]
    came = {"a": 28, "b": 28, "c": 99, "far": 99}
    place = lambda k, t: (x(t) if t >= came[k] else x(t) - 30, 0)  # noqa: E731
    standing = lambda pack, lo=0, hi=50: mc.phases.standing(track, pack, place, lo, hi)  # noqa: E731
    assert standing([("a", 40), ("b", 45), ("c", None)]) == 28
    assert standing([("a", 40), ("b", None), ("c", None), ("far", None)]) is None                    # half of the pack is not the pack
    assert standing([("a", 40), ("c", None), ("far", None)]) is None
    assert standing([("a", 40), ("c", 30), ("far", 30)]) == 30                                       # only the living count
    came.update(a=0)
    assert standing([("a", 40)]) == 6                                                                # the halt until 5 is one of the way
    assert mc.phases.standing(track, [("a", 40)], lambda k, t: None, 0, 50) is None
    shifts = [(t, x(t) + (12 if t >= 12 else 0), 0) for t in range(25)]                              # a few yards while it fights
    assert mc.phases.standing(shifts, [("a", 24)], place, 0, 24) == 6


def test_a_log_without_the_tanks_places_has_no_stand(mc, tmp_path):
    cache = make_log(tmp_path, placed=False)
    ref = mc.resolve_ref("7", mc.WclCache(cache))
    mc.gathers._LOGS.clear()
    book = mc.gathers.Book(ref, [])
    assert [(g["stand"], g["how"]) for g in book.log()] == [(None, "no positions of the tank")] * 2
    win = mc.Windows("gather:1", 3, 29, None, None, None, None)
    win.bind(ref, [])
    with pytest.raises(mc.Fail, match="no positions of the tank"):
        win.ref(ref)
