"""Offline fixture test for tools/telemetry/telemetry: a hand-built event-log file (the schema-3 tables, copied
from a slice's file) with one bot whose derived values are worked out by hand in the comments. No docker.

Run: uv run --quiet --with pytest --with click python -m pytest -q -p no:cacheprovider tools/telemetry/tests
"""
import gzip
import hashlib
import json
import shutil
import os
import sqlite3
import subprocess
from pathlib import Path

import pytest

CLI = Path(__file__).resolve().parents[1] / "telemetry"

SCHEMA = """
CREATE TABLE run (  run_id INTEGER PRIMARY KEY, started_ms INTEGER NOT NULL, build TEXT NOT NULL, label TEXT);
CREATE TABLE bot (  guid INTEGER PRIMARY KEY, name TEXT NOT NULL, race INTEGER, class INTEGER);
CREATE TABLE event (  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, t INTEGER NOT NULL, guid INTEGER,  subsystem TEXT NOT NULL, feature TEXT NOT NULL, type TEXT NOT NULL, by TEXT NOT NULL,  map INTEGER, x REAL, y REAL, z REAL, level INTEGER, payload TEXT NOT NULL,  attempt_id INTEGER, trip_id INTEGER);
CREATE INDEX event_guid_t ON event (guid, t);
CREATE INDEX event_kind ON event (subsystem, feature, type);
CREATE INDEX event_attempt ON event (attempt_id);
CREATE INDEX event_trip ON event (trip_id);
CREATE TABLE step (  id INTEGER PRIMARY KEY, guid INTEGER NOT NULL, guide TEXT NOT NULL, step_index INTEGER NOT NULL,  zygor_step INTEGER, action TEXT, quest_id INTEGER, UNIQUE (guid, guide, step_index));
CREATE TABLE attempt (  id INTEGER PRIMARY KEY, guid INTEGER NOT NULL, step_id INTEGER, run_id INTEGER NOT NULL,  opened_ms INTEGER NOT NULL, opened_by TEXT NOT NULL, ended_ms INTEGER, ended_by TEXT, reason TEXT,  framework_attempts INTEGER, target_npc INTEGER, target_go INTEGER, target_item INTEGER,  dead_ms INTEGER, transit_ms INTEGER, combat_ms INTEGER, retreat_ms INTEGER, rest_ms INTEGER, cast_ms INTEGER,  walking_ms INTEGER, moving_other_ms INTEGER, standing_ms INTEGER, unclassified_ms INTEGER, odometer_yd REAL,  max_step_yd REAL, repaths INTEGER);
CREATE INDEX attempt_step ON attempt (step_id);
CREATE INDEX attempt_guid ON attempt (guid, opened_ms);
CREATE TABLE trip (  id INTEGER PRIMARY KEY, guid INTEGER NOT NULL, attempt_id INTEGER, run_id INTEGER NOT NULL, trip_no INTEGER,  site TEXT, opened_ms INTEGER NOT NULL, ended_ms INTEGER, outcome TEXT, detail TEXT,  from_uimap INTEGER, to_uimap INTEGER, to_map INTEGER, to_x REAL, to_y REAL, to_z REAL, cost_s REAL,  hops INTEGER, hops_done INTEGER, replans INTEGER,  dead_ms INTEGER, transit_ms INTEGER, combat_ms INTEGER, retreat_ms INTEGER, rest_ms INTEGER, cast_ms INTEGER,  walking_ms INTEGER, moving_other_ms INTEGER, standing_ms INTEGER, unclassified_ms INTEGER, odometer_yd REAL,  max_step_yd REAL, repaths INTEGER);
CREATE INDEX trip_attempt ON trip (attempt_id);
CREATE INDEX trip_guid ON trip (guid, opened_ms);
CREATE TABLE hop (  id INTEGER PRIMARY KEY, trip_id INTEGER NOT NULL, hop INTEGER NOT NULL, kind TEXT, edge_id INTEGER, title TEXT,  opened_ms INTEGER NOT NULL, ended_ms INTEGER, outcome TEXT, how TEXT,  dead_ms INTEGER, transit_ms INTEGER, combat_ms INTEGER, retreat_ms INTEGER, rest_ms INTEGER, cast_ms INTEGER,  walking_ms INTEGER, moving_other_ms INTEGER, standing_ms INTEGER, unclassified_ms INTEGER, odometer_yd REAL,  max_step_yd REAL, repaths INTEGER);
CREATE INDEX hop_trip ON hop (trip_id);
CREATE TABLE segment (  id INTEGER PRIMARY KEY, guid INTEGER NOT NULL, run_id INTEGER NOT NULL, attempt_id INTEGER, trip_id INTEGER,  hop_id INTEGER, opened_ms INTEGER NOT NULL, ended_ms INTEGER, ended_by TEXT, goal TEXT, situation TEXT,  target_guid INTEGER, target_entry INTEGER, activity TEXT,  dead_ms INTEGER, transit_ms INTEGER, combat_ms INTEGER, retreat_ms INTEGER, rest_ms INTEGER, cast_ms INTEGER,  walking_ms INTEGER, moving_other_ms INTEGER, standing_ms INTEGER, unclassified_ms INTEGER, odometer_yd REAL,  max_step_yd REAL, repaths INTEGER, path_result INTEGER, path_left_yd REAL);
CREATE INDEX segment_guid ON segment (guid, opened_ms);
CREATE INDEX segment_trip ON segment (trip_id);
CREATE INDEX segment_attempt ON segment (attempt_id);
"""
T0 = 1_800_000_000_000  # epoch ms
Z = (0,) * 10  # the ten *_ms columns, all zero


def ms(**kw):
    cls = ("dead", "transit", "combat", "retreat", "rest", "cast", "walking", "moving_other", "standing", "unclassified")
    return tuple(kw.get(c, 0) for c in cls)


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    path = tmp_path_factory.mktemp("tel") / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("PRAGMA user_version = 3")
    con.execute("INSERT INTO run VALUES (1, ?, 'abc123', NULL)", (T0,))
    con.execute("INSERT INTO bot VALUES (7, 'Ann', 1, 1)")
    con.execute("INSERT INTO step VALUES (1, 7, 'Guides\\Zone\\Elwynn', 5, 3, 'kill', 99)")
    # attempt 10: 0..60 s, done; its totals: combat 29 s + walking 25 s + standing 6 s = 60 s
    con.execute("INSERT INTO attempt VALUES (10, 7, 1, 1, ?, 'fresh', ?, 'done', NULL, 0, 55, 0, 0,"
                " ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 65.0, 2.0, 3)",
                (T0, T0 + 60000, *ms(combat=29000, walking=25000, standing=6000)))
    trip = ("INSERT INTO trip VALUES (?, 7, 10, 1, ?, 'same', ?, ?, ?, '', 37, 52, 0, 0, 0, 0, ?, 2, ?, 0,"
            " ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1.0, 2)")
    # trip 20: 1..31 s arrived; pred 20 s, actual 30 s -> act/pred 1.5; odometer 65 yd
    con.execute(trip, (20, 1, T0 + 1000, T0 + 31000, "arrived", 20.0, 2, *ms(walking=25000, standing=5000), 65.0))
    # trip 21: still open
    con.execute(trip, (21, 2, T0 + 61000, None, None, 15.0, 0, *(None,) * 10, None))
    # trip 22: arrived with the router's forced-edge sentinel cost: excluded from the sums
    con.execute(trip, (22, 3, T0 + 40000, T0 + 50000, "arrived", -1000000.0, 2, *ms(walking=10000), 10.0))
    hop = ("INSERT INTO hop VALUES (?, 20, ?, 'walk', 0, 'walk', ?, ?, ?, 'arrived', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
           " ?, 1.0, 1)")
    con.execute(hop, (30, 1, T0 + 1000, T0 + 11000, "done", *ms(walking=10000), 25.0))
    con.execute(hop, (31, 2, T0 + 11000, T0 + 31000, "done", *ms(walking=15000, standing=5000), 40.0))
    ev = ("INSERT INTO event (id, run_id, t, guid, subsystem, feature, type, by, map, x, y, z, level, payload,"
          " attempt_id, trip_id) VALUES (?, 1, ?, 7, ?, ?, ?, 'bot', ?, ?, ?, 0, 10, ?, ?, ?)")
    rows = [
        (1, 0, "Guide", "step", "open", 0, 0.0, 0.0, {"step": 5}, 10, None),
        (2, 1000, "Travel", "executor", "trip_open", 0, 0.0, 0.0, {"trip_no": 1, "route": {"hops": [1, 2]}}, 10, 20),
        (3, 1000, "Travel", "executor", "hop_open", 0, 0.0, 0.0, {"hop": 1, "cost_s": 8.0}, 10, 20),
        (4, 5000, "Travel", "executor", "move", 0, 12.0, 16.0, {"hop": 1}, 10, 20),
        # a close event with no position (as some writers emit): the hop's straight line ends at event 4
        (5, 11000, "Travel", "executor", "hop_done", None, None, None, {"hop": 1}, 10, 20),
        (6, 11000, "Travel", "executor", "hop_open", 0, 12.0, 16.0, {"hop": 2, "cost_s": 12.0}, 10, 20),
        (7, 30000, "Travel", "executor", "move", 0, 30.0, 40.0, {"hop": 2}, 10, 20),
        (8, 31000, "Travel", "executor", "trip_close", None, None, None, {"outcome": "arrived"}, 10, 20),
        (9, 60000, "Guide", "step", "done", 0, 30.0, 40.0, {"step": 5}, 10, None),
    ]
    for i, t, sub, feat, typ, m, x, y, p, a, tr in rows:
        con.execute(ev, (i, T0 + t, sub, feat, typ, m, x, y, json.dumps(p), a, tr))
    seg = ("INSERT INTO segment VALUES (?, 7, 1, 10, ?, ?, ?, ?, ?, 'questing', 'travelling', NULL, NULL, ?,"
           " ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, 0.0, 0, NULL, NULL)")
    con.execute(seg, (40, 20, 30, T0 + 1000, T0 + 11000, "span", "walking", *ms(walking=10000)))
    con.execute(seg, (41, 20, 31, T0 + 11000, T0 + 31000, "span", "walking", *ms(walking=15000, standing=5000)))
    con.execute(seg, (42, None, None, T0 + 31000, T0 + 60000, "span", "combat", *ms(combat=29000)))
    con.execute(seg, (43, None, None, T0 + 60000, None, None, "standing", *(None,) * 10))
    con.commit()
    con.close()
    return str(path)


def run(db, *args, rc=0):
    p = subprocess.run([str(CLI), db, *args], capture_output=True, text=True)
    assert p.returncode == rc, p.stderr
    return p


def rows(db, *args):
    return json.loads(run(db, *args, "--json").stdout)


def test_trips_router_and_efficiency(db):
    t = {r["trip"]: r for r in rows(db, "trips", "Ann")}
    assert t[20]["actual_s"] == 30.0 and t[20]["pred_s"] == 20.0 and t[20]["act_pred"] == 1.5
    # (0,0) -> the last positioned event of trip 20, (30,40): 50 yd over a 65 yd odometer
    assert t[20]["straight_yd"] == 50.0 and abs(t[20]["eff"] - 50 / 65) < 1e-9
    assert t[21]["outcome"] == "OPEN" and t[21]["actual_s"] is None and t[21]["straight_yd"] is None
    out = run(db, "router", "--outcome", "arrived").stdout
    assert "over 1 of 2 rows: 30.0 / 20.0 = 1.500 (excluded 1 with a negative value)" in out
    assert [r["trip"] for r in rows(db, "trips", "--outcome", "OPEN")] == [21]


def test_hops(db):
    h = rows(db, "hops", "20")
    # hop 1: (0,0) -> (12,16) = 20 yd over 25; hop 2: (12,16) -> (30,40) = 30 yd over 40
    assert [(r["hop"], r["pred_s"], r["actual_s"], r["straight_yd"]) for r in h] == [(1, 8.0, 10.0, 20.0),
                                                                                   (2, 12.0, 20.0, 30.0)]
    assert [r["eff"] for r in h] == [0.8, 0.75]
    assert "over 2 of 2 rows: 30.0 / 20.0 = 1.500" in run(db, "router", "--trip", "20").stdout
    assert "over 2 of 2 rows: 50.0 / 65.0 = 0.769" in run(db, "efficiency", "--trip", "20").stdout


def test_activity(db):
    a = {r["activity"]: r for r in rows(db, "activity", "--trip", "20")}
    assert a["walking"]["span_ms"] == 25000 and a["walking"]["segments_ms"] == 25000
    assert a["standing"]["segments_ms"] == 5000 and a["total"]["span_ms"] == 30000
    b = {r["activity"]: r for r in rows(db, "activity", "--bot", "Ann")}
    assert b["total"]["segments_ms"] == 59000 and b["combat"]["segments_ms"] == 29000
    out = run(db, "activity", "--bot", "Ann").stdout
    assert "segments: 4 (1 open, not summed)" in out
    assert "segments --bot Ann --activity <class>" in out
    assert [r["segment"] for r in rows(db, "segments", "--bot", "Ann", "--activity", "standing")] == [41]


def test_timeline_steps_attempts(db):
    ev = rows(db, "timeline", "ann")
    assert [r["id"] for r in ev] == list(range(1, 10))
    assert [r["id"] for r in rows(db, "timeline", "7", "--kind", r"^Travel\.executor\.hop_")] == [3, 5, 6]
    assert "<2 hops; --full>" in run(db, "timeline", "Ann", "--trip", "20").stdout
    assert run(db, "timeline", "Ann", "--limit", "2").stdout.count("Guide.step") == 1
    (s,) = rows(db, "steps", "Ann")
    assert (s["guide"], s["attempts"], s["ends"], s["closed_s"]) == ("Elwynn", 1, "done:1", 60.0)
    (a,) = rows(db, "attempts", "Ann")
    assert (a["ended_by"], a["actual_s"], a["target"], a["trips"]) == ("done", 60.0, "npc=55", 3)


def test_errors(db):
    assert run(db, "timeline", "Nobody", rc=2).stderr.startswith("telemetry: no bot 'Nobody'")
    assert run(db, "hops", "999", rc=2).stderr.startswith("telemetry: no trip 999")
    assert "name one of" in run(db, "segments", rc=2).stderr
    p = subprocess.run([str(CLI), "/nonexistent/x.sqlite", "runs"], capture_output=True, text=True)
    assert p.returncode == 2 and p.stderr == "telemetry: no event log at /nonexistent/x.sqlite\n"


def test_runs_by_label(tmp_path):
    # runs 1 (counterfactual, build a: 2 events), 2 (fixed, build b: 1 event), 3 (unlabelled, build b: 0 events),
    # 4 (counterfactual, build b: 1 event) -> counterfactual = 2 runs (1..4), 2 builds, 3 events; fixed = 1; '' = 0
    path = tmp_path / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO run VALUES (?, ?, ?, ?)", [(1, T0, "a", "counterfactual"), (2, T0 + 1, "b", "fixed"),
                                                            (3, T0 + 2, "b", None), (4, T0 + 3, "b", "counterfactual")])
    ev = "INSERT INTO event (run_id, t, subsystem, feature, type, by, payload) VALUES (?, ?, 'Pool', 'login', 'x', 'bot', '{}')"
    con.executemany(ev, [(1, T0), (1, T0), (2, T0), (4, T0)])
    con.commit()
    con.close()
    got = {r["label"]: r for r in rows(str(path), "runs", "--by-label")}
    assert set(got) == {"counterfactual", "fixed", ""}
    c = got["counterfactual"]
    assert (c["runs"], c["first_run"], c["last_run"], c["builds"], c["events"]) == (2, 1, 4, 2, 3)
    assert (got["fixed"]["runs"], got["fixed"]["events"]) == (1, 1)
    assert (got[""]["runs"], got[""]["first_run"], got[""]["builds"], got[""]["events"]) == (1, 3, 1, 0)
    assert "the rows: telemetry" in run(str(path), "runs", "--by-label").stdout


# ---------------------------------------------------------------- set-aside files

P0 = 1_759_968_000_000  # 2025-10-09 00:00:00 UTC
H = 3_600_000
KEY_B = "20251009T175900Z"  # the schema-2 file (no segment table), the oldest
KEY_A = "20251010T035900Z"  # the schema-3 file


def mkfile(path, version, runs, events, drop=()):
    """runs: [(run_id, started_ms)]; events: [(id, run_id, t)] for bot 7 'Ann'. WAL mode, closed cleanly."""
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for t in drop:
        con.execute(f"DROP TABLE {t}")
    con.execute("PRAGMA journal_mode = WAL")
    con.execute(f"PRAGMA user_version = {version}")
    con.executemany("INSERT INTO run VALUES (?, ?, 'b', NULL)", runs)
    con.execute("INSERT INTO bot VALUES (7, 'Ann', 1, 1)")
    con.executemany("INSERT INTO event (id, run_id, t, guid, subsystem, feature, type, by, payload)"
                    " VALUES (?, ?, ?, 7, 'Guide', 'step', 'open', 'bot', '{}')", events)
    con.commit()
    con.close()


@pytest.fixture(scope="module")
def sets(tmp_path_factory):
    d = tmp_path_factory.mktemp("sets")
    cur = d / "bots-events.sqlite"
    # schema 2, no segment: run 1 at 10-09 08:00, run 2 at 09:00; events 08:10 (run 1), 09:05 (run 2)
    mkfile(d / f"bots-events.sqlite.v2.{KEY_B}", 2, [(1, P0 + 8 * H), (2, P0 + 9 * H)],
           [(1, 1, P0 + 8 * H + 600_000), (2, 2, P0 + 9 * H + 300_000)], drop=("segment",))
    # schema 3: run 1 at 10-09 18:00; events 18:01 and 19:30
    mkfile(d / f"bots-events.sqlite.v3.{KEY_A}", 3, [(1, P0 + 18 * H)],
           [(1, 1, P0 + 18 * H + 60_000), (2, 1, P0 + 19 * H + 1_800_000)])
    # current, schema 4: run 1 at 10-10 04:00, run 2 at 05:00; events 04:01 (run 1), 05:10 (run 2)
    mkfile(cur, 4, [(1, P0 + 28 * H), (2, P0 + 29 * H)],
           [(1, 1, P0 + 28 * H + 60_000), (2, 2, P0 + 29 * H + 600_000)])
    return d


def key_rows(sets, *args):
    return rows(str(sets / "bots-events.sqlite"), *args, "--utc")


def test_files(sets):
    r = key_rows(sets, "files")
    assert [x["key"] for x in r] == [KEY_B, KEY_A, "current"]
    assert [x["schema"] for x in r] == [2, 3, 4]
    assert [(x["runs"], x["run_ids"], x["events"]) for x in r] == [(2, "1..2", 2), (1, "1..1", 2), (2, "1..2", 2)]
    assert [x["first_start"] for x in r] == ["10-09 08:00:00.000", "10-09 18:00:00.000", "10-10 04:00:00.000"]
    assert r[0]["last_start"] == "10-09 09:00:00.000"
    out = run(str(sets / "bots-events.sqlite"), "files", "--utc").stdout
    assert "@<key> <command>" in out and "times UTC" in out


def test_at_key(sets):
    cur = str(sets / "bots-events.sqlite")
    # exact, and a unique prefix, both reach the schema-2 file: its runs 1 and 2
    assert [x["run"] for x in rows(f"{cur}@{KEY_B}", "runs")] == [1, 2]
    assert [x["run"] for x in rows(f"{cur}@20251009", "runs")] == [1, 2]
    assert [x["run"] for x in rows(f"{cur}@20251010", "runs")] == [1]  # the schema-3 file has one run
    assert [x["run"] for x in rows(f"{cur}@current", "runs")] == [1, 2]
    # a full path to a set-aside file still works
    assert [x["run"] for x in rows(f"{cur}.v3.{KEY_A}", "runs")] == [1]
    # "2025" is a prefix of both set-aside stamps (current matches by exact key only): ambiguous
    e = run(f"{cur}@2025", "runs", rc=2).stderr
    assert "matches several keys" in e and KEY_A in e and KEY_B in e and "current" in e
    e = run(f"{cur}@nope", "runs", rc=2).stderr
    assert "matches no file" in e and KEY_B in e


def test_range_across_files(sets):
    # [10-09 08:30, 10-10 04:30): run starts B#2 09:00, A#1 18:00, current#1 04:00; run_id 1 is in two files
    r = key_rows(sets, "runs", "--since", "2025-10-09 08:30", "--until", "2025-10-10 04:30")
    assert [(x["file"], x["run"]) for x in r] == [(KEY_B, 2), (KEY_A, 1), ("current", 1)]
    out = run(str(sets / "bots-events.sqlite"), "runs", "--utc", "--since", "2025-10-09 08:30").stdout
    assert out.splitlines()[0].startswith("file") and "@<file> bots --run <run>" in out
    # boundaries: since inclusive (09:00 keeps B#2), until exclusive (09:00 drops B#2)
    r = key_rows(sets, "runs", "--since", "2025-10-09 09:00", "--until", "2025-10-09 09:00:01")
    assert [(x["file"], x["run"]) for x in r] == [(KEY_B, 2)]
    r = key_rows(sets, "runs", "--since", "2025-10-09", "--until", "2025-10-09 09:00")
    assert [(x["file"], x["run"]) for x in r] == [(KEY_B, 1)]
    # keyed: filter within the one file, no file column
    r = rows(f"{sets / 'bots-events.sqlite'}@{KEY_B}", "runs", "--utc", "--since", "2025-10-09 08:30")
    assert [x["run"] for x in r] == [2] and "file" not in r[0]
    assert run(str(sets / "bots-events.sqlite"), "runs", "--since", "garbage", rc=2).stderr


