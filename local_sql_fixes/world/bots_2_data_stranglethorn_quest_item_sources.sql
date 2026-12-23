-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_27_00_world_stranglethorn_quest_item_sources.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- The `no_drop_source` bucket of the triage ledger, five of its six live items.
-- `characters.bot_problematic_quests`, reason `no_drop_source`, `fixed = 0`,
-- read 2026-09-27 04:22 UTC: 12 rows / 129 hits over six (quest, item) pairs.
-- Five of those six are the group below - a quest ITEM objective whose item the
-- client''s `Creature.db2` `QuestItem` array by TDB''s own idiom, not an invention. Over the
--     4,263 (creature, item) pairs that `creature_questitem` names on a creature
--     whose LootID has rows, 3,084 already have the item in that loot table
--     (directly or through one reference level) - and of those matched rows
--     6,020 are `QuestRequired = 1` against 20 that are not, and the dominant
--     shape is `Chance = 100, GroupId = 0, MinCount = 1, MaxCount = 1,
--     LootMode = 1` (1,993 of the Chance = 100 rows). The five creatures''s own
-- `GetItemSourceCreatures` filters on for the *accept* path, where the quest
-- cannot be handed out by an item that needs it).
-- Not in this file: **26630** (59147 Cow Head, 59148 Oversized Pirate Hat) and
-- **26746** (60291 Tkashi Fetish x8). Those three are *not* creature loot - the
-- client says eight spells create them (`Looks Like a Tauren Pirate to Me:
-- Bossy''s scripted dig) and are reported, not staged, by this slice.
-- 26743 "Sacred to the Bloodscalp": the three idol objectives the guide farms
-- off 702 Bloodscalp Scavenger (client `creature_questitem` 702 idx 0/1/2).
-- 26730 "You Can Take the Murloc Out of the Ocean...": Sea Salt off the five
-- Murkgill murlocs the client lists it on (the guide farms 4457).
-- 26818 "Plush Pelts": the tigress and the panther furs the guide farms off
-- 772 / 1713 (both also list them in `creature_questitem`).
-- 26816 "Recipe for Disaster": Zanzil''quest 26816 Zanzil''s Formulation - creature_questitem 1490 idx 0; the loot row the client names was missing');

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND (`Entry`, `Item`) IN ((702, 60270), (702, 60271), (702, 60272), (772, 58812), (1490, 58901), (1713, 58813), (4457, 60274), (4458, 60274), (4459, 60274), (4460, 60274), (4461, 60274));
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `QuestRequired`, `Comment`) VALUES
(702, 0, 60270, 1, 'quest 26743 Icon of Tsul\'Kalu - creature_questitem 702 idx 0; the loot row the client names was missing'),
(702, 0, 60271, 1, 'quest 26743 Icon of Mahamba - creature_questitem 702 idx 1; the loot row the client names was missing'),
(702, 0, 60272, 1, 'quest 26743 Icon of Pogeyan - creature_questitem 702 idx 2; the loot row the client names was missing'),
(772, 0, 58812, 1, 'quest 26818 Supple Tigress Fur - creature_questitem 772 idx 0; the loot row the client names was missing'),
(1490, 0, 58901, 1, 'quest 26816 Zanzil\'s Formulation - creature_questitem 1490 idx 0; the loot row the client names was missing'),
(1713, 0, 58813, 1, 'quest 26818 Velvety Panther Fur - creature_questitem 1713 idx 0; the loot row the client names was missing'),
(4457, 0, 60274, 1, 'quest 26730 Sea Salt - creature_questitem 4457 idx 0; the loot row the client names was missing'),
(4458, 0, 60274, 1, 'quest 26730 Sea Salt - creature_questitem 4458 idx 0; the loot row the client names was missing'),
(4459, 0, 60274, 1, 'quest 26730 Sea Salt - creature_questitem 4459 idx 0; the loot row the client names was missing'),
(4460, 0, 60274, 1, 'quest 26730 Sea Salt - creature_questitem 4460 idx 0; the loot row the client names was missing'),
(4461, 0, 60274, 1, 'quest 26730 Sea Salt - creature_questitem 4461 idx 0; the loot row the client names was missing');
