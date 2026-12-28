"""Offline tests for tools/mplus-compare/mplus-compare: a generated Warcraft Logs cache and a generated bots-events database,
no network, no model call.

Run: tools/mplus-compare/tests/selftest.sh
"""
from types import SimpleNamespace
import gzip
import importlib.machinery
import importlib.util
import json
import math
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from guides import write_guide

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "mplus-compare"
CODE, FIGHT, START = "AbCdEf", 1, 10_000
LOG0 = START - 8_000      # the log begins with the countdown, 8 s before the key's second 0


def load():
    loader = importlib.machinery.SourceFileLoader("mplus_compare_cli", str(CLI))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_compare_cli", loader))
    loader.exec_module(mod)
    return mod


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNTIME_ROOT", str(tmp_path / "rt"))
    monkeypatch.setenv("WOWDB2_DATA_DIR", str(tmp_path / "no-db2"))
    monkeypatch.setenv("MPLUS_COMPARE_STORE", str(tmp_path / "store"))
    monkeypatch.setenv("MPLUS_RUN_DUNGEONS", str(tmp_path / "dungeons"))
    return tmp_path


@pytest.fixture
def mc(env):
    return load()


def page(cache, n, query, data):
    cache.mkdir(parents=True, exist_ok=True)
    (cache / f"{n:040d}.json.gz").write_bytes(gzip.compress(json.dumps({"query": query, "fetched": 0, "data": data}).encode()))


def ev_query(dtype, host, s, e, extra=""):
    return ('{ reportData { report(code: "%s") { events(dataType: %s, hostilityType: %s, fightIDs: [%d], startTime: %d, endTime: %d%s, '
            'limit: 10000) { data nextPageTimestamp } } } }' % (CODE, dtype, host, FIGHT, s, e, extra))


def events(evs):
    return {"reportData": {"report": {"events": {"data": evs, "nextPageTimestamp": None}}}}


def ms(t):
    return START + int(t * 1000)


def make_cache(root, placed=True):
    """A reference fight: tank actor 1 (Monk-Brewmaster), healer 2 (Shaman-Restoration), dps 3 (Warrior-Arms); creatures 10.x."""
    cache = root / "wcl"
    actors = [{"id": 1, "gameID": 1, "name": "T", "type": "Player", "subType": "Monk"},
              {"id": 2, "gameID": 2, "name": "H", "type": "Player", "subType": "Shaman"},
              {"id": 3, "gameID": 3, "name": "D", "type": "Player", "subType": "Warrior"},
              {"id": 10, "gameID": 500, "name": "Brute", "type": "NPC", "subType": "NPC"}]
    page(cache, 1, '{ reportData { report(code: "%s") { masterData { actors { id gameID name type subType petOwner } abilities { gameID name } } } } }' % CODE,
         {"reportData": {"report": {"masterData": {"actors": actors, "abilities": [{"gameID": 100, "name": "Slam"},
                                                                                     {"gameID": 119582, "name": "Purifying Brew"}]}}}})
    pd = {"tanks": [{"id": 1, "type": "Monk", "specs": [{"spec": "Brewmaster"}]}],
          "healers": [{"id": 2, "type": "Shaman", "specs": [{"spec": "Restoration"}]}],
          "dps": [{"id": 3, "type": "Warrior", "specs": [{"spec": "Arms"}]}]}
    page(cache, 2, '{ reportData { report(code: "%s") { playerDetails(fightIDs: [%d], includeCombatantInfo: true) } } }' % (CODE, FIGHT),
         {"reportData": {"report": {"playerDetails": {"data": {"playerDetails": pd}}}}})
    # DamageDone: the dps hits 10 creatures from 20 s, 1000 per hit, one hit per s per creature for 10 s
    at = lambda x: {"x": 0, "y": x * 100, "resourceActor": 2} if placed else {}     # the creature's place, x yd of the world
    dd = [{"timestamp": ms(20 + s), "type": "damage", "sourceID": 3, "targetID": 10, "targetInstance": i, "abilityGameID": 100,
           "amount": 1000, "hitType": 1, **at(300)} for s in range(10) for i in range(10)]
    dd += [{"timestamp": ms(70), "type": "damage", "sourceID": 3, "targetID": 10, "targetInstance": 10, "abilityGameID": 100, "amount": 1000, "hitType": 1, **at(600)}]
    page(cache, 3, ev_query("DamageDone", "Friendlies", LOG0, START + 100_000), events(dd))
    casts = [{"timestamp": ms(20 + s), "type": "cast", "sourceID": 3, "abilityGameID": 100} for s in range(10)]
    casts += [{"timestamp": ms(31), "type": "cast", "sourceID": 1, "abilityGameID": 119582,
               **({"x": 0, "y": 30_500, "resourceActor": 1} if placed else {})}]     # the tank at the gather's marked point
    page(cache, 4, ev_query("Casts", "Friendlies", LOG0, START + 100_000), events(casts))
    # the tank: window 28-60 s; 10 landed swings of 100 (amount), 2 dodges; pool in 400, 2 ticks of 10; heal 300
    dt = [{"timestamp": ms(30 + i), "type": "damage", "sourceID": 10, "targetID": 1, "abilityGameID": 1, "amount": 100, "hitType": 1}
          for i in range(10)]
    dt += [{"timestamp": ms(41 + i), "type": "damage", "sourceID": 10, "targetID": 1, "abilityGameID": 1, "amount": 0, "hitType": 7}
           for i in range(2)]
    dt += [{"timestamp": ms(45 + i), "type": "damage", "sourceID": 1, "targetID": 1, "abilityGameID": 124255, "amount": 10}
           for i in range(2)]
    page(cache, 5, ev_query("DamageTaken", "Friendlies", LOG0, START + 100_000), events(dt))
    hl = [{"timestamp": ms(32), "type": "absorbed", "sourceID": 1, "targetID": 1, "abilityGameID": 115069, "amount": 400},
          {"timestamp": ms(33), "type": "heal", "sourceID": 2, "targetID": 1, "abilityGameID": 1064, "amount": 300}]
    page(cache, 6, ev_query("Healing", "Friendlies", LOG0, START + 100_000), events(hl))
    # a filtered page never counts as coverage
    page(cache, 7, ev_query("Interrupts", "Friendlies", LOG0, START + 100_000, ', filterExpression: "ability.id in (1)"'), events([]))
    store = root / "store" / "test-dungeon"
    store.mkdir(parents=True)
    (store / "123.json").write_text(json.dumps({"run_id": 123, "mythic_level": 10, "clear_time_ms": 100_000, "roster": [], "pulls": [],
                                                "wcl": {"report": CODE, "fight": FIGHT, "report_start_ms": 0, "fight_start_ms": LOG0,
                                                        "fight_end_ms": START + 100_000}}))
    halls = write_guide(root / "dungeons", "test-dungeon", [(12, "hall", {s: (500, 300, 0) for s in range(11, 21)}, (305, 0)),
                                                            (21, "far", {21: (500, 600, 0)}, (605, 0))], logs=(123,))
    (root / "dungeons" / "test-dungeon.toml").write_text(f'name = "Test"\nmap = 77\nchallenge_mode = 9\nreference = "test-dungeon"\nguide = "{halls}"\n'
                                                          '[[place]]\nname = "hall"\n')
    return cache


SCHEMA = """create table bot (guid integer primary key, name text, race int, class int);
create table event (id integer primary key, run_id int, t int, guid int, subsystem text, feature text, type text, by text,
  map int, x real, y real, z real, level int, payload text, attempt_id int, trip_id int);
create index event_guid_t on event (guid, t);"""
T0 = 1_000_000