def test_timeline_and_bots_across_files(sets):
    t = key_rows(sets, "timeline", "Ann", "--since", "2025-10-09", "--until", "2025-10-11")
    # run_id 1 is in all three files, kept apart by the file column; ids restart per file
    assert [(x["file"], x["run"], x["id"]) for x in t] == [
        (KEY_B, 1, 1), (KEY_B, 2, 2), (KEY_A, 1, 1), (KEY_A, 1, 2), ("current", 1, 1), ("current", 2, 2)]
    # 19:00..20:00 holds only the schema-3 file's 19:30 event
    t = key_rows(sets, "timeline", "Ann", "--since", "2025-10-09 19:00", "--until", "2025-10-09 20:00")
    assert [(x["file"], x["id"]) for x in t] == [(KEY_A, 2)]
    # the schema-3 span ends where the current file's first run starts (10-10 04:00): since 04:00 reads current only
    t = key_rows(sets, "timeline", "Ann", "--since", "2025-10-10 04:00")
    assert {x["file"] for x in t} == {"current"} and [x["id"] for x in t] == [1, 2]
    # keyed + range: events of the schema-2 file at or after 09:00 -> id 2 only
    t = rows(f"{sets / 'bots-events.sqlite'}@{KEY_B}", "timeline", "Ann", "--utc", "--since", "2025-10-09 09:00")
    assert [x["id"] for x in t] == [2]
    assert "--run is per file" in run(str(sets / "bots-events.sqlite"), "bots", "--run", "1", "--since", "2025-10-09",
                                      rc=2).stderr
    b = key_rows(sets, "bots", "--since", "2025-10-09", "--until", "2025-10-10")
    # B and A hold 2 events each in 10-09; segments is None for B (no table)
    assert [(x["file"], x["events"], x["segments"]) for x in b] == [(KEY_B, 2, None), (KEY_A, 2, 0)]
    out = run(str(sets / "bots-events.sqlite"), "bots", "--since", "2025-10-09", "--until", "2025-10-10").stdout
    assert f"blank (missing table): bots-events.sqlite.v2.{KEY_B} (schema 2) has no table segment" in out


def test_missing_table_message(sets):
    cur = str(sets / "bots-events.sqlite")
    p = run(f"{cur}@{KEY_B}", "segments", "--bot", "Ann", rc=2)
    assert p.stderr == f"telemetry: bots-events.sqlite.v2.{KEY_B} (schema 2) has no table segment\n"
    # bots on the schema-2 file alone: the segments count is blank and the footer names the missing table
    b = rows(f"{cur}@{KEY_B}", "bots")
    assert [x["segments"] for x in b] == [None] and all(x["events"] for x in b)
    out = run(f"{cur}@{KEY_B}", "bots").stdout
    assert f"blank (missing table): bots-events.sqlite.v2.{KEY_B} (schema 2) has no table segment" in out


def test_set_aside_opens_immutable(sets):
    cur = sets / "bots-events.sqlite"
    wal = sets / f"bots-events.sqlite.v3.{KEY_A}-wal"
    wal.write_bytes(b"")
    run(f"{cur}@{KEY_A}", "runs")
    run(str(cur), "runs", "--since", "2025-10-09", "--until", "2025-10-09 12:00")
    assert not list(sets.glob("*.v*-shm"))
    wal.unlink()


# ---------------------------------------------------------------- encounter report (schema 5)

ENCOUNTER_SCHEMA = """
CREATE TABLE encounter (id INTEGER PRIMARY KEY, run_id INTEGER, map INTEGER, instance_id INTEGER, difficulty INTEGER,
  encounter_id INTEGER, name TEXT, lfg_dungeon INTEGER, group_size INTEGER, opened_ms INTEGER, ended_ms INTEGER, result TEXT);
CREATE TABLE encounter_player (encounter INTEGER, guid INTEGER, name TEXT, class INTEGER, spec INTEGER, role TEXT,
  is_bot INTEGER, strategy TEXT, item_level REAL, present_ms INTEGER, active_ms INTEGER, deaths INTEGER);
CREATE TABLE encounter_spell (encounter INTEGER, guid INTEGER, source_entry INTEGER, spell INTEGER, kind TEXT,
  amount INTEGER, overkill INTEGER, absorbed INTEGER, overheal INTEGER, hits INTEGER, crits INTEGER, max_hit INTEGER,
  UNIQUE (encounter, guid, source_entry, spell, kind));
CREATE TABLE encounter_target (encounter INTEGER, target_guid INTEGER, entry INTEGER, name TEXT, max_health INTEGER,
  health_start INTEGER, health_end INTEGER, damage_all INTEGER, damage_players INTEGER, killed INTEGER);
CREATE TABLE encounter_death (encounter INTEGER, guid INTEGER, t_ms INTEGER, spell INTEGER, killer_entry INTEGER,
  killer_name TEXT);
"""
E0 = T0 + 5_000_000  # the pull; 100 s long
SPELL_NAMES = {100: "Stormstrike", 101: "Lava Lash", 200: "Fire Nova", 300: "Smite", 400: "Heal", 401: "Power Word: Shield",
               600: "Venom Spit", 601: "Coil"}


def sp(enc, guid, entry, spell, kind, amount=0, overkill=0, absorbed=0, overheal=0, hits=0, crits=0, max_hit=0):
    return (enc, guid, entry, spell, kind, amount, overkill, absorbed, overheal, hits, crits, max_hit)


@pytest.fixture(scope="module")
def enc_db(tmp_path_factory):
    """Encounter 1: Nek'zali, raid finder, a 100 s kill. Botty (Enhancement bot, guid 1) + its pet 5001; Hume (Holy human
    healer, guid 2). Botty damage 610000 + 190000 melee + 200000 pet = 1000000, Hume 100000: raid 1100000 = 11000 DPS.
    Encounter 2: an open pull (ended_ms NULL)."""
    path = tmp_path_factory.mktemp("enc") / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA + ENCOUNTER_SCHEMA)
    con.execute("PRAGMA user_version = 5")
    con.execute("INSERT INTO run VALUES (1, ?, 'abc123', NULL)", (T0,))
    con.execute("INSERT INTO encounter VALUES (1, 1, 3004, 17, 17, 3470, ?, 0, 2, ?, ?, 'kill')",
                ("Nek'zali the Soulcoiler", E0, E0 + 100_000))
    con.execute("INSERT INTO encounter VALUES (2, 1, 3004, 17, 17, 3470, ?, 0, 2, ?, NULL, 'interrupted')",
                ("Nek'zali the Soulcoiler", E0 + 900_000))
    con.executemany("INSERT INTO encounter_player VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, 100000, ?, ?)", [
        (1, "Botty", 7, 263, "dps", 1, "enhancement", 300.5, 80_000, 1),
        (2, "Hume", 5, 257, "healer", 0, "", 310.0, 50_000, 0)])
    con.executemany("INSERT INTO encounter_spell VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        sp(1, 1, 0, 100, "damage", 600_000, 0, 10_000, hits=20, crits=5, max_hit=40_000),
        sp(1, 1, 0, 0, "damage", 190_000, 0, 0, hits=40, crits=8, max_hit=9_000),
        sp(1, 1, 5001, 200, "damage", 200_000, 50_000, 0, hits=10, crits=0, max_hit=30_000),
        sp(1, 1, 0, 100, "cast", hits=20), sp(1, 1, 0, 101, "cast", hits=40),
        sp(1, 1, 9001, 600, "taken", 80_000, 0, 20_000, hits=4, max_hit=30_000),
        sp(1, 2, 0, 300, "damage", 100_000, 0, 0, hits=10, crits=1, max_hit=15_000),
        sp(1, 2, 0, 300, "cast", hits=10), sp(1, 2, 0, 400, "cast", hits=30),
        sp(1, 2, 0, 400, "heal", 300_000, 0, 0, overheal=100_000, hits=30, crits=6, max_hit=20_000),
        sp(1, 2, 0, 401, "absorb", 50_000, hits=5),
        sp(1, 2, 9001, 600, "taken", 40_000, 0, 0, hits=2, max_hit=25_000),
        sp(1, 2, 9001, 601, "taken", 10_000, 0, 0, hits=1, max_hit=10_000)])
    # the boss and an add lose exactly the players' 1090000; the third target took 5000 from the environment
    con.executemany("INSERT INTO encounter_target VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (77, 9001, "Nek'zali the Soulcoiler", 1_000_000, 1_000_000, 0, 1_000_000, 1_000_000, 1),
        (78, 9002, "Echo of Jawae", 200_000, 200_000, 110_000, 90_000, 90_000, 0),
        (79, 9003, "Restless Amani", 50_000, 50_000, 45_000, 5_000, 0, 0)])
    con.execute("INSERT INTO encounter_death VALUES (1, 1, ?, 600, 9001, 'Nek''zali the Soulcoiler')", (E0 + 60_000,))
    con.commit()
    con.close()
    return str(path)


@pytest.fixture
def env(tmp_path):
    cache = tmp_path / "cache" / "telemetry"
    cache.mkdir(parents=True)
    (cache / "spell-names.json").write_text(json.dumps({str(k): v for k, v in SPELL_NAMES.items()}))
    return {**os.environ, "RUNTIME_ROOT": str(tmp_path), "WCL_ENV": str(tmp_path / "no-wcl.env")}


def erun(db, env, *args, rc=0):
    p = subprocess.run([str(CLI), db, *args], capture_output=True, text=True, env=env)
    assert p.returncode == rc, p.stderr
    return p


def ereport(db, env, *args):
    return json.loads(erun(db, env, "encounter", "1", "--json", *args).stdout)


def test_encounters_list(enc_db, env):
    rows_ = json.loads(erun(enc_db, env, "encounters", "--json").stdout)
    assert [r["id"] for r in rows_] == [1, 2]
    r = rows_[0]
    assert (r["map"], r["encounter"], r["difficulty"], r["result"], r["duration"], r["players"], r["raid_dps"]) == (
        3004, "Nek'zali the Soulcoiler (3470)", "Raid Finder", "kill", "1:40", "1/1", 11000)
    assert r["start"].endswith(" PST") or r["start"].endswith(" PDT")
    assert rows_[1]["result"] == "interrupted" and rows_[1]["duration"] == "" and rows_[1]["raid_dps"] is None
    assert json.loads(erun(enc_db, env, "encounters", "--json", "--since", "2027-01-01").stdout) == []
    assert "times P" in erun(enc_db, env, "encounters").stdout


def test_encounter_damage_and_healing(enc_db, env):
    rep = ereport(enc_db, env)
    e = rep["encounter"]
    assert (e["duration_s"], e["encounter_id"], e["result"]) == (100.0, 3470, "kill")
    botty, hume = rep["damage"]
    # Botty 600000 + 10000 absorbed + 190000 melee + 200000 pet (the pet's 50000 overkill is excluded) = 1000000
    assert (botty["player"], botty["spec"], botty["amount"], botty["dps"]) == ("Botty", "Shaman-Enhancement", 1_000_000, 10000)
    assert abs(botty["share"] - 100 * 1_000_000 / 1_100_000) < 1e-9
    assert abs(hume["share"] - 100 * 100_000 / 1_100_000) < 1e-9
    assert botty["active"] == 80.0 and hume["active"] == 50.0
    assert botty["cpm"] == 36.0 and hume["cpm"] == 24.0          # 60 casts and 40 casts over 100 s
    assert (botty["deaths"], hume["spec"], hume["dps"], botty["ilvl"], botty["bot"]) == (1, "Priest-Holy", 1000, 300.5, "bot")
    (heal,) = rep["healing"]
    # 300000 heal + 50000 absorb; overheal 100000 / (300000 + 100000) = 25 %
    assert (heal["player"], heal["amount"], heal["hps"], heal["share"], heal["overheal"]) == ("Hume", 350_000, 3500, 100.0, 25.0)


def test_encounter_spells_pets_taken_deaths(enc_db, env):
    rep = ereport(enc_db, env, "--player", "botty")
    by = {(r["source_entry"], r["spell"]): r for r in rep["spells"]}
    assert {r["player"] for r in rep["spells"]} == {"Botty"}
    ss = by[(0, 100)]
    assert (ss["name"], ss["amount"], ss["hits"], ss["casts"], ss["crit"], ss["avg"]) == ("Stormstrike", 610_000, 20, 20, 25.0, 30500)
    assert abs(ss["share"] - 61.0) < 1e-9
    assert by[(0, 0)]["name"] == "Melee" and by[(0, 0)]["casts"] is None
    pet = by[(5001, 200)]
    assert (pet["source"], pet["amount"], pet["share"]) == ("pet 5001", 200_000, 20.0)
    ab = {r["spell"]: r for r in rep["abilities"]}
    assert (ab[600]["amount"], ab[600]["absorbed"], ab[600]["hits"], ab[600]["victims"], ab[600]["max_hit"]) == (
        140_000, 20_000, 6, 2, 30_000)
    assert ab[600]["attacker"] == "Nek'zali the Soulcoiler" and ab[600]["ability"] == "Venom Spit"
    assert [(t["player"], t["amount"], t["absorbed"]) for t in rep["taken"]] == [("Botty", 100_000, 20_000), ("Hume", 50_000, 0)]
    (d,) = rep["deaths"]
    assert (d["t"], d["player"], d["ability"], d["killer"]) == ("1:00", "Botty", "Venom Spit", "Nek'zali the Soulcoiler")
    assert "no player 'Zed'" in erun(enc_db, env, "encounter", "1", "--player", "Zed", rc=2).stderr


def test_encounter_targets_check(enc_db, env):
    rep = ereport(enc_db, env)
    boss, add, env_hit = rep["targets"]
    assert (boss["lost"], boss["damage_all"], boss["damage_players"], boss["all_vs_lost"]) == (1_000_000, 1_000_000, 1_000_000, 1.0)
    assert (add["lost"], add["players_pct"], env_hit["damage_players"]) == (90_000, 100.0, 0)
    c = rep["checks"]
    # the players' damage rows (amount only) equal the targets' damage_players: 990000 + 100000 = 1090000
    assert c["player_damage_rows"] == c["targets_damage_players"] == 1_090_000
    assert c["targets_health_lost"] == 1_095_000 and c["targets_damage_all"] == 1_095_000
    out = erun(enc_db, env, "encounter", "1").stdout
    for head in ("Damage done", "Healing done", "Damage taken by player", "Damage taken by ability", "Spells", "Deaths",
                 "Targets"):
        assert f"\n{head}" in out
    assert "check: health lost over the targets 1095000, damage_all 1095000, damage_players 1090000" in out


def test_encounter_old_schema_and_missing(db, enc_db, env):
    msg = "telemetry: bots-events.sqlite (schema 3) has no encounter tables (schema 5 adds them)\n"
    assert run(db, "encounters", rc=2).stderr == msg
    assert run(db, "encounter", "1", rc=2).stderr == msg
    assert "no encounter 9" in erun(enc_db, env, "encounter", "9", rc=2).stderr


# ---------------------------------------------------------------- Warcraft Logs reference from a fixture cache

def put(cache, query, data):
    path = cache / ("%s.json.gz" % hashlib.sha256(query.encode()).hexdigest()[:40])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(json.dumps({"query": query, "fetched": 0, "data": data}).encode()))


def wcl_entries(spec_totals, ability_totals=None):
    ents = [dict(name="p%d" % i, type=s.split("-")[0], icon=s, total=t,
                 abilities=[dict(guid=g, name="a", total=a) for g, a in (ability_totals or {}).get(s, {}).items()])
            for i, (s, t) in enumerate(spec_totals.items())]
    pet = dict(name="pet", type="Pet", icon="Pet", total=999_999)
    return dict(reportData=dict(report=dict(table=dict(data=dict(totalTime=100_000, entries=ents + [pet])))))


def fights_q(code):
    return ('{ reportData { report(code: "%s") { code title startTime endTime zone { id } fights { id encounterID name '
            'difficulty kill startTime endTime size fightPercentage bossPercentage gameZone { id } } } } }' % code)


def table_q(code, fid, kind):
    return '{ reportData { report(code: "%s") { table(dataType: %s, fightIDs: [%d]) } } }' % (code, kind, fid)


@pytest.fixture
def wcl_env(env, tmp_path):
    cache = tmp_path / "cache" / "warcraftlogs"
    rankings = dict(worldData=dict(encounter=dict(characterRankings=dict(
        hasMorePages=False, rankings=[dict(report=dict(code=c, fightID=1)) for c in ("AAA", "BBB")]))))
    put(cache, "{ worldData { encounter(id: 3470) { characterRankings(difficulty: 1, metric: dps, page: 1) } } }", rankings)

    def fight(i, enc, diff, kill):
        return dict(id=i, encounterID=enc, difficulty=diff, kill=kill, startTime=1000 * i, endTime=2000 * i)

    # each report: a wipe, another encounter's kill, the kill wanted (AAA:3, BBB:5) and the same boss at difficulty 3
    for code, start, fid in (("AAA", 1_000_000_000_000, 3), ("BBB", 1_100_000_000_000, 5)):
        put(cache, fights_q(code), dict(reportData=dict(report=dict(code=code, startTime=start, fights=[
            fight(1, 3470, 1, False), fight(2, 3421, 1, True), fight(fid, 3470, 1, True), fight(9, 3470, 3, True)]))))
    # AAA:3 Enhancement 1200000 (ability 100 = 600000), Mage 800000; BBB:5 Enhancement 800000 (ability 100 = 200000)
    for code, fid, enh, mage, a100, heal in (("AAA", 3, 1_200_000, 800_000, 600_000, 500_000),
                                              ("BBB", 5, 800_000, 1_200_000, 200_000, 300_000)):
        put(cache, table_q(code, fid, "DamageDone"), wcl_entries({"Shaman-Enhancement": enh, "Mage-Arcane": mage},
                                                                 {"Shaman-Enhancement": {100: a100, 777: 120_000}}))
        put(cache, table_q(code, fid, "Healing"), wcl_entries({"Priest-Holy": heal, "Shaman-Enhancement": 1000}))
    return env


def test_encounter_wcl_reference(enc_db, wcl_env):
    rep = ereport(enc_db, wcl_env, "--wcl", "--offline")
    botty, hume = rep["damage"]
    # LFR (game difficulty 17) -> Warcraft Logs 1; the two kill fights give Enhancement 12000 and 8000 DPS: median 10000
    assert (botty["ref_dps"], botty["vs_ref"], botty["ref_n"]) == (10000, 1.0, 2)
    assert abs(botty["ref_share"] - 50.0) < 1e-9           # shares 0.6 and 0.4
    assert hume["ref_dps"] is None                          # no Priest-Holy in the damage tables
    (heal,) = rep["healing"]
    assert (heal["ref_hps"], heal["vs_ref"], heal["ref_n"]) == (4000, 0.875, 2)   # 5000 and 3000 HPS; 3500 / 4000
    ss = next(r for r in rep["spells"] if r["spell"] == 100 and r["source_entry"] == 0)
    # ability 100 is 0.5 and 0.25 of the Enhancement player's total: median 0.375, used in both fights
    assert abs(ss["ref_share"] - 37.5) < 1e-9 and ss["ref_used"] == 100.0
    assert rep["reference"]["fights"] == 2 and rep["reference"]["wcl_difficulty"] == 1
    out = erun(enc_db, wcl_env, "encounter", "1", "--wcl", "--offline").stdout
    assert "reference: Warcraft Logs encounter 3470 difficulty 1, 2 kill fights" in out and "ref_dps" in out


def test_encounter_wcl_offline_uncached(enc_db, env):
    p = erun(enc_db, env, "encounter", "2", "--wcl", "--offline", rc=2)
    assert "--offline: a Warcraft Logs query is not cached" in p.stderr


# ---------------------------------------------------------------- --ref: the stored retail reference kill

REF_SPELLS = {17: "Lightning Bolt", 2825: "Bloodlust", 47788: "Guardian Spirit", 602: "Fang", 603: "Bite", 701: "Coil", 800: "Tail Lash", 1000: "Coil", 1001: "Summon"}


def ref_ability(name, amount, hits, players, capped=False, source="Nek'zali the Soulcoiler"):
    return dict(name=name, amount=amount, absorbed=0, per_s=amount / 200, hits=hits, misses=0, players_hit=players,
                players_hit_capped=capped, source=source)


# A 200 s reference kill. Damage taken 120000 + 1000000 + 20000 + 400000 + 200000 = 1740000 = 8.7 k/s.
REF_DOC = dict(
    encounter_id=3470, difficulty="raid finder", wcl_difficulty=1, size=25, report="REF", fight=7, duration_s=200.0,
    phases=[dict(id=1, t_s=0.0), dict(id=2, t_s=40.0)], deaths=0,
    damage_taken=dict(amount=1_740_000, per_s=8700.0, by_spell={
        "1": ref_ability("Melee", 120_000, 30, 3),
        "600": ref_ability("Venom Spit", 1_000_000, 50, 5, capped=True),
        "701": ref_ability("Coil", 20_000, 2, 1),
        "800": ref_ability("Tail Lash", 400_000, 8, 5, capped=True),
        "603": ref_ability("Bite", 200_000, 4, 2)}),
    damage_done=dict(amount=2_200_000, per_s=11_000.0,
                     targets=[dict(entry=9001, name="Nek'zali the Soulcoiler", type="Boss", amount=1_000_000, per_s=5000.0),
                              dict(entry=9002, name="Echo of Jawae", type="NPC", amount=180_000, per_s=900.0),
                              dict(entry=9004, name="Restless Amani", type="NPC", amount=50_000, per_s=250.0)],
                     players=[dict(spec="Shaman-Enhancement", type="Shaman", amount=1_600_000, per_s=8000.0),
                              dict(spec="Shaman-Enhancement", type="Shaman", amount=2_400_000, per_s=12000.0),
                              dict(spec="Mage-Arcane", type="Mage", amount=2_000_000, per_s=10000.0),
                              dict(spec="abilities/x.jpg", type="Pet", amount=10, per_s=0.05)]),
    casts={"603": dict(name="Bite", n=1, t_s=[5.0]), "1000": dict(name=None, n=2, t_s=[10.0, 50.0]),
           "1001": dict(name="Summon", n=1, t_s=[30.0])},
    ability_names={})


