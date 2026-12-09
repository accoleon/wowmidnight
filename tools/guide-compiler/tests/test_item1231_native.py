#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1231 offline tests: a map with a native dungeon guide file is skipped by the Zygor compile, the generated
routes SQL deletes only the non-native rows, a Zygor step id stays below the native range, and the Den of Nalorakk
override blocks are gone.

Run: `uv run --script tools/guide-compiler/tests/test_item1231_native.py`. Synthetic data, no DB, no client.
"""

import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)


@pytest.fixture(autouse=True)
def native_maps():
    cg.NATIVE_DUNGEON_MAPS.clear()
    yield cg.NATIVE_DUNGEON_MAPS
    cg.NATIVE_DUNGEON_MAPS.clear()


def lines(gen):
    return [l.rstrip("\n") for l in gen]


def test_native_dungeon_maps_reads_the_map_line_of_each_guide_file(tmp_path):
    (tmp_path / "a.guide").write_text("# c\ndungeon A\nmap 2825\nfloor 1 2514\n")
    (tmp_path / "b.guide").write_text("dungeon B\n  map 33  \n")
    (tmp_path / "c.txt").write_text("map 99\n")
    (tmp_path / "d.guide").write_text("dungeon no map\n")
    assert cg.native_dungeon_maps(str(tmp_path)) == {2825: "a.guide", 33: "b.guide"}
    assert cg.native_dungeon_maps(str(tmp_path / "missing")) == {}


def test_the_repo_has_the_den_native_guide():
    assert cg.native_dungeon_maps(os.path.join(REPO, "dungeon_guides")).get(2825) == "den-of-nalorakk.guide"


def test_routes_sql_deletes_zygor_rows_only_and_keeps_native_maps_routes(native_maps):
    native_maps[2825] = "den-of-nalorakk.guide"
    head = lines(cg.routes_sql_lines([], {}, [], []))
    assert "DELETE FROM bot_guide_step WHERE source <> 'native';" in head
    assert "DELETE FROM bot_dungeon_guide WHERE source <> 'native';" in head
    assert "DELETE FROM bot_instance_route WHERE instance_map NOT IN (2825);" in head
    assert not [l for l in head if l.startswith("TRUNCATE TABLE bot_guide_step;")
                or "TRUNCATE TABLE bot_dungeon_guide" in l or "TRUNCATE TABLE bot_instance_route" in l]
    # the tables the native migration does not write stay emptied the way they were
    for table in ("bot_guide_next", "bot_guide_class", "bot_guide_valid"):
        assert f"TRUNCATE TABLE {table};" in head


def test_routes_sql_without_a_native_map_deletes_every_route():
    head = lines(cg.routes_sql_lines([], {}, [], []))
    assert "DELETE FROM bot_instance_route;" in head


def test_the_native_migrations_tables_are_never_truncated():
    """No generated statement empties a table the native migration writes (its own rows would go with it)."""
    native_tables = ("bot_nav_link", "bot_dungeon_gate")
    generated = (lines(cg.routes_sql_lines([], {}, [], [])) + lines(cg.points_sql_lines([]))
                 + lines(cg.paths_sql_lines([])) + lines(cg.jumps_sql_lines([])))
    for stmt in generated:
        if stmt.startswith(("TRUNCATE", "DELETE")):
            assert not any(t in stmt for t in native_tables), stmt
    for stmt in lines(cg.points_sql_lines([])) + lines(cg.paths_sql_lines([])) + lines(cg.jumps_sql_lines([])):
        assert not stmt.startswith("TRUNCATE"), stmt


@pytest.mark.parametrize("gen, table", [(cg.points_sql_lines, "bot_guide_step_point"),
                                        (cg.paths_sql_lines, "bot_guide_step_path"),
                                        (cg.jumps_sql_lines, "bot_guide_step_jump")])
def test_step_side_tables_delete_below_the_native_range(gen, table):
    assert f"DELETE FROM {table} WHERE step_id < 1000000000;" in lines(gen([]))


def test_a_zygor_id_in_the_native_range_is_refused(monkeypatch):
    monkeypatch.setattr(cg, "NATIVE_STEP_ID_BASE", 3)
    with pytest.raises(SystemExit, match="must stay below 3"):
        lines(cg.routes_sql_lines([{}, {}, {}], {}, [], []))


def test_the_den_override_blocks_are_gone():
    tsv = open(os.path.join(HERE, "..", "step-path-overrides.tsv"), encoding="utf-8").read()
    assert "Den of Nalorakk" not in tsv.replace("dungeon_guides/", "") or all(
        l.startswith("#") for l in tsv.splitlines() if "Den of Nalorakk" in l)
    rows = cg.load_step_path_overrides(os.path.join(HERE, "..", "step-path-overrides.tsv"))
    assert not [r for r in rows if "Den of Nalorakk" in r[0]]
    kill = open(os.path.join(HERE, "..", "kill-id-overrides.tsv"), encoding="utf-8").read()
    assert not any(l.strip() and not l.startswith("#") and "Den of Nalorakk" in l for l in kill.splitlines())


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
