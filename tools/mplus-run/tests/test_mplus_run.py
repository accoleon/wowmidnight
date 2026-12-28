"""Offline tests of mplus-run: a generated archive of two keys, a data file of its own, a faked command layer for `play`."""
import functools
import importlib.machinery
import importlib.util
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import types
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest
from click.testing import CliRunner

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import archive as arc  # noqa: E402
import front  # noqa: E402
import play as player  # noqa: E402

loader = importlib.machinery.SourceFileLoader("mplus_run", str(HERE.parent / "mplus-run"))
mr = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_run", loader))
sys.modules["mplus_run"] = mr
loader.exec_module(mr)

T0 = 1_700_000_000_000
TRASH, BOSS, AFAR = 5001, 6001, 5002
DUNGEON = f"""
name = "Test Halls"
map = 77
challenge_mode = 9
limit_s = 100
give_up_s = 90
guide = "{{guide}}"
stage = "{{stage}}"
strikes_from_afar = [{AFAR}]
[[boss]]
encounter = 31
name = "The Boss"
creature = {BOSS}
[[place]]
name = "start"
[[place]]
name = "hall"
pulls = {{{{ default = [1] }}}}
[[place]]
name = "The Boss"
boss = 31
"""
STAGE = "bot Tanka\n  keystone 9 10   # the key\nbot Heala\nparty Tanka,Heala\n  instance 77 mythic\n"


class Db:
    """A bot event archive with the columns the reader names."""

    def __init__(self, path):
        self.con = sqlite3.connect(path)
        self.con.executescript("""
            create table run (run_id integer primary key, started_ms integer, build text, label text);
            create table bot (guid integer primary key, name text, race integer, class integer);
            create table event (id integer primary key, run_id integer, t integer, guid integer, subsystem text, feature text, type text,
                                by text, map integer, x real, y real, z real, level integer, payload text);
            create index event_guid_t on event (guid, t);
            create index event_kind on event (subsystem, feature, type);
            create table encounter (id integer primary key, run_id integer, map integer, instance_id integer, difficulty integer,
                                    encounter_id integer, name text, opened_ms integer, ended_ms integer, result text);
            create table encounter_target (encounter integer, name text, max_health integer, health_end integer);
            create table encounter_player (encounter integer, guid integer, spec integer);
            insert into run values (1, 1, 'abc123', '');
        """)

    def add(self, s, guid, name, d, x=None, y=None, start=T0):
        subsystem, feature, kind = name.split(".")
        self.con.execute("insert into event (run_id, t, guid, subsystem, feature, type, by, x, y, payload) values (1,?,?,?,?,?,'',?,?,?)",
                         (start + int(s * 1000), guid, subsystem, feature, kind, x, y, json.dumps(d)))

    def party(self, instance, tank, healer, level, start=T0, names=("Zed", "Kedr")):
        """A party whose names say nothing of its roles; the specializations do."""
        self.con.execute("insert into bot values (?,?,3,6)", (tank, names[0] + f"x{instance}"))
        self.con.execute("insert into bot values (?,?,3,2)", (healer, names[1] + f"x{instance}"))
        who = dict(group=f"G{instance}", instance_id=instance)
        for g, spec in ((tank, 250), (healer, 65)):
            self.add(-20, g, "Combat.spec.spec_set", {"to": spec}, start=start)
            self.add(-10, g, "Group.run.enter", who, start=start)
        self.add(2, tank, "Group.run.keystone", who | dict(result="running", level=level, challenge_mode=9, elapsed_ms=2000), start=start)
        return who

    def close(self):
        self.con.commit()
        self.con.close()


def creature(n, entry):
    return f"Creature-0-1-77-0-{entry}-{n:010X}"


def play_key(db, who, tank, healer, start=T0, slow=False):
    """Trash 10-30 s with a gather, a healer's death at 25 s; the boss 50-70 s (slow: 50-120 s); complete at 70 s (120 s)."""
    add = lambda *a, **k: db.add(*a, **k, start=start)
    a, b, boss = creature(1, TRASH), creature(2, TRASH), creature(3, BOSS)
    end = 120 if slow else 70
    for s in range(0, end + 1):
        add(s, tank, "Movement.pos.at", {}, x=float(5 * min(s, 40)), y=0.0)
    add(5, tank, "Group.pull.capacity", who | dict(result="decide", chain=7, seq=1, chosen=2, beside=0, proj_death_chance=.3, max_death_chance=.2,
                                                   forced=True, reason="forced", refused="", route_pulls="1.0", members="Healer:h:45k:inf:13% Tank:t:371k:22.5:30% "))
    for s in (5, 13, 14):   # one gather begun three times
        add(s, tank, "Group.pull.chain", who | dict(result="begin", chain=7, pack=2))
        add(s + .5 if s > 5 else 12, tank, "Group.pull.chain", who | dict(result="stand", chain=7))
        add(s + .6 if s > 5 else 12.5, tank, "Group.pull.chain", who | dict(result="gathered", chain=7, pack=2, alive=2))
    for g, spawn in ((a, 501), (b, 502)):
        add(10, tank, "Group.pull.engaged", who | dict(guid=g, spawn_id=spawn, entry=TRASH, name="Guard"))
    for s in range(10, 31, 4):
        for g in (a, b):
            add(s, tank, "Combat.damage.done", dict(spell=1, target_guid=g, target_entry=TRASH, amount=10, killed=s == 30))
    add(9, tank, "Combat.damage.taken", dict(source_guid=creature(9, AFAR), source_entry=AFAR, source="Archer", hp=9, max_hp=10, health_removed=1))
    add(24, healer, "Combat.damage.taken", dict(source_guid=a, source_entry=TRASH, source="Guard", spell=8, hp=50, max_hp=100, health_removed=50))
    add(25, healer, "Combat.damage.taken", dict(source_guid=a, source_entry=TRASH, source="Guard", spell=0, hp=0, max_hp=100, health_removed=50, killed=True))
    add(25, healer, "Combat.death.died", {})
    add(27, healer, "Combat.death.revived", {})
    add(30, tank, "Group.run.keystone_forces", who | dict(forces=100, added=100, forces_need=100, entry=TRASH))
    for s in range(50, end + 1, 4):
        add(s, tank, "Combat.damage.done", dict(spell=1, target_guid=boss, target_entry=BOSS, amount=10, killed=False))
    db.con.execute("insert into encounter (run_id, map, instance_id, difficulty, encounter_id, name, opened_ms, ended_ms, result) "
                   "values (1,77,?,8,31,'The Boss',?,?,'kill')", (who["instance_id"], start + 50000, start + end * 1000))
    add(end, tank, "Group.run.keystone_complete", who | dict(elapsed_ms=end * 1000 + 15000, limit_ms=100000, in_time=not slow))
    add(end + 2, tank, "Group.run.end", who | dict(ended_by="finished"))
    add(end + 50, tank, "Combat.damage.done", dict(spell=1, target_guid=creature(8, 1), target_entry=1, amount=1))   # questing after the key


@pytest.fixture
def world(tmp_path, monkeypatch):
    dungeons = tmp_path / "dungeons"
    dungeons.mkdir()
    (tmp_path / "test.guide").write_text("route keystone 1 spawn 501,502 | x\nroute keystone/other 9 spawn 501 | x\n")
    (tmp_path / "party.stage").write_text(STAGE)
    (dungeons / "test-halls.toml").write_text(DUNGEON.format(guide=tmp_path / "test.guide", stage=tmp_path / "party.stage"))
    (dungeons / "bare.toml").write_text('name = "Bare"\nmap = 78\nchallenge_mode = 10\nlimit_s = 50\n[[boss]]\nencounter = 1\nname = "B"\n')
    monkeypatch.setattr(mr, "DUNGEONS", dungeons)
    monkeypatch.setattr(mr, "STORE", tmp_path / "store")
    monkeypatch.setenv("RUNTIME_ROOT", str(tmp_path / "rt"))   # the report keeps what it computes there
    (tmp_path / "rt/cache/warcraftlogs").mkdir(parents=True)
    db = Db(tmp_path / "set.sqlite")
    play_key(db, db.party(1, 11, 12, 10), 11, 12)
    play_key(db, db.party(2, 21, 22, 12), 21, 22, slow=True)
    db.close()
    return tmp_path


def run(*args):
    return CliRunner().invoke(mr.cli, [str(a) for a in args])


def build(world, span=90.0, name="set.sqlite", against=()):
    return mr.build_report(mr.dungeon("test-halls"), str(world / name), against, world / "out", span, compare=False, jobs=2)


# ---- the reader

def test_members_come_from_the_specialization_rows(world):
    keys = arc.Archive(world / "set.sqlite").keys(mr.mpc.SPEC_NAMES, 9)
    assert [(k.label, k.level, k.start_ms) for k in keys] == [("x1", 10, T0), ("x2", 12, T0)]
    assert keys[0].members[11]["role"] == "tank" and keys[0].members[11]["spec"] == "DeathKnight-Blood"
    assert keys[0].role("healer") == 12
    assert arc.Archive(world / "set.sqlite").keys(mr.mpc.SPEC_NAMES, 999) == []


def test_an_archive_is_named_by_its_set_directory(world):
    (world / "played").mkdir()
    (world / "played" / "bots-events.sqlite").write_bytes((world / "set.sqlite").read_bytes())
    db = arc.Archive(world / "played")
    assert db.label == "played" and [k.label for k in db.keys(mr.mpc.SPEC_NAMES, 9)] == ["x1", "x2"]
    (world / "empty").mkdir()
    with pytest.raises(arc.ArchiveError, match="no archive"):
        arc.Archive(world / "empty")


def test_a_key_is_read_to_its_completion_or_the_span(world):
    db = arc.Archive(world / "set.sqlite")
    fast, slow = db.keys(mr.mpc.SPEC_NAMES)
    assert db.read(fast).end == 70 and db.read(slow).end == 120
    cut = db.read(slow, 90)
    assert cut.end == 90 and cut.complete is None and cut.encounters[0].result == "open at the cut"
    assert max(x.t for x in cut.damage) <= 90


def test_cut_copy_ends_every_key_at_the_second(world):
    src = arc.Archive(world / "set.sqlite")
    before = (world / "set.sqlite").read_bytes()
    arc.cut_copy(src, src.keys(mr.mpc.SPEC_NAMES), 90, world / "cut.sqlite")
    con = sqlite3.connect(world / "cut.sqlite")
    assert con.execute("select max(t) from event").fetchone()[0] <= T0 + 90000
    assert con.execute("select result, ended_ms from encounter order by id").fetchall() == [("kill", T0 + 70000), ("cut", T0 + 90000)]
    assert (world / "set.sqlite").read_bytes() == before


# ---- the tables

def typed_copy(source, out, start=T0):
    """The same events as a server with typed hits writes them: `event_row`, tables for the hits, `event` a view over both,
    and the keys as rows of their own."""
    subprocess.run(["cp", str(source), str(out)], check=True)
    con = sqlite3.connect(out)
    base = "id integer primary key, run_id integer, t integer, guid integer, instance_id integer, x integer, y integer"
    con.executescript(f"""
        alter table event rename to event_row;
        create table unit (id integer primary key, guid text, low integer, entry integer, name text);
        create table damage_done ({base}, spell integer, target integer, amount integer, absorbed integer, flags integer);
        create table damage_taken ({base}, source integer, spell integer, health_removed integer, hp integer, max_hp integer, killed integer,
                                   original integer, absorbed integer);
        create table heal_done ({base}, target integer, effective integer, spell integer);
        create table damage_white ({base}); create table damage_pet_white ({base}); create table heal_projection ({base});
        create table member_sample (run_id integer, t integer, guid integer, x integer, y integer);
        create table member_aura (id integer primary key, run_id integer, t integer, guid integer);
        create table creature_sample (run_id integer, t integer, instance_id integer);
        create table creature_combat (run_id integer, instance_id integer, begin_ms integer, end_ms integer, end_by text);
        create table keystone_run (id integer primary key, run_id integer, instance_id integer, level integer, challenge_mode integer,
                                   party text, route text, started_ms integer, ended_ms integer, result text);
        create table keystone_member (keystone_run integer, guid integer, name text, race integer, class integer, spec integer);
        create view event as select id, run_id, t, guid, subsystem, feature, type, x, y, payload from event_row union all
          select d.id, d.run_id, d.t, d.guid, 'Combat', 'damage', 'done', d.x/100.0, d.y/100.0,
                 json_object('spell', d.spell, 'target_guid', u.guid, 'target_entry', u.entry, 'amount', d.amount)
          from damage_done d join unit u on u.id=d.target;
    """)
    units = {}

    def unit(guid, entry, name):
        if guid not in units:
            units[guid] = len(units) + 1
            con.execute("insert into unit values (?,?,0,?,?)", (units[guid], guid, entry, name))
        if name:
            con.execute("update unit set name=? where id=?", (name, units[guid]))
        return units[guid]
    rows = con.execute("select id, run_id, t, guid, x, y, type, payload from event_row where feature='damage'").fetchall()
    for i, run, t, g, x, y, kind, d in rows:
        d, head = json.loads(d), (i, run, t, g, None, x, y)
        if kind == "done":
            con.execute("insert into damage_done values (?,?,?,?,?,?,?, ?,?,?,0,?)",
                        (*head, d["spell"], unit(d["target_guid"], d["target_entry"], ""), d["amount"], int(d.get("killed", False))))
        else:
            con.execute("insert into damage_taken values (?,?,?,?,?,?,?, ?,?,?,?,?,?,?,?)",
                        (*head, unit(d["source_guid"], d["source_entry"], d["source"]), d.get("spell", 0), d["health_removed"], d["hp"], d["max_hp"],
                         int(d.get("killed", False)), d.get("original"), d.get("absorbed")))
    for i, run, t, g, x, y, d in con.execute("select id, run_id, t, guid, x, y, payload from event_row where feature='heal'").fetchall():
        d = json.loads(d)
        con.execute("insert into heal_done values (?,?,?,?,?,?,?, ?,?,?)", (i, run, t, g, None, x, y, unit(d["target_guid"], 0, "Zed"), d["effective"],
                                                                                d.get("spell")))
    con.execute("delete from event_row where feature in ('damage', 'heal')")
    for n, (instance, tank, healer, level, end) in enumerate(((1, 11, 12, 10, 70), (2, 21, 22, 12, 120)), 1):
        con.execute("insert into keystone_run values (?,1,?,?,9,?,null,?,?,'in_time')", (n, instance, level, f"G{instance}", start, start + end * 1000))
        for g, spec in ((tank, 250), (healer, 65)):
            con.execute("insert into keystone_member select ?, guid, name, race, class, ? from bot where guid=?", (n, spec, g))
    con.commit()
    con.close()


