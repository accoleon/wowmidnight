"""Fire-and-forget dispatch (ready -> running -> review | failed), its gates, the run-history lock, transit
(integrating/promoting held by a live pid) and the merge queue's approval gate."""
import json
import subprocess
import sys
import time

import pytest

from conftest import items, rec, rm

PLAN = {"num": 1, "rev": 1, "verdict": "auto", "created_at": "2026-01-01T00:00:00Z", "source": "main",
        "body": "1. run `x`\nexpected: ok"}
def _reaped_pid():
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


DEAD_PID = _reaped_pid()   # a process that ran and was reaped


def brief(num=1, rev=1, body="do it", source="main", at="2026-01-01T00:00:00Z"):
    return {"num": num, "rev": rev, "created_at": at, "source": source, "body": body}


def drow(num=1, state="ready", **kw):
    return dict(dict.fromkeys(rm.DISPATCH_FIELDS), num=num, state=state, brief_rev=1, agent="wow_slice",
                model="sonnet") | kw


def run(num=1, at="2026-01-01T01:00:00Z", source=None):
    return {"num": num, "phase": "run", "route": "sonnet", "agent": "wow_slice", "started_at": at,
            "source": source or f"delegate:{at}"}


def lifecycle(root, num=1):
    return items(root)[num]["lifecycle"]


# ---- ready

def test_ready_needs_a_brief_and_a_passing_plan(master, root, cli):
    master([rec(1)])
    rc, _, err = cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet")
    assert rc == 2 and "has no brief" in err
    master([rec(1)], briefs=[brief()])
    rc, _, err = cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet")
    assert rc == 0   # no plan: nothing to check on live, so none is required
    master([rec(1)], briefs=[brief()], vplans=[dict(PLAN, body="expected: ok")])
    rc, _, err = cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet")
    assert rc == 2 and "fails `vplan check`" in err


def test_ready_sets_the_row_and_the_lifecycle(master, root, cli):
    master([rec(1)], briefs=[brief()], vplans=[PLAN])
    assert cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet")[0] == 0
    (row,) = rm.read_dispatch(str(root))
    assert (row["state"], row["brief_rev"], row["usage_reading"]) == ("ready", 1, "5h 10% wk 20%")
    assert lifecycle(root) == "ready-for-dispatch"


@pytest.mark.parametrize("dep", ["open", "delivered", "verifying"])
def test_ready_waits_until_every_dependency_is_settled(master, cli, dep):
    master([rec(1, depends_on=[2]), rec(2, dep)], briefs=[brief()], vplans=[PLAN])
    rc, _, err = cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet", "--force")
    assert rc == 2 and f"waits on #2 ({dep})" in err


def test_ready_refuses_a_terminal_item(master, cli):
    master([rec(1, "delivered")], briefs=[brief()], vplans=[PLAN])
    assert cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet")[0] == 2


def test_a_failed_run_needs_a_session_revised_brief(master, root, cli):
    master([rec(1, "ready-for-review")], briefs=[brief(), brief(rev=2, source="handback")], vplans=[PLAN],
           dispatch=[drow(state="failed")])
    rc, _, err = cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet")
    assert rc == 2 and "revise the brief first" in err


def test_clear_withdraws_an_unlaunched_row(master, root, cli):
    master([rec(1, "ready-for-dispatch")], briefs=[brief()], vplans=[PLAN], dispatch=[drow()])
    assert cli("dispatch", "clear", 1)[0] == 0
    assert rm.read_dispatch(str(root)) == [] and lifecycle(root) == "open"


# ---- launch / end / reconcile

@pytest.fixture
def stub_delegate(monkeypatch, tmp_path):
    out = tmp_path / "delegate.args"
    code = f"import sys,pathlib; pathlib.Path({str(out)!r}).write_text(' '.join(sys.argv[1:]))"
    monkeypatch.setenv("WOW_DISPATCH_DELEGATE", f"{sys.executable} -c {json.dumps(code)}")
    monkeypatch.setattr(rm, "_quota_route", lambda agent: ("sonnet", "quota fine"))
    return out


