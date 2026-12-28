#!/usr/bin/env python3
"""Offline tests of the plan offers (tools/lib/claude_offers.py) and the pace built on them: no network, no model."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

TOOL = Path(__file__).resolve().parents[1] / "usage"
_loader = importlib.machinery.SourceFileLoader("usage_tool", str(TOOL))
_spec = importlib.util.spec_from_loader("usage_tool", _loader)
us = importlib.util.module_from_spec(_spec)
_loader.exec_module(us)
co = us.claude_offers
CFG = dict(us.CREDIT_DEFAULTS)


def la(*a):
    return datetime(*a, tzinfo=ZoneInfo("America/Los_Angeles")).timestamp()


START, END = la(2026, 12, 21, 11), la(2026, 12, 28, 11)
DEADLINE, PROMO_END = la(2026, 12, 24, 23, 59), la(2027, 1, 3, 16)


def reset(end=DEADLINE, **kw):
    return {"id": f"r{int(end)}", "kind": "reset", "scope": "all", "title": "reset", "start_ts": None, "end_ts": end,
            "multiplier": None, "applies": True, "url": "https://support.claude.com/en/articles/1-x", **kw}


def promo(end=PROMO_END, **kw):
    return {**reset(end), "id": "m", "kind": "multiplier", "multiplier": 2, "start_ts": START, **kw}


def offers(*rows, **kw):
    return {**co.load(os.devnull), "offers": list(rows), **kw}


def pace(wk, now, doc=None, end=END, age=10, rows=()):
    q = {"h5": None, "h5_resets_at": None, "wk": wk, "wk_resets_at": int(end), "age_s": age}
    return us.pace_data(q, CFG, list(rows), 0, now, doc)


class Pace(unittest.TestCase):
    NOW = la(2026, 12, 23, 11)     # 48 of 168 h

    def test_no_offers_is_the_plain_week(self):
        self.assertAlmostEqual(pace(75, self.NOW)["plan_pace"], 75 / (100 * 48 / 168), places=3)

    def test_a_held_reset_doubles_the_week_and_sets_a_deadline(self):
        d = pace(75, self.NOW, offers(reset()))
        self.assertAlmostEqual(d["plan_pace"], 75 / (200 * 48 / 168), places=3)
        self.assertEqual(d["plan_spend_by"], us.iso(DEADLINE))
        self.assertFalse(d["reset_due"])
        # little used close to the deadline: the deadline decides
        late = pace(40, la(2026, 12, 24, 12), offers(reset()))
        self.assertLess(late["plan_pace"], 0.5)

    def test_a_reset_that_expires_after_the_week_adds_nothing_yet(self):
        d = pace(75, self.NOW, offers(reset(END + 86400)))
        self.assertAlmostEqual(d["plan_pace"], pace(75, self.NOW)["plan_pace"])
        self.assertIsNotNone(d["reset_notice"])

    def test_a_used_reset_counts_the_percent_before_it(self):
        used = la(2026, 12, 24, 9)
        doc = offers(reset(used_ts=used), resets_used=[{"ts": used, "before": 98.0, "after": 0.0, "offer": "x"}])
        now = la(2026, 12, 25, 11)
        d = pace(20, now, doc)
        self.assertAlmostEqual(d["plan_pace"], 118 / (198 * 96 / 168), places=3)
        self.assertIsNone(d["reset_notice"])
        # the next week starts clean
        self.assertAlmostEqual(pace(50, END + us.WEEK_S / 2, doc, END + us.WEEK_S)["plan_pace"], 1.0)

    def test_an_expired_reset_drops_out(self):
        now = DEADLINE + 60
        self.assertEqual(pace(75, now, offers(reset()))["plan_pace"], pace(75, now)["plan_pace"])

    def test_a_promotion_ending_inside_the_week_ends_the_spending_there(self):
        now, end = la(2026, 12, 31, 11), la(2027, 1, 4, 11)
        d = pace(50, now, offers(promo()), end)
        self.assertAlmostEqual(d["plan_pace"], 50 / (100 * 72 / 149), places=3)
        self.assertEqual((d["promo_multiplier"], d["plan_spend_by"]), (2, us.iso(PROMO_END)))
        after = pace(50, PROMO_END + 60, offers(promo()), end)
        self.assertIsNone(after["promo_multiplier"])
        self.assertEqual(after["plan_spend_by"], us.iso(end))

    def test_offers_of_other_limits_or_plans_do_not_pace(self):
        plain = pace(75, self.NOW)["plan_pace"]
        for o in (reset(scope="model"), reset(scope="five_hour"), reset(applies=False), reset(start_ts=self.NOW + 60)):
            d = pace(75, self.NOW, offers(o))
            self.assertEqual((d["plan_pace"], d["reset_notice"]), (plain, None), o)

    def test_reset_due(self):
        self.assertTrue(pace(96, self.NOW, offers(reset()))["reset_due"])
        d = pace(30, DEADLINE - 3600, offers(reset()))
        self.assertTrue(d["reset_due"])
        self.assertIn("Thu Dec 24 23:59 PST", d["reset_notice"])
        self.assertFalse(pace(96, self.NOW, offers(reset()), age=9999)["reset_due"])   # a stale percent says nothing

    def test_marks_overrule_the_detection(self):
        r = reset(used_ts=self.NOW - 60)
        self.assertEqual(co.held_resets(offers(r), self.NOW), [])
        self.assertEqual(len(co.held_resets(offers(r, marks={r["id"]: "held"}), self.NOW)), 1)
        self.assertEqual(co.held_resets(offers(reset(), marks={r["id"]: "used"}), self.NOW), [])


class SliceCap(unittest.TestCase):
    """0.5 percent per slice-hour at the normal rate, 0.25 under the 2x promotion."""
    BURN = {"cost": 0.5}

    def cap(self, wk, now, *rows, **kw):
        return pace(wk, now, offers(*rows, burn=self.BURN), **kw)["slice_cap"]

    def test_the_cap_is_what_uses_the_week_up(self):
        half = START + us.WEEK_S / 2                                    # 84 h left
        self.assertEqual(self.cap(50, half), 2)                         # 0.60 per hour / 0.5
        self.assertEqual(self.cap(50, half, promo()), 3)                # / 0.25
        self.assertEqual(self.cap(0, half, promo()), 5)
        self.assertEqual(self.cap(100, half), CFG["min_slices"])
        self.assertEqual(self.cap(10, END - 7200, promo()), CFG["max_agents"])

    def test_a_held_and_then_used_reset(self):
        now = la(2026, 12, 23, 11)                                      # 120 h left
        self.assertEqual(self.cap(75, now, promo(), reset()), 5)        # 125 left: 1.04 per hour
        self.assertEqual(self.cap(75, now, promo()), 1)                 # 25 left: 0.21 per hour
        used = la(2026, 12, 24, 7)                                      # 100 h left
        doc = offers(promo(), reset(used_ts=used), burn=self.BURN,
                     resets_used=[{"ts": used, "before": 97.0, "after": 0.0, "offer": "x"}])
        self.assertEqual(pace(0, used + 60, doc)["slice_cap"], 5)       # 1.0 per hour / 0.25, rounded up
        d = pace(75, now, offers(promo(), reset(), burn=self.BURN))
        self.assertEqual((d["plan_need_by"], d["plan_spend_by"]), (us.iso(END), us.iso(DEADLINE)))
        late = la(2026, 12, 24, 17, 59)                                 # 6 h to the deadline, 40 left
        self.assertEqual(self.cap(60, late, promo(), reset()), 27)      # 6.67 per hour / 0.25

    def late_week(self, live, wk=72, hours=1.4, *rows, **cfg):
        """The end of a week at 0.32 percent per slice-hour."""
        q = {"h5": None, "h5_resets_at": None, "wk": wk, "wk_resets_at": int(END), "age_s": 10}
        return us.pace_data(q, {**CFG, **cfg}, [], {"plan": live, "api": 9}, END - hours * 3600,
                            offers(*rows, burn={"cost": 0.32}))

    def test_the_ceiling_says_that_it_decides_and_what_expires(self):
        d = self.late_week(16)                                          # needs 20 per hour: 63 runs
        self.assertEqual((d["slice_cap"], d["slice_room"], d["capped_by"]), (32, 16, "max_agents"))
        self.assertEqual((d["projected_wk_at_reset"], d["projected_wk_at_cap"]), (79.2, 86.3))
        self.assertIn("ends near 79% at the reset with the 16 live runs, 86% with 32", us.allowance_line(d))
        d = self.late_week(16, max_agents=100)
        self.assertEqual((d["slice_cap"], d["capped_by"], d["projected_wk_at_cap"]), (63, "allowance", 100))

    def test_the_line_comes_early_only_for_more_than_ten_percent_unused(self):
        # 100 h left at 40 percent: 0.32 * 100 = 32 per run
        d = self.late_week(1, 40, 100)
        self.assertEqual((d["slice_cap"], d["projected_wk_at_reset"]), (2, 72.0))
        self.assertIn("ends near 72%", us.allowance_line(d))
        self.assertEqual(us.allowance_line(self.late_week(1, 60, 100)), "")         # 92: 8 unused
        self.assertEqual(us.allowance_line(self.late_week(2, 40, 100)), "")
        self.assertEqual(us.allowance_line(pace(40, START + us.WEEK_S / 2)), "")    # nothing measured

    def test_the_projection_counts_a_held_reset(self):
        d = self.late_week(1, 60, 100, reset(END - 60))
        self.assertEqual((d["plan_allowance"], d["projected_wk_at_reset"]), (200, 92.0))
        self.assertIn("ends near 92% of 200% (a held reset included)", us.allowance_line(d))

    def test_the_projection_follows_a_promotions_start_and_end(self):
        now = END - 10 * 3600
        for row, use in ((promo(now + 4 * 3600), 4 * 0.25 + 6 * 0.5),
                         (promo(start_ts=now + 4 * 3600), 4 * 0.5 + 6 * 0.25)):
            self.assertAlmostEqual(co.slice_use(offers(row, burn=self.BURN), now, END), use)
        self.assertIsNone(co.slice_use(offers(), now, END))

    def test_a_promotions_start_changes_the_use_per_run_at_once(self):
        # 4 runs at 0.5 per hour: 2 percent an hour before the start, 1 after it
        s = START + 86400
        rows = [{"ts": s + i * 3600, "wk": w, "resets_at": int(END)} for i, w in ((-2, 10), (-1, 12), (0, 14), (1, 15), (2, 16))]
        doc = offers(promo(start_ts=s), readings=rows)
        doc["burn"] = co.measure_burn(doc, [(s - 9999, s + 9999)] * 4, s + 7200)
        self.assertEqual(doc["burn"]["cost"], 0.5)
        self.assertEqual([co.burn_per_slice_h(doc, t) for t in (s - 1, s, PROMO_END - 1, PROMO_END)], [0.5, 0.25, 0.25, 0.5])

    def test_a_promotion_ending_in_the_week_doubles_the_cost_after_it(self):
        end = la(2027, 1, 4, 11)
        self.assertEqual(self.cap(90, PROMO_END - 10 * 3600, promo(), end=end), 4)
        self.assertEqual(self.cap(95, PROMO_END + 60, promo(), end=end), 1)

    def test_no_measurement_falls_back_to_the_bands_and_a_stale_reading_has_no_cap(self):
        now = START + us.WEEK_S / 2
        self.assertEqual(pace(60, now, offers())["slice_cap"], us.slice_cap(1.2, CFG))
        self.assertIsNone(self.cap(60, now, age=9999))

    def test_measure_burn(self):
        t0, e = START + 3600, int(END)
        rows = [{"ts": t0 + i * 3600, "wk": w, "resets_at": e} for i, w in enumerate((10, 11, 12, 0, 1))]
        runs = [(t0 - 9999, t0 + 4 * 3600)] * 4
        doc = offers(promo(), readings=rows)
        b = co.measure_burn(doc, runs, t0 + 4 * 3600)                   # the fall is skipped: 3 percent in 3 h of 4 runs
        self.assertEqual((b["cost"], b["used"], b["slice_hours"]), (0.5, 3.0, 12.0))
        self.assertAlmostEqual(co.burn_per_slice_h({**doc, "burn": b}, t0), 0.25)
        self.assertAlmostEqual(co.burn_per_slice_h({**doc, "burn": b}, PROMO_END + 1), 0.5)
        self.assertIsNone(co.measure_burn(doc, runs[:1], t0 + 4 * 3600))    # 3 slice-hours
        self.assertIsNone(co.measure_burn(doc, runs, t0 + 48 * 3600))       # out of the window

    def test_plan_slice_runs(self):
        with tempfile.TemporaryDirectory() as t:
            for cfg, agent in ((".claude-personal", "wow_slice"), (".claude-personal", "Explore"), (".claude-api", "wow_slice")):
                d = Path(t, cfg, "projects", "p", agent, "subagents")
                d.mkdir(parents=True)
                (d / "agent-x.jsonl").write_text('{"type": "x"}\n{"timestamp": "2026-12-23T10:00:00Z"}\n')
                (d / "agent-x.meta.json").write_text(json.dumps({"agentType": agent}))
                os.utime(d / "agent-x.jsonl", (2e9, 2e9))
            roots = [str(Path(t, c, "projects", "p")) for c in (".claude-personal", ".claude-api")]
            self.assertEqual(us.plan_slice_runs(1e9, roots), [(us._ts("2026-12-23T10:00:00Z"), 2e9)])
            self.assertEqual(us.plan_slice_runs(2.1e9, roots), [])


class Readings(unittest.TestCase):
    def test_a_fall_inside_the_window_is_a_used_reset(self):
        doc = offers(reset())
        self.assertFalse(co.add_reading(doc, 97.0, int(END), la(2026, 12, 24, 8)))
        self.assertTrue(co.add_reading(doc, 0.4, int(END), la(2026, 12, 24, 8, 10)))
        self.assertEqual(doc["resets_used"][0]["before"], 97.0)
        self.assertEqual(co.held_resets(doc, la(2026, 12, 24, 9)), [])

    def test_a_new_week_and_noise_are_not(self):
        doc = offers(reset())
        co.add_reading(doc, 97.0, int(END), END - 60)
        self.assertFalse(co.add_reading(doc, 0.0, int(END + us.WEEK_S), END + 60))
        self.assertFalse(co.add_reading(doc, 1.0, int(END + us.WEEK_S), END + 120))
        self.assertFalse(co.add_reading(doc, 0.2, int(END + us.WEEK_S), END + 180))
        self.assertEqual(doc["resets_used"], [])


    def test_the_account_reading_beats_an_idle_sessions_redraw(self):
        now = la(2026, 12, 24, 9)
        q = {"h5": None, "h5_resets_at": None, "wk": 97.0, "wk_resets_at": int(END), "age_s": 1}
        doc = offers(readings=[{"ts": now - 300, "wk": 1.0, "resets_at": int(END)}])
        self.assertEqual(us.pace_quota(q, doc, now)["wk"], 1.0)
        self.assertEqual(us.pace_quota(None, doc, now)["age_s"], 300)
        self.assertIs(us.pace_quota(q, doc, now + 900), q)
        self.assertIs(us.pace_quota(q, offers(), now), q)


class Pages(unittest.TestCase):
    URL = "https://support.claude.com/en/articles/19-usage-promotion"
    QUOTE = "Use your reset by December 24 at 11:59pm PT."
    TEXT = "Who gets it? " + QUOTE + " Unused resets expire."

    def row(self, **kw):
        return {"kind": "reset", "title": "t", "start": None, "end": "2026-12-24T23:59:00-08:00", "multiplier": None,
                "scope": "all", "applies": True, "quote": self.QUOTE, **kw}

    def test_valid_offers(self):
        ok = co.valid_offers([self.row()], self.URL, self.TEXT)
        self.assertEqual(ok[0]["end_ts"], DEADLINE)
        bad = [self.row(quote="Use your reset whenever you like, forever."), self.row(quote="PT"),
               self.row(end="2026-12-24T23:59:00"), self.row(end="soon"), self.row(kind="gift"), self.row(scope="x"),
               self.row(start="2025-01-01T00:00:00Z"), self.row(kind="multiplier", multiplier=1),
               self.row(kind="multiplier", multiplier=50), "text"]
        self.assertEqual(co.valid_offers(bad, self.URL, self.TEXT), [])

    def test_sitemap_and_notice_links(self):
        xml = "".join(f"<url><loc>https://support.claude.com/{u}</loc>\n<lastmod>2026-12-21T00:00:00Z</lastmod></url>"
                      for u in ("en/articles/1-usage-promotion", "de/articles/1-usage-promotion", "en/articles/2-billing",
                                "en/articles/3-why-is-a-coupon-or-promotion-missing", "en/articles/4-what-is-a-limit-reset"))
        self.assertEqual([u.rsplit("/", 1)[1] for u in co.sitemap_articles(xml)],
                         ["1-usage-promotion", "4-what-is-a-limit-reset"])
        self.assertEqual(co.notice_links(["2x until Jan 3 · Terms apply: clau.de/2x-terms", "see evil.example/x"]),
                         ["https://clau.de/2x-terms"])

    def refresh(self, path, lastmod, extract):
        xml = f"<loc>{self.URL}</loc><lastmod>{lastmod}</lastmod>".encode()

        def get(url, headers=None, timeout=30):
            return 200, xml if url == co.SITEMAP_URL else self.TEXT.encode(), {}, url
        with mock.patch.object(co, "http_get", get), mock.patch.object(co, "extract", extract):
            return co.refresh(path, "/nonexistent", force=True, now=la(2026, 12, 23))

    def test_an_article_is_read_once_per_change_and_a_failure_keeps_the_offers(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "offers.json")
            extract = mock.Mock(side_effect=lambda url, text, *a: co.valid_offers([self.row()], url, text))
            doc = self.refresh(path, "A", extract)
            self.assertEqual(len(doc["offers"]), 1)
            self.assertIn("usage", doc["errors"])           # no login: that source fails alone
            self.assertNotIn("pages", doc["errors"])
            self.refresh(path, "A", extract)
            self.assertEqual(extract.call_count, 1)
            doc["offers"][0]["used_ts"] = 5
            co.save(path, doc)
            doc = self.refresh(path, "B", extract)
            self.assertEqual((extract.call_count, doc["offers"][0]["used_ts"]), (2, 5))
            doc = self.refresh(path, "C", mock.Mock(side_effect=OSError("down")))
            self.assertEqual((len(doc["offers"]), "down" in doc["errors"]["pages"]), (1, True))
            doc = self.refresh(path, "C", extract)           # the failed article is read again
            self.assertEqual((extract.call_count, doc["errors"].get("pages")), (3, None))


class Cli(unittest.TestCase):
    def test_marks_prompt_line_and_one_notification(self):
        with tempfile.TemporaryDirectory() as t:
            now = us.time.time()
            state, rt, bin_ = Path(t, "state"), Path(t, "rt", "usage"), Path(t, "bin")
            for d in (state, rt, bin_):
                d.mkdir(parents=True)
            r = reset(now + 3600)
            idle = {"usage": now + 9999, "pages": now + 9999}
            (rt / "offers.json").write_text(json.dumps(offers(r, due=idle)))
            (state / "statusline-input.json").write_text(json.dumps(
                {"rate_limits": {"seven_day": {"used_percentage": 50, "resets_at": int(now + us.WEEK_S / 2)}}}))
            (bin_ / "notify-send").write_text(f"#!/bin/sh\necho sent >>{t}/sent\n")
            (bin_ / "notify-send").chmod(0o755)
            env = dict(os.environ, RUNTIME_ROOT=str(rt.parent), WOW_STATE_DIR=str(state), WOW_TRANSCRIPT_ROOTS="",
                       PATH=f"{bin_}:{os.environ['PATH']}", CLAUDE_CONFIG_DIR="/x/.claude-personal")

            def run(*a):
                p = subprocess.run([str(TOOL), *a], capture_output=True, text=True, env=env)
                return p.returncode, p.stdout
            self.assertIn("free limit reset expires", run("pace", "--prompt-line")[1])
            run("offers", "refresh")
            run("offers", "refresh")
            self.assertEqual(Path(t, "sent").read_text(), "sent\n")
            self.assertIn("  held  ", run("offers")[1])
            self.assertEqual(run("offers", "used", "nope")[0], 2)
            self.assertIn("  used  ", run("offers", "used", r["id"])[1])
            self.assertIsNone(json.loads(run("pace", "--json")[1])["reset_notice"])
            self.assertIn("  held  ", run("offers", "auto", r["id"])[1])


if __name__ == "__main__":
    sys.exit(unittest.main())
