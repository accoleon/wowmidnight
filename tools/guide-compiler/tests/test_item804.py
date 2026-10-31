#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 804 offline tests: a target-less `use` row takes its `npc_id` from the item spell's conditions.

Run: `uv run --script tools/guide-compiler/tests/test_item804.py`. No DB, no model call (the world-DB
lookups are stubbed); the DB2 test reads data/dbc/enUS and is skipped without it.
"""

import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

DBC = os.path.join(HERE, "..", "..", "..", "data", "dbc", "enUS")


def _use(item, npc=None):
    return {"source": "zygor", "guide": "G", "order": item, "action": "use", "item_id": item, "npc_id": npc}


def test_use_pass(monkeypatch):
    # 57954 Harvest Watcher Heart -> 79436 -> 42381 (conditions ST13 group 2, type 31, unit);
    # 1 -> two spells naming two units; 2 -> a spell with no conditions; 3 -> no on-use spell.
    item_spells = {57954: [79436], 1: [10, 11], 2: [20]}
    units = {79436: {42381}, 10: {100}, 11: {101}}
    monkeypatch.setattr(cg, "load_item_use_spells", lambda dbc, items: {i: item_spells[i] for i in items if i in item_spells})
    monkeypatch.setattr(cg, "load_spell_target_units", lambda db, spells: {s: units[s] for s in spells if s in units})
    monkeypatch.setattr(cg, "load_creature_entry_names", lambda db, es: {42381: "Overloaded Harvest Golem"})
    recs = [_use(57954), _use(1), _use(2), _use(3), _use(57954, npc=7),
            {"source": "zygor", "guide": "G", "order": 9, "action": "talk", "item_id": None, "npc_id": None}]
    counts = cg.resolve_use_targets(recs, "db", "dbc")
    assert counts == {"conditions": 1, "conditions_ambiguous": 1, "no_conditions": 2}
    assert [(r["npc_id"], r.get("npc_name"), r.get("use_bound")) for r in recs] == [
        (42381, "Overloaded Harvest Golem", "conditions"),
        (None, None, "conditions_ambiguous"),          # left to the engine's nearest-of-entries fallback
        (None, None, "no_conditions"),
        (None, None, "no_conditions"),
        (7, None, None),                               # a row that names its creature keeps it
        (None, None, None),                            # only use rows
    ]


def test_use_pass_lookup_failure(monkeypatch):
    monkeypatch.setattr(cg, "load_item_use_spells", lambda dbc, items: {57954: [79436]})
    monkeypatch.setattr(cg, "load_spell_target_units", lambda db, spells: None)
    rec = _use(57954)
    assert cg.resolve_use_targets([rec], "db", "dbc") is None
    assert rec["npc_id"] is None


@pytest.mark.skipif(not os.path.isdir(DBC), reason="no data/dbc/enUS")
def test_item_use_spells_from_db2():
    # Oracle: `wowdb2 item 57954` -> ItemEffect 12174, SpellID 79436, TriggerType 0.
    assert cg.load_item_use_spells(DBC, {57954}) == {57954: [79436]}


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", *sys.argv[1:]]))