def test_launch_runs_the_delegate_with_the_item_model_and_agent(master, root, cli, stub_delegate):
    master([rec(1, "ready-for-dispatch")], briefs=[brief()], vplans=[PLAN], dispatch=[drow()])
    rc, _, err = cli("dispatch", "launch", 1)
    assert rc == 0, err
    for _ in range(100):
        if stub_delegate.exists():
            break
        time.sleep(0.05)
    assert stub_delegate.read_text() == "--route claude --item 1 --model sonnet wow_slice"
    (row,) = rm.read_dispatch(str(root))
    assert row["pid"] and row["log"] and lifecycle(root) == "running"


def test_launch_passes_the_effort_to_the_delegate_only_when_set(master, root, cli, stub_delegate):
    master([rec(1)], briefs=[brief()], vplans=[PLAN])
    rc, out, err = cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet", "--effort", "xhigh")
    assert rc == 0, err
    assert "effort xhigh" in out
    (row,) = rm.read_dispatch(str(root))
    assert row["effort"] == "xhigh"
    assert "effort xhigh" in cli("dispatch", "status", 1)[1]
    rc, out, err = cli("dispatch", "launch", 1)
    assert rc == 0 and "effort xhigh" in out, err
    for _ in range(100):
        if stub_delegate.exists():
            break
        time.sleep(0.05)
    assert stub_delegate.read_text() == "--route claude --item 1 --model sonnet --effort xhigh wow_slice"


def test_ready_without_effort_leaves_it_unset_and_rejects_an_unknown_level(master, root, cli):
    master([rec(1)], briefs=[brief()], vplans=[PLAN])
    assert cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet", "--effort", "bogus")[0] == 2
    assert cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "sonnet")[0] == 0
    (row,) = rm.read_dispatch(str(root))
    assert row["effort"] is None


def test_effort_survives_dump_and_import(master, root, cli, tmp_path):
    master([rec(1, "ready-for-dispatch")], briefs=[brief()], vplans=[PLAN], dispatch=[drow(effort="max")])
    rc, dump, _ = cli("dump")
    assert rc == 0 and '"effort": "max"' in dump
    f = tmp_path / "d.jsonl"
    f.write_text(dump)
    other = tmp_path / "other"
    other.mkdir()
    assert subprocess.run([sys.executable, rm.__file__, "--root", str(other), "import", str(f)]).returncode == 0
    assert rm.read_dispatch(str(other))[0]["effort"] == "max"


def test_a_schema_15_master_reads_effort_as_null_and_a_write_upgrades_it(master, root, cli):
    import sqlite3
    master([rec(1, "ready-for-dispatch"), rec(2)], briefs=[brief(), brief(2)], vplans=[PLAN],
           dispatch=[drow(effort="xhigh")])
    con = sqlite3.connect(rm.db_path(str(root)))
    con.execute("ALTER TABLE item_dispatch DROP COLUMN effort")
    con.execute("PRAGMA user_version = 15")
    con.commit()
    con.close()
    (row,) = rm.read_dispatch(str(root))   # a read never upgrades the master
    assert row["effort"] is None
    assert cli("dispatch", "status", 1)[0] == 0 and cli("dump")[0] == 0
    assert cli("dispatch", "ready", 2, "--agent", "wow_slice", "--model", "opus", "--effort", "xhigh")[0] == 0
    con = sqlite3.connect(rm.db_path(str(root)))
    assert con.execute("PRAGMA user_version").fetchone()[0] == rm.SCHEMA_VERSION
    con.close()
    assert {r["num"]: r["effort"] for r in rm.read_dispatch(str(root))} == {1: None, 2: "xhigh"}


def test_launch_refuses_when_not_ready_stale_capped_or_over_quota(master, root, cli, stub_delegate, monkeypatch):
    master([rec(1)], briefs=[brief()], vplans=[PLAN])
    assert "is not ready" in cli("dispatch", "launch", 1)[2]
    master([rec(1)], briefs=[brief(), brief(rev=2)], vplans=[PLAN], dispatch=[drow()])
    assert "brief changed since ready" in cli("dispatch", "launch", 1)[2]
    me = subprocess.Popen(["sleep", "30"])
    try:
        busy = [drow(num=n, state="running", pid=me.pid) for n in (2, 3, 4)]
        master([rec(1), rec(2), rec(3), rec(4)], briefs=[brief()], vplans=[PLAN], dispatch=[drow()] + busy)
        rc, _, err = cli("dispatch", "launch", 1, "--force")
        assert rc == 2 and "the cap is 3" in err
    finally:
        me.kill()
    master([rec(1)], briefs=[brief()], vplans=[PLAN], dispatch=[drow()])
    monkeypatch.setattr(rm, "_quota_route", lambda agent: ("deepseek", "5h at 95%"))
    assert "quota gate: route=deepseek" in cli("dispatch", "launch", 1)[2]
    assert not stub_delegate.exists()