@pytest.fixture(scope="module")
def ref_db(tmp_path_factory):
    """Encounter 1: a 100 s kill of 3470 (Botty 1000000 damage, Hume 100000) with the damage taken below; encounters 2, 3
    and 4 are a 250 s kill, a 260 s kill and a wipe of the same boss, for the kill-time band."""
    path = tmp_path_factory.mktemp("ref") / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA + ENCOUNTER_SCHEMA +
                      "CREATE TABLE encounter_note (encounter INTEGER, t_ms INTEGER, key TEXT, value REAL, text TEXT);")
    con.execute("PRAGMA user_version = 5")
    con.execute("INSERT INTO run VALUES (1, ?, 'abc123', NULL)", (T0,))
    for i, length, result in ((1, 100_000, "kill"), (2, 250_000, "kill"), (3, 260_000, "kill"), (4, 90_000, "wipe")):
        con.execute("INSERT INTO encounter VALUES (?, 1, 3004, 17, 17, 3470, ?, 0, 2, ?, ?, ?)",
                    (i, "Nek'zali the Soulcoiler", E0 + i * 1_000_000, E0 + i * 1_000_000 + length, result))
    con.executemany("INSERT INTO encounter_player VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, 100000, ?, ?)", [
        (1, "Botty", 7, 263, "dps", 1, "enhancement", 300.5, 80_000, 0),
        (2, "Hume", 5, 257, "healer", 0, "", 310.0, 50_000, 0)])
    con.executemany("INSERT INTO encounter_spell VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        sp(1, 1, 0, 100, "damage", 1_000_000, hits=20),
        sp(1, 2, 0, 300, "damage", 100_000, hits=10),
        # melee (spell 0) from two attackers merges into Warcraft Logs' ability 1: 50000 + 10000 = 0.6 k/s
        sp(1, 1, 9001, 0, "taken", 50_000, hits=10), sp(1, 2, 9003, 0, "taken", 10_000, hits=2),
        # Venom Spit 80000 + 20000 absorbed + 40000 = 140000 = 1.4 k/s against 5.0: low
        sp(1, 1, 9001, 600, "taken", 80_000, 0, 20_000, hits=4), sp(1, 2, 9001, 600, "taken", 40_000, hits=2),
        # Coil 601 against the reference's Coil 701: a name match, 0.1 k/s each
        sp(1, 2, 9001, 601, "taken", 10_000, hits=1),
        # Fang: ours only; Bite 400000 = 4.0 k/s against 1.0: high
        sp(1, 1, 9001, 602, "taken", 30_000, hits=3), sp(1, 1, 9002, 603, "taken", 400_000, hits=8),
        # Hume heals 500000 = 5 k/s; casts: Bloodlust 2825 (300 s cooldown) twice and Lightning Bolt 17 nine times by Botty,
        # Guardian Spirit 47788 (180 s) once by Hume
        sp(1, 2, 0, 400, "heal", 500_000, hits=30),
        sp(1, 1, 0, 2825, "cast", hits=2), sp(1, 1, 0, 17, "cast", hits=9), sp(1, 2, 0, 47788, "cast", hits=1)])
    con.executemany("INSERT INTO encounter_target VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (77, 9001, "Nek'zali the Soulcoiler", 1_000_000, 1_000_000, 0, 1_000_000, 1_000_000, 1),
        (78, 9002, "Echo of Jawae", 200_000, 200_000, 110_000, 90_000, 90_000, 0),
        (79, 9003, "Restless Amani", 50_000, 50_000, 50_000, 0, 0, 0)])
    con.executemany("INSERT INTO encounter_note VALUES (1, ?, ?, ?, ?)", [
        (0, "stage", 0, "pull -> Stage One"), (12_000, "cooldown", 1, "Heroism"), (20_000, "rite", 5, "Soulcoil Ignition"),
        (45_000, "stage", 1, "Stage One -> Stage Two")])
    con.commit()
    con.close()
    # the boss script's Server.log lines: an earlier server run's encounter 1 (5 s, other casts) and this pull
    head = "BotEncounterReport: encounter 1 'Nek'zali the Soulcoiler' (DungeonEncounter 3470) map 3004 instance 17 difficulty 17"
    cast = lambda t, sid, name, inst=17: f"INFO The Venomous Abyss: [3470 t={t}s i{inst}] Boss (9001) casts {sid} {name} on Botty"
    (path.parent / "Server.log").write_text("\n".join([
        f"INFO {head} opened: 2 players", cast(1.0, 603, "Bite"), f"INFO {head} closed kill after 5.0 s: 2 players",
        f"INFO {head} opened: 2 players", cast(5.0, 603, "Bite"), cast(15.0, 603, "Bite"), cast(5.0, 603, "Bite", 18),
        cast(10.0, 1000, "Coil"), cast(70.0, 1000, "Coil"), cast(30.0, 1002, "Summon"), cast(1.0, 9999, "Fume"),
        "INFO spells.cast GO caster=Botty spell=17 target=none", f"INFO {head} closed kill after 100.0 s: 2 players", ""]))
    return str(path)


@pytest.fixture
def ref_env(env, tmp_path):
    cache = tmp_path / "cache" / "telemetry" / "spell-names.json"
    cache.write_text(json.dumps({**json.loads(cache.read_text()), **{str(k): v for k, v in REF_SPELLS.items()}}))
    # the cooldown lookup is seeded too, so no test reads DB2
    (tmp_path / "cache" / "telemetry" / "spell-cooldowns.json").write_text(json.dumps(
        {"17": 0, "2825": 300000, "47788": 180000}))
    ref = tmp_path / "3470-test.json"
    ref.write_text(json.dumps(REF_DOC))
    return env, str(ref)


def ref_report_of(db, ref_env, eid="1"):
    env, ref = ref_env
    return json.loads(erun(db, env, "encounter", eid, "--json", "--ref", ref).stdout)["ref"]


def test_ref_taken_matching_flags_totals(ref_db, ref_env):
    r = ref_report_of(ref_db, ref_env)
    rows = {(x["spell"], x["ref_spell"]): x for x in r["damage_taken"]}
    # sorted by the reference k/s: Venom Spit 5.0, Tail Lash 2.0, Bite 1.0, Melee 0.6, Coil 0.1, Fang 0.0
    assert [x["ability"] for x in r["damage_taken"]] == ["Venom Spit", "Tail Lash", "Bite", "Melee", "Coil", "Fang"]
    melee = rows[("1", "1")]
    assert (melee["match"], melee["ks"], melee["ref_ks"], melee["vs_ref"], melee["flag"], melee["hits"], melee["players_hit"]) == (
        "id", 0.6, 0.6, 1.0, "ok", 12, 2)
    spit = rows[("600", "600")]
    assert (spit["ks"], spit["ref_ks"], spit["flag"], spit["hits"], spit["ref_hits"]) == (1.4, 5.0, "low", 6, 50)
    assert abs(spit["vs_ref"] - 0.28) < 1e-9 and spit["ref_hit_txt"] == "5+" and spit["ref_players_hit_capped"]
    coil = rows[("601", "701")]
    assert (coil["match"], coil["flag"], coil["vs_ref"], coil["ref_hit_txt"]) == ("name match", "ok", 1.0, "1")
    lash = rows[("", "800")]
    assert (lash["match"], lash["ks"], lash["flag"]) == ("ref only", 0.0, "missing")
    assert (rows[("603", "603")]["vs_ref"], rows[("603", "603")]["flag"]) == (4.0, "high")
    fang = rows[("602", "")]
    assert (fang["match"], fang["ref_ks"], fang["vs_ref"], fang["flag"]) == ("ours only", 0.0, None, "high")
    t = r["damage_taken_total"]
    # 640000 over 100 s = 6.4 k/s against 1740000 over 200 s = 8.7 k/s
    assert (t["amount"], t["ks"], t["ref_ks"], t["flag"]) == (640_000, 6.4, 8.7, "low")
    assert abs(t["vs_ref"] - 6.4 / 8.7) < 1e-9


def test_ref_kill_band(ref_db, ref_env):
    verdicts = [ref_report_of(ref_db, ref_env, str(i))["kill"] for i in (1, 2, 3, 4)]
    assert verdicts[0]["verdict"] == "faster than the reference: mechanics missing or broken"
    assert (verdicts[0]["band_lo_s"], verdicts[0]["band_hi_s"]) == (200.0, 250.0)
    assert verdicts[1]["verdict"] == "in band"          # 250 s: the upper edge of 200 .. 250
    assert verdicts[2]["verdict"] == "too slow"         # 260 s
    assert verdicts[3]["verdict"] == "not a kill (wipe): no band"


def test_ref_damage_done_specs_casts_phases(ref_db, ref_env):
    r = ref_report_of(ref_db, ref_env)
    d = r["damage_done"]
    assert (d["ks"], d["ref_ks"], d["vs_ref"]) == (11.0, 11.0, 1.0)
    tg = {x["entry"]: x for x in r["damage_done_targets"]}
    assert (tg[9001]["vs_ref"], tg[9001]["flag"]) == (1.0, "ok")
    assert (tg[9002]["vs_ref"], tg[9002]["flag"]) == (0.5, "low")
    assert (tg[9004]["amount"], tg[9004]["flag"]) == (0, "missing")
    enh = next(x for x in r["specs"] if x["spec"] == "Shaman-Enhancement")
    # Enhancement 8000 and 12000 per second in the reference: median 10000 = Botty's 10000
    assert (enh["ref_ks"], enh["ref_n"], enh["vs_ref"]) == (10.0, 2, 1.0)
    holy = next(x for x in r["specs"] if x["spec"] == "Priest-Holy")
    assert (holy["flag"], holy["ref_ks"]) == ("n/a", None)
    assert r["ref_only_specs"] == ["Mage-Arcane"]                    # the Pet entry is no spec
    casts = {c["spell"]: c for c in r["casts"]}
    assert casts[603]["in_table"] and not casts[1000]["in_table"]
    assert (casts[1000]["name"], casts[1000]["damage_as"], casts[1001]["damage_as"]) == ("Coil", "701", "")
    ct = r["cast_times"]
    assert ct["window_s"] == 100.0 and "Server.log" in r["cast_times_note"]
    rows = {x["spell"]: x for x in ct["rows"]}
    # Bite: 2 casts against 1 (high); Coil 1000: 10 and 70 s (every 60 s) against 10 and 50 s (every 40 s): count ok, interval high
    bite, coil = rows[603], rows[1000]
    assert (bite["n"], bite["ref_n"], bite["count_vs"], bite["count_flag"], bite["interval_flag"]) == (2, 1, 2.0, "high", "n/a")
    assert (bite["times"], bite["ref_times"]) == ([5.0, 15.0], [5.0])      # the other instance's and the other pull's lines are left out
    assert (coil["count_flag"], coil["interval_s"], coil["ref_interval_s"], coil["interval_vs"], coil["interval_flag"]) == (
        "ok", 60.0, 40.0, 1.5, "high")
    assert (coil["first_s"], coil["ref_first_s"]) == (10.0, 10.0)
    assert (rows[1002]["ref_spell"], rows[1002]["count_flag"]) == (1001, "ok")     # a name match of different ids
    assert (rows[9999]["ref_spell"], rows[9999]["count_flag"]) == (None, "high")
    assert [x["spell"] for x in ct["rows"]] == [603, 1000, 1002, 9999]            # the reference's first cast, ours-only last
    assert [(p["ref_t_s"], p["t_s"]) for p in r["phases"]] == [(0.0, 0.0), (40.0, 45.0)]
    assert [n["key"] for n in r["script_notes"]] == ["stage", "rite", "stage"]       # cooldown notes left out


def test_ref_text_and_lookup(ref_db, ref_env, tmp_path):
    env, ref = ref_env
    out = erun(ref_db, env, "encounter", "1", "--ref", ref, "--top", "1").stdout
    assert "kill time 100.0 s against the reference 200.0 s, band 200.0 - 250.0 s (x1.25): faster than the reference" in out
    assert "total 6.4 k/s against the reference 8.7 k/s: ratio 0.74 low" in out
    assert "  1000 Coil: n 2; the damage row of the same name: 701" in out
    tail = out.split("Damage taken by ability against the reference")[1].split("\ntotal ")[0]
    assert len(tail.strip().splitlines()) == 1 + 1 + 6       # the title, the header and every row: no --top cut
    # without FILE: docs/reference/wcl/3470-raid-finder-*.json in the repo
    found = json.loads(erun(ref_db, env, "encounter", "1", "--json", "--ref").stdout)["ref"]["file"]
    assert found.endswith("docs/reference/wcl/3470-raid-finder-nekzali.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    assert "is not JSON" in erun(ref_db, env, "encounter", "1", "--ref", str(bad), rc=2).stderr


# ---------------------------------------------------------------- --ref: per player (roles, specs, cooldowns)

def ref_player(name, spec, ilvl, dps, hps, dtps, cooldowns=None):
    row = lambda v: dict(amount=v * 200, per_s=v)
    return dict(name=name, spec=spec, role="x", item_level=ilvl, damage_done=row(dps), healing_done=row(hps),
                damage_taken=row(dtps), cooldown_casts=cooldowns or {})


# 200 s kill; per second: damage 8000 + 12000 + 500 + 2000 = 22500, healing 4100, taken 12000
REF_PLAYERS = [
    ref_player("a", "Shaman-Enhancement", 290, 8000, 0, 1000, {"2825": dict(name="Bloodlust", n=1, cooldown_s=300.0)}),
    ref_player("b", "Shaman-Enhancement", 300, 12000, 0, 3000, {"2825": dict(name="Bloodlust", n=2, cooldown_s=300.0),
                                                                "2826": dict(name="Bloodlust", n=1, cooldown_s=300.0)}),
    ref_player("c", "Priest-Holy", 280, 500, 4000, 2000),
    ref_player("d", "Warrior-Protection", 310, 2000, 100, 6000)]


@pytest.fixture
def ref_players_env(ref_env, tmp_path):
    env, _ = ref_env
    ref = tmp_path / "3470-players.json"
    ref.write_text(json.dumps(dict(REF_DOC, table_duration_s=200.0, players=REF_PLAYERS)))
    return env, str(ref)


def test_ref_players_roles_and_totals(ref_db, ref_players_env):
    p = ref_report_of(ref_db, ref_players_env)["players"]
    assert (p["ours_s"], p["ref_s"]) == (100.0, 200.0)
    # ours: Botty 1000000 damage, taken 580000; Hume 100000 damage, 500000 healing, taken 60000
    raid = {r["metric"]: r for r in p["raid"]}
    assert (raid["DPS"]["ks"], raid["DPS"]["ref_ks"]) == (11.0, 22.5)
    assert abs(raid["DPS"]["vs_ref"] - 11.0 / 22.5) < 1e-9
    assert (raid["HPS"]["ks"], raid["HPS"]["ref_ks"]) == (5.0, 4.1)
    assert abs(raid["DTPS"]["ks"] - 6.4) < 1e-9 and raid["DTPS"]["ref_ks"] == 12.0
    roles = {r["role"]: r for r in p["roles"]}
    # the role comes from the spec: Enhancement is damage, Priest-Holy a healer, Warrior-Protection a tank
    assert (roles["tank"]["n"], roles["tank"]["ref_n"], roles["tank"]["dps"], roles["tank"]["ref_dps"]) == (0, 1, None, 2.0)
    assert roles["tank"]["dps_vs"] is None
    assert (roles["healer"]["n"], roles["healer"]["ref_n"]) == (1, 1)
    assert (roles["healer"]["dps"], roles["healer"]["ref_dps"], roles["healer"]["dps_vs"]) == (1.0, 0.5, 2.0)
    assert (roles["healer"]["hps"], roles["healer"]["ref_hps"], roles["healer"]["hps_vs"]) == (5.0, 4.0, 1.25)
    assert (roles["dps"]["n"], roles["dps"]["ref_n"], roles["dps"]["dps"], roles["dps"]["ref_dps"]) == (1, 2, 10.0, 20.0)
    assert [r["role"] for r in p["roles"]] == ["tank", "healer", "dps"]


def test_ref_players_spec_medians_and_item_level(ref_db, ref_players_env):
    p = ref_report_of(ref_db, ref_players_env)["players"]
    specs = {r["spec"]: r for r in p["specs"]}
    enh = specs["Shaman-Enhancement"]
    # the reference's median of 8000 and 12000 is 10000 = Botty's 10000
    assert (enh["n"], enh["ref_n"], enh["dps"], enh["ref_dps"], enh["dps_vs"]) == (1, 2, 10.0, 10.0, 1.0)
    assert (enh["dtps"], enh["ref_dtps"]) == (5.8, 2.0)
    assert specs["Priest-Holy"]["role"] == "healer" and specs["Priest-Holy"]["hps_vs"] == 1.25
    assert specs["Warrior-Protection"]["n"] == 0 and specs["Warrior-Protection"]["dps"] is None
    assert [r["spec"] for r in p["specs"]] == ["Warrior-Protection", "Priest-Holy", "Shaman-Enhancement"]   # tank, healer, dps
    assert p["item_level"] == dict(ours=305.25, ref=295.0)


def test_ref_players_cooldowns(ref_db, ref_players_env):
    p = ref_report_of(ref_db, ref_players_env)["players"]
    cds = {r["spec"]: r for r in p["cooldowns"]}
    enh = cds["Shaman-Enhancement"]
    # Lightning Bolt (no cooldown) is left out; the reference's two Bloodlust ids add up by name: 1 + 2 + 1
    assert [(c["name"], c["n"]) for c in enh["ours"]] == [("Bloodlust", 2)]
    assert [(c["name"], c["n"], c["spells"]) for c in enh["ref"]] == [("Bloodlust", 4, [2825, 2826])]
    assert (enh["ours_txt"], enh["ref_txt"]) == ("Bloodlust 2 (1.20/min)", "Bloodlust 4 (0.60/min)")
    assert enh["vs_txt"] == "Bloodlust 2.00 high (review)" and enh["ours"][0]["flag"] == "high"
    assert [(c["name"], c["n"]) for c in cds["Priest-Holy"]["ours"]] == [("Guardian Spirit", 1)]
    assert cds["Priest-Holy"]["ref_txt"] == "-"


def test_ref_players_text(ref_db, ref_players_env):
    env, ref = ref_players_env
    out = erun(ref_db, env, "encounter", "1", "--ref", ref).stdout
    assert "Raid totals against the reference (k/s: ours over 100.0 s, the reference over 200.0 s)" in out
    assert "median item level: ours 305.2, reference 295.0" in out
    assert "Per role: players and summed k/s" in out and "Per spec: players and median k/s per player" in out
    assert "Cooldowns used per spec" in out and "Bloodlust 2 (1.20/min)" in out and "Bloodlust 4 (0.60/min)" in out


def test_ref_without_player_fields_still_works(ref_db, ref_env):
    r = ref_report_of(ref_db, ref_env)
    assert r["players"] is None
    assert r["kill"]["verdict"].startswith("faster")                   # the rest of the report is unchanged
    env, ref = ref_env
    out = erun(ref_db, env, "encounter", "1", "--ref", ref).stdout
    assert "The reference file has no player data" in out and "Raid totals" not in out


def test_ref_lookup_by_difficulty(tel):
    root = Path(CLI).resolve().parents[2]
    path, doc = tel.find_reference(3470, 17, "")
    assert path == root / "docs" / "reference" / "wcl" / "3470-raid-finder-nekzali.json" and doc["encounter_id"] == 3470
    for difficulty in (16, 99):                    # no stored mythic reference; no token for 99
        with pytest.raises(tel.Fail):
            tel.find_reference(3470, difficulty, "")


def test_stored_references_keep_the_fields_the_report_reads():
    for f in sorted((Path(__file__).resolve().parents[3] / "docs" / "reference").glob("wcl/*.json")):
        for p in json.loads(f.read_text()).get("players", []):
            assert {"name", "spec", "role", "item_level", "damage_done", "healing_done", "damage_taken",
                    "cooldown_casts", "abilities", "stats", "buffs_received", "active_s", "actor_id"} <= set(p), f
            assert p["role"] in ("tank", "healer", "dps")


# ---------------------------------------------------------------- the role and cooldown definitions, in process

@pytest.fixture(scope="module")
def tel():
    pytest.importorskip("click")
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("telemetry_cli", str(CLI))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("telemetry_cli", loader))
    loader.exec_module(mod)
    return mod


