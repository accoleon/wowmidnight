"""The work flow a claiming session drives: the prompt hook's claim (`work on N`: open -> in-progress), the runs'
acceptance rows (`run acceptance` / `run status`), transit (integrating/promoting held by a live pid), the merge
queue's approval gate, and the schema-17 migration that maps the retired dispatch lifecycles away."""
import io
import json
import sqlite3
import subprocess

import pytest

from conftest import items, rec, rm

PLAN = {"num": 1, "rev": 1, "verdict": "auto", "created_at": "2026-01-01T00:00:00Z", "source": "main",
        "body": "1. run `x`\nexpected: ok"}
GONE = ("ready-for-dispatch", "running", "ready-for-review", "reviewing")


def _reaped_pid():
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


DEAD_PID = _reaped_pid()   # a process that ran and was reaped


def run(num=1, at="2026-01-01T01:00:00Z", phase="run", source=None, agent="wow_slice"):
    return {"num": num, "phase": phase, "route": "sonnet", "agent": agent, "started_at": at,
            "source": source or f"mark:{at}:{phase}"}


def lifecycle(root, num=1):
    return items(root)[num]["lifecycle"]


def prompt(monkeypatch, text):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": text})))


# ---- the closed set

def test_the_dispatch_lifecycles_are_gone():
    assert not set(GONE) & set(rm.LIFECYCLES)
    assert rm.WORK_LIFECYCLES == ("open", "in-progress", "integrating", "integrated", "promoting")
    assert set(rm.LEGACY_LIFECYCLES) == set(GONE)
    assert not any(g in rm.LIFECYCLE_FLOW for g in GONE)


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
    prompt(monkeypatch, "fix the 530 timeout")
    assert cli("prompt-context") == (0, "", "")


def test_work_on_n_claims_an_open_item_once(master, root, cli, monkeypatch):
    master([rec(500)])
    prompt(monkeypatch, "work on 500")
    assert json.loads(cli("prompt-context")[1])["hookSpecificOutput"]["additionalContext"] == (
        "[roadmap] item 500: lifecycle open -> in-progress (claimed for this session)")
    prompt(monkeypatch, "work on 500")
    assert "lifecycle in-progress (held - unless this session took it" in cli("prompt-context")[1]
    assert lifecycle(root, 500) == "in-progress"


def test_naming_an_open_item_without_work_on_does_not_claim_it(master, root, cli, monkeypatch):
    master([rec(500)])
    prompt(monkeypatch, "what is item 500 about?")
    out = cli("prompt-context")[1]
    assert out.startswith("[roadmap] item 500: lifecycle open; ") and "`work on 500`" in out
    assert lifecycle(root, 500) == "open"


@pytest.mark.parametrize("lc,want", [
    ("integrating", "a framework integrate/promote is running on it"),
    ("integrated", "framework promotion promote --item 500"),
])
def test_prompt_context_names_the_next_step_of_a_landing(master, cli, monkeypatch, lc, want):
    master([rec(500, lc)])
    prompt(monkeypatch, "item 500")
    out = cli("prompt-context")[1]
    assert want in out and "dispatch" not in out and "brief" not in out


def prompt_json(monkeypatch, text, **extra):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": text, **extra})))


def test_work_on_n_sets_the_session_title_on_a_claim(master, root, cli, monkeypatch):
    master([rec(500, what="Fix   the\nthing")])
    prompt(monkeypatch, "work on 500")
    out = json.loads(cli("prompt-context")[1])["hookSpecificOutput"]
    assert out["hookEventName"] == "UserPromptSubmit"
    assert out["additionalContext"] == "[roadmap] item 500: lifecycle open -> in-progress (claimed for this session)"
    assert out["sessionTitle"] == "Item 500: Fix the thing"
    assert lifecycle(root, 500) == "in-progress"


def test_work_on_n_sets_the_session_title_on_an_in_progress_item(master, cli, monkeypatch):
    master([rec(500, "in-progress", what="Fix it")])
    prompt(monkeypatch, "working on #500")
    out = json.loads(cli("prompt-context")[1])["hookSpecificOutput"]
    assert out["sessionTitle"] == "Item 500: Fix it" and "held" in out["additionalContext"]


