# LibRover C++ port - the contract (item 679, umbrella 678)

**Corrected 2026-10-19 (umbrella 678; read section 0 first).** The goal is that bots travel the way a Zygor user
does: the guide step decides *where*, LibRover decides *how*, with the character's real state. This document is the
contract for the slices 744-753: the decisions, the architecture, the engine map, the pricing terms, the overlay,
the ban/defect rules, the slice plan and the open questions. The first version (items 679-696) treated LibRover as a
standalone pathfinder checked by case sets and oracles; that part is withdrawn (section 0).

Reference notation: `E:` =
`client/_retail_/Interface/AddOns/ZygorGuidesViewer/Libs/LibRover-1.0/` (engine), `T:` = `.../Libs/LibTaxi-1.0/`,
`D:` = `.../Libs-Retail/LibRover-1.0/` (data), `C:` = `trinitycore/src/server/game/Bots/` (bots branch @
e6e849963a). `client/` and `trinitycore/` are read through the root checkout only, never copied.

## 0. The corrected plan (user 2026-10-19)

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

**Compile everything static, before runtime** (user 2026-10-20: "we can compile and simplify as much as possible
statically, pre-runtime. Just like how trinitycore itself has mmap_generation steps"; "almost everything else, maps,
coords, quest existence, portals, npcs, monster spawns are all actually static. zygor's guide is also static"). The
addon translates at play time (guide -> MapCoords -> LibRover -> WoW Lua API); the compilers do every hop that does
not depend on the player once, offline, and the server loads finished tables and asks only the live Player (where it
is, what it has done). A compiler resolves names to ids, coordinates to world positions, phases/events/constants to
their tests, and checks the source against TrinityCore's own data (DB2, world DB) - a dead portal, a missing quest
giver, a phase TC does not have is found and reported at compile time, not looped on at runtime. Probing parts of
TrinityCore offline (as `wowdb2` reads its DB2 layouts) is the direction for those checks (user 2026-10-20: "we can
build similar tools by taking parts of trinitycore in order to see if portals are spawned/quest starters/enders
exist, right phases, etc.").

**The bot framework already holds Zygor's side**: the guide compiler (`tools/guide-compiler`, guides ->
`bot_guide_step`, Zygor conditions -> `bot_condition` via `compile_condition`), `BotGuideMgr` and
`BotGuideCondition` (conditions evaluated on the real `Player`), and the call site `BotQuestMgr::UpdateRouteTravel`
(the bot travels to the step's coords). The port plugs LibRover's engine into that, it does not build beside it:

1. **Call sites** (744 shadow, 751 acts; re-scoped 2026-10-20): Zygor calls LibRover on every goto, so both of the
   framework's goto sites ask `BotRouter` - `UpdateRouteTravel` (step on another map) and `LogTravelEstimate` (same
   map, which today only picks one move: walk/mount/air/taxi/hearth/portal) - state = the live bot, from = its
   position, to = the step. 744 makes router hops carry their `bot_travel_edge` id so the existing executors can run
   them, searches only executable edges, and with `Bot.Travel.Router=1` logs a `router shadow` line beside the old
   pick; 751 switches both sites to acting on the plan (and owns the Router 0-vs-1 comparison). No plan command.
2. **One condition language** (745): one Lua parser (`compile_guides.compile_condition`) and one spelling table
   (`COND_CALLS`: ConditionEnv, LibRover cond_env and WoW API names) for guide steps and LibRover gates; both are
   rows of `bot_condition` (owner `guide` / `travel`, content-hashed `cond_id`), evaluated by `BotGuideCondition` on
   the real Player; `travel_cond.py`, `travel_vocab.py`, `bot_travel_gate`, `bot_guide_step_condition`,
   `EvalGateState` and `BotPlayerState` go.
3. **Step options and map facts** (746): `|travelcfg`, `|notravel`, the step's UiMap; Zygor's map corrections applied
   in the compiler.
4. **Acceptance = what bots do**: the same bots on the same slice snapshot with `Bot.Travel.Router=0` then `=1`
   (trips started/arrived/abandoned, dead-portal loops, parked, no-fight count from `Bots.log`), then the 617/677
   numbers on live.

**Withdrawn** (user 2026-10-19, "Delete it all"): case sets, `gen-cases`, the Lua harness, the in-client oracle verb,
the lua~client / lua~cpp diff, the mismatch ledger, the >=98%-of->=500-cases gate, the pass-rate ratchet, and
`BotPlayerStateProfile` / `.bots travel plan <case-file>`. In section 1 this supersedes the rows Oracle, Match rule,
Confidence, Slice order, Client state, C++ oracle, Ratchet and Diff pricing; "Conditions: compiled typed tree" now
means the guide compiler's rows. Why it was withdrawn: item 687 (34 runs) and the 678 record.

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
- the typed-tree evaluator `C:BotTravelMgr.cpp:3221` (`EvalGate`, declared `C:BotTravelMgr.h:610`) - until 745, which
  replaces it and `travel_cond.py` with the guide compiler's `parse_condition` + `BotGuideCondition`;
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
   it, implemented by `BotPlayerStateLive` (a `Player*`: real spells, quests, taxi mask, cooldowns, bind, auras).
   The profile implementation and the case-file command are deleted by 744.

**Deleted** (slice 753, after the live soak; `C:` lines are bots @ e6e849963a):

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

Callers to switch (744 for `UpdateRouteTravel`, 751 for the rest): `BotQuestMgr.cpp` (10 uses), `BotArchaeologyMgr.cpp` (3), `BotGuideMgr.cpp` (1);
find them with `rg -n "CanTravelTo|EstimateTravelTime|PickTravelMode" trinitycore/src/server/game/Bots`. The flag
is `Bot.Travel.Router` (0 = old code, 1 = router); the old code is deleted only in 753.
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
| `ParseDataCond` `E:LibRover-1.0.lua:756` | `loadstring` + `setfenv(cond_env)` | compile-time only (`compile_guides.compile_condition`, item 745) |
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

## 4. WoW API stub inventory - withdrawn (section 0)

## 5. Case profile and route result - withdrawn (section 0)

## 6. Pricing modes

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

**`engine` mode** (live): the same terms where the engine's own data is better, per the 521 cost order
(`docs/librover-travel.md:262-311`): transport timetables, taxi paths, `SpellInfo` cast and cooldown, measured hops
(`bot_travel_hop`) first; LibRover `{cost}` second; distance / run speed last; walk legs priced from the navmesh path
length (round 2) instead of straight-line `getdist`; a cooldown priced as its remaining time. Penalties that exist only
for a human's comfort (`pathfinding_comfort`, `COST_MOUNTUP`) are zero in `engine` mode. Its regression gate is
the section 0 slice comparison.

## 7. Overlay and world-DB gaps

**Overlay** (round 8) - `tools/travel-compiler/overlay.jsonl`, one row per LibRover
correction, applied by the compiler after it reads the pinned Zygor data and before it writes the migration:
`{"id": str, "target": "<D-file>:<line>" , "op": "drop"|"replace"|"add", "row": str|null, "reason": str,
"expect": sha256}`; `reason` names the evidence (a bot's Bots.log line, a roadmap item). A `replace`/`drop` whose target
text no longer matches the pinned data fails the compile (the data refresh, round 3, is deliberate: regenerate on purpose,
Zygor version pinned in the compiler, item 685).

**World-DB gap** (round 8): the compiler drops the edge, counts it in the drop report, and a
`local_sql_fixes` item is filed. Known: Mole Machine and Mechagon edges are dropped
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
change (new key). Reporting: a defect row per first failure and a count increment per later event; slice 748 owns it.
`bot_travel_edge_defect` is separate from `bot_problematic_quests` (`trinitycore/src/server/database/Database/Implementation/CharacterDatabase.cpp:921`).

## 9. Slice plan 744-753 (corrected 2026-10-19)

The *Done when* of each is in `tools/roadmap/roadmap show N`; 679-688 are delivered (688's BotRouter core is the
starting point), 689-696 are closed as superseded.

| item | waits on | scope |
|---|---|---|
| 744 | - | router hops carry edge id + direction, only executable edges searched; profile/case loader/case-file command deleted; `router shadow` lines at both goto sites (`UpdateRouteTravel`, `LogTravelEstimate`) with Router=1, no behaviour change |
| 745 | 744 | one condition path: one Lua parser + spelling table (`compile_condition`), one table `bot_condition`, `BotGuideCondition` on Player*; `travel_cond.py`/`travel_vocab.py`/`EvalGateState`/`BotPlayerState` deleted |
| 746 | 744 | `|travelcfg`, `|notravel`, step UiMap; Zygor `MapCoords.lua` corrections in the compiler; LibRover continent link rule |
| 747 | 744 | remaining cost terms: taxi, transports (Deeprun Tram), spells/items, hearth, cooldowns, skyriding |
| 748 | 747 | executors (taxi, gossip, areatrigger, spellclick, entrance) + global ban / `bot_travel_edge_defect` |
| 749 | 748, 684 | fpath executor + live `routes.sql` re-import |
| 750 | 747 | plan cache, p99 <= 2 ms with 150 bots |
| 751 | 745-750 | both goto sites act on the router (from 744's shadow), then every other caller; Router 0 vs 1 slice comparison |
| 752 | 751 | live cutover on the 617/677 numbers |
| 753 | 752 | delete the old travel code |

## 10. Open questions

1. **Cast-result classification.** 172 (condition refusal), 128 (spell unavailable), 75 (moving), 126 (in progress)
   are classified; item 617 also records result 129 for the Valdrakken portal clicks (420909/420910, ~100 events/26
   bots) unclassified. Slice 748 confirms the `SpellCastResult` mapping before 129 is treated as deterministic.

The earlier questions 1-3 and 5-10 concerned the withdrawn oracles and case schema.
