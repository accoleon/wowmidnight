#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Offline tests of the whole-table reads and the indexes: each answers what a query or a scan per row answers.

Run: `uv run --script tools/guide-compiler/tests/test_item1950.py`. No DB, no client, no model call.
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


@pytest.fixture
def db(monkeypatch):
    """`_db_rows` answered from `{table word: rows}`; `calls` lists the queries, an absent table fails."""
    tables, calls = {}, []

    def fake(_cmd, sql, width):
        calls.append(sql)
        for word, rows in tables.items():
            if word in sql:
                assert all(len(r) == width for r in rows)
                return [list(r) for r in rows]
        return None
    monkeypatch.setattr(cg, "_db_rows", fake)
    monkeypatch.setattr(cg, "_TABLE_READS", {})
    return tables, calls


def test_creature_names_read_once_and_only_the_wanted_names(db):
    tables, calls = db
    tables["LOWER(name)"] = [("7", "hogger"), ("9", "hogger"), ("8", "gamon"), ("x", "bad row")]
    assert cg.load_creature_names("db", ["hogger", "nobody"]) == {"hogger": {7, 9}}
    got = cg.load_creature_names("db", ["gamon"])
    assert got == {"gamon": {8}} and len(calls) == 1
    got["gamon"].add(1)                                  # a caller's edit does not reach the next answer
    assert cg.load_creature_names("db", ["gamon"]) == {"gamon": {8}}
    assert cg.load_creature_names("db", []) == {}


def test_a_failed_read_is_none_and_is_tried_again(db):
    tables, calls = db
    assert cg.load_creature_names("db", ["hogger"]) is None
    assert cg.load_encounter_flags("db", {7}) is None
    tables["LOWER(name)"] = [("7", "hogger")]
    assert cg.load_creature_names("db", ["hogger"]) == {"hogger": {7}}
    assert len(calls) == 3


def test_encounter_flags_of_the_asked_entries(db):
    tables, calls = db
    tables["creature_template_difficulty"] = [("1", "boss_one", "0"), ("2", "", "55"), ("3", "", "0")]
    assert cg.load_encounter_flags("db", {1, 2, 9}) == {1: ("boss_one", False), 2: ("", True)}
    assert cg.load_encounter_flags("db", {3}) == {3: ("", False)} and len(calls) == 1


def test_event_data_reads_each_table_once(db):
    tables, calls = db
    tables["FROM smart_scripts"] = [
        ("5", "0", "0", "62", "0", "80", "500", "NULL", "0", "0", "0", "0"),
        ("5", "0", "1", "19", "0", "11", "77", "2", "3", "4", "5", "6"),
        ("5", "9", "0", "0", "1500", "1", "0", "0", "0", "0", "0", "0")]
    tables["FROM gameobject_template"] = [("20", "go_lever")]
    tables["FROM creature_template"] = [("5", "2", "0", "6", "0", "NULL", "Five"), ("6", "0", "3", "0", "0", "npc_six", "Six")]
    tables["SELECT DISTINCT id FROM creature"] = [("6",)]
    data = cg.EventData("db", "/nonexistent", "/nonexistent")
    assert data.smart(5, 0) == [(0, 62, 0, 80, 500, 0), (1, 19, 0, 11, 77, 2)]
    assert data.smart(5, 9) == [(0, 0, 1500, 1, 0, 0)] and data.smart(6, 0) == []
    assert data.smart_fetch(5, 0) == [(80, 500, 0, 0, 0, 0, 0), (11, 77, 2, 3, 4, 5, 6)]
    assert data.go_script(20) == "go_lever" and data.go_script(21) == ""
    assert data.creatures([6, 5, 99]) == {
        5: {"flags": 2, "vehicle": 0, "kc": {6}, "name": "Five", "script": "", "spawned": False},
        6: {"flags": 0, "vehicle": 3, "kc": set(), "name": "Six", "script": "npc_six", "spawned": True}}
    assert data.creature_script(6) == "npc_six" and data.creature_script(99) is None
    assert len(calls) == 4 and not data.failed


def test_a_failed_event_query_is_recorded(db):
    data = cg.EventData("db", "/nonexistent", "/nonexistent")
    assert data.smart(5, 0) == [] and data.failed


def test_credit_spells_equal_the_scan_in_value_and_order():
    data = cg.EventData("db", "/nonexistent", "/nonexistent")
    table = {spell: [(eff, 0, misc, 0)] for spell, eff, misc in
             ((900000, 90, 5), (33, 16, 70), (65569, 134, 5), (1, 28, 5), (32801, 90, 5), (97, 134, 6))}
    table[33].append((90, 0, 5, 0))                      # both a kill credit and the quest's completion
    data._tmpl["_spells"] = table

    def scan(quest, objective):
        out = set()
        for spell, effs in table.items():
            for eff, _aura, misc, _trig in effs:
                if (eff in (90, 134) and objective and misc == objective) or (eff == 16 and misc == quest):
                    out.add(spell)
        return out
    for quest, objective in ((70, 5), (70, 0), (1, 6), (70, None), (2, 3)):
        assert list(data.credit_spells(quest, objective)) == list(scan(quest, objective))


def test_bind_click_row_returns_the_covered_rows_of_its_own_step():
    def row(order, **kw):
        return dict({"guide": "G", "order": order, "raw": "x", "coords": {"x": 1}}, **kw)
    click = row(3, action="click", gameobject_id=20)
    q, text, keeps, other_step = (row(3, _pend_dropq=True), row(3, _pend_droptext=True),
                                  row(3, _pend_droptext=True, item_id=4), row(4, _pend_dropq=True))
    records = [q, click, text, keeps, other_step]
    steps = cg.click_step_rows(records, [click])
    bind = {"pairs": [(100, 2)], "counts": {(100, 2): 5}, "conditions": [], "coords": None}
    gone = cg.bind_click_row(click, bind, steps)
    assert [id(x) for x in gone] == [id(q), id(text)]
    assert (click["quest_id"], click["objective_index"], click["bound"]) == (100, 2, True)
    assert click["count_goals"] == [(100, 2, 5)] and len(records) == 5


def test_vehicle_ability_takes_the_ride_of_its_own_guide_copy():
    class Data:
        def spell_ids(self, name):
            return {11}

        def vehicle_spells(self, entries=None, spells=None):
            return [(500, 2, 11), (600, 4, 11)]

    def row(faction, raw, order, **kw):
        return dict({"source": "zygor", "guide": "G", "faction": faction, "raw": raw, "order": order}, **kw)
    use = row("Horde", "Use the", 2, action="use", ability_name="Whirl")
    records = [row("Horde", "clicknpc Horse##500", 1), row("Alliance", "clicknpc Mare##600", 1), use,
               row("Horde", "clicknpc Late##600", 3)]
    counts = cg.resolve_vehicle_ability_rows(records, Data())
    assert (use["spell_id"], use["pet_action"], dict(counts)) == (11, 3, {"clicked": 1})


def test_a_db2_table_is_opened_once(monkeypatch):
    opened = []
    fake = type(sys)("wowdb2")
    fake.open_table = lambda name, directory: opened.append((name, directory)) or object()
    monkeypatch.setitem(sys.modules, "wowdb2", fake)
    monkeypatch.setattr(cg, "_DBC_TABLES", {})
    assert cg.dbc_table("Item", "/a") is cg.dbc_table("Item", "/a")
    assert cg.dbc_table("Item", "/b") is not cg.dbc_table("Item", "/a")
    assert opened == [("Item", "/a"), ("Item", "/b")]


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__), "-q", *sys.argv[1:]]))
