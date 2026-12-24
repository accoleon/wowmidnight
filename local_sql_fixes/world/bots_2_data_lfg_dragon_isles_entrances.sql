-- The symptom (kept evidence, `LfgVerify`, stacks/slice-lfgverify-logs-20260926-122636/):
-- the queue filled for dungeon 2356 (Neltharus), the proposal was accepted server-side and the
-- group reached LFG state `dungeon`, but the teleport logged
-- Player Trailbot is being teleported in to map 2519 (x: 0, y: 0, z: 0) Result: 0
-- The cause, in the core (`LFGMgr::LoadLFGDungeons`, LFGMgr.cpp:218-269):
-- * `SELECT dungeonId, position_x, position_y, position_z, orientation, requiredItemLevel
-- FROM lfg_dungeon_template` is the ONLY source of the LFG teleport target: the row's
-- x/y/z/o become `LFGDungeonData::x/y/z/o`, and `LFGMgr::TeleportPlayer` (LFGMgr.cpp:1437-1461)
-- teleports to exactly those (`player->TeleportTo({ .Location = WorldLocation(mapid, x, y, z,
-- orientation), .LfGDungeonsId = dungeon->id })`);
-- * this world DB has 37 `lfg_dungeon_template` rows and NONE for a Dragon Isles map;
-- * the fallback for a coordinate-less dungeon is `sObjectMgr->GetMapEntranceTrigger(dungeon.map)`,
-- which reads `areatrigger_teleport` (ObjectMgr.cpp:7295) - and this world DB has ZERO
-- `areatrigger_teleport` rows whose PortLocID is a `world_safe_locs` row on a Dragon Isles
-- instance map (verified:
-- SELECT COUNT(*) FROM areatrigger_teleport t JOIN world_safe_locs l ON l.ID=t.PortLocID
-- WHERE l.MapID IN (2444,2451,2515,2516,2519,2520,2521,2522,2526,2527); -- 0
-- ), so the fallback logs "Failed to load dungeon ... cant find areatrigger for map 2519" and
-- `continue`s - which ALSO leaves the dungeon out of `CachedDungeonMapStore[group]`, the reason a
-- random *category* join for the Dragon Isles is refused with LFG_JOIN_NO_SLOTS. Both go away
-- with the rows below, because the `continue` is never reached.
-- THE DERIVATION - what each value is, and why these are the right rows.
-- MapID safe loc id x y z Facing(deg) dungeon
-- 2519 100028 70.6448 -779.064 72.6027 180 Neltharus
-- 2521 100030 1386.2 -169.719 131 342.674 Ruby Life Pools
-- 2520 100024 -3300.65 4681.51 0.129981 308.735 Brackenhide Hollow
-- 2527 100020 -0.370431 228.269 20.8162 270.45 Halls of Infusion
-- 2516 100026 -570.405 2189.37 431.296 226.275 The Nokhud Offensive
-- 2526 100018 1410.22 -2771.71 955.637 297.455 Algeth'ar Academy
-- 2515 100022 -5050.48 1024.56 594.216 135.177 The Azure Vault
-- 2451 100032 204.89 -1017.31 219.656 246.999 Uldaman: Legacy of Tyr
-- `world_safe_locs` is this server's copy of the client's WorldSafeLocs data (TDB 1210.26091, the
-- same table `ObjectMgr.cpp:6990` loads and `Player::GetInstanceEntrance` answers from; ids 1/2/10/
-- 100 are the classic DBC ids, 1000xx the modern ones). It is corroborated twice over:
-- * `game_tele` ships a `<X>Dungeon` row for each of the eight, at the SAME coordinates to the
-- last decimal (`NeltharusDungeon` 70.6448/-779.064/72.6027 etc.);
-- * the same list holds the *open-world* half of each pair on map 2444 immediately adjacent in
-- id order (e.g. 100029 is the Neltharus portal on 2444), and `Facing` (degrees) is the
-- orientation the `game_tele` row stores in radians - both agree with `Facing * pi/180` to
-- 5 decimals, which is the orientation inserted here.
-- The orientation column below is therefore `radians(world_safe_locs.Facing)`, i.e. the
-- game_tele value verbatim.
-- What is deliberately NOT here:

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
