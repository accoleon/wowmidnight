-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_71_world_the_rookery_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14, 2026-09-29): "boss loot first, the other modern
-- dungeons''s header; the shape is
--   the same):
--   * `world.creature_questitem` (client Creature.db2) + `quest_objectives`
--     (Type 1) declare the (boss, item) pair below. The item id is the
--     client''s own idiom for a quest-item row (item 120''s
--     boss gear (the client has no encounter-loot table at all); it is a
--     decision row, not authored here.
--   * Bosses the map does not spawn are not authored (they are decisions):
--     Voidstone Monstrosity 207207 and Stormguard Gorren 207205 have no
--     `creature` row in this DB, though the client''s `bot_guide_step` kill rows name the same three. Confidence:
--     high.
-- 1. LootID = Entry on every difficulty row of the spawned boss.
-- 2. The client''Kyrioss - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 209230; Chance 100 = item 120 idiom');

DELETE FROM `creature_loot_template` WHERE `Entry`=209230 AND `ItemType`=0 AND `Item`=225741;
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `QuestRequired`, `Comment`) VALUES
(209230, 0, 225741, 1, 'Kyrioss - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 209230; Chance 100 = item 120 idiom');

DELETE FROM `creature_template_difficulty` WHERE `Entry`=209230;
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `LootID`, `StaticFlags1`, `VerifiedBuild`) VALUES
(209230, 0, 2, 2, 2973, 35, 238475, 2097256, 128, 209230, 805306368, 56421);
