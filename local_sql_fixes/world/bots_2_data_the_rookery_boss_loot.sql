-- local_sql_fixes/world/2026_09_29_71_world_the_rookery_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154: "boss loot first, the other modern
-- dungeons' bosses next". This is The Rookery (map 2648), one of the ten
-- sampled maps that still have zero loot.
-- 1. LootID = Entry on every difficulty row of the spawned boss.
-- 2. The client's quest-item declaration.

DELETE FROM `creature_loot_template` WHERE `Entry`=209230 AND `ItemType`=0 AND `Item`=225741;
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `QuestRequired`, `Comment`) VALUES
(209230, 0, 225741, 1, 'Kyrioss - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 209230; Chance 100 = item 120 idiom');

DELETE FROM `creature_template_difficulty` WHERE `Entry`=209230;
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `LootID`, `StaticFlags1`, `VerifiedBuild`) VALUES
(209230, 0, 2, 2, 2973, 35, 238475, 2097256, 128, 209230, 805306368, 56421);
