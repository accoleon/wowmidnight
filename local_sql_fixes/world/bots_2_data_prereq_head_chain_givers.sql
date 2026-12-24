-- local_sql_fixes/world/2026_09_29_30_world_prereq_head_chain_givers.sql
-- STATUS OF THE PROOF (read this before applying):
-- * The **before arm** was run (fixture `dev-tools/quest-ledger/prereqheads2-seed.sql`,
-- world data untouched) and reproduced two of the three cascades verbatim:
-- 25816 `prereq_missing` "cannot take the quest: prerequisite quest 25815 not
-- rewarded (it is none)" + "giver 1239 not in range (guide point
-- (-3794, -842) is 1 yd away)"
-- 27708 `prereq_missing` "prerequisite quest 25884 not rewarded (it is none)"
-- + "giver 41344 not in range (guide point (-5138, 3271) is 23 yd away)"
-- 25471 / 25334 re-hit as the cascade of 27708.
-- * The **after arm** was then run on this file (same fixture, same binary, these
-- rows applied by hand to the slice's own world DB; slice config unchanged:
-- TurnInTimeout=20, TurnInRetry=5, ObjectiveTimeout=60). Verbatim, three chains:
-- 25815 "Bot 'Trailbot' accepted quest 25815 (quest level 27, bot level 27)"
-- "Bot 'Trailbot' looted gameobject 'Fitzsimmon's Mead' (entry 203247)
-- for item 56031 of quest 25815"
-- "Bot 'Trailbot' turned in quest 25815 (quest level 27, bot level 27, 1850 xp)"
-- "Bot 'Trailbot' accepted quest 25816 (quest level 27, bot level 27)" <- successor
-- 25638 "Bot 'Furybot' accepted quest 25638 from gameobject 'Broken Bottle'
-- (entry 203128, quest level 31, bot level 31)"
-- "Bot 'Furybot' turned in quest 25638 (quest level 32, bot level 32, 3300 xp)"
-- "Bot 'Furybot' accepted quest 25794 (quest level 32, bot level 32)" <- successor
-- 25884 "Bot 'Everard' accepted quest 25884 (quest level 36, bot level 36)"
-- then the head's kill step credited it ("objective progress 6 for quest
-- 25884 (killing entry 41477)") - the turn-in and 27708's accept had not
-- happened when the observation window closed, so **25884's accept is
-- proven and its completion is not.**
-- The negative control also ran in the same arm: 25395/25854 need no world change
-- (Levelbot: "accepted quest 25395" -> "looted gameobject 'Mountaineer's Ale'
-- (entry 203151) for item 55209 of quest 25395" -> "turned in quest 25395" ->
-- "accepted quest 25770"; Furybot looted 4 of the 6 Wobbling Raptor Eggs in the
-- before arm). All lines: stacks/prereqheads2/evidence.log.
-- * The guids below are creature 397400-397403 / gameobject 397170. The proof run
-- used creature guids 397150-397153 for the same entries and coordinates (a guid
-- is not observable in behaviour); the file was renumbered to 3974xx afterwards
-- so it does not share a block with 2026_09_28_02_world_cape_zulgurbut_vision_chain.sql.
-- head 25815 "The Third Fleet" (Wetlands) 4 rows / 15 hits (25816-25819)
-- `creature_queststarter` and `creature_questender` both name 1239
-- "First Mate Fitzsimmons", whose `creature` row count is 0 [L]. 1239 is also
-- the *starter of 25816* "Cursed to Roam", so the whole 25815 -> 25819 chain
-- hangs off it. Its quest POI (25815, blob -1) is (-3796, -837, 1) and the
-- guide's own accept point resolves to (-3794.5, -842.4) [G] - 5 yd apart.
-- head 25884 "Come Hell or High Water" (Kelp'thar Forest) 3 rows / 5 hits
-- (27708, 25471, 25334)
-- `creature_queststarter`/`creature_questender` 25884 -> 41344 "Rendel
-- Firetongue" and 41344 is *also* the starter of 27708; `creature_questender`
-- 27708 -> 41341 "Erunak Stonespeaker" and 41341 is the starter of 25471.
-- Both entries have 0 `creature` rows [L]. Kelp'thar Forest is unphased in this
-- data (1630 of the 1632 spawns in the zone rect are PhaseId 0), so PhaseId 0
-- is the shape the neighbours use. Spawn points are the *route's own* points,
-- which the before arm printed: 25884's accept step resolves to (-5138, 3271)
-- and 27708's turn-in step (Kelp'thar/0 63.86,59.94) resolves to
-- (-5138.9, 3281.4) - 10 yd apart, the same quest hub. z = -118 is the spawn
-- standing 6 yd from the accept point ("Totally Generic Bunny (All Phase)",
-- guid 343066 at -5136,3277.6,-118.3).
-- head 25638 "A Desperate Plea" (Kelp'thar Forest) 1 row / 1 hit (25794)
-- 25638 has **no** `creature_queststarter` at all; it is started by the
-- *gameobject* relation `gameobject_queststarter` 25638 -> 203128 "Broken
-- Bottle" (type 2 QUESTGIVER, Data1 = gossip 15095), whose `gameobject` row
-- count is 0 [L]. The guide's own block is
-- `click 203128` / `accept 25638` (Kelp'thar/0 56.42,30.09 -> -4581.1,3489.9)
-- and `talk 40105` / `turnin 25638` (46.33,46.91 -> -4895.4,3772.6). 25638 has
-- no objectives at all, so with the bottle and its ender 40105 "Erunak
-- Stonespeaker" (also 0 `creature` rows [L]) spawned the quest is accept ->
-- turn-in. z values are the nearest unphased spawns (-99.1 at 10.5 yd for the
-- accept point, -148.9 at 27 yd for the turn-in).
-- Spawn row shape: copied from the precedent files

DELETE FROM `creature` WHERE `guid` IN (397400, 397401, 397402, 397403);
INSERT INTO `creature` (`guid`, `id`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`) VALUES
(397400, 1239, 1, -3796, -837, 1, 2.77507),
(397401, 41344, 1, -5138.3, 3271.6, -118, 2.77507),
(397402, 41341, 1, -5138.9, 3281.4, -118, 2.77507),
(397403, 40105, 1, -4895.4, 3772.6, -149, 2.77507);

DELETE FROM `gameobject` WHERE `guid`=397170;
INSERT INTO `gameobject` (`guid`, `id`, `position_x`, `position_y`, `position_z`, `rotation3`, `spawntimesecs`, `animprogress`, `state`) VALUES
(397170, 203128, -4581.1, 3489.9, -99, 1, 120, 255, 1);
