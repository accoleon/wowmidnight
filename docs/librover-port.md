# LibRover C++ port - the contract (item 679, umbrella 678)

This is the one document every slice of the LibRover port (items 679-696) quotes: the decisions, the
architecture, the engine map, the WoW API stub surface, the two JSON schemas, the pricing modes, the match
rule, the ledger and overlay formats, the ban/defect rules, the slice plan and the open questions. It adds no
decision of its own; where the source contradicts a decision it is listed in section 10 instead.

Reference notation (checked by `tools/librover-harness/check-contract docs/librover-port.md`): `E:` =
`client/_retail_/Interface/AddOns/ZygorGuidesViewer/Libs/LibRover-1.0/` (engine), `T:` = `.../Libs/LibTaxi-1.0/`,
`D:` = `.../Libs-Retail/LibRover-1.0/` (data), `C:` = `trinitycore/src/server/game/Bots/` (bots branch @
e6e849963a). `client/` and `trinitycore/` are read through the root checkout only, never copied.

## 1. Decisions (verbatim, item 617, user 2026-10-17)

Source: `tools/roadmap/roadmap show 617`, field *delivered*. Each cell is the user's answer as recorded there.

| Round | Question | Verbatim answer |
|---|---|---|
| 0 | steering | 'Right, we need to refactor this - the BotTravelMgr is obviously wrong, and it needs to think/route/edge like LibRober, which we have items for. Thus, make these few items wait on the librover work, and ultimately the BotTravelMgr needs to be a C++ port of LibRover and its rules. There's no guarantee that librover has no bugs or mistakes, but it is used a lot by a lot more people and systems.' |
| 1 | Fidelity | 'Port the engine itself (Recommended)' |
| 1 | Edge source | 'LibRover only; engine prices (Recommended)' |
| 1 | Oracle | 'Both diff against real libRover and standalone lua harness, until we get good confidence that they match.' |
| 1 | Cutover | 'Flag, then delete old (Recommended)' |
| 2 | Walk legs | 'Navmesh, LibRover's costs (Recommended)' |
| 2 | Conditions | 'Compiled typed tree (Recommended)' |
| 2 | Bot state | 'The bot's real state (Recommended)' |
| 2 | Old items | 'Re-scope under the port (Recommended)' |
| 3 | Flight paths | 'Compile Zygor fpath steps (Recommended)' |
| 3 | Match rule | 'Same hops, cost within 15% (Recommended)' |
| 3 | Confidence | '>=98% of >=500 cases (Recommended)' |
| 3 | Data refresh | 'Pinned, regenerate on purpose (Recommended)' |
| 4 | Slice order | 'Oracles first (Recommended)' |
| 4 | Hop failure | 'Ban globally + report' |
| 4 | Interim | 'Leave them (Recommended)' |
| 4 | Priority | 'P1 (Recommended)' |
| 5 | Ban trigger | 'Deterministic only (Recommended)' |
| 5 | Ban length | 'Persisted until cleared' |
| 5 | Report sink | 'New bot_travel_edge_defect (Recommended)' |
| 5 | steering | 'Keep grilling me. ultrathink on the problem and task. Create a workable plan for sonnet subagents.' |
| 6 | Diff pricing | 'LibRover pricing mode for diffs (Recommended)' |
| 6 | Ban key | 'Content key; GM or source change (Recommended)' |
| 6 | Client state | 'Overrides + a few staged (Recommended)' |
| 6 | Item shape | 'Mint all, brief just-in-time (Recommended)' |
| 7 | Scope | 'Every trip (Recommended)' |
| 7 | Perf budget | 'Sync, <=2 ms p99, cached (Recommended)' |
| 7 | C++ oracle | 'Console command on a slice (Recommended)' |
| 7 | Ratchet | 'Pass-rate ratchet (Recommended)' |
| 8 | LibRover bug | 'Overlay fix, ledgered (Recommended)' |
| 8 | DB gap | 'Drop + count, file DB fixes (Recommended)' |
| 8 | 617 metric | 'Keep it, add travel metrics (Recommended)' |
| 8 | Wave 1 | '3 in parallel (Recommended)' |

Facts recorded with the rounds: raw Zygor guides hold ~1,218 fpath steps and `bot_guide_step` has no fpath action
(the compiler drops them); 18,514 give-ups in 24 h, ~17.45k from Love is in the Air portals 411616/414929 offered by
the ungated synthetic `_portals` edges (`C:BotTravelMgr.cpp:3145-3160`) although the compiled edge carries gate
`game_event 8` (`D:data_transit.lua:687`).

What the answers mean for the build (derived, not new): the engine's *shape* is ported (node model, link rules, the
Dijkstra relax and its cost terms), edges come only from the compiled LibRover tables, engine data (transport
timetables, taxi paths, `SpellInfo` cast/cooldown, measured hops) only supplies prices, never edges.

## 2. Architecture

**Stays** (the 521 planner work, `docs/librover-travel.md` s6 at `docs/librover-travel.md:262-311`):
- the compiled tables `bot_travel_edge` / `bot_travel_gate` (`docs/librover-travel.md:262-311`, gate JSON `docs/librover-travel.md:312-349`, edge kinds from `docs/librover-travel.md:350`) and their compiler `tools/travel-compiler/compile_travel.py`
  (`travel_cond.py` Lua cond -> typed tree, `travel_data.py`, `travel_db.py` world-DB cross-check, `travel_vocab.py`
  declared predicates);
- the typed-tree evaluator `C:BotTravelMgr.cpp:3221` (`EvalGate`, declared `C:BotTravelMgr.h:610`);
- the hop executors: `C:BotTravelMgr.cpp:2092` (`UsePortal`) and the dispatch shape of `C:BotTravelMgr.cpp:3543` (`ExecutePlanHop`).

