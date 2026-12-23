-- Boss spawn placement: snap three authored spawns to the floor the client actually
-- stands on (item 154''s authored
-- (x, y, z, o) was confirmed by the creature''s persisted position after `saveall`, and
-- by a drop test - `.go xyz <x> <y> <z+h> <map>`, then read where the client lands.
-- The control: a teleport 3 yd below The Darkness''s own
-- dungeon kill row. Five stand on the floor. Three are corrected here:
--   11800157 207205 Stormguard Gorren  map 2648 The Rookery
--       authored z 330.911, floor 329.997 (fell 0.914). Cause: the z was copied from
--       nearest same-area spawn - guid 10001904, a `Path Helper` (entry 211151), an
--       invisible trigger NPC that sits on a uniform 330.91-330.92 plane (all four
--       Path Helpers 211137/211149/211151/211152 share it) 0.26-0.9 above the walkway.
--       The model hovered visibly in the screenshot; a trigger plane is not the floor.
--   11800158 208743 Blazikon           map 2651 Darkflame Cleft
--       authored z 56.9833, floor 56.5856 (fell 0.398; the donor, an `Invisible
--       stalker` 1.6 yd away, sits 0.4 above the arena floor).
--   11800162 234933 Taah''s own two
--     spawn markers - a scripted band, not an error.
--   * 11800161 216582 Kx (map 2669): 0.19 low as measured, left as authored (no correction was
--     proposed for it).
--   * 11800156 (+0.083) and 11800160 (+0.061) need nothing.
-- Each guard is the row''s plane onto the arena floor
-- 11800162 Kx, Eco-Dome Aldani - up onto the surface the player lands on

DELETE FROM `creature` WHERE `guid` IN (11800157, 11800158, 11800162);
INSERT INTO `creature` (`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `position_x`, `position_y`, `position_z`, `orientation`, `spawntimesecs`, `VerifiedBuild`) VALUES
(11800157, 207205, 2648, 14938, 15328, '1,2,8,23', 2776.86, -1630.9, 329.997, 0.78013, 7200, 56421),
(11800158, 208743, 2651, 14882, 15021, '1,2,8,23', 407.59, -153.65, 56.586, 1.19208, 7200, 56647),
(11800162, 234933, 2830, 16104, 16419, '1,2,23,8,205', 861.513, -670.423, 999.068, 0, 7200, 62493);
