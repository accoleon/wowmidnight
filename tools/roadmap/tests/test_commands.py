"""The write verbs: add, record, done, verify, vplan - each refuses a write that would add a `check`
finding, and moves the lifecycle by the delivery rules (an auto plan makes `delivered` mean `verifying`)."""
import datetime
import json
import sqlite3

import pytest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))

from conftest import items, rec, rm

TODAY = datetime.date.today().isoformat()
AUTO_PLAN = "1. run `tools/status/status`\nexpected: ok\n"


@pytest.fixture
def plan_file(tmp_path):
    def write(body, name="plan.md"):
        p = tmp_path / name
        p.write_text(body)
        return p
    return write


# ---- add

def test_add_mints_the_next_number_with_the_defaults(master, root, cli):
    master([rec(10), rec(17, "verified")])
    rc, out, _ = cli("add", "--what", "a minted item", "--qualifier", "minted")
    assert rc == 0 and "add: 18 [open] priority=3" in out
    got = items(root)[18]
    assert (got["what"], got["qualifier"], got["pointer"], got["date"]) == ("a minted item", "minted", "—", TODAY)


@pytest.mark.parametrize("argv,expect", [
    (["--what", "x", "--num", "10"], "item 10 already exists"),
    (["--what", "x", "--rank", "1"], "--rank is gone"),
    (["--lifecycle", "open"], "requires `what`"),
    (["--lifecycle", "delivered", "--what", "x"], "requires a delivered excerpt"),
    (["--what", "x", "--depends-on", "99"], "depends on #99"),
    (["--what", "x", "--date", "Jan"], "--date must be YYYY-MM-DD"),
])
def test_add_refuses(master, root, cli, argv, expect):
    master([rec(10)])
    rc, _, err = cli("add", *argv)
    assert rc == 2 and expect in err
    assert set(items(root)) == {10}


# ---- record

def test_record_changes_only_the_named_fields(master, root, cli):
    master([rec(10, note="keep", what="w")])
    assert cli("record", 10, "--lifecycle", "in-progress")[0] == 0
    got = items(root)[10]
    assert (got["lifecycle"], got["note"], got["what"]) == ("in-progress", "keep", "w")


@pytest.mark.parametrize("gone", ["ready-for-dispatch", "running", "ready-for-review", "reviewing"])
def test_record_refuses_a_dispatch_lifecycle(master, root, cli, gone):
    master([rec(10)])
    assert cli("record", 10, "--lifecycle", gone)[0] == 2
    assert items(root)[10]["lifecycle"] == "open"


def test_record_with_nothing_to_change_writes_nothing(master, root, cli):
    master([rec(10, note="n")])
    rc, out, _ = cli("record", 10, "--note", "n", "--note-by", "human")
    assert rc == 0 and "unchanged" in out


def test_record_evidence_append_and_clear(master, root, cli):
    master([rec(10, delivered="a")])
    cli("record", 10, "--append-evidence", "b")
    assert items(root)[10]["delivered"] == "a; b"
    cli("record", 10, "--clear-evidence")
    assert items(root)[10]["delivered"] == ""


@pytest.mark.parametrize("argv,expect", [
    ([], "needs at least one field flag"),
    (["--note", "a", "--clear-note"], "mutually exclusive"),
    (["--evidence", "a", "--append-evidence", "b"], "mutually exclusive"),
    (["--rank", "2"], "--rank is gone"),
    (["--priority", "9"], "invalid choice"),
    (["--lifecycle", "delivered"], "requires a delivered excerpt"),
    (["--depends-on", "10"], "depends on itself"),
    (["--depends-on", "99"], "depends on #99"),
    (["--aliases", "11"], "is another item's number"),
    (["--note", "a\nb"], "single line"),
])
def test_record_refuses_before_writing(master, root, cli, argv, expect):
    master([rec(10), rec(11)])
    rc, _, err = cli("record", 10, *argv)
    assert rc == 2 and expect in err
    assert items(root)[10] == rm.annotate([rec(10), rec(11)])[0] | {"_blocks": [], "note": "", "notes": []}