**New**: `BotRouter`, a C++ unit that holds
1. the LibRover **node model** built from the compiled edges plus the engine's own taxi/transport/portal/teleport
   nodes (port of `E:Node.lua:30` `LibRover_Node:New`, `E:Node.lua:52` `AddNeigh`, `E:LibRover-1.0.lua:552` `AddNode`,
   `E:LibRover-1.0.lua:1110` `SmartAddNode`);
2. the **link rules** (which nodes get walk/fly links, border nodes, same-map region rules: `E:Region.lua:14`,
   `E:Region.lua:57`, `E:Region.lua:91`; `E:LibRover-1.0.lua:1219` `RemoveUselessWalkLinks`) with walk legs priced on the
   navmesh (round 2);
3. the **search** (Dijkstra over an open set, `E:NodeSetHeap.lua:20`, `E:NodeSetHeap.lua:77`, `E:NodeSetHeap.lua:93`,
   relax in `E:LibRover-1.0.lua:3088`), the **cost terms** (section 6) and the **start-node rules**
   (`E:LibRover-1.0.lua:2135`);
4. a **`PlayerState` interface**: every read of player or world state the engine and the conditions make goes through
   it. Two implementations: `PlayerStateLive` (a `Player*`: real spells, quests, taxi mask, cooldowns, bind, auras)
   and `PlayerStateProfile` (a case profile, section 5). The same router code answers a live bot and the console
   command `.bots travel plan <case-file>` (round 7, "Console command on a slice").

**Deleted** (slice 696, after the live soak; `C:` lines are bots @ e6e849963a):

| symbol | where | note |
|---|---|---|
| `LoadTeleports` | `C:BotTravelMgr.cpp:437` | teleport edges come from the compiled table |
| `PriceTeleport` | `C:BotTravelMgr.cpp:612` | priced by the router |
| `LoadPortals` (`_portals`) | `C:BotTravelMgr.cpp:745` | the ungated source of the 617 failure |
| `LoadTransit` edge part | `C:BotTravelMgr.cpp:854` | transport timetables stay as price data |
| `EstimateTravelTime` | `C:BotTravelMgr.cpp:1105` | callers move to `BotRouter` |
| `PriceTransit` | `C:BotTravelMgr.cpp:1679` | |
| `PickTravelMode` | `C:BotTravelMgr.cpp:1838` | |
| `CanTravelTo` | `C:BotTravelMgr.cpp:2207` | |
| `CanHearthTo` | `C:BotTravelMgr.cpp:2251` | hearth is a router start rule |
| `LoadPlanner` | `C:BotTravelMgr.cpp:3051` | replaced by the router's table load |
| synthetic portal edges | `C:BotTravelMgr.cpp:2830`, `C:BotTravelMgr.cpp:3145-3160` | the 617 root cause |
| `HasPlannerExecutor` | `C:BotTravelMgr.cpp:3199` | |
| `PlanTravel` | `C:BotTravelMgr.cpp:3315` | old planner |

Callers to switch (slice 694): `BotQuestMgr.cpp` (10 uses), `BotArchaeologyMgr.cpp` (3), `BotGuideMgr.cpp` (1);
find them with `rg -n "CanTravelTo|EstimateTravelTime|PickTravelMode" trinitycore/src/server/game/Bots`. The flag
is `Bot.Travel.Router` (0 = old code, 1 = router); the old code is deleted only in 696.
The defect ledger of the old model is `bot_problematic_quests` (`CHAR_UPS_BOT_PROBLEM`, `trinitycore/src/server/database/Database/Implementation/CharacterDatabase.cpp:921`);
the new `bot_travel_edge_defect` is separate, keyed by content key (section 8).

## 3. LibRover engine map

Unit = the C++ file/class that ports it. All lines are in `E:LibRover-1.0.lua` unless stated; engine is ~6.4k lines.

| engine function | what it does | ports to |
|---|---|---|
| `getdist` `E:LibRover-1.0.lua:258` | node-to-node distance in yards (cross-map = huge) | `RouterGeometry` |
| `AddNode` `E:LibRover-1.0.lua:552` | registers a node, links it to neighbours | `RouterGraph::AddNode` |
| `HandleSpellsAndItems` `E:LibRover-1.0.lua:733` | tags spell/item teleports so start-node rules can find them | `RouterGraph` (load) |
| cond env `E:LibRover-1.0.lua:740-755` | the table conditions run in: `PlayerLevel`, `PlayerCompletedQuest`, `hasbuff`, ... | typed tree (compiler) + `PlayerState` |
| `ParseDataCond` `E:LibRover-1.0.lua:756` | `loadstring` + `setfenv(cond_env)` | compile-time only (`travel_cond.py`) |
| `__SmartAddTextNodes` `E:LibRover-1.0.lua:785` | the edge DSL parser (`A/f x,y -to- B/f x,y {mode:..} {cond:..} {fac:..}`) | compiler (root tooling), not C++ |
| `__SmartAddArrayNodes` `E:LibRover-1.0.lua:958` | table-form edge data | compiler |
| `SmartAddNode` `E:LibRover-1.0.lua:1110` | picks text vs array form | compiler |
| `InitializeTaxis` `E:LibRover-1.0.lua:1177` | taxi nodes from LibTaxi | `RouterGraph` (taxi) |
| `RemoveUselessWalkLinks` `E:LibRover-1.0.lua:1219` | drops walk links made redundant by a taxi link | `RouterGraph` (link rules) |
| `_StartupThread` `E:LibRover-1.0.lua:1323` | the whole load sequence | `BotRouter::Load` |
| `ProcessBakedNeighbourCache` `E:LibRover-1.0.lua:1893` | loads the baked neighbour cache (`D:baked_neutral.lua:1`) | not ported: neighbours are computed from the navmesh/regions at load |
| `DoStartup` `E:LibRover-1.0.lua:1982` | startup driver | `BotRouter::Load` |
| `SetupInitialQuickTravel` `E:LibRover-1.0.lua:2135` | start-node instant travel: spells, items, hearth; cooldown `coolrem` `E:LibRover-1.0.lua:2201-2245`; `link.cost = casttime + coolrem + cost` `E:LibRover-1.0.lua:2271-2288`; hearth noise `E:LibRover-1.0.lua:2272` | `RouterStartRules` |
| `QueueFindPath` `E:LibRover-1.0.lua:2375` | async request queue | not ported (router is synchronous, round 7) |
| `FindPath` `E:LibRover-1.0.lua:2614` | builds start/end nodes, runs the search | `BotRouter::Plan` |
| `InitializePath__RemoveStartEnd_Threaded` `E:LibRover-1.0.lua:2778` | removes the previous start/end/temp nodes | `BotRouter::Plan` (scratch graph) |
| `StepPath` `E:LibRover-1.0.lua:3088` | "THE WORKHORSE": pop cheapest, relax neighbours, link costs | `RouterSearch::Step` |
| `BuildResults` `E:LibRover-1.0.lua:3954` | walks parents back from the end node | `RouterResult` |
| `ReportPath` `E:LibRover-1.0.lua:3970` | post-processes the result (taxi runs, merged walks) | `RouterResult` |
| `Explain` `E:LibRover-1.0.lua:5463` | human-readable route explanation | `explain` field of the route schema |
| `DebugBanLink` `E:LibRover-1.0.lua:5567` | engine's own link ban (debug only) | model for the global ban (section 8) |

