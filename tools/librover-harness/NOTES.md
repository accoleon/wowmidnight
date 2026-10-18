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
`GetUnitSpeed` 0,7,7,4.72), `C_PlayerInfo.GetGlidingInfo` false, reputation zero (`C_Reputation.GetFactionDataByID`, `ZGV:GetReputation`), `GetAchievementInfo`
not earned, covenants false, `C_Traits.GetConfigIDByTreeID` nil, no house (`C_Housing`, `C_HousingNeighborhood`,
`ZGV.Modules.Housing.House` nil), `C_Garrison` absent.

## What 681 did (profile drives the stubs; smoke cases)

`harness smoke [DIR]` (default `cases/smoke`) routes every `<case>.json`, validates the route against `route.schema.json`,
checks `<case>.expect.json` and prints `PASS <id> found=<b> hops=<n> total=<s>` / `FAIL <id> <matcher>` then
`smoke: N/10 pass` (exit 0 only when all pass; ~8 s for 10 cases). `case.schema.json` has `additionalProperties:false`, so the
expectations are **sidecar** files. Vocabulary: `found`; `must_use` / `must_not_use` = lists of hop matchers
`{kind?, title_re?, src_map?, dst_map?}` (all given fields must hold on one hop; `title_re` is a regex search over the
cleaned hop title; maps are MapIDs, so **all of Pandaria is 870** - a matcher cannot say "from Jade Forest" by `src_map`,
it says it by the unique title).

Profile field -> stub map (nothing below reads a hard-coded value):

