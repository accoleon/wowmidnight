"""Operations on the one shared master: the event log, backups (48 hourly + 14 daily), restore, and the
linked-worktree write gate."""
import json
import os
import sqlite3
import subprocess
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from hypothesis import given, strategies as st

from conftest import items, rec, rm


# ---- log

def test_log_lists_an_items_writes_newest_first_and_limits_by_write(master, root, cli, monkeypatch):
    clock = iter(f"2026-01-01T00:00:0{i}Z" for i in range(10))
    monkeypatch.setattr(rm, "now_ts", lambda: next(clock))   # a write is keyed by its second: one per write here
    master([rec(1)])
    cli("record", 1, "--note", "a")
    cli("record", 1, "--note", "b", "--what", "w2")
    rows = json.loads(cli("log", 1, "--json")[1])
    assert [(r["verb"], r["field"], r["after"]) for r in rows[:3]] == [("record", "what", "w2"), ("record", "note", "b"),
                                                                      ("record", "note", "a")]
    assert rows[0]["session"] == "test-session"
    assert {r["after"] for r in json.loads(cli("log", 1, "--json", "--limit", 1)[1])} == {"w2", "b"}


# ---- backups

stamp_st = st.datetimes(min_value=datetime(2026, 1, 1), max_value=datetime(2026, 3, 1)).map(
    lambda d: d.strftime("%Y%m%dT%H%M%SZ"))


@given(st.lists(stamp_st, unique=True, max_size=200))
def test_prune_keeps_the_newest_48_and_the_newest_of_each_of_the_newest_14_days(stamps):
    keep = rm.prune_keep(stamps)
    newest = sorted(stamps, reverse=True)
    days = sorted({s[:8] for s in stamps}, reverse=True)[:rm.BACKUP_DAILY]
    want = set(newest[:rm.BACKUP_HOURLY]) | {max(s for s in stamps if s[:8] == d) for d in days}
    assert keep == want


def test_backup_then_restore_brings_the_master_back_and_keeps_later_events(master, root, cli):
    master([rec(1, note="before")])
    rc, out, _ = cli("backup", "--json")
    stamp = json.loads(out)["stamp"]
    cli("record", 1, "--note", "after")
    assert cli("restore", stamp, "--dry-run")[0] == 0 and items(root)[1]["note"] == "after"
    rc, out, _ = cli("restore", stamp, "--json")
    assert rc == 0
    saved = json.loads(out)["saved"]
    assert items(root)[1]["note"] == "before"
    with sqlite3.connect(root / rm.MASTER_REL) as con:
        ev = con.execute("SELECT field, after FROM item_events WHERE item = 1 AND field = 'note'").fetchall()
        restore = con.execute("SELECT before, after FROM item_events WHERE verb = 'restore'").fetchone()
    assert ("note", "after") in ev and restore == (saved, stamp)


def test_restore_is_refused_while_a_dispatch_runs(master, cli):
    master([rec(1, "running")],
           dispatch=[dict(dict.fromkeys(rm.DISPATCH_FIELDS), num=1, state="running", brief_rev=1, agent="wow_slice",
                          model="m", pid=os.getpid())])
    stamp = json.loads(cli("backup", "--json")[1])["stamp"]
    rc, _, err = cli("restore", stamp)
    assert rc == 2 and "dispatch running for item(s) 1" in err


def test_concurrent_writers_never_fail_and_every_write_is_logged(master, root):
    master([rec(1)])
    env = dict(os.environ, ROADMAP_ROOT=str(root), WOW_REFRESH_CMD="true")
    procs = [subprocess.Popen([str(rm.__file__), "record", "1", "--no-usage", "--note", f"n{i}"], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for i in range(20)]
    errs = [p.communicate()[1] for p in procs]
    assert [p.returncode for p in procs] == [0] * 20, errs
    with sqlite3.connect(root / rm.MASTER_REL) as con:
        assert con.execute("SELECT COUNT(*) FROM item_events WHERE field = 'note'").fetchone()[0] == 20


# ---- the linked-worktree gate

def ns(cmd, **kw):
    return SimpleNamespace(cmd=cmd, **kw)


@pytest.mark.parametrize("args,write", [
    (ns("record"), True), (ns("list"), False), (ns("backfill-runs", apply=False), False),
    (ns("backfill-runs", apply=True), True), (ns("dispatch", dispatch_cmd="status"), False),
    (ns("dispatch", dispatch_cmd="end"), True), (ns("run", run_cmd="backfill-models", dry_run=True), False),
    (ns("brief", brief_cmd="show"), False), (ns("queue", queue_cmd="add"), True),
])
def test_is_write(args, write):
    assert rm.is_write(args) is write


@pytest.mark.parametrize("args,allowed", [
    (ns("dispatch", dispatch_cmd="end"), True), (ns("run", run_cmd="add"), True),
    (ns("brief", brief_cmd="set", source="handback"), True), (ns("brief", brief_cmd="set", source="main"), False),
    (ns("record"), False),
])
def test_a_linked_worktree_writes_only_what_a_run_reports(args, allowed):
    assert rm.worktree_allowed(args) is allowed


def test_the_gate_refuses_a_shared_master_write_from_a_linked_worktree(monkeypatch, root):
    monkeypatch.setattr(rm, "_linked_worktree", lambda path: True)
    monkeypatch.setattr(rm, "shared_master", lambda path: True)
    with pytest.raises(rm.UsageError, match="through the main checkout"):
        rm.worktree_gate(ns("record"))
    rm.worktree_gate(ns("run", run_cmd="add"))
    monkeypatch.setattr(rm, "shared_master", lambda path: False)   # a fixture master is never gated
    rm.worktree_gate(ns("record"))


def test_linked_worktree_detection(tmp_path):
    main = tmp_path / "main"
    main.mkdir()
    git = lambda *a: subprocess.run(["git", "-C", str(main), *a], check=True, capture_output=True)
    git("init", "-q")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x")
    git("worktree", "add", "-q", str(tmp_path / "wt"))
    assert rm._linked_worktree(str(tmp_path / "wt")) and not rm._linked_worktree(str(main))
    assert not rm._linked_worktree(str(tmp_path))
    assert rm.main_checkout(str(tmp_path / "wt")) == str(main.resolve())
