#!/usr/bin/env python3
"""Offline tests of `usage pace` and `usage ledger` (stdlib unittest, no model call, no real transcripts).

Run: `python3 tools/usage/tests/test_pace.py` (tools/usage/tests/selftest.sh runs it).
"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "lib"))
import claude_sessions  # noqa: E402

TOOL = Path(__file__).resolve().parents[1] / "usage"
_loader = importlib.machinery.SourceFileLoader("usage_tool", str(TOOL))
_spec = importlib.util.spec_from_loader("usage_tool", _loader)
us = importlib.util.module_from_spec(_spec)
_loader.exec_module(us)

LA = ZoneInfo("America/Los_Angeles")
CFG = {k: v for k, v in us.CREDIT_DEFAULTS.items()}


def la(*a):
    return datetime(*a, tzinfo=LA).timestamp()


def quota(wk, resets_in, now, age=10):
    return {"h5": None, "h5_resets_at": None, "wk": wk, "wk_resets_at": int(now + resets_in), "age_s": age}


def row(ts, cost):
    return {"ts": us.iso(ts), "ts_s": ts, "cost_usd": cost}


class RefillBounds(unittest.TestCase):
    def test_mid_cycle(self):
        start, nxt = us.refill_bounds(la(2026, 12, 9, 12), 10, "America/Los_Angeles")
        self.assertEqual((start, nxt), (la(2026, 11, 10), la(2026, 12, 10)))

    def test_refill_day_itself_starts_a_new_cycle(self):
        start, nxt = us.refill_bounds(la(2026, 12, 10, 0, 0, 1), 10, "America/Los_Angeles")
        self.assertEqual((start, nxt), (la(2026, 12, 10), la(2027, 1, 10)))
        start, _ = us.refill_bounds(la(2026, 12, 9, 23, 59), 10, "America/Los_Angeles")
        self.assertEqual(start, la(2026, 11, 10))

    def test_month_rollover_dec_to_jan(self):
        start, nxt = us.refill_bounds(la(2027, 1, 5), 10, "America/Los_Angeles")
        self.assertEqual((start, nxt), (la(2026, 12, 10), la(2027, 1, 10)))

    def test_first_cycle_overrides_the_refill_day_while_inside_it(self):
        cfg = {**CFG, "first_cycle": {"start": "2026-12-09", "end": "2027-01-10"}}
        self.assertEqual(us.cycle_bounds(la(2026, 12, 9, 12), cfg), (la(2026, 12, 9), la(2027, 1, 10)))
        self.assertEqual(us.cycle_bounds(la(2027, 1, 9, 23), cfg), (la(2026, 12, 9), la(2027, 1, 10)))
        # after it, the monthly rule
        self.assertEqual(us.cycle_bounds(la(2027, 1, 20), cfg), (la(2027, 1, 10), la(2027, 2, 10)))
        # unset or malformed: the monthly rule
        self.assertEqual(us.cycle_bounds(la(2026, 12, 9, 12), CFG), (la(2026, 11, 10), la(2026, 12, 10)))
        bad = {**CFG, "first_cycle": {"start": "soon", "end": "later"}}
        self.assertEqual(us.cycle_bounds(la(2026, 12, 9, 12), bad), (la(2026, 11, 10), la(2026, 12, 10)))

    def test_short_month_clamps_the_day(self):
        start, nxt = us.refill_bounds(la(2027, 2, 15), 31, "America/Los_Angeles")
        self.assertEqual((start, nxt), (la(2027, 1, 31), la(2027, 2, 28)))


class Pace(unittest.TestCase):
    def doc(self, q, rows=(), live=0, now=None, cfg=None):
        now = now or la(2026, 12, 25)    # 15 of 31 days into the Dec 10 - Jan 10 cycle
        return us.pace_data(q, cfg or CFG, list(rows), live, now)

    def test_plan_pace_mid_week(self):
        now = la(2026, 12, 25)
        d = self.doc(quota(60, us.WEEK_S / 2, now), now=now)
        self.assertAlmostEqual(d["week_elapsed"], 0.5)
        self.assertAlmostEqual(d["plan_pace"], 1.2)
        self.assertIsNone(d["plan_unknown"])

    def test_first_hour_of_the_week_is_even(self):
        now = la(2026, 12, 25)
        d = self.doc(quota(3, us.WEEK_S - 1800, now), now=now)
        self.assertEqual(d["plan_pace"], 1.0)
        self.assertEqual(d["slice_cap"], 3)      # 1.0 is under the 1.15 band: delta 0

    def test_stale_reading_leaves_the_plan_pace_unknown_and_no_cap(self):
        now = la(2026, 12, 25)
        d = self.doc(quota(95, us.WEEK_S / 2, now, age=3700), live=9, now=now)
        self.assertIsNone(d["plan_pace"])
        self.assertIn("old", d["plan_unknown"])
        self.assertEqual(d["reading_age_s"], 3700)
        self.assertIsNone(d["slice_cap"])
        self.assertIsNone(d["slice_room"])

    def test_no_reading_and_a_reading_from_before_the_reset(self):
        now = la(2026, 12, 25)
        self.assertEqual(self.doc(None, now=now)["plan_unknown"], "no plan reading")
        d = self.doc(quota(80, -60, now), now=now)
        self.assertIsNone(d["plan_pace"])
        self.assertIn("reset", d["plan_unknown"])

    def test_bands(self):
        cases = [(0.09, 8), (0.49, 8), (0.5, 5), (0.79, 5), (0.8, 4), (0.99, 4), (1.0, 3), (1.14, 3), (1.15, 2), (1.29, 2), (1.3, 2), (3.0, 2)]
        for pace, cap in cases:
            self.assertEqual(us.slice_cap(pace, CFG), cap, pace)
        self.assertIsNone(us.slice_cap(None, CFG))
        tight = {**CFG, "base_slices": 1, "min_slices": 1}
        self.assertEqual(us.slice_cap(2.0, tight), 1)   # clamped at min_slices

    def test_slice_room(self):
        now = la(2026, 12, 25)
        d = self.doc(quota(60, us.WEEK_S / 2, now), live=3, now=now)   # pace 1.2 -> cap 2
        self.assertEqual((d["slice_cap"], d["live_slices"], d["slice_room"]), (2, 3, -1))

    def test_api_pace_counts_this_cycle_only(self):
        now = la(2026, 12, 25)
        rows = [row(la(2026, 12, 9, 23), 50.0), row(la(2026, 12, 11), 30.0), row(la(2026, 12, 20), 10.0),
                row(now + 60, 99.0)]
        d = self.doc(quota(10, us.WEEK_S / 2, now), rows, now=now)
        self.assertEqual(d["api_spent"], 40.0)
        self.assertEqual(d["api_left"], 160.0)
        self.assertAlmostEqual(d["cycle_elapsed"], 15 / 31, places=3)
        self.assertAlmostEqual(d["api_pace"], 40 / (200 * 15 / 31), places=3)
        self.assertEqual(d["next_refill"], us.iso(la(2027, 1, 10)))
        self.assertEqual(d["cycle_start"], us.iso(la(2026, 12, 10)))

    def test_refill_day_first_hour_api_pace_is_even(self):
        now = la(2026, 12, 10, 0, 30)
        d = self.doc(quota(50, us.WEEK_S / 2, now), [row(now - 60, 1.0)], now=now)
        self.assertEqual(d["api_pace"], 1.0)
        self.assertEqual(d["api_spent"], 1.0)

    def test_billing_choice(self):
        now = la(2026, 12, 25)
        behind_api = [row(la(2026, 12, 12), 20.0)]                 # api pace ~0.21
        self.assertEqual(self.doc(quota(50, us.WEEK_S / 2, now), behind_api, now=now)["billing_choice"], "api")
        self.assertEqual(self.doc(quota(10, us.WEEK_S / 2, now), behind_api, now=now)["billing_choice"], "plan")
        spent = [row(la(2026, 12, 12), 196.0)]                     # api_left 4 <= 5
        self.assertEqual(self.doc(quota(99, us.WEEK_S / 2, now), spent, now=now)["billing_choice"], "plan")
        # an unknown plan pace is compared as even (1.0)
        self.assertEqual(self.doc(None, behind_api, now=now)["billing_choice"], "api")


class PromptLine(unittest.TestCase):
    def doc(self, wk, **over):
        now = la(2026, 12, 25)
        d = us.pace_data(quota(wk, us.WEEK_S / 2, now), CFG, [row(la(2026, 12, 12), 31.0)], 1, now)
        return {**d, **over}

    def test_over_and_under_print_the_line(self):
        over = us.prompt_line(self.doc(60), CFG, "plan")   # pace 1.2 > 1.15; cap 2, live 1
        self.assertEqual(over, "pace: plan weekly 60% used, 1.20× of even pace; API $31.00 of $200 this cycle "
                               "(0.32× of even), refills 2027-01-10; room for 1 more slice runs - size parallel work "
                               "to fit, prefer sonnet unless a cause must be traced.")
        self.assertIn("plan weekly 30% used, 0.60× of even pace", us.prompt_line(self.doc(30), CFG))

    def test_an_api_session_shows_the_api_room(self):
        line = us.prompt_line(self.doc(60, api_slice_room=4), CFG, "api")
        self.assertIn("room for 4 more slice runs under the API credit's cap (this session bills the API)", line)
        self.assertEqual(us.session_billing({"CLAUDE_CONFIG_DIR": "/home/u/.claude-api/"}), "api")
        self.assertEqual(us.session_billing({"CLAUDE_CONFIG_DIR": "/home/u/.claude-personal"}), "plan")
        self.assertEqual(us.session_billing({}), "plan")

    def test_inside_the_thresholds_prints_nothing(self):
        for wk in (40, 50, 57.5):                      # 0.8, 1.0, 1.15: the bounds are inside
            self.assertEqual(us.prompt_line(self.doc(wk), CFG), "", wk)

    def test_thresholds_come_from_the_config(self):
        cfg = {**CFG, "prompt_line_over": 1.3, "prompt_line_under": 0.5}
        self.assertEqual(us.prompt_line(self.doc(60), cfg), "")
        self.assertNotEqual(us.prompt_line(self.doc(70), cfg), "")

    def test_stale_or_unknown_prints_nothing(self):
        self.assertEqual(us.prompt_line(self.doc(90, plan_pace=None, plan_unknown="the reading is 2h0m old"), CFG), "")
        self.assertEqual(us.prompt_line(self.doc(90, reading_age_s=4000), CFG), "")


class HostServers(unittest.TestCase):
    GB = 2 ** 30

    def test_the_room_ends_at_the_limit_or_the_memory(self):
        hs = us.host_servers
        for servers, available, cap, room in ((3, 100, 8, 5), (3, 25, 5, 2), (3, 9, 3, 0), (9, 100, 8, -1)):
            d = hs.capacity(servers, available * self.GB, 10 * self.GB, 8)
            self.assertEqual((d["host_server_cap"], d["host_server_room"]), (cap, room), (servers, available))

    def test_one_more_needs_what_the_largest_running_slice_uses(self):
        hs = us.host_servers
        found = {"a": {"worldserver": "1", "db": "2"}, "b": {"worldserver": "3"}, "off": {"db": "4"}}
        used = {"1": 5, "2": 1, "3": 4, "4": 50}
        with mock.patch.object(hs, "containers", lambda: found), mock.patch.object(hs, "available_bytes", lambda: 13 * self.GB), \
                mock.patch.object(hs, "anon_bytes", lambda cid: used[cid] * self.GB):
            doc, names = hs.status(8)
        self.assertEqual((names, doc["host_server_need_gb"], doc["host_server_cap"]), ({"a", "b"}, 6.0, 4))

    def test_memory_files(self):
        hs = us.host_servers
        with tempfile.TemporaryDirectory() as t:
            Path(t, "x").write_text("file 900\nanon 123\nanon_thp 7\n")
            Path(t, "m").write_text("MemTotal: 9 kB\nMemAvailable:   5 kB\n")
            self.assertEqual(hs.anon_bytes("x", (t + "/none/{}", t + "/{}")), 123)
            self.assertEqual(hs.anon_bytes("gone", (t + "/{}",)), 0)
            self.assertEqual(hs.available_bytes(t + "/m"), 5120)


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.t = t
        (t / "state").mkdir()
        self.env = dict(os.environ, RUNTIME_ROOT=str(t / "rt"), WOW_STATE_DIR=str(t / "state"),
                        WOW_TRANSCRIPT_ROOTS=str(t / "cfg" / "projects" / "proj"), PATH=f"{t}/bin:{os.environ['PATH']}",
                        STACK_PROC_ROOT=str(t / "proc"), CLAUDE_CODE_SESSION_ID="")
        (t / "bin").mkdir()
        self.docker(3)

    def docker(self, servers, rc=0):
        """A fake docker: the live stack and `servers` slices, the last without a running worldserver container."""
        names = ["wowmidnight-worldserver", "wow-down-db"] + [f"wow-s{i}-{c}" for i in range(servers) for c in ("worldserver", "db")]
        p = self.t / "bin" / "docker"
        p.write_text("#!/bin/sh\n" + "".join(f"echo id{i} {n}\n" for i, n in enumerate(names)) + f"exit {rc}\n")
        p.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def run_usage(self, *args):
        p = subprocess.run([str(TOOL), *args], capture_output=True, text=True, env=self.env)
        return p.returncode, p.stdout, p.stderr

    def put_reading(self, wk, resets_in):
        (self.t / "state" / "statusline-input.json").write_text(json.dumps(
            {"rate_limits": {"seven_day": {"used_percentage": wk, "resets_at": int(time.time() + resets_in)}}}))

    def put_run(self, name, agent, finished=False, age=0, session="sess"):
        d = self.t / "cfg" / "projects" / "proj" / session / "subagents"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"agent-{name}.jsonl").write_text("{}\n")
        meta = {"agentType": agent, "description": "item 1 run"}
        if finished:
            meta["finished"] = True
        (d / f"agent-{name}.meta.json").write_text(json.dumps(meta))
        if age:
            t = time.time() - age
            os.utime(d / f"agent-{name}.jsonl", (t, t))

    def put_interrupt(self, name):
        row = {"type": "user", "rowSource": "harness", "interruptedBySystem": True,
               "message": {"role": "user", "content": [{"type": "text", "text": "[Request interrupted by user for tool use]"}]}}
        with (self.t / "cfg" / "projects" / "proj" / "sess" / "subagents" / f"agent-{name}.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")

    def test_run_end_finished_interrupted_idle_live(self):
        self.register("sess", os.getpid(), claude_sessions.proc_start(os.getpid()))
        self.put_run("live", "wow_slice")
        self.put_run("quiet", "wow_slice", age=40 * 60)       # a build wait is still live
        self.put_run("done", "wow_slice", finished=True)
        self.put_run("stopped", "wow_slice")
        self.put_interrupt("stopped")
        self.put_run("idle", "wow_slice", age=50 * 60)
        self.assertEqual(self.live(), 2)
        self.put_run("tail", "wow_slice")                     # an interruption row after a transcript longer than the tail read
        p = self.t / "cfg" / "projects" / "proj" / "sess" / "subagents" / "agent-tail.jsonl"
        p.write_text(json.dumps({"type": "assistant", "x": "y" * 20000}) + "\n")
        self.put_interrupt("tail")
        self.assertEqual(self.live(), 2)

    def register(self, session, pid, proc_start):
        d = self.t / "cfg" / "sessions"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{pid}.json").write_text(json.dumps({"pid": pid, "sessionId": session, "procStart": proc_start}))

    def live(self):
        return us.live_slices(time.time(), [str(self.t / "cfg" / "projects" / "proj")], self.t / "rt" / "dispatch")

    def put_dispatched(self, name, agent, pid, proc_start, ended=None):
        d = self.t / "rt" / "dispatch" / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "meta.json").write_text(json.dumps({"agent": agent, "item": 1, "pid": pid, "proc_start": proc_start,
                                                 "ended_at": ended, "session_id": f"sid-{name}"}))

    def test_live_dispatched_slices_count_as_api(self):
        me, start = os.getpid(), claude_sessions.proc_start(os.getpid())
        self.put_dispatched("live", "wow_slice", me, start)
        self.put_dispatched("done", "wow_slice", me, start, ended="2026-12-01T00:00:00Z")
        self.put_dispatched("dead", "wow_slice", 2 ** 22 + 12345, start)
        self.put_dispatched("tool", "wow_tooling", me, start)    # wow_tooling counts nowhere, as Agent-tool runs
        self.put_run("a", "wow_slice", session="headless", age=60)
        n = us.live_slices_split(time.time(), [str(self.t / "cfg" / "projects" / "proj")], self.t / "rt" / "dispatch")
        self.assertEqual(n, {"plan": 1, "api": 1})
        self.register("alive", me, start)
        self.put_reading(30, us.WEEK_S / 2)
        rc, out, err = self.run_usage("pace", "--json")
        d = json.loads(out)
        self.assertEqual((rc, d["live_slices_api"], d["api_slice_room"] == d["api_slice_cap"] - 1), (0, 1, True), err)
        self.assertEqual(d["dispatch_cap_usd"], {"opus": 10, "sonnet": 5})

    def test_agents_lists_dispatched_runs_from_the_registry_and_transcript(self):
        cfg = self.t / "api"
        (cfg / "projects" / "-repo").mkdir(parents=True)
        lines = [{"type": "user", "timestamp": "2026-12-01T10:00:00Z", "message": {"content": "Item 1: go"}},
                 {"type": "assistant", "timestamp": "2026-12-01T10:05:00Z",
                  "message": {"id": "m1", "model": "claude-opus-5-5", "stop_reason": "tool_use",
                              "usage": {"input_tokens": 3, "output_tokens": 40},
                              "content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]}}]
        (cfg / "projects" / "-repo" / "sid-r1.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        d = self.t / "rt" / "dispatch" / "r1"
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps({"agent": "wow_slice", "model": "opus", "item": 1, "session_id": "sid-r1",
                                                "config_dir": str(cfg), "started_at": "2026-12-01T09:59:00Z",
                                                "ended_at": "2026-12-01T10:06:00Z", "cost_usd": 2.5}))
        d = self.t / "rt" / "dispatch" / "r2"     # another item's run, and a run with no transcript yet
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps({"agent": "wow_slice", "item": 2, "session_id": "sid-r2",
                                                "config_dir": str(cfg), "started_at": "2026-12-01T09:59:00Z"}))
        rc, out, err = self.run_usage("agents", "1", "--json")
        rows = json.loads(out)["agents"]
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r["agent_id"], r["agent"], r["route"], r["tool_calls"], r["usd"], r["live"], r["in_main_segment"]),
                         ("dispatch-r1", "wow_slice", "opus", 1, 2.5, False, False))
        self.assertEqual((r["started_at"], r["ended_at"], r["models"][0]["output_tokens"]),
                         ("2026-12-01T10:00:00Z", "2026-12-01T10:05:00Z", 40))
        rc, out, _ = self.run_usage("agents", "2")
        self.assertIn("dispatch-r2 wow_slice other 2026-12-01T09:59:00Z 0s 0 tool calls (dispatched; $ unknown)", out)

    def test_live_slices_follow_the_parent_session(self):
        me = os.getpid()
        start = claude_sessions.proc_start(me)
        dead = 2 ** 22 + 12345   # above pid_max: no such process
        self.register("alive", me, start)
        self.register("reused", os.getppid(), "1")   # a live pid with another start time: a reused pid
        self.register("dead", dead, start)
        for name, session in (("a", "alive"), ("r", "reused"), ("d", "dead")):
            self.put_run(name, "wow_slice", session=session)
        self.assertEqual(self.live(), 1)

    def test_live_slices_with_no_registry_entry_need_a_fresh_transcript(self):
        self.put_run("fresh", "wow_slice", session="headless", age=60)
        self.put_run("old", "wow_slice", session="headless2", age=3600)
        self.assertEqual(self.live(), 1)

    def test_a_live_parent_keeps_a_quiet_run_until_the_idle_cutoff(self):
        self.register("alive", os.getpid(), claude_sessions.proc_start(os.getpid()))
        self.put_run("quiet", "wow_slice", session="alive", age=40 * 60)
        self.put_run("idle", "wow_slice", session="alive", age=3 * 3600)
        self.put_run("stale", "wow_slice", session="alive", age=7 * 3600)
        self.assertEqual(self.live(), 1)

    def test_ledger_add_show_and_cycle(self):
        rc, _, err = self.run_usage("ledger", "add", "--tool", "research", "--cost", "0.25", "--model", "sonnet",
                                    "--note", "q")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.run_usage("ledger", "add", "--tool", "x", "--cost", "-1")[0], 2)
        led = self.t / "rt" / "usage" / "api-ledger.jsonl"
        with led.open("a") as f:
            f.write(json.dumps({"ts": "2020-01-01T00:00:00Z", "tool": "old", "cost_usd": 7.0}) + "\n")
            f.write("not json\n")
        rc, out, _ = self.run_usage("ledger", "show", "--json")
        doc = json.loads(out)
        self.assertEqual((doc["total_usd"], len(doc["rows"])), (7.25, 2))
        self.assertEqual(doc["rows"][0]["tool"], "research")
        self.assertEqual(set(doc["rows"][0]), {"ts", "tool", "cost_usd", "model", "note"})
        rc, out, _ = self.run_usage("ledger", "show", "--cycle", "--json")
        self.assertEqual(json.loads(out)["total_usd"], 0.25)
        rc, out, _ = self.run_usage("ledger", "show", "--cycle")
        self.assertIn("total $0.25 (1 runs, this cycle)", out)

    def test_pace_writes_the_config_and_the_cache(self):
        self.put_reading(30, us.WEEK_S / 2)
        self.put_run("a", "wow_slice")
        self.put_run("b", "wow_slice", finished=True)
        self.put_run("c", "wow_tooling")
        self.put_run("d", "wow_slice", age=7 * 3600)
        self.run_usage("ledger", "add", "--tool", "research", "--cost", "1.5")
        rc, out, err = self.run_usage("pace", "--json")
        self.assertEqual(rc, 0, err)
        d = json.loads(out)
        self.assertAlmostEqual(d["plan_pace"], 0.6, places=2)
        self.assertEqual((d["slice_cap"], d["live_slices"], d["slice_room"]), (5, 1, 4))
        self.assertEqual(d["api_spent"], 1.5)
        cfg = json.loads((self.t / "rt" / "usage" / "api-credit.json").read_text())
        self.assertEqual(cfg["bands"], us.CREDIT_DEFAULTS["bands"])
        self.assertIn("_comment", cfg)
        cache = json.loads((self.t / "state" / "usage-pace.json").read_text())
        self.assertEqual(cache["slice_room"], 4)
        rc, out, _ = self.run_usage("pace")
        self.assertIn("pace 0.60 of even", out)
        self.assertIn("1 live wow_slice runs, cap 5, room 4", out)

    def test_the_server_room_is_apart_from_the_agents(self):
        self.put_reading(30, us.WEEK_S / 2)
        (self.t / "rt" / "usage").mkdir(parents=True)
        cfg = self.t / "rt" / "usage" / "api-credit.json"
        cfg.write_text(json.dumps({"max_servers": 3}))
        d = json.loads(self.run_usage("pace", "--json")[1])
        self.assertEqual((d["host_servers"], d["host_server_cap"], d["host_server_room"], d["slice_room"]), (3, 3, 0, 5))
        self.assertIn("servers: 3 slice worldservers, cap 3, room 0", self.run_usage("pace")[1])
        rc, _, err = self.run_usage("servers", "--start", "new")
        self.assertEqual(rc, 3)
        self.assertIn("no room to start the worldserver of 'new' - servers: 3 slice worldservers, cap 3", err)
        self.assertEqual(self.run_usage("servers", "--start", "s1")[0], 0)      # it runs already
        self.assertEqual(self.run_usage("servers", "--start", "down")[0], 3)    # only its db runs
        self.docker(2)
        self.assertEqual(self.run_usage("servers", "--start", "new")[0], 0)
        self.docker(3, rc=1)                                                    # unknown: no refusal, no number
        self.assertEqual(self.run_usage("servers", "--start", "new")[0], 0)
        self.assertIsNone(json.loads(self.run_usage("pace", "--json")[1])["host_server_room"])

    def proc(self, pid, ppid, comm, start=1):
        d = self.t / "proc" / str(pid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "comm").write_text(comm + "\n")
        (d / "stat").write_text(f"{pid} ({comm}) S {ppid} " + "0 " * 17 + f"{start} 0\n")
        (d / "cmdline").write_text(comm + "\0")

    def test_one_session_has_a_share_of_the_servers(self):
        self.put_reading(30, us.WEEK_S / 2)
        (self.t / "rt" / "usage").mkdir(parents=True)
        (self.t / "rt" / "usage" / "api-credit.json").write_text(json.dumps({"max_servers_per_session": 2}))
        records = self.t / "rt" / "usage" / "servers"
        records.mkdir()
        (records / "s0").write_text("700\n5\nmine\n")
        (records / "s1").write_text("701\n6\nother\n")
        self.docker(3)                                  # s2 has no record
        me = os.getpid()                                # the parent of the tool
        self.proc(me, 700, "bash")
        self.proc(700, 1, "claude", 5)
        d = json.loads(self.run_usage("pace", "--json")[1])
        self.assertEqual((d["host_servers_session"], d["host_server_session_cap"], d["host_server_room"],
                          d["host_server_total_room"]), (1, 2, 1, d["host_server_cap"] - 3))
        self.assertEqual(json.loads(self.run_usage("servers", "--json")[1])["host_server_room"], 1)
        out = self.run_usage("servers")[1]
        self.assertRegex(out, r"session pid 700 mine \(this session\): 1 \(s0\)\n  session pid 701 other: 1 \(s1\)\n"
                              r"  no session record: 1 \(s2\)")
        # a run this session launched as a child counts for it
        self.proc(me, 800, "bash")
        self.proc(800, 700, "claude", 9)
        self.env["CLAUDE_CODE_SESSION_ID"] = "child"
        self.assertEqual(self.run_usage("servers", "--start", "new")[0], 0)
        self.assertEqual((records / "new").read_text(), "700\n5\n\n")
        # no session above the caller: no share
        self.proc(me, 1, "bash")
        d = json.loads(self.run_usage("pace", "--json")[1])
        self.assertEqual((d["host_servers_session"], d["host_server_room"]), (None, d["host_server_total_room"]))

    def test_the_old_ceiling_key_still_loads(self):
        p = self.t / "c.json"
        for doc, want in (({"max_slices": 16}, 16), ({"max_slices": 16, "max_agents": 40}, 40), ({}, 32)):
            p.write_text(json.dumps(doc))
            cfg = us.load_credit(str(p))
            self.assertEqual((cfg["max_agents"], "max_slices" in cfg), (want, False))

    def test_pace_with_a_custom_config_and_no_reading(self):
        (self.t / "rt" / "usage").mkdir(parents=True)
        (self.t / "rt" / "usage" / "api-credit.json").write_text(json.dumps({"monthly_usd": 50}))
        rc, out, _ = self.run_usage("pace", "--json")
        d = json.loads(out)
        self.assertEqual((rc, d["monthly_usd"], d["plan_pace"], d["slice_cap"]), (0, 50.0, None, None))
        rc, out, _ = self.run_usage("pace")
        self.assertIn("pace unknown (no plan reading); no throttling from it", out)
        self.assertIn("no cap", out)

    def test_prompt_line_cli(self):
        self.put_reading(70, us.WEEK_S / 2)             # pace 1.4: over
        rc, out, err = self.run_usage("pace", "--prompt-line")
        self.assertEqual((rc, err), (0, ""))
        self.assertTrue(out.startswith("pace: plan weekly 70% used, 1.40× of even pace;") and out.count("\n") == 1, out)
        self.assertIn("room for 2 more slice runs", out)
        # a fresh cache is reused: the reading changes but the line does not
        self.put_reading(50, us.WEEK_S / 2)
        self.assertEqual(self.run_usage("pace", "--prompt-line")[1], out)
        # an old cache is recomputed: pace 1.0 is inside the thresholds, so nothing
        cache = self.t / "state" / "usage-pace.json"
        doc = json.loads(cache.read_text())
        doc["generated_at"] = us.iso(time.time() - 600)
        cache.write_text(json.dumps(doc))
        self.assertEqual(self.run_usage("pace", "--prompt-line"), (0, "", ""))

    def test_prompt_line_is_silent_on_stale_readings_and_failures(self):
        self.put_reading(90, us.WEEK_S / 2)
        t = time.time() - 7200
        os.utime(self.t / "state" / "statusline-input.json", (t, t))
        self.assertEqual(self.run_usage("pace", "--prompt-line"), (0, "", ""))
        (self.t / "state" / "usage-pace.json").unlink()
        (self.t / "rt" / "usage" / "api-credit.json").write_text(json.dumps({"tz": "Not/AZone"}))
        self.put_reading(90, us.WEEK_S / 2)
        self.assertEqual(self.run_usage("pace", "--prompt-line"), (0, "", ""))

    def test_now_without_a_five_hour_window(self):
        self.put_reading(12, 86400)
        rc, out, _ = self.run_usage("now")
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("wk 12% (resets 1d0h)") or out.startswith("wk 12% (resets 23h"), out)
        d = json.loads(self.run_usage("now", "--json")[1])
        self.assertIsNone(d["h5"])
        self.assertIsNone(d["h5_resets_in_s"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
