-- World data: the Dragon Isles dungeon entrances, so an LFG teleport into one lands INSIDE it.
-- Roadmap item 49 (the "where does the group land" data gap); see also item 52.
-- The symptom (kept evidence, `LfgVerify`, stacks/slice-lfgverify-logs-20260926-122636/):
--   the queue filled for dungeon 2356 (Neltharus), the proposal was accepted server-side and the
--   group reached LFG state `dungeon`, but the teleport logged
--     Player Trailbot is being teleported in to map 2519 (x: 0, y: 0, z: 0) Result: 0
-- The cause, in the core (`LFGMgr::LoadLFGDungeons`, LFGMgr.cpp:218-269):
--   * `SELECT dungeonId, position_x, position_y, position_z, orientation, requiredItemLevel
--      FROM lfg_dungeon_template` is the ONLY source of the LFG teleport target: the row''ar Academy
--        2368/2369 (2516), 2377/2378, 2442                   -- The Nokhud Offensive
--        2352-2355 (2451), 2385, 2465                        -- Uldaman: Legacy of Tyr
--      2356 -> MapID 2519 is corroborated by the run above (the teleport log says map 2519) and by the
--      pre-0080 blast-radius measurement in ROADMAP item 52 (2356/2519, 2361/2521, 2368/2516).
--      NOTE for whoever re-derives this: wowdb2'' own names from `Map.db2`, which decodes correctly.
-- (2) the map is a dungeon and a Dragon Isles map: `Map.db2` - MapID 2451/2515/2516/2519/2520/2521/
--     2526/2527 have InstanceType 1, ExpansionID 9, and name exactly as used in the `name` column.
-- (3) the id survives `LoadLFGDungeons` - the gate is
--       if (dungeon->TypeID != LFG_TYPE_RANDOM && !sDB2Manager.GetMapDifficultyData(dungeon->MapID,
--           Difficulty(dungeon->DifficultyID))) continue;
--     so the row is only useful when `MapDifficulty.db2` has the (MapID, DifficultyID) pair. Every
--     pair below exists (e.g. 2519: difficulty 1, 2, 8, 23, 24, 205; 2516 has no 24). A row for an id
--     the core did not load is not fatal (`LFGMgr.cpp:234` logs "contains coordinates for wrong
--     dungeon"), but none of these is in that class - the slice log shows 0 such lines.
-- (4) the coordinates. Each Dragon Isles instance map has exactly one `world_safe_locs` row ON that
--     map - the instance-entrance safe loc the client''ar Academy
--         2515   100022      -5050.48    1024.56   594.216     135.177      The Azure Vault
--         2451   100032        204.89    -1017.31  219.656     246.999      Uldaman: Legacy of Tyr
--     `world_safe_locs` is this server's copy of the client's WorldSafeLocs data (TDB 1210.26091, the
--     same table `ObjectMgr.cpp:6990` loads and `Player::GetInstanceEntrance` answers from; ids 1/2/10/
--     100 are the classic DBC ids, 1000xx the modern ones). It is corroborated twice over:
--       * `game_tele` ships a `<X>Dungeon` row for each of the eight, at the SAME coordinates to the
--         last decimal (`NeltharusDungeon` 70.6448/-779.064/72.6027 etc.);
--       * the same list holds the *open-world* half of each pair on map 2444 immediately adjacent in
--         id order (e.g. 100029 is the Neltharus portal on 2444), and `Facing` (degrees) is the
--         orientation the `game_tele` row stores in radians - both agree with `Facing * pi/180` to
--         5 decimals, which is the orientation inserted here.
--     The orientation column below is therefore `radians(world_safe_locs.Facing)`, i.e. the
--     game_tele value verbatim.
-- What is deliberately NOT here:
--   * `areatrigger_teleport` rows. The classic "entrance" mechanism (open-world AreaTrigger id ->
--     WorldSafeLocs id) cannot be derived from the extracted client data: `AreaTrigger.db2` has no row
--     on map 2444 within 80 yards of any of the eight open-world halves above, and the client''s ask), so there is
--     nothing to derive from. 2579 is a 5-man dungeon and stays a gap.
--   * a `requiredItemLevel`: every row keeps the client''ar Academy (2526)
-- Uldaman: Legacy of Tyr - map 2451, safe loc 100032 (204.89, -1017.31, 219.656, facing 246.999 deg)
-- The Azure Vault - map 2515, safe loc 100022 (-5050.48, 1024.56, 594.216, facing 135.177 deg)
-- The Nokhud Offensive - map 2516, safe loc 100026 (-570.405, 2189.37, 431.296, facing 226.275 deg)
-- Neltharus - map 2519, safe loc 100028 (70.6448, -779.064, 72.6027, facing 180 deg)  <- item 49''Neltharus''Neltharus''Neltharus''Neltharus''Neltharus''Neltharus''Brackenhide Hollow''Brackenhide Hollow''Brackenhide Hollow''Brackenhide Hollow''Brackenhide Hollow''Brackenhide Hollow''Ruby Life Pools''Ruby Life Pools''Ruby Life Pools''Ruby Life Pools''Ruby Life Pools''Ruby Life Pools''Ruby Life Pools''ar Academy - map 2526, safe loc 100018 (1410.22, -2771.71, 955.637, facing 297.455 deg)
-- Halls of Infusion - map 2527, safe loc 100020 (-0.370431, 228.269, 20.8162, facing 270.45 deg)

