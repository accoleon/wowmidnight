--
-- World data: a Dungeon Finder entrance for the eight modern (Khaz Algar / K'aresh / Midnight) 5-man
-- dungeons this dataset authored loot and spawns for, so an LFG teleport into one lands INSIDE it.
-- Roadmap item 154 - the follow-on to `2026_09_26_06_world_lfg_dragon_isles_entrances.sql`, which did
-- the same for the Dragon Isles eight.
--
-- THE GAP. Measured in this slice's own boot log (`stacks/<slice>/logs/worldserver/DBErrors.log`, the
-- `sql.sql` logger - *not* `Server.log`, which is why an earlier check found 0):
--
--   Failed to load dungeon The Rookery (Id: 2637), cant find areatrigger for map 2648; it has no
--   usable teleport target and is locked out of the finder's queue.
--
-- 51 such lines: 7/7/6/6/7/6/6/6 for maps 2648/2649/2651/2652/2660/2661/2669/2830 - i.e. every
-- specific entry of The Rookery, Priory of the Sacred Flame, Darkflame Cleft, The Stonevault,
-- Ara-Kara City of Echoes, Cinderbrew Meadery, City of Threads and Eco-Dome Al'dani. (Only The Azure
-- Vault and Ruby Life Pools of the ten have rows, from the Dragon Isles file's sibling items.)
--
-- THE MECHANISM (`LFGMgr::LoadLFGDungeons`, LFGMgr.cpp:279-341):
--   * a specific entry's teleport target is the `lfg_dungeon_template` row carrying its own
--     `dungeonId`; `LFGMgr::TeleportPlayer` hands exactly that x/y/z/o to `Player::TeleportTo`;
--   * only when that row is absent (or all-zero, the loader's own "no coordinates" sentinel) does the
--     loader fall back to `sObjectMgr->GetMapEntranceTrigger(dungeon.map)` -> the `areatrigger_teleport`
--     row for the map -> its `PortLocID` -> `world_safe_locs`; the fallback is guarded by
--     `dungeon.type != LFG_TYPE_RANDOM`, so a random *category* (MapID -1) is never filled itself;
--   * with neither, it logs the line above, `continue`s and inserts the id only into
--     `CachedDungeonMapStore[0]` - the set the lock filter reads - so the dungeon draws locked, a
--     specific join is filtered out and no random category expands to it (roadmap item 92's lockout).
--   None of the eight maps has an `areatrigger_teleport` row whose PortLocID is a `world_safe_locs` row
--   on that map, so the fallback cannot fire for any of them: the rows below are the whole fix.
--   Also NOT used, deliberately: `Map.db2`'s `CorpseMapID`/`Corpse.X/Y` (that is the *outside* position
--   a ghost leaves through - a party teleported there would land at the world entrance).
--
-- WHERE THE COORDINATES COME FROM - read in the game client, not derived. `game_tele` (the `.tele`
-- table) ships a `<X>Dungeon` row on each of the eight instance maps; a GM character was teleported to
-- each one with `.go xyz <x> <y> <z> <map> <o>` and the spot recorded with `.gps`. The server's own GM
-- log keeps both the command and the authoritative position it ran at (`logs/worldserver/GM.log`:
-- `Command: gps [Player: ... X: 2799.96 Y: -2174.89 Z: 266.837 Map: 2648 (The Rookery) Area: 15042
-- (Keepers Terrace) ...]`), and each arrival point has a screenshot in the reaped
-- `stacks/<slice>-logs-<stamp>/client-evidence/` (`m<map>-*-arrival*.png`):
--
--   map   dungeon                     game_tele row                        x          y           z           o        (`.gps` area)
--   2648  The Rookery                 TheRookeryDungeon                    2799.96   -2174.89     266.837     1.51845  15042 Keepers Terrace / 15328 The Rookery Landing
--   2649  Priory of the Sacred Flame  PrioryOfTheSacredFlameDungeon        3021.39     994.744    514.287     1.67613  15460 Sanctified Grounds
--   2651  Darkflame Cleft             DarkflameCleftDungeon                 244.018     71.8625    90.574     5.36079  15019 Hewn Passage
--   2652  The Stonevault              TheStonevaultDungeon                  149.908     -0.422643  358.076     3.12747  14883 The Stonevault
--   2660  Ara-Kara, City of Echoes   AraKaraCityOfEchoesDungeon           -390.734    279.962    205.262     0.90994  15154 The Shredded Strands
--   2661  Cinderbrew Meadery          CinderbrewMeaderyDungeon             2651.34    -4845.59     99.836     4.70145  15338 The Flaming Taps
--   2669  City of Threads             CityOfThreadsDungeon                -1608.71    -811.503  -1246.8       3.54178  15111 Umbral Bazaar
--   2830  Eco-Dome Al'dani            EcoDomeAldaniDungeon                  791.818   -1053.45    999.725     1.62946  16104 Eco-Dome Al'dani
--
--   Corroboration, and the one place two sources disagree:
--   * 2648 is the only one of the eight with a `world_safe_locs` row on its own map - 100067
--     "11.x Dungeon - The Rookery - Entrance" at exactly (2799.96, -2174.89, 266.837), the same point -
--     whose `Facing` is 90.8922 degrees, i.e. 1.58637 rad against game_tele's 1.51845 (87.000 deg).
--     The row below uses the world-safe's value: that is the arrival facing the loader's own fallback
--     would have applied (`ObjectMgr.cpp:6998` converts `world_safe_locs.Facing` with `DegToRad`), and
--     the Dragon Isles file's rule ("orientation = radians(Facing)"). The two differ by 3.9 degrees,
--     both looking into the dungeon; the client check could not tell them apart.
--   * the other seven have no `world_safe_locs` row on the map, so there is no second source and no
--     disagreement: `game_tele` already stores the orientation in radians.
--   * the points are on the ground and on the navmesh, not just inside the map: `.gps` at 2648 reports
--     `GroundZ: 266.834473 FloorZ: 266.834473` against `Z: 266.837006` and `MMap: 1`; each arrival
--     screenshot shows the character standing in the dungeon's start area (entrance portal/scaffold at
--     hand, first trash ahead) rather than at the world entrance outside.
--
-- WHAT IS NOT HERE, deliberately:
--   * `areatrigger_teleport` rows - the same reason as the Dragon Isles file: the modern entrance
--     teleport lives in client data this core does not load (`AreaTriggerCreateProperties`/
--     `TieredEntrance`), and it is not needed: a coordinate-bearing row never reaches the fallback.
--   * `requiredItemLevel` - 0 on every row, so the client's own `MinGear` keeps gating the join
--     (LFGDungeons.db2: 41 normal/follower, 90 heroic/mythic+, 36 on 2691/2692, 0 on 2989/2990).
--   * map 2662 (The Dawnbreaker, 7 locked ids) and the raid/scenario maps the same log names (2657
--     Nerub-ar Palace, 2769 Liberation of Undermine, 2773 Operation: Floodgate, 2767/2768, 2792, 2805,
--     2810, 2811, 2813, 2825, 2859, 2874, 2912, 2913, 2915, 2923, 2939, 2987, 2993, 3003, 3004, 3014,
--     3022, 3038, 3074, 3077, 3079, 3081 ...): the same class of gap, outside item 154's eight maps.
--   * the 18 all-zero placeholder rows elsewhere in the table: they are the loader's own "no
--     coordinates" sentinel and are filled from the areatrigger fallback where a trigger exists.
--
-- IDEMPOTENT, and guarded on the rows' own identity: the ids are the `lfg_dungeon_template` primary
-- key (`dungeonId`, the id the loader indexes by) and the DELETE names exactly the ids the INSERT then
-- writes - it cannot touch another dungeon's row, and re-running the file replaces only these.
--
-- The nine difficulty variants each id carries are LFGDungeons.db2's own (TypeID, DifficultyID,
-- GroupID, RandomID); the `name` column is that record's name too - including 2657's
-- "The Rookery (Quest)", whose id is why the counts above are 7/7/6/6/7/6/6/6, not 6/6/6/6/6/6/6/6.
--

