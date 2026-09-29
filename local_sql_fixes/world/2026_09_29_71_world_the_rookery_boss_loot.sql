-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_71_world_the_rookery_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 154 (d17/r14, 2026-09-29): "boss loot first, the other modern
-- dungeons' bosses next". This is The Rookery (map 2648), one of the ten
-- sampled maps that still have zero loot.
--
-- WHAT IS IN HERE, AND WHY ONLY THIS (the full reasoning is in
--   2026_09_29_70_world_ruby_life_pools_boss_loot.sql's header; the shape is
--   the same):
--   * `world.creature_questitem` (client Creature.db2) + `quest_objectives`
--     (Type 1) declare the (boss, item) pair below. The item id is the
--     client's, not invented.
--   * `creature_template_difficulty.LootID` is 0 and there is no
--     `creature_loot_template` row, so the declaration was unreachable;
--     section 1 assigns LootID = Entry (the Azure Vault convention), section 2
--     adds the row.
--   * Row shape Chance = 100 / QuestRequired = 1 / GroupId = 0 / 1 / 1 /
--     LootMode 1 is this DB's own idiom for a quest-item row (item 120's file,
--     `2026_09_27_04_world_creature_questitem_only_loot_rows.sql`): no source
--     in the three (reference-core SQL, `tdb/`, the client) carries a rate.
--     QuestRequired = 1 gates the roll to a player on the quest.
--   * GEAR IS ABSENT on purpose: no source in the three carries this dungeon's
--     boss gear (the client has no encounter-loot table at all); it is a
--     decision row, not authored here.
--   * Bosses the map does not spawn are not authored (they are decisions):
--     Voidstone Monstrosity 207207 and Stormguard Gorren 207205 have no
--     `creature` row in this DB, though the client's `DungeonEncounter` 2836 /
--     2861 name them for map 2648. Kyrioss 209230 is the only spawned boss.
--     Identity: client `DungeonEncounter` (MapID 2648) + spawned `creature`;
--     the guide's `bot_guide_step` kill rows name the same three. Confidence:
--     high.
-- ---------------------------------------------------------------------------

-- 1. LootID = Entry on every difficulty row of the spawned boss.
UPDATE `creature_template_difficulty`
   SET `LootID` = `Entry`
 WHERE `Entry` IN (209230)
   AND `LootID` <> `Entry`;

-- 2. The client's quest-item declaration.
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
    ((209230, 225741));
INSERT INTO `creature_loot_template`
    (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`)
VALUES
    (209230, 0, 225741, 100, 1, 1, 0, 1, 1, 'Kyrioss - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 209230; Chance 100 = item 120 idiom');
