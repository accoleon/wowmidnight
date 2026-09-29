-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_76_world_cinderbrew_meadery_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14, 2026-09-29): "boss loot first, the other modern
-- dungeons' bosses next". This is Cinderbrew Meadery (map 2661), one of the ten
-- sampled maps that still have zero loot.
--
-- WHAT IS IN HERE, AND WHY ONLY THIS (full reasoning:
--   2026_09_29_70_world_ruby_life_pools_boss_loot.sql's header):
--   * The client's `creature_questitem` + `quest_objectives` (Type 1) declare
--     the (boss, item) pairs below; no item id is invented.
--   * Section 1 assigns LootID = Entry (the Azure Vault convention); section 2
--     adds the rows. Both entries had LootID 0 and no table.
--   * Row shape Chance = 100 / QuestRequired = 1 / GroupId 0 / 1 / 1 /
--     LootMode 1 = the DB's own idiom for a quest-item row (item 120's file);
--     no rate exists in the three authoring sources.
--   * GEAR IS ABSENT on purpose (no source carries it). It is a decision row.
--   * Bosses/identity: the client's `DungeonEncounter` (MapID 2661) names
--     Brewmaster Aldryr 2900, I'pa 2929, Goldie Baronbottom 2930, Benk Buzzbee
--     2931. Spawned entries: 210271 Brew Master Aldryr, 222951 I'pa (the guide
--     says 210267), 218523 Goldie Baronbottom, 218002 Benk Buzzbee (the guide
--     says 218000). Only 210271 and 218002 carry the client's 225741
--     declaration. Confidence: high.
-- ---------------------------------------------------------------------------

-- 1. LootID = Entry on every difficulty row of each spawned boss.
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (210271, 218002)
   AND `LootID` <> `Entry`;

-- 2. The client's quest-item declarations.
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((210271, 225741), (218002, 225741));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (210271, 0, 225741, 100, 1, 1, 0, 1, 1, 'Brew Master Aldryr - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 210271; Chance 100 = item 120 idiom'),
    (218002, 0, 225741, 100, 1, 1, 0, 1, 1, 'Benk Buzzbee - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 218002; Chance 100 = item 120 idiom');