DELETE FROM `lfg_dungeon_template` WHERE `dungeonId` IN (2332, 2333, 2334, 2335, 2352, 2353, 2354, 2355, 2356, 2357, 2358, 2359, 2360, 2361, 2362, 2363, 2364, 2365, 2366, 2367, 2368, 2369, 2375, 2376, 2377, 2378, 2379, 2380, 2381, 2382, 2383, 2384, 2385, 2436, 2439, 2440, 2442, 2444, 2464, 2465, 2498, 3119, 3144, 3145, 3146, 3147, 3148, 3149, 3227);
INSERT INTO `lfg_dungeon_template` (`dungeonId`, `name`, `position_x`, `position_y`, `position_z`, `orientation`) VALUES
(2332, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928),
(2333, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928),
(2334, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928),
(2335, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928),
(2352, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095),
(2353, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095),
(2354, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095),
(2355, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095),
(2356, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159),
(2357, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159),
(2358, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159),
(2359, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159),
(2360, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079),
(2361, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079),
(2362, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844),
(2363, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844),
(2364, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024),
(2365, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024),
(2366, 'Algeth\'ar Academy', 1410.22, -2771.71, 955.637, 5.19157),
(2367, 'Algeth\'ar Academy', 1410.22, -2771.71, 955.637, 5.19157),
(2368, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924),
(2369, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924),
(2375, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079),
(2376, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079),
(2377, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924),
(2378, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924),
(2379, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844),
(2380, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844),
(2381, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024),
(2382, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024),
(2383, 'Algeth\'ar Academy', 1410.22, -2771.71, 955.637, 5.19157),
(2384, 'Algeth\'ar Academy', 1410.22, -2771.71, 955.637, 5.19157),
(2385, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095),
(2436, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079),
(2439, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844),
(2440, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159),
(2442, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924),
(2444, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024),
(2464, 'Algeth\'ar Academy', 1410.22, -2771.71, 955.637, 5.19157),
(2465, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095),
(2498, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928),
(3119, 'Algeth\'ar Academy', 1410.22, -2771.71, 955.637, 5.19157),
(3144, 'Algeth\'ar Academy', 1410.22, -2771.71, 955.637, 5.19157),
(3145, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024),
(3146, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159),
(3147, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079),
(3148, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928),
(3149, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844),
(3227, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079);
