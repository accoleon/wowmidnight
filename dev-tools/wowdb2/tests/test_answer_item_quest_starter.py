"""Acceptance: the question that started this tool, and the effect chain.

`wowdb2 quest 26353` / `wowdb2 find ItemXItemEffect --where ItemID=...`

Provenance of every expectation: `data/dbc/enUS/*.db2` (this checkout) and, where
a server fact is involved, the running worldserver's own oracle

    printf 'lookup item id 1357\\n' | timeout 25 script -qec \
        "docker attach wowmidnight-worldserver" /dev/null
    TC> 1357 - Captain Sanders' Treasure Map

The chain the roadmap assumed for item 1357 does *not* exist in this client
build (see `test_item_1357_has_no_quest_start_spell`); its actual quest link is
`ItemSparse.StartQuestID`, and the SPELL_EFFECT_QUEST_START machinery is proven
separately on item 127003 (quest 38443).
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import wowdb2  # noqa: E402

QUEST_START_EFFECT = 150  # SPELL_EFFECT_QUEST_START


class QuestStarterTest(unittest.TestCase):
    def test_item_1357_starts_quest_26353(self):
        """`wowdb2 item 1357` + `wowdb2 quest 26353`: the item is the starter."""
        sparse = wowdb2.open_table("ItemSparse")
        item = sparse.id(1357)
        self.assertIsNotNone(item, "ItemSparse.db2 has no row 1357")
        self.assertEqual(item["Display"], "Captain Sanders' Treasure Map")
        self.assertEqual(item["StartQuestID"], 26353)
        self.assertEqual(item["OverallQualityID"], 1)
        self.assertEqual(wowdb2.open_table("Item").id(1357)["ClassID"], 12)  # Quest

        starters = [row.id for row in sparse.find(StartQuestID=26353)]
        self.assertEqual(starters, [1357])

    def test_quest_start_spell_chain(self):
        """ItemEffect -> SpellID -> SpellEffect(Effect=150) -> the quest it starts.

        `wowdb2 find ItemXItemEffect --where ItemID=127003` -> ItemEffectID 25501
        `wowdb2 get ItemEffect --id 25501`                -> SpellID 185907
        `wowdb2 find SpellEffect --where SpellID=185907 --where Effect=150`
        """
        links = wowdb2.open_table("ItemXItemEffect")
        link = [row for row in links.find(ItemID=127003)]
        self.assertEqual([row["ItemEffectID"] for row in link], [25501])

        effect = wowdb2.open_table("ItemEffect").id(25501)
        self.assertIsNotNone(effect, "ItemEffect.db2 has no row 25501")
        self.assertEqual(effect["SpellID"], 185907)

        spell_effects = wowdb2.open_table("SpellEffect").find(SpellID=185907, Effect=QUEST_START_EFFECT)
        self.assertTrue(spell_effects, "no SPELL_EFFECT_QUEST_START row for spell 185907")
        self.assertEqual([row["EffectMiscValue1"] for row in spell_effects], [38443])

        # and the whole chain answers the "which item starts quest 38443" question
        starters = [row.id for row in wowdb2.open_table("ItemSparse").find(StartQuestID=38443)]
        self.assertNotIn(127003, starters)  # this one starts the quest through the spell only

    def test_item_1357_has_no_quest_start_spell(self):
        """The roadmap's literal chain for item 1357 is absent from this build.

        Pinned deliberately: if a future client build adds either link, this test
        fails and the reader (or the roadmap note) must be revisited.
        """
        links = [row.id for row in wowdb2.open_table("ItemXItemEffect").find(ItemID=1357)]
        self.assertEqual(links, [], "item 1357 now has item effects")

        quest_start = wowdb2.open_table("SpellEffect").find(Effect=QUEST_START_EFFECT,
                                                            EffectMiscValue1=26353)
        self.assertEqual(quest_start, [], "quest 26353 now has a SPELL_EFFECT_QUEST_START spell")


if __name__ == "__main__":
    unittest.main()
