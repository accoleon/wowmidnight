# Lua harness - notes (item 680, T1a of umbrella 678)

`harness route <case.json>` runs LibRover's real engine + data in-process under lupa's bundled LuaJIT
(`lupa.luajit21`, pinned in the script header; no system lua) and prints one route JSON (`oracle: "lua"`).
Files: `harness` (Python driver, DB2 -> Lua tables via `dev-tools/wowdb2`), `lua/loader.lua` (stub environment +
file loader), `lua/stubs.lua` (one function per stub group, extend in place for 681).

## Run

    tools/librover-harness/harness route tools/librover-harness/examples/case_b.json > /tmp/r680.json   # exit 0
    tools/librover-harness/check-contract --route /tmp/r680.json        # route ok: found=true hops=12   (or: harness validate)
    tools/librover-harness/check-contract docs/librover-port.md         # schemas ok: 3 case(s), 3 route(s) / source refs ok: 104/104

Measured wall clock for case_b (this host): **0.9 s** total (db2 load 0.4 s, addon files 0.1 s, startup 12 frames +
search 0.2 s). Cases a and c also run in < 1 s. Acceptance bound is 120 s.
Exit status: 0 found, 1 no route or an UNSTUBBED hit, 2 usage/runtime error. `--raw-instances` keeps hops inside
instance maps; `HARNESS_DISCOVER=1` makes an UNSTUBBED read log + return a permissive ghost instead of raising, to list
every gap in one run (the route is then untrustworthy - never use it as an oracle answer).

## How it loads

Load order is what the xml files say: `Libs/LibStub`, `CallbackHandler-1.0`, `HereBeDragons-2.0.lua` (a Zygor fork, lib
name `HereBeDragons-ZGV`), then `Libs-Retail/Libs.xml` (LibTaxi data + LibTaxi, LibRover data files, the baked
`Data-Retail/LibRoverCache_<faction>.lua`, `baked_neutral.lua`, then `Libs/LibRover-1.0/lib.xml` = engine). The addon
table every file receives as `...` is the `ZygorGuidesViewer` global (stubbed). `HBDragons.lua` (Zygor shim: pins,
`FixPhasedContinents`) is not loaded; HBD's own `mapData` feeds `ZGV.MapCoords.MAPDATA`/`Mdist`.
Stubbed libraries: `AceTimer-3.0` (no-op timers), `LibBabble-SubZone-3.0` (identity table), frames/`CreateFrame`, events.
The engine starts from the baked neighbourhood cache (version 728 == data version 728), exactly as the client does.

Every global not stubbed raises `UNSTUBBED: <name>` (metatable `__index` on the env, on `ZGV`, `ZGV.db*`, `ZGV.Parser.*`,
`ZGV.MapCoords`, `ZGV.Localizers`, `C_*` tables). Names the engine only tests for existence are in `NIL_OK`
(`loader.lua`; incl. `LibStub`, `C_Garrison`, `DEBUG_MATCHING`, `PlayerGetTimerunningSeasonID`).

Driving: `_StartupThread` is stepped with `Lib:StartupStep(50)` until the thread dies (12 steps); the search is
`Lib:FindPath(0,..)` (am=0 = "the player", via the `GetBestMapForUnit`/`GetPlayerMapPosition`/`UnitPosition` stubs on
`case.start`) then `Lib:OnUpdate(1/60)` until the handler gets `success`/`failure`. The clock (`debugprofilestop`,
`GetTime`) is fake: it starts at 1000 s (CheckMaxSpeeds, `LibRover-1.0.lua:4785`, treats a young clock as "checked <1 s
ago") and advances 0.5 ms per call. `Lib.UpdateConfig` is replaced by "copy `case.config` into `Lib.cfg`", so `GetCFG`
returns the case's values and `ZGV.db` is never read for config (`ZGV.db.profile.pathfinding`/`char`/`global.travelmode`
exist only so `DoStartup` runs).

## Coordinates

World yards `{map,x,y,z}` are TrinityCore order (x north, y west), which is also what `UnitPosition` returns and what
HBD's `GetWorldPosFromMapPos` vector holds (`GetXY()` = x, y). UiMap -> world uses the primary `UiMapAssignment` of the
map (lowest `OrderIndex`): `worldX = RegionMax.x - v*(range)`, `worldY = RegionMax.y - u*(range)`, scaled by
`UiMin/UiMax`. `C_Map.GetMapWorldSize` is the same box extrapolated to the full map.
World -> UiMap (case start/dest, `GetBestMapForUnit`) cannot use terrain areas, so `API.world_to_ui` picks among the
zone/dungeon-type assignment boxes holding the point: (1) drop a box that contains every other candidate (The Great
Sea), (2) if one box lies inside another (Ironforge inside Dun Morogh) keep the inner ones, (3) nearest box centre as a
fraction of box size (Blasted Lands over Swamp of Sorrows at -11038,-3445). **Heuristic; 681 should revisit** (a profile
could carry an explicit UiMap hint, or areas could come from AreaTable + world DB).
`z` of an intermediate hop endpoint is 0 (UiMap has no z); the first `src` / last `dst` are the case's start / dest.

## Route mapping

