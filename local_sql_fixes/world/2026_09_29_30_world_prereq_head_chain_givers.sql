-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_30_world_prereq_head_chain_givers.sql
--
-- The live `prereq_missing` heads whose root is a **declared giver with no spawn
-- row** (triaged 2026-09-28 in slice `prereqheads2`; the head table, the verdicts
-- and the proving queries are dev-tools/quest-ledger/prereqheads2-heads.tsv).
--
-- STATUS OF THE PROOF (read this before applying):
--   * The **before arm** was run (fixture `dev-tools/quest-ledger/prereqheads2-seed.sql`,
--     world data untouched) and reproduced two of the three cascades verbatim:
--       25816 `prereq_missing`  "cannot take the quest: prerequisite quest 25815 not
--            rewarded (it is none)" + "giver 1239 not in range (guide point
--            (-3794, -842) is 1 yd away)"
--       27708 `prereq_missing`  "prerequisite quest 25884 not rewarded (it is none)"
--            + "giver 41344 not in range (guide point (-5138, 3271) is 23 yd away)"
--       25471 / 25334 re-hit as the cascade of 27708.
--   * The **after arm** was then run on this file (same fixture, same binary, these
--     rows applied by hand to the slice's own world DB; slice config unchanged:
--     TurnInTimeout=20, TurnInRetry=5, ObjectiveTimeout=60). Verbatim, three chains:
--       25815  "Bot 'Trailbot' accepted quest 25815 (quest level 27, bot level 27)"
--              "Bot 'Trailbot' looted gameobject 'Fitzsimmon's Mead' (entry 203247)
--               for item 56031 of quest 25815"
--              "Bot 'Trailbot' turned in quest 25815 (quest level 27, bot level 27, 1850 xp)"
--              "Bot 'Trailbot' accepted quest 25816 (quest level 27, bot level 27)"   <- successor
--       25638  "Bot 'Furybot' accepted quest 25638 from gameobject 'Broken Bottle'
--               (entry 203128, quest level 31, bot level 31)"
--              "Bot 'Furybot' turned in quest 25638 (quest level 32, bot level 32, 3300 xp)"
--              "Bot 'Furybot' accepted quest 25794 (quest level 32, bot level 32)"    <- successor
--       25884  "Bot 'Everard' accepted quest 25884 (quest level 36, bot level 36)"
--              then the head's kill step credited it ("objective progress 6 for quest
--              25884 (killing entry 41477)") - the turn-in and 27708's accept had not
--              happened when the observation window closed, so **25884's accept is
--              proven and its completion is not.**
--     The negative control also ran in the same arm: 25395/25854 need no world change
--     (Levelbot: "accepted quest 25395" -> "looted gameobject 'Mountaineer's Ale'
--     (entry 203151) for item 55209 of quest 25395" -> "turned in quest 25395" ->
--     "accepted quest 25770"; Furybot looted 4 of the 6 Wobbling Raptor Eggs in the
--     before arm). All lines: stacks/prereqheads2/evidence.log.
--   * The guids below are creature 397400-397403 / gameobject 397170. The proof run
--     used creature guids 397150-397153 for the same entries and coordinates (a guid
--     is not observable in behaviour); the file was renumbered to 3974xx afterwards
--     so it does not share a block with 2026_09_28_02_world_cape_zulgurbut_vision_chain.sql.
--
-- The three cascades and their roots (counts = live `prereq_missing` rows,
-- `last_seen > NOW() - INTERVAL 3 HOUR`, 2026-09-28 06:48 UTC):
--
--   head 25815 "The Third Fleet" (Wetlands)      4 rows / 15 hits (25816-25819)
--     `creature_queststarter` and `creature_questender` both name 1239
--     "First Mate Fitzsimmons", whose `creature` row count is 0 [L]. 1239 is also
--     the *starter of 25816* "Cursed to Roam", so the whole 25815 -> 25819 chain
--     hangs off it. Its quest POI (25815, blob -1) is (-3796, -837, 1) and the
--     guide's own accept point resolves to (-3794.5, -842.4) [G] - 5 yd apart.
--
--   head 25884 "Come Hell or High Water" (Kelp'thar Forest)  3 rows / 5 hits
--     (27708, 25471, 25334)
--     `creature_queststarter`/`creature_questender` 25884 -> 41344 "Rendel
--     Firetongue" and 41344 is *also* the starter of 27708; `creature_questender`
--     27708 -> 41341 "Erunak Stonespeaker" and 41341 is the starter of 25471.
--     Both entries have 0 `creature` rows [L]. Kelp'thar Forest is unphased in this
--     data (1630 of the 1632 spawns in the zone rect are PhaseId 0), so PhaseId 0
--     is the shape the neighbours use. Spawn points are the *route's own* points,
--     which the before arm printed: 25884's accept step resolves to (-5138, 3271)
--     and 27708's turn-in step (Kelp'thar/0 63.86,59.94) resolves to
--     (-5138.9, 3281.4) - 10 yd apart, the same quest hub. z = -118 is the spawn
--     standing 6 yd from the accept point ("Totally Generic Bunny (All Phase)",
--     guid 343066 at -5136,3277.6,-118.3).
--
--   head 25638 "A Desperate Plea" (Kelp'thar Forest)  1 row / 1 hit (25794)
--     25638 has **no** `creature_queststarter` at all; it is started by the
--     *gameobject* relation `gameobject_queststarter` 25638 -> 203128 "Broken
--     Bottle" (type 2 QUESTGIVER, Data1 = gossip 15095), whose `gameobject` row
--     count is 0 [L]. The guide's own block is
--     `click 203128` / `accept 25638` (Kelp'thar/0 56.42,30.09 -> -4581.1,3489.9)
--     and `talk 40105` / `turnin 25638` (46.33,46.91 -> -4895.4,3772.6). 25638 has
--     no objectives at all, so with the bottle and its ender 40105 "Erunak
--     Stonespeaker" (also 0 `creature` rows [L]) spawned the quest is accept ->
--     turn-in. z values are the nearest unphased spawns (-99.1 at 10.5 yd for the
--     accept point, -148.9 at 27 yd for the turn-in).
--
-- Spawn row shape: copied from the precedent files
-- (local_sql_fixes/world/2026_09_26_07_world_northern_stranglethorn_quest_givers.sql)
-- and from the working Kelp'thar quest-giver gameobject 203301 "Naga Tridents"
-- (guid 200095: map 0, zoneId/areaId 0, spawnDifficulties 0, PhaseId 0,
-- terrainSwapMap -1, rotation3 1, spawntimesecs 120, animprogress 255, state 1).
-- The guids 397400-397403 (creature) and 397170 (gameobject) are verified free in
-- the live world DB and in the slice's clone.
--
-- Deliberately NOT in this file:
--   * any `gameobject_template.Data1` change for the three quest chests
--     (203151 "Mountaineer's Ale", 203247 "Fit_zsimmon's Mead", 203264 "Wobbling
--     Raptor Egg"). They carry Data1 = 0 while the loot tables holding their quest
--     items (29558 -> 55209, 29606 -> 56031, 29624 -> 56058, all QuestRequired 1)
--     are referenced by no gameobject - but the before arm measured that the
--     controller's own item-source index **does** resolve them at runtime
--     ("looted gameobject 'Mountaineer's Ale' (entry 203151) for item 55209 of
--     quest 25395", 25395 objective 1/1; "looted gameobject 'Wobbling Raptor Egg'
--     (entry 203264) for item 56058 of quest 25854", 25854 objective 4/6). The
--     chest is therefore **not** the blocker of 25395/25854 and a loot-link edit
--     would fix nothing. [INFERENCE] the index is built from the client-side
--     `GetLootId()` union while the DB column that feeds it is zero - unresolved,
--     and out of this file's scope.
--   * any spawn for 46338 "Budd" (25651/25657's declared starter *and* ender, also
--     0 spawns). It would open 25657's accept, but 25657's own objective 267548
--     (MONSTER 41057 "Gnaws") has no spawn, no KillCredit1/2 mapping, no
--     smart_scripts/event_scripts delivery and no `kill` step in the route, so the
--     head stays uncompletable: spawning Budd alone would only move the failure.
--   * anything for the heads whose root is a route/compile gap rather than a spawn
--     (25395's exclusive-group prerequisite 26137/28565, 28462's StartItem 12771
--     which exists in no client DB2 and no loot table, 28471's missing item leg,
--     28632's item 64662 with no source table row at all, 25939's bare `objective`
--     step over a spawned MONSTER objective). See the verdict column of the head
--     table.
--
-- Idempotent: the DELETEs remove exactly the guids the INSERTs add.
-- ---------------------------------------------------------------------------

-- 397150-397153 were this file's guids in the revision before they were moved off the block
-- the Cape portals use (a database that applied that revision would otherwise end up with two
-- spawns of every NPC); the DELETE covers both blocks, and only the `creature` table, so the
-- portals at those guids are untouched.
DELETE FROM `creature` WHERE `guid` IN (397150, 397151, 397152, 397153, 397400, 397401, 397402, 397403);

INSERT INTO `creature`
(`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `phaseUseFlags`, `PhaseId`, `PhaseGroup`, `terrainSwapMap`,
 `modelid`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`, `spawntimesecs`, `wander_distance`,
 `currentwaypoint`, `curHealthPct`, `MovementType`, `npcflag`, `unit_flags`, `ScriptName`, `StringId`, `VerifiedBuild`) VALUES
-- 25815 (starter+ender) and 25816 (starter): First Mate Fitzsimmons, at 25815's own POI blob -1
(397400, 1239, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -3796, -837, 1, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 25884 (starter+ender) and 27708 (starter): Rendel Firetongue, on the route's own accept point
(397401, 41344, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -5138.3, 3271.6, -118, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 27708 (ender) and 25471 (starter): Erunak Stonespeaker, on 27708's own turn-in point
(397402, 41341, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -5138.9, 3281.4, -118, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 25638 (ender): Erunak Stonespeaker, on 25638's own turn-in point
(397403, 40105, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -4895.4, 3772.6, -149, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0);

DELETE FROM `gameobject` WHERE `guid` IN (397170);

INSERT INTO `gameobject`
(`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `phaseUseFlags`, `PhaseId`, `PhaseGroup`, `terrainSwapMap`,
 `position_x`, `position_y`, `position_z`, `orientation`, `rotation0`, `rotation1`, `rotation2`, `rotation3`,
 `spawntimesecs`, `animprogress`, `state`, `ScriptName`, `StringId`, `VerifiedBuild`) VALUES
-- 25638 (gameobject_queststarter): Broken Bottle, on the route's own accept point
(397170, 203128, 0, 0, 0, 0, 0, 0, 0, -1, -4581.1, 3489.9, -99, 0, 0, 0, 0, 1, 120, 255, 1, '', NULL, 0);
