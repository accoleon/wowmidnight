#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1317 offline tests: an id-less `click <name>` that several objects carry and that resolves by its nearest
spawn takes the block's `|q Q/N` binding, as a click with a known object does.

Run: `uv run --script tools/guide-compiler/tests/test_item1317.py`. Fixtures only: no DB, no client, no model call.
"""

import importlib.util
import os
import sys
from collections import Counter, defaultdict

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

GUIDE = {"source": "zygor", "guide": "Leveling Guides\\G\\One"}
GAMEOBJECTS = {379137: "Protodragon Rib Cage", 379138: "Protodragon Rib Cage"}

BLOCK = """step
click Protodragon Rib Cage
Rescue Professor Cogcatcher |q 70122/1 |goto The Waking Shores/0 83.55,33.60
|only if Alliance
"""
BOUND_BY_ID = BLOCK.replace("Rib Cage\n", "Rib Cage##379137\n")


def go_index():
    names = defaultdict(set)
    for entry, name in GAMEOBJECTS.items():
        names[name].add(entry)
    return set(GAMEOBJECTS), names, dict(GAMEOBJECTS), {}, set(GAMEOBJECTS)


@pytest.fixture(autouse=True)
def fresh_state():
    for c in (cg.CLICK_NEAREST, cg.CLICK_NAME_AMBIGUOUS):
        c.clear()


def parse(body):
    return cg.parse_zygor_steps(GUIDE, body, go_index(), Counter())


def locate(records, uimap_index, librover, overrides):
    for r in records:
        if r.get("coords"):
            r.update({"map_id": 2022, "world_x": r["coords"]["x"], "world_y": r["coords"]["y"], "loc_source": "zone"})
    return Counter(), Counter(), set()


def resolve(monkeypatch, recs, spawns):
    monkeypatch.setattr(cg, "locate_records", locate)
    monkeypatch.setattr(cg, "world_points", lambda db, kind, entries: spawns)
    return cg.resolve_click_name_spawns(recs, {}, {}, [], "fake-db")


def near(recs, entry):
    pt = next(r["_click_pending"]["point"] for r in recs if "_click_pending" in r)
    return {entry: [(2022, pt["x"] + 1.0, pt["y"])]}


def complete(rec):
    return [(c["kind"], c["arg1"], c["arg2"], c["op"], c["raw"]) for c in rec["conditions"] if c["role"] == "complete"]


def test_resolved_click_takes_the_blocks_binding(monkeypatch):
    recs = parse(BLOCK)
    assert any("_click_pending" in r for r in recs)
    counts = resolve(monkeypatch, recs, near(recs, 379137))
    assert counts["resolved"] == 1 and counts["bound"] == 1
    assert len(recs) == 1                                       # the verbless `|q` objective row is dropped
    row = recs[0]
    assert (row["action"], row["gameobject_id"], row["quest_id"], row["objective_index"]) == ("click", 379137, 70122, 1)
    assert row["bound"] is True
    assert complete(row) == complete(parse(BOUND_BY_ID)[0]) and complete(row)
    assert row["coords"] is not None


def test_matches_the_row_a_click_with_its_id_compiles_to(monkeypatch):
    recs = parse(BLOCK)
    resolve(monkeypatch, recs, near(recs, 379137))
    ref = parse(BOUND_BY_ID)
    assert len(ref) == 1
    for key in ("action", "gameobject_id", "quest_id", "objective_index", "bound", "conditions", "count_goals"):
        assert recs[0].get(key) == ref[0].get(key), key
    assert recs[0]["coords"]["x"] == ref[0]["coords"]["x"]


def test_unresolved_click_keeps_both_rows_unbound(monkeypatch):
    recs = parse(BLOCK)
    counts = resolve(monkeypatch, recs, {})
    assert counts["unresolved"] == 1 and not counts["bound"]
    assert [r["action"] for r in recs] == ["objective"]         # as before: the target-less objective row
    assert recs[0]["quest_id"] == 70122 and not recs[0].get("bound")


def test_a_row_with_a_known_object_is_unchanged():
    recs = parse(BOUND_BY_ID)
    assert [(r["action"], r["bound"]) for r in recs] == [("click", True)]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"] + sys.argv[1:]))
