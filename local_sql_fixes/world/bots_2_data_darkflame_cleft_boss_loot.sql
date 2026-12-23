-- local_sql_fixes/world/2026_09_29_73_world_darkflame_cleft_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154: "boss loot first, the other modern
-- dungeons' bosses next". This is Darkflame Cleft (map 2651), one of the ten
-- sampled maps that still have zero loot.
-- WHAT IS IN HERE, AND WHY ONLY THIS (full reasoning:
-- 2026_09_29_70_world_ruby_life_pools_boss_loot.sql's header):
-- * The client's `creature_questitem` + `quest_objectives` (Type 1) declare
-- the (boss, item) pairs below; no item id is invented.
-- * Section 1 assigns LootID = Entry (the Azure Vault convention); section 2
-- adds the rows. Both bosses had LootID 0 and no table.
-- * Row shape Chance = 100 / QuestRequired = 1 / GroupId 0 / 1 / 1 /
-- LootMode 1 = the DB's own idiom for a quest-item row;
-- no rate exists in the three authoring sources.
-- * GEAR IS ABSENT on purpose (no source carries it). It is a decision row.
-- * STALE GUIDE IDS, corrected here: the compiled guide names Ol' Waxbeard
-- 210149 and The Candle King 222096, but the spawned entries are 210153
-- "Ol' Waxbeard" and 208745 "The Candle King" (the client's
-- `DungeonEncounter` MapID 2651 names the same four encounters). The
-- identity used below is the spawned entry + name, not the guide id.
-- * NOT AUTHORED (decisions): Blazikon 208743 and The Darkness 210797 have no
-- `creature` spawn on this map at all (the client names their encounters
-- 2826 / 2788), so there is nothing to key a row to. Identity confidence:
-- high for the two spawned bosses, noted-uncertain for the two unspawned.
-- 1. LootID = Entry on every difficulty row of each spawned boss.
-- 2. The client's quest-item declarations.

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND `Item`=225741 AND `Entry` IN (208745, 210153);
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `QuestRequired`, `Comment`) VALUES
(208745, 0, 225741, 1, 'The Candle King - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 208745; Chance 100 = item 120 idiom'),
(210153, 0, 225741, 1, 'Ol\' Waxbeard - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 210153; Chance 100 = item 120 idiom');

DELETE FROM `creature_template_difficulty` WHERE `Entry` IN (208745, 210153);
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `LootID`, `StaticFlags1`, `VerifiedBuild`) VALUES
(208745, 0, 2, 2, 2718, 0, 35, 237981, 2097256, 128, 208745, 268435456, 56647),
(208745, 1, 0, 0, 2718, 10, 35, 237981, 2097256, 128, 208745, 0, 66709),
(208745, 2, 0, 0, 2720, 10, 35, 237981, 2097256, 128, 208745, 0, 66709),
(208745, 23, 2, 2, 1279, 0, 1, 0, 0, 0, 208745, 268435456, 59679),
(210153, 0, 2, 2, 2718, 0, 25, 257929, 2097256, 65664, 210153, 268435456, 56647);