def test_record_refuses_a_cycle(master, root, cli):
    master([rec(10), rec(11, depends_on=[10])])
    rc, _, err = cli("record", 10, "--depends-on", "11")
    assert rc == 2 and "dependency cycle" in err


def test_record_dependencies_add_and_drop(master, root, cli):
    master([rec(10), rec(11), rec(21)])
    cli("record", 21, "--depends-on", "10,11")
    assert items(root)[21]["depends_on"] == [10, 11]
    cli("record", 21, "--no-depends-on", "10")
    assert items(root)[21]["depends_on"] == [11]


def test_a_lifecycle_change_never_collides_and_keeps_the_priority(master, root, cli):
    master([rec(11, priority=2), rec(17, "verified")])
    for argv in (["--lifecycle", "delivered", "--evidence", "x"], ["--lifecycle", "open", "--clear-evidence"],
                 ["--lifecycle", "deferred"], ["--lifecycle", "in-progress"]):
        assert cli("record", 11, *argv)[0] == 0
    assert items(root)[11]["priority"] == 2


def test_settling_the_last_dependency_reports_the_waiting_item_ready(master, root, cli):
    master([rec(10, "delivered"), rec(11, "delivered"), rec(21, depends_on=[10, 11])])
    assert "now ready" not in cli("record", 10, "--lifecycle", "verified")[1]
    assert "now ready (no open dependency left): #21" in cli("record", 11, "--lifecycle", "verified")[1]
    assert items(root)[21]["_waits"] == []


def test_record_rewrites_its_own_usage_segment_in_place():
    seg1, seg2 = "pro 5h 1→2% wk 3→3% [mark 2026-01-01T10:00]", "pro 5h 1→5% wk 3→4% [mark 2026-01-01T10:00]"
    tag = "[mark 2026-01-01T10:00]"
    assert rm.with_usage_segment("shipped", seg1, tag) == f"shipped; {seg1}"
    assert rm.with_usage_segment(f"shipped; {seg1}; later", seg2, tag) == f"shipped; {seg2}; later"
    assert rm.with_usage_segment("", seg1, tag) == seg1


# ---- done

def test_done_without_a_plan_is_verified_with_todays_date(master, root, cli):
    master([rec(12)])
    rc, _, _ = cli("done", 12, "--evidence", "twelve shipped", "--artifact", "patch 9")
    got = items(root)[12]
    assert rc == 0
    assert (got["lifecycle"], got["delivered"], got["artifact"], got["date"]) == ("verified", "twelve shipped",
                                                                                 "patch 9", TODAY)


def test_done_on_an_item_with_a_human_plan_stays_delivered(master, root, cli):
    master([rec(12)], vplans=[{"num": 12, "rev": 1, "verdict": "human", "created_at": "t", "source": "", "body": "expected: ok"}])
    assert cli("done", 12, "--evidence", "x")[0] == 0 and items(root)[12]["lifecycle"] == "delivered"


def test_done_on_an_item_with_an_auto_plan_enters_verifying(master, root, cli):
    master([rec(12)], vplans=[{"num": 12, "rev": 1, "verdict": "auto", "created_at": "t", "source": "", "body": AUTO_PLAN}])
    rc, out, _ = cli("done", 12, "--evidence", "x")
    assert rc == 0 and items(root)[12]["lifecycle"] == "verifying" and "roadmap vplan show 12" in out


@pytest.mark.parametrize("argv,expect", [([12], "requires --evidence"), ([13, "--evidence", "x"], "already verified"),
                                         ([999, "--evidence", "x"], "no item matches"),
                                         ([12, "--evidence", "x", "--no-render"], "unrecognized")])
def test_done_refuses(master, cli, argv, expect):
    master([rec(12), rec(13, "verified")])
    rc, _, err = cli("done", *argv)
    assert rc == 2 and expect in err


# ---- verify

def test_verify_is_all_or_nothing(master, root, cli):
    master([rec(1, "delivered"), rec(2)])
    rc, _, err = cli("verify", 1, 2)
    assert rc == 2 and "2 is open" in err
    assert items(root)[1]["lifecycle"] == "delivered"


