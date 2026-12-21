"""Offline tests for tools/mplus-compare/mplus-compare: a generated Warcraft Logs cache and a generated bots-events database,
no network, no model call.

Run: tools/mplus-compare/tests/selftest.sh
"""
import gzip
import importlib.machinery
import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "mplus-compare"
CODE, FIGHT, START = "AbCdEf", 1, 10_000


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


def make_cache(root):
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
    dd = [{"timestamp": ms(20 + s), "type": "damage", "sourceID": 3, "targetID": 10, "targetInstance": i, "abilityGameID": 100,
           "amount": 1000, "hitType": 1} for s in range(10) for i in range(10)]
    page(cache, 3, ev_query("DamageDone", "Friendlies", START, START + 100_000), events(dd))
    casts = [{"timestamp": ms(20 + s), "type": "cast", "sourceID": 3, "abilityGameID": 100} for s in range(10)]
    casts += [{"timestamp": ms(31), "type": "cast", "sourceID": 1, "abilityGameID": 119582}]
    page(cache, 4, ev_query("Casts", "Friendlies", START, START + 100_000), events(casts))
    # the tank: window 28-60 s; 10 landed swings of 100 (amount), 2 dodges; pool in 400, 2 ticks of 10; heal 300
    dt = [{"timestamp": ms(30 + i), "type": "damage", "sourceID": 10, "targetID": 1, "abilityGameID": 1, "amount": 100, "hitType": 1}
          for i in range(10)]
    dt += [{"timestamp": ms(41 + i), "type": "damage", "sourceID": 10, "targetID": 1, "abilityGameID": 1, "amount": 0, "hitType": 7}
           for i in range(2)]
    dt += [{"timestamp": ms(45 + i), "type": "damage", "sourceID": 1, "targetID": 1, "abilityGameID": 124255, "amount": 10}
           for i in range(2)]
    page(cache, 5, ev_query("DamageTaken", "Friendlies", START, START + 100_000), events(dt))
    hl = [{"timestamp": ms(32), "type": "absorbed", "sourceID": 1, "targetID": 1, "abilityGameID": 115069, "amount": 400},
          {"timestamp": ms(33), "type": "heal", "sourceID": 2, "targetID": 1, "abilityGameID": 1064, "amount": 300}]
    page(cache, 6, ev_query("Healing", "Friendlies", START, START + 100_000), events(hl))
    # a filtered page never counts as coverage
    page(cache, 7, ev_query("Interrupts", "Friendlies", START, START + 100_000, ', filterExpression: "ability.id in (1)"'), events([]))
    store = root / "store" / "test-dungeon"
    store.mkdir(parents=True)
    (store / "123.json").write_text(json.dumps({"run_id": 123, "mythic_level": 10, "roster": [], "pulls": [],
                                                "wcl": {"report": CODE, "fight": FIGHT, "report_start_ms": 0, "fight_start_ms": START,
                                                        "fight_end_ms": START + 100_000}}))
    return cache


SCHEMA = """create table bot (guid integer primary key, name text, race int, class int);
create table event (id integer primary key, run_id int, t int, guid int, subsystem text, feature text, type text, by text,
  map int, x real, y real, z real, level int, payload text, attempt_id int, trip_id int);
create index event_guid_t on event (guid, t);"""
T0 = 1_000_000


def make_db(root, wipe_at=None):
    """One +10 party (suffix 'qa'): tank 1 Brewmaster, healer 2 Restoration, dps 3 Arms; key start T0; chain 12 begin +15 s
    (pack 17), stand +30 s; chain 21 begins without a stand."""
    p = root / "ours.sqlite"
    con = sqlite3.connect(p)
    con.executescript(SCHEMA)
    con.executemany("insert into bot values (?,?,?,?)", [(1, "Tankqa", 1, 10), (2, "Healqa", 1, 7), (3, "Dpsqa", 1, 1)])
    rows = []

    def ev(t, guid, sub, feat, typ, payload, x=None, y=None):
        rows.append((1, T0 + int(t * 1000), guid, sub, feat, typ, x, y, json.dumps(payload)))
    for g, sid in ((1, 268), (2, 264), (3, 71)):
        ev(-100, g, "Combat", "spec", "spec_set", {"to": sid})
        ev(0, g, "Group", "run", "enter", {"group": "Party-1", "instance_id": 7})
    ev(5, None, "Group", "run", "keystone", {"group": "Party-1", "instance_id": 7, "result": "running", "level": 10, "elapsed_ms": 5000})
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
    ev(45, 1, "Combat", "damage", "taken", {"spell": 124255, "health_removed": 5, "original": 5})
    ev(46, 1, "Combat", "damage", "stagger_cleared", {"spell": 119582, "amount": 100})
    ev(47, 2, "Combat", "heal", "done", {"spell": 1064, "target": "Tankqa", "effective": 200})
    for i, (x, y) in enumerate([(0, 0), (7, 0), (14, 0), (21, 0)]):
        ev(16 + i, 1, "Combat", "target", "decision", {}, x, y)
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
    assert mc.resolve_ref(f"{CODE}#{FIGHT}", wc).start_ms == START


def test_parties_and_windows(mc, env):
    o = mc.Ours(str(make_db(env, wipe_at=100)))
    (P,) = o.parties(level=10)
    assert P.suffix == "qa" and P.start == T0
    assert {m["spec"]: m["role"] for m in P.members.values()} == {"Monk-Brewmaster": "tank", "Shaman-Restoration": "healer",
                                                                  "Warrior-Arms": "dps"}
    assert o.parties(level=11) == []
    w = mc.Windows("run", 3, 29, None, None, None, None, 8).ours(P)
    assert (w.lo, w.hi) == (T0, T0 + 100_000)
    g = mc.Windows("gather:1", 3, 29, None, None, None, None, 8).ours(P)
    assert (g.stand, g.lo, g.chain) == (T0 + 30_000, T0 + 27_000, 12)
    # gather 2 is chain 21 (begin order), which has no stand: no window, unless open-ended
    w2 = mc.Windows("gather:2", 3, 29, None, None, None, None, 8)
    assert w2.ours(P) is None
    assert w2.ours(P, open_end=True).stand == T0 + 260_000
    with pytest.raises(mc.Fail):
        mc.Windows("bogus", 3, 29, None, None, None, None, 8)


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
