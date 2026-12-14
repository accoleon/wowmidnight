"""Offline fixtures for tools/dps-model/dps-model: tiny hand-built bots-events.sqlite files whose damage is a
known linear function of item level, so the fit, the leave-one-pull-out check and the dedupe are worked out by
hand. Run: tools/dps-model/tests/selftest.sh"""
import json
import shutil
import sqlite3
import subprocess
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "dps-model"

SCHEMA = """
CREATE TABLE run (run_id INTEGER PRIMARY KEY, started_ms INTEGER, build TEXT, label TEXT);
CREATE TABLE event (id INTEGER PRIMARY KEY, run_id INTEGER, t INTEGER, guid INTEGER, subsystem TEXT, feature TEXT,
  type TEXT, by TEXT, map INTEGER, x REAL, y REAL, z REAL, level INTEGER, payload TEXT, attempt_id INTEGER, trip_id INTEGER);
CREATE TABLE encounter (id INTEGER PRIMARY KEY, run_id INTEGER, map INTEGER, instance_id INTEGER, difficulty INTEGER,
  encounter_id INTEGER, name TEXT, lfg_dungeon INTEGER, group_size INTEGER, opened_ms INTEGER, ended_ms INTEGER, result TEXT);
CREATE TABLE encounter_player (encounter INTEGER, guid INTEGER, name TEXT, class INTEGER, spec INTEGER, role TEXT,
  is_bot INTEGER, strategy TEXT, item_level REAL, present_ms INTEGER, active_ms INTEGER, deaths INTEGER);
CREATE TABLE encounter_target (encounter INTEGER, target_guid INTEGER, entry INTEGER, name TEXT, max_health INTEGER,
  health_start INTEGER, health_end INTEGER, damage_all INTEGER, damage_players INTEGER, healed INTEGER, killed INTEGER);
CREATE TABLE encounter_spell (encounter INTEGER, guid INTEGER, source_entry INTEGER, spell INTEGER, kind TEXT,
  amount INTEGER, overkill INTEGER, absorbed INTEGER, overheal INTEGER, hits INTEGER, crits INTEGER, max_hit INTEGER);
"""
DUR_MS = 100_000
# spec 71 (6 pulls) is known; spec 72 has 3 pulls and stays unknown. dps = 100 * item level, boss share 0.8.


def make(path, pulls=6, start=1_000_000):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("insert into run values (1, 0, 'b', '')")
    for i in range(pulls):
        eid, t0 = i + 1, start + i * 1_000_000
        con.execute("insert into encounter values (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (eid, 1, 1, 1, 17, 3470, "Boss", 0, 2, t0, t0 + DUR_MS, "kill"))
        con.execute("insert into encounter_target values (?,?,?,?,?,?,?,?,?,?,?)", (eid, 1, 9, "Boss", 10, 10, 0, 0, 0, 0, 1))
        total = 0
        for guid, spec, ilvl in ((10, 71, 280 + 10 * i), (11, 72, 300 + i)):
            if spec == 72 and i >= 3:
                continue
            dmg = int(100 * ilvl * DUR_MS / 1000)
            total += dmg
            con.execute("insert into encounter_player values (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (eid, guid, f"b{guid}", 1, spec, "dps", 1, "native", ilvl, DUR_MS, DUR_MS, 0))
            con.execute("insert into encounter_spell values (?,?,?,?,?,?,?,?,?,?,?,?)", (eid, guid, 0, 1, "damage", dmg, 0, 0, 0, 1, 0, 1))
            con.execute("insert into event (run_id,t,guid,subsystem,feature,type,by,payload) values (1,?,?,?,?,?,?,?)",
                        (t0, guid, "Encounter", "pull", "stats", "framework",
                         json.dumps({"encounter": eid, "primary": "Strength", "primary_value": 2000 + ilvl})))
        boss = int(total * 0.8)
        con.execute("update encounter_target set damage_players=?, damage_all=? where encounter=?", (boss, boss, eid))
        con.execute("insert into encounter_target values (?,?,?,?,?,?,?,?,?,?,?)",
                    (eid, 2, 8, "Add", 10, 10, 0, total - boss, total - boss, 0, 1))
    con.commit()
    con.close()


def run(*args, ok=True):
    p = subprocess.run([str(CLI), *map(str, args)], capture_output=True, text=True)
    if ok:
        assert p.returncode == 0, p.stderr
    return p


def collect(tmp_path, *srcs):
    out = tmp_path / "rows.json"
    args = ["collect", "--no-default", "--out", out]
    for s in srcs:
        args += ["--source", s]
    p = run(*args)
    return out, p.stdout


def test_collect_dedupes_copied_evidence(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    make(a / "bots-events.sqlite")
    shutil.copy(a / "bots-events.sqlite", b / "bots-events.sqlite")
    out, text = collect(tmp_path, a, b)
    doc = json.loads(out.read_text())
    assert doc["stats"]["pulls"] == 6 and doc["stats"]["duplicates"] == 6
    assert len(doc["rows"]) == 6 + 3
    r = doc["rows"][0]
    assert r["main_share"] == 0.8 and r["primary_value"] is not None and r["boss_damage"] > 0


def test_fit_recovers_the_line_and_check_marks_unknown(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    make(d / "bots-events.sqlite", pulls=6)
    out, _ = collect(tmp_path, d)
    fit = run("fit", "--rows", out).stdout
    # 100 dps per item level on the single target: b (the 8 items) = 80 per item level, but n = 6 < 8 -> mean model
    assert "Arms (71)" in fit and "unknown" in fit and "Fury (72)" in fit
    chk = run("check", "--rows", out).stdout
    assert "Fury (72)" in chk and "unknown (fewer than 5 pulls)" in chk
    arms = next(line for line in chk.splitlines() if line.startswith("Arms (71)"))
    assert "pass" in arms


def test_linear_fit_with_enough_rows(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    make(d / "bots-events.sqlite", pulls=12)
    out, _ = collect(tmp_path, d)
    fit = run("fit", "--rows", out).stdout
    arms = next(line for line in fit.splitlines() if line.startswith("Arms (71)"))
    # present seconds = 100, dps = 80 * item level: slope 80.0, intercept 0
    assert " linear " in arms and "80.00" in arms


def test_export_writes_json_and_sql_under_out_dir(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    make(d / "bots-events.sqlite", pulls=12)
    out, _ = collect(tmp_path, d)
    o = tmp_path / "o"
    run("export", "--rows", out, "--out-dir", o)
    doc = json.loads((o / "model.json").read_text())
    arms = next(m for m in doc["models"] if m["spec"] == 71 and m["build"] == "*")
    assert arms["n"] == 12 and abs(arms["b"] - 80.0) < 1e-6
    sql = (o / "model.sql").read_text()
    assert "bot_dps_model" in sql and "DRAFT" in sql and "(71,'*'" in sql


def test_missing_rows_file_fails_cleanly(tmp_path):
    p = run("fit", "--rows", tmp_path / "nope.json", ok=False)
    assert p.returncode == 2 and p.stderr.startswith("dps-model: no rows file")
