"""Acceptance: a *localized* (`FT_STRING`) field decodes the whole string.

Roadmap item 70.  `wowdb2` read a regular-layout string field's distance as a
distance from the record's place *in the file*, but the loader reassembles the
file before it reads a string: every section's records go into one buffer and
then every section's string table (`DB2FileLoaderRegularImpl::LoadTableData`), and
the distance is measured from the field in *that* buffer
(`DB2FileLoaderRegularImpl::RecordGetString`).  The result was a start a few
bytes too far into the string table, so names came back as tail-ends of other
strings (`dom Dungeon (Dragonflight)` for `LFGDungeons` 2332, `fe` for
`SpellName` 325537) - one `record_size` for `LFGDungeons.db2`.

Provenance of the expected values.  The *names* are the running worldserver's own
decode, from two independent oracles, not from this reader:

* the core's `DBErrors.log` on the live stack, whose `Failed to load dungeon
  <Name> (Id: <id>), cant find areatrigger for map <map>` lines give the name the
  *core* decoded for 1210 (id, map) pairs - all 1210 equal this reader's decode
  after the fix and *none* did before it (command and numbers in the report);
    grep -h "cant find areatrigger" logs/worldserver/DBErrors.log* | sort -u
      # Failed to load dungeon Neltharus (Id: 2357), cant find areatrigger for map 2519
      # Failed to load dungeon Algeth'ar Academy (Id: 3119), cant find areatrigger for map 2526
* the server's own `hotfixes` mirror (SELECT-only), which is *sparse* - the
  worldserver only mirrors the rows a bot actually needed:
    docker exec wowmidnight-db mysql -uroot -ptrinitycore -N hotfixes -e \
      "SELECT ID,Name FROM spell_name;"      # 495 rows, all 495 equal to this reader
    docker exec wowmidnight-db mysql -uroot -ptrinitycore -N hotfixes -e \
      "SELECT ID,Name,MapID FROM lfg_dungeons;"   # 38 rows, all 38 equal
    docker exec wowmidnight-db mysql -uroot -ptrinitycore -N hotfixes -e \
      "SELECT ID,Directory,MapName FROM map;"     # 3 rows, equal (Directory and MapName)

The `LFGDungeons` id -> map pairing is roadmap items 49 + 52's entrance work
(`local_sql_fixes/world/2026_09_26_06_world_lfg_dragon_isles_entrances.sql`):
2332-2335/2498/3148 are The Azure Vault (2515) and 2356-2359/2440/3146 are
Neltharus (2519), and the LFG *name* is the map's name - which is the assertion
this test makes.
"""

import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import wowdb2  # noqa: E402

# SpellName: hotfixes.spell_name (all 495 rows checked; these are the ids the
# roadmap measured plus a spread of the mirror) and item 67's era spells, found
# by the effect-277 sweep that made the bug visible.
SPELL_NAMES = {
    740: "Tranquility",
    772: "Rend",
    7620: "Fishing",
    23065: "Throw Rock",
    23135: "Heavy Leather Ball",
    42650: "Army of the Dead",
    325537: "Selected Cataclysm",       # roadmap: decoded 'fe' before the fix
    325530: "Selected Pandaria",        # roadmap: decoded 'Ridge'
    452212: "Selected Dragonflight",    # roadmap: decoded 'DNT]'
}

# LFGDungeons: the core log / hotfixes.lfg_dungeons pairs that are not part of
# the entrance work below.
LFG_NAMES = {
    1533: "Timewalking Raid: Black Temple",
    1917: "Deceiver's Fall",
    3119: "Algeth'ar Academy",
    3245: "The Tidebound Grotto",
    3316: "The Soulcoilers",
}

# The entrance work's id -> (map, the name both LFGDungeons.db2 and Map.db2 carry)
ENTRANCES = {
    2515: ("The Azure Vault", (2332, 2333, 2334, 2335, 2498, 3148)),
    2519: ("Neltharus", (2356, 2357, 2358, 2359, 2440, 3146)),
}

