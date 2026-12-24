-- local_sql_fixes/world/2026_09_29_72_world_priory_of_the_sacred_flame_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154: "boss loot first, the other modern
-- dungeons' bosses next". This is Priory of the Sacred Flame (map 2649), one of
-- the ten sampled maps that still have zero loot.
-- WHAT IS IN HERE, AND WHY ONLY THIS (full reasoning:
-- 2026_09_29_70_world_ruby_life_pools_boss_loot.sql's header):
-- * `world.creature_questitem` (client Creature.db2) + `quest_objectives`
-- (Type 1) declare the (boss, item) pairs below; no item id is invented.
-- * LootID is 0 for all three bosses and no `creature_loot_template` row
-- exists, so section 1 assigns LootID = Entry (the Azure Vault convention)
-- and section 2 adds the client's rows.
-- * Row shape Chance = 100 / QuestRequired = 1 / GroupId = 0 / 1 / 1 /
-- LootMode 1 = the DB's own idiom for a quest-item row;
-- no rate exists in the three authoring sources. QuestRequired = 1 gates
-- the roll to a player on the quest.
-- * GEAR IS ABSENT on purpose (no source carries it; the client has no
-- encounter-loot table). It is a decision row.
-- * Bosses: the client's `DungeonEncounter` (MapID 2649) names Baron Braunpyke
-- 2835, Captain Dailcry 2847, Prioress Murrpray 2848; all three are spawned
-- (`creature` 207939, 207946, 207940 x2) and all three carry the client's
-- 225741 declaration. The guide's `bot_guide_step` kill rows name the same
-- three. Confidence: high.
-- 1. LootID = Entry on every difficulty row of each spawned boss.
-- 2. The client's quest-item declarations.

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND `Item`=225741 AND `Entry` IN (207939, 207940, 207946);
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `QuestRequired`, `Comment`) VALUES
(207939, 0, 225741, 1, 'Baron Braunpyke - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 207939; Chance 100 = item 120 idiom'),
(207940, 0, 225741, 1, 'Prioress Murrpray - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 207940; Chance 100 = item 120 idiom'),
(207946, 0, 225741, 1, 'Captain Dailcry - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 207946; Chance 100 = item 120 idiom');

DELETE FROM `creature_template_difficulty` WHERE `Entry` IN (207939, 207940, 207946);
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `LootID`, `StaticFlags1`, `VerifiedBuild`) VALUES
(207939, 0, 0, 0, 0, 0, 35, 237172, 270532712, 128, 207939, 0, 0),
(207939, 1, 2, 2, 2976, 10, 35, 273465, 270532712, 128, 207939, 268435456, 56421),
(207939, 2, 2, 2, 2720, 10, 35, 273466, 270532712, 128, 207939, 268435456, 56421),
(207940, 0, 0, 0, 0, 0, 35, 237173, 270532712, 128, 207940, 0, 0),
(207940, 1, 2, 2, 2976, 10, 40, 277909, 270532712, 128, 207940, 268435456, 56421),
(207940, 2, 2, 2, 2720, 10, 40, 277910, 270532712, 128, 207940, 268435456, 56421),
(207946, 0, 0, 0, 0, 0, 35, 237179, 270534760, 128, 207946, 0, 0),
(207946, 1, 2, 2, 2976, 10, 35, 274145, 270534760, 128, 207946, 268435456, 56421),
(207946, 2, 2, 2, 2720, 10, 35, 274146, 270534760, 128, 207946, 268435456, 56421);
