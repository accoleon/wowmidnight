--
-- World data: the Dragon Isles dungeon entrances, so an LFG teleport into one lands INSIDE it.
-- Roadmap item 49 (the "where does the group land" data gap); see also item 52.
--
-- The symptom (kept evidence, `LfgVerify`, stacks/slice-lfgverify-logs-20260926-122636/):
--   the queue filled for dungeon 2356 (Neltharus), the proposal was accepted server-side and the
--   group reached LFG state `dungeon`, but the teleport logged
--     Player Trailbot is being teleported in to map 2519 (x: 0, y: 0, z: 0) Result: 0
--
-- The cause, in the core (`LFGMgr::LoadLFGDungeons`, LFGMgr.cpp:218-269):
--   * `SELECT dungeonId, position_x, position_y, position_z, orientation, requiredItemLevel
--      FROM lfg_dungeon_template` is the ONLY source of the LFG teleport target: the row's
--      x/y/z/o become `LFGDungeonData::x/y/z/o`, and `LFGMgr::TeleportPlayer` (LFGMgr.cpp:1437-1461)
--      teleports to exactly those (`player->TeleportTo({ .Location = WorldLocation(mapid, x, y, z,
--      orientation), .LfGDungeonsId = dungeon->id })`);
--   * this world DB has 37 `lfg_dungeon_template` rows and NONE for a Dragon Isles map;
--   * the fallback for a coordinate-less dungeon is `sObjectMgr->GetMapEntranceTrigger(dungeon.map)`,
--      which reads `areatrigger_teleport` (ObjectMgr.cpp:7295) - and this world DB has ZERO
--      `areatrigger_teleport` rows whose PortLocID is a `world_safe_locs` row on a Dragon Isles
--      instance map (verified:
--        SELECT COUNT(*) FROM areatrigger_teleport t JOIN world_safe_locs l ON l.ID=t.PortLocID
--         WHERE l.MapID IN (2444,2451,2515,2516,2519,2520,2521,2522,2526,2527);   -- 0
--      ), so the fallback logs "Failed to load dungeon ... cant find areatrigger for map 2519" and
--      `continue`s - which ALSO leaves the dungeon out of `CachedDungeonMapStore[group]`, the reason a
--      random *category* join for the Dragon Isles is refused with LFG_JOIN_NO_SLOTS. Both go away
--      with the rows below, because the `continue` is never reached.
--
-- THE DERIVATION - what each value is, and why these are the right rows.
--
-- (1) which LFG ids belong to which map: `LFGDungeons.db2` (extracted client, schema
--     WOWSTATIC_12_1_0_68914), fields TypeID / MapID / DifficultyID / GroupID / RandomID:
--        2332-2335 (2515), 2498 (2515), 3148 (2515)          -- The Azure Vault
--        2356-2359 (2519), 2440 (2519), 3146 (2519)          -- Neltharus
--        2360/2361 (2521), 2375/2376, 2436, 3147, 3227       -- Ruby Life Pools
--        2362/2363 (2520), 2379/2380, 2439, 3149             -- Brackenhide Hollow
--        2364/2365 (2527), 2381/2382, 2444, 3145             -- Halls of Infusion
--        2366/2367 (2526), 2383/2384, 2464, 3119, 3144       -- Algeth'ar Academy
--        2368/2369 (2516), 2377/2378, 2442                   -- The Nokhud Offensive
--        2352-2355 (2451), 2385, 2465                        -- Uldaman: Legacy of Tyr
--      2356 -> MapID 2519 is corroborated by the run above (the teleport log says map 2519) and by the
--      pre-0080 blast-radius measurement in ROADMAP item 52 (2356/2519, 2361/2521, 2368/2516).
--      NOTE for whoever re-derives this: wowdb2's `Name` field for LFGDungeons.db2 reads a suffix of
--      the real string (in this file the string distance resolves `record_offset + field_offset +
--      distance`, which lands `record_size` bytes (36) too far); the numbers are correct. The names
--      used below are the maps' own names from `Map.db2`, which decodes correctly.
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
--     map - the instance-entrance safe loc the client's own entrance areatrigger resolves to:
--
--         MapID  safe loc id  x          y          z          Facing(deg)  dungeon
--         2519   100028       70.6448    -779.064   72.6027    180          Neltharus
--         2521   100030       1386.2     -169.719   131        342.674      Ruby Life Pools
--         2520   100024      -3300.65    4681.51     0.129981  308.735      Brackenhide Hollow
--         2527   100020      -0.370431    228.269   20.8162    270.45       Halls of Infusion
--         2516   100026      -570.405    2189.37   431.296     226.275      The Nokhud Offensive
--         2526   100018       1410.22    -2771.71  955.637     297.455      Algeth'ar Academy
--         2515   100022      -5050.48    1024.56   594.216     135.177      The Azure Vault
--         2451   100032        204.89    -1017.31  219.656     246.999      Uldaman: Legacy of Tyr
--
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
--
-- What is deliberately NOT here:
--   * `areatrigger_teleport` rows. The classic "entrance" mechanism (open-world AreaTrigger id ->
--     WorldSafeLocs id) cannot be derived from the extracted client data: `AreaTrigger.db2` has no row
--     on map 2444 within 80 yards of any of the eight open-world halves above, and the client's modern
--     entrance teleports live in `AreaTriggerCreateProperties`/`TieredEntrance`/`JournalInstanceQueueLoc`,
--     none of which this core loads (so wowdb2 has no layout for them). They are also not needed:
--     with a coordinate-bearing row present the areatrigger fallback is never reached, and the
--     `CachedDungeonMapStore` side effect it used to cause is fixed by the same rows.
--   * the raids and the mega-dungeon - 2522 Vault of the Incarnates, 2549 Amirdrassil, 2569 Aberrus,
--     2579 Dawn of the Infinite, 2950: no `world_safe_locs` row exists on those maps (the only raid
--     map with one is 2569 Aberrus, 100040, and raid wings are not this item's ask), so there is
--     nothing to derive from. 2579 is a 5-man dungeon and stays a gap.
--   * a `requiredItemLevel`: every row keeps the client's own `MinGear` semantics by writing 0 (the
--     core uses the DB2 value when the template does not demand more); the queue this item tests runs
--     at difficulty 1, whose MinGear is 0 for 2356.
--
-- Idempotent (DELETE of exactly the ids inserted, then INSERT), like every other local fix.
--

