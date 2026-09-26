"""Acceptance: the compilers still produce identical output through the shared reader.

The byte-identity proof is the before/after diff recorded in the roadmap entry
(`rotations.sql`, `rotations_utility.sql`, `rotations.json`, `gear.sql`,
`gear.json`, and each compiler's stdout: all identical).  A diff against deleted
code cannot run again, so this test pins what the compilers *read* from the
client data - the values the pre-re-point reader produced - plus the end-to-end
runs of all three compilers.

Recorded before the re-point (original `DB2` class) and after: identical.
"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(PACKAGE_DIR))
sys.path.insert(0, PACKAGE_DIR)

DATA_DIR = os.path.join(REPO, "data", "dbc", "enUS")
ROTATION_COMPILER = os.path.join(REPO, "tools", "rotation-compiler", "compile_rotations.py")
GEAR_COMPILER = os.path.join(REPO, "tools", "gear-compiler", "compile_gear.py")
CLASSDEX_COMPILER = os.path.join(REPO, "tools", "rotation-compiler", "compile_classcodex.py")
GEAR_LUA = os.path.join(REPO, "client", "_retail_", "Interface", "AddOns", "ZygorGuidesViewer",
                        "Data-Retail")
CLASSDEX_LUA = os.path.join(REPO, "client", "_retail_", "Interface", "AddOns", "ClassCodex",
                            "Data", "db_icyveins.lua")
SPECS_SQL = os.path.join(REPO, "local_sql_fixes", "characters",
                         "2026_09_25_00_characters_bot_rotation.sql")

# values the pre-re-point reader produced (see wowdb2 tests/test_answer_*.py)
SPELL_LEVELS_COUNT = 34356
SPELL_LEVELS = {1464: 1, 6343: 0, 6552: 7, 23922: 3, 30455: 10, 32379: 14}
SPEC_CLASS_COUNT = 60
SPEC_CLASSES = {62: 8, 63: 8, 64: 8, 70: 2, 71: 1, 72: 1, 1467: 13, 258: 5}
AUTO_MASKS = 52
AUTO_CLASS_1 = {100, 355, 1464, 1715, 2565, 3127, 6552, 6673, 18499, 23922, 28880, 32215, 57755,
                69179, 76268, 76290, 88163, 154746, 163201, 257191, 319158}
GEAR_SUMMARY = "classes: 13, rulesets: 53, stat rows: 565, item-type rows: 411"


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CompilerDataTest(unittest.TestCase):
    """The client-data reads the compilers depend on, unchanged by the re-point."""

    @classmethod
    def setUpClass(cls):
        cls.rotations = load_module(ROTATION_COMPILER, "compile_rotations_under_test")

    def test_spell_levels_unchanged(self):
        levels = self.rotations._spell_levels(DATA_DIR)
        self.assertEqual(len(levels), SPELL_LEVELS_COUNT)
        for spell, level in SPELL_LEVELS.items():
            self.assertEqual(levels[spell], level, "spell %d" % spell)

    def test_spec_classes_unchanged(self):
        classes = self.rotations._spec_classes(DATA_DIR)
        self.assertEqual(len(classes), SPEC_CLASS_COUNT)
        for spec, class_id in SPEC_CLASSES.items():
            self.assertEqual(classes[spec], class_id, "spec %d" % spec)

    def test_auto_class_spells_unchanged(self):
        auto = self.rotations._auto_class_spells(DATA_DIR)
        self.assertEqual(len(auto), AUTO_MASKS)
        self.assertTrue(AUTO_CLASS_1.issubset(auto[1]),
                        sorted(AUTO_CLASS_1 - set(auto[1])))


class CompilerRunTest(unittest.TestCase):
    """All three compilers still run and produce their expected output."""

    def test_rotation_compiler(self):
        with tempfile.TemporaryDirectory() as out:
            result = subprocess.run([sys.executable, ROTATION_COMPILER,
                                     "--dbc", DATA_DIR, "--out", out, "--sql", "--json"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            sql_path = os.path.join(out, "rotations.sql")
            self.assertTrue(os.path.isfile(sql_path))
            self.assertTrue(os.path.isfile(os.path.join(out, "rotations_utility.sql")))
            self.assertTrue(os.path.isfile(os.path.join(out, "rotations.json")))
            with open(sql_path) as handle:
                sql = handle.read()
            for spec in ("(72, 0, 6552", "(71, 0, 6552", "(100013, 0, 357208"):
                self.assertIn(spec, sql)
            self.assertIn("compiled 12 class baseline rotation(s)", result.stdout)

    def test_gear_compiler_and_check(self):
        with tempfile.TemporaryDirectory() as out:
            result = subprocess.run([sys.executable, GEAR_COMPILER, "--lua", GEAR_LUA,
                                     "--dbc", DATA_DIR, "--out", out, "--sql", "--json"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(os.path.isfile(os.path.join(out, "gear.sql")))
            # --check exits 0 when there are no problems
            check = subprocess.run([sys.executable, GEAR_COMPILER, "--lua", GEAR_LUA,
                                    "--dbc", DATA_DIR, "--out", out, "--check"],
                                   capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
            self.assertIn(GEAR_SUMMARY, check.stdout)

    def test_classcodex_compiler(self):
        """compile_classcodex consumes the rotation compiler's output; it has no
        reader of its own (the pre-item-51 'three readers' were one reader with
        two consumers)."""
        if not os.path.isfile(CLASSDEX_LUA):
            self.skipTest("ClassCodex addon data is not in this checkout")
        with tempfile.TemporaryDirectory() as out:
            rotations = subprocess.run([sys.executable, ROTATION_COMPILER, "--dbc", DATA_DIR,
                                        "--out", out, "--sql"], capture_output=True, text=True)
            self.assertEqual(rotations.returncode, 0, rotations.stdout + rotations.stderr)
            result = subprocess.run([sys.executable, CLASSDEX_COMPILER, "--addon", CLASSDEX_LUA,
                                     "--specs-sql", SPECS_SQL,
                                     "--rotations", os.path.join(out, "rotations.sql"),
                                     "--out", out], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("draft rows: 18", result.stdout)
            self.assertTrue(os.path.isfile(os.path.join(out, "classcodex_report.txt")))


if __name__ == "__main__":
    unittest.main()
