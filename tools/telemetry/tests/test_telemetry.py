"""Offline fixture test for tools/telemetry/telemetry: a hand-built event-log file (the schema-3 tables, copied
from a slice's file) with one bot whose derived values are worked out by hand in the comments. No docker.

Run: uv run --quiet --with pytest python -m pytest -q -p no:cacheprovider tools/telemetry/tests
"""
import json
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
