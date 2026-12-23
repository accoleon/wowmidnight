-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_30_world_prereq_head_chain_givers.sql
-- The live `prereq_missing` heads whose root is a **declared giver with no spawn
-- row** (triaged 2026-09-28 in slice `prereqheads2`; the head table, the verdicts
-- and the proving queries are dev-tools/quest-ledger/prereqheads2-heads.tsv).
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
--     rows applied by hand to the slice''Trailbot''Trailbot' looted gameobject 'Fitzsimmon's Mead' (entry 203247)
--               for item 56031 of quest 25815"
--              "Bot 'Trailbot' turned in quest 25815 (quest level 27, bot level 27, 1850 xp)"
--              "Bot 'Trailbot' accepted quest 25816 (quest level 27, bot level 27)"   <- successor
--       25638  "Bot 'Furybot' accepted quest 25638 from gameobject 'Broken Bottle'
--               (entry 203128, quest level 31, bot level 31)"
--              "Bot 'Furybot' turned in quest 25638 (quest level 32, bot level 32, 3300 xp)"
--              "Bot 'Furybot' accepted quest 25794 (quest level 32, bot level 32)"    <- successor
--       25884  "Bot 'Everard' accepted quest 25884 (quest level 36, bot level 36)"
--              then the head''s accept had not
--              happened when the observation window closed, so **25884''Mountaineer's Ale'
--     (entry 203151) for item 55209 of quest 25395" -> "turned in quest 25395" ->
--     "accepted quest 25770"; Furybot looted 4 of the 6 Wobbling Raptor Eggs in the
--     before arm). All lines: stacks/prereqheads2/evidence.log.
--   * The guids below are creature 397400-397403 / gameobject 397170. The proof run
--     used creature guids 397150-397153 for the same entries and coordinates (a guid
--     is not observable in behaviour); the file was renumbered to 3974xx afterwards
--     so it does not share a block with 2026_09_28_02_world_cape_zulgurbut_vision_chain.sql.
-- The three cascades and their roots (counts = live `prereq_missing` rows,
-- `last_seen > NOW() - INTERVAL 3 HOUR`, 2026-09-28 06:48 UTC):
--   head 25815 "The Third Fleet" (Wetlands)      4 rows / 15 hits (25816-25819)
--     `creature_queststarter` and `creature_questender` both name 1239
--     "First Mate Fitzsimmons", whose `creature` row count is 0 [L]. 1239 is also
--     the *starter of 25816* "Cursed to Roam", so the whole 25815 -> 25819 chain
--     hangs off it. Its quest POI (25815, blob -1) is (-3796, -837, 1) and the
--     guide''thar Forest)  3 rows / 5 hits
--     (27708, 25471, 25334)
--     `creature_queststarter`/`creature_questender` 25884 -> 41344 "Rendel
--     Firetongue" and 41344 is *also* the starter of 27708; `creature_questender`
--     27708 -> 41341 "Erunak Stonespeaker" and 41341 is the starter of 25471.
--     Both entries have 0 `creature` rows [L]. Kelp''s own* points,
--     which the before arm printed: 25884''s turn-in step (Kelp''thar Forest)  1 row / 1 hit (25794)
--     25638 has **no** `creature_queststarter` at all; it is started by the
--     *gameobject* relation `gameobject_queststarter` 25638 -> 203128 "Broken
--     Bottle" (type 2 QUESTGIVER, Data1 = gossip 15095), whose `gameobject` row
--     count is 0 [L]. The guide''thar/0 56.42,30.09 -> -4581.1,3489.9)
--     and `talk 40105` / `turnin 25638` (46.33,46.91 -> -4895.4,3772.6). 25638 has
--     no objectives at all, so with the bottle and its ender 40105 "Erunak
--     Stonespeaker" (also 0 `creature` rows [L]) spawned the quest is accept ->
--     turn-in. z values are the nearest unphased spawns (-99.1 at 10.5 yd for the
--     accept point, -148.9 at 27 yd for the turn-in).
-- Spawn row shape: copied from the precedent files
-- (local_sql_fixes/world/2026_09_26_07_world_northern_stranglethorn_quest_givers.sql)
-- and from the working Kelp''s clone.
-- Deliberately NOT in this file:
--   * any `gameobject_template.Data1` change for the three quest chests
--     (203151 "Mountaineer's Ale", 203247 "Fit_zsimmon's Mead", 203264 "Wobbling
--     Raptor Egg"). They carry Data1 = 0 while the loot tables holding their quest
--     items (29558 -> 55209, 29606 -> 56031, 29624 -> 56058, all QuestRequired 1)
--     are referenced by no gameobject - but the before arm measured that the
--     controller''Mountaineer's Ale' (entry 203151) for item 55209 of
--     quest 25395", 25395 objective 1/1; "looted gameobject 'Wobbling Raptor Egg'
--     (entry 203264) for item 56058 of quest 25854", 25854 objective 4/6). The
--     chest is therefore **not** the blocker of 25395/25854 and a loot-link edit
--     would fix nothing. [INFERENCE] the index is built from the client-side
--     `GetLootId()` union while the DB column that feeds it is zero - unresolved,
--     and out of this file''s declared starter *and* ender, also
--     0 spawns). It would open 25657's accept, but 25657's own objective 267548
--     (MONSTER 41057 "Gnaws") has no spawn, no KillCredit1/2 mapping, no
--     smart_scripts/event_scripts delivery and no `kill` step in the route, so the
--     head stays uncompletable: spawning Budd alone would only move the failure.
--   * anything for the heads whose root is a route/compile gap rather than a spawn
--     (25395's exclusive-group prerequisite 26137/28565, 28462's StartItem 12771
--     which exists in no client DB2 and no loot table, 28471''s item 64662 with no source table row at all, 25939''s guids in the revision before they were moved off the block
-- the Cape portals use (a database that applied that revision would otherwise end up with two

DELETE FROM `creature` WHERE `guid` IN (397400, 397401, 397402, 397403);
INSERT INTO `creature` (`guid`, `id`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`) VALUES
(397400, 1239, 1, -3796, -837, 1, 2.77507),
(397401, 41344, 1, -5138.3, 3271.6, -118, 2.77507),
(397402, 41341, 1, -5138.9, 3281.4, -118, 2.77507),
(397403, 40105, 1, -4895.4, 3772.6, -149, 2.77507);

DELETE FROM `gameobject` WHERE `guid`=397170;
INSERT INTO `gameobject` (`guid`, `id`, `position_x`, `position_y`, `position_z`, `rotation3`, `spawntimesecs`, `animprogress`, `state`) VALUES
(397170, 203128, -4581.1, 3489.9, -99, 1, 120, 255, 1);
