-- Item 623: delete the 22 placeholder Dragon Isles (map 2444) rows of the item-335 spawn pack
-- (guids 99029810-99029831). They sit at x 2-384, y 0-6, z 7200 with wander_distance 33826-632345 and
-- MovementType 1, so random movement logs "WorldObject::MovePositionToFirstCollision invalid coordinates
-- ... Z: 7200" (~320 lines per boot).
-- Why the pack's origin filter (|x|<2 and |y|<2) missed them: their x/y are outside that box.
-- Extra derivation rule for any future re-port of the pack: drop map-2444 rows with position_z >= 7000.
-- Idempotent.
DELETE FROM creature_addon WHERE guid BETWEEN 99029810 AND 99029831;
DELETE FROM creature WHERE guid BETWEEN 99029810 AND 99029831 AND map = 2444 AND position_z >= 7000;
