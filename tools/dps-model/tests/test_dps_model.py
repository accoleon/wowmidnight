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


# ---------------------------------------------------------------- healing, mana, Soulcoil Rite

def C(**kw):
    return json.dumps(kw, separators=(",", ":"))


def make_heal(path, pulls=12, start=1_000_000):
    """Two healers per pull: spec 105 with hps = 50 * item level (a third of its heals overhealed), spec 257
    with 3 pulls (unknown). Each pull: two Soulcoil Rites at 3 s and 10 s hitting both players (burst 100 each),
    damage over time 880 in all, other damage taken 1000; mana: 250000 -> two 1000 spends, regeneration 500."""
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("insert into run values (1, 0, 'b', '')")
    for i in range(pulls):
        eid, t0 = i + 1, start + i * 1_000_000
        con.execute("insert into encounter values (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (eid, 1, 1, 1, 17, 3470, "Boss", 0, 2, t0, t0 + DUR_MS, "kill"))
        con.execute("insert into encounter_target values (?,?,?,?,?,?,?,?,?,?,?)", (eid, 1, 9, "Boss", 10, 10, 0, 0, 100, 0, 1))
        for guid, spec, ilvl in ((10, 105, 280 + 10 * i), (11, 257, 300 + i)):
            if spec == 257 and i >= 3:
                guid = 12 + i
                spec = 105
            eff = 50 * ilvl * DUR_MS // 1000
            con.execute("insert into encounter_player values (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (eid, guid, f"h{guid}", 5, spec, "healer", 1, "native", ilvl, DUR_MS, DUR_MS, 0))
            con.execute("insert into encounter_spell values (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (eid, guid, 0, 2, "heal", eff, 0, 0, eff // 2, 1, 0, 1))
            con.execute("insert into encounter_spell values (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (eid, guid, 0, 3, "taken", 640 + 500, 0, 0, 0, 1, 0, 1))
            con.execute("insert into encounter_spell values (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (eid, guid, 0, 1288772, "taken", 100 + 100 + 440, 0, 0, 0, 2, 0, 1))
            ev = [(t0 + 3000 + dt, "damage", "taken", C(spell=1288772, kind="spell", damage=100, absorbed=0))
                  for dt in (0, 7000)]
            ev += [(t0 + 20000, "damage", "taken", C(spell=1288772, kind="periodic", damage=440, absorbed=0)),
                   (t0 + 1000, "metrics", "spend", C(caster="h", spell=1, power=0, amount=1000, change=-1000, after=249000)),
                   (t0 + 11000, "metrics", "spend", C(caster="h", spell=1, power=0, amount=1000, change=-1000, after=248500)),
                   (t0 + 5000, "metrics", "spend", C(caster="h", spell=1, power=1, amount=9, change=-9, after=5))]
            for t, feat, typ, payload in ev:
                sub = "Combat"
                con.execute("insert into event (run_id,t,guid,subsystem,feature,type,by,payload) values (1,?,?,?,?,?,?,?)",
                            (t, guid, sub, feat, typ, "framework", payload))
            con.execute("insert into event (run_id,t,guid,subsystem,feature,type,by,payload) values (1,?,?,?,?,?,?,?)",
                        (t0, guid, "Encounter", "pull", "stats", "framework",
                         json.dumps({"encounter": eid, "primary": "Intellect", "primary_value": 2000 + ilvl})))
    con.commit()
    con.close()


def test_healing_fit_overheal_mana_and_range(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    make_heal(d / "bots-events.sqlite", pulls=12)
    out, text = collect(tmp_path, d)
    assert "healer rows: 24; with healing 24; with mana 24" in text
    row = json.loads(out.read_text())["rows"][0]
    assert row["heal_eff"] == 50 * 280 * 100 and row["heal_over"] == row["heal_eff"] // 2
    assert (row["mana_start"], row["mana_end"], row["mana_spent"], row["mana_regen"]) == (250000, 248500, 2000, 500)
    assert row["mana_span_s"] == 10.0
    fit = run("fit", "--rows", out, "--metric", "healing").stdout
    druid = next(line for line in fit.splitlines() if line.startswith("Restoration Druid (105)"))
    assert " linear " in druid and "50.00" in druid and "33.3%" in druid and " 20 " in druid
    assert "Holy Priest (257)" in fit and "unknown" in fit
    o = tmp_path / "o"
    run("export", "--rows", out, "--out-dir", o)
    doc = json.loads((o / "model.json").read_text())
    h = next(m for m in doc["healing_models"] if m["spec"] == 105 and m["build"] == "*")
    assert h["x_min"] == 280 and h["x_max"] == 390 and abs(h["b"] - 50.0) < 1e-6
    assert abs(h["overheal_share"] - 1 / 3) < 1e-9 and abs(h["mana_regen_ps"] - 50.0) < 1e-6
    assert h["mana_per_heal"] > 0 and h["mana_spent_ps"] == 20.0 and h["mana_start_mean"] == 250000
    sql = (o / "model.sql").read_text()
    assert "bot_heal_model" in sql and "`x_min`" in sql and "(105,'*','ilvl'" in sql and "bot_rite_model" in sql


def test_damage_fit_rows_carry_the_fitted_range(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    make(d / "bots-events.sqlite", pulls=12)
    out, _ = collect(tmp_path, d)
    o = tmp_path / "o"
    run("export", "--rows", out, "--out-dir", o)
    doc = json.loads((o / "model.json").read_text())
    arms = next(m for m in doc["models"] if m["spec"] == 71 and m["build"] == "*")
    assert arms["x_min"] == 280 and arms["x_max"] == 390
    sql = (o / "model.sql").read_text()
    assert "`x_min`,`x_max`" in sql and "(71,'*','ilvl',0.000000,80.000000,280.000,390.000," in sql


def test_healing_check_per_spec_and_raid(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    make_heal(d / "bots-events.sqlite", pulls=12)
    out, _ = collect(tmp_path, d)
    chk = run("check", "--rows", out, "--metric", "healing").stdout
    assert "Holy Priest (257)" in chk and "unknown (fewer than 5 pulls)" in chk
    druid = next(line for line in chk.splitlines() if line.startswith("Restoration Druid (105)"))
    assert "pass" in druid
    assert "raid pulls with every bot known: 9" in chk and "within 15%: 9" in chk


def test_taken_splits_rite_and_measures_the_increment(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    make_heal(d / "bots-events.sqlite", pulls=6)
    out, _ = collect(tmp_path, d)
    t = run("taken", "--rows", out).stdout
    # 2 Rites per pull; damage over time 440 per player x 2 players = 880 over 44 + 44 stack-seconds = 10 per stack-second
    assert "6 pulls, 12 Rites, 2.0 players): 10/s" in t
    assert "burst per Rite: 200 raid" in t
    lst = run("taken", "--rows", out, "--list-pulls").stdout
    assert lst.count("\n") > 8 and "pulls without a usable Rite split" in lst and ": 0/6" in lst


def test_prediction_clamps_x_to_the_fitted_range():
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("dps_model", str(CLI))
    spec = importlib.util.spec_from_loader("dps_model", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    model = {"x": "ilvl", "builds": {}, "specs": {62: {"a": -337642.0, "b": 1293.6, "x_min": 280.0, "x_max": 330.0}}}
    row = {"spec": 62, "item_level": 200.0, "build": None}
    assert abs(mod.predict(model, row) - (-337642.0 + 1293.6 * 280.0)) < 1e-6
    assert abs(mod.predict(model, {**row, "item_level": 400.0}) - (-337642.0 + 1293.6 * 330.0)) < 1e-6
