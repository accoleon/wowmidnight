-- ---------------------------------------------------------------------------
-- Ara-Kara, City of Echoes (map 2660): place Avanoxx (213179), the map''s data never places.
-- Roadmap item 154. User decision l2 (2026-09-29, local://lfg220-decisions.md r16).
-- THE DEFECT (measured read-only on the live world DB, 2026-09-29)
--   SELECT COUNT(*) FROM creature WHERE id = 213179;  -- 0, map 2660 has no row
--   while the map''zekt              guid 10004042 (-170.38,  900.56, 120.085)
--     215407 Ki''zekt.
--   NOT THIS FILE''nan` - a boss of *The Dawnbreaker* (map 2662) and
--   of Nerub-ar Palace - twice, at guids 10003735 (-791.84, 1590.5, 211.351) and
--   10003757 (-805.22, 1499.99, 212.792); and map 2662 itself places no boss at
--   all (report only, per the user decision: a content gap, not a spawn fix).
--   This file does not touch either row.
-- WHERE THE POSITION COMES FROM
--   x/y: the compiled guide''kill''s step-2 point for Anub''s guide points are the NPC''katal: the guide''s ground band:
--     * the ground cluster around it is flat - `[DNT] Spawner` 216413 (guid
--       10003871, 22.3 y) at z 136.63, its neighbours 10003870/10003869 at
--       22.9 y z 136.64/135.95,
--       `Spiderling` 194269 (24.4 y) z 137.03, `Engorged Crawler` 214840 (31.8,
--       31.8, 33.0, 35.4 y) z 137.02-137.03, `Path Helper` 210930 (guid
--       10003907, 40.5 y) z 136.995 - 0.4 y of spread;
--     * the room''s (10003907); no source gives a facing.
--   Other columns copied from guid 10003907: zoneId 15093, areaId 15154,
--   spawnDifficulties '1,2,8,23,205' (this map''s DB2 files - no creature-spawn store (`dev-tools/wowdb2
--     tables`), so no position.
--   * `tdb/TDB_full_world_1210.26091_2026_09_09.sql` - no 213179 row; the live
--     world DB is that dump (it does carry the two Rasha''s own
--     spawns (13 of 15 placed bosses anchor 8-2659 y off, e.g. this map''zekt: placed z 120.085, anchors at 1223.30), so it is no z source.
-- NOT IN THIS FILE, DELIBERATELY
--   * The two `224552` rows and map 2662''s step-1 kill point (0.46 y accuracy on this map),
-- on the area-15154 ground band z 136.995 (see the header for the airborne
-- alternative band).

DELETE FROM `creature` WHERE `guid`=11800160;
INSERT INTO `creature` (`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `position_x`, `position_y`, `position_z`, `spawntimesecs`, `VerifiedBuild`) VALUES
(11800160, 213179, 2660, 15093, 15154, '1,2,8,23,205', -101.227, 427.842, 136.995, 7200, 56819);
