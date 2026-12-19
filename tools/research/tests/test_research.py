#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "plumbum>=2.0,<3", "psutil>=7.2,<8", "click>=8.5,<9"]
# ///
"""Offline tests of tools/research/research with a fake `claude-api` / `claude` executable on PATH. No model call.

Run: `tools/research/tests/selftest.sh`.
"""

import importlib.util
import json
import os
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest
from click.testing import CliRunner

TOOL = Path(__file__).resolve().parents[1] / "research"
loader = SourceFileLoader("research_tool", str(TOOL))
spec = importlib.util.spec_from_loader("research_tool", loader)
rs = importlib.util.module_from_spec(spec)
sys.modules["research_tool"] = rs
loader.exec_module(rs)

FAKE_OK = """#!/usr/bin/env python3
import json, os, sys
prompt = sys.stdin.read()
json.dump({"argv": sys.argv[1:], "prompt": prompt, "config": os.environ.get("CLAUDE_CONFIG_DIR")},
          open(os.environ["FAKE_DUMP"], "w"))
print(json.dumps({"type": "assistant", "message": {"content": [
    {"type": "tool_use", "name": "WebSearch", "input": {"query": "bloodshed cooldown"}}]}}))
print(json.dumps({"type": "result", "result": "## Answer\\nyes", "total_cost_usd": 0.1234, "num_turns": 3}))
"""
FAKE_FAIL = "#!/bin/sh\ncat >/dev/null\necho 'boom: no credit' >&2\nexit 3\n"


def fake_stream(tool_uses):
    """A fake claude that emits the given tool_use blocks, then a result."""
    return ("#!/usr/bin/env python3\nimport json, sys\nsys.stdin.read()\n"
            f"for b in {tool_uses!r}:\n"
            "    print(json.dumps({'type': 'assistant', 'message': {'content': [dict(b, type='tool_use')]}}))\n"
            "print(json.dumps({'type': 'result', 'result': '## Answer\\nx', 'total_cost_usd': 0.01}))\n")