Data structures: `E:Node.lua:30` / `E:Node.lua:52`; heap `E:NodeSetHeap.lua:20` (`CompareNodes`), `E:NodeSetHeap.lua:77`
(`Add`), `E:NodeSetHeap.lua:93` (`RemoveCheapest`); `E:Region.lua:14` / `E:Region.lua:57` / `E:Region.lua:91`.
Flight paths: `T:LibTaxi-1.0.lua:253` (`GetTaxiTripTime`), `T:LibTaxi-1.0.lua:516`
(`GetAllBlizNodesForCurrentContinent`), `T:LibTaxi-1.0.lua:530` (`GetBlizNodesByEverything`), `T:LibTaxi-1.0.lua:804`
(`GetTotalFlightTimeTo`).

Data files (`D:`, line counts at the pin): `D:data_transit.lua:1` (3195 lines; transit, portals, gossip),
`D:data.lua:1` (1869), `D:data_dungeons.lua:1` (1973), `D:data_inns.lua:1` (1095), `D:data_floorcrossings.lua:1` (642),
`D:data_borders.lua:1` (376), `D:data_items.lua:1` (262), `D:data_advanced.lua:1` (208), `D:data_indoors.lua:1` (9),
`D:baked_neutral.lua:1` (6). Example rows: `D:data_transit.lua:687` (Jade Forest -> Elwynn, `{fac:A}` and an
`isevent('Love is in the Air')` cond), `D:data_transit.lua:729` (Horde twin), `D:data_transit.lua:1620` (Stormwind
mage-tower portal to Blasted Lands), `D:data_transit.lua:1876` (Dark Portal, `PlayerLevel() >= 10 and
ZGV.InPhase('Old Blasted Lands')`). Live: `bot_travel_edge` id 26 = `D:data_transit.lua:687`, gate 1867811471 =
`{"p":"game_event","a":[8]}`.

## 4. WoW API stub inventory

Measured 2026-10-17 over `E:LibRover-1.0.lua`, `E:Node.lua`, `E:Region.lua` and `T:LibTaxi-1.0.lua` with
`rg -o '\b(C_[A-Za-z]+\.[A-Za-z]+|Unit[A-Z]\w*|Is[A-Z]\w*|Get[A-Z]\w*|Has[A-Z]\w*|ZGV\.\w+|HBD:\w+)\('`;
the number is the call-site count, and the harness slice (680) recounts with the same command to size its stubs.
The recount finds ~190 distinct names; about 120 are real WoW API / Zygor-service calls (the rest are the library's
own methods such as `GetNeigh`, `GetTitle`, `GetWidth`, which are not stubs).

**4a. Player state - overridden from the case profile** (`PlayerState` reads; in the client oracle these are the
override layer of item 686 - `tools/client-testing/addons/WowTestHarness/Modules/Rover.lua`, coverage and limits in
`tools/librover-harness/README.md` "Client oracle limits" - in the harness the profile drives the stub):

| API | calls | profile field |
|---|---|---|
| `UnitLevel`, `ZGV:GetPlayerPreciseLevel` (via `PlayerLevel()`) | 6 + 5 | `player.level` |
| `UnitFactionGroup` | 13 | `player.faction` |
| `UnitRace`, `UnitClass` | 1 + 6 | `player.race`, `player.class` |
| `IsSpellKnown` | 25 | `player.known_spells` |
| `C_Item.GetItemCount`, `C_Item.IsUsableItem`, `PlayerHasToy` | 2 + 1 + 1 | `player.items` (toy: items) |
| `C_QuestLog.IsQuestFlaggedCompleted`, `IsQuestFlaggedCompleted` (also 34 in data conds) | 2 + 15 | `player.completed_quests` |
| `C_QuestLog.IsOnQuest`, `questactive` | 1 + 1 | `player.active_quests` |
| `IsTaxiKnown`, `Node:IsTaxiKnown` | 8 | `player.known_taxi_nodes` |
| `GetSpellCooldown`, `GetCooldownWithoutGCD`, `C_Container.GetItemCooldown` | 2 + 3 + 1 | `player.cooldowns` |
| `GetBindLocation` | 1 | `player.bind` |
| `C_UnitAuras.GetPlayerAuraBySpellID`, `UnitBuff`, `hasbuff` | 5 + 1 + 1 | `player.auras` |
| `GetPlayerPosition`, `UnitPosition`, `C_Map.GetPlayerMapPosition`, `GetPlayerMapPosition`, `GetCurrentPlayerPosition` | 16 + 2 + 1 + 1 + 1 | `start` |
| `UnitOnTaxi`, `IsFlying`, `IsSwimming`, `IsSubmerged`, `IsIndoors`, `GetUnitSpeed` | 6 + 3 + 1 + 1 + 2 + 2 | fixed defaults (on ground, not on taxi), see section 10 |
| `HasFlyingMount`, `C_MountJournal.*` | 2 + 4 | fixed default per level/map, section 10 |
| `GetReputation`, `GetFactionInfoByID`, `C_Reputation.GetFactionDataByID`, `HasAchievement`, `GetAchievementInfo`, `C_Traits.*`, `GetGlyphSocketInfo`, `C_Garrison.GetGarrisonInfo` | 1 + 3 + 1 + 3 + 3 + 2 + 1 + 1 | not in the profile; default "false/zero", section 10 |

