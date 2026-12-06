"""Pure record logic: regions, parsing, cells, annotation, `check` findings, pointers, addressing, JSONL."""
import json

import pytest
from hypothesis import given, strategies as st

from conftest import rec, rm


@pytest.mark.parametrize("lifecycle", rm.LIFECYCLES)
def test_region_of_follows_the_lifecycle(lifecycle):
    want = ("deferred" if lifecycle == "deferred" else "open" if lifecycle in rm.OPEN_LIFECYCLES else "done")
    assert rm.region_of({"lifecycle": lifecycle}) == want


def test_delivered_and_verifying_stay_open_until_settled():
    assert rm.region_of({"lifecycle": "delivered"}) == "open"
    assert rm.region_of({"lifecycle": "verifying"}) == "open"
    assert {rm.region_of({"lifecycle": lc}) for lc in rm.SETTLED_LIFECYCLES} == {"done"}


@pytest.mark.parametrize("spec,want", [("12,40", [12, 40]), ("#12 #40", [12, 40]), ("12, 12,7", [12, 7]),
                                       ("", []), (None, [])])
def test_parse_nums(spec, want):
    assert rm.parse_nums(spec, "--x") == want


@pytest.mark.parametrize("spec", ["abc", "0", "12,x", "-3"])
def test_parse_nums_refuses_a_non_number(spec):
    with pytest.raises(rm.UsageError, match="--x"):
        rm.parse_nums(spec, "--x")


def test_annotate_waits_on_every_unsettled_or_missing_dependency():
    recs = rm.annotate([rec(1, "verified"), rec(2, "delivered"), rec(3, "closed"), rec(4, depends_on=[1, 2, 3, 99])])
    four = recs[3]
    assert four["_waits"] == [2, 99]   # delivered still waits; a missing item never settles
    assert [r["_blocks"] for r in recs[:3]] == [[4], [4], [4]]
    assert four["id"] == "4"


@pytest.mark.parametrize("text,want", [("Two / Forty", "two-forty"), ("a (b)", "a-b"), ("  ", "item"),
                                       ("x/y", "x-y")])
def test_slugify(text, want):
    assert rm.slugify(text) == want


def test_parse_columns():
    assert rm.parse_columns("", ("id",)) == ["id"]
    assert rm.parse_columns("all", ("id", "what")) == ["id", "what"]
    assert rm.parse_columns("#,P,ptr,#", ()) == ["id", "priority", "L"]
    with pytest.raises(rm.UsageError, match="unknown field 'nope'"):
        rm.parse_columns("nope", ())


def test_cell_text_caps_and_fills():
    r = rm.annotate([rec(1, what="first thing", depends_on=[])])[0]
    assert rm.cell_text(r, "what", 3) == "fir…"
    assert rm.cell_text(r, "what", 0) == "first thing"
    assert rm.cell_text(r, "delivered", 0) == "—"
    assert rm.cell_text(dict(r, depends_on=[2, 3]), "depends_on", 0) == "#2, #3"


def test_a_stored_pipe_is_escaped_in_a_table_row_only():
    r = rm.annotate([rec(1, what="a|b")])[0]
    row = rm.table_lines([r], ["id", "what"], 0)[2]
    assert row == "| 1 | a\\|b |"
    assert rm.escape_cell("x\ny|") == "x y\\|"


def test_resolve_width():
    ns = type("A", (), {})
    a = ns(); a.full, a.width = False, None
    assert rm.resolve_width(a) == rm.DEFAULT_WIDTH
    a.full = True
    assert rm.resolve_width(a) == 0
    a.full, a.width = False, -1
    with pytest.raises(rm.UsageError):
        rm.resolve_width(a)


def test_waits_cell_is_empty_for_a_done_item():
    r = rm.annotate([rec(1, "verified", depends_on=[2]), rec(2)])[0]
    assert r["_waits"] == [2] and rm.waits_cell(r) == ""


# ---- check_records

def findings(records, archives=None):
    return rm.check_records(rm.annotate([dict(r) for r in records]), archives)[0]


def test_a_clean_set_has_no_findings():
    assert findings([rec(1), rec(2, "delivered"), rec(3, "closed", depends_on=[1])]) == []


@pytest.mark.parametrize("bad,expect", [
    (rec(1, lifecycle="nope"), "lifecycle 'nope'"),
    (rec(1, priority=9), "priority 9 not in 1..5"),
    (rec(1, depends_on=[1]), "depends on itself"),
    (rec(1, depends_on=[99]), "depends on #99, which does not exist"),
    (rec(1, pointer="X3"), "must be L<digits>, D<digits> or —"),
    (rec(1, what="a\nb"), "contains a newline"),
    (rec(1, "delivered", delivered=""), "requires a delivered excerpt"),
    (rec(1, "verified", date="Jan 1"), "is not YYYY-MM-DD"),
    (rec(1, what=""), "requires `what`"),
    ({"num": 0, "lifecycle": "open", "what": "x"}, "num must be a positive integer"),
])
def test_check_findings(bad, expect):
    assert any(expect in f for f in findings([bad])), findings([bad])


def test_check_aliases_are_unique_and_never_a_number():
    assert any("is another item's number" in f for f in findings([rec(1, aliases="2"), rec(2)]))
    assert any("is also an alias of 1" in f for f in findings([rec(1, aliases="old"), rec(2, aliases="old")]))


def test_a_terminal_item_without_a_date_is_a_warning_not_a_finding():
    f, w = rm.check_records(rm.annotate([rec(1, "verified", date=None)]))
    assert f == [] and "with no date" in w[0]


