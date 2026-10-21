# LibRover C++ port - the contract

**Read section 0 first.** The goal is that bots travel the way a Zygor user
does: the guide step decides *where*, LibRover decides *how*, with the character's real state. This document is the
contract for the router work: the decisions, the architecture, the compiled tables, the engine map, the pricing terms,
the overlay, the ban/defect rules and the open questions. LibRover is not a
standalone pathfinder checked by case sets and oracles.

Reference notation: `E:` =
`client/_retail_/Interface/AddOns/ZygorGuidesViewer/Libs/LibRover-1.0/` (engine), `T:` = `.../Libs/LibTaxi-1.0/`,
`D:` = `.../Libs-Retail/LibRover-1.0/` (data), `C:` = `trinitycore/src/server/game/Bots/` (the `bots` branch;
cited by symbol, find one with `rg -n`). `E:`/`T:`/`D:` line numbers are at the Zygor pin. `client/` and `trinitycore/` are read through the root checkout only, never copied.

## 0. The plan

**What Zygor does** (read from the addon, `client/_retail_/Interface/AddOns/ZygorGuidesViewer/`): LibRover ships inside
the addon and is called from one place, the current guide step - `Waypoints.lua:220-243` -> `Pointer:FindTravelPath`
-> `LibRover:QueueFindPath(0,0,0, way.m, way.x, way.y, ...)` (`Pointer.lua:5784`, `:5818`): from the player's own
position to the step's goto (UiMap + coords), with the step's `|travelcfg` copied into `LibRover.cfgNodeStepOverride`
(`Parser.lua:2513`) and `|notravel` honoured. LibRover's gates are Lua in the same language as guide conditions:
data_transit's `{cond:...}` and data_items' `cond` functions are `loadstring`ed into LibRover's own `cond_env`
(`Libs/LibRover-1.0/LibRover-1.0.lua:745-765`: `PlayerCompletedQuest`, `QuestActiveOrComplete`, `PlayerLevel`, ...,
misses fall through to `_G` = the WoW API), a guide `|only if` into `ZGV.Parser.ConditionEnv` (which also falls
through to `_G`); some gates call ConditionEnv by name (`isevent`, `achieved`, `indoors`, `skill`). Its map facts
come from Zygor's `MapCoords.lua` corrections (`force_maptype`, `force_parent`).

**Compile everything static, before runtime** (like TrinityCore's own mmap generation: maps, coords, quest
existence, portals, NPCs and spawns are static, and so is Zygor's guide). The
addon translates at play time (guide -> MapCoords -> LibRover -> WoW Lua API); the compilers do every hop that does
not depend on the player once, offline, and the server loads finished tables and asks only the live Player (where it
is, what it has done). A compiler resolves names to ids, coordinates to world positions, phases/events/constants to
their tests, and checks the source against TrinityCore's own data (DB2, world DB) - a dead portal, a missing quest
giver, a phase TC does not have is found and reported at compile time, not looped on at runtime. Probing parts of
TrinityCore offline (as `wowdb2` reads its DB2 layouts) is the way to check portals, quest starters/enders and
phases.

**The bot framework already holds Zygor's side**: the guide compiler (`tools/guide-compiler`, guides ->
`bot_guide_step`, Zygor conditions -> `bot_condition` via `compile_condition`), `BotGuideMgr` and
`BotGuideCondition` (conditions evaluated on the real `Player`), and the call site `BotQuestMgr::UpdateRouteTravel`
(the bot travels to the step's coords). The port plugs LibRover's engine into that, it does not build beside it:

1. **Call sites** (shadow first, then acting): Zygor calls LibRover on every goto, so both of the
   framework's goto sites ask `BotRouter` - `UpdateRouteTravel` (step on another map) and `LogTravelEstimate` (same
   map, where `PickTravelMode` picks one move: walk/mount/air/taxi/hearth/portal) - state = the live bot, from = its
   position, to = the step. Router hops carry their `bot_travel_edge` id so the existing executors can run
   them, the search covers only executable edges, and with `Bot.Travel.Router=1` a `router shadow` line is logged
   beside the old pick; the last step switches both sites to acting on the plan. There is no plan command.
