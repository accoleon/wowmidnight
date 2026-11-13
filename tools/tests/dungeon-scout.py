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


class SpellConstantsTest(unittest.TestCase):
    def test_extracts_each_assignment_in_source_order(self):
        text = ("enum Spells\n{\n"
                "    SPELL_FIREBALL      = 12466, // starts 1-2 secs from pull\n"
                "    SPELL_OVERHEAT      = 86633,\n"
                "    SPELL_RAIN_OF_FIRE  = 86636\n"
                "};\n")
        self.assertEqual(ds.extract_spell_constants(text),
                         [("FIREBALL", 12466), ("OVERHEAT", 86633), ("RAIN_OF_FIRE", 86636)])

    def test_ignores_declarations_without_an_assignment(self):
        text = "SPELL_X;\n#define SPELL_Y 5\nDoCast(SPELL_Z);\nSPELL_BARE = SPELL_X;\n"
        self.assertEqual(ds.extract_spell_constants(text), [])

    def test_empty_text(self):
        self.assertEqual(ds.extract_spell_constants(""), [])


class TuningPercentTest(unittest.TestCase):
    def test_fraction_of_total(self):
        self.assertAlmostEqual(ds.tuning_percent(1, 3), 100.0 / 3)

    def test_zero_total_is_zero_not_a_division_error(self):
        self.assertEqual(ds.tuning_percent(0, 0), 0.0)

    def test_all_mismatched_is_one_hundred(self):
        self.assertEqual(ds.tuning_percent(7, 7), 100.0)


class AuditSpawnsTest(unittest.TestCase):
    # (entry, difficulty) -> ContentTuningID; 1199 is a fixed level-35 band outside the 7-30 finder.
    CTD = {(10, 1): 1199, (20, 1): 1199, (30, 1): 202}
    BANDS = {1199: (35, 35), 202: (7, 30)}

    def test_holiday_spawn_excluded_from_both_counts(self):
        total, mism, cts, examples = ds.audit_spawns(
            [(10, False), (20, True), (30, False)], 1, 7, 30, self.CTD, self.BANDS)
        self.assertEqual(total, 2)
        self.assertEqual(mism, 1)
        self.assertEqual(dict(cts), {1199: 1})
        self.assertEqual(examples, {10: 1199})

    def test_every_spawn_counts_not_each_entry_once(self):
        total, mism, cts, _examples = ds.audit_spawns(
            [(10, False)] * 3, 1, 7, 30, self.CTD, self.BANDS)
        self.assertEqual((total, mism), (3, 3))
        self.assertEqual(dict(cts), {1199: 3})

    def test_untuned_spawn_counts_in_the_denominator_only(self):
        total, mism, _cts, _examples = ds.audit_spawns(
            [(99, False)], 1, 7, 30, self.CTD, self.BANDS)
        self.assertEqual((total, mism), (1, 0))

    def test_in_band_spawn_is_not_mismatched(self):
        total, mism, _cts, _examples = ds.audit_spawns(
            [(30, False)], 1, 7, 30, self.CTD, self.BANDS)
        self.assertEqual((total, mism), (1, 0))


class RedirectTest(unittest.TestCase):
    # ParentContentTuningID 202: (parent, OrderIndex, RedirectEnum, RedirectContentTuningID)
    ROWS = [(202, 0, 0, 1902), (202, 2, 13, 3011), (202, 1, 34, 5087)]
    RED = ds.build_redirects(ROWS)

    def test_bit_zero_redirects_202(self):
        self.assertEqual(ds.redirect_ct(202, self.RED, [1]), 1902)

    def test_empty_flags_leave_the_id(self):
        self.assertEqual(ds.redirect_ct(202, self.RED, []), 202)

    def test_unrelated_id_unchanged(self):
        self.assertEqual(ds.redirect_ct(999, self.RED, [1]), 999)

    def test_enum_beyond_the_vector_is_skipped(self):
        red = ds.build_redirects([(202, 1, 34, 5087)])
        self.assertEqual(ds.redirect_ct(202, red, [0xFFFFFFFF]), 202)
        self.assertEqual(ds.redirect_ct(202, red, [0, 4]), 5087)

    def test_order_index_descending_wins(self):
        # bits 0 and 13 both set: OrderIndex 2 (enum 13) beats OrderIndex 0 (enum 0)
        self.assertEqual(ds.redirect_ct(202, self.RED, [(1 << 0) | (1 << 13)]), 3011)

    def test_no_chained_redirect(self):
        red = ds.build_redirects([(1, 0, 0, 2), (2, 0, 0, 3)])
        self.assertEqual(ds.redirect_ct(1, red, [1]), 2)

    def test_parse_bits(self):
        self.assertEqual(ds.parse_redirect_bits("0"), [1])
        self.assertEqual(ds.parse_redirect_bits("0,5"), [33])
        self.assertEqual(ds.parse_redirect_bits("34"), [0, 4])
        self.assertEqual(ds.parse_redirect_bits("none"), [])
        self.assertEqual(ds.parse_redirect_bits(""), [])

    def test_label_shows_the_redirect(self):
        self.assertEqual(ds.ct_label(202, self.RED, [1]), "202->1902")
        self.assertEqual(ds.ct_label(202, self.RED, []), "202")


class BandTest(unittest.TestCase):
    def test_1902_prev_expansion_max(self):
        self.assertEqual(ds.band_of(7, 0, 1, 3), (7, 81))

    def test_type_two_adds_expansion_cap(self):
        self.assertEqual(ds.band_of(10, 0, 0, 2), (10, 90))

    def test_type_one_min_adds_one(self):
        self.assertEqual(ds.band_of(9, 1, 30, 0), (10, 30))

    def test_clamped_to_one_and_max_level(self):
        self.assertEqual(ds.band_of(0, 0, 0, 0), (1, 1))
        self.assertEqual(ds.band_of(5, 0, 100, 2), (5, 123))


class RedirectedAuditTest(unittest.TestCase):
    RED = ds.build_redirects([(202, 0, 0, 1902)])
    BANDS = {202: (7, 30), 1902: (7, 81)}
    CTD = {(10, 1): 202}

    def test_out_of_band_before_redirect_is_in_band_after(self):
        # finder band 40-60: 202 (7-30) mismatches; redirected to 1902 (7-81) it overlaps
        before = ds.audit_spawns([(10, False)], 1, 40, 60, self.CTD, self.BANDS)
        after = ds.audit_spawns([(10, False)], 1, 40, 60, self.CTD, self.BANDS, self.RED, [1])
        none = ds.audit_spawns([(10, False)], 1, 40, 60, self.CTD, self.BANDS, self.RED, [])
        self.assertEqual((before[0], before[1]), (1, 1))
        self.assertEqual((after[0], after[1]), (1, 0))
        self.assertEqual((none[0], none[1]), (1, 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
