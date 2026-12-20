#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "plumbum>=2.0,<3", "psutil>=7.2,<8", "click>=8.5,<9"]
# ///
"""Offline tests of tools/progress/progress on synthetic transcripts; docker is faked. No model call.

Run: `tools/progress/tests/selftest.sh`.
"""

import datetime
import importlib.util
import json
import os
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest
from click.testing import CliRunner

TOOL = Path(__file__).resolve().parents[1] / "progress"
loader = SourceFileLoader("progress_tool", str(TOOL))
spec = importlib.util.spec_from_loader("progress_tool", loader)
pg = importlib.util.module_from_spec(spec)
sys.modules["progress_tool"] = pg
loader.exec_module(pg)

NOW = datetime.datetime(2026, 1, 15, 20, 0, 0, tzinfo=datetime.UTC)  # 12:00 PST
PREFIX = "-home-test-repo"


def ts(minutes_ago):
    return (NOW - datetime.timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")


def write_run(cfg, aid, prompt, desc, minutes_ago_start, minutes_ago_last, finished=None, calls=(), text="",
              session="s1", project=PREFIX):
    d = cfg / "projects" / project / session / "subagents"
    d.mkdir(parents=True, exist_ok=True)
    meta = {"agentType": "wow_slice", "description": desc, "model": "opus"}
    if finished is not None:
        meta["finished"] = finished
    (d / f"agent-{aid}.meta.json").write_text(json.dumps(meta))
    recs = [{"type": "user", "timestamp": ts(minutes_ago_start), "message": {"role": "user", "content": prompt}},
            {"type": "attachment", "timestamp": ts(minutes_ago_start)}]
    for i, (name, inp) in enumerate(calls):
        recs.append({"type": "assistant", "timestamp": ts(minutes_ago_last + 1),
                     "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}})
        recs.append({"type": "user", "timestamp": ts(minutes_ago_last + 1),
                     "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}]}})
    if text:
        recs.append({"type": "assistant", "timestamp": ts(minutes_ago_last),
                     "message": {"content": [{"type": "text", "text": text}]}})
    else:
        recs.append({"type": "api-request", "timestamp": ts(minutes_ago_last)})
    path = d / f"agent-{aid}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    mt = (NOW - datetime.timedelta(minutes=minutes_ago_last)).timestamp()
    os.utime(path, (mt, mt))
    return path


def register(cfg, session, pid, proc_start):
    d = cfg / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{pid}.json").write_text(json.dumps({"pid": pid, "sessionId": session, "procStart": proc_start}))


CALLS = [("Bash", {"command": "ls /a\n&& echo " + "x" * 200}), ("Read", {"file_path": "/f/one.py"}),
         ("Edit", {"file_path": "/f/two.py"}), ("Bash", {"command": "make"})]


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(pg, "container_status", lambda s: f"Up 3 minutes ({s})" if s else "-")
    c = tmp_path / "cfg"
    register(c, "s1", os.getpid(), pg.claude_sessions.proc_start(os.getpid()))
    write_run(c, "live1", "Item 1385. Slice name: i1385t\nTime budget: 3 h", "item 1385: live", 90, 2,
              calls=CALLS, text="working\nnow checking the log")
    write_run(c, "quiet1", "Item 7. ./stack.sh new qq\nbudget: 90 min", "item 7: quiet", 60, 30, calls=CALLS[:1])
    write_run(c, "done1", "Item 1385. slice-i1385x. 45 minutes", "item 1385: done", 300, 200, finished=True,
              calls=CALLS, text="Delivered the fix.\nDetails below")
    write_run(c, "old1", "Item 9", "item 9: old done", 3000, 2900, finished=True, text="ancient")
    write_run(c, "stale1", "Item 8. stacks/active/zz", "item 8: stale", 700, 600, finished=False, text="hm")
    write_run(c, "other", "Item 5", "item 5: other project", 10, 1, project="-home-else", text="no")
    return c


def run_cli(cfg, *args):
    r = CliRunner().invoke(pg.main, ["--config-dir", str(cfg), "--project-prefix", PREFIX, "--dispatch-dir",
                                     str(cfg.parent / "dispatch"), "--now", NOW.isoformat(), *args])
    assert r.exit_code == 0, r.output
    return r.output


def js(cfg, *args):
    return json.loads(run_cli(cfg, "--json", *args))


def test_default_shows_live_newest_first(cfg):
    out = run_cli(cfg)
    # quiet1 started 60 min ago, live1 90 min ago, stale1 700 min ago
    assert out.index("item 7: quiet") < out.index("item 1385: live") < out.index("item 8: stale")
    assert "[done]" not in out
    assert "other project" not in out


def test_live_block_fields(cfg):
    out = run_cli(cfg)
    assert "started    2026-01-15 10:30 PST" in out
    assert "elapsed    1h30m    budget 3h00m (50% used)" in out
    assert "idle       2m00s\n" in out
    assert "tool calls 4" in out
    assert "now checking the log" in out
    assert "slice      i1385t    container Up 3 minutes (i1385t)" in out


def test_tail_and_truncation(cfg):
    live = next(r for r in js(cfg) if r["agent_id"] == "live1")
    assert live["tail"][:2] == ["Read /f/one.py", "Edit /f/two.py"]
    assert live["tail"][-1] == "Bash make"
    assert len(live["tail"]) == 3
    assert next(r for r in js(cfg, "--tail", "1") if r["agent_id"] == "live1")["tail"] == ["Bash make"]
    first = next(c for c in js(cfg, "--tail", "4")[1]["tail"] if c.startswith("Bash ls"))
    assert len(first) <= len("Bash ") + 100 and "\n" not in first


def test_quiet_flag(cfg):
    out = run_cli(cfg)
    live_block, quiet_block = out.split("item 7: quiet")
    assert "quiet (idle > 10 min)" in quiet_block.split("item 8")[0]
    assert "quiet (idle" not in live_block


def test_budget_variants():
    f = pg.parse_budget
    assert f("Time budget: 3 h") == 3 * 3600
    assert f("budget: 90 min") == 5400
    assert f("2 h wall clock") == 7200
    assert f("about 45 minutes") == 2700
    assert f("Time budget: 1.5 hours") == 5400
    assert f("budget - 20 mins") == 1200
    assert f("no limit given") is None


def test_budget_dash_when_none(cfg):
    write_run(cfg, "nob", "Item 3 do things", "item 3: nobudget", 5, 1)
    out = run_cli(cfg, "--item", "3")
    assert "budget -\n" in out


def test_all_adds_finished_within_since(cfg):
    out = run_cli(cfg, "--all")
    assert "item 1385: done  [done]" in out
    assert "final      Delivered the fix." in out
    assert "ancient" not in out and "old done" not in out
    assert "old done" in run_cli(cfg, "--all", "--since", "100")


def test_idle_unfinished_run_has_ended(cfg):
    out = run_cli(cfg, "--all")
    assert "[ended: no write for 600 min]" in out
    r = next(r for r in js(cfg, "--all") if r["agent_id"] == "stale1")
    assert r["state"] == "ended" and r["end_reason"] == "idle"


def test_interrupted_run_has_ended(cfg):
    path = write_run(cfg, "stop1", "Item 13. Slice name: i13", "item 13: stopped", 30, 5)
    row = {"type": "user", "timestamp": ts(5), "rowSource": "harness", "interruptedBySystem": True,
           "message": {"role": "user", "content": [{"type": "text", "text": "[Request interrupted by user for tool use]"}]}}
    with path.open("a") as f:
        f.write(json.dumps(row) + "\n")
    runs = {r["agent_id"]: r for r in js(cfg)}
    assert runs["stop1"]["state"] == "ended" and runs["stop1"]["end_reason"] == "interrupted"
    assert "[ended: interrupted by the user]" in run_cli(cfg)
    assert runs["live1"]["state"] == "live"


def test_item_filter_includes_finished(cfg):
    ids = {r["agent_id"] for r in js(cfg, "--item", "1385")}
    assert ids == {"live1", "done1"}
    assert {r["agent_id"] for r in js(cfg, "--item", "9")} == set()
    assert {r["agent_id"] for r in js(cfg, "--item", "9", "--since", "100")} == {"old1"}


def test_json_shape(cfg):
    runs = js(cfg)
    live = next(r for r in runs if r["agent_id"] == "live1")
    assert live["item"] == 1385 and live["state"] == "live" and live["budget_pct"] == 50
    assert live["slice"] == "i1385t" and live["tool_calls"] == 4 and live["idle_s"] == 120
    assert {r["agent_id"] for r in runs} == {"live1", "quiet1", "stale1"}


def test_slice_parsing():
    f = pg.find_slice
    assert f("Slice name: i1385t from tip") == "i1385t"
    assert f("use slice-i1385u here") == "slice-i1385u"
    assert f("run ./stack.sh new abc now") == "abc"
    assert f("see stacks/active/qq/tree") == "qq"
    assert f("nothing") == ""


def test_missing_docker(tmp_path, monkeypatch):
    class NoDocker:
        def __getitem__(self, k):
            raise pg.CommandNotFound("docker", [])

    monkeypatch.setattr(pg, "local", NoDocker())
    assert pg.container_status("i1385t") == "-"
    assert pg.container_status("") == "-"


def test_docker_output(monkeypatch):
    class Cmd:
        def run(self, retcode=None):
            return 0, "Up 5 minutes\nUp 1 minute\n", ""

    class Docker:
        def __getitem__(self, args):
            assert args[:2] == ("ps", "-a") and "name=wow-s1-worldserver" in args
            return Cmd()

    monkeypatch.setattr(pg, "local", {"docker": Docker()})
    assert pg.container_status("s1") == "Up 5 minutes"


def test_no_runs_message(tmp_path):
    out = run_cli(tmp_path / "empty")
    assert out.strip() == "no live runs"


def test_project_prefix_and_discovery(tmp_path):
    assert pg.project_prefix(Path("/home/a.b/c")) == "-home-a-b-c"
    c = tmp_path / "c"
    write_run(c, "a1", "Item 1", "item 1: x", 5, 1, project="-home-test-repo")
    write_run(c, "a2", "Item 2", "item 2: x", 5, 1, project="-home-test-repo--claude-worktrees-w")
    write_run(c, "a3", "Item 3", "item 3: x", 5, 1, project="-home-other")
    assert {p.stem for p in pg.discover([c], PREFIX)} == {"agent-a1", "agent-a2"}
    assert pg.discover([tmp_path / "missing"], PREFIX) == []


def test_dead_parent_ends_the_run_at_once(cfg):
    register(cfg, "gone", 2**22 + 12345, "1")
    register(cfg, "reused", os.getppid(), "1")   # a live pid with another start time
    write_run(cfg, "dead1", "Item 9. Slice name: i9", "item 9: dead", 20, 1, session="gone")
    write_run(cfg, "reuse1", "Item 10. Slice name: i10", "item 10: reuse", 20, 1, session="reused")
    out = run_cli(cfg)
    assert out.count("[ended: parent session gone]") == 2
    runs = {r["agent_id"]: r for r in js(cfg)}
    assert runs["dead1"]["state"] == runs["reuse1"]["state"] == "ended"
    assert runs["live1"]["state"] == "live"


def test_unregistered_parent_is_live_only_while_written(cfg):
    write_run(cfg, "head1", "Item 11. Slice name: i11", "item 11: headless", 30, 5, session="headless")
    write_run(cfg, "head2", "Item 12. Slice name: i12", "item 12: old headless", 90, 30, session="headless2")
    runs = {r["agent_id"]: r for r in js(cfg)}
    assert runs["head1"]["state"] == "live"
    assert runs["head2"]["state"] == "ended"


def dispatched(cfg, name, item, minutes_ago_start, ended_minutes_ago=None, live=False, transcript=True, agent="wow_slice"):
    """A tools/dispatch/dispatch registry record and (optionally) its session transcript under cfg/projects/<any>/."""
    sid = f"sid-{name}"
    d = cfg.parent / "dispatch" / name
    d.mkdir(parents=True)
    meta = {"agent": agent, "model": "opus", "item": item, "description": f"item {item}: dispatched",
            "session_id": sid, "config_dir": str(cfg), "started_at": ts(minutes_ago_start),
            "ended_at": ts(ended_minutes_ago) if ended_minutes_ago is not None else None,
            "pid": os.getpid() if live else 2**22 + 12345, "proc_start": pg.claude_sessions.proc_start(os.getpid())}
    (d / "meta.json").write_text(json.dumps(meta))
    if transcript:
        p = cfg / "projects" / "-home-test-repo--claude-worktrees-dispatch-x"
        p.mkdir(parents=True, exist_ok=True)
        recs = [{"type": "user", "timestamp": ts(minutes_ago_start), "message": {"content": "Item. Slice name: dsl\n2 h budget"}},
                {"type": "assistant", "timestamp": ts(2), "message": {"content": [
                    {"type": "tool_use", "id": "x1", "name": "Bash", "input": {"command": "./stack.sh new dsl"}}]}},
                {"type": "assistant", "timestamp": ts(1), "message": {"content": [{"type": "text", "text": "building"}]}}]
        f = p / f"{sid}.jsonl"
        f.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
        mt = (NOW - datetime.timedelta(minutes=1)).timestamp()
        os.utime(f, (mt, mt))


def test_dispatched_runs_from_the_registry(cfg):
    dispatched(cfg, "d-live", 1846, 30, live=True)
    dispatched(cfg, "d-done", 1846, 300, ended_minutes_ago=200)
    dispatched(cfg, "d-killed", 1846, 30)                         # no ended_at and a dead pid: not live
    dispatched(cfg, "d-new", 1846, 1, live=True, transcript=False)  # started, no transcript yet
    dispatched(cfg, "d-other", 77, 30, live=True)
    runs = {r["agent_id"]: r for r in js(cfg, "--item", "1846")}
    assert set(runs) == {"dispatch-d-live", "dispatch-d-done", "dispatch-d-killed", "dispatch-d-new"}
    live = runs["dispatch-d-live"]
    assert (live["state"], live["item"], live["agent_type"], live["model"], live["tool_calls"], live["slice"],
            live["budget_s"], live["last_text"]) == ("live", 1846, "wow_slice", "opus", 1, "dsl", 7200, "building")
    assert live["elapsed_s"] == 30 * 60
    assert runs["dispatch-d-done"]["state"] == "done" and runs["dispatch-d-done"]["elapsed_s"] == 100 * 60
    assert runs["dispatch-d-killed"]["state"] == "ended"
    assert runs["dispatch-d-new"]["state"] == "live" and runs["dispatch-d-new"]["tool_calls"] == 0
    default = {r["agent_id"] for r in js(cfg)}
    assert {"dispatch-d-live", "dispatch-d-new", "dispatch-d-other"} <= default and "dispatch-d-done" not in default
    assert "item 1846 · wow_slice · opus · item 1846: dispatched" in run_cli(cfg, "--item", "1846")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", *sys.argv[1:]]))
