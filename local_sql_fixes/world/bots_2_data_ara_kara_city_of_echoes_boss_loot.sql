-- local_sql_fixes/world/2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154: "boss loot first, the other modern
-- dungeons' bosses next". This is Ara-Kara, City of Echoes (map 2660), one of
-- the ten sampled maps that still have zero loot.
-- WHAT IS IN HERE, AND WHY ONLY THIS (full reasoning:
-- 2026_09_29_70_world_ruby_life_pools_boss_loot.sql's header):
-- * The client's `creature_questitem` + `quest_objectives` (Type 1) declare
-- the (boss, item) pairs below; no item id is invented.
-- * Section 1 assigns LootID = Entry (the Azure Vault convention); section 2
-- adds the rows. Both entries had LootID 0 and no table.
-- * Row shape Chance = 100 / QuestRequired = 1 / GroupId 0 / 1 / 1 /
-- LootMode 1 = the DB's own idiom for a quest-item row;
-- no rate exists in the three authoring sources.
-- * GEAR IS ABSENT on purpose (no source carries it). It is a decision row.
-- * NOT INCLUDED, on purpose: 225950 (quest 83719 Those Are Chitin Words),
-- 226135 (83720 Venom? More Like Get 'Em) and 226136 (83721 A Small
-- Ocean's Worth of Blood) are declared on this map's *trash* (Engorged
-- Crawler 214840, Trilling Attendant 216293, Bloodstained Assistant 216333,
-- Ravenous Crawler 216336, Hulking Bloodguard 216338, Sentry Stagshell
-- 216340, Jabbing Flyer 216341, ...) and on *no* boss here - the trash-loot
-- decision, not this file.
-- * Bosses/identity: the client's `DungeonEncounter` (MapID 2660) names
-- Ki'katal the Harvester 2901, Anub'zekt 2906, Avanoxx 2926. Spawned:
-- 215407 Ki'katal, 215405 Anub'zekt; Avanoxx 213179 has no spawn (decision
-- row). Identity confidence: high.
-- * ANOMALY, recorded not fixed: 224552 "Rasha'nan" (the client's Dawnbreaker
-- boss, encounter 2839 on map 2662) is spawned twice on THIS map (guid
-- 10003735 / 10003757, zone 15093). It carries no quest-item declaration
-- and no loot row, so nothing is authored for it; the stray spawn is a
-- separate data question.
-- 1. LootID = Entry on every difficulty row of each spawned boss.
-- 2. The client's quest-item declarations.

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND `Item`=225741 AND `Entry` IN (215405, 215407);
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `QuestRequired`, `Comment`) VALUES
(215405, 0, 225741, 1, 'Anub\'zekt - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 215405; Chance 100 = item 120 idiom'),
(215407, 0, 225741, 1, 'Ki\'katal the Harvester - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 215407; Chance 100 = item 120 idiom');

DELETE FROM `creature_template_difficulty` WHERE `Entry` IN (215405, 215407);
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `LootID`, `StaticFlags1`, `VerifiedBuild`) VALUES
(215405, 0, 2, 2, 2977, 0, 35, 264879, 2097256, 65664, 215405, 268435456, 56819),
(215407, 0, 0, 0, 0, 0, 40, 264881, 2097256, 128, 215407, 0, 0),
(215407, 1, 2, 2, 2977, 10, 40, 280400, 2097256, 128, 215407, 268435456, 56819),
(215407, 2, 0, 0, 0, 10, 40, 280401, 2097256, 128, 215407, 0, 0);
