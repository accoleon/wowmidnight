# /// script
# requires-python = ">=3.12"
# dependencies = ["plumbum>=2.0,<3", "click>=8.5,<9", "pytest>=8", "hypothesis>=6"]
# ///
"""Offline tests for tools/startcheck/startcheck: a fake observe runner, a fake clock, no sleeping.
Run: uv run --script tools/startcheck/tests/test_startcheck.py   (or tools/startcheck/tests/selftest.sh)"""
import importlib.machinery
import importlib.util
import os
import random
import stat
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from hypothesis import given, settings, strategies as st

SRC = Path(__file__).resolve().parents[1] / "startcheck"
loader = importlib.machinery.SourceFileLoader("startcheck", str(SRC))
sc = importlib.util.module_from_spec(importlib.util.spec_from_loader("startcheck", loader))
loader.exec_module(sc)

POS = "Bot '{n}' is {s} at ({x:.1f}, {y:.1f}, 94.0) map {m}, orientation 1.00."


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = 0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s
        self.sleeps += 1


class FakeObserve:
    """script: list of position replies (last repeats); records every call."""

    def __init__(self, positions, create="Created bot '{n}' (guid Player-1-2) on game account X.",
                 create_rc=0, quest="count(*)\n1\n", logs="a log line\n", logs_rc=0, turnin_rc=1, mode=None):
        self.positions, self.create, self.create_rc = list(positions), create, create_rc
        self.quest, self.logs, self.logs_rc, self.turnin_rc = quest, logs, logs_rc, turnin_rc
        self.mode, self.calls = mode, []

    def __call__(self, *args):
        self.calls.append(args)
        if args[0] == "console":
            line = args[-1]
            name = line.split()[1] if len(line.split()) > 1 else ""
            if line.startswith(".bots create"):
                return self.create_rc, self.create.format(n=name)
            if line.startswith(".bots mode"):
                return 0, self.mode or f"Bot '{name}' mode: {line.split()[-1]}."
            if line.startswith(".bots position"):
                p = self.positions.pop(0) if len(self.positions) > 1 else self.positions[0]
                return 0, p.format(n=name) if isinstance(p, str) else p
            return 0, "ok"
        if args[0] == "db":
            return 0, self.quest
        if args[0] == "logs":
            if "count" in args:  # the turn-in line
                return self.turnin_rc, f"{1 - self.turnin_rc}\tpattern\n"
            return self.logs_rc, self.logs
        raise AssertionError(args)

    def lines(self):
        return [c[-1] for c in self.calls if c[0] == "console"]


def case(**kw):
    base = dict(target="s", race=34, cls=6, expect_map=0, near=(-8800.0, 630.0), radius=120, within=60, poll=10)
    base.update(kw)
    return sc.Case(**base)


def run(fake, c, clk=None):
    clk = clk or Clock()
    return sc.run_case(c, fake, clock=clk.now, sleep=clk.sleep, rng=random.Random(1)), clk


# ---- the position reply -------------------------------------------------------------------
def test_parse_position_online():
    p = sc.parse_position("TC> Bot 'Scabc' is online at (-8833.4, 628.1, 94.0) map 0, orientation 3.14.\n")
    assert p == sc.Pos("Scabc", True, -8833.4, 628.1, 94.0, 0)


def test_parse_position_parked_and_junk():
    p = sc.parse_position("Bot 'X' is parked at (1.0, -2.5, 3.0) map 609, orientation 0.00.\n(parked: the saved position)")
    assert not p.online and p.map == 609 and p.y == -2.5
    assert sc.parse_position("Bot 'X' is not online.") is None
    assert sc.parse_position("") is None


# ---- cases --------------------------------------------------------------------------------
def test_pass_after_travel():
    fake = FakeObserve([POS.format(n="{n}", s="online", x=2400, y=-5600, m=609),
                        POS.format(n="{n}", s="online", x=-8830, y=620, m=0)])
    res, clk = run(fake, case())
    assert res.ok and res.last.map == 0 and clk.sleeps == 1
    ln = fake.lines()
    # staged before the login; logout (never delete), then back to auto
    assert [x.split()[1] for x in ln[:3]] == ["create", "mode", "login"] and ln[1].endswith(" staged")
    assert ln[-2].startswith(".bots logout") and ln[-1].startswith(".bots mode") and ln[-1].endswith(" auto")
    assert not any("delete" in x for x in ln)


