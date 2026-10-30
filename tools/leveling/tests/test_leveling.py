"""Offline fixture test for tools/leveling/leveling: a fake observe serves six synthetic bots (one per
cause class) and the oracle scripts run over the CLI's own dump. No docker, no network, no model.

Run: uv run --quiet --with pytest python -m pytest -q -p no:cacheprovider tools/leveling/tests
"""
import calendar
import json
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CLI = ROOT / "tools" / "leveling" / "leveling"
XP = ROOT / "data" / "gt" / "xp.txt"
ORACLE = HERE / "oracle"

RH_HEAD = ("guid name class route_key map_id entered exited active_ms level_entry xp_entry level_exit xp_exit "
           "steps_executed steps_skipped quests_accepted quests_completed given_up_fatal given_up_other deaths "
           "exit_reason").split()
# 2026-10-24 12:00 PDT = 19:00 UTC (PDT = UTC-7 until 2026-11-01)
T_EXIT = calendar.timegm((2026, 10, 24, 19, 0, 0))

# name, level, hours, xp gained within the level, steps, quests completed, deaths, route_key
#                 hand-computed (XP/h = xp/hours; class by first matching rule)
BOTS = [
    # Prod:  40000/10 = 4000 XP/h >= 3000                                   -> productive
    ("Prod", 20, 10, 40000, 100, 20, 0, r"Guides\Zone\Westfall"),
    # Dead:  1000/4 = 250 XP/h; 100 deaths/4 h = 25/h > 20                  -> death loop
    ("Dead", 25, 4, 1000, 200, 5, 100, r"Guides\Zone\Duskwood"),
    # Start: 500/5 = 100 XP/h; max level_exit 8 <= 10                       -> L<=10 starter
    ("Start", 8, 5, 500, 100, 3, 5, r"Guides\Starter\Elwynn"),
    # NoRun: 0 XP/h; steps 10/6 h = 1.7/h < 5                               -> no steps run
    ("NoRun", 40, 6, 0, 10, 0, 0, r"Guides\Zone\Azshara"),
    # Churn: 8000/8 = 1000 XP/h; steps 80/8 = 10/h >= 5, 0 quests          -> step churn
    ("Churn", 50, 8, 8000, 80, 0, 0, r"Guides\Zone\Ashenvale"),
    # Other: 20000/10 = 2000 XP/h; 100/10 = 10 steps/h, 4 quests, 2 deaths  -> other low-yield
    ("Other", 30, 10, 20000, 100, 4, 2, r"Guides\Zone\Stranglethorn"),
]
# totals: 43 bot-h; fleet XP 69500 / 43 = 1616.3 XP/h; productive-only rate 4000 XP/h.
# dead% (bot-days with < 1k XP/h): Dead 4 + Start 5 + NoRun 6 = 15 h of 43 = 34.9% (Churn is exactly 1000: not dead).
# played: bot 1 reached L20 at 100000 s and L21 at 107200 s -> 2.0 h for the L20 level, XP/h = Total[20]/2.
FAKE = """#!/bin/sh
# fake observe: argv = TARGET db SQL
case "$3" in *bot_level_history*) cat "$FIXTURE_DIR/lh.tsv";; *) cat "$FIXTURE_DIR/rh.tsv";; esac
"""


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    d = tmp_path_factory.mktemp("fx")
    rh = ["\t".join(RH_HEAD)]
    for i, (name, lv, h, xp, steps, q, deaths, rk) in enumerate(BOTS, 1):
        rh.append("\t".join(map(str, [i, name, "WARRIOR", rk, 0, T_EXIT - int(h * 3600), T_EXIT, int(h * 3.6e6), lv, 0,
                                      lv, xp, steps, 0, q, q, 0, 0, deaths, "done"])))
    (d / "rh.tsv").write_text("\n".join(rh) + "\n")
    (d / "lh.tsv").write_text("guid\tlevel\tplayed_s\treached\tname\n"
                              f"1\t20\t100000\t{T_EXIT}\tProd\n1\t21\t107200\t{T_EXIT + 7200}\tProd\n")
    fake = d / "fake-observe"
    fake.write_text(FAKE)
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    return {"LEVELING_OBSERVE": str(fake), "FIXTURE_DIR": str(d), "PATH": "/usr/bin:/bin:/usr/local/bin:" + str(Path.home() / ".local/bin")}, d