2. **One condition language**: one Lua parser (`compile_guides.compile_condition`) and one spelling table
   (`COND_CALLS`: ConditionEnv, LibRover cond_env and WoW API names) for guide steps and LibRover gates; both are
   rows of `bot_condition` (owner `guide` / `travel`, content-hashed `cond_id`), evaluated by `BotGuideCondition` on
   the real Player.
3. **Step options and map facts**: `|travelcfg`, `|notravel`, the step's UiMap; Zygor's map corrections applied
   in the compiler.
4. **Acceptance = what bots do**: the same bots on the same slice snapshot with `Bot.Travel.Router=0` then `=1`
   (trips started/arrived/abandoned, dead-portal loops, parked, no-fight count from `Bots.log`), then the same
   comparison on live.

**Not part of the design:** case sets, a Lua harness, an in-client oracle verb, a lua~cpp diff, a mismatch
ledger, a pass-rate gate, `BotPlayerStateProfile` and `.bots travel plan <case-file>`. Conditions are the guide
compiler's `bot_condition` rows.

## 1. Decisions

| Topic | Decision |
|---|---|
| Fidelity | port the engine itself |
| Edge source | LibRover only; the engine prices |
| Cutover | behind a flag, then delete the old code |
| Walk legs | navmesh, LibRover's costs |
| Conditions | the guide compiler's `bot_condition` rows |
| Bot state | the bot's real state |
| Flight paths | compile Zygor fpath steps |
| Data refresh | pinned, regenerate on purpose |
| Hop failure | ban globally and report |
| Ban trigger | deterministic failures only |
| Ban length | persisted until cleared |
| Report sink | `bot_travel_edge_defect` |
| Ban key | content key; cleared by a GM command or a source change |
| Scope | every trip |
| Perf budget | synchronous, <= 2 ms p99, cached |
| LibRover bug | overlay fix |
| DB gap | drop and count, file a DB fix |

Facts behind the decisions: raw Zygor guides hold ~1,218 fpath steps and `bot_guide_step` has no fpath action
(the compiler drops them); the ungated synthetic `_portals` edges (`BotTravelMgr::LoadPlanner`) offer event
portals (Love is in the Air 411616/414929) although the compiled edge carries gate `game_event 8`
(`D:data_transit.lua:687`).

What the answers mean for the build (derived, not new): the engine's *shape* is ported (node model, link rules, the
Dijkstra relax and its cost terms), edges come only from the compiled LibRover tables, engine data (transport
timetables, taxi paths, `SpellInfo` cast/cooldown, measured hops) only supplies prices, never edges.

## 2. Architecture

**Stays** (the compiled-edge planner work, "Compiled tables" below):
- the compiled table `bot_travel_edge` (schema and edge kinds below) and its compiler
  `tools/travel-compiler/compile_travel.py` (`travel_data.py`, `travel_db.py` world-DB cross-check);
- the condition evaluator `BotGuideCondition` on the real `Player` (`C:BotGuideCondition.cpp`), fed by the guide
  compiler's `bot_condition` rows;
- the hop executors: `BotTravelMgr::UsePortal` and the dispatch shape of `BotTravelMgr::ExecutePlanHop` (`C:BotTravelMgr.cpp`).

**New**: `BotRouter`, a C++ unit that holds
1. the LibRover **node model** built from the compiled edges plus the engine's own taxi/transport/portal/teleport
   nodes (port of `E:Node.lua:30` `LibRover_Node:New`, `E:Node.lua:52` `AddNeigh`, `E:LibRover-1.0.lua:552` `AddNode`,
   `E:LibRover-1.0.lua:1110` `SmartAddNode`);
2. the **link rules** (which nodes get walk/fly links, border nodes, same-map region rules: `E:Region.lua:14`,
   `E:Region.lua:57`, `E:Region.lua:91`; `E:LibRover-1.0.lua:1219` `RemoveUselessWalkLinks`) with walk legs priced on the
   navmesh;
