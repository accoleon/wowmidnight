-- [00:43:21] hp: HealthModifier row 1 -> 17 (entry 82930, UPDATE DifficultyID=0)
UPDATE creature_template_difficulty SET HealthModifier = 17 WHERE Entry = 82930 AND DifficultyID = 0;

-- [00:43:27] hp: HealthModifier row 1 -> 17 (entry 83019, UPDATE DifficultyID=0)
UPDATE creature_template_difficulty SET HealthModifier = 17 WHERE Entry = 83019 AND DifficultyID = 0;

-- [00:43:30] hp: HealthModifier row 1 -> 17 (entry 88436, UPDATE DifficultyID=0)
UPDATE creature_template_difficulty SET HealthModifier = 17 WHERE Entry = 88436 AND DifficultyID = 0;

-- [00:43:46] hostile: faction: 35 -> 16 (entry 77795, hostile)
UPDATE creature_template SET faction = 16 WHERE entry = 77795;

-- [00:43:49] hp: HealthModifier row 1 -> 17 (entry 77795, UPDATE DifficultyID=0)
UPDATE creature_template_difficulty SET HealthModifier = 17 WHERE Entry = 77795 AND DifficultyID = 0;

-- [00:43:57] hp: HealthModifier row 1 -> 17 (entry 82998, UPDATE DifficultyID=0)
UPDATE creature_template_difficulty SET HealthModifier = 17 WHERE Entry = 82998 AND DifficultyID = 0;

-- [00:57:25] cmount: mount -> 48020 (spawn guid 1393139, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1393139, 48020);

-- [01:04:45] cmount: mount -> 55150 (spawn guid 1394190, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1394190, 55150);

-- [01:06:38] cmount: mount -> 55150 (spawn guid 1394186, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1394186, 55150);

-- [01:06:45] cmount: mount -> 55150 (spawn guid 1394182, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1394182, 55150);

-- [01:06:54] cmount: mount -> 55150 (spawn guid 1393140, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1393140, 55150);

-- [01:06:58] cmount: mount -> 55150 (spawn guid 1393139, UPDATE)
UPDATE creature_addon SET mount = 55150 WHERE guid = 1393139;

-- [01:07:32] cmount: mount -> 55150 (spawn guid 1396317, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1396317, 55150);

-- [01:07:36] cmount: mount -> 55150 (spawn guid 1396291, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1396291, 55150);

-- [01:07:39] cmount: mount -> 55150 (spawn guid 1396299, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1396299, 55150);

-- [01:07:41] cmount: mount -> 55150 (spawn guid 1396293, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1396293, 55150);

-- [01:07:44] cmount: mount -> 55150 (spawn guid 1396326, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1396326, 55150);

-- [01:07:47] cmount: mount -> 55150 (spawn guid 1396315, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1396315, 55150);

-- [01:07:50] cmount: mount -> 55150 (spawn guid 1396289, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1396289, 55150);

-- [01:07:59] cmount: mount -> 55150 (spawn guid 1396320, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1396320, 55150);

-- [01:08:04] cmount: mount -> 55150 (spawn guid 1396283, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1396283, 55150);

-- [01:08:27] cmount: mount -> 55150 (spawn guid 1393099, INSERT)
INSERT INTO creature_addon (guid, mount) VALUES (1393099, 55150);

-- [01:09:16] walk: Walk (StaticFlags1=268435456) entry 85027
UPDATE creature_template_difficulty SET StaticFlags1 = 268435456 WHERE Entry = 85027;

-- [01:44:02] walk: Walk (StaticFlags1=268435456) entry 5992
UPDATE creature_template_difficulty SET StaticFlags1 = 268435456 WHERE Entry = 5992;

-- [13:37:53] gmove: MovementType -> 0, wander_distance -> 8 (spawn guid 3000044537, entry 192678)
UPDATE creature SET MovementType = 0, wander_distance = 8 WHERE guid = 3000044537;

-- [13:38:57] fly: Fly (StaticFlags1=536870912) entry 199689
UPDATE creature_template_difficulty SET StaticFlags1 = 536870912 WHERE Entry = 199689;

