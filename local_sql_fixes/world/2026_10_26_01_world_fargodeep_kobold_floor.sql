-- Item 867: two Fargodeep Mine kobold spawns sit under the mine floor, off the navmesh, so a bot that
-- engages them gets only SPELL_FAILED_LINE_OF_SIGHT and cannot close: Kobold Miner 280152
-- (-9794.49, 150.14, 16.74) and Kobold Tunneler 280153 (-9799.46, 167.52, 16.37). Each moves up to the
-- navmesh floor at its own x/y (data/mmaps tile 27,11: polys 3871 at z ~24.2 and 3900 at z ~25.3).
-- Idempotent.
UPDATE creature SET position_z = 24.2 WHERE guid = 280152 AND id = 40 AND map = 0;
UPDATE creature SET position_z = 25.3 WHERE guid = 280153 AND id = 475 AND map = 0;