3. the **search** (Dijkstra over an open set, `E:NodeSetHeap.lua:20`, `E:NodeSetHeap.lua:77`, `E:NodeSetHeap.lua:93`,
   relax in `E:LibRover-1.0.lua:3088`), the **cost terms** (section 4) and the **start-node rules**
   (`E:LibRover-1.0.lua:2135`);
4. a **`PlayerState` interface**: every read of player or world state the engine and the conditions make goes through
   it, implemented by `BotPlayerStateLive` (a `Player*`: real spells, quests, taxi mask, cooldowns, bind, auras).

**Deleted** at cutover, after the live soak:

| symbol | where | note |
|---|---|---|
| `LoadTeleports` | `C:BotTravelMgr.cpp` | teleport edges come from the compiled table |
| `PriceTeleport` | `C:BotTravelMgr.cpp` | priced by the router |
| `LoadPortals` (`_portals`) | `C:BotTravelMgr.cpp` | the ungated source of event-portal give-ups |
| `LoadTransit` edge part | `C:BotTravelMgr.cpp` | transport timetables stay as price data |
| `EstimateTravelTime` | `C:BotTravelMgr.cpp` | callers move to `BotRouter` |
| `PriceTransit` | `C:BotTravelMgr.cpp` | |
| `PickTravelMode` | `C:BotTravelMgr.cpp` | |
| `CanTravelTo` | `C:BotTravelMgr.cpp` | |
| `CanHearthTo` | `C:BotTravelMgr.cpp` | hearth is a router start rule |
| `LoadPlanner` | `C:BotTravelMgr.cpp` | replaced by the router's table load |
| synthetic portal edges | `C:BotTravelMgr.cpp` (`LoadPlanner`) | offer event portals ungated |
| `HasPlannerExecutor` | `C:BotTravelMgr.cpp` | |
| `PlanTravel` | `C:BotTravelMgr.cpp` | old planner |

Callers to switch (`UpdateRouteTravel` first, then the rest): `BotQuestMgr.cpp` (10 uses), `BotArchaeologyMgr.cpp` (3), `BotGuideMgr.cpp` (1);
find them with `rg -n "CanTravelTo|EstimateTravelTime|PickTravelMode" trinitycore/src/server/game/Bots`. The flag
is `Bot.Travel.Router` (0 = old code, 1 = router); the old code is deleted only at cutover.
The defect ledger of the old model is `bot_problematic_quests` (`CHAR_UPS_BOT_PROBLEM` in
`trinitycore/src/server/database/Database/Implementation/CharacterDatabase.cpp`);
the new `bot_travel_edge_defect` is separate, keyed by content key (section 6).

### Compiled tables

The planner design: a **multi-hop Dijkstra** in `BotTravelMgr` that replaces
`EstimateTravelTime`/`CanTravelTo`/`PriceTeleport` behind `Bot.Travel.Planner` (the single-hop path is the
rollback) and **replans at every hop**; `BotRouter` (`Bot.Travel.Router`) supersedes it at cutover. Edges are
**compiled from LibRover** and **cross-checked at compile time against the world DB** (no matching
creature/gameobject/spell/areatrigger -> dropped and counted). Every instant travel is in (cross-map teleports,
hearth, class spells, racials, portkey items); toys are out; **dungeon/raid entrances are edges**. Cost: the
engine's own data first (transport timetables, taxi paths, `SpellInfo` cast/cooldown, `bot_travel_hop` measured
hops), LibRover `{cost}` second, distance / run speed last; a cooldown is priced as its remaining time.

Tables (`characters`; generated by `tools/travel-compiler`):

