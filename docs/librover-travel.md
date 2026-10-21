# LibRover travel model vs `BotTravelMgr` (item 521, parts 1-3)

Survey only; no code changed. Written 2026-10-14 on the user's words (verbatim): "research how zygor's
librover addon was doing it. It seems like librover is still more complete and generic than what we've
implemented, and perhaps we should implement it more thoroughly/generically for our bot use cases, be it in
the compiler level or bot engine/framework level."

Citation shorthand (all read-only):

* `D:` = `client/_retail_/Interface/AddOns/ZygorGuidesViewer/Libs-Retail/LibRover-1.0/` (the data files, 9,637 lines)
* `E:` = `client/_retail_/Interface/AddOns/ZygorGuidesViewer/Libs/LibRover-1.0/` (the engine: `LibRover-1.0.lua` 6,406 lines,
  `Node.lua` 760, `NodeSetHeap.lua` 149, `Region.lua` 126, `data_common.lua` 174)
* `B:` = `git show bots:src/server/game/Bots/BotTravelMgr.cpp` (2,784 lines; `.h` 547)
* DB counts are from the live world DB, read-only, 2026-10-14. Statements marked **(guess)** are not verified.

LibRover's engine is not in the `Libs-Retail` data directory; it lives in the sibling `Libs/LibRover-1.0/`
(found with `rg -l LibRover`). Taxi points are a third library, `Libs/LibTaxi-1.0/LibTaxi-1.0.lua` (80 KB), and the
addon ships two pre-baked neighbour caches, `Data-Retail/LibRoverCache_ally.lua` / `_horde.lua` (1.9 MB each).

## 1. How LibRover models travel

### 1.1 The shape of the model

LibRover is a **node graph with a text DSL for edges**, rebuilt per faction at startup.

* A **node** has map id, floor, x/y, a `type` (`taxi`, `portal`, `ship`, `zeppelin`, `tram`, `inn`, `start`, `end`,
  `temp`, `mageteleport`, ...), optional `cond_fun`, `region`, `dark`/`nofly`/`onlyhardwire` flags (`E:Node.lua:30`,
  `:615`; `E:LibRover-1.0.lua:552` `AddNode`).
* An **edge** (`neighs` entry) carries a `mode` (`walk`, `fly`, `taxi`, `portal`, `ship`, `zeppelin`, `tram`, `teleport`,
  `hearth`, `useitem`, `spell`, `mole`, `courtesy`, ...), `cost` (seconds), `cond_fun`, `title`, and flags
  (`E:Node.lua:52-110`).
* Edge text: `"Zone/floor x,y -to- Zone/floor x,y {key:val} ..."`. **`-to-` is one-way, `-x-` is two-way**
  (`E:LibRover-1.0.lua:817` `twoway = dir=="x"`). `{key:val}` tags are lifted by a regex loop (`:797-808`); `{fac:X}` for
  the *enemy* faction drops the row at parse time (`:802`); `{mode:PORTAL}` is lower-cased and becomes the node
  `type` too (`:803`). `@name` defines/refers to a named node, `@+` means "the previous node" (`:775`, `data_dungeons.lua:20`).
* Zones are resolved by **name + floor** through `D:data.lua:14` `data.MapIDsByName` (e.g. `["Argus"]={[0]=905}`,
  lowest floor is the default). This is the same table the guide compiler already parses
  (`tools/guide-compiler/compile_guides.py:2192-2237`, `load_librover`).
* Conditions are **Lua expressions in a string** (`{cond:...}`) compiled by `loadstring` into an environment of helpers:
  `PlayerCompletedQuest`, `PlayerIsOnQuest`, `PlayerLevel`, `covenant`, `covenantnetwork`, `hasbuff`, plus `_G`
  (`E:LibRover-1.0.lua:745-766`). Data also uses `ZGV.InPhase('...')` (phase/timeline name), `ZGV.IsLegionOn()`,
  `isevent('Love is in the Air')`, `FindEvent('DARKMOON FAIRE')`, `PlayerHasToy`, `IsSpellKnown`, `achieved(id)`,
  `skill('Engineering')`, `indoors()`.

### 1.2 Edge kinds, data files, row counts, fields

Counts below are by `rg -c` on the stated pattern and are approximate to a few rows (comments/continuations).

