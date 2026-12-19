"""Offline tests for tools/capacity/capacity: pure functions, then a whole `run` and `compare` against fake
observe / stack.sh / docker executables over a scratch slice root. No docker, no network, no model.

Run: tools/capacity/tests/selftest.sh
"""
import importlib.machinery
import importlib.util
import json
import os
import sqlite3
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "capacity"


def load_module():
    loader = importlib.machinery.SourceFileLoader("capacity_mod", str(CLI))
    spec = importlib.util.spec_from_loader("capacity_mod", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


cap = load_module()

CONF = """# slice bots.conf
Bot.AutoLogin.Min = 13
Bot.AutoLogin.Max = 100
Bot.Perf.Enable = 0
Bot.Perf.WindowSeconds = 60
Other.Key = 7
"""


def test_set_conf_keys_replaces_and_appends():
    out = cap.set_conf_keys(CONF, {"Bot.AutoLogin.Max": 5, "Bot.New": 1})
    assert "Bot.AutoLogin.Max = 5\n" in out and "Bot.AutoLogin.Max = 100" not in out
    assert "Bot.AutoLogin.Min = 13" in out and "Other.Key = 7" in out
    assert out.endswith("Bot.New = 1\n")


def test_percentile_nearest_rank():
    v = list(range(1, 101))
    assert (cap.pct(v, 50), cap.pct(v, 95), cap.pct(v, 99), cap.pct(v, 100)) == (50, 95, 99, 100)
    assert cap.pct([], 95) is None


def test_crossing_interpolates():
    rows = [{"active": 100, "online": 200, "p": 10}, {"active": 300, "online": 400, "p": 30}]
    assert cap.crossing(rows, "p", 20) == "active 200 (online 300)"
    assert cap.crossing(rows, "p", 50).startswith("not reached (max 30 ms at active 300")
    assert cap.crossing(rows, "p", 5).startswith("already 10 ms at the first step")


def test_window_p95_partitions_samples():
    diffs = [(i * 100, 10) for i in range(1, 11)] + [(i * 100, 90) for i in range(11, 21)]
    assert cap.window_p95(diffs, [0, 1000, 2000]) == [10, 90]


def test_perf_summary_and_activity(tmp_path):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE event (t INTEGER, guid INTEGER, subsystem TEXT, feature TEXT, type TEXT, map INTEGER, payload TEXT)")

    def perf(t, timer, **kw):
        d = dict(timer=timer, calls=10, total_us=1000, p50_us=100, p95_us=400, core_pct=50.0, **kw)
        con.execute("INSERT INTO event VALUES (?,?,?,?,?,?,?)", (t, None, "Debug", "perf", "window", None, json.dumps(d)))

    for t in (1000, 2000):
        perf(t, "world_tick")
        perf(t + 1, "world_maps")
        perf(t + 2, "map_update_0")
        perf(t + 3, "map_update_2825")
        perf(t + 4, "ai_update")
        perf(t + 5, "extra")
    s = cap.perf_summary(con, 0, 3000, ["extra"])
    assert s["windows"] == 2 and s["wtick_p95_ms"] == 0.4 and s["wmaps_mean_ms"] == 0.1
    assert s["ai_update_mean_us"] == 100 and s["ai_update_cores"] == 0.5 and s["timers"].startswith("extra:100.0us/0.500c")
    assert s["map_updates"].split()[0].endswith("0.1ms")
    for g in (1, 2, 2):
        con.execute("INSERT INTO event VALUES (1500,?,?,?,?,?,?)", (g, "Guide", "step", "done", None, "{}"))
    for g in (7, 8, 8):
        con.execute("INSERT INTO event VALUES (1500,?,?,?,?,?,?)", (g, "Combat", "x", "y", 2825, "{}"))
    con.execute("INSERT INTO event VALUES (1500,9,'Combat','x','y',0,'{}')")
    assert cap.activity(con, 0, 3000, [2825, 3004]) == (2, 2)


# ---- a whole run against fakes

FAKE_OBSERVE = r'''#!/usr/bin/env python3
import os, re, sys, sqlite3
root = os.environ["CAPACITY_ROOT"]
state = os.path.join(root, "state.json")
import json
st = json.load(open(state))
slice_ = sys.argv[1]
cmd = sys.argv[2]
conf = open(f"{root}/stacks/active/{slice_}/configs/bots.d/bots.conf").read()
def key(k):
    return int(re.search(rf"^{re.escape(k)} = (\d+)", conf, re.M).group(1))
def save():
    json.dump(st, open(state, "w"))
quest = min(st["applied_max"], st["enabled"], st.get("online_cap", 10**9))
if cmd == "console":
    line = sys.argv[3]
    if line == "reload config":
        st["applied_max"] = key("Bot.AutoLogin.Max"); st["grow_to"] = key("Bot.AutoLogin.Min")
        open(os.path.join(root, "reloads"), "a").write(re.search(r"^Bot.AutoLogin.Classes = (.*)$", conf, re.M).group(1) + "\n")
        if len(open(os.path.join(root, "reloads")).read().splitlines()) == st.get("restart_at_reload"):
            import time; st["boot_t"] = time.time()
        save()
        print("Config reloaded")
    elif line == "server info":
        if st["down"]:
            sys.exit(1)
        diff = 5 + quest // 40
        import time
        up = int(time.time() - st.get("boot_t", 1.0))
        diff = st.get("diff_by_online", {}).get(str(quest), diff)
        print(f"Online players: {quest + st['staged']} (Max: 5000)\nServer uptime: {up // 60} Minutes {up % 60} Seconds.\nUpdate time diff: {diff}")
elif cmd == "pool":
    if st["grow_to"] > st["enabled"]:
        st["enabled"] = min(st["grow_to"], st["enabled"] + 150); save()
    quest = min(st["applied_max"], st["enabled"], st.get("online_cap", 10**9))
    out = f"pool: {quest} of {quest} slot(s) online (Bot.AutoLogin.Min {key('Bot.AutoLogin.Min')}, Max {st['applied_max']}; {st['enabled']} enabled auto roster row(s), the first {quest} by guid are the slots)"
    names = ["Keelor", "Vpdkrune", "Vpdkrunf", "Lumenhald", "Kalvin"] + (["Zed"] if st.get("staged_rows") else [])
    out += "\npool: outside the slots: " + ", ".join(f"{n} (staged, outside the cap; offline)" for n in names)
    print(out)
else:
    sys.exit(3)
'''

FAKE_STACK = r'''#!/usr/bin/env python3
import json, os, sys
root = os.environ["CAPACITY_ROOT"]
st = json.load(open(root + "/state.json"))
assert sys.argv[1] == "stage", sys.argv
open(root + "/stage.log", "a").write(" ".join(sys.argv[2:]) + "\n")
if "bad.stage" in sys.argv[3]:
    print("Stage failed: 2 failed"); sys.exit(1)
st["staged"] += 40
json.dump(st, open(root + "/state.json", "w"))
print("Stage done: 40 ok, 0 failed")
'''

FAKE_DOCKER = r'''#!/usr/bin/env python3
import json, os, re, sys
root = os.environ["CAPACITY_ROOT"]
st = json.load(open(root + "/state.json"))
if sys.argv[1] == "restart":
    conf = open(root + "/stacks/active/s1/configs/bots.d/bots.conf").read()
    g = lambda k: int(re.search(rf"^{re.escape(k)} = (\d+)", conf, re.M).group(1))
    st["enabled"] = max(st["enabled"], g("Bot.AutoLogin.Min")); st["applied_max"] = g("Bot.AutoLogin.Max")
    st["grow_to"] = g("Bot.AutoLogin.Min")
    json.dump(st, open(root + "/state.json", "w"))
    open(root + "/restarts", "a").write("x")
elif sys.argv[1] == "stats":
    print("250.0%|1.5GiB / 31GiB")
'''


def make_exe(path, text):
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


class Producer(threading.Thread):
    """Plays the worldserver: one set of BotPerf rows per second and step.done events, load from the applied Max."""

    def __init__(self, root):
        super().__init__(daemon=True)
        self.root = root
        self.stop_ev = threading.Event()

    def run(self):
        db = sqlite3.connect(self.root / "stacks/active/s1/logs/worldserver/bots-events.sqlite")
        while not self.stop_ev.wait(1.0):
            st = json.loads((self.root / "state.json").read_text())
            q = min(st["applied_max"], st["enabled"], st.get("online_cap", 10**9))
            t = int(time.time() * 1000)
            for i, name in enumerate(["world_tick", "world_maps", "map_update_0", "map_update_2825", "ai_update"]):
                p = dict(timer=name, bots=q, window_s=1, calls=100, acted=50, total_us=100 * (20 + q // 10), mean_us=1.0,
                         p50_us=1000, p95_us=2000 + q * 10, p99_us=4000, max_us=9000, core_pct=30.0)
                db.execute("INSERT INTO event(t,guid,subsystem,feature,type,map,payload) VALUES (?,?,?,?,?,?,?)",
                           (t + i, None, "Debug", "perf", "window", None, json.dumps(p)))
            for g in range(1, min(q, 50) + 1):
                db.execute("INSERT INTO event(t,guid,subsystem,feature,type,map,payload) VALUES (?,?,?,?,?,?,?)",
                           (t + 20, g, "Guide", "step", "done", None, "{}"))
            db.execute("INSERT INTO event(t,guid,subsystem,feature,type,map,payload) VALUES (?,?,?,?,?,?,?)",
                       (t + 30, 9000, "Combat", "x", "y", 2825, "{}"))
            db.commit()

    def stop(self):
        self.stop_ev.set()
        self.join()


@pytest.fixture
def world(tmp_path):
    root = tmp_path / "root"
    d = root / "stacks/active/s1"
    (d / "configs/bots.d").mkdir(parents=True)
    (d / "logs/worldserver").mkdir(parents=True)
    (d / "configs/bots.d/bots.conf").write_text(CONF)
    db = sqlite3.connect(d / "logs/worldserver/bots-events.sqlite")
    db.execute("CREATE TABLE event (id INTEGER PRIMARY KEY, run_id INTEGER, t INTEGER, guid INTEGER, subsystem TEXT, "
               "feature TEXT, type TEXT, map INTEGER, payload TEXT)")
    db.commit()
    db.close()
    (root / "state.json").write_text(json.dumps({"enabled": 13, "applied_max": 13, "grow_to": 13, "staged": 0, "down": False}))
    bins = tmp_path / "bin"
    bins.mkdir()
    make_exe(bins / "observe", FAKE_OBSERVE)
    make_exe(bins / "stack.sh", FAKE_STACK)
    make_exe(bins / "docker", FAKE_DOCKER)
    (tmp_path / "ok.stage").write_text("# stage\n")
    (tmp_path / "bad.stage").write_text("# stage\n")
    env = dict(os.environ, CAPACITY_ROOT=str(root), CAPACITY_OBSERVE=str(bins / "observe"),
               CAPACITY_STACKSH=str(bins / "stack.sh"), CAPACITY_DOCKER=str(bins / "docker"))
    prod = Producer(root)
    prod.start()
    yield root, env, tmp_path
    prod.stop()


def cli(env, *args, check=True):
    p = subprocess.run([str(CLI), *args], env=env, capture_output=True, text=True, timeout=240)
    if check:
        assert p.returncode == 0, p.stderr
    return p


FAST = ["--settle", "1", "--window-seconds", "1", "--poll", "0.2", "--converge-timeout", "20", "--stable-seconds", "2"]


def test_run_ramps_up_and_down(world):
    root, env, tmp = world
    out = tmp / "out"
    p = cli(env, "run", "--slice", "s1", "--steps", "100,200,400", "--down", "300,100", "--stage", str(tmp / "ok.stage"),
            "--stage", str(tmp / "ok.stage"), "--out", str(out), "--stop-p95", "0", *FAST)
    assert p.stdout.strip() == str(out)
    conf = (root / "stacks/active/s1/configs/bots.d/bots.conf").read_text()
    assert "Bot.Perf.Enable = 1" in conf and "Bot.Perf.WindowSeconds = 1" in conf and "Bot.AutoLogin.Min = 100" in conf
    assert "Bot.AutoLogin.Races = 1" in conf and "Bot.AutoLogin.Classes = 1,2,3,4,5,7,8,9,10,11" in conf
    assert (root / "restarts").read_text() == "x"                    # the boot restart only; the steps reload config
    assert (root / "reloads").read_text().count("\n") == 5          # one reload per step
    assert (root / "stage.log").read_text().count("\n") == 2          # one stage at a time, once
    assert "--suffix capa" in (root / "stage.log").read_text() and "--suffix capb" in (root / "stage.log").read_text()
    assert json.loads((root / "state.json").read_text())["enabled"] == 400   # grown by the reloads, not the restart
    rows = cap.read_tsv(out / "steps.tsv")
    assert [(r["phase"], r["step"]) for r in rows] == [("up", 100), ("up", 200), ("up", 400), ("down", 300), ("down", 100)]
    assert all(r["converged"] == 1 and r["windows"] == 3 for r in rows)
    assert [r["online"] for r in rows[:3]] == [180, 280, 480]          # 100/200/400 questers + 80 staged
    assert rows[0]["diff_p95"] == 7 and rows[2]["diff_p95"] == 15 and rows[3]["diff_p95"] == 12
    assert rows[0]["active"] == 51 and rows[2]["active"] == 51        # 50 questers with step.done + 1 instance bot
    assert rows[0]["cores"] == 2.5 and rows[0]["rss_mb"] == 1536
    assert "0:" in rows[0]["map_updates"] and rows[0]["ai_update_cores"] == 0.3
    report = (out / "report.md").read_text()
    assert "| up | 180 / 51 |" in report and "diff p95 reaches 17 ms at not reached" in report
    assert "Wall time" in report and "boot " in report and "up " in report
    assert rows[0]["diff_p95_max"] == 7 and rows[0]["window_p95"] == "7,7,7"
    meta = json.loads((out / "run.json").read_text())
    assert set(meta["phase_s"]) == {"boot", "stage", "up", "down"} and meta["elapsed_s"] >= sum(meta["phase_s"].values()) - 3
    assert "UTC" in p.stderr or "capacity:" in p.stderr and p.stderr.splitlines()[0][:2] == "20"      # timestamped log lines
    print(report)


def test_run_stops_at_the_p95_limit_and_skips_larger_down_steps(world):
    root, env, tmp = world
    out = tmp / "out"
    cli(env, "run", "--slice", "s1", "--steps", "100,200,400,800,1600", "--down", "900,100", "--stage", str(tmp / "ok.stage"),
        "--out", str(out), "--stop-p95", "10", *FAST, "--window-seconds", "2")
    rows = cap.read_tsv(out / "steps.tsv")
    # diff = 5 + questers/40: 100 -> 7, 200 -> 10, 400 -> 15, 800 -> 25: the ramp ends after two consecutive steps
    # above 10 (one is not enough), so 1600 never runs and 900 is skipped
    assert [(r["phase"], r["step"]) for r in rows] == [("up", 100), ("up", 200), ("up", 400), ("up", 800), ("down", 100)]


def test_one_noisy_step_does_not_end_the_ramp(world):
    root, env, tmp = world
    st = json.loads((root / "state.json").read_text())
    st["diff_by_online"] = {"200": 90}                 # a spike at one step only
    (root / "state.json").write_text(json.dumps(st))
    out = tmp / "out"
    cli(env, "run", "--slice", "s1", "--steps", "100,200,300", "--down", "100", "--stage", str(tmp / "ok.stage"),
        "--out", str(out), "--stop-p95", "40", *FAST)
    rows = cap.read_tsv(out / "steps.tsv")
    assert [(r["phase"], r["step"]) for r in rows] == [("up", 100), ("up", 200), ("up", 300), ("down", 100)]
    assert rows[1]["diff_p95"] == 90


def test_restart_mid_run_marks_the_step_invalid_and_stops(world):
    root, env, tmp = world
    st = json.loads((root / "state.json").read_text())
    st["restart_at_reload"] = 3                         # the second step's reload (the first reload is the boot)
    (root / "state.json").write_text(json.dumps(st))
    out = tmp / "out"
    p = cli(env, "run", "--slice", "s1", "--steps", "100,200,300", "--down", "100", "--no-restart", "--stage",
            str(tmp / "ok.stage"), "--out", str(out), "--stop-p95", "0", *FAST, check=False)
    assert p.returncode == 2 and "invalid" in p.stderr and "restarted" in p.stderr and "uptime went back" in p.stderr
    rows = cap.read_tsv(out / "steps.tsv")
    assert [(r["step"], r["valid"]) for r in rows] == [(100, 1), (200, 0)]
    report = (out / "report.md").read_text()
    assert "INVALID" in report and "up 200" in report
    assert "| up | 2" not in report.split("INVALID")[1].split("\n\n")[1]       # not in the table
    assert len(cap.aggregate(rows)) == 1


def test_run_table_growth_is_a_restart(tmp_path):
    con = sqlite3.connect(":memory:")
    assert cap.run_count(con) is None
    con.execute("CREATE TABLE run (run_id INTEGER PRIMARY KEY, started_ms INTEGER, build TEXT, label TEXT)")
    con.execute("INSERT INTO run(started_ms) VALUES (1)")
    assert cap.run_count(con) == 1
    r = cap.Run(dict(slice="s1"))
    r.con, r.base_runs = con, 1
    assert r.check_runs() is None
    con.execute("INSERT INTO run(started_ms) VALUES (2)")
    assert "grew from 1 to 2" in r.check_runs()
    assert cap.parse_uptime("1 Day 2 Hours 8 Minutes 5 Seconds.") == 94085
    assert cap.parse_uptime("garbage") is None


def test_defaults_cover_the_knee():
    from click.testing import CliRunner
    params = {p.name: p.default for p in cap.run.params}
    assert params["steps"] == "200,300,400,500,600,700,800,1000,1200" and params["down"] == "300"
    assert params["repeat"] == 1
    assert cap.IntList().convert(params["steps"], None, None) == [200, 300, 400, 500, 600, 700, 800, 1000, 1200]


def _row(phase, step, p95, repeat=1, valid=1):
    r = {c: None for c in cap.TSV_COLS}
    r.update(repeat=repeat, valid=valid, phase=phase, step=step, target=step, online=step, active=step, diff_p95=p95,
             converged=1)
    return r


def test_aggregate_repeats_median_and_spread():
    rows = [_row("up", 100, 10, 1), _row("up", 200, 19, 1), _row("up", 100, 14, 2), _row("up", 200, 90, 2),
            _row("up", 100, 12, 3), _row("up", 200, 40, 3), _row("up", 300, 99, 3, valid=0)]
    agg = {(r["phase"], r["step"]): r for r in cap.aggregate(rows)}
    assert set(agg) == {("up", 100), ("up", 200)}                       # the invalid step is dropped
    assert agg[("up", 200)]["diff_p95"] == 40 and (agg[("up", 200)]["p95_lo"], agg[("up", 200)]["p95_hi"]) == (19, 90)
    assert agg[("up", 100)]["diff_p95"] == 12 and agg[("up", 100)]["repeats"] == 3
    assert cap.crossing_lines(rows)[0].startswith("- diff p95 reaches 17 ms at active 1")   # median 12 -> 40, not 90


def test_run_repeat_walks_the_steps_again(world):
    root, env, tmp = world
    out = tmp / "out"
    cli(env, "run", "--slice", "s1", "--steps", "100,200", "--down", "100", "--repeat", "2", "--stage",
        str(tmp / "ok.stage"), "--out", str(out), "--stop-p95", "0", *FAST)
    rows = cap.read_tsv(out / "steps.tsv")
    assert [(r["repeat"], r["phase"], r["step"]) for r in rows] == [
        (1, "up", 100), (1, "up", 200), (1, "down", 100), (2, "up", 100), (2, "up", 200), (2, "down", 100)]
    assert (root / "stage.log").read_text().count("\n") == 1 and (root / "restarts").read_text() == "x"   # one boot, one stage
    report = (out / "report.md").read_text()
    assert "ran 2 times" in report and "diff p95 range" in report and "(2)" in report


def test_run_refuses_a_stage_failure_and_a_staged_slice(world):
    root, env, tmp = world
    p = cli(env, "run", "--slice", "s1", "--steps", "100", "--down", "1", "--stage", str(tmp / "bad.stage"),
            "--out", str(tmp / "o1"), *FAST, check=False)
    assert p.returncode == 2 and "stage bad.stage failed" in p.stderr
    st = json.loads((root / "state.json").read_text())
    st.update(staged=40, staged_rows=True)
    (root / "state.json").write_text(json.dumps(st))
    p = cli(env, "run", "--slice", "s1", "--steps", "100", "--down", "1", "--stage", str(tmp / "ok.stage"),
            "--out", str(tmp / "o2"), *FAST, check=False)
    assert p.returncode == 2 and "fresh slice" in p.stderr and "Zed" in p.stderr and "Keelor" not in p.stderr


def test_fresh_slice_with_the_template_staged_bots_runs_without_force(world):
    root, env, tmp = world
    cli(env, "run", "--slice", "s1", "--steps", "50", "--down", "1", "--stage", str(tmp / "ok.stage"),
        "--out", str(tmp / "o"), *FAST)
    assert cap.pool_state  # the fake pool lists the five template rows as staged outside the cap
    assert cap.STAGED_OUTSIDE.findall("x: Keelor (staged, outside the cap; offline), Zed (staged, outside the cap; online)") == ["Keelor", "Zed"]


def test_no_restart_grows_the_roster_with_a_reload(world):
    root, env, tmp = world
    out = tmp / "o"
    cli(env, "run", "--slice", "s1", "--steps", "100,300", "--down", "100", "--no-restart", "--races", "1,3",
        "--classes", "1,2", "--stage", str(tmp / "ok.stage"), "--out", str(out), "--stop-p95", "0", *FAST)
    assert not (root / "restarts").exists()
    assert json.loads((root / "state.json").read_text())["enabled"] == 300
    conf = (root / "stacks/active/s1/configs/bots.d/bots.conf").read_text()
    assert "Bot.AutoLogin.Races = 1,3" in conf and "Bot.AutoLogin.Classes = 1,2" in conf
    assert "Bot.AutoLogin.Min = 100" in conf and "Bot.AutoLogin.Max = 100" in conf     # the down step lowers both
    rows = cap.read_tsv(out / "steps.tsv")
    assert all(r["converged"] == 1 for r in rows) and rows[1]["grow_s"] >= 0


def test_convergence_follows_the_measured_online_count_not_the_max(world):
    root, env, tmp = world
    st = json.loads((root / "state.json").read_text())
    st["online_cap"] = 60                    # bots stopped on a guide step hold slots and never come online
    (root / "state.json").write_text(json.dumps(st))
    out = tmp / "o"
    cli(env, "run", "--slice", "s1", "--steps", "100", "--down", "1", "--stage", str(tmp / "ok.stage"), "--out", str(out),
        "--stop-p95", "0", *FAST, "--converge-timeout", "60")
    r = cap.read_tsv(out / "steps.tsv")[0]
    assert r["converged"] == 1 and r["converge_s"] < 20           # settled on the plateau, not the 60 s timeout
    assert r["online"] == 60 + 40 and r["target"] == 100          # the load is the measured count


def test_suffix_must_be_letters(world):
    root, env, tmp = world
    p = cli(env, "run", "--slice", "s1", "--steps", "100", "--down", "1", "--suffix", "cap1", "--out", str(tmp / "o"),
            *FAST, check=False)
    assert p.returncode == 2 and "letters only" in p.stderr


def test_converged_at_and_median_windows():
    h = [(0, 100), (10, 150), (20, 180)]
    assert cap.converged_at(h, 20, 300, 3, 20, 0.02) is None                  # still growing
    assert cap.converged_at(h + [(30, 298)], 30, 300, 3, 20, 0.02) == "reached"
    plateau = [(0, 200), (10, 250), (20, 252), (30, 253)]
    assert cap.converged_at(plateau, 30, 400, 4, 20, 0.02) == "stable"         # 253 vs 250 20 s ago: 1.2% growth
    assert cap.converged_at(plateau, 30, 400, 4, 20, 0.01) is None
    assert cap.med([5, None, 9, 7]) == 7 and cap.med([4, 6]) == 5 and cap.med([None]) is None
    diffs = [(i * 100, 10) for i in range(1, 11)] + [(i * 100, 400) for i in range(11, 21)] + [(i * 100, 12) for i in range(21, 31)]
    w = cap.window_pct(diffs, [0, 1000, 2000, 3000], 99)
    assert w == [10, 400, 12] and cap.med(w) == 12 and max(w) == 400           # one spiking window does not move the median


def test_compare(tmp_path):
    cols = cap.TSV_COLS

    def mk(d, scale):
        d.mkdir()
        rows = []
        for step in (100, 200):
            r = {c: None for c in cols}
            r.update(phase="up", step=step, target=step, online=step + 40, active=step, diff_p50=2 * scale, diff_p95=10 * scale * step // 100,
                     diff_p99=30, diff_max=40, wtick_p95_ms=8.0, wmaps_mean_ms=1.5 * scale, ai_update_mean_us=20.0,
                     cores=2.0 * scale, rss_mb=900, converged=1)
            rows.append(r)
        cap.write_tsv(d / "steps.tsv", rows)

    mk(tmp_path / "a", 1)
    mk(tmp_path / "b", 2)
    p = cli(dict(os.environ), "compare", str(tmp_path / "a"), str(tmp_path / "b"))
    assert "| up | 100 |" in p.stdout and "+10" in p.stdout and "+1.5" in p.stdout
    assert "A:" in p.stdout and "B:" in p.stdout
    missing = cli(dict(os.environ), "compare", str(tmp_path / "a"), str(tmp_path), check=False)
    assert missing.returncode == 2 and "steps.tsv" in missing.stderr


def test_compare_marks_overlapping_ranges_as_noise(tmp_path):
    def mk(d, p95s):
        d.mkdir()
        rows = []
        for i, v in enumerate(p95s, 1):
            rows += [_row("up", 100, v, i)]
        cap.write_tsv(d / "steps.tsv", rows)

    mk(tmp_path / "a", [19, 90, 40])
    mk(tmp_path / "b", [60, 70])                 # inside A's 19-90
    mk(tmp_path / "c", [200, 210])               # clear of A
    out = cli(dict(os.environ), "compare", str(tmp_path / "a"), str(tmp_path / "b")).stdout
    assert "19-90 (3)" in out and "60-70 (2)" in out and "within noise" in out
    out = cli(dict(os.environ), "compare", str(tmp_path / "a"), str(tmp_path / "c")).stdout
    assert "200-210 (2)" in out and "differs" in out and "within noise" not in out
    single = tmp_path / "d"
    single.mkdir()
    cap.write_tsv(single / "steps.tsv", [_row("up", 100, 30)])
    out = cli(dict(os.environ), "compare", str(single), str(single)).stdout
    assert "within noise" not in out and "differs" not in out
