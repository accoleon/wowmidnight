#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "plumbum>=2.0,<3", "psutil>=7.2,<8", "click>=8.5,<9"]
# ///
"""Offline tests of tools/dispatch/dispatch with fake `claude-api`, `usage` and `isolate` executables. No model call.

Run: `tools/dispatch/tests/selftest.sh`.
"""

import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest
from click.testing import CliRunner

TOOL = Path(__file__).resolve().parents[1] / "dispatch"
loader = SourceFileLoader("dispatch_tool", str(TOOL))
spec = importlib.util.spec_from_loader("dispatch_tool", loader)
dp = importlib.util.module_from_spec(spec)
sys.modules["dispatch_tool"] = dp
loader.exec_module(dp)
reg = dp.reg

# The fake claude-api: records argv, stdin, cwd and whether the registry holds its own pid while it runs, writes a
# session transcript under $HOME/.claude-api, then prints a result per $FAKE_MODE (ok | cap | fail | crash).
FAKE_CLAUDE = r"""#!/usr/bin/env python3
import glob, json, os, sys
argv = sys.argv[1:]
prompt = sys.stdin.read()
sid = argv[argv.index("--session-id") + 1] if "--session-id" in argv else argv[argv.index("--resume") + 1]
metas = [json.load(open(p)) for p in glob.glob(os.path.join(os.environ["RUNTIME_ROOT"], "dispatch", "*", "meta.json"))]
mine = [m for m in metas if m.get("session_id") == sid]
calls = json.load(open(os.environ["FAKE_DUMP"])) if os.path.exists(os.environ["FAKE_DUMP"]) else []
calls.append({"argv": argv, "prompt": prompt, "cwd": os.getcwd(), "project_dir": os.environ.get("CLAUDE_PROJECT_DIR"),
              "registered": bool(mine) and mine[0].get("pid") == os.getpid() and mine[0].get("ended_at") is None})
json.dump(calls, open(os.environ["FAKE_DUMP"], "w"))
proj = os.path.join(os.environ["HOME"], ".claude-api", "projects", "-repo")
os.makedirs(proj, exist_ok=True)
with open(os.path.join(proj, sid + ".jsonl"), "a") as f:
    f.write(json.dumps({"type": "user", "timestamp": "2026-12-01T10:00:00Z", "message": {"content": prompt}}) + "\n")
mode = os.environ.get("FAKE_MODE", "ok")
if mode == "ok":
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "## Report\nacceptance: pass",
                      "total_cost_usd": 1.25, "num_turns": 7}))
elif mode == "cap":
    print(json.dumps({"type": "result", "subtype": "error_max_budget_usd", "is_error": True, "total_cost_usd": 5.02}))
    sys.exit(1)
elif mode == "sleep":
    import time
    time.sleep(60)
elif mode == "fail":
    print(json.dumps({"type": "result", "subtype": "error_during_execution", "is_error": True, "total_cost_usd": 0.4}))
    sys.exit(1)
else:
    print("boom: no credit", file=sys.stderr)
    sys.exit(3)
"""

FAKE_USAGE = """#!/usr/bin/env python3
import os, sys
open(os.environ['FAKE_USAGE_LOG'], 'a').write(' '.join(sys.argv[1:]) + '\\n')
if sys.argv[1] == 'pace':
    sys.exit(int(os.environ.get('FAKE_PACE_RC', '0')) or print(os.environ.get('FAKE_PACE', '{}')))
"""

FAKE_ISOLATE = """#!/usr/bin/env python3
import os, sys
open(os.environ['FAKE_ISOLATE_LOG'], 'a').write(' '.join(sys.argv[1:]) + ' cwd=' + os.getcwd() + '\\n')
if os.environ.get('FAKE_ISOLATE_FAIL'):
    print('isolate: refused', file=sys.stderr); sys.exit(1)
os.makedirs(os.path.join(os.getcwd(), '.claude', 'worktrees', sys.argv[2]))
"""

PACE = {"billing_choice": "api", "api_slice_room": 2, "api_slice_cap": 3, "live_slices_api": 1,
        "dispatch_cap_usd": {"opus": 12, "sonnet": 4}}


def install(bindir, name, body):
    p = bindir / name
    p.write_text(body)
    p.chmod(0o755)


