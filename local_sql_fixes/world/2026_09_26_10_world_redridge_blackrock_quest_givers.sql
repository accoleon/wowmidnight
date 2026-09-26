-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_26_10_world_redridge_blackrock_quest_givers.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- Redridge Mountains / Blackrock: five quest givers the guides walk to exist in
-- `creature_template` (npcflag 2) and in `creature_queststarter`/`creature_questender`
-- but have NO row in `world.creature`, so the heads they open can never be accepted
-- and everything behind them is an open `characters.bot_problematic_quests` row of
-- reason `prereq_missing` (148-row triage read 2026-09-26 23:05 UTC):
--
--   entry  template name        role                                  head rows/hits
--   43458  John J. Keeshan      gives 26639/26646, ends 26616/26639/26640/26646   11 / 71
--   43508  Brubaker             gives 26640, ends 26639                           (same group)
--   43611  John J. Keeshan      gives 26693, ends 26651/26693/26694              2 / 17 + (same group)
--   43733  Colonel Troteman     gives 26708/26713, ends 26708/26713/26714        6 / 51
--   43496  Darkblaze            gives 26714                                      (same group)
--
-- Evidence (live world DB [L], client guide [G], guide-compile data [C]):
--  [L] SELECT COUNT(*) FROM creature WHERE id IN (43458,43508,43611,43733,43496) -> 0 rows
--  [L] creature_template: all five npcflag 2 (quest giver); creature_template_addon rows exist
--  [L] world.quest_poi ObjectiveIndex=-1 (the giver's own position per quest):
--      26639 (-9676,-2842,54) | 26640 (-9463,-2829,65) | 26693/26694 (-9636,-3475,109)
--      26708 (-9145,-2980,109) | 26714 (-9142,-3037,108)
--  [G] the compiled accept steps resolve to the same points (bot_guide_step 26693 ->
--      zone 77.31,65.82 -> (-9641,-3465), 14 yd from the POI)
--  [L] live bot log, before the fix (slice stack, HEAD binary, bot parked at the POI):
--      "Bot 'Trailbot' step 210 (accept) quest 26693: giver 43611 not in range
--       (guide point (-9641, -3465) is 14 yd away)"  -> never accepted
--      after the INSERT + restart: "Bot 'Trailbot' accepted quest 26693 (quest level 21, bot level 21)"
--  [L] no smart_scripts row summons any of the five (action_type=41 with these
--      action_param1 -> 0 rows; the one 43458 hit in smart_scripts is a GO quest-credit),
--      and no `conditions` row references them -> [INFERENCE] they are standing givers.
--
-- Spawn row shape copied from the camp's own working NPCs and from
-- 2026_09_26_07_world_northern_stranglethorn_quest_givers.sql (spawntimesecs 120,
-- PhaseId 0, wander_distance 0, MovementType 0, npcflag/unit_flags NULL so the
-- template's own values apply). Guids 397136-397140 are a verified-free block
-- (the live DB reports 0 rows for 397136-397150; 397130-397134 are taken by
-- 2026_09_26_07).
--
-- The two relation rows at the end are the same defect one layer down: the
-- relation names an entry with no spawn while the SPAWNED, same-name NPC stands on
-- the quest's own POI (26563's relation is 43302 Danforth, no spawn, but 26563's
-- POI (-9212,-2215,66) is 0.4 yd from 43221 Colonel Troteman's spawn (-9212.22,
-- -2215.35,66.18), which already ENDS 26563; 66589's relation is 189602 Toddy
-- Whiskers, no spawn, while 189077 Toddy Whiskers stands at the POI and already
-- ends 66589). `BotGuideMgr` keeps the LOWEST entry id per quest, so the added row
-- wins deterministically - and no new NPC is invented next to a standing one.
-- ---------------------------------------------------------------------------

DELETE FROM `creature` WHERE `guid` IN (397136,397137,397138,397139,397140);

INSERT INTO `creature`
(`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `phaseUseFlags`, `PhaseId`, `PhaseGroup`, `terrainSwapMap`,
 `modelid`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`, `spawntimesecs`, `wander_distance`,
 `currentwaypoint`, `curHealthPct`, `MovementType`, `npcflag`, `unit_flags`, `ScriptName`, `StringId`, `VerifiedBuild`) VALUES
-- 26639 "Point of Contact: Brubaker" / 26646 "Prisoners of War": John J. Keeshan (also ends 26616/26640)
(397136, 43458, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -9676, -2842, 54, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 26640 "Unspeakable Atrocities": Brubaker (also ends 26639)
(397137, 43508, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -9463, -2829, 65, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 26693 "The Dark Tower" / 26694 "The Grand Magus Doane": John J. Keeshan (also ends 26651)
(397138, 43611, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -9636, -3475, 109, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 26708 "AHHHHHHHHHHHH! AHHHHHHHHH!!!" / 26713 "Showdown at Stonewatch": Colonel Troteman (also ends 26714)
(397139, 43733, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -9145, -2980, 109, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 26714 "Darkblaze, Brood of the Worldbreaker": Darkblaze
(397140, 43496, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -9142, -3037, 108, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0);

DELETE FROM `creature_queststarter` WHERE (`id`=43221 AND `quest`=26563) OR (`id`=189077 AND `quest`=66589);

INSERT INTO `creature_queststarter` (`id`, `quest`, `VerifiedBuild`) VALUES (43221, 26563, 0), (189077, 66589, 0);