def test_roles_from_spec(tel):
    for spec in ("Warrior-Protection", "Paladin-Protection", "DeathKnight-Blood", "DemonHunter-Vengeance", "Druid-Guardian",
                 "Monk-Brewmaster"):
        assert tel.spec_role(spec) == "tank"
    for spec in ("Priest-Holy", "Priest-Discipline", "Paladin-Holy", "Shaman-Restoration", "Druid-Restoration",
                 "Monk-Mistweaver", "Evoker-Preservation"):
        assert tel.spec_role(spec) == "healer"
    for spec in ("Warrior-Arms", "Druid-Balance", "Evoker-Augmentation", "Warrior", "Paladin-Retribution", "Priest-Shadow"):
        assert tel.spec_role(spec) == "dps"


class FakeRow(dict):
    def __init__(self, parent_id, **kw):
        super().__init__(**kw)
        self.parent_id = parent_id


class FakeTable:
    def __init__(self, rows):
        self.rows = rows
        self.by_id = {r.parent_id: r for r in rows}

    def find(self, **kw):
        return [r for r in self.rows if all(r[k] == v for k, v in kw.items())]


def test_cooldown_rule(tel, tmp_path, monkeypatch):
    cd = lambda sid, rec=0, cat=0, diff=0: FakeRow(sid, DifficultyID=diff, RecoveryTime=rec, CategoryRecoveryTime=cat)
    cooldowns = FakeTable([cd(1, rec=120000), cd(2, cat=90000), cd(3, rec=59999), cd(4, rec=300000, diff=14),
                           cd(11, rec=120000), cd(21, rec=120000), cd(22, rec=30000), cd(31, rec=60000), cd(32)])
    spells = FakeTable([FakeRow(s, Name=n) for s, n in (
        (1, "Own"), (2, "Category"), (3, "Short"), (4, "Other difficulty"), (10, "Twin"), (11, "Twin"),
        (20, "Mixed"), (21, "Mixed"), (22, "Mixed"), (30, "Zero"), (31, "Zero"), (32, "Zero"), (40, "Alone"), (5, "Charged"), (6, "Plain"))])
    class Cat(FakeRow):
        id = property(lambda self: self.parent_id)
    categories = FakeTable([FakeRow(5, DifficultyID=0, ChargeCategory=77), FakeRow(6, DifficultyID=0, ChargeCategory=0)])
    categories.records = []
    charge = FakeTable([])
    charge.records = [Cat(77, ChargeRecoveryTime=180000)]
    tables = {"SpellCooldowns": cooldowns, "SpellName": spells, "SpellCategories": categories, "SpellCategory": charge}
    monkeypatch.setattr(tel, "open_db2", lambda name: tables[name])
    monkeypatch.setattr(tel, "runtime_root", lambda: tmp_path)
    dbc = tmp_path / "data" / "dbc" / "enUS"
    dbc.mkdir(parents=True)
    for t in ("SpellCooldowns", "SpellCategories", "SpellCategory", "SpellName"):
        (dbc / (t + ".db2")).write_bytes(b"x" * 10)
    (tmp_path / "data" / "BUILD").write_text("build=100\n")
    monkeypatch.setenv("WOWDB2_DATA_DIR", str(dbc))
    c = tel.SpellCooldowns()
    assert c.ms(1) == 120000                          # its own row
    assert c.ms(2) == 90000                           # the larger of RecoveryTime and CategoryRecoveryTime
    assert c.ms(3) == 59999 and c.ms(3) < tel.COOLDOWN_MS
    assert c.ms(4) == 0                               # a row of another difficulty is no row
    assert c.ms(10) == 120000                         # no row; the only spell named Twin with a row recovers in 120 s
    assert c.ms(20) == 0                              # no row; a spell named Mixed recovers in 30 s
    assert (c.ms(21), c.ms(22)) == (120000, 30000)    # their own rows
    assert c.ms(30) == 0                              # no row; a spell named Zero has a row of 0
    assert c.ms(40) == 0                              # no row and no other spell of the name
    assert c.ms(5) == 180000 and c.ms(6) == 0         # a charge category's recovery counts
    c.save()
    doc = json.loads((tmp_path / "cache" / "spell-cooldowns.json").read_text())
    assert doc["ms"]["10"] == 120000 and doc["build"].startswith("100|")

    def fail(name):
        raise AssertionError("DB2 read")
    monkeypatch.setattr(tel, "open_db2", fail)
    assert tel.SpellCooldowns().ms(10) == 120000      # answered from the cache file
    # other client data (a new build): the cache is discarded and DB2 is read again
    (tmp_path / "data" / "BUILD").write_text("build=101\n")
    assert tel.SpellCooldowns().ms(10) == 0           # unreadable DB2 answers 0


# ---------------------------------------------------------------- --ref --players: each bot against its own reference player

def pair_ref(tmp_path, ref_env):
    env, _ = ref_env
    ability = lambda name, amount, casts: dict(name=name, amount=amount, casts=casts, per_cast=amount / casts if casts else None)
    player = dict(
        name="Shaman-Enhancement 1", actor_id=7, spec="Shaman-Enhancement", role="dps", item_level=320.0, active_s=95.0,
        stats=dict(primary="Agility", primary_value=2000, crit=700, haste=600, mastery=500, versatility=100, stamina=1),
        damage_done=dict(amount=1_700_000, per_s=17_000.0), healing_done=dict(amount=0, per_s=0.0),
        damage_taken=dict(amount=0, per_s=0.0),
        abilities=dict(damage={"100": ability("Stormstrike", 1_600_000, 20), "17": ability("Lightning Bolt", 100_000, 10)},
                       healing={}),
        cooldown_casts={"2825": dict(name="Bloodlust", n=4, cooldown_s=300.0),
                        "47788": dict(name="Guardian Spirit", n=1, cooldown_s=180.0)},
        buffs_received={"10060": dict(name="Power Infusion", n=2, uptime_s=30.0, uptime_pct=15.0,
                                      sources={"Priest-Discipline 1": 2})})
    ref = tmp_path / "3470-pairs.json"
    ref.write_text(json.dumps(dict(REF_DOC, table_duration_s=200.0, players=[player])))
    stage = tmp_path / "x.stage"
    stage.write_text("# reference: 3470-pairs.json\n# reference-player: Shaman-Enhancement 1\nbot Botty Orc Male Shaman Enhancement 90\n"
                     "# reference-player: Priest-Holy 1\nbot Hume Human Male Priest Holy 90\n")
    return env, ref, stage


def pair_db(ref_db, tmp_path):
    """The ref_db file with Stormstrike (spell 100) cast 20 times by Botty, so its amount per cast is 50000."""
    path = tmp_path / "pair.sqlite"
    path.write_bytes(Path(ref_db).read_bytes())
    con = sqlite3.connect(path)
    con.execute("INSERT INTO encounter_spell VALUES (1, 1, 0, 100, 'cast', 0, 0, 0, 0, 20, 0, 0)")
    con.commit()
    con.close()
    return str(path)


def test_players_pair_by_stage_label(ref_db, ref_env, tmp_path):
    env, ref, stage = pair_ref(tmp_path, ref_env)
    db = pair_db(ref_db, tmp_path)
    r = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)["ref"]
    pp = r["pairs"]
    # Hume is no bot (is_bot 0): one pair, found by the label in the stage file, not by the name
    assert [p["bot"] for p in pp["pairs"]] == ["Botty"] and pp["unpaired"] == []
    p = pp["pairs"][0]
    assert (p["label"], p["ilvl"], p["ref_ilvl"], p["active_s"], p["ref_active_s"]) == ("Shaman-Enhancement 1", 300.5, 320.0, 80.0, 95.0)
    assert (p["dps"], p["ref_dps"]) == (10.0, 17.0) and p["ref_stats"]["primary"] == "Agility" and p["stats"] is None
    ab = {(a["ability"], a["kind"]): a for a in p["abilities"]}
    ss = ab[("Stormstrike", "damage")]
    # 1000000 over 20 casts = 50000 per cast against 80000: casts within 20 %, amount per cast off by 37.5 %
    assert (ss["casts"], ss["ref_casts"], ss["per_cast"], ss["ref_per_cast"], ss["flag"]) == (20, 20, 50000, 80000, "per-cast low")
    assert ab[("Lightning Bolt", "damage")]["flag"] == "missing"     # 9 casts against 10 but no damage row of its own: amount 0
    assert [a["ability"] for a in p["abilities"]][:2] == ["Stormstrike", "Lightning Bolt"]   # the reference's share first
    cd = {c["ability"]: c for c in p["cooldowns"]}
    assert (cd["Bloodlust"]["n"], cd["Bloodlust"]["ref_n"], cd["Bloodlust"]["flag"]) == (2, 4, "")
    assert (cd["Guardian Spirit"]["n"], cd["Guardian Spirit"]["ref_n"], cd["Guardian Spirit"]["flag"]) == (0, 1, "missing")
    assert [(b["buff"], b["ours_raid_casts"], b["flag"]) for b in p["buffs"]] == [("Power Infusion", 0, "missing")]
    # the gaps: the missing buff and cooldown first (larger reference count first), then the per-cast gap
    assert [(g["rank"], g["kind"], g["ability"]) for g in pp["gaps"]] == [
        (1, "buff", "Power Infusion"), (2, "cooldown", "Guardian Spirit"), (3, "per-cast", "Stormstrike"),
        (4, "amount", "Lightning Bolt")]
    assert abs(pp["gaps"][2]["impact_ks"] - 30000 * 20 / 100 / 1000) < 1e-9
    assert "no `.bots stats` data" in pp["stats_note"]
    out = erun(db, env, "encounter", "1", "--ref", str(ref), "--players", "--stage", str(stage)).stdout
    assert "Botty  Shaman-Enhancement  against Shaman-Enhancement 1" in out and "Guardian Spirit 0/1 (0.00/0.30 per min) MISSING" in out
    assert "Biggest mechanical gaps over the raid: 4" in out


def mana_db(ref_db, tmp_path, rows):
    """pair_db with Botty (guid 1, encounter 1: E0 + 1000 s, 100 s long) a healer and `rows` (seconds in, feature, type, payload)."""
    path = Path(pair_db(ref_db, tmp_path))
    con = sqlite3.connect(path)
    con.execute("UPDATE encounter_player SET role = 'healer' WHERE guid = 1")
    for sec, feature, typ, payload in rows:
        con.execute("INSERT INTO event (run_id, t, guid, subsystem, feature, type, by, payload) VALUES (1, ?, 1, 'Combat', ?, ?, 'x', ?)",
                    (E0 + 1_000_000 + int(sec * 1000), feature, typ, json.dumps(payload)))
    con.commit()
    con.close()
    return str(path)


def test_healer_mana_beside_the_reference(ref_db, ref_env, tmp_path):
    env, ref, stage = pair_ref(tmp_path, ref_env)
    doc = json.loads(ref.read_text())
    doc["players"][0]["role"] = "healer"
    doc["player_resources"] = {"Shaman-Enhancement 1": dict(
        duration_s=100.0, max=250000, samples=[[0, 250000], [50, 60000], [100, 0]], spent=120000, energized=10000, casts=3, costed=2)}
    ref.write_text(json.dumps(doc))
    power = lambda a: dict(power=0, caster="Botty", spell=1, amount=abs(a[0]), change=a[0], after=a[1])
    db = mana_db(ref_db, tmp_path, [
        (10, "metrics", "spend", power((-100000, 150000))), (20, "metrics", "energize", power((50000, 200000))),
        (30, "metrics", "spend", dict(power=1, caster="Botty", spell=1, amount=5, change=-5, after=9)),   # another power: ignored
        (100, "pull", "power", dict(encounter=1, at="end", mana=200000, power_type="0", power=200000, power_max=250000))])
    pair = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)[
        "ref"]["pairs"]["pairs"][0]
    o, r = pair["mana"]["ours"], pair["mana"]["ref"]
    # 250000 -> 150000 at 10 s -> 200000 at 20 s -> 200000 at 100 s; 100000 spent, 50000 energized, 200000 - 250000 + 100000 gained
    assert (o["start"], o["min"], o["end"], o["max"], o["spent"], o["energized"], o["gained"]) == (
        250000, 150000, 200000, 250000, 100000, 50000, 50000)
    assert (o["spent_per_min"], o["gained_per_min"], o["below_low_s"], o["source"]) == (60000, 30000, 0.0, "spend and energize rows")
    assert o["series"] == [250000, 150000, 200000] + [200000] * 8
    # the reference falls from 60000 at 50 s to 0 at 100 s: under the 50000 line from 58.33 s on
    assert (r["start"], r["min"], r["end"], r["spent_per_min"], r["below_low_s"], r["below_low_pct"]) == (250000, 0, 0, 72000, 41.7, 41.7)
    out = erun(db, env, "encounter", "1", "--ref", str(ref), "--players", "--stage", str(stage)).stdout
    assert "start 250000 / 250000" in out and "below 20 %: 0.0 / 41.7 s" in out and "per 10 s ref:  250000" in out


def test_healer_mana_falls_back_to_cast_readings_and_without_rows(ref_db, ref_env, tmp_path):
    env, ref, stage = pair_ref(tmp_path, ref_env)
    cast = lambda before, read: dict(spell=1, power_before=before, read_ms=read)
    db = mana_db(ref_db, tmp_path, [(11, "rotation", "cast_verified", cast(240000, 1000)), (51, "rotation", "cast_verified", cast(100000, 1000)),
                                     (99, "rotation", "cast_verified", cast(-1, 0))])
    pair = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)[
        "ref"]["pairs"]["pairs"][0]
    o = pair["mana"]["ours"]
    # the readings are read_ms before their rows (10 s, 50 s); no cost rows: spent and gained are empty; no stored reference mana
    assert (o["start"], o["min"], o["end"], o["spent"], o["gained"], o["source"]) == (
        240000, 100000, 100000, None, None, "cast power_before readings") and pair["mana"]["ref"] is None
    out = erun(db, env, "encounter", "1", "--ref", str(ref), "--players", "--stage", str(stage)).stdout
    assert "none stored, wcl-ref resources ENCOUNTER" in out
    bare = mana_db(ref_db, tmp_path, [])
    assert json.loads(erun(bare, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)[
        "ref"]["pairs"]["pairs"][0]["mana"]["ours"] is None


def test_players_find_the_stage_file_in_the_slice(ref_db, ref_env, tmp_path):
    env, ref, stage = pair_ref(tmp_path, ref_env)
    stack = tmp_path / "stacks" / "active" / "s1"
    (stack / "logs" / "worldserver").mkdir(parents=True)
    (stack / "stage").mkdir()
    db = stack / "logs" / "worldserver" / "bots-events.sqlite"
    db.write_bytes(Path(pair_db(ref_db, tmp_path)).read_bytes())
    (stack / "stage" / "mine.stage").write_text(stage.read_text())
    (stack / "stage" / "other.stage").write_text("# reference: 9999-other.json\n# reference-player: Priest-Holy 1\nbot Hume Orc\n")
    got = json.loads(erun(str(db), env, "encounter", "1", "--json", "--ref", str(ref), "--players").stdout)["ref"]["pairs"]
    assert got["stage_files"] == [str(stack / "stage" / "mine.stage")] and len(got["pairs"]) == 1
    (stack / "stage" / "mine.stage").write_text("bot Botty Orc\n")                    # no header, no labels
    assert "no stage file with `# reference: 3470-pairs.json`" in erun(str(db), env, "encounter", "1", "--ref", str(ref),
                                                                      "--players", rc=2).stderr


def test_players_need_ref(ref_db, ref_env):
    env, _ = ref_env
    assert "--players and --stage need --ref" in erun(ref_db, env, "encounter", "1", "--players", rc=2).stderr


AURA_V6 = ("CREATE TABLE encounter_aura (encounter INTEGER NOT NULL, guid INTEGER NOT NULL, spell INTEGER NOT NULL, "
           "source_guid INTEGER NOT NULL, source_entry INTEGER NOT NULL, source_name TEXT NOT NULL, applications INTEGER NOT NULL, "
           "uptime_ms INTEGER NOT NULL)")
AURA_V7 = AURA_V6[:-1] + ", self INTEGER NOT NULL DEFAULT 0, refreshes INTEGER NOT NULL DEFAULT 0, sources TEXT NOT NULL DEFAULT '')"


def aura_db(pair_path, tmp_path, schema7):
    """The pair_db file with Botty's auras: one external buff (Power Infusion 10060 from the shaman's priest, self 0) and,
    in a schema 7 file, four own auras over his 100 s present."""
    path = tmp_path / ("aura7.sqlite" if schema7 else "aura6.sqlite")
    path.write_bytes(Path(pair_path).read_bytes())
    con = sqlite3.connect(path)
    con.execute(AURA_V7 if schema7 else AURA_V6)
    con.execute("PRAGMA user_version = %d" % (7 if schema7 else 6))
    if schema7:
        con.execute("INSERT INTO encounter_aura VALUES (1, 1, 10060, 2, 0, 'Hume', 2, 30000, 0, 0, '')")
        con.executemany("INSERT INTO encounter_aura VALUES (1, 1, ?, 1, 0, 'Botty', ?, ?, 1, ?, ?)", [
            # 6 + 4 = 10 per 100 s = 6/min against the reference's 3.0 (x2.00), up 50 % against 40 %
            (5001, 6, 50_000, 4, "proc:5001/100=5, proc:5001/swing=3, spell:5001=2, pull=1"),
            # 2 per 100 s = 1.2/min as the reference's, but up 98 % where the reference's is up 30 %
            (5002, 2, 98_000, 0, "spell:5002=2"),
            # 3 per 100 s = 1.8/min and up 40 %: the reference's numbers
            (5003, 3, 40_000, 0, "pull=3"),
            # the reference has no such aura
            (5004, 1, 10_000, 0, "pull=1")])
    else:
        con.execute("INSERT INTO encounter_aura VALUES (1, 1, 10060, 2, 0, 'Hume', 2, 30000)")
    con.commit()
    con.close()
    return str(path)


def aura_ref(ref_path, with_buffs=True):
    doc = json.loads(Path(ref_path).read_text())
    if with_buffs:
        doc["player_buffs"] = {"Shaman-Enhancement 1": dict(duration_s=200.0, auras=[
            dict(spell=5001, name="A", applications=10, per_min=3.0, uptime_pct=40.0),
            dict(spell=5002, name="B", applications=4, per_min=1.2, uptime_pct=30.0),
            dict(spell=5003, name="C", applications=6, per_min=1.8, uptime_pct=40.0)])}
    Path(ref_path).write_text(json.dumps(doc))


def test_self_auras_against_the_reference_player(ref_db, ref_env, tmp_path):
    env, ref, stage = pair_ref(tmp_path, ref_env)
    aura_ref(ref)
    db = aura_db(pair_db(ref_db, tmp_path), tmp_path, True)
    pp = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)["ref"]["pairs"]
    p = pp["pairs"][0]
    rows = {r["spell"]: r for r in p["self_auras"]}
    assert [r["spell"] for r in p["self_auras"]] == [5001, 5003, 5002, 5004]          # by rate
    a = rows[5001]
    assert (a["per_min"], a["uptime_pct"], a["ref_per_min"], a["ref_uptime_pct"], a["vs_ref"]) == (6.0, 50.0, 3.0, 40.0, 2.0)
    assert a["sources"] == ["proc:5001/100=5", "proc:5001/swing=3", "spell:5001=2"] and a["mark"] == "high (review)"
    assert (rows[5002]["vs_ref"], rows[5002]["mark"]) == (1.0, "uptime high (review)")
    assert rows[5003]["mark"] == "" and rows[5003]["review"] == ""
    assert (rows[5004]["ref_per_min"], rows[5004]["mark"]) == (None, "ours only")
    # the external buff keeps its own list: the self rows do not reach it
    assert [(b["buff"], b["ours_n"], b["flag"]) for b in p["buffs"]] == [("Power Infusion", 2, "")]
    review = [(g["what"], g["ability"]) for g in pp["gaps"] if g["kind"] == "review" and g["what"].startswith("self aura")]
    assert len(review) == 2
    out = erun(db, env, "encounter", "1", "--ref", str(ref), "--players", "--stage", str(stage)).stdout
    assert "own auras (applications + refreshes per minute" in out and "uptime high (review)" in out and "high (review)" in out
    assert "proc:5001/100=5, proc:5001/swing=3, spell:5001=2" in out


def test_self_auras_without_reference_buffs_show_ours_only(ref_db, ref_env, tmp_path):
    env, ref, stage = pair_ref(tmp_path, ref_env)
    db = aura_db(pair_db(ref_db, tmp_path), tmp_path, True)
    p = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)[
        "ref"]["pairs"]["pairs"][0]
    assert all(r["ref_per_min"] is None and r["review"] == "" for r in p["self_auras"]) and len(p["self_auras"]) == 4
    out = erun(db, env, "encounter", "1", "--ref", str(ref), "--players", "--stage", str(stage)).stdout
    assert "no reference buffs stored: wcl-ref buffs" in out


def test_schema_6_keeps_the_aura_output(ref_db, ref_env, tmp_path):
    env, ref, stage = pair_ref(tmp_path, ref_env)
    aura_ref(ref)
    db = aura_db(pair_db(ref_db, tmp_path), tmp_path, False)
    pp = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)["ref"]["pairs"]
    p = pp["pairs"][0]
    assert p["self_auras"] is None and [(b["buff"], b["ours_n"]) for b in p["buffs"]] == [("Power Infusion", 2)]
    assert "own auras" not in erun(db, env, "encounter", "1", "--ref", str(ref), "--players", "--stage", str(stage)).stdout