def run_cli(env, *args):
    r = subprocess.run([str(CLI), *args], env=env[0], capture_output=True, text=True)
    return r


def nums(line):
    return re.findall(r"-?\d+\.?\d*", line)


def test_exit_zero_and_total_xp(env):
    r = run_cli(env, "live", "--since", "2026-10-24 00:00")
    assert r.returncode == 0, r.stderr
    assert "1-90 total XP: 7869495" in r.stdout
    assert "total bot-h=43.0" in r.stdout


def test_six_classes_hand_computed(env):
    r = run_cli(env, "live", "--json")
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout)
    by = {c["cause"].split(" (")[0]: c for c in res["causes"]}
    assert set(by) == {"productive", "death loop", "L<=10 starter", "no steps run", "step churn", "other low-yield"}
    for key, bots, h, xph in [("productive", 1, 10, 4000), ("death loop", 1, 4, 250), ("L<=10 starter", 1, 5, 100),
                              ("no steps run", 1, 6, 0), ("step churn", 1, 8, 1000), ("other low-yield", 1, 10, 2000)]:
        assert (by[key]["bots"], round(by[key]["bot_h"], 6), round(by[key]["xp_h"], 6)) == (bots, h, xph), key
    assert by["step churn"]["examples"] == ["Churn:L50"]
    assert by["step churn"]["top_route_keys"] == [["Ashenvale", 8.0]]
    assert round(res["total_bot_h"], 6) == 43
    assert round(res["days"][0]["dead_pct"], 1) == 34.9
    assert round(res["projection"]["fleet_xp_h"], 1) == 1616.3
    assert res["projection"]["productive_xp_h"] == 4000


def test_dump_and_oracles_agree(env, tmp_path):
    dump = tmp_path / "dump"
    r = run_cli(env, "live", "--since", "2026-10-24 00:00", "--dump", str(dump))
    assert r.returncode == 0, r.stderr
    assert (dump / "rh.tsv").read_text().splitlines()[0].split("\t")[0] == "guid"
    t0 = calendar.timegm((2026, 10, 24, 7, 0, 0))

    def oracle(script, *extra):
        o = subprocess.run([sys.executable, "-W", "ignore", str(ORACLE / script), str(dump), str(XP), *extra],
                           capture_output=True, text=True)
        assert o.returncode == 0, o.stderr
        return o.stdout.splitlines()

    cli = r.stdout.splitlines()
    # per-day line: oracle "d bots= n bot_h= x dead%= y med= a k p90= b k max= c k" vs CLI's prefix
    o_day = [ln for ln in oracle("survey2.py") if ln.startswith("10-")][0]
    c_day = [ln for ln in cli if ln.startswith("10-24 bots=")][0]
    assert nums(o_day) == nums(c_day)[: len(nums(o_day))]
    # day x band rows: the CLI prints the same columns
    o_band = [ln for ln in oracle("survey.py") if re.match(r"10-\d\d +L", ln)]
    c_band = [ln for ln in cli if re.match(r"10-\d\d +L", ln)]
    assert o_band == c_band and len(o_band) >= 3
    # per-level-band hours
    o_pl = [ln for ln in oracle("survey2.py") if ln.startswith("L11-29")]
    assert o_pl == [ln for ln in cli if ln.startswith("L11-29")] and len(o_pl) == 1
    # causes: bots / bot_h / share / XP/h per class (label text differs only for the starter class)
    o_c = [nums(re.sub(r"\(.*?\)|\w+:L\d+", "", ln.split("e.g.")[0]).replace("L<=10", "")) for ln in oracle("cause.py", str(t0))]
    c_c = [nums(re.sub(r"\(.*?\)|\w+:L\d+", "", ln.split("top:")[0]).replace("L<=10", "")) for ln in cli
           if " bots=" in ln and "bot_h=" in ln and not ln.startswith("10-")]
    assert o_c and sorted(o_c) == sorted(c_c)


def test_help_lists_every_option():
    r = subprocess.run([str(CLI), "--help"], capture_output=True, text=True)
    assert r.returncode == 0
    for opt in ("--since", "--until", "--dump", "--json", "TARGET"):
        assert opt in r.stdout


def test_bad_since_exits_2(env):
    r = run_cli(env, "live", "--since", "yesterday")
    assert r.returncode == 2 and r.stderr.startswith("leveling: --since")
