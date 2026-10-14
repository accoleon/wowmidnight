"""Acceptance: the field-count drift check against TrinityCore's own metadata.

Three checks live here:

1. every supported layout still matches the file it decodes (the exact check
   `DB2FileLoader::LoadHeaders` performs: `TotalFieldCount + (1 when the parent
   id is not in the file) == meta FieldCount`, plus the layout hash);
2. the check actually fails when a layout is wrong (so it is a real guard, not
   a tautology);
3. `gen_tables.py --check` - the committed `tables.py` still equals what
   DB2Metadata.h + DB2LoadInfo.h say (the anti-drift mechanism at source level).
"""

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(PACKAGE_DIR))
sys.path.insert(0, PACKAGE_DIR)

import wowdb2  # noqa: E402
from wowdb2 import DB2LayoutError, TABLES  # noqa: E402

DATA_DIR = os.environ.get("WOWDB2_DATA_DIR") or os.path.join(REPO, "data", "dbc", "enUS")


class LayoutDriftTest(unittest.TestCase):
    def test_every_layout_matches_its_file(self):
        for table in wowdb2.supported_tables():
            path = os.path.join(DATA_DIR, table + ".db2")
            if not os.path.isfile(path):
                self.skipTest("%s is not extracted in this checkout" % path)
            with self.subTest(table=table):
                db2 = wowdb2.open_table(table)
                layout = db2.layout
                # `fields` is DB2Meta::Fields: the file's columns, with the row id
                # implicit when index_field == -1
                self.assertEqual(layout.field_count, len(layout.fields))
                self.assertLessEqual(layout.file_field_count, layout.field_count)
                # the count the file declares, as the core computes it
                expected = db2.header["total_field_count"] + (
                    1 if layout.parent_index_field >= db2.header["total_field_count"] else 0)
                self.assertEqual(expected, layout.field_count)
                self.assertEqual(db2.header["layout_hash"], layout.layout_hash)
                # a couple of extracted files are empty stubs (no records, no
                # column metadata); every other table must yield rows
                if db2.header["record_count"]:
                    self.assertGreater(len(db2.records), 0)
                else:
                    self.assertEqual(len(db2.records), 0)

    def test_the_check_fails_on_a_wrong_layout(self):
        """A layout whose field count or hash is stale must be rejected."""
        table = "ItemEffect"
        layout = TABLES[table]
        path = os.path.join(DATA_DIR, table + ".db2")
        wrong_count = layout._replace(file_field_count=layout.file_field_count + 1,
                                      field_count=layout.field_count + 1)
        with self.assertRaises(DB2LayoutError):
            wowdb2.DB2(path, layout=wrong_count)

        wrong_hash = layout._replace(layout_hash=layout.layout_hash ^ 0xFFFF)
        with self.assertRaises(DB2LayoutError):
            wowdb2.DB2(path, layout=wrong_hash)

    def test_generated_tables_are_current(self):
        """`tables.py` must equal a fresh transcription of the C++ metadata."""
        generator = os.path.join(PACKAGE_DIR, "gen_tables.py")
        self.assertTrue(os.path.isfile(generator), generator)
        result = subprocess.run([sys.executable, generator, "--check"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("up to date", result.stdout)

    def test_field_names_and_accessors_agree(self):
        """Every named field of every layout must be readable (named == positional)."""
        for table in ("Item", "ItemSparse", "ItemEffect", "ItemXItemEffect", "SpellEffect",
                      "ChrSpecialization", "SpellLevels", "SkillLineAbility"):
            with self.subTest(table=table):
                db2 = wowdb2.open_table(table)
                record = db2.records[0]
                for field in db2.layout.fields:
                    if not field.in_file or field.type in ("STRING", "STRING_NOT_LOCALIZED"):
                        continue
                    for array_index, name in enumerate(field.elements):
                        self.assertEqual(db2.field(record, field.index, array_index), record[name],
                                         "%s.%s" % (table, name))


if __name__ == "__main__":
    unittest.main()


class StoreDiscoveryTest(unittest.TestCase):
    """Every table the core declares a store for must have a layout.

    The mapping file name -> metadata name lives only in DB2Stores.cpp, and the
    two do not always share a spelling (`LFGDungeons.db2` -> `LfgDungeonsMeta`,
    `Achievement_Category.db2` -> `AchievementCategoryMeta`).  Inferring the
    metadata name from the file name dropped every such table; this pins the fix.
    """

    def test_every_declared_store_with_a_file_is_covered(self):
        stores = os.path.join(
            os.environ.get("WOWDB2_DATASTORES_DIR") or os.path.join(
                REPO, "trinitycore", "src", "server", "game", "DataStores"),
            "DB2Stores.cpp")
        with open(stores) as handle:
            text = handle.read()
        import re
        pairs = re.findall(r'"([A-Za-z0-9_]+)\.db2"\s*,\s*&(\w+)::Instance', text)
        self.assertGreater(len(pairs), 300, "DB2Stores.cpp could not be parsed")
        missing = []
        for stem, _loadinfo in pairs:
            if not os.path.isfile(os.path.join(DATA_DIR, stem + ".db2")):
                continue
            if stem not in TABLES:
                missing.append(stem)
        self.assertEqual(missing, [], "tables with a store but no layout")

    def test_name_mismatch_case_is_present(self):
        self.assertIn("LFGDungeons", TABLES)
        self.assertEqual(TABLES["LFGDungeons"].loadinfo, "LfgDungeonsLoadInfo")
        self.assertEqual(TABLES["LFGDungeons"].index_name, "ID")