def test_ability_flag_rules(tel):
    f = tel.ability_flag
    assert f(10, 10, 100, 200, 50) == "per-cast low" and f(10, 11, 300, 200, 50) == "per-cast high"
    assert f(10, 10, 110, 100, 50) == ""                      # within 25 % per cast
    assert f(10, 12, 100, 120, 50) == ""                      # 10 against 12 casts is within 20 %, the same amount per cast
    assert f(2, 10, 100, 500, 50) == "casts low" and f(20, 10, 100, 500, 50) == "casts high"
    assert f(0, 0, 0, 500, 50) == "missing" and f(0, 0, 0, 500, 0.5) == ""    # under 1 % of the reference's amount: not judged


def test_amount_flag_and_rows(tel):
    f = tel.amount_flag
    assert f(0, 500, None, 50) == "missing" and f(0, 500, 0, 0.5) == "" and f(0, 0, None, 50) == ""
    assert f(100, 100, 0.79, 50) == "amount low" and f(100, 100, 1.26, 50) == "amount high" and f(100, 100, 1.0, 50) == ""
    # ours 100 over 10 s, the reference's 100 over 20 s: twice the amount per second, no casts on either side
    rows = tel.pair_abilities({"Atonement": dict(casts=0, amount=100)}, {"Atonement": dict(casts=0, amount=100)}, "healing", 10, 20)
    r = rows[0]
    assert (r["per_s"], r["ref_per_s"], r["amount_vs"], r["flag"], r["amount_flag"]) == (10, 5, 2.0, "amount high", "amount high")
    # a per-cast mark wins the flag column; the amount mark stays in amount_flag
    rows = tel.pair_abilities({"A": dict(casts=10, amount=1000)}, {"A": dict(casts=10, amount=2000)}, "damage", 10, 10)
    assert (rows[0]["flag"], rows[0]["amount_flag"]) == ("per-cast low", "amount low")


def test_merge_ref_abilities_same_name(tel):
    ab = {"51505": dict(name="Lava Burst", casts=37, amount=1000), "447419": dict(name="Lava Burst", casts=37, amount=500),
          "9": dict(name="Other", casts=2, amount=5)}
    m = tel.merge_ref_abilities(ab)
    assert m["Lava Burst"] == dict(casts=37, amount=1500) and m["Other"] == dict(casts=2, amount=5)
    ab["447419"]["casts"] = 40
    assert tel.merge_ref_abilities(ab)["Lava Burst"]["casts"] == 40               # no spell of ours: the most casts
    assert tel.merge_ref_abilities(ab, {51505})["Lava Burst"] == dict(casts=37, amount=1500)   # our spell's row wins


def test_players_amount_gaps(ref_db, ref_env, tmp_path):
    env, ref, stage = pair_ref(tmp_path, ref_env)
    db = pair_db(ref_db, tmp_path)
    pp = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)["ref"]["pairs"]
    for a in pp["pairs"][0]["abilities"]:
        assert {"per_s", "ref_per_s", "amount_vs", "amount_flag"} <= set(a)
    assert all(g["kind"] in ("amount", "per-cast", "review", "cooldown", "buff") for g in pp["gaps"])
    out = erun(db, env, "encounter", "1", "--ref", str(ref), "--players", "--stage", str(stage)).stdout
    assert "ref_per_s" in out and "ratio_s" in out


def test_read_stage_labels(tel, tmp_path):
    f = tmp_path / "a.stage"
    f.write_text("# header\n# reference: 3470-x.json\n# reference-player: A-B 2\nbot Aa,Bb Human\n  talents X\nbot Cc Orc\n")
    assert tel.read_stage_labels(f) == ("3470-x.json", {"aa": "A-B 2", "bb": "A-B 2"})


# ---------------------------------------------------------------- encounters --ref

def test_encounters_ref_band_and_fail_line(ref_db, ref_env, tmp_path):
    env, _ = ref_env
    ref = tmp_path / "r.json"
    ref.write_text(json.dumps(REF_DOC))            # 200 s: the band is 200 - 250 s
    out = erun(ref_db, env, "encounters", "--ref", str(ref), "--last", "2").stdout
    rows = json.loads(erun(ref_db, env, "encounters", "--ref", str(ref), "--last", "2", "--json").stdout)
    assert [r["band"] for r in rows["pulls"]] == ["too fast", "in band", "too slow", "wipe"]
    assert rows["pulls"][3]["verdict"].startswith("not a kill (wipe)")
    assert rows["summary"]["kills_in_band"] == 1 and rows["summary"]["wipes"] == 1 and rows["summary"]["passed"] is False
    assert "1 kills in band, 1 wipes, fail (pass = the last 2 pulls are kills in band with no wipe)" in out
    assert out.splitlines()[0].split()[-1] == "band"


def test_encounters_ref_pass(ref_db, ref_env, tmp_path):
    env, _ = ref_env
    db = tmp_path / "kills.sqlite"
    db.write_bytes(Path(ref_db).read_bytes())
    con = sqlite3.connect(db)
    con.execute("DELETE FROM encounter WHERE id = 4")
    con.commit()
    con.close()
    ref = tmp_path / "r.json"
    ref.write_text(json.dumps(dict(REF_DOC, duration_s=220.0)))     # band 220 - 275 s: kills of 250 s and 260 s are in it
    for last, passed in (("2", True), ("3", False)):
        got = json.loads(erun(str(db), env, "encounters", "--ref", str(ref), "--last", last, "--json").stdout)["summary"]
        assert got["passed"] is passed and got["wipes"] == 0 and got["kills_in_band"] == 2
    assert "2 kills in band, 0 wipes, pass" in erun(str(db), env, "encounters", "--ref", str(ref), "--last", "2").stdout


def test_encounters_without_ref_is_unchanged(ref_db, ref_env):
    env, _ = ref_env
    rows = json.loads(erun(ref_db, env, "encounters", "--json").stdout)
    assert isinstance(rows, list) and "band" not in rows[0]


# ---------------------------------------------------------------- one difficulty vocabulary; --compare

def test_difficulty_words_pick_the_wcl_difficulty(enc_db, wcl_env):
    for word in ("raid-finder", "raid finder", "lfr"):
        assert ereport(enc_db, wcl_env, "--wcl", "--offline", "--difficulty", word)["reference"]["wcl_difficulty"] == 1
    p = erun(enc_db, wcl_env, "encounter", "1", "--wcl", "--offline", "--difficulty", "heroic", rc=2)
    assert "ambiguous difficulty 'heroic': say raid-heroic or dungeon-heroic" in p.stderr
    p = erun(enc_db, wcl_env, "encounter", "1", "--wcl", "--offline", "--difficulty", "easy", rc=2)
    assert "difficulty easy is unknown" in p.stderr


def test_compare_pulls_side_by_side(enc_db, env):
    other = f"{enc_db}:1"                            # SLICE:ID names another target (here the same file by path)
    rep = json.loads(erun(enc_db, env, "encounter", "1," + other, "--compare", "--json").stdout)
    assert [p["label"] for p in rep["pulls"]] == [f"{enc_db}:1", f"{enc_db}:1"] and rep["pulls"][0]["encounter_id"] == 3470
    spec = {r["spec"]: r for r in rep["specs"]}
    assert (spec["Shaman-Enhancement"]["n0"], spec["Priest-Holy"]["role"]) == (1, "healer")
    storm = next(r for r in rep["spells"] if r["spell"] == 100 and r["spec"] == "Shaman-Enhancement")
    assert (storm["casts0"], storm["amount0"], storm["per_cast0"]) == (20, 610000, 30500)    # amount includes absorbed
    assert (storm["casts1"], storm["per_cast1"]) == (20, 30500)
    assert [r["spell"] for r in rep["taken"]][0] == 600
    out = erun(enc_db, env, "encounter", "1,1", "--compare").stdout
    assert "casts[0]" in out and "per_cast[1]" in out and "taken/s[1]" in out and "Stormstrike" in out


def test_compare_refuses_what_it_cannot_compare(enc_db, env):
    assert "needs two or more" in erun(enc_db, env, "encounter", "1", "--compare", rc=2).stderr
    assert "not ID or SLICE:ID" in erun(enc_db, env, "encounter", "1,x", "--compare", rc=2).stderr
    assert "need --compare" in erun(enc_db, env, "encounter", "1,2", rc=2).stderr


# ---------------------------------------------------------------- --ref review: ours better than the reference beyond the band

def test_review_raid_role_and_taken_rows(ref_db, ref_players_env):
    r = ref_report_of(ref_db, ref_players_env)
    raid = {x["metric"]: x for x in r["players"]["raid"]}
    # DPS 11 / 22.5 is low and worse, HPS 5 / 4.1 inside the band, DTPS 6.4 / 12 = 0.53 is under 0.75 and better
    assert (raid["DPS"]["flag"], raid["DPS"]["review"]) == ("low", False)
    assert (raid["HPS"]["flag"], raid["HPS"]["review"]) == ("", False)
    assert (raid["DTPS"]["flag"], raid["DTPS"]["review"], raid["DTPS"]["mark"]) == ("low", True, "low (review)")
    roles = {x["role"]: x for x in r["players"]["roles"]}
    # healer damage 1.0 against 0.5 is high and better; the dps role's damage taken is over the band but worse
    assert roles["healer"]["review"] == ["dps", "dtps"] and "dps high (review)" in roles["healer"]["marks"]  # dtps 0.6 against 2.0
    assert roles["dps"]["review"] == [] and "dtps high" in roles["dps"]["marks"] and "(review)" not in roles["dps"]["marks"]
    # damage taken by ability: Venom Spit 1.4 against 5.0 is low (review), Bite 4.0 against 1.0 high (not review)
    taken = {x["ability"]: x for x in r["damage_taken"]}
    assert (taken["Venom Spit"]["flag"], taken["Venom Spit"]["review"]) == ("low", True)
    assert (taken["Bite"]["flag"], taken["Bite"]["review"]) == ("high", False)
    assert r["damage_taken_total"]["review"] is True          # 6.4 against 8.7 k/s = 0.74
    review = r["review"]
    assert {(x["scope"], x["what"], x["ability"]) for x in review} >= {
        ("raid", "damage taken low", "total"), ("ability", "damage taken low", "Venom Spit"), ("raid", "DTPS", "DTPS"),
        ("role", "dps", "healer")}
    assert all(x["ability"] != "Bite" for x in review)
    assert all(x["check"] for x in review)


def test_review_text_marks_and_footer(ref_db, ref_players_env):
    env, ref = ref_players_env
    out = erun(ref_db, env, "encounter", "1", "--ref", ref).stdout
    n = len(ref_report_of(ref_db, ref_players_env)["review"])
    assert "(review: missing or weak mechanic, or positioning)" in out
    assert "low (review)" in out and "dps high (review)" in out
    assert [l[:len(f"review: {n} items whe")] for l in out.splitlines() if l.startswith("review: ")] == [f"review: {n} items whe"]


def review_pair_ref(tmp_path, ref_env):
    """A reference player whose Stormstrike is 600000 over 20 casts (30000 per cast; ours 50000), Lightning Bolt 3 casts (ours 9),
    damage 6 k/s (ours 10), taking 20 k/s (ours 5.8) and no cooldowns (ours Bloodlust twice)."""
    env, ref, stage = pair_ref(tmp_path, ref_env)
    doc = json.loads(ref.read_text())
    pl = doc["players"][0]
    pl["abilities"]["damage"] = {"100": dict(name="Stormstrike", amount=600_000, casts=20, per_cast=30000.0),
                                 "17": dict(name="Lightning Bolt", amount=30_000, casts=3, per_cast=10000.0)}
    pl["damage_done"] = dict(amount=1_200_000, per_s=6000.0)
    pl["damage_taken"] = dict(amount=4_000_000, per_s=20_000.0)
    pl["cooldown_casts"] = {}
    pl["buffs_received"] = {}
    ref.write_text(json.dumps(doc))
    return env, ref, stage


def test_review_gap_kinds_ranked_with_the_rest(ref_db, ref_env, tmp_path):
    env, ref, stage = review_pair_ref(tmp_path, ref_env)
    db = pair_db(ref_db, tmp_path)
    pp = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)["ref"]
    got = {(g["what"], g["ability"]): g for g in pp["pairs"]["gaps"] if g["kind"] == "review"}
    assert set(got) == {("per-cast high", "Stormstrike"), ("casts high", "Lightning Bolt"), ("dps high", "dps"),
                        ("damage taken low", "dtps"), ("cooldown high", "Bloodlust"),
                        ("amount high", "Stormstrike")}     # 1000000 over 100 s against 600000 over 200 s
    ss = got[("per-cast high", "Stormstrike")]
    assert abs(ss["ratio"] - 50000 / 30000) < 1e-9 and abs(ss["impact_ks"] - 20000 * 20 / 100 / 1000) < 1e-9
    assert ss["note"] == "per-cast high: check the spell's numbers (wowdb2 spell ID) and modifiers"
    assert got[("damage taken low", "dtps")]["note"] == \
        "damage taken low: check positioning and the boss mechanics that should hit this player"
    assert abs(got[("damage taken low", "dtps")]["impact_ks"] - (20.0 - 5.8)) < 1e-9
    assert abs(got[("dps high", "dps")]["impact_ks"] - 4.0) < 1e-9
    assert got[("casts high", "Lightning Bolt")]["ours"] == "9 casts" and got[("cooldown high", "Bloodlust")]["impact_ks"] is None
    # the old per-cast row of the same ability is not repeated for a review entry
    assert not [g for g in pp["pairs"]["gaps"] if g["kind"] == "per-cast"]
    ks = [g["impact_ks"] for g in pp["pairs"]["gaps"]]
    assert ks == sorted(ks, key=lambda v: -(v or 0)) and [g["rank"] for g in pp["pairs"]["gaps"]] == list(range(1, len(ks) + 1))
    assert {x["what"] for x in pp["review"] if x["scope"] == "bot"} == {w for w, _ in got}


def test_review_not_raised_inside_the_band(ref_db, ref_env, tmp_path):
    # ours 10 k/s damage against 8 (1.25), per cast 50000 against 40000 (1.25), 9 casts against 8, taken 5.8 against 7 (0.83),
    # Bloodlust 2 in 100 s against 4 in 200 s (the same per minute)
    env, ref, stage = review_pair_ref(tmp_path, ref_env)
    doc = json.loads(ref.read_text())
    pl = doc["players"][0]
    pl["abilities"]["damage"] = {"100": dict(name="Stormstrike", amount=800_000, casts=20, per_cast=40000.0),
                                 "17": dict(name="Lightning Bolt", amount=30_000, casts=8, per_cast=3750.0)}
    pl["damage_done"] = dict(amount=1_600_000, per_s=8000.0)
    pl["damage_taken"] = dict(amount=1_400_000, per_s=7000.0)
    pl["cooldown_casts"] = {"2825": dict(name="Bloodlust", n=4, cooldown_s=300.0)}
    ref.write_text(json.dumps(doc))
    pp = json.loads(erun(pair_db(ref_db, tmp_path), env, "encounter", "1", "--json", "--ref", str(ref), "--players",
                         "--stage", str(stage)).stdout)["ref"]
    # the fixture's reference fight is twice as long, so only the amount per second differs
    assert [g for g in pp["pairs"]["gaps"] if g["kind"] == "review" and g["what"] != "amount high"] == []
    assert [x for x in pp["review"] if x["scope"] == "bot" and x["what"] != "amount high"] == []


def test_review_gap_text(ref_db, ref_env, tmp_path):
    env, ref, stage = review_pair_ref(tmp_path, ref_env)
    out = erun(pair_db(ref_db, tmp_path), env, "encounter", "1", "--ref", str(ref), "--players", "--stage", str(stage)).stdout
    assert "6 of them review" in out and "review: per-cast high" in out and "review: damage taken low" in out


# ---------------------------------------------------------------- --stages: damage taken per encounter stage

FAKE_WCL_REF = '''#!/usr/bin/env python3
import json, sys
ability = int(sys.argv[sys.argv.index("--ability") + 1])
B, A = "Boss", "Add"
def ev(t, src, tgt, amount, ab):
    return dict(t_s=t, type="damage", source=src, target=tgt, ability=ab, ability_name="x", amount=amount)
EVENTS = {
    1: [ev(5.0, B, "Warrior#1", 1000, 1), ev(8.0, B, "Warrior#1", 1000, 1), ev(10.0, B, "Warrior#1", 0, 1),
        ev(12.0, A, "Mage#2", 400, 1), ev(13.0, "Warrior#1", B, 9999, 1)],
    600: [ev(10.0, B, "Warrior#1", 1000, 600), ev(10.0, B, "Mage#2", 1000, 600),
          ev(60.0, B, "Warrior#1", 1000, 600), ev(60.0, B, "Mage#2", 1000, 600)],
    800: [ev(20.0, B, f"Mage#{i}", 2000, 800) for i in range(5)],
}
print("points used: 0 (cached)")
print(json.dumps(dict(kills=[dict(events=EVENTS.get(ability, []))])))
'''
STAGE_DOC = dict(REF_DOC, encounter_id=3471, duration_s=100.0, phases=[dict(id=1, t_s=0.0), dict(id=2, t_s=50.0)])


@pytest.fixture(scope="module")
def stage_db(tmp_path_factory):
    """Encounter 1 (3471): a 100 s kill, Stage One 0-40 s, Stage Two 40-100 s. Players Botcg (guid 1) and Humecg (2) of the
    pull, and Otherxx (3) of another roster in the same file."""
    path = tmp_path_factory.mktemp("stg") / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA + ENCOUNTER_SCHEMA +
                      "CREATE TABLE encounter_note (encounter INTEGER, t_ms INTEGER, key TEXT, value REAL, text TEXT);")
    con.execute("PRAGMA user_version = 5")
    con.execute("INSERT INTO run VALUES (1, ?, 'abc123', NULL)", (T0,))
    con.execute("INSERT INTO encounter VALUES (1, 1, 3004, 17, 17, 3471, 'Test Boss', 0, 2, ?, ?, 'kill')", (E0, E0 + 100_000))
    con.executemany("INSERT INTO encounter_player VALUES (1, ?, ?, 1, 73, 'tank', 1, '', 300.0, 100000, 90000, 0)",
                    [(1, "Botcg"), (2, "Humecg")])
    con.executemany("INSERT INTO encounter_note VALUES (1, ?, 'stage', 0, ?)",
                    [(0, "pull -> Stage One"), (40_000, "Stage One -> Stage Two at 50.0% health")])
    for g, n in ((1, "Botcg"), (2, "Humecg"), (3, "Otherxx")):
        con.execute("INSERT INTO bot VALUES (?, ?, 1, 1)", (g, n))

    def hit(sec, guid, source, entry, spell, kind, damage, outcome="normal", absorbed=0):
        con.execute("INSERT INTO event (run_id, t, guid, subsystem, feature, type, by, payload) VALUES (1, ?, ?, 'Combat', "
                    "'damage', 'taken', 'bot', ?)", (E0 + int(sec * 1000), guid, json.dumps(
                        dict(source=source, source_entry=entry, spell=spell, kind=kind, outcome=outcome, damage=damage,
                             absorbed=absorbed))))
    hit(5, 1, "Boss", 9001, 0, "melee", 1000)
    hit(8, 1, "Boss", 9001, 0, "melee", 1000)
    hit(10, 1, "Boss", 9001, 0, "melee", 0, "dodge")
    hit(12, 2, "Add", 9003, 0, "melee", 500)
    hit(10, 1, "Boss", 9001, 600, "spell", 1000)
    hit(10, 2, "Boss", 9001, 600, "spell", 400, absorbed=600)
    hit(20, 1, "Boss", 9001, 800, "spell", 2000)
    hit(20, 2, "Boss", 9001, 800, "spell", 2000)
    hit(50, 1, "Boss", 9001, 600, "spell", 2000)
    hit(50, 2, "Boss", 9001, 600, "spell", 2000)
    hit(11, 3, "Boss", 9001, 600, "spell", 99_999)   # another roster's player
    hit(15, 1, "Other", 0, 600, "spell", 99_999)     # a player's own damage
    con.commit()
    con.close()
    return str(path)


@pytest.fixture
def stage_env(ref_env, tmp_path):
    env, _ = ref_env
    fake = tmp_path / "fake-wcl-ref"
    fake.write_text(FAKE_WCL_REF)
    fake.chmod(0o755)
    ref = tmp_path / "3471-test.json"
    ref.write_text(json.dumps(STAGE_DOC))
    return {**env, "TELEMETRY_WCL_REF": str(fake)}, str(ref)


def stages_of(db, stage_env, *extra):
    env, ref = stage_env
    return json.loads(erun(db, env, "encounter", "1", "--json", "--ref", ref, "--stages", *extra).stdout)["ref"]["stages"]


def stage_row(st, stage, spell, source=""):
    return next(r for s in st["stages"] if s["stage"] == stage for r in s["rows"] if (r["spell"], r["source"]) == (spell, source))


def test_stages_lengths_and_melee_by_source(stage_db, stage_env):
    st = stages_of(stage_db, stage_env)
    assert [(s["stage"], s["ours_s"], s["ref_s"]) for s in st["stages"]] == [("Stage One", 40.0, 50.0), ("Stage Two", 60.0, 50.0)]
    boss, add = stage_row(st, "Stage One", 1, "Boss"), stage_row(st, "Stage One", 1, "Add")
    # the boss's melee: 2 landed swings of 1000 and 1 dodge ours; the reference's 2 landed and 1 zero-amount swing
    assert (boss["ours"]["hits"], boss["ours"]["avoided"], boss["ref"]["avoided"], boss["per_hit_vs"]) == (2, 1, 1, 1.0)
    assert (boss["ours"]["kps"], boss["ref"]["kps"], boss["ks_vs"], boss["flag"]) == (0.05, 0.04, 1.25, "ok")
    # the add's melee 500 against 400 is a row of its own, high; the merged row 1 would have hidden it
    assert (add["ours"]["per_hit"], add["ref"]["per_hit"], add["flag"]) == (0.5, 0.4, "high")
    assert not any(r["spell"] == 1 and r["source"] == "" for s in st["stages"] for r in s["rows"])


