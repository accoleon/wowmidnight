#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "plumbum>=2.0,<3", "psutil>=7.2,<8", "click>=8.5,<9"]
# ///
"""Offline tests of tools/item-watch/item-watch: the item list, the result parser, the skip decision, the run loop
with a fake for every roadmap, usage and claude call. No stack, no model call.

Run: `tools/item-watch/tests/selftest.sh`.
"""

import importlib.util
import json
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest
from click.testing import CliRunner

TOOL = Path(__file__).resolve().parents[1] / "item-watch"
loader = SourceFileLoader("item_watch", str(TOOL))
spec = importlib.util.spec_from_loader("item_watch", loader)
iw = importlib.util.module_from_spec(spec)
sys.modules["item_watch"] = iw
loader.exec_module(iw)

SHA = "a" * 40


def queued(n, sha=SHA):
    return f'done\nITEM_WATCH_RESULT {json.dumps({"outcome": "queued", "item": n, "sha": sha})}'


def hold(n):
    obj = {"outcome": "hold", "item": n, "branch": "hold/x", "reason": "needs a decision"}
    return f"ITEM_WATCH_RESULT {json.dumps(obj)}"


def give_up(n):
    return f'ITEM_WATCH_RESULT {json.dumps({"outcome": "give_up", "item": n, "reason": "cannot"})}'


class FakeLive:
    """records: {item: lifecycle}; sessions: {item: [text, ...]} consumed in order; waits: {item: [(rc, text)]}."""

    def __init__(self, records, sessions=None, waits=None, rooms=None):
        self.records, self.sessions, self.waits = records, sessions or {}, waits or {}
        self.rooms = list(rooms or [])   # one slice_room per pace call; the last repeats
        self.prompts, self.argvs, self.paces = [], [], 0

    def show(self, item):
        lc = self.records.get(item)
        return None if lc is None else {"num": item, "lifecycle": lc}

    def pace(self):
        self.paces += 1
        room = self.rooms.pop(0) if len(self.rooms) > 1 else (self.rooms[0] if self.rooms else 5)
        return {"slice_room": room, "live_slices": 8 - room, "slice_cap": 8}

    def claude(self, argv, prompt, logdir, tag, emit):
        item = int(prompt.split()[2])
        self.prompts.append((tag, prompt))
        self.argvs.append(argv)
        emit("a line")
        return self.sessions[item].pop(0)

    def queue_wait(self, item):
        return self.waits.get(item, [(0, "landed")]).pop(0)

    def queue_status(self):
        return ""


def make(tmp_path, live, items, **over):
    args = dict(parallel=1, max_attempts=1, model="opus", permission_mode="auto", no_wait=False, pace_interval=1)
    args.update(over)
    st = iw.State(tmp_path / "state.json", items, args)
    st.save()
    logs = []
    sleeps = []
    return iw.Runner(live, st, tmp_path, args, log=logs.append, sleep=sleeps.append), st, logs, sleeps


# ---- parsing -------------------------------------------------------------------------------

def test_range_and_list_parsing():
    assert iw.parse_items("1612-1614") == [1612, 1613, 1614]
    assert iw.parse_items("1612,1615,1620-1622") == [1612, 1615, 1620, 1621, 1622]
    assert iw.parse_items("5,3-5,5") == [5, 3, 4]
    for bad in ("", "a", "5-3", "1-", "0", "1,,2", "1-9999"):
        with pytest.raises(iw.WatchError):
            iw.parse_items(bad)


def test_parse_result_valid_forms():
    assert iw.parse_result(queued(7), 7) == {"outcome": "queued", "item": 7, "sha": SHA}
    r = iw.parse_result(hold(7), 7)
    assert r["outcome"] == "hold" and r["branch"] == "hold/x"
    assert iw.parse_result(give_up(7), 7)["outcome"] == "give_up"


@pytest.mark.parametrize("text", [
    "", "no line here", "ITEM_WATCH_RESULT {not json", "ITEM_WATCH_RESULT []",
    'ITEM_WATCH_RESULT {"outcome":"done","item":7}',
    'ITEM_WATCH_RESULT {"outcome":"queued","item":8,"sha":"abcdef1"}',
    'ITEM_WATCH_RESULT {"outcome":"queued","item":7,"sha":"nothex"}',
    'ITEM_WATCH_RESULT {"outcome":"hold","item":7,"branch":"slice/x","reason":"r"}',
    'ITEM_WATCH_RESULT {"outcome":"hold","item":7,"branch":"hold/x"}',
    'ITEM_WATCH_RESULT {"outcome":"give_up","item":7,"reason":""}',
])
def test_parse_result_malformed_is_give_up(text):
    r = iw.parse_result(text, 7)
    assert r["outcome"] == "give_up" and r["reason"].startswith("parse error")


