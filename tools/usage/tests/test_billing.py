"""Offline tests of the billing policy: billing_choice branches, per-billing slice caps, the override
resolution, the API session ledger delta and the `usage session` launcher. No model call.

Run: python3 tools/usage/tests/test_billing.py (tools/usage/tests/selftest.sh runs it).
"""
import importlib.machinery
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "usage"
sys.path.insert(0, str(HERE.parents[1] / "lib"))
import claude_billing  # noqa: E402

_loader = importlib.machinery.SourceFileLoader("usage_tool_b", str(TOOL))
_spec = importlib.util.spec_from_loader("usage_tool_b", _loader)
us = importlib.util.module_from_spec(_spec)
_loader.exec_module(us)

LA = ZoneInfo("America/Los_Angeles")
CFG = dict(us.CREDIT_DEFAULTS)
H = 3600


def la(*a):
    return datetime(*a, tzinfo=LA).timestamp()


def quota(wk, resets_in, now):
    return {"h5": None, "h5_resets_at": None, "wk": wk, "wk_resets_at": int(now + resets_in), "age_s": 10}


def row(ts, cost):
    return {"ts": us.iso(ts), "ts_s": ts, "cost_usd": cost}


MID = la(2026, 12, 25)    # 15 of 31 days into the Dec 10 - Jan 10 cycle: 17 days to the refill


class BillingChoice(unittest.TestCase):
    def doc(self, wk, resets_in, spent, now=MID, cfg=None, live=0):
        return us.pace_data(quota(wk, resets_in, now), cfg or CFG, [row(now - 10, spent)], live, now)

    def test_even_rule_api_when_further_behind(self):
        d = self.doc(wk=60, resets_in=us.WEEK_S / 2, spent=20)         # plan 1.2, api 0.2
        self.assertEqual(d["billing_choice"], "api")
        self.assertIn("behind the plan's", d["billing_reason"])

    def test_even_rule_plan_when_it_is_further_behind(self):
        d = self.doc(wk=20, resets_in=us.WEEK_S / 2, spent=90)         # plan 0.4, api ~0.93
        self.assertEqual((d["billing_choice"], d["api_pace"] < 1.0), ("plan", True))

    def test_ceiling_blocks_api_even_when_the_plan_is_further_over(self):
        d = self.doc(wk=95, resets_in=us.WEEK_S / 2, spent=115)        # plan 1.9, api 1.19 > 1.1
        self.assertEqual(d["billing_choice"], "plan")
        self.assertIn("over the ceiling", d["billing_reason"])
        cfg = {**CFG, "api_pace_ceiling": 1.5}
        self.assertEqual(self.doc(wk=95, resets_in=us.WEEK_S / 2, spent=115, cfg=cfg)["billing_choice"], "api")

    def test_floor_blocks_api(self):
        d = self.doc(wk=95, resets_in=us.WEEK_S / 2, spent=196, cfg={**CFG, "api_pace_ceiling": 99})
        self.assertEqual(d["billing_choice"], "plan")
        self.assertIn("left, at most", d["billing_reason"])

    def test_plan_spend_down_chooses_plan_near_the_week_reset(self):
        # api is further behind (0.05) but the plan week resets in 12 h with the plan under pace (0.8)
        d = self.doc(wk=90 * 0.8, resets_in=12 * H, spent=10)
        self.assertEqual(d["plan_pace"] < 1.0, True)
        self.assertEqual(d["billing_choice"], "plan")
        self.assertIn("spend it down", d["billing_reason"])
        # a week reset further than 24 h away does not spend down
        d = self.doc(wk=60, resets_in=us.WEEK_S / 2, spent=10)
        self.assertEqual(d["billing_choice"], "api")

    def test_plan_spend_down_needs_the_plan_under_pace(self):
        d = self.doc(wk=99, resets_in=12 * H, spent=300 * 0 + 5)       # plan > 1: not a spend-down
        self.assertNotIn("spend it down", d["billing_reason"])

    def test_api_spend_down_chooses_api_near_the_refill(self):
        now = la(2027, 1, 8)                                           # 2 days to the refill
        d = us.pace_data(quota(10, us.WEEK_S / 2, now), CFG, [row(now - 10, 150)], 0, now)   # plan 0.2, api 0.8
        self.assertEqual(d["billing_choice"], "api")
        self.assertIn("refills in", d["billing_reason"])
        self.assertIn("spend it down", d["billing_reason"])

    def test_api_spend_down_not_when_api_is_over_pace(self):
        now = la(2027, 1, 8)
        d = us.pace_data(quota(10, us.WEEK_S / 2, now), CFG, [row(now - 10, 190)], 0, now)   # api 1.0+
        self.assertEqual(d["billing_choice"], "plan")

    def test_both_spend_downs_pick_the_one_further_behind(self):
        now = la(2027, 1, 8)
        cfg = CFG
        # plan week resets in 10 h: plan pace 0.9; api pace 0.5
        q = quota(0.9 * 100 * (1 - 10 * H / us.WEEK_S), 10 * H, now)
        d = us.pace_data(q, cfg, [row(now - 10, 95)], 0, now)
        self.assertEqual((d["billing_choice"], "both spend down" in d["billing_reason"]), ("api", True))
        q = quota(0.3 * 100 * (1 - 10 * H / us.WEEK_S), 10 * H, now)
        d = us.pace_data(q, cfg, [row(now - 10, 95)], 0, now)
        self.assertEqual((d["billing_choice"], "both spend down" in d["billing_reason"]), ("plan", True))

    def test_unknown_plan_pace_counts_as_even(self):
        d = us.pace_data(None, CFG, [row(MID - 10, 20)], 0, MID)
        self.assertEqual((d["billing_choice"], d["plan_resets_in_h"]), ("api", None))

    def test_the_keys_are_in_the_document(self):
        d = self.doc(wk=30, resets_in=us.WEEK_S / 2, spent=1)
        for k in ("billing_choice", "billing_reason", "slice_cap", "slice_room", "api_slice_cap", "api_slice_room",
                  "live_slices", "live_slices_plan", "live_slices_api", "billing_config"):
            self.assertIn(k, d)
        self.assertEqual(d["billing_config"]["sessions"], "plan")