```sql
CREATE TABLE IF NOT EXISTS `bot_travel_edge` (
  `id`          INT UNSIGNED NOT NULL,       -- compiler-assigned
  `kind`        TINYINT UNSIGNED NOT NULL,   -- edge kinds below
  `src_map`     SMALLINT UNSIGNED NULL,      -- NULL = instant travel usable anywhere (spell/item/hearth)
  `src_x` FLOAT NULL, `src_y` FLOAT NULL, `src_z` FLOAT NULL,   -- z NULL = engine snaps to ground
  `dst_map`     SMALLINT UNSIGNED NOT NULL,
  `dst_x` FLOAT NOT NULL, `dst_y` FLOAT NOT NULL, `dst_z` FLOAT NULL,
  `two_way`     TINYINT UNSIGNED NOT NULL DEFAULT 0,
  `faction`     TINYINT UNSIGNED NOT NULL DEFAULT 0,   -- 0 both, 1 Alliance, 2 Horde
  `gate_id`     INT UNSIGNED NULL,           -- -> bot_condition.cond_id (owner `travel`); NULL = ungated
  `db_ref_type` TINYINT UNSIGNED NOT NULL,   -- 1 creature, 2 gameobject, 3 spell, 4 areatrigger, 5 item
  `db_ref_id`   INT UNSIGNED NOT NULL,       -- the world-DB fact the compile check matched
  `spell_id`    INT UNSIGNED NULL,           -- the cast/click spell, when there is one
  `cost_s`      FLOAT NULL,                  -- LibRover {cost}; the engine's own price wins when it has one
  `title`       VARCHAR(255) NOT NULL DEFAULT '',
  `src_line`    VARCHAR(64) NOT NULL,        -- e.g. data_transit.lua:1234
  PRIMARY KEY (`id`),
  KEY `idx_src_map` (`src_map`),
  KEY `idx_gate` (`gate_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

The compiler emits the data as one generated `characters` migration (`DELETE FROM` both tables + `INSERT`s; a
regenerate is a **new** migration id). Nodes are **not** stored: the engine
clusters edge endpoints at load, together with its existing taxi/transport/portal/teleport nodes, and links nodes on
one map by walking cost.

Gate expression: a LibRover `cond` is compiled by the guide compiler's one
condition parser (`compile_guides.compile_condition`, spelling table `COND_CALLS`) to `bot_condition` rows (owner
`travel`; `bot_travel_edge.gate_id` / `bot_travel_greenborder.gate_id` / `bot_travel_wall.gate_id` = `cond_id`),
the same rows and evaluator (`BotGuideCondition`) as a guide step's conditions.
The kinds are listed in `tools/guide-compiler/README.md` ("Step conditions").

Edge kinds:

`1` portal (gameobject/creature, walk-in or click), `2` spellclick, `3` areatrigger, `4` gossip,
`5` ship, `6` zeppelin, `7` tram, `8` teleport spell, `9` item (portkey/hearth), `10` dungeon/raid entrance,
`11` taxi, `12` border, `13` floor crossing. The walk graph's side tables (`bot_travel_region`, `bot_travel_greenborder`,
`bot_travel_wall`, `bot_travel_zone_meta`, `bot_travel_floor`, `bot_travel_inn`) and every column are in
`tools/travel-compiler/README.md`.

## 3. LibRover engine map

Unit = the C++ file/class that ports it. All lines are in `E:LibRover-1.0.lua` unless stated; engine is ~6.4k lines.