def test_last_result_line_wins():
    assert iw.parse_result(give_up(7) + "\n" + queued(7), 7)["outcome"] == "queued"


def test_decide():
    assert iw.decide({"lifecycle": "open"}, "pending")[0]
    assert not iw.decide({"lifecycle": "delivered"}, "pending")[0]
    assert not iw.decide(None, "pending")[0]
    run, why = iw.decide({"lifecycle": "in-progress"}, "pending")
    assert not run and "another session" in why
    assert iw.decide({"lifecycle": "in-progress"}, "running")[0]


# ---- the loop -------------------------------------------------------------------------------

def test_queued_then_landed(tmp_path):
    live = FakeLive({1: "open"}, {1: [queued(1)]})
    r, st, logs, _ = make(tmp_path, live, [1])
    r.run()
    assert st.items[1]["status"] == "landed" and st.items[1]["sha"] == SHA
    assert live.prompts[0][1].startswith("work on 1\n")
    assert (tmp_path / "1-1.result.txt").read_text() == queued(1)
    saved = json.loads((tmp_path / "state.json").read_text())
    assert saved["items"]["1"]["status"] == "landed"
    assert "-p" in live.argvs[0] and live.argvs[0][live.argvs[0].index("--model") + 1] == "opus"


def test_hold_and_give_up_continue_with_the_next_item(tmp_path):
    live = FakeLive({1: "open", 2: "open", 3: "open"}, {1: [hold(1)], 2: [give_up(2)], 3: [queued(3)]})
    r, st, _, _ = make(tmp_path, live, [1, 2, 3])
    r.run()
    assert [st.items[n]["status"] for n in (1, 2, 3)] == ["hold", "give_up", "landed"]
    assert "needs a decision" in st.items[1]["note"]


def test_malformed_result_gives_up_and_logs_the_error(tmp_path):
    live = FakeLive({1: "open"}, {1: ["I finished, trust me"]})
    r, st, logs, _ = make(tmp_path, live, [1])
    r.run()
    assert st.items[1]["status"] == "give_up" and "parse error" in st.items[1]["note"]
    assert any("parse error" in ln for ln in logs)


def test_max_attempts_retries_a_give_up_with_the_reason(tmp_path):
    live = FakeLive({1: "open"}, {1: [give_up(1), queued(1)]})
    r, st, _, _ = make(tmp_path, live, [1], max_attempts=2)
    r.run()
    assert st.items[1]["status"] == "landed" and st.items[1]["attempts"] == 2
    assert "Earlier attempt" in live.prompts[1][1] and "cannot" in live.prompts[1][1]
    assert (tmp_path / "1-2.result.txt").exists()


def test_failed_landing_follow_up_then_landed(tmp_path):
    live = FakeLive({1: "open"}, {1: [queued(1), queued(1, "b" * 40)]},
                    {1: [(1, "merge conflict in X"), (0, "landed")]})
    r, st, _, _ = make(tmp_path, live, [1])
    r.run()
    assert st.items[1]["status"] == "landed" and st.items[1]["sha"] == "b" * 40
    tag, prompt = live.prompts[1]
    assert tag == "1-2" and "merge conflict in X" in prompt and prompt.startswith("work on 1\n")


def test_failed_landing_twice_stops_the_loop(tmp_path):
    live = FakeLive({1: "open", 2: "open"}, {1: [queued(1), queued(1)], 2: [queued(2)]},
                    {1: [(1, "boom"), (1, "boom again")]})
    r, st, _, _ = make(tmp_path, live, [1, 2])
    with pytest.raises(iw.Stop, match="failed to land twice"):
        r.run()
    assert st.items[1]["status"] == "queued" and st.items[2]["status"] == "pending"


def test_no_pace_room_waits_then_starts(tmp_path):
    live = FakeLive({1: "open"}, {1: [queued(1)]}, rooms=[0, 0, 2])
    r, st, logs, sleeps = make(tmp_path, live, [1], pace_interval=7)
    r.run()
    assert sleeps == [7, 7] and st.items[1]["status"] == "landed"
    assert any("no slice room" in ln for ln in logs)


def test_no_pace_room_with_no_wait_stops_and_leaves_pending(tmp_path):
    live = FakeLive({1: "open"}, {1: [queued(1)]}, rooms=[0])
    r, st, _, sleeps = make(tmp_path, live, [1], no_wait=True)
    with pytest.raises(iw.Stop, match="no-wait"):
        r.run()
    assert sleeps == [] and live.prompts == [] and st.items[1]["status"] == "pending"