class SliceCaps(unittest.TestCase):
    def test_api_cap_uses_the_api_pace_and_api_bands(self):
        cfg = {**CFG, "api_bands": [[1.0, 4]], "base_slices": 3}
        d = us.pace_data(quota(60, us.WEEK_S / 2, MID), cfg, [row(MID - 10, 20)], {"plan": 2, "api": 1}, MID)
        self.assertEqual((d["slice_cap"], d["api_slice_cap"]), (2, 7))     # plan 1.2 -> band [1.3, -1]
        self.assertEqual((d["live_slices"], d["live_slices_plan"], d["live_slices_api"]), (3, 2, 1))
        self.assertEqual((d["slice_room"], d["api_slice_room"]), (0, 6))

    def test_api_cap_is_known_when_the_plan_pace_is_not(self):
        d = us.pace_data(None, CFG, [], {"plan": 0, "api": 0}, MID)
        self.assertEqual((d["slice_cap"], d["slice_room"]), (None, None))
        self.assertIsNotNone(d["api_slice_cap"])

    def test_a_bare_count_is_a_plan_count(self):
        d = us.pace_data(quota(30, us.WEEK_S / 2, MID), CFG, [], 2, MID)
        self.assertEqual((d["live_slices_plan"], d["live_slices_api"], d["live_slices"]), (2, 0, 2))

    def test_a_run_counts_under_its_parent_config_dir(self):
        with tempfile.TemporaryDirectory() as t:
            roots = []
            for cfgname in (".claude-api", ".claude-personal"):
                proj = Path(t) / cfgname / "projects" / "proj"
                d = proj / "sess" / "subagents"
                d.mkdir(parents=True)
                (d / "agent-a.jsonl").write_text("{}\n")
                (d / "agent-a.meta.json").write_text(json.dumps({"agentType": "wow_slice"}))
                roots.append(str(proj))
            # An empty dispatch registry: the real one counts the machine's own live runs.
            with mock.patch.object(us, "dispatch_dir", return_value=Path(t) / "dispatch"):
                self.assertEqual(us.live_slices_split(time.time(), roots), {"plan": 1, "api": 1})
                self.assertEqual(us.live_slices(time.time(), roots), 2)