def test_verify_stamps_and_records_an_attempt(master, root, cli):
    master([rec(1, "delivered"), rec(2, "verifying")],
           vplans=[{"num": 2, "rev": 3, "verdict": "auto", "created_at": "t", "source": "", "body": AUTO_PLAN}])
    assert cli("verify", 1, "-m", "seen on live")[0] == 0
    assert cli("verify", 2, "--auto", "-m", "status ok")[0] == 0
    got = items(root)
    assert got[1]["lifecycle"] == got[2]["lifecycle"] == "verified"
    assert got[1]["delivered"].endswith(f"verified {TODAY} (user): seen on live")
    _plans, tries = rm.read_verify(str(root))
    assert [(t["num"], t["result"], t["runner"], t["plan_rev"]) for t in tries] == [(1, "pass", "user", None),
                                                                                   (2, "pass", "auto", 3)]


def test_a_failed_auto_verification_waits_for_a_person(master, root, cli):
    master([rec(1, "verifying"), rec(2, "verifying"), rec(3, "delivered")])
    assert cli("verify", 1, "--auto", "--fail")[0] == 2   # --fail needs -m
    for n in (1, 2):
        assert cli("verify", n, "--auto", "--fail", "-m", "broken")[0] == 0
    got = items(root)
    assert got[1]["lifecycle"] == "auto-verify-failed" and f"verify failed {TODAY} (auto): broken" in got[1]["delivered"]
    assert rm.region_of(got[1]) == "open"
    assert cli("verify", 1, "-m", "seen on live")[0] == 0   # a person settles it either way
    assert cli("verify", 2, "--fail", "-m", "still broken")[0] == 0
    assert cli("verify", 3, "--fail", "-m", "broken")[0] == 0   # a person's fail reopens
    got = items(root)
    assert (got[1]["lifecycle"], got[2]["lifecycle"], got[3]["lifecycle"]) == ("verified", "open", "open")


def test_verify_force_takes_any_lifecycle(master, root, cli):
    master([rec(1)])
    assert cli("verify", 1, "--force", "-m", "x")[0] == 0 and items(root)[1]["lifecycle"] == "verified"


# ---- vplan

def test_vplan_check_rules():
    assert rm.vplan_check("", "human") == ["the plan is empty", 'the plan has no "expected" output statement']
    assert rm.vplan_check("expected: ok", "auto") == ["an auto plan has no command (a fenced block or a `backticked` line)"]
    assert rm.vplan_check("expected: ok", "human") == []
    assert rm.vplan_check("1. ```\nx\n```\nexpected: ok", "auto") == []
    # item 759: the drainer splits on numbered steps and runs each one's first command
    assert rm.vplan_check("```\nx\n```\nexpected", "auto")[0].startswith("an auto plan has no numbered steps")
    assert rm.vplan_check("Router `X` stays 0.\n- `cmd` -> 0\nExpected: 0", "auto")[0].startswith(
        "an auto plan has no numbered steps")
    assert rm.vplan_check("1. `a` expected 0\n2. look at it, expected ok\n", "auto") == [
        "auto plan step(s) 2 have no command (a fenced block or a `backticked` span) - the live watch is not a "
        "step: drain runs it before the plan"]
    assert rm.vplan_check("1. `a` expected 0\n2) `b` expected 1\n", "auto") == []
    # item 739: each step its own expected - a trailing paragraph is not step 1's or 2's expectation
    assert rm.vplan_check("1. `a`\n2. `b`\n3. the live watch\n\nExpected: a=0, b=1, watch ok\n", "auto") == [
        "auto plan step(s) 3 have no command (a fenced block or a `backticked` span) - the live watch is not a "
        "step: drain runs it before the plan",
        "auto plan step(s) 1, 2 have no expected text of their own (`Expected: ...` in the step)"]
    assert rm.vplan_check("Expected: ok\n\n1. `a`\n", "auto") == [
        "auto plan step(s) 1 have no expected text of their own (`Expected: ...` in the step)"]
    assert rm.vplan_check("1. Expected `x` in the output of\n   `a`\n", "auto") == []   # expected before the command