| engine function | what it does | ports to |
|---|---|---|
| `getdist` `E:LibRover-1.0.lua:258` | node-to-node distance in yards (cross-map = huge) | `RouterGeometry` |
| `AddNode` `E:LibRover-1.0.lua:552` | registers a node, links it to neighbours | `RouterGraph::AddNode` |
| `HandleSpellsAndItems` `E:LibRover-1.0.lua:733` | tags spell/item teleports so start-node rules can find them | `RouterGraph` (load) |
| cond env `E:LibRover-1.0.lua:740-755` | the table conditions run in: `PlayerLevel`, `PlayerCompletedQuest`, `hasbuff`, ... | typed tree (compiler) + `PlayerState` |
| `ParseDataCond` `E:LibRover-1.0.lua:756` | `loadstring` + `setfenv(cond_env)` | compile-time only (`compile_guides.compile_condition`) |
| `__SmartAddTextNodes` `E:LibRover-1.0.lua:785` | the edge DSL parser (`A/f x,y -to- B/f x,y {mode:..} {cond:..} {fac:..}`) | compiler (root tooling), not C++ |
| `__SmartAddArrayNodes` `E:LibRover-1.0.lua:958` | table-form edge data | compiler |
| `SmartAddNode` `E:LibRover-1.0.lua:1110` | picks text vs array form | compiler |
| `InitializeTaxis` `E:LibRover-1.0.lua:1177` | taxi nodes from LibTaxi | `RouterGraph` (taxi) |
| `RemoveUselessWalkLinks` `E:LibRover-1.0.lua:1219` | drops walk links made redundant by a taxi link | `RouterGraph` (link rules) |
| `_StartupThread` `E:LibRover-1.0.lua:1323` | the whole load sequence | `BotRouter::Load` |
| `ProcessBakedNeighbourCache` `E:LibRover-1.0.lua:1893` | loads the baked neighbour cache (`D:baked_neutral.lua:1`) | not ported: neighbours are computed from the navmesh/regions at load |
| `DoStartup` `E:LibRover-1.0.lua:1982` | startup driver | `BotRouter::Load` |
| `SetupInitialQuickTravel` `E:LibRover-1.0.lua:2135` | start-node instant travel: spells, items, hearth; cooldown `coolrem` `E:LibRover-1.0.lua:2201-2245`; `link.cost = casttime + coolrem + cost` `E:LibRover-1.0.lua:2271-2288`; hearth noise `E:LibRover-1.0.lua:2272` | `RouterStartRules` |
| `QueueFindPath` `E:LibRover-1.0.lua:2375` | async request queue | not ported (router is synchronous) |
| `FindPath` `E:LibRover-1.0.lua:2614` | builds start/end nodes, runs the search | `BotRouter::Plan` |
| `InitializePath__RemoveStartEnd_Threaded` `E:LibRover-1.0.lua:2778` | removes the previous start/end/temp nodes | `BotRouter::Plan` (scratch graph) |
| `StepPath` `E:LibRover-1.0.lua:3088` | "THE WORKHORSE": pop cheapest, relax neighbours, link costs | `RouterSearch::Step` |
| `BuildResults` `E:LibRover-1.0.lua:3954` | walks parents back from the end node | `RouterResult` |
| `ReportPath` `E:LibRover-1.0.lua:3970` | post-processes the result (taxi runs, merged walks) | `RouterResult` |
| `Explain` `E:LibRover-1.0.lua:5463` | human-readable route explanation | `explain` field of the route schema |
| `DebugBanLink` `E:LibRover-1.0.lua:5567` | engine's own link ban (debug only) | model for the global ban (section 6) |

Data structures: `E:Node.lua:30` / `E:Node.lua:52`; heap `E:NodeSetHeap.lua:20` (`CompareNodes`), `E:NodeSetHeap.lua:77`
(`Add`), `E:NodeSetHeap.lua:93` (`RemoveCheapest`); `E:Region.lua:14` / `E:Region.lua:57` / `E:Region.lua:91`.
Flight paths: `T:LibTaxi-1.0.lua:253` (`GetTaxiTripTime`), `T:LibTaxi-1.0.lua:516`
(`GetAllBlizNodesForCurrentContinent`), `T:LibTaxi-1.0.lua:530` (`GetBlizNodesByEverything`), `T:LibTaxi-1.0.lua:804`
(`GetTotalFlightTimeTo`).

### Data files

What each pinned file carries and where the compiler puts it (`E:`/`T:`/`D:` as above; line counts at the pin). Every
row is cross-checked against the world DB except the walk graph, which has no DB fact to match.