**4b. World, map and taxi data - real in the client, stubbed from DB2 / wowdb2 in the harness**:

| group | API | calls |
|---|---|---|
| map names / ids | `ZGV.GetMapNameByID`, `ZGV.GetMapFloorNameByID`, `ZGV.GetMapInfo`, `GetMapByNameFloor`, `GetMapContinent`, `ZGV.GetMapContinent`, `GetCurrentMapContinent`, `ZGV.GetCurrentMapID`, `GetMapZones`, `GetMapContinents`, `GetFloorByMapID` | 28 + 3 + 11 + 11 + 4 + 8 + 11 + 8 + 1 + 1 + 2 |
| map geometry (UiMap) | `C_Map.GetMapInfo`, `C_Map.GetMapLevels`, `C_Map.GetMapChildrenInfo`, `C_Map.GetMapRectOnMap`, `C_Map.GetBestMapForUnit`, `C_Map.GetMapGroupID`, `HBD:GetZoneCoordinatesFromWorld`, `ZGV.MapCoords.Mdist`, `GetCurrentMapLevelRange` | 3 + 3 + 2 + 1 + 5 + 1 + 2 + 1 + 1 |
| landmarks | `C_WorldMap.GetMapLandmarkInfo`, `GetMapLandmarkInfo`, `GetNumMapLandmarks` | 1 + 1 + 1 |
| taxi | `C_TaxiMap.GetTaxiNodesForMap`, `C_TaxiMap.GetAllTaxiNodes`, `GetNumRoutes`, `GetTaxiTripTime`, `GetBlizNodesByEverything`, `GetAllBlizNodesForCurrentContinent`, `GetTotalFlightTimeTo`, `GetTaxiByTarget`, `GetNearestTaxi`, `GetCurrentBlizTaxiFromMap`, `GetCurrentTaxiSlot`, `GetFlightPathDataProvider`, `GetLastSlotsData` | 3 + 2 + 8 + 6 + 9 + 5 + 4 + 4 + 1 + 3 + 4 + 6 + 6 |
| world state | `C_EventUtils.IsEventValid` + the data cond `isevent`, `ZGV.InPhase`, `C_Scenario.IsInScenario`, `IsWintergraspControlled`, `IsVindicaarIn`, `GetVindicaarPosition`, `GetMoleLocation`, `GetInstanceInfo`, `GetExpansionLevel`, `GetBuildInfo` | 4 + 2 + 2 + 1 + 1 + 2 + 2 + 1 + 1 + 1 |
| time, locale, plumbing (trivial stubs) | `GetTime`, `GetLocale`, `GetFramerate`, `C_Timer.After`, `ZGV.OrderedPairs`, `ZGV.CoroPairs`, `ZGV.ChainCall`, `ZGV.TableKeys`, `GetCFG`, `GetText` | 15 + 3 + 1 + 1 + 13 + 4 + 6 + 1 + 26 + 8 |
| zone text (UI only, return empty) | `GetMinimapZoneText`, `GetZoneText`, `GetRealZoneText`, `GetSubZoneText` | 14 + 3 + 2 + 2 |

`GetCFG` options the harness and router pin (comfort mode, `use_hearth`, `use_item_teleports`, `use_spells`,
`use_taxi`, `use_astral_recall`, `use_whistle`, `prefer_taxi`, `forcedirect`, `avoid_highlevel_zones`,
`pathfinding_comfort`) are read at `E:LibRover-1.0.lua:2213-2217` and `E:LibRover-1.0.lua:3101-3105`; the values are
part of the contract and travel in the case's `config{}` (section 5; user 2026-10-17, section 10 item 5). The stub
`GetCFG` returns the case's value; it never reads `ZGV.db`.
Data conds call mostly `IsQuestFlaggedCompleted` (34), `ZGV.Parser.ConditionEnv.indoors` (30), `skill` (16),
`C_UnitAuras.GetPlayerAuraBySpellID` (5), `C_QuestLog.GetLogIndexForQuestID` (3) and a few service calls
(`LibRover.Housing:CanArrive` 2, `LibRover.Cantrips:Ready`, `LibRover:ValidDHSMap`, `ZGV.IsLegionRemix`).

## 5. Case profile and route result

Schemas (JSON Schema 2020-12, validated by `check-contract`):
`tools/librover-harness/schemas/case.schema.json` and `tools/librover-harness/schemas/route.schema.json`.
Examples (a hand-written case + route for each; the routes are illustrations of the *shape*, not oracle output):
`tools/librover-harness/examples/case_a.json` / `route_a.json` (Jade Forest -> Thousand Needles, no events: no
Love is in the Air portal), `case_b` / `route_b` (Ironforge -> Blasted Lands at level 20: no gameobject 195141),
`case_c` / `route_c` (Valdrakken -> Stormwind at level 70).

