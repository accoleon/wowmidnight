"""Run facts (item_runs): normalization, the (num, phase, source) upsert key, the per-model split, the cost
views, and the run rows `record` mirrors from `usage delta` / `usage agents`."""
import json
import sqlite3
from types import SimpleNamespace

import pytest

from conftest import rec, rm


def row(**kw):
    return {"num": 1, "phase": "run", "route": "sonnet", "started_at": "2026-01-01T10:00:00Z", **kw}


def test_normalize_derives_the_missing_side_of_the_clock():
    assert rm.normalize_run(row(ended_at="2026-01-01T10:05:00+00:00"))["duration_s"] == 300
    got = rm.normalize_run(row(started_at="2026-01-01T10:00:00", duration_s="90"))
    assert (got["started_at"], got["ended_at"], got["duration_s"]) == ("2026-01-01T10:00:00Z", "2026-01-01T10:01:30Z", 90)


@pytest.mark.parametrize("bad,expect", [
    (row(route="gpt"), "route 'gpt'"), (row(phase="x"), "phase 'x'"), (row(num=0), "is not an item number"),
    (row(ended_at="2026-01-01T09:00:00Z"), "ended_at is before started_at"), (row(started_at="soon"), "bad timestamp"),
    (row(tokens="many"), "tokens: 'many' is not a number"),
])
def test_normalize_refuses(bad, expect):
    with pytest.raises(rm.UsageError, match=expect):
        rm.normalize_run(bad)


def test_the_model_split_names_the_primary_and_fills_the_cache_totals():
    got = rm.normalize_run(row(models={"haiku": {"output_tokens": 5, "cache_read": 1},
                                       "opus": {"output_tokens": 50, "cache_read": 2}}))
    assert [m["model_id"] for m in got["models"]] == ["opus", "haiku"]
    assert (got["model_id"], got["cache_read"]) == ("opus", 3)
    with pytest.raises(rm.UsageError, match="needs a model_id"):
        rm.normalize_run_models([{"output_tokens": 1}])


def test_check_runs():
    known = {1}
    assert rm.check_runs([row(duration_s=60, ended_at="2026-01-01T10:01:00Z")], known) == []
    (f,) = rm.check_runs([row(duration_s=5, ended_at="2026-01-01T10:01:00Z")], known)
    assert "disagrees" in f
    assert "item 9 does not exist" in rm.check_runs([row(num=9)], known)[0]


def test_upsert_rewrites_a_repeated_source_and_always_adds_a_manual_row(master, root):
    master([rec(1)])
    con = rm.open_rw(str(root))
    with con:
        assert rm.upsert_run(con, row(source="mark:a", usd_api=1)) == "inserted"
        assert rm.upsert_run(con, row(source="mark:a", usd_api=2)) == "updated"
        assert rm.upsert_run(con, row(source="manual")) == "inserted"
        assert rm.upsert_run(con, row(source="manual")) == "inserted"
    con.close()
    runs, _ = rm.read_cost_tables(str(root))
    assert sorted((r["source"], r["usd_api"]) for r in runs) == [("manual", None), ("manual", None), ("mark:a", 2.0)]


def test_cost_sums_dollars_and_time_without_quota_or_amortized_columns(master, root, cli):
    master([rec(1)], runs=[row(route="main", usd_api=0.5, duration_s=3600, source="a"),
                           row(phase="orchestration", route="main", usd_api=0.25, pro_wk_pct=10.0, source="m")])
    (cost,) = json.loads(cli("cost", 1, "--json")[1])
    assert cost["usd_api"] == pytest.approx(0.75) and cost["usd_api_per_hour"] == pytest.approx(0.75 / 1)
    assert not {"pro_5h_pct", "pro_wk_pct", "usd_amortized"} & set(cost)
    assert cli("rate", "list")[0] == 2   # the verb is gone
    assert "2 run(s)" in rm.cost_summary(str(root), 1)


def test_cost_by_model_groups_the_split(master, root, cli):
    master([rec(1)], runs=[row(source="a", models=[{"model_id": "claude-x", "output_tokens": 7}])])
    (m,) = json.loads(cli("cost", "--by-model", "--json")[1])
    assert (m["model_id"], m["output_tokens"]) == ("claude-x", 7)


