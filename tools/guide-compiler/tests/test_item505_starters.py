#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "hypothesis>=6,<7"]
# ///
"""Item 505 D3 offline tests: the compiler-owned starter rows of `bot_guide_map` and the Earthen lock.

Run: `uv run --script tools/guide-compiler/tests/test_item505_starters.py`. No DB, no client, no model call.
"""

import importlib.util
import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

P = "Leveling Guides\\Starter Guides\\"
# The 15 rows live on 2026-10-13 (SELECT race,class,faction,min_level,max_level,source,guide,kind,priority,enabled
# FROM characters.bot_guide_map WHERE guide LIKE 'Leveling Guides\\\\Starter Guides\\\\%'), ids 31537..31551.
LIVE = [
    (1, 0, 0, 1, 10, "Human Starter", 100000), (2, 0, 0, 1, 10, "Orc Starter", 100000),
    (3, 0, 0, 1, 10, "Dwarf Starter", 100000), (4, 0, 0, 1, 10, "Night Elf Starter", 100000),
    (5, 0, 0, 1, 10, "Undead Starter", 100000), (6, 0, 0, 1, 10, "Tauren Starter", 100000),
    (7, 0, 0, 1, 10, "Gnome Starter", 100000), (8, 0, 0, 1, 10, "Troll Starter", 100000),
    (9, 0, 0, 1, 10, "Goblin Starter", 100000), (10, 0, 0, 1, 10, "Blood Elf Starter", 100000),
    (11, 0, 0, 1, 10, "Draenei Starter", 100000), (22, 0, 0, 1, 10, "Worgen Starter", 100000),
    (24, 0, 0, 1, 15, "Pandaren (1-15)", 100000), (25, 0, 0, 1, 15, "Pandaren (1-15)", 100000),
    (26, 0, 0, 1, 15, "Pandaren (1-15)", 100),
]


def inserts():
    return [l for l in cg.starter_sql_lines() if l.startswith("INSERT")]


def test_the_live_rows_come_out_identical_and_first():
    want = ["INSERT INTO bot_guide_map (race,class,faction,min_level,max_level,source,guide,priority,enabled) "
            "VALUES (%d,%d,%d,%d,%d,'zygor','%s',%d,1);\n" % (r, c, f, lo, hi, (P + leaf).replace("\\", "\\\\"), pr)
            for r, c, f, lo, hi, leaf, pr in LIVE]
    assert inserts()[:15] == want
    assert len(cg.STARTER_ORIGINAL) == 15


def test_all_rows_and_no_duplicates():
    rows = cg.STARTER_ROWS
    assert len(rows) == 50 and len(inserts()) == 50
    keys = [(r[0], r[1], r[5]) for r in rows]
    assert len(set(keys)) == len(keys)
    assert all(re.search(r"VALUES \(\d+,\d+,\d+,\d+,\d+,'zygor','Leveling Guides\\\\Starter Guides\\\\", l) for l in inserts())


def test_delete_first_with_the_doubled_like_pattern():
    lines = list(cg.starter_sql_lines())
    assert lines[0] == "DELETE FROM bot_guide_map WHERE guide LIKE 'Leveling Guides\\\\\\\\Starter Guides\\\\\\\\%';\n"
    assert all(l.startswith("INSERT") for l in lines[1:])


def test_the_added_rows():
    by = {(r[0], r[1], r[5]): r for r in cg.STARTER_ADDED}
    assert len(cg.STARTER_ADDED) == 35
    assert by[(52, 13, "Dracthyr Starter (10-15)")][6] == 100001          # Evoker beats the plain Dracthyr
    assert by[(52, 0, "Non-Evoker Dracthyr Starter")][6] == 100000
    assert by[(85, 0, "Earthen Starter (10-11)")][3:5] == (10, 11)
    assert by[(86, 0, "Haranir Starter")][0] == 86
    # the Horde twins mirror their Alliance rows
    for alli, horde in ((85, 84), (86, 91), (52, 70)):
        for k, r in list(by.items()):
            if k[0] == alli:
                assert by[(horde,) + k[1:]][1:] == r[1:]
    assert by[(0, 6, "Death Knight Starter")][3:5] == (8, 10)
    assert by[(0, 12, "Demon Hunter Starter")][6] == 100000
    assert by[(0, 0, "Exile's Reach")][2] == 1 and by[(0, 0, "Exile's Reach (1-10)")][2] == 2
    assert by[(0, 0, "Exile's Reach")][6] == 50
    # every allied race and the three Pandaren ids have the allied-race Death Knight tier above their race starter
    dk = {r[0] for r in cg.STARTER_ADDED if r[5] == "Allied Race Death Knight Starter"}
    assert dk == {24, 25, 26} | set(cg.STARTER_ALLIED) and len(dk) == 13
    assert all(r[6] == 100001 for r in cg.STARTER_ADDED if r[5] == "Allied Race Death Knight Starter")


