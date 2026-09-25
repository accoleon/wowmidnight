-- Empowered Blood Presence (50995): restore missing player implicit-target condition.
-- Bug: TDB update deleted the player ElseGroup and left only Thassarian (26170),
-- so the AoE aura from creature_template_addon never applied to players.
DELETE FROM `conditions` WHERE `SourceTypeOrReferenceId`=13 AND `SourceGroup`=3 AND `SourceEntry`=50995 AND `SourceId`=0;
INSERT INTO `conditions` (`SourceTypeOrReferenceId`, `SourceGroup`, `SourceEntry`, `SourceId`, `ElseGroup`, `ConditionTypeOrReference`, `ConditionTarget`, `ConditionValue1`, `ConditionValue2`, `ConditionValue3`, `NegativeCondition`, `ErrorType`, `ErrorTextId`, `ScriptName`, `Comment`) VALUES
(13, 3, 50995, 0, 0, 31, 0, 4, 0, 0, 0, 0, 0, '', 'Empowered Blood Presence (50995) effects 0&1 hit any player'),
(13, 3, 50995, 0, 1, 31, 0, 3, 26170, 0, 0, 0, 0, '', 'Empowered Blood Presence (50995) effects 0&1 hit Thassarian (26170)');
-- [01:52:09] friendly: faction: 7 -> 35 (entry 32327, friendly)
UPDATE creature_template SET faction = 35 WHERE entry = 32327;

-- [02:00:36] faction: faction: 67 -> 67 (entry 27238)
UPDATE creature_template SET faction = 67 WHERE entry = 27238;

-- [02:01:32] cuflags: unit_flags: 256 -> 0 (entry 27238)
UPDATE creature_template SET unit_flags = 0 WHERE entry = 27238;

-- [02:06:14] gstate: StandState (creature_addon) -> 7 (spawn guid 108329, UPDATE)
UPDATE creature_addon SET StandState = 7 WHERE guid = 108329;

-- [02:12:21] walk: Walk (StaticFlags1=268435456) entry 26772
UPDATE creature_template_difficulty SET StaticFlags1 = 268435456 WHERE Entry = 26772;

-- [02:26:04] godel: Delete gameobject (entry 221625, guid 400005)
DELETE FROM `gameobject` WHERE `guid` = 400005;

-- [02:26:08] godel: Delete gameobject (entry 221625, guid 400025)
DELETE FROM `gameobject` WHERE `guid` = 400025;

-- [02:26:11] godel: Delete gameobject (entry 280959, guid 400002)
DELETE FROM `gameobject` WHERE `guid` = 400002;

-- [02:26:13] godel: Delete gameobject (entry 280959, guid 400001)
DELETE FROM `gameobject` WHERE `guid` = 400001;

-- [02:26:16] godel: Delete gameobject (entry 280968, guid 400009)
DELETE FROM `gameobject` WHERE `guid` = 400009;

-- [02:26:18] godel: Delete gameobject (entry 280958, guid 400036)
DELETE FROM `gameobject` WHERE `guid` = 400036;

-- [02:26:22] godel: Delete gameobject (entry 280958, guid 400012)
DELETE FROM `gameobject` WHERE `guid` = 400012;

-- [02:26:25] godel: Delete gameobject (entry 280958, guid 400011)
DELETE FROM `gameobject` WHERE `guid` = 400011;

-- [22:26:01] walk: Walk (StaticFlags1=268435456) entry 25836
UPDATE creature_template_difficulty SET StaticFlags1 = 268435456 WHERE Entry = 25836;

-- [14:27:32] gmove: MovementType -> 1, wander_distance -> 8 (spawn guid 3000068159, entry 194939)
UPDATE creature SET MovementType = 1, wander_distance = 8 WHERE guid = 3000068159;