DELETE FROM `lfg_dungeon_template` WHERE `dungeonId` IN (
2637,2653,2657,2658,2717,2718,2808,          -- The Rookery (2648)
2695,2696,2697,2698,2699,2810,2999,          -- Priory of the Sacred Flame (2649)
2518,2519,2520,2521,2655,2809,               -- Darkflame Cleft (2651)
2693,2694,2701,2720,2721,2724,               -- The Stonevault (2652)
2604,2605,2606,2607,2654,2726,3000,          -- Ara-Kara, City of Echoes (2660)
2689,2690,2691,2692,2700,2811,               -- Cinderbrew Meadery (2661)
2642,2643,2647,2648,2652,2722,               -- City of Threads (2669)
2987,2988,2989,2990,2991,3001                -- Eco-Dome Al'dani (2830)
);

INSERT INTO `lfg_dungeon_template`
  (`dungeonId`, `name`, `position_x`, `position_y`, `position_z`, `orientation`, `requiredItemLevel`, `VerifiedBuild`) VALUES
-- The Rookery - map 2648. world_safe_locs 100067 "11.x Dungeon - The Rookery - Entrance"
-- (2799.96, -2174.89, 266.837, facing 90.8922 deg = 1.58637 rad); game_tele `TheRookeryDungeon`
-- is the same point with 1.51845 rad.
(2637, 'The Rookery', 2799.96, -2174.89, 266.837, 1.58637, 0, 0),   -- difficulty 1  (normal, group 177, random 2516, MinGear 41)
(2653, 'The Rookery', 2799.96, -2174.89, 266.837, 1.58637, 0, 0),   -- difficulty 205 (follower dungeon, group 177)
(2657, 'The Rookery (Quest)', 2799.96, -2174.89, 266.837, 1.58637, 0, 0), -- difficulty 216 (quest variant, group 177)
(2658, 'The Rookery', 2799.96, -2174.89, 266.837, 1.58637, 0, 0),   -- difficulty 2  (heroic, group 178, random 2517)
(2717, 'The Rookery', 2799.96, -2174.89, 266.837, 1.58637, 0, 0),   -- difficulty 23 (mythic)
(2718, 'The Rookery', 2799.96, -2174.89, 266.837, 1.58637, 0, 0),   -- difficulty 8  (mythic+, challenge)
(2808, 'The Rookery', 2799.96, -2174.89, 266.837, 1.58637, 0, 0),   -- difficulty 2  (group 192, random 2807)
-- Priory of the Sacred Flame - map 2649, game_tele `PrioryOfTheSacredFlameDungeon`
-- (3021.39, 994.744, 514.287, 1.67613 rad = 96.035 deg). No world_safe_locs row on this map.
(2695, 'Priory of the Sacred Flame', 3021.39, 994.744, 514.287, 1.67613, 0, 0), -- difficulty 1  (normal, group 177, random 2516)
(2696, 'Priory of the Sacred Flame', 3021.39, 994.744, 514.287, 1.67613, 0, 0), -- difficulty 2  (heroic, group 178, random 2517)
(2697, 'Priory of the Sacred Flame', 3021.39, 994.744, 514.287, 1.67613, 0, 0), -- difficulty 23 (mythic)
(2698, 'Priory of the Sacred Flame', 3021.39, 994.744, 514.287, 1.67613, 0, 0), -- difficulty 8  (mythic+, challenge)
(2699, 'Priory of the Sacred Flame', 3021.39, 994.744, 514.287, 1.67613, 0, 0), -- difficulty 205 (follower dungeon, group 177)
(2810, 'Priory of the Sacred Flame', 3021.39, 994.744, 514.287, 1.67613, 0, 0), -- difficulty 2  (group 192, random 2807)
(2999, 'Priory of the Sacred Flame', 3021.39, 994.744, 514.287, 1.67613, 0, 0), -- difficulty 2  (group 194, random 2993)
-- Darkflame Cleft - map 2651, game_tele `DarkflameCleftDungeon`
-- (244.018, 71.8625, 90.574, 5.36079 rad = 307.152 deg). No world_safe_locs row on this map.
(2518, 'Darkflame Cleft', 244.018, 71.8625, 90.574, 5.36079, 0, 0),  -- difficulty 1  (normal, group 177, random 2516)
(2519, 'Darkflame Cleft', 244.018, 71.8625, 90.574, 5.36079, 0, 0),  -- difficulty 2  (heroic, group 178, random 2517)
(2520, 'Darkflame Cleft', 244.018, 71.8625, 90.574, 5.36079, 0, 0),  -- difficulty 23 (mythic)
(2521, 'Darkflame Cleft', 244.018, 71.8625, 90.574, 5.36079, 0, 0),  -- difficulty 8  (mythic+, challenge)
(2655, 'Darkflame Cleft', 244.018, 71.8625, 90.574, 5.36079, 0, 0),  -- difficulty 205 (follower dungeon, group 177)
(2809, 'Darkflame Cleft', 244.018, 71.8625, 90.574, 5.36079, 0, 0),  -- difficulty 2  (group 192, random 2807)
-- The Stonevault - map 2652, game_tele `TheStonevaultDungeon`
-- (149.908, -0.422643, 358.076, 3.12747 rad = 179.191 deg). No world_safe_locs row on this map.
(2693, 'The Stonevault', 149.908, -0.422643, 358.076, 3.12747, 0, 0), -- difficulty 1  (normal, group 177, random 2516)
(2694, 'The Stonevault', 149.908, -0.422643, 358.076, 3.12747, 0, 0), -- difficulty 2  (heroic, group 178, random 2517)
(2701, 'The Stonevault', 149.908, -0.422643, 358.076, 3.12747, 0, 0), -- difficulty 205 (follower dungeon, group 177)
(2720, 'The Stonevault', 149.908, -0.422643, 358.076, 3.12747, 0, 0), -- difficulty 23 (mythic)
(2721, 'The Stonevault', 149.908, -0.422643, 358.076, 3.12747, 0, 0), -- difficulty 8  (mythic+, challenge)
(2724, 'The Stonevault', 149.908, -0.422643, 358.076, 3.12747, 0, 0), -- difficulty 2  (group 186, random 2723)
-- Ara-Kara, City of Echoes - map 2660, game_tele `AraKaraCityOfEchoesDungeon`
-- (-390.734, 279.962, 205.262, 0.90994 rad = 52.136 deg). No world_safe_locs row on this map.
(2604, 'Ara-Kara, City of Echoes', -390.734, 279.962, 205.262, 0.90994, 0, 0), -- difficulty 1  (normal, group 177, random 2516)
(2605, 'Ara-Kara, City of Echoes', -390.734, 279.962, 205.262, 0.90994, 0, 0), -- difficulty 2  (heroic, group 178, random 2517)
(2606, 'Ara-Kara, City of Echoes', -390.734, 279.962, 205.262, 0.90994, 0, 0), -- difficulty 23 (mythic)
(2607, 'Ara-Kara, City of Echoes', -390.734, 279.962, 205.262, 0.90994, 0, 0), -- difficulty 8  (mythic+, challenge)
(2654, 'Ara-Kara, City of Echoes', -390.734, 279.962, 205.262, 0.90994, 0, 0), -- difficulty 205 (follower dungeon, group 177)
(2726, 'Ara-Kara, City of Echoes', -390.734, 279.962, 205.262, 0.90994, 0, 0), -- difficulty 2  (group 186, random 2723)
(3000, 'Ara-Kara, City of Echoes', -390.734, 279.962, 205.262, 0.90994, 0, 0), -- difficulty 2  (group 194, random 2993)
-- Cinderbrew Meadery - map 2661, game_tele `CinderbrewMeaderyDungeon`
-- (2651.34, -4845.59, 99.836, 4.70145 rad = 269.373 deg). No world_safe_locs row on this map.
(2689, 'Cinderbrew Meadery', 2651.34, -4845.59, 99.836, 4.70145, 0, 0), -- difficulty 1  (normal, group 177, random 2516)
(2690, 'Cinderbrew Meadery', 2651.34, -4845.59, 99.836, 4.70145, 0, 0), -- difficulty 2  (heroic, group 178, random 2517)
(2691, 'Cinderbrew Meadery', 2651.34, -4845.59, 99.836, 4.70145, 0, 0), -- difficulty 23 (mythic, MinGear 36)
(2692, 'Cinderbrew Meadery', 2651.34, -4845.59, 99.836, 4.70145, 0, 0), -- difficulty 8  (mythic+, challenge, MinGear 36)
(2700, 'Cinderbrew Meadery', 2651.34, -4845.59, 99.836, 4.70145, 0, 0), -- difficulty 205 (follower dungeon, group 177)
(2811, 'Cinderbrew Meadery', 2651.34, -4845.59, 99.836, 4.70145, 0, 0), -- difficulty 2  (group 192, random 2807)
-- City of Threads - map 2669, game_tele `CityOfThreadsDungeon`
-- (-1608.71, -811.503, -1246.8, 3.54178 rad = 202.929 deg). No world_safe_locs row on this map.
(2642, 'City of Threads', -1608.71, -811.503, -1246.8, 3.54178, 0, 0), -- difficulty 1  (normal, group 177, random 2516)
(2643, 'City of Threads', -1608.71, -811.503, -1246.8, 3.54178, 0, 0), -- difficulty 2  (heroic, group 178, random 2517)
(2647, 'City of Threads', -1608.71, -811.503, -1246.8, 3.54178, 0, 0), -- difficulty 23 (mythic)
(2648, 'City of Threads', -1608.71, -811.503, -1246.8, 3.54178, 0, 0), -- difficulty 8  (mythic+, challenge)
(2652, 'City of Threads', -1608.71, -811.503, -1246.8, 3.54178, 0, 0), -- difficulty 205 (follower dungeon, group 177)
(2722, 'City of Threads', -1608.71, -811.503, -1246.8, 3.54178, 0, 0), -- difficulty 2  (group 186, random 2723)
-- Eco-Dome Al'dani - map 2830, game_tele `EcoDomeAldaniDungeon`
-- (791.818, -1053.45, 999.725, 1.62946 rad = 93.361 deg). No world_safe_locs row on this map.
(2987, 'Eco-Dome Al''dani', 791.818, -1053.45, 999.725, 1.62946, 0, 0), -- difficulty 1  (normal, group 177, random 2516)
(2988, 'Eco-Dome Al''dani', 791.818, -1053.45, 999.725, 1.62946, 0, 0), -- difficulty 2  (heroic, group 178, random 2517)
(2989, 'Eco-Dome Al''dani', 791.818, -1053.45, 999.725, 1.62946, 0, 0), -- difficulty 23 (mythic, MinGear 0)
(2990, 'Eco-Dome Al''dani', 791.818, -1053.45, 999.725, 1.62946, 0, 0), -- difficulty 8  (mythic+, challenge, MinGear 0)
(2991, 'Eco-Dome Al''dani', 791.818, -1053.45, 999.725, 1.62946, 0, 0), -- difficulty 205 (follower dungeon, group 177)
(3001, 'Eco-Dome Al''dani', 791.818, -1053.45, 999.725, 1.62946, 0, 0); -- difficulty 2  (group 194, random 2993)
