"""Acceptance: roadmap item 49's fact, proven with the CLI itself.

`LFGDungeons.db2` holds 67 `LFG_TYPE_RANDOM` (TypeID = 6) records and every one
of them has `MapID = -1`, which is why `LFGMgr::LoadLFGDungeons` drops all of
them (`GetMapDifficultyData(MapID, DifficultyID)` cannot resolve map -1) and the
finder's random pool is empty dataset-wide.

Pinned here so the LFG work (items 49/52) can measure its own effect:

    $ dev-tools/wowdb2/bin/wowdb2 find LFGDungeons --where TypeID=6 | wc -l
    67
    $ dev-tools/wowdb2/bin/wowdb2 find LFGDungeons --where TypeID=6
    (67 rows, every one MapID=-1)

This table is also the regression case for the generator: the DB2 file is
`LFGDungeons.db2` while the metadata is `LfgDungeonsMeta` / `LfgDungeonsLoadInfo`,
so a generator that infers the metadata name from the file name silently drops it.
"""

import collections
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(PACKAGE_DIR))
sys.path.insert(0, PACKAGE_DIR)

import wowdb2  # noqa: E402

CLI = os.path.join(PACKAGE_DIR, "bin", "wowdb2")
DATA_DIR = os.path.join(REPO, "data", "dbc", "enUS")
TYPE_RANDOM = 6
# The test reads the live client data, which each client build changes; only the random pool is pinned.
KNOWN_TYPE_IDS = {0, 1, 2, 4, 6}
RANDOM_POOL_SIZE = 67


class LfgRandomPoolTest(unittest.TestCase):
    def test_type_id_histogram_and_map_id(self):
        db2 = wowdb2.open_table("LFGDungeons")
        histogram = collections.Counter(record["TypeID"] for record in db2.records)
        self.assertEqual(sum(histogram.values()), len(db2.records))
        self.assertGreater(len(db2.records), 1000)
        self.assertLessEqual(set(histogram), KNOWN_TYPE_IDS)
        self.assertEqual(histogram[TYPE_RANDOM], RANDOM_POOL_SIZE)

        random_rows = db2.find(TypeID=TYPE_RANDOM)
        self.assertEqual(len(random_rows), 67)
        self.assertEqual({record["MapID"] for record in random_rows}, {-1})

    def test_cli_counts_67_random_rows(self):
        """The exact command from the roadmap: `find LFGDungeons --where TypeID=6`."""
        result = subprocess.run([CLI, "find", "LFGDungeons", "--where", "TypeID=6"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 67)
        self.assertIn("67 match(es)", result.stderr)
        self.assertEqual(result.stdout.count("MapID=-1"), 67)

    def test_difficulty_is_set_but_map_is_not(self):
        """The rows are not malformed: they carry a DifficultyID, so only the
        missing map keeps the core from loading them."""
        rows = wowdb2.open_table("LFGDungeons").find(TypeID=TYPE_RANDOM)
        for row in rows:
            self.assertEqual(row["MapID"], -1)
            self.assertGreaterEqual(row["DifficultyID"], 0)


if __name__ == "__main__":
    unittest.main()