DELETE FROM `lfg_dungeon_template` WHERE `dungeonId` IN (
2352,2353,2354,2355,2385,2465,                          -- Uldaman: Legacy of Tyr (2451)
2332,2333,2334,2335,2498,3148,                          -- The Azure Vault (2515)
2368,2369,2377,2378,2442,                               -- The Nokhud Offensive (2516)
2356,2357,2358,2359,2440,3146,                          -- Neltharus (2519)
2362,2363,2379,2380,2439,3149,                          -- Brackenhide Hollow (2520)
2360,2361,2375,2376,2436,3147,3227,                     -- Ruby Life Pools (2521)
2366,2367,2383,2384,2464,3119,3144,                     -- Algeth'ar Academy (2526)
2364,2365,2381,2382,2444,3145                           -- Halls of Infusion (2527)
);

INSERT INTO `lfg_dungeon_template`
  (`dungeonId`, `name`, `position_x`, `position_y`, `position_z`, `orientation`, `requiredItemLevel`, `VerifiedBuild`) VALUES
-- Uldaman: Legacy of Tyr - map 2451, safe loc 100032 (204.89, -1017.31, 219.656, facing 246.999 deg)
(2352, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095, 0, 0),   -- difficulty 1  (normal, group 11)
(2353, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095, 0, 0),   -- difficulty 2  (heroic, group 171, random 2351)
(2354, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095, 0, 0),   -- difficulty 23 (mythic)
(2355, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095, 0, 0),   -- difficulty 8  (mythic+, challenge)
(2385, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095, 0, 0),   -- difficulty 1  (the 10.1 group-172 record, random 2350)
(2465, 'Uldaman: Legacy of Tyr', 204.89, -1017.31, 219.656, 4.31095, 0, 0),   -- difficulty 205 (follower dungeon, group 173)
-- The Azure Vault - map 2515, safe loc 100022 (-5050.48, 1024.56, 594.216, facing 135.177 deg)
(2332, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928, 0, 0),         -- difficulty 1  (normal, group 172, random 2350)
(2333, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928, 0, 0),         -- difficulty 2  (heroic, group 171, random 2351)
(2334, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928, 0, 0),         -- difficulty 23 (mythic)
(2335, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928, 0, 0),         -- difficulty 8  (mythic+, challenge)
(2498, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928, 0, 0),         -- difficulty 205 (follower dungeon, group 173)
(3148, 'The Azure Vault', -5050.48, 1024.56, 594.216, 2.35928, 0, 0),         -- difficulty 24 (timerunning variant, group 171, random 3143)
-- The Nokhud Offensive - map 2516, safe loc 100026 (-570.405, 2189.37, 431.296, facing 226.275 deg)
(2368, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924, 0, 0),    -- difficulty 1  (normal, group 172, random 2350)
(2369, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924, 0, 0),    -- difficulty 2  (heroic, group 171, random 2351)
(2377, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924, 0, 0),    -- difficulty 23 (mythic)
(2378, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924, 0, 0),    -- difficulty 8  (mythic+, challenge)
(2442, 'The Nokhud Offensive', -570.405, 2189.37, 431.296, 3.94924, 0, 0),    -- difficulty 205 (follower dungeon, group 173)
-- Neltharus - map 2519, safe loc 100028 (70.6448, -779.064, 72.6027, facing 180 deg)  <- item 49's test dungeon
(2356, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159, 0, 0),                -- difficulty 1  (normal, group 172, random 2350)
(2357, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159, 0, 0),                -- difficulty 2  (heroic, group 171, random 2351)
(2358, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159, 0, 0),                -- difficulty 23 (mythic)
(2359, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159, 0, 0),                -- difficulty 8  (mythic+, challenge)
(2440, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159, 0, 0),                -- difficulty 205 (follower dungeon, group 173)
(3146, 'Neltharus', 70.6448, -779.064, 72.6027, 3.14159, 0, 0),                -- difficulty 24 (timerunning variant, group 171, random 3143)
-- Brackenhide Hollow - map 2520, safe loc 100024 (-3300.65, 4681.51, 0.129981, facing 308.735 deg)
(2362, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844, 0, 0),     -- difficulty 1  (normal, group 172, random 2350)
(2363, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844, 0, 0),     -- difficulty 2  (heroic, group 171, random 2351)
(2379, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844, 0, 0),     -- difficulty 23 (mythic)
(2380, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844, 0, 0),     -- difficulty 8  (mythic+, challenge)
(2439, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844, 0, 0),     -- difficulty 205 (follower dungeon, group 173)
(3149, 'Brackenhide Hollow', -3300.65, 4681.51, 0.129981, 5.38844, 0, 0),     -- difficulty 24 (timerunning variant, group 171, random 3143)
-- Ruby Life Pools - map 2521, safe loc 100030 (1386.2, -169.719, 131, facing 342.674 deg)
(2360, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079, 0, 0),              -- difficulty 2  (heroic, group 171, random 2351)
(2361, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079, 0, 0),              -- difficulty 1  (normal, group 172, random 2350)
(2375, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079, 0, 0),              -- difficulty 23 (mythic)
(2376, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079, 0, 0),              -- difficulty 8  (mythic+, challenge)
(2436, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079, 0, 0),              -- difficulty 205 (follower dungeon, group 173)
(3147, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079, 0, 0),              -- difficulty 24 (timerunning variant, group 171, random 3143)
(3227, 'Ruby Life Pools', 1386.2, -169.719, 131, 5.98079, 0, 0),              -- difficulty 2  (another group-202 record, random 3226)
-- Algeth'ar Academy - map 2526, safe loc 100018 (1410.22, -2771.71, 955.637, facing 297.455 deg)
(2366, 'Algeth''ar Academy', 1410.22, -2771.71, 955.637, 5.19157, 0, 0),      -- difficulty 1  (normal, group 172, random 2350)
(2367, 'Algeth''ar Academy', 1410.22, -2771.71, 955.637, 5.19157, 0, 0),      -- difficulty 2  (heroic, group 171, random 2351)
(2383, 'Algeth''ar Academy', 1410.22, -2771.71, 955.637, 5.19157, 0, 0),      -- difficulty 23 (mythic)
(2384, 'Algeth''ar Academy', 1410.22, -2771.71, 955.637, 5.19157, 0, 0),      -- difficulty 8  (mythic+, challenge)
(2464, 'Algeth''ar Academy', 1410.22, -2771.71, 955.637, 5.19157, 0, 0),      -- difficulty 205 (follower dungeon, group 173)
(3119, 'Algeth''ar Academy', 1410.22, -2771.71, 955.637, 5.19157, 0, 0),      -- difficulty 2  (group 190 record, random 2748)
(3144, 'Algeth''ar Academy', 1410.22, -2771.71, 955.637, 5.19157, 0, 0),      -- difficulty 24 (timerunning variant, group 171, random 3143)
-- Halls of Infusion - map 2527, safe loc 100020 (-0.370431, 228.269, 20.8162, facing 270.45 deg)
(2364, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024, 0, 0),      -- difficulty 1  (normal, group 172, random 2350)
(2365, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024, 0, 0),      -- difficulty 2  (heroic, group 171, random 2351)
(2381, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024, 0, 0),      -- difficulty 23 (mythic)
(2382, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024, 0, 0),      -- difficulty 8  (mythic+, challenge)
(2444, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024, 0, 0),      -- difficulty 205 (follower dungeon, group 173)
(3145, 'Halls of Infusion', -0.370431, 228.269, 20.8162, 4.72024, 0, 0);      -- difficulty 24 (timerunning variant, group 171, random 3143)
