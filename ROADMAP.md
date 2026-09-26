# WoW: Midnight — bots: roadmap

Live planning state for the **player bot framework** workstream, **open work only**. Every
shipped item — its design, its evidence and its patch — is in
[`ROADMAP-done.md`](ROADMAP-done.md), under the **same item numbers**, so a reference such as
"roadmap item 4" resolves there. `AGENTS.md` keeps the current status, the
architecture/feature sections, the configuration and the build/verify commands.

Goal: a bot that finishes its Zygor route unattended.

## Open work

Ranked by payoff ÷ effort. Its tie-breaker is the live `characters.bot_problematic_quests`
ledger (**282 rows / 261 open**, measured 2026-09-26 by the ledger's own clock) — the largest
bucket is still **`prereq_missing`** (175 defects / 1145 hits, 0 fixed), so item 37's gameobject
fix did *not* end that cascade; next are `no_drop_source` (5 defects / 533 hits, 4 fixed),
`not_takeable` (23 / 501), `objective_no_credit` (10 / 113) and `no_starter` (56 / 95, 45 open).
See the handoff note at the end of this file.

| # | item | ease | payoff | live evidence |
|---|---|---|---|---|
| 1 | **2** — ClassCodex per-spec condition rows | M–L | M–L | 🔶 the **placement** half (2026-09-25, `PRIORITY_OVERRIDES`) and the **situation** half (the same day: six AoE-on-a-single-target steps turned into `min_targets` gates, plus havoc's demon-form steps) are done and verified live; what remains is the *stack/proc* gates, which need a `self_aura_stacks` column and the spec's proc passives learned |

The shipped rows of this ranking (items 37, 36, 4, 9, 6's GAMEOBJECT/TALKTO half, 5's slices
1–4, 10, the Victory Rush question, and item 43 — *sell what the autogear pass does not wear*)
are kept in `ROADMAP-done.md` with their evidence, and so is the ranking table as it stood with
them.


### 2. Rotation priority lists authored from ClassCodex

Requested 2026-09-25. The rotation system already *is* a priority list: `bot_rotation`
rows are an ordered list per spec (`step_index`, `spell_id`, `min_level`), loaded from SQL
into an in-memory vector per spec (`BotRotationMgr::_stepsBySpec`), and `UpdateBot` walks
it in order and fires the **first** spell whose gates pass — i.e. "take the next action in
the priority list". Baseline rows (`100000 + class`) and spec rows use the same structure,
and `character_bot_rotation` overrides per bot. Two things are thin: the source list is
Blizzard's Single Button Assistant, which deliberately omits utility (interrupts,
defensives, racials, pets, hero talents), and only Fury + the four baseline self-buffs have
hand-authored `bot_rotation_condition` rows (everything else relies on
`DefaultGatesPass`).

Reference for authoring: the client ships **ClassCodex**
(`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`, 13 001 lines, plus
`Sections/Rotation.lua` + `Shared/RotationFormat.lua`). It holds, per class → spec →
**hero-talent variant** (`heroRequired`/`heroExcluded`) → level band, an **ordered `steps`
list of human-readable priority entries** with `{spellId}` placeholders, e.g. *"Cast
{43265} if you have a {81136} proc and {434157} is not currently active"*, *"in AoE (5 or
more targets)"*, *"Cast {49028} on cooldown"*, *"Use {206930} as a filler"*. It is prose
for human players, so it cannot be executed directly — but it is exactly the knowledge our
condition layer lacks (and it covers utility the SBA list never had).

**Step (a) is done (2026-09-25):** `tools/rotation-compiler/compile_classcodex.py` reads the
addon prose (via `lua`) and emits a reviewable draft (`build/rotation/classcodex_conditions_
draft.sql`, every row carrying its source text) plus a per-spec report of everything it
refused to map. Guards that make the draft trustworthy: instructions only (not threshold
notes), self-vs-target kept apart, hero-talent steps skipped, self-defeating gates dropped
(*"Rip requires Rip"*), rows only for spells in that spec's compiled list, DoT-upkeep steps
left to the engine's default gate, and `--safe-only` for gates that hold for a **talent-less**
bot. Two findings from doing it:

* **Hazard:** the prose describes a *talented* character, so an aura/proc gate ("Cast X with a
  Y proc") can *silence* an ability for a bot that never gets the proc. Those rows are
  review-only; the first committed row is talent-independent (shadow `SW:D` execute gate,
  `target_hp_max = 20`).
* **Placement, not just gates:** the engine casts the **first** step whose gates pass, and in
  the compiled SBA list the execute ability sits at step 13 of the shadow list — behind
  thirteen steps that are ready almost every tick — so a *correct* gate there is nearly
  unreachable (verified live: `32379` was never reached in a murloc fight until it was
  temporarily moved to index 0). Making the drafts actionable therefore needs a per-spec
  **priority override** in the compiler (execute/high-priority threshold steps early,
  fillers late), not only new condition rows.

Note (2026-09-25): patch 0038 already covers the *class-wide* utility layer — one interrupt
and one defensive per class, generated by the compiler, verified live (item 27). What is left
for this item is the *spec/talent-level* refinement: the per-spec gated steps (Arms/Protection
warrior, the defensive each spec actually wants, `Fury`'s `Die by the Sword` vs `Shield Wall`,
...) that the ClassCodex prose describes, reviewed row by row as above.

Plan: (a) a `tools/rotation-compiler` pass that pattern-matches the prose and emits a
**reviewable SQL draft** of `bot_rotation_condition` rows (`if you have a {X} proc` →
`self_aura = X`; `N or more targets` → `min_targets = N`; `on cooldown` → `in_combat = 1`;
`below N %`/`about to die` → `self_hp_max`; `filler` → lowest priority), never
auto-applied, with the matched source text kept as a comment so a human can audit it;
(b) use it to fill Arms/Protection and the other class defaults, plus utility steps
(interrupt/defensive) as explicitly gated low-priority entries; (c) treat hero-talent
variants as a later refinement (bots have no hero talents selected, so the current default
variant is fine). **Explicitly keep the runtime as the "first passing step" walker** — no
new queue machinery is needed; that framing is already the design.

**The placement half is done (2026-09-25).** The item's own finding was that a *correct* gate
placed too late is indistinguishable from a row that does not fire (the shadow execute sat at
index 13 behind thirteen always-ready steps and never fired until it was temporarily moved to
index 0). `tools/rotation-compiler/compile_rotations.py` now carries a per-spec
`PRIORITY_OVERRIDES` table that moves such steps to the front of the compiled list (everything
else keeps its SBA order) — `258: [32379]` for the shadow priest — and since the utility layer
is injected afterwards, an overridden spell ends up behind only the interrupt (index 0) and the
defensive (index 1), both of which are closed almost all of the time. Verified live: SW:D moved
13 → 2 and the shadow priest then logged `rotation cast spell 32379 on 'Riverpaw Mongrel'` in an
ordinary fight. The table is for placement only; whether a step may fire stays the condition
layer's job.

**The situation half is done too (2026-09-25)**, and it was the *biggest* thing the codex had
to give — but not the one the plan expected. Reviewing drafts against the engine found three
reader bugs first (a bare-spell step `{47568}` was not read as an instruction, so five specs'
lists looked empty; *every* `{id}` in a step counted as a spell the step names, so
`"Cast {391528}. Always line up with {106951} and {5217}"` drafted three rows; a passive id in a
`Cast` line was drafted). With those fixed the real finding is: **the SBA list is not
situation-aware.** Blizzard ships one order for every situation, so six AoE steps sat ahead of
their spec's single-target fillers and the engine - which casts the first step whose gates pass -
used them on one mob (frost mage `190356` Blizzard before Ice Lance/Frostbolt, frost DK `207230`
Frostscythe, feral `285381`/`213764`, devastation `357211` Pyre, assassination `1247227` Crimson
Tempest). ClassCodex's **per-situation** lists make "AoE list names it, single-target list does
not" a derivable gate, so those six now carry `min_targets` (Pyre 3 - the prose's own number -
the rest 2) in `local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql`.
Verified live on a parked frost mage: no `190356` against one `Bandit`, `190356` ×4 in a five-mob
murloc camp. Two steps were carried as *steps* rather than gates (`CLASSDEX_EXTRA_STEPS` in the
compiler): havoc's `210152` Death Sweep / `201427` Annihilation, gated on the demon-form
transform aura **162264** (not the cast spell's own `191427`, which never fires) and on
`min_power`, verified with `rotation cast spell 210152 on 'Murloc'`.

**What is left is a layer gap, not a data gap.** Every remaining codex step needs a gate
`bot_rotation_condition` cannot express: an **aura stack count** (Glacial Spike at 5 Icicles,
Ice Lance at 2 Fingers of Frost), a **timer** (Voltaic Blaze when Flame Shock has ≤6 s), or a
**proc provider** the bot has not learned (Slicing Winds, Drain Soul, Frostfire Bolt). The next
concrete step is therefore a `self_aura_stacks` column plus learning a spec's proc passives (the
patch-0042 trick that made Victory Rush work) - then those rows can be carried too. Two data
findings from the same pass: `232670` "Shadow Bolt" is the list's own `686` under a second id (a
duplicate, not a gap), and **neither the SBA list nor the codex Havoc entry names Demon's Bite**,
so a havoc bot is Fury-starved by data. The full review table is in
`tools/rotation-compiler/README.md`.

