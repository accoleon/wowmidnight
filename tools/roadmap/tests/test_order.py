"""`list` order (`dependency_order`) and the row filter (`select_records`).

The order is a function of each item's waits-on and lifecycle: region first; inside a region every item comes
after everything it waits on, whatever that item's lifecycle; a verifying item that waits on something also
comes after every other item (at its priority or better) that waits on that same thing, directly or not -
except the items that wait on the verifying item itself. Priority, then num, break ties."""
from types import SimpleNamespace

import pytest
from hypothesis import given, settings, strategies as st

from conftest import rec, rm

LIFECYCLE_ST = st.sampled_from(["open", "in-progress", "delivered", "verifying", "deferred", "verified"])


@st.composite
def graphs(draw):
    """1..12 items whose dependencies point only at lower numbers (so the graph is acyclic, as `check` keeps it)."""
    n = draw(st.integers(1, 12))
    out = []
    for num in range(1, n + 1):
        deps = draw(st.lists(st.integers(1, num - 1), unique=True, max_size=3)) if num > 1 else []
        out.append(rec(num, draw(LIFECYCLE_ST), priority=draw(st.integers(1, 5)), depends_on=deps))
    return rm.annotate(out)


def positions(recs):
    return {r["num"]: i for i, r in enumerate(rm.dependency_order(recs))}


def upstream(recs, n):
    """Every item in n's region that waits on n, directly or not (a chain through another region orders nothing)."""
    region = rm.region_of(next(r for r in recs if r["num"] == n))
    seen, stack = set(), [n]
    while stack:
        m = stack.pop()
        for r in recs:
            if m in r["depends_on"] and r["num"] not in seen and rm.region_of(r) == region:
                seen.add(r["num"])
                stack.append(r["num"])
    return seen


@settings(max_examples=400)
@given(graphs())
def test_every_item_lists_once(recs):
    out = rm.dependency_order(recs)
    assert sorted(r["num"] for r in out) == [r["num"] for r in recs]


@settings(max_examples=400)
@given(graphs())
def test_regions_come_in_order(recs):
    regions = [rm.REGION_ORDER[rm.region_of(r)] for r in rm.dependency_order(recs)]
    assert regions == sorted(regions)


@settings(max_examples=400)
@given(graphs())
def test_an_item_lists_after_everything_it_waits_on_in_its_region(recs):
    pos, by = positions(recs), {r["num"]: r for r in recs}
    for r in recs:
        for d in r["depends_on"]:
            if rm.region_of(by[d]) == rm.region_of(r):
                assert pos[d] < pos[r["num"]], (r["num"], d)


@settings(max_examples=400)
@given(graphs())
def test_a_waiting_verifying_item_lists_after_the_chain_of_what_it_waits_on(recs):
    pos, by = positions(recs), {r["num"]: r for r in recs}
    group = {n for n, r in by.items() if rm.region_of(r) == "open"}
    gated = {r["num"] for r in recs if r["lifecycle"] == "verifying" and any(d in group for d in r["depends_on"])}
    held = set().union(*(upstream(recs, g) for g in gated))
    for v in gated:
        for d in (d for d in by[v]["depends_on"] if d in group):
            for m in upstream(recs, d) - gated - held:
                if by[m]["priority"] <= by[v]["priority"]:
                    assert pos[m] < pos[v], (v, m)


def test_an_umbrella_lists_after_the_verifying_item_it_waits_on():
    # 500 waits on 511 (verifying, nothing left but its check): 511 first, read reversed it sits next to the prompt
    recs = rm.annotate([rec(500, priority=2, depends_on=[511]), rec(511, "verifying", priority=2),
                        rec(496, priority=2, depends_on=[500])])
    assert [r["num"] for r in rm.dependency_order(recs)] == [511, 500, 496]


def test_a_stuck_verifying_item_lists_after_the_open_work_it_waits_for():
    # 684 (verifying) waits on 692; umbrella 678 waits on 692's chain too -> 692, 678, then 684
    recs = rm.annotate([rec(684, "verifying", priority=1, depends_on=[692]), rec(692, priority=1),
                        rec(678, priority=1, depends_on=[692])])
    assert [r["num"] for r in rm.dependency_order(recs)] == [692, 678, 684]


def test_two_waiting_verifying_items_never_order_each_others_waiters_into_a_cycle():
    # 2 and 6 verifying on 1; 12 waits on 2, 8 waits on 6: neither pulls the other's waiter in
    recs = rm.annotate([rec(1, priority=1), rec(2, "verifying", priority=2, depends_on=[1]),
                        rec(6, "verifying", priority=1, depends_on=[1]), rec(8, priority=1, depends_on=[6]),
                        rec(12, priority=1, depends_on=[1, 2])])
    pos = positions(recs)
    assert pos[1] < pos[2] < pos[12] and pos[1] < pos[6] < pos[8]


def test_a_dependency_outranks_priority():
    recs = rm.annotate([rec(10, priority=2, depends_on=[11]), rec(11, priority=2), rec(21, priority=1, depends_on=[10])])
    assert [r["num"] for r in rm.dependency_order(recs)] == [11, 10, 21]


def test_ready_items_tie_on_priority_then_num():
    recs = rm.annotate([rec(3, priority=2), rec(1, priority=3), rec(2, priority=2)])
    assert [r["num"] for r in rm.dependency_order(recs)] == [2, 3, 1]


def test_the_done_region_is_by_num_alone():
    recs = rm.annotate([rec(9, "verified", priority=1), rec(4, "closed", priority=5)])
    assert [r["num"] for r in rm.dependency_order(recs)] == [4, 9]


# ---- select_records

def args(**kw):
    return SimpleNamespace(**{"status": None, "all": False, "part": None, "limit": None, **kw})


RECS = [rec(1), rec(2, "in-progress"), rec(3, "parked"), rec(4, "deferred"), rec(5, "delivered"),
        rec(6, "verified")]


def selected(**kw):
    return [r["num"] for r in rm.select_records(rm.annotate([dict(r) for r in RECS]), args(**kw))]


def test_the_default_list_is_the_work_plus_delivered_and_verifying():
    assert selected() == [1, 2, 5]


def test_all_adds_parked_and_deferred_but_never_done():
    assert selected(all=True) == [1, 2, 3, 5, 4]


def test_status_filters_by_lifecycle():
    assert selected(status="parked,verified") == [3, 6]
    assert selected(status="promoting") == []
    with pytest.raises(rm.UsageError, match="unknown lifecycle 'nope'"):
        selected(status="nope")


def test_part_and_limit():
    assert selected(all=True, part="deferred") == [4]
    assert selected(limit=1) == [1]
    assert selected(limit=0) == []
    with pytest.raises(rm.UsageError):
        selected(limit=-1)
