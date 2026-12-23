#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "plumbum>=2.0,<3", "psutil>=7.2,<8", "click>=8.5,<9"]
# ///
"""Offline tests of tools/bot-watch/bot-watch: the detector, the result parser, the restage validator and the run
loop with an injected fake for every db, console, queue and claude call. No stack, no model call.

Run: `tools/bot-watch/tests/selftest.sh`.
"""

import importlib.util
import sqlite3
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "bot-watch"
loader = SourceFileLoader("bot_watch", str(TOOL))
spec = importlib.util.spec_from_loader("bot_watch", loader)
bw = importlib.util.module_from_spec(spec)
sys.modules["bot_watch"] = bw
loader.exec_module(bw)

DWELL = 15 * 60
SHIPPED_RULES = bw.RULES_FILE

# A fake `usage` for every test: `pace` prints $FAKE_PACE, each call is appended to $FAKE_USAGE_LOG (or a scratch
# file), so no test reaches the real usage ledger.
import atexit
import shutil
import tempfile
_FAKE_DIR = Path(tempfile.mkdtemp(prefix="bot-watch-usage-"))
atexit.register(shutil.rmtree, _FAKE_DIR, True)
FAKE_USAGE = _FAKE_DIR / "usage"
FAKE_USAGE.write_text("#!/usr/bin/env python3\nimport os, sys\n"
                      f"open(os.environ.get('FAKE_USAGE_LOG', {str(_FAKE_DIR / 'calls.log')!r}), 'a')"
                      ".write(' '.join(sys.argv[1:]) + '\\n')\n"
                      "if sys.argv[1] == 'pace': print(os.environ.get('FAKE_PACE', '{}'))\n"
                      "sys.exit(int(os.environ.get('FAKE_USAGE_RC', '0')))\n")
FAKE_USAGE.chmod(0o755)
bw.USAGE_CMD = [str(FAKE_USAGE)]


def row(level=10, xp=100, step=5, x=100, y=100, map=1, online=True, reason=""):
    return bw.Row(online, level, xp, x, y, map, step, reason)


def feed(det, rows, dt=120):
    """Poll every row dt seconds apart; return the verdict kinds."""
    return [(v.kind if (v := det.poll(r, i * dt)) else None) for i, r in enumerate(rows)]


# ---- detector -------------------------------------------------------------------------------

def test_done_at_target():
    d = bw.Detector(90, DWELL)
    assert d.poll(row(level=90), 0).kind == "done"
    assert d.poll(row(level=91), 1).kind == "done"


def test_stopped_wins_over_offline():
    d = bw.Detector(90, DWELL)
    v = d.poll(row(online=False, reason="stuck-loop", step=7), 0)
    assert (v.kind, v.reason, v.step) == ("stopped", "stuck-loop", 7)


def test_offline_three_polls():
    d = bw.Detector(90, DWELL)
    assert feed(d, [row(online=False)] * 3) == [None, None, "offline"]


def test_offline_resets_when_online():
    d = bw.Detector(90, DWELL)
    rows = [row(online=False, xp=1), row(online=False, xp=2), row(xp=3), row(online=False, xp=4), row(online=False, xp=5)]
    assert feed(d, rows) == [None] * 5


def test_no_progress_five_polls_and_cell_tolerance():
    d = bw.Detector(90, DWELL)
    rows = [row(x=100 + i % 3, y=101) for i in range(5)]      # all in the same //5 cell
    assert feed(d, rows) == [None, None, None, None, "no-progress"]


def test_progress_resets_the_signature_count():
    d = bw.Detector(90, DWELL)
    rows = [row()] * 4 + [row(xp=101)] + [row(xp=101)] * 3
    assert feed(d, rows) == [None] * 8
    assert d.poll(row(xp=101), 9 * 120).kind == "no-progress"


def test_step_dwell_not_before_the_limit():
    d = bw.Detector(90, DWELL)
    assert d.poll(row(step=5, xp=1), 0) is None
    assert d.poll(row(step=5, xp=2), DWELL - 1) is None
    assert d.poll(row(step=5, xp=3), DWELL).kind == "step-dwell"


def test_raising_furthest_resets_the_clock():
    d = bw.Detector(90, DWELL)
    d.poll(row(step=5, xp=1), 0)
    d.poll(row(step=6, xp=2), DWELL - 1)
    assert d.poll(row(step=6, xp=3), DWELL + 100) is None
    assert d.poll(row(step=6, xp=4), 2 * DWELL - 1).kind == "step-dwell"


def test_drop_of_twenty_is_not_a_reset_drop_of_twentyone_is():
    d = bw.Detector(90, DWELL)
    d.poll(row(step=100, xp=1), 0)
    assert d.poll(row(step=80, xp=2), DWELL).kind == "step-dwell"      # 20 below: same guide
    d = bw.Detector(90, DWELL)
    d.poll(row(step=100, xp=1), 0)
    assert d.poll(row(step=79, xp=2), DWELL) is None                    # 21 below: a new guide, furthest = 79
    assert d.furthest == 79
    assert d.poll(row(step=79, xp=3), 2 * DWELL - 1) is None
    assert d.poll(row(step=79, xp=4), 2 * DWELL).kind == "step-dwell"


def test_no_step_no_dwell():
    d = bw.Detector(90, DWELL)
    assert d.poll(row(step=None, xp=1), 0) is None
    assert d.poll(row(step=None, xp=2), 10 * DWELL) is None


# ---- poll row parsing -----------------------------------------------------------------------

def test_parse_poll():
    head = "online\tlevel\txp\tx\ty\tmap\tstep\treason"
    r = bw.parse_poll(f"{head}\n1\t12\t300\t-1234\t55\t0\t17\t\n")
    assert r == bw.Row(True, 12, 300, -1234, 55, 0, 17, "")
    r = bw.parse_poll(f"{head}\n0\t12\t300\t1\t2\t0\t\tno path\n")
    assert (r.online, r.step, r.reason) == (False, None, "no path")
    with pytest.raises(bw.WatchError):
        bw.parse_poll(head + "\n")


# ---- result parser --------------------------------------------------------------------------

def line(s):
    return "BOT_WATCH_RESULT " + s


def test_last_line_wins_and_junk_ignored():
    text = "\n".join(["thinking", line('{"status": "give_up", "note": "old"}'), "BOT_WATCH_RESULT", "noise {",
                       line('{"status": "queued", "item": 7, "restage": [{"sleep": 5}], "note": "n"}'), "trailing"])
    assert bw.parse_result(text) == {"status": "queued", "note": "n", "item": 7, "restage": [{"sleep": 5}]}


def test_last_line_unparseable_is_give_up_not_an_earlier_line():
    text = line('{"status": "restage_only", "restage": []}') + "\n" + line("{nope")
    assert bw.parse_result(text)["status"] == "give_up"


def test_missing_line_is_give_up():
    assert bw.parse_result("")["status"] == "give_up"
    assert bw.parse_result("no result here\n")["status"] == "give_up"
    assert bw.parse_result(None)["status"] == "give_up"


def test_restage_only_and_give_up():
    assert bw.parse_result(line('{"status": "restage_only", "restage": [], "note": "x"}')) == \
        {"status": "restage_only", "note": "x", "restage": []}
    assert bw.parse_result(line('{"status": "give_up", "note": "why"}')) == {"status": "give_up", "note": "why"}


@pytest.mark.parametrize("payload", [
    '[1]', '{"status": "other"}', '{"status": "queued", "restage": []}', '{"status": "queued", "item": "7"}',
    '{"status": "queued", "item": 0}', '{"status": "queued", "item": true}',
    '{"status": "restage_only", "restage": "x"}', '{"status": "restage_only", "note": 3}',
    '{"status": "restage_only", "restage": [{"db": "auth", "sql": "x"}]}',
    '{"status": "restage_only", "restage": [{"console": "server shutdown"}]}',
])
def test_malformed_results_are_give_up(payload):
    assert bw.parse_result(line(payload))["status"] == "give_up"