| kind | file : lines | rows | fields and conditions | direction |
|---|---|---|---|---|
| **Walk / fly (implicit)** | no data; built by `Node:DoLinkage` `E:Node.lua:135-238` between every node pair on one continent; `CanWalkTo` `E:Node.lua:413`, `CanFlyTo` `:504` | n/a | walls (`D:data.lua:1621`), regions (`Region.lua`), `dark`/`nofly`/`onlyhardwire`, per-zone `flyable` (`D:data.lua:1640` `ZoneMeta`), `different continents` refusal (`Node.lua:149`, except EK<->Midnight) | two-way |
| **Portals** (city portal rooms, expansion hubs, class-order-hall portals, events, phased variants) | `D:data_transit.lua:6-2811` (portal part); sections by zone/class (headers at `:17`..`:2746`) | 632 `{mode:PORTAL}` of 1,030 `-to-` + 202 `-x-` lines | `{fac:A/H/B}` (143 A, 164 H, 38 B), `{cond:}` (524 rows), `{title:}`/`{title_atob}`/`{title_btoa}` (474) human text with click/walk/gossip instructions, `{cost:}` (93), `{template:}` (33), `{arrivaltoy:}` (17), `{radius}` | mostly one-way `-to-` |
| **Boats / zeppelins / tram** | `D:data_transit.lua:2812-3047` ("BOATS AND ZEPPELINS", by continent); tram `:2875` | 31 SHIP, 5 ZEPPELIN, 1 TRAM | `{fac}`, `{cost:}` (e.g. 150 s Dragon Isles `:2823-2827`); engine ignores most costs and uses a flat 240 s (`E:LibRover-1.0.lua:3418-3424`), tram 300 (`:149`) | two-way `-x-` |
| **Taxi / flight points** | `Libs/LibTaxi-1.0/LibTaxi-1.0.lua` (`taxipoints`, `taxicosts`); import `E:LibRover-1.0.lua:1177-1218` `InitializeTaxis`, `:2066` `ImportTaxis` | (not counted) | known/unknown taxi nodes (`Node.lua:346` `IsTaxiKnown`); edge cost = `taxicosts` seconds, else `dist*1.2/(BASE_SPEED*4.3)` (`:3402-3410`); faction filter `enemyfac` (`:1182`); a taxi edge deletes the walk edge between the two nodes (`:1203-1210`) | per `taxicosts` pair |
| **Teleport spells (mage etc.) as destination nodes** | `D:data_transit.lua:3048-3195` ("TELEPORT TARGETS", "CLASS SPELLS"): `"Zone x,y <spell:32271> <faction:A> [<cond:>] [<cost:>] [<title:>]"` | ~30 spell nodes (Exodar, Theramore, Shattrath, Darnassus/phase, Ironforge, Stormwind, Tol Barad, Vale, Dalaran x4, Oribos, Valdrakken `<cost:35>`, Dornogal, Silvermoon `1259190`, Moonglade `18960`, ...) | start node links to each if `IsSpellKnown(spell)` and the node `cond_fun` passes; cost = `casttime or 20` + remaining spell cooldown (`E:LibRover-1.0.lua:2335-2342`); not-known spell becomes a `courtesy` edge costing 20000 (a "someone else ports you" last resort, `:2352-2358`) | start -> node |
| **Class and racial portals** (DK Acherus, DH Mardum, Druid Dreamway, Monk, Shaman, Warlock, ...) | `D:data_transit.lua:2359-2617` (class headers `:2363`..`:2558`) | ~50 rows **(guess from the header ranges)** | `{cond:PlayerCompletedQuest(n)}` for the class unlock quest (`40645` druid x15, `39832` DK, `42872` DH) | one-way |
| **Racial: Mole Machine, Mechagnome teleporter** | `D:data_transit.lua:2775-2790` (the user's pair), and the item side in `D:data_items.lua:139-` | 2 + 2 transit rows; 31 `spell=265225` item rows | Mole Machine: `-to-` rows with `{fac:A}`, title "Click the Mole Machine"; Mechagon: title "Walk onto the Mechagon City Teleporter" (a walk-on trigger, not a click) | one-way |
| **Hearth family** (Hearthstone, ~25 toy hearthstones, Scroll of Recall x3, Astral Recall, Garrison hearth, Dalaran hearth, Flight Master's Whistle) | `D:data_items.lua:13-` `data.portkeys` (item rows `:16-62`) ; `destination="_HEARTH"`, `"_G_HEARTH"`, `"_TAXIWHISTLE"` resolved at calc time (`E:LibRover-1.0.lua:2194-2200`) | ~30 | `item=`/`spell=`, `toy=true`, `cost` (30), `mode`, `maxlevel`, covenant `cond` per covenant hearth, `is_astral` | start -> bind |
| **Item / toy / spell teleports** (Kirin Tor rings -> `@!dala_tp_dst`, faction cloaks -> `@!sw_tp_dst`, engineering Ultrasafe/Dimensional Ripper/Wormhole Generators, Mole Machine x31, Argent/Tol Barad tabards, Timeless Isle, Arcantina key, Player Housing, ...) | `D:data_items.lua:63-262` | 126 `{item=`/`{spell=`/`{initfunc` rows total (31 are the Mole Machine) | `destination` (a point, a named `@node`, or `destA`/`destH` by faction), `cost` (15-300), `cooldown` seconds, `cond` function (skill rank, quest flag, current map, `indoors()`), `title`, `toy`, `cooldownfunc` | start -> dest |
| **Floor crossings** (stairs, lifts, caves, crypt entrances inside a map) | `D:data_floorcrossings.lua:6-642` | 218 `-x-` | `{title_atob}`/`{title_btoa}` ("Enter the crypt"/"Leave the crypt"), `<radius:>`, indexed by zone | two-way |
| **Borders** (ground-only zone seams and doorways between maps) | `D:data_borders.lua:9-376` (comment `:7` "GROUND ONLY, ignored by flight") | 237 | `<radius>`, `{title_atob/btoa}` | two-way |
| **Green borders** (zone pairs that see into each other) | `D:data.lua:1242-1620`; engine `E:LibRover-1.0.lua:1163` `greenborders:CanCross` | ~380 lines | optional `cond`, one-way flag `-1` (`:1524`) | pairs |
| **Dungeon entrances / exits** | `D:data_dungeons.lua:6-970` (`DungeonEntrances`), `autotype:portal_dungeon` `E:LibRover-1.0.lua:922` | 726 `-x-` rows incl. floors | per-dungeon approach nodes (`<radius:15> <dark:1> <nofly:1>` chains, e.g. Wailing Caverns `:18-26`) so the route follows the cave | two-way |
| **Dungeon floors** | `D:data_dungeons.lua:971-1960` (`DungeonFloors`) | (in the 726) | e.g. Deadmines `:985` floor 1<->2 | two-way |
| **Inns** (hearth bind candidates) | `D:data_inns.lua:6-1095` | 475 rows | `{name, faction, npc, npcid, x, y}`, grouped by zone; used to resolve `_HEARTH` against `GetBindLocation()` (`E:LibRover-1.0.lua:2160-2185`) | n/a |
| **Regions / "dark" areas** | `D:data_advanced.lua:22-208` (rules in the comment `:7-21`) | 96 `REGION` rows | `center`+`radius` or `minimapzone`; `nofly`, `dark` (forbid free beelines; force the authored path), `greenborders`, `in_flight` | n/a |
| **Walls** | `D:data.lua:1621-1639`; `E:LibRover-1.0.lua:686-731` (segment intersection, optional per-wall `cond`) | few | polygons per zone; K'aresh walls are conditional on aura `1214374` | n/a |
| **Zone meta, remaps, whistle maps** | `D:data.lua:1640` `ZoneMeta`, `:1803` `WhistleMaps`, `:1837` `RemapData` (rectangle in world coords -> another UiMap, with `cond`) | n/a | `flyable`, `hostile`, ... | n/a |
| **Indoor zones** | `D:data_indoors.lua` | 0 (empty table, 9 lines) | | |
| **Baked neighbour cache** | `D:baked_neutral.lua` (6 lines, "silent" stub) and `Data-Retail/LibRoverCache_*.lua` | 1.9 MB per faction | precomputed walk/fly visibility per node pair (`ProcessBakedNeighbourCache` `E:LibRover-1.0.lua:1893`; used `E:Node.lua:419-427`) | n/a |

Condition vocabulary actually used in transit rows (`rg -o '{cond:...}' data_transit.lua`, top hits): the
`Love is in the Air` event (36), `PlayerHasToy(129929) and PlayerLevel()>=40` (17), `PlayerCompletedQuest(40645)` (15),
phase tests `InPhase('UndercityOoze'|'Old Undercity'|'Old Darnassus'|'UndercityCharred'|'BFA')`,
`PlayerLevel() >= 10/30/50` and `< 10`, covenant network tier + `NightFae` + quest 57583 (20), `IsSpellKnown(223413)`,
`IsLegionOn()`, `FindEvent('DARKMOON FAIRE')`, `achieved(41806)`. Roughly: **quest-completed, level, phase/timeline, event
calendar, toy/spell/item known, covenant/achievement.**

### 1.3 What the data carries that the server cannot tell you

* The **click instruction** and exact point: `{title:Click the Mole Machine\nto Stormwind City}` at `Shadowforge City/0 59.30,26.43`
  (`D:data_transit.lua:2779`), "Walk onto the Mechagon City Teleporter" at `Stormwind City/0 48.78,8.98` (`:2786`),
  "Talk to the Honor Hold Mage ... Tell him 'I must report to the Dark Portal.'" (`:1621`): gossip-driven teleports that the
  world DB models only as `gossip_menu_option` + SmartAI/script.
* **Class/racial gating** via the unlock quest, **phase gating** (`Old Undercity`), **event gating**, per-faction
  duplicates of the same route.
* Hand-authored **approach geometry** (dark regions, dungeon approach chains, walls, borders) that stands in for a navmesh.
  The bots have a real navmesh (`B:1074` `MeasurePathLength`) and need none of it.

## 2. How LibRover finds a route

Entry: `Lib:FindPath` (`E:LibRover-1.0.lua:2614`) queues a search; `InitializePath_Threaded` (`:2797`) builds the open set;
`StepForever_Threaded` (`:3027`) calls `StepPath` (`:3088`, "THE WORKHORSE") once per node per slice (throttled so the
game frame is not starved: `hardmax*`, `perstep`, `:2335`-ish, `:3380`).

**Algorithm: Dijkstra over total cost.** `NodeSetHeap` is a binary min-heap keyed on `node.cost` (`E:NodeSetHeap.lua:20-24`,
`CompareNodes` returns `heap[i].cost > heap[j].cost`). `StepPath` pops the cheapest node (`:3094` `RemoveCheapest`), marks
it closed (`:3112`), returns `SUCCESS` when it is the `end` node (`:3114`), and otherwise relaxes every neighbour
(`:3779-3800`: `if not neigh.cost or cost<neigh.cost then neigh.cost=cost ... parent=current`). I found no heuristic term
(`rg 'heuristic|estimate'` has no hit in the engine) so this is plain Dijkstra, not A*. The speed comes from the small
graph (nodes, not meshes) and the baked neighbour cache.

**Start node = the player.** `SetupInitialQuickTravel` (`:2135-2366`) wires `start` to every *currently usable*
instant travel: it loops `data.portkeys` (`:2186`), rejects an entry with a reason string (`:2202-2232`: destination
unresolved, on a taxi, spell not known, item/toy not owned, config switch off, over `maxlevel`, `cond` unmet, item on
cooldown), prices the survivors as `cost + remaining cooldown` (`:2277-2280`), and stores the rejection list in
`Lib.debug_portkeys` for `Explain`. It then adds the mage-teleport nodes the player knows (`:2335-2342`), the temp mole node
(`:2318-2328`), and the Housing/Cantrip hooks (`:6109-6260`). The **end node** is the destination; `start`/`end` can only
link to nodes in their own continent (`Node.lua:147-151`).

**Cost = travel time in seconds, plus penalties.**
* Constants `COST_PORTAL 10`, `COST_MAGE_TELEPORT 20`, `COST_TRAM 300`, `COST_ITEM 30`, `COST_SHIP_DEFAULT 240`,
  `COST_MOUNTUP 2.0`, `COST_FAILURE 100000`, `COST_FORCED -1000000` (`E:LibRover-1.0.lua:147-157`).
* Per-mode time (`:3396-3440`): an explicit `link.cost` wins (except taxis, which use their own times); taxi =
  `taxicosts` or `dist*1.2/(BASE_SPEED*4.3)`; portal = `cost or 10`; ship/zeppelin = 240; tram = 300; walk/fly =
  distance / the zone's max speed (`maxspeedinzone`, `:3105`; `CheckMaxSpeeds` `:4783` reads mount capability).
* Then generic **penalties**: `pathfinding_comfort`, `prefer_taxi`, `avoid_highlevel_zones` (config, `:3099-3101`),
  `costmod` multipliers on node/link (`:3527`), `mud` on "dark" regions (start x10, end x100, `Node.lua:216-225`),
  a +500 penalty on certain portal edges (`:3636`), taxi departure penalties (`:3644`), and previous-mode transition
  costs (`:3485`, e.g. mount-up).
* Result `>= COST_FAILURE` is a failed path (`:4545`).

**Conditions are evaluated lazily and cached per search.** A link's `cond_fun` is called the first time the link is relaxed
and the answer is memoized in a per-search table (`opti_neighcond`, `:3316-3355`). A failing *link* condition removes the
edge (`:3362`); a failing *node* condition is not fatal for fly-over (taxis may still be flown over, `:3364`) but is charged
a penalty (`:3675`). `Lib.ignore_travel_conditions` is a debug switch (`:5309`). Cooldowns are not conditions: they are folded
into cost as `coolrem` at the start-node step, so a spell on a 30-minute cooldown becomes a 30-minute-longer edge rather
than a hard no.

**Joining map / floor / zone.** `Lib:GetMapByNameFloor` (`:5640`) and `data.MapIDsByName` give each node a UiMap id; the
node's `c` is the continent and links never cross continents except via authored `portal`/`ship`/`zeppelin`/`taxi`/`teleport`
edges (the EK<->Midnight exception, `Node.lua:149`). Floors are different UiMap ids sharing a name, joined only by the
floor-crossing/border/dungeon edges above. `RemapData` (`D:data.lua:1837`) re-homes world-coordinate rectangles into a
different UiMap (Onyxia lair into Dustwallow, phased starting zones). `Region`s (`E:Region.lua`) cut the beeline graph.

**Dynamic nodes.** The Mole Machine is modelled as a transient node: the addon listens for the cast of spell 265225 /
168657 (`E:LibRover-1.0.lua:6284-6314`), remembers where the machine was summoned for 3 minutes, and during the next
search links `start -> mole_node (walk)` then `mole_node -> each unlocked destination` with `{mode="mole", cost=10}`
(`:2318-2328`; destinations are the `spell=265225` rows of `data_items.lua`, `:6320-6330`, filtered by unlock quest and
`not indoors()`). The Vindicaar (Argus ship) is likewise a moving node (`:5161-5175`, `IsVindicaarIn`).

## 3. Gap table vs `BotTravelMgr`

Bots today: one hop, then the walk. `EstimateTravelTime` (`B:1104`) prices up to seven *independent* modes (walk, mount, air,
hearth, taxi, portal, transit, teleport) for the destination and picks one (`PickTravelMode` `B:1824`); it is **not a
graph search**: a portal serves a destination only if its landing is on the destination's map ("a chain of portals is not
walked yet", `B:1540-1542`), teleport spells only on the bot's current map (`B:635-641`, `DifferentMap`), and
cross-map reachability is `CanTravelTo` (`B:2193`): a one-hop portal or a transport that stops on both maps.

| edge kind | LibRover | bots today (function) | gap |
|---|---|---|---|
| Walk/fly | graph of nodes + walls + dark regions + baked cache | navmesh path length `MeasurePathLength` `B:1074`; mount x multiplier `B:1160-1195`; air `TryFlyTo` `B:2601` (item 474) | none worth porting; the bots' navmesh replaces LibRover's hand-authored geometry. Hand geometry (dark regions, dungeon approach chains, walls, borders) is **not needed** |
| Static portals, gameobject (type 22) | 632 hand-authored portal rows with titles | `LoadPortals` `B:744`: `gameobject` type 22 + `spell_target_position` (the DB path), 1,365 type-22 templates with a spell, 167 whose spell has a `spell_target_position` row; one edge per entry per map, non-phased, non-instance | server DB is the stronger source for these (it is what the core really spawns). Gaps: **no multi-hop chains** (no portal -> portal; no portal -> walk -> boat); phased spawns dropped wholesale (`phaseId != 0`), so Old-Undercity-style phase rows are never reachable; single `PORTAL_MEASURE_LIMIT 3` candidates |
| Portals via **gossip** (Honor Hold / Thrallmar mage "I must report to the Dark Portal", Darkmoon mystic mage) | `{title:Talk to ...}` rows (`D:data_transit.lua:1437,1486,1621`) | none | DB side is `gossip_menu_option` + a script/SmartAI that casts a teleport: **unindexed** |
| Static portals via **creature spellclick** (Dark Iron Mole Machine) | `-to-` rows, `D:data_transit.lua:2779,2784`; click titles | none. `B:744` joins only `gameobject`; `npc_spellclick_spells` (843 rows; 22 of them name a spell that has a `spell_target_position`) is never read | **Known gap 1.** In this world DB the Mole Machine creature exists (`creature_template` 143567 "Mole Machine to Stormwind", 1 spawn on map 2081 at 1683.99,483.58) but there is **no `npc_spellclick_spells` row for it and no `spell_target_position` row for 288150**; so even an engine that discovered spellclicks would find nothing for this creature until the DB is fixed. Needs a DB fact first |
| **Scripted walk-on areatrigger -> spell** (Mechagnome Stormwind teleporter) | `D:data_transit.lua:2786-2790`: "Walk onto the ... Teleporter" | none. `areatrigger_teleport` (324 rows) is not read by `BotTravelMgr` at all (that table is the dungeon/instance entrance table: ids like 45 "Scarlet Monastery Entrance Target") | **Known gap 2.** The core implements this one as C++ `areatrigger_stormwind_teleport_unit : AreaTriggerAI` casting spell 312593 (`bots:src/server/scripts/World/areatrigger_scripts.cpp:393-413`, registered `:555`); `spell_target_position` for 312593 exists (map 0, -8186.72, 782.7). I found **no `areatrigger_template.ScriptName` / `areatrigger_scripts` row bound to it** (`areatrigger_scripts` entry 6: 0 rows; `areatrigger_teleport` ID 6: 0 rows), so the brief's "areatrigger 6 + script" is **not confirmed in the live DB**; if the script is unbound, the teleport does not work server-side and there is nothing to route over. The trigger's world position is also not in `spell_target_position` (that is the destination only) |
| `areatrigger_teleport` (in-world walk-through entrances, dungeon doors) | `DungeonEntrances` / `portal_dungeon` autotype (726 rows) | none for world travel; instance-bound landings are skipped everywhere (`B:490-495`, `:802-806`) | bots cannot plan "walk into a dungeon" travel; for questing this is only needed for dungeon objectives (**out of the item's scope?** open question) |
| Ship / zeppelin / tram | 37 hand rows, flat 240 s (tram 300) | `LoadTransit` `B:853`: every `transports` row + the core's `TransportTemplate` docks/leg timing, scheduled arrival from the real path (`B:921-960`), `EstimateDockWait` `B:1793`, measured hops `bot_travel_hop` `B:364` | **bots exceed LibRover here** (real schedule); single route only: `PriceTransit` `B:1665` boards one route, no transfer between routes and no transport -> portal chain |
| Taxi | LibTaxi graph, knowledge-aware cost | core `TaxiPathGraph::GetCompleteNodeRoute` in `BoardTaxi` `B:1908`; node position `B:1893`; fare/known nodes bypassed (`ActivateTaxiPathTo(route, nullptr, 0)`) | parity or better; cross-map taxis (Dragonflight/Khaz Algar zeppelin-taxi hybrids) follow the core's graph |
| **Hearth** (bind) | `_HEARTH` + ~25 toy hearths, scrolls, Astral Recall, garrison/dalaran hearth | `CanHearthTo` `B:2228` (item 6948 only, `m_homebind`), `CastHearth` `B:2240`, price 30 s | missing **toy hearths and their random variants**, Astral Recall (shaman), Dalaran/garrison hearths; cooldown is read (`GetSpellHistory()->IsReady`) but not priced, only gated |
| **Teleport spells** (mage, DK, druid, ... and item on-use spells) | ~30 `<spell:>` destination nodes + 126 `portkeys` rows with cost/cooldown | `LoadTeleports` `B:436`: **all** `spell_target_position` rows (2,515) that have a `TELEPORT_UNITS` effect and a non-instance landing; known spell **or** an inventory item whose on-use spell is indexed; `PriceTeleport` `B:611` | strong *discovery* (no per-spell data to maintain, covers every item-bound spell automatically). Gaps: (a) **same-map only** (`DifferentMap`, `B:635-641`) so a teleport can never cross a continent; (b) priced flat `TELEPORT_PRICE_SECONDS 10` with no cooldown pricing and no remaining-cooldown term, versus `casttime + coolrem` in LibRover (`E:LibRover-1.0.lua:2337-2342`); (c) no `cond` (quest unlock, level, skill rank) - gated only by "spell is in the spellbook"; (d) landing not near a *useful* point: LibRover knows the cast lands in a city room and that "you must run out of the building" (`<cost:35>` Valdrakken) |
| **Item/toy teleports with a non-spell destination** (Kirin Tor rings, wormhole generators, engineering) | `portkeys` rows, destinations by coordinates | covered only if the item's on-use spell has a `spell_target_position` row | wormhole/ripper-style *random or menu* destinations are not teleports in the DB sense **(guess)** |
| Class/racial portals (DK Acherus, DH Mardum, druid Dreamway, order halls) | ~50 rows gated by quest ids | the gameobject path finds them if spawned in the DB; no quest gating | **gating gap**: the bot has no `PlayerCompletedQuest(40645)` equivalent; the portal is used unconditionally and the click may not work for a bot that has not unlocked it |
| Floor crossings, borders, green borders, regions, walls | 218 + 237 + ~380 + 96 + few | not needed (navmesh) | none |
| Dungeon entrances/floors | 726 rows | not modeled | see areatrigger row above |
| Inns | 475 inn rows (resolve bind) | `m_homebind` is exact | none |
| Faction filter `{fac:}` | per row | `PortalEdge` carries no faction; the DB spawn already is per-faction in practice **(guess)** | opposing-faction portal rows could be included and fail on use |
| Event/phase gating (`Love is in the Air`, `Old Darnassus`) | `cond` | phased spawns dropped; event-gated spawns not checked (`game_event_gameobject` unread) **(guess)** | partial |
| Cooldown-aware costing | start-node `coolrem` added to cost | hearth is gated only; teleport no cooldown pricing | partial |
| **Multi-hop planning** | Dijkstra over everything incl. mixed modes | independent single-mode estimates + one-hop reachability (`CanTravelTo`) | **the largest structural gap**: no route like walk -> boat -> portal -> teleport -> walk, no "which portal gets me nearest the destination map", no inter-continent plan beyond one hop |
| Explainability | `Lib.debug_portkeys` + `LibRover:Explain` (`E:5463`) listing each rejection reason | `BotTravelModeEstimate::Note` per mode and `_teleportSkipReasons` | comparable; keep the rejection-reason habit |

Two data-integrity findings from the DB, for the parent:
1. `npc_spellclick_spells` has **no** row for creature 143567 and `spell_target_position` has **no** row for 288150 in the
   live world DB (queried 2026-10-14). The brief's gap 1 may be a missing-content problem, not (only) a missing engine feature.
2. The Mechagon teleporter's script (`areatrigger_stormwind_teleport_unit`) exists in C++ but is not bound in
   `areatrigger_template`/`areatrigger_scripts` that I could find; I did not read `areatrigger_create_properties` bindings
   in depth. Item 3 should confirm with a slice-side test before anything is built.

## 4. Where each piece could live

Terms: **compiler** = `tools/guide-compiler/compile_guides.py` (already parses LibRover's zone table `data.lua:14` into UiMap/map
ids, `compile_guides.py:2192-2237`); **engine** = `BotTravelMgr` (C++, `bots` branch), which indexes edges at load from the
world DB (`B:328-362`).

### (a) Compiler emits travel edges from LibRover data

The compiler would parse `data_transit.lua`/`data_items.lua` rows into a table keyed by `(src map, src x/y) -> (dst map, dst x/y)`
with mode, faction, cost, title and a *translated* condition.

* **For:** the only source of the human-readable instruction and exact interaction point; covers gossip portals, walk-on
  triggers, spellclicks, class unlocks the DB cannot describe; no engine release needed to add or fix a row; offline,
  testable (the compiler already has fixtures).
* **Against:** (1) the conditions are **Lua source**, with `ZGV.InPhase`, `isevent`, toy ownership, covenants - a translator
  must either reject most or evaluate them offline against a bot profile; ~524 transit conds, top 25 cover most. (2) the data
  is Retail-addon coordinates (UiMap `x,y` percent) that the compiler converts to world coordinates only for zones, and that
  conversion is lossy (`zone-map-overrides.tsv` exists for the misses). (3) it says nothing about whether *this core* implements
  the edge: a row can exist in Zygor's data for a portal the DB does not spawn, or a script the core never wired (Mechagon).
  (4) Addon data is third-party and tracks Retail; the user's server is a 12.1.0 build with local content fixes.
  (5) Licence/maintenance: it is read from the user's own client files, as the guide compiler already does.

### (b) Engine discovers edges from the world DB

More loaders in `BotTravelMgr` next to `LoadPortals`/`LoadTransit`/`LoadTeleports`.

* **Candidate sources:** `npc_spellclick_spells` JOIN `spell_target_position` JOIN `creature` (+ `creature_template.npcflag` has
  SPELLCLICK 0x1000000); `areatrigger_template`/`areatrigger_create_properties` with a `ScriptName` plus the registered
  AI's cast spell (**this last part is C++ knowledge, not in the DB**); `areatrigger_teleport` (walk-in doors); gossip
  options whose script/SmartAI cast a `TELEPORT_UNITS` spell; item `spell_target_position` already done.
* **For:** exactly what the core implements (a spawn, a spellclick row, a target position, `phase`/`ScriptName`), self-updating
  with every content fix (`local_sql_fixes/`), matches the pattern of the three loaders already there, no Zygor coordinates
  conversion. The user's two known gaps are precisely cases where the DB either has the row (then the engine can use it) or
  does not (then no travel is correct).
* **Against:** the DB cannot say *how* to trigger it (a script's behavior lives in C++; a gossip option's effect lives in a
  `SmartAI` row), so each new kind is a loader plus an execution routine (`UsePortal` `B:2078` is the model); the DB has no
  titles, class/quest gating (that is in conditions tables: `conditions` source types 15, 19 for spellclick/ gossip -
  **(guess)** worth reading), or "this spawn is only for Dark Iron dwarves" except through `npc_spellclick_spells`
  `user_type`/`cast_flags` and the `conditions` table.

### (c) Mixed - what each source is uniquely good for

| fact | only LibRover knows | only the world DB knows |
|---|---|---|
| exact "stand here, click that" point and a human title | yes (`{title}` + coords) | the spawn position is exact, but no wording |
| unlock quest / level / skill / event / phase, in one expression | yes (but as Lua source) | in the `conditions` table, partially |
| whether the core really has the object / spell / script | no | **yes**: a spawn, a spellclick row, a target position, a bound script |
| per-spell cooldown / cast time | partially (`cooldown=` in `portkeys`) | `SpellInfo` in the core (cooldown, cast time, effect) - `B:337` already reads cast time |
| Faction/race restriction | `{fac}` only | `npc_spellclick_spells.user_type`, `conditions` |
| which spell lands where | `destination` by coords | `spell_target_position` (exact; 2,515 rows) |
| ferry/airship timetable | flat guess | the real `TransportTemplate` timings (already used) |

A workable split **(opinion, not measurement)**: the **engine is the source of truth for "does this edge exist and where"**
(extend `B:436-744` with spellclick and trigger loaders), the **compiler supplies an overlay** keyed to those DB facts -
unlock quest, a human label, a "walk-on vs click vs gossip" interaction type and an extra cost - because those are
the only things LibRover holds that the DB cannot. The overlay is small (the ~50 class/racial rows, the ~10 gossip portals, a
handful of racials), not the 1,030 rows. A third piece, orthogonal to both: a **multi-hop planner** (Dijkstra over
`PortalEdge`, `TransitRoute`, taxi nodes and teleports) in the engine, because LibRover's real value is not any one row but
that all edge kinds are one graph; the current `CanTravelTo` is a two-line special case of it.

## 5. Open questions for the user

1. **Scope of the build.** Is the goal (i) close the two known DB gaps (Mole Machine, Mechagon) only, (ii) add a general
   spellclick/areatrigger loader, or (iii) build a multi-hop planner that chains every mode (the largest change; it is
   what LibRover actually is)?
2. **Mole Machine: content or engine?** The live DB has the creature (143567) but no `npc_spellclick_spells` row and no
   `spell_target_position` for 288150. Do we want a `local_sql_fixes` content patch to add those rows (a slice job), or is
   the machine out of scope until the core has it?
3. **Mechagon teleporter:** the AI exists in C++ but I found no DB binding; should an engineering slice confirm in-game
   (walk a bot onto `Stormwind City 48.78,8.98`) before the loader is designed?
4. **Gating.** For quest/level/race-gated edges, should the engine read the DB `conditions` table, use a compiler overlay
   table keyed by spell/entry id (LibRover's `PlayerCompletedQuest(n)`), or leave them ungated and let a failed use mark
   the edge bad (the way `MarkTeleportSpellBad` already retires a teleport spell that did not move the bot)?
5. **Teleports across maps.** `PriceTeleport` is same-map only (`B:635-641`). Is cross-continent teleport travel
   (a mage's Teleport: Stormwind from Kalimdor) wanted? It needs the multi-hop planner (teleport -> walk) to be useful.
6. **Dungeons.** Does the bot travel model need dungeon entrances at all (LibRover's 726 rows), or are dungeons a
   separate system (`dungeon-scout`/instance travel)?
7. **Overlay storage.** If the compiler emits an overlay, which artifact carries it to the engine: the compiled guide
   records, a new `bot_travel_edge` table (local SQL fix), or a conf-adjacent file?
8. **Toy hearthstones.** Do bots own toys (collections)? The hearth family is the cheapest big gain (25 items) but only if
   a bot can hold them; `B:2228` supports item 6948 only.

## 6. Agreed design (user, 2026-10-14 - the contract both tracks build against)

The answers to section 5 and the follow-ups are verbatim in roadmap item 521. In short: **a full multi-hop
planner** (Dijkstra) in `BotTravelMgr` that replaces `EstimateTravelTime`/`CanTravelTo`/`PriceTeleport` behind
`Bot.Travel.Planner` (default 0; the old single-hop path is the rollback) and **replans at every hop**. The edges are
**compiled from LibRover** (approach (a)), **cross-checked at compile time against the world DB** (no matching
creature/gameobject/spell/areatrigger -> dropped and counted). The conditions become a **typed expression tree
evaluated in C++ per bot**; an undeclared predicate **fails the compile**, and a predicate may be **declared
constant** with a reason. Every instant travel is in (cross-map teleports, hearth, class spells, racials, portkey
items); **toys are out of v1**; **dungeon/raid entrances are edges** (the entrance audit is item 524). Cost: the
engine's own data first (transport timetables, taxi paths, `SpellInfo` cast/cooldown, `bot_travel_hop` measured
hops), LibRover `{cost}` second, distance / run speed last; a cooldown is priced as its remaining time.

### 6.1 Tables (`characters`; the CREATE TABLE ships in the tree with planner slice 1)

```sql
CREATE TABLE IF NOT EXISTS `bot_travel_gate` (
  `id`       INT UNSIGNED NOT NULL,          -- compiler-assigned, stable per distinct expr
  `expr`     JSON NOT NULL,                  -- the typed tree, 6.2
  `src_text` TEXT NOT NULL,                  -- the LibRover Lua it came from (debug only)
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `bot_travel_edge` (
  `id`          INT UNSIGNED NOT NULL,       -- compiler-assigned
  `kind`        TINYINT UNSIGNED NOT NULL,   -- 6.3
  `src_map`     SMALLINT UNSIGNED NULL,      -- NULL = instant travel usable anywhere (spell/item/hearth)
  `src_x` FLOAT NULL, `src_y` FLOAT NULL, `src_z` FLOAT NULL,   -- z NULL = engine snaps to ground
  `dst_map`     SMALLINT UNSIGNED NOT NULL,
  `dst_x` FLOAT NOT NULL, `dst_y` FLOAT NOT NULL, `dst_z` FLOAT NULL,
  `two_way`     TINYINT UNSIGNED NOT NULL DEFAULT 0,
  `faction`     TINYINT UNSIGNED NOT NULL DEFAULT 0,   -- 0 both, 1 Alliance, 2 Horde
  `gate_id`     INT UNSIGNED NULL,           -- -> bot_travel_gate.id; NULL = ungated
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
regenerate is a **new** migration id, newer than the schema migration). Nodes are **not** stored: the engine
clusters edge endpoints at load, together with its existing taxi/transport/portal/teleport nodes, and links nodes on
one map by walking cost.

### 6.2 Gate expression (JSON) - SUPERSEDED by item 745

> **Item 745 (2026-10-20):** gates are no longer JSON. A LibRover `cond` is compiled by the guide compiler's one
> condition parser (`compile_guides.compile_condition`, spelling table `COND_CALLS`) to `bot_condition` rows (owner
> `travel`; `bot_travel_edge.gate_id` / `bot_travel_greenborder.gate_id` / `bot_travel_wall.gate_id` = `cond_id`),
> the same rows and evaluator (`BotGuideCondition`) as a guide step's conditions; `bot_travel_gate` is dropped.
> The kinds are listed in `tools/guide-compiler/README.md` ("Step conditions"). The JSON grammar below is history.

```
node := {"and": [node, ...]} | {"or": [node, ...]} | {"not": node}
      | {"const": true|false, "why": "<reason>"}
      | {"p": "<predicate>", "a": [int, ...]}                          -- boolean predicate
      | {"cmp": "==|!=|<|<=|>|>=", "p": "<predicate>", "a": [int, ...], "v": int}   -- numeric predicate
```

Predicate vocabulary v1 (the engine implements exactly these; the compiler fails on anything else that is not a
declared constant):

| predicate | kind | args | engine meaning |
|---|---|---|---|
| `quest_done` | bool | quest | rewarded |
| `quest_active` | bool | quest | in the log |
| `quest_active_or_done` | bool | quest | either |
| `level` | num | - | `GetLevel()` |
| `class` | num | - | class id |
| `race` | num | - | race id |
| `faction` | num | - | 1 Alliance, 2 Horde |
| `spell_known` | bool | spell | `HasSpell` |
| `achievement` | bool | achievement | completed (character) |
| `has_aura` | bool | spell | `HasAura` |
| `in_phase` | bool | phase id | the bot's `PhaseShift` has it (map-art phases via `UiMapXMapArt`) |
| `chromie_time` | num | - | the bot's Chromie Time id (0 = none) |
| `game_event` | bool | event id | `game_event` active |
| `area_poi` | bool | poi id | area POI / world state active |
| `ui_map` | num | - | the bot's current UiMap id (from its area via DB2 `UiMapAssignment`) - LibRover `ZGV.CurrentMapID` (user 2026-10-14) |
| `indoors` | bool | - | the bot is indoors (area/WMO indoor flag) - LibRover `indoors` (user 2026-10-14) |
| `valid_dhs_map` | bool | - | the Dalaran Hearthstone is usable here and the bot owns it - LibRover `ValidDHSMap` (user 2026-10-14) |
| `achievement_criterion` | bool | achievement, criterion | that criterion of the achievement is complete - LibRover `achieved(id, criterion)` (user 2026-10-14) |

Declared constants (v1): toys (`PlayerHasToy`), covenant/covenant network, Legion Remix/`IsLegionOn`, garrison,
Vindicaar, Wintergrasp control, warfront/invasion phases, `Cantrips:Ready`. `ZGV.InPhase` is compiled as the
hybrid: map-art phases -> `in_phase` (negated for the "Old X" names), quest/POI phases -> their expanded
predicates, warfront/invasion -> constants.

### 6.3 Edge kinds

`1` portal (gameobject/creature, walk-in or click), `2` spellclick, `3` areatrigger, `4` gossip,
`5` ship, `6` zeppelin, `7` tram, `8` teleport spell, `9` item (portkey/hearth), `10` dungeon/raid entrance.
