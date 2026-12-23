-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_75_world_ara_kara_city_of_echoes_boss_loot.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- ROADMAP ITEM 154 (d17/r14, 2026-09-29): "boss loot first, the other modern
-- dungeons''s header):
--   * The client''s own idiom for a quest-item row (item 120''Em) and 226136 (83721 A Small
--     Ocean's Worth of Blood) are declared on this map's *trash* (Engorged
--     Crawler 214840, Trilling Attendant 216293, Bloodstained Assistant 216333,
--     Ravenous Crawler 216336, Hulking Bloodguard 216338, Sentry Stagshell
--     216340, Jabbing Flyer 216341, ...) and on *no* boss here - the trash-loot
--     decision, not this file.
--   * Bosses/identity: the client''katal the Harvester 2901, Anub''katal, 215405 Anub''nan" (the client''s quest-item declarations.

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
