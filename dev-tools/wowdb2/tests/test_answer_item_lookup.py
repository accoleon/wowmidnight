"""Acceptance: an ItemSparse name/quality/class lookup, cross-checked.

`wowdb2 item <id>` (the dump session 5 wished existed).

Provenance: the *names* come from the running worldserver's own oracle

    printf 'lookup item id 1357\\n' | timeout 25 script -qec \
        "docker attach wowmidnight-worldserver" /dev/null
    TC> 1357 - Captain Sanders' Treasure Map
    TC> 6948 - Hearthstone
    TC> 165657 - Free T-Shirt

The *quality/class/subclass/inventory* columns are additionally cross-checked
against the server's own mirrored decode (SELECT-only):

    docker exec wowmidnight-db mysql -uroot -ptrinitycore -N --raw -e \
      "SELECT ID,Display,OverallQualityID,ItemLevel,StartQuestID FROM hotfixes.item_sparse;"
      # 561 of 563 rows equal to this reader's decode (the 2 absent ids are
      # hotfix-only rows: 208392, 242709 - not in ItemSparse.db2 at all)
    docker exec wowmidnight-db mysql -uroot -ptrinitycore -N --raw -e \
      "SELECT ID,ClassID,SubclassID,InventoryType,IconFileDataID FROM hotfixes.item;"
      # 561 of 561 rows equal

The values below are the intersection of both sources, so this test keeps
working without a database.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import wowdb2  # noqa: E402

# item id -> (name, quality (OverallQualityID), class, subclass, inventory type)
ITEMS = {
    1357: ("Captain Sanders' Treasure Map", 1, 12, 0, 0),
    6948: ("Hearthstone", 1, 15, 0, 0),
    165657: ("Free T-Shirt", 3, 15, 3, 0),
    167081: ("Bold Yellow Shirt", 2, 4, 0, 4),      # from hotfixes.item_sparse / hotfixes.item
}


class ItemLookupTest(unittest.TestCase):
    def test_item_sparse_name_quality_class(self):
        sparse = wowdb2.open_table("ItemSparse")
        item = wowdb2.open_table("Item")
        for item_id, (name, quality, item_class, subclass, inventory) in sorted(ITEMS.items()):
            with self.subTest(item=item_id):
                row = sparse.id(item_id)
                self.assertIsNotNone(row, "ItemSparse.db2 has no row %d" % item_id)
                self.assertEqual(row["Display"], name)
                self.assertEqual(row["OverallQualityID"], quality)
                base = item.id(item_id)
                self.assertIsNotNone(base, "Item.db2 has no row %d" % item_id)
                self.assertEqual(base["ClassID"], item_class)
                self.assertEqual(base["SubclassID"], subclass)
                self.assertEqual(base["InventoryType"], inventory)

    def test_strings_are_localised_names_not_offsets(self):
        """A regression guard for the string decoder: the name must be the string
        the record points at, not the raw uint32 distance it stores."""
        sparse = wowdb2.open_table("ItemSparse")
        self.assertEqual(sparse.id(6948)["Display"], "Hearthstone")
        # ItemSparse is the sparse layout: strings are inline in the record
        self.assertTrue(sparse.file.sparse)


if __name__ == "__main__":
    unittest.main()