def test_a_typed_archive_reads_as_the_json_one(world):
    con = sqlite3.connect(world / "set.sqlite")
    con.execute("insert into event (run_id, t, guid, subsystem, feature, type, by, payload) values (1,?,12,'Combat','heal','done','',?)",
                (T0 + 22000, json.dumps(dict(spell=1, target_guid="Player-1-0000000B", effective=7))))
    con.commit()
    con.close()
    (world / "typed").mkdir()
    typed_copy(world / "set.sqlite", world / "typed" / "set.sqlite")
    old, new = arc.Archive(world / "set.sqlite"), arc.Archive(world / "typed" / "set.sqlite")
    keys = [a.keys(mr.mpc.SPEC_NAMES) for a in (old, new)]
    assert keys[0] == keys[1]
    assert old.newest_ms() == new.newest_ms()
    for k in keys[0]:
        assert old.read(k, 90) == new.read(k, 90)
        assert old.last_ms(k.run, k.members) == new.last_ms(k.run, k.members)
    assert new.read(next(k for k in keys[0] if k.instance == 1), 90).healed == [(22.0, 11, 7, 12, 1)]
    count = lambda a: {k: len(v) for k, v in a.scan(keys[0], "damage", "done").items()}
    assert count(old) == count(new)


def test_a_hit_absorbed_whole_and_the_samples(world):
    typed_copy(world / "set.sqlite", world / "typed.sqlite")
    con = sqlite3.connect(world / "typed.sqlite")
    con.execute("insert into damage_done values (100000,1,?,11,1,0,0, 1,1,0,50,0)", (T0 + 20000,))
    con.executemany("insert into member_sample values (1,?,11,?,0)", [(T0 + s * 500, s * 100) for s in range(20)])
    con.commit()
    con.close()
    a = arc.Archive(world / "typed.sqlite")
    rows = a.read(next(k for k in a.keys(mr.mpc.SPEC_NAMES) if k.instance == 1))
    assert all(d.amount for d in rows.damage)
    assert rows.positions == [(s / 2, float(s), 0.0) for s in range(20)]


def test_cut_copy_of_a_typed_archive_cuts_every_table(world):
    typed_copy(world / "set.sqlite", world / "typed.sqlite")
    a = arc.Archive(world / "typed.sqlite")
    arc.cut_copy(a, a.keys(mr.mpc.SPEC_NAMES), 60, world / "cut.sqlite")
    con = sqlite3.connect(world / "cut.sqlite")
    for table in arc.event_tables(con):
        assert (con.execute(f"select max(t) from {table} where guid is not null").fetchone()[0] or 0) <= T0 + 60000
    assert con.execute("select distinct result, ended_ms from keystone_run").fetchall() == [("cut", T0 + 60000)]


def test_report_tables(world):
    doc = build(world)
    fast, slow = doc["sets"]["set"]["keys"]
    assert (fast["result"], fast["time"], fast["in_time"]) == ("finished", 85.0, True)
    assert (slow["result"], slow["time"], slow["bosses_killed"], slow["place"]) == ("given up", None, 0, "The Boss")
    assert [(p["place"], p["seconds"]) for p in fast["places"]] == [("start", 10.0), ("hall", 40.0), ("The Boss", 20.0)]
    assert [p["finished"] for p in slow["places"]] == [True, True, False]
    assert fast["places"][1]["forces"] == 100
    d = fast["deaths_list"][0]
    assert (d["t"], d["member"], d["place"], d["alive"], d["killer"], d["killer_pull"]) == \
        (25.0, "Paladin-Holy", "hall", 2, "Guard", "pull 1, in the gather")
    assert d["first"] and not d["wipe"] and d["lost"][0]["pct"] == 50.0 and "Divine Shield (never cast)" in d["ready"]
    assert fast["classes"]["fight"] == 42 and sum(fast["classes"].values()) == 71


def test_a_blow_from_afar_alone_is_no_fight(world):
    doc = build(world)
    assert doc["sets"]["set"]["keys"][0]["places"][0]["out_of_combat"] == 10


def test_a_chain_begun_again_at_once_is_one_gather(world):
    g = build(world)["sets"]["set"]["keys"][0]["gathers"]
    assert len(g) == 1 and g[0]["repeats"] == 2 and g[0]["pack"] == 2 and g[0]["deaths"] == 1 and g[0]["forced"]


def test_the_whole_key_with_span_zero(world):
    slow = build(world, None)["sets"]["set"]["keys"][1]
    assert (slow["result"], slow["time"], slow["in_time"]) == ("finished", 135.0, False)