# Map.db2 is the control - it decoded correctly before the fix too - and
# ItemSparse is the sparse layout, whose strings are inline in the record.
MAP_NAMES = {2515: "The Azure Vault", 2519: "Neltharus",
             2916: "Vaults of Atal'Utek", 2933: "Collegiate Calamity",
             3004: "The Venomous Abyss"}


class LocalizedNameTest(unittest.TestCase):
    def test_spell_names_decode_whole(self):
        """A localized NAME field must be the whole string, not a tail of one."""
        spells = wowdb2.open_table("SpellName")
        self.assertFalse(spells.file.sparse, "SpellName is the regular layout string table")
        for spell_id, name in sorted(SPELL_NAMES.items()):
            with self.subTest(spell=spell_id):
                row = spells.id(spell_id)
                self.assertIsNotNone(row, "SpellName.db2 has no row %d" % spell_id)
                self.assertEqual(row["Name"], name)

    def test_lfg_names_equal_the_map_names_of_the_entrance_work(self):
        """2332-2335/2498/3148 -> 2515 and 2356-2359/2440/3146 -> 2519, and the
        LFG name is the map's name in the client's own data."""
        lfg = wowdb2.open_table("LFGDungeons")
        maps = wowdb2.open_table("Map")
        for map_id, (name, dungeon_ids) in sorted(ENTRANCES.items()):
            with self.subTest(map=map_id):
                self.assertEqual(maps.id(map_id)["MapName"], name)
                for dungeon_id in dungeon_ids:
                    row = lfg.id(dungeon_id)
                    self.assertIsNotNone(row, "LFGDungeons.db2 has no row %d" % dungeon_id)
                    self.assertEqual(row["MapID"], map_id)
                    self.assertEqual(row["Name"], name)
        for dungeon_id, name in sorted(LFG_NAMES.items()):
            with self.subTest(dungeon=dungeon_id):
                self.assertEqual(lfg.id(dungeon_id)["Name"], name)

    def test_every_lfg_name_starts_where_a_string_starts(self):
        """The failure mode itself, across the whole table: a start that is a few
        bytes too far lands *inside* the string table's entries, so the decoded name
        does not begin after a NUL byte.  Before the fix 1733 of the table's 1806
        names failed this (and one pointed past the end of the file)."""
        lfg = wowdb2.open_table("LFGDungeons")
        file = lfg.file
        record_size = file.header["record_size"]
        offset = file.field_offset(0, 0)
        table_starts = set(section.file_offset + record_size * section.record_count
                           for section in file.sections if section.string_table_size)
        checked = 0
        for record in lfg.records:
            name = record["Name"]
            if not name:
                continue
            distance = struct.unpack_from("<I", file.data,
                                          file._record_offsets[record.index] + offset)[0]
            start, _end = file.string_position(record.index * record_size + offset + distance)
            self.assertIsNotNone(start, "id %s: %r has no string position" % (record.id, name))
            self.assertTrue(start in table_starts or (start > 0 and file.data[start - 1] == 0),
                            "id %s: %r (at %d) starts inside another string" % (record.id, name, start))
            checked += 1
        self.assertEqual(checked, len(lfg.records))

    def test_control_tables_are_unchanged(self):
        """Map.db2 (regular, but decoded correctly before) and ItemSparse.db2
        (sparse: strings are inline, so the buffer never applied to it)."""
        maps = wowdb2.open_table("Map")
        for map_id, name in sorted(MAP_NAMES.items()):
            with self.subTest(map=map_id):
                row = maps.id(map_id)
                self.assertEqual(row["MapName"], name)
                self.assertEqual(row["Directory"], str(map_id))
        sparse = wowdb2.open_table("ItemSparse")
        self.assertTrue(sparse.file.sparse)
        self.assertEqual(sparse.id(1357)["Display"], "Captain Sanders' Treasure Map")
        self.assertEqual(sparse.id(6948)["Display"], "Hearthstone")


if __name__ == "__main__":
    unittest.main()