def test_dependency_cycles_are_findings_once_each():
    recs = [rec(1, depends_on=[2]), rec(2, depends_on=[3]), rec(3, depends_on=[1]), rec(4, depends_on=[1])]
    assert rm.dependency_cycles(recs) == [[1, 2, 3, 1]]
    assert findings(recs) == ["dependency cycle: #1 -> #2 -> #3 -> #1"]


# ---- pointers

ARCHIVES = {"D": ("done.md", ["prose", "| 12 | twelve |", "see `17` here"])}


def test_pointer_resolves_to_the_items_own_row_or_a_backticked_number():
    assert findings([rec(12, pointer="D2")], ARCHIVES) == []
    assert findings([rec(17, pointer="D3")], ARCHIVES) == []


def test_pointer_findings():
    assert any("does not name the item" in f for f in findings([rec(13, pointer="D2")], ARCHIVES))
    assert any("past the end of done.md (3 lines)" in f for f in findings([rec(12, pointer="D9")], ARCHIVES))
    assert findings([rec(12, pointer="L999")], ARCHIVES) == []   # no L archive present: shape only


def test_pointer_numbers_include_legacy_aliases_but_not_slug_suffixes():
    assert rm.pointer_numbers({"num": 5, "aliases": "2 / 40, 49-2, x (2026-01-01)"}) == {5, 2, 40, 49}
    assert rm.pointer_names("| 2 / 40 | old row |", {40})
    assert rm.pointer_target("L190") == rm.ARCHIVE_REL["L"] and rm.pointer_target("—") is None


# ---- addressing

def test_match_records_by_number_hash_or_alias():
    recs = [rec(20, aliases="twenty-old,20 (authoring)"), rec(21)]
    assert [r["num"] for r in rm.match_records(recs, "#21")] == [21]
    assert [r["num"] for r in rm.match_records(recs, "twenty-old")] == [20]
    assert [r["num"] for r in rm.match_records(recs, "20 (authoring)")] == [20]
    assert [r["num"] for r in rm.match_records(recs, "Twenty Old")] == [20]   # slug match
    assert rm.match_records(recs, "nothing") == []


# ---- JSONL

records_st = st.lists(st.integers(1, 500), unique=True, min_size=1, max_size=8).map(
    lambda nums: [rec(n, what=f"w{n}") for n in nums])


@given(records_st)
def test_jsonl_round_trips_and_is_sorted_by_num(records):
    text = rm.jsonl_text([dict(r) for r in records])
    back = rm.parse_jsonl(text)
    assert [r["num"] for r in back] == sorted(r["num"] for r in records)
    assert rm.jsonl_text(back) == text
    assert list(json.loads(text.splitlines()[0])) == list(rm.FIELDS)


def test_parse_stream_reads_every_kind():
    lines = [json.dumps(rec(1)),
             json.dumps({"kind": "rate", "key": "k", "value": 1.5, "note": ""}),
             json.dumps({"kind": "brief", "num": 1, "rev": 1, "created_at": "t", "source": "main", "body": "b"}),
             json.dumps({"kind": "vplan", "num": 1, "rev": 1, "verdict": "auto", "created_at": "t", "source": "",
                         "body": "b"}),
             json.dumps({"kind": "acceptance", "num": 1, "at": "t", "acceptance": "pass", "source": "hook"})]
    records, runs, rates, briefs, dispatch, vplans, vruns, accepts, notes = rm.parse_stream("\n".join(lines))
    assert [len(x) for x in (records, runs, rates, briefs, dispatch, vplans, vruns, accepts, notes)] == [1, 0, 1, 1, 0, 1, 0, 1, 0]


@pytest.mark.parametrize("line,expect", [
    ("{", "not JSON"), ("[1]", "not a JSON object"), ('{"num": 1, "rank": 3}', "unknown field(s) rank"),
    ('{"kind": "nope"}', "unknown record kind"), ('{"kind": "rate", "key": "k"}', "a rate line is"),
    ('{"kind": "vplan", "num": 1, "rev": 1, "verdict": "maybe", "created_at": "", "source": "", "body": ""}',
     "verdict 'maybe'"),
])
def test_parse_stream_refuses(line, expect):
    with pytest.raises(rm.UsageError, match=expect.replace("(", r"\(").replace(")", r"\)")):
        rm.parse_stream(line)


def test_a_pre_schema_5_line_maps_delivered_plus_verified_yes_to_verified():
    a = dict(rec(1, "delivered"), verified="yes")
    b = dict(rec(2, "delivered"), verified="no")
    got = {r["num"]: r["lifecycle"] for r in rm.parse_jsonl(json.dumps(a) + "\n" + json.dumps(b))}
    assert got == {1: "verified", 2: "delivered"}


def test_canonical_records_defaults_every_field():
    out = rm.canonical_records([{"num": 2, "lifecycle": "open"}, {"num": 1, "lifecycle": "open"}])
    assert [r["num"] for r in out] == [1, 2]
    assert out[0]["priority"] == 3 and out[0]["depends_on"] == [] and out[0]["what"] == "" and out[0]["date"] is None


@pytest.mark.parametrize("nums,want", [([], ""), ([7], "#7"), ([558, 555, 556, 557], "#555–558"),
                                       ([555, 556, 600], "#555–556, #600"), ([3, 5], "#3, #5")])
def test_num_runs_folds_consecutive_items_into_a_range(nums, want):
    assert rm.num_runs(nums) == want