def test_report_files_are_the_same_bytes_twice(world):
    for out, seed in (("a", "1"), ("b", "2")):
        env = os.environ | {"PYTHONHASHSEED": seed, "MPLUS_RUN_DUNGEONS": str(world / "dungeons"), "MPLUS_COMPARE_STORE": str(world / "store"),
                            "RUNTIME_ROOT": str(world)}
        r = subprocess.run([sys.executable, HERE.parent / "mplus-run", "report", world / "set.sqlite", "--against", f"old={world / 'set.sqlite'}",
                            "--dungeon", "test-halls", "--out", world / out], env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert "whole report" in r.stderr
    assert (world / "a/report.json").read_bytes() == (world / "b/report.json").read_bytes()
    text = (world / "a/report.md").read_text()
    assert "not timed, given up at 90 s" in text and "| +10 | old |" in text and "mplus-compare is left out" in text


def test_report_refuses_two_sets_of_one_name_and_a_foreign_archive(world):
    with pytest.raises(mr.Fail, match="two sets named set"):
        build(world, against=(str(world / "set.sqlite"),))
    with pytest.raises(mr.Fail, match="no keystone run of Bare"):
        mr.build_report(mr.dungeon("bare"), str(world / "set.sqlite"), (), world / "out", 50, compare=False)


def fake_log(monkeypatch):
    """Every stored run is one log of the test dungeon: trash from 10 s, the boss from 40 s of its key."""
    ev = lambda t, target, source=1, **k: dict(timestamp=t * 1000, type="damage", sourceID=source, targetID=target, **k)

    class Log:
        record = dict(run_id="5", mythic_level=11, clear_time_ms=63000, deaths=[], enemies=[])
        lead_s = 7.0
        clock = staticmethod(lambda: "log 5: second 0 is fight second 7.0")
        fs = staticmethod(lambda ts: ts / 1000 - 7)
        players = staticmethod(lambda: {1: {"spec": "DeathKnight-Blood", "role": "tank"}})
        owner = staticmethod(dict)
        master = staticmethod(lambda: ({7: dict(gameID=TRASH), 8: dict(gameID=BOSS)}, {}))
        positions = staticmethod(dict)
        events = staticmethod(lambda kind, *_, **__: [ev(18, 1, source=7)] if kind == "DamageTaken" else [])

    monkeypatch.setattr(mr.mpc, "resolve_ref", lambda *_: Log())
    monkeypatch.setattr(mr.mpc, "ref_damage_events", lambda *_: [ev(t, 7) for t in range(17, 38, 4)] + [ev(t, 8) for t in range(47, 71, 3)])
    monkeypatch.setattr(mr.mpc, "ref_gathers", lambda *_: [1])


def stored(monkeypatch, **runs):
    """The dungeon's stored logs: {run: its level, or its fields}; `route`: route name -> the run it was read from."""
    routes = runs.pop("routes", {})
    facts = {r.lstrip("r"): dict(level=11, time=63.0, deaths=0, specs=["DeathKnight-Blood"]) | (x if isinstance(x, dict) else dict(level=x)) for r, x in runs.items()}
    monkeypatch.setattr(mr.Dungeon, "logged", facts)
    monkeypatch.setattr(mr.Dungeon, "records", lambda self: list(facts))
    monkeypatch.setattr(mr.Dungeon, "own_log", lambda self, route: routes.get(route))


def test_a_reference_log_gives_places_and_struck_creatures(world, monkeypatch):
    fake_log(monkeypatch)
    dun = mr.dungeon("test-halls")
    dun.places[1]["log_creatures"] = [TRASH]
    log, _ = mr.read_log(dun, "5")
    assert [(p["place"], p["seconds"]) for p in log["places"]] == [("start", 10.0), ("hall", 30.0), ("The Boss", 21.0)]
    assert log["struck"]["median"] == 1


class Struck:
    """What `log_starts` reads of a side: the bosses' first and last blows."""

    def __init__(self, **boss):
        self.boss = boss and {int(k[1:]): v for k, v in boss.items()}


def starts_of(blows, near=None, boss=(100.0, 120.0), pause=30, extra=(), spawned=None):
    """`log_starts` of a dungeon of two gathers, a boss, and the places after it; `blows` [(second, creature, entry)]."""
    layout = SimpleNamespace(data=dict(log_pause_s=pause), creature={1: 900}, spawned=spawned, places=[
        dict(name="start"), dict(name="first", creatures=[1]), dict(name="second", log_pause=True), dict(name="The Boss", boss=1),
        dict(name="walk", after=1), dict(name="valley", log_new=True), dict(name="field", log_creatures=[7]),
        dict(name="ridge", log_area=[500, 500, 20]), *extra])
    damage = [SimpleNamespace(t=t, target=g, entry=e) for t, g, e in blows]
    return mr.places.log_starts(layout, Struck(b1=boss), damage, near)


BLOWS = [(5, "a", 1), (25, "b", 2), (60, "c", 3), (62, "a", 1), (100, "boss", 900), (110, "add", 4), (130, "v", 5), (150, "s", 7),
         (170, "far", 7), (190, "r", 8)]


def test_a_log_starts_its_places_at_the_first_blows_on_their_creatures():
    at = {"v": (0, 0), "s": (0, 0), "far": (0, 0), "r": (505, 510)}
    starts, why = starts_of(BLOWS, lambda g, t: at.get(g))
    # the second gather after the pause; the boss's add struck during the fight is not the valley; a second blow ends no pause
    assert starts == dict(second=60, valley=130, field=150, ridge=190) and not why


def test_a_place_a_log_does_not_tell_has_a_reason():
    starts, why = starts_of(BLOWS, lambda g, t: None, pause=40)
    assert "second" not in starts and why["second"].startswith("0 pauses over 40 s between first blows where 1 places take one each")
    assert "area" in why["ridge"]
    starts, why = starts_of([b for b in BLOWS if b[2] != 7])
    assert why["field"] == "no blow on its creatures"
    assert starts_of(BLOWS, pause=15)[1]["second"].startswith("2 pauses")
    starts, why = mr.places.log_starts(SimpleNamespace(data={}, creature={1: 900}, spawned=None, places=[dict(name="The Boss", boss=1), dict(name="valley", log_new=True)]),
                                       Struck(), [])
    assert why == {"valley": "no blow on the boss before it"}
    early = starts_of(BLOWS, lambda g, t: (500, 500) if g == "v" else None)
    assert early[1]["ridge"].startswith("its first blow at 130 s lies before")


def test_a_creature_summoned_in_the_fight_ends_no_pause():
    """The first blows of log 24504698 before The Hoardmonger: Starvation Effigies 245567 its Spirits summon fall into both pauses."""
    blows = [(t, i, e) for i, (t, e) in enumerate([(15.2, 241813), (42.4, 241816), (68.0, 245567), (114.3, 241813), (121.4, 241816), (146.6, 245567),
                                                   (173.1, 245567), (199.3, 241808), (204.5, 241813), (233.1, 900)])]
    layout = lambda spawned: SimpleNamespace(data=dict(log_pause_s=30), creature={1: 900}, spawned=spawned,  # noqa: E731
                                             places=[dict(name="second", log_pause=True), dict(name="third", log_pause=True), dict(name="The Boss", boss=1)])
    damage = [SimpleNamespace(t=t, target=g, entry=e) for t, g, e in blows]
    assert mr.places.log_starts(layout((241808, 241813, 241816)), Struck(b1=(233.1, 445.0)), damage) == (dict(second=114.3, third=199.3), {})
    assert set(mr.places.log_starts(layout(None), Struck(b1=(233.1, 445.0)), damage)[1]) == {"second", "third"}
    # a log whose two pauses show with every creature keeps them, although a summoned one hides a third stretch of its first gather
    blows = [(13, 241813), (30, 241816), (55, 245567), (72, 241813), (113, 241813), (228, 241808)]
    damage = [SimpleNamespace(t=t, target=i, entry=e) for i, (t, e) in enumerate(blows)]
    assert mr.places.log_starts(layout((241808, 241813, 241816)), Struck(b1=(259.0, 445.0)), damage)[0] == dict(second=113, third=228)


def test_a_key_is_never_compared_with_another_log_than_the_one_of_its_route(world, monkeypatch):
    stored(monkeypatch, r5=10, r6=10, routes={"one": "5"})
    dun = mr.dungeon("test-halls")
    with pytest.raises(mr.mpc.Fail, match="route one was read from log 5, which cannot be read.*: no start for hall"):
        dun.log_beside("one", 10, [], {"5": "no start for hall"})
    assert dun.log_beside("one", 10, [], {"6": "no page"})["log"] == "5"
    assert dun.log_beside("two", 10, [], {"5": "no start for hall"})["log"] == "6"


def test_a_log_without_a_start_is_not_read(world, monkeypatch):
    fake_log(monkeypatch)
    dun = mr.dungeon("test-halls")
    dun.places[1]["log_creatures"] = [12345]
    with pytest.raises(mr.mpc.Fail, match="no start for hall: no blow on its creatures"):
        mr.read_log(dun, "5")


def on_routes(world, *names):
    (world / "cache/warcraftlogs").mkdir(parents=True)
    con = sqlite3.connect(world / "set.sqlite")
    con.execute("update event set payload=json_set(payload, '$.level', 10) where type='keystone'")
    for instance, name in enumerate(names, 1):
        con.execute("insert into event (run_id, t, guid, subsystem, feature, type, by, payload) values (1,?,?,'Group','pull','route','',?)",
                    (T0 + 3000, instance * 10 + 1, json.dumps(dict(instance_id=instance, difficulty=8, route_name=name))))
    con.commit()
    con.close()


def test_a_key_is_compared_with_the_log_of_its_route(world, monkeypatch):
    fake_log(monkeypatch)
    stored(monkeypatch, r5=10, r6=10, routes={"one": "5", "two": "6"})
    monkeypatch.setattr(mr.mpc, "runtime_root", lambda: world)
    on_routes(world, "one", "two")
    doc, dun = build(world), mr.dungeon("test-halls")
    assert {k["key"]: k["log"] for k in doc["sets"]["set"]["keys"]} == {"x1": "5", "x2": "6"} and set(doc["logs"]) == {"5", "6"}
    views = mr.log_views(doc, 10)
    assert [(title, [k["key"] for k in sets["set"]["keys"]], list(logs)) for title, sets, logs in views] == \
        [(", x1 beside their log 5", ["x1"], ["5"]), (", x2 beside their log 6", ["x2"], ["6"])]
    text = mr.render(doc, dun)
    assert text.count("fight second 7.0") == 2     # one line per log
    assert "## Each key beside its log, +10" in text and "## Seconds per place, +10" not in text and "| x2 | two |" in text
    assert "| key | set | The Boss |" in text and "| x2 | set | 41 to 90 (0; 1.0) / 21 (0; 1.0) |" in text
    keys = arc.Archive(world / "set.sqlite").keys(mr.mpc.SPEC_NAMES, 9)
    assert mr.compare_groups(keys, lambda k: dun.own_log(k.route)) == [(10, "10-5", ["--ref", "5", "--level", "10", "--party", "x1"]), (10, "10-6", ["--ref", "6", "--level", "10", "--party", "x2"])]


def test_a_set_on_one_route_keeps_the_report_of_one_log(world, monkeypatch):
    fake_log(monkeypatch)
    stored(monkeypatch, r5=11)
    monkeypatch.setattr(mr.mpc, "runtime_root", lambda: world)
    on_routes(world, "one", "one")
    doc, dun = build(world), mr.dungeon("test-halls")
    text = mr.render(doc, dun)
    assert set(doc["logs"]) == {"5"} and "Each key beside its log" not in text and "log +11" in text and "## Seconds per place, +10\n" in text
    members = text.split("## By member and by creatures in the fight, +10")[1].split("\n## ")[0]
    assert "DeathKnight-Blood" in members and "- / 0 (-)" in members        # the healer's specialization, which the log's party has not
    assert "| 5: +11, 63 s, 0 deaths |" in text and "| 1 of 2 |" in text and "no stored log of +10" in text
    assert mr.compare_groups(arc.Archive(world / "set.sqlite").keys(mr.mpc.SPEC_NAMES, 9), lambda k: "5") == [(10, "10", ["--ref", "5", "--level", "10"])]


def test_the_log_of_a_route_is_the_first_of_its_corridor(world):
    with open(world / "test.guide", "a") as f:
        f.write("# corridor of route keystone/other: mplus-ref corridor test-halls keystone/other 7 8 (the first is the reference)\n")
    (world / "store/test-halls").mkdir(parents=True)
    dun = mr.dungeon("test-halls")
    assert dun.own_log("other") is None     # not stored
    (world / "store/test-halls/7.json").write_text("{}")
    assert dun.own_log("other") == "7" and dun.own_log("default") is None
    assert dun.own_log("log-7") == "7" and dun.own_log("log-9") is None     # by its name, without a corridor


def test_the_log_of_a_key_is_of_its_level(monkeypatch, world):
    stored(monkeypatch, r1=dict(level=14, specs=["A", "B", "B"]), r2=dict(level=10, specs=["A", "B"], deaths=1), r3=dict(level=10, specs=["A", "C"], time=50),
           r4=dict(level=10, specs=["A", "C"], time=40), r5=dict(level=10, specs=["A", "B"], deaths=2, time=30), routes={"one": "1", "two": "3"})
    dun = mr.dungeon("test-halls")
    choose = lambda *a: {k: v for k, v in dun.log_beside(*a).items()}
    assert choose("one", 14, ["C"]) == dict(log="1", own=True, shared=0)                     # the log of the route, at its level
    assert choose("one", 10, ["A", "B", "B"]) == dict(log="2", own=False, shared=2)          # another level: the most specializations, then deaths
    assert choose("two", 10, ["A", "B"])["log"] == "3"
    assert choose("other", 10, ["A", "C"])["log"] == "4"                                     # then the time
    assert choose("other", 10, ["A", "C"], ["4"])["log"] == "3"                              # a log that cannot be read is passed over
    assert choose("one", 13, ["A", "B", "B"]) == dict(log="1", own=True, shared=3)           # the nearest level
    assert dun.level_logs(11) == ["2", "3", "4", "5"] and dun.log_beside("one", 10, [], list("12345")) is None


def test_the_deaths_of_a_run_without_its_log_are_those_its_time_paid_for():
    record = dict(mythic_level=20, clear_time_ms=1_676_400, deaths=[], logged_run_id=None, wcl=dict(fight_start_ms=0, fight_end_ms=1_654_900))
    assert mr.run_deaths(record) == 2 and mr.run_deaths(record | dict(logged_run_id=7)) == 0


def test_the_stored_runs_a_key_can_be_compared_with(world):
    (world / "store/test-halls").mkdir(parents=True)
    run_ = lambda **k: json.dumps(dict(mythic_level=10, clear_time_ms=60000, roster=[{"class": "Death Knight", "spec": "Blood"}], wcl=dict(report="a", fight=1)) | k)
    for name, text in (("1", run_()), ("2", run_(wcl={"status": "none"})), ("3", run_())):
        (world / f"store/test-halls/{name}.json").write_text(text)
    assert mr.dungeon("test-halls").logged["1"] == dict(level=10, time=60.0, deaths=0, specs=["DeathKnight-Blood"])
    assert set(mr.dungeon("test-halls").logged) == {"1", "3"}


# ---- changes

def test_damage_by_place_and_part():
    """Three creatures by second 10: the gather ends there, and the seconds nobody strikes count in the stack."""
    D = mr.arc.Damage
    damage = [D(0, 1, 0, 100, False, "a", 7, False), D(10, 1, 0, 100, False, "b", 7, False), D(10, 2, 0, 100, False, "c", 7, False),
              D(20, 2, 0, 600, False, "a", 7, True)]
    side = mr.Side(types.SimpleNamespace(afar=set(), creature={}), damage, [], 40)
    spec = {1: "A", 2: "B"}.get
    gather, stack = mr.phase_rows([("x", 0, 40), ("open", 41, None)], side, damage, spec, set())
    pace = mr.pace_rows([(5, 10), (400, 30)], 200, [350], 500)
    assert pace["300"] == dict(forces_pct=5, bosses=0, over=False) and pace["600"] == dict(forces_pct=20, bosses=1, over=True)
    assert (gather["phase"], gather["seconds"], gather["damage"], gather["struck_s"]) == ("gather", 10, 100, .1)
    assert (stack["phase"], stack["offset"], stack["seconds"], stack["damage"], stack["specs"]) == ("stack", 10, 30, 800, {"A": 100, "B": 700})
    _, forced = mr.phase_rows([("x", 0, 40), ("open", 41, None)], side, damage, spec, set(), forces=[(5, 10), (20, 30)], need=200)
    assert (forced["killed"], forced["forces_pct"], stack["forces_pct"]) == (1, 15, None)
    assert gather["finished"] and not stack["running"]
    (boss,) = mr.phase_rows([("x", 0, 40)], side, damage, spec, {"x"})
    assert (boss["phase"], boss["damage"]) == ("boss", 900)
    close = [D(t, g, 0, 1, False, "a", 7, False) for t, g in ((0, 1), (0, 2), (3, 1), (6, 1), (7, 2), (9, 1), (9, 3))]
    (idle,) = mr.phase_rows([("x", 0, 10)], mr.Side(types.SimpleNamespace(afar=set(), creature={}), close, [], 9), close, spec, {"x"}, dead=[(2, 1.5, 4)])
    assert idle["idle"]["A"] == 0 and idle["idle"]["B"] == 8 and idle["dead"]["B"] == 2      # B strikes at 0 and 7 and is dead at 2 and 3
    (c,) = mr.curve_rows([("x", 0, 40), ("open", 41, None)], [d._replace(amount=d.amount * 10000) for d in damage])
    assert c["at"] == {"0.25": 10, "0.5": 20, "0.75": 20, "0.9": 20} and (c["last_blow"], c["seconds"]) == (20, 40)
    bands = mr.band_rows(side, damage)
    assert sum(b["seconds"] for b in bands.values()) == 41 and sum(b["damage"] for b in bands.values()) == 900


def test_a_place_not_finished_is_read_to_the_end_of_the_side():
    D = mr.arc.Damage
    damage = [D(t, 1, 0, 100, False, "a", 7, False) for t in (10, 12, 30)]
    side = mr.Side(types.SimpleNamespace(afar=set(), creature={}), damage, [], 40)
    bounds = [("x", 0, 10), ("open", 10, None), ("later", None, None)]
    open_ = [p for p in mr.phase_rows(bounds, side, damage, lambda g: "A", set()) if p["place"] == "open"]
    assert [(p["finished"], p["running"]) for p in open_][-1] == (False, True) and open_[-1]["start"] + open_[-1]["seconds"] == side.n


def log_of_a_place():
    """A log that reaches the hall at 100 s: its gather 10 s at 30 a second, its stack 10 s, the next place from 120 s."""
    part = lambda phase, start, damage: dict(place="hall", phase=phase, start=start, offset=start - 100, seconds=10, finished=True, running=False,
                                             damage=damage, struck_s=1.0, specs={"A": damage}, idle={}, dead={})
    timeline = {str(s): [2, {"7": 30}, {"A": 30}] for s in range(100, 160)}
    return dict(phases=[part("gather", 100, 300), part("stack", 110, 300)], timeline=timeline, idle={"A": [101, 125]},
                alive=[0] * 100 + [4] * 60, killed=[105, 121, 149, 150], reach=dict(forces=[[105, 10], [121, 30], [150, 40]]), forces_need=200,
                taken=[dict(place="hall", start=100, seconds=20, rows=[dict(to="tank", entry=9, spell=5, hits=20, damage=2000)])],
                hits=[[s, "tank", 9, 5, 1, 100] for s in range(100, 160)])


def test_the_log_beside_a_part_we_finished_and_one_we_did_not():
    log = log_of_a_place()
    ours = dict(place="hall", phase="gather", offset=0, seconds=20, finished=True, damage=200)
    beside = mr.part_beside(ours, log)
    # The log's own part: 30 a second, which over our 20 s is 600.
    assert (beside["seconds"], beside["damage"], mr.seconds_lost(ours, beside)) == (10, 300, 10)
    # Not finished: the same seconds from the log's arrival, past its own place when ours is longer.
    ours = dict(place="hall", phase="stack", offset=20, seconds=30, finished=False, damage=200)
    beside = mr.part_beside(ours, log)
    assert (beside["start"], beside["seconds"], beside["damage"], beside["idle"]["A"]) == (120, 30, 900, 1)
    assert (beside["alive"], beside["killed"], beside["forces_pct"]) == (4, 2, 10)
    # 700 short of the log's 30 a second.
    assert mr.seconds_lost(ours, beside) == pytest.approx(700 / 30)
    assert mr.seconds_lost(ours, beside | dict(damage=0)) is None
    assert mr.part_beside(ours | dict(place="other"), log) is None


def test_damage_taken_in_a_place_not_finished_is_beside_the_same_seconds_of_the_log():
    log = log_of_a_place()
    assert mr.taken_beside(dict(place="hall", finished=True, seconds=5), log) == {("tank", 9, 5): (20, 2000)}
    assert mr.taken_beside(dict(place="hall", finished=False, seconds=30), log) == {("tank", 9, 5): (30, 3000)}


def test_the_report_shows_the_place_a_key_did_not_finish(world, monkeypatch):
    fake_log(monkeypatch)
    stored(monkeypatch, r5=12)
    monkeypatch.setattr(mr.mpc, "runtime_root", lambda: world)
    (world / "cache/warcraftlogs").mkdir(parents=True)
    file = world / "dungeons/test-halls.toml"
    file.write_text(file.read_text().replace('name = "hall"\n', 'name = "hall"\nlog_new = true\n'))
    con = sqlite3.connect(world / "set.sqlite")
    con.execute("insert into event (run_id, t, guid, subsystem, feature, type, by, payload) values (1,?,21,'Combat','damage','taken','',?)",
                (T0 + 60000, json.dumps(dict(source_guid=creature(3, BOSS), source_entry=BOSS, source="The Boss", spell=8, hp=60, max_hp=100, health_removed=40, original=40))))
    con.commit()
    con.close()
    text = mr.render(build(world), mr.dungeon("test-halls"))
    part = text.split("## Damage by place and part, +12")[1].split("\n## ")[0]
    # The boss of the slow key is in the fight when the key is cut at 90 s.
    assert "s behind" in part and "### beside log 5" in part and "| The Boss | boss | set | 41 to 90 / 41 |" in part
    assert "Damage over the clock" not in text and "per second of the clock" not in text
    assert "| x2 |" in text.split("## Damage by place and part, +12")[1].split("### beside")[0]
    taken = text.split("## Damage taken by place, +12")[1].split("\n## ")[0]
    assert "| The Boss, 41 s to 90 | tank | all | - | 1.0 / 0 / 0.0 | - |" in taken


def test_report_json_leaves_out_what_the_logs_hold_by_the_second(world, monkeypatch):
    fake_log(monkeypatch)
    stored(monkeypatch, r5=11)
    monkeypatch.setattr(mr.mpc, "runtime_root", lambda: world)
    (world / "cache/warcraftlogs").mkdir(parents=True)
    monkeypatch.setattr(mr.mpc, "ref_damage_events", lambda *_: [dict(timestamp=17000, type="damage", sourceID=1, targetID=7, amount=5)])
    doc = build(world)
    log = mr.written(doc)["logs"]["5"]
    assert set(mr.PER_SECOND) <= set(doc["logs"]["5"]) and not set(mr.PER_SECOND) & set(log)
    assert {len(v) for v in log["timeline"].values()} == {2} and {len(v) for v in doc["logs"]["5"]["timeline"].values()} == {3}


def test_the_seconds_of_a_place_beside_each_keys_own_log_name_an_unfinished_one():
    assert mr.seconds_so_far(dict(seconds=86.4, finished=False), dict(end=330.0)) == "86 to 330"
    assert mr.seconds_so_far(dict(seconds=86.4, finished=True), dict(end=330.0)) == "86"
    assert mr.seconds_so_far(dict(seconds=30.0, finished=False, running=False), dict(end=330.0)) == "30"


def test_changes_counts_groups_and_what_followed(world):
    r = run("changes", world / "set.sqlite", "--feature", "pull", "--type", "chain", "--where", "result=begin", "--by", "role", "--value", "pack",
            "--within", 20, "--then", "death.died")
    assert r.exit_code == 0, r.output
    assert "+10: 3 in 1 of 1 keys | x1 3" in r.output
    assert "role=tank: 3 | pack median 2.00, 2.00 to 2.00 (3) | within 20 s: a death after 3, deaths 3, a wipe after 0" in r.output
    assert "death.died after 3" in r.output


def test_changes_merges_and_tests_fields(world):
    r = run("changes", world / "set.sqlite", "--feature", "pull", "--type", "chain", "--where", "result=begin|stand", "--where", "chain>=7",
            "--merge", 5, "--by", "result", "--level", 10, "--examples", 1)
    assert "result=begin: 2" in r.output and "+12" not in r.output
    assert run("changes", world / "set.sqlite", "--feature", "pull", "--type", "chain", "--where", "nonsense").exit_code != 0


def test_changes_names_the_types_when_none_match_but_an_older_set_may_lack_them(world):
    with pytest.raises(mr.Fail, match="types of pull: capacity 2"):
        mr.change_rows(None, str(world / "set.sqlite"), world, "pull", "missing", (), (), None, 30, 0, (), None, None, True)
    keys, rows, stalls = mr.change_rows(None, str(world / "set.sqlite"), world, "pull", "missing", (), (), None, 30, 0, (), None, None, False)
    assert len(keys) == 2 and rows == [] and stalls == {"x1": [], "x2": []}


# ---- dungeons

def test_dungeons_lists_what_a_data_file_lacks(world):
    r = run("dungeons")
    assert r.exit_code == 0, r.output
    bare = r.output.split("bare: ")[1].split("test-halls: ")[0]
    assert "given up at 52 s" in bare and "lacks stage" in bare and "lacks boss.creature of B" in bare
    assert "lacks stage" not in r.output.split("test-halls: ")[1]


def test_the_repository_data_files_load():
    for path in sorted((HERE.parent / "dungeons").glob("*.toml")):
        d = mr.Dungeon(path)
        assert d.name and d.map and d.mode
    den = mr.Dungeon(HERE.parent / "dungeons" / "den-of-nalorakk.toml")
    for name in {n for p in den.places for n in p.get("pulls", {})}:
        pulls = set(den.route(name).values())
        assert pulls and all(set(p["pulls"][name]) <= pulls for p in den.places if "pulls" in p)
    assert player.stage_keys(den.path("stage").read_text(), den.mode) == [20]


@pytest.mark.parametrize("name, level, count", [("den-of-nalorakk-parties.stage", 24, 8), ("den-of-nalorakk-parties-20.stage", 20, 5)])
def test_every_party_of_the_den_plays_the_route_of_its_log(name, level, count):
    den = mr.Dungeon(HERE.parent / "dungeons" / "den-of-nalorakk.toml")
    text = (HERE.parent / "dungeons" / name).read_text()
    parties = player.split_parties(text)
    assert len(parties) == count and player.stage_keys(text, den.mode) == [level] * count
    for party in parties:
        route = player.route_of(party)
        run = next(line.split("run ")[1].split(")")[0] for line in party.splitlines() if line.startswith("# races logged"))
        assert den.own_log(route) == run and set(den.route(route).values())
        assert all(route in p["pulls"] and any(field in p for field in ("creatures", *mr.places.LOG_RULES)) for p in den.places if "pulls" in p)


# ---- play

class FakeClock:
    def __init__(self, now):
        self.now = now

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s


class FakeShell:
    """Answers the commands of a healthy slice; `answers` replaces one by a word of its command line."""

    def __init__(self, on_stage=lambda: None, **answers):
        self.calls, self.on_stage, self.stopped = [], on_stage, False
        self.answers = {"rev": (0, "rev ok: s1 runs abc123 (its tree HEAD)\n"), "check": (0, "world files=3 applied=3 pending=0 newest=x\n"),
                        "count": (1, "0\n"), "bots perf": (0, "BOTPERF world_tick bots=1 max_us=5430 core_pct=4\n"),
                        "server info": (0, "TrinityCore rev. abc123\nUpdate time diff: 12ms.\n"), "restart": (0, ""), "down": (0, ""), "verify": (0, "10 of 10 bots as staged\n"),
                        "inspect": (0, "2026-01-01T00:00:00.123456789Z\n"), "list": (0, "TIME PID SIG EXE\nThu 18:08:54 493904 SIGSEGV /usr/local/bin/worldserver\n")} | answers

    def run(self, args, timeout=120):
        args = [str(a) for a in args]
        self.calls.append(args)
        if "stage" in args:
            self.on_stage()
            return self.answers.get("stage", (0, "8 lines, 8 ok, 0 failed\n"))
        if "suffix" in args:
            return 0, STAGE.replace("Tanka", "Tanka" + args[-1]).replace("Heala", "Heala" + args[-1])
        return next(v for k, v in self.answers.items() if k in args)

    def stop(self):
        self.stopped = True


@pytest.fixture
def slice_root(world, monkeypatch):
    d = world / "stacks/active/s1"
    (d / "logs/worldserver").mkdir(parents=True)
    (d / "configs/bots.d").mkdir(parents=True)
    (d / ".env").write_text("STACK_NAME=s1\n")
    (d / "logs/worldserver/Server.log").write_text("up\n")
    (d / "configs/worldserver.conf").write_text("Log.Async.Enable = 1\n")
    (d / "configs/bots.d/bots.conf").write_text("".join(f"{k} = {v}\n" for k, v in player.EXPECTED.items() if k.startswith("Bot.")))
    db = Db(d / player.arc.LIVE_FILE)
    db.con.execute("update run set started_ms=?", (int(time.time() * 1000) + 5000,))
    db.close()
    monkeypatch.setattr(player.os, "getloadavg", lambda: (3.0, 3.0, 3.0))
    return world


def make_plan(root, shell, levels="10x1,12x1", clock=None, **kw):
    a = dict(stage=None, out=root / "out", load_max=40, tick_max=200, wait_s=30, down=False, until_s=None, stage_s=None) | kw
    clock = clock or FakeClock(time.time())
    return player.Plan(root, "s1", mr.dungeon("test-halls"), levels, a["stage"], a["out"], a["load_max"], a["tick_max"], a["wait_s"], a["down"],
                       mr.mpc.SPEC_NAMES, shell, clock, until_s=a["until_s"], stage_s=a["stage_s"])


def staged(root, clock, fast_only=False):
    def write():
        start = int(clock.time() * 1000) + 1000
        db = Db.__new__(Db)
        db.con = sqlite3.connect(root / "stacks/active/s1" / player.arc.LIVE_FILE)
        play_key(db, db.party(1, 11, 12, 10, start=start), 11, 12, start=start)
        if not fast_only:
            who = db.party(2, 21, 22, 12, start=start)
            for s in range(0, 200, 5):
                db.add(s, 21, "Movement.pos.at", {}, start=start)
            db.add(20, 21, "Group.run.keystone_forces", who | dict(forces=40, added=40, forces_need=100, entry=1), start=start)
        db.close()
    return write


def test_play_plays_and_saves_a_set(slice_root, capsys):
    clock = FakeClock(time.time())
    shell = FakeShell(staged(slice_root, clock))
    make_plan(slice_root, shell, clock=clock, down=True).run()
    out = slice_root / "out"
    doc = json.loads((out / "set.json").read_text())
    assert doc["ended_early"] is None and doc["levels"] == [10, 12]
    assert {k: v["result"] for k, v in doc["keys"].items()} == {"x1": "finished", "x2": "not timed, given up"}
    assert doc["keys"]["x2"]["forces"] == 40
    assert subprocess.run(["md5sum", "--quiet", "-c", "MD5SUMS"], cwd=out).returncode == 0
    names = {p.name for p in out.iterdir()}
    assert {"bots-events.sqlite.zst", "Server.log.zst", "set.stage", "stage.log", "tick.txt", "perf.txt"} <= names
    text = (out / "set.stage").read_text()
    assert "Tankaaa" in text and "Tankaba" in text and player.stage_keys(text, 9) == [10, 12]
    assert shell.stopped and ["./stack.sh", "down", "s1"] in shell.calls
    db = arc.Archive(out / "bots-events.sqlite.zst", slice_root)
    assert len(db.keys(mr.mpc.SPEC_NAMES, 9)) == 2


def test_play_until_ends_every_running_key_at_that_second(slice_root):
    clock = FakeClock(time.time())
    t0 = clock.now
    make_plan(slice_root, FakeShell(staged(slice_root, clock)), clock=clock, until_s=60).run()
    doc = json.loads((slice_root / "out/set.json").read_text())
    assert doc["until_s"] == 60 and doc["keys"]["x2"]["result"] == "played to 60 s"
    assert clock.now - t0 < 120


def test_play_names_every_failed_check(slice_root):
    shell = FakeShell(rev=(0, "rev ok: s1 runs abc+ (its tree HEAD, built from uncommitted changes)"), check=(0, "world pending=2 newest=x"), count=(0, "4\tFATAL\n0\tMissing name\n"))
    with pytest.raises(player.PlayError) as e:
        make_plan(slice_root, shell).run()
    for word in ("uncommitted", "pending [2]", "4 FATAL, 0 Missing name lines of FATAL"):
        assert word in str(e.value)
    assert not any("stage" in c for c in shell.calls) and not (slice_root / "out").exists()


def test_play_refuses_a_slice_that_played_a_set(slice_root):
    staged(slice_root, FakeClock(time.time()))()
    shell = FakeShell()
    assert any("2 keys were played on this slice" in b and "./stack.sh reset-db s1" in b for b in make_plan(slice_root, shell).preflight())


def test_play_resets_a_slice_that_played_a_set(slice_root, capsys):
    clock = FakeClock(time.time())
    staged(slice_root, clock)()
    archive = slice_root / "stacks/active/s1" / player.arc.LIVE_FILE
    empty = archive.read_bytes()

    class Resets(FakeShell):
        def run(self, args, timeout=120):
            if "reset-db" in args:
                archive.unlink()
            if "up" in args:
                db = Db(archive)
                db.close()
            return super().run(args, timeout)

    shell = Resets(**{"reset-db": (0, ""), "up": (0, "")})
    plan = make_plan(slice_root, shell, clock=clock)
    plan.fresh_database()
    assert shell.calls[:2] == [["./stack.sh", "reset-db", "s1"], ["./stack.sh", "up", "s1"]]
    assert [c[1:] for c in shell.calls[2:]] == [["s1", "console", "server info"]]     # it returns when the started server answers
    assert "2 keys had been played on this slice" in capsys.readouterr().out
    assert archive.read_bytes() != empty and not plan.played_keys()
    shell.calls.clear()
    plan.fresh_database()
    assert not shell.calls


def test_play_sets_a_new_slice_up(slice_root):
    conf = slice_root / "stacks/active/s1/configs/bots.d/bots.conf"
    conf.write_text("# GatherLearn\n" + conf.read_text().replace("GatherLearn = 0", "GatherLearn = 1"))
    shell = FakeShell()
    plan = make_plan(slice_root, shell)
    plan.ready_settings()
    assert "Bot.Dungeon.GatherLearn = 0\n" in conf.read_text() and conf.read_text().startswith("# GatherLearn\n")
    assert ["docker", "restart", "wow-s1-worldserver"] in shell.calls
    # The restart here is a fake one: the file stays newer than the server, which the checks still name.
    os.utime(conf, (time.time() + 100, time.time() + 100))
    assert any("written after the server started" in b for b in plan.preflight())
    # A slice that is set up is not restarted.
    os.utime(conf, (time.time() - 100, time.time() - 100))
    shell.calls.clear()
    plan.ready_settings()
    assert not shell.calls


def test_play_waits_for_a_quiet_host_with_a_deadline(slice_root, monkeypatch):
    monkeypatch.setattr(player.os, "getloadavg", lambda: (90.0, 0, 0))
    clock = FakeClock(time.time())
    t0 = clock.now
    with pytest.raises(player.PlayError, match="not quiet within 30 s: host load 90.0"):
        make_plan(slice_root, FakeShell(), clock=clock).run()
    assert 30 <= clock.now - t0 <= 40


def test_play_does_not_wait_for_the_first_tick_window(slice_root, monkeypatch):
    monkeypatch.setattr(player.os, "getloadavg", lambda: (5.0, 0, 0))
    clock = FakeClock(time.time())
    plan = make_plan(slice_root, FakeShell(), clock=clock)
    t0 = clock.now
    monkeypatch.setattr(plan, "tick_ms", lambda: None)
    plan.wait_quiet()
    assert clock.now == t0
    monkeypatch.setattr(plan, "tick_ms", lambda: plan.tick_max + 1)
    with pytest.raises(player.PlayError, match="not quiet"):
        plan.wait_quiet()


def test_play_saves_and_fails_when_a_key_never_starts(slice_root):
    clock = FakeClock(time.time())
    with pytest.raises(player.PlayError, match="the set is not whole"):
        make_plan(slice_root, FakeShell(staged(slice_root, clock, fast_only=True)), clock=clock).run()
    assert (slice_root / "out/bots-events.sqlite.zst").exists()


DIFFERS = "Tankaaa (Warrior-Protection 1): 1 differences\n  versatility 63, not 0 (limit 9)\n9 of 10 bots as staged\n"


class Verifies(FakeShell):
    """`stage-library verify` gives the answers in turn, the last one from then on."""

    def __init__(self, on_stage, *answers):
        super().__init__(on_stage)
        self.verifies, self.compared = list(answers), []

    def run(self, args, timeout=120):
        args = [str(a) for a in args]
        if "verify" not in args:
            return super().run(args, timeout)
        self.calls.append(args)
        self.compared.append(Path(args[args.index("verify") + 2]).read_text())
        return self.verifies.pop(0) if len(self.verifies) > 1 else self.verifies[0]


def checked_set(slice_root, *answers):
    clock = FakeClock(time.time())
    shell = Verifies(staged(slice_root, clock), *answers)
    return shell, make_plan(slice_root, shell, clock=clock)


class Preparing:
    """Two parties of a set as the archive shows them to `BotCheck`; `answers`: what each comparison finds, the last one from then on."""
    TEXT = "\n".join(STAGE.replace("Tanka", "Tanka" + s).replace("Heala", "Heala" + s) for s in ("aa", "ab"))

    def __init__(self, *answers, takes=4):
        self.clock, self.ready, self.answers, self.compared, self.takes = FakeClock(1000.0), {}, list(answers), [], takes
        self.check = player.BotCheck(self.TEXT, self.compare, self.clock)

    def compare(self, text):
        self.compared.append((self.clock.now, set(re.findall(r"^bot (\w+)", text, re.M))))
        self.clock.sleep(self.takes)
        found = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return (124, "no answer within 300 s", None) if found is None else (int(bool(found)), "", found)

    def prepared(self, suffix, starts_s=15):
        self.ready[suffix] = dict(names={"Tanka" + suffix, "Heala" + suffix}, at=self.clock.now + starts_s)

    def look(self):
        """What the archive says now: a key's start is known once it is over."""
        return {k: dict(names=v["names"], start_ms=v["at"] * 1000 if v["at"] <= self.clock.now else None) for k, v in self.ready.items()}

    def run(self, seconds):
        until = self.clock.now + seconds
        while self.clock.now < until and self.check.step(self.look):
            self.clock.sleep(1)


def test_each_party_is_compared_before_its_key_starts():
    p = Preparing({})
    p.run(5)
    assert not p.compared
    p.prepared("aa")
    p.run(100)
    p.prepared("ab")    # the first party has played for 90 s by now
    p.run(10)
    assert [names for _, names in p.compared] == [{"Tankaaa", "Healaaa"}, {"Tankaab", "Healaab"}]
    assert p.compared[0][0] < p.ready["aa"]["at"] and p.compared[1][0] < p.ready["ab"]["at"]
    assert not p.check.left and p.check.result() is True


def test_what_a_key_uses_up_is_no_difference():
    """The bot differed before its key by an aura that passed; the readings during the key find a used potion and nobody in its group."""
    p = Preparing({"Tankaaa": ["versatility 63, not 0"]}, {"Healaaa": ["grouped with nobody, not Tankaaa"], "Healaab": ["item 241308: 4 in the bags, not 6"]})
    p.prepared("aa")
    p.prepared("ab")
    p.run(200)
    assert len(p.compared) > 1 and p.check.result() is True


def test_a_difference_before_the_key_is_the_one_named():
    p = Preparing({"Tankaaa": ["head id 1, not 2"]}, {"Tankaaa": ["head id 1, not 2", "item 241308: 4 in the bags, not 6"]})
    p.prepared("aa")
    p.prepared("ab")
    p.run(200)
    assert p.check.result() == {"differ": {"Tankaaa": ["head id 1, not 2"]}}
    assert p.compared[-1][1] == {"Tankaaa", "Healaaa"}      # the party without a difference was not read again
    assert p.clock.now - p.compared[0][0] < player.RECHECK_S + 2 * player.RECHECK_PAUSE_S


def test_a_party_first_read_during_its_key_is_not_known_to_differ():
    p = Preparing({"Tankaaa": ["item 241308: 4 in the bags, not 6"]}, takes=20)
    p.prepared("aa")
    p.run(200)
    assert p.check.result() == {"unanswered": "the party of Healaaa was first read after its key had started; the party of Healaab was not prepared"}


def test_a_check_that_answers_the_second_time_counts():
    p = Preparing(None, {})
    p.prepared("aa")
    p.run(100)
    p.check.step(p.look, everyone=True)
    assert len(p.compared) == 3 and p.check.result() is True


def test_play_compares_a_party_while_the_others_are_staged(slice_root):
    """The staging goes on until the first party is compared; its key has not started then."""
    clock, compared = FakeClock(time.time()), threading.Event()

    class Shell(Verifies):
        def run(self, args, timeout=120):
            got = super().run(args, timeout)
            if "verify" in [str(a) for a in args]:
                compared.set()
            return got

    def stage():
        db = Db.__new__(Db)
        db.con = sqlite3.connect(slice_root / "stacks/active/s1" / player.arc.LIVE_FILE)
        db.con.executemany("insert into bot values (?,?,3,6)", [(31, "Tankaaa"), (32, "Healaaa")])
        for g in (31, 32):
            db.add(1, g, "Group.run.enter", dict(group="G9", instance_id=9), start=int(clock.time() * 1000))
        db.add(2, 31, "Group.run.keystone", dict(group="G9", instance_id=9, result="ready_check"), start=int(clock.time() * 1000))
        db.close()
        assert compared.wait(20), "no party is compared before the staging is done"
        staged(slice_root, clock)()

    shell = Shell(stage, (0, "2 of 2 bots as staged\n"))
    make_plan(slice_root, shell, clock=clock).run()
    assert "Tankaaa" in shell.compared[0] and "Tankaba" not in shell.compared[0] and shell.compared[0].count("\nparty ") == 1
    assert next(c for c in shell.calls if "verify" in c) == ["tools/stage-library/stage-library", "verify", "s1", str(slice_root / "out/verify.stage"), "--once"]
    assert json.loads((slice_root / "out/set.json").read_text())["bots_checked"] is True


def test_a_lasting_difference_plays_the_set_and_is_named(slice_root):
    shell, plan = checked_set(slice_root, (1, DIFFERS))
    with pytest.raises(player.BotsError, match="set is saved, but a staged bot is not the logged player: Tankaaa: versatility 63") as e:
        plan.run()
    assert e.value.exit_code == player.EXIT_BOTS and "\n" not in e.value.reason
    doc = json.loads((slice_root / "out/set.json").read_text())
    assert doc["bots_checked"] == {"differ": {"Tankaaa": ["versatility 63, not 0 (limit 9)"]}}
    assert doc["ended_early"] is None and doc["keys"]["x1"]["result"] == "finished"
    assert mr.bots_checked(slice_root / "out/bots-events.sqlite.zst") == doc["bots_checked"]
    assert "versatility 63" in (slice_root / "out/verify.txt").read_text()


@pytest.mark.parametrize("answer", [(124, "no answer within 300 s"), (1, "Traceback (most recent call last):\nKeyError: 'x'\n")])
def test_a_check_without_an_answer_plays_the_set_and_is_named(slice_root, answer):
    _, plan = checked_set(slice_root, answer)
    with pytest.raises(player.BotsError, match="the check of the bots gave no answer"):
        plan.run()
    assert "unanswered" in json.loads((slice_root / "out/set.json").read_text())["bots_checked"]


@pytest.mark.parametrize("error, code", [(player.BotsError("the set is saved, but x"), 3),
                                         (player.PlayError("staging failed (exit 1)", "7 ok, 1 failed"), 2)])
def test_a_stop_exits_with_its_code_and_its_reason_last(monkeypatch, capsys, error, code):
    def stop(**_):
        raise error
    monkeypatch.setattr(mr.cli, "main", stop)
    with pytest.raises(SystemExit) as e:
        mr.main()
    assert e.value.code == code and capsys.readouterr().err.splitlines()[-1] == f"mplus-run: {error.reason}"


def test_refs_go_through_the_reference_store(tmp_path):
    """A stored run's stage is read; a run not stored is fetched, one without a stage gets it."""
    class Store:
        def __init__(self):
            self.calls, self.saved, self.staged = [], {1, 2}, {1}

        def run(self, args, timeout=120):
            args = [str(a) for a in args]
            self.calls.append(args[1:])
            run = int(re.search(r"\d+$", args[2])[0]) if args[1] != "compose" else 0
            if args[1] == "path":
                if run not in self.saved:
                    return 2, f"wcl-ref: raider.io run {run} is not stored; tools/mplus-ref/mplus-ref save {run}"
                if run not in self.staged:
                    return 2, f"wcl-ref: x.stage is not stored; wcl-ref rebuild run:{run} --stage"
                (tmp_path / f"{run}.stage").write_text(STAGE + f"  keystone_route r{run}\n")
                return 0, f"{tmp_path}/{run}.stage\n"
            if args[1] == "save":
                if run == 9:
                    return 2, "no whole-run Warcraft Logs fight found"
                self.saved.add(run)
            elif args[1] == "rebuild":
                self.staged.add(run)
            else:
                Path(args[-1]).write_text("".join(Path(p).read_text() for p in args[2:-2]))
            return 0, ""
    store = Store()
    texts = player.reference_stages(store, [1, 2, 3])
    assert [player.route_of(t) for t in texts] == ["r1", "r2", "r3"]
    assert [c[:2] for c in store.calls if c[0] != "path"] == [["rebuild", "run:2"], ["save", "3"], ["rebuild", "run:3"]]
    out = player.compose_stages(store, texts, tmp_path / "set/refs.stage")
    assert out.read_text() == "".join(texts) and [p.name for p in out.parent.iterdir()] == ["refs.stage"]
    with pytest.raises(player.PlayError, match="run 9: no whole-run"):
        player.reference_stages(store, [9])
    assert mr.run_ids("26968381, 27217303") == [26968381, 27217303]
    for bad in ("blood", "", "1,1"):
        with pytest.raises(mr.click.BadParameter):
            mr.run_ids(bad)


def test_refs_all_takes_the_stored_runs_with_a_stage():
    den = mr.Dungeon(HERE.parent / "dungeons" / "den-of-nalorakk.toml")
    runs = mr.staged_runs(den, {24})
    assert len(runs) == 7 and 26968381 in runs and set(runs) < set(mr.staged_runs(den, None))
    assert {24953478, 23351536, 24460440} <= set(mr.staged_runs(den, {20}))
    with pytest.raises(mr.Fail, match=r"no stored run with a stage file at \+30"):
        mr.staged_runs(den, {30})


def rotation_script(root):
    script = root / "stacks/active/s1/tree" / player.ROTATION_SCRIPT
    script.parent.mkdir(parents=True)
    script.write_text("")
    return script


def test_play_refuses_stale_rotations_before_it_stages(slice_root):
    script = rotation_script(slice_root)
    stale = "stale: native 268: 268.dsl - the generated migration differs in actions\nrotation migrations: 1 difference(s)\n"
    shell = FakeShell(**{"--verify-migrations": (1, stale)})
    with pytest.raises(player.PlayError, match=r"(?s)stale: native 268.*compile_dsl\.py --migration"):
        make_plan(slice_root, shell).run()
    assert ["python3", "-B", str(script), "--verify-migrations"] in shell.calls
    assert not any("stage" in c for c in shell.calls) and not (slice_root / "out").exists()


def test_play_refuses_a_rotation_check_that_cannot_answer(slice_root):
    rotation_script(slice_root)
    with pytest.raises(player.PlayError, match="rotations: the check failed.*Traceback"):
        make_plan(slice_root, FakeShell(**{"--verify-migrations": (1, "Traceback")})).run()


def test_play_plays_with_current_rotations_and_says_when_a_tree_has_no_compiler(slice_root, capsys):
    clock = FakeClock(time.time())
    make_plan(slice_root, FakeShell(staged(slice_root, clock)), clock=clock).run()
    assert capsys.readouterr().out.count("rotations not checked") == 1
    rotation_script(slice_root)
    shell = FakeShell(**{"--verify-migrations": (0, "carries all 54 row(s)\n")})
    assert make_plan(slice_root, shell).stale_rotations() == []


def test_the_staging_limit_grows_with_the_parties(slice_root):
    assert [player.stage_timeout_s(n) for n in (1, 8, 9, 16, 26, 60)] == [600, 600, 675, 1200, 1950, 3000]
    limits = {}

    class Shell(FakeShell):
        def run(self, args, timeout=120):
            if "stage" in [str(a) for a in args]:
                limits.update(tool=str(args[-1]), process=timeout)
            return super().run(args, timeout)

    for given, levels, want in ((None, "10x8,12x8", "1200"), (2000, "10x1,12x1", "2000")):
        with pytest.raises(player.PlayError, match="staging failed"):
            make_plan(slice_root, Shell(stage=(1, "no")), levels=levels, out=slice_root / f"out{want}", stage_s=given).run()
        assert limits == dict(tool=want, process=int(want) + player.STAGE_OVERHEAD_S)


def keystone_row(root, start_ms, group, result, s):
    db = Db.__new__(Db)
    db.con = sqlite3.connect(root / "stacks/active/s1" / player.arc.LIVE_FILE)
    db.add(s, 11, "Group.run.keystone", dict(group=group, instance_id=1, result=result), start=start_ms)
    db.close()


def test_play_checks_the_bots_as_they_are_after_the_preparation_limit(slice_root, capsys):
    clock = FakeClock(time.time())
    shell = Verifies(lambda: None, (0, "4 of 4 bots as staged\n"))
    plan = make_plan(slice_root, shell, clock=clock)
    plan.out.mkdir()
    plan.set_file.write_text(Preparing.TEXT)
    result = dict(staged=clock.now - player.PREP_S)
    plan.check_bots(result, int(clock.now * 1000), 1, threading.Event())      # nothing says that the keys are over
    assert result["bots"] is True and "Tankaaa" in shell.compared[0] and "Tankaab" in shell.compared[0]
    assert "not prepared are checked as they are" in capsys.readouterr().out


def test_an_unchecked_set_says_so_in_its_record_and_its_report(slice_root, capsys):
    clock = FakeClock(time.time())
    shell = FakeShell(staged(slice_root, clock))
    plan = make_plan(slice_root, shell, clock=clock)
    plan.verify = False
    plan.run()
    assert not any("verify" in c for c in shell.calls) and "NOT checked" in capsys.readouterr().out
    assert json.loads((slice_root / "out/set.json").read_text())["bots_checked"] is False
    assert not mr.bots_checked(slice_root / "out/bots-events.sqlite.zst")
    assert mr.bots_checked(slice_root / "set.sqlite")


def test_report_names_the_unchecked_set(world):
    (world / "set.json").write_text('{"bots_checked": false}')
    doc = build(world)
    assert doc["unchecked"] == ["set"]
    assert "**The bots were not checked** in set" in mr.render(doc, mr.dungeon("test-halls"))


def test_the_report_warns_of_a_bot_that_differed(world):
    (world / "set.json").write_text('{"bots_checked": {"differ": {"Diatorar": ["versatility 63, not 0 (limit 9)"]}}}')
    doc = build(world)
    assert doc["unchecked"] == [] and list(doc["bots_differ"]) == ["set"]
    lines = mr.render(doc, mr.dungeon("test-halls")).splitlines()
    assert lines[2] == "**Warning: a bot was not its logged player** in set: Diatorar: versatility 63, not 0 (limit 9)."


def fights(con, *rows):
    """`creature_combat` rows (instance, begin s, end s or None)."""
    con.execute("drop table if exists creature_combat")
    con.execute("create table creature_combat (run_id integer, instance_id integer, begin_ms integer, end_ms integer)")
    con.executemany("insert into creature_combat values (1,?,?,?)", [(i, T0 + a * 1000, None if b is None else T0 + b * 1000) for i, a, b in rows])
    con.commit()


def test_the_longest_time_without_an_open_fight(world):
    a = arc.Archive(world / "set.sqlite")
    fast, slow = a.keys(mr.mpc.SPEC_NAMES)
    assert a.no_fight(fast, 70) is None      # an archive without the fights
    con = sqlite3.connect(world / "set.sqlite")
    # Two creatures of one fight, one of them longer; a fight begun before the key; another party's fight.
    fights(con, (1, -5, 4), (1, 10, 30), (1, 12, 20), (1, 50, None), (2, 31, 49))
    a = arc.Archive(world / "set.sqlite")
    assert a.no_fight(fast, 70) == dict(seconds=20, from_s=30, to_s=50, over_s=arc.NO_FIGHT_S, long=False)
    assert (a.no_fight(slow, 120)["from_s"], a.no_fight(slow, 120)["seconds"]) == (49, 71)      # up to the second the key is read to
    assert a.no_fight(slow, 49 + arc.NO_FIGHT_S)["long"] is False and a.no_fight(slow, 50 + arc.NO_FIGHT_S)["long"] is True
    con.execute("insert into event (run_id, t, guid, subsystem, feature, type, by, payload) values (1,?,null,'Group','run','keystone_forces','',?)",
                (T0 + 60, json.dumps(dict(instance_id=2, forces=50, forces_need=100))))
    con.commit()
    late = arc.Archive(world / "set.sqlite").no_fight(slow, 50 + arc.NO_FIGHT_S)
    assert (late["over_s"], late["long"]) == (arc.NO_FIGHT_LATE_S, False)


def out_of_reach_at(second, **done):
    return second


def test_the_report_names_a_party_that_stalled(world, monkeypatch):
    con = sqlite3.connect(world / "set.sqlite")
    fights(con, (1, 0, 30), (1, 31, 70), (2, 0, 30), (2, 50, 90))
    monkeypatch.setattr(arc, "NO_FIGHT_S", 15)
    doc = build(world)
    fast, slow = doc["sets"]["set"]["keys"]
    assert fast["no_fight"] == dict(seconds=1, from_s=30, to_s=31, over_s=15, long=False, place="hall")
    assert (slow["no_fight"]["seconds"], slow["no_fight"]["long"]) == (20, True)
    text = mr.render(doc, mr.dungeon("test-halls"))
    assert "**No fight for a long time** in set: x2 for 20 s from second 30, at hall (bound 15 s)." in text.split("## Totals")[0]
    row = next(line for line in text.split("## Keys of set")[1].splitlines() if line.startswith("| x2 "))
    assert "| 20 from 30, hall (over 15) |" in row
    # A key read only to the second it is out of reach: the time goes on past it.
    fights(con, (1, 0, 70), (2, 0, 30))
    monkeypatch.setattr(mr, "reach_of", lambda dun: lambda level: functools.partial(out_of_reach_at, 40) if level == 12 else None)
    slow = build(world, name="set.sqlite")["sets"]["set"]["keys"][1]
    assert (slow["end"], slow["no_fight"]["seconds"], slow["no_fight"]["long"]) == (40, 60, True)


def test_play_names_a_party_that_stalled(slice_root, monkeypatch, capsys):
    clock = FakeClock(time.time())

    def write():
        staged(slice_root, clock)()
        con = sqlite3.connect(slice_root / "stacks/active/s1" / player.arc.LIVE_FILE)
        fights(con)
        at = int(clock.time() * 1000) + 1000
        con.executemany("insert into creature_combat values (1,?,?,?)", [(1, at, at + 70000), (2, at, at + 20000)])
        con.commit()
        con.close()
    monkeypatch.setattr(arc, "NO_FIGHT_S", 40)
    make_plan(slice_root, FakeShell(write), clock=clock).run()
    out = capsys.readouterr().out
    assert out.count("WARNING") == 1 and re.search(r"WARNING x2 \+12: no open fight for 4\d s from second 20, at start \(bound 40 s\)", out)
    keys = json.loads((slice_root / "out/set.json").read_text())["keys"]
    assert (keys["x2"]["no_fight"]["seconds"], keys["x2"]["no_fight"]["long"], keys["x1"]["no_fight"]["long"]) == (70, True, False)


def test_play_stops_on_a_failed_stage(slice_root):
    shell = FakeShell(stage=(1, "7 ok, 1 failed"))
    with pytest.raises(player.PlayError, match="staging failed"):
        make_plan(slice_root, shell).run()
    assert shell.stopped and (slice_root / "out/stage.log").read_text() == "7 ok, 1 failed"


@pytest.mark.parametrize("name", ["live", "../active/s1", "", "-x"])
def test_play_refuses_what_is_no_slice(world, name):
    with pytest.raises(player.PlayError, match="is no slice"):
        player.Plan(world, name, mr.dungeon("test-halls"), "10x1", None, world / "out", 1, 1, 1, False, {}, FakeShell())


def test_a_worktree_plays_on_a_slice_of_the_main_checkout(tmp_path):
    tree = tmp_path / ".claude/worktrees/x"
    (tmp_path / "stacks/active/s1").mkdir(parents=True)
    tree.mkdir(parents=True)
    assert player.slice_home(tree, "s1") == tmp_path
    assert player.slice_home(tree, "s2") == tree                    # no slice anywhere: the message names this checkout
    (tree / "stacks/active/s1").mkdir(parents=True)
    assert player.slice_home(tree, "s1") == tree


def test_play_refuses_a_directory_that_names_another_stack(slice_root):
    (slice_root / "stacks/active/s1/.env").write_text("STACK_NAME=live\n")
    shell = FakeShell()
    with pytest.raises(player.PlayError, match="names the stack 'live'"):
        make_plan(slice_root, shell).run()
    assert shell.calls == []


def test_play_dry_run_runs_nothing(slice_root, capsys):
    shell = FakeShell()
    make_plan(slice_root, shell).describe()
    text = capsys.readouterr().out
    assert shell.calls == [] and not (slice_root / "out").exists()
    assert "stack.sh rev s1" in text and "suffix" in text and "reached 90 s" in text and "leave the containers up" in text


def test_levels_and_stage_files(world):
    assert player.parse_levels("20x4,24x4") == [(20, 4), (24, 4)]
    for bad in ("20", "20x0", "20x2,20x1", "x"):
        with pytest.raises(player.PlayError):
            player.parse_levels(bad)
    with pytest.raises(player.PlayError, match="challenge mode 9, not 10"):
        player.stage_keys(STAGE, 10)
    assert "keystone 9 17   # the key" in player.set_level(STAGE, 17)


TWO = """# a head line

# the first party's tank
bot Tanka
  keystone 9 10
bot Heala
party Tanka,Heala
  keystone_route one   # its log's

# the second party's
bot Tankb
  keystone 9 10
bot Healb
party Tankb,Healb
  keystone_route two
"""


def test_a_file_of_several_parties_splits(slice_root):
    a, b = player.split_parties(TWO)
    assert "Tankb" not in a and "Tanka" not in b and a.count("keystone 9 10") == b.count("keystone 9 10") == 1
    assert "# the first party's tank\nbot Tanka" in a and "# the second party's" in b and "second" not in a and a.startswith("# a head line")
    assert [player.route_of(x) for x in (a, b, STAGE)] == ["one", "two", ""]
    with pytest.raises(player.PlayError, match="names no bot of the file: Ghost"):
        player.split_parties(TWO.replace("party Tankb,", "party Ghost,"))


def test_levels_deal_the_parties_of_a_file_to_the_keys(slice_root, capsys):
    (slice_root / "two.stage").write_text(TWO)
    shell = FakeShell()
    plan = make_plan(slice_root, shell, "10x3,12x1", stage=slice_root / "two.stage")
    assert plan.keys == [10, 10, 10, 12] and plan.routes == ["one", "two", "one", "two"]
    plan.describe()
    assert "route two" in capsys.readouterr().out and not (slice_root / "out").exists()
    (slice_root / "out").mkdir()
    plan.compose()
    assert [c[-2:] for c in shell.calls] == [[str(slice_root / f"out/party-{n}.stage"), s] for n, s in ((1, "aa"), (2, "ab"), (1, "ac"), (2, "ba"))]
    assert player.route_of((slice_root / "out/party-2.stage").read_text()) == "two"
    whole = make_plan(slice_root, shell, None, stage=slice_root / "two.stage")
    assert whole.compose() == TWO and whole.routes == ["one", "two"]


def test_an_interrupted_command_leaves_no_process(tmp_path):
    shell = player.Shell(tmp_path)
    got = []
    t = threading.Thread(target=lambda: got.append(shell.run(["bash", "-c", "sleep 300 & sleep 300; wait"])))
    t.start()
    me = psutil.Process()
    until = time.time() + 10
    while len(me.children(recursive=True)) < 3 and time.time() < until:
        time.sleep(.02)
    kids = me.children(recursive=True)
    assert len(kids) == 3
    shell.stop()
    t.join(10)
    _, alive = psutil.wait_procs(kids, timeout=5)
    assert not alive and got[0][0] != 0
    assert shell.run(["true"]) == (130, "")


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_a_stopped_play_leaves_no_process(slice_root, sig):
    """The real command layer against scripts that hang while staging."""
    script = lambda name, text: ((slice_root / name).parent.mkdir(parents=True, exist_ok=True), (slice_root / name).write_text("#!/bin/bash\n" + text),
                                 (slice_root / name).chmod(0o755))
    script("stack.sh", 'case $1 in rev) echo "rev ok: s1 runs a (its tree HEAD)";; stage) touch staging; sleep 300 & sleep 300;; esac\n')
    script("tools/sql-migration/wow-sql-migration", "echo world pending=0\n")
    script("tools/observe/observe", '''case "$*" in *count*) printf '0\\tFATAL\\n0\\tMissing name\\n';; *perf*) echo "BOTPERF world_tick max_us=10";; *) echo "Update time diff: 1"; esac\n''')
    script("tools/stage-library/stage-library", f"cat {slice_root / 'party.stage'}\n")
    code = ("import sys, pathlib, importlib.util as u, importlib.machinery as m; sys.path.insert(0, sys.argv[1]); import play\n"
            "load = m.SourceFileLoader('mplus_run', sys.argv[1] + '/mplus-run'); mr = u.module_from_spec(u.spec_from_loader('mplus_run', load))\n"
            "load.exec_module(mr); root = pathlib.Path(sys.argv[2])\n"
            "play.os.getloadavg = lambda: (1, 1, 1)\n"
            "try: play.Plan(root, 's1', mr.dungeon('test-halls'), '10x1', None, root / 'out', 40, 200, 30, False, {}).run()\n"
            "except KeyboardInterrupt: sys.exit(130)\n")
    env = os.environ | {"MPLUS_RUN_DUNGEONS": str(slice_root / "dungeons")}
    proc = subprocess.Popen([sys.executable, "-c", code, str(HERE.parent), str(slice_root)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    until = time.time() + 20
    while not (slice_root / "staging").exists() and proc.poll() is None and time.time() < until:
        time.sleep(.02)
    kids = psutil.Process(proc.pid).children(recursive=True)
    try:
        assert len(kids) >= 2
        proc.send_signal(sig)
        text, _ = proc.communicate(timeout=20)
        assert proc.returncode == 130 and "stopped: nothing is saved" in text, text
        assert not psutil.wait_procs(kids, timeout=5)[1]
    finally:
        for p in (*kids, proc):
            if p.is_running() if isinstance(p, psutil.Process) else p.poll() is None:
                p.kill()


def test_damage_taken_by_place():
    """An unfinished place is read to the end given."""
    hit = lambda t, guid, spell, n: arc.Taken(t, guid, "c", 9, "", spell, 0, 1, 0, False, n)
    hits = [hit(1, 1, 0, 5), hit(2, 1, 0, 0), hit(3, 2, 7, 4), hit(4, 2, 7, 6), hit(11, 1, 0, 9)]
    x, later = mr.taken_rows([("x", 0, 10), ("open", 10, None)], hits, {1: "tank", 2: "damage"}.get, 12)
    assert (later["place"], later["seconds"], later["finished"], later["rows"]) == ("open", 2, False, [dict(to="tank", entry=9, spell=0, hits=1, damage=9)])
    assert mr.taken_seconds(hits, {1: "tank", 2: "damage"}.get)[-1] == [11, "tank", 9, 0, 1, 9]
    assert x["place"] == "x" and x["rows"] == [dict(to="tank", entry=9, spell=0, hits=1, damage=5), dict(to="others", entry=9, spell=7, hits=2, damage=10)]


def test_a_creatures_life_counts_what_is_left_as_it_dies():
    blow = lambda t, target, n, killed=False: arc.Damage(t, 1, 0, n, False, target, {"a": 5, "b": 6}[target], killed)
    damage = [blow(1, "a", 10), blow(2, "b", 3), blow(4, "a", 5, True), blow(6, "b", 4)]
    side = mr.Side(types.SimpleNamespace(afar=(), creature={}), damage, [], 10)
    x, = mr.life_rows([("x", 0, 10), ("open", 10, None)], side, damage)
    assert x["rows"] == [dict(entry=5, killed=1, seconds=3, damage=15, left=1)]


def test_what_keeps_the_party_alive():
    hit = arc.Taken(1, 1, "c", 9, "", 0, 0, 1, 0, False, 10, 4)
    x, = mr.heal_rows([("x", 0, 10)], [hit], [(2, 1, 5, 45470), (3, 3, 7, 1), (4, 2, 1, 2), (12, 3, 9, 1)], {1: "tank", 2: "damage", 3: "healer"}.get)
    assert (x["taken"], x["absorbed"]) == (10, 4)
    assert {(r["by"], r["spell"]): r["healed"] for r in x["rows"]} == {("tank", 45470): 5, ("healer", 1): 7, ("others", 2): 1}
    assert mr.heal_rows([("x", 0, 10)], [hit], None, dict().get) == []


def test_the_tanks_part_of_a_chance():
    from archive import tank_chance
    assert tank_chance("A:d:30k:inf:6% K:t:371k:22.5:30% ") == .3
    assert tank_chance("A:d:30k:inf:6% ") is None and tank_chance(None) is None


def test_the_answer_of_a_leftover_row():
    from archive import next_pull_answer
    assert next_pull_answer(dict(result="refused", why="27:wind,28:behind")) == "wind"
    assert next_pull_answer(dict(result="refused", why="shelter")) == "shelter"
    assert next_pull_answer(dict(result="too_heavy", boss=1)) == "projection"
    assert next_pull_answer(dict(result="overlap")) == "a pull comes"


def test_front_page_splits_every_second_of_a_place_once(world):
    doc = build(world)
    for k in doc["sets"]["set"]["keys"]:
        for p, q in zip(k["split"], k["places"]):
            assert p["place"] == q["place"] and abs(p["wiped"] + p["out"] + p["fight"] - q["seconds"]) <= 1.5
    text = mr.render(doc, mr.dungeon("test-halls"))
    assert "## Front page, +10" in text and text.index("## Keys of") < text.index("## Front page")


def test_front_page_names_the_boss_try_that_ended_in_a_wipe():
    side = SimpleNamespace(n=100, fight=[True] * 50 + [False] * 50)
    hits = [SimpleNamespace(t=10.0, amount=5), SimpleNamespace(t=45.0, amount=7)]
    rows = front.split_rows([("a", 0, 60), ("b", None, None)], side, hits, [{"from": 5.0, "until": 40.0}])
    assert rows == [dict(place="a", finished=True, wiped=35, out=10, fight=15, damage=7)]


def test_a_boss_begun_again_ends_the_seconds_of_a_wipe():
    rows = SimpleNamespace(key=SimpleNamespace(role=lambda r: 1), chains=[], wipes=[30.0], died=[(28.0, 1)], end=200.0,
                           encounters=[SimpleNamespace(start=20.0), SimpleNamespace(start=75.0)])
    side = SimpleNamespace(span_at=lambda t: (20.0, 30.0))
    wipe, = mr.wipe_rows(rows, side, lambda t: "boss")
    assert (wipe["from"], wipe["until"], wipe["lost"]) == (20.0, 75.0, 55.0)


def test_loss_rows_keep_a_place_a_key_did_not_finish():
    place = lambda done, fight, out, wiped: dict(place="hall", finished=done, fight=fight, out=out, wiped=wiped, damage=fight * 2)
    keys = [dict(split=[place(True, 30, 5, 0)]), dict(split=[place(False, 10, 0, 40)])]
    rows = {r["part"]: r["over"] for r in front.loss_rows(keys, dict(split=[place(True, 20, 5, 0)]))}
    assert rows == {"wiped": 20, "fight": 5, "out": 0}


def test_chance_of_a_difference():
    assert front.chance([1.0] * 4, [9.0] * 4) == pytest.approx(2 / 70)
    assert front.chance([3.0] * 4, [3.0] * 4) == 1
    assert front.chance([1.0, 2.0] * 10, [1.5, 9.0] * 10) == front.chance([1.0, 2.0] * 10, [1.5, 9.0] * 10)


PACE = dict(time=80.0, forces=[(30.0, 50), (60.0, 100)], bosses=[40.0, 80.0])


def test_a_key_is_out_of_reach_when_the_fastest_pace_no_longer_saves_it():
    reach = lambda **k: arc.out_of_reach(PACE, 100, 10, 15, **(dict(forces=[], died=[], kills=[]) | k))
    assert reach() == 30                                     # nothing done: 80 s are still needed
    assert reach(forces=[(20, 50)]) == 60                    # as far as the log at 30 s
    assert reach(forces=[(20, 50)], died=[25, 26]) == 30     # two deaths are 30 s
    assert reach(forces=[(20, 50)], died=[25] * 5) == 25     # five put it out of reach at once
    assert reach(forces=[(20, 50), (55, 100)], kills=[50, 90]) is None or reach(forces=[(20, 50), (55, 100)], kills=[50, 90]) > 90


def test_report_reads_a_key_to_the_second_it_is_out_of_reach(world, monkeypatch):
    monkeypatch.setattr(mr, "reach_of", lambda dun: lambda level: functools.partial(arc.out_of_reach, PACE, 108, 0, 15))   # the death at 25 s decides it
    doc = build(world)
    assert [(k["result"], k["out_of_reach_s"]) for k in doc["sets"]["set"]["keys"]] == [("given up", 25.0)] * 2
    assert "out of reach at 25 s" in mr.render(doc, mr.dungeon("test-halls"))


def test_play_stops_at_a_key_out_of_reach(slice_root, world):
    con = sqlite3.connect(world / "set.sqlite")
    con.execute("delete from event where type in ('keystone_complete', 'end')")
    con.commit()
    con.close()
    reach = functools.partial(arc.out_of_reach, PACE, 108, 0, 15)
    plan = make_plan(slice_root, FakeShell(), clock=FakeClock(T0 / 1000 + 40))
    plan.reach, plan.archive = lambda level: reach, world / "set.sqlite"
    state, why = plan.watch(0)
    assert why is None and [p["out_of_reach_s"] for p in state.values()] == [25.0, 25.0]


def test_front_page_shows_the_damage_ratios_and_the_flagged_uses():
    ratio = lambda place, spec, ref, value: dict(place=place, spec=spec, ref=ref, ratio=value, seconds=100.0, keys=2)
    got = dict(log="7", logs="7, 8", flags=[dict(place="hall", spec="Warrior-Arms", what="damage potion", logs="2/2", keys="0/2",
                                                  flag="logs use it, ours do not")],
               ratios=[ratio("hall", "Warrior-Arms", 9e6, .75), ratio("hall", "Paladin-Holy", 8e6, 1.0), ratio("start", "Warrior-Arms", 10.0, None)])
    text = "\n".join(mr.by_place_front(got, "set", 10))
    assert "| hall | 0.75 | 1.00 | 100 | 2 |" in text and "| start |" not in text
    assert "| hall | Warrior-Arms | damage potion | 2/2 | 0/2 | logs use it, ours do not |" in text
    assert mr.by_place_front(None, "set", 10) == []


# ---- deaths per key, target changes, what is kept between runs

def test_a_keys_deaths_stand_beside_an_older_sets(world):
    doc = build(world, against=(f"old={world / 'set.sqlite'}",))
    k = doc["sets"]["set"]["keys"][0]
    assert k["first_wipe"] is None and k["swings"] == [] and [d["t"] for d in k["deaths_list"]] == [25]
    part = mr.render(doc, mr.dungeon("test-halls")).split("## Deaths of each key")[1].split("\n## ")[0]
    assert "| x1 | +10 | set | 70 | 1 | 25 | - | Guard" in part and "| x1 | +10 | old | 70 | 1 | 25 | - | Guard" in part


def test_the_first_wipe_of_a_key_is_named_from_its_first_death(world):
    con = sqlite3.connect(world / "set.sqlite")
    con.execute("insert into event (run_id, t, guid, subsystem, feature, type, by, payload) values (1,?,11,'Combat','death','died','','{}')", (T0 + 26500,))
    con.commit()
    con.close()
    doc = build(world)
    assert doc["sets"]["set"]["keys"][0]["first_wipe"] == [25, 26.5]
    assert "| 25-26 |" in mr.render(doc, mr.dungeon("test-halls"))


def test_the_swing_table_sums_a_spec_over_the_keys(world):
    m = dict(minutes=1.0, changes=4, back=1, kicks=2, off=1, turned=1)
    key = lambda why: dict(swings=[dict(spec="Rogue-Outlaw", role="dps", log=m, ours=m | {"changes": 8}, why=why)], no_swings=["Paladin-Holy"])  # noqa: E731
    text = "\n".join(mr.swing_section({"aa": dict(keys=[key({"drop: x": 6, "no target row": 2}), key({"drop: x": 8})])}, "aa"))
    assert "| Rogue-Outlaw | log beside aa | 2 | 4.0 | 1.0 | 4 | 2 | 2 |" in text and "| Rogue-Outlaw | aa | 2 | 8.0 | 1.0 | 4 | 2 | 2 |" in text
    assert "| Rogue-Outlaw | aa | drop: x | 14 | 88 % |" in text and "No row by this measure for: Paladin-Holy." in text


def test_a_report_is_the_same_with_and_without_what_it_kept(world):
    dun = mr.dungeon("test-halls")
    make = lambda cache: mr.build_report(dun, str(world / "set.sqlite"), (), world / "out", 90.0, compare=False, jobs=2, cache=cache)  # noqa: E731
    kept = world / "rt/cache/mplus-run/results"
    fresh = json.dumps(make(False))
    assert not kept.exists()
    first = json.dumps(make(True))
    files = {f.name: f.stat().st_mtime_ns for f in kept.iterdir()}
    again = json.dumps(make(True))
    assert fresh == first == again and files and {f.name: f.stat().st_mtime_ns for f in kept.iterdir()} == files
    con = sqlite3.connect(world / "set.sqlite")
    con.execute("update event set t=t+1000 where type='died'")
    con.commit()
    con.close()
    assert json.dumps(make(True)) != again      # another archive is another result


def test_accept_is_run_once_for_one_input(world, monkeypatch):
    runs = world / "runs"
    fake = world / "compare"
    fake.write_text("#!/bin/sh\nfor a; do last=$a; done\necho run >> " + str(runs) + "\necho failed points\necho '{\"count\": 1}' > \"$last\"\nexit 1\n")
    fake.chmod(0o755)
    monkeypatch.setattr(mr, "COMPARE", fake)
    path = world / "kept/accept.pickle"
    got = [mr.results.through(path, mr.run_accept, ["--ref", "5"], "ours.sqlite", 100) for _ in range(2)]
    assert got[0] == got[1] == (1, "failed points\n", '{"count": 1}\n') and runs.read_text() == "run\n"
    path.write_bytes(b"cut off")
    assert mr.results.through(path, mr.run_accept, ["--ref", "5"], "ours.sqlite", 100) == got[0] and runs.read_text() == "run\nrun\n"


# ---- a server that starts again

def crash(path, again_ms):
    """A new server's run row and a row of it, as the archive has them after a restart."""
    con = sqlite3.connect(path)
    con.execute("insert into run values (2, ?, 'abc123', '')", (again_ms,))
    con.execute("insert into event (run_id, t, guid, subsystem, feature, type, by, payload) values (2, ?, null, 'Group', 'run', 'boot', '', '{}')", (again_ms + 60,))
    con.commit()
    con.close()


def one_done_one_running(root, clock):
    """The first key of `staged` is complete at 70 s; the second writes its last row at 80 s, then the server starts again."""
    def write():
        start = int(clock.time() * 1000) + 1000
        archive = root / "stacks/active/s1" / player.arc.LIVE_FILE
        db = Db.__new__(Db)
        db.con = sqlite3.connect(archive)
        play_key(db, db.party(1, 11, 12, 10, start=start), 11, 12, start=start)
        db.party(2, 21, 22, 12, start=start)
        for s in range(0, 81, 5):
            db.add(s, 21, "Movement.pos.at", {}, start=start)
        db.close()
        crash(archive, start + 130000)
        (root / "stacks/active/s1/logs/worldserver/Server.log.2026-12-25_02-08-55").write_text("the old server\n")
    return write


def test_play_stops_at_once_when_the_server_starts_again(slice_root, capsys):
    clock = FakeClock(time.time())
    begun = clock.now
    shell = FakeShell(one_done_one_running(slice_root, clock))
    with pytest.raises(player.PlayError, match="not whole: the server stopped"):
        make_plan(slice_root, shell, clock=clock).run()
    out = slice_root / "out"
    doc = json.loads((out / "set.json").read_text())
    assert {k: v["result"] for k, v in doc["keys"].items()} == {"x1": "finished", "x2": "server stopped at 80 s"}
    assert doc["keys"]["x2"]["server_stopped_s"] == 80 and "server_stopped_s" not in doc["keys"]["x1"]
    assert "server stopped" in doc["ended_early"] and clock.now - begun < 20
    assert {"bots-events.sqlite.zst", "Server.log.zst", "Server.log.2026-12-25_02-08-55.zst", "MD5SUMS"} <= {p.name for p in out.iterdir()}
    text = capsys.readouterr().out
    assert "SERVER STOPPED" in text and "SIGSEGV" in text
    assert next(c for c in shell.calls if c[0] == "coredumpctl")[-1] == "worldserver"


def test_play_sees_a_new_container_start_without_a_run_row(slice_root):
    clock = FakeClock(time.time())
    started = iter(["2026-01-01T00:00:00.5Z"])

    class Shell(FakeShell):
        def run(self, args, timeout=120):
            if "inspect" in args:
                return 0, next(started, "2026-01-01T00:30:00.123456789Z")
            if args[0] == "coredumpctl":
                raise FileNotFoundError(args[0])   # no such command: the set is saved all the same
            return super().run(args, timeout)

    def write():
        staged(slice_root, clock)()
        con = sqlite3.connect(slice_root / "stacks/active/s1" / player.arc.LIVE_FILE)
        con.execute("delete from event where t > ?", (int(clock.time() * 1000) + 61000,))   # the last rows: second 60 of the keys
        con.commit()
        con.close()

    with pytest.raises(player.PlayError, match="not whole: the server stopped"):
        make_plan(slice_root, Shell(write), clock=clock).run()
    keys = json.loads((slice_root / "out/set.json").read_text())["keys"]
    assert len(keys) == 2 and all(k["result"].startswith("server stopped at ") for k in keys.values())


def test_a_restart_by_play_itself_and_earlier_runs_are_no_crash(slice_root):
    """Runs of the boots before the keys, the last of them from the restart of step 1."""
    archive = slice_root / "stacks/active/s1" / player.arc.LIVE_FILE
    con = sqlite3.connect(archive)
    con.execute("update run set started_ms=1")
    con.commit()
    con.close()
    conf = slice_root / "stacks/active/s1/configs/bots.d/bots.conf"
    conf.write_text(conf.read_text().replace("GatherLearn = 0", "GatherLearn = 1"))
    clock = FakeClock(time.time())

    class Shell(FakeShell):
        def run(self, args, timeout=120):
            if "restart" in args:
                con = sqlite3.connect(archive)
                con.execute("insert into run values (2, ?, 'abc123', '')", (int(time.time() * 1000) + 5000,))
                con.commit()
                con.close()
            return super().run(args, timeout)

    def write():
        start = int(clock.time() * 1000) + 1000
        db = Db.__new__(Db)
        db.con = sqlite3.connect(archive)
        for n, level, guid in ((1, 10, 11), (2, 12, 21)):
            who = db.party(n, guid, guid + 1, level, start=start)
            db.add(70, guid, "Group.run.keystone_complete", who | dict(elapsed_ms=70000, limit_ms=100000, in_time=True), start=start)
        db.con.execute("update event set run_id=2")
        db.close()

    shell = Shell(write)
    make_plan(slice_root, shell, clock=clock).run()
    doc = json.loads((slice_root / "out/set.json").read_text())
    assert doc["ended_early"] is None and {k["result"] for k in doc["keys"].values()} == {"finished"}
    assert ["docker", "restart", "wow-s1-worldserver"] in shell.calls and not any(c[0] == "coredumpctl" for c in shell.calls)


def test_report_names_the_keys_the_server_stopped_under(world):
    con = sqlite3.connect(world / "set.sqlite")
    con.execute("delete from event where t > ? and guid in (21, 22)", (T0 + 80000,))
    con.execute("update encounter set ended_ms=null, result=null where instance_id=2")
    con.commit()
    con.close()
    (world / "before.sqlite").write_bytes((world / "set.sqlite").read_bytes())
    crash(world / "set.sqlite", T0 + 130000)
    doc = build(world, against=[f"old={world / 'before.sqlite'}"])
    fast, slow = doc["sets"]["set"]["keys"]
    assert (fast["result"], slow["result"], slow["end"]) == ("finished", "server stopped", 80)
    assert doc["sets"]["set"]["levels"]["12"]["server_stopped"] == 1
    assert [k["result"] for k in doc["sets"]["old"]["keys"]] == ["finished", "archive ends"]
    text = mr.render(doc, mr.dungeon("test-halls"))
    assert "**Server stopped** in set" in text.split("## Totals")[0] and "x2 at 80 s" in text
    assert "| server stopped at 80 s |" in text and "| +12 | set | 0/0 | 1 |" in text and "| +12 | old | 0/1 | 0 |" in text
    assert "Mean a key against old" in text.split("## Front page, +10")[1].split("## Front page, +12")[0]
    assert "Mean a key against old" not in text.split("## Front page, +12")[1].split("\n## ")[0]


def test_report_keeps_a_key_given_up_before_the_server_stopped(world):
    crash(world / "set.sqlite", T0 + 200000)
    doc = build(world)
    assert [k["result"] for k in doc["sets"]["set"]["keys"]] == ["finished", "given up"]
    assert "Server stopped" not in mr.render(doc, mr.dungeon("test-halls"))


# ---- server stalls

def sample(path, guids, end, without=(), start=T0, offset_ms=0):
    """A position sample of each of these members every 500 ms up to second `end`, none inside a span of `without`."""
    con = sqlite3.connect(path)
    for ms in range(200 + offset_ms, end * 1000, 500):
        if not any(a * 1000 < ms < b * 1000 for a, b in without):
            con.executemany("insert into member_sample values (1,?,?,0,0)", [(start + ms, g) for g in guids])
    con.commit()
    con.close()


def sampled(world, without=((18, 22),), second=((18, 22),), name="stalled"):
    """The two keys as a typed archive with samples; `without` and `second`: the spans in which the first and the second party have none."""
    path = world / f"{name}.sqlite"
    typed_copy(world / "set.sqlite", path)
    sample(path, (11, 12), 70, without)
    sample(path, (21, 22), 120, second, offset_ms=100)
    return path


def stalls_of(path):
    db = arc.Archive(path)
    keys = sorted(db.keys(mr.mpc.SPEC_NAMES), key=lambda k: k.instance)
    return [db.key_stalls(k, 60) for k in keys]


def test_a_stall_shared_by_the_parties_is_each_partys(world):
    first, second = stalls_of(sampled(world))
    # the rows of one party end at second 18 and begin again at 22: a damage row and a sample
    assert first == [(18.0, 4.0)] and second == [(18.0, 4.0)]


def test_a_quiet_stretch_out_of_combat_is_no_stall(world):
    # neither party deals or takes anything from second 31 to 49: the samples say the server ran
    assert stalls_of(sampled(world, (), ())) == [[], []]


def test_rows_one_party_lacks_while_the_others_write_theirs_are_no_stall(world):
    assert stalls_of(sampled(world, ((34, 40),), ())) == [[], []]
    # without another party there is nothing to hold them against
    con = sqlite3.connect(world / "stalled.sqlite")
    con.execute("delete from keystone_run where instance_id=2")
    con.execute("delete from keystone_member where keystone_run=2")
    con.commit()
    con.close()
    assert stalls_of(world / "stalled.sqlite") == [[(33.7, 6.5)]]


def test_stalls_are_not_told_without_position_samples(world):
    typed_copy(world / "set.sqlite", world / "bare.sqlite")
    assert stalls_of(world / "bare.sqlite") == [None, None] and stalls_of(world / "set.sqlite") == [None, None]


def test_a_death_follows_a_stall_that_ended_shortly_before_it():
    stalls = [(18.0, 4.0), (23.0, 1.1)]
    assert arc.stall_before(stalls, 25.0) == (18.0, 4.0)     # the longest of the two
    assert arc.stall_before(stalls, 21.8) == (18.0, 4.0)     # its row is stamped just before the stall's last one
    assert arc.stall_before(stalls, 45.0) is None and arc.stall_before(stalls, 20.0) is None


def with_a_second_death(path):
    con = sqlite3.connect(path)
    con.execute("insert into event_row (run_id, t, guid, subsystem, feature, type, by, payload) values (1,?,11,'Combat','death','died','','{}')",
                (T0 + 45000,))
    con.commit()
    con.close()
    return path


def test_the_report_names_the_stalls_and_counts_both_ways(world):
    with_a_second_death(sampled(world, second=()))   # the second party's own silence would be no stall
    doc = build(world, name="stalled.sqlite")
    fast, slow = doc["sets"]["stalled"]["keys"]
    assert fast["stalls"] == [] == slow["stalls"]    # the other party's samples ran on
    with_a_second_death(sampled(world, name="shared"))
    doc = build(world, name="shared.sqlite")
    fast, slow = doc["sets"]["shared"]["keys"]
    assert fast["stalls"] == [dict(start=18.0, s=4.0)]
    assert [d["stall"] for d in fast["deaths_list"]] == [dict(s=4.0, ago=3.0), None]
    text = mr.render(doc, mr.dungeon("test-halls"))
    assert "**Server stalls** in shared: 2 (each party's counted) of 4.0 to 4.0 s, at seconds 18 of the keys' clocks, in 2 of 2 keys. 2 of 3 deaths" in text
    assert "| +10 | shared | all | 1 | 2 | 0 |" in text and "| +10 | shared | without a stall | 0 | 0 | 0 |" in text
    assert "1, up to 4.0 s, at 18 |" in text and "4.0 s, ended 3.0 s before |" in text and "deaths after a server stall, at s" in text
    assert "This comparison" not in text


def test_a_set_without_a_stall_adds_one_line_to_the_report(world):
    clean = sampled(world, (), (), name="clean")
    text = mr.render(build(world, name="clean.sqlite"), mr.dungeon("test-halls"))
    assert "**Server stalls** in clean: none in 2 keys." in text
    assert sum("stall" in line.lower() and "server" in line.lower() for line in text.splitlines() if "|" not in line) == 1
    assert "without a stall" not in text and "server stalls (count" not in text and "server stall before" not in text
    sampled(world)
    text = mr.render(build(world, name="stalled.sqlite", against=(str(clean),)), mr.dungeon("test-halls"))
    assert "**This comparison has server stalls** in stalled:" in text and "**Server stalls** in clean: none" in text


def test_changes_says_when_a_set_has_stalls(world):
    stalled, clean = sampled(world), sampled(world, (), (), name="clean")
    r = run("changes", stalled, "--against", clean, "--feature", "pull", "--type", "chain")
    assert r.exit_code == 0, r.output
    assert "WARNING: server stalls in stalled: 2, up to 4.0 s, in 2 of 2 keys (x1 1, x2 1)" in r.output
    assert "a difference between these sets can come from the server's stalls" in r.output and "stalls in clean" not in r.output
    assert "stall" not in run("changes", clean, "--feature", "pull", "--type", "chain").output


def test_play_names_each_stall_once_and_warns_with_the_count(slice_root, capsys):
    clock = FakeClock(time.time())
    live = slice_root / "stacks/active/s1" / player.arc.LIVE_FILE

    def stage():
        start = int(clock.time() * 1000) + 1000
        staged(slice_root, clock)()
        typed_copy(live, slice_root / "typed.sqlite", start=start)
        sample(slice_root / "typed.sqlite", (11, 12), 70, ((18, 22),), start=start)
        sample(slice_root / "typed.sqlite", (21, 22), 200, ((18, 22),), start=start, offset_ms=100)
        os.replace(slice_root / "typed.sqlite", live)
    make_plan(slice_root, FakeShell(stage), clock=clock).run()
    out = capsys.readouterr().out
    assert out.count("WARNING server stall: ") == 1 and "4.5 s at second 18 of x2's key, 2 of 2 parties" in out
    warning = "WARNING: the server stalled during this set: 2 stalls (each party's counted), up to 4.5 s, in 2 of 2 keys."
    assert out.index(warning) < out.index("saved to ")