def test_a_mention_sets_no_session_title(master, cli, monkeypatch):
    master([rec(500), rec(501, "in-progress")])
    for text in ("item 500", "#501"):
        prompt(monkeypatch, text)
        out = cli("prompt-context")[1]
        assert out.startswith("[roadmap] item ") and not out.startswith("{")


def test_the_session_title_is_cut_at_a_word_boundary_within_60_chars(master, cli, monkeypatch):
    master([rec(500, what="alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu")])
    prompt(monkeypatch, "work on 500")
    title = json.loads(cli("prompt-context")[1])["hookSpecificOutput"]["sessionTitle"]
    assert title == "Item 500: alpha beta gamma delta epsilon zeta eta theta…" and len(title) <= 60
    assert rm._session_title(1, "x" * 100) == "Item 1: " + "x" * 51 + "…"
    assert len(rm._session_title(1, "x" * 100)) == 60
    assert rm._session_title(1, "a" * 51) == "Item 1: " + "a" * 51


def test_an_equal_session_title_is_not_set_again(master, cli, monkeypatch):
    master([rec(500, "in-progress", what="Fix it")])
    prompt_json(monkeypatch, "work on 500", session_title="Item 500: Fix it")
    out = cli("prompt-context")[1]
    assert out.startswith("[roadmap] item 500: lifecycle in-progress") and "sessionTitle" not in out


def test_prompt_context_is_silent_on_garbage(master, cli, monkeypatch):
    master([rec(500)])
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert cli("prompt-context") == (0, "", "")


# ---- run acceptance / run status

def test_run_status_counts_run_rows_and_has_no_acceptance_yet(master, cli):
    master([rec(1)], runs=[run(), run(at="2026-01-02T00:00:00Z", agent="main"),
                           run(phase="orchestration", agent="main")])
    st = json.loads(cli("run", "status", 1, "--json")[1])
    assert st == {"runs": 2, "last_acceptance": None}
    assert "last_acceptance: none" in cli("run", "status", 1)[1]


def test_run_acceptance_appends_and_status_reads_the_newest(master, root, cli):
    master([rec(1), rec(2)], runs=[run()])
    assert cli("run", "acceptance", 1, "fail", "--source", "subagent-stop:a1")[0] == 0
    assert cli("run", "acceptance", 2, "pass")[0] == 0
    assert cli("run", "acceptance", 1, "pass", "--source", "subagent-stop:a2")[0] == 0
    st = json.loads(cli("run", "status", 1, "--json")[1])
    assert st["runs"] == 1 and set(st) == {"runs", "last_acceptance"}
    assert {k: st["last_acceptance"][k] for k in ("num", "acceptance", "source")} == \
        {"num": 1, "acceptance": "pass", "source": "subagent-stop:a2"}
    assert [r["acceptance"] for r in rm.read_acceptance(str(root), 1)] == ["fail", "pass"]
    assert json.loads(cli("run", "status", 2, "--json")[1])["last_acceptance"]["source"] == "manual"
    with sqlite3.connect(root / rm.MASTER_REL) as con:   # each append is logged
        ev = con.execute("SELECT item, field, after FROM item_events WHERE field = 'acceptance' ORDER BY id").fetchall()
    assert ev == [(1, "acceptance", "fail (subagent-stop:a1)"), (2, "acceptance", "pass (manual)"),
                  (1, "acceptance", "pass (subagent-stop:a2)")]


def test_run_acceptance_refuses_a_bad_value_and_a_missing_item(master, root, cli):
    master([rec(1)])
    assert cli("run", "acceptance", 1, "maybe")[0] == 2
    assert cli("run", "acceptance", 9, "pass")[0] == 2
    assert rm.read_acceptance(str(root)) == []


def test_acceptance_rows_survive_dump_and_import(master, root, cli, tmp_path):
    master([rec(1)])
    cli("run", "acceptance", 1, "not-run", "--source", "s1")
    cli("run", "acceptance", 1, "pass", "--source", "s2")
    text = cli("dump")[1]
    assert '"kind": "acceptance"' in text
    (tmp_path / "d.jsonl").write_text(text)
    assert cli("import", str(tmp_path / "d.jsonl"))[0] == 0
    assert [(r["acceptance"], r["source"]) for r in rm.read_acceptance(str(root))] == [("not-run", "s1"), ("pass", "s2")]
    assert cli("dump")[1] == text