class Resolve(unittest.TestCase):
    DOC = {"billing_choice": "api", "billing_reason": "r", "billing_config": {"research": "plan", "sessions": "auto"}}

    def test_flag_beats_everything(self):
        c = claude_billing.resolve("research", "api", env={"WOW_CLAUDE_BILLING": "plan"}, doc=self.DOC)
        self.assertEqual((c.billing, c.doc), ("api", None))

    def test_env_beats_config(self):
        c = claude_billing.resolve("research", "auto", env={"WOW_CLAUDE_BILLING": "api"}, doc=self.DOC)
        self.assertEqual(c.billing, "api")

    def test_config_beats_the_choice(self):
        self.assertEqual(claude_billing.resolve("research", None, env={}, doc=self.DOC).billing, "plan")

    def test_auto_config_falls_to_the_choice(self):
        c = claude_billing.resolve("sessions", None, env={"WOW_CLAUDE_BILLING": "auto"}, doc=self.DOC)
        self.assertEqual((c.billing, c.reason), ("api", "r"))

    def test_unreadable_pace_is_plan(self):
        self.assertEqual(claude_billing.resolve("research", None, env={}, usage_argv=["/nonexistent"]).billing, "plan")

    def test_explicit_choice_never_runs_usage(self):
        c = claude_billing.resolve("research", "plan", usage_argv=["/nonexistent"], env={})
        self.assertEqual(c.billing, "plan")


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        (self.t / "state").mkdir()
        (self.t / "bin").mkdir()
        self.env = dict(os.environ, RUNTIME_ROOT=str(self.t / "rt"), WOW_STATE_DIR=str(self.t / "state"),
                        WOW_TRANSCRIPT_ROOTS=str(self.t / "none"), HOME=str(self.t / "home"),
                        PATH=f"{self.t / 'bin'}{os.pathsep}{os.environ['PATH']}")
        self.env.pop("WOW_CLAUDE_BILLING", None)
        self.env.pop("CLAUDE_CONFIG_DIR", None)
        self.env["ANTHROPIC_API_KEY"] = "k"

    def tearDown(self):
        self.tmp.cleanup()

    def usage(self, *args):
        p = subprocess.run([str(TOOL), *args], capture_output=True, text=True, env=self.env)
        return p.returncode, p.stdout, p.stderr

    def fake(self, name):
        path = self.t / "bin" / name
        path.write_text('#!/bin/sh\necho "' + name + ' cfg=$CLAUDE_CONFIG_DIR key=$ANTHROPIC_API_KEY args=$*"\n')
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def rows(self):
        p = self.t / "rt" / "usage" / "api-ledger.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def test_ledger_session_writes_only_the_delta(self):
        for cost in ("0.5", "0.5", "1.25", "1.25"):
            self.assertEqual(self.usage("ledger", "session", "--session", "s1", "--cost", cost, "--model", "m")[0], 0)
        self.assertEqual([r["cost_usd"] for r in self.rows()], [0.5, 0.75])
        self.assertEqual({r["tool"] for r in self.rows()}, {"session"})
        self.assertEqual(set(self.rows()[0]), {"ts", "tool", "cost_usd", "model", "note"})

    def test_ledger_session_marks_are_per_session_and_a_lower_cost_restarts_the_counter(self):
        self.usage("ledger", "session", "--session", "a", "--cost", "2")
        self.usage("ledger", "session", "--session", "b", "--cost", "3")
        self.usage("ledger", "session", "--session", "a", "--cost", "1")      # below the mark: a restarted counter, all new
        self.usage("ledger", "session", "--session", "a", "--cost", "1.5")
        self.assertEqual([(r["note"], r["cost_usd"]) for r in self.rows()], [("a", 2.0), ("b", 3.0), ("a", 1.0), ("a", 0.5)])
        self.assertEqual(self.usage("ledger", "session", "--session", "../x", "--cost", "1")[0], 2)

    def test_session_explicit_api_and_plan(self):
        self.fake("claude-api")
        self.fake("claude")
        rc, out, err = self.usage("session", "--billing", "api", "--bg", "-p", "hi")
        self.assertEqual((rc, out.strip()), (0, "claude-api cfg= key=k args=--model opus --bg -p hi"), err)
        rc, out, err = self.usage("session", "--billing", "api", "--model", "sonnet", "-p", "hi")
        self.assertEqual(out.strip(), "claude-api cfg= key=k args=--model sonnet -p hi")
        self.assertIn("usage session: api (explicit flag)", err)
        rc, out, err = self.usage("session", "--billing=plan", "-p", "hi")
        self.assertEqual(out.strip(), f"claude cfg={self.t / 'home' / '.claude-personal'} key= args=-p hi")
        self.assertIn("usage session: plan (explicit flag)", err)

    def test_session_auto_follows_the_policy_and_the_config(self):
        self.fake("claude-api")
        self.fake("claude")
        rc, out, err = self.usage("session", "x")             # the default config: billing.sessions plan
        self.assertTrue(out.startswith("claude "), (out, err))
        self.assertIn("config's billing.sessions", err)
        (self.t / "rt" / "usage" / "api-credit.json").write_text(json.dumps({"billing": {"sessions": "auto"}}))
        rc, out, err = self.usage("session", "x")             # no reading, no spend: api pace 0.0 < 1.0
        self.assertTrue(out.startswith("claude-api"), (out, err))
        self.env["WOW_CLAUDE_BILLING"] = "api"
        self.assertTrue(self.usage("session", "x")[1].startswith("claude-api"))

    def test_session_falls_back_to_plan_without_the_wrapper(self):
        self.fake("claude")
        self.env["PATH"] = f"{self.t / 'bin'}:/usr/bin:/bin"
        rc, out, err = self.usage("session", "--billing", "api")
        self.assertTrue(out.startswith("claude "), (out, err))
        self.assertIn("claude-api is not on PATH", err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