def test_vplan_set_is_versioned_and_moves_a_delivered_item(master, root, cli, plan_file):
    master([rec(1, "delivered")])
    assert cli("vplan", "set", 1, "--verdict", "auto", "--file", plan_file(AUTO_PLAN))[0] == 0
    assert items(root)[1]["lifecycle"] == "verifying"
    assert cli("vplan", "set", 1, "--verdict", "human", "--file", plan_file("expected: x"))[0] == 0
    assert items(root)[1]["lifecycle"] == "delivered"
    assert [p["rev"] for p in rm.read_verify(str(root))[0]] == [1, 2]


def test_vplan_set_refuses_a_bad_plan(master, root, cli, plan_file):
    master([rec(1)])
    rc, _, err = cli("vplan", "set", 1, "--verdict", "auto", "--file", plan_file("expected: ok"))
    assert rc == 2 and "has no command" in err and rm.read_verify(str(root))[0] == []


def test_promoting_an_auto_item_ends_in_verifying(master, root, cli):
    master([rec(1)], vplans=[{"num": 1, "rev": 1, "verdict": "auto", "created_at": "t", "source": "", "body": AUTO_PLAN}])
    assert cli("transit", "begin", 1, "--to", "promoting", "--pid", 1)[0] == 0
    assert cli("transit", "end", 1, "--ok")[0] == 0
    assert items(root)[1]["lifecycle"] == "verifying"


# ---- item 715: the plan's observe db queries are dry-run (EXPLAIN on live) when a plan is set or checked

BAD_Q = "SELECT COUNT(*) FROM characters c JOIN account a ON a.id=c.account WHERE c.online=1"
Q_PLAN = "1. `tools/observe/observe live db \"%s\"`\nExpected: 0\n"


def test_observe_queries_parser():
    from vplan_steps import observe_queries as oq
    assert oq("`observe live db \"SELECT 1\"`") == [("characters", "SELECT 1")]
    assert oq("observe dev1 db 'SELECT 2'") == [("characters", "SELECT 2")]
    assert oq("observe live db --database auth \"SELECT 3\"") == [("auth", "SELECT 3")]
    assert oq("observe live db --database=world 'SELECT 4'") == [("world", "SELECT 4")]
    assert oq("observe live db \"SELECT 5\" --database auth") == [("auth", "SELECT 5")]
    assert oq("1. ```\nobserve live db --database world \"SELECT 6\nFROM t\"\n```\n2. `observe live db 'SELECT 7'`") == [
        ("world", "SELECT 6\nFROM t"), ("characters", "SELECT 7")]
    assert oq("`tools/status/status` and `observe live logs x`") == []
    assert oq("observe live db 'unterminated") == []


def test_is_select_skips_everything_else():
    from vplan_steps import is_select
    assert is_select("SELECT 1") and is_select("select 1;") and is_select("WITH a AS (SELECT 1) SELECT * FROM a")
    for bad in ("DELETE FROM t", "SHOW TABLES", "DESCRIBE t", "SELECT 1; DELETE FROM t", "UPDATE t SET a=1",
                "WITH a AS (SELECT 1) DELETE FROM t", "SELECT 1 INTO OUTFILE '/x'"):
        assert not is_select(bad), bad


@pytest.fixture
def fake_runner(monkeypatch):
    calls = []

    def runner(db, sql):
        calls.append((db, sql))
        if "account a" in sql:
            return 1, "ERROR 1146 (42S02) at line 1: Table 'characters.account' doesn't exist\n"
        return 0, "id select_type\n"
    monkeypatch.setattr(rm, "_explain_runner", runner)
    return calls


def test_vplan_set_warns_on_a_failing_query_and_stores_the_plan(master, root, cli, plan_file, fake_runner):
    master([rec(1)])
    rc, out, err = cli("vplan", "set", 1, "--verdict", "auto", "--file", plan_file(Q_PLAN % BAD_Q))
    assert rc == 0 and "warn: plan query 1 (characters): ERROR 1146" in err and "JOIN account" in err
    assert len(rm.read_verify(str(root))[0]) == 1