def test_end_turns_a_running_row_into_review_or_failed(master, root, cli):
    for code, state in ((0, "review"), (3, "failed")):
        master([rec(1, "running")], briefs=[brief()], dispatch=[drow(state="running", pid=DEAD_PID)])
        assert cli("dispatch", "end", 1, "--exit", code)[0] == 0
        assert rm.read_dispatch(str(root))[0]["state"] == state and lifecycle(root) == "ready-for-review"


def test_a_running_row_whose_process_is_gone_reads_as_failed(master, root, tmp_path):
    log = tmp_path / "run.log"
    log.write_text("start\nTraceback: boom\n\n")
    master([rec(1, "running")], dispatch=[drow(state="running", pid=DEAD_PID, log=str(log))])
    (row,) = rm.dispatch_rows(str(root))
    assert row["state"] == "failed" and row["error"] == f"run process gone (pid {DEAD_PID}): Traceback: boom"
    assert lifecycle(root) == "ready-for-review"


def test_status_line_labels(master, root, cli):
    master([rec(1), rec(2)], briefs=[brief(), brief(num=2)], vplans=[PLAN],
           dispatch=[drow(), drow(num=2)])
    assert cli("dispatch", "status", "--line")[1].strip() == "ready:1 ready:2"   # a plan is optional


# ---- the run lock (item 722)

def test_acceptance_of_reads_the_last_line():
    assert rm.acceptance_of("acceptance: fail\n...\nacceptance: PASS\n") == "pass"
    assert rm.acceptance_of("no line") == "not-run"


def test_two_non_pass_runs_lock_and_a_new_root_cause_unlocks(master, root):
    runs = [run(at="2026-01-01T01:00:00Z"), run(at="2026-01-01T03:00:00Z")]
    hbs = [brief(rev=2, source="handback", at="2026-01-01T02:00:00Z", body="acceptance: fail"),
           brief(rev=3, source="handback", at="2026-01-01T04:00:00Z", body="acceptance: not-run")]
    master([rec(1)], runs=runs, briefs=[brief()] + hbs)
    st = rm.run_status(1)
    assert (st["runs"], st["nonpass_since_reset"], st["locked"]) == (2, 2, True)
    master([rec(1)], runs=runs, briefs=[brief()] + hbs + [brief(rev=4, at="2026-01-01T05:00:00Z",
                                                                body="## Root cause (review)\nnew")])
    assert rm.run_status(1)["locked"] is False


def test_a_pass_resets_the_count(master):
    runs = [run(at="2026-01-01T01:00:00Z"), run(at="2026-01-01T03:00:00Z")]
    master([rec(1)], runs=runs, briefs=[brief(), brief(rev=2, source="handback", at="2026-01-01T02:00:00Z",
                                                     body="acceptance: fail"),
                                        brief(rev=3, source="handback", at="2026-01-01T04:00:00Z",
                                              body="acceptance: pass")])
    st = rm.run_status(1)
    assert st["last_acceptance"] == "pass" and st["nonpass_since_reset"] == 0


def test_a_mark_row_counts_only_without_a_delegate_row_at_the_same_start(master):
    at = "2026-01-01T01:00:00Z"
    master([rec(1)], runs=[run(at=at), run(at=at, source="mark:x"), run(at="2026-01-01T02:00:00Z", source="mark:y")])
    assert rm.run_status(1)["runs"] == 2