| file (`D:` unless stated) | carries | compiled to |
|---|---|---|
| `data_transit.lua` (3195 lines) | edge DSL rows: city/hub/class-hall/event portals (`{mode:PORTAL}`), gossip teleports (`{title:Talk to ...}`), class and racial portals (gated on the unlock quest), boats/zeppelins/tram ("BOATS AND ZEPPELINS"), teleport-spell destination nodes (`<spell:N>`, "TELEPORT TARGETS" / "CLASS SPELLS") | `bot_travel_edge` kinds 1-8 |
| `data_items.lua` (262) | `data.portkeys`: hearthstone family (`_HEARTH`, `_G_HEARTH`, `_TAXIWHISTLE`), item/toy/spell teleports, the Mole Machine `spell=265225` rows; `cost`, `cooldown`, `cond`, `destA`/`destH` | kind 9 (toys are out) |
| `data_dungeons.lua` (1973) | `DungeonEntrances` (`autotype:portal_dungeon`, approach chains), `DungeonFloors`, dungeon `REGION`s | kind 10; `bot_travel_region` |
| `T:` LibTaxi `data.lua` | `data.flightcost` neighbours, `data.taxipoints` flight masters | kind 11 |
| `data_borders.lua` (376), `data_advanced.lua` (208) | ground-only zone seams and doorways (`-x-`, ignored by flight); `REGION` rows (`center`+`radius` or `minimapzone`, `nofly`, `dark`, `greenborders`, `in_flight`) | kind 12; `bot_travel_region` |
| `data_floorcrossings.lua` (642), `data_indoors.lua` (9, empty) | stairs, lifts, caves and crypt entrances inside a map (`{title_atob}`/`{title_btoa}`, `<radius:>`) | kind 13 |
| `data.lua` (1869) | `MapIDsByName` (zone name + floor -> UiMap), green borders (zone pairs that see each other, optional `cond`, one-way flag), walls (per-zone polylines, optional `cond`), `ZoneMeta` (`flyable`, `hostile`, speeds), `WhistleMaps`, `RemapData` | `bot_travel_greenborder`, `bot_travel_wall`, `bot_travel_zone_meta`, `bot_travel_floor` |
| `data_inns.lua` (1095) | inns (`name, faction, npc, npcid, x, y`), the hearth bind candidates | `bot_travel_inn` |
| `baked_neutral.lua` (6), `Data-Retail/LibRoverCache_*.lua` | baked walk/fly neighbour cache | not compiled (see `ProcessBakedNeighbourCache`) |

Example rows: `D:data_transit.lua:687` (Jade Forest -> Elwynn, `{fac:A}` and an
`isevent('Love is in the Air')` cond), `D:data_transit.lua:729` (Horde twin), `D:data_transit.lua:1620` (Stormwind
mage-tower portal to Blasted Lands), `D:data_transit.lua:1876` (Dark Portal, `PlayerLevel() >= 10 and
ZGV.InPhase('Old Blasted Lands')`), `D:data_transit.lua:2779` (Mole Machine, a creature spellclick),
`D:data_transit.lua:2786` (Mechagon teleporter, a walk-on areatrigger). The compiled edge for `D:data_transit.lua:687`
is gated on `game_event 8`.

Edge DSL: `"Zone/floor x,y -to- Zone/floor x,y {key:val} ..."`; `-to-` is one-way, `-x-` two-way; `{fac:X}` of the
other faction drops the row; `@name` names a node and `@+` is the previous one (`__SmartAddTextNodes`).

**Condition vocabulary** in the transit and item rows, by frequency: event calendar (`isevent('Love is in the Air')`,
`FindEvent('DARKMOON FAIRE')`), toy/spell/item known (`PlayerHasToy`, `IsSpellKnown`), quest completed
(`PlayerCompletedQuest`, the class unlock quests), level (`PlayerLevel() >= N`, `< N`), phase/timeline
(`ZGV.InPhase('Old Undercity'|'Old Darnassus'|'UndercityOoze'|'BFA'...)`, `ZGV.IsLegionOn()`), covenant network,
achievement (`achieved(id)`), skill rank (`skill('Engineering')`), `indoors()`, aura (`hasbuff`,
`GetPlayerAuraBySpellID`). All of them go through `COND_CALLS` (section 2, "Gate expression").

## 4. Pricing modes

Both modes use the same graph and the same search; they differ only in the price of a link.