def test_routes_sql_carries_the_starters_after_the_next_rows_and_class_gates():
    rec = {"source": "zygor", "guide": P + "Human Starter", "order": 0, "action": "talk", "next": P + "Orc Starter",
           "instance_map": None, "coords": None}
    lines = list(cg.routes_sql_lines([rec], {}, [], []))
    nxt = max(i for i, l in enumerate(lines) if l.startswith("INSERT INTO bot_guide_next"))
    dele = [i for i, l in enumerate(lines) if l.startswith("DELETE FROM bot_guide_map")]
    assert dele == [nxt + 1] and lines[dele[0] + 1].startswith("INSERT INTO bot_guide_map")
    classes = {l for l in lines if l.startswith("INSERT INTO bot_guide_class")}
    # the gate survives an import: bot_guide_class (not the column an import rewrites) names each gated guide
    for guide, cls in (("Dracthyr Starter (10-15)", 13), ("Allied Race Death Knight Starter", 6),
                       ("Death Knight Starter", 6), ("Demon Hunter Starter", 12)):
        assert ("INSERT INTO bot_guide_class (guide, class, source) VALUES ('%s',%d,'starter');\n"
                % ((P + guide).replace("\\", "\\\\"), cls)) in classes
    assert len(classes) == 4


def test_a_derived_class_row_is_not_duplicated():
    have = [(P + "Death Knight Starter", 6, "meta")]
    out = cg.starter_class_rows(have)
    assert [g for g, _c, _m in out].count(P + "Death Knight Starter") == 1
    assert (P + "Death Knight Starter", 6, "meta") in out and len(out) == 4


BANDS = os.path.join(HERE, "..", "..", "..", "local_sql_fixes", "characters",
                     "bots_2_data_guide_map.sql")


def _bands_sql():
    """The selection file's statements, comment lines dropped."""
    return "\n".join(l for l in open(BANDS).read().splitlines() if not l.lstrip().startswith("--"))


def test_bands_delete_spares_the_compiler_owned_starters():
    sql = _bands_sql()
    delete = sql[sql.index("DELETE FROM `bot_guide_map`"):]
    delete = delete[:delete.index(";")]
    assert "`race` = 0 OR `guide` = @earthen" in delete
    assert "NOT LIKE 'Leveling Guides\\\\\\\\Starter Guides\\\\\\\\%'" in delete


def test_bands_locks_earthen_to_its_two_races():
    sql = _bands_sql()
    assert "SET @earthen := 'Leveling Guides\\\\Allied Races\\\\Earthen Exploration Leveling (10-71)';" in sql
    assert "@earthen" in sql and "SELECT 0 AS race UNION ALL SELECT 85 UNION ALL SELECT 84" in sql
    assert "banded.guide = @earthen AND locked.race IN (84, 85)" in sql
    assert "banded.guide <> @earthen AND locked.race = 0" in sql
    assert cg.EARTHEN_RACES == (85, 84)


def test_bands_keeps_kind_across_a_standalone_rerun():
    sql = _bands_sql()
    keep, delete, restore = (sql.index(s) for s in (
        "CREATE TEMPORARY TABLE `bot_guide_map_kind_keep`", "DELETE FROM `bot_guide_map`", "SET m.`kind` = k.`kind`"))
    assert keep < delete < restore
    # both halves only run when the column exists
    assert sql.count("IF(@bot_guide_map_has_kind > 0,") == 2
    assert restore < sql.rindex("DROP TEMPORARY TABLE IF EXISTS `bot_guide_map_kind_keep`;")


def test_the_starter_seed_fills_only_an_empty_table():
    sql = _bands_sql()
    seed = sql[:sql.index(";")]
    assert "INSERT INTO `bot_guide_map`" in seed and "WHERE NOT EXISTS (SELECT 1 FROM `bot_guide_map`)" in seed


def test_kind_leaves_the_rxp_rows():
    sql = _bands_sql()
    kind = sql[sql.index("SET m.`kind` = CASE"):]
    assert "WHERE m.`source` = 'zygor'" in kind[:kind.index(";")]
    assert sql.index("SET @earthen") < sql.index("SET m.`kind` = CASE") < sql.index("LIKE 'Daily Guides")


def test_import_script_applies_the_corrections_then_the_selection_rows():
    sh = open(os.path.join(HERE, "..", "import-routes.sh")).read()
    assert sh.index("bots_2_data_guide_step_corrections.sql") < sh.index("bots_2_data_guide_map.sql")
    assert 'for derived in "$corrections" "$guideMap"' in sh


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
