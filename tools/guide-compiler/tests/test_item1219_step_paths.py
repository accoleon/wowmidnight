#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1219 offline tests: step-path-overrides.tsv replaces a dungeon step's Zygor path points, a step without
a block keeps its own, a block no step used is reported STALE, and the floor is checked against the instance map.

Run: `uv run --script tools/guide-compiler/tests/test_item1219_step_paths.py`. Synthetic data, no DB, no client,
no model call.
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

GUIDE = "Dungeon Guides\\Test Dungeons\\Test Den"
UIMAP = {"by_map": {900: [101, 102]}}
ZYGOR = [{"map_id": 900, "x": 5.0, "y": 5.0, "loc_uimap": 101}]


def kill(npc, path=None, guide=GUIDE):
    r = {"guide": guide, "action": "kill", "npc_id": npc, "instance_map": 900, "map_id": 900,
         "loc_uimap": 101, "world_x": 1.0, "world_y": 2.0}
    if path is not None:
        r["path_points"] = path
    return r


def rows(npc="7"):
    ids = tuple(int(i) for i in npc.split(","))
    # idx 1 listed before idx 0: the block is walked in idx order
    return [(GUIDE, npc, ids, 1, 20.0, 21.0, 102, "t"), (GUIDE, npc, ids, 0, 10.0, 11.0, 101, "t")]


def test_override_replaces_the_step_path_in_idx_order():
    recs = [kill(7, list(ZYGOR))]
    done, stale = cg.apply_step_path_overrides(recs, rows(), UIMAP)
    assert (done, stale) == (1, [])
    assert [(p["x"], p["y"], p["map_id"]) for p in recs[0]["path_points"]] == [(10.0, 11.0, 900), (20.0, 21.0, 900)]


def test_a_step_without_a_block_keeps_its_path():
    other = kill(8, list(ZYGOR))
    elsewhere = kill(7, guide="Dungeon Guides\\Test Dungeons\\Other")
    done, _ = cg.apply_step_path_overrides([kill(7), other, elsewhere], rows(), UIMAP)
    assert done == 1
    assert other["path_points"] == ZYGOR
    assert "path_points" not in elsewhere


def test_a_block_no_step_used_is_stale():
    done, stale = cg.apply_step_path_overrides([kill(8)], rows(), UIMAP)
    assert done == 0 and stale == [(GUIDE, "7", (7,))]


def test_a_kill_id_list_matches_either_id():
    done, _ = cg.apply_step_path_overrides([kill(70)], rows("7,70"), UIMAP)
    assert done == 1


def test_the_floor_is_the_override_uimap_and_must_belong_to_the_map():
    recs = [kill(7)]
    cg.apply_step_path_overrides(recs, rows(), UIMAP)
    assert [p["loc_uimap"] for p in recs[0]["path_points"]] == [101, 102]
    bad = [(GUIDE, "7", (7,), 0, 1.0, 1.0, 555, "t")]
    with pytest.raises(SystemExit):
        cg.apply_step_path_overrides([kill(7)], bad, UIMAP)


def test_the_file_loads_and_the_summary_counts_and_reports_stale(tmp_path, capsys, monkeypatch):
    f = tmp_path / "step-path-overrides.tsv"
    f.write_text("# comment\n" + f"{GUIDE}\t7,70\t0\t1.5\t2.5\t101\tsrc\n", encoding="utf-8")
    loaded = cg.load_step_path_overrides(str(f))
    assert loaded == [(GUIDE, "7,70", (7, 70), 0, 1.5, 2.5, 101, "src")]
    monkeypatch.setattr(cg, "load_step_path_overrides", lambda: loaded + [("x\\*", "9", (9,), 0, 0.0, 0.0, 101, "")])
    cg.report_step_path_overrides([kill(7)], UIMAP)
    out = capsys.readouterr().out
    assert "replaced by step-path-overrides.tsv: 1 step(s)" in out
    assert "STALE step-path override" in out


def test_uimap_0_stores_no_floor_and_skips_the_floor_check():
    recs = [kill(7)]
    zero = [(GUIDE, "7", (7,), 0, 1.0, 1.0, 0, "t"), (GUIDE, "7", (7,), 1, 2.0, 1.0, 0, "t")]
    assert cg.apply_step_path_overrides(recs, zero, UIMAP)[0] == 1
    assert [p["loc_uimap"] for p in recs[0]["path_points"]] == [None, None]


def test_the_shipped_file_parses_and_carries_the_tomb_of_ulatek_walks():
    # Item 1219: the Den of Nalorakk blocks moved to dungeon_guides/den-of-nalorakk.guide; the Venomous Abyss
    # walks of The Coiled Altar (Zul'jan, Hex Lord Malacrass) and Ula'tek are kept here, with no floor.
    shipped = cg.load_step_path_overrides()
    blocks = {}
    for glob_, _text, ids, idx, x, y, ui, _src in shipped:
        assert glob_ == "Dungeon Guides\\Midnight Raids\\Venomous Abyss" and ui == 0
        blocks.setdefault(ids, []).append((idx, x))
    sszorak = blocks.pop((257347,))
    assert [i for i, _x in sszorak] == list(range(13)) and sszorak[0][1] == 698.6 and sszorak[-1][1] == 357.0
    assert blocks == {(259447, 257911): [(0, 1071.0), (1, 1112.0)],
                      (24239, 259854): [(0, 1071.0), (1, 1112.0)],
                      (268956,): [(0, 1203.0), (1, 1245.0)]}


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