# ---- transit

def test_transit_holds_and_releases(master, root, cli):
    master([rec(1, "in-progress")])
    me = subprocess.Popen(["sleep", "30"])
    try:
        assert cli("transit", "begin", 1, "--to", "integrating", "--pid", me.pid)[0] == 0
        assert lifecycle(root) == "integrating"
        rc, _, err = cli("transit", "begin", 1, "--to", "integrating", "--pid", me.pid)
        assert rc == 2 and "already integrating" in err
        assert cli("transit", "end", 1, "--fail")[0] == 0
        assert lifecycle(root) == "in-progress"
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
    master([rec(1, "in-progress")])
    cli("transit", "begin", 1, "--to", "promoting", "--pid", DEAD_PID)
    assert rm.transit_rows(str(root)) == []
    assert lifecycle(root) == "in-progress"


# ---- queue

def _git_repo(path, *branches):
    git = lambda *a: subprocess.run(["git", "-C", str(path), *a], check=True, capture_output=True, text=True).stdout
    path.mkdir()
    git("init", "-q", "-b", "main")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x")
    for b in branches:
        git("branch", b)
    return git("rev-parse", "HEAD").strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repo with the older tooling/i1 head, and an empty framework clone ($SRC) - never the real trinitycore."""
    monkeypatch.setenv("WOW_QUEUE_REPO", str(tmp_path / "repo"))
    monkeypatch.setenv("SRC", str(tmp_path / "clone"))
    _git_repo(tmp_path / "clone")
    return _git_repo(tmp_path / "repo", "tooling/i1")


def test_queue_add_takes_an_in_progress_head(master, root, repo, cli):
    master([rec(1, "in-progress")], vplans=[PLAN])
    rc, out, err = cli("queue", "add", 1, "--sha", repo[:10])
    assert rc == 0, err
    (row,) = rm._queue_rows()
    assert (row["state"], row["kind"], row["branch"], row["sha"]) == ("queued", "repo", "tooling/i1", repo)
    assert "already in the queue" in cli("queue", "add", 1)[2]
    assert cli("queue", "drop", 1)[0] == 0 and rm._queue_rows()[0]["state"] == "dropped"


def test_queue_add_takes_a_head_whatever_its_last_acceptance(master, repo, cli):
    master([rec(1, "in-progress")], vplans=[PLAN])
    cli("run", "acceptance", 1, "fail")
    assert cli("queue", "add", 1, "--sha", repo[:10])[0] == 0   # the user's review decides; the hook reads acceptance


def test_queue_kind_follows_the_branch_that_exists(repo, tmp_path):
    clone = str(tmp_path / "clone")
    assert rm._queue_kind(1) == "repo"
    assert rm._queue_kind(2) == "repo"   # neither: the repo default, refused later as a missing branch
    assert rm._queue_kind(1, "slice/x") == "slice" and rm._queue_kind(1, "feature/x") == "repo"
    subprocess.run(["git", "-C", clone, "branch", "slice/i2"], check=True)
    assert rm._queue_kind(2) == "slice"
    subprocess.run(["git", "-C", clone, "branch", "slice/i1"], check=True)
    assert rm._queue_kind(1) is None


def test_queue_add_asks_for_the_kind_when_both_heads_exist(master, repo, cli, tmp_path):
    subprocess.run(["git", "-C", str(tmp_path / "clone"), "branch", "slice/i1"], check=True)
    master([rec(1, "in-progress")])
    assert "--kind repo|slice" in cli("queue", "add", 1)[2]


def _queued(master, cli, repo, state, log=None, note=""):
    master([rec(1, "in-progress")], vplans=[PLAN])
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


def test_queue_add_refuses_a_wrong_or_missing_head(master, repo, cli):
    master([rec(1, "in-progress")], vplans=[PLAN])
    assert "not the approved" in cli("queue", "add", 1, "--sha", "0000000")[2]
    assert "does not exist" in cli("queue", "add", 1, "--branch", "nope")[2]
    master([rec(1, "in-progress")], vplans=[dict(PLAN, verdict="human", body="expected")])
    assert "--auto needs the latest vplan verdict to be auto" in cli("queue", "add", 1, "--auto")[2]


def test_queue_add_refuses_a_plan_failing_vplan_check(master, repo, cli):
    bullets = dict(PLAN, body="after the `missing-spawn` row is gone\n- `true` prints nothing\nExpected: exit 0")
    master([rec(1, "in-progress")], vplans=[bullets])
    rc, _, err = cli("queue", "add", 1)
    assert rc == 2 and "fails `vplan check`" in err and "no numbered steps" in err


# ---- the schema-17 migration

def triggers(path):
    with sqlite3.connect(path) as con:
        return sorted(con.execute("SELECT name, tbl_name, sql FROM sqlite_master WHERE type = 'trigger'").fetchall())


def items_sql(path):
    with sqlite3.connect(path) as con:
        return con.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'items'").fetchone()[0]


def schema16(master, root, extra):
    """A schema-16 master: the items CHECK still takes the dispatch lifecycles, no item_acceptance; `extra` is
    {num: old lifecycle} written after the CHECK is widened. -> (path, the triggers as they were)."""
    master([rec(1), rec(9, "verifying"), *(rec(n) for n in extra)])
    path = root / rm.MASTER_REL
    before = triggers(path)
    con = sqlite3.connect(path)
    sql = items_sql(path)
    with con:
        con.execute("PRAGMA writable_schema = ON")
        con.execute("UPDATE sqlite_master SET sql = ? WHERE name = 'items'",
                    (sql.replace("'open','in-progress',", "'open','in-progress'," + ",".join(f"'{g}'" for g in GONE) + ","),))
        con.execute("DROP TABLE item_acceptance")
        con.execute("PRAGMA user_version = 16")
    con.close()
    with sqlite3.connect(path) as con:
        con.executemany("UPDATE items SET lifecycle = ? WHERE num = ?", [(lc, n) for n, lc in extra.items()])
        con.execute("INSERT INTO item_deps VALUES (9, 2)")   # 9 waits on an unsettled item -> waiting (trigger)
        con.execute("INSERT INTO item_transit (num, lifecycle, prev, pid, pid_start, started_at)"
                    " VALUES (5, 'integrating', 'reviewing', 1, NULL, 't')")
        con.execute("UPDATE items SET lifecycle = 'integrating' WHERE num = 5")
    return path, before


OLD = {2: "ready-for-dispatch", 3: "running", 4: "ready-for-review", 5: "reviewing"}


def test_schema_16_maps_every_dispatch_lifecycle_on_the_first_write(master, root, cli):
    path, before = schema16(master, root, OLD)
    assert "'reviewing'" in items_sql(path)
    assert items(root)[3]["lifecycle"] == "running"   # a read never upgrades
    assert rm.read_acceptance(str(root)) == [] and json.loads(cli("run", "status", 3, "--json")[1])["last_acceptance"] is None
    rc, out, _ = cli("migrate")
    assert rc == 0 and "upgraded from 16" in out
    got = {n: r["lifecycle"] for n, r in items(root).items()}
    assert got == {1: "open", 2: "open", 3: "in-progress", 4: "in-progress", 5: "integrating", 9: "waiting"}
    with sqlite3.connect(path) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == rm.SCHEMA_VERSION == 20
        assert con.execute("SELECT prev FROM item_transit WHERE num = 5").fetchone()[0] == "in-progress"
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        with pytest.raises(sqlite3.IntegrityError):   # the rebuilt CHECK refuses the old words
            con.execute("UPDATE items SET lifecycle = 'reviewing' WHERE num = 1")
    assert not any(f"'{g}'" in items_sql(path) for g in GONE)
    assert triggers(path) == before   # re-created exactly as they were
    assert "item_acceptance" in {r[0] for r in sqlite3.connect(path).execute("SELECT name FROM sqlite_master")}
    assert cli("check")[0] == 0


def test_the_migration_is_idempotent(master, root, cli):
    path, _ = schema16(master, root, OLD)
    assert "upgraded from 16" in cli("migrate")[1]
    once = (cli("dump")[1], triggers(path), items_sql(path))
    assert "already current" in cli("migrate")[1]
    assert rm.ensure_schema(rm.connect_db(str(path))) is None
    assert (cli("dump")[1], triggers(path), items_sql(path)) == once


def test_the_migrated_triggers_still_derive_waiting(master, root, cli):
    path, _ = schema16(master, root, OLD)
    cli("migrate")
    assert lifecycle(root, 9) == "waiting"
    assert cli("record", 2, "--lifecycle", "closed", "--evidence", "x", "--no-usage")[0] == 0
    assert lifecycle(root, 9) == "verifying"


def test_a_failed_migration_leaves_the_master_as_it_was(master, root, monkeypatch):
    path, before = schema16(master, root, OLD)
    monkeypatch.setattr(rm, "ACCEPTANCE_STATEMENTS", ("CREATE TABLE broken (",))
    with pytest.raises(sqlite3.OperationalError):
        rm.ensure_schema(rm.connect_db(str(path)))
    with sqlite3.connect(path) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 16
        assert con.execute("SELECT lifecycle FROM items WHERE num = 3").fetchone()[0] == "running"
    assert triggers(path) == before


def test_an_old_dispatch_row_maps_like_the_lifecycle_in_the_8_to_9_rebuild():
    sql = " ".join(rm.ITEMS_UPGRADE_9)
    assert "'ready-for-dispatch'" not in sql and "'ready-for-review'" not in sql
    assert "WHEN 'ready' THEN 'open' ELSE 'in-progress'" in sql


def test_queue_add_prefers_work_and_takes_the_old_kind_name(master, repo, cli, tmp_path):
    r = str(tmp_path / "repo")
    subprocess.run(["git", "-C", r, "branch", "work/i3"], check=True)
    master([rec(1, "in-progress"), rec(3, "in-progress")], vplans=[PLAN])
    assert cli("queue", "add", 3)[0] == 0
    assert cli("queue", "add", 1, "--kind", "tooling")[0] == 0
    rows = {row["num"]: row for row in rm._queue_rows()}
    assert (rows[3]["kind"], rows[3]["branch"]) == ("repo", "work/i3")
    assert (rows[1]["kind"], rows[1]["branch"]) == ("repo", "tooling/i1")


def test_upgrade_queue_kinds_maps_tooling_rows_to_repo():
    con = sqlite3.connect(":memory:")
    old = [s.replace("'repo'", "'tooling'") for s in rm.QUEUE_STATEMENTS]
    for stmt in old:
        con.execute(stmt)
    con.execute("INSERT INTO item_queue (num,kind,branch,sha,approved_at,state,updated_at)"
                " VALUES (1,'tooling','tooling/i1','abc','t','landed','t'), (2,'slice','slice/i2','def','t','queued','t')")
    rm._upgrade_queue_kinds(con)
    rm._upgrade_queue_kinds(con)   # idempotent
    assert con.execute("SELECT num, kind FROM item_queue ORDER BY num").fetchall() == [(1, "repo"), (2, "slice")]
    assert "'repo'" in con.execute("SELECT sql FROM sqlite_master WHERE name='item_queue'").fetchone()[0]
    assert con.execute("SELECT name FROM sqlite_master WHERE name='item_queue_num'").fetchone()


OLD_COST_VIEWS = (
    "DROP VIEW item_cost", "DROP VIEW route_cost", "DROP VIEW agent_cost",
    "CREATE VIEW item_cost AS SELECT num, COUNT(*) AS runs, SUM(pro_5h_pct) AS pro_5h_pct, SUM(pro_wk_pct) AS pro_wk_pct,"
    " SUM(COALESCE(pro_wk_pct,0)) AS usd_amortized FROM item_runs GROUP BY num",
    "CREATE VIEW route_cost AS SELECT route, phase, SUM(pro_wk_pct) AS pro_wk_pct FROM item_runs GROUP BY route, phase",
    "CREATE VIEW agent_cost AS SELECT agent, model, phase, SUM(pro_wk_pct) AS pro_wk_pct FROM item_runs GROUP BY agent, model, phase",
)


def test_schema_18_recreates_the_cost_views_without_quota_percent_or_amortized_dollars(master, root, cli):
    master([rec(1)])
    path = rm.db_path(str(root))
    with sqlite3.connect(path) as con:
        for stmt in OLD_COST_VIEWS:
            con.execute(stmt)
        con.execute("PRAGMA user_version = 17")
    rc, out, _ = cli("migrate")
    assert rc == 0 and "upgraded from 17" in out
    with sqlite3.connect(path) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == rm.SCHEMA_VERSION
        for view in ("item_cost", "route_cost", "agent_cost"):
            cols = [r[1] for r in con.execute(f"PRAGMA table_info({view})")]
            assert "usd_api" in cols and not {"pro_5h_pct", "pro_wk_pct", "usd_amortized"} & set(cols)
        assert con.execute("SELECT COUNT(*) FROM cost_rates").fetchone()[0] == 2   # history stays
    assert "already current" in cli("migrate")[1]


def _commit_on(repo_path, branch, files):
    run = lambda *a: subprocess.run(["git", "-C", str(repo_path), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                    check=True, capture_output=True, text=True).stdout
    run("checkout", "-q", "-b", branch, "main")
    for name, text in files.items():
        (repo_path / name).parent.mkdir(parents=True, exist_ok=True)
        (repo_path / name).write_text(text)
    run("add", "-A")
    run("commit", "-q", "-m", branch)
    sha = run("rev-parse", "HEAD").strip()
    run("checkout", "-q", "main")
    return sha


@pytest.fixture
def guard(tmp_path, monkeypatch):
    """The integration guard as a fake that targets the branch it is given."""
    script = tmp_path / "guard"
    script.write_text('#!/bin/bash\necho "${@: -1}"\n')
    script.chmod(0o755)
    monkeypatch.setenv("WOW_QUEUE_GUARD_CMD", str(script))


def test_queue_add_records_a_companion_conf_branch_of_a_slice_head(master, repo, guard, cli, tmp_path):
    clone = tmp_path / "clone"
    subprocess.run(["git", "-C", str(clone), "branch", "slice/i1"], check=True)
    conf = _commit_on(tmp_path / "repo", "work/i1", {"configs/worldserver.conf": "A=2\n"})
    master([rec(1, "in-progress")], vplans=[PLAN])
    rc, out, err = cli("queue", "add", 1, "--kind", "slice", "--conf-branch", "--conf-sha", conf[:10])
    assert rc == 0, err
    (row,) = rm._queue_rows()
    assert (row["kind"], row["conf_branch"], row["conf_sha"]) == ("slice", "work/i1", conf)
    assert f"conf work/i1 @ {conf[:12]}" in out


@pytest.mark.parametrize("files,why", [({"configs/a.conf": "x\n", "README.md": "y\n"}, "outside configs/"),
                                       ({}, "changes nothing")])
def test_queue_add_refuses_a_conf_branch_that_leaves_configs(master, repo, guard, cli, tmp_path, files, why):
    subprocess.run(["git", "-C", str(tmp_path / "clone"), "branch", "slice/i1"], check=True)
    if files:
        _commit_on(tmp_path / "repo", "work/i1", files)
    else:
        subprocess.run(["git", "-C", str(tmp_path / "repo"), "branch", "work/i1"], check=True)
    master([rec(1, "in-progress")], vplans=[PLAN])
    rc, _, err = cli("queue", "add", 1, "--kind", "slice", "--conf-branch")
    assert rc == 2 and why in err and rm._queue_rows() == []


def test_queue_add_refuses_a_moved_conf_tip_and_a_conf_branch_on_a_repo_head(master, repo, guard, cli, tmp_path):
    subprocess.run(["git", "-C", str(tmp_path / "clone"), "branch", "slice/i1"], check=True)
    _commit_on(tmp_path / "repo", "work/i1", {"configs/worldserver.conf": "A=2\n"})
    master([rec(1, "in-progress")], vplans=[PLAN])
    rc, _, err = cli("queue", "add", 1, "--kind", "slice", "--conf-branch", "--conf-sha", "deadbeef")
    assert rc == 2 and "not the approved" in err
    rc, _, err = cli("queue", "add", 1, "--kind", "repo", "--conf-branch", "work/i1")
    assert rc == 2 and "slice head" in err and rm._queue_rows() == []
