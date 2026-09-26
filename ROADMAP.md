# WoW: Midnight — bots: roadmap

Live planning state for the **player bot framework** workstream, **open work only**. Every
shipped item — its design, its evidence and its patch — is in
[`ROADMAP-done.md`](ROADMAP-done.md), under the **same item numbers**, so a reference such as
"roadmap item 4" resolves there. `AGENTS.md` keeps the current status, the
architecture/feature sections, the configuration and the build/verify commands.

Goal: a bot that finishes its Zygor route unattended.

## Open work

Ranked by payoff ÷ effort. Its tie-breaker is the live `characters.bot_problematic_quests` ledger —
re-read at the end of the 0073–0077 batch (2026-09-26): **583 rows, 562 open**. The largest bucket is
**`prereq_missing`** (414 defects / 4529 hits) and it **collapses to 52 chain heads**, five of them
`no_starter` (1053 hits) — so triage is per *chain head*, not per row; that pass also produced item 54's
item-sourced quests (shipped as 0077) and item 46 (quest 26209). Next buckets: `not_takeable` (28 / 852),
`no_drop_source` (6 / 847, 4 fixed), `no_starter` (65 / 212), `objective_no_credit` (34 / 208).
Re-read the live table before planning:

```bash
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits, SUM(fixed=1) fixed
     FROM bot_problematic_quests GROUP BY reason ORDER BY hits DESC;"
```