**Case** (one routing question + the complete state it is asked under; every field required, no extras):
- `id` (string, `[A-Za-z0-9][A-Za-z0-9_.-]*`), `purpose` (why this case exists);
- `start`, `dest`: `{map, x, y, z, ui}` - `map` is the MapID (continent or instance), x/y/z world yards, and `ui` =
  `{area, m, x, y}` the UiMap point the game assigns to that spot (AreaID, UiMapID, fractions). LibRover routes between UiMap
  points, and world -> UiMap is ambiguous where maps overlap (The Exodar on Kalimdor, Emerald Dream over Ohn'ahran
  Plains), so every oracle routes from `ui` as given and none re-derives it; `tools/librover-harness/uimap_at.py` computes
  it from the server's data (item 687: the contract first carried world yards only, and fourteen client runs went to
  re-guessing the map);
- `player`: `level`, `faction` (`Alliance`|`Horde`), `race`, `class`, `known_spells[]`, `items{itemId: count}`,
  `completed_quests[]`, `active_quests[]`, `known_taxi_nodes[]` (TaxiNodes ids), `cooldowns{spellId: remaining_s}`,
  `bind {map,x,y,z}`, `auras[]` (spell ids);
- `world`: `active_events[]` (names as `isevent()` spells them), `phases[]` (names as `ZGV.InPhase()` spells them),
  `time_utc` (ISO 8601);
- `config`: LibRover's `Lib.cfg` as `GetCFG()` reads it (`E:LibRover-1.0.lua:196-212`), every key required:
  `forcedirect`, `pathfinding_comfort` (0|1), `avoid_portals`, `avoid_highlevel_zones`, `frown_on_portals`, `prefer_taxi`,
  `use_taxi`, `use_hearth`, `use_item_teleports`, `use_whistle`, `use_spells`, `use_astral_recall`, `use_mage_teleport`,
  `use_last_resort`, `remove_hairpins`, `remove_standing`. The examples carry the retail default (`ZGV.db.global.travelmode`
  3, the custom branch of `Lib:UpdateConfig`, `E:LibRover-1.0.lua:450-499`; `prefer_taxi` false on retail). The Lua
  harness's `GetCFG` stub, the client oracle (which sets `Lib.cfg` before the query) and the C++ router all read it;
- `pricing`: `"librover"` | `"engine"` (section 6).

**Route** (what one oracle answered):
- `case_id`, `oracle` (`lua` harness | `client` in-client LibRover | `cpp` BotRouter), `found` (bool),
  `total_cost_s`, `hops[]`, optional `explain` (free text, the `Explain` of `E:LibRover-1.0.lua:5463`);
- hop: `kind` in {walk, fly, portal, gossip, areatrigger, spellclick, entrance, ship, zeppelin, tram, taxi, spell, item,
  hearth}, `content_key` (string, `null` for walk/fly or when an oracle has no key), `title`, `src` / `dst`
  `{map,x,y,z}`, `cost_s`. When `found` is false `hops` is empty.

Kind mapping from the engine's link `mode`: `walk`/`fly` as is; `portal` = portal and `gossip`/`areatrigger`/
`spellclick`/`entrance` = the compiled edge kinds that LibRover collapses into `portal` (an oracle may report the finer
kind as detail; the match rule compares the coarse kind, section 7); `ship`/`zeppelin`/`tram`/`taxi` as is; `spell` = class/racial spell teleport, `item` =
`useitem`/`ghearth`/`dhearth`/`whistle` item teleports, `hearth` = the hearthstone. Coordinates: the engine uses UiMap
coordinates (`map`, floor, x/y fractions); a route's hop `src`/`dst` are **world yards**, converted from UiMap by the harness
(item 680) and the client oracle (`C_Map.GetWorldPosFromMapPos`) - that direction is unique. A case's ends carry both
(`ui`, above).

## 6. Pricing modes

Both modes use the same graph and the same search; they differ only in the price of a link.

**`librover` mode** (used for every diff, round 6): reproduce the engine's numbers exactly. Terms, in the order
`E:LibRover-1.0.lua:3396-3640` applies them (the comment at `E:LibRover-1.0.lua:3390-3391` says the first block is
"the true travel time", penalties come after):
1. explicit link `cost` (`{cost:..}`; "timetabled") for every mode except `taxi`: `E:LibRover-1.0.lua:3396`;
2. `taxi`: the link cost if present, else `getdist * 1.2 / (BASE_MOVEMENT_SPEED*4.3)`: `E:LibRover-1.0.lua:3399-3408`;
   bonuses x0.75 (Khaz Algar flight master achievement) or x0.8 (spell 117983): `E:LibRover-1.0.lua:3467-3475`;
3. `tram`: `COST_TRAM` 300; `portal`: link cost or `COST_PORTAL` 10; `ship`/`zeppelin`: 240
   (`E:LibRover-1.0.lua:149`, `E:LibRover-1.0.lua:148`, `E:LibRover-1.0.lua:152`, branches `E:LibRover-1.0.lua:3409-3440`);
4. walk/fly: `dist / (speed * BASE_MOVEMENT_SPEED)` with `speed = runspeed` or `flyspeed` of the zone
   (`maxspeedinzone`, `E:LibRover-1.0.lua:3124-3125`), plus `COST_MOUNTUP` 2.0 when the previous link was another mode
   (`E:LibRover-1.0.lua:3455-3458`, `E:LibRover-1.0.lua:155`);
5. `cost_prev_<mode>` per-previous-mode override (`E:LibRover-1.0.lua:3480-3488`) and `COST_MODIFIERS_BY_MODE`
   (`E:LibRover-1.0.lua:157`, all 1);
6. start-node instant travel: `casttime + coolrem + cost` (`E:LibRover-1.0.lua:2271-2288`), where `coolrem` is the
   remaining cooldown;