**A prerequisite bug found while verifying any of this (patch 0059).** A mounted player cannot
cast anything (`SPELL_FAILED_NOT_MOUNTED`, 88) and the travel mount executor never dismounted, so
the rotation, the quest-item use and the hearthstone were all refused for a mounted bot - 13 786
failed-cast lines and five pool bots killing by auto-attack. Three `Unit::Dismount()` calls took
the pool from ~0 to 31 casts in the first minute. Nothing in this item's data work could have
been observed before that.


### 5. Travel optimizer — ✅ complete 2026-09-26 (slices 1–8: patches 0043, 0051, 0057, 0058, 0060, 0063, **0070**, **0072**)

Every crossing mode the guides ask for is priced *and* executed, and the last two slices closed the
item: the **teleport spell** mode (0070 - a known spell or a carried item's on-use spell, priced per
bot, executed as a plan that accepts only a landing that really moved the bot) and **measured hop
times** (0072 - every flight and ride a bot takes is timed and averaged into
`characters.bot_travel_hop`, and the estimator prefers it for that exact hop: `53 s in the air
(measured)`).

The one thing that stayed unwired is Zygor's per-step `nohearth`: the token appears in the client
parser (`Parser.lua:2518-2520`) and in **zero** guide files (`grep nohearth` over the compiled data
and the addon's guide tree), so there is nothing to observe and it would be untestable code.

Investigated 2026-09-25. Zygor does *not* hardcode a mode: guide steps only say **where**
to go (`fly <name>`, `goto <name>`, and a per-step `nohearth` switch), and the addon's
**`LibRover`** router decides **how** to get there. Our compiler currently flattens all of
that into a plain `goto`, so a bot tries to *run* across zones (e.g. Elwynn's *Continue to
Stormwind*, quest 26394) instead of taking the flight.

What `Libs/LibRover-1.0` actually does (examined in the client addon):
* a **Dijkstra over a travel graph** (`NodeSetHeap`, `Node.lua`) whose nodes are
  waypoints, zone borders, taxi nodes, ships/zeppelins/trams (`data_transit.lua`),
  portals, inns (`data_inns.lua`, 1 095 lines), dungeon entrances and floor crossings —
  each *edge* has a cost in seconds;
* **modes**: `walk`, `fly` (own mount/dragonriding), `taxi`, `hearth`/`ghearth`/`dhearth`,
  `portal`, `teleport` (mage), `astralrecall`, `useitem` (whistle/teleport items), `tram`,
  ship/transit;
* **speed model** in yd/sec (source comment): run 7, ground mount 11.2, fast ground 14,
  fly 17.5, fast fly 28.7 — resolved **per zone** (`Lib.maxspeedinzone[map]`), so
  no-fly/indoor zones penalise `fly`;
* **fixed costs/penalties**: mount-up `COST_MOUNTUP = 2`, portal 10, mage teleport 20,
  item 30, ship 240, tram 300, cross-continent 20, `COST_FORCED`/`COST_FAILURE = 100000`; a
  **hearthstone is deliberately priced** (`hearthlink.cost = 55`, tuned so it does not beat
  a short taxi) and every instant mode adds its **remaining cooldown** to the cost, so a
  hearth on cooldown is simply not chosen;
* **taxi times are measured, not estimated**: `Libs/LibTaxi-1.0` records the real
  wall-clock duration of each taxi hop (`traveltime_dep` → arrival) and caches it per node
  pair (`Data-Retail/LibRoverCache_*.lua`), falling back to estimates otherwise;
* options feeding the decision: `travelprefertaxi` ("Prefer flight paths"), `travelusehs`,
  `traveluseitems`, `pathfinding_speed`.

Plan for the bots: add a `BotTravelMgr` with the same shape — enumerate the candidate
modes for (bot, destination), price each in seconds (walk: **mmaps path length /
`Player::GetSpeed`**; mount: same after summoning, if known and allowed; taxi:
`TaxiPathNode` chain length / taxi speed — TrinityCore already ships the taxi graph in
DB2, no compile needed; hearthstone: only if the item is off cooldown
(`Player::HasSpellCooldown(8690)`) and the target is near the bound inn, then cost = cast +
the walk from the inn), pick the cheapest and execute it (`ActivateTaxiPathTo` for the taxi
path, mount spell, `CastSpell(8690)`, or `MovePoint`). Compile from the addon only what the
server lacks: **transit edges** (ships/zeppelins/trams/portals with endpoints and
durations) and the **inn list** (hearthstone targets); `data_transit.lua`, `data_inns.lua`
and the learned cache are all plain tables, so the existing `tools/*-compiler` pattern
applies.

**Slice 1 shipped (patch 0043, 2026-09-25): `BotTravelMgr::EstimateTravelTime(bot, dest)` with
`walk` + `mount` + `hearth`, logged next to the guide's travel targets, estimation only.** It
returns one candidate mode per price — a state (`Ready` / `LevelTooLow` / `OnCooldown` /
`MissingItem` / `DifferentMap` / `DestinationFar`), a cost in seconds and the reason — and
executes nothing at all (no `ActivateTaxiPathTo`, no `CastSpell(8690)`, no mount, no move):

* **walk** = the **core's own mmaps path** (`PathGenerator`, the path the movement generators
  walk) over `Player::GetSpeed(MOVE_RUN)`; when no navmesh path can be built (the modern mmaps
  manager loads tiles per 8×8 grid, so a distant destination has no loaded tile) it falls back
  to the great-circle distance and *says* so in the reason and in the log — the same fallback
  the movement generator itself takes for that destination;
* **mount** = the same distance at ×1.6 run speed (Apprentice Riding's +60 %, the same pair
  LibRover prices: run 7 / ground mount 11.2 yd/s) plus LibRover's `COST_MOUNTUP = 2`;
  `MOUNT_MIN_LEVEL = 10` is the availability gate, since this slice summons nothing;