def test_stages_unavoidable_band_and_per_hit(stage_db, stage_env):
    st = stages_of(stage_db, stage_env)
    spit = stage_row(st, "Stage One", 600)
    # Venom Spit: 1000 + (400 + 600 absorbed) over 40 s = 0.05 k/s against 2000 over 50 s = 0.04
    assert (spit["ours"]["kps"], spit["ref"]["kps"], spit["ks_vs"], spit["flag"], spit["ours"]["tgt"], spit["ref"]["tgt"]) == (
        0.05, 0.04, 1.25, "ok", 2.0, 2.0)
    two = stage_row(st, "Stage Two", 600)
    assert (two["per_hit_vs"], two["flag"]) == (2.0, "high") and abs(two["ks_vs"] - 4000 / 60 / 40) < 1e-9
    # the other roster's and the player's own damage are not pooled: 2 hits, not 3 or 4
    assert spit["ours"]["hits"] == 2 and st["roster"] == ["Botcg", "Humecg"]
    lash = stage_row(st, "Stage One", 800)
    assert (lash["flag"], lash["review"], lash["avoidable"], round(lash["ks_vs"], 2)) == ("low", False, False, 0.5)


def test_stages_avoidable_judged_per_hit_with_positioning_review(stage_db, stage_env):
    st = stages_of(stage_db, stage_env, "--avoidable", "800")
    lash = stage_row(st, "Stage One", 800)
    # 2 players hit per cast against 5; 2.0 k per hit against 2.0 k: not low, a review
    assert (lash["avoidable"], lash["per_hit_vs"], lash["tgt_vs"], lash["flag"], lash["review"]) == (True, 1.0, 0.4, "ok", True)
    assert st["avoidable"] == [800] and not stage_row(st, "Stage One", 600)["avoidable"]
    out = erun(stage_db, stage_env[0], "encounter", "1", "--ref", stage_env[1], "--stages", "--avoidable", "800").stdout
    assert "Tail Lash (A)" in out and "(review: positioning)" in out and "Stage One 40.0 s / 50.0 s" in out


def test_stages_avoidable_default_from_the_reference_document(stage_db, stage_env, tmp_path):
    env, _ = stage_env
    p = tmp_path / "3471-avoid.json"
    p.write_text(json.dumps(dict(STAGE_DOC, avoidable=[800])))
    st = json.loads(erun(stage_db, env, "encounter", "1", "--json", "--ref", str(p), "--stages").stdout)["ref"]["stages"]
    assert st["avoidable"] == [800]


def test_stages_roster_suffix_and_names(stage_db, stage_env):
    only = stages_of(stage_db, stage_env, "--roster", "botcg")
    assert only["roster"] == ["Botcg"]
    assert stage_row(only, "Stage One", 600)["ours"]["hits"] == 1
    assert stages_of(stage_db, stage_env, "--roster", "Humecg,Botcg")["roster"] == ["Botcg", "Humecg"]
    erun(stage_db, stage_env[0], "encounter", "1", "--ref", stage_env[1], "--stages", "--roster", "zz", rc=2)


def test_stages_option_dependencies(stage_db, stage_env):
    env, ref = stage_env
    assert "--stages needs --ref" in erun(stage_db, env, "encounter", "1", "--stages", rc=2).stderr
    assert "need --stages" in erun(stage_db, env, "encounter", "1", "--ref", ref, "--roster", "cg", rc=2).stderr


def test_stages_reference_stage_starts_field_overrides_phases(stage_db, stage_env, tmp_path):
    env, _ = stage_env
    p = tmp_path / "3471-starts.json"
    p.write_text(json.dumps(dict(STAGE_DOC, stage_starts=[0, 60.0])))
    st = json.loads(erun(stage_db, env, "encounter", "1", "--json", "--ref", str(p), "--stages").stdout)["ref"]["stages"]
    assert [(s["ref_s"], s["ref_lo_s"]) for s in st["stages"]] == [(60.0, 0), (40.0, 60.0)]
    # without the field the reference's phases (0, 50) are the stage starts, and no ability is avoidable
    base = stages_of(stage_db, stage_env)
    assert [s["ref_lo_s"] for s in base["stages"]] == [0.0, 50.0] and base["avoidable"] == []


# ---------------------------------------------------------------- triggered spells are not casts; casts per minute

def triggered_cooldowns(tel):
    """204066 (own row, 60 s) triggers 1270292 through a SpellEffect; 204069 and 414613 are named like it but have no
    cooldown row of their own."""
    names = {204066: "Lunar Beam", 1270292: "Lunar Beam", 204069: "Lunar Beam", 414613: "Lunar Beam", 19574: "Bestial Wrath"}
    return tel.wcllib.Cooldowns.from_tables({204066: 60000, 19574: 90000}, names, {1270292: {204066}})


def test_real_casts_drop_triggered_spells(tel):
    c = triggered_cooldowns(tel)
    assert c.ms(204069) == 60000 and not c.own(204069) and c.own(204066)      # the name fallback made it look like a cooldown
    ours = {204066: 9, 204069: 99, 414613: 99, 19574: 81, 1270292: 9}
    assert tel.real_casts(c, ours, True) == {204066: 9, 19574: 81}
    # the reference file holds only real casts, but a trigger id beside its parent is the parent's cast
    assert tel.real_casts(c, {204066: 5, 1270292: 5, 19574: 7}, False) == {204066: 5, 19574: 7}
    # the child alone (its parent not cast by that player) stays
    assert tel.real_casts(c, {1270292: 5}, False) == {1270292: 5}


def test_script_channel_ticks_are_no_casts(tel, ref_db, ref_env, tmp_path):
    """Void Ray (473728) cast 4 times; its script casts 1213649 80 times (damage 800000 over 80 hits). The ticks are casts of
    the channel only: their damage stays, their casts do not count, also for a caster whose channel cast is not in the pull."""
    rows = [dict(guid=1, source_entry=0, spell=sp, kind="cast") for sp in (473728, 1213649)] + \
           [dict(guid=2, source_entry=0, spell=1213649, kind="cast"), dict(guid=1, source_entry=0, spell=1213649, kind="damage")]
    assert tel.tick_cast_rows(rows) == {(1, 0, 1213649), (2, 0, 1213649)}
    db = pair_db(ref_db, tmp_path)
    env, _ = ref_env
    before = next(r for r in ereport(db, env)["damage"] if r["player"] == "Botty")["cpm"]
    con = sqlite3.connect(db)
    con.executemany("INSERT INTO encounter_spell VALUES (1, 1, 0, ?, ?, ?, 0, 0, 0, ?, 0, 0)", [
        (473728, "cast", 0, 4), (1213649, "cast", 0, 80), (1213649, "damage", 800_000, 80)])
    con.commit()
    con.close()
    out = json.loads(erun(db, env, "encounter", "1", "--json", "--player", "Botty").stdout)
    tick = next(r for r in out["spells"] if r["spell"] == 1213649 and r["kind"] == "damage")
    assert tick["amount"] == 800_000 and tick["hits"] == 80 and tick["casts"] is None
    assert next(r for r in out["damage"] if r["player"] == "Botty")["cpm"] == pytest.approx(before + 4 / (100 / 60))


def test_script_child_casts_are_no_casts(tel):
    """A child spell's cast rows are never casts (Consecration 81297, Lunar Beam 204069/414613, Atonement 81751), with or
    without the parent's cast row for that caster (Healing Rain 73921 without 73920); the parent and a plain spell stay."""
    rows = [dict(guid=1, source_entry=0, spell=sp, kind="cast") for sp in (26573, 81297, 204066, 204069, 414613, 81751, 100)] + \
           [dict(guid=2, source_entry=0, spell=sp, kind="cast") for sp in (81297, 81751, 73921)]
    assert tel.tick_cast_rows(rows) == {(1, 0, 81297), (1, 0, 204069), (1, 0, 414613), (1, 0, 81751), (2, 0, 81297),
                                        (2, 0, 81751), (2, 0, 73921)}
    assert all(not v or v in (473728, 26573, 383344, 343527, 73920, 145205, 202770, 187874, 466772, 198013, 257044, 190356,
                              204066, 1241937) for v in tel.SCRIPT_CAST_CHILDREN.values())


def test_players_child_casts_not_counted_per_name(ref_db, ref_env, tmp_path):
    """Botty cast Stormstrike (100) 20 times and its script child 1213649 (named Stormstrike here) 50 times: the --players
    ability holds 20 casts, not 70."""
    env, ref, stage = pair_ref(tmp_path, ref_env)
    names = tmp_path / "cache" / "telemetry" / "spell-names.json"
    names.write_text(json.dumps({**json.loads(names.read_text()), "473728": "Void Ray", "1213649": "Stormstrike"}))
    cds = tmp_path / "cache" / "telemetry" / "spell-cooldowns.json"
    cds.write_text(json.dumps({**json.loads(cds.read_text()), "473728": 0, "1213649": 0, "100": 0}))
    db = pair_db(ref_db, tmp_path)
    con = sqlite3.connect(db)
    con.executemany("INSERT INTO encounter_spell VALUES (1, 1, 0, ?, 'cast', 0, 0, 0, 0, ?, 0, 0)", [(473728, 1), (1213649, 50)])
    con.commit()
    con.close()
    pp = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)["ref"]
    ss = next(a for a in pp["pairs"]["pairs"][0]["abilities"] if a["ability"] == "Stormstrike" and a["kind"] == "damage")
    assert ss["casts"] == 20


def test_overload_damage_folds_into_the_main_ability(ref_db, ref_env, tmp_path):
    """Lava Burst Overload (285466) damage joins Lava Burst (285452) in --players: 1000000 + 500000 over 20 casts."""
    env, ref, stage = pair_ref(tmp_path, ref_env)
    names = tmp_path / "cache" / "telemetry" / "spell-names.json"
    names.write_text(json.dumps({**json.loads(names.read_text()), "285452": "Lava Burst", "285466": "Lava Burst Overload"}))
    cds = tmp_path / "cache" / "telemetry" / "spell-cooldowns.json"
    cds.write_text(json.dumps({**json.loads(cds.read_text()), "285452": 0}))
    doc = json.loads(ref.read_text())
    doc["players"][0]["abilities"]["damage"]["285452"] = dict(name="Lava Burst", amount=1_500_000, casts=20, per_cast=75000.0)
    ref.write_text(json.dumps(doc))
    db = pair_db(ref_db, tmp_path)
    con = sqlite3.connect(db)
    con.executemany("INSERT INTO encounter_spell VALUES (1, 1, 0, ?, ?, ?, 0, 0, 0, ?, 0, 0)", [
        (285452, "cast", 0, 20), (285452, "damage", 1_000_000, 20), (285466, "damage", 500_000, 10)])
    con.commit()
    con.close()
    pp = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)["ref"]
    ab = {a["ability"]: a for a in pp["pairs"]["pairs"][0]["abilities"]}
    assert "Lava Burst Overload" not in ab
    assert (ab["Lava Burst"]["amount"], ab["Lava Burst"]["casts"], ab["Lava Burst"]["per_cast"]) == (1_500_000, 20, 75000)


def test_pet_casts_are_not_the_owners_cast_per_minute(ref_db, ref_env):
    """Botty's own casts (Bloodlust 2, Lightning Bolt 9) over 100 s; a pet's 30 casts (source_entry 9002) add nothing."""
    env, _ = ref_env
    before = next(r for r in ereport(ref_db, env)["damage"] if r["player"] == "Botty")["cpm"]
    assert before == pytest.approx(11 / (100 / 60))
    path = Path(ref_db).with_name("pet.sqlite")
    path.write_bytes(Path(ref_db).read_bytes())
    con = sqlite3.connect(path)
    con.execute("INSERT INTO encounter_spell VALUES (1, 1, 9002, 100, 'cast', 0, 0, 0, 0, 30, 0, 0)")
    con.commit()
    con.close()
    assert next(r for r in ereport(str(path), env)["damage"] if r["player"] == "Botty")["cpm"] == pytest.approx(before)


def test_cooldown_per_minute_and_flag(tel):
    assert tel.per_minute(81, 6, 407.1) == pytest.approx(81 / 6 / (407.1 / 60))
    assert tel.per_minute(1, 0, 100) is None and tel.per_minute(1, 1, 0) is None
    assert tel.cooldown_flag(1.4, 1.0) == "high" and tel.cooldown_flag(1.3, 1.0) == ""
    assert tel.cooldown_flag(0.5, 1.0) == "low" and tel.cooldown_flag(1.0, 0) == "high" and tel.cooldown_flag(0, 1.0) == ""


def test_sqlite_zst_reads_through_the_cache(db, tmp_path):
    zst = tmp_path / "bots-events.sqlite.zst"
    subprocess.run(["zstd", "-q", "-o", str(zst), str(db)], check=True)
    env = {**os.environ, "RUNTIME_ROOT": str(tmp_path / "rt")}
    plain = subprocess.run([str(CLI), str(db), "runs"], capture_output=True, text=True, env=env)
    packed = subprocess.run([str(CLI), str(zst), "runs"], capture_output=True, text=True, env=env)
    assert packed.returncode == 0, packed.stderr
    cached = list((tmp_path / "rt" / "cache" / "telemetry-zst").glob("*/bots-events.sqlite"))
    assert len(cached) == 1
    assert packed.stdout.replace(str(cached[0]), str(db)) == plain.stdout
    mtime = cached[0].stat().st_mtime_ns
    subprocess.run([str(CLI), str(zst), "runs"], capture_output=True, text=True, env=env, check=True)
    assert cached[0].stat().st_mtime_ns == mtime


def test_archived_encounter_counts_real_casts(tel):
    root = Path(CLI).resolve().parents[2]
    evidence = tel.runtime_root() / "evidence" / "i1723c"
    archive = next((p for p in (evidence / "bots-events.sqlite", evidence / "bots-events.sqlite.zst") if p.is_file()), evidence / "bots-events.sqlite")
    ref = root / "docs" / "reference" / "wcl" / "3470-raid-finder-nekzali-Qd8PDF6ZC7MtLWXG-22.json"
    try:
        tel.open_db2("SpellName")
    except tel.Fail:
        pytest.skip("no DB2 data on this host")
    if not archive.is_file():
        pytest.skip("the archived events file is not on this host")
    out = subprocess.run([str(CLI), str(archive), "encounter", "7", "--ref", str(ref)], capture_output=True, text=True).stdout
    row = next(line for line in out.splitlines() if line.startswith("Druid-Guardian") and "Lunar Beam" in line)
    assert "Lunar Beam 9 (1.33/min)" in row and "Lunar Beam 5 (1.56/min)" in row
    assert "Bestial Wrath 81 (1.99/min)" in out and "Bestial Wrath 37 (1.93/min)" in out
    assert "Soul Immolation 14 " in out and "Soul Immolation 5 " in out


def test_stage_label_follows_a_suffixed_bot_name(tel):
    labels = {"botty": "A 1", "vorgufen": "B 1", "horechaexa": "C 1", "abc": "D 1", "abd": "E 1"}
    assert tel.stage_label(labels, "Botty") == "A 1"                       # the stage file's own name wins
    assert tel.stage_label(labels, "Vorgufena") == "B 1"                   # base + suffix
    assert tel.stage_label(labels, "Horechaexab") == "C 1"                 # 10 + 1 characters
    assert tel.stage_label(labels, "Vorgufenaxy") == "B 1"                 # a two-letter suffix cut the base to 10
    assert tel.stage_label(labels, "Abcz") == "D 1"
    assert tel.stage_label(labels, "Unknown") is None


def test_suffixed_bots_pair_and_rank_review_gaps(ref_db, ref_env, tmp_path):
    env, ref, stage = review_pair_ref(tmp_path, ref_env)
    db = pair_db(ref_db, tmp_path)
    con = sqlite3.connect(db)
    con.execute("UPDATE encounter_player SET name = name || 'a' WHERE is_bot = 1")
    con.commit()
    con.close()
    pp = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref), "--players", "--stage", str(stage)).stdout)["ref"]
    assert [p["bot"] for p in pp["pairs"]["pairs"]] == ["Bottya"] and pp["pairs"]["unpaired"] == []
    assert pp["pairs"]["gaps"] and any(g["kind"] == "review" for g in pp["pairs"]["gaps"]) and pp["review"]


# ---------------------------------------------------------------- interrupts

def ev(con, t, guid, feature, type_, payload, subsystem="Combat", map_=3004):
    con.execute("INSERT INTO event (run_id, t, guid, subsystem, feature, type, by, map, payload) VALUES (1, ?, ?, ?, ?, ?, 'x', ?, ?)",
                (t, guid, subsystem, feature, type_, map_, json.dumps(payload)))


def bar(con, t, caster, spell, name="Poison Bolt", state="added", party=10):
    ev(con, t, None, "timeline", "entry", dict(state=state, source="cast_bar", caster_guid=caster, spell=spell, spell_name=name, party=party), map_=3004)


def kick(con, t, guid, cast_id, spell=1290147, victim=57):
    ev(con, t, guid, "rotation", "interrupt", dict(what="kick", victim_guid=victim, cast_id=cast_id, spell=spell))


def outcome(con, t, guid, result, spell=1290147, victim=57):
    ev(con, t, guid, "rotation", "interrupt_outcome", dict(victim_guid=victim, cast=0, spell=spell, result=result))


@pytest.fixture(scope="module")
def int_db(tmp_path_factory):
    """Pull 1 (100 s): Poison Bolt (1290147) cast bars (three casts: A, B, C): A at +1 s (two bots see it: one cast), kicked by Botty (interrupted) and,
    doubled, by Hume at the same cast_id; B at +10 s, kicked by Botty at once, interrupted; C at +20 s, no kick; D at +30 s,
    a kick on a caster that is not casting (wasted). Rows outside the pull are not counted. Orders: one issued, refused
    (cooldown), reassigned at attempt 2 and landed."""
    path = tmp_path_factory.mktemp("int") / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA + ENCOUNTER_SCHEMA)
    con.execute("PRAGMA user_version = 5")
    con.execute("INSERT INTO run VALUES (1, ?, 'abc123', NULL)", (T0,))
    con.execute("INSERT INTO encounter VALUES (1, 1, 3004, 17, 17, 3470, 'Nek''zali', 0, 2, ?, ?, 'kill')", (E0, E0 + 100_000))
    con.executemany("INSERT INTO encounter_player VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, 100000, ?, ?)", [
        (1, "Botty", 7, 263, "dps", 1, "enhancement", 300.5, 80_000, 1),
        (2, "Hume", 5, 257, "healer", 0, "", 310.0, 50_000, 0)])
    ev(con, E0 - 9_000, None, "run", "enter", dict(instance_id=17, group="Party-0-00000000000A", what="entrance"), subsystem="Bot")
    ev(con, E0 - 9_000, None, "run", "enter", dict(instance_id=18, group="Party-0-00000000000B", what="entrance"), subsystem="Bot")
    bar(con, E0 - 5_000, 90, 1290147)                       # before the pull: not counted
    bar(con, E0 + 1_000, 91, 1290147, party=11)             # another party's cast of the same map: not counted
    bar(con, E0 + 1_000, 57, 1290147)
    bar(con, E0 + 1_100, 57, 1290147)                       # the same cast seen by a second bot
    kick(con, E0 + 2_000, 1, 500)
    kick(con, E0 + 2_100, 2, 500)                           # doubled: two kicks at cast_id 500
    outcome(con, E0 + 2_010, 1, "interrupted")
    outcome(con, E0 + 2_110, 2, "not-casting")
    bar(con, E0 + 10_000, 58, 1290147)
    kick(con, E0 + 10_500, 1, 501, victim=58)
    outcome(con, E0 + 10_510, 1, "interrupted", victim=58)
    bar(con, E0 + 20_000, 59, 1290147)
    bar(con, E0 + 30_000, 60, 1290138, "Rending Slash")
    kick(con, E0 + 30_500, 2, 502, spell=1290138, victim=60)
    outcome(con, E0 + 30_501, 2, "not-interruptible", spell=0, victim=60)   # an outcome that names no spell takes the kick's
    kick(con, E0 + 40_500, 1, 503, spell=1290200, victim=61)               # a kick's two interrupt effects: the second outcome is not a wasted kick
    outcome(con, E0 + 40_510, 1, "interrupted", spell=1290200, victim=61)
    outcome(con, E0 + 40_770, 1, "not-casting", spell=0, victim=61)
    kick(con, E0 + 200_000, 1, 9)                           # after the pull: not counted
    con.commit()
    con.close()
    return str(path)