def test_vplan_set_with_a_passing_query_is_quiet(master, cli, plan_file, fake_runner):
    master([rec(1)])
    rc, out, err = cli("vplan", "set", 1, "--verdict", "auto", "--file", plan_file(Q_PLAN % "SELECT 1"))
    assert rc == 0 and "warn" not in err + out and "note" not in err + out and fake_runner == [("characters", "SELECT 1")]


def test_vplan_dry_run_unreachable_is_one_note(master, cli, plan_file, monkeypatch):
    master([rec(1)])
    monkeypatch.setattr(rm, "_explain_runner", lambda db, sql: (1, "Error response from daemon: no such container"))
    plan = (Q_PLAN % "SELECT 1") + "2. `observe live db \"SELECT 2\"`\nExpected: 0\n"
    rc, out, err = cli("vplan", "set", 1, "--verdict", "auto", "--file", plan_file(plan))
    assert rc == 0 and err.count("note:") == 1 and "warn:" not in err


def test_vplan_check_json_carries_warnings(master, cli, plan_file, fake_runner):
    master([rec(1)])
    rc, out, _ = cli("vplan", "check", 1, "--verdict", "auto", "--file", plan_file(Q_PLAN % BAD_Q), "--json")
    got = json.loads(out)
    assert rc == 0 and got["ok"] and got["errors"] == [] and "ERROR 1146" in got["warnings"][0]
    rc, out, _ = cli("vplan", "check", 1, "--verdict", "auto", "--file", plan_file(Q_PLAN % "SELECT 1"), "--json")
    assert json.loads(out)["warnings"] == []


def test_vplan_no_dry_run_runs_nothing(master, cli, plan_file, fake_runner):
    master([rec(1)])
    assert cli("vplan", "check", 1, "--verdict", "auto", "--file", plan_file(Q_PLAN % BAD_Q), "--no-dry-run")[0] == 0
    assert cli("vplan", "set", 1, "--verdict", "auto", "--file", plan_file(Q_PLAN % BAD_Q), "--no-dry-run")[0] == 0
    assert fake_runner == []


def test_vplan_dry_run_never_runs_a_non_select(master, cli, plan_file, fake_runner):
    master([rec(1)])
    cli("vplan", "check", 1, "--verdict", "auto", "--file", plan_file(Q_PLAN % "DELETE FROM characters"))
    assert fake_runner == []


# ---- the brief and dispatch history tables

@pytest.mark.parametrize("verb", ["brief", "dispatch"])
def test_the_dispatch_and_brief_verbs_are_gone(master, cli, verb):
    master([rec(1)])
    assert cli(verb, "show", 1)[0] == 2


def test_check_briefs_rows():
    rows = [{"num": 1, "rev": 1}, {"num": 1, "rev": 3}, {"num": 9, "rev": 1}]
    assert rm.check_briefs_rows(rows, {1}) == ["brief #9 rev 1: no such item", "brief #1: revs [1, 3] are not 1..2 contiguous"]


# ---- reads

def test_search_reaches_every_region_and_refuses_a_bad_regex(master, cli):
    master([rec(10, what="first thing"), rec(17, "verified", delivered="seventeen shipped")])
    assert "| 17 |" in cli("search", "seventeen")[1]
    assert cli("search", "(")[0] == 2


def test_show_names_waits_and_blocks(master, cli):
    master([rec(10), rec(21, depends_on=[10])])
    assert "blocks    : #21" in cli("show", 10)[1]
    assert "waits on  : #10 (open)" in cli("show", 21)[1]


def test_list_json_is_the_projection_and_all_fields_the_record(master, cli):
    master([rec(10)])
    assert set(json.loads(cli("list", "--json")[1])[0]) == set(rm.JSON_DEFAULT_COLUMNS)
    full = json.loads(cli("list", "--json", "--fields", "all")[1])[0]
    assert {"what", "waits_on", "blocks", "region"} <= set(full)


def test_next_id_and_stats(master, cli):
    master([rec(3), rec(9, "verified"), rec(4, "deferred")])
    assert cli("next-id")[1].strip() == "10"
    assert json.loads(cli("stats", "--json")[1])["by_region"] == {"open": 1, "deferred": 1, "done": 1}
