"""Offline tests of mplus-compare's analyses by place (abilities, uptime, presses): a generated Warcraft Logs cache, data file
and bots-events database."""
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

from guides import write_guide

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "mplus-compare"
CODE, START, T0 = "PlacesLog", 10_000, 1_000_000
CRITTER, BRUTE = 500, 501
# Execute has two ids; Bounce is the creatures' own spell, which the dps throws back
NAMES = {1: "Melee", 100: "Execute", 101: "Execute", 102: "Bounce", 200: "Heroism", 201: "Bloodlust", 300: "Light's Potential",
         301: "Potion of Recklessness", 400: "Avatar", 500: "Battle Shout", 600: "Enrage"}


@pytest.fixture
def mc(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNTIME_ROOT", str(tmp_path / "rt"))
    monkeypatch.setenv("WOWDB2_DATA_DIR", str(tmp_path / "no-db2"))
    monkeypatch.setenv("MPLUS_COMPARE_STORE", str(tmp_path / "store"))
    monkeypatch.setenv("MPLUS_RUN_DUNGEONS", str(tmp_path / "dungeons"))
    loader = importlib.machinery.SourceFileLoader("mplus_compare_byplace", str(CLI))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_compare_byplace", loader))
    loader.exec_module(mod)
    return mod


def page(cache, n, query, data):
    cache.mkdir(parents=True, exist_ok=True)
    (cache / f"{n:040d}.json.gz").write_bytes(gzip.compress(json.dumps({"query": query, "fetched": 0, "data": data}).encode()))


def make_log(root, seconds=60):
    """One Arms warrior: from key second 10 (the log begins 8 s before the key) a hit of 1000 a second on a Critter, from 40 on a Brute, both until `seconds`; every blow
    carries Avatar (400) and the potion before second 20; Heroism at 12, a potion at 42."""
    cache = root / "wcl"
    actors = [{"id": 3, "gameID": 3, "name": "D", "type": "Player", "subType": "Warrior"},
              {"id": 10, "gameID": CRITTER, "name": "Critter", "type": "NPC"}, {"id": 11, "gameID": BRUTE, "name": "Brute", "type": "NPC"}]
    page(cache, 1, f'{{ reportData {{ report(code: "{CODE}") {{ masterData {{ actors {{ id }} }} }} }} }}',
         {"reportData": {"report": {"masterData": {"actors": actors, "abilities": [{"gameID": k, "name": v} for k, v in NAMES.items()]}}}})
    page(cache, 2, f'{{ reportData {{ report(code: "{CODE}") {{ playerDetails(fightIDs: [1]) }} }} }}',
         {"reportData": {"report": {"playerDetails": {"data": {"playerDetails": {"dps": [{"id": 3, "type": "Warrior", "specs": [{"spec": "Arms"}]}]}}}}}})
    ms = lambda t: START + int(t * 1000)
    q = lambda kind: (f'{{ reportData {{ report(code: "{CODE}") {{ events(dataType: {kind}, hostilityType: Friendlies, fightIDs: [1], '
                      f'startTime: {START - 8000}, endTime: {START + 200_000}) {{ data }} }} }} }}')
    events = lambda v: {"reportData": {"report": {"events": {"data": v, "nextPageTimestamp": None}}}}
    hits = [{"timestamp": ms(t), "type": "damage", "sourceID": 3, "targetID": 10 if t < 40 else 11, "abilityGameID": 100, "amount": 1000,
             "buffs": "400.300." if t < 20 else "400.", "x": 0, "y": (300 if t < 40 else 600) * 100, "resourceActor": 2} for t in range(10, seconds)]
    page(cache, 3, q("DamageDone"), events(hits))
    page(cache, 4, q("Casts"), events([{"timestamp": ms(12), "type": "cast", "sourceID": 3, "abilityGameID": 201},
                                       {"timestamp": ms(12.5), "type": "cast", "sourceID": 3, "abilityGameID": 400},
                                       {"timestamp": ms(42), "type": "cast", "sourceID": 3, "abilityGameID": 300}]))
    page(cache, 5, q("DamageTaken"), events([{"timestamp": ms(11), "type": "damage", "sourceID": 10, "targetID": 3, "abilityGameID": 102,
                                              "amount": 5}]))
    store = root / "store" / "test-halls"
    store.mkdir(parents=True)
    (store / "7.json").write_text(json.dumps({"run_id": 7, "mythic_level": 10, "clear_time_ms": 200_000, "roster": [], "wcl": {
        "report": CODE, "fight": 1, "report_start_ms": 0, "fight_start_ms": START - 8000, "fight_end_ms": START + 200_000}}))
    (root / "dungeons").mkdir()
    halls = write_guide(root / "dungeons", "test-halls", [(1, "hall", {1: (CRITTER, 300, 0)}, (5, 0)), (2, "den", {2: (BRUTE, 600, 0)}, (605, 0))], logs=(7,))
    (root / "dungeons" / "test-halls.toml").write_text(
        f'name = "Test Halls"\nmap = 77\nchallenge_mode = 9\nguide = "{halls}"\n[[place]]\nname = "start"\n[[place]]\nname = "hall"\ncreatures = [{CRITTER}]\n'
        f'[[place]]\nname = "den"\ncreatures = [{BRUTE}]\n')
    return cache


def make_db(root, wipe_at=None):
    """One key, seconds from its start: the Arms warrior hits 500 a second from 20 (hall) to 59, and the Brute from 50 (den): 30 s of
    hall. Every third hit is Melee, one is the reflected Bounce. Avatar is up from 20 to 35, Battle Shout and Enrage all along;
    a potion at 25, one Heroism order at 22, Avatar cast at 24 and 25 (one use)."""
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
        create table member_aura (id integer primary key, run_id integer, t integer, guid integer, spell integer, what integer, caster integer);
        insert into run values (1, 1, 'abc', '');
        insert into bot values (3, 'Dpsqa', 1, 1);
    """)

    def ev(t, guid, name, d):
        con.execute("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,?,?,?,?,?)",
                    (T0 + int(t * 1000), guid, *name.split("."), json.dumps(d)))
    who = {"group": "Party-1", "instance_id": 7}
    ev(-10, 3, "Combat.spec.spec_set", {"to": 71})
    ev(-5, 3, "Group.run.enter", who)
    ev(5, None, "Group.run.keystone", who | {"result": "running", "level": 10, "challenge_mode": 9, "elapsed_ms": 5000})
    ev(19, 3, "Group.pull.engaged", {"guid": "C", "spawn_id": 1, "entry": CRITTER})
    ev(19, 3, "Group.pull.engaged", {"guid": "B", "spawn_id": 2, "entry": BRUTE})
    for t in range(20, 60):
        brute = t >= 50
        spell = 102 if t == 21 else 0 if t % 3 == 0 else 101
        ev(t, 3, "Combat.damage.done", {"spell": spell, "amount": 500, "target_entry": BRUTE if brute else CRITTER,
                                        "target_guid": "B" if brute else "C", **({"reflected": True} if spell == 102 else {})})
    ev(22, 3, "Combat.rotation.lust_order", {"spell": 200})
    ev(24, 3, "Combat.rotation.cast_verified", {"spell": 400})
    ev(25, 3, "Combat.cooldown.cast", {"spell": 400})
    ev(25, 3, "Combat.consumable.used", {"spell": 301, "category": "damage_potion"})
    ev(26, 3, "Combat.rotation.cast", {"spell": 400, "what": "override"})   # a note, not a use
    if wipe_at is not None:
        ev(wipe_at, None, "Group.wipe.wipe", who | {"result": "detected"})
    for spell, a, b in ((400, 20, 35), (500, 0, None), (600, 0, None), (301, 25, 55)):
        con.execute("insert into member_aura (run_id, t, guid, spell, what, caster) values (1,?,3,?,0,3)", (T0 + a * 1000, spell))
        if b:
            con.execute("insert into member_aura (run_id, t, guid, spell, what, caster) values (1,?,3,?,2,3)", (T0 + b * 1000, spell))
    con.commit()
    con.close()
    return p


def sides(mc, root, **kw):
    cache, db = make_log(root), make_db(root, **kw)
    wc = mc.WclCache(cache)
    ctx = mc.Ctx(mc.resolve_ref("7", wc), [mc.Ours(str(db))], mc.Ours(str(db)).parties(10), None, None, 10)
    return mc.byplace.collect(ctx)


def rows(section, title):
    return next(t for t in section.tables if t["title"].startswith(title))["rows"]


def test_places_and_equal_windows(mc, tmp_path):
    logs, keys = sides(mc, tmp_path)
    # log: hall from 10, den from 40; ours: hall from 20, den from 50
    assert logs[0]["places"]["hall"] == [10, 40] and keys[0]["places"]["hall"] == [20, 50]
    sec, ratios = mc.byplace.abilities(logs, keys, 25)
    hall = next(r for r in ratios if r["place"] == "hall")
    assert (hall["seconds"], hall["keys"], hall["logs"]) == (25, 1, 1)
    assert (hall["ref"], hall["ours"], hall["ratio"]) == (25_000, 12_500, .5)
    # the den is cut at the end of the shorter side: ours has 10 s of it
    den = next(r for r in ratios if r["place"] == "den")
    assert (den["seconds"], den["ref"], den["ours"]) == (pytest.approx(9, abs=1), pytest.approx(9000, abs=1000), pytest.approx(4500, abs=500))
    by_name = {r[0]: r for r in rows(sec, "hall:") for r in [r[1:]]}
    assert set(by_name) == {"Execute", "Melee", "Bounce (creature's spell)"}
    assert by_name["Execute"][1] == 25_000 and by_name["Execute"][6] == 25   # both ids of one name; hits
    assert rows(sec, "hall:")[0][1] == "Execute"                             # the most damage missing first


def test_a_wipe_ends_the_seconds_of_a_place(mc, tmp_path):
    logs, keys = sides(mc, tmp_path, wipe_at=28)
    _, ratios = mc.byplace.abilities(logs, keys, 25)
    assert next(r for r in ratios if r["place"] == "hall")["seconds"] == 8


def test_a_log_without_a_places_start_leaves_out_what_it_cannot_cut(mc):
    bounds = [("a", 0, 10), ("b", 10, None), ("c", None, 40), ("d", 40, 90)]
    assert mc.byplace.intervals(bounds, 100, True) == {"a": [0, 10], "d": [40, 90]}
    assert mc.byplace.intervals(bounds, 100, False) == {"a": [0, 10], "b": [10, 40], "d": [40, 90]}


def test_uptime_keeps_what_both_sides_record(mc, tmp_path):
    logs, keys = sides(mc, tmp_path)
    sec, got = mc.byplace.uptime(logs, keys, 25)
    hall = {(b): (r, o) for p, _, b, r, o, _ in got if p == "hall"}
    assert hall["Avatar"] == (1.0, pytest.approx(16 / 25, abs=.05))
    assert "damage potion" in hall                                   # the two potions are one buff
    assert "Battle Shout" not in hall and "Enrage" not in hall       # never in the log's buffs field
    assert sec.notes[-1].endswith("Battle Shout, Enrage") or "Battle Shout, Enrage" in sec.notes[-1]


def test_presses_and_flags(mc, tmp_path):
    logs, keys = sides(mc, tmp_path)
    sec, flags = mc.byplace.presses(logs, keys)
    assert {(x["place"], x["what"], x["flag"]) for x in flags} == {("den", "damage potion", "logs use it, ours do not"),
                                                                    ("hall", "damage potion", "ours use it, logs do not")}
    assert rows(sec, "Warrior-Arms: Avatar") == [["log 7", "12 hall"], ["ours qa" if keys[0]["label"] == "qa" else "ours " + keys[0]["label"], "24 hall"]]
    haste = rows(sec, "party: raid haste")
    assert haste[0][1] == "12 hall (Bloodlust)" and haste[1][1] == "22 hall (Heroism)"


def test_command_line(mc, tmp_path):
    make_log(tmp_path)
    db = make_db(tmp_path)
    args = ["--ref", "7", "--ours", str(db), "--cache", str(tmp_path / "wcl"), "--length", "25", "--out", str(tmp_path / "out")]
    for name in mc.byplace.NAMES:
        r = subprocess.run([sys.executable, str(CLI), name, *args], capture_output=True, text=True, env=os.environ)
        assert r.returncode == 0, r.stderr
    assert "By place" in (tmp_path / "out" / "report.md").read_text()
    r = subprocess.run([sys.executable, str(CLI), "presses", "--ref", "7", "--cache", str(tmp_path / "wcl")], capture_output=True, text=True, env=os.environ)
    assert r.returncode == 0 and "Warrior-Arms: Avatar" in r.stdout
    r = subprocess.run([sys.executable, str(CLI), "uptime", *args, "--dungeon", "none"], capture_output=True, text=True, env=os.environ)
    assert r.returncode == 2 and "no dungeon data file" in r.stderr


def test_a_key_is_paired_with_the_log_it_was_played_after(mc):
    side = lambda label, **more: dict(label=label, wipes=[], places={"pack": [0, 50]}, **more)
    logs = [side("one"), side("two")]
    found = lambda key: [(j["label"], n) for j, _, _, _, n in mc.byplace.pairs(logs, [key], "pack", 100)]
    assert found(side("key", own="two")) == [("two", 50)]
    assert found(side("key", own=None)) == found(side("key", own="unread")) == [("one", 50), ("two", 50)]
