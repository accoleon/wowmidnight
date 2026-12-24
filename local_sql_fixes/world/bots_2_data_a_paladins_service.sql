-- Fix: "A Paladin's Service" (quest 58923) is never offered in Exile's Reach.
-- TDB 1210.26091 ships the quest_template row but omits:
-- * the quest giver relation for Private Cole (156801)
-- * the turn-in relation for Yorah (162998)
-- * UNIT_NPC_FLAG_QUESTGIVER on both creature templates
-- * the paladin class restriction (quest_template_addon)
-- * any world spawn for Yorah, so the quest could not be turned in
-- Reference: https://www.wowhead.com/quest=58923/a-paladins-service
-- Start: Private Cole (156801), End: Yorah (162998), Alliance/Paladin, level 1.
-- This file lives in local_sql_fixes/world and is bind-mounted into the
-- worldserver container at /home/circleci/project/sql/custom/world, which is
-- already registered in `world.updates_include` ('$/sql/custom/world',
-- RELEASED). The TrinityCore DB updater therefore applies it automatically on
-- worldserver start, exactly once (tracked in the `updates` table).
-- All statements are idempotent.
-- 1) Make the two NPCs quest givers (UNIT_NPC_FLAG_QUESTGIVER = 2).
-- 2) Quest relations.
-- 3) Restrict the quest to paladins (AllowableClasses bit 1 == CLASS_PALADIN).
-- 4) Spawn Yorah (162998) at the quest's turn-in POI so the quest is completable.
-- Coordinates come from world.quest_poi_points for quest 58923
-- (BlobIndex 1, ObjectiveIndex 0 -> 249, -2453, 120, area 10588).
-- PhaseId 0 = visible in every phase (retail spawns her from a quest script
-- that TrinityCore does not implement yet).

DELETE FROM `creature` WHERE `guid`=99000001;
INSERT INTO `creature` (`guid`, `id`, `map`, `zoneId`, `areaId`, `position_x`, `position_y`, `position_z`, `spawntimesecs`, `curHealthPct`, `VerifiedBuild`) VALUES
(99000001, 162998, 2175, 10424, 10588, 249, -2453, 120, 300, 100, 69497);

DELETE FROM `creature_questender` WHERE `id`=162998 AND `quest`=58923;
INSERT INTO `creature_questender` (`id`, `quest`, `VerifiedBuild`) VALUES
(162998, 58923, 69497);

DELETE FROM `creature_queststarter` WHERE `id`=156801 AND `quest`=58923;
INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(156801, 58923, 69497);

DELETE FROM `quest_template_addon` WHERE `ID`=58923;
INSERT INTO `quest_template_addon` (`ID`, `AllowableClasses`) VALUES
(58923, 2);