| profile field | stub that reads it |
|---|---|
| `player.level` | `UnitLevel`, `ZGV.GetPlayerPreciseLevel` |
| `player.faction/race/class` | `UnitFactionGroup/UnitRace/UnitClass`, `ZGV.RaceClassMatch` (new) |
| `player.known_spells` | `IsSpellKnown` |
| `player.items` | `C_Item.GetItemCount/IsUsableItem`, `PlayerHasToy` |
| `player.completed_quests` | `C_QuestLog.IsQuestFlaggedCompleted`, ConditionEnv `completedq/completedallq` |
| `player.active_quests` | `C_QuestLog.IsOnQuest` (new), ConditionEnv `questactive`, `haveq` (new) |
| `player.auras` | `C_UnitAuras.GetPlayerAuraBySpellID`, ConditionEnv `hasbuff` |
| `player.cooldowns` | `C_Spell.GetSpellCooldown` (also feeds `Lib:GetCooldownWithoutGCD`, which LibRover calls at :2225/:2338), `C_Container.GetItemCooldown`; remaining s > 0 -> `{startTime = now, duration = remaining}` |
| `player.known_taxi_nodes` | `Node.known = true` on the matching `LibRover.nodes.taxi` after startup (`API.drive`); by `taxinodeID` or, for nodes without one, by the DB2 TaxiNodes name before the comma (heuristic). Unlisted nodes stay `nil` ("maybe"), not `false`: LibTaxi's own source is a scan of the open taxi map, which the harness never runs. Verified: ids 2,6,7 mark 3/3 nodes (case_b route unchanged) |
| `player.bind` | **still the nearest-inn heuristic** (`GetBindLocation` -> nearest `LibRover.nodes.inn` on the bind's map); an exact read needs the hearth-binding inn named per profile, not cheap |
| `world.active_events`, `world.time_utc` | `C_DateAndTime.GetCurrentCalendarTime` (= `time_utc`), `C_Calendar.GetNumDayEvents/GetDayEvent` (every name = a running `HOLIDAY` event, start `time_utc - 1 d`, end `+ 1 d`, `eventID` reverse-looked from `ZGV.WorldEventIDs`), `GetServerTime`. **`ZGV:FindEvent`, `ZGV.WorldEventIDs` and `ZGV.F.GetSecondsFromTime` are the addon's own source text** (`ZygorGuidesViewer.lua:3342/3358`, `Functions.lua:2189`) extracted and compiled unchanged (`load_addon_source`); `isevent` is Parser.lua:583 as written; `ZGV.IsSecret` is false. The 680 case-name-compare `FindEvent` stub is gone |
| `world.phases` | `ZGV.InPhase` (exact name compare) |
| `start`, `dest` | `UnitPosition`, `GetBestMapForUnit`, `GetPlayerMapPosition`, `GetInstanceInfo`, `FindPath` target |

New minimal stubs for names a smoke case reached (each commented in `stubs.lua`): ConditionEnv `haveq`, `covenantfeature`
(0 = no covenant network), `ZGV.RaceClassMatch`, `C_QuestLog.IsOnQuest`. Strict mode still raises for the rest. Still unstubbed and
**not reached** by any of the 10 cases: `C_TaxiMap.*`, landmarks, `C_Scenario`, `HasFlyingMount`, `C_MountJournal`,
`C_Map.GetMapRectOnMap`, ConditionEnv `skill`, the `HBDragons.lua` shim.

### Smoke cases (`cases/smoke/`, start/dest from `data_transit.lua`'s zone %-coords through the harness's own UiMap transform)

All Alliance human warrior (Horde orc warrior), level 70, bind in the faction capital, `use_hearth:false` (a hearth to a capital
bind would otherwise trivialise 1, 2, 7-10; recorded per the brief), except 5/6 (Dwarf priest, `use_hearth:true` as `case_b`).
Cases 7 and 10 set `completed_quests:[67030]` (the Valdrakken portals' `PlayerCompletedQuest(67030)` cond). Case 1-4 and 8-9
differ only in `world.active_events`.

Choices where the first matcher was too loose (the invariant was made *more precise*, never weaker):
- case 2: `src_map:870` is the whole of Pandaria; the no-event route legitimately uses the Vale of Eternal Blossoms mage-tower
  portal, titled "Click the Portal to Stormwind City". The event portal's title is exactly "Click the Portal to Stormwind", so the
  matcher is `Scenic Getaway|Portal to Stormwind$`.
- case 9: the permanent Horde exit (data_transit.lua:2025) is used (walk hop titled "Click the Portal to Orgrimmar", then a portal
  hop "Arrive at Orgrimmar"), so the matcher also requires `kind:portal`; case 8 (event on) has the same matcher satisfied.
- case 5: L20 and L60 (case 6) return the **same route** (12 hops, 1005.0 s, Deeprun Tram): the Honor Hold mage portal (:1619) is also
  gated by `chromie 6` (`UnitChromieTimeID` = 0), so level alone does not open it. Case 6 therefore only guards `found`.

Counterfactual (case 1 with `active_events` flipped to `[]`, then restored):

    FAIL smoke-01-jf-sw-lita must_use {"kind": "portal", "title_re": "Click the Portal to Stormwind$", "src_map": 870, "dst_map": 0}
    smoke: 9/10 pass

## Left for 683 (C++ diff) and later

- `GetBindLocation` is still a heuristic; `world_to_ui` is still the box heuristic (a profile UiMap hint would remove it).
- Taxi "unknown" (`known == false`) is never set, only `true`; a case that needs a *known-absent* taxi cannot be written yet.
- Instance-transit collapse (see Route mapping) still needs the C++ side's decision. Hop `z` of intermediate nodes is 0.
- Not profile-driven: reputation, achievements, covenants, housing, garrison, mounts/flying (`IsFlying`, `GetUnitSpeed`: ground), `Chromie` time (0).
- `harness smoke` expectations are a Lua-oracle contract; 683 should run the same `.expect.json` against the C++ route (`found`, `must_use`,
  `must_not_use` are oracle-independent).
- `HBDragons.lua` shim not loaded; `C_Map.GetMapGroupID/GetMapGroupMembersInfo` nil; `MapCoords.lua` fix-ups not replicated.

## 683 (oracle diff)

Selftest (`harness diff --selftest`, ~8 s):

    selftest: seeds smoke-01-jf-sw-lita=c smoke-02-jf-sw-no-event=b smoke-03-sw-jf-lita=a, control smoke-04-sw-jf-no-event matches
    selftest: ok

- The Lua routes carry no `content_key` (null), so the b-seed moves a portal hop's `dst` 100 yd; a key on only one side falls back to endpoints.
- Match is by `case_id`, not filename. Only the first failed clause (a, then b, then c) is reported/ledgered per case.
- `ledger.jsonl` does not exist until the first real mismatch.

Left for 689: run each `.expect.json` (`found`, `must_use`, `must_not_use` are oracle-independent) against the cpp oracle's routes, produce
cpp route JSONs, and run the first real `lua~cpp` diff, recording the baseline pass rate on item 678.