7. penalties on top (cost, not time): `costmod` (`E:LibRover-1.0.lua:3527-3529`), `direct` = `COST_FORCED` -1000000
   (`E:LibRover-1.0.lua:154`, `E:LibRover-1.0.lua:3532`), `mud` (`E:LibRover-1.0.lua:3534`), `COSTMOD_WALK` 1.2 on walk (`E:LibRover-1.0.lua:164`, `E:LibRover-1.0.lua:3540`), hostile-zone multiplier when
   `avoid_highlevel_zones` (`E:LibRover-1.0.lua:3543-3565`), comfort multiplier `1 + pathfinding_comfort` on walk
   (`E:LibRover-1.0.lua:3567-3580`), arrival at an unknown taxi forbidden (`E:LibRover-1.0.lua:3151-3152`) and a +500
   penalty on a walk from an unknown taxi (`E:LibRover-1.0.lua:3624-3636`).
`COST_FAILURE` 100000 (`E:LibRover-1.0.lua:153`) is "no path". The 15% tolerance of the match rule is measured on
`total_cost_s` which in this mode is the engine's *cost* (time + penalties), not wall time.

**`engine` mode** (live): the same terms where the engine's own data is better, per the 521 cost order
(`docs/librover-travel.md:262-311`): transport timetables, taxi paths, `SpellInfo` cast and cooldown, measured hops
(`bot_travel_hop`) first; LibRover `{cost}` second; distance / run speed last; walk legs priced from the navmesh path
length (round 2) instead of straight-line `getdist`; a cooldown priced as its remaining time. Penalties that exist only
for a human's comfort (`pathfinding_comfort`, `COST_MOUNTUP`) are zero in `engine` mode. `engine` mode is never
diffed against LibRover; its regression gate is "`librover`-mode diff unchanged" (slice 693).

## 7. Match rule, mismatch ledger, overlay