# ---- restage step validator -----------------------------------------------------------------

@pytest.mark.parametrize("step", [
    {"db": "characters", "sql": "UPDATE bot_stopped SET step=3 WHERE guid=1"},
    {"db": "world", "sql": "SELECT 1"},
    {"console": ".bots resume Foo"},
    {"wait_online": True},
    {"sleep": 0}, {"sleep": 2.5}, {"sleep": 3600},
])
def test_valid_steps(step):
    assert bw.validate_step(step) == step


@pytest.mark.parametrize("step", [
    {}, [], "x", None,
    {"db": "auth", "sql": "x"}, {"db": "world"}, {"db": "world", "sql": " "}, {"db": "world", "sql": 3},
    {"db": "world", "sql": "x", "extra": 1},
    {"console": "bots resume"}, {"console": ".server shutdown 1"}, {"console": 5}, {"console": ".bots x", "sleep": 1},
    {"wait_online": False}, {"wait_online": 1},
    {"sleep": -1}, {"sleep": 3601}, {"sleep": "5"}, {"sleep": True},
    {"unknown": 1},
])
def test_invalid_steps(step):
    with pytest.raises(ValueError):
        bw.validate_step(step)


# ---- the stream renderer --------------------------------------------------------------------

def render(events):
    out = []
    r = bw.StreamRenderer(emit=out.append, clock=lambda: "12:00:00")
    for ev in events:
        r.feed(ev if isinstance(ev, str) else bw.json.dumps(ev))
    return r, out


def test_stream_renderer():
    j = bw.json
    events = [
        {"type": "system", "subtype": "init"},
        {"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
            {"type": "text", "text": "Looking at the stop.\nSecond line."},
            {"type": "tool_use", "name": "Bash", "input": {"command": "git status\n--short", "description": "check"}},
            {"type": "tool_use", "name": "Read", "input": {"file_path": "/a/b.cpp"}},
            {"type": "tool_use", "name": "Agent", "input": {"description": "item 5: fix", "prompt": "P" * 400}}]}},
        {"type": "assistant", "parent_tool_use_id": "toolu_1", "message": {"content": [
            {"type": "text", "text": "slice agent text"},
            {"type": "tool_use", "name": "Grep", "input": {"command": "x"}}]}},
        {"type": "user", "parent_tool_use_id": "toolu_1", "message": {"content": [
            {"type": "tool_result", "is_error": True, "content": "boom\ndetail"},
            {"type": "tool_result", "is_error": False, "content": "fine"}]}},
        "not json",
        {"type": "rate_limit_event"},
        {"type": "result", "subtype": "success", "result": "done\nBOT_WATCH_RESULT {\"status\": \"give_up\", \"note\": \"n\"}"},
    ]
    r, out = render(events)
    assert out[:3] == ["12:00:00 Looking at the stop.", "12:00:00 Second line.", "12:00:00 [Bash] check"]
    assert out[3] == "12:00:00 [Read] /a/b.cpp"
    assert out[4] == "12:00:00 [Agent] item 5: fix"
    assert out[5:8] == ["12:00:00   \u2502 slice agent text", "12:00:00   \u2502 [Grep] x",
                        "12:00:00   \u2502 [tool error] boom"]
    assert len(out) == 8
    assert bw.parse_result(r.result) == {"status": "give_up", "note": "n"}


def test_stream_without_result_event():
    r, _ = render([{"type": "assistant", "parent_tool_use_id": None, "message": {"content": []}}])
    assert r.result is None


# ---- the context packet ---------------------------------------------------------------------

def make_events(path, n=70, guid=9):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE event (id INTEGER PRIMARY KEY, run_id TEXT, t INTEGER, guid INTEGER, subsystem TEXT, "
                "feature TEXT, type TEXT, \"by\" TEXT, map INTEGER, x REAL, y REAL, z REAL, level INTEGER, payload TEXT)")
    for i in range(1, n + 1):
        con.execute("INSERT INTO event VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (i, "r", 1_700_000_000_000 + i * 1000, guid if i % 2 else 1, "s", "f", "t", "b", 0, 1, 2, 3, 10,
                     "p" * 400))
    con.commit()
    con.close()


def test_events_tail(tmp_path):
    db = tmp_path / "e.sqlite"
    make_events(db)
    out = bw.events_tail(9, db).splitlines()
    assert out[0].startswith("id\trun_id\ttime")
    assert len(out) == 1 + 35                      # 35 rows of guid 9 exist, fewer than 60
    assert all(len(r.split("\t")[-1]) == 300 for r in out[1:])
    assert out[1].split("\t")[0] == "1" and out[-1].split("\t")[0] == "69"
    make_events(tmp_path / "f.sqlite", n=200, guid=9)
    assert len(bw.events_tail(9, tmp_path / "f.sqlite").splitlines()) == 1 + 60


def test_events_tail_is_read_only_and_tolerates_a_missing_file(tmp_path):
    assert "unavailable" in bw.events_tail(9, tmp_path / "missing.sqlite")
    assert not (tmp_path / "missing.sqlite").exists()


# ---- fakes ----------------------------------------------------------------------------------

class FakeLive:
    def __init__(self, rows, claude_results=(), queue_waits=((0, "landed"),), online_after=0, diagnoses=None,
                 roadmap="", lifecycles=("in-progress",)):
        self.lifecycles = list(lifecycles)
        self.rows = list(rows)
        self.claude_results = list(claude_results)
        self.diagnoses = list(diagnoses if diagnoses is not None else [DIAG_CODE_FIX] * 10)
        self.diag_calls = []          # (argv, prompt, billing) of each diagnosis session
        self.fix_billings = []
        self.last_cost = 0.0
        self.diag_cost = 0.0
        self.roadmap = roadmap
        self.searches = []
        self.queue_waits = list(queue_waits)
        self.consoles, self.dbs, self.prompts = [], [], []
        self.status_text = "(queue empty)"
        self.online_polls = online_after

    def db(self, sql, database="characters"):
        self.dbs.append((database, sql))
        if sql.startswith("SELECT c.online"):
            r = self.rows.pop(0) if len(self.rows) > 1 else self.rows[0]
            return "online\tlevel\txp\tx\ty\tmap\tstep\treason\n" + "\t".join(map(str, r)) + "\n"
        if "SELECT online" in sql:
            self.online_polls -= 1
            return "online\n" + ("1" if self.online_polls < 0 else "0") + "\n"
        return "col\nval\n"

    def console(self, line):
        self.consoles.append(line)
        return ""

    def queue_wait(self, item):
        return self.queue_waits.pop(0)

    def queue_status(self):
        return self.status_text

    def item_lifecycle(self, item):
        return self.lifecycles.pop(0) if len(self.lifecycles) > 1 else self.lifecycles[0]

    def roadmap_search(self, pattern):
        self.searches.append(pattern)
        return self.roadmap

    def roadmap_add(self, what, note):
        self.minted = getattr(self, "minted", []) + [(what, note)]
        return 5000 + len(self.minted)

    def claude(self, argv, prompt, logdir, tag, billing=None):
        assert prompt not in argv
        if tag == "diagnosis":
            self.diag_calls.append((argv, prompt, billing))
            self.last_cost = self.diag_cost
            return self.diagnoses.pop(0)
        self.fix_billings.append(billing)
        self.prompts.append((tag, argv + [prompt]))
        return self.claude_results.pop(0)


def result_json(**kw):
    import json
    return "text\n" + line(json.dumps(kw))


def diag_json(**kw):
    import json
    return "text\nBOT_WATCH_DIAGNOSIS " + json.dumps(kw)


DIAG_CODE_FIX = diag_json(verdict="code_fix", item=None, what="a new stall", cause="the router skips the step",
                          code_paths=["a.cpp:1"], staging=[".bots goal Foo questing"], time_budget_min=45,
                          trace=False)


