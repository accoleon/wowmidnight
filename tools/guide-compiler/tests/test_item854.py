#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Offline tests: a Zygor `click <name>##<id>` id that is a displayId resolves to the object that shows it.

Run: `uv run --script tools/guide-compiler/tests/test_item854.py`. No DB: the gameobject index is built here.
"""

import importlib.util
import os
import sys
from collections import defaultdict

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)


def _index(rows):
    """rows: (entry, displayId, spawned, name) as the world DB returns them."""
    ids, names, entry_name, by_display, spawned = set(), defaultdict(set), {}, defaultdict(set), set()
    for entry, display, live, name in rows:
        ids.add(entry)
        names[name].add(entry)
        entry_name[entry] = name
        by_display[display].add(entry)
        if live:
            spawned.add(entry)
    return ids, names, entry_name, by_display, spawned


INDEX = _index([
    (323, 48, False, "Arcanite Lode"),
    (195074, 323, True, "Melithar's Stolen Bags"),
    (204828, 4154, True, "Kurzen Cage"),
    (230527, 999, True, "Tree Marking"),
    (240348, 1000, True, "Shrine to Terokk"),
    (500, 77, False, "Twin Crate"),
    (501, 77, True, "Twin Crate"),
    (502, 77, True, "Twin Crate"),
    (600, 88, True, "Unique Bell"),
])


@pytest.mark.parametrize("name,raw,want", [
    # the id collides with an unrelated entry: the displayId wins (the quest 28715 click)
    ("Melithar's Stolen Bag", 323, (195074, "display")),
    # the id is no entry at all, only a displayId
    ("Kurzen Cage", 4154, (204828, "display")),
    # an entry carrying the line's name stays the entry
    ("Tree Marking", 230527, (230527, "id")),
    # an entry under a reworded name, with no display match, keeps the old meaning
    ("Shrine of Terokk", 240348, (240348, "id")),
    # several same-named display matches: the lowest spawned one
    ("Twin Crate", 77, (501, "display")),
    # unique name, stale id
    ("Unique Bell", 12345, (600, "name")),
    # nothing matches
    ("Nothing Here", 12345, (None, "unknown")),
    # no id at all
    ("Kurzen Cage", None, (None, "unknown")),
])
def test_resolve(name, raw, want):
    assert cg.resolve_click_object(INDEX, name, raw) == want


def test_spawned_display_match_preferred():
    index = _index([(700, 55, False, "Old Sack"), (701, 55, True, "Old Sack")])
    assert cg.resolve_click_object(index, "Old Sacks", 55) == (701, "display")


def test_no_world_db_carries_id():
    assert cg.resolve_click_object(None, "Melithar's Stolen Bag", 323) == (323, "unchecked")


@pytest.mark.parametrize("a,b", [
    ("Melithar's Stolen Bag", "Melithar's Stolen Bags"),
    ("the Mailbox", "Mailbox"),
    ("KURZEN cage", "Kurzen Cage"),
])
def test_name_key(a, b):
    assert cg._object_name_key(a) == cg._object_name_key(b)


MELITHAR = """step
click Melithar's Stolen Bag##323+
|tip They look like tan leather sacks on the ground around this area.
collect 5 Melithar's Stolen Bags##46700 |q 28715/1 |goto Shadowglen/0 36.9,78.2
"""

LEVER = """step
click Old Lever##600
Pull the Lever |q 28800/1 |goto Shadowglen/0 40.0,70.0
"""


def _rows(body, chest_loot):
    from collections import Counter
    stats = Counter()
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, body, INDEX, stats, None, chest_loot)
    return [r for r in recs if r["action"] in ("click", "collect")], stats


def test_chest_click_feeding_collect_is_unbound():
    rows, stats = _rows(MELITHAR, {195074: {46700}})
    click, collect = rows
    assert (click["gameobject_id"], click["quest_id"], click["objective_index"]) == (195074, 28715, 1)
    assert not click.get("bound")
    assert (collect["item_id"], collect["quest_id"]) == (46700, 28715)
    assert stats["click_chest_unbound"] == 1


def test_chest_click_stays_bound_when_loot_lacks_item():
    rows, stats = _rows(MELITHAR, {195074: {9999}})
    assert rows[0].get("bound")
    assert stats["click_chest_unbound"] == 0


def test_chest_click_stays_bound_without_chest_index():
    rows, _ = _rows(MELITHAR, None)
    assert rows[0].get("bound")


def test_non_collect_block_click_stays_bound():
    rows, _ = _rows(LEVER, {600: {46700}})
    assert rows[0].get("bound") and rows[0]["quest_id"] == 28800


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
