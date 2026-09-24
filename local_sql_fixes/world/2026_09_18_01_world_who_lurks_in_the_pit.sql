-- ---------------------------------------------------------------------------
-- Fix: "Who Lurks in the Pit" (quest 55639) is never offered by Alaria in
-- Exile's Reach.
--
-- TDB 1210.26091 ships the quest_template/objectives/POI rows but omits:
--   * the quest giver relation for Alaria (156803)
--   * the turn-in relations for Lady Jaina Proudmoore (156807) / Captain
--     Garrick (245394)
--   * UNIT_NPC_FLAG_QUESTGIVER on Captain Garrick's template
--   * the quest_template_addon row (prerequisite Westward Bound, 55965)
--
-- Reference: https://www.wowhead.com/quest=55639/who-lurks-in-the-pit
--   Level 6, Alliance. Start: Alaria (156803), End: Lady Jaina Proudmoore
--   (156807) and Captain Garrick (245394).
--
-- Alaria is already spawned at Hruns Barrows in phase 13816, which is active
-- once Westward Bound (55965) is taken/completed and 55639 is not complete
-- (world.conditions source type 26).
--
-- This file lives in local_sql_fixes/world and is auto-applied by the
-- TrinityCore DB updater via the `$/sql/custom/world` include. Idempotent.
-- ---------------------------------------------------------------------------

-- 1) Captain Garrick must be flagged as a quest giver (2).
UPDATE `creature_template`
SET `npcflag` = `npcflag` | 2
WHERE `entry` IN (156807, 245394);

-- 2) Quest relations.
DELETE FROM `creature_queststarter` WHERE `quest` = 55639;
INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES
(156803, 55639, 69497);

DELETE FROM `creature_questender` WHERE `quest` = 55639;
INSERT INTO `creature_questender` (`id`, `quest`, `VerifiedBuild`) VALUES
(156807, 55639, 69497),
(245394, 55639, 69497);

-- 3) Prerequisite: Westward Bound (55965), which gates the phase Alaria stands in.
INSERT INTO `quest_template_addon`
(`ID`, `MaxLevel`, `AllowableClasses`, `SourceSpellID`, `PrevQuestID`, `NextQuestID`, `ExclusiveGroup`, `SpecialFlags`, `ScriptName`)
VALUES (55639, 0, 0, 0, 55965, 0, 0, 0, '')
ON DUPLICATE KEY UPDATE `PrevQuestID` = 55965;

-- 4) The third objective ("Ride Ralia Dreamchaser to escape", creature 156929)
--    is driven by a scripted vehicle event that TrinityCore does not implement,
--    and 156929 has no world spawn. Mark it optional so the quest can still be
--    completed after rescuing the five expedition members and defeating Hrun.
UPDATE `quest_objectives`
SET `Flags` = `Flags` | 4   -- QUEST_OBJECTIVE_FLAG_OPTIONAL
WHERE `ID` = 393740;
