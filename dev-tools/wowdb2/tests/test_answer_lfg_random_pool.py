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

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(PACKAGE_DIR))
sys.path.insert(0, PACKAGE_DIR)


CLI = os.path.join(PACKAGE_DIR, "bin", "wowdb2")
DATA_DIR = os.path.join(REPO, "data", "dbc", "enUS")
TYPE_RANDOM = 6
# The test reads the live client data, which each client build changes; only the random pool is pinned.
KNOWN_TYPE_IDS = {0, 1, 2, 4, 6}
RANDOM_POOL_SIZE = 67


class LfgRandomPoolTest(unittest.TestCase):
    def test_cli_counts_67_random_rows(self):
        """The exact command from the roadmap: `find LFGDungeons --where TypeID=6`."""
        result = subprocess.run([CLI, "find", "LFGDungeons", "--where", "TypeID=6"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 67)
        self.assertIn("67 match(es)", result.stderr)
        self.assertEqual(result.stdout.count("MapID=-1"), 67)

if __name__ == "__main__":
    unittest.main()
