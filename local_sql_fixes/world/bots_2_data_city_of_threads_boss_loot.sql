-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_77_world_city_of_threads_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14, 2026-09-29): "boss loot first, the other modern
-- dungeons''s header):
--   * The client''s own idiom for a quest-item row (item 120''s *trash* (Hollows Resident 219983,
--     Ascended Aristocrat 220004, Reposing Knight 220037, Sureki Venomblade
--     220193, Sureki Silkbinder 220195, Herald of Ansurek 220196, Royal
--     Swarmguard 220197, Battle Scarab 220199, ...) as well as on Orator
--     Krix'vizk - a trash-loot decision, not this file's.
--   * Bosses/identity: the client''vizk 2907, "Fangs of the Queen" 2908 (the
--     Nx + Vx pair) and Izo, the Grand Splicer 2909. Spawned: 216320, 216619,
--     216648 Nx, 216649 Vx, 216658 Izo. The guide also lists Kx 216582, which
--     has no spawn here. 225741 is declared on 216320 / 216619 / 216648 /
--     216658 (not on Vx). Confidence: high.
-- 1. LootID = Entry on every difficulty row of each spawned boss.
-- 2. The client''The Coaglamation - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 216320; Chance 100 = item 120 idiom''Orator Krix''vizk - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 216619; Chance 100 = item 120 idiom''Nx - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 216648; Chance 100 = item 120 idiom''Izo, the Grand Splicer - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 216658; Chance 100 = item 120 idiom');

DELETE FROM `creature_loot_template` WHERE `ItemType`=0 AND `Item`=225741 AND `Entry` IN (216320, 216619, 216648, 216658);
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `QuestRequired`, `Comment`) VALUES
(216320, 0, 225741, 1, 'The Coaglamation - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 216320; Chance 100 = item 120 idiom'),
(216619, 0, 225741, 1, 'Orator Krix\'vizk - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 216619; Chance 100 = item 120 idiom'),
(216648, 0, 225741, 1, 'Nx - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 216648; Chance 100 = item 120 idiom'),
(216658, 0, 225741, 1, 'Izo, the Grand Splicer - Titan Disc Fragment x100 quests 82678 Archives: The First Disc / 82679 Archives: Seeking History; creature_questitem 216658; Chance 100 = item 120 idiom');

DELETE FROM `creature_template_difficulty` WHERE `Entry` IN (216320, 216619, 216648, 216658);
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `LootID`, `StaticFlags1`, `VerifiedBuild`) VALUES
(216320, 0, 2, 2, 2718, 0, 40, 265806, 2097256, 128, 216320, 268435456, 56647),
(216619, 0, 2, 2, 2722, 0, 35, 266109, 2097256, 67108992, 216619, 268435456, 57388),
(216648, 0, 2, 2, 2718, 0, 40, 266138, 2097256, 67108992, 216648, 268435456, 56647),
(216648, 2, 0, 0, 0, 10, 40, 281613, 2097256, 67108992, 216648, 0, 0),
(216658, 0, 2, 2, 2718, 0, 40, 266140, 2097256, 67108992, 216658, 268435456, 56647);