def test_a_rerun_brief_must_cite_a_handback_stamp(master, cli):
    hb = brief(rev=2, source="handback", at="2026-01-01T02:30:00Z", body="acceptance: fail")
    base = dict(runs=[run()], vplans=[PLAN])
    master([rec(1)], briefs=[brief(), hb, brief(rev=3, at="2026-01-01T03:00:00Z")], **base)
    assert "`## Prior run` section" in cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "m")[2]
    master([rec(1)], briefs=[brief(), hb, brief(rev=3, at="2026-01-01T03:00:00Z", body="## Prior run\n2026-01-01T09:00")],
           **base)
    assert "must cite the timestamp" in cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "m")[2]
    master([rec(1)], briefs=[brief(), hb, brief(rev=3, at="2026-01-01T03:00:00Z", body="## Prior run\n2026-01-01T02:30")],
           **base)
    assert cli("dispatch", "ready", 1, "--agent", "wow_slice", "--model", "m")[0] == 0


# ---- prompt context / claims

def test_prompt_item_names_one_open_item_or_none():
    assert rm._prompt_item("work on 500 please", {500, 511}) == 500
    assert rm._prompt_item("item #12 and #511", {12, 511}) is None
    assert rm._prompt_item("item #12 and 511", {12, 511}) == 12
    assert rm._prompt_item("#511?", {511}) == 511
    assert rm._prompt_item("12.5% at 10:00", {12}) is None
    assert rm._prompt_item("wait 530 s, then check 511", {511, 530}) is None   # a bare number names no item


def test_prompt_context_is_silent_when_the_prompt_names_no_item(master, cli, monkeypatch):
    master([rec(530)])
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO(json.dumps({"prompt": "fix the 530 timeout"})))
    assert cli("dispatch", "prompt-context") == (0, "", "")


def test_work_on_n_claims_an_open_item_once(master, root, cli, monkeypatch, capsys):
    master([rec(500)])
    for want in ("open -> in-progress", "held"):
        monkeypatch.setattr("sys.stdin", __import__("io").StringIO(json.dumps({"prompt": "work on 500"})))
        assert want in cli("dispatch", "prompt-context")[1]
    assert lifecycle(root, 500) == "in-progress"


def test_prompt_context_is_silent_on_garbage(master, cli, monkeypatch):
    master([rec(500)])
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("not json"))
    assert cli("dispatch", "prompt-context") == (0, "", "")


# ---- transit

def test_transit_holds_and_releases(master, root, cli):
    master([rec(1, "reviewing")])
    me = subprocess.Popen(["sleep", "30"])
    try:
        assert cli("transit", "begin", 1, "--to", "integrating", "--pid", me.pid)[0] == 0
        assert lifecycle(root) == "integrating"
        rc, _, err = cli("transit", "begin", 1, "--to", "integrating", "--pid", me.pid)
        assert rc == 2 and "already integrating" in err
        assert cli("transit", "end", 1, "--fail")[0] == 0
        assert lifecycle(root) == "reviewing"
        cli("transit", "begin", 1, "--to", "integrating", "--pid", me.pid)
        assert cli("transit", "end", 1, "--ok")[0] == 0
        assert lifecycle(root) == "integrated"
        cli("transit", "begin", 1, "--to", "promoting", "--pid", me.pid)
        cli("transit", "end", 1, "--ok", "--evidence", "live abc")
    finally:
        me.kill()
    got = items(root)[1]
    assert got["lifecycle"] == "verified" and got["date"] and "verified " in got["delivered"] and "(live abc)" in got["delivered"]


def test_a_dead_holder_is_reverted_on_read(master, root, cli):
    master([rec(1, "reviewing")])
    cli("transit", "begin", 1, "--to", "promoting", "--pid", DEAD_PID)
    assert rm.transit_rows(str(root)) == []
    assert lifecycle(root) == "reviewing"


# ---- queue

@pytest.fixture
def repo(tmp_path, monkeypatch):
    path = tmp_path / "repo"
    git = lambda *a: subprocess.run(["git", "-C", str(path), *a], check=True, capture_output=True, text=True).stdout
    path.mkdir()
    git("init", "-q", "-b", "main")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x")
    git("branch", "tooling/i1")
    monkeypatch.setenv("WOW_QUEUE_REPO", str(path))
    return git("rev-parse", "HEAD").strip()


PASSED = dict(runs=[run(at="2026-01-01T01:00:00Z")],
              briefs=[brief(), brief(rev=2, source="handback", at="2026-01-01T02:00:00Z", body="acceptance: pass")],
              vplans=[PLAN])