* **hearth** = `SpellInfo::CalcCastTime` (10 s) + Zygor's deliberate `hearthlink.cost = 55`
  (so a hearth does not beat a short taxi) + the walk from the homebind; the mode needs
  hearthstone **item 6948**, an off-cooldown spell **8690** (`SpellHistory`) and a destination
  at least 100 yd closer to the homebind than to the bot.

One hook in `BotQuestMgr` (`LogTravelEstimate`, at step entry next to `DiagEnterStep`, i.e.
where the `step N/M (goto) ...` and `guide point (...) is N yd away` lines are produced), gated
by `Bot.Travel.Estimates`, throttled like patch 0025: recomputed at most every 5 s (one or two
path queries) and logged once per step + destination + availability, never per price. The
compiled Zygor routes have **no** bare `goto` rows (the coordinate rides on the content step),
so in practice the guide point of `MoveToResolved` is what fires. Design, constants and the
live evidence are in AGENTS.md, *Travel time estimates*.

**Flight masters — are they part of the estimator/executor at all?** (requested 2026-09-25.)
Today they are **not**: no mode in `BotTravelMgr` touches a flight master, and the executor
slice only casts the hearthstone, so a bot that should take a taxi still walks (the guide's
`fly <name>` step compiles to a plain `goto`). The addon has the logic — check it before
designing the mode, because it is the reference for *how* a taxi is priced and chosen:

* **`Libs/LibRover-1.0`** — `taxi` is one of its modes with an edge cost in seconds, so a taxi
  node is a graph node like any waypoint; the per-zone speed table (`Lib.maxspeedinzone`) and
  `COST_MOUNTUP`/`COST_FORCED` show how a mode's cost is assembled.
* **`Libs/LibTaxi-1.0`** — the part worth having: it *measures* every hop's wall-clock duration
  (`traveltime_dep` → arrival, cached per node pair in `Data-Retail/LibRoverCache_*.lua`)
  instead of estimating it, and falls back to estimates for unmeasured pairs.
* **`data_transit.lua`** (ships/trams/zeppelins) is the same kind of edge data for the
  non-taxi transit modes.

**Answered (2026-09-25): everything the mode needs is server-side, and a bot keeps what it
learns.** Checked in the source and the live DB:

* **The graph is in DB2** — `sTaxiNodesStore` (node → map + position + name),
  `sTaxiPathStore` (path → from/to node) and `sTaxiPathNodeStore` (`PathID`, `NodeIndex`,
  map + position, and a per-node `Delay` plus `ArrivalEventID`/`DepartureEventID`). No addon
  compile: the same edges `LibRover` uses are already loaded, *including* the taxi's own delay
  data, so a price can be the summed segment lengths over the taxi speed plus Σ `Delay` - and
  `LibTaxi`'s measured per-hop cache is only a refinement on top.
* **The player side exists too** — `Player::m_taxi` (`PlayerTaxi`): `InitTaxiNodesForLevel(race,
  class, level)` is called at login (`Player.h:1293`) and seeds the racial defaults,
  `SetTaximaskNode(node)` learns a node (that is what the flight-master handler does,
  `TaxiHandler.cpp:137/155`), `SetPath(nodes, ...)` validates a multi-hop list and
  `Player::ActivateTaxiPathTo(nodes | pathId, npc, spellId, mountDisplay, speed, ...)` flies it.
* **Known nodes persist** — the mask is a `characters.taximask` column (840 chars live,
  `Player.cpp:18588` loads it at login *before* `InitTaxiNodesForLevel`), so a bot that learns a
  flight point keeps it across logins; only a *brand new* bot starts with its racial nodes.
  `characters.taxi_path` (the last path) is 0 for every bot today: no bot has ever flown.
* **What a bot still needs** — (a) walking to the flight master at the source node (the guide's
  `fly <name>` step names a node, whose world position comes from `sTaxiNodesStore`; the guide's
  `fly` currently compiles to a plain `goto`, so the compiler must carry the flag/mode), (b)
  learning the destination node without a client gossip (`m_taxi.SetTaximaskNode` directly,
  the same trick the framework uses for quest accept and loot), and (c) feeding the landing
  node into the collector's walk to the guide point. Then the mode and its executor step.

So the mode is a *compiler + estimator + executor* slice, not a research item; the addon files
to keep reading are `Libs/LibRover-1.0` (edge costs, `maxspeedinzone`) and `Libs/LibTaxi-1.0`
(measured hops).

**Slice 2 shipped (patch 0051, 2026-09-25): the executor, for the mode that needs an action.**
`BotTravelMgr::TryStartTravel` + `Bot.Travel.Enabled` cast the hearthstone when it beats the
walk by >60 s and every estimate gate passes, from the step-entry hook next to the estimator.
Getting the cast to land took three live-found fixes — the readiness gate had to become the
core's own charge-aware `SpellHistory::IsReady` (this client's hearthstone has 2 charges,
`ChargeCategoryId 2309`, 25 min recharge each), the bot has to stand still before the cast (a
Movement-interrupt cast begun mid-walk spends the charge and teleports nobody), and `BotQuestMgr`
must hold its own movement while a cast is in flight (the step's action cancelled it in the same
tick). Verified live: `hearth 225 s beats walk 743 s` → homebind, one charge spent, then
`recharging`. Details in AGENTS.md, *Travel time estimates* (slice 2).

**Slice 3 + 4 shipped (patches 0057/0058, 2026-09-25): the taxi and the mount execute.** See
`AGENTS.md`, *Travel executor: the taxi, the mount and the `|noway` hop*. In short: the compiler
carries Zygor's `|noway` marker (`bot_guide_step.no_walk`, 683 steps) and such a hop must not be
walked at all - its travel target is the *next* step's coordinate; `BotTravelMgr::PickTravelMode`
picks the cheapest ready actionable mode (taxi 30 s / hearth 60 s margins, or any ready mode for a
`|noway` hop) and the controller drives the taxi as a **plan** (walk to the flight master →
`BoardTaxi` learns the route's nodes and flies the core's own
`Player::ActivateTaxiPathTo(nodes, nullptr, 0)` → hold while `m_taxi` is not empty → advance),
priced over `TaxiPathGraph`'s Dijkstra at `PLAYER_FLIGHT_SPEED` (32 yd/s) plus the node `Delay`s
and the fare; the mount is summoned by the bot itself (`TryStartMount`, with the riding tier and
the mount *resolved by asking the core* what it can summon) and an already-mounted bot is priced
at the speed it really has. The **far teleport** also had to be completed for this
(`BotMgr::AcknowledgeTeleport` → `WorldSession::HandleMoveWorldportAck`), because a socket-less
session parks in `WaitingForSuspendTokenResponse` forever. Verified live: `travelling by taxi: 65 s
vs walk 137 s (node 2 -> 582 …)` → `boarded the taxi` → `landed from the taxi (node 582)`, and a
bot 626 yd from any node records the new `no_travel_mode` ledger key instead.

**Slice 5 shipped (patch 0060, 2026-09-25): the portal and transit modes, and travel to a guide on
another continent.** Design, code and evidence are in AGENTS.md, *Travel executor: the portal, the
transit and cross-map route travel*; the short version:

* **the data is the server's**: portals from `gameobject` x `gameobject_template` (type 22) x
  `spell_target_position`, kept only where the spell really teleports and neither map is
  instanceable (44 edges live); transit from `transports` plus the core's own `TransportTemplate`
  - the `TAXI_PATH_NODE_FLAG_STOP` nodes are the docks, and their scheduled arrival/departure comes
  out of the `TransportPathLeg::Segments` the core computed (23 routes / 60 docks live). Nothing is
  compiled from the addon, so `data_transit.lua` was not needed;
* **the prices**: portal = walk to it + 10 s + walk from the landing; transit = walk to the pier +
  the wait (the live transport's own cycle timer against that dock's scheduled arrival) + the ride
  (the scheduled arrival difference) + the walk from the landing pier, and a destination on another
  map drops the pier bounds and prices its walk horizontally;
* **the plans**: `UpdatePortalPlan` (walk to the live spawn, use it, wait out the cast and the
  framework-acknowledged teleport, verify the *destination*) and `UpdateTransitPlan` (walk to the
  pier, wait, board, ride, step off), both ending in one `FinishTravelPlan`;
* **cross-map route travel**: `GetNextRouteRaw` + `CanTravelTo` + `State::RouteTravelActive` let a
  bot adopt the guide the chain actually names and travel to its first coordinate - on resume too -
  and give up (with a `no_travel_mode` ledger row) when two trips in a row do not land. This is
  item 33's root: the wide-band limit is what made a bot resume the earliest *on-map* guide;
* **a latent bug fixed on the way**: `MapId == 0` used to mean both "the Eastern Kingdoms" and
  "unresolved", so every EK guide was unreachable. `BotGuideRoute::MAP_UNKNOWN` is the sentinel now
  and the resolved-guide-map count went 533 → 569.

**Still open (the rest of this item).** The two gaps this item named are closed (patch 0063):

* **a portal that lands a bot — done.** The earlier "accepts the cast and never moves the bot" was
  the *probe*, not the portal: the portal's spell has a cast time and ends in a far teleport, and the
  plan's phase 2 is what waits it out. Driven by the plan, `Bruce` (Stormwind portal room,
  Thaldraszus cursor) walked 0 yd to `Portal to Valdrakken` (entry 620458, spell 393590), stepped in
  and **landed on map 2444** (`took the portal ... and landed on map 2444 at (248, -1065)`), then
  continued the route there. The Hellfire portal's `SPELL_FAILED_PREVENTED_BY_MECHANIC` (172) and the
  correctly-excluded phased portals are dataset quirks, not mode defects.