ARGS = dict(to_level=20, interval=1, dwell_min=15, model="opus", permission_mode="auto", max_fixes=None,
            diagnosis_billing="api", fix_billing="plan", daily_api_usd=25.0, diagnosis_budget_usd=2.0)
STOPPED = (0, 10, 5, 1, 1, 0, 4, "no path")        # online, level, xp, x, y, map, step, reason
DONE = (1, 20, 0, 1, 1, 0, 9, "")


def run(live, tmp_path, **over):
    args = {**ARGS, **over}
    bw.EVENTS_DB = tmp_path / "none.sqlite"
    bw.SPEND_FILE = tmp_path / "spend.json"
    bw.RULES_FILE = tmp_path / "no-rules.json"
    return bw.run_loop(live, args, "Foo", 5, sleep=lambda s: None, clock=lambda: 0.0, logroot=tmp_path / "logs")


def test_done_immediately(tmp_path):
    live = FakeLive([DONE])
    assert run(live, tmp_path) == 0
    assert live.consoles == [".bots save Foo"]


def test_queued_fix_then_restage_then_done(tmp_path):
    steps = [{"db": "characters", "sql": "UPDATE bot_stopped SET step=3 WHERE guid=5"}, {"wait_online": True}]
    live = FakeLive([STOPPED, DONE], [result_json(status="queued", item=77, restage=steps, note="n")],
                    online_after=1)
    assert run(live, tmp_path) == 0
    assert live.consoles[-2:] == [".bots resume Foo", ".bots save Foo"]
    assert ("characters", "UPDATE bot_stopped SET step=3 WHERE guid=5") in live.dbs
    assert (tmp_path / "logs" / "Foo").is_dir()
    argv = live.prompts[0][1]
    assert argv[:8] == ["-p", "--model", "opus", "--permission-mode", "auto", "--output-format", "stream-json", "--verbose"]
    assert "no path" in argv[-1] and "guid 5" in argv[-1]


def test_a_resume_step_suppresses_the_final_resume(tmp_path):
    live = FakeLive([STOPPED, DONE], [result_json(status="restage_only", restage=[{"console": ".bots resume Foo"}])])
    run(live, tmp_path)
    assert live.consoles.count(".bots resume Foo") == 1


def test_give_up_stops(tmp_path):
    live = FakeLive([STOPPED], [result_json(status="give_up", note="cannot")])
    with pytest.raises(bw.Stop, match="gave up"):
        run(live, tmp_path)


def test_missing_result_stops(tmp_path):
    live = FakeLive([STOPPED], ["no line"])
    with pytest.raises(bw.Stop, match="gave up"):
        run(live, tmp_path)


def test_landing_failure_runs_one_followup(tmp_path):
    live = FakeLive([STOPPED, DONE],
                    [result_json(status="queued", item=7), result_json(status="queued", item=7)],
                    queue_waits=[(1, "queue #1 item 7 failed - bad"), (0, "landed")])
    assert run(live, tmp_path) == 0
    assert [t for t, _ in live.prompts] == ["claude-1", "claude-2"]
    assert "queue #1 item 7 failed - bad" in live.prompts[1][1][-1] and "item 7" in live.prompts[1][1][-1]


def test_second_landing_failure_stops(tmp_path):
    live = FakeLive([STOPPED], [result_json(status="queued", item=7)] * 2,
                    queue_waits=[(1, "failed"), (1, "failed again")])
    with pytest.raises(bw.Stop, match="failed to land twice"):
        run(live, tmp_path)


def test_queue_wait_timeout_rewaits_while_queued(tmp_path):
    live = FakeLive([STOPPED, DONE], [result_json(status="queued", item=7)],
                    queue_waits=[(1, "item 7 still queued after 2700s - timed out"), (0, "ok")])
    live.status_text = "#3 item 7 slice slice/x@abcdef queued\ndaemon: pid 1, idle"
    assert run(live, tmp_path) == 0


def test_timeout_with_item_gone_is_a_failure(tmp_path):
    live = FakeLive([STOPPED], [result_json(status="queued", item=7)] * 2,
                    queue_waits=[(1, "timed out"), (1, "x")])
    with pytest.raises(bw.Stop):
        run(live, tmp_path)


def test_same_signature_after_a_fix_twice_stops(tmp_path):
    live = FakeLive([STOPPED], [result_json(status="restage_only")] * 5)
    with pytest.raises(bw.Stop, match="came back after a fix twice"):
        run(live, tmp_path)
    assert len(live.prompts) == 2


def test_different_signature_does_not_count(tmp_path):
    other = (0, 10, 5, 1, 1, 0, 4, "other")
    live = FakeLive([STOPPED, other, STOPPED, DONE], [result_json(status="restage_only")] * 3)
    assert run(live, tmp_path) == 0


def test_max_fixes(tmp_path):
    other = (0, 10, 5, 1, 1, 0, 4, "other")
    live = FakeLive([STOPPED, other], [result_json(status="restage_only")] * 3)
    with pytest.raises(bw.Stop, match="--max-fixes 1"):
        run(live, tmp_path, max_fixes=1)
    assert len(live.prompts) == 1


def test_wait_online_timeout_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(bw, "WAIT_ONLINE_S", 0)
    live = FakeLive([STOPPED], [result_json(status="restage_only", restage=[{"wait_online": True}])],
                    online_after=100)
    with pytest.raises(bw.Stop, match="not online"):
        run(live, tmp_path)


def test_lookup_guid_rejects_odd_names():
    class L:
        def db(self, sql, database="characters"):
            return "guid\n12\n"
    assert bw.lookup_guid(L(), "Foo") == 12
    with pytest.raises(bw.WatchError):
        bw.lookup_guid(L(), "x' OR '1'='1")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))


# ---- live-restart retries -------------------------------------------------------------------

def test_with_retries_rides_out_a_live_restart():
    calls, slept = [], []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise bw.WatchError("observe live db failed (rc 1)")
        return "ok"

    assert bw.with_retries(flaky, sleep=slept.append, log=lambda m: None) == "ok"
    assert len(calls) == 3 and slept == [bw.LIVE_RETRY_S] * 2


def test_with_retries_gives_up_after_the_last_attempt():
    def down():
        raise bw.WatchError("down")

    with pytest.raises(bw.WatchError):
        bw.with_retries(down, sleep=lambda s: None, log=lambda m: None)


def test_prompt_names_the_zygor_dir():
    assert str(bw.ZYGOR_DIR) in bw.build_prompt("Bot", 1, "packet")


def test_prompt_records_acceptance_before_queue_and_retries_a_refusal():
    text = bw.build_prompt("Bot", 1, "packet")
    assert text.index("roadmap run acceptance N pass") < text.index("roadmap queue add N")
    assert "If it refuses, record the acceptance and run `queue add` again" in text


def test_live_claude_sends_the_prompt_on_stdin(tmp_path):
    """A fake `claude` echoes stdin back as the result event: the prompt reaches it even after --add-dir."""
    fake = tmp_path / "bin" / "claude"
    fake.parent.mkdir()
    fake.write_text("#!/usr/bin/env python3\nimport json, sys\n"
                    "print(json.dumps({'type': 'result', 'result': sys.stdin.read()}))\n")
    fake.chmod(0o755)
    with bw.local.env(PATH=f"{fake.parent}:{bw.local.env['PATH']}"):   # plumbum resolves through its own env
        out = bw.Live().claude(["-p", "--add-dir", str(tmp_path)], "the prompt", tmp_path, "c")
    assert out == "the prompt"