**`librover` mode**: the engine's own numbers - the reference for every cost term the router ports. Terms, in the order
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
`COST_FAILURE` 100000 (`E:LibRover-1.0.lua:153`) is "no path".

**`engine` mode** (live): the same terms where the engine's own data is better, per the cost order of the planner design (Compiled tables): transport timetables, taxi paths, `SpellInfo` cast and cooldown, measured hops
(`bot_travel_hop`) first; LibRover `{cost}` second; distance / run speed last; walk legs priced from the navmesh path
length instead of straight-line `getdist`; a cooldown priced as its remaining time. Penalties that exist only
for a human's comfort (`pathfinding_comfort`, `COST_MOUNTUP`) are zero in `engine` mode. Its regression gate is
the Router 0-vs-1 comparison of section 0.

## 5. Overlay and world-DB gaps

**Overlay** - `tools/travel-compiler/overlay.jsonl`, one row per LibRover
correction, applied by the compiler after it reads the pinned Zygor data and before it writes the migration:
`{"id": str, "target": "<D-file>:<line>" , "op": "drop"|"replace"|"add", "row": str|null, "reason": str,
"expect": sha256}`; `reason` names the evidence (a bot's Bots.log line, a roadmap record). A `replace`/`drop` whose target
text does not match the pinned data fails the compile (the data refresh is deliberate: regenerate on purpose,
Zygor version pinned in the compiler).

**World-DB gap**: the compiler drops the edge, counts it in the drop report, and a
`local_sql_fixes` item is filed. Known: Mole Machine and Mechagon edges are dropped.

## 6. Ban and defect

A hop that fails **deterministically** is banned globally and reported; a bot-state failure is retried,
never banned.

| class | reasons | action |
|---|---|---|
| deterministic | no spawned object (gameobject/NPC absent), condition refusal (spell error 172, e.g. SourceType 17 level >= 58 on spell 65728), spell unavailable (128), no spell on the object, transport never arrives | ban the edge by content key, write `bot_travel_edge_defect`, persisted until cleared |
| bot state | moving (75), cast in progress (126), combat, dead, mounted/in vehicle | retry later, no ban |

Spell result codes are 128, 129, 172, 75, 126; the router maps cast results to
the table with an enum, and an unknown code is bot-state (never a ban) until classified (section 8).

**Content key**: `sha256(normalize(source_text) + "|" + db_ref_type + ":" + db_ref_id)`, hex,
first 16 characters, where `normalize` = trim, collapse runs of whitespace, drop the `{title:..}` tag. The key
is a column `content_key` on `bot_travel_edge` (stable across two regenerates). A source-row change changes
the key, which clears the ban without a GM command.

**`bot_travel_edge_defect`** (`characters` DB, one migration with the router's schema): `content_key CHAR(16) PK`,
`edge_id INT UNSIGNED`, `reason ENUM(...)` (the deterministic list above), `first_seen DATETIME`, `last_seen DATETIME`,
`count INT UNSIGNED`, `last_bot_guid INT UNSIGNED`, `last_map SMALLINT UNSIGNED`, `last_detail VARCHAR(255)`,
`banned TINYINT(1)`. A ban is loaded at start-up into the router's banned-link set and survives restarts.

**Clear** (planned; `.bots travel unban` is not implemented yet): `.bots travel unban <key|all>` (GM command; sets
`banned = 0`, keeps the row for history), or a source-row change (new key). Reporting: a defect row per first failure and a count increment per later event.
`bot_travel_edge_defect` is separate from `bot_problematic_quests`.

## 7. Order and acceptance

The build order, dependencies and each part's Done-when are in the roadmap: `tools/roadmap/roadmap show 678`
(the umbrella) and the items it lists.

## 8. Open questions

1. **Cast-result classification.** 172 (condition refusal), 128 (spell unavailable), 75 (moving), 126 (in progress)
   are classified; result 129 is also seen for the Valdrakken portal clicks (420909/420910, ~100 events/26
   bots) unclassified. The `SpellCastResult` mapping is confirmed before 129 is treated as deterministic.
