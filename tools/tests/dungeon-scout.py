#!/usr/bin/env python3
"""Offline unit test for tools/dungeon-scout's pure kickable/ranking helpers.

No DB, no DB2, no network: the tool keeps its CLI frameworks behind lazy imports precisely so
this test can load it with the standard library alone. The DB-backed acceptance lives in the
roadmap item and its committed evidence.
"""

import importlib.util
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "dungeon-scout" / "dungeon-scout"


def load_tool():
    loader = SourceFileLoader("dungeon_scout_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


ds = load_tool()


class KickableTest(unittest.TestCase):
    CASTS = {1: 3000, 2: 0}

    def test_timed_spell_is_kickable(self):
        self.assertEqual(ds.kickable_kind(1, 0, 1, self.CASTS), "3000ms")

    def test_channelled_spell_is_kickable(self):
        self.assertEqual(ds.kickable_kind(2, 0x40, 1, self.CASTS), "chan")

    def test_channel_wins_over_cast_time(self):
        self.assertEqual(ds.kickable_kind(1, 0x4, 1, self.CASTS), "chan")

    def test_silence_immunity_is_not_kickable(self):
        self.assertIsNone(ds.kickable_kind(1, 0, 0, self.CASTS))

    def test_instant_direct_spell_is_not_kickable(self):
        self.assertIsNone(ds.kickable_kind(2, 0, 1, self.CASTS))

    def test_unknown_cast_time_index_is_not_kickable(self):
        self.assertIsNone(ds.kickable_kind(9, 0, 1, self.CASTS))


class SpawnDifficultyTest(unittest.TestCase):
    def test_list_contains_difficulty(self):
        self.assertTrue(ds.spawn_matches_difficulty("1,2,8", 1))
        self.assertFalse(ds.spawn_matches_difficulty("1,2,8", 3))

    def test_zero_is_difficulty_none_not_all(self):
        self.assertFalse(ds.spawn_matches_difficulty("0", 1))

    def test_empty_never_spawns(self):
        self.assertFalse(ds.spawn_matches_difficulty("", 1))


class RankTest(unittest.TestCase):
    def test_nearest_caster_first_then_uncastable_last(self):
        rows = [{"dungeon": 1, "nearest_yd": 12.0},
                {"dungeon": 3, "nearest_yd": None},
                {"dungeon": 2, "nearest_yd": 3.0}]
        self.assertEqual([r["dungeon"] for r in ds.rank_finders(rows)], [2, 1, 3])

    def test_tie_breaks_by_dungeon_id(self):
        rows = [{"dungeon": 9, "nearest_yd": 5.0}, {"dungeon": 4, "nearest_yd": 5.0}]
        self.assertEqual([r["dungeon"] for r in ds.rank_finders(rows)], [4, 9])


class RadiusTest(unittest.TestCase):
    def test_inside(self):
        self.assertTrue(ds.within_radius((0.0, 0.0, 0.0), (3.0, 4.0, 0.0), 5.0))

    def test_outside(self):
        self.assertFalse(ds.within_radius((0.0, 0.0, 0.0), (3.0, 4.0, 0.0), 4.9))


if __name__ == "__main__":
    unittest.main(verbosity=2)