def test_live_claude_runs_under_the_personal_config_dir(tmp_path):
    fake = tmp_path / "bin" / "claude"
    fake.parent.mkdir()
    fake.write_text("#!/usr/bin/env python3\nimport json, os\n"
                    "print(json.dumps({'type': 'result', 'result': os.environ.get('CLAUDE_CONFIG_DIR', '')}))\n")
    fake.chmod(0o755)
    with bw.local.env(PATH=f"{fake.parent}:{bw.local.env['PATH']}", CLAUDE_CONFIG_DIR="/elsewhere"):
        out = bw.Live().claude(["-p"], "x", tmp_path, "c")
    assert out == str(bw.CLAUDE_CONFIG_DIR) and out.endswith("/.claude-personal")


def test_api_fix_billing_caps_the_session_before_add_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(bw, "STACKS_ACTIVE", tmp_path)   # an existing dir, so --add-dir is passed
    live = FakeLive([STOPPED], [result_json(status="give_up", note="n")])
    with pytest.raises(bw.Stop):
        run(live, tmp_path, fix_billing="api", max_budget_usd=5.0)
    argv = live.prompts[0][1]
    cap = argv.index("--max-budget-usd")
    assert argv[cap + 1] == "5.0" and cap < argv.index("--add-dir")


def test_plan_fix_billing_passes_no_budget_cap(tmp_path):
    live = FakeLive([STOPPED], [result_json(status="give_up", note="n")])
    with pytest.raises(bw.Stop):
        run(live, tmp_path)
    assert "--max-budget-usd" not in live.prompts[0][1]


def test_live_claude_api_runs_the_wrapper_without_the_personal_config_dir(tmp_path):
    """The `claude-api` wrapper sets its own config dir; bot-watch does not force the personal one on it."""
    fake = tmp_path / "bin" / "claude-api"
    fake.parent.mkdir()
    fake.write_text("#!/usr/bin/env python3\nimport json, os\n"
                    "print(json.dumps({'type': 'result', 'result': os.environ.get('CLAUDE_CONFIG_DIR', '')}))\n")
    fake.chmod(0o755)
    with bw.local.env(PATH=f"{fake.parent}:{bw.local.env['PATH']}", CLAUDE_CONFIG_DIR="/elsewhere"):
        out = bw.Live("api").claude(["-p"], "x", tmp_path, "c")
    assert out == "/elsewhere"


def test_live_claude_skips_events_whose_message_is_a_string(tmp_path):
    fake = tmp_path / "bin" / "claude"
    fake.parent.mkdir()
    fake.write_text("#!/usr/bin/env python3\nimport json, sys\nsys.stdin.read()\n"
                    "print(json.dumps({'type': 'assistant', 'message': 'a string'}))\n"
                    "print(json.dumps({'type': 'result', 'result': 'ok'}))\n")
    fake.chmod(0o755)
    with bw.local.env(PATH=f"{fake.parent}:{bw.local.env['PATH']}"):
        assert bw.Live().claude(["-p"], "x", tmp_path, "c") == "ok"


def test_live_claude_without_a_result_stops_with_stderr(tmp_path):
    fake = tmp_path / "bin" / "claude"
    fake.parent.mkdir()
    fake.write_text("#!/bin/sh\necho 'Error: no prompt' >&2\nexit 1\n")
    fake.chmod(0o755)
    with bw.local.env(PATH=f"{fake.parent}:{bw.local.env['PATH']}"), pytest.raises(bw.Stop, match="no prompt"):
        bw.Live().claude(["-p"], "x", tmp_path, "c")


# ---- three stages: triage, diagnosis, fix ---------------------------------------------------

STEP_RESUME = {"console": ".bots resume Foo"}


def quest_live(rows=(STOPPED, DONE), *a, **kw):
    """A FakeLive whose bot_stopped row carries quest 4242, so the triage has an id to search for."""
    live = FakeLive(rows, *a, **kw)
    plain = live.db

    def db(sql, database="characters"):
        if sql.startswith("SELECT * FROM bot_stopped"):
            live.dbs.append((database, sql))
            return "guid\tstep\tquest_id\treason\n5\t4\t4242\tno path\n"
        return plain(sql, database)

    live.db = db
    return live


def write_rules(tmp_path, rules):
    import json
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({"comment": "c", "rules": rules}))
    return path


def test_shipped_rules_file_is_an_empty_list_with_a_comment():
    import json
    data = json.loads(SHIPPED_RULES.read_text())
    assert data["rules"] == [] and data["comment"]
    assert bw.load_rules(SHIPPED_RULES) == []


def test_triage_rule_restages_without_a_model(tmp_path):
    rules = write_rules(tmp_path, [{"reason": "^no pa", "restage": [
        {"db": "characters", "sql": "UPDATE bot_stopped SET step=3 WHERE guid={guid}"}, STEP_RESUME]}])
    live = quest_live()
    args = {**ARGS}
    bw.EVENTS_DB = tmp_path / "none.sqlite"
    bw.SPEND_FILE = tmp_path / "spend.json"
    bw.RULES_FILE = rules
    try:
        assert bw.run_loop(live, args, "Foo", 5, sleep=lambda s: None, clock=lambda: 0.0,
                           logroot=tmp_path / "l") == 0
    finally:
        bw.RULES_FILE = tmp_path / "no-rules.json"
    assert ("characters", "UPDATE bot_stopped SET step=3 WHERE guid=5") in live.dbs
    assert live.consoles.count(".bots resume Foo") == 1
    assert not live.diag_calls and not live.prompts and not live.searches


def test_triage_signature_already_fixed_is_the_strikes_rule(tmp_path, capsys):
    live = FakeLive([STOPPED], [result_json(status="restage_only")] * 5)
    with pytest.raises(bw.Stop, match="came back after a fix twice"):
        run(live, tmp_path)
    assert "triage: signature" in capsys.readouterr().out
    assert len(live.diag_calls) == 2


def item_table(lifecycle):
    return f"| # | lifecycle | what |\n|---|---|---|\n| 901 | {lifecycle} | quest 4242 loops at the vendor |\n"


def test_triage_owned_item_resumes_once_then_waits_for_it_to_land(tmp_path, capsys):
    live = quest_live([STOPPED, STOPPED, DONE], roadmap=item_table("in-progress"),
                      lifecycles=["in-progress", "in-progress", "delivered"])
    sleeps = []
    args = {**ARGS}
    bw.EVENTS_DB = tmp_path / "none.sqlite"
    assert bw.run_loop(live, args, "Foo", 5, sleep=sleeps.append, clock=lambda: 0.0, logroot=tmp_path / "l") == 0
    assert live.searches and "4242" in live.searches[0]
    assert not live.diag_calls and not live.prompts
    assert sleeps.count(bw.ITEM_POLL_S) == 2 and bw.RESTART_SLEEP_S in sleeps
    assert live.consoles.count(".bots resume Foo") == 2   # the resume once, then the restage after the landing
    assert "item 901 (in-progress) names quest 4242" in capsys.readouterr().out


def test_triage_owned_item_back_to_open_runs_a_diagnosis(tmp_path):
    live = quest_live([STOPPED, STOPPED, DONE], [result_json(status="restage_only")], roadmap=item_table("in-progress"),
                      lifecycles=["in-progress", "open"])
    tables = [item_table("in-progress"), item_table("open")]
    live.roadmap_search = lambda pattern: tables.pop(0) if len(tables) > 1 else tables[0]
    assert run(live, tmp_path) == 0
    assert len(live.diag_calls) == 1


def test_triage_open_item_goes_to_the_diagnosis_and_the_fix_claims_it(tmp_path, capsys):
    live = quest_live([STOPPED, DONE], [result_json(status="queued", item=901)], roadmap=item_table("open"))
    assert run(live, tmp_path) == 0
    assert len(live.diag_calls) == 1
    assert "roadmap: open item 901 names quest 4242; no session holds it" in live.diag_calls[0][1]
    assert "triage: open item 901 names quest 4242; no session holds it; diagnosis next" in capsys.readouterr().out
    fix_prompt = live.prompts[0][1][-1]
    assert "claim item 901" in fix_prompt and "roadmap: open item 901" in fix_prompt
    assert "owns it" not in capsys.readouterr().out


