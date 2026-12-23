-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_78_world_eco_dome_aldani_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14, 2026-09-29): "boss loot first, the other modern
-- dungeons' bosses next". This is Eco-Dome Al'dani (map 2830, Midnight), one of
-- the ten sampled maps that still have zero loot.
-- WHAT IS IN HERE, AND WHY ONLY THIS (full reasoning:
--   2026_09_29_70_world_ruby_life_pools_boss_loot.sql''s `creature_questitem` + `quest_objectives` (Type 1) declare
--     the (boss, item) pair below; no item id is invented.
--   * Section 1 assigns LootID = Entry (the Azure Vault convention); section 2
--     adds the row. The entry had LootID 0 and no table.
--   * Row shape Chance = 100 / QuestRequired = 1 / GroupId 0 / 1 / 1 /
--     LootMode 1 = the DB's own idiom for a quest-item row (item 120's file);
--     no rate exists in the three authoring sources.
--   * GEAR IS ABSENT on purpose (no source carries it). It is a decision row.
--   * Bosses/identity: the client''bat and A''wazj; Taah''s Soul-Scribe id 247283 is not the spawned one
--     (239058 Soul-Scribe is spawned but carries no quest-item declaration).
--     Only Azhiccar carries 225741. Confidence: high.
-- 1. LootID = Entry on every difficulty row of the spawned boss.
-- 2. The client''Azhiccar - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 234893; Chance 100 = item 120 idiom');

DELETE FROM `creature_loot_template` WHERE `Entry`=234893 AND `ItemType`=0 AND `Item`=225741;
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `QuestRequired`, `Comment`) VALUES
(234893, 0, 225741, 1, 'Azhiccar - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 234893; Chance 100 = item 120 idiom');

DELETE FROM `creature_template_difficulty` WHERE `Entry`=234893;
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `LootID`, `StaticFlags1`, `VerifiedBuild`) VALUES
(234893, 0, 0, 0, 0, 0, 31.5, 313601, 2097256, 128, 234893, 0, 0),
(234893, 1, 2, 2, 2718, 10, 31.5, 313601, 2097256, 128, 234893, 805306624, 62493),
(234893, 2, 2, 2, 2720, 10, 31.5, 313601, 2097256, 128, 234893, 805306624, 62493),
(234893, 23, 2, 2, 2722, 10, 31.5, 313601, 2097256, 128, 234893, 805306624, 62493);