| # | item | ease | payoff | live evidence |
|---|---|---|---|---|
| 1 | **2** — ClassCodex per-spec condition rows | M–L | M–L | the *placement* half (`PRIORITY_OVERRIDES`) and the *situation* half (six AoE-on-a-single-target steps turned into `min_targets` gates, plus havoc's demon-form steps) shipped and verified; the *stack* half shipped as **patch 0069** (`self_aura_stacks`; frost mage Ice Lance). What is left needs a stack **timer** column and proc passives this tree's spell scripts do not produce (there is no Icicles/Freezing code here at all) |
| 2 | **59** — quest reward selection: take an upgrade, else the choice that **sells for the most** (Zygor's own rule, and the addon auto-picks it for a human), and make the pick *and its reason* legible | S–M | M | needs your **go/no-go** — quests sit `COMPLETE` un-rewarded: 26571 (19 chars), 26728 (16), 194, 26378, 186, 191, 26645 |
| 3 | **46** — quest 26209 (its MONSTER objectives have no spawn; item 841 has no item effect) — the root of the largest `prereq_missing` family | S | M | needs your **call**: (a′) add the 4 spawn rows for the existing `42414-42417` entries, (c) hunt the lost item effect, (b) leave retired |
| 4 | **49** — dungeon bots via LFG (bots fill a group when a real player queues) | L | L | direction set, and a reference implementation exists (item 53); **two blockers before code**: `areatrigger_teleport` data for the category join, and the two modern LFG opcodes the core does not answer |

Shipped rows of this ranking — and every other shipped item, under the **same numbers** — live in
[`ROADMAP-done.md`](ROADMAP-done.md) with their design, evidence and patch number.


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

### 45. Creature levels do not scale with a Chromie Time timeline — ✅ closed 2026-09-26 (patch 0073)

Implemented as option A (per-player scaling, retail semantics): the band is resolved per viewer with
that viewer's `CtrOptions` flags and clamped into the viewer's level, and the level/band fields are
per viewer in the values block. Design, the measured per-viewer table and the evidence:
`ROADMAP-done.md` item 45; behaviour: `AGENTS.md` *Per-viewer creature scaling*.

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

**Filtered 2026-09-26 (patch 0074).** The ledger cannot triage it any more:
`BotMgr::RecordQuestProblem` refuses to record any quest the core auto-pushes (`Quest::IsAutoPush()`
- the exact predicate `ObjectMgr::LoadQuests` fills `_questTemplatesAutoPush` with, not
"auto-accept"), so 55660 stays out of the work list whatever a guide does. Verified live: the
guard's own line, 0 rows for quest 55660, and an ordinary quest defect still written through the
same call. The Zygor data was checked again and does not mention the quest either - 0
`bot_guide_step` rows for 55660, and the three `55660` hits in the raw guides are item id 55660
"Mosshide Gloves" (an auction table) and NPC id 255660 "Zul'jan", i.e. false positives. What is
left of this item is the *data* gap itself (a weekly the core hands out and completes on its own,
with no ender in this world DB), which is still the user's call.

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

### 51. One maintained client-data (DB2/WDC5) reader, exposed as an oh-my-pi tool (new 2026-09-26)

Requested 2026-09-26. Client data on this branch is **DB2-only** (there is no `world.item_template`;
`ItemSparse.db2`, `ItemEffect.db2`, `SpellEffect.db2` are the authority for items and their effects),
and the repo answers DB2 questions with **three ad-hoc minimal readers**, one per compiler:
`tools/rotation-compiler/compile_rotations.py` (the `DB2` class) reused by
`tools/gear-compiler/compile_gear.py` and `tools/rotation-compiler/compile_classcodex.py`. They
decode a header plus a field list, which is enough for the tables the compilers read and wrong for
anything else - measured 2026-09-26 while triaging quest 26353's missing source:

| table | what the ad-hoc reader returned | what the core's own metadata says |
|---|---|---|
| `ItemEffect.db2` | 9 fields, and no row whose field 0 is an item id | `ItemEffectEntry` has 10 members: the row is keyed by the **index** column, and the item link lives in `ItemXItemEffect` |
| `ItemXItemEffect.db2` | **1** field (`[2]`, `[3]`, `[4]`, ...) | two fields (item id, effect id) |
| `ItemSparse.db2` | undecodable (session-5 handoff) - there is no console or SQL way to read an item's quality/type | `ItemSparseEntry` |

The cost is not the reader, it is the *answer*: "which item starts quest 26353" (the root of the
ledger's largest cascade - `prereq_missing`, 414 defects / 4529 hits) could not be answered from
client data at all; it was answered from a comment an earlier session left in
`local_sql_fixes/world/2026_09_26_01_world_quest_relations.sql` (`loot + use Captain Sanders'
Treasure Map##1357`). Item 45's per-viewer scaling had to be reasoned about from `DB2Metadata.h`
instead of observed for the same reason.

**Design.** One tool, maintained here and **owned by this project**, so the next question *extends*
it instead of adding a fourth reader:

1. `dev-tools/wowdb2/` - a Python package: `wdc5.py` (the format: header/sections, the field
   compression modes including common/pallet/pallet-array, the string table, the index column),
   `tables.py` (per-table layouts **transcribed from `DB2Metadata.h`**, so the C++ metadata stays the
   single source of truth, with a test that fails when a file's field count stops matching the
   declared layout), and a CLI (`wowdb2 fields ItemEffect`, `wowdb2 get ItemEffect --id N`,
   `wowdb2 find SpellEffect --where Effect=150 --json`, `wowdb2 item <id>` for the `Item` +
   `ItemSparse` join). Data path: `data/dbc/enUS` (already extracted), overridable by flag.
2. `.omp/tools/wow_db2.ts` - the oh-my-pi **custom tool**: a `export default` factory with a
   `pi.zod` schema that shells out to the CLI via `pi.exec` and returns schema-shaped `details`, so
   the model can ask client-data questions directly instead of writing a throwaway reader.
   Registration is the filesystem-discovery path (a `.ts` module under `.omp/tools`, see
   `omp://custom-tools.md`); `loadMode: "essential"` keeps it top-level.
3. **Ownership marker**: the package README and the tool description both name this repo as the owner,
   and `AGENTS.md`'s repository layout gets the entry - so a future session repairs/extends *this*
   tool rather than duplicating it.
4. Re-point the three compilers at the package and delete their local readers (one implementation).

**Acceptance.** With a test per answer: (a) `ItemEffect`'s rows for item 1357 and the resulting
`SpellEffect` row with `Effect = 150` whose `EffectMiscValue` is quest 26353 (the question that
started this), (b) an `ItemSparse` name/quality/class lookup for any item id (the dump session 5
wished existed), (c) `compile_rotations.py` / `compile_gear.py` / `compile_classcodex.py` still
produce identical output through the shared reader, and (d) the `wow_db2` tool is callable in a
session and prints the same rows.

### 49. Dungeon bots via LFG — direction, the first blocker and the plan (new 2026-09-26; direction set by the user)

**Priority (user, 2026-09-26): below items 2/46/51 and the ledger work** — recorded so the design is not
re-litigated later, not as an invitation to start it now.

**The direction.** Bots queue for dungeons **when a real (non-bot) player queues through LFG**: the
party-filler model (a human never waits long for a group), not a bot-only dungeon farm. Zygor ships
**dungeon guides**, and they compile/import exactly like the levelling routes already do
(`tools/guide-compiler/` → `bot_guide_step` / `bot_guide_map` — the parser already reads the Zygor
format; what is missing is the dungeon family as a route kind). The difficulty is **verification**, not
parsing: a dungeon is a long, multi-bot, instance-bound flow that no existing check exercises.

**Verification (user's own mechanism).**
* A **config flag that lets bots queue without a real player queued**, so a dungeon can be run by an
  all-bot party — the only way to exercise the path unattended, and it doubles as the test harness.
* A **stuck watchdog**: a bot inside an LFG dungeon is derivable from SQL (the dungeon/group state), so
  "in the dungeon for more than N minutes" is too. Dungeons are well under ~30 min, so a bot over the
  budget met a defect — written to the ledger (default e.g. `Bot.Dungeon.StuckMinutes = 30`).

**Ledger generalization (user, 2026-09-26).** The triage table is quest-only today
(`characters.bot_problematic_quests`). Generalize it to a problem table with a **type** column
(`quest`, `dungeon`, `rotation`, ...), so a dungeon flow and a rotation defect have somewhere to land.
Concretely and additively: a `problem_type` column (default `quest`) written by every row writer, and
the readers unchanged; the table **name** stays until the dungeon writer lands (a rename is a
mechanical follow-up across the prepared statements, `BotMgr::LoadBotProblems` and `.bots problems`).
The in-flight ledger-honesty change (item ③) adds the column, so the dungeon half is a writer, not a
migration.

**The first blocker is data, not code.** `LFGDungeons.db2` holds **67** `LFG_TYPE_RANDOM` records and
**0** of them have a map difficulty, and `LFGMgr::LoadLFGDungeons` drops every record without one
(`if (!sDB2Manager.GetMapDifficultyData(dungeon->MapID, Difficulty(dungeon->DifficultyID))) continue;`)
- the random pool is empty for every level and every timeline, which makes the whole finder (the
timeline mask of patch 0065, `GetRandomAndSeasonalDungeons`, the lock-status filter) inert. **Before
any queueing work**: measure how many *specific* (non-random) dungeon records survive
`LoadLFGDungeons` — the random type may be the only casualty — and whether the level, timeline
(`CtrOptions`) and lock gates then admit a bot. If the pool is empty for every dungeon type too,
restoring it is a data project on its own (a `MapDifficulty` row per category, or a data-side copy of
the categories' tuning).

**Technical unknowns, in the order they must be solved.**
1. **The proposal handshake is client-driven.** A join ends in `SMSG_LFG_PROPOSAL` +
   `CMSG_LFG_PROPOSAL_RESPONSE` (accept) and then the group/teleport flow; a socket-less bot receives
   nothing, so the bot must drive `LFGMgr`'s own entry points server-side (the trick the quest accept,
   the loot and the party invite already use) *and* answer its own proposal. This is the same class of
   gap as `CMSG_MOVE_TELEPORT_ACK` (patch 0053) and the hearthstone charge gate (patch 0051): a bot
   never says X.
2. **Group and role semantics.** LFG fills a *group*: a bot needs a role (tank/heal/dps) to be
   selectable, and a bot-only party needs its own composition policy or it deadlocks as five DPS in
   the queue.
3. **`BotGoal::Dungeoning`** is a placeholder in `BotMgr.h`; it should select the dungeon route family
   and the bot's role (and the goal/route cursor machinery is per-guide already, so a dungeon route is
   a third family beside the starter and levelling guides).
4. **Instance lifecycle.** A dungeon is a separate map with a save: the travel layer meets its first
   instance hop (`Enter the Deadmines` is already a `no_travel_mode` ledger row), the corpse-recovery
   and avoidance layers meet instance rules, and the loot/auto-sell rules meet a group that stays
   together.

**Plan when it is picked up.** (a) the LFG data + handshake investigation with **one** bot queued into
**one specific** dungeon under the solo flag; (b) compile the Zygor dungeon guides and import them as a
route family; (c) `BotGoal::Dungeoning` + role selection + the solo-queue flag; (d) the stuck watchdog
and `dungeon` ledger rows through the generalized table; (e) the human-queue responder: a real player
queues, the pool fills the group with bots.

**A reference implementation exists (2026-09-26).** Item 53's mine found one: the `Voidspark/` patch
ports a third-party Playerbot V2 whose LFG path does exactly this flow server-side with no packets -
`HandleLfgJoinOpcode` → `OnPlayerJoinedLfg` → `sLFGMgr->JoinLfg(player, roles | PLAYER_ROLE_LEADER,
{dungeonId})` (the `LEADER` bit is required or the call is rejected silently, a single dungeon id is
always used, never a random category, and the state is re-read afterwards because the gates reject
silently), the proposal answered from a **deferred** drain (hook on `AddProposal` - never inline, the
table is mid-iteration - with a per-bot stagger, a 35 s expiry and a re-check of the active proposal id),
a **30 s deficit top-up** per dungeon/role, leader-only re-queue, inline respec to reach 1T/1H, and
completion as full-clear minus **event-summoned** bosses. Read that first; item 53 has the pointers and
the two LFGMgr bugs it fixes (a fleet-wide `operator[]` leak and an unchecked `Group::AddMember` wedging
  the state).

**Client-side confirmation (2026-09-26, user, `Andra` level 90 with no timeline).** The finder *renders*
the random categories: the three `Random Heroic (Midnight...)` entries, `Random Dungeon (Midnight)` and
the three Timerunning (Legion) entries are **enabled**, while `Random Dungeon (Dragonflight)` /
`Random Heroic (Dragonflight)` are greyed as *"Your level is too high"* (their band is 10..70, and this
character is 90 with `chromieTimeExpansionId = 0`) - i.e. the only defect patch 0075 fixed (an empty pool,
so no random entry rendered at all) is gone, and the remaining grey-outs are the correct
level/expansion gate. Same session: no assert (the `dungeon->map != uint32(-1)` guard), `RestartCount = 0`.
Two **modern LFG opcodes the core does not answer** surfaced there and belong to this item:
`CMSG_LFG_LIST_GET_STATUS` and `CMSG_REQUEST_LFG_LIST_BLACKLIST` (the newer LFG *list* UI, which is also
where `Follower Dungeons` lives), plus `SMSG_SET_CTR_OPTIONS` is a disabled opcode in this client build so
the Chromie-Time CTR block never reaches it.

**Open question this leaves for item 49's target choice:** the were-atrigger gap below (group 172, the
Dragonflight category) is a *Dragonflight* data gap. Whether the **Midnight** random categories expand to
their concrete dungeons is unmeasured - a 10-second check with a real client (queue `Random Dungeon
(Midnight)`, see whether the join is accepted or refused, then leave) settles which category a bot should
queue into.

### 52. Mine `stefalwow/` for `LFG_TYPE_RANDOM` support and bot dungeon queueing (new 2026-09-26, ported 2026-09-26, patch 0075)

Requested 2026-09-26 (item 49's first blocker). The sibling fork `stefalwow/` (HEAD `b5d94105`, the tree
the Chromie Time port came from) had a first look today and it **differs exactly at item 49's blocker**:

| | our tree | `stefalwow/` |
|---|---|---|
| `LFGMgr::LoadLFGDungeons` gate | `if (!sDB2Manager.GetMapDifficultyData(dungeon->MapID, Difficulty(dungeon->DifficultyID))) continue;` - drops **all 67** `LFG_TYPE_RANDOM` records | `if (dungeon->TypeID != LFG_TYPE_RANDOM && !sDB2Manager.GetMapDifficultyData(...)) continue;` - **exempts random** (`DungeonFinding/LFGMgr.cpp:204`) |

so the random pool is empty here and (apparently) not there, and the fork carries nine further
`LFG_TYPE_RANDOM` branches (`LFGMgr.cpp:212, 260, 276, 495, 1017, 1510, 1721, 2189, 2225`) which our tree
may or may not have - including what looks like world-DB coordinate handling for random entries
(`x/y/z` at `:260`, a check random entries would fail if they carry no coordinates).

**The expected npcbot functionality is NOT in `stefalwow/`'s sources**: `grep -ril npcbot` over its
`src/`, `sql/` and configs returns nothing, and there is no bot subsystem among its game directories.
*Finding it* - another fork copy, `NokrebCore/`'s patch set, the fork's docs/config, or nowhere - is part
of the investigation; the recollection is that the fork has npcbot support that queues for dungeons.

**Findings (2026-09-26, investigation complete; key claims re-verified here).** The fork's whole policy
difference is **one line**, and porting it needs a **second line or the worldserver aborts**:

| # | site | ours | `stefalwow/` |
|---|---|---|---|
| 1 | `LFGMgr.cpp:203` `LoadLFGDungeons` | `if (!GetMapDifficultyData(...)) continue;` - no exemption | `if (dungeon->TypeID != LFG_TYPE_RANDOM && !GetMapDifficultyData(...)) continue;` |
| 2 | `LFGMgr.cpp:1758-1761` `GetLockedDungeons` | the two `DisableMgr` checks + `FindActiveInstanceLock` **unguarded** | all three inside `if (dungeon->map != uint32(-1))` (`stefalwow:1757-1764`) |

* **Why the pool is empty:** the 67 `LFG_TYPE_RANDOM` rows of `LFGDungeons.db2` **all** carry
  `MapID = -1` (the field is `int16`, so `LFGDungeonData::map` is `4294967295`), and `MapDifficulty.db2`
  (1 908 rows) has no row for that id, so `GetMapDifficultyData` is always null and our tree drops all
  67. Corroborated on a second path: the live `hotfixes.lfg_dungeons` mirror holds 4 random rows and
  **all 4** are `MapID = -1`, and the client file carries the names (`Random Heroic (Dragonflight)`).
  The fork's three extra tokens let the 67 categories into `LgfDungeonStore`.
* **Why hunk 2 is mandatory, not cosmetic:** `LoadLFGDungeons` inserts every loaded entry into
  `CachedDungeonMapStore[0]` (the `type != LFG_TYPE_RANDOM` guard only keeps random ids out of
  `[group]`, never out of `[0]`), and `GetLockedDungeons` iterates that set, calling
  `InstanceLockMgr::FindActiveInstanceLock(guid, {dungeon->map, difficulty})`. With `map = 4294967295`
  that reaches `MapDb2Entries`'s `Map(sMapStore.AssertEntry(mapId))` (`InstanceLockMgr.cpp:74-76`), and
  `ASSERT` is live here (`PERFORMANCE_PROFILING` is not set in `docker/Dockerfile.trinitycore`) → **abort**.
  Trigger: any player with `RBAC_PERM_JOIN_DUNGEON_FINDER` sending `CMSG_DF_GET_SYSTEM_INFO` or joining.
  Hunk 1 alone takes the server down.
* **Everything else is already identical:** the other nine `LFG_TYPE_RANDOM` sites match byte for byte,
  the DB model matches, and the fork's remaining LFG diffs are an unrelated SoloLFG debug mode plus two
  `DungeonFinder.Ignore{Level,ItemLevel}Requirement` configs our tree lacks (not needed - they are what
  stops the fork's `LFGMgr.cpp` compiling here).
* **Blast radius, measured against the live data** (bots level 18-25, `chromieTimeExpansionId = 16`,
  mask `1<<9`): exactly **one** joinable category appears - `2350 Random Heroic (Dragonflight)`
  (ContentTuning 2155 → band 10..70, GroupID 172) → 3 concrete dungeons placeable at level 20
  (2356/map 2519, 2361/2521, 2368/2516) and 4 at level 25; with no timeline a level-20 player gets 20
  categories spanning Classic..BfA. Five categories (258/259/260/261/262) regain their daily reward and
  67 ids enter the client's `LfgPlayerInfo.BlackList` bitmap.
* **The data-only routes are impossible or worse** (recorded so nobody retries them): synthetic
  `map_difficulty` rows for `MapID = 4294967295` are filtered by the core itself (`DB2Manager` builds
  `_mapDifficulties` only for maps `MapStore` has, `DB2Stores.cpp:1386-1388` / `:2769`); overwriting the
  67 `hotfixes.lfg_dungeons` rows with a concrete `MapID` re-authors 34 columns per row and *changes
  semantics* - the category's own `map` then drives `DisableMgr`, the instance lock and the access
  requirement, so a player locked to that one map loses the whole random category.
* **Gaps that remain after the port** (report, do not fix here): the 10 seasonal random categories stay
  permanently `NOT_IN_SEASON` (`IsSeasonActive` knows only holiday ids 285-288), so Timewalking randoms
  remain unjoinable; 3 categories have zero loadable members; 62 of 67 have no reward row; and 174
  concrete records keep dropping on the same gate (mostly group 38's timewalking variants) - every group
  that matters (1, 171, 172, 182, 183, 188) is intact.
* **No bot LFG integration exists in the fork** (verified: 0 `sLFGMgr`/`LFGMgr`/`lfg::` references across
  its 131-file `FollowshipBots` subsystem) - item 49's queue-and-proposal design stays ours to write;
  see item 55 for what that subsystem *is* worth.

**Plan (not applied).** The two hunks as the next patch in the series (item 49 step (a)'s prerequisite),
then the verification item 49 needs: drive a server-side join for one live bot (level 18-25, timeline 16)
with `JoinLfg(player, roles, {2350}, ...)` and assert `GetRandomAndSeasonalDungeons(20, 11, ..., 512)`
returns `{2350}`, that 2350 is unlocked, that `JoinLfg` succeeds and that the proposal's concrete dungeon
is one of `{2356, 2361, 2368}`; then compare the client's lock bitmap before/after for the non-random ids.
Client rendering and the daily-reward payout stay unverifiable here (no game client).

**Applied (2026-09-26, patch 0075).** Both hunks are in `LFGMgr.cpp` (the fork's `:204` exemption and
its `if (dungeon->map != uint32(-1))` wrapper), verified live on the 20-bot pool — the finder path
that aborted returns, the loaded set goes 331 → 398 with `store random 67`, a level-20
Dragonflight-timeline viewer is offered `{2350}` (plus `3143`, seasonal and `NOT_IN_SEASON`), `2350` is
unlocked, the 331 pre-existing ids keep their lock status unchanged, and a five-bot queue on `{2356}`
produces `proposal … dungeonId 2356`. Full evidence in `ROADMAP-done.md` item 52.

**Corrected blast radius - the next blocker is data, not code.** The "3 concrete dungeons placeable at
level 20 (2356/2361/2368)" above was measured on `LfgDungeonStore`; the queue expands through
`GetDungeonsByRandom(2350)` = `CachedDungeonMapStore[172]`, and that cache is empty because all 11
group-172 records are dropped by the **areatrigger** step (`Failed to load dungeon Neltharus (Id:
2356), cant find areatrigger for map 2519` and ten more in `DBErrors.log` — this world DB has no
`areatrigger_teleport` row for maps 2451/2515/2516/2519/2520/2521/2522/2526/2527/2549/2569). A
`JoinLfg(bot, roles, {2350})` is therefore refused with `Result: 34` (`LFG_JOIN_NO_SLOTS`), while a
category whose group *has* cache members queues normally (`{258}` → `stateAfter Queued`, cache 31).
Item 49's next step needs those 11 rows (data, out of scope for 52).

### 53. `Voidspark/` - a third-party playerbot system as a reference (new 2026-09-26, mined: a full GPLv2 LFG/dungeon bot system)

Requested 2026-09-26: <https://github.com/Nasris8583/Voidspark>, described by its author as a
**playerbot system for TrinityCore 2.0.7**. To be pulled into a subdirectory of this repository the way
`stefalwow/` is (gitignored, reference-only) and mined for insights into **bot behaviour, pathing and
LFG dungeons** - the last being items 49 and 52's subject.

First look (2026-09-26): the repository is reachable, HEAD `cb13b0d29096e67f333bb4cf7f7ff1c1a5012844`,
and no `Voidspark/` copy exists here yet. Two questions come before any use:

* **what "TrinityCore 2.0.7" means.** This project runs a TrinityCore **12.x** master (`trinitycore/`,
  `110a8834f0` + the bot series), so a bot system written for an older core may carry only *design*
  insights (decision loops, data structures, packet-level tricks) and no directly applicable code. The
  investigation identifies the actual base version and says, per area, whether the insight is
  version-independent.
* **its licence.** A third-party tree is read through its own terms before anything is copied; the
  findings file records the verdict, and nothing is copied until it is settled.

The investigation writes `voidspark-findings.md` at the repository root (the convention
`nokrebcore-findings.md` established) and reports: a survey of the bot subsystem, then per area - bot
behaviour/AI, pathing/movement, LFG/dungeons - concrete file/function pointers, a short description, and
a per-area verdict (portable insight / same as ours / not applicable) compared against our framework
(`trinitycore/src/server/game/Bots/`). Findings are consolidated here when it reports.

**Findings (2026-09-26, mining complete; the clone, licence and patch verified here).** Not a source tree
and not the bot system's author: `Voidspark/` (HEAD `cb13b0d29096`, `--depth 50`, gitignored at line 37
next to `/stefalwow/`) is a **packaging + patch repository** (config/, dist/, docs/, installer/, patches/,
sql/ - no top-level `src/`) shipping an apply-ready **11.7 MB / 572-file patch**
(`patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch`) that ports a **third-party**
`Playerbot V2` (upstream `agatho/TrinityCore` branch `playerbot-v2` @ `57655680`, a TrinityCore *fork*,
not a module). Licence: **GPLv2** (`COPYING`, verified) - compatible with our fork with attribution; the
investigation copied nothing. **"TrinityCore 2.0.7" is a mislabel of 12.0.7** (README says 12.0.7;
"2.0.7" occurs nowhere), and the release targets 12.1.0 / client 69404 - the *same core generation as
ours*, so its findings are code-level. Caution: `v2/*.md` (6 607 lines) is a "Pass A" **design spec**, not
the shipped system - its `LfgMediator.cpp`/`DungeonRunner.cpp`/`RaidRunner.cpp`/`GroupRoleResolver.cpp` do
not exist in the patch. **Trust the patch, not the docs.**

* **LFG / dungeons - it answers item 49's "is there a reference?" with yes.** A working, server-side,
  packet-free implementation of exactly that flow: a one-line hook in `HandleLfgJoinOpcode`
  (`OnPlayerJoinedLfg`, fired only for a *real* player) → `BotQueueFiller::Fill` →
  `sLFGMgr->JoinLfg(player, roles | PLAYER_ROLE_LEADER, {dungeonId})`, with the traps documented in code -
  **the `LEADER` bit is required or the call is rejected silently**, the dungeon set is a **single
  element** (never a random category), and the state is **re-read after the call** as the diagnostic for
  the silent gates (deserter aura 71041, cooldown 71328, *any* battleground queue →
  `LFG_JOIN_CANT_USE_DUNGEONS`, level/gear, already-active state). The **proposal handshake** is driven
  directly: a hook from `LFGMgr::AddProposal` **queues** the answer (never inline - the proposal table is
  mid-iteration) and a drain answers it with a deterministic per-bot stagger (`bot_id % 800`), a 35 s
  expiry and a re-check of `GetActiveProposalIdForPlayer == proposal_id` (because `UpdateProposal`
  silently no-ops otherwise); plus `UpdateRoleCheck`, a **30 s deficit top-up** per dungeon/role, a
  **leader-only** re-queue with a 10 s throttle, **inline respec** to reach 1T/1H, JIT spawn/reuse of
  offline pool characters, and completion as **full clear minus event-summoned bosses** (a clientless
  squad can never fire a summon such as Skyriss or Baron Rivendare). Two **LFGMgr bugs to check in our
  tree**: `GetState`/`GetOldState`/`IsVoteKickActive` used `operator[]` (leaking `LfgPlayerData`/
  `LfgGroupData` for every non-LFG bot once a fleet-wide snapshot polls them) and an unchecked
  `Group::AddMember` failure wedged the state at "In dungeon".
* **Pathing - one hunk targets our live bug.** Their `PathGenerator` comment names our
  `_checkPathLengths() failed` flood: a **sub-0.1 yd final segment** from `ShortenPathUntilDist` makes
  `MoveSplineInitArgs::_checkPathLengths()` reject the **whole** spline (fix: drop the collapsed endpoint,
  `RemoveNearCoincidentPathPoints()` on both the complete and the INCOMPLETE path) - item 57. Plus the
  explicit **"do NOT re-raise the 74-poly cap"** warning (256 improved routing and froze the world thread
  past the 60 s `FreezeDetector`), the working alternative (accept `PATHFIND_INCOMPLETE` only with net
  progress), a **striped per-map mutex** for the non-thread-safe `dtNavMeshQuery`, and DB-authored
  **`playerbot_nav_links`** rows for off-mesh gaps (mmaps stay byte-identical to stock).
* **Behaviour / architecture.** A flat per-state **prioritized `IdleRule{name, priority, gate, fire}`**
  list ("first passing rule wins", the same shape as our rotation one level up; bands include
  `850 lfg_proposal_accept`, `720 dungeon_dispatch`, `836 dungeon_loop_requeue`) and a **snapshot →
  intent** split through a ≤30-insertion-site `PlayerbotHooks` facade - which is why their AI can run on
  worker threads. Their rotation audit **corroborates item 2's placement finding** (31 baseline rules
  starving their own fillers because a rule was reachable but never ready) and shows `self_aura_stacks`
  with concrete gates (Glacial Spike at 5 Icicles, Arcane Barrage at 4, Maelstrom Weapon 5, Demonic Core 2).
* **Verdict: mine as a reference, do not port wholesale** - it is a fork-level integration
  (`src/server/game/**` edits) while ours is a patch series on a shared fork; the portable parts are the
  LFG handshake + silent-gate checklist (item 49), the pathing fixes (item 57) and the
  placement/`self_aura_stacks` conclusions (item 2). Full detail in `voidspark-findings.md`.

### 54. Item-sourced quests: the controller cannot accept them — ✅ **shipped 2026-09-26** (patch 0077)

Found while root-causing quest **26353** (the head of 357 `prereq_missing` hits; item 52's neighbour).
The core **already treats an item as a quest source**: `Item::hasQuest(questId)` is
`GetTemplate()->GetStartQuest() == questId` (`Item.h:348`), `ItemTemplate::GetStartQuest()` is
`ExtendedData->StartQuestID` (`ItemTemplate.h:887`, loaded from `ItemSparse`), the accept handler
resolves its source through `TYPEMASK_UNIT | TYPEMASK_GAMEOBJECT | TYPEMASK_ITEM`, and
`Player.cpp:15889/15941` matches a carried item to the quest it starts.

Quest 26353's client-data source is exactly that: item **1357** (`Captain Sanders' Treasure Map`,
`ItemSparse.StartQuestID = 26353` - proven by `dev-tools/wowdb2`, item 51), and the item **is
obtainable** (11 `creature_loot_template` rows). The **use** half already exists
(`BotQuestMgr.cpp:448` compares `proto->GetStartQuest()` in the quest-item predicate); what is missing
is only the **sourcing** half - `DoAccept` resolves `creature_queststarter`, then
`gameobject_queststarter` (patch 0052), then records `no_starter`, and never looks for an item.

The fix mirrors patch 0052: resolve the item with `GetStartQuest() == questId` (bags first, else loot it
through the existing drop-source hunt), then drive the same synthetic accept with the **item's guid**.
Scope: the `no_starter` bucket is 65 quests / 212 hits (42 of them guide-accepted) and 1053 of the
`prereq_missing` hits sit behind just five such heads. **Needs the user's go/no-go** - it is a controller
feature, not a data row.

**Shipped 2026-09-26 (patch 0077).** `BotGuideMgr::GetQuestStarterItem` (quest -> item entry, one pass
over the loaded item templates' `StartQuestID`: 1754 quests are item-started in this client build),
`BotQuestMgr::UseItemQuestSource` (the synthetic accept with the item's guid; else the `collect` step's
own drop-source hunt, restricted to `QuestRequired = 0` rows) and the `DoAccept` wiring, plus the
fall-through that keeps a *guessed* giver (the last `talk` leg, or an approximate `npc_id`) from blocking
a gameobject/item source the quest really has. Measured live on quest 26353: a parked bot accepted it
from item 1357, turned it in at gameobject 35 and accepted 26354, and a second bot **hunted and looted**
the map first (creature entry 127); the quest's four `no_starter` rows (18/11/7/1 hits) did **not** grow
while three bots ran that step, and a quest with no source of any kind (13661) still recorded its row.
Of the seven item-started quests in the measured-scope note below, six are now started by the hunt;
26296 stays a row because its item's only loot row is `QuestRequired = 1` - and the row's detail now says
exactly that. Full detail: *ROADMAP-done.md* -> "Shipped: item 54".

**Measured scope (2026-09-26, from the slice-3 read-only pass; the slice is implementing it now).** Of
the 42 quests that ever recorded
`no_starter`, **7 are item-started in client data** - 123→1307, 184→1972, 26252→57935, 26296→58117,
26353→1357, 26519→58898, 65995→193874 - and **35 have no source of any kind** (the negative-control
family; 15 of those are reachable in the EK guides, so `no_starter` must keep firing for them). 26353 is
confirmed: no creature/gameobject starter, `gameobject_questender` **35** (`Captain's Footlocker`), and
item 1357 has **11 `QuestRequired = 0` loot rows** (creature entries
126/127/171/391/456/458/513/515/517/519/520) 12-84 yd from the guide point `(-11327, 1868)`; the guide's
route index 205 matches the ledger's own `step_index`. **26296 is not huntable**: item 58117's only loot
row is `QuestRequired = 1` (the quest would have to be held to loot the item that starts it), so the fix
must *report* that case rather than hunt it.

### 55. `stefalwow`'s `FollowshipBots` - a rival bot design (new 2026-09-26, reference)

Found by item 52's investigation: the fork ships a **whole second bot framework** our tree has nothing of
- `stefalwow/src/server/scripts/Custom/FollowshipBots/` (**131 files / 34 183 lines**: `AI/`, `GenAI/`,
`Handlers/`, `Commands/`, `Config/`, `Utils/`), with its own `followship` database
(`stefalwow/sql/base/followship_database.sql`) and 66 `Followship.*` config keys. The earlier
`grep -ril npcbot stefalwow` missed it because the strings there are `npc_bot` / `Followship` / `bot`;
`NokrebCore/`'s repack binary embeds `...\StefalWoW\src\...` paths, i.e. it is a build of this same fork,
and its `NPCBots` / `npcbots_hero_poi` SQL is the same lineage.

Structurally different from our socket-driven `Bot.*` pool: **creature-based hired bots** owned by a real
player, existing to follow their owner - dungeons included (`FSB_ACTION_TELEPORT_DUNGEON`,
`FSBSpawnPlayerBots` on map change, per-boss scripts such as Deadmines' Captain Cookie and FoeReaper5000,
death-in-dungeon revive at the entrance) - plus a GenAI **chatter** layer
(`GenAI_channel_prompts.cpp`: templates, an `LFGCache` of dungeon names, the `LFG [DUNGEON] PST` line) and
LFG-**chat-channel** integration (`Channel(26)` + `Channel::JoinBot`).

Worth mining (queued, no owner): the owner-follow dungeon handling and its per-boss scripts, the
POI/travel graph (`NokrebCore`'s `npcbots_hero_poi` carries `type 4 = Dungeon`), the GenAI chatter (could
serve item 49's "bots fill a real player's group" visibility) and the config surface. Explicitly **not**
useful: it has **no LFG queue integration at all** (0 `sLFGMgr`/`LFGMgr`/`lfg::` references in 131 files)
and its own chatter cache *discards* `TypeID 6` (random) categories.

### 57. `_checkPathLengths() failed` - root cause and the fix (new 2026-09-26, from item 53's mine) — ✅ fixed 2026-09-26 (patch 0076)

Our logs carry `MoveSplineInitArgs::Validate: expression '_checkPathLengths()' failed for ...`
continuously (94 in one session window; the item-45 report noted it again), and every one is a **dropped
spline**: the unit does not move that tick and the point generator is left installed but motionless -
which is what patch 0032's approach retry and patch 0072's `BOT_APPROACH_RANGE` exist to work around.

Item 53's mine found the cause **with a fix**, in the `Voidspark/` patch:
`PathGenerator::ShortenPathUntilDist` can land its shortened endpoint **within <0.1 yd of its
predecessor** when the "too far" vertex sits right at the distance boundary, and a sub-0.1 yd final
segment makes `MoveSplineInitArgs::_checkPathLengths()` reject the **whole** spline. Their comment names
the symptom exactly (units wedged mid-chase and during boss approach on 12.0.7). The fix is local to
`Movement/PathGenerator.{cpp,h}`: drop the collapsed endpoint
(`if (i >= 2 && (_pathPoints[i] - _pathPoints[i-1]).squaredLength() < 0.01f) --i;`) and drop sub-0.1 yd
**interior** points on both the complete and the INCOMPLETE path
(`RemoveNearCoincidentPathPoints()`).

Two companion findings worth keeping:

* **Do not raise `MAX_PATH_LENGTH` (the 74-poly cap).** They raised it to 256 for distant flight masters:
  routing improved (~18 % → ~52 %) and the **world thread froze** - the snapshot-build phase runs per-node
  `findPath` probes and a 256-poly probe costs ~3.5x the A*, so one map's build exceeded the 60 s
  `FreezeDetector`. The working alternative for a long path is to accept `PATHFIND_INCOMPLETE` behind a
  **net-progress gate** (the truncated on-mesh end must be meaningfully closer than self) and re-path from
  closer - principled, unlike raising the cap.
* **`dtNavMeshQuery` is not thread-safe.** They hit the corruption it causes (a `dtNodePool::m_next`
  cycle → `getNode` spun → 60 s hang) with three concurrent callers; the fix is a striped per-map mutex
  around `findPath`/`moveAlongSurface`. Relevant to any future move of bot AI off the world thread.

**Shipped** as patch 0076 (the two-part fix this item asked for: `ShortenPathUntilDist` drops the
collapsed endpoint and `RemoveNearCoincidentPathPoints()` is called at the end of `BuildPointPath`, so
the complete and the `PATHFIND_INCOMPLETE` path are deduped alike). Design, the deterministic
before/after repro and the live before/after numbers: `ROADMAP-done.md` item 57; behaviour: `AGENTS.md`
*A rejected spline is a motionless unit*. Three things the fix deliberately does **not** touch, all
recorded there: the 74-poly cap stays (raising it is what froze Voidspark's world thread), the
`dtNavMeshQuery` thread-safety finding (our pathfinds still run on the world thread), and
`world.waypoint_path_node`'s own near-coincident pairs (1445 of them, 16 on `ExactSplinePath` paths that
spline the raw DB nodes with pathfinding disabled) — a separate, DB-content follow-up.

### 58. Per-slice worktrees with their own stack — parallel agents without shared-resource serialization (new 2026-09-26, **MVP built**: `stack.sh`, `dev-loop.sh --stack`, `work.sh integrate|promote`, `docs/dev-stacks.md` — see `ROADMAP-done.md` item 58)

Asked 2026-09-26, after a day in which three **independent** slices (0075 LFG random pool, 0076 path
spline, 0077 item quest source) had to run **one at a time**. The serialization was never about the
slices; it was about four shared resources - the single `trinitycore/` working tree, the single dev-loop
builder container, the single `wowmidnight-worldserver` (with its 20-bot pool and its `characters` DB)
and the single `work.sh publish` (branch + `patches/`). The single-writer protocol worked
(`LedgerHonesty` waited ~10 min for 0073, then ran cleanly) but it is a queue over parallel work.

**Was the dev loop worth it? Yes, measured - and it is not what to replace.** `dev-loop.sh` makes a
one-file C++ change take **24 s** (3 s incremental build of the changed TU, ~1 s artifact deploy, 21 s
worldserver restart) against **47.6 s** for the image path (which re-invokes **all 1665** translation
units, because the builder copies a fresh tree) and **122 s** cold. The artifact-only deploy (copy
`bin/`+`lib/` into the running container, `ldd`-checked, `build/deploy/<bin>.prev` rollback) is the right
primitive and stays. What it cannot do is host two slices - it hardcodes the builder and target container
names - and its binary deliberately diverges from the image (item 45's residual risk: the image had to be
rebuilt, 162 s, before a container recreate could be trusted).

**The proposal (user, 2026-09-26): a `git worktree` per slice, each with its own docker-compose stack on
non-published ports.** The numbers here make it cheap: the expensive state is shareable or unnecessary -
`data/` is **30 GB** (mmaps 17 GB) and mounts **read-only** per stack; `client/` (126 GB) is not needed;
the state that must be per-stack is `mysql/` at **5.4 GB** (measured as root inside the container - the
first "1.5 GB" reading was the host user being unable to read a uid-999, mode-700 datadir), and the
filesystem is **btrfs**, where `cp -a --reflink=always` is already the house trick (the 126 GB client
reflink reports 0 exclusive bytes) - measured for this: a slice's 5.4 GB datadir clone cost **1 %** of
its size in filesystem bytes. A per-slice stack therefore costs a reflinked datadir and a few small
processes - not a TDB import.

**Topology (user, 2026-09-26): only the *live* stack publishes ports.** It is the one a game client
connects to for play and verification, and it is rebuilt and re-stood up when the project's changes are
committed to the outer repo's `main` (inner `bots` → series → `./work.sh promote`). Slice stacks never
publish ports, so any number of them coexist with it.

* **Tree**: `git -C trinitycore worktree add stacks/<slice>/tree -b slice/<slice> bots` (one `.git`, N
  checkouts; `stack.sh new` does this). Integration stays **serial and explicit**: replay each slice
  branch onto `bots` in order (`./work.sh integrate`), then publish once - the series is linear, so
  *parallel implementation, serial integration* is the correct split.
* **Stack**: `docker compose -p wow-<slice> -f docker-compose.yml -f compose.slice.yml`, with
  **(a)** no `ports:` at all (agents drive everything through `docker exec` and the pty console),
  **(b)** per-stack `container_name`s (today's file hardcodes `wowmidnight-*`), **(c)** per-stack
  `mysql/`, `logs/`, `configs/`, **(d)** `data/`, `local_sql_fixes/` and `tdb/` shared **read-only**,
  **(e)** a scaled-down DB tuning (the live one sets `innodb-buffer-pool-size=4G`) and a small pool
  (`Bot.AutoLogin.Min/Max` ~2-5): the point is slice verification, not fleet load.
* **DB**: a `mysql.template/` snapshot taken **with the db container stopped**, reflinked per worktree,
  so schemas, applied updates, the roster and the characters exist in ~1 s from an identical state.
* **dev loop**: `dev-loop.sh --stack wow-<slice>` (its own builder container, or one builder with
  per-worktree build dirs and a **shared** ccache, which ccache supports across concurrent builds). Each
  stack's `worldserver --version` banner stays the identity guarantee.
* **Payoff**: test state stops being a shared hazard - every agent today parked bots, restored cursors,
  raised `Bot.AutoLogin.Max` and cleaned injected rows because the pool and the `characters` DB were
  shared; with a per-slice stack an agent injects freely, throws the stack away, and can verify while
  another slice builds.
* **Costs / pitfalls**: per-stack memory (DB pool, worldserver, mmaps) must be tuned down or four stacks
  waste tens of GB; each stack needs its own `auth` + `bnetserver` (sharing auth risks cross-talk in
  `realmlist` and the online lists); the compose file needs the parameterization above; and `work.sh`
  needs two additions (publish from a worktree, plus an ordered rebase-and-export `integrate`).
* **MVP (built 2026-09-26)**: `./stack.sh new <slice> [--bots N]` (worktree + branch + reflinked DB +
  compose project with no published ports + a small pool), `./dev-loop.sh --stack <slice>`,
  `./work.sh integrate` / `./work.sh promote`, and `docs/dev-stacks.md` for the workflow. The live
  stack stays the default and the only port-publishing one, and `work.sh promote --check` reports the
  drift between the image's binary and what the live stack is actually running.

### 59. Quest reward selection: mirror Zygor's rule (upgrade, else the highest vendor price) and name the refusal (new 2026-09-26, from the user)

**The class.** A turn-in whose *source* is right can still stall on the **choice**, and quests end up
`COMPLETE` with the reward never taken: `character_queststatus.status = 1` for **26571 (19
characters)**, **26728 (16)**, 194 (8), 26378 (8), 186 (6), 191 (4), 26645 (4) — every one of them with a
guide `turnin` step, i.e. the bot reached the giver and did not finish. (55660's 31 are the auto-push
weekly of item 47 — a different defect.) The ledger's own `reward_rejected` rows are few (quest 35: 2
hits, 26780: 3) and `LedgerHonesty` traced those to the *source* NPC rather than the choice, so the
choice half of this is **under-reported** — which is part of the item.

**What Zygor does (user, 2026-09-26).** The addon auto-selects the reward *for a human player*: take an
**upgrade** for the character's gear; if **no** choice is an upgrade, take the one that **sells for the
most money** — the pick stays meaningful when nothing is wearable, because it converts to gold at the
vendor. It is a human-facing feature (a human sees the list and clicks), and our compiler carries no hint
of it.

**What we ship today.** `BotGearMgr::PickBestQuestRewardIndex` (patch 0054) scores the choices with the
gear advisor and **falls back to the first item choice** when nothing is scorable; there is no
vendor-price tiebreak and no record of *why* a choice was made (the log line `picks reward N of M for
quest Q: item I` names the pick, not the reason).

**Change.** (a) extend the pick: keep the advisor's verdict first (`Upgrade`/`FutureUpgrade`, patch
0062's rule), then choose the highest **vendor** value among the rest — `Item::GetSellPrice(bot, true) *
count`, the same number `BotLootMgr::SellSurplus` credits, so a choice that cannot be worn is worth what
it can be sold for; (b) read Zygor's own implementation before writing it — the addon ships the
auto-select logic next to its item scoring (`Item-Upgrades.lua`, `Code-Retail/Item-ItemScore.lua`), and
the comparison (including how it treats a currency or quest-package choice) should be mirrored, not
re-invented; (c) make the decision legible: extend the existing pick log with the reason (upgrade /
future upgrade / sells for N copper / nothing scorable) and add the choice gate to
`LedgerHonesty`'s `reward_rejected` detail, so a choice that cannot be made appears in the ledger instead
of as a silent `COMPLETE` — the quests above are exactly that silence.

**Needs a go/no-go after the 0075–0077 chain lands** — it edits `BotGearMgr`/`BotQuestMgr`, which slice 3
(`ItemQuestSource`) is inside right now.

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

### 51. One maintained client-data (DB2/WDC5) reader, exposed as an oh-my-pi tool — ✅ **shipped 2026-09-26**

`dev-tools/wowdb2/` (the reader, the generated layouts, the CLI, the tests) and `.omp/tools/wow_db2.ts`
(the oh-my-pi tool) are in the tree, and `tools/rotation-compiler/compile_rotations.py` +
`tools/gear-compiler/compile_gear.py` now read through the package with their local reader deleted
(`compile_classcodex.py` never decoded DB2 itself). Full evidence, the byte-identical before/after
compiler diff, the cross-checks against the server's own decode, and the decode problems solved:
*ROADMAP-done.md* → "Shipped: item 51".

Measured while shipping, and worth carrying forward: **the acceptance's literal chain for item 1357
does not exist in this client build** — `ItemXItemEffect` has no row with `ItemID = 1357`, and no
`SpellEffect` row has `Effect = 150` with `EffectMiscValue1 = 26353`. The item's quest link is
`ItemSparse.StartQuestID = 26353`, which `wowdb2 quest 26353` now answers from client data
(`item 1357 Captain Sanders' Treasure Map`), so
`local_sql_fixes/world/2026_09_26_01_world_quest_relations.sql`'s comment is no longer the only
source. The SPELL_EFFECT_QUEST_START path is proven on real rows (item 127003 → ItemEffect 25501 →
SpellID 185907 → quest 38443). Related and *not* fixed here: `world.quest_template.StartItem` is 0
for quest 26353 although the client data names the starter item — a world-data question for the
quest-relations workstream, now answerable with `wowdb2 quest <id>`.

### 56. The triage ledger named the wrong gate, claimed rows it never wrote, and triaged an auto-push quest (decided 2026-09-26, fixed 2026-09-26, patch 0074)

Four ways `characters.bot_problematic_quests` was not honest, each measured live before the fix
and verified after:

* **A refused reward left no trace at all.** `BotQuestMgr`'s `SendQuestReward` can only see "the
  quest is not rewarded", and `WorldSession::HandleQuestgiverChooseRewardOpcode`'s refusals are
  silent `return`s: 22 `choose-reward rejected, CanRewardQuest=true` lines in one session (quest
  35 x12, 26378 x7, 46 x2, 26780 x1) while quest 35 sat COMPLETE and un-rewarded on 5 characters
  (10 others rewarded). The new key **`reward_rejected`** records the transfer failure, and its
  `detail` names the gate: `DescribeRewardRejection` walks the handler's own gates in its order
  and calls the same predicates (`Object::hasInvolvedQuest`, `Player::CanInteractWithQuestGiver`,
  `Player::CanSeeStartQuest`, `Player::CanRewardQuest`, plus the packet's choice validity). Core
  `QuestHandler.cpp` is untouched. The gate the natural failures hit is a **stale ender NPC**: the
  turn-in step carries no `npc_id`, the controller falls back to the last NPC it talked to, and the
  rewind/requeue jumps straight to the turn-in, past the `talk <real ender>` step (live: 26780's
  reward attempted at 'Ghaliri'; quest 35's failures attempt it at Goldshire's NPC instead of guard
  Thomas 261). Fixing that controller choice is a separate follow-up, not this item.
* **A give-up claimed a ledger row it never wrote.** The rewind path
  (`RewindToQuestObjectives`) is only reached from a turn-in step, where the step watchdog never
  runs (it covers objective/collect/complete steps), so "the ledger has the defect" was false:
  quests 26616, 26511, 26777, 26778, 26570, 26779 gave up that way with **zero** rows (26616 19
  times, 19 characters holding it INCOMPLETE with `objective total 0`). Both give-up paths now
  write the row first through one shared `RecordObjectiveDefect`, and the line names it - "the
  ledger row is 'objective_no_credit'" - or says no row was written.
* **`DescribeTakeQuestGates` did not replicate every gate.** It reproduced level/race/class/skill/
  reputation/PrevQuestID/breadcrumb/conditions/disables/expansion but not
  `SatisfyQuestExclusiveGroup`, the dependent previous/breadcrumb gates (including the
  each-from-all branch), `SatisfyQuestTimed` or the day/week/month/seasonal cooldowns - which is
  why 26215 recorded "no inspected gate failed (exclusive group, cooldown or dependent quest)" for
  a day. Those gates are now asked of the core (`Player::SatisfyQuest*` are the predicates
  `CanTakeQuest` itself calls), and the detail names them. A gate no data fix can satisfy still
  counts as a correct skip (`TakeQuestFailure::Structural`), so the ledger stays a work list: 26215
  keeps its `quest_declined` reason with an honest detail. The *root* is still 26209's missing data
  (a separate decision).
* **An auto-push quest could be triaged** - see item 47: `BotMgr::RecordQuestProblem` now refuses
  any quest with `Quest::IsAutoPush()`, logging the refusal once per quest.

Reviewed while doing this: `bot_problematic_quests` was the *quest*-defect ledger, and roadmap item
49 will record a dungeon defect through the same table, so it now carries its kind
(`bot_problematic_quests.problem_type`, default `'quest'`, written by the same writer). The primary
key and the table name are deliberately unchanged for now - extending the key (and renaming, since
the table is no longer quest-only) is one later mechanical step, together with
`BotMgr::MakeProblemKey`; the readers keep their current SELECTs.

Verified live 2026-09-26: `35 reward_rejected ... the reward source 'Deputy Rainer' ... does not
have quest 35 involved` and `26780 reward_rejected ... 'Ghaliri' ...`; a *successful* turn-in of the
same quest unaffected (`Bot 'Jayson' turned in quest 35 (quest level 16, bot level 16, 280 xp)`, no
row); `26616 objective_no_credit "objective total 0 at the give-up after 3 rewind(s)"` with `Bot
'Conjurus' giving up on quest 26616 after 3 rewind(s) ... the ledger row is 'objective_no_credit'`;
`26215 ... dependent previous quests 26214 (none), 26213 (none); exclusive group -26213 is
each-from-all, so the core demands every member rewarded: 26214 (none), 26213 (none)`; and for the
auto-push guard `Not recording a quest defect for 55660 ('Time Trials')` with 0 rows for it while an
ordinary quest defect was still written through the same call. The reward and give-up cases needed
temporary state to drive them (a parked test bot's route cursor, and for quest 35's own turn-in step
a wrong `npc_id` for the length of the test); every one of them was restored.