def test_triage_ignores_items_that_are_not_open_or_do_not_name_the_quest(tmp_path):
    table = "| 1 | parked | quest 4242 old |\n| 2 | open | quest 4243 other |\n| 3 | delivered | quest 4242 |\n"
    live = quest_live([STOPPED, DONE], [result_json(status="restage_only")], roadmap=table)
    assert run(live, tmp_path) == 0
    assert len(live.diag_calls) == 1


def test_packet_quest_ids_reads_quest_columns():
    packet = "verdict: x\n\nbot_stopped:\nguid\tquest_id\treason\n5\t77\tr\n\ncharacter_bot_route:\nguid\tquest\n5\t0\n\n"
    assert bw.packet_quest_ids(packet) == ["77"]


def test_diagnosis_parse():
    d = bw.parse_diagnosis(DIAG_CODE_FIX)
    assert d["verdict"] == "code_fix" and d["trace"] is False and d["time_budget_min"] == 45
    assert d["item"] is None and d["code_paths"] == ["a.cpp:1"]
    assert bw.parse_diagnosis(diag_json(verdict="restage_only", restage=[STEP_RESUME]))["restage"] == [STEP_RESUME]
    assert bw.parse_diagnosis(diag_json(verdict="give_up", note="x")) == {"verdict": "give_up", "note": "x"}
    last = "BOT_WATCH_DIAGNOSIS " + '{"verdict": "give_up", "note": "first"}\n' + diag_json(verdict="restage_only")
    assert bw.parse_diagnosis(last)["verdict"] == "restage_only"


@pytest.mark.parametrize("text", [
    "no line", "BOT_WATCH_DIAGNOSIS {bad", "BOT_WATCH_DIAGNOSIS []",
    diag_json(verdict="maybe"),
    diag_json(verdict="code_fix", cause="c"),                                   # no item and no what
    diag_json(verdict="code_fix", what="w"),                                    # no cause
    diag_json(verdict="code_fix", what="w", cause="c", trace="yes"),
    diag_json(verdict="restage_only", restage=[{"console": "no"}]),
])
def test_diagnosis_unparseable_is_give_up(text):
    d = bw.parse_diagnosis(text)
    assert d["verdict"] == "give_up" and d["note"]


def test_unparseable_diagnosis_stops_the_run(tmp_path):
    live = FakeLive([STOPPED], diagnoses=["garbage"])
    with pytest.raises(bw.Stop, match="diagnosis gave up"):
        run(live, tmp_path)
    assert not live.prompts


def test_restage_only_diagnosis_starts_no_plan_session(tmp_path):
    live = FakeLive([STOPPED, DONE], diagnoses=[diag_json(verdict="restage_only", restage=[STEP_RESUME])])
    assert run(live, tmp_path) == 0
    assert not live.prompts and live.consoles.count(".bots resume Foo") == 1


def test_diagnosis_argv_caps_before_add_dir_and_is_read_only(tmp_path, monkeypatch):
    monkeypatch.setattr(bw, "ZYGOR_DIR", tmp_path)
    live = FakeLive([STOPPED], [result_json(status="give_up", note="n")])
    with pytest.raises(bw.Stop):
        run(live, tmp_path, diagnosis_budget_usd=1.5)
    argv, prompt, billing = live.diag_calls[0]
    assert billing == "api" and "guid 5" in prompt and "BOT_WATCH_DIAGNOSIS" in prompt
    cap = argv.index("--max-budget-usd")
    assert argv[cap + 1] == "1.5" and cap < argv.index("--add-dir")
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert argv[argv.index("--model") + 1] == "sonnet"
    tools = argv[argv.index("--allowedTools") + 1]
    assert tools.startswith("Read,Grep,Glob,") and "Bash(tools/roadmap/roadmap search:*)" in tools
    assert "Edit" not in tools and "Write" not in tools


def test_diagnosis_add_dirs_are_the_real_directories_behind_links(tmp_path, monkeypatch):
    real = tmp_path / "client-2"
    logs = tmp_path / "runtime-logs"
    for d in (real / "Leveling", logs):
        d.mkdir(parents=True)
    (tmp_path / "client").symlink_to(real)
    (tmp_path / "logs").symlink_to(logs)
    monkeypatch.setattr(bw, "ZYGOR_DIR", tmp_path / "client" / "Leveling")
    monkeypatch.setattr(bw, "LINKED_READ_DIRS", (tmp_path / "logs", tmp_path / "missing"))
    argv = bw.diagnosis_argv({})
    assert argv[argv.index("--add-dir") + 1:] == [str(real / "Leveling"), str(logs)]


def test_the_zygor_dir_follows_the_client_link():
    assert bw.ZYGOR_DIR.relative_to(bw.RUNTIME_ROOT).parts[0] == "client"


def test_sqlite3_is_allowed_only_in_safe_readonly_mode():
    rules = [t for t in bw.DIAGNOSIS_TOOLS.split(",") if "sqlite3" in t]
    assert rules and all(t.startswith("Bash(sqlite3 -safe -readonly ") for t in rules)


def test_diagnosis_cost_goes_into_the_spend_file(tmp_path):
    import json
    live = FakeLive([STOPPED], diagnoses=[diag_json(verdict="give_up")])
    live.diag_cost = 0.75
    with pytest.raises(bw.Stop):
        run(live, tmp_path)
    assert json.loads((tmp_path / "spend.json").read_text()) == {bw.today(): 0.75}
    assert bw.spend_today(tmp_path / "spend.json") == 0.75


def test_daily_cap_moves_the_diagnosis_to_the_plan(tmp_path, capsys):
    import json
    (tmp_path / "spend.json").write_text(json.dumps({bw.today(): 25.5}))
    live = FakeLive([STOPPED], diagnoses=[diag_json(verdict="give_up")])
    live.diag_cost = 3.0
    with pytest.raises(bw.Stop):
        run(live, tmp_path)
    assert live.diag_calls[0][2] == "plan"
    assert "diagnosing on the plan instead" in capsys.readouterr().out
    assert bw.spend_today(tmp_path / "spend.json") == 25.5     # plan sessions add nothing


def test_spend_is_per_local_day(tmp_path):
    import json
    path = tmp_path / "spend.json"
    path.write_text(json.dumps({"2000-01-01": 99.0}))
    assert bw.spend_today(path) == 0.0
    bw.add_spend(1.0, path)
    assert bw.spend_today(path) == 1.0
    (tmp_path / "bad.json").write_text("{")
    assert bw.spend_today(tmp_path / "bad.json") == 0.0