def test_queue_add_approves_a_reviewed_passing_head(master, root, repo, cli):
    master([rec(1, "reviewing")], **PASSED)
    rc, out, err = cli("queue", "add", 1, "--sha", repo[:10])
    assert rc == 0, err
    (row,) = rm._queue_rows()
    assert (row["state"], row["branch"], row["sha"]) == ("queued", "tooling/i1", repo)
    assert "already in the queue" in cli("queue", "add", 1)[2]
    assert cli("queue", "drop", 1)[0] == 0 and rm._queue_rows()[0]["state"] == "dropped"


def _queued(master, cli, repo, state, log=None, note=""):
    master([rec(1, "reviewing")], **PASSED)
    assert cli("queue", "add", 1, "--sha", repo[:10])[0] == 0
    con = rm.open_rw(rm._root)
    with con:
        con.execute("UPDATE item_queue SET state=?, log=?, note=?", (state, log, note))
    con.close()


def test_queue_wait_reports_a_landed_row(master, repo, cli):
    _queued(master, cli, repo, "landed", note="promoted")
    rc, out, _ = cli("queue", "wait", 1, "--poll", 0)
    assert rc == 0 and "item 1 landed - promoted" in out


def test_queue_wait_prints_the_failing_log_lines(master, repo, cli, tmp_path):
    log = tmp_path / "q.log"
    log.write_text("=== Re-standing ===\nwatch: FAILED - 1 ERROR/WARN line(s)\n  Server.log: ERRORboom\nnoise\n")
    _queued(master, cli, repo, "failed", log=str(log), note="live watch failed")
    rc, out, _ = cli("queue", "wait", 1, "--poll", 0)
    assert rc == 1 and "watch: FAILED" in out and "Server.log: ERRORboom" in out and "noise" not in out


def test_queue_wait_times_out_on_a_row_that_never_lands(master, repo, cli, monkeypatch):
    _queued(master, cli, repo, "landing")
    monkeypatch.setattr(rm, "_queue_call", lambda req, timeout=600: {"ok": True})
    rc, out, _ = cli("queue", "wait", 1, "--poll", 0, "--timeout", 0)
    assert rc == 1 and "timed out" in out


def test_queue_wait_gives_up_when_the_daemon_is_gone(master, repo, cli, monkeypatch):
    _queued(master, cli, repo, "queued")
    monkeypatch.setattr(rm, "_queue_call", lambda req, timeout=600: None)
    rc, out, _ = cli("queue", "wait", 1, "--poll", 0, "--timeout", 60)
    assert rc == 1 and "daemon is not running" in out


@pytest.mark.parametrize("lc", rm.UNREVIEWED_LIFECYCLES)
def test_queue_add_refuses_an_unreviewed_item(master, repo, cli, lc):
    master([rec(1, lc)], **PASSED)
    assert "nobody has reviewed it" in cli("queue", "add", 1)[2]


def test_queue_add_takes_a_reviewed_head_whatever_the_run_claimed(master, repo, cli):
    master([rec(1, "reviewing")], runs=PASSED["runs"], vplans=[PLAN],
           briefs=[brief(), brief(rev=2, source="handback", at="2026-01-01T02:00:00Z", body="acceptance: fail")])
    assert cli("queue", "add", 1, "--sha", repo[:10])[0] == 0


def test_queue_add_refuses_a_wrong_or_missing_head(master, repo, cli):
    master([rec(1, "reviewing")], **PASSED)
    assert "not the approved" in cli("queue", "add", 1, "--sha", "0000000")[2]
    assert "does not exist" in cli("queue", "add", 1, "--branch", "nope")[2]
    master([rec(1, "reviewing")], **dict(PASSED, vplans=[dict(PLAN, verdict="human", body="expected")]))
    assert "--auto needs the latest vplan verdict to be auto" in cli("queue", "add", 1, "--auto")[2]


def test_queue_add_refuses_a_plan_failing_vplan_check(master, repo, cli):
    # item 704: a bullet-list auto plan (set before item 759) reached the drainer and ran `missing-spawn`
    bullets = dict(PLAN, body="after the `missing-spawn` row is gone\n- `true` prints nothing\nExpected: exit 0")
    master([rec(1, "reviewing")], **dict(PASSED, vplans=[bullets]))
    rc, _, err = cli("queue", "add", 1)
    assert rc == 2 and "fails `vplan check`" in err and "no numbered steps" in err
