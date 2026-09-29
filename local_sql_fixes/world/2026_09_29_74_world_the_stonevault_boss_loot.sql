-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_74_world_the_stonevault_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14, 2026-09-29): "boss loot first, the other modern
-- dungeons' bosses next". This is The Stonevault (map 2652), one of the ten
-- sampled maps that still have zero loot.
--
-- WHAT IS IN HERE, AND WHY ONLY THIS (full reasoning:
--   2026_09_29_70_world_ruby_life_pools_boss_loot.sql's header):
--   * The client's `creature_questitem` + `quest_objectives` (Type 1) declare
--     the (boss, item) pairs below; no item id is invented.
--   * Section 1 assigns LootID = Entry (the Azure Vault convention); section 2
--     adds the rows. Every entry below had LootID 0 and no table.
--   * Row shape Chance = 100 / QuestRequired = 1 / GroupId 0 / 1 / 1 /
--     LootMode 1 = the DB's own idiom for a quest-item row (item 120's file);
--     no rate exists in the three authoring sources.
--   * GEAR IS ABSENT on purpose (no source carries it). It is a decision row.
--   * Bosses/identity: the client's `DungeonEncounter` (MapID 2652) names
--     E.D.N.A. 2854, Skarmorak 2880, "Master Machinists" 2888 (the Brokk +
--     Dorlita pair) and Void Speaker Eirich 2883. Spawned entries: 210108
--     E.D.N.A., 210156 Skarmorak, 213217 Speaker Brokk, 213216 Speaker Dorlita,
--     213119 Void Speaker Eirich. The guide's stale ids 221586/219440
--     (Speaker Dorlita / Void Speaker Eirich) are NOT used. The client declares
--     225741 on four of the five (Speaker Dorlita 213216 carries no quest
--     item). Confidence: high.
-- ---------------------------------------------------------------------------

-- 1. LootID = Entry on every difficulty row of each spawned boss.
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (210108, 210156, 213119, 213217)
   AND `LootID` <> `Entry`;

-- 2. The client's quest-item declarations.
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((210108, 225741), (210156, 225741), (213119, 225741), (213217, 225741));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (210108, 0, 225741, 100, 1, 1, 0, 1, 1, 'E.D.N.A. - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 210108; Chance 100 = item 120 idiom'),
    (210156, 0, 225741, 100, 1, 1, 0, 1, 1, 'Skarmorak - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 210156; Chance 100 = item 120 idiom'),
    (213119, 0, 225741, 100, 1, 1, 0, 1, 1, 'Void Speaker Eirich - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 213119; Chance 100 = item 120 idiom'),
    (213217, 0, 225741, 100, 1, 1, 0, 1, 1, 'Speaker Brokk - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 213217; Chance 100 = item 120 idiom');
