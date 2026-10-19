"""`list` order (LIST_ORDER_SQL via `dependency_order`) and the row filter (`select_records`).

Region first. Inside the open and deferred regions: `waiting` rows last; then chain priority (the best priority
of the item and of everything that waits on it, directly or not), depth (the longest waits-on path below it),
num. So every row lists after everything it waits on in its region - except that a waiter of a `waiting` item
lists before it. The done region is by num."""
import contextlib
import tempfile
from types import SimpleNamespace

import pytest
from hypothesis import given, settings, strategies as st

from conftest import rec, rm

LIFECYCLE_ST = st.sampled_from(["open", "in-progress", "delivered", "verifying", "deferred", "verified"])


@contextlib.contextmanager
def fixture_master(records):
    """A throwaway master holding `records` (built by `create_master`, so the triggers derive `waiting`)."""
    saved = rm._root, rm._explicit_root, rm._master_file
    with tempfile.TemporaryDirectory() as tree:
        rm._root, rm._explicit_root, rm._master_file = tree, True, None
        try:
            rm.create_master(tree, [dict(r) for r in records])
            yield tree
        finally:
            rm._root, rm._explicit_root, rm._master_file = saved


def listed(records):
    """-> the master's records in `list` order (lifecycles as the master stores them)."""
    with fixture_master(records) as tree:
        return rm.dependency_order(rm.load_master(tree))


def order(records):
    return [r["num"] for r in listed(records)]


@st.composite
def graphs(draw):
    """1..12 items whose dependencies point only at lower numbers (a DAG, as the master keeps it)."""
    n = draw(st.integers(1, 12))
    out = []
    for num in range(1, n + 1):
        deps = draw(st.lists(st.integers(1, num - 1), unique=True, max_size=3)) if num > 1 else []
        out.append(rec(num, draw(LIFECYCLE_ST), priority=draw(st.integers(1, 5)), depends_on=deps))
    return out


@settings(max_examples=300, deadline=None)
@given(graphs())
def test_every_row_once_regions_in_order_waiting_last(records):
    out = listed(records)
    assert sorted(r["num"] for r in out) == [r["num"] for r in records]
    keys = [(rm.REGION_ORDER[rm.region_of(r)], rm.region_of(r) != "done" and r["lifecycle"] == "waiting") for r in out]
    assert keys == sorted(keys)


@settings(max_examples=300, deadline=None)
@given(graphs())
def test_a_row_lists_after_what_it_waits_on_unless_that_is_waiting(records):
    out = listed(records)
    pos, by = {r["num"]: i for i, r in enumerate(out)}, {r["num"]: r for r in out}
    for r in out:
        for d in r["depends_on"]:
            if rm.region_of(by[d]) != rm.region_of(r) or rm.region_of(r) == "done":
                continue
            if by[d]["lifecycle"] == "waiting" and r["lifecycle"] != "waiting":
                assert pos[r["num"]] < pos[d], (r["num"], d)
            else:
                assert pos[d] < pos[r["num"]], (r["num"], d)


def test_an_umbrella_lists_after_the_verifying_item_it_waits_on():
    # 511 waits on nothing, so it is verifying, not waiting: 500 waits for it like for any item
    assert order([rec(500, priority=2, depends_on=[511]), rec(511, "verifying", priority=2),
                  rec(496, priority=2, depends_on=[500])]) == [511, 500, 496]


def test_a_verifying_item_with_an_open_dependency_is_waiting_and_lists_after_the_work():
    out = listed([rec(629, priority=1), rec(555, "verifying", priority=1, depends_on=[629]),
                  rec(556, priority=2, depends_on=[555]), rec(529, priority=1, depends_on=[555, 556])])
    assert [(r["num"], r["lifecycle"]) for r in out] == [(629, "open"), (556, "open"), (529, "open"),
                                                         (555, "waiting")]


def test_a_p1_chain_comes_before_ready_lower_priority_work():
    # 2 waits on 1; 2 is P1, 1 is P5: 1 carries its waiter's priority, so it comes before the ready P3 item 3
    assert order([rec(1, priority=5), rec(2, priority=1, depends_on=[1]), rec(3, priority=3)]) == [1, 2, 3]


def test_depth_then_num_break_a_chain_priority_tie():
    assert order([rec(3, priority=2), rec(1, priority=2, depends_on=[2]), rec(2, priority=2)]) == [2, 3, 1]


def test_the_done_region_is_by_num_alone():
    assert order([rec(9, "verified", priority=1), rec(4, "closed", priority=5)]) == [4, 9]


def test_a_dependency_in_another_region_orders_nothing():
    assert order([rec(1, priority=3, depends_on=[2]), rec(2, "deferred", priority=1), rec(3, priority=2)]) == [3, 1, 2]


# ---- select_records

def args(**kw):
    return SimpleNamespace(**{"status": None, "all": False, "part": None, "limit": None, **kw})


RECS = [rec(1), rec(2, "in-progress"), rec(3, "parked"), rec(4, "deferred"), rec(5, "delivered"),
        rec(6, "verified")]


def selected(**kw):
    with fixture_master(RECS) as tree:
        return [r["num"] for r in rm.select_records(rm.load_master(tree), args(**kw))]


def test_the_default_list_is_the_work_plus_delivered_verifying_and_waiting():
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