@pytest.fixture
def env(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    install(bindir, "claude-api", FAKE_CLAUDE)
    install(bindir, "usage", FAKE_USAGE)
    install(bindir, "isolate", FAKE_ISOLATE)
    repo = tmp_path / "repo"
    (repo / ".claude" / "agents").mkdir(parents=True)
    for agent in dp.AGENTS:
        (repo / ".claude" / "agents" / f"{agent}.md").write_text(
            f"---\nname: {agent}\ntools: Read, Write, Edit, Grep, Glob, Bash\nmodel: sonnet\n---\n\nbody\n")
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bindir}:{os.environ['PATH']}")
    monkeypatch.setenv("RUNTIME_ROOT", str(tmp_path / "runtime"))
    monkeypatch.setenv("WOW_DISPATCH_REPO", str(repo))
    monkeypatch.setenv("WOW_USAGE_CMD", str(bindir / "usage"))
    monkeypatch.setenv("WOW_ISOLATE_CMD", str(bindir / "isolate"))
    monkeypatch.setenv("FAKE_DUMP", str(tmp_path / "dump.json"))
    monkeypatch.setenv("FAKE_USAGE_LOG", str(tmp_path / "usage.log"))
    monkeypatch.setenv("FAKE_ISOLATE_LOG", str(tmp_path / "isolate.log"))
    monkeypatch.setenv("FAKE_PACE", json.dumps(PACE))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", "/parent/session/dir")
    (tmp_path / "prompt.md").write_text("Item 1846: do the thing.\n## Staging\n```\n.learn 1\n```\n")
    return tmp_path


def cli(*args):
    return CliRunner().invoke(dp.cli, list(args))


def run_slice(env, *extra):
    return cli("run", "--agent", "wow_slice", "--description", "item 1846: slice run", "--prompt-file",
               str(env / "prompt.md"), *extra)


def calls(env):
    return json.loads((env / "dump.json").read_text())


def ledger(env):
    return [line.split() for line in (env / "usage.log").read_text().splitlines() if line.startswith("ledger")]


def only_meta(env):
    runs = reg.load_runs(env / "runtime" / "dispatch")
    assert len(runs) == 1
    return runs[0]


def test_run_starts_claude_api_and_reports(env):
    r = run_slice(env)
    assert r.exit_code == 0, r.output
    c = calls(env)[0]
    argv = c["argv"]
    assert argv[:4] == ["-p", "--agent", "wow_slice", "--model"] and argv[4] == "sonnet"
    for flag, val in (("--max-budget-usd", "4"), ("--output-format", "json"), ("--permission-mode", "auto"),
                      ("--permission-prompts", "none"), ("--tools", "Read,Write,Edit,Grep,Glob,Bash")):
        assert argv[argv.index(flag) + 1] == val, flag
    assert "--allowedTools" not in argv
    meta = only_meta(env)
    assert argv[argv.index("--session-id") + 1] == meta["session_id"]
    assert c["prompt"] == (env / "prompt.md").read_text()
    assert c["cwd"] == str(env / "repo")
    assert c["project_dir"] is None            # the parent session's project dir is not inherited
    assert c["registered"]                     # the registry held the claude pid while it ran
    assert (meta["item"], meta["agent"], meta["model"], meta["status"], meta["cost_usd"]) == (
        1846, "wow_slice", "sonnet", "ok", 1.25)
    assert meta["ended_at"] and not reg.is_live(meta)
    report = Path(meta["dir"]) / "report-1.md"
    assert report.read_text() == "## Report\nacceptance: pass\n"
    assert (Path(meta["dir"]) / "report.md").read_text() == report.read_text()
    assert f"report: {report}" in r.output and f"session: {meta['session_id']}" in r.output
    assert "cost: $1.2500 (cap $4)" in r.output and "status: ok (exit 0)" in r.output
    row = ledger(env)
    assert row == [["ledger", "add", "--tool", "dispatch-wow_slice", "--cost", "1.250000", "--model", "sonnet",
                    "--note", meta["run"], "#1", "ok"]]


def test_cap_per_model_from_the_config_and_the_defaults(env, monkeypatch):
    assert dp.cap_for("opus", PACE) == 12 and dp.cap_for("sonnet", PACE) == 4
    assert dp.cap_for("opus", {}) == 10 and dp.cap_for("sonnet", None) == 5
    assert dp.cap_for("opus", {"dispatch_cap_usd": {"opus": -1}}) == 10
    r = run_slice(env, "--model", "opus")
    assert r.exit_code == 0, r.output
    argv = calls(env)[0]["argv"]
    assert argv[argv.index("--max-budget-usd") + 1] == "12"
    r = run_slice(env, "--max-budget-usd", "2.5")
    argv = calls(env)[1]["argv"]
    assert argv[argv.index("--max-budget-usd") + 1] == "2.5"