def test_run_add_refuses_a_missing_item(master, cli):
    master([rec(1)])
    assert cli("run", "add", 9, "--route", "sonnet")[0] == 2


@pytest.mark.parametrize("seconds,want", [(0, "0m00s"), (75, "1m15s"), (3660, "1h01m"), (None, "0m00s")])
def test_dur_text(seconds, want):
    assert rm.dur_text(seconds) == want


# ---- the rows record mirrors from usage

def test_record_writes_a_main_row_and_one_agent_row_and_a_repeat_rewrites(master, root, monkeypatch):
    master([rec(1)])
    delta = {"started_at": "2026-01-01T10:00:00Z", "now": "2026-01-01T11:00:00Z", "now_model": "claude-opus-5-5",
             "segments": [{"started_at": "2026-01-01T10:00:00Z", "ended_at": None, "model": "claude-opus-5-5",
                           "usd": 1.5, "duration_s": 3600, "note": "", "models": []}]}
    agent = {"agent_id": "abc", "agent": "wow_tooling", "model": "sonnet", "route": "sonnet",
             "started_at": "2026-01-01T10:10:00Z", "ended_at": "2026-01-01T10:20:00Z", "duration_s": 600,
             "tool_calls": 7, "in_main_segment": True,
             "models": [{"model_id": "claude-sonnet-5-5", "input_tokens": 10, "output_tokens": 90, "cache_read": 5,
                         "cache_create": 2, "calls": 3, "partial_calls": 0}]}
    out = {"delta": delta, "agents": {"agents": [agent]}}

    def fake(verb, *a, **k):
        return SimpleNamespace(returncode=0, stdout=json.dumps(out[verb]), stderr="")
    monkeypatch.setattr(rm, "_usage_tool", fake)
    assert rm.record_runs_from_usage(1) == 2
    assert rm.record_runs_from_usage(1) == 2
    runs, _ = rm.read_cost_tables(str(root))
    seg = next(r for r in runs if r["source"].startswith("mark:"))
    ag = next(r for r in runs if r["source"] == "agent:abc")
    assert len(runs) == 2
    assert (seg["route"], seg["agent"], seg["usd_api"], seg["pro_5h_pct"], seg["pro_wk_pct"]) == ("main", "main", 1.5, None, None)
    assert (ag["route"], ag["agent"], ag["model"], ag["model_id"], ag["tool_calls"], ag["tokens"], ag["duration_s"],
            ag["cache_read"], ag["cache_create"], ag["usd_api"]) == (
        "sonnet", "wow_tooling", "sonnet", "claude-sonnet-5-5", 7, 100, 600, 5, 2, None)
    assert ag["note"] == rm.AGENT_NOTE_IN_MAIN
    agent["in_main_segment"] = False
    rm.record_runs_from_usage(1)
    runs, _ = rm.read_cost_tables(str(root))
    assert next(r for r in runs if r["source"] == "agent:abc")["note"] == rm.AGENT_NOTE_UNATTRIBUTED and len(runs) == 2


def test_delivery_and_verify_mirror_the_runs_without_a_later_record(master, root, cli, monkeypatch):
    """A queue landing ends with `transit end --ok` / `verify`, never a `record`: those write the run rows."""
    master([rec(1), rec(2)])
    delta = {"started_at": "2026-01-01T10:00:00Z", "now": "2026-01-01T11:00:00Z", "now_model": "claude-opus-5-5",
             "segments": [{"started_at": "2026-01-01T10:00:00Z", "ended_at": "2026-01-01T10:30:00Z",
                           "model": "claude-opus-5-5", "usd": 1.0, "duration_s": 1800, "note": "", "models": []}]}
    out = {"delta": delta, "agents": {"agents": []}}
    monkeypatch.setattr(rm, "_usage_tool", lambda verb, *a, **k: SimpleNamespace(returncode=0, stdout=json.dumps(out[verb]), stderr=""))
    assert cli("transit", "begin", 1, "--to", "promoting", "--pid", 1)[0] == 0
    assert cli("transit", "end", 1, "--ok")[0] == 0
    runs, _ = rm.read_cost_tables(str(root))
    assert [r["num"] for r in runs] == [1]
    assert cli("verify", 2, "--force")[0] == 0
    runs, _ = rm.read_cost_tables(str(root))
    assert sorted(r["num"] for r in runs) == [1, 2]
