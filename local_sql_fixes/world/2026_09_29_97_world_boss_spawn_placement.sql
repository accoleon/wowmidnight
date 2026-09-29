-- Boss spawn placement: snap three authored spawns to the floor the client actually
-- stands on (item 154's placement check, 2026-09-29).
--
-- Method (a client slice, `slice-spawn-placement`; screenshots and logs kept in
-- `stacks/slice-spawn-placement-logs-20260929-161131/`): each spawn's authored
-- (x, y, z, o) was confirmed by the creature's own `.gps` (which also returns the
-- GroundZ/FloorZ under it), by the client's persisted position after `saveall`, and
-- by a drop test - `.go xyz <x> <y> <z+h> <map>`, then read where the client lands.
-- The control: a teleport 3 yd below The Darkness's authored z dropped the player out
-- of the world to z = 0.0000369847, so "settled at z" means a walkable surface exists
-- at z and "fell N" means the walkable surface is N below it.
--
-- The seven spawns load at exactly their authored coordinates, are live, targetable
-- and reachable on their own map, and each entry equals the npc_id of the guide's own
-- dungeon kill row. Five stand on the floor. Three are corrected here:
--
--   11800157 207205 Stormguard Gorren  map 2648 The Rookery
--       authored z 330.911, floor 329.997 (fell 0.914). Cause: the z was copied from
--       nearest same-area spawn - guid 10001904, a `Path Helper` (entry 211151), an
--       invisible trigger NPC that sits on a uniform 330.91-330.92 plane (all four
--       Path Helpers 211137/211149/211151/211152 share it) 0.26-0.9 above the walkway.
--       The model hovered visibly in the screenshot; a trigger plane is not the floor.
--   11800158 208743 Blazikon           map 2651 Darkflame Cleft
--       authored z 56.9833, floor 56.5856 (fell 0.398; the donor, an `Invisible
--       stalker` 1.6 yd away, sits 0.4 above the arena floor).
--   11800162 234933 Kx                 map 2830 Eco-Dome Aldani
--       authored z 998.758, floor 999.068 (+0.310; the player lands slightly above it).
--
-- Deliberately left alone, both measured:
--   * 11800159 210797 The Darkness (map 2651): +0.46..+0.60 against the landing
--     surface, but its authored z is exactly the midpoint of the encounter's own two
--     spawn markers - a scripted band, not an error.
--   * 11800161 216582 Kx (map 2669): 0.19 low, exactly matching the map's own two
--     other Fangs - the map's convention, not an error.
--   * 11800156 (+0.083) and 11800160 (+0.061) need nothing.
--
-- Each guard is the row's own identity (guid + entry + map) plus a *tolerance* on z - never
-- `position_z = <float>`, which never matches a float column (found by dry-running this file:
-- the equality guards moved nothing). The tolerance keeps the file idempotent in both directions:
-- applied twice, or after the row has already moved, it affects nothing.

-- 11800157 Stormguard Gorren, The Rookery - off the Path Helper trigger plane onto the walkway
UPDATE `creature` SET `position_z` = 329.997
 WHERE `guid` = 11800157 AND `id` = 207205 AND `map` = 2648 AND ABS(`position_z` - 330.911) < 0.05;

-- 11800158 Blazikon, Darkflame Cleft - off the invisible stalker's plane onto the arena floor
UPDATE `creature` SET `position_z` = 56.586
 WHERE `guid` = 11800158 AND `id` = 208743 AND `map` = 2651 AND ABS(`position_z` - 56.9833) < 0.05;

-- 11800162 Kx, Eco-Dome Aldani - up onto the surface the player lands on
UPDATE `creature` SET `position_z` = 999.068
 WHERE `guid` = 11800162 AND `id` = 234933 AND `map` = 2830 AND ABS(`position_z` - 998.758) < 0.05;