def test_ledger_row_when_the_cap_is_hit(env, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "cap")
    r = run_slice(env)
    assert r.exit_code == 1
    meta = only_meta(env)
    assert (meta["status"], meta["cost_usd"]) == ("cap", 5.02)
    assert ledger(env)[0][5:] == ["5.020000", "--model", "sonnet", "--note", meta["run"], "#1", "cap"]
    assert "status: cap (exit 1)" in r.output
    assert "(no result: cap" in (Path(meta["dir"]) / "report.md").read_text()


def test_ledger_row_when_the_run_fails(env, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "fail")
    assert run_slice(env).exit_code == 1
    assert ledger(env)[0][5] == "0.400000" and ledger(env)[0][-1] == "failed"
    monkeypatch.setenv("FAKE_MODE", "crash")
    r = run_slice(env)
    assert r.exit_code == 1 and "cost: unknown" in r.output
    row = ledger(env)[1]
    assert row[5] == "0.000000" and row[-6:] == ["#1", "failed", "cost", "unknown:", "no", "result"]
    meta = [m for m in reg.load_runs(env / "runtime" / "dispatch") if m["invocations"][0]["exit_code"] == 3][0]
    assert "boom: no credit" in (Path(meta["dir"]) / "report.md").read_text()


def test_room_zero_or_unreadable_pace_refuses_unless_overridden(env, monkeypatch):
    monkeypatch.setenv("FAKE_PACE", json.dumps({**PACE, "api_slice_room": 0}))
    r = run_slice(env)
    assert r.exit_code == 2 and "refused: the API slice room is 0" in r.output
    assert not (env / "dump.json").exists()
    monkeypatch.setenv("FAKE_PACE_RC", "3")
    r = run_slice(env)
    assert r.exit_code == 2 and "pace cannot be read" in r.output
    r = run_slice(env, "--ignore-room")
    assert r.exit_code == 0, r.output
    argv = calls(env)[0]["argv"]
    assert argv[argv.index("--max-budget-usd") + 1] == "5"   # no pace: the built-in sonnet cap


def test_the_description_must_name_one_item(env):
    r = cli("run", "--agent", "wow_slice", "--description", "a run", "--prompt", "no item here")
    assert r.exit_code == 2 and "exactly one item" in r.output


def test_wow_tooling_gets_its_own_worktree(env):
    r = cli("run", "--agent", "wow_tooling", "--model", "opus", "--description", "item 1846: tooling",
            "--prompt-file", str(env / "prompt.md"))
    assert r.exit_code == 0, r.output
    meta = only_meta(env)
    name = meta["worktree"]
    assert name.startswith("dispatch-i1846-") and meta["branch"] == f"work/{name}"
    wt = env / "repo" / ".claude" / "worktrees" / name
    assert meta["cwd"] == str(wt) and calls(env)[0]["cwd"] == str(wt)
    assert (env / "isolate.log").read_text() == f"create {name} --ref main cwd={env / 'repo'}\n"
    assert f"Your worktree: `{wt}` on branch `work/{name}`" in calls(env)[0]["prompt"]
    assert f"worktree: {wt} (branch work/{name})" in r.output
    assert ledger(env)[0][3] == "dispatch-wow_tooling"


def test_worktree_failure_starts_nothing(env, monkeypatch):
    monkeypatch.setenv("FAKE_ISOLATE_FAIL", "1")
    r = cli("run", "--agent", "wow_tooling", "--description", "item 1846: tooling", "--prompt", "x")
    assert r.exit_code == 2 and "isolate create" in r.output and "refused" in r.output
    assert not (env / "dump.json").exists()
    meta = only_meta(env)
    assert meta["status"] == "failed" and not reg.is_live(meta)


def test_resume_continues_the_session_under_a_fresh_cap(env, monkeypatch):
    assert run_slice(env).exit_code == 0
    meta = only_meta(env)
    monkeypatch.setenv("FAKE_MODE", "cap")
    r = cli("resume", meta["run"][:16], "--prompt", "follow up: check the log", "--model", "opus")
    assert r.exit_code == 1, r.output
    c = calls(env)[1]
    argv = c["argv"]
    assert argv[argv.index("--resume") + 1] == meta["session_id"] and "--session-id" not in argv
    assert argv[argv.index("--max-budget-usd") + 1] == "12" and argv[argv.index("--model") + 1] == "opus"
    assert c["prompt"] == "follow up: check the log" and c["cwd"] == meta["cwd"] and c["registered"]
    meta = only_meta(env)
    assert [i["status"] for i in meta["invocations"]] == ["ok", "cap"]
    assert [i["cap_usd"] for i in meta["invocations"]] == [4, 12]
    assert meta["cost_usd"] == 6.27 and meta["status"] == "cap"
    assert (Path(meta["dir"]) / "prompt-2.md").read_text() == "follow up: check the log"
    assert [row[-2:] for row in ledger(env)] == [["#1", "ok"], ["#2", "cap"]]
    assert ledger(env)[1][7] == "opus"


