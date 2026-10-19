"""Run facts (item_runs): normalization, the (num, phase, source) upsert key, the per-model split, the cost
views, and the backfill parsers for `pro …` segments and prompt references."""
import json
import sqlite3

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


def test_cost_amortizes_claude_by_weekly_quota_and_counts_deepseek_dollars(master, root, cli):
    master([rec(1)], runs=[row(route="deepseek", usd_api=0.5, duration_s=3600),
                           row(phase="orchestration", route="main", pro_wk_pct=10.0, source="m")])
    (cost,) = json.loads(cli("cost", 1, "--json")[1])
    assert cost["usd_amortized"] == pytest.approx(0.5 + 0.10 * 20.0 / 4.345)
    cli("rate", "set", "pro_usd_per_month", "100")
    (cost,) = json.loads(cli("cost", 1, "--json")[1])
    assert cost["usd_amortized"] == pytest.approx(0.5 + 0.10 * 100.0 / 4.345)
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


# ---- backfill parsers

def test_parse_segments_splits_run_and_after_and_never_subtracts_a_reset_window():
    text = ("x; pro 5h 10→15% wk 3→4% (run 5h 10→13% wk 3→4%, after 5h 13→15% wk 4→4%) [mark 2026-01-01T10:00]; "
            "pro 5h window reset during run wk 1→2%")
    a, b = rm.parse_segments(text)
    assert (a["total"], a["run"], a["after"], a["mark"]) == ((5, 1), (3, 1), (2, 0), "2026-01-01T10:00")
    assert (b["total"], b["run"], b["mark"]) == ((None, 1), None, None)


def test_segment_runs_needs_a_mark_or_a_date():
    rows, why = rm.segment_runs({"num": 3, "date": None, "delivered": "pro 5h 1→2% wk 1→1%"})
    assert rows == [] and "no mark and no date" in why
    rows, _ = rm.segment_runs({"num": 3, "date": "2026-01-02", "delivered": "pro 5h 1→2% wk 1→1%"})
    assert [(r["phase"], r["started_at"], r["source"]) for r in rows] == [("run", "2026-01-02T00:00:00Z",
                                                                          "backfill:segment:#1")]


def test_referenced_items_only_names_known_items():
    assert rm.referenced_items("item 12, #13 and roadmap 99; 14", {12, 13, 14}) == [12, 13]