def test_diagnosis_billing_plan_is_not_counted(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_USAGE_LOG", str(tmp_path / "usage.log"))
    live = FakeLive([STOPPED], diagnoses=[diag_json(verdict="give_up")])
    live.diag_cost = 1.0
    with pytest.raises(bw.Stop):
        run(live, tmp_path, diagnosis_billing="plan")
    assert live.diag_calls[0][2] == "plan" and not (tmp_path / "spend.json").exists()
    assert not (tmp_path / "usage.log").exists()


def usage_calls(tmp_path):
    p = tmp_path / "usage.log"
    return p.read_text().splitlines() if p.exists() else []


def test_api_diagnosis_cost_goes_into_the_ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_USAGE_LOG", str(tmp_path / "usage.log"))
    live = FakeLive([STOPPED], diagnoses=[diag_json(verdict="give_up")])
    live.diag_cost = 0.75
    with pytest.raises(bw.Stop):
        run(live, tmp_path)
    calls = usage_calls(tmp_path)
    assert len(calls) == 1 and calls[0].startswith("ledger add --tool bot-watch --cost 0.75 --model sonnet --note diagnosis ")


def test_a_failed_ledger_write_never_stops_the_watch(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_USAGE_LOG", str(tmp_path / "usage.log"))
    monkeypatch.setenv("FAKE_USAGE_RC", "2")
    live = FakeLive([STOPPED, DONE], [result_json(status="restage_only")])
    live.diag_cost = 0.5
    assert run(live, tmp_path) == 0
    assert "ledger write failed" in capsys.readouterr().out
    assert bw.spend_today(tmp_path / "spend.json") == 0.5      # spend.json and its daily cap still work


def test_api_fix_session_goes_into_the_ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_USAGE_LOG", str(tmp_path / "usage.log"))
    live = FakeLive([STOPPED, DONE], [result_json(status="restage_only")])
    assert run(live, tmp_path, diagnosis_billing="plan", fix_billing="api") == 0
    calls = usage_calls(tmp_path)
    assert len(calls) == 1 and calls[0].startswith("ledger add --tool bot-watch --cost 0.0 --model opus --note fix claude-1 ")


@pytest.mark.parametrize("pace,which,want", [
    ('{"billing_choice": "api"}', "/bin/claude-api", "api"),
    ('{"billing_choice": "plan"}', "/bin/claude-api", "plan"),
    ("not json", "/bin/claude-api", "plan"),
    ('{"billing_choice": "api"}', None, "plan"),           # no wrapper on PATH
])
def test_auto_diagnosis_billing_takes_the_pace_choice(tmp_path, monkeypatch, pace, which, want):
    monkeypatch.setenv("FAKE_USAGE_LOG", str(tmp_path / "usage.log"))
    monkeypatch.setenv("FAKE_PACE", pace)
    monkeypatch.setattr(bw.shutil, "which", lambda name: which)
    live = FakeLive([STOPPED], diagnoses=[diag_json(verdict="give_up")])
    with pytest.raises(bw.Stop):
        run(live, tmp_path, diagnosis_billing="auto")
    assert live.diag_calls[0][2] == want
    assert usage_calls(tmp_path)[0] == "pace --json"


def test_config_billing_for_bot_watch_beats_the_pace_choice(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_USAGE_LOG", str(tmp_path / "usage.log"))
    monkeypatch.setenv("FAKE_PACE", '{"billing_choice": "api", "billing_config": {"bot-watch": "plan"}}')
    monkeypatch.setattr(bw.shutil, "which", lambda name: "/bin/" + name)
    live = FakeLive([STOPPED], diagnoses=[diag_json(verdict="give_up")])
    with pytest.raises(bw.Stop):
        run(live, tmp_path, diagnosis_billing="auto")
    assert live.diag_calls[0][2] == "plan"


def test_auto_api_choice_still_honours_the_daily_cap(tmp_path, monkeypatch):
    import json
    monkeypatch.setenv("FAKE_USAGE_LOG", str(tmp_path / "usage.log"))
    monkeypatch.setenv("FAKE_PACE", '{"billing_choice": "api"}')
    monkeypatch.setattr(bw.shutil, "which", lambda name: "/bin/" + name)
    (tmp_path / "spend.json").write_text(json.dumps({bw.today(): 25.5}))
    live = FakeLive([STOPPED], diagnoses=[diag_json(verdict="give_up")])
    with pytest.raises(bw.Stop):
        run(live, tmp_path, diagnosis_billing="auto")
    assert live.diag_calls[0][2] == "plan"


def test_run_defaults_diagnosis_billing_to_auto():
    opt = next(p for p in bw.run.params if p.name == "diagnosis_billing")
    assert opt.default == "auto" and "auto" in opt.type.choices


def test_fix_prompt_carries_diagnosis_and_picks_sonnet(tmp_path):
    live = FakeLive([STOPPED, DONE], [result_json(status="restage_only")])
    assert run(live, tmp_path) == 0
    argv = live.prompts[0][1]
    prompt = argv[-1]
    assert "the router skips the step" in prompt and "a.cpp:1" in prompt and "no path" in prompt
    assert "The slice model is sonnet." in prompt and "## Trace" not in prompt
    assert "mint a new P3 item" in prompt and "a new stall" in prompt
    assert live.fix_billings == ["plan"] and "--max-budget-usd" not in argv


def test_fix_prompt_picks_opus_for_an_untraced_cause(tmp_path):
    d = diag_json(verdict="code_fix", item=1234, cause="unknown loop in step 4", code_paths=[], staging=[],
                  time_budget_min=60, trace=True)
    live = FakeLive([STOPPED, DONE], [result_json(status="restage_only")], diagnoses=[d])
    assert run(live, tmp_path) == 0
    prompt = live.prompts[0][1][-1]
    assert "slice model is opus" in prompt and "unknown loop in step 4" in prompt
    assert "claim item 1234" in prompt and "mint a new" not in prompt


def test_dry_run_prompts_hold_a_placeholder_diagnosis():
    assert "(from the diagnosis)" in bw.build_prompt("Bot", 1, "packet")
    assert "BOT_WATCH_DIAGNOSIS" in bw.build_diagnosis_prompt("Bot", 1, "packet")


def test_live_claude_billing_argument_overrides_the_default(tmp_path):
    fake = tmp_path / "bin" / "claude-api"
    fake.parent.mkdir()
    fake.write_text("#!/usr/bin/env python3\nimport json, sys\nsys.stdin.read()\n"
                    "print(json.dumps({'type': 'result', 'result': 'api', 'total_cost_usd': 0.42}))\n")
    fake.chmod(0o755)
    live = bw.Live("plan")
    with bw.local.env(PATH=f"{fake.parent}:{bw.local.env['PATH']}"):
        assert live.claude(["-p"], "x", tmp_path, "c", "api") == "api"
    assert live.last_cost == 0.42


def test_live_claude_stage_argv_and_stdin(tmp_path, monkeypatch):
    """The real diagnosis argv through a fake `claude-api`: cap before --add-dir, the prompt on stdin."""
    import json
    fake = tmp_path / "bin" / "claude-api"
    fake.parent.mkdir()
    fake.write_text("#!/usr/bin/env python3\nimport json, sys\n"
                    "print(json.dumps({'type': 'result', 'result': json.dumps(sys.argv[1:]) + '|' + sys.stdin.read()}))\n")
    fake.chmod(0o755)
    monkeypatch.setattr(bw, "ZYGOR_DIR", tmp_path)
    argv = bw.diagnosis_argv({"diagnosis_budget_usd": 2.0})
    with bw.local.env(PATH=f"{fake.parent}:{bw.local.env['PATH']}"):
        out = bw.Live().claude(argv, "the prompt", tmp_path, "c", "api")
    got, stdin = out.split("|", 1)
    got = json.loads(got)
    assert stdin == "the prompt" and "the prompt" not in got
    assert got.index("--max-budget-usd") < got.index("--add-dir") and got.index("--allowedTools") < got.index("--add-dir")


# ---- forward: the bot moves past a stall and keeps questing ---------------------------------

import json as _json
import threading as _threading
import time as _time

FWD = [{"console": ".bots goal Foo none"}, {"console": ".bots resume Foo"}, {"wait_online": True},
       {"console": ".bots quest Foo remove 4242"}, {"console": ".bots goal Foo questing"},
       {"console": ".bots guide stage Foo 64"}]
REWIND = [{"db": "characters", "sql": "UPDATE character_bot_route SET step=1 WHERE guid=5"}]


def cursor_live(rows=(STOPPED, DONE), *a, **kw):
    """A FakeLive whose packet names quest 4242 (bot_stopped) and Zygor step_order 63 (character_bot_route)."""
    live = FakeLive(rows, *a, **kw)
    plain = live.db

    def db(sql, database="characters"):
        if sql.startswith("SELECT * FROM bot_stopped"):
            live.dbs.append((database, sql))
            return "guid\tstep\tquest_id\treason\n5\t4\t4242\tno path\n"
        if sql.startswith("SELECT * FROM character_bot_route"):
            live.dbs.append((database, sql))
            return "guid\tguide_key\tstep\tstep_order\n5\tLeveling Guides\\\\X\t4\t63\n"
        return plain(sql, database)

    live.db = db
    return live


def test_packet_cursor_and_default_forward():
    packet = ("bot_stopped:\nguid\tstep\tquest_id\treason\n5\t4\t4242\tr\n\n"
              "character_bot_route:\nguid\tstep\tstep_order\n5\t4\t63\n\n")
    assert bw.packet_cursor(packet) == (4242, 63)
    assert bw.default_forward("Foo", packet) == FWD
    assert bw.default_forward("Foo", "bot_stopped:\nguid\tquest_id\n5\t4242\n\n") == []   # no step_order


def test_parse_forward_fields():
    d = bw.parse_diagnosis(diag_json(verdict="forward", item=None, what="quest 4242 kills the bot", forward=FWD))
    assert d == {"verdict": "forward", "note": "", "restage": [], "forward": FWD, "item": None,
                 "what": "quest 4242 kills the bot"}
    d = bw.parse_diagnosis(diag_json(verdict="code_fix", what="w", cause="c", forward=FWD, after_landing=REWIND))
    assert d["forward"] == FWD and d["after_landing"] == REWIND
    assert bw.parse_diagnosis(diag_json(verdict="code_fix", what="w", cause="c"))["after_landing"] == []
    assert bw.parse_diagnosis(diag_json(verdict="give_up", note="n", forward=FWD))["forward"] == FWD
    assert bw.parse_diagnosis(diag_json(verdict="forward", forward=FWD))["verdict"] == "give_up"   # no item or what
    assert bw.parse_diagnosis(diag_json(verdict="forward", what="w", forward=[{"console": "x"}]))["verdict"] == "give_up"
    assert bw.parse_result(line('{"status": "forward", "forward": [], "note": "n"}')) == \
        {"status": "forward", "note": "n", "forward": []}
    r = bw.parse_result(line(_json.dumps({"status": "queued", "item": 7, "after_landing": REWIND})))
    assert r["after_landing"] == REWIND
    assert "after_landing" not in bw.parse_result(line('{"status": "queued", "item": 7}'))


def test_prompts_carry_the_forward_rules():
    diag = bw.build_diagnosis_prompt("Bot", 1, "packet")
    for text in ('"forward": [STEP...]', '"after_landing": [STEP...]', "`forward`: the quest kills the bot",
                 ".bots guide stage Bot <step_order>", ".bots quest Bot remove|complete|add|reward"):
        assert text in diag
    fix = bw.build_prompt("Bot", 1, "packet", forwarded=True)
    assert bw.FIX_MODE_FORWARDED in fix and '"status": "forward"' in fix and '"after_landing"' in fix
    assert "Do not wait for the landing" in fix
    assert bw.FIX_MODE_WAITING in bw.build_prompt("Bot", 1, "packet")


def test_forward_verdict_runs_steps_and_resumes_without_a_fix_session(tmp_path):
    live = cursor_live(diagnoses=[diag_json(verdict="forward", item=None, what="quest 4242 kills the bot at level 22",
                                            forward=FWD, note="four elites hold the path")])
    assert run(live, tmp_path) == 0
    assert not live.prompts
    assert live.consoles[1:6] == [s["console"] for s in FWD if "console" in s]
    assert live.consoles.count(".bots resume Foo") == 1        # the forward resumed it: no second resume
    assert live.minted[0][0] == "quest 4242 kills the bot at level 22"


def test_forward_verdict_with_an_item_mints_nothing_and_takes_the_default_steps(tmp_path):
    live = cursor_live(diagnoses=[diag_json(verdict="forward", item=900, forward=[])])
    assert run(live, tmp_path) == 0
    assert not getattr(live, "minted", []) and not live.prompts
    assert ".bots guide stage Foo 64" in live.consoles and ".bots quest Foo remove 4242" in live.consoles


def test_give_up_forwards_and_keeps_watching(tmp_path):
    live = cursor_live(diagnoses=[diag_json(verdict="give_up", note="needs the user")])
    assert run(live, tmp_path) == 0
    assert ".bots guide stage Foo 64" in live.consoles and not live.prompts


def test_give_up_uses_the_diagnosis_forward_steps(tmp_path):
    steps = [{"console": ".bots guide stage Foo 70"}]
    live = cursor_live(diagnoses=[diag_json(verdict="give_up", note="n", forward=steps)])
    assert run(live, tmp_path) == 0
    assert ".bots guide stage Foo 70" in live.consoles and ".bots guide stage Foo 64" not in live.consoles


def test_fix_session_give_up_forwards_a_waiting_bot(tmp_path, monkeypatch):
    """A code_fix with no forward step keeps the bot waiting; the fix session's give_up then forwards it."""
    live = cursor_live([STOPPED, DONE], [result_json(status="give_up", note="no fix")],
                       diagnoses=[DIAG_CODE_FIX])
    calls = []      # the diagnosis's stage finds no default step; the fix's give_up finds one
    monkeypatch.setattr(bw, "default_forward", lambda bot, packet: calls.append(1) or ([] if len(calls) == 1 else FWD))
    assert run(live, tmp_path) == 0
    assert [t for t, _ in live.prompts] == ["claude-1"] and ".bots guide stage Foo 64" in live.consoles


class SlowFixLive:
    """cursor_live whose fix sessions block until released; polls progress until `done_when` holds."""

    def __init__(self, diagnoses, results, done_when, stalls=1):
        self.live = cursor_live([STOPPED], list(results), diagnoses=list(diagnoses))
        self.events = []                  # ("poll"|"fix-start"|"fix-end"|"console:<line>")
        self.release = _threading.Event()
        self.started = _threading.Event()
        self.polls = 0
        self.stalls = stalls
        live, db, claude, console = self.live, self.live.db, self.live.claude, self.live.console

        def poll_db(sql, database="characters"):
            if sql.startswith("SELECT c.online"):
                self.polls += 1
                self.events.append("poll")
                assert self.polls < 5000, "the run never ended"
                if self.polls <= self.stalls:
                    return "online\tlevel\txp\tx\ty\tmap\tstep\treason\n" + "\t".join(map(str, STOPPED)) + "\n"
                if done_when(self):
                    return "online\tlevel\txp\tx\ty\tmap\tstep\treason\n" + "\t".join(map(str, DONE)) + "\n"
                if self.polls == self.stalls + 3:
                    self.release.set()
                return f"online\tlevel\txp\tx\ty\tmap\tstep\treason\n1\t10\t{1000 + self.polls}\t1\t1\t0\t70\t\n"
            return db(sql, database)

        def slow_claude(argv, prompt, logdir, tag, billing=None):
            if tag != "diagnosis":
                self.events.append("fix-start")
                self.started.set()
                assert self.release.wait(10)
                out = claude(argv, prompt, logdir, tag, billing)
                self.events.append("fix-end")
                return out
            return claude(argv, prompt, logdir, tag, billing)

        def rec_console(ln):
            self.events.append("console:" + ln)
            return console(ln)

        live.db, live.claude, live.console = poll_db, slow_claude, rec_console


def run_spin(live, tmp_path, **over):
    args = {**ARGS, **over}
    bw.EVENTS_DB = tmp_path / "none.sqlite"
    bw.SPEND_FILE = tmp_path / "spend.json"
    bw.RULES_FILE = tmp_path / "no-rules.json"
    return bw.run_loop(live, args, "Foo", 5, sleep=lambda s: _time.sleep(0.002), clock=lambda: 0.0,
                       logroot=tmp_path / "logs")


def diag_pipelined(after=None):
    kw = dict(verdict="code_fix", item=None, what="quest 4242 stalls", cause="the router skips the step",
              code_paths=["a.cpp:1"], staging=[], time_budget_min=45, trace=False, forward=FWD)
    if after is not None:
        kw["after_landing"] = after
    return diag_json(**kw)


def after_landing_resume(s):
    """DONE once the bot was resumed after the landing (the forward's resume is the first)."""
    return s.events.count("console:.bots resume Foo") >= 2


def test_code_fix_forwards_first_and_polls_while_the_fix_runs(tmp_path):
    s = SlowFixLive([diag_pipelined()], [result_json(status="queued", item=77)], after_landing_resume)
    assert run_spin(s.live, tmp_path) == 0
    ev = s.events
    fwd_at = ev.index("console:.bots guide stage Foo 64")
    start, end = ev.index("fix-start"), ev.index("fix-end")
    assert fwd_at < start                                     # the forward ran before the fix session started
    assert ev[start:end].count("poll") >= 2                   # the bot was polled while the fix ran
    assert bw.FIX_MODE_FORWARDED in s.live.prompts[0][1][-1]
    after = ev[end:]
    assert "console:.bots resume Foo" in after                # the post-restart resume
    assert not any(d[1].startswith("UPDATE character_bot_route") for d in s.live.dbs)   # no rewind given


def test_after_landing_runs_only_when_given(tmp_path):
    s = SlowFixLive([diag_pipelined(after=REWIND)], [result_json(status="queued", item=77)], after_landing_resume)
    assert run_spin(s.live, tmp_path) == 0
    assert ("characters", REWIND[0]["sql"]) in s.live.dbs
    assert s.events.index("fix-end") < s.events.index("console:.bots resume Foo", s.events.index("fix-end"))


def test_the_result_after_landing_overrides_the_diagnosis(tmp_path):
    s = SlowFixLive([diag_pipelined(after=REWIND)], [result_json(status="queued", item=77, after_landing=[])],
                    after_landing_resume)
    assert run_spin(s.live, tmp_path) == 0
    assert ("characters", REWIND[0]["sql"]) not in s.live.dbs


def test_landing_sleeps_out_the_restart_before_the_resume(tmp_path):
    slept = []
    s = SlowFixLive([diag_pipelined()], [result_json(status="queued", item=77)], after_landing_resume)
    args = {**ARGS}
    bw.EVENTS_DB = tmp_path / "none.sqlite"
    bw.SPEND_FILE = tmp_path / "spend.json"
    bw.RULES_FILE = tmp_path / "no-rules.json"
    assert bw.run_loop(s.live, args, "Foo", 5, sleep=lambda x: (slept.append(x), _time.sleep(0.002)),
                       clock=lambda: 0.0, logroot=tmp_path / "logs") == 0
    assert bw.RESTART_SLEEP_S in slept


def test_a_fix_without_a_landing_leaves_the_forwarded_bot_alone(tmp_path, capsys):
    s = SlowFixLive([diag_pipelined()], [result_json(status="give_up", note="no fix")],
                    lambda s: "fix-end" in s.events and s.polls > 20)
    assert run_spin(s.live, tmp_path) == 0
    assert s.events.count("console:.bots resume Foo") == 1
    assert "already past the stall" in capsys.readouterr().out


def test_a_second_stall_while_a_fix_is_in_flight_waits_for_the_slot(tmp_path):
    other = (0, 10, 5, 1, 1, 0, 9, "other")
    s = SlowFixLive([diag_pipelined(), diag_pipelined()],
                    [result_json(status="give_up", note="a"), result_json(status="give_up", note="b")],
                    lambda s: s.events.count("fix-end") == 2 and s.polls > 40)
    seen = {"n": 0}
    base = s.live.db

    def db(sql, database="characters"):     # the second poll is a second, different stall
        if sql.startswith("SELECT c.online"):
            seen["n"] += 1
            if seen["n"] == 2:
                s.events.append("poll")
                return "online\tlevel\txp\tx\ty\tmap\tstep\treason\n" + "\t".join(map(str, other)) + "\n"
        return base(sql, database)

    s.live.db = db
    assert run_spin(s.live, tmp_path) == 0
    ev = s.events
    assert len(s.live.diag_calls) == 2
    first_end = ev.index("fix-end")
    assert ev.count("fix-start") == 2 and ev.index("fix-start", ev.index("fix-start") + 1) > first_end
    assert ev.count("console:.bots guide stage Foo 64") == 2   # both stalls were forwarded


def test_max_parallel_fixes_two_runs_both_at_once(tmp_path):
    other = (0, 10, 5, 1, 1, 0, 9, "other")
    s = SlowFixLive([diag_pipelined(), diag_pipelined()],
                    [result_json(status="give_up", note="a"), result_json(status="give_up", note="b")],
                    lambda s: s.events.count("fix-end") == 2 and s.polls > 40)
    seen = {"n": 0}
    base = s.live.db

    def db(sql, database="characters"):
        if sql.startswith("SELECT c.online"):
            seen["n"] += 1
            if seen["n"] == 2:
                return "online\tlevel\txp\tx\ty\tmap\tstep\treason\n" + "\t".join(map(str, other)) + "\n"
        return base(sql, database)

    s.live.db = db
    assert run_spin(s.live, tmp_path, max_parallel_fixes=2) == 0
    ev = s.events
    assert ev.index("fix-start", ev.index("fix-start") + 1) < ev.index("fix-end")


def test_forwarding_that_fails_twice_on_a_step_stops(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bw, "WAIT_ONLINE_S", 0)
    live = cursor_live([STOPPED], diagnoses=[diag_json(verdict="give_up", note="n")] * 3, online_after=10_000)
    with pytest.raises(bw.Stop, match="forwarding failed twice on step 4"):
        run(live, tmp_path)
    assert "forward failed on step 4" in capsys.readouterr().out
    assert len(live.diag_calls) == 2


def test_give_up_without_a_known_step_still_stops(tmp_path):
    live = FakeLive([STOPPED], diagnoses=[diag_json(verdict="give_up", note="n")])
    with pytest.raises(bw.Stop, match="no forward step is known"):
        run(live, tmp_path)


def test_a_forward_loop_on_the_same_signature_stops(tmp_path):
    live = cursor_live([STOPPED], diagnoses=[diag_json(verdict="forward", item=900, forward=FWD)] * 5)
    with pytest.raises(bw.Stop, match="came back after a fix twice"):
        run(live, tmp_path)


def test_max_fixes_counts_forwards(tmp_path):
    other = (0, 10, 5, 1, 1, 0, 9, "other")
    live = cursor_live([STOPPED, other], diagnoses=[diag_json(verdict="forward", item=900, forward=FWD)] * 3)
    with pytest.raises(bw.Stop, match="--max-fixes 1"):
        run(live, tmp_path, max_fixes=1)


def test_a_held_item_with_a_known_step_forwards_instead_of_waiting(tmp_path):
    live = cursor_live([STOPPED, DONE], roadmap=item_table("in-progress"))
    assert run(live, tmp_path) == 0
    assert ".bots guide stage Foo 64" in live.consoles and not live.diag_calls


def test_the_run_waits_for_a_fix_in_flight_at_done(tmp_path):
    def done_then_release(s):        # DONE arrives while the fix session still runs; it ends a moment later
        if s.polls > 2 and s.started.is_set():
            _threading.Timer(0.05, s.release.set).start()
            return True
        return False

    s = SlowFixLive([diag_pipelined()], [result_json(status="give_up", note="n")], done_then_release)
    assert run_spin(s.live, tmp_path) == 0
    assert s.events[-1] == "fix-end"          # the release fires after DONE: run_loop returned only after it


def test_live_last_cost_is_per_thread():
    live = bw.Live()
    live.last_cost = 1.5
    seen = []
    t = _threading.Thread(target=lambda: seen.append(live.last_cost))
    t.start()
    t.join()
    assert seen == [0.0] and live.last_cost == 1.5


def test_run_has_max_parallel_fixes_default_one():
    opt = next(p for p in bw.run.params if p.name == "max_parallel_fixes")
    assert opt.default == 1