@pytest.fixture(scope="module")
def int_orders_db(int_db, tmp_path_factory):
    path = tmp_path_factory.mktemp("intord") / "bots-events.sqlite"
    shutil.copy(int_db, path)
    con = sqlite3.connect(path)
    for t, state, extra in ((2_000, "issued", dict(attempt=0)), (2_050, "fired", {}), (2_900, "landed", {}),
                            (10_000, "issued", dict(attempt=0)), (10_100, "refused", dict(reason="cooldown")),
                            (10_200, "issued", dict(attempt=1, replaces=2)), (10_600, "expired", {}),
                            (20_000, "issued", dict(attempt=0)), (20_500, "missed", {})):
        ev(con, E0 + t, None, "controller", "order", dict(kind="kick", bot="Botty", state=state, spell=1290147, order_id=1, **extra), subsystem="Group")
    for t, state in ((2_000, "issued"), (2_900, "landed")):      # another party's orders in the same map: not counted
        ev(con, E0 + t, None, "controller", "order", dict(kind="kick", bot="Stranger", state=state, spell=1290147, order_id=9, attempt=0), subsystem="Group")
    con.commit()
    con.close()
    return str(path)


def int_rows(db, env, *args):
    rep = json.loads(erun(db, env, "encounter", "1", "--json", *args).stdout)
    return {r["spell"]: r for r in rep["interrupts"]["spells"]}, rep


def test_interrupts_table_counts(int_db, env):
    spells, rep = int_rows(int_db, env)
    bolt = spells[1290147]
    assert (bolt["begun"], bolt["interrupted"], bolt["kicks"], bolt["doubled"]) == (3, 2, 3, 1)
    assert bolt["interrupted_fraction"] == 2 / 3 and bolt["kicks_per_interrupted"] == 1.5
    echo = spells[1290200]
    assert (echo["kicks"], echo["interrupted"], echo["wasted"]) == (1, 1, 0) and 0 not in spells   # the echoed outcome is not wasted
    assert bolt["wasted"] == 1
    assert bolt["kickers"] == {"Botty (Shaman-Enhancement)": 2, "Hume (Priest-Holy)": 1}
    slash = spells[1290138]
    assert (slash["begun"], slash["kicks"], slash["wasted"], slash["interrupted"]) == (1, 1, 1, 0)
    assert not rep["interrupts"]["orders_logged"] and bolt["orders"] is None


def test_interrupts_table_text_without_orders(int_db, env):
    out = erun(int_db, env, "encounter", "1").stdout
    assert "Interrupts: per enemy spell" in out and "Poison Bolt" in out and "Botty (Shaman-Enhancement) 2" in out
    assert "no Group.controller.order rows" in out


def test_interrupts_orders(int_orders_db, env):
    spells, rep = int_rows(int_orders_db, env)
    o = spells[1290147]["orders"]
    assert rep["interrupts"]["orders_logged"]
    assert (o["issued"], o["refused"], o["expired"], o["reassigned"], o["landed"], o["missed"]) == (4, {"cooldown": 1}, 1, 1, 1, 1)
    out = erun(int_orders_db, env, "encounter", "1").stdout
    assert "Controller orders per spell" in out and "cooldown 1" in out


def test_interrupts_with_reference_rates(int_db, env, tmp_path):
    ref = tmp_path / "3470-test.json"
    ref.write_text(json.dumps({**REF_DOC, "keystone": 2, "interrupts": dict(
        runs=5, by_spec={"Rogue-Subtlety": 2}, kick_casts_not_landed_fraction=None, not_landed_note="no kick cast",
        spells={"1290147": dict(name="Poison Bolt", begun=14, interrupted=9, interrupted_fraction=9 / 14, kicks_per_interrupted=1.0)})}))
    cenv = {**env}
    rep = json.loads(erun(int_db, cenv, "encounter", "1", "--json", "--ref", str(ref)).stdout)
    row = next(r for r in rep["ref"]["interrupts"]["rows"] if r["spell"] == 1290147)
    assert (row["fraction"], row["ref_fraction"], row["kpi"], row["ref_kpi"]) == (2 / 3, 9 / 14, 1.5, 1.0)
    out = erun(int_db, cenv, "encounter", "1", "--ref", str(ref)).stdout
    assert "Interrupts against the reference" in out and "Mythic+ keystone 2" in out and "compare the rates, not the counts: the bots run Normal" in out


def test_interrupts_compare(int_db, int_orders_db, env):
    rep = json.loads(erun(int_db, env, "encounter", f"1,{int_orders_db}:1", "--compare", "--json").stdout)
    row = next(r for r in rep["interrupts"] if r["spell"] == 1290147)
    assert (row["begun0"], row["interrupted0"], row["kicks1"], row["doubled1"], row["fraction1"]) == (3, 2, 3, 1, 0.67)
    assert "Interrupts per enemy spell" in erun(int_db, env, "encounter", f"1,{int_orders_db}:1", "--compare").stdout


def test_ref_spawns_per_kill_and_per_minute(ref_db, ref_env):
    env, ref_file = ref_env
    doc = json.loads(Path(ref_file).read_text())
    doc["spawns"] = [dict(entry=9001, name="Nek'zali the Soulcoiler", instance_count=1, group_count=1),
                     dict(entry=9003, name="Restless Amani", instance_count=4, group_count=1),
                     dict(entry=9005, name="Spirit", instance_count=2, group_count=1)]
    Path(ref_file).write_text(json.dumps(doc))
    r = ref_report_of(ref_db, ref_env)
    rows = {x["entry"]: x for x in r["spawns"]}
    # ours 100 s, the reference 200 s: one Restless Amani against four is 0.6 against 1.2 a minute, a ratio of 0.5
    amani = rows[9003]
    assert (amani["units"], amani["ref_units"], amani["vs_ref_kill"]) == (1, 4, 0.25)
    assert (amani["per_min"], amani["ref_per_min"], amani["vs_ref"], amani["flag"]) == (0.6, 1.2, 0.5, "low")
    assert (rows[9001]["vs_ref"], rows[9001]["flag"]) == (2.0, "high")
    assert (rows[9005]["units"], rows[9005]["flag"]) == (0, "missing")
    assert (rows[9002]["ref_units"], rows[9002]["flag"]) == (0, "high")
    out = erun(ref_db, env, "encounter", "1", "--ref", ref_file).stdout
    assert "Spawns: enemy NPC units per entry" in out and "Restless Amani" in out


def test_ref_without_spawns_says_so(ref_db, ref_env):
    assert ref_report_of(ref_db, ref_env)["spawns"] is None
    env, ref_file = ref_env
    assert "the reference file has no `spawns`" in erun(ref_db, env, "encounter", "1", "--ref", ref_file).stdout


def test_ref_lookup_by_report_and_fight(tel, tmp_path, monkeypatch):
    # a stored reference by `code#fight`; the default when no selector; a file path still wins
    ref_dir = tmp_path / "docs" / "reference" / "wcl"
    ref_dir.mkdir(parents=True)
    for stem, code, fid in (("3470-raid-finder-x", "AAA", 22), ("3470-raid-finder-x-BBB-47", "BBB", 47)):
        (ref_dir / f"{stem}.json").write_text(json.dumps(dict(report=code, fight=fid, duration_s=100.0)))
    monkeypatch.setattr(tel, "HERE", tmp_path / "tools" / "telemetry")
    assert tel.find_reference(3470, 17, "")[1]["report"] == "AAA"
    assert tel.find_reference(3470, 17, "BBB#47")[1]["report"] == "BBB"
    assert tel.find_reference(3470, "raid-finder", str(ref_dir / "3470-raid-finder-x.json"))[1]["report"] == "AAA"
    with pytest.raises(tel.Fail, match="CCC#1"):
        tel.find_reference(3470, 17, "CCC#1")


# ---------------------------------------------------------------- --ref: the players that queued off their spec's role

def casting(player, casts):
    return dict(player, cast_counts={str(sid): dict(name=name, n=n) for sid, (name, n) in casts.items()})


def off_role_db(tmp_path, column):
    """Encounter 1 of 3470: Botty (Enhancement, queued damage), Hume (Holy, queued healer) and Tanky (Protection warrior, queued
    damage); `column` names the encounter_player column that holds the queued role, or None for a table that has none."""
    path = tmp_path / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA + ENCOUNTER_SCHEMA +
                      "CREATE TABLE encounter_note (encounter INTEGER, t_ms INTEGER, key TEXT, value REAL, text TEXT);")
    con.execute("PRAGMA user_version = 5")
    con.execute("INSERT INTO run VALUES (1, ?, 'abc123', NULL)", (T0,))
    con.execute("INSERT INTO encounter VALUES (1, 1, 3004, 17, 17, 3470, 'Nek''zali the Soulcoiler', 0, 3, ?, ?, 'kill')",
                (E0, E0 + 100_000))
    con.executemany("INSERT INTO encounter_player VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, 100000, ?, ?)", [
        (1, "Botty", 7, 263, "dps", 1, "", 300.0, 80_000, 0),
        (2, "Hume", 5, 257, "healer", 1, "", 300.0, 80_000, 0),
        (3, "Tanky", 1, 73, "tank", 1, "", 300.0, 80_000, 0)])
    if column:
        con.execute(f"ALTER TABLE encounter_player ADD COLUMN {column} TEXT")
        con.executemany(f"UPDATE encounter_player SET {column} = ? WHERE guid = ?", [("dps", 1), ("healer", 2), ("damage", 3)])
    con.executemany("INSERT INTO encounter_spell VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        sp(1, 1, 0, 100, "damage", 1_000_000, hits=20), sp(1, 2, 0, 400, "heal", 500_000, hits=30),
        sp(1, 3, 0, 100, "damage", 200_000, hits=20)])
    con.commit()
    con.close()
    return str(path)


def off_role_ref(tmp_path):
    taunt = (355, ("Taunt", 4))
    players = [casting(ref_player("Warrior-Protection 1", "Warrior-Protection", 300, 2000, 100, 6000), dict([taunt, (1, ("Melee", 50))])),
               casting(ref_player("Warrior-Protection 2", "Warrior-Protection", 300, 2200, 100, 7000), dict([taunt, (1, ("Melee", 60))])),
               casting(ref_player("Warrior-Protection 3", "Warrior-Protection", 300, 3000, 100, 3000), {1: ("Melee", 90)})]
    players += [casting(ref_player("Priest-Holy %d" % i, "Priest-Holy", 300, 500, 4000, 2000), {2: ("Heal", 80)}) for i in range(5)]
    players += [casting(ref_player("Mage-Arcane %d" % i, "Mage-Arcane", 300, 9000, 0, 1500), {3: ("Blast", 100)}) for i in range(12)]
    ref = tmp_path / "3470-off.json"
    ref.write_text(json.dumps(dict(REF_DOC, table_duration_s=200.0, players=players)))
    return str(ref)


@pytest.mark.parametrize("column", ["queued_role", "lfg_role"])
def test_ref_off_role_players_are_compared_apart(tmp_path, env, tel, column):
    if tel.finder_seats(REF_DOC) is None:
        pytest.skip("client DB2 files (data/dbc/enUS) not found")
    db, ref = off_role_db(tmp_path, column), off_role_ref(tmp_path)
    p = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", ref).stdout)
    roles = {r["role"]: r for r in p["ref"]["players"]["roles"]}
    # the wing seats 2 tanks, 5 healers, 18 damage: the warrior with no taunt and the fewest casts is the reference's off-role
    # player, and Tanky is ours; neither is in the tank row or the Protection spec row
    assert (roles["tank"]["n"], roles["tank"]["ref_n"]) == (0, 2)
    assert (roles["off-role"]["n"], roles["off-role"]["ref_n"]) == (1, 1)
    assert (roles["off-role"]["dps"], roles["off-role"]["ref_dps"]) == (2.0, 3.0)
    assert (roles["dps"]["n"], roles["dps"]["ref_n"]) == (1, 12)
    specs = {(r["spec"], r["role"]): r for r in p["ref"]["players"]["specs"]}
    assert (specs["Warrior-Protection", "tank"]["n"], specs["Warrior-Protection", "tank"]["ref_n"]) == (0, 2)
    assert (specs["Warrior-Protection", "off-role (dps)"]["n"], specs["Warrior-Protection", "off-role (dps)"]["ref_n"]) == (1, 1)
    assert "off-role" in erun(db, env, "encounter", "1", "--ref", ref).stdout


def test_ref_without_a_queued_role_column_uses_the_spec_role(tmp_path, env, tel):
    if tel.finder_seats(REF_DOC) is None:
        pytest.skip("client DB2 files (data/dbc/enUS) not found")
    p = json.loads(erun(off_role_db(tmp_path, None), env, "encounter", "1", "--json", "--ref", off_role_ref(tmp_path)).stdout)
    roles = {r["role"]: r for r in p["ref"]["players"]["roles"]}
    assert (roles["tank"]["n"], roles["tank"]["ref_n"]) == (1, 2)          # Tanky is a tank: the reference's alone is apart
    assert (roles["off-role"]["n"], roles["off-role"]["ref_n"]) == (0, 1)


def test_ref_off_role_player_whose_spec_has_no_on_role_player_does_not_crash(tmp_path, env, tel):
    if tel.finder_seats(REF_DOC) is None:
        pytest.skip("client DB2 files (data/dbc/enUS) not found")
    db = off_role_db(tmp_path, "queued_role")
    con = sqlite3.connect(db)
    con.execute("INSERT INTO encounter_spell VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", sp(1, 3, 0, 355, "cast", hits=4))
    con.commit()
    con.close()
    # no Protection warrior in the reference: the spec is only ever off-role
    players = [casting(ref_player("Priest-Holy %d" % i, "Priest-Holy", 300, 500, 4000, 2000), {2: ("Heal", 80)}) for i in range(5)]
    players += [casting(ref_player("Mage-Arcane %d" % i, "Mage-Arcane", 300, 9000, 0, 1500), {3: ("Blast", 100)}) for i in range(12)]
    ref = tmp_path / "3470-nowarrior.json"
    ref.write_text(json.dumps(dict(REF_DOC, table_duration_s=200.0, players=players)))
    p = json.loads(erun(db, env, "encounter", "1", "--json", "--ref", str(ref)).stdout)
    assert {r["role"] for r in p["ref"]["players"]["roles"]} >= {"off-role"}
    assert "Warrior-Protection" not in {c["spec"] for c in p["ref"]["players"]["cooldowns"]}


def test_stages_without_a_runnable_wcl_ref_fails_with_a_message(stage_db, stage_env, tmp_path):
    env, ref = stage_env
    r = erun(stage_db, {**env, "TELEMETRY_WCL_REF": str(tmp_path / "missing-wcl-ref")}, "encounter", "1", "--ref", ref,
             "--stages", rc=2)
    assert "not an executable file" in r.stderr and "Traceback" not in r.stderr


# ---------------------------------------------------------------- damage by target per phase, enemy unit lifetimes

PH_REF = dict(
    REF_DOC, spawns=[], phases=[dict(id=1, t_s=0.0), dict(id=2, t_s=40.0)],
    damage_done=dict(REF_DOC["damage_done"], phases=[
        dict(phase=1, start_s=0.0, end_s=40.0, amount=500_000, targets=[
            dict(entry=9001, name="Nek'zali the Soulcoiler", amount=400_000, per_s=10_000.0),
            dict(entry=9002, name="Echo of Jawae", amount=100_000, per_s=2_500.0)]),
        dict(phase=2, start_s=40.0, end_s=200.0, amount=700_000, targets=[
            dict(entry=9001, name="Nek'zali the Soulcoiler", amount=600_000, per_s=3_750.0),
            dict(entry=9002, name="Echo of Jawae", amount=100_000, per_s=625.0)])]),
    adds=[dict(entry=9002, name="Echo of Jawae", n=2, alive_at_kill=1, median_lifetime_s=20.0, units=[
        dict(instance=1, first_s=10.0, death_s=30.0, lifetime_s=20.0, alive=False),
        dict(instance=2, first_s=60.0, death_s=None, lifetime_s=140.0, alive=True)])])


def hit(con, n, t_s, entry, guid, amount, killed=False, enc_start=E0 + 1_000_000):
    con.execute("INSERT INTO event VALUES (?, 1, ?, 1, 'Combat', 'damage', 'done', 'bot', NULL, NULL, NULL, NULL, NULL, ?, NULL, NULL)",
                (n, enc_start + int(t_s * 1000), json.dumps(dict(spell=100, target="x", target_guid=guid, target_entry=entry,
                                                                 amount=amount, kind="spell", killed=killed))))


@pytest.fixture(scope="module")
def phase_db(tmp_path_factory):
    """Encounter 1: a 100 s kill with stage notes at 0 and 50 s. Botty's hits: the boss 300000 at 10 s, 100000 at 60 s and
    300000 at 90 s (killed); Echo of Jawae unit A 50000 at 20 s and 40000 at 30 s (killed), unit B 10000 at 55 s (alive at the
    end). A hit of another bot (guid 9) is another party's. Encounter 2: the same hits with no stage notes."""
    path = tmp_path_factory.mktemp("phase") / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA + ENCOUNTER_SCHEMA +
                      "CREATE TABLE encounter_note (encounter INTEGER, t_ms INTEGER, key TEXT, value REAL, text TEXT);")
    con.execute("PRAGMA user_version = 5")
    con.execute("INSERT INTO run VALUES (1, ?, 'abc123', NULL)", (T0,))
    n = 0
    for i in (1, 2):
        start = E0 + i * 1_000_000
        con.execute("INSERT INTO encounter VALUES (?, 1, 3004, 17, 17, 3470, ?, 0, 2, ?, ?, 'kill')",
                    (i, "Nek'zali the Soulcoiler", start, start + 100_000))
        con.execute("INSERT INTO encounter_player VALUES (?, 1, 'Botty', 7, 263, 'dps', 1, 'enhancement', 300.5, 100000, 80000, 0)", (i,))
        con.executemany("INSERT INTO encounter_target VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            (i, 77, 9001, "Nek'zali the Soulcoiler", 1_000_000, 1_000_000, 0, 700_000, 700_000, 1),
            (i, 78, 9002, "Echo of Jawae", 200_000, 200_000, 100_000, 100_000, 100_000, 1)])
        for t, entry, guid, amount, killed in ((10, 9001, "B", 300_000, False), (20, 9002, "A", 50_000, False),
                                               (30, 9002, "A", 40_000, True), (55, 9002, "C", 10_000, False),
                                               (60, 9001, "B", 100_000, False), (90, 9001, "B", 300_000, True)):
            n += 1
            hit(con, n, t, entry, guid, amount, killed, start)
        n += 1
        hit(con, n, 15, 9001, "B", 999_999, False, start)
        con.execute("UPDATE event SET guid = 9 WHERE id = ?", (n,))
    con.executemany("INSERT INTO encounter_note VALUES (1, ?, 'stage', 0, ?)", [
        (0, "pull -> Stage One at 100.0% health"), (50_000, "Stage One -> Stage Two at 40.0% health")])
    con.commit()
    con.close()
    return str(path)


def phase_ref(ref_env, tmp_path, doc=PH_REF):
    env, _ = ref_env
    p = tmp_path / "3470-ph.json"
    p.write_text(json.dumps(doc))
    return env, str(p)


def test_pull_damage_by_phase_from_stage_notes(phase_db, env):
    r = ereport(phase_db, env)
    pd = r["phase_damage"]
    assert pd["source"] == "stage notes"
    assert [(p["label"], p["start_s"], p["end_s"], p["amount"]) for p in pd["phases"]] == [
        ("Stage One", 0.0, 50.0, 390_000), ("Stage Two", 50.0, 100.0, 410_000)]
    p1 = {t["entry"]: t["amount"] for t in pd["phases"][0]["targets"]}
    assert p1 == {9001: 300_000, 9002: 90_000}        # another party's 999999 hit is not ours
    p2 = {t["entry"]: t["amount"] for t in pd["phases"][1]["targets"]}
    assert p2 == {9001: 400_000, 9002: 10_000}


def test_enemy_units_first_damage_death_and_alive(phase_db, env):
    units = {u["entry"]: u for u in ereport(phase_db, env)["units"]}
    echo = units[9002]
    assert (echo["n"], echo["alive_at_kill"], echo["median_lifetime_s"]) == (2, 1, 10.0)
    a, c = echo["units"]
    assert (a["first_s"], a["death_s"], a["lifetime_s"], a["alive"]) == (20.0, 30.0, 10.0, False)
    assert (c["first_s"], c["death_s"], c["alive"], c["lifetime_s"]) == (55.0, None, True, 45.0)   # alive: runs to the pull's end
    boss = units[9001]
    assert (boss["n"], boss["median_lifetime_s"]) == (1, 80.0)


def test_phase_and_unit_text_without_ref(phase_db, env):
    out = erun(phase_db, env, "encounter", "1").stdout
    assert "Damage by target per phase (players' damage_done rows); phase source: stage notes" in out
    assert "Enemy units: first damage taken, death and lifetime" in out
    assert "alive" in out


def test_phase_and_unit_ratios_against_the_reference(phase_db, ref_env, tmp_path):
    env, ref = phase_ref(ref_env, tmp_path)
    r = json.loads(erun(phase_db, env, "encounter", "1", "--json", "--ref", ref).stdout)["ref"]
    rows = {(x["phase"], x["entry"]): x for x in r["phase_damage_vs_ref"]}
    assert (rows[(1, 9001)]["m"], rows[(1, 9001)]["ref_m"], rows[(1, 9001)]["vs_ref"]) == (0.3, 0.4, 0.75)
    assert rows[(1, 9001)]["flag"] == "ok"
    assert (rows[(1, 9002)]["vs_ref"], rows[(1, 9002)]["flag"]) == (0.9, "ok")
    assert rows[(2, 9001)]["vs_ref"] == pytest.approx(400 / 600) and rows[(2, 9001)]["flag"] == "low"
    assert rows[(2, 9002)]["flag"] == "low"                  # 10000 against 100000
    adds = {x["entry"]: x for x in r["adds_vs_ref"]}
    e = adds[9002]
    assert (e["units"], e["ref_units"], e["alive"], e["ref_alive"], e["median_s"], e["ref_median_s"], e["vs_ref"], e["flag"]) == (
        2, 2, 1, 1, 10.0, 20.0, 0.5, "low")
    assert adds[9001]["flag"] == "n/a"                       # the reference has no unit rows of the boss
    text = erun(phase_db, env, "encounter", "1", "--ref", ref).stdout
    assert "Damage by target per phase against the reference (phases pair by position; ours cut by stage notes" in text
    assert "Enemy unit lifetimes against the reference" in text and "Reference enemy units" in text