def test_resume_refuses_a_live_run_and_an_unknown_one(env):
    assert run_slice(env).exit_code == 0
    meta = only_meta(env)
    raw = json.loads((Path(meta["dir"]) / "meta.json").read_text())
    raw.update(ended_at=None, pid=os.getpid(), proc_start=dp.claude_sessions.proc_start(os.getpid()))
    (Path(meta["dir"]) / "meta.json").write_text(json.dumps(raw))
    r = cli("resume", meta["run"], "--prompt", "more")
    assert r.exit_code == 2 and "still running" in r.output
    assert cli("resume", "nope", "--prompt", "x").exit_code == 2


def test_sigterm_kills_the_run_and_still_writes_its_row(env):
    e = dict(os.environ, FAKE_MODE="sleep")
    p = subprocess.Popen([sys.executable, str(TOOL), "run", "--agent", "wow_slice", "--description", "item 1846: x",
                          "--prompt", "x"], env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    deadline = time.time() + 20
    while not (env / "dump.json").exists() and time.time() < deadline:
        time.sleep(0.05)
    meta = only_meta(env)
    assert reg.is_live(meta) and calls(env)[0]["registered"]
    p.send_signal(signal.SIGTERM)
    out, err = p.communicate(timeout=20)
    assert p.returncode == 1, (out, err)
    meta = only_meta(env)
    assert meta["status"] == "killed" and meta["ended_at"] and not reg.is_live(meta)
    assert not dp.psutil.pid_exists(meta["pid"]) or dp.psutil.Process(meta["pid"]).status() == "zombie"
    assert ledger(env)[0][-6:] == ["#1", "killed", "cost", "unknown:", "no", "result"]


def test_registry_liveness(tmp_path):
    me, start = os.getpid(), dp.claude_sessions.proc_start(os.getpid())
    assert reg.is_live({"pid": me, "proc_start": start, "ended_at": None})
    assert not reg.is_live({"pid": me, "proc_start": start, "ended_at": "2026-12-01T00:00:00Z"})
    assert not reg.is_live({"pid": me, "proc_start": "1", "ended_at": None})            # a reused pid
    assert not reg.is_live({"pid": 2 ** 22 + 12345, "proc_start": start, "ended_at": None})   # a dead pid
    assert not reg.is_live({"pid": None, "ended_at": None})
    root = tmp_path / "dispatch"
    for name, agent, pid in (("a", "wow_slice", me), ("b", "wow_tooling", me), ("c", "wow_slice", 2 ** 22 + 1)):
        (root / name).mkdir(parents=True)
        (root / name / "meta.json").write_text(json.dumps({"agent": agent, "pid": pid, "proc_start": start}))
    (root / "prompts").mkdir()
    assert [m["run"] for m in reg.live_runs(root, "wow_slice")] == ["a"]
    assert [m["run"] for m in reg.live_runs(root)] == ["a", "b"]


def test_list_and_show(env):
    assert run_slice(env).exit_code == 0
    meta = only_meta(env)
    r = cli("list")
    assert meta["run"] in r.output and "ok" in r.output and "$1.25" in r.output
    r = cli("list", "--item", "1", "--json")
    assert json.loads(r.output) == []
    r = cli("show", meta["run"])
    assert r.exit_code == 0 and "acceptance: pass" in r.output and "#1 ok exit 0 $1.2500 (cap $4)" in r.output
    assert reg.transcript(meta) == Path(env / "home" / ".claude-api" / "projects" / "-repo" / f"{meta['session_id']}.jsonl")


def test_permission_mode_dontask_preapproves_the_agent_tools(env):
    assert run_slice(env, "--permission-mode", "dontAsk").exit_code == 0
    argv = calls(env)[0]["argv"]
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert argv[argv.index("--allowedTools") + 1] == "Read,Write,Edit,Grep,Glob,Bash"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", *sys.argv[1:]]))