hop i = result node i-1 -> node i, `kind` from node i's `link.mode`: walk/fly as is, swim->walk, portal/courtesy/
teleport/mole->portal, ship/ferry->ship, zeppelin, tram, taxi as is, spell/astralrecall/mageteleport->spell,
useitem/ghearth/dhearth/whistle->item, hearth->hearth. An unmapped mode is an error (exit 2), not a guess.
`cost_s` = node.cost delta; `total_cost_s` = last node.cost; `title` = node text with colour codes stripped;
`content_key` = null (s10 item 3). **Instance transits are collapsed**: Deeprun Tram is portal-in, walk inside map 369,
portal-out; the default output is ONE hop (kind of the entering link = `portal`, dst = the exit), so case_b's endpoints
are all map 0 as the acceptance asks. `--raw-instances` gives the 3 hops through map 369. Decision for 683 (diff): apply
the same collapse to the C++ router's route, or switch the default.

case_b result (this host): found, total_cost_s 1005.0, 12 hops (walk to the Ironforge tram portal, tram to Stormwind,
walk Stormwind -> Elwynn -> Deadwind Pass -> Swamp of Sorrows -> Blasted Lands). It does not use the level-58 portal
(gameobject 195141); the example `route_b.json` is a shape illustration and was not matched.

## Fixes the real data needed under LuaJIT

- `data_transit.lua:592` has `\<` in a string: PUC Lua 5.1 (WoW) reads it as `<`, LuaJIT 2.1 rejects it. `loader.lua`
  retries a failing chunk with the backslash dropped from odd-length runs before a non-escape character (only on that error).
- The engine captures many globals as locals at load, so those must exist before the file loads (e.g. `C_Housing`,
  `C_Spell`, `BASE_MOVEMENT_SPEED`, LibTaxi's `TaxiNodeName`...).

## Stubs that are real (profile/DB driven) vs defaulted

Real: `UnitLevel/FactionGroup/Race/Class`, `IsSpellKnown`, `IsQuestFlaggedCompleted`, `C_Item.GetItemCount/IsUsableItem`,
`PlayerHasToy`, `C_UnitAuras.GetPlayerAuraBySpellID`, ConditionEnv `hasbuff/questactive/completedq/completedallq/
isevent` + `ZGV:FindEvent` (case `world.active_events`, upper-cased like `Parser.lua`), `ZGV.InPhase`, `UnitPosition`,
`GetBestMapForUnit`, `GetPlayerMapPosition`, `GetInstanceInfo`, `GetBindLocation` (name of the nearest inn node to
`player.bind` on its map), `C_Map.GetMapInfo/GetMapChildrenInfo/GetWorldPosFromMapPos/GetMapWorldSize/GetMapLevels`
(UiMap, UiMapAssignment, ContentTuning min/max level), `ZGV.GetMapInfo/GetMapContinent/GetMapNameByID`,
`ZGV.MapCoords.Mdist/MAPDATA`.
Defaulted ("false/zero", s4a last rows): on ground (`UnitOnTaxi/IsFlying/IsSwimming/IsSubmerged/IsIndoors` false,
`GetUnitSpeed` 0,7,7,4.72), `C_PlayerInfo.GetGlidingInfo` false, `C_Spell.GetSpellCooldown` {0,0}, `C_Container.
GetItemCooldown` 0, reputation zero (`C_Reputation.GetFactionDataByID`, `ZGV:GetReputation`), `GetAchievementInfo`
not earned, covenants false, `C_Traits.GetConfigIDByTreeID` nil, no house (`C_Housing`, `C_HousingNeighborhood`,
`ZGV.Modules.Housing.House` nil), `C_Garrison` absent.

## Left for 681 (UNSTUBBED / not profile-driven)

Nothing raised UNSTUBBED on cases a, b or c (strict mode, exit 0). Not yet covered, so a case that reaches them gets the
default above or raises UNSTUBBED:
- profile fields not read yet: `player.cooldowns` (spell/item cooldowns -> `C_Spell.GetSpellCooldown`,
  `GetCooldownWithoutGCD`, `C_Container.GetItemCooldown`), `player.known_taxi_nodes` (`IsTaxiKnown`, LibTaxi's known
  set; the `taxi` stub group is empty and `LibTaxi` is the real library fed nothing), `world.time_utc` (no calendar:
  `C_DateAndTime`, `C_Calendar` are not stubbed, `FindEvent` ignores dates), `player.bind` exact (nearest-inn heuristic);
- unstubbed names (s4b): `C_TaxiMap.GetTaxiNodesForMap/GetAllTaxiNodes`, `GetTaxiTripTime`-side calls into the taxi UI,
  `C_WorldMap.GetMapLandmarkInfo`, `GetMapLandmarkInfo`, `GetNumMapLandmarks`, `C_Scenario.IsInScenario`,
  `IsWintergraspControlled`, `IsVindicaarIn`, `GetVindicaarPosition`, `GetMoleLocation`, `HasFlyingMount`,
  `C_MountJournal.*`, `HasAchievement`, `GetGlyphSocketInfo`, `C_Garrison.GetGarrisonInfo`, `C_Map.GetMapRectOnMap`,
  `GetMapZones/GetMapContinents/GetFloorByMapID`, `ZGV.GetCurrentMapID`, `ZGV.IsLegionRemix`, ConditionEnv `skill`,
  `covenantfeature`, `LibRover.Housing/Cantrips` runtime state;
- `HBDragons.lua` shim not loaded; `C_Map.GetMapGroupID/GetMapGroupMembersInfo` return nil (no UiMapGroup read);
  `MapCoords.lua` fix-ups (continent overrides, `InstanceMapsRev` rows) are not replicated;
- `wowdb2` gap: none blocking. `UiMapAssignment` floats are split by wowdb2 into `Region1X..Region2Z`, used as min/max.
