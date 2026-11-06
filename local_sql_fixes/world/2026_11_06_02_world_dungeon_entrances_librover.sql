--
-- World data: walk-in entrances for dungeon/raid maps that had none (roadmap item 524).
--
-- Source: tools/travel-compiler/dungeon_entrances.py (build/dungeon-entrances/report.md) diffs Zygor LibRover's
-- data_dungeons.lua entrances against the world DB. These maps had no `areatrigger_teleport` row and no server-side
-- teleport areatrigger leading into them, so walking into the doorway did nothing.
--
-- (1) Two client AreaTrigger.db2 rows at the doorway were never bound to a teleport:
--     10157 (map 1116, 6 yd from LibRover's Skyreach doorway)  -> world_safe_locs 4698, the location
--           areatrigger_map_entrance already uses for map 1209;
--     8882  (map 1064, 11 yd from LibRover's Throne of Thunder doorway) -> world_safe_locs 4485
--           "Thunder King Raid - Entrance Target" (map 1098 had no entrance at all, so this also gives
--           ObjectMgr::GetMapEntranceTrigger an answer).
-- (2) 12 doorways with no client trigger get a server-side areatrigger spawn (upstream's custom "Entrance" pattern:
--     template + teleport action, ActionType 2 -> AreaTrigger::DoActions -> world_safe_locs) at LibRover's doorway
--     x,y. The target is the map's existing areatrigger_map_entrance location. z = the navmesh floor at that x,y
--     (data/mmaps), and where the navmesh has several floors, the one nearest the retail entrance pin
--     (JournalInstanceEntrance.db2). Shape: a cylinder of radius 8 from z-5 to z+10, wider than upstream's 3/5 because
--     LibRover's point and the pin differ by up to 22 yd.
-- Custom ids 524001..524012 (template, create properties, spawn). Idempotent: DELETE then INSERT.
--

DELETE FROM `areatrigger_teleport` WHERE `ID` IN (10157, 8882);
INSERT INTO `areatrigger_teleport` (`ID`, `PortLocID`, `Name`) VALUES
(10157, 4698, 'Skyreach - Entrance'),
(8882, 4485, 'Throne of Thunder - Entrance');

DELETE FROM `areatrigger` WHERE `SpawnId` BETWEEN 524001 AND 524012 AND `IsCustom` = 1;
DELETE FROM `areatrigger_create_properties` WHERE `Id` BETWEEN 524001 AND 524012 AND `IsCustom` = 1;
DELETE FROM `areatrigger_template_actions` WHERE `AreaTriggerId` BETWEEN 524001 AND 524012 AND `IsCustom` = 1;
DELETE FROM `areatrigger_template` WHERE `Id` BETWEEN 524001 AND 524012 AND `IsCustom` = 1;

INSERT INTO `areatrigger_template` (`Id`, `IsCustom`, `Flags`, `ActionSetId`, `ActionSetFlags`, `VerifiedBuild`) VALUES
(524001, 1, 0, 0, 0, 0),
(524002, 1, 0, 0, 0, 0),
(524003, 1, 0, 0, 0, 0),
(524004, 1, 0, 0, 0, 0),
(524005, 1, 0, 0, 0, 0),
(524006, 1, 0, 0, 0, 0),
(524007, 1, 0, 0, 0, 0),
(524008, 1, 0, 0, 0, 0),
(524009, 1, 0, 0, 0, 0),
(524010, 1, 0, 0, 0, 0),
(524011, 1, 0, 0, 0, 0),
(524012, 1, 0, 0, 0, 0);

INSERT INTO `areatrigger_template_actions` (`AreaTriggerId`, `IsCustom`, `ActionType`, `ActionParam`, `TargetType`) VALUES
(524001, 1, 2, 6936, 5),
(524002, 1, 2, 5022, 5),
(524003, 1, 2, 5533, 5),
(524004, 1, 2, 5775, 5),
(524005, 1, 2, 5338, 5),
(524006, 1, 2, 5889, 5),
(524007, 1, 2, 6161, 5),
(524008, 1, 2, 6552, 5),
(524009, 1, 2, 7005, 5),
(524010, 1, 2, 7467, 5),
(524011, 1, 2, 200071, 5),
(524012, 1, 2, 200074, 5);

INSERT INTO `areatrigger_create_properties` (`Id`, `IsCustom`, `AreaTriggerId`, `IsAreatriggerCustom`, `Flags`, `MoveCurveId`, `ScaleCurveId`, `MorphCurveId`, `FacingCurveId`, `AnimId`, `AnimKitId`, `DecalPropertiesId`, `SpellForVisuals`, `MaxSummons`, `MaxUnits`, `PositionalSoundKitId`, `TimeToTargetScale`, `Speed`, `SpeedIsTime`, `Shape`, `ShapeData0`, `ShapeData1`, `ShapeData2`, `ShapeData3`, `ShapeData4`, `ShapeData5`, `ShapeData6`, `ShapeData7`, `Roll`, `Pitch`, `Yaw`, `TargetRoll`, `TargetPitch`, `TargetYaw`, `ScriptName`, `VerifiedBuild`) VALUES
(524001, 1, 524001, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524002, 1, 524002, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524003, 1, 524003, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524004, 1, 524004, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524005, 1, 524005, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524006, 1, 524006, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524007, 1, 524007, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524008, 1, 524008, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524009, 1, 524009, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524010, 1, 524010, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524011, 1, 524011, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0),
(524012, 1, 524012, 1, 0, 0, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL, 0, 0, 1, 0, 4, 8, 8, 15, 15, -5, -5, 0, 0, 0, 0, 0, NULL, NULL, NULL, '', 0);

INSERT INTO `areatrigger` (`SpawnId`, `AreaTriggerCreatePropertiesId`, `IsCustom`, `MapId`, `SpawnDifficulties`, `PosX`, `PosY`, `PosZ`, `Orientation`, `PhaseUseFlags`, `PhaseId`, `PhaseGroup`, `ScriptName`, `Comment`, `VerifiedBuild`) VALUES
(524001, 524001, 1, 1643, '0', 3113.1, 4914.2, 35.8, 0, 1, 0, 0, '', 'Operation: Mechagon - Entrance (map 2097; LibRover data_dungeons.lua:443)', 0),
(524002, 524002, 1, 1116, '0', 4059.4, -685.7, 1.0, 0, 1, 0, 0, '', 'Hellfire Citadel - Entrance (map 1448; LibRover data_dungeons.lua:771)', 0),
(524003, 524003, 1, 1220, '0', 3605.6, 6498.4, 182.6, 0, 1, 0, 0, '', 'The Emerald Nightmare - Entrance (map 1520; LibRover data_dungeons.lua:778)', 0),
(524004, 524004, 1, 1220, '0', 2363.3, 903.4, 253.0, 0, 1, 0, 0, '', 'Trial of Valor - Entrance (map 1648; LibRover data_dungeons.lua:781)', 0),
(524005, 524005, 1, 1220, '0', 1232.0, 4208.2, -66.7, 0, 1, 0, 0, '', 'The Nighthold - Entrance (map 1530; LibRover data_dungeons.lua:784)', 0),
(524006, 524006, 1, 1220, '0', -538.3, 2432.3, 106.4, 0, 1, 0, 0, '', 'Tomb of Sargeras - Entrance (map 1676; LibRover data_dungeons.lua:787)', 0),
(524007, 524007, 1, 1669, '0', -3208.3, 9414.3, -173.7, 0, 1, 0, 0, '', 'Antorus, the Burning Throne - Entrance (map 1712; LibRover data_dungeons.lua:790)', 0),
(524008, 524008, 1, 1642, '0', 1334.1, 620.2, -168.0, 0, 1, 0, 0, '', 'Uldir - Entrance (map 1861; LibRover data_dungeons.lua:797)', 0),
(524009, 524009, 1, 1642, '0', -314.9, 1115.5, 314.7, 0, 1, 0, 0, '', 'Battle of Dazar''alor - Entrance (map 2070; LibRover data_dungeons.lua:800)', 0),
(524010, 524010, 1, 1718, '0', 3743.6, -509.6, -893.4, 0, 1, 0, 0, '', 'The Eternal Palace - Entrance (map 2164; LibRover data_dungeons.lua:804)', 0),
(524011, 524011, 1, 2374, '0', -3829.7, -1558.3, 114.5, 0, 1, 0, 0, '', 'Sepulcher of the First Ones - Entrance (map 2481; LibRover data_dungeons.lua:818)', 0),
(524012, 524012, 1, 2916, '0', 5823.2, -10400.4, -98.9, 0, 1, 0, 0, '', 'The Venomous Abyss - Entrance (map 3004; LibRover data_dungeons.lua:872)', 0);