@pytest.fixture
def env(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    runtime = tmp_path / "runtime"
    (runtime / "client-70961/_retail_/Interface/AddOns").mkdir(parents=True)
    monkeypatch.setenv("RUNTIME_ROOT", str(runtime))
    monkeypatch.setenv("FAKE_DUMP", str(tmp_path / "dump.json"))
    monkeypatch.setenv("PATH", f"{bindir}:{os.environ['PATH']}")
    monkeypatch.setenv("WOW_CLAUDE_BILLING", "api")     # the tests pin billing; the auto tests below unset it
    usage = bindir / "usage"   # a fake `usage`: `pace` prints $FAKE_PACE, every call is appended to usage.log
    usage.write_text("#!/usr/bin/env python3\nimport os, sys\n"
                     "open(os.environ['FAKE_USAGE_LOG'], 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                     "if sys.argv[1] == 'pace': print(os.environ.get('FAKE_PACE', '{}'))\n"
                     "sys.exit(int(os.environ.get('FAKE_USAGE_RC', '0')))\n")
    usage.chmod(0o755)
    monkeypatch.setenv("WOW_USAGE_CMD", str(usage))
    monkeypatch.setenv("FAKE_USAGE_LOG", str(tmp_path / "usage.log"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    with rs.local.env(PATH=os.environ["PATH"], FAKE_DUMP=str(tmp_path / "dump.json"),   # plumbum has its own env
                      CLAUDE_CONFIG_DIR="/elsewhere"):
        yield tmp_path


def install(env, name, body):
    p = env / "bin" / name
    p.write_text(body)
    p.chmod(0o755)


def invoke(*args):
    return CliRunner().invoke(rs.cli, list(args))


def only_run(env):
    runs = list((env / "runtime" / "research").iterdir())
    assert len(runs) == 1
    return runs[0]


def test_run_writes_the_run_dir_and_meta(env):
    install(env, "claude-api", FAKE_OK)
    r = invoke("Does Bloodshed matter?", "--context", "BM hunter", "--max-budget-usd", "2")
    assert r.exit_code == 0, r.output
    run = only_run(env)
    assert (run / "findings.md").read_text() == "## Answer\nyes\n"
    assert "Does Bloodshed matter?" in (run / "prompt.txt").read_text()
    assert "BM hunter" in (run / "prompt.txt").read_text()
    assert (run / "stream.jsonl").read_text().count("\n") == 2 and (run / "err.log").exists()
    meta = json.loads((run / "meta.json").read_text())
    assert meta["cost_usd"] == 0.1234 and meta["num_turns"] == 3 and meta["billing"] == "api"
    assert meta["model"] == "sonnet" and meta["exit_status"] == 0
    assert "[WebSearch] bloodshed cooldown" in r.output
    assert str(run / "findings.md") in r.output and "$0.1234" in r.output


def test_argv_shape_and_prompt_on_stdin(env):
    install(env, "claude-api", FAKE_OK)
    assert invoke("q", "--max-budget-usd", "2").exit_code == 0
    dump = json.loads((env / "dump.json").read_text())
    argv = dump["argv"]
    assert argv[0] == "-p" and argv[argv.index("--model") + 1] == "sonnet"
    assert argv[argv.index("--max-budget-usd") + 1] == "2.0"
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert "WebSearch" in argv[argv.index("--allowedTools") + 1]
    assert "stream-json" in argv and "--verbose" in argv
    add = argv.index("--add-dir")
    assert argv[-1].endswith("Interface/AddOns")
    assert not any(a.startswith("-") for a in argv[add + 1:])
    assert "q" not in argv[add:]
    assert "## Answer" in dump["prompt"] and "## Open questions" in dump["prompt"]
    assert dump["config"] == "/elsewhere"   # the wrapper sets its own config dir; research does not force one


def test_a_string_message_event_is_skipped(env):
    """Claude Code emits some events whose `message` is a plain string; they are not tool calls."""
    install(env, "claude-api", "#!/usr/bin/env python3\nimport json, sys\nsys.stdin.read()\n"
            "print(json.dumps({'type': 'system', 'message': 'a status string'}))\n"
            "print(json.dumps({'type': 'assistant', 'message': 'also a string'}))\n"
            "print(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'WebSearch', 'input': {}}]}}))\n"
            "print(json.dumps({'type': 'result', 'result': '## Answer\\nok', 'total_cost_usd': 0.01}))\n")
    r = invoke("does it parse")
    assert r.exit_code == 0, r.output
    assert (only_run(env) / "findings.md").read_text().startswith("## Answer")


def test_prompt_names_the_runs_dir_and_the_job(env):
    install(env, "claude-api", FAKE_OK)
    assert invoke("q").exit_code == 0
    dump = json.loads((env / "dump.json").read_text())
    runs = str(env / "runtime" / "research")
    assert runs in dump["prompt"] and "WebSearch and WebFetch" in dump["prompt"]
    assert runs in dump["argv"]


def test_web_calls_are_counted_and_the_run_is_ok(env):
    install(env, "claude-api", fake_stream([{"name": "WebSearch", "input": {"query": "a"}},
                                            {"name": "WebFetch", "input": {"url": "http://x"}}]))
    assert invoke("q").exit_code == 0
    meta = json.loads((only_run(env) / "meta.json").read_text())
    assert meta["web_calls"] == 2 and meta["cached_reads"] == 0 and meta["has_findings"] is True


def test_a_cached_findings_read_is_ok(env):
    old = env / "runtime" / "research" / "20260101T000000Z-old"
    old.mkdir(parents=True)
    (old / "findings.md").write_text("## Answer\nold\n")
    (old / "meta.json").write_text(json.dumps({"question": "an old question", "has_findings": True}))
    install(env, "claude-api", fake_stream([{"name": "Read", "input": {"file_path": str(old / "findings.md")}}]))
    r = invoke("q")
    assert r.exit_code == 0, r.output
    new = [d for d in (env / "runtime" / "research").iterdir() if d != old][0]
    meta = json.loads((new / "meta.json").read_text())
    assert meta["web_calls"] == 0 and meta["cached_reads"] == 1 and meta["has_findings"] is True
    assert "20260101T000000Z-old: an old question" in (new / "prompt.txt").read_text()


def test_no_search_and_no_cached_read_fails(env):
    install(env, "claude-api", fake_stream([{"name": "Bash", "input": {"command": "tools/research/research --help"}}]))
    r = invoke("q")
    assert r.exit_code == 1 and "no web search and no cached findings" in r.output
    run = only_run(env)
    meta = json.loads((run / "meta.json").read_text())
    assert meta["has_findings"] is False and meta["failure"] == "no web search and no cached findings"
    assert (run / "findings.md").exists()
    assert "failed" in invoke("list").output


def test_out_copies_findings(env):
    install(env, "claude-api", FAKE_OK)
    dest = env / "x" / "f.md"
    assert invoke("q", "--out", str(dest)).exit_code == 0
    assert dest.read_text() == "## Answer\nyes\n"


def test_plan_billing_uses_claude_under_the_personal_config(env):
    install(env, "claude", FAKE_OK)
    assert invoke("q", "--billing", "plan").exit_code == 0
    assert json.loads((env / "dump.json").read_text())["config"].endswith("/.claude-personal")


def test_no_result_exits_1_with_stderr(env):
    install(env, "claude-api", FAKE_FAIL)
    r = invoke("q")
    assert r.exit_code == 1 and "no credit" in r.output
    assert not (only_run(env) / "findings.md").exists()


def test_missing_claude_api_is_refused(env, monkeypatch):
    monkeypatch.setattr(rs.shutil, "which", lambda name: None)
    r = invoke("q")
    assert r.exit_code == 2 and "claude-api" in r.output
    assert not (env / "runtime" / "research").exists()


def test_list_and_show(env):
    install(env, "claude-api", FAKE_OK)
    assert invoke("first question").exit_code == 0
    r = invoke("list")
    assert r.exit_code == 0 and "first question" in r.output and "$0.12" in r.output and "ok" in r.output
    stamp = only_run(env).name[:8]
    s = invoke("show", stamp)
    assert s.exit_code == 0 and s.output == "## Answer\nyes\n"
    assert invoke("show", "1999").exit_code == 2


def test_empty_question_is_a_usage_error(env):
    assert invoke("   ").exit_code == 2


def usage_log(env):
    p = env / "usage.log"
    return p.read_text().splitlines() if p.exists() else []


def test_api_run_writes_the_ledger(env):
    install(env, "claude-api", FAKE_OK)
    assert invoke("q").exit_code == 0
    run = only_run(env)
    assert usage_log(env) == [f"ledger add --tool research --cost 0.1234 --model sonnet --note {run.name}"]


def test_plan_run_writes_no_ledger(env):
    install(env, "claude", FAKE_OK)
    assert invoke("q", "--billing", "plan").exit_code == 0
    assert usage_log(env) == []


def test_a_failed_ledger_write_never_fails_the_run(env, monkeypatch):
    install(env, "claude-api", FAKE_OK)
    monkeypatch.setenv("FAKE_USAGE_RC", "2")
    r = invoke("q")
    assert r.exit_code == 0 and "ledger write failed" in r.output
    assert (only_run(env) / "findings.md").exists()


def test_auto_is_the_default_and_takes_the_pace_choice(env, monkeypatch):
    monkeypatch.delenv("WOW_CLAUDE_BILLING")
    install(env, "claude-api", FAKE_OK)
    install(env, "claude", FAKE_OK)
    monkeypatch.setenv("FAKE_PACE", '{"billing_choice": "api"}')
    assert invoke("q").exit_code == 0
    assert json.loads((only_run(env) / "meta.json").read_text())["billing"] == "api"
    assert usage_log(env)[0] == "pace --json" and usage_log(env)[1].startswith("ledger add --tool research")


def test_auto_plan_choice_and_unreadable_pace_fall_to_the_plan(env, monkeypatch):
    monkeypatch.delenv("WOW_CLAUDE_BILLING")
    install(env, "claude", FAKE_OK)
    install(env, "claude-api", FAKE_OK)
    monkeypatch.setenv("FAKE_PACE", '{"billing_choice": "plan"}')
    assert invoke("q1", "--billing", "auto").exit_code == 0
    monkeypatch.setenv("FAKE_PACE", "not json")
    assert invoke("q2", "--billing", "auto").exit_code == 0
    runs = sorted((env / "runtime" / "research").iterdir())
    assert [json.loads((d / "meta.json").read_text())["billing"] for d in runs] == ["plan", "plan"]
    assert usage_log(env) == ["pace --json", "pace --json"]


def test_config_billing_beats_the_pace_choice_and_the_flag_beats_the_config(env, monkeypatch):
    monkeypatch.delenv("WOW_CLAUDE_BILLING")
    install(env, "claude-api", FAKE_OK)
    install(env, "claude", FAKE_OK)
    monkeypatch.setenv("FAKE_PACE", '{"billing_choice": "api", "billing_config": {"research": "plan"}}')
    assert invoke("q1").exit_code == 0
    assert invoke("q2", "--billing", "api").exit_code == 0
    runs = sorted((env / "runtime" / "research").iterdir())
    assert [json.loads((d / "meta.json").read_text())["billing"] for d in runs] == ["plan", "api"]


def test_auto_api_choice_without_the_wrapper_falls_to_the_plan(env, monkeypatch):
    monkeypatch.delenv("WOW_CLAUDE_BILLING")
    install(env, "claude", FAKE_OK)
    monkeypatch.setenv("FAKE_PACE", '{"billing_choice": "api"}')
    monkeypatch.setattr(rs.shutil, "which", lambda name: None if name == "claude-api" else "/bin/" + name)
    assert invoke("q", "--billing", "auto").exit_code == 0
    assert json.loads((only_run(env) / "meta.json").read_text())["billing"] == "plan"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", *sys.argv[1:]]))