**Match rule** (round 3): two routes for the same case match when (a) `found` is equal, (b) the ordered list of
**non-walk hops** is equal - same **coarse** `kind` (`gossip`/`areatrigger`/`spellclick`/`entrance` compare as `portal`;
user 2026-10-17, section 10 item 2) and same `content_key` where both have one, else same `src`/`dst` maps and
endpoints within 25 yards - walk/fly hops between them are ignored, and a hop into a non-continent map (Map.db2
`MapType != 1`) followed by its exit hop is folded into one hop with no `content_key` on both sides first (item 710:
the compiled Deeprun Tram chain 0->369->0 is Lua's one 0->0 hop) - and (c) `total_cost_s` differs by at most 15%
(`|a-b| <= 0.15 * max(a,b)`). Pass rate = matching cases / cases, per oracle pair (`lua`~`cpp`, `client`~`cpp`,
`lua`~`client`). Cutover gate (round 3): >= 98% of >= 500 cases on both oracle pairs and every mismatch explained.
Ratchet (round 7): each slice's recorded pass rate may not drop; the baseline is recorded on item 678 by slice 689.

**Mismatch ledger** - `tools/librover-harness/ledger.jsonl`, mismatch rows only (a match row is never written), keyed
`case_id@oracle_pair`, one JSON object per line (`schemas/ledger.schema.json`, validated by `harness diff` and `ledger explain`):
`{"case_id": str, "oracle_pair": "lua~cpp"|"client~cpp"|"lua~client"|"lua~lua", "verdict": "mismatch", "cause":
"unexplained"|"router-bug"|"librover-bug"|"db-gap"|"accepted", "evidence": str, "overlay_ref": str|null, "clause":
"a"|"b"|"c"|"missing-left"|"missing-right", "first_seen": ts, "last_seen": ts, "status": "open"|"resolved"}`.
`unexplained` is set by `harness diff` on a new mismatch (an existing row keeps its cause and gets a new `last_seen`; a
ledgered case that now matches becomes `resolved`); `harness ledger explain` replaces it with a real cause. The cutover gate
requires zero open `unexplained` rows. `evidence` is a path or a command + its output line; `overlay_ref` is set (required)
when `cause` is `librover-bug`. `lua~lua` is the self-diff pair (harness self-check only, not a cutover pair).

**Overlay** (round 8, "Overlay fix, ledgered") - `tools/travel-compiler/overlay.jsonl`, one row per LibRover
correction, applied by the compiler after it reads the pinned Zygor data and before it writes the migration:
`{"id": str, "target": "<D-file>:<line>" , "op": "drop"|"replace"|"add", "row": str|null, "reason": str,
"ledger": "<case_id>@<oracle_pair>"}`. A row without a ledger entry is invalid; a `replace`/`drop` whose target text no
longer matches the pinned data fails the compile (the data refresh, round 3, is deliberate: regenerate on purpose,
Zygor version pinned in the compiler, item 685).

**World-DB gap** (round 8): the compiler drops the edge, counts it in the drop report, and a
`local_sql_fixes` item is filed; the ledger cause is `db-gap`. Known: Mole Machine and Mechagon edges are dropped
(slice 685).

## 8. Ban and defect

A hop that fails **deterministically** is banned globally and reported (rounds 4-6); a bot-state failure is retried,
never banned.

| class | reasons | action |
|---|---|---|
| deterministic | no spawned object (gameobject/NPC absent), condition refusal (spell error 172, e.g. SourceType 17 level >= 58 on spell 65728), spell unavailable (128), no spell on the object, transport never arrives | ban the edge by content key, write `bot_travel_edge_defect`, persisted until cleared |
| bot state | moving (75), cast in progress (126), combat, dead, mounted/in vehicle | retry later, no ban |

Spell result codes are as recorded in the 617 classification (128, 129, 172, 75, 126); the router maps cast results to
the table with an enum, and an unknown code is bot-state (never a ban) until classified (section 10).

**Content key** (round 6 "Ban key"): `sha256(normalize(source_text) + "|" + db_ref_type + ":" + db_ref_id)`, hex,
first 16 characters, where `normalize` = trim, collapse runs of whitespace, drop the `{title:..}` tag. The key
is a column `content_key` on `bot_travel_edge` (slice 685, stable across two regenerates). A source-row change changes
the key, which clears the ban without a GM command.

**`bot_travel_edge_defect`** (`characters` DB, one migration with the router's schema): `content_key CHAR(16) PK`,
`edge_id INT UNSIGNED`, `reason ENUM(...)` (the deterministic list above), `first_seen DATETIME`, `last_seen DATETIME`,
`count INT UNSIGNED`, `last_bot_guid INT UNSIGNED`, `last_map SMALLINT UNSIGNED`, `last_detail VARCHAR(255)`,
`banned TINYINT(1)`. A ban is loaded at start-up into the router's banned-link set and survives restarts.

**Clear**: `.bots travel unban <key|all>` (GM command; sets `banned = 0`, keeps the row for history), or a source-row
change (new key). Reporting: a defect row per first failure and a count increment per later event; slice 690 owns it.
`bot_travel_edge_defect` is separate from `bot_problematic_quests` (`trinitycore/src/server/database/Database/Implementation/CharacterDatabase.cpp:921`).

## 9. Slice plan 679-696

Copied from `tools/roadmap/roadmap show N` (2026-10-17); each slice's *Done when* is its acceptance. Wave 1 (round 8): 3 slices in parallel.

| item | depends on | blocks | scope | acceptance (Done when) |
|---|---|---|---|---|
| 678 | #695, #696 | - | UMBRELLA: BotTravelMgr becomes a C++ port of LibRover's engine and rules (user 2026-10-17: 'ultimately the BotTravelMgr needs to be a C++ port of LibRover and its rules'). Decisions (617 rounds 1-8): port the engine itself; only LibRover creates edges, engine data only prices; walk legs on navmesh with LibRover link rules; conditions = compiled typed tree; bot's real state (real taxi knowledge, fpath steps compiled, no backfill); oracles = standalone Lua harness + in-client LibRover, match = same non-walk hops + cost within 15% in LibRover pricing mode, cutover at >=98% of >=500 cases on both; pass-rate ratchet per slice; every trip incl. same-map; sync <=2 ms p99 cached; global ban on deterministic hop failures, persisted by content key, cleared by GM or source change, reported in bot_travel_edge_defect; LibRover bugs -> committed overlay, world-DB gaps -> drop+count+local_sql_fixes; flag then delete old code. Slices 679-696; 617/677 wait on 695. | 696 lands (old travel code deleted) after 695's live acceptance. |
| 679 | - | #680, #682, #684, #685 | T0 contract doc docs/librover-port.md: the decisions, case-profile JSON schema and route-result JSON schema (shared by Lua harness, in-client oracle, C++ console command), match rule, ledger + overlay formats, file:line source map of the LibRover engine (node build, search, cost terms, condition env) and of every BotTravelMgr symbol to delete. wow_tooling sonnet. | schemas validate 3 hand-written cases and every source-map line resolves with rg. |
| 680 | #679 | #681 | T1a Lua harness skeleton tools/librover-harness/ (uv PEP 723, lupa/LuaJIT): loads LibRover engine + data from the client AddOns dir under stubbed WoW API, coordinate transforms from UiMap data via dev-tools/wowdb2. wow_tooling sonnet. | one hard-coded case returns a route JSON. If the stub surface (~120 WoW functions) overruns, split the stubs into their own slice. |
| 681 | #680 | #683, #686, #688 | T1b Lua harness: case profile drives every player-state stub (level, faction, race/class, quests, spells, items, known taxis, cooldowns, bind, active events); 10 smoke cases (Jade Forest<->Stormwind with/without Love is in the Air, Ironforge->Blasted Lands L20 vs L60, Valdrakken->Stormwind, Horde vs Alliance). wow_tooling sonnet. | the smoke routes are the expected ones (no event portal out of season, no 195141 under 58). |
| 682 | #679 | #686, #689 | T2 case-set generator (tools/librover-harness): 617/677 failure pairs, sampled live bot positions x guide start points, one case per edge kind x faction; read-only live DB via tools/observe. wow_tooling sonnet. | >=500 schema-valid cases + a coverage report. |
| 683 | #681 | #689 | T4 librover-harness diff: match rule (same non-walk hops, cost within 15%), mismatch ledger, pass rate per oracle. wow_tooling sonnet. | self-diff is 100%, a seeded change appears as a ledgered mismatch. |
| 684 | #679 | #692 | C1a guide compiler emits Zygor fpath steps (~1,218 in raw guides; bot_guide_step has none today). wow_tooling sonnet. | emitted count ~= raw count and a sample guide shows the fpath step in order. |
| 685 | #679 | #688 | C1b travel compiler: LibTaxi nodes/edges, content_key column (hash of source text + DB ref), Zygor version pin, overlay file applied, dropped-edge report. wow_tooling sonnet (migration regenerated in the consuming slice's tree). | edge counts per kind reported, drop report lists Mole Machine/Mechagon, content_key stable across two regenerates. |
| 686 | #681, #682 | #687 | T3a WowTestHarness 'route' RPC verb (async LibRover path, chunked poll) + player-state override layer + host driver. wow_tooling sonnet. | addon lint/unit checks pass and the driver dry-runs a case. |
| 687 | #686 | #695 | T3b in-client oracle run on a slice client: 20 cases staged for real with GM commands vs overrides, then all >=500 cases. wow_slice sonnet. | overrides agree with staged 20/20 (or each difference ledgered) and the client vs Lua harness pass rate is recorded. |
| 688 | #681, #685 | #689 | S1a BotRouter core: player-state interface (Player + case profile), case loader, '.bots travel plan <case-file>', LibRover node model from compiled edges, search, portal + walk costs in LibRover pricing mode; behind Bot.Travel.Router=0. wow_slice sonnet. | smoke cases match the Lua harness. |
| 689 | #682, #683, #688 | #690, #693 | S1b BotRouter: remaining LibRover cost terms and start rules (taxi, transports, spells, items, hearth, cooldowns); predicates 592 lists as unsupported evaluate for real. wow_slice sonnet. | full case-set diff run and the ratchet baseline is recorded on 678. |
| 690 | #689 | #691, #692, #694 | S2a router hops through existing executors (taxi with real knowledge); global ban on deterministic failures persisted by content key; bot_travel_edge_defect; '.bots travel unban <key/all>'. wow_slice sonnet. | forced trip per kind; a staged dead portal is banned once then avoided; ratchet holds. |
| 691 | #690 | #694 | S2b new executors: gossip, walk-on areatrigger, spellclick, dungeon entrance (absorbs 588-590). wow_slice sonnet. | one forced trip per kind logs 'executed ... done'; ratchet holds. |
| 692 | #684, #690 | #694 | S2c fpath executor: bot talks to the flight master and learns the node from a guide fpath step. wow_slice sonnet. | a bot learns a node from a guide step and its taximask grows. |
| 693 | #689 | #694 | S3 engine pricing mode + plan cache + timing counter; measured hops feed costs (absorbs 593). wow_slice sonnet. | p99 <= 2 ms with 150 bots on a slice; LibRover-mode diff unchanged. |
| 694 | #690, #691, #692, #693 | #695 | S4 switch every caller (BotQuestMgr 10, BotArchaeologyMgr 3, BotGuideMgr 1, BotTravelMgr) to BotRouter; Bot.Travel.Router=1 on the slice. wow_slice sonnet. | bots quest across maps on the slice, zero _portals use in logs, ratchet holds. |
| 695 | #687, #694 | #617, #677, #678, #696 | S5 live cutover. Gate: >=98% of >=500 cases on both oracles, every mismatch explained. | 617 (online bots with no bot_fight row in 24 h < 92/152; zero gated/out-of-event hops; zero 'no spawned portal'; 0 parked on map 870) and 677 (Meixiang/Nus/Etash/Loc past Blasted Lands steps 36/45) accepted on live. |
| 696 | #695 | #678 | S6 delete the old travel code: EstimateTravelTime, PickTravelMode, CanTravelTo, PriceTeleport, _portals/LoadPortals, LoadTeleports edges, LoadTransit edge part, the old planner and its synthetic edges. wow_slice sonnet. | build passes, rg finds none of the deleted symbols, ratchet holds, after a live soak. |

## 10. Open questions (the source or the brief leaves these open; items marked Decided were answered 2026-10-17, the rest are open)

1. **Decided (user 2026-10-17: 'Split by mode (Recommended)').** **Walk pricing in `librover` mode.** Round 2 says "Navmesh, LibRover's costs". The engine prices walk as straight-line
   `getdist / speed` (`E:LibRover-1.0.lua:3436-3451`). Section 6: `librover` mode keeps straight-line walk
   pricing (so the Lua harness, which has no navmesh, can be the oracle) and `engine` mode uses navmesh length.
2. **Decided (user 2026-10-17: 'Compare coarse kind (Recommended)').** **Engine kinds vs compiled kinds.** LibRover has modes `portal`/`taxi`/`ship`/... but no `gossip`, `areatrigger`,
   `spellclick`, `entrance` (those are compiled edge kinds of `docs/librover-travel.md:350`, collapsed into `portal` by the
   engine). The Lua and client oracles can only report `portal` for them unless the harness maps the matched data row
   to the compiled kind. The match rule (section 7) therefore compares the coarse kind; a finer kind is report detail only.
3. **Decided (user 2026-10-17: 'From compiler output (Recommended)').** **`content_key` in the Lua / client oracles.** The key hashes the normalized source text plus a `db_ref`; the `db_ref`
   comes from the compiler's world-DB cross-check, which the engine never sees. The harness gets the key from
   the compiler's output keyed by `data_*.lua:line`; until 685 lands a hop is matched on endpoints.
4. **Cast-result classification.** The brief names 172 (condition refusal), 128 (spell unavailable), 75 (moving), 126
   (in progress); item 617 also records result 129 for the Valdrakken portal clicks (420909/420910, ~100 events/26 bots)
   without classifying it. The mapping to the client's `SpellCastResult` enum is to be confirmed by slice 690 before 129
   is treated as deterministic.
5. **Decided (user 2026-10-17: 'Add config{} to schema (Recommended)').** **`GetCFG` values** (comfort, `use_*` switches, `avoid_highlevel_zones`, `prefer_taxi`): the addon defaults vs a fixed
   profile. They change costs, so both oracles must run the same set; the case schema has no field for them. Add
   `config{}` to the schema (a schema rev) or pin them in the harness?
6. **Player state not in the profile**: flying/dragonriding mount, swimming, on-taxi, achievements (Khaz Algar flight
   master x0.75, `E:LibRover-1.0.lua:3467`), reputation, tradeskills (`skill()` is used 16 times in data conds), garrison/housing/
   covenant features. The profile defaults them to false/none; a case that needs one (a rare gated edge) cannot be
   expressed. Extend the schema when the first such edge is in the case set.
7. **Time of day / holiday source** for `world.time_utc`: the harness resolves `isevent()` from `world.active_events`
   only; `time_utc` is currently informational.
8. **Ledger and overlay location**: **Decided for the ledger (item 683, user 2026-10-17: 'Append as unexplained (Recommended)')** -
   `tools/librover-harness/ledger.jsonl`, created by the first mismatch; the overlay path (`tools/travel-compiler/overlay.jsonl`)
   is still this document's proposal, 685 owns it.
9. **Acceptance count.** The brief's `grep -c "grilling round"` on `roadmap show 617` prints 1 because `show` puts the whole
   *delivered* field on one line; `grep -o "grilling round" | wc -l` prints 8, matching section 1.
10. **Stub count.** The brief says ~120 distinct functions; the recount in section 4 finds ~190 distinct call names, ~120
    of them real WoW / Zygor-service calls and the rest the library's own methods. Slice 680's split-stubs trigger
    ("if ~120 overruns") is probably already met for the map/UiMap group.