def test_keep_skips_logout():
    fake = FakeObserve([POS.format(n="{n}", s="online", x=-8830, y=620, m=0)])
    res, _ = run(fake, case(keep=True))
    assert res.ok and not any(ln.startswith(".bots logout") for ln in fake.lines())
    assert not any(ln.endswith(" auto") for ln in fake.lines())  # --keep leaves it staged


def test_wrong_map_same_xy_fails():
    fake = FakeObserve([POS.format(n="{n}", s="online", x=-8800, y=630, m=1)])
    res, _ = run(fake, case())
    assert not res.ok


def test_fail_prints_park_lines_and_uses_within():
    park = "Bot 'Scx' has no guide route reachable from map 609 (level 8); parking\n"
    fake = FakeObserve([POS.format(n="{n}", s="online", x=2400, y=-5600, m=609)], logs=park)
    res, clk = run(fake, case(within=35, poll=10))
    assert not res.ok and clk.t <= 35 and clk.sleeps == 3
    assert res.guide_lines == [park.strip()]
    assert any(c[0] == "logs" and "Bots.log" in c and "--since-boot" in c for c in fake.calls)


def test_log_read_no_match_is_not_a_failure():
    off = POS.format(n="{n}", s="online", x=2400, y=-5600, m=609)
    res, _ = run(FakeObserve([off], logs="", logs_rc=1), case(within=5))
    assert len(res.guide_lines) == 1 and res.guide_lines[0].startswith("(no Bots.log lines for Sc")
    res, _ = run(FakeObserve([off], logs="observe: no such log", logs_rc=2), case(within=5))
    assert res.guide_lines == ["(log read failed rc 2): observe: no such log"]


def test_mode_reply_mismatch_is_infra_and_still_cleans_up():
    fake = FakeObserve([], mode="There is no such command.")
    with pytest.raises(sc.InfraError, match="mode staged failed"):
        run(fake, case())
    assert not any(ln.startswith(".bots login") for ln in fake.lines())
    assert fake.lines()[-1].endswith(" auto")


def test_offline_reported_not_parked():
    res, _ = run(FakeObserve([POS.format(n="{n}", s="parked", x=1, y=2, m=609)]), case(within=5))
    assert not res.ok and "offline (saved position)" in res.reason


def test_create_failure_raises_infra_with_reply():
    fake = FakeObserve([], create="Name already in use.", create_rc=1)
    with pytest.raises(sc.InfraError, match="Name already in use"):
        run(fake, case())


def test_quest_required():
    pos = POS.format(n="{n}", s="online", x=-8830, y=620, m=0)
    res, _ = run(FakeObserve([pos], quest="count(*)\n0\n"), case(quest=12593, within=20))
    assert not res.ok and res.quest_done is False  # on target is not enough with --quest
    res, _ = run(FakeObserve([pos], quest="count(*)\n1\n"), case(quest=12593))
    assert res.ok and res.quest_done


def test_quest_pass_by_turnin_line_off_target():
    # the bot turned in and flew on to its next guide between polls: the turn-in line is the pass
    away = POS.format(n="{n}", s="online", x=-8344, y=642, m=0)
    fake = FakeObserve([away], quest="count(*)\n0\n", turnin_rc=0)
    res, _ = run(fake, case(quest=58902))
    assert res.ok and res.quest_done and res.reason == "quest 58902 rewarded"
    grep = next(c for c in fake.calls if c[0] == "logs" and "count" in c)[-1]
    assert grep.startswith("Bot 'Sc") and grep.endswith(" turned in quest 58902 ")
    assert not any(c[0] == "db" for c in fake.calls)  # the log line suffices


def test_quest_pass_by_db_row_off_target():
    away = POS.format(n="{n}", s="online", x=2400, y=-5600, m=609)
    res, _ = run(FakeObserve([away], quest="count(*)\n1\n", turnin_rc=1), case(quest=58902))
    assert res.ok and res.quest_done


