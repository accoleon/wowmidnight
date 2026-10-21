"""Acceptance: the compilers still produce identical output through the shared reader.

The byte-identity proof is the before/after diff recorded in the roadmap entry
(`gear.sql`, `gear.json`, and each compiler's stdout: all identical).  A diff
against deleted code cannot run again, so this test pins the end-to-end runs of
the compilers that read the client data through the shared reader.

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
GEAR_COMPILER = os.path.join(REPO, "tools", "gear-compiler", "compile_gear.py")
GUIDE_COMPILER = os.path.join(REPO, "tools", "guide-compiler", "compile_guides.py")
GEAR_LUA = os.path.join(REPO, "client", "_retail_", "Interface", "AddOns", "ZygorGuidesViewer",
                        "Data-Retail")

GEAR_SUMMARY = "classes: 13, rulesets: 53, stat rows: 565, item-type rows: 411"


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CompilerRunTest(unittest.TestCase):
    """The compilers still run and produce their expected output."""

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


# What the guide compiler's finder index must answer (roadmap item 219). The two
# headline defects: "The Violet Hold" is the Northrend body (map 608), not the
# Legion one on 1494, and "The Eye of Eternity" must key to the raid on 616, not
# the mage class-mount scenario on 1729 (the raid's only finder row is TypeID 2).
# The raid rows are the "raid maps included" half: every one was keyed to a
# continent before their TypeID 2 finder rows were admitted.
GUIDE_LFG_NAME_MAPS = {
    "violet hold": 608,
    "eye of eternity": 616,
    "icecrown citadel": 631,
    "ulduar": 603,
    "obsidian sanctum": 615,
    "ruby sanctum": 724,
    "dragon soul": 967,
    "firelands": 720,
    "heart of fear": 1009,
    "siege of orgrimmar": 1136,
}
GUIDE_LFG_ID_MAPS = {279: 631, 243: 603, 313: 669}


class GuideKeyingTest(unittest.TestCase):
    """The guide compiler's finder index keys a guide to its instance map."""

    @classmethod
    def setUpClass(cls):
        cls.guides = load_module(GUIDE_COMPILER, "compile_guides_under_test")

    def test_name_normalisation_strips_the_leading_article(self):
        norm = self.guides._norm_lfg_name
        self.assertEqual(norm("The Violet Hold"), "violet hold")
        self.assertEqual(norm("Violet Hold"), "violet hold")
        self.assertEqual(norm("The Eye of Eternity"), "eye of eternity")
        # The punctuation rule the article rule sits beside is unchanged.
        self.assertEqual(norm("Maraudon: Foulspore Cavern"), "maraudon foulspore cavern")

    def test_finder_index_keys_dungeons_and_raids(self):
        index = self.guides.load_uimap_index(DATA_DIR)
        self.assertIsNotNone(index, "the client UiMap/LFGDungeons data is required")
        for name, map_id in GUIDE_LFG_NAME_MAPS.items():
            self.assertEqual(index["lfg_by_name"].get(name), map_id, name)
        for lfg_id, map_id in GUIDE_LFG_ID_MAPS.items():
            self.assertEqual(index["lfg_by_id"].get(lfg_id), map_id, "lfgid %d" % lfg_id)


if __name__ == "__main__":
    unittest.main()