def make_db(root, wipe_at=None):
    """One +10 party (suffix 'qa'): tank 1 Brewmaster, healer 2 Restoration, dps 3 Arms; key start T0. Gather "hall" (chain 12): struck
    from +20 s, the tank stops with its creatures from +30 s; gather "far" (chain 21): struck at +200 s, the tank never near it."""
    p = root / "ours.sqlite"
    con = sqlite3.connect(p)
    con.executescript(SCHEMA + """create table run (run_id integer primary key, started_ms integer, build text, label text);
        create table if not exists encounter (id integer primary key, run_id integer, map integer, instance_id integer, difficulty integer,
          encounter_id integer, name text, opened_ms integer, ended_ms integer, result text);
        create table if not exists encounter_player (encounter integer, guid integer, spec integer);
        create table unit (id integer primary key, guid text, low int, entry int, name text);
        create table creature_sample (run_id int, t int, instance_id int, unit int, x int, y int, o int, hp int, max_hp int);
        insert into run values (1, 1, 'abc', '');""")
    for i, (guid, x, at) in enumerate([*((f"C{i}", 305, 20) for i in range(5)), ("D0", 600, 200)], 100):
        con.execute("insert into unit values (?,?,?,500,'Brute')", (i, guid, i))
        con.executemany("insert into creature_sample values (1,?,7,?,?,0,0,10,10)", [(T0 + t * 1000, i, x * 100) for t in range(at, at + 25)])
    con.executemany("insert into bot values (?,?,?,?)", [(1, "Tankqa", 1, 10), (2, "Healqa", 1, 7), (3, "Dpsqa", 1, 1)])
    rows = []

    def ev(t, guid, sub, feat, typ, payload, x=None, y=None):
        rows.append((1, T0 + int(t * 1000), guid, sub, feat, typ, x, y, json.dumps(payload)))
    for g, sid in ((1, 268), (2, 264), (3, 71)):
        ev(-100, g, "Combat", "spec", "spec_set", {"to": sid})
        ev(0, g, "Group", "run", "enter", {"group": "Party-1", "instance_id": 7})
    ev(5, None, "Group", "run", "keystone", {"group": "Party-1", "instance_id": 7, "result": "running", "level": 10, "challenge_mode": 9, "elapsed_ms": 5000})
    ev(15, 1, "Group", "pull", "chain", {"chain": 12, "result": "begin", "pack": 17})
    ev(30, 1, "Group", "pull", "chain", {"chain": 12, "result": "stand"})
    ev(200, 1, "Group", "pull", "chain", {"chain": 21, "result": "begin", "pack": 15})
    # the dps: 5 creatures, 500 per hit, 10 s from +20 s; one cast per s
    for s in range(10):
        for i in range(5):
            ev(20 + s, 3, "Combat", "damage", "done", {"spell": 100, "amount": 500, "target_entry": 500, "target_guid": f"C{i}"})
        ev(20 + s, 3, "Combat", "rotation", "cast_verified", {"spell": 100})
    ev(25.5, 3, "Combat", "rotation", "cast_unverified", {"spell": 100, "why": "target_gone"})
    # the tank, window 27-59 s: 10 landed swings original 80, staggered 40, health_removed 40; 2 dodges; ticks 5;
    # cleared 100 by Purifying Brew; heal 200 on the tank
    for i in range(10):
        ev(31 + i, 1, "Combat", "damage", "taken", {"spell": 0, "source_entry": 500, "source": "Brute", "outcome": "normal",
                                                     "original": 80, "staggered": 40, "health_removed": 40, "front": i % 2 == 0})
    for i in range(2):
        ev(42 + i, 1, "Combat", "damage", "taken", {"spell": 0, "source_entry": 500, "source": "Brute", "outcome": "dodge"})
    ev(45, 1, "Combat", "damage", "taken", {"spell": 124255, "health_removed": 5, "original": 69, "absorbed": 64, "absorbs": "1300642:64"})
    ev(46, 1, "Combat", "damage", "stagger_cleared", {"spell": 119582, "amount": 100})
    # the creatures of the gathers: the spawn of each of ours
    for i in range(5):
        ev(15, 1, "Group", "pull", "engaged", {"guid": f"C{i}", "spawn_id": 11 + i, "entry": 500})
    ev(200, 1, "Group", "pull", "engaged", {"guid": "D0", "spawn_id": 21, "entry": 500})
    ev(200, 3, "Combat", "damage", "done", {"spell": 100, "amount": 500, "target_entry": 500, "target_guid": "D0"})
    ev(47, 2, "Combat", "heal", "done", {"spell": 1064, "target": "Tankqa", "effective": 200})
    for i, (x, y) in enumerate([(0, 0), (7, 0), (14, 0), (21, 0)]):
        ev(16 + i, 1, "Combat", "target", "decision", {}, x, y)
    for t in range(16, 46):   # the tank's places at its casts: it walks to where it stands at +30 s
        ev(t + .0, 1, "Combat", "rotation", "cast_verified", {"spell": 100780}, min(t, 30) * 10, 0)
    ev(201, 1, "Combat", "rotation", "cast_verified", {"spell": 100780}, 300, 0)
    if wipe_at is not None:
        ev(wipe_at, None, "Group", "wipe", "wipe", {"group": "Party-1", "result": "detected"})
    con.executemany("insert into event (run_id, t, guid, subsystem, feature, type, x, y, payload) values (?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    return p


def run(env, *args):
    r = subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": ""}, cwd=str(env))
    return r


def test_combat_seconds_and_suffix(mc):
    assert mc.combat_seconds([0, 1, 2, 10, 11]) == 3 + 2
    assert mc.combat_seconds([]) == 0
    assert mc.common_suffix(["Viadokqa", "Kukokarnqa"]) == "qa"


def test_coverage_and_players(mc, env):
    cache = make_cache(env)
    wc = mc.WclCache(cache)
    ref = mc.resolve_ref("123", wc)
    assert {p["spec"] for p in ref.players().values()} == {"Monk-Brewmaster", "Shaman-Restoration", "Warrior-Arms"}
    assert ref.by_role("tank") == [1]
    assert len(ref.events("DamageDone", "Friendlies", 20, 30)) == 100
    with pytest.raises(mc.Fail, match="does not cover Interrupts/Friendlies"):
        ref.events("Interrupts", "Friendlies", 0, 50)
    assert (env / "rt" / "cache" / "mplus-compare" / "wcl-index.json").is_file()
    # CODE#FIGHT resolves through the stored run too
    assert mc.resolve_ref(f"{CODE}#{FIGHT}", wc).zero_ms == START


def test_parties_and_windows(mc, env):
    o = mc.Ours(str(make_db(env, wipe_at=100)))
    (P,) = o.parties(level=10)
    assert P.suffix == "qa" and P.start == T0
    assert {m["spec"]: m["role"] for m in P.members.values()} == {"Monk-Brewmaster": "tank", "Shaman-Restoration": "healer",
                                                                  "Warrior-Arms": "dps"}
    assert o.parties(level=11) == []
    w = mc.Windows("run", 3, 29, None, None, None, None).ours(P)
    assert (w.lo, w.hi) == (T0, T0 + 100_000)
    # the reference's run window is its whole fight; with --pulls it ends at the first boss pull
    ref = SimpleNamespace(record={"pulls": [{"fight_start_s": 240.0}, {"fight_start_s": 900.0}]}, end_ms=1_801_000,
                          fs=lambda ts: ts / 1000 - 9, of_fight=lambda s: s - 8)
    assert mc.Windows("run", 3, 29, None, None, None, None).ref(ref).hi == 1792
    assert mc.Windows("run", 3, 29, 10, None, None, None).ref(ref).hi == 232
    assert mc.Windows("run", 3, 29, None, 125, None, None).ref(ref).hi == 125
    ref123 = mc.resolve_ref("123", mc.WclCache(make_cache(env)))
    first = mc.Windows("gather:1", 3, 29, None, None, None, None)
    first.bind(ref123, [P])
    g = first.ours(P)
    assert (g.stand, g.lo, g.chain) == (T0 + 30_000, T0 + 27_000, 12)
    # gather 2 is "far": the tank is never near its creature, so it has no stand and no window, and the report says so
    w2 = mc.Windows("gather:2", 3, 29, None, None, None, None)
    w2.bind(ref123, [P])
    assert w2.ours(P) is None
    assert "no stand" in w2.lines()[-1] and "the tank never stops with the pack on it" in w2.lines()[-1]
    with pytest.raises(mc.Fail):
        mc.Windows("bogus", 3, 29, None, None, None, None)


def test_audit_cli(env):
    make_cache(env)
    db = make_db(env)
    r = run(env, "audit", "--ref", "123", "--ours", str(db), "--window", "0-60", "--cache", str(env / "wcl"), "--json")
    assert r.returncode == 0, r.stderr
    doc = json.loads(r.stdout)
    sec = doc["sections"][0]
    # reference Arms: 100 hits x 1000 over 10 in-combat s = 10000/s; ours: 50 x 500 over 10 s = 2500/s
    rows = {row[0]: row for row in sec["tables"][0]["rows"]}
    assert rows["Warrior-Arms"][3] == pytest.approx(10000)
    assert rows["Warrior-Arms"][6] == pytest.approx(2500)
    assert sec["headline"]["Warrior-Arms ratio"] == pytest.approx(0.25)
    assert doc["gaps"] and doc["gaps"][0]["section"] == "audit"


def test_survival_pool(env):
    make_cache(env)
    db = make_db(env)
    r = run(env, "survival", "--ref", "123", "--ours", str(db), "--ref-stand", "31", "--ref-begin", "16", "--cache", str(env / "wcl"),
            "--json")
    assert r.returncode == 0, r.stderr
    sec = json.loads(r.stdout)["sections"][0]
    terms = {row[0]: row for row in sec["tables"][0]["rows"]}
    dur = 32
    # reference: taken 1000 + ticks 20; pool in 400, ticks 20, pool change 0 -> cleared 380; heal 300
    assert terms["Stagger cleared share"][1] == pytest.approx(380 / 400)
    assert sec["headline"]["effective loss ref /s"] == pytest.approx((1020 - 20 + 400 - 380 - 300) / dur)
    # ours: taken 405 (ticks 5), staggered 400, cleared 100, heal 200, over 32 alive s
    assert sec["headline"]["effective loss ours /s"] == pytest.approx((405 - 5 + 400 - 100 - 200) / 32)
    assert terms["Stagger cleared share"][2] == pytest.approx(0.25)
    assert terms["absorbs other than the pool /s"][2] == pytest.approx(64 / 32)      # a shield on a Stagger tick; it is no incoming damage
    assert terms["incoming after mitigation /s"][2] == pytest.approx(800 / 32)


def test_the_hits_of_a_log_apart_by_the_aura_on_the_target_and_the_creatures_struck(mc):
    """Player 2 strikes creature 50 and 51 at once at 10 s and 50 alone at 20 s; its aura 208086 stands on 50 from 5 to 15 s. Another player's
    aura is not its own, and a page that also asks for a type is not every event of the aura."""
    def fight(filters):
        f = mc.RefFight.__new__(mc.RefFight)
        f.start_ms, f.end_ms, f.zero_ms, f.fight, f.code, f.label = 0, 30_000, 0, 1, "Xy", "Xy#1"
        f.players, f.owner = lambda: {2: {"spec": "Warrior-Arms"}, 3: {"spec": "Rogue-Outlaw"}}, dict
        ev = lambda t, kind, source, target: dict(timestamp=t, type=kind, sourceID=source, targetID=target, abilityGameID=208086)  # noqa: E731
        got = [ev(5000, "applydebuff", 2, 50), ev(6000, "applydebuff", 3, 51), ev(15000, "removedebuff", 2, 50)]
        f.pages = {"a": 'events(dataType: All, fightIDs: [1], filterExpression: "%s", limit: 10000)' % filters}
        f.cache = SimpleNamespace(dir=filters, page=lambda n: {"data": events(got)})
        return f
    rows = fight("ability.id in (334783,208086)").creature_aura(208086, 30)
    assert mc.aura_up(rows[2, "50.0"], 10) and not mc.aura_up(rows[2, "50.0"], 20) and not mc.aura_up(rows[2, "51.0"], 10)
    for other in ("ability.id in (1208086)", "ability.id in (208086) and type = 'cast'"):
        with pytest.raises(mc.Fail, match="no events of aura 208086 on creatures"):
            fight(other).creature_aura(208086, 30)
    blow = (False, 845)
    assert mc.strikes([(10, blow, "50"), (10.03, blow, "51"), (20, blow, "50"), (20, (True, 845), "51")]) == \
        {(10, blow, "50"): 2, (10.03, blow, "51"): 2, (20, blow, "50"): 1, (20, (True, 845), "51"): 1}


def test_align_takes_a_boss_as_its_window(env):
    make_cache(env)
    r = run(env, "align", "--ref", "123", "--window", "boss:77", "--on", "500", "--cache", str(env / "wcl"))
    assert r.returncode == 2 and "the reference has no blow on a boss 77" in r.stderr


def test_uncovered_window_fails_loudly(env):
    make_cache(env)
    db = make_db(env)
    r = run(env, "kicks", "--ref", "123", "--ours", str(db), "--window", "0-50", "--cache", str(env / "wcl"))
    assert r.returncode == 2
    assert "mplus-compare: the Warcraft Logs cache does not cover Casts/Enemies" in r.stderr


def test_reference_only(env):
    make_cache(env)
    r = run(env, "census", "--ref", "123", "--window", "0-60", "--cache", str(env / "wcl"))
    assert r.returncode == 0, r.stderr
    assert "Warrior-Arms: casts per minute" in r.stdout


def test_ranked_gaps_weight(mc):
    s = mc.Section("x", "x")
    s.gap("big", 100.0, 50.0, "g", "src")
    s.gap("small", 1.0, 0.0, "g", "src")
    s.gap("ahead", 10.0, 20.0, "g", "src")
    ranked = mc.ranked_gaps([s])
    assert [g["what"] for g in ranked] == ["big", "small"]


def test_category_table_first(mc):
    sp = mc.Spells(db2=False)
    assert sp.category(109132, 268) == "mobility"
    assert sp.category(119582, 268) == "mitigation/control"
    assert sp.category(121253, 268) == "tag/damage"
    assert sp.category(999999, 268) == "other"


# ---------------------------------------------------------------- tank-position

class FakeRef:
    """positions() rows [t, x, y, facing, hp, maxhp] per "id.instance"; the same near() as RefFight."""

    def __init__(self, mc, pos):
        self.pos = pos
        self.near = lambda key, t, tol=1.0: mc.RefFight.near(self, key, t, tol)

    def positions(self):
        return self.pos

    def master(self):
        return {1: {"type": "Player"}, 10: {"type": "NPC"}, 11: {"type": "Pet"}}, {}

    def players(self):
        return {1: {"role": "tank"}}


def walk(t0, t1, x0, v, facing, step=0.5):
    n = int(round((t1 - t0) / step))
    return [[t0 + i * step, x0 + v * i * step, 0.0, facing, 100, 100] for i in range(n + 1)]


def test_tank_motion_direction_and_gaps(mc):
    fwd = FakeRef(mc, {"1.0": walk(0, 10, 0, 8.0, 0.0)})
    assert mc.tank_motion(fwd, "1.0", 5.0) == pytest.approx((8.0, 0.0))
    back = FakeRef(mc, {"1.0": walk(0, 10, 0, 8.0, 3.14159)})
    v, d = mc.tank_motion(back, "1.0", 5.0)
    assert v == pytest.approx(8.0) and abs(d) == pytest.approx(180, abs=0.1)
    side = FakeRef(mc, {"1.0": walk(0, 10, 0, 8.0, -1.5707963)})
    assert mc.tank_motion(side, "1.0", 5.0)[1] == pytest.approx(90, abs=0.1)
    still = FakeRef(mc, {"1.0": walk(0, 10, 0, 0.0, 0.0)})
    assert mc.tank_motion(still, "1.0", 5.0) == (0.0, None)
    # a Roll: 40 yd in one sample step is a gap, not 80 yd/s
    roll = FakeRef(mc, {"1.0": [[4.5, 0, 0, 0, 100, 100], [5.0, 40, 0, 0, 100, 100], [5.5, 41, 0, 0, 100, 100]]})
    assert mc.tank_motion(roll, "1.0", 5.0) == (None, None)
    # a sample gap: nothing between 3 and 9 s
    gap = FakeRef(mc, {"1.0": [[3.0, 0, 0, 0, 100, 100], [9.0, 10, 0, 0, 100, 100]]})
    assert mc.tank_motion(gap, "1.0", 6.0) == (None, None)


def test_pack_around(mc):
    tank = [5.0, 0.0, 0.0, 0.0, 100, 100]    # facing +x
    ref = FakeRef(mc, {"10.0": [[5.0, 5, 0, 0, 50, 100]],      # in front, close
                       "10.1": [[5.0, -4, 0, 0, 50, 100]],     # behind, close
                       "10.2": [[5.0, 20, 0, 0, 50, 100]],     # within 30, not close
                       "10.3": [[5.0, 50, 0, 0, 50, 100]],     # out of range
                       "10.4": [[5.0, 3, 0, 0, 0, 100]],       # dead
                       "10.5": [[5.0, 0, 3, 0, 50, 100]]})
    n30, w8, behind, spread, cd, ca = mc.pack_around(ref, tank, list(ref.pos), 5.0)
    assert (n30, w8, behind) == (4, 3, 1)
    assert cd == pytest.approx(math.hypot(21 / 4, 3 / 4))
    assert mc.pack_around(ref, tank, [], 5.0) == (0, 0, 0, None, None, None)


def test_tank_position_rows_and_summary(mc):
    pos = {"1.0": walk(0, 10, 0, 12.0, 0.0) + walk(10.5, 30, 120, 0.0, 0.0)}
    ref = FakeRef(mc, pos)
    for i in range(4):   # four creatures arrive within 8 yd of the tank two seconds after the stand at 10 s
        pos[f"10.{i}"] = [[t / 2, 120 + 4 + i if t >= 24 else 120 + 25, 0.0, 0.0, 100, 100] for t in range(0, 60)]
    pos["11.0"] = [[5.0, 1, 0, 0, 100, 100]]   # not an NPC actor: ignored
    rows = mc.tank_position_rows(ref, 1, 4.0, 20.0)
    assert [r["t"] for r in rows][:3] == [4.0, 4.5, 5.0]
    assert rows[0]["speed"] == pytest.approx(12.0) and rows[0]["dir"] == pytest.approx(0.0, abs=0.01)
    ph = mc.phase_summary(rows, 10.0)
    assert ph["walk"]["speed"] == pytest.approx(12.0)
    assert ph["walk"]["forward"] == 1.0 and ph["walk"]["strafe"] == 0.0
    assert ph["stand"]["pack"] == 4
    assert ph["stand"]["t90"] == pytest.approx(2.0)
    assert ph["stand"]["spread"][0] is not None


def add_positions(env, along="x", facing=0):
    cache = env / "wcl"
    ev = []
    for i in range(0, 80):    # fight 0-40 s, one sample per 0.5 s: the tank walks to x=120 by 10 s, then stands
        t = i / 2
        ev.append({"timestamp": ms(t), "type": "cast", "sourceID": 1, "sourceInstance": 0, "resourceActor": 1,
                   "x": 0, "y": 0, along: int(min(t, 10) * 1200), "facing": facing, "hitPoints": 100, "maxHitPoints": 100})
        ev.append({"timestamp": ms(t), "type": "cast", "sourceID": 10, "sourceInstance": 0, "resourceActor": 1,
                   "x": int(min(t, 10) * 1200) + 500, "y": 0, "facing": 0, "hitPoints": 100, "maxHitPoints": 100})
    page(cache, 9, ev_query("Resources", "Friendlies", LOG0, START + 100_000), events(ev))


def test_tank_position_cli_reference_only(env):
    make_cache(env)
    add_positions(env)
    r = run(env, "tank-position", "--ref", "123", "--ref-begin", "4", "--ref-stand", "10", "--cache", str(env / "wcl"), "--json")
    assert r.returncode == 0, r.stderr
    sec = json.loads(r.stdout)["sections"][0]
    rows = {row[0]: row for row in sec["tables"][0]["rows"]}
    assert rows[6.0][1:5] == ["walk", pytest.approx(12.0), 0, 1]
    assert rows[12.0][1] == "stand" and rows[12.0][2] == pytest.approx(0.0)
    assert sec["headline"]["walk median yd/s"] == pytest.approx(12.0)


def test_tank_position_reads_the_facing_clockwise(env):
    make_cache(env)
    add_positions(env, "y", -157)    # walks along +y with its face to +y: Warcraft Logs writes -pi/2
    r = run(env, "tank-position", "--ref", "123", "--ref-begin", "4", "--ref-stand", "10", "--cache", str(env / "wcl"), "--json")
    assert r.returncode == 0, r.stderr
    rows = {row[0]: row for row in json.loads(r.stdout)["sections"][0]["tables"][0]["rows"]}
    assert rows[6.0][3] == pytest.approx(0, abs=1)


def test_tank_position_ours_lacks_positions(env):
    make_cache(env)
    add_positions(env)
    db = make_db(env)
    r = run(env, "tank-position", "--ref", "123", "--ours", str(db), "--ref-begin", "4", "--ref-stand", "10", "--cache", str(env / "wcl"))
    assert r.returncode == 0, r.stderr
    assert "ours: no positions in telemetry (needs" in r.stdout


def test_tank_position_ours_from_the_samples(env):
    """The tank walks 7 yd/s along x to its stand at +30 s and faces that way; one creature follows 4 yd behind it."""
    make_cache(env)
    add_positions(env)
    db = make_db(env)
    con = sqlite3.connect(db)
    con.executescript("""create table member_sample (run_id int, t int, guid int, instance_id int, x int, y int, o int, hp int, max_hp int);
        insert into unit values (5, 'C5', 5, 500, 'Brute');""")
    for i in range(0, 90):
        x = min(i, 60) * 500
        con.execute("insert into member_sample values (1,?,1,7,?,0,0,10,10)", (T0 + i * 500, x))
        if i % 2 == 0:
            con.execute("insert into creature_sample values (1,?,7,5,?,0,0,10,10)", (T0 + i * 500, x - 400))
    con.commit()
    con.close()
    r = run(env, "tank-position", "--ref", "123", "--ours", str(db), "--ref-begin", "4", "--ref-stand", "10", "--cache", str(env / "wcl"), "--json")
    assert r.returncode == 0, r.stderr
    sec = json.loads(r.stdout)["sections"][0]
    table = next(t for t in sec["tables"] if t["title"].startswith("Ours per phase"))
    phases = {row[1]: row for row in table["rows"]}
    assert phases["walk"][3] == pytest.approx(10, abs=0.1) and phases["walk"][5] == 100
    assert phases["stand"][9] == 6 and phases["stand"][10] == 0
    assert "no positions" not in r.stdout


def test_tank_position_without_cached_positions_stops(env):
    make_cache(env, placed=False)
    r = run(env, "tank-position", "--ref", "123", "--ref-begin", "4", "--ref-stand", "10", "--cache", str(env / "wcl"))
    assert r.returncode == 2
    assert "carries positions" in r.stderr


# ---------------------------------------------------------------- accept

def make_accept_cache(root):
    """make_cache plus one boss pull (fight 10-70 s): 'Big' (entry 501) begins Slam at 5, 25 and 45 s of the pull, each hit
    1000 on the tank and 100 on the healer; the 'Brute' (entry 500) is trash worth 10 forces."""
    cache = make_cache(root)
    page(cache, 20, '{ reportData { report(code: "%s") { masterData { actors { id gameID name type subType } abilities { gameID name } } } } }' % CODE,
         {"reportData": {"report": {"masterData": {"actors": [{"id": 11, "gameID": 501, "name": "Big", "type": "NPC", "subType": "Boss"}],
                                                     "abilities": [{"gameID": 900, "name": "Boss Slam"}]}}}})
    at = (15, 35, 55)
    page(cache, 21, ev_query("Casts", "Enemies", LOG0, START + 100_000),
         events([{"timestamp": ms(t), "type": "begincast", "sourceID": 11, "abilityGameID": 900} for t in at]))
    hits = [{"timestamp": ms(t), "type": "damage", "sourceID": 11, "targetID": who, "abilityGameID": 900, "amount": amount}
            for t in at for who, amount in ((1, 1000), (2, 100))]
    page(cache, 22, ev_query("DamageTaken", "Friendlies", LOG0, START + 100_000, ", x: 1"), events(hits))
    (root / "store" / "test-dungeon" / "123.json").write_text(json.dumps({
        "run_id": 123, "mythic_level": 10, "clear_time_ms": 100_000, "roster": [], "affixes": [], "dungeon": {"wow_instance_id": 1}, "total_enemy_forces": 10,
        "enemies": [{"npc_id": 500, "enemy_forces_value": 10, "count": 1}],
        "pulls": [{"boss": "Big", "wow_encounter_id": 77, "is_success": True, "fight_start_s": 18, "fight_end_s": 78}],
        "wcl": {"report": CODE, "fight": FIGHT, "report_start_ms": 0, "fight_start_ms": LOG0, "fight_end_ms": START + 100_000}}))
    return cache


def make_accept_db(root, pull_s=60, result="kill", amount=1000, casts=(5, 25, 45), encounter=True):
    """make_db plus the trash kill and the party's boss pull at key +100 s."""
    p = make_db(root)
    con = sqlite3.connect(p)
    con.executescript("""create table if not exists encounter (id integer primary key, run_id int, map int, instance_id int, encounter_id int,
      opened_ms int, ended_ms int, result text); create table if not exists encounter_player (encounter int, guid int);""")

    def ev(t, guid, sub, feat, typ, payload):
        con.execute("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,?,?,?,?,?)",
                    (T0 + int(t * 1000), guid, sub, feat, typ, json.dumps(payload)))
    ev(50, 1, "Group", "pull", "kill", {"group": "Party-1", "entry": 500, "guid": "C0"})
    if encounter:
        con.execute("insert into encounter (id, run_id, map, instance_id, encounter_id, opened_ms, ended_ms, result) values (1, 1, 1, 7, 77, ?, ?, ?)", (T0 + 100_000, T0 + 100_000 + pull_s * 1000, result))
        con.executemany("insert into encounter_player (encounter, guid) values (1, ?)", [(1,), (2,), (3,)])
    for t in casts:
        ev(100 + t, None, "Combat", "timeline", "enemy_cast_begin", {"spell": 900, "caster_entry": 501, "instance_id": 7})
        for guid, a in ((1, amount), (2, amount // 10)):
            ev(100 + t, guid, "Combat", "damage", "taken", {"spell": 900, "source_entry": 501, "original": a})
    ev(300, None, "Group", "run", "end", {"group": "Party-1", "ended_by": "finished"})
    con.commit()
    con.close()
    return p


def accept(env, db, *args):
    r = run(env, "accept", "--ref", "123", "--ours", str(db), "--cache", str(env / "wcl"), "--json", str(env / "acc.json"), *args)
    doc = json.loads((env / "acc.json").read_text()) if r.returncode in (0, 1) else None
    return r, doc


def verdicts(doc):
    return {p["point"].split("run 1 qa: ")[-1]: p["verdict"] for p in doc["points"]}


def test_accept_pass(env):
    make_accept_cache(env)
    r, doc = accept(env, make_accept_db(env))
    assert r.returncode == 0, r.stdout + r.stderr
    assert set(verdicts(doc).values()) == {"pass"}
    k = doc["keystone"][0]
    assert (k["finished"], k["time"], k["forces"], k["deaths"]) == (True, 160.0, 10, 0)
    c = doc["casts"][0]
    assert (c["ours_casts"], c["expected_casts"], c["ours_first"], c["ours_interval"]) == (3, 3, 5.0, 20.0)
    assert doc["damage"][0]["specs"]["Monk-Brewmaster"]["ratio"] == pytest.approx(1.0)
    assert "Keystone per party" in r.stdout


def add_keystone_rows(db, *rows, group="Party-1", instance=7):
    """(seconds, type, payload) Group.run.keystone_* rows of the party, about its leader."""
    con = sqlite3.connect(db)
    for t, typ, payload in rows:
        con.execute("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,1,'Group','run',?,?)",
                    (T0 + int(t * 1000), typ, json.dumps({"group": group, "instance_id": instance, **payload})))
    con.commit()
    con.close()
    return db


def forces_row(t, forces):
    return (t, "keystone_forces", {"forces": forces, "forces_need": 12, "elapsed_ms": int(t * 1000)})


def complete_row(t, elapsed_ms, limit_ms=1_921_000, in_time=True):
    return (t, "keystone_complete", {"elapsed_ms": elapsed_ms, "limit_ms": limit_ms, "in_time": in_time, "deaths": 2,
                                     "penalty_s": 10.0, "forces": 12, "forces_need": 12})


def keystone(env, *rows, args=()):
    make_accept_cache(env)
    r, doc = accept(env, add_keystone_rows(make_accept_db(env), *rows), *args)
    return r, doc["keystone"][0]


def test_accept_server_completed_in_time(env):
    r, k = keystone(env, forces_row(50, 4), forces_row(150, 12), complete_row(170, 180_000))
    assert r.returncode == 0, r.stdout + r.stderr
    assert (k["reading"], k["finished"], k["verdict"], k["time"], k["penalty"], k["deaths"], k["forces"], k["forces_need"]) == \
        ("server rows", True, "pass", 180.0, 10.0, 2, 12, 12)
    assert (k["bosses_killed"], k["unknown_entries"], k["note"]) == (1, [], None)
    assert "server rows" in r.stdout


def test_accept_server_completed_over_the_limit(env):
    r, k = keystone(env, complete_row(170, 180_000, limit_ms=175_000, in_time=False), args=("--limit-sec", "175"))
    assert r.returncode == 1, r.stderr
    assert (k["finished"], k["verdict"], k["time"], k["note"]) == (True, "fail", 180.0, None)


def test_accept_server_not_completed(env):
    # another party's and another instance's rows are not this party's
    make_accept_cache(env)
    db = add_keystone_rows(make_accept_db(env), forces_row(50, 4), forces_row(150, 9),
                           (60, "keystone_penalty", {"penalty_s": 5.0, "deaths": 1}),
                           (90, "keystone_penalty", {"penalty_s": 10.0, "deaths": 2}))
    add_keystone_rows(db, complete_row(170, 180_000), group="Party-2")
    add_keystone_rows(db, complete_row(171, 180_000), instance=8)
    r, doc = accept(env, db)
    k = doc["keystone"][0]
    assert r.returncode == 1, r.stderr
    assert (k["reading"], k["finished"], k["verdict"], k["time"], k["forces"], k["forces_need"], k["penalty"], k["deaths"],
            k["ended"]) == ("server rows", False, "fail", None, 9, 12, 10.0, 2, "run ended")


def test_accept_server_not_completed_without_penalty_rows(env):
    _, k = keystone(env, forces_row(50, 4))
    assert (k["finished"], k["penalty"], k["deaths"], k["forces"]) == (False, 0, 0, 4)


def test_accept_old_archive_is_estimated(env):
    # a penalty row alone leaves the present reading
    r, k = keystone(env, (60, "keystone_penalty", {"penalty_s": 5.0, "deaths": 1}))
    assert r.returncode == 0, r.stdout + r.stderr
    assert (k["reading"], k["finished"], k["time"], k["forces"], k["forces_need"], k["deaths"]) == \
        ("kill estimate", True, 160.0, 10, 10, 0)


def test_accept_server_limit_disagreement_is_noted(env):
    r, k = keystone(env, complete_row(170, 180_000, limit_ms=170_000, in_time=False))
    assert r.returncode == 0, r.stdout + r.stderr
    assert k["verdict"] == "pass"
    assert "limit 170 s, not in time; judged against 1921 s" in k["note"] and k["note"] in r.stdout


def test_accept_fail_and_scaling(env):
    make_accept_cache(env)
    r, doc = accept(env, make_accept_db(env, amount=2000), "--limit-sec", "150")
    assert r.returncode == 1, r.stderr
    v = verdicts(doc)
    assert v["keystone finished in 150 s"] == "fail"
    assert v["Big: Boss Slam damage on Monk-Brewmaster"] == "fail" and v["Big: Boss Slam casts"] == "pass"


def test_accept_short_pull_is_scaled_and_unreached_is_not_measured(env):
    make_accept_cache(env)
    # a 30 s wipe is held against the reference's first 30 s: two casts, not three
    r, doc = accept(env, make_accept_db(env, pull_s=30, result="wipe", casts=(5, 25)))
    assert r.returncode == 1, r.stderr
    v = verdicts(doc)
    assert v["Big: Boss Slam casts"] == "pass" and v["Big killed"] == "fail" and v["Big kill time"] == "not measured"
    assert doc["damage"][0]["specs"]["Monk-Brewmaster"]["expected"] == 2000


def test_accept_boss_never_reached(env):
    make_accept_cache(env)
    r, doc = accept(env, make_accept_db(env, encounter=False, casts=()))
    assert r.returncode == 1, r.stderr
    v = verdicts(doc)
    assert v["Big killed"] == "not measured" and v["Big: Boss Slam casts"] == "not measured"
    assert v["Big: Boss Slam damage on Shaman-Restoration"] == "not measured"
    assert doc["count"]["pass"] == 0 and "n/m" in r.stdout


def test_accept_plan(env):
    make_accept_cache(env)
    db = make_accept_db(env)
    plan = env / "plan.txt"
    plan.write_text("# comment\nslams | select count(*) from event where type='enemy_cast_begin' and run_id=:run | 3..3\n"
                    "joined | SELECT count(*) FROM bot WHERE name || 'x' LIKE '%qax' | >=3\n")
    r, doc = accept(env, f"{db}:1", "--plan", str(plan))
    assert r.returncode == 0, r.stdout + r.stderr
    assert [x["value"] for x in doc["plan"]] == [3, 3]
    plan.write_text("low | select count(*) from bot | <=2\nnothing | select max(t) from event where type='nope' | =1\n")
    r, doc = accept(env, db, "--plan", str(plan))
    assert r.returncode == 1, r.stderr
    assert [x["verdict"] for x in doc["plan"]] == ["fail", "not measured"]


@pytest.mark.parametrize("line, message", [
    ("x | select t from event where type='nope' | =1", "returned no row"),
    ("x | select t from event | =1", "one row of one number"),
    ("x | select name from bot limit 1 | =1", "not a number"),
    ("x | select nope from bot | =1", "no such column"),
    ("x | delete from event | =1", "not a SELECT"),
    ("x | with a as (select 1) delete from event | =1", "not authorized"),
    ("x | select 1; delete from event | =1", "one statement"),
    ("x | select 1 | about 3", "range"),
    ("x | select 1", "expected"),
])
def test_accept_plan_rejects(env, line, message):
    make_accept_cache(env)
    db = make_accept_db(env)

    def rows():
        con = sqlite3.connect(db)
        try:
            return con.execute("select count(*) from event").fetchone()[0]
        finally:
            con.close()
    before = rows()
    plan = env / "plan.txt"
    plan.write_text(line + "\n")
    r, _ = accept(env, db, "--plan", str(plan))
    assert r.returncode == 2, r.stdout + r.stderr
    assert message in r.stderr
    assert rows() == before


def test_accept_unusable_input(env):
    make_accept_cache(env)
    r, _ = accept(env, env / "missing.sqlite")
    assert r.returncode == 2 and "no telemetry file" in r.stderr


def test_casts_of_one_name_and_triggered_casts(mc):
    # The log writes the spell and what it triggers under two ids at the same moment.
    names = {1: "Shuriken Storm", 2: "shuriken storm", 3: "Kick"}.get
    assert mc.named_casts([(1.0, 1), (1.6, 2), (5.0, 1), (5.0, 2), (5.1, 3), (6.0, 1)], names, 1) == {"shuriken storm": 3, "kick": 1}
    # Mortal Strike: a third of the casts, as many hits. One cast is about one hit, so the log's other casts are triggered.
    assert mc.cast_gap(15.3, 5.5, 17.9, 17.7) == (17.9, 17.7)
    # Damage with no cast of ours at all: the ability is not cast by hand.
    assert mc.cast_gap(9.3, 0.0, 60.0, 50.0) == (60.0, 50.0)
    # An area ability that hits more creatures a cast is still cast less.
    assert mc.cast_gap(8.7, 4.0, 52.0, 50.0) == (8.7, 4.0)
    assert mc.cast_gap(5.0, 1.8, 5.0, 1.8) == (5.0, 1.8)
    assert mc.cast_gap(5.0, 1.8, 0.0, 0.0) == (5.0, 1.8)


def test_aura_spans(mc):
    spans = mc.aura_spans
    assert spans([(5, "on"), (8, "change"), (15, "off"), (90, "on")], 0, 100) == (2, 20)
    # The first row ends or changes it: it stood from the window's begin.
    assert spans([(10, "off")], 0, 100) == (0, 10)
    assert spans([(10, "change")], 0, 100) == (0, 100)
    # Rows before the window only say what stands at its begin.
    assert spans([(5, "on"), (30, "off")], 20, 100) == (0, 10)
    assert spans([(5, "on"), (10, "off")], 20, 100) == (0, 0)
    assert spans([(5, "on")], 20, 100) == (0, 80)


def test_beside(mc):
    assert mc.beside([10, 100, 200], [8, 104, 199], 3, 3) == 2 / 3
    assert mc.beside([10, 100, 200], [8, 101, 199], 3, 0) == 2 / 3
    assert mc.beside([], [8], 3, 3) is None


def test_aims(mc):
    lives = [(1, 0, 100), (2, 10, 50), (2, 10, 60), (3, 200, 300)]
    casts = [(5, 7, 1), (20, 7, 1), (21, 8, 2), (55, 7, 1), (70, 7, 1), (250, 7, 3), (30, 7, 9)]
    by, pairs = mc.aims(lives, casts)
    assert by[1]["n"] == 3 and by[1]["on"] == 2 and by[1]["even"] == pytest.approx(1 / 3 + 1 / 3 + 1 / 2)
    assert by[2]["n"] == 3 and by[2]["on"] == 1 and 3 not in by     # nothing lives beside creature 3; 9 is not among the living
    assert pairs == {(1, 2): [2, 1]}
    total = ({}, {})
    mc.add_aims(total, (by, pairs))
    mc.add_aims(total, (by, pairs))
    assert total[0][1]["n"] == 6 and total[1] == {(1, 2): [4, 2]}


def test_logs_agree_on_a_pair(mc):
    assert mc.agrees([0.7, 0.9, 0.61]) and mc.agrees([0.1, 0.2, 0.39])
    assert not mc.agrees([0.7, 0.9]) and not mc.agrees([0.7, 0.9, 0.55]) and not mc.agrees([0.9, 0.9, 0.1])


def test_by_targets_takes_a_hit_at_the_edge_of_a_cast_nobody_else_fights_beside(mc):
    assert mc.by_targets([(10, "Storm")], [(10 - mc.CAST_LATE_S, "Storm", 5)], []) == {}


def test_by_targets(mc):
    others = [(10, "a"), (10, "b"), (10, "c"), (30, "a")]
    got = mc.by_targets([(10.3, "Storm"), (30, "Storm"), (60, "Storm")], [(10, "Storm", 5), (12, "Storm", 7), (30, "Storm", 1), (60, "Storm", 9)], others)
    assert got == {"Storm": [[1, 1], [0, 0], [1, 12], [0, 0], [0, 0], [0, 0]]}


def test_mana_series_holds_a_reading_until_the_next(mc):
    assert mc.mana_series([(1, 0.9), (8, 0.8), (25, 0.5)], 0, 30) == {0: 0.8, 10: 0.8, 20: 0.5}
    assert mc.mana_series([(12, 0.7)], 0, 20) == {0: None, 10: 0.7}
    # A window that ends before the step does keeps the readings after it out.
    assert mc.mana_series([(3, 0.6), (7, 0.4)], 0, 5) == {0: 0.6}


def test_our_casts_count_the_heals_ahead_of_a_blow(mc):
    class Db:
        def rows(self, guids, feature, types, lo, hi, run):
            if feature == "rotation" and types == "blow_heal":
                return [(5, 1, {"what": "cast", "spell": 8004}), (6, 1, {"what": "drops_cast", "spell": 8004})]
            return []
    party = type("P", (), {"db": Db(), "run": 1})()
    assert [(t, s) for t, s, _, _ in mc.our_casts(party, 1, 0, 10)] == [(5, 8004)]


def test_landed_casts_are_timed_at_the_landing_and_lost_ones_left_out(mc):
    """Surge (1) on an enemy, Tyrant (2) on the caster, Touch (3) at once: our log has the begin of each and, for a cooldown, of those that never land."""
    checks = [(12_800, {"spell": 1, "read_ms": 2800}), (32_500, {"spell": 1, "why": "cancelled_by_core"}), (52_300, {"spell": 2, "read_ms": 2300}),
              (62_300, {"spell": 2, "why": "cancelled_by_core"}), (63_800, {"spell": 2, "read_ms": 2300}), (11_600, {"spell": 3, "why": "no observable effect"}),
              (80_000, {"spell": 4, "why": "target_gone"})]
    holds = [(10_000, {"what": "face_hold", "spell": 1}), (11_500, {"what": "face_hold_end", "spell": 1, "outcome": "landed"}),
             (30_000, {"what": "face_hold", "spell": 1}), (30_400, {"what": "face_hold_end", "spell": 1, "outcome": "cancelled"})]
    begun = [(10_000, 1), (30_000, 1), (50_000, 2), (60_000, 2), (61_500, 2), (78_000, 4)]

    class Db:
        sampled = True

        def rows(self, guids, feature, types, lo, hi, run):
            got = {("rotation", ("cast_verified", "cast_unverified")): checks, ("rotation", "cast"): holds,
                   ("cooldown", "cast"): [(t, {"spell": s}) for t, s in begun]}.get((feature, types), [])
            return [(t, 1, d) for t, d in sorted(got, key=lambda r: r[0]) if lo <= t <= hi]

        def q(self, sql, *args):
            # a sample each half second: Tyrant's bar runs from 50.0 to 51.2, from 60.0 to 60.3 and from 61.5 to 62.7
            return [(50_100, 2), (50_600, 2), (51_100, 2), (60_100, 2), (61_600, 2), (62_100, 2), (62_600, 2)]
    party = type("P", (), {"db": Db(), "run": 1})()
    landed = [(t, s) for t, s, _, _ in mc.landed_casts(party, 1, 0, 100_000, ("rotation", "cooldown"))]
    assert landed == [(11_500, 1), (11_600, 3), (51_350, 2), (62_850, 2), (78_000, 4)]
    # The window takes a cast by its landing.
    assert [s for _, s, _, _ in mc.landed_casts(party, 1, 11_000, 51_000, ("rotation", "cooldown"))] == [1, 3]


def add_cooldowns(p):
    """Our dps begins Bladestorm six times with a cast bar of 4 s and Avatar as it lands, and loses two more casts of it."""
    con = sqlite3.connect(p)
    for i in range(6):
        for t, feature, typ, d in ((0, "cooldown", "cast", {"spell": 9001}), (0, "rotation", "cast", {"what": "face_hold", "spell": 9001}),
                                   (4, "rotation", "cast", {"what": "face_hold_end", "spell": 9001, "outcome": "landed"}),
                                   (4.8, "rotation", "cast_verified", {"spell": 9001, "read_ms": 4800}), (4.1, "cooldown", "cast", {"spell": 9002})):
            con.execute("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,3,'Combat',?,?,?)", (T0 + int((60 * i + 10 + t) * 1000), feature, typ, json.dumps(d)))
    for s in (40, 100):
        for t, feature, typ, d in ((0, "cooldown", "cast", {"spell": 9001}), (0, "rotation", "cast", {"what": "face_hold", "spell": 9001}),
                                   (1, "rotation", "cast", {"what": "face_hold_end", "spell": 9001, "outcome": "cancelled"}),
                                   (4.8, "rotation", "cast_unverified", {"spell": 9001, "why": "cancelled_by_core"})):
            con.execute("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,3,'Combat',?,?,?)", (T0 + int((s + t) * 1000), feature, typ, json.dumps(d)))
    con.commit()
    con.close()


def test_cooldowns_pair_our_casts_by_their_landing(mc, env, monkeypatch):
    p = make_db(env)
    add_cooldowns(p)
    at = [(60 * i + 10.0, 9001, None, {}) for i in range(6)] + [(60 * i + 10.1, 9002, None, {}) for i in range(6)]
    ours = mc.Ours(str(p))
    party, = ours.parties()
    window = type("W", (), {"lo": T0, "hi": T0 + 400_000})
    monkeypatch.setattr(mc, "ref_player_casts", lambda *a, **k: {7: at})
    monkeypatch.setattr(mc, "ref_player_damage", lambda *a: {})
    monkeypatch.setattr(mc, "window_parties", lambda ctx: [(party, window)])
    spells = type("S", (), {"name": staticmethod(lambda i: {9001: "Bladestorm", 9002: "Avatar"}.get(i, "Slam"))})
    win = type("Win", (), {"ref": lambda *a: type("R", (), {"lo": 0, "hi": 400, "label": "x"}), "describe": lambda self: "x"})()
    ref = type("Ref", (), {"label": "r", "end_ms": 400, "fs": staticmethod(float)})()
    ctx = type("C", (), dict(ref=ref, ours=[ours], parties=[party], win=win, spells=spells, specs=lambda self: (["Warrior-Arms"], [], []),
                             ref_spec=lambda self, spec: [7], ours_label=lambda self: "ours"))()
    table = next(t for t in mc.cooldowns(ctx).as_dict()["tables"] if t["title"].endswith("cast together"))
    got = {tuple(r[:2]): r[5:7] for r in table["rows"]}
    assert got == {("Bladestorm", "Avatar"): [6, 1.0], ("Avatar", "Bladestorm"): [6, 1.0]}


def test_a_window_too_short_for_six_casts_still_lists_the_fights_cooldowns(mc, env, monkeypatch):
    p = make_db(env)
    add_cooldowns(p)
    at = [(60 * i + 10.0, 9001, None, {}) for i in range(6)] + [(60 * i + 10.1, 9002, None, {}) for i in range(6)]
    ours = mc.Ours(str(p))
    party, = ours.parties()
    window = type("W", (), {"lo": T0, "hi": T0 + 100_000})
    monkeypatch.setattr(mc, "ref_player_casts", lambda ref, lo, hi, **k: {7: [c for c in at if lo is None or lo <= c[0] <= hi]})
    monkeypatch.setattr(mc, "ref_player_damage", lambda *a: {})
    monkeypatch.setattr(mc, "window_parties", lambda ctx: [(party, window)])
    spells = type("S", (), {"name": staticmethod(lambda i: {9001: "Bladestorm", 9002: "Avatar"}.get(i, "Slam"))})
    win = type("Win", (), {"ref": lambda *a: type("R", (), {"lo": 0, "hi": 100, "label": "boss"}), "describe": lambda self: "boss"})()
    ref = type("Ref", (), {"label": "r", "end_ms": 400, "fs": staticmethod(float)})()
    ctx = type("C", (), dict(ref=ref, ours=[ours], parties=[party], win=win, spells=spells, specs=lambda self: (["Warrior-Arms"], [], []),
                             ref_spec=lambda self, spec: [7], ours_label=lambda self: "ours"))()
    table = next(t for t in mc.cooldowns(ctx).as_dict()["tables"] if t["title"].endswith("cast together"))
    assert {tuple(r[:3]) for r in table["rows"]} == {("Bladestorm", "Avatar", 2), ("Avatar", "Bladestorm", 2)}


def test_a_logs_casts_are_the_pressed_ones(mc):
    free = [{"amount": 0, "max": 100, "cost": 0}]
    paid = [{"amount": 50, "max": 100, "cost": 30}]
    log = [{"timestamp": 1000, "type": "cast", "sourceID": 3, "abilityGameID": 12294, "classResources": paid},
           {"timestamp": 2000, "type": "cast", "sourceID": 3, "abilityGameID": 12294, "classResources": free},   # Bladestorm's own
           {"timestamp": 3000, "type": "cast", "sourceID": 3, "abilityGameID": 100, "fake": True}]
    ref = type("Ref", (), dict(players=lambda self: {3: {"spec": "Warrior-Arms"}}, fs=lambda self, ts: ts / 1000,
                               events=lambda self, *a, **k: log))()
    assert [t for t, *_ in mc.ref_player_casts(ref, None, None)[3]] == [1.0]
    assert [t for t, *_ in mc.ref_player_casts(ref, None, None, with_made=True)[3]] == [1.0, 2.0, 3.0]


def test_a_spell_and_what_it_triggers_are_one_cast(mc):
    name = {1: "Storm", 2: "Storm", 3: "Strike"}.get
    casts = [(10.0, 1), (10.1, 2), (11.0, 3), (12.0, 1), (12.1, 1), (13.0, 1)]
    assert mc.merged_casts(casts, name, 1) == [(10.0, 1), (11.0, 3), (12.0, 1), (13.0, 1)]
    assert mc.named_casts(casts, name, 1) == {"storm": 3, "strike": 1}


def test_a_druids_power_is_read_in_its_form_alone(mc):
    casts = [(t, 1, "rotation", {"power_before": x}) for t, x in ((500, 90), (1010, 90), (2000, 400), (2500, 250_000), (3000, 800), (6000, 100))]
    form = [(1.0, "on"), (5.0, "off")]     # out of the form at 500 ms, just shifted at 1010, a mana reading at 2500
    assert [c[3]["power_before"] for c in mc.own_power(casts, form)] == [400, 800]
    assert [c[0] for c in mc.own_power(casts, None)] == [500, 1010, 2000, 3000, 6000]


def test_idle(mc):
    assert mc.combat_stretches([0, 5, 10, 30, 31]) == [(0, 10)]
    assert mc.idle_gaps([(0, 0), (1, 1), (5, 7.5)], [(0, 10)]) == [(2.2, 2.8), (7.5, 2.5)]
    assert mc.bars([1, 5], [2.3, 9]) == [(1, 2.3), (5, 5)]
    assert mc.idle_gaps([], [(0, 10)]) == [(0, 10)]
    assert mc.uncast_hits([1, 1.1, 5, 9.3], [0.9, 9.6]) == [5]


def test_leaves(mc):
    track = [(t, 0.0, 0.0) for t in range(20)] + [(20 + i, 10.0 * i, 0.0) for i in range(7)] + [(t, 60.0, 0.0) for t in range(27, 60)]
    # The first creature of the far pack begins at 26, sixty yards on; the tank stood until 20. The ones met at the stand are no departure.
    assert mc.departures([5, 6, 26, 28, 50], track) == [(20, 60.0, 26)]
    still = [(0, 0.0, 0.0), (60, 0.0, 0.0)]
    foes = [("Mauler", 0, 40, lambda t: 0.3, still), ("Yearling", 12, 40, lambda t: 0.9, track), ("Striker", 0, 18, lambda t: 0.1, still), ("Next", 26, 60, lambda t: 1.0, track)]
    assert mc.left_alive(foes, [track], 20, 26) == [("Mauler", 0.3, 20, True), ("Yearling", 0.9, 8, False)]


def test_what_stays_behind(mc):
    party = [(t, 10.0 * max(0, t - 10), 0.0) for t in range(17)] + [(60, 60.0, 0.0)]     # walks sixty yards from 10 to 16 and stays
    stays = lambda track, end, *others: mc.stays_behind(track, end, [party, *others], 10, 41)  # noqa: E731
    still = [(0, 0.0, 0.0), (60, 0.0, 0.0)]
    assert stays(still, 60)
    assert not stays(still, 20)                                                         # dead before it was away long enough
    assert not stays(still, 60, [(0, 0.0, 0.0), (60, 5.0, 0.0)])                         # a member still fights it
    assert not stays([(0, 0.0, 0.0), (17, 0.0, 0.0), (22, 40.0, 0.0), (60, 60.0, 0.0)], 60)         # catches up
    assert not stays([(t, 3.0 * max(0, t - 10) - 50, 0.0) for t in range(61)], 60)                  # follows, slower than the party
    assert not stays([(0, 0.0, 0.0), (12, 0.0, 0.0), (40, 60.0, 0.0)], 60)               # a log's: unseen on the way, seen with the party again
    assert not stays([], 60)


def test_walks_with_fight(mc):
    track = [[t, 5.0 * max(0, min(t, 20) - 10), 0.0] for t in range(40)]
    fights = [(0, 40), (2, 40), (3, 40)]
    assert mc.walks_with_fight(track, fights, 0, 39) == [list(range(11, 20))]
    assert mc.walks_with_fight(track, fights[:2], 0, 39) == []


def test_events_keep_the_stacks_of_one_moment(mc, env):
    """Stacks gained at one timestamp are events of their own; the same event of two overlapping pages is one."""
    cache = make_cache(env)
    gained = [{"timestamp": ms(3), "type": "applybuff", "sourceID": 1, "targetID": 1, "abilityGameID": 273947}]
    gained += [{"timestamp": ms(3), "type": "applybuffstack", "sourceID": 1, "targetID": 1, "abilityGameID": 273947, "stack": n} for n in (2, 3, 4, 5)]
    for n in (901, 902):
        page(cache, n, ev_query("Buffs", "Friendlies", ms(0), ms(20)), events(gained))
    ref = mc.resolve_ref("123", mc.WclCache(cache))
    got = [e.get("stack") for e in ref.events("Buffs", check=False) if e["abilityGameID"] == 273947]
    assert got == [None, 2, 3, 4, 5]


@pytest.mark.parametrize("record, end_s, lead, how", [
    (dict(mythic_level=24, clear_time_ms=1_638_103, deaths=[]), 1646.501, 8.398, "less the clear time's 1638.1 s"),
    (dict(mythic_level=24, clear_time_ms=1_707_217, deaths=[{}, {}]), 1685.419, 8.202, "without 30 s for deaths"),
    (dict(mythic_level=10, clear_time_ms=750_561, deaths=[]), 754.268, 8.707, "without 5 s for deaths"),     # a death the record misses
    (dict(mythic_level=24, deaths=[]), 1646.501, 10, "the countdown's length: the log has no clear time"),
    (dict(mythic_level=24, clear_time_ms=900_000, deaths=[]), None, 10, "the countdown's length: the log has no end"),
    ({}, 300, 0, None)])                                                                                     # a raid fight
def test_the_clock_of_a_log(mc, env, record, end_s, lead, how):
    ref = mc.RefFight(SimpleNamespace(of_code=lambda code: {}), CODE, 3, START, end_s and START + round(end_s * 1000), record)
    assert (ref.lead_s, ref.fs(START), ref.fs(START + 20_000)) == pytest.approx((lead, -lead, 20 - lead))
    assert ref.of_fight(100) == pytest.approx(100 - lead)
    assert how in ref.clock() and f"fight second {lead:.1f}" in ref.clock() if how else ref.clock() is None


def test_the_seconds_of_the_countdown_stay_readable(mc, env):
    cache = make_cache(env)
    page(cache, 9, ev_query("Buffs", "Friendlies", LOG0, START + 100_000), events([{"timestamp": ms(t), "type": "applybuff", "sourceID": 1, "targetID": 1,
                                                                                "abilityGameID": 5} for t in (-6, 3)]))
    ref = mc.resolve_ref("123", mc.WclCache(cache))
    assert [ref.fs(e["timestamp"]) for e in ref.events("Buffs")] == [-6, 3]
    assert [ref.fs(e["timestamp"]) for e in ref.events("Buffs", "Friendlies", 0, 50)] == [3]
    assert ref.coverage()[("Buffs", "Friendlies")] == [(-8.0, 100.0)]


def test_a_report_states_the_clock_once(env):
    make_cache(env)
    r = run(env, "audit", "--ref", "123", "--window", "0-60", "--cache", str(env / "wcl"), "--out", str(env / "o"))
    line = "log 123: second 0 is the start of the key's timer, fight second 8.0"
    assert r.stdout.count(line) == 1 and (env / "o" / "report.md").read_text().count(line) == 1


def test_the_forces_of_a_run_without_details_are_those_of_its_season(mc, tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "MPLUS_STORE", tmp_path)
    (tmp_path / "halls").mkdir()
    enemies = [dict(npc_id=7, count=2, enemy_forces_value=10), dict(npc_id=8, count=1, enemy_forces_value=0)]
    for name, season, need in (("1", "s2", 700), ("2", "s1", 500), ("3", "s2", None)):
        doc = dict(season=season, dungeon=dict(slug="halls"), total_enemy_forces=need, enemies=enemies if need else [])
        (tmp_path / "halls" / f"{name}.json").write_text(json.dumps(doc))
    record = json.loads((tmp_path / "halls/3.json").read_text())
    assert mc.ref_forces(SimpleNamespace(record=record)) == ({7: 5, 8: 0}, 700)
    assert mc.ref_forces(SimpleNamespace(record=json.loads((tmp_path / "halls/2.json").read_text()))) == ({7: 5, 8: 0}, 500)
    assert mc.ref_forces(SimpleNamespace(record={})) == ({}, 0)


def test_damage_by_creatures_struck_and_the_split_of_the_shortfall(mc):
    """Hand-worked: the reference strikes 1 creature in seconds 0 and 1, the party 3 in second 2. Ours hits half as often on the one, and
    as often but half as hard on the three."""
    spells = SimpleNamespace(name=lambda s: "Slam")

    def player(hits, ally=()):
        damage = [(t, 100, amount, 0, False, key) for t, amount, key in hits]
        return {"damage": damage, "casts": [], "struck": mc.struck_by_second(damage + [(t, 100, 1, 0, False, key) for t, key in ally])}
    ref = player([(0.1, 100, "a"), (1.1, 100, "a"), (2.1, 100, "a"), (2.2, 100, "b"), (2.3, 100, "c")])
    ours = player([(0.1, 100, "a"), (1.1, 0, "a"), (2.1, 50, "a"), (2.2, 50, "b"), (2.3, 50, "c")], ally=[(1.5, "a")])
    rows = {(r[0], r[1]): r[2:] for r in mc.creature_table(spells, [ref], [ours])}
    # one creature: the reference 200 in 2 s; ours 100 in 2 s (the hit of 0 is no hit; the ally's hit puts second 1 in the class)
    assert rows["all damage", "1"] == [2, 100, 1, 100, 2, 50, 0.5, 100, 50, 50, 0]
    # 2-4: 300 against 150 in one second, three hits each: all of it smaller hits
    assert rows["Slam", "2-4"] == [1, 300, 3, 100, 1, 150, 3, 50, 150, 0, 150]
    assert mc.shortfall((600, 6, 2), (100, 1, 2)) == (250, 250, 0)
    assert mc.shortfall((600, 6, 2), (0, 0, 2)) == (300, 300, 0)


def test_damage_taken_is_a_mean_of_the_players_of_a_spec(mc):
    """Two players of one spec: each figure is half their sum; before absorbs = amount + absorbed + blocked; a member's own damage, a dodge
    and a redirect are no hit."""
    players = {1: {"spec": "Rogue-Outlaw"}, 2: {"spec": "Rogue-Outlaw"}}
    ref = SimpleNamespace(players=lambda: players, owner=dict, master=lambda: ({}, {50: "Dive"}))

    def hit(target, **kw):
        return {"type": "damage", "sourceID": 9, "targetID": target, "abilityGameID": 50, "hitType": 1, **kw}
    got = mc.ref_taken(ref, None, [hit(1, amount=60, absorbed=30, blocked=10, unmitigatedAmount=400), hit(2, amount=100, unmitigatedAmount=200),
                                   hit(1, amount=0, hitType=7), hit(1, amount=5, sourceID=2), hit(2, amount=5, abilityGameID=6940)])
    assert dict(got) == {("Rogue-Outlaw", "Dive"): [1, 300, 100, 15, 80]}


def test_a_run_window_counts_the_keys_of_the_log_and_cuts_both_sides_at_the_last_kill(env):
    """Key "qa" was staged from the log, "zz" from another. Both sides of "qa" end at 29 s, where "hall" dies: what either does later counts
    nowhere, though the key runs to its wipe."""
    cache, db = make_cache(env), make_db(env, wipe_at=100)
    page(cache, 8, ev_query("Deaths", "Enemies", LOG0, START + 100_000),
         events([{"timestamp": ms(29), "type": "death", "targetID": 10, "targetInstance": i} for i in range(10)]))
    record = json.loads((env / "store" / "test-dungeon" / "123.json").read_text())
    (env / "store" / "test-dungeon" / "999.json").write_text(json.dumps({**record, "run_id": 999}))
    con = sqlite3.connect(db)
    con.execute("update event set payload=json_set(payload, '$.killed', 1) where type='done' and t=?", (T0 + 29_000,))
    extra = {"spell": 100, "amount": 90_000, "target_entry": 500, "target_guid": "E0"}
    con.execute("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,3,'Combat','damage','done',?)",
                (T0 + 50_000, json.dumps(extra)))
    con.executemany("insert into bot values (?,?,?,?)", [(11, "Tankzz", 1, 10), (13, "Dpszz", 1, 1)])
    con.executemany("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,?,?,?,?,?)",
                    [(T0 - 100_000, 11, "Combat", "spec", "spec_set", '{"to": 268}'), (T0 - 100_000, 13, "Combat", "spec", "spec_set", '{"to": 71}'),
                     *[(T0, g, "Group", "run", "enter", '{"group": "Party-2", "instance_id": 8}') for g in (11, 13)],
                     (T0 + 5000, None, "Group", "run", "keystone", json.dumps({"group": "Party-2", "instance_id": 8, "result": "running", "level": 10,
                                                                               "challenge_mode": 9, "elapsed_ms": 5000})),
                     (T0, 1, "Group", "pull", "route", '{"instance_id": 7, "difficulty": 8, "route_name": "log-123"}'),
                     (T0, 11, "Group", "pull", "route", '{"instance_id": 8, "difficulty": 8, "route_name": "log-999"}'),
                     (T0 + 20_000, 13, "Combat", "damage", "done", json.dumps(extra))])
    con.commit()
    con.close()
    r = run(env, "audit", "--ref", "123", "--ours", str(db), "--cache", str(cache), "--json")
    assert r.returncode == 0, r.stderr
    sec = json.loads(r.stdout)["sections"][0]
    arms = {row[0]: row for row in sec["tables"][0]["rows"]}["Warrior-Arms"]
    assert (arms[3], arms[6]) == (pytest.approx(10000), pytest.approx(2500))
    party = sec["tables"][1]
    (row,) = party["rows"]
    got = dict(zip(party["cols"], row))
    assert (got["party"], got["window s"], got["log s"]) == ("ours run 1 qa", 29, 29)
    assert "keys counted (1), those of log 123: qa; left out: zz (log 999)" in sec["sources"], sec["sources"]
    # a named window is the window as it is, and --party counts the parties it names
    whole = run(env, "audit", "--ref", "123", "--ours", str(db), "--cache", str(cache), "--window", "0-100", "--party", "qa,zz", "--json")
    rows = {row[0]: row for row in json.loads(whole.stdout)["sections"][0]["tables"][0]["rows"]}
    assert rows["Warrior-Arms"][3] == pytest.approx(101_000 / 11) and rows["Warrior-Arms"][6] > 2500


def test_mana_prices_each_side_by_what_its_casts_spent_and_splits_the_gains(env):
    """The log's two Chain Heals: one paid 4 % of the mana, one free. Ours: six, the readings showing the second of five as free."""
    cache, db = make_cache(env), make_db(env)
    mana_of = lambda amount, cost=0: [{"type": 0, "amount": amount, "max": 100_000, **({"cost": cost} if cost else {})}]
    page(cache, 8, ev_query("Casts", "Friendlies", LOG0, START + 100_000),
         events([{"timestamp": ms(10), "type": "cast", "sourceID": 2, "abilityGameID": 1064, "classResources": mana_of(100_000, 4000)},
                 {"timestamp": ms(12), "type": "cast", "sourceID": 2, "abilityGameID": 1064, "classResources": mana_of(96_000)}]))
    page(cache, 9, ev_query("Resources", "Friendlies", LOG0, START + 100_000, ", sourceID: 2"),
         events([{"timestamp": ms(15), "type": "resourcechange", "sourceID": 2, "targetID": 2, "abilityGameID": 101033, "resourceChange": 3500,
                  "waste": 500, "resourceChangeType": 0}]))
    con = sqlite3.connect(db)
    held = [90_000, 87_000, 88_000, 85_000, 82_000, 79_000]
    con.executemany("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,2,'Combat',?,?,?)",
                    [(T0 + 20_000 + 1000 * i, "rotation", "cast_verified", json.dumps({"spell": 1064, "power_before": v})) for i, v in enumerate(held)]
                    + [(T0 + 22_500, "metrics", "energize", json.dumps({"spell": 101033, "power": 0, "change": 1800}))])
    con.commit()
    con.close()
    r = run(env, "mana", "--ref", "123", "--ours", str(db), "--cache", str(cache), "--window", "0-60", "--json")
    assert r.returncode == 0, r.stderr
    sec = json.loads(r.stdout)["sections"][0]
    spells, gains = sec["tables"][1], sec["tables"][2]
    got = dict(zip(spells["cols"], spells["rows"][0]))
    assert (got["ref free %"], got["our casts read"], got["our free %"]) == (50, 5, pytest.approx(20))
    assert (got["ref mana %"], got["our mana %"]) == (pytest.approx(4), pytest.approx(4 * 6 * 0.8))
    assert gains["rows"][0][2:] == [pytest.approx(3), pytest.approx(2)]