def test_json_line():
    res, _ = run(FakeObserve([POS.format(n="{n}", s="online", x=-8830, y=620, m=0)]), case())
    import json
    d = json.loads(res.as_json())
    assert d["ok"] is True and d["last"]["map"] == 0


# ---- names --------------------------------------------------------------------------------
@settings(max_examples=30, deadline=None)
@given(st.integers(1, 37), st.integers(1, 13), st.integers(0, 10**6))
def test_names_letters_only_short_unique(race, cls, seed):
    rng, used = random.Random(seed), set()
    names = [sc.make_name(race, cls, rng, used) for _ in range(1000)]
    assert len(set(names)) == 1000
    assert all(n.isalpha() and n.isascii() and len(n) <= 12 for n in names)


# ---- matrix -------------------------------------------------------------------------------
def test_parse_matrix_comments_blank_defaults():
    text = "# race\tclass\n\n34\t6\t0\t-8800,630\t100\t90\tvoid elf dk\n  # x\n1\t1\t0\t-8900.5, 640\n"
    cs = sc.parse_matrix(text, "s")
    assert len(cs) == 2
    assert (cs[0].race, cs[0].cls, cs[0].near, cs[0].radius, cs[0].within, cs[0].label) == (
        34, 6, (-8800.0, 630.0), 100, 90, "void elf dk")
    assert cs[1].near == (-8900.5, 640.0) and cs[1].radius == 120 and cs[1].label == "1/1"


def test_parse_matrix_bad_line():
    import click
    with pytest.raises(click.UsageError, match="line 1"):
        sc.parse_matrix("1\t2\n", "s")


# ---- the CLI, against a fake observe script on STARTCHECK_OBSERVE -------------------------------
FAKE_SH = r"""#!/usr/bin/env bash
# fake observe: $1 target, $2 op
case "$2" in
  console) line="${@: -1}"
    case "$line" in
      ".bots create"*) echo "Created bot '$(echo $line | cut -d' ' -f3)' (guid Player-1-2) on game account X." ;;
      ".bots mode"*) echo "Bot '$(echo $line | cut -d' ' -f3)' mode: $(echo $line | cut -d' ' -f4)." ;;
      ".bots position"*) echo "Bot '$(echo $line | cut -d' ' -f3)' is online at (${FAKE_X:--8830}.0, 620.0, 94.0) map ${FAKE_MAP:-0}, orientation 1.00." ;;
      *) echo ok ;;
    esac ;;
  logs) echo "Bot 'X' has no guide route reachable from map 609 (level 8); parking" ;;
  db) printf 'count(*)\n1\n' ;;
esac
"""


@pytest.fixture
def fake_env(tmp_path, monkeypatch):
    f = tmp_path / "observe"
    f.write_text(FAKE_SH)
    f.chmod(f.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setattr(sc, "OBSERVE", f)
    return tmp_path


def test_cli_pass_and_fail_exit_codes(fake_env, monkeypatch):
    args = ["slice", "--race", "34", "--class", "6", "--expect-map", "0", "--near", "-8800,630",
            "--within", "1", "--poll", "0.1"]
    r = CliRunner().invoke(sc.cli, args)
    assert r.exit_code == 0 and "PASS" in r.output, r.output
    monkeypatch.setitem(sc.local.env, "FAKE_MAP", "609")  # plumbum snapshots os.environ at import
    r = CliRunner().invoke(sc.cli, args)
    assert r.exit_code == 1 and "no guide route" in r.output, r.output


def test_cli_matrix_exit_capped(fake_env, monkeypatch):
    tsv = fake_env / "m.tsv"
    tsv.write_text("# c\n34\t6\t0\t-8800,630\t120\t1\tgood\n34\t6\t1\t-8800,630\t120\t1\tbad\n34\t6\t2\t0,0\t5\t1\tbad2\n")
    r = CliRunner().invoke(sc.cli, ["matrix", "slice", str(tsv), "--poll", "0.1"])
    assert r.exit_code == 1 and "2 of 3 failed" in r.output, r.output


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider", "-W", "ignore"]))