def test_phases_fall_back_to_boss_health_bands(phase_db, ref_env, tmp_path):
    # no stage notes in encounter 2: the reference's boss took 400000 of 1000000 in phase 1 = 40%; our boss damage (700000) reaches
    # 40% = 280000 with the 10 s hit of 300000, so phase 2 starts at 10 s
    env, ref = phase_ref(ref_env, tmp_path)
    r = json.loads(erun(phase_db, env, "encounter", "2", "--json", "--ref", ref).stdout)["ref"]
    pd = r["phase_damage"]
    assert pd["source"] == "boss health bands"
    assert [(p["start_s"], p["end_s"]) for p in pd["phases"]] == [(0.0, 10.0), (10.0, 100.0)]
    assert r["phase_damage_vs_ref"] is not None
    without = json.loads(erun(phase_db, env, "encounter", "2", "--json").stdout)["phase_damage"]
    assert without["source"] == "none" and len(without["phases"]) == 1


def test_reference_without_phase_or_unit_fields_says_so(phase_db, ref_env):
    r = ref_report_of(phase_db, ref_env)
    assert r["phase_damage_vs_ref"] is None and r["adds_vs_ref"] is None
    env, ref = ref_env
    out = erun(phase_db, env, "encounter", "1", "--ref", ref).stdout
    assert "the reference file has no `damage_done.phases`" in out and "the reference file has no `adds`" in out


def test_ref_cast_times_use_the_reference_cast_starts(ref_db, ref_env, tmp_path):
    env, ref = ref_env
    doc = json.loads(Path(ref).read_text())
    # Bite: two bars begun (5 s and 15 s), one completed: our script lines (5 s, 15 s) match the starts, not the completions
    for v in doc["casts"].values():
        v["start_t_s"] = list(v["t_s"])
    doc["casts"]["603"]["start_t_s"] = [5.0, 15.0]
    starts_ref = tmp_path / "3470-starts.json"
    starts_ref.write_text(json.dumps(doc))
    r = ref_report_of(ref_db, (env, str(starts_ref)))
    rows = {x["spell"]: x for x in r["cast_times"]["rows"]}
    assert (rows[603]["ref_n"], rows[603]["count_flag"], rows[603]["ref_times"]) == (2, "ok", [5.0, 15.0])
    assert r["cast_times"]["reference_times"] == "starts" and "cast starts" in r["cast_times_note"]
    # a reference without start_t_s: its completed casts, said so in the note
    old = ref_report_of(ref_db, ref_env)
    assert old["cast_times"]["reference_times"] == "completed" and "completed casts" in old["cast_times_note"]


def test_ref_cast_times_text_and_missing_log(ref_db, ref_env):
    env, ref = ref_env
    out = erun(ref_db, env, "encounter", "1", "--ref", ref).stdout
    sec = out.split("Boss cast timing against the reference")[1]
    assert "both sides cut at 100.0 s, the shorter kill" in sec
    assert "1002/1001" in sec and "  603 Bite: ours 5.0, 15.0; reference 5.0" in sec
    (Path(ref_db).parent / "Server.log").unlink()
    r = ref_report_of(ref_db, ref_env)
    assert r["cast_times"] is None and "no boss cast lines" in r["cast_times_note"]


# ---------------------------------------------------------------- stacks granted per source

VENOM_FAKE_WCL_REF = '''#!/usr/bin/env python3
import json, sys
ability = int(sys.argv[sys.argv.index("--ability") + 1])
def ev(t, kind, tgt, ab, **kw):
    return dict(t_s=t, type=kind, source="Vexhul", target=tgt, ability=ab, ability_name="x", **kw)
W, M = "Warrior-Arms#1", "Mage-Frost#2"
EVENTS = {
    # Warrior: Venomous Emergence's stack at 10 s (a cast), the splash's second at 20 s; Mage: a stack no source event matches
    1290336: [ev(10.0, "cast", W, 1290336), ev(10.0, "applydebuff", W, 1290336),
              ev(20.0, "applydebuffstack", W, 1290336, stack=2), ev(30.0, "applydebuff", M, 1290336),
              ev(60.0, "removedebuff", W, 1290336), ev(90.0, "applydebuffstack", M, 1290336, stack=2)],
    1308122: [ev(10.02, "damage", W, 1308122, amount=5000)],
    1289994: [ev(20.0, "damage", W, 1289994, amount=5000)],
    1293295: [ev(90.0, "damage", M, 1293295, amount=5000)],
    1290480: [ev(15.0, "damage", W, 1290480, amount=150_000, absorbed=50_000), ev(25.0, "damage", W, 1290480, amount=400_000),
              ev(35.0, "damage", M, 1290480, amount=200_000)],
}
print("points used: 0 (cached)", file=sys.stderr)
print(json.dumps(dict(kills=[dict(events=EVENTS.get(ability, []))])))
'''
VENOM_DOC = dict(REF_DOC, encounter_id=3421, duration_s=200.0, damage_taken=dict(REF_DOC["damage_taken"], by_spell={
    **REF_DOC["damage_taken"]["by_spell"], "1290480": ref_ability("Eternal Venom", 800_000, 3, 2, source="Vexhul")}),
    casts={"1290336": dict(name=None, n=1, t_s=[10.0])})


@pytest.fixture(scope="module")
def venom_db(tmp_path_factory):
    """Encounter 1 (3421, instance 17): a 100 s kill; Botcg (guid 1) and Humecg (2). Eternal Venom grant lines: Botcg Venomous
    Emergence (1 stack) at 10 s and the Caustic Deluge splash (2 stacks, no cast) at 20 s; Humecg Caustic Globule at 30 s, then
    Venomous Emergence at 50 s to 1 stack (the earlier stack was lost). Ticks of 1290480: Botcg 15 s 100000, 25 s 200000;
    Humecg 35 s 100000, 55 s 100000."""
    path = tmp_path_factory.mktemp("venom") / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA + ENCOUNTER_SCHEMA +
                      "CREATE TABLE encounter_note (encounter INTEGER, t_ms INTEGER, key TEXT, value REAL, text TEXT);")
    con.execute("PRAGMA user_version = 5")
    con.execute("INSERT INTO run VALUES (1, ?, 'abc123', NULL)", (T0,))
    con.execute("INSERT INTO encounter VALUES (1, 1, 3004, 17, 17, 3421, 'The Twin Fangs', 0, 2, ?, ?, 'kill')", (E0, E0 + 100_000))
    con.executemany("INSERT INTO encounter_player VALUES (1, ?, ?, 1, 73, 'tank', 1, '', 300.0, 100000, 90000, 0)",
                    [(1, "Botcg"), (2, "Humecg")])
    for g, n in ((1, "Botcg"), (2, "Humecg")):
        con.execute("INSERT INTO bot VALUES (?, ?, 1, 1)", (g, n))
    for sec, guid, amount, absorbed in ((15, 1, 60_000, 40_000), (25, 1, 200_000, 0), (35, 2, 100_000, 0), (55, 2, 100_000, 0)):
        con.execute("INSERT INTO event (run_id, t, guid, subsystem, feature, type, by, payload) VALUES (1, ?, ?, 'Combat', "
                    "'damage', 'taken', 'bot', ?)", (E0 + sec * 1000, guid, json.dumps(
                        dict(source="Vexhul", source_entry=257367, spell=1290480, kind="spell", outcome="normal", damage=amount,
                             absorbed=absorbed))))
    con.commit()
    con.close()
    head = "BotEncounterReport: encounter 1 'The Twin Fangs' (DungeonEncounter 3421) map 3004 instance 17 difficulty 17"
    grant = lambda t, verb, who, sid, name, cls, n, inst=17: (
        f"INFO The Venomous Abyss: [3421 t={t}s i{inst}] Vexhul (257367) {verb} 1290336 Eternal Venom on {who} - source {sid} "
        f"{name}, {cls}, {n} stack(s)")
    (path.parent / "Server.log").write_text("\n".join([
        f"INFO {head} opened: 2 players",
        grant(10.0, "casts", "Botcg", 1308122, "Venomous Emergence", "unavoidable", 1),
        grant(20.0, "applies", "Botcg", 1289994, "Caustic Deluge", "avoidable", 2),
        grant(30.0, "casts", "Humecg", 1289201, "Caustic Globule", "unavoidable", 1),
        grant(50.0, "casts", "Humecg", 1308122, "Venomous Emergence", "unavoidable", 1),
        grant(12.0, "casts", "Botcg", 1289201, "Caustic Globule", "unavoidable", 5, inst=18),
        grant(14.0, "casts", "Botcg", 1293295, "Corrosive Spit", "avoidable", 6, inst=18),
        grant(16.0, "applies", "Botcg", 1290338, "Caustic Globule", "unavoidable", 7, inst=18),
        f"INFO {head} closed kill after 100.0 s: 2 players", ""]))
    return str(path)


@pytest.fixture
def venom_env(ref_env, tmp_path):
    env, _ = ref_env
    fake = tmp_path / "fake-wcl-ref"
    fake.write_text(VENOM_FAKE_WCL_REF)
    fake.chmod(0o755)
    ref = tmp_path / "3421-test.json"
    ref.write_text(json.dumps(VENOM_DOC))
    return {**env, "TELEMETRY_WCL_REF": str(fake)}, str(ref)


def test_stack_sources_split_grants_and_damage(venom_db, venom_env):
    r = ref_report_of(venom_db, venom_env)
    (a,) = r["stack_sources"]
    assert (a["aura"], a["name"], a["tick"], a["note"]) == (1290336, "Eternal Venom", 1290480, None)
    rows = {x["source"]: x for x in a["rows"]}
    # ours over 100 s, the reference over 200 s: Venomous Emergence 2 grants (1.2/min) against 1 (0.3/min)
    ve = rows[1308122]
    assert (ve["n"], ve["ref_n"], ve["casts"], ve["ref_casts"], ve["per_min"], ve["ref_per_min"], ve["vs_ref"], ve["flag"]) == (
        2, 1, 2, 1, 1.2, 0.3, 4.0, "high")
    splash = rows[1289994]
    assert (splash["n"], splash["ref_n"], splash["casts"], splash["avoidable"]) == (1, 1, 0, True)
    assert (rows[1289201]["n"], rows[1289201]["ref_n"], rows[1289201]["avoidable"]) == (1, 0, False)
    # the reference's Mage stack at 30 s has no source event within 60 ms; its second, at 90 s, is Corrosive Spit's, a source only
    # another pull of the log names (instance 18)
    assert (rows[None]["n"], rows[None]["ref_n"], rows[None]["name"]) == (0, 1, "no source event")
    spit = rows[1293295]
    assert (spit["n"], spit["ref_n"], spit["name"], spit["avoidable"], spit["ks"]) == (0, 1, "Corrosive Spit", True, 0.0)
    # ours: Botcg 15 s 100000 all Venomous Emergence, 25 s 200000 half each; Humecg 35 s 100000 Caustic Globule, 55 s 100000
    # Venomous Emergence (one stack: the earlier share is gone) -> VE 300000, CG 100000, splash 100000 = 5.0 k/s, 4.0 unavoidable
    # reference: 200000 VE, 400000 half VE half splash, 200000 no source -> VE 400000 = 2.0 k/s, every stack 4.0 k/s
    assert (ve["ks"], splash["ks"], rows[1289201]["ks"], ve["ref_ks"], splash["ref_ks"], rows[None]["ref_ks"]) == (
        3.0, 1.0, 1.0, 2.0, 1.0, 1.0)
    # the rupture of a globule nobody touched (1290338) is a source of another pull only: its row stays, at 0, unavoidable
    rupture = rows[1290338]
    assert (rupture["n"], rupture["ref_n"], rupture["name"], rupture["avoidable"], rupture["ks"], rupture["flag"]) == (
        0, 0, "Caustic Globule", False, 0.0, "ok")
    assert a["unavoidable"] == [1289201, 1290338, 1308122]
    assert (a["unavoidable_ks"], a["ref_unavoidable_ks"], a["unavoidable_vs"], a["unavoidable_flag"]) == (4.0, 2.0, 2.0, "high")
    assert (a["total_ks"], a["ref_total_ks"], a["total_vs"], a["total_flag"]) == (5.0, 4.0, 1.25, "ok")
    # the cast row counts the `casts` lines of this instance, not the splash's `applies` line
    ct = {x["spell"]: x for x in r["cast_times"]["rows"]}
    assert ct[1290336]["times"] == [10.0, 30.0, 50.0] and ct[1290336]["ref_n"] == 1


def test_stack_sources_text_and_without_grant_lines(venom_db, venom_env, ref_db, ref_env):
    env, ref = venom_env
    out = erun(venom_db, env, "encounter", "1", "--ref", ref).stdout
    sec = out.split("Stacks of 1290336 Eternal Venom granted per source against the reference")[1]
    assert "1290480 Eternal Venom from unavoidable stacks (1289201, 1290338, 1308122): 4.00 k/s against the reference 2.00 k/s: ratio 2.00 high" in sec
    assert "1290480 Eternal Venom from every stack: 5.00 k/s against the reference 4.00 k/s: ratio 1.25 ok" in sec
    assert "no source event" in sec and "unavoidable" in sec
    # a pull without grant lines has no section
    assert ref_report_of(ref_db, ref_env)["stack_sources"] is None
    assert "granted per source" not in erun(ref_db, ref_env[0], "encounter", "1", "--ref", ref_env[1]).stdout


def test_stack_sources_reference_side_failure_is_a_note(venom_db, venom_env, tmp_path):
    env, ref = venom_env
    bad = tmp_path / "bad-wcl-ref"
    bad.write_text("#!/bin/sh\necho 'not cached' >&2\nexit 2\n")
    bad.chmod(0o755)
    r = json.loads(erun(venom_db, {**env, "TELEMETRY_WCL_REF": str(bad)}, "encounter", "1", "--json", "--ref", ref).stdout)["ref"]
    (a,) = r["stack_sources"]
    assert "not cached" in a["note"] and a["unavoidable_flag"] == "n/a" and a["unavoidable_ks"] == 4.0
    assert {x["source"]: x["ref_n"] for x in a["rows"]} == {1308122: 0, 1289994: 0, 1289201: 0, 1293295: 0, 1290338: 0}


# ---------------------------------------------------------------- ours phases cut at the spell the reference's phase starts at

def load_telemetry():
    import importlib.util
    from importlib.machinery import SourceFileLoader
    spec = importlib.util.spec_from_loader("telemetry_mod", SourceFileLoader("telemetry_mod", str(CLI)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cut_bounds_at_casts():
    tel = load_telemetry()
    bounds = [("Stage One", 0.0, 38.0), ("Intermission", 38.0, 107.0), ("Stage Two", 107.0, 146.0)]
    casts = {1295196: {"t_s": [61.7, 90.0]}, 5: {"t_s": [1.0]}}
    nb, cut = tel.cut_bounds_at_casts(bounds, casts, {2: 1295196})
    # phase 2 starts at the first cast of the spell; phase 1 ends there; phase 3 is untouched
    assert nb == [("Stage One", 0.0, 61.7), ("Intermission", 61.7, 107.0), ("Stage Two", 107.0, 146.0)]
    assert cut == {2: (1295196, 61.7)}
    # no cast of the spell, or a cast outside the phase's span: the stage notes stand
    assert tel.cut_bounds_at_casts(bounds, {}, {2: 1295196}) == (bounds, {})
    assert tel.cut_bounds_at_casts(bounds, {1295196: {"t_s": [120.0]}}, {2: 1295196}) == (bounds, {})
    assert tel.cut_bounds_at_casts(bounds, None, {2: 1295196}) == (bounds, {})
    assert 3470 in tel.REF_PHASE_SPELLS and tel.REF_PHASE_SPELLS[3470] == {2: 1295196}


def test_ref_phase_two_cut_at_the_reference_spell(ref_db, ref_env, tmp_path):
    env, ref = ref_env
    d = tmp_path / "cut"
    d.mkdir()
    shutil.copy(ref_db, d / "bots-events.sqlite")
    head = "BotEncounterReport: encounter 1 'Nek'zali the Soulcoiler' (DungeonEncounter 3470) map 3004 instance 17 difficulty 17"
    (d / "Server.log").write_text("\n".join([
        f"INFO {head} opened: 2 players",
        "INFO The Venomous Abyss: [3470 t=30.0s i17] Boss (9001) casts 1295196 Tether of Awakening on Botty",
        f"INFO {head} closed kill after 100.0 s: 2 players", ""]))
    r = json.loads(erun(str(d / "bots-events.sqlite"), env, "encounter", "1", "--json", "--ref", ref).stdout)["ref"]
    # the stage note says phase 2 at 45 s; the first Tether of Awakening cast is at 30 s
    assert [(p["start_s"], p["end_s"]) for p in r["phase_damage"]["phases"]] == [(0.0, 30.0), (30.0, 100.0)]
    assert "the first cast of 1295196" in r["phase_damage"]["source"]
    assert [(p["ref_t_s"], p["t_s"]) for p in r["phases"]] == [(0.0, 0.0), (40.0, 30.0)]


# ---------------------------------------------------------------- wait

WAIT_ENC = (
    "CREATE TABLE encounter (id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, map INTEGER, instance_id INTEGER, difficulty INTEGER, "
    "encounter_id INTEGER, name TEXT, lfg_dungeon INTEGER, group_size INTEGER, opened_ms INTEGER, ended_ms INTEGER, result TEXT);")


def wait_db(tmp_path, runs_end=(), encounters=()):
    path = tmp_path / "bots-events.sqlite"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA + WAIT_ENC)
    con.execute("INSERT INTO run VALUES (1, ?, 'abc', NULL)", (T0,))
    for t, ended_by in runs_end:
        con.execute("INSERT INTO event (run_id, t, subsystem, feature, type, by, payload) VALUES (1, ?, 'Group', 'run', 'end', 'framework', ?)",
                    (t, json.dumps({"ended_by": ended_by, "done": 1, "total": 1, "pulls": 3, "seconds": 90})))
    for i, (eid, opened, ended, result) in enumerate(encounters, 1):
        con.execute("INSERT INTO encounter VALUES (?, 1, 0, 0, 1, ?, 'Boss', 0, 5, ?, ?, ?)", (i, eid, opened, ended, result))
    con.commit()
    con.close()
    return str(path)


def test_wait_kill_ignores_rows_before_since(tmp_path):
    db = wait_db(tmp_path, encounters=[(100, T0, T0 + 5000, "kill"), (100, T0 + 20000, T0 + 40000, "wipe"),
                                       (100, T0 + 50000, T0 + 90000, "kill"), (200, T0 + 50000, T0 + 95000, "kill")])
    since = "2027-01-15T08:00:30Z"  # T0 + 30 s (T0 = 2027-01-15T08:00:00Z)
    r = json.loads(run(db, "wait", "kill", "100", "--since", since, "--timeout", "3", "--json").stdout)
    assert r["t_ms"] == T0 + 90000 and r["encounter_id"] == 100 and r["ended_by"] == "kill" and r["t_utc"].endswith("08:01:30.000Z")
    p = run(db, "wait", "pull", "100", "--since", since, "--timeout", "3")
    assert "UTC /" in p.stdout and "pull" in p.stdout and "08:00:50.000" in p.stdout


def test_wait_timeout_exits_1(tmp_path):
    db = wait_db(tmp_path, encounters=[(100, 1000, 5000, "kill")])
    p = run(db, "wait", "kill", "100", "--timeout", "1", rc=1)  # default --since is now: the old row does not match
    assert "timeout" in p.stderr


def test_wait_run_end_matches_finished_and_finder_complete(tmp_path):
    db = wait_db(tmp_path, runs_end=[(T0 + 1000, "no_human"), (T0 + 2000, "wipe_policy"), (T0 + 3000, "finder_complete")])
    r = json.loads(run(db, "wait", "run-end", "--since", "boot", "--timeout", "3", "--json").stdout)
    assert r["t_ms"] == T0 + 3000 and r["ended_by"] == "finder_complete" and r["done"] == 1
    sub = tmp_path / "b"
    sub.mkdir()
    db = wait_db(sub, runs_end=[(T0 + 1000, "finished")])
    r = json.loads(run(db, "wait", "run-end", "--since", "boot", "--timeout", "3", "--json").stdout)
    assert r["ended_by"] == "finished" and "PST" in run(db, "wait", "run-end", "--since", "boot").stdout


def test_wait_usage_errors_exit_2(tmp_path):
    db = wait_db(tmp_path)
    run(db, "wait", "kill", rc=2)
    run(db, "wait", "run-end", "5", rc=2)
    run(db, "wait", "hunt-end", "5", rc=2)
    run(db, "wait", "turn-in", rc=2)
    run(db, "wait", "run-end", "--since", "yesterday-ish", rc=2)
    run("no-such-slice-xyz", "wait", "run-end", rc=2)
