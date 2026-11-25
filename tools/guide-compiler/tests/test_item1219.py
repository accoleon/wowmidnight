#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1219 offline tests: a dungeon `Zone/floor` resolves through LibRover's floor table (not UiMap id order),
and a kill row whose entry spawns only on another map moves to the same-named marked entry the instance spawns.

Run: `uv run --script tools/guide-compiler/tests/test_item1219.py`. Synthetic data, no DB, no client, no model call.
"""

import importlib.util
import os
import sys
from collections import Counter

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

MAP = 900
# UiMap 101 (lower id) is LibRover floor 2, 102 is floor 1: id order and Zygor's floor numbering differ.
FLOOR_A = (MAP, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 1000.0, 1000.0)
FLOOR_B = (MAP, 0.0, 0.0, 1.0, 1.0, 5000.0, 5000.0, 6000.0, 6000.0)
UIMAP = {
    "by_name": {"Test Den": [101, 102]},
    "by_map": {MAP: [101, 102]},
    "by_id": {101: FLOOR_A, 102: FLOOR_B},
    "by_uid_map": {(101, MAP): FLOOR_A, (102, MAP): FLOOR_B},
    "lfg_by_id": {},
    "lfg_by_name": {},
}
G = {"source": "zygor", "guide": "Dungeon Guides\\Test Den", "display_name": "Test Den", "ui_map": 101,
     "lfg_id": None, "faction": "Both", "level_min": 10, "level_max": 20}
BODY = """step
kill 1 Floor One Boss##9001 |goto Test Den/1 50.00,50.00
step
kill 1 Floor Two Boss##9002 |goto Test Den/2 50.00,50.00
"""


def compile_body(librover, overrides=(), uimap=UIMAP):
    stats = Counter()
    recs, _row = cg.parse_zygor_dungeon_steps(G, BODY, uimap, None, stats, librover, overrides)
    return {r["npc_id"]: r for r in recs if r.get("action") == "kill"}, stats


def test_librover_floor_order_beats_id_order():
    kills, stats = compile_body({"Test Den": {0: 101, 1: 102, 2: 101}})
    assert (kills[9001]["loc_uimap"], kills[9001]["world_x"], kills[9001]["world_y"]) == (102, 5500.0, 5500.0)
    assert kills[9002]["loc_uimap"] == 101 and (kills[9002]["world_x"], kills[9002]["world_y"]) == (500.0, 500.0)
    assert stats["dungeon_floor_librover"] == 2 and stats["dungeon_floor_id_order"] == 0


def test_without_librover_the_id_order_pool_decides():
    kills, stats = compile_body(None)
    assert kills[9001]["loc_uimap"] == 101 and kills[9002]["loc_uimap"] == 102
    assert stats["dungeon_floor_id_order"] == 2 and stats["dungeon_floor_librover"] == 0


def test_librover_uimap_off_the_instance_falls_back():
    kills, stats = compile_body({"Test Den": {1: 555, 2: 102}})
    assert kills[9001]["loc_uimap"] == 101            # 555 is not assigned to MAP: id-order pool[0]
    assert kills[9002]["loc_uimap"] == 102
    assert stats["dungeon_floor_librover"] == 1 and stats["dungeon_floor_id_order"] == 1


def test_manual_override_row_is_honoured():
    kills, _ = compile_body({}, [("*", "Test Den", 1, 102, "test")])
    assert kills[9001]["loc_uimap"] == 102


# ---- offmap kill rows -------------------------------------------------------------------------------------------

OTHER = 568


def kill_row(npc_id, name="Nalorakk"):
    return {"action": "kill", "npc_id": npc_id, "npc_name": name, "world_x": 10.0, "world_y": 10.0}


def run(spawns, names, flags, rows):
    saved = cg.world_points, cg.load_creature_names, cg.load_encounter_flags
    cg.world_points = lambda _c, _k, entries: {e: spawns.get(e, ()) for e in entries}
    cg.load_creature_names = lambda _c, ns: {n: names.get(n, ()) for n in ns}
    cg.load_encounter_flags = lambda _c, entries: {e: flags.get(e, ("", False)) for e in entries}
    stats = Counter()
    try:
        cg.resolve_dungeon_kill_ids(rows, MAP, "fake", stats,
                                    {"names": {}, "spawns": {}, "encounter": {}})
    finally:
        cg.world_points, cg.load_creature_names, cg.load_encounter_flags = saved
    return stats


def test_offmap_entry_moves_to_the_marked_on_map_entry():
    rows = [kill_row(23576)]
    stats = run({23576: [(OTHER, 1.0, 1.0)], 246404: [(MAP, 10.0, 10.0)]},
                {"nalorakk": (23576, 246404)}, {246404: ("boss_nalorakk_loa_of_war", False)}, rows)
    r = rows[0]
    assert r["npc_id"] == 246404 and r["npc_id_zygor"] == 23576 and r["npc_id_offmap"] is True
    assert stats["dungeon_kill_offmap_repointed"] == 1


def test_loot_id_alone_is_a_marker():
    rows = [kill_row(23576)]
    run({23576: [(OTHER, 1.0, 1.0)], 246404: [(MAP, 10.0, 10.0)]},
        {"nalorakk": (23576, 246404)}, {246404: ("", True)}, rows)
    assert rows[0]["npc_id"] == 246404


def test_offmap_entry_without_a_marked_candidate_is_kept():
    rows = [kill_row(23576)]
    stats = run({23576: [(OTHER, 1.0, 1.0)], 246404: [(MAP, 10.0, 10.0)]},
                {"nalorakk": (23576, 246404)}, {}, rows)
    assert rows[0]["npc_id"] == 23576 and "npc_id_offmap" not in rows[0] and "npc_id_zygor" not in rows[0]
    assert stats["dungeon_kill_offmap_repointed"] == 0


def test_offmap_entry_with_two_marked_candidates_is_kept():
    rows = [kill_row(23576)]
    run({23576: [(OTHER, 1.0, 1.0)], 246404: [(MAP, 10.0, 10.0)], 246405: [(MAP, 20.0, 20.0)]},
        {"nalorakk": (23576, 246404, 246405)},
        {246404: ("a", False), 246405: ("b", False)}, rows)
    assert rows[0]["npc_id"] == 23576


def test_own_entry_spawned_here_is_not_an_offmap_row():
    rows = [kill_row(246404)]
    run({246404: [(MAP, 10.0, 10.0), (OTHER, 1.0, 1.0)]},
        {"nalorakk": (23576, 246404)}, {246404: ("s", False)}, rows)
    assert rows[0]["npc_id"] == 246404 and "npc_id_offmap" not in rows[0]


# ---- floor evidence ---------------------------------------------------------------------------------------------

LR = {"Test Den": {0: 101, 1: 102, 2: 101}}      # floor 1 = UiMap 102 (5500,5500), floor 2 = 101 (500,500)


def chosen(spawns_by_entry):
    stats = Counter()
    recs, _row = cg.parse_zygor_dungeon_steps(G, BODY, UIMAP, None, stats, LR, ())
    cache = {"names": {}, "spawns": spawns_by_entry, "encounter": {}}
    cg.FLOOR_EVIDENCE.clear()
    n = cg.choose_dungeon_floors(recs, MAP, cache, stats)
    return {r["npc_id"]: r for r in recs if r.get("action") == "kill"}, stats, n


def test_librover_wins_by_evidence():
    kills, stats, n = chosen({9001: [(MAP, 5500.0, 5500.0)], 9002: [(MAP, 500.0, 500.0)]})
    assert n == 0 and kills[9001]["loc_uimap"] == 102 and kills[9002]["loc_uimap"] == 101
    assert stats["dungeon_floor_evidence_librover"] == 2 and not cg.FLOOR_EVIDENCE


def test_id_order_wins_by_evidence():
    # the spawns sit where UiMap id order puts floors 1 and 2 (101 and 102), not where LibRover does
    kills, stats, n = chosen({9001: [(MAP, 500.0, 500.0)], 9002: [(MAP, 5500.0, 5500.0)]})
    assert n == 2 and kills[9001]["loc_uimap"] == 101 and kills[9002]["loc_uimap"] == 102
    assert (kills[9001]["world_x"], kills[9001]["world_y"]) == (500.0, 500.0)
    assert stats["dungeon_floor_evidence_idorder"] == 2 and len(cg.FLOOR_EVIDENCE) == 2
    assert "_floor_cands" not in kills[9001]


def test_no_evidence_keeps_librover():
    kills, stats, n = chosen({})
    assert n == 0 and kills[9001]["loc_uimap"] == 102 and kills[9002]["loc_uimap"] == 101
    assert stats["dungeon_floor_no_evidence"] == 2 and "_floor_cands" not in kills[9001]


def test_evidence_is_per_floor():
    kills, _stats, n = chosen({9001: [(MAP, 500.0, 500.0)]})
    assert n == 1 and kills[9001]["loc_uimap"] == 101 and kills[9002]["loc_uimap"] == 101


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