* **the cross-map taxi — done.** It was *disabled*, not broken: the estimate refused any off-map
  destination and the route travel acted only on portal/transit. Now the price covers an off-map hop
  (source node on the bot's map, destination node on the destination's map, a map-changing leg at
  `TAXI_MAP_CHANGE_SECONDS`, the landing walk marked `approx`), the route travel acts on a picked
  taxi, and `BotMgr::ContinueTaxiAtMapBoundary` performs the map-boundary step a client triggers with
  `CMSG_MOVE_SPLINE_DONE`. `Varien` flew Goldshire → Auberdine: 11 hops, 965 s of air, fare 80 182
  copper (the core's own per-hop cost — truthfully steep for a level-7 bot), and
  `taxi flight reached the map boundary; continuing onto map 1 at node 7 of path 2301` →
  `arrived on map 1 for guide '...Darkshore (5-70)'`.

Also open: **teleport items / mage teleports** (`useitem`: an item or a known `Teleport:` spell the
bot could cast), the **Zygor per-step `nohearth`** switch, **measuring hop times instead of
estimating them** (LibTaxi's own approach: record each flight's wall-clock duration per node pair),
and scripted rides / vehicles (`Enter the Deadmines`, Mathel's Flying Machine). Until those land,
such a hop is what the ledger's `no_travel_mode` rows are for.

**A cross-map mode has one prerequisite the near-teleport work exposed (patch 0053).** A *near*
teleport needs the client's `CMSG_MOVE_TELEPORT_ACK`, which a bot never sends; patch 0053 fixes
that with a synthetic ack (`BotMgr::AcknowledgeTeleport`) and that is why `.bots teleport`
within a map works. A **far** (cross-map) teleport runs through two more client responses -
`TeleportState::WaitingForSuspendTokenResponse` → `WaitingForWorldPortAck` (`Player.cpp:1455`,
`MovementHandler.cpp:181/407`) - so a taxi landing, a portal, a cross-continent hearthstone and
a cross-map `.bots teleport` all need those two synthetic responses as well. Build them with the
mode that first needs one (the taxi), and verify the bot really lands on the new map rather than
only that the cast/log line happened.

### 6. Objective types with no handler — ✅ closed 2026-09-26 (GAMEOBJECT + TALKTO shipped as 0046–0048, CRITERIA_TREE is core-credited by design (0055), `PROGRESS_BAR` needed no bot-side work beyond a read, fixed in 0067)

The ITEM objective path was done first (item 18); the gameobject and talk halves followed on
2026-09-25 (see item 31). What is left of the table:

|objective type|guide steps|quests|state|
|---|---|---|---|
|`GAMEOBJECT`|3 078|816|✅ handled (patch 0047) — the objective's gameobject is walked to and used; a refused credit is attempted once per step (0048)|
|`TALKTO`|630|185|✅ handled (patch 0047) — `Player::TalkedToCreature` from the talk/objective step|
|`CRITERIA_TREE`|1 059|428|🔶 no bot-side handler is needed — the **core credits it**: the criteria behind the tree are evaluated by `CriteriaHandler` (the bot's own kills/loot/talk/explore advance them) and `QuestObjectiveCriteriaMgr::CompletedObjective` then calls `Player::KillCreditCriteriaTreeObjective` (`QuestObjectiveCriteriaMgr.cpp:212` → `Player.cpp:16702`). What can still stall is an individual criterion, which is what the ledger row is for; a premature bot-side credit would fake progress and is deliberately absent (patch 0055 corrects the ledger wording, which claimed "no handler")|
|`PROGRESS_BAR`|668|242|✅ **no bot-side credit exists to write** — `Player::IsQuestObjectiveProgressBarComplete` (`Player.cpp:17288`) sums `GetQuestSlotObjectiveData(child) * child.ProgressBarWeight` over the objectives flagged `QUEST_OBJECTIVE_FLAG_PART_OF_PROGRESS_BAR` and `CanCompleteQuest` consults it, so the bar fills inside the ordinary child-credit transaction; `QuestDef.h` stores no slot data for the bar itself (`StorageIndex = -1`), so reading it through `GetQuestObjectiveData` returned 0 **and logged a core error**. Patch 0067 skips the bar in `GetQuestObjectiveTotal`/`DescribeUnhandledObjectives` and reports an incomplete one through the core's derived answer; a hand-written credit would fake progress (patch 0055's rule). No `PROGRESS_BAR` ledger rows have ever been recorded|

`AREA_TRIGGER_ENTER`/`EXIT` (19/20) are credited by *area trigger entities*
(`AreaTrigger.cpp` → `UpdateQuestObjectiveProgress`), which is server-side and needs no
client packet — untested here. `AREATRIGGER` exploration quests are credited at the guide
point (patch 0031). The item is closed: the last open row was a *read*, not a credit (0067). Nothing
in this section is still open; the ledger's remaining objective reasons are `objective_no_credit`
(a creditable objective that earned nothing - a *data* defect, see items 45-46) and
`target_phased`/`no_travel_mode` (handled). The ITEM path
got. The `bot_problematic_quests`
ledger (item 7 → 25) records the steps that still fail for this reason as
`objective_unhandled` rows, with the objective type and id in `detail`, so the work list
fills up as the bots hit them.

## Handoff update (2026-09-25, session 3)

**Series: 59 patches** (`0059-Bots-dismount-before-a-cast-a-mounted-player-casts-n.patch`);
`trinitycore/` is back on `master` (the `bots` dev branch carries the commits);
`apply-patches.sh --check` OK; `import-rotations.sh --check` → `bot_rotation rows: 549`,
`bot_rotation_condition rows: 100` (77 of them the generated utility layer). The five-bot pool
is up (`Trailbot`, `Furybot`, `Levelbot`, `Everard`, `Hadrian`), `RestartCount = 0`.

* **Item 42 was removed** from this roadmap on the user's instruction (2026-09-25); its
  investigation (`.gps` is `Console::No` and shift-link based, `.bots position` is the
  name-based answer for a bot) is in this file's history and in `AGENTS.md`'s *Verification
  practice*.
* **Item 2's situation half landed** — see the item: the codex's per-situation lists turned six
  "AoE step cast on one target" defects into `min_targets` gates (verified A/B on a frost mage)
  and carried havoc's demon-form steps (verified in a Meta window). Both are in
  `local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql` +
  `CLASSDEX_EXTRA_STEPS`; the reader bugs and the review table are in
  `tools/rotation-compiler/README.md`. **Next for the item:** `self_aura_stacks` (an aura stack
  count) + learning a spec's proc passives, which is what the remaining codex steps need.
* **Patch 0059 came out of that verification: a mounted bot casts nothing.** The rotation, the
  quest-item use and the hearthstone were all refused with `SPELL_FAILED_NOT_MOUNTED` while the
  bot rode (13 786 failed-cast lines live) — it had been masking every rotation observation.
  Three `Unit::Dismount()` calls; the pool went from ~0 to 31 casts in the first minute.
* **The ledger re-read (2026-09-25, the ranking's tie-breaker) is not the improvement item 37
  predicted**: 261 rows / 241 open, and the largest bucket is still `prereq_missing`
  (**161 defects / 608 hits**, 0 fixed) while `no_starter` fell to 55 / 91 and `no_ender` to
  3 / 23. The gameobject fix landed and the *chain head* is still blocked somewhere else, so the
  next triage step is to rank those 161 rows by the prerequisite quest they name and check the
  head's starter kind (the residual 37 case: a `GOOBER`/`CHEST`/`GENERIC` source the core
  refuses to a player, 77 of the 840 GO-only starters) rather than to keep fixing quests one by
  one. `no_drop_source` (5 / 315, 4 fixed) and `not_takeable` (21 / 264) are the next two.
* **Test state left behind:** the havoc test bot `Havoctest` (guid 20, level 20) is parked;
  `Bot.AutoLogin.Max` is back to 5. See `AGENTS.md`'s *Test bots left in the roster*.


## Handoff update (2026-09-25, session 4)

**Series: 61 patches** (`0061-Bots-dismount-before-an-attack-a-mounted-player-cann.patch`);
`trinitycore/` is back on `master`; `apply-patches.sh --check` OK; the local image was rebuilt from
the series.

* **A mounted bot attacks nothing (patch 0061)** — the other half of patch 0059. `Unit::Attack`
  refuses a mounted player before it looks at the victim, so a mounted bot never entered combat:
  `Everard` logged `attacking 'Chasm Slime'` **2 196** times for quest 26347 with `objective total
  0` and the rotation reported `idle: out of combat (every step requires it)`. `Unit::Dismount()`
  now precedes `Attack` in `BotQuestMgr::EngageObjectiveCreature` (the `kill` step *and* the item
  hunt) and in the rotation's self-defence attack. Verified live: the mage dismounted, fought,
  killed, looted and **finished quest 26347** (`objective total 1 → 3 → 4` → step 220 turn-in).
  Worth recording: the mount **survives a relog** (it is a persisted aura — `character_aura` holds
  spell 458), which is what made a "log it out and back in" experiment look like a dismount when it
  was not; the mount-executor reference for this work is also mod-playerbots' `CheckMountStateAction`
  (dismount by distance to the target, mount only out of combat), which is the same shape.
* **The same step had a second, independent blocker: a full bag.** `Everard`'s and `Furybot`'s bags
  were 100 % full (16/16 backpack slots *plus* both equipped bags) of items the sell policy keeps
  (`Bot.AutoSell.MaxQuality = 1`, and only under bag pressure), and they are exactly the two bots
  holding the ledger's `objective_no_credit` hits (26347: mage 37 / warrior 27; 26209: warrior 30).
  A quest item still needs a free slot, so those bots could not loot *any* ITEM objective:
  `left loot item 58204 (1x) in the container: no free inventory slot`. Measured stopgap:
  `Bot.AutoSell.MaxQuality = 3` in the live config freed 26 items for 3 622 copper and the very next
  kill looted → `objective total 1`; the live config keeps `3` until **item 43** lands (the sell
  decision should be the gear advisor's verdict, not a quality ceiling). The loot-failure line now
  names its `InventoryResult` instead of claiming "no room" for every result, and the server's own
  oracle agrees the template exists (`.lookup item id 58204` → `58204 - Chasm Ooze`), so the
  refusal was space, not a missing item.
* **Also observed, not investigated: a turn-in of that quest is rejected with
  `choose-reward rejected, CanRewardQuest=true`** (`Trailbot` and `Furybot` at step 220 of quest
  26347 on the shipped image): the quest is complete and rewardable, yet the synthetic
  `CMSG_QUEST_GIVER_CHOOSE_REWARD` path (patch 0054's `SendQuestReward` / reward pick) does not
  land, so both bots sit on that step forever. No ledger reason key covers a bot-side packet
  failure; it needs its own look.
* **Test state:** `Bot.AutoSell.MaxQuality = 3` (live config only — the patched dist default stays
  `1`; **superseded by session 5 below, which reverted it to `1` when item 43 landed**); `Everard`
  is on quest 26347's turn-in step; `Bot.AutoLogin.Min/Max = 5/5`; the parked test
  bots are unchanged; `RestartCount = 0` for worldserver/bnetserver/db.


## Handoff update (2026-09-25, session 5)

**Series: 62 patches** (`0062-Bots-sell-what-the-gear-advisor-does-not-wear-roadma.patch`);
`trinitycore/` is back on `master` and the series applies cleanly; the image was rebuilt from the
series; the live config's stopgap `Bot.AutoSell.MaxQuality = 3` was reverted to `1` and the new
`Bot.AutoSell.Interval = 60` is set (the dist file documents both).

* **Item 43 shipped** — the sell decision is the gear advisor's verdict now, not a quality ceiling:
  an item is kept when `BotGearMgr::Evaluate` calls it an upgrade or a **`FutureUpgrade`** (a new
  `BotGearVerdict` flag, set by the ruleset's type-level gate *and* by `CanUseItem`'s
  `EQUIP_ERR_CANT_EQUIP_LEVEL_I`, so a looted item the bot cannot wear *yet* is not vendored before
  it can grow into it); everything else carried is sold for its vendor price, both under bag
  pressure (the loot path) and on the `Bot.AutoSell.Interval` sweep after the gear pass.
  Quest/key/protected/heirloom items, containers and zero-price items are never sold and worn
  equipment is not scanned. Verified live: `Trailbot` 11 / `Furybot` 20 / `Levelbot` 15 / `Hadrian`
  16 / `Everard` 2 items sold, carried items 12–16 → **1–4**, worn gear identical, both
  `Quest`-class maps and both bags kept, Hearthstone and water kept (vendor price 0) while the two
  scrolls went. Design + evidence: `ROADMAP-done.md` item 43, `AGENTS.md` *Selling what the advisor
  does not wear*.
* **The bag sink is gone**, so the ITEM-objective path can no longer stall on a full bag: quest
  26347 (the Chasm Slime objective of patch 0061) completed with the earlier stopgap and the pool
  now carries 1–4 items each.
* **Next quest-side defect, found while verifying this**: a bot on quest 26209 logs `waiting to use
  the quest item on the remaining objective (objective total 0)` **with** the quest item (`58362`)
  in its bags — that objective's credit path is the next thing to look at, and its ledger row
  (`objective_no_credit`, 33 hits, class 1) is the work-list entry.
* **For the next investigator:** the throwaway `.bots gear <bot> 999` item dump was removed again,
  so there is still no console way to print an item's quality/type — `.lookup item id <id>` gives
  the *name* only, and `ItemSparse.db2` (where `ItemTemplate::Quality` comes from) is the one DB2
  table the repo's reader cannot decode. Re-adding the dump is ~20 lines in `cs_bots.cpp`'s
  `.bots gear` handler: print `proto->GetQuality()/GetClass()/GetSubClass()/GetInventoryType()` for
  `ForEachItem(ItemSearchLocation::Inventory)` plus the equipment (`EQUIPMENT_SLOT_START..END`) and
  container (`INVENTORY_SLOT_BAG_START..REAGENT_BAG_SLOT_END`) slots.


## Handoff update (2026-09-25, session 6)

**Series: 63 patches** (`0063-Bots-the-cross-map-taxi-the-map-change-a-client-trig.patch`);
`trinitycore/` is back on `master` and the series applies cleanly; the image was rebuilt from the
series; the live config's test-only `Bot.AutoLogin.Max = 20` is back to `5` and the test bots are
parked.

* **Item 5's two named gaps are closed** (the item carries the detail):
  * **the portal lands a bot** — the earlier "accepts the cast and never moves the bot" was the
    *manual probe*, not the portal: the spell has a cast time and ends in a far teleport, which the
    plan's phase 2 waits out. Driven by the plan, a bot in the Stormwind portal room took `Portal to
    Valdrakken` (entry 620458, spell 393590) and **landed on map 2444 at (248, -1065)**, then
    continued the route there.
  * **the cross-map taxi flies** — the mode was *disabled*, not broken (the estimate refused off-map
    destinations; the route travel acted only on portal/transit). Now: off-map pricing (a
    map-changing leg at `TAXI_MAP_CHANGE_SECONDS`, the landing walk marked `approx`), the route-travel
    taxi branch, and `BotMgr::ContinueTaxiAtMapBoundary` doing the map-boundary work of
    `CMSG_MOVE_SPLINE_DONE`. Verified: `Varien` Goldshire → Auberdine (11 hops, 965 s of air, fare
    80 182 copper) → `taxi flight reached the map boundary; continuing onto map 1 at node 7 of path
    2301` → `arrived on map 1 for guide '...Darkshore (5-70)'`.
* **Cost of a crossing, measured**: the fare is the core's own `TaxiPath.Cost` — 80 182 copper for
  Stormwind → Auberdine — so a levelling bot takes the boat; the taxi is a rich bot's mode.
* **Trap for the next travel verification**: a bot logged out *mid-flight* comes back flying
  (`characters.taxi_path` restored, the rest of the route rebuilt) and the taxi plan *waits* for that
  flight — clear `characters.taxi_path` first or the run watches someone else's flight (which cost
  half an hour here before the reset).
* **What is left in item 5**: teleport items / mage `Teleport:` spells, Zygor's per-step `nohearth`,
  measured (LibTaxi-style) hop times, scripted rides / vehicles.
* **Test state**: `Bruce` (parked, moved to the Stormwind portal room on map 0) and `Varien` (parked
  on map 1 with the Darkshore cursor; its money was raised to 200 000 for the fare test and is back
  to 4 200) — both `enabled = 0`, so the documented five-bot pool is unchanged.



## Handoff update (2026-09-25, session 7)

**Series: 64 patches** (`0064-Bots-every-compiled-guide-is-a-selectable-route-band.patch`);
`trinitycore/` is back on `master` and the series applies cleanly; the image was rebuilt from the
series; the live config's test-only `Bot.AutoLogin.Max = 8` is back to `5`.

* **The guide-coverage check answered "is nearly all of Zygor compiled and usable?" with *no /
  nearly***: the *data* is nearly complete (645 guides / 147 862 steps, 17 950 of 17 951 referenced
  quests present in `quest_template`, 569 guides map-resolved from 426 zones, all eight step actions
  handled), while the *usable routes* were **57 of 645** — `bot_guide_map` held only the 13
  hand-authored race starter guides and everything else had to be found through Zygor's sparse
  `next=` metadata (107 links). Patch 0064 derives the selection rows from the guides' own
  band/faction data (the band data was already compiled and unused) and keeps the candidates light,
  so **292–313 guides are selectable per level band** — design, numbers and the recorded limitation
  in `ROADMAP-done.md` item 44 and `AGENTS.md` *Guide selection: every compiled guide is a
  candidate*.
* **Nothing else in the guide layer changed**: the persisted cursor still wins over selection, the
  `next=` chain still drives progression for a bot that has one, and the pool's five bots resumed
  their cursors unchanged through the session.
* **Test state**: `Bruce` (parked; moved to Goldshire on map 0 for the selection test), `Halian`
  (parked, level 1) and `Havoctest` (parked on map 1, level 20) — all `enabled = 0`; their cursors
  were cleared for the test and now carry whatever the test selected.
* **Next**: the open items are unchanged (item 2's stack/proc gates, item 5's teleport items /
  `nohearth` / measured hop times, item 6's `PROGRESS_BAR`), plus the two quest-side defects from the
  session-6 handoff (quest 26209's item-use objective and quest 26347's rejected choose-reward).

### 45. Creature levels do not scale with a Chromie Time timeline (new 2026-09-26)

Found while verifying item 12 (patch 0065/0066). The timeline scales **quests** (`Player::GetQuestLevel`
evaluates the quest's content tuning with the player's `CtrOptions` flags, which is why quest 47
reports level 60 / 8150 XP in the Dragon Isles timeline and level 30 / 410 XP without it at bot level
60) and the world *conditions* (the shipped terrain swaps flip, and `PlayerConditions` gated on
`ModifierTree 300/301/304` start matching) — but **creature levels are per spawn**:
`Creature::ApplyLevelScaling()` picks the tuning from the creature difficulty, the map difficulty and
the area table and calls `GetContentTuningData(contentTuningId, {})` with an *empty* flag list, so
nothing about the player's timeline enters. A level-16 bot therefore fights level-5 kobolds while its
own quests are level 16.

Consequences and options:

* a bot keeps *progressing* (quests scale, XP scales, rewards scale) — this is not a blocker for
  questing, only for "the world feels level-appropriate";
* **option A** — a per-player creature level: retail's model. Either a viewer-dependent level/stat
  projection (large: every `GetLevel()`/stat read for a creature would need a viewer, and the update
  fields are shared) or a per-player *phase* the spawn is mirrored into (a per-timeline copy of the
  world's spawns is not in this TDB);
* **option B** — a bot-side policy: keep a bot inside the spawns' own level band (i.e. pick guides
  whose content is near the bot's level rather than trusting the timeline to make old content useful),
  which the guide-band selection (patch 0064) already half does;
* **option C** — accept it: the timeline is used for quest/XP scaling only.

The evidence is in the log lines patch 0066 added (`attacking '<mob>' (entry E, level M, bot level B)`).
**Needs the user's decision on A vs B vs C before implementation.**

## Handoff update (2026-09-26, session 8)

**Series: 65 patches** (`0065-Bots-Chromie-Time-Timewalking-Campaigns-server-suppo.patch`, applied by
the image build; `apply-patches.sh --check` OK); `trinitycore/` is on the `bots` dev branch with the
commit (`433fa05169`) published, and the local image is rebuilt from it (the C++ is in the image; the
world data is bind-mounted and re-applied by the updater). The five-bot pool is up
(`RestartCount = 0`) and item 12 — **Chromie Time** — **shipped**: the design, the evidence and the
gaps are in `ROADMAP-done.md` item 12 and `AGENTS.md` *Chromie Time (Timewalking Campaigns)*.

* **What landed**: the UIChromieTimeExpansionInfo DB2 store (client data + the two hotfix tables),
  `Player::SetChromieTime` + the level band (entry 10..69, hard exit at 81 with the return to the
  capital), `characters.chromieTimeExpansionId` with its save/load, `CONDITION_CHROMIE_TIME` (61),
  the LFG timeline mask, `SPELL_EFFECT_SET_CHROMIE_TIME`, the CMSG select handler + gossip-40 shell +
  the `npc_chromie_timewalking` deselect script, `.chromietime [list|off|<era|id>]` (RBAC 1012) and
  **`.bots chromietime <botname> [<era|record id>|off]`** (RBAC 1013) — the path a bot uses, since
  bots never receive packets.
* **Verified live**: the state round-trips through the character row (`field=5 mask=0x9 flags0=1`
  before and after a relog), the shipped world condition rows flip with it (terrain swap 1190
  "applies: yes" → "no" in the Cataclysm timeline), and `.character level <bot> 81` clears it.
* **Known gaps (both recorded in `ROADMAP-done.md` item 12)**: the LFG random pool is empty for
  *everyone* in this dataset (67 `LFG_TYPE_RANDOM` records, 0 with a map difficulty, so
  `LoadLFGDungeons` drops them all), so the mask filter is wired but unobservable; and the client's
  own rendering (the timeline list opening, the CTR packet being accepted) can only be seen with a
  game client — the option → client-UI ids themselves come from this client's `GossipNPCOption.db2`
  (records 32282/31216 for options 51901/51902).
* **Test state**: `Levelbot` was levelled to 80/81 and back to 16 and left with the timeline off;
  `Hadrian` had a timeline set and cleared. Every bot's `chromieTimeExpansionId` is 0 and the 5-bot
  pool is intact. **Chromie Time is a `Player` state, so players and bots share it** — a human picks
  a timeline from Chromie's gossip menu (option 51901/51902 → the client's own timeline UI, then
  CMSG_CHROMIE_TIME_SELECT_EXPANSION), a bot gets it from `.bots chromietime` (or its row); nothing
  auto-selects one for either side, and both are bound by the same entry band 10..69 and the level-81
  hard exit.
* **Next**: unchanged open items (item 2's stack/proc gates, item 5's remaining crossing modes, item
  6's `PROGRESS_BAR`), and — now that the state exists — a *bot policy* decision: whether the pool
  should enter a timeline on its own (nothing sets one automatically today).

### 46. Quest 26209 ("The Murder of Furlbrow") cannot be credited by anything in this data (new 2026-09-26)

Found while triaging the fleet's stall (three bots looping on it for hours). Its four objectives are
`QUEST_OBJECTIVE_MONSTER` rows whose `ObjectID`s are **info creatures that have no spawn at all**:

```
world.quest_objectives:  26209 type 0 -> 42414 "Furlbrow Murder Info 001" ... 42417 "... 004"
world.creature:          SELECT ... WHERE id BETWEEN 42414 AND 42417  ->  0 rows
item 841 "Furlbrow's Pocket Watch": class 12 (quest), maxcount 1, and **no item effect rows at all**
```

So there is nothing to kill (no spawn), no gameobject to click, and the item the quest is named after
has no on-use spell - retail spawns the clue through that item's cast, and this dataset lost it. The
controller's own answer today is the ledger (`objective_no_credit`) plus, since patch 0067, giving up
on the quest for the route instead of grinding it.

**Needs the user's call:**
* **(a)** add the four clue spawns to `local_sql_fixes/world/` (the guide's own hint for all four is
  one Westfall point, `(59, 18.2)` - the real clue positions are not in this data, so the coordinates
  would be invented);
* **(b)** leave it to the ledger (current behaviour: one row, the route moves on);
* **(c)** look for the missing `ItemEffect` row for 841 in a client build / the fork's data (the fork
  has neither).

### 47. Every created character carries weekly auto-push quest 55660 "Time Trials", completed, with no ender (new 2026-09-26)

Observed on characters created *today* (`Jayson`, `Jeremiah`, level 2, `createMode = 0`): each has
quest 55660 in `character_queststatus` with `status = 1` (COMPLETE) and `endTime = 0`, and 30
characters in total carry it. The quest's flags are `0x02088000` =
`QUEST_FLAGS_WEEKLY | QUEST_FLAGS_AUTO_ACCEPT | QUEST_FLAGS_PLAYER_CAST_COMPLETE`, and
`Player::ModifierTreeSatisfied`'s sibling path `ObjectMgr::_questTemplatesAutoPush` +
`Player.cpp:18923` pushes every `QUEST_FLAGS_EX_AUTO_PUSH` quest to a player at login - so the core
hands it out (by design) and the `PLAYER_CAST_COMPLETE` flag completes it as soon as the character
casts anything. It has **no `creature_questender` and no `gameobject_questender`** in this world DB,
so it can never be turned in and sits COMPLETE forever.

It is harmless noise today (no guide step references it, so no route rewinds into it), but it is a
data gap and it obscures "a COMPLETE quest the bot never turned in" triage. Options: wire an ender
(whichever NPC is right for 12.x - not unmined here), or filter auto-push quests out of that triage.

### 48. `quest_declined`: a structural decline is not a defect but was retried step by step (new 2026-09-26)

`not_takeable` was the second-largest bucket (28 defects / 852 hits) and the scout's read of the log
showed the majority of it is a quest the core refuses while *every inspected gate passes* -
"no inspected gate failed (exclusive group, cooldown or dependent quest)". Those are correct declines
(a mutually exclusive branch already rewarded, a weekly on cooldown, a dependent quest), not broken
data, so patch 0067 classifies them as `TakeQuestFailure::Structural`: one ledger row under the new
reason key `quest_declined`, one log line, and the quest is skipped as a unit (`AdvancePastQuest`)
instead of being re-attempted step by step.

### 50. A declined quest leaves its whole successor chain re-attempting (new 2026-09-26, fixed)

Found by the monitoring pass right after item 48's classification landed: quest **26215** is declined
(a mutually exclusive group), and behind it sat seven successors - 26228/26229/26230 <- 26215,
26232 <- 26228, 26236 <- 26232, 26237/26241 <- 26236 - each re-attempting its accept step on every
route pass (~52 ledger hits each, 8 quests). The cascade is now explicit: an accept that fails on a
prerequisite records the `prereq_missing` row and, when that prerequisite is a quest this route
already gave up on (declined or abandoned), adds the successor to `State::GivenUpQuests` and skips its
steps as a unit. The set is route-scoped, so a fixed dataset is tried again on a fresh route.

### 49. The LFG random-dungeon pool is empty dataset-wide (new 2026-09-26)

Found while verifying Chromie Time's LFG mask (item 12): `LFGDungeons.db2` holds **67**
`LFG_TYPE_RANDOM` records and **0** of them have a map difficulty, and `LFGMgr::LoadLFGDungeons` drops
every record without one (`if (!sDB2Manager.GetMapDifficultyData(dungeon->MapID, Difficulty(dungeon->DifficultyID))) continue;`).
The random pool is therefore empty for every level and every timeline, which makes the whole finder
(the timeline mask, `GetRandomAndSeasonalDungeons`, the lock-status filter) inert. Fixing it needs
map/difficulty data for the random categories (a `MapDifficulty` row per category, or a data-side
copy of the categories' tuning), which is a data project of its own.

## Handoff update (2026-09-26, session 9) — extended (patches 0067-0070 + data)

**Series: 66 patches** (`0066-Bots-enter-Chromie-Time-automatically-and-log-th.patch` on top of the
0065 port); the image is rebuilt from it. **The pool now runs `Bot.AutoLogin.Min = 20` /
`Max = 40`** at the user's instruction (25 rostered, 20 enabled, 20 online at the time of writing),
and every bot enters the **Dragon Isles** timeline (16) automatically on reaching level 10
(`Bot.ChromieTime.Expansion = "df"`).

* **Chromie Time is shipped and measured** (items 12 + 45): quests scale 30 → 60 and 410 → 8150 XP at
  bot level 60 between no timeline and `df`; creatures do not scale (item 45, needs a decision).
* **The pool is stalling on a known quest defect** (quest 26209's item-use objective — the `use` step
  reports `objective total 0` and the turn-in rewind loops), which is the top workstream: fixing it is
  what turns the fleet's leveling from "some bots progress" into "the route advances". The triage
  ledger is the work list (`characters.bot_problematic_quests`).
* **The controller stopped grinding on quests the server cannot run (patch 0067)** - the fleet had
  three bots looping on quest 26209 for hours (its objectives are spawn-less, item 46): a rewind that
  finds no objective progress across 3 round trips now gives the quest up for the route, the step
  watchdog does the same, the step dispatcher refuses a quest in that set, and a *declined* quest
  (new `quest_declined` reason, item 48) skips its steps instead of being re-attempted. The same
  patch makes a quest item have to be *this quest's* item (all vanilla quest items look alike) and
  stops reading a `PROGRESS_BAR` objective as if it were trackable (item 6's last slice). Live effect:
  `Bot 'X' giving up on quest 26569 after 3 rewind(s) with no objective progress` /
  `Bot 'X' declining quest 26215 (...)` / `Bot 'X' skipping quest 26228 as well: its prerequisite
  26215 was given up on for this route`, and the log's dominant activity turned into
  `step 30 (collect) quest 47: hunting 'Kobold Miner'` - the fleet quests again.
* **Parallel work**: the four read-only design investigations finished (item 2's stack/proc gates,
  item 5's travel residual, item 6's `PROGRESS_BAR` - now implemented, and the quest-defect triage);
  their findings are items 45-49 and the designs the next patches follow.

### Session 9, second half: what the monitoring pass turned into

**Series: 72 patches** (`0067` through `0072`); the world-data fixes are a local SQL file, and the
rotation data/tooling is committed beside the series. The pool runs `Bot.AutoLogin.Min = 20` /
`Max = 40` (21 online while a test bot was being used, 5-bot era is over) and every bot enters the
**Dragon Isles timeline** on reaching level 10.

| what | patch / file | live evidence |
|---|---|---|
| The controller stops grinding on quests the server cannot run | `0067` | `giving up on quest 26209 after 3 rewind(s) with no objective progress`; `declining quest 26215 (...)`; the log's dominant activity became `step 30 (collect) quest 47: hunting 'Kobold Miner'` and the Westfall cursor went step 14 → 141 |
| A declined quest's successors are skipped too | `0068` | 40 × `skipping quest 26228 as well: its prerequisite 26215 was given up on for this route` |
| Rotation condition stack gates (item 2) + the frost mage Ice Lance row | `0069` + `tools/rotation-compiler/*` + `local_sql_fixes/characters/2026_09_26_00_*` | `rotation spell 30455 waits for 2 stack(s) of its own aura 44544 (has 1)` then `rotation cast spell 30455`; the row is `spec 64, spell 30455, self_aura 44544, self_aura_stacks 2` and the spell moved from index 6 to 2 |
| The teleport travel mode (item 5) | `0070` | `teleport 19 s vs walk 322 s (teleport 'Dustwallow to Stormwind Teleport' (spell 42710), 62 yd from the landing)` → `took the teleport spell 42710 and landed on map 0 at (-8388, 263)` |
| Measured hop times (item 5's last slice) | `0072` + `local_sql_fixes/characters/2026_09_26_02_*` | `measured hop kind 1 (596 -> 5, stops 0/0) took 43 s; its average is now 43 s`; `4 measured travel hop(s) loaded`; `taxi 90 s (node 583 -> 584, 2 hop(s), 53 s in the air (measured)` |
| A prerequisite that can never be taken cascades to its successors | `0071` | `skipping quest 26257 as well: its prerequisite 26252 cannot be obtained (no starter of any kind)` |
| World data: 27 quest starters, 1 gameobject starter, 1 drop source | `local_sql_fixes/world/2026_09_26_01_world_quest_relations.sql` | the file applied as RELEASED with no updater error; `creature_queststarter` for the sampled quests 65118/65120/65992/70124/72709 present, `gameobject_queststarter` for 66000 present, `creature_loot_template.Item = 58952` present (the fork's own row); every row carries its evidence and the file lists what it deliberately did **not** touch |

**New roadmap items recorded this session** (all with the evidence in their section): **45** creature
levels do not scale with a timeline (needs the user's call: per-player scaling vs a bot-side policy vs
accept it), **46** quest 26209's objectives are spawn-less and its item has no effect (needs the
user's call), **47** every created character carries weekly auto-push quest 55660 "Time Trials" as
COMPLETE with no ender, **49** the LFG random pool is empty dataset-wide (67 random records, 0 with a
map difficulty), **50** the declined-quest cascade (fixed by `0068`).

**Shipped image verified (2026-09-26):** `worldserver --version` = the series tip
(`47a045474623`, bots branch), `RestartCount = 0`, and on the *image* binary: `.chromietime list`
returns the 9 records, `.bots chromietime Trailbot` → `is in Chromie Time 16 - df (expansion mask
0x200, content tuning 2907)`, the manager loads `101 condition(s)` (the stack gate), the travel
manager logs `7 travel modes ... 709 teleport spell(s) indexed`, and the pool is `20 enabled of 26
rostered, 20 online`.

**Items 5 and 6 are complete** (teleport mode + measured hop times; the `PROGRESS_BAR` read fix).
What is left of the *open* list is small and mostly not implementation work:

* **item 2's tail** - a `self_aura_timer` column (Voltaic Blaze needs "Flame Shock has ≤6 s left") and
  the proc-provider passives this tree's spell scripts do not produce (there is **no Icicles/Freezing
  code anywhere**, so Glacial Spike/Freezing rows would be dead data). A timer column is implementable
  without the data gap; the stack half shipped as `0069`.
* **item 45** (creature levels do not scale with a timeline) and **item 46** (quest 26209's
  spawn-less objectives) - both need the user's call, recorded in their sections.
* **items 47/49** (the auto-pushed quest 55660 with no ender, the empty LFG random pool) - data
  projects, not bot work. The questing side now has a healthy feedback loop: the triage ledger is
the work list, the controller retires what the server cannot run, and the world-data fixes in
`local_sql_fixes/world/` are what make the quests *work* instead of merely being skipped.