def test_held_and_delivered_items_are_skipped_without_a_session(tmp_path):
    live = FakeLive({1: "in-progress", 2: "delivered", 3: "open"}, {3: [queued(3)]})
    r, st, logs, _ = make(tmp_path, live, [1, 2, 3, 4])
    r.run()
    assert [st.items[n]["status"] for n in (1, 2, 3, 4)] == ["skipped", "skipped", "landed", "skipped"]
    assert "held by another session" in st.items[1]["note"] and "delivered" in st.items[2]["note"]
    assert len(live.prompts) == 1
    assert any("skip: no such item" in ln for ln in logs)


def test_parallel_runs_every_item(tmp_path):
    live = FakeLive({n: "open" for n in (1, 2, 3, 4)}, {n: [queued(n)] for n in (1, 2, 3, 4)}, rooms=[9])
    r, st, _, _ = make(tmp_path, live, [1, 2, 3, 4], parallel=3)
    r.run()
    assert all(st.items[n]["status"] == "landed" for n in (1, 2, 3, 4))


def test_pace_counts_sessions_just_started(tmp_path):
    live = FakeLive({1: "open", 2: "open"}, {1: [queued(1)], 2: [queued(2)]}, rooms=[1])
    r, st, _, _ = make(tmp_path, live, [1, 2], no_wait=True)
    with pytest.raises(iw.Stop):
        r.run()
    assert st.items[1]["status"] == "landed" and st.items[2]["status"] == "pending"


def test_resume_continues_from_a_state_file(tmp_path):
    live = FakeLive({1: "open", 2: "in-progress", 3: "in-progress", 4: "open"},
                    {2: [queued(2)], 4: [queued(4)]})
    args = dict(parallel=1, max_attempts=1, model="opus", permission_mode="auto", no_wait=False, pace_interval=1)
    st = iw.State(tmp_path / "state.json", [1, 2, 3, 4], args)
    st.update(1, status="landed")
    st.update(2, status="running", attempts=1, sessions=1)        # this loop claimed it before it died
    st.update(3, status="queued", attempts=1, sessions=1, sha=SHA)
    st.save()
    loaded = iw.State.load(tmp_path / "state.json")
    r = iw.Runner(live, loaded, tmp_path, loaded.args, log=lambda s: None, sleep=lambda s: None)
    r.run()
    assert [loaded.items[n]["status"] for n in (1, 2, 3, 4)] == ["landed"] * 4
    assert sorted(t for t, _ in live.prompts) == ["2-2", "4-1"]   # item 3 only waited for its landing


def test_session_error_is_a_give_up(tmp_path):
    class Dies(FakeLive):
        def claude(self, *a):
            raise iw.SessionError("claude exited 1 with no result: boom")

    r, st, _, _ = make(tmp_path, Dies({1: "open"}), [1])
    r.run()
    assert st.items[1]["status"] == "give_up" and "boom" in st.items[1]["note"]


# ---- the CLI ---------------------------------------------------------------------------------

def test_parallel_above_three_is_refused():
    res = CliRunner().invoke(iw.cli, ["run", "--parallel", "4", "--dry-run", "1"])
    assert res.exit_code == 2 and "4" in res.output


def test_dry_run_prints_decisions_and_prompts_and_starts_nothing(monkeypatch, tmp_path):
    live = FakeLive({1: "open", 2: "delivered", 3: "in-progress"})
    monkeypatch.setattr(iw, "Live", lambda: live)
    monkeypatch.setattr(iw, "STATE_ROOT", tmp_path / "state")
    res = CliRunner().invoke(iw.cli, ["run", "--dry-run", "1-4"])
    assert res.exit_code == 0, res.output
    assert "=== item 1: run - lifecycle open ===" in res.output
    assert "work on 1\n" in res.output and "ITEM_WATCH_RESULT" in res.output
    assert "=== item 2: skip - lifecycle delivered is not open or in-progress ===" in res.output
    assert "=== item 3: skip - in-progress: held by another session ===" in res.output
    assert "=== item 4: skip - no such item ===" in res.output
    assert live.prompts == [] and not (tmp_path / "state").exists()


def test_cli_run_and_resume_round_trip(monkeypatch, tmp_path):
    live = FakeLive({1: "open", 2: "open"}, {1: [queued(1)], 2: [queued(2)]}, {2: [(1, "x"), (1, "y")]},
                    rooms=[9])
    monkeypatch.setattr(iw, "Live", lambda: live)
    monkeypatch.setattr(iw, "STATE_ROOT", tmp_path / "state")
    live.sessions[2].append(queued(2))
    res = CliRunner().invoke(iw.cli, ["run", "1-2"])
    assert res.exit_code == 1 and "failed to land twice" in res.output
    sdir = next((tmp_path / "state").iterdir())
    live.waits[2] = [(0, "landed")]
    res = CliRunner().invoke(iw.cli, ["run", "--resume", str(sdir)])
    assert res.exit_code == 0 and "item 2: landed" in res.output and "item 1: landed" in res.output


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", *sys.argv[1:]]))
