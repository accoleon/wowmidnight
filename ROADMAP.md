# WoW: Midnight — bots: roadmap

Live planning state for the **player bot framework** workstream, **open work only**. Every
shipped item — its design, its evidence and its patch — is in
[`ROADMAP-done.md`](ROADMAP-done.md), under the **same item numbers**, so a reference such as
"roadmap item 4" resolves there. `AGENTS.md` keeps the current status, the
architecture/feature sections, the configuration and the build/verify commands.

Goal: a bot that finishes its Zygor route unattended.

## Waiting on your call (as of 2026-09-27, session 12)

Five things, each with its evidence recorded in the item below it - four are decisions, one is a run only you can do:

1. **A dungeon run** (item 92/100/105): the finder, the role check, the earned role's specialization and gear, in-instance
   follow/spread/assist/threat-discipline and a party healer are **code-verified and deployed**, but only a client can
   exercise them. Form a party, queue a Classic dungeon, click the eye's *Enter*, and fight something.
2. **The `LootID = 0` family (item 120)**: **2 218 (item, quest) pairs across 26 808 creatures** whose `creature_questitem`
   rows name an item but whose difficulty carries **no loot table at all** - so a loot row keyed on them is never consulted.
   Item 120 fixed the 287 rows that *were* fixable (and proved them); assigning `LootID` at that scale is a data-policy call.
3. **Twilight Highlands is an unspawned giver chain (item 121)**: the guide's entry `28238` <- `27106` <- `27092` <- `27072`
   has **zero spawns** for its givers (`creature_queststarter 27092 -> 50049 'Jack Bauden'`, `28238 -> 29611 King Varian
   Wrynn`), **and** the compiled guide has **no accept step** for 27092/27106 at all - so that zone's whole
   `prereq_missing` cascade is world data plus a guide gap, not a bot defect.
4. **Items absent from the item data (item 121)**: quest 147's head **123** can never be taken because its
   `StartItem = 2223` has **no `item_sparse` row** - not fixable from `local_sql_fixes/world/` (this branch reads items from
   the hotfix/DB2 import), so it is a DB2 re-import or an accepted gap.
5. **Dragon Isles instances are still empty (item 69)**: `world.creature` has 0 spawns for maps 2519/2516/2520/2527, so a
   party can enter Neltharus and find nothing to fight.

**Session 12 in one line**: 35 commits, 145 published patches; open ledger rows **612 -> 367**, and the largest live
pressure (`step_kills_bot`, a step that kills the bot) fell from **18 to 3 writes per 20 minutes** after the death fixes.

## Open work

> **Session handoffs moved out (2026-09-26).** The dated "Handoff update (session N)"
> sections (and their non-item notes) are in
> [`docs/history/roadmap-handoffs.md`](docs/history/roadmap-handoffs.md), verbatim; the work
> items interleaved with them were kept here. Shipped items live in
> [`ROADMAP-done.md`](ROADMAP-done.md).

Ranked by payoff ÷ effort. Its tie-breaker is the live `characters.bot_problematic_quests` ledger —
re-read after the 2026-09-26 `slice-prereq` triage: **687 rows, 502 open / 185 fixed**. The ranking signal is
**recency** (`last_seen`), not cumulative `occurrences`: hits only accumulate and `fixed = 0` means
nobody closed the row, so the old hottest-first order put *resolved* defects first. Open rows per
reason (read 2026-09-26 23:06 UTC): `prereq_missing` 368 (4 694 hits), `objective_no_credit` 57 (503),
`no_starter` 23 (141), `quest_declined` 20 (114), `quest_item_missing` 8 (155), `reward_rejected` 7 (15),
`no_drop_source` 7 (36), `not_takeable` 6 (26), `areatrigger_stale` 5 (31), `no_travel_mode` 1 (4)
— triage is per *chain head*, not per row (**item 72**: of the triage's 364 open `prereq_missing` rows only **43 rows /
848 hits** were seen inside the running process, and every one hangs off nine heads — five of them a quest
giver with no `world.creature` spawn, one a Horde-masked prerequisite of an Alliance-route quest, one a
coordinate-less `turnin` step, and two another bucket's head). An earlier 0073–0077 pass produced item 54's
item-sourced quests (shipped as 0077) and item 46 (shipped as 0081). Re-read the live table before planning:

```bash
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits, SUM(fixed=1) fixed
     FROM bot_problematic_quests GROUP BY reason ORDER BY hits DESC;"
```

| # | item | ease | payoff | live evidence |
|---|---|---|---|---|
| 1 | **2** - ClassCodex per-spec condition rows: *placement*, *situation* and *stack* halves shipped (0069), **timer half shipped** (0100: `*_aura_remaining_max_ms` + the Voltaic Blaze/Flame Shock row for spec 263), all verified live. What is left: proc passives this tree does not produce (no Icicles/Freezing code), the elemental Voltaic Blaze copy (Blizzard's elemental list omits 470057), 470057's dead Flame Shock application, and the imbue starvation (item 78) | M-L | M-L | the timer A/B: withheld at 17.6 s left, cast in the last 6 s |
| 2 | **59** — quest reward selection: take an upgrade, else the choice that **sells for the most** (Zygor's own rule, and the addon auto-picks it for a human), and make the pick *and its reason* legible | S–M | M | ✅ **shipped 2026-09-26** (patch 0082): the pick mirrors Zygor's `GetQuestRewardIndex` and logs its reason; the seven `COMPLETE` quests it named have **no reward choice at all** — their stall was the turn-in step's missing coordinate, fixed by **0086** (a coordinate-less `turnin` step now walks to its ender's nearest spawn; verified live in `slice-prereq`: `Bot 'Levelbot' turned in quest 195`, `Bot 'Everard' turned in quest 186`) |
| 3 | **46** — quest 26209 (its MONSTER objectives have no spawn; item 841 has no item effect) | S | M | ✅ **shipped 2026-09-26** (world SQL `2026_09_26_02` + patch 0081): the clue is the homeless NPCs' 2-copper gossip option, credited live in the `slice-clue46` stack and live again after the promote |
| 4 | **49** — dungeon bots via LFG (bots fill a group when a real player queues) | L | L | ✅ **queue slice shipped 2026-09-26** (patch 0080, re-proved by `LfgVerify`) and the **fill half** (`slice/slice-groupfill`, this batch: a sweep of the non-bot sessions, the resolved-dungeon route, era-compatible candidates, `.bots dungeon status/plan/fill`); still open: `BotGoal::Dungeoning`, running the instance, the stuck watchdog. The `areatrigger_teleport`/`lfg_dungeon_template` clause below is **stale**: the slice's party teleported into Neltharus at `(70.6448, -779.064, 72.6027)` |

**Item index.** Every number resolves to a section below (items are ordered by when they were
written, not by number) or to [`ROADMAP-done.md`](ROADMAP-done.md) for shipped work.

| item | state | what it is / what it needs |
|---|---|---|
| 2 | open | ClassCodex condition rows: the stack (0069) and **timer** (0100) columns shipped; left are proc passives this tree's scripts do not produce, the elemental Voltaic Blaze copy, and the imbue starvation (item 78) |
| 5 | ✅ complete | travel executors (walk/mount/hearth/taxi/portal/transit/teleport) + measured hop times |
| 6 | ✅ closed | objective types: GAMEOBJECT/TALKTO shipped, `CRITERIA_TREE` core-credited, `PROGRESS_BAR` was a read bug |
| 45 | ✅ closed (0073) | per-viewer creature level scaling |
| 46 | ✅ closed (2026_09_26_02 + 0081) | quest 26209 credited by the homeless NPCs' 2-copper gossip option; the controller pays it at the guide step and retries a refused bribe |
| 47 | ✅ closed 2026-09-26 | the auto-push weekly 55660: the **AUTO_PUSH flag** was the bug (MDI/Tournament-Realm data), not the missing ender — `2026_09_26_09` clears the flag and `2026_09_26_03` deletes the rows it had already written, on top of 0074's triage filter |
| 48 | ✅ fixed (0067) | a structural decline is not a defect: `quest_declined` + skip as a unit |
| 49 | ✅ queue slice (0080, re-proved by `LfgVerify`) + fill half (0091, `slice/slice-groupfill`) shipped | dungeon bots via LFG: bots queue without a human, the proposal and the role check are answered server-side, and a *real player's* waiting queue is filled (era-compatible candidates, the resolved-dungeon route); `BotGoal::Dungeoning`/running the instance, the stuck watchdog and the teleport-target data gap stay open |
| 50 | ✅ fixed (0068) | a declined prerequisite no longer leaves its successors re-attempting |
| 51 | ✅ shipped | `dev-tools/wowdb2` + the `wow_db2` oh-my-pi tool (two sections: design, then shipped evidence) |
| 52 | ✅ ported (0075) | the LFG random pool + the `dungeon->map != -1` guard it needs |
| 53 | reference | Voidspark / Playerbot V2 mine (LFG design, pathing fixes) |
| 54 | ✅ shipped (0077) | item-sourced quests (accept from an item, hunt the item) |
| 55 | reference | stefalwow's `FollowshipBots` — a rival bot design, no LFG integration |
| 56 | ✅ shipped (0074) | the ledger honesty pass (`reward_rejected`, gate breakdown, auto-push guard) |
| 57 | ✅ shipped (0076) | the collapsed-spline fix (`_checkPathLengths() failed`) |
| 58 | ✅ MVP built | per-slice stacks (`stack.sh`, `dev-loop --stack`, `work.sh integrate\|promote`) |
| 59 | ✅ shipped (0082) | quest reward selection: an upgrade, else the highest **vendor** price (Zygor's rule), with the pick's reason logged |
| 60 | ✅ shipped (0079); triaged 2026-09-26 (`slice-precheck`) | `reward_rejected`: the reward goes to the quest's own ender, never a stale `LastInteractNpcId` (quests 26780, 26728, 35 - five characters were parked on 35). The triage of all six live rows: the five wrong-source ones were all written by binaries built before 0079 existed (the last is 19:10:31 UTC, 22 min before the first image that contains it) and the mechanism is reproduced + re-verified fixed in the slice; the sixth (26356) is the **storage** gate - the reward path now sells surplus and asks again, and names the item + the core's result when selling cannot help (this slice's patch) |
| 61 | ✅ shipped (0078), **exercised in game by the user** | `Decision` column + `.bots problems decide`; `needs_recheck` re-verification and the recency view remain |
| 62 | open | an objective whose quest item the bot cannot obtain (quests 26674, 26720) |
| 63 | ✅ **done, verified live by the user** (2026_09_26_03) | the Trader's Gilded Brutosaur: kit 8702, the spellclick row, the two seated passengers (`minion 1`), their npcflags and the AI boarding (`ENTER_VEHICLE` + `ainame SmartAI`) - they mount to their seats and despawn on dismount |
| 64 | ✅ fixed 2026-09-26 (0098 + 0099) | a refused LFG teleport used to strand a member "in the dungeon" forever: the refusal now names what it observed and rolls a **bot** out of the group (a human keeps it) |
| 65 | ✅ **done, verified live by the user** (2026_09_26_05) | mammoth/yak/brutosaur all seat their vendors, despawn on dismount and survive a logout/login while mounted - the recipe is in AGENTS.md |
| 67 | ✅ fixed 2026-09-26 (0084 + 0085; the selection/return casts and the breadcrumb hygiene followed in 0087/0090/0093/0095) | Chromie Time's confirmation packets were registered `STATUS_UNHANDLED`, so the client never received `SMSG_CHROMIE_TIME_SELECT_EXPANSION_SUCCESS` (state + persistence were correct) |
| 68 | open | a timeline'd character and the LFG random pool's era mask (patch 0075 restored the pool, so the mask is finally observable; `Amelia` is `df` yet queued `Random Classic Dungeon`) |
| 69 | open - **content, needs your call** | the Dragon Isles instances are empty: `world.creature` has 0 spawns for maps 2519/2516/2520/2527, so a party can enter Neltharus and find nothing to fight |
| 70 | ✅ fixed 2026-09-26 (`dev-tools/wowdb2` commit `8250d77`) | `wowdb2` decoded localized strings from the wrong record offset (`LFGDungeons.Name`, `SpellName` came out as suffixes); the reader now uses the field's own offset, with a test that fails against the pre-fix reader |
| 71 | ✅ done 2026-09-26 | the era's intro quest is handed over on a selection (0089) + the Chromie starter rows; verified live on `Nolen` |
| 66 | open, low priority | a worldserver **shutdown** with bots in the world asserts in `Object.h:411 GetMap` (bot player, Eastern Kingdoms) |
| 72 | ✅ done (slice `slice-prereq`) | `prereq_missing` per chain head: a coordinate-less guide step had no walk target (`MoveToResolved` now falls back to the giver/ender's nearest spawn) and the successor cascade missed a race/class-variant prerequisite; the 5 missing quest-giver spawns are `local_sql_fixes/world/2026_09_26_07_world_northern_stranglethorn_quest_givers.sql` (the auto-updater applies it at the next restart) — item 72 in [`ROADMAP-done.md`](ROADMAP-done.md) |
| 73 | ✅ fixed 2026-09-26 (0096) | the controller's ten function-static caches were unlocked while maps update on 4 threads (a `std::unordered_map` data race); each now has its own `std::mutex` |
| 74 | read half shipped (0104); listing half open |
| 75 | ✅ done 2026-09-26 | a prerequisite may not narrow a quest's own declared availability (0092 + 0094, both gates); **verified live**: `Furybot` accepted *and* turned in quest 583 |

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
`bot_rotation_condition` could not express: an **aura stack count** (Glacial Spike at 5 Icicles,
Ice Lance at 2 Fingers of Frost), a **timer** (Voltaic Blaze when Flame Shock has ≤6 s), or a
**proc provider** the bot has not learned (Slicing Winds, Drain Soul, Frostfire Bolt). Both columns
have since shipped - the **stack half** as patch 0069 (`self_aura_stacks`/`target_aura_stacks`) and
the **timer half** as patch 0100 (`self_aura_remaining_max_ms`/`target_aura_remaining_max_ms`, the
Voltaic Blaze/Flame Shock row for spec 263; *AGENTS.md* → *Aura timer gates*) - so the next concrete
step is learning a spec's proc passives (the patch-0042 trick that made Victory Rush work); then
those rows can be carried too. Two data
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

### 45. Creature levels do not scale with a Chromie Time timeline — ✅ closed 2026-09-26 (patch 0073)

Implemented as option A (per-player scaling, retail semantics): the band is resolved per viewer with
that viewer's `CtrOptions` flags and clamped into the viewer's level, and the level/band fields are
per viewer in the values block. Design, the measured per-viewer table and the evidence:
`ROADMAP-done.md` item 45; behaviour: `AGENTS.md` *Per-viewer creature scaling*.

### 46. Quest 26209 ("The Murder of Furlbrow") is credited by the homeless NPCs' paid gossip option — ✅ closed 2026-09-26 (world SQL `2026_09_26_02` + patch 0081)

The three options this item listed (add four invented clue spawns / leave it to the ledger / hunt the
missing `ItemEffect` row for item 841) were all answering the wrong question: the user's retail
measurement (Wowhead + the Zygor guide the bots compile) shows the clue is an **interaction** - talk to
the homeless NPCs around the Jansen Stead and pay the 2-copper gossip option, with a chance per attempt -
so the quest was never missing content, it was a controller gap. The data half was two column updates on
creature entries that already existed, spawned, with the gossip menu bound to them.

```
before:  42383/42384/42386/42391  npcflag 0, ainame ''      -> no gossip window, no script
         smart_scripts: nothing for those entries
         the controller's only answer: `objective_no_credit` (66 occurrences) + giving up (patch 0067)
after:   npcflag |= 1 (UNIT_NPC_FLAG_GOSSIP), ainame = 'SmartAI'
         5 smart_scripts per entry: SMART_EVENT_GOSSIP_SELECT (menu 11635, OrderIndex 1 = the priced
         option 38008) -> random phase 1..5, four phase-gated SMART_ACTION_CALL_KILLEDMONSTER rows
         crediting 42414..42417 with target 7 (the player) - one clue per successful bribe, 1 bribe in 5
         refused, and the free option 38009 credits nothing
         controller: BotQuestMgr::CreditGossipObjective sends CMSG_TALK_TO_GOSSIP + the priced
         CMSG_GOSSIP_SELECT_OPTION at the step's guide point and retries a bribe that bought nothing
```

Verified live in the `slice-clue46` stack: the four objectives credited one by one
(`objective total 0 -> 1 -> 2 -> 3 -> 4`), the quest was turned in
(`character_queststatus_rewarded (9, 26209)`), and the ledger's `objective_no_credit` row for 26209
stopped growing. The design, the core lines and the verbatim log: `ROADMAP-done.md` item 46; behaviour:
`AGENTS.md` *The homeless NPCs' paid gossip clue*. Note the option costs **2 copper** (`BoxMoney`, and
Wowpedia's own confirmation box), not the 1 copper the request mentioned.
The original evidence that named the item (kept for the record in `ROADMAP-done.md` item 46): the four
objectives are `QUEST_OBJECTIVE_MONSTER` rows whose `ObjectID`s are info creatures with no spawn
(`world.quest_objectives` 26209 -> 42414-42417, `world.creature` 0 rows for them), and item 841
"Furlbrow's Pocket Watch" has no item effect rows in this dataset - a cosmetic gap the interaction does
not need. Both halves are now live on the promoted stack: the world file applied itself at 2026-09-26
19:33:29 (the four NPCs read `npcflag 1` + `SmartAI` with 20 `smart_scripts` rows) and the controller
ships in patch 0081.

### 47. Every created character carries weekly auto-push quest 55660 "Time Trials", completed, with no ender — ✅ **closed 2026-09-26** (`local_sql_fixes/world/2026_09_26_09_...` + `local_sql_fixes/characters/2026_09_26_03_...`)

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

**Resolved 2026-09-26 (the `PushQuest55660` slice) - the ender is the wrong fix, the *flag* is the bug.**
55660 is weekly **ACCOUNT | AUTO_PUSH** content that is **Tournament Realm / MDI only**: `world.quest_template`
carries `FlagsEx = 100663424` (ACCOUNT 0x80 | REMOVE_ON_WEEKLY_RESET 0x02000000 | AUTO_PUSH 0x04000000, the same row
TDB ships), `ObjectMgr::LoadQuests` collects every `IsAutoPush()` row into `_questTemplatesAutoPush` and
`Player::PushQuests` adds them at login - `QUEST_FLAGS_EX_AUTO_PUSH` has no other reader. The Trialmaster ender
(152557/158111) has **0 spawns** here and no relation in TDB, so wiring an ender would invent world content and hand
out MDI keystones; and its own class makes "no ender" normal (only 7 of the 67 auto-push quests have one - they are
log/UI trackers the core completes, not turn-ins; patch 0074 already refuses to triage them, which is why the
ledger had 0 rows for it and the symptom was always `character_queststatus`).

**Why only 55660 reaches characters:** its `ContentTuningID 1279` is MinLevel 0 / MaxLevel 0 (no level band), while
every other auto-push quest is pinned to its own band (48639 -> 45, 50605/72381 -> 50, 75511 -> 70, 82146 -> 70-80).
Measured: 32 of 32 characters on the slice stack carried 55660 with `status = 1, endTime = 0` and none of the other
66 appeared on any character.

**The fix** clears *only* the AUTO_PUSH bit (`FlagsEx 100663424 -> 33554560`), leaving the client row otherwise intact,
plus a companion characters cleanup for the rows already written (`DELETE ... WHERE quest = 55660 AND status = 1 AND
endTime = 0`; the live DB has **31** of them, and the slice measured that an online character's logout save does not
rewrite a deleted status row).

### 48. `quest_declined`: a structural decline is not a defect but was retried step by step (new 2026-09-26)

`not_takeable` was the second-largest bucket (28 defects / 852 hits) and the scout's read of the log
showed the majority of it is a quest the core refuses while *every inspected gate passes* -
"no inspected gate failed (exclusive group, cooldown or dependent quest)". Those are correct declines
(a mutually exclusive branch already rewarded, a weekly on cooldown, a dependent quest), not broken
data, so patch 0067 classifies them as `TakeQuestFailure::Structural`: one ledger row under the new
reason key `quest_declined`, one log line, and the quest is skipped as a unit (`AdvancePastQuest`)
instead of being re-attempted step by step.

**Verified by a real client (2026-09-26): a classic dungeon is complete end to end.** The user queued as healer, the fill
produced a tank + 3 damage, the proposal formed, the bots accepted and all five teleported into **The Wailing Caverns**
(map 43, every character's `characters.map` = 43, all four bots on the entrance landing). In-dungeon, from their client:
the quest log's *Dungeon* category holds **`Disciples of Naralex`** with its four kill objectives (Lady Anacondra, Lord
Pythas, Lord Cobrahn, Lord Serpentis), the entrance NPCs **Nalpak** (5767, `npcflag 2`, starts 26872/26873) and **Ebru**
(5768, starts 26870) both offer quests, and a **`Deviate Ravager`** (entry 3636, 14 spawns in WC) stands a short way in.
Checked against the data afterwards: the four bosses exist and each has exactly **1 spawn on map 43** (3669/3670/3671/3673),
so the quest is completable; WC holds **148** creatures, i.e. the fully-populated classic side of item 69's contrast (the
four *empty* instances are Dragon Isles ones).

**One data oddity their walk turned up:** there are two `Muyoh` entries - **3678** (`npcflag 0`, no starters, an ender only -
so the client shows no quest marker, which is what the user saw) and **38314** (`npcflag 3`, starts 24566/24570/24571), both
spawned. A TDB duplicate rather than a defect: nothing is blocked, and the NPC the user met was the flag-less one.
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

**Follow-up (item 72, 2026-09-26).** The cascade now covers a third dead end: a blocking prerequisite offered
only to another race or class (583 "Welcome to the Jungle" behind the Horde-masked 26340 "The Hunt", while the
Alliance family of the same merged guide accepts 583 from Barnil Stonepot) - the successor is skipped as a unit,
one row. What the cascade deliberately does *not* do is suppress the `occurrences` count-up itself: a successor
behind a bot whose cursor is already past an unaccepted head is re-recorded once per route *pass* (measured:
26730 12 -> 13 in ~6 min, one pass), and that count is the only signal that the route is still stuck there.


**Testing note (2026-09-27): the random-dungeon cooldown is an *aura*, not a spell cooldown.** `LFGMgr` applies
`CastSpell(player, LFG_SPELL_DUNGEON_COOLDOWN, false)` (`LFGMgr.cpp:1056`) when a player queues for a **random** dungeon
and refuses a later join while it is up (`:480` -> `LFG_JOIN_RANDOM_COOLDOWN_PLAYER`, the client's *"You recently
queued for a Random Dungeon. You may queue for another in: N min"*). The spell is **71328 "Dungeon Cooldown"** (the
server's own `lookup spell id`), it is **not** the deserter debuff (a different spell, and the one `.unaura` is usually
used for), and `.cooldown` does *not* touch it because that command resets `SpellHistory` cooldowns while this is an
aura with its own duration. To unblock a test: `.unaura 71328`. A queue for a *specific* dungeon never applies it -
which is why the fill's own bots (queued for a resolved dungeon) are unaffected.

**The `entering as` role is a *deploy* problem, not a code problem (2026-09-27, client run).** `lfg::ClientRoleId`
(`LFG.cpp:75`) maps tank->2, **healer->3**, damage->1 - the client reads a role *id* there, and the old code sent the raw
finder mask (healer = 0x04 = 4), which is undecodable, so the proposal window fell back to *damage*. The fix (send the id,
with the comment saying exactly this) **is committed in the branch but the running binary is the 17:44 build, before it** -
which is why `.lfg player Amelia` reports `Roles: Healer` (server side correct) while the client still draws damage, and
why the role-byte diagnostic logs nothing (`strings` on the deployed binary: 0 hits). One `./dev-loop.sh` deploy clears
the whole backlog (0110, the item-81 release fix, the role ids, ...). **Verified in the same run:** the cross-map
teleport works (bots on map 1 arrived), the accept/proposal flow works, and the server's view of the roles is right.

**Item 85 - the fill queues a bot that is already inside an instance, and TC then evicts it.** Live: `Trailbot` and
`Furybot` were still inside map 43 (Northern Stranglethorn) from an earlier run, so the finder's teleport into the *new*
instance was refused, and the client reported `Trailbot has left the instance group` / `Furybot has left ...` minutes
after `joined`; only the three members not already instanced made it in (both are back on map 0 now). The candidate
filter must refuse a bot that is inside a *different* instance (or instance-bound via `character_instance`/`instance`),
and the bench clean-up must clear those rows too - it clears `lfg_data`/groups/bots but leaves the instance bind, so
the next run re-evicts the same bots. Non-goal: changing TC's own eviction behaviour.
### 49. Dungeon bots via LFG — direction, the plan, and the shipped queue slice (new 2026-09-26; direction set by the user; queue slice shipped as patch 0080, re-proved by `LfgVerify`)

**The human-side fill is verified live (2026-09-26):** `bots dungeon status` on the live stack reported `4 queued by this manager` - tank + 3 damage for a *real* player's wait, the exact 5-man composition minus the waiting human's own role - while `QueueWithoutPlayer = 0`, so nothing but a detected non-bot `LFG_STATE_QUEUED` session can produce them. That is the half the group-fill slice could only code-verify (a port-less slice stack holds no real client session).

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

**What the client attempts established (2026-09-26, user).** (1) On a level-90 character whose level came
from GM commands, `Random Dungeon (Midnight)` answers *"You do not meet the requirements for the following
dungeons"* — that is `LFGMgr.cpp:1780`'s `requiredItemLevel > Player::GetAverageItemLevel()`
(`LFG_LOCKSTATUS_TOO_LOW_GEAR_SCORE`), and because the lock is computed **per dungeon**, the message is
itself proof that the **category expanded to its concrete dungeons**: a random category has no
`lfg_dungeon_template` row of its own, so its own `requiredItemLevel` is 0 and could not have produced it.
The areatrigger/entrance gap is therefore **not** universal — the Midnight categories resolve, and the 11
Dragon Isles maps are the out-of-band case. (2) **Timeline alignment matters for the fill test**: the LFG
mask (patch 0065) refuses a category outside the viewer's timeline, so a low-level, timeline-less human
(a level-16 character, whose joinable categories are Classic-era) cannot be filled by bots sitting in the
Dragon Isles timeline — the pool's `Bot.ChromieTime.Expansion` must be `off` (or the same era) as the
human being filled. (3) A GM-levelled character has starter gear, so any queue attempt by one is a *gear*
refusal, not a data defect: to seat a human in a group the character needs items at the category's
`requiredItemLevel`.

**What an untimelined level-16 character sees (2026-09-26, user).** Enabled: `Follower Dungeons`,
`Specific Dungeons`, `Random Dungeon (Dragonflight)`, `Random Dungeon (Battle for Azeroth)`,
`Random Legion Dungeon`, `Random Warlords of Draenor Dungeon`, `Random Mists of Pandaria Dungeon` and
`… Heroic`, `Random Lich King Dungeon`, `Random Burning Crusade Dungeon`, `Random Classic Dungeon`, plus the
Timerunning (MoP/Legion) trio and the MoP heroic. Disabled: **every** heroic band (Dragonflight,
Shadowlands, Legion, WoD, Hour of Twilight, Cataclysm, Lich King, Burning Crusade) and `Random Cataclysm
Dungeon`. Read against the code that is the **level** gate (`LFG_LOCKSTATUS_TOO_LOW_LEVEL`), not the era
mask: a character with no timeline is offered every *normal* band from Classic through Dragonflight, and no
heroic band. Two consequences:

* **the era alignment above is satisfiable without touching the pool** — `Random Dungeon (Dragonflight)` is
  enabled for an untimelined low-level character *and* lies inside the pool's `df` mask, so a level-16 human
  and the level-20-25 bots in the Dragonflight timeline share a joinable band. That is the path for the first
  "bots fill a human's group" test.
* `Random Mists of Pandaria Heroic` appears **twice** in the client list (once enabled, once disabled) -
  almost certainly two DB2 records under one visible name (a Timerunning/seasonal variant versus the real
  heroic). Recorded for item 52's data notes; not a defect in the fix.

**The human queue path works — verified (2026-09-26, user + `Logger.lfg=2`).** Amelia (level 16,
untimelined) queued `Random Classic Dungeon` and the server accepted it end to end:

```
CMSG_DF_JOIN [Player: Amelia Player-1-00000002, Account: 1] roles: 4, Dungeons: 1
SMSG_LFG_JOIN_RESULT [Player: Amelia ...] checkResult: 0 checkValue: 0
Player-1-00000002 joined (player), Members: Amelia. Dungeons (1): 258
SMSG_LFG_QUEUE_STATUS [Player: Amelia ...] state: Queued, dungeon: 1, ...
```

So a real client uses the **classic** `CMSG_DF_JOIN`; the `CMSG_LFG_LIST_*` requests the core answers with
`Handle_NULL` belong to the modern *group-finder* UI and do **not** block the classic queue (cosmetic for
this item). Two gotchas learned here: (a) `characters.lfg_data` stays **empty** while a player is queued
(it is written lazily on save), so it is not a liveness oracle — use `Logger.lfg=2` and the `lfg.join` /
`SMSG_LFG_QUEUE_STATUS` debug lines; (b) the debug appender is `Appender.Server`
(`logs/worldserver/Server.log`) while `Appender.Console` stops at info, so `docker logs` shows no LFG lines
even with the logger enabled.

Also note the empirical fill constraint: category **258** requires `CountTank 1, CountHealer 1,
CountDamage 3`, and a human queues `roles: 4` (damage) **without** the leader bit. Four damage bots can
therefore never form the group — the fill path must supply the missing **roles** (the Voidspark reference
picks a spec/role per slot and respeccs hybrids inline), and the bot that drives a bot-only queue needs
`PLAYER_ROLE_LEADER` (item 53's note).

**The queue slice shipped 2026-09-26 as patch 0080 (`slice/slice-lfgq`, integrated into `bots`; re-proved by
`LfgVerify` on the integrated tree — see
[`ROADMAP-done.md`](ROADMAP-done.md) item 49).**
`BotLfgMgr` queues a party of bots through the finder with no human present (`Bot.Dungeon.*`, defaults
off), answers the join proposal and the role check server-side and packet-free, and a five-bot party
reached `proposal 2` on dungeon **2356** and accepted it (the group then entered Neltharus, map 2519).
Three of this item's unknowns are now answered, so the plan below shrinks:

* **The role/spec question is settled: declared roles are validated against the *class*, not the active
  spec** (`LFGMgr::FilterClassRoles` masks a join with the class's specialization roles from
  `ChrSpecialization.db2`). A hybrid may declare tank/healer while specced damage, and **no inline respec
  is needed** — the reference's `ActivateTalentGroup` machinery is not required here. The party must simply
  contain classes that carry the missing roles (a pure-damage class cannot declare tank/healer at all).
* **The proposal handshake is solved** by polling from the bot's own tick
  (`GetActiveProposalIdForPlayer` → deferred, staggered `UpdateProposal`), never by hooking
  `AddProposal`/`Update`.
* **Still open from this item:** filling a *real* player's group (the `QueueWithoutPlayer = 0` half — the
  flag is read but nothing queues bots for a human yet), `BotGoal::Dungeoning` + running the instance, and
  the 30-minute stuck watchdog and the `dungeon`-type ledger rows. `CMSG_LFG_LIST_*` stays out of scope as
  recorded above.
* **The "where does the group land" data gap is closed (2026-09-26, `slice/slice-dungeondata`).** This world
  DB had no `lfg_dungeon_template` row (and no usable `areatrigger_teleport`) for any Dragon Isles dungeon, so
  a queue that filled still put the party at the map's `(0,0,0)`. The 49 missing rows — one per LFG id of the
  eight five-man maps, derived from the client's own `LFGDungeons`/`Map`/`MapDifficulty` records plus each
  map's instance-entrance `world_safe_locs` row — are staged at
  `local_sql_fixes/world-staging/2026_09_26_06_world_lfg_dragon_isles_entrances.sql`. With them applied a
  five-bot party that queues 2356 with no human anywhere lands **inside Neltharus** (`map 2519 (x: 70.6448,
  y: -779.064, z: 72.6027) Result: 0`) and walks there; the raid maps and the 2579 mega-dungeon stay open for
  want of entrance data. Full evidence in [`ROADMAP-done.md`](ROADMAP-done.md) item 49.

**The fill half shipped 2026-09-26** (`slice/slice-groupfill`; the design and the operational notes are in
`AGENTS.md` -> *The dungeon filler: a waiting real player's queue gets bots*, the evidence in
[`ROADMAP-done.md`](ROADMAP-done.md) item 49). A slow sweep (2 s) over the online sessions takes every
**non-bot** player in `LFG_STATE_QUEUED`, reads what their queue entry resolved to, and queues the composition
the wait is missing - `1 tank + 1 healer + 3 damage` minus the wait's own coverage - as individually queued
bots, the way an LFG fill works; the bots answer the proposal through the existing handshake path, and a wait
that resolves (group formed, human left or timed out) is `LeaveLfg`ed. `.bots dungeon status` gained the human
side (state, roles, selected entry, resolved set, target, what is still missing, the bots queued for it, and a
`why:`/`passed:` line per candidate skipped), plus `plan <name>` (read-only) and `fill <name>`.

Two of this item's unknowns are now answered, and one clause above is corrected:

* **A random entry is resolved at join time, and the result is observable.** `LFGMgr::JoinLfg` expands the
  category (`GetDungeonsByRandom`), filters it against the joiner's own locks (`GetCompatibleDungeons`) and
  gives the *concrete* ids to the queue - while the player's own selected set keeps the category. That queue
  set had no accessor at all; `LFGMgr::GetQueuedDungeons` / `GetQueuedRoles` (over a new
  `LFGQueue::FindQueueData`) are it now, so the filler queues the bots for a dungeon the wait is actually on.
  The *final* dungeon is chosen at match time from the intersection of the members' sets
  (`SelectRandomContainerElement(proposalDungeons)`), which is why the fill targets one resolved dungeon.
* **The era mask is read for a specific-id join too, so the resolved-dungeon route does not sidestep it** -
  measured, see item 68. The filler therefore *selects* era-compatible bots (`LFGMgr::GetLockedDungeons`, the
  finder's own gate, which covers era, level band, gear and instance locks at once) and reports the lock
  status as its reason; a Classic wait needs an era-matched pool, exactly as item 68 said.
* **The teleport clause in the table row above is stale**: this DB now resolves Neltharus's entrance, and the
  slice's five-bot party teleported to `map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0` (the
  Dragon Isles data work that closed it is item 52's / `slice-dungeondata`'s).

Also fixed on the way, the same leak patch 0080 closed in `GetState`: `LFGMgr::GetRoles` and
`GetSelectedDungeons` still inserted a junk `LfgPlayerData` per unknown guid (`operator[]`), and the new
filler polls them for every bot on every command.

**Still open from this item:** `BotGoal::Dungeoning` + running the instance, the 30-minute stuck watchdog and
the `dungeon`-type ledger rows, and the `CMSG_LFG_LIST_*` requests.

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

**Closed 2026-09-26 by `slice/slice-dungeondata` (item 49's landing data).** The eight five-man maps in that
list now have their `lfg_dungeon_template` rows (49 ids; staged at
`local_sql_fixes/world-staging/2026_09_26_06_world_lfg_dragon_isles_entrances.sql`), so the `continue` on the
failed areatrigger lookup no longer fires for them: `CachedDungeonMapStore[172]/[171]` are populated again — the
cache a `JoinLfg(bot, roles, {2350})` expands through — and the LFG teleport lands inside the instance instead of
at `(0,0,0)`. Not done, and why: the three raid maps (2522 Vault of the Incarnates, 2549 Amirdrassil, 2569
Aberrus) and the 5-man mega-dungeon 2579 Dawn of the Infinite have no entrance row to derive from (no
`world_safe_locs` entry on 2522/2549/2579 at all; 2569 has exactly one, a raid entrance, which is outside item
49's ask).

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

### 59. Quest reward selection: mirror Zygor's rule (upgrade, else the highest vendor price) and name the refusal (new 2026-09-26, from the user) - ✅ shipped 2026-09-26 (patch 0082)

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

**Go/no-go given after the 0075–0077 chain landed** — it edits `BotGearMgr`/`BotQuestMgr`, which slice 3
(`ItemQuestSource`) was inside while the chain was in flight; it shipped once that slice landed.

**Shipped as patch 0082 (2026-09-26; slice stack `slice/slice-reward59`).** `BotGearMgr`'s pick is
now `PickBestQuestReward` → `BotRewardPick{Index, Reason}` and mirrors Zygor's own comparison
(`Item-Quest.lua`'s `GetQuestRewardIndex`, driven from `QuestAutoAccept.lua`): the biggest **upgrade**
score change, else a `FutureUpgrade` (patch 0062's rule), else the highest
`Item::GetSellPrice(bot, true) * RewardChoiceItemCount`, else the first item choice - and
`SendQuestReward` logs the reason (`(upgrade)`, `(future upgrade)`, `(sells for N copper)`,
`(nothing scorable)`). `DescribeRewardRejection` / the `reward_rejected` gate list needed no change and
still names the gate (re-observed: a pick refused for a unique-copy choice).

**The choice hypothesis in the class above is wrong for all seven quests it names.** 26571, 26728, 194,
26378, 186, 191 and 26645 have **no reward choice items at all** in this world DB
(`RewardChoiceItemID1..6 = 0`, `RewardItem1 = 0`; money only) - so the pick is not what stalled them. The
observed mechanism is the turn-in step's missing coordinate: the guide's own step is `turnin
Weapons of War##26571` with no `|goto`, so `BotGuideMgr` has no coordinate for it, the ender is out of
range, and `DoTurnIn` then advances past the step (`step 117 (turnin) quest 26571: ender 43221 not in
range (the step has no coordinate, so there is nothing to walk to)` → `no usable coordinate to travel
to; skipping`), after which every successor records `prereq_missing` with the prerequisite `(complete)`.
Putting the bot at the ender makes the same turn-in complete (`turned in quest 26571`). **That gap is
closed** - patch 0086 walks a coordinate-less `turnin` step to the ender's nearest spawn
(`MoveToResolved`'s fallback, verified live in `slice-prereq`: `Bot 'Levelbot' turned in quest 195`,
`Bot 'Everard' turned in quest 186`). It was adjacent to item 60, which owns the *source* choice, not
the travel. Verbatim log lines, the sell-price
arithmetic and the four reason strings: *ROADMAP-done.md* → "Shipped: item 59"; the addon reading and
the design: *AGENTS.md* → *Quest reward selection*.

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

**Used by item 72's triage (2026-09-26).** `wowdb2 quest <id>` answers the *client-data* side only (starter items,
`SPELL_EFFECT_QUEST_START`); it carries no chain relations, so the `prereq_missing` triage read those from
`world.quest_template_addon` (`PrevQuestID` / `NextQuestID` / `ExclusiveGroup` / `BreadcrumbForQuestId`) and the
quest's own giver position from `world.quest_poi`'s `ObjectiveIndex = -1` blob.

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

### 60. The reward is offered to a stale NPC, not the quest's ender (new 2026-09-26) — ✅ shipped 2026-09-26 (patch 0079)

The `reward_rejected` rows whose detail reads *"the reward source 'X' does not have quest Q
involved"* are one mechanism: the controller offers the reward to an NPC that is **not the quest's
ender** — the same class as a stale `LastInteractNpcId` fallback — and the core silently refuses, so
the quest stays `COMPLETE`. Live 2026-09-26 (5 of the 6 rows): quest 26780 `'Ghaliri'` x3, quest
26728 `'Watcher Ladimore'`, quest 35 `'Deputy Rainer'`.

This is the live mechanism behind the `prereq_missing` rows whose prerequisite sits COMPLETE — **five
characters sit on quest 35 and cannot pass it** — so fixing it unblocks whole chains. The
`reward_rejected` reason key and its `DescribeRewardRejection` diagnostic already exist (patch 0074);
what is missing is the ender the controller picks.

**Shipped as patch 0079.** `DoTurnIn` used to resolve the source as *the guide step's npc, else whatever
the bot last interacted with, else the quest's ender*, so a stale `LastInteractNpcId` won over the quest's
real ender. The source is now validated against the loaded `creature_questender` relation — a source
without it can never succeed (`HandleQuestgiverChooseRewardOpcode` -> `Object::hasInvolvedQuest`), so it
must not be picked — and the order is: the step's npc **only if it is an ender**
(`IsQuestEnderCreature(step.QuestId, step.NpcId)`), then `BotGuideMgr::GetQuestEnder(questId)`, then
`state.LastInteractNpcId` only when that too is an ender. Design/evidence: `ROADMAP-done.md` item 60;
file `patches/0079-Bots-the-reward-goes-to-the-quest-s-own-ender.patch`.

### 61. The ledger's triage state (`Decision`) (new 2026-09-26) — ✅ shipped 2026-09-26 (patch 0078)

The ledger's triage state is now a column: patch 0078 adds `Decision`, its vocabulary, the `.bots
problems decide <questId> <reason> <decision>` command and the display with the `By decision:`
summary, and the 2026-09-26 decision pass applies it over the live table (**646 open rows → 482 open /
185 fixed**, 205 left `undecided`). Design and evidence: `ROADMAP-done.md` (patch 0078) and
`AGENTS.md` (*Quest-defect triage ledger*). Verified live on the promoted stack: `bots problems` prints
the column and its `By decision:` line, and `.bots problems decide 26209 objective_no_credit bot_gap`
moved all three observed variants of that `(quest, reason)` pair while leaving the unrelated
`objective_unhandled` row `undecided` (the live table is now **669 rows / 484 open**).

**Remaining:**
* re-verify the `needs_recheck` rows and the `undecided` backlog once the live defects are fixed —
  the `undecided` count is the honest untriaged backlog;
* make the listing serve a **recency** view (`last_seen`), the signal the pass used.

The audit SQL was a **one-off** (`/tmp/ledger_triage.sql`, `/tmp/ledger_triage2.sql`) and must
**not** become an `updates/` file — it would re-close rows that recur later.

**Triage of the six live `reward_rejected` rows (2026-09-26, `slice-precheck`; the full evidence is in
*AGENTS.md* → *`reward_rejected` triaged*).** What 0079 fixed is the *mechanism*, and the rows that named it
were all written before any live binary could contain 0079 (the last one, quest 26728 at 19:10:31 UTC, is 22
minutes older than the first image built with it, 12:32:40 PDT), so the ledger's "still appearing" was the
ledger, not the controller. The mechanism itself is *not* the guide naming a bad NPC: the compiled route ends
a zone with that zone's last side quests, and `RewindToUnfinishedQuest` (called when the cursor passes the
route's end) requeues onto the first still-open quest's `TurnIn` step - **skipping the `talk <real ender>`
leg in between**, so `state.LastInteractNpcId` is the last NPC the zone's route talked to (Watcher Ladimore
for 26728's Duskwood turn-in, Deputy Rainer for 35's Elwynn one, Ghaliri for 26780's Northern Stranglethorn
one), none of them an ender. The sixth row (26356 "Captain Sanders' Hidden Treasure", the `Locked Chest`
gameobject turn-in) is a *different* gate: `CanRewardQuest(quest, LootItemType::Item, choice)` said no
because the backpack was genuinely full - the reward path never made room (the loot path and the periodic
sweep both sell surplus; it did not). Fixed in this slice's patch: the reward path sells surplus once and
asks again when *room* is what is missing, and the detail names the reward item and the core's own
`CanStoreNewItem` result for the refusals a vendor sale cannot fix. No world data was missing (all three
reward items exist in the item store), so nothing is staged in `local_sql_fixes/world-staging/`; the live
ledger needs `fixed = 1` on the six rows (see AGENTS.md for the two statements).

### 62. An objective whose quest item the bot cannot obtain — ✅ **controller half shipped 2026-09-26** (patch 0105); the world-data half is named below

Live quests **26674** (31 hits) and **26720** (47 hits) carry the detail *"no usable ITEM_CLASS_QUEST
on-use item for the quest's incomplete monster/gameobject objective"*: the bot is on the quest and
holds an incomplete objective that needs an item-use, but cannot get the item. Patch 0077 covers
*accepting* a quest from an item; nothing covers obtaining the item an objective needs. Item 46
(quest 26209's homeless-NPC clues) is the same family.

**Verdict: the bucket was mislabelled, and the labelling was ours.** The `quest_item_missing` rows are `use` steps
whose item **is in the bot's bags** - it is the quest's own *provided* source item (`quest_template.StartItem` +
`quest_template_addon.ProvidedItemCount = 1`: `Player::GiveQuestSourceItem` hands it out at accept and
`TakeQuestSourceItem` takes it back at turn-in, and nothing else drops, sells or creates it). What is missing is the
**objective's target**, and `DoUse` reported that as an item defect because it resolved the item first, looked for a
target second - and resolved the *quest* from `state.CurrentQuest`, which a guide that interleaves quests gets wrong.

| quest | rows/hits (live 23:40Z) | the item | why nothing can credit it | verdict |
|---|---|---|---|---|
| **26674** Mistmantle's Revenge | 4 / 73 | 59363 Mistmantle Family Ring (`StartItem`) | objective 315 Stalvan Mistmantle: **0 spawns**; the ring's on-use 82029 is `SEND_EVENT` 25759 with 0 `event_scripts` rows | data_gap + ours (detail) |
| **26720** A Curse We Cannot Lift | 3 / 82 | 60206 Harris's Ampule (`StartItem`) | objective 43860 Lurking Worgen Kill Credit: 0 spawns, no `KillCredit1/2`, no SAI, the ampule's 82058 is a bare DUMMY | data_gap + ours (the censer step charged here) |
| **26391** Extinguishing Hope | 1 / 7 | 58362 Milly's Fire Extinguisher | objective 42940 has 12 spawns + SAI `SPELLHIT 80208 -> CALL_KILLEDMONSTER` | already fixed (0015/0046) |
| **196** Raptor Prowess | 1 / 4 | `StartItem` is **0** - not an item row at all | objective 687 Jungle Stalker has 52 spawns and the bot is killing them; the row came from a `use` step charged to `state.CurrentQuest` | ours (attribution) |

**The controller fix** (patch 0105): `ResolveUseStepQuest` resolves a `use` step's quest from the **item** it names
(`GetQuestsHandingOutItem`, the reverse of `Quest::GetSrcItemId`), `guideItemId` comes from the step, and
`quest_item_missing` is recorded only when the item *is* the blocker; the give-up detail gains
`DescribeUndeliverableObjectives`. A/B on its own stack, route step 156: before, `step 156 (use) quest 0: no usable
quest item for this objective` (row written against 26674 with 25 occurrences); after, `no objective target for the
carried quest item of quest 26674: objective 253786 (creature 315) has no spawn anywhere and no creature_template names
315 in KillCredit1/KillCredit2` - the right quest, the right reason, and the two steps the ledger blamed on 26720 now
resolve to their own quests. The family's **working** member still credits through the same path (regression + proof):
`used quest item 58362 (spell 80199 -> 80208) on 'Northshire Vineyards Fire Trigger' (entry 42940)` eight times ->
`26391 status 1` with objective data 8.

**The data half (not staged - it is missing TDB content) has a provable recipe**, taken from that working member:
`smart_scripts` 42940 = `SPELLHIT 80208 -> CALL_KILLEDMONSTER 42940`, i.e. *the item's on-use spell credits the
objective's entry*. The three broken quests lack exactly that: 26674 needs 315's spawn and/or `event_scripts` 25759
(the ring's `SEND_EVENT`); 26720 needs the credit wiring on 43814 keyed on the ampule's 82058, or
`creature_template.KillCredit1 = 43860`; 26777 needs the same from the censer's summoned 43925 Soothing Incense Cloud
(its real spirit 43923 exists unlinked). A slice now owns staging and verifying it (`KillCreditWiring`).

**The world-data half shipped too (2026-09-26, `local_sql_fixes/world/2026_09_26_11_world_quest_item_objective_credit.sql`,
commit `628c0f8`, the `KillCreditWiring` slice).** Scope, deliberately: **one `event_scripts` row and two
`creature_template` columns** - no spawns, no NPCs, no new templates. The file's header carries the per-row evidence;
in short:

* **26674**: the ring's on-use 82029 is `SEND_EVENT` 25759 and `event_scripts` 25759 was missing, which killed the whole
  effect - and it is *this DB's own idiom*, proven by all **13 of 13** items whose on-use spell is a `SEND_EVENT` having
  such a row, every one carrying `command 8` (`SCRIPT_COMMAND_KILL_CREDIT`). The row now credits 315. Verified live on the
  slice's stack (`used quest item 59363 (spell 82029) on 'Stalvan Mistmantle' (entry 315) for quest 26674 [guide]` ->
  objective 1, COMPLETE) - with the caveat below.
* **26720**: the *spawned* Lurking Worgen (43814) now names the credit placeholder its objective uses (`KillCredit1 =
  43860`), the same way 26778/26779's real creatures name theirs - **and** it had `UNIT_FLAG_IMMUNE_TO_PC`, so
  `IsValidAttackTarget` refused a player: the before-log is the bot *interacting* with it every tick (the friendly
  branch, crediting nothing), which is why wiring the credit alone would not have helped. One bit cleared
  (`IMMUNE_TO_NPC` kept - it only stops NPC attackers). After: the bot attacks, kills, and `turned in quest 26720`.
* **26777**: the spawned Forlorn Spirit (43923) names its placeholder (43930); after the row the bot kills spirits at the
  objective point and the objective reaches **5/5**, quest COMPLETE.

**One nuance it left open, honestly:** 26674's credit fires only if the objective's creature *exists* - the delivered row
is just the `event_scripts` credit, and the working rows of the family pair the credit with `command 10`
(`TEMP_SUMMON_CREATURE` of the same entry, retail's shape for 'the item makes the quest target appear'). The slice chose
the smallest wiring and demonstrated the credit with a test-fixture spawn; if 26674 should be completable on the live
world, adding `command 10` for 315 to that row is the one-line follow-up.
**Same family, no live row yet** (the item's own spell *creates* the objective, so no target can exist before the item
is used, while the item path requires one): 22693 -> 8490 (`SUMMON` 16364 == the objective), 44889 -> 13545 (`SUMMON`
33000), 44959 -> 13576 (`KILL_CREDIT2` 33165), 22955 -> 9294 (`KILL_CREDIT` 88791). None is in a band the pool runs;
when one is reached the item path should use such an item at the bot's own position rather than look for a target that
does not exist yet.
### 63. The Trader's Gilded Brutosaur summons with no vendors (reported live, new 2026-09-26) — ✅ shipped 2026-09-26 (world SQL `2026_09_26_03`, live)

**Observation (user, live client):** summoning the *Trader's Gilded Brutosaur* (spell **465235**) mounts the
player on the brutosaur, but the two passengers retail seats on it never appear - no auctioneer, no mail courier.
So the mount is a plain mount instead of a mobile auction house / mailbox.

**Our data, measured 2026-09-26 (the pre-fix state; the shipped file below changes the rows it names):**

| fact | value |
|---|---|
| `231085 Killia` (subname *Auctioneer*) | `npcflag = 0`, `VehicleId = 0` (a plain template; it would offer nothing even if seated) |
| `231086 Melanie Morten` (*Mail Courier*) | `npcflag = 0`, `VehicleId = 0` (same) |
| `vehicle_template_accessory` rows referencing either | **none** (the query returns nothing), so nothing seats them on anything |
| a *Trader's Gilded Brutosaur* creature template | **absent** - the 36 `%Brutosaur%` templates are world animals and the BfA `Caravan Brutosaur` vehicles (VehicleId 5786/5817/6234/6372/6433/6450); none is this mount |
| `vehicle_seat_addon` for the seat entries the SQL file uses (24814/24815) | **0 rows** |

So the vehicle the mount summons has neither a template of its own nor any seat contents - and the two NPCs that
should ride it carry no npcflag, which is why the mount is empty rather than "vendors that do nothing".

**The ids, from the client's own data** (`dev-tools/wowdb2`, 2026-09-26) - and they correct the first reading of
the `SQL Fixe.sql` block:

* `find SpellEffect --where SpellID=465235` -> `Effect 6` (APPLY_AURA), `EffectAura 78` (SPELL_AURA_MOUNTED),
  `EffectMiscValue1 = 305`, `EffectMiscValue2 = 230`. Compare the two passenger mounts that already work:
  `61447` misc1 `32640` -> `creature_template 32640` has `VehicleId 313`; `61425` misc1 `32633` -> `32633` has
  `VehicleId 312`. So the mount aura's `EffectMiscValue1` **is** the creature the core creates as the vehicle, and
  that creature's `creature_template.VehicleId` names its kit.
* So the mount's vehicle creature **is 305** - the entry the foreign file used. Its *entry choice* was faithful to
  the client after all; what makes that file un-applicable is that it rewrites 305 (and 231085/231086) column by
  column from an older build, and adds a `npc_spellclick_spells (305, 465235)` + `npcflag |= SPELLCLICK` on 305
  that the mount does not need and that would make the one *spawned* 305 (map 1, -8336 770) clickable to mount.
* `get Vehicle --id 8702` -> `SeatID1 24814`, `SeatID2 24815`; `VehicleSeat` attachments 13/14. That is the kit
  305 must name.
* Passengers: `231085 Killia` (*Auctioneer*) and `231086 Melanie Morten` (*Mail Courier*), both `npcflag 0`, both
  **unspawned** (so flags are contained): they need `UNIT_NPC_FLAG_AUCTIONEER 0x00200000` and
  `UNIT_NPC_FLAG_MAILBOX 0x04000000`.

**Shipped as `local_sql_fixes/world/2026_09_26_03_world_brutosaur_vehicle.sql`** (applied by the worldserver's own
updater; **live on the promoted stack since 2026-09-26 19:33:29** - the rows above are what the live DB now
reads): `creature_template 305.VehicleId = 8702`, the two `vehicle_template_accessory` rows (Melanie seat 0,
Killia seat 1, `summontype 6, summontimer 30000` like our working mounts), the two npcflags, and the
`vehicle_seat_addon` exits for 24814/24815. It deliberately takes nothing else from that file - no `REPLACE INTO
creature_template`, no spellclick row. Full assessment of the foreign file: *`SQL Fixe.sql` - the mount fixes* in
AGENTS.md. Verification is split: the seated passengers are server-side observable, the auction and mail *frames*
need a real client - so the summon-and-look test is the reporting user's.

**Live re-test (user, 2026-09-26):** the mount summons and is drivable, but **no passengers appear at all** -
unlike the mammoth and the yak, whose accessory NPCs *do* spawn (and then drop off: item 65). Those two therefore
prove the accessory mechanism itself works for player mounts; what differs is 305's own data. The one structural
difference found: the working mounts each carry `npc_spellclick_spells` for their vehicle creature - `32640`/`32633`
-> **61424** ("Mounts the target, limited to the outdoors, following normal vehicle rules") and `62809` ->
`122729` - and **305 has none**, which the worldserver reports at load
(`Table 'vehicle_template_accessory': creature template entry 305 has no data in npc_spellclick_spells`). The row
is in the file (spell 465235, the same "mount as a vehicle" kind of spell the working mounts name).

**Outcome (live, user, 2026-09-26):** with that row in, the two passengers **do spawn** - the loader's warning was
not cosmetic and the row was the missing piece. Two follow-ups came out of the same test:

* they appeared **on the ground** instead of riding the seats - the identical symptom the mammoth and the yak show,
  so that half is item 65 (the upstream seat/attachment bug), not this data;
* they did **not** despawn when the player dismounted, and that one *was* ours: the rows carried `minion = 0`
  (copied from the foreign file) while **every** working passenger mount carries `minion = 1`, and the core's own
  description of the column (`Vehicle::InstallAccessory`) is that a minion's fate is bound to the vehicle -
  "will despawn when the vehicle despawns". Set to 1 and reloaded (live rows verified `minion 1`, seat 0/1,
  summontype 6, summontimer 30000).

The mount's data is now column-for-column the shape of the three working passenger mounts - and the remaining
symptom is **not** data. Re-test (user, 2026-09-26, after `minion 1`): the passengers still spawn, still stand on
the ground, and still **do not despawn** when the player dismounts, while the yak's and mammoth's do (after a short
delay). Where the investigation landed, with the evidence:

* **They are installed.** `Logger.entities.vehicle = 2` recorded `Vehicle (Player-1-00000002, Entry 305):
  installing accessory (Entry: 231086) on seat: 0` and `231085` on seat 1 - the same form as the yak's and the
  mammoth's lines, no error after them.
* **The seats are equivalent.** `VehicleSeat` 24814/24815 (kit 8702) and 11333/11334 (the yak's kit) are identical
  in `Flags` (-570392561), `FlagsB`, `FlagsC`, `PassengerAttachmentID` (-1) and the enter-arc fields; only the
  attachment ids differ (13/14 vs 15/14).
* **The rows are equivalent.** `minion 1` (was 0 - see above), `summontype 6`, `summontimer 30000`,
  `RideSpellID NULL` - exactly `32640`/`32633`/`62809`.
* **What is left is the seating, and it is a core/data-semantics gap.** `VehicleJoinEvent::Execute`
  (`Vehicle.cpp`) refuses to finish a board unless the vehicle base carries a `SPELL_AURA_CONTROL_VEHICLE` aura
  **cast by the passenger** - and that is what `npc_spellclick_spells.spell_id` is for. The working mounts point at
  **61424** ("Mounts the target, limited to the outdoors, following normal vehicle rules") and **122729**; our row
  points at **465235**, which is the mount's own `SPELL_AURA_MOUNTED` aura, not a ride aura. A passenger that never
  enters a seat is never removed by the vehicle's uninstall, so its fate is not bound and `minion 1` has nothing to
  act on - which is exactly the two observed symptoms: it stands where it was summoned, and it stays.

**Then the user pointed at the right place: `SQL Fixe.sql`'s Brutosaur rows, read field by field** (its own
`VehicleId` is **8702** too - independent confirmation of the kit I derived - and its `npc_spellclick_spells` row is
the same `(305, 465235, 1, 0)`). What it has and we did not is **`SMART_ACTION_ENTER_VEHICLE`**:

| row | meaning |
|---|---|
| `231085`/`231086`, `SMART_EVENT_UPDATE (60)` 1 s, `SMART_ACTION_ENTER_VEHICLE (155)` seat 1 / 0, target `OWNER_OR_SUMMONER (23)` | "every second, enter my summoner's vehicle at seat N" - a server-side board that does not need the ride aura at all |
| `231085`/`231086`, `SMART_EVENT_HAS_AURA (23)` 465235 -> `SMART_ACTION_FORCE_DESPAWN (41)` 1000 ms | its despawn workaround, needed only because its rows run `minion = 0` |

Adopted: the two `ENTER_VEHICLE` rows (with the seats aligned to our own accessory rows - the file's AI and its
accessory rows disagree on the seat mapping). Deliberately not adopted: the `FORCE_DESPAWN` pair (we keep
`minion = 1`, so a genuinely seated passenger's fate is bound and the vehicle's uninstall does the work), its
`npcflag |= 0x01000000` (SPELLCLICK) on 305 (that is for riding the *spawned* 305 as an NPC), and its
`summontype 3 / 600000` (our rows mirror the three working mounts: `6 / 30000`).

**And the row was inert without its enabler** (third field taken from that file): our `creature_template` rows for
231085/231086 carried `ainame = ''`, so the worldserver skipped them at every boot -

```
SmartAIMgr::LoadSmartAIFromDB: Creature entry (231085) is not using SmartAI, skipped loading.
SmartAIMgr::LoadSmartAIFromDB: Creature entry (231086) is not using SmartAI, skipped loading.
```

- so `SMART_ACTION_ENTER_VEHICLE` never executed and the passengers never boarded. `ainame = 'SmartAI'` is now set
for both (the file's rows carry it for the same reason); this boot logs no such line for either entry.

**Verified working live (user, 2026-09-26):** the passengers now spawn, **mount to their seats correctly**, and
**despawn after a dismount** - consistently. So the recipe is settled and all three parts are load-bearing:
`creature_template 305.VehicleId = 8702` (the kit), `npc_spellclick_spells (305, 465235, 1, 0)` (so the accessory
is installed at all), the two `vehicle_template_accessory` rows with `minion 1` (the fate binding), and the
passengers' own **`SMART_ACTION_ENTER_VEHICLE` + `ainame = 'SmartAI'`** (the boarding that the install cannot
complete here). Notably the AI-driven board also places them *correctly*, which the automatic one does not - see
item 65, where that is now the lead for the mammoth and the yak.

Original options, should the AI row not be enough:
1. find this client's ride spell for creature 305 (a `SpellName.db2` name search; `hotfixes.spell_name` carries only
   overrides and does not name any of 61424/122729/465235) and point the spellclick row at it;
2. if no such spell exists in this client - plausible for a store mount whose passengers retail seats entirely
   server-side - the seating needs a small **core** change (`Vehicle::InstallAccessory` gaining the control aura it
   is missing, or seating directly), i.e. a patch, not data;
3. accept it: the passengers spawn and are usable while mounted, and they persist after a dismount.

**The clean fix** (the client's own data decides the ids; the working mammoth/yak rows are the template) - the
plan as it stood before the file shipped; the shipped file follows it except step 1, because 305 *is* the
creature the spell creates:

1. Resolve the vehicle creature the spell/aura actually summons - client DB2 (`Vehicle` / the spell's effects),
   readable with `dev-tools/wowdb2` - and give *that* entry a `creature_template` row if TDB lacks it
   (`VehicleId`, `IconName 'vehichleCursor'`, faction, flags as retail has them). **Resolved: that creature is
   305** (the spell's `EffectMiscValue1`), so the shipped file gives *305* the kit instead of adding a template;
   what it does **not** take from the foreign file is the `REPLACE INTO` of 305's other columns or its
   `npc_spellclick_spells` row.
2. `vehicle_template_accessory` for that entry -> `231085` (auctioneer seat) and `231086` (mail seat), using the
   `summontype 6, summontimer 30000` shape our working passenger mounts use (`32633`, `32640`, `62809`).
3. `npcflag` on the two passengers: `UNIT_NPC_FLAG_AUCTIONEER` (2097152) on 231085, `UNIT_NPC_FLAG_MAILBOX`
   (67108864) on 231086 - without them a seated passenger still offers nothing.
4. `vehicle_seat_addon` exits for the seats the mount's *own* kit defines (confirm the seat entries from the kit;
   the file's 24814/24815 are only correct if they are that kit's).
5. Verify: summon and count the seated passengers (server-side is enough for that); the auction and mail **frames**
   need a real client, the same limitation as Chromie's timeline UI - so the client check is the reporting user's.

**Not the same defect:** the Traveler's Tundra Mammoth (32640/32633) and the Grand Expedition Yak (62809) are
already wired in our TDB (vehicles, passengers with npcflags, accessory pairings and the orient/say/despawn
SmartAI) - the Brutosaur is the one passenger mount with no data at all.

### 64. A dungeon teleport the core refuses strands the bot "in the dungeon" forever — ✅ **fixed 2026-09-26** (patches 0098 + 0099)

`LFGMgr::TeleportPlayer` moves a member in with `Player::TeleportTo`; when that returns false the core sends
`SMSG_LFG_TELEPORT_DENIED` (result `6` = `LFG_TELEPORT_RESULT_NO_RETURN_LOCATION`) but does **not** roll the member's
LFG state back, and the group advances to `dungeon` regardless. Measured in `slice-lfgverify` (5-bot party, dungeon
2356): 4 bots landed on map 2519 and `Levelbot` stayed on map 0 while `.bots dungeon status` showed it `dungeon` and
in the group. `BotLfgMgr::QueueParty` only re-queues members whose state is `NONE`, so that member is stranded - it
is never re-queued, never re-teleported, and stays outside the instance for the rest of the group's run.

**Fix (ours):** repair it from the manager - for a member whose LFG state is `dungeon` but whose live map is not the
dungeon's map, either re-teleport it or (if the teleport is refused again) drop it from the group and re-queue. The
refusal's own cause is invisible in the log (`TeleportPlayer` logs only the result, `Player::TeleportTo` has silent
`return false` guards), so the repair must log what it observed (`GetTeleportState()`, the current map, the dungeon
map) before acting - the same "name the state, don't guess" rule as the reward and mount work.

Two smaller findings from the same verification, recorded here instead of as items:

* a bot skipped because the party is already at `Bot.Dungeon.PartySize` is skipped **silently**
  (`BotLfgMgr.cpp:286`), so a surplus bot reads exactly like an ineligible one; one debug line separates them;
* the LFG teleport target is still `(x: 0, y: 0, z: 0)` (this dataset has no `lfg_dungeon_template` /
  `areatrigger_teleport` row for the Dragon Isles dungeons; roadmap items 49/52), which is why everything past
  "accepted the proposal" - including the refused-teleport repair above - is only testable once that data exists.

Verification for the LFG slice itself is complete: seven acceptance claims re-proved on the integrated tree and its
kept logs (`stacks/slice-lfgverify-logs-20260926-122636/`), including the role-check handshake - the only path that
creates one is `LFGMgr::JoinLfg`'s **group** branch (`RoleChecksStore[gguid]` is built under `if (grp)`), which is
why a solo join never produces a role check and why the manager reaches it only by re-queueing an existing group.

**Fixed 2026-09-26 (`LfgDeniedStrand`).** The LFG state is set *before* the teleport it describes
(`MakeNewGroup` puts the group in `LFG_STATE_DUNGEON`, `UpdateProposal` every member), and when
`Player::TeleportTo` returned false the core sent `SMSG_LFG_TELEPORT_DENIED` (result 6) and left everything
else as it was - so the member was counted as being in a dungeon it never entered, `BotLfgMgr::QueueParty`
only picks up `LFG_STATE_NONE` members and skips anyone in a group, and nothing teleports twice. Measured
before: 149/155 'already in LFG state dungeon (5)' / 'in a group' skip lines in two minutes, `characters.lfg_data`
= `1 2356 5` for a party standing on map 0, and zero further teleport attempts. The refusal now names what it
observed (map/position/teleport state/result - `TeleportTo`'s refusals are otherwise silent) and rolls a **bot**
out of the group the way the core rolls a member out of a dungeon run (`Group::RemoveMember` ->
`LFGGroupScript::OnRemoveMember` -> `LeaveLfg` -> `LFG_STATE_NONE`, `GROUP_REMOVEMETHOD_DEFAULT` and not `LEAVE`,
which would cast the deserter debuff on the way out of the very state the re-queue needs to reach).
`MakeNewGroup` re-looks its group up before `SendUpdate()` because the loop can now disband it.

**Decision taken by the batch owner (the slice raised it in its gaps):** the removal is a **bot's** only. A
human keeps the group - the client's `CMSG_LFG_TELEPORT` has no state precondition, so a transient refusal
(jumping, falling, dead) is recoverable by pressing the dungeon-finder eye again, and losing the group would be
worse than the strand this fixes. The diagnostic stays unconditional (patch 0099).

make a refusal visible, not impossible) and the silent surplus-vs-ineligible skip at `BotLfgMgr.cpp:286`.

**Verified live after the batch promote (2026-09-26 22:35 UTC):** no further sightings. The newest `last_seen` of the
whole fixed class is **22:31:51** - one minute *before* the cut-over - and the check at **22:50**, nineteen minutes of
fleet runtime later, found every one of `26347` (71 hits), `26779` (64), `192` (40), `26736` (59), `26720` (50),
`26778` (4) and `25235` (1) unchanged. The rows stay as the A-side record.

### 65. Mount passengers "drop off" the vehicle (mammoth, yak) - long-standing upstream, deliberately low priority (reported live 2026-09-26)

**Observation (user, live client):** on the Traveler's Tundra Mammoth and the Grand Expedition Yak the accessory
NPCs **do** spawn onto the vehicle - but they "drop off", ending up beside/under the mount instead of riding it,
while staying usable for as long as the player remains mounted. Reported as a long-existing TrinityCore bug and
explicitly **low priority**.

**Why it is worth keeping:** it is the only live proof that the accessory path works for a **player** mount, and it
pins the mechanism: `Unit::Mount(displayId, vehicleId, creatureEntry)` ->
`Unit::CreateVehicleKit(vehicleId, creatureEntry)` -> `GetVehicleKit()->InstallAllAccessories(false)` -> one
`Vehicle::InstallAccessory` per `vehicle_template_accessory` row, looked up by
`ObjectMgr::GetVehicleAccessoryList` keyed on the **vehicle creature entry** (`creature_template.VehicleId`
supplies the kit; see `SpellAuraEffects.cpp:2824`):

| mount | vehicle creature | kit | accessory rows | `npc_spellclick_spells` |
|---|---|---|---|---|
| Traveler's Tundra Mammoth | 32640 / 32633 | 313 / 312 | 32642 seat 1, 32641 seat 2 / 32638 seat 1, 32639 seat 2 | **61424** (both) |
| Grand Expedition Yak | 62809 | 2273 | 62821 seat 0, 62822 seat 1 | **122729** |
| Trader's Gilded Brutosaur (item 63) | 305 | 8702 | 231086 seat 0, 231085 seat 1 | none at first - see item 63 |

**Third observation (2026-09-26):** the *Trader's Gilded Brutosaur* shows the same drop-off - the user's
passengers spawn on the ground rather than riding - which makes three mounts with the identical symptom and
strengthens the case that it is one upstream seat/attachment path, not per-mount data.

**Not the same column:** the *despawn* half is `vehicle_template_accessory.minion` (a minion's fate is bound to the
vehicle). The Brutosaur's rows had 0 and its passengers persisted after a dismount; with 1 they are bound like the
mammoth's and the yak's (item 63). The **drop-off** above is unaffected by that column - a minion seats exactly the
same way, and all three mounts show it.

**ATTEMPTED IN THE CORE AND REVERTED (patch 0083, 2026-09-26) - a *second* board unsummons the accessory.**

The attempt: `Vehicle::InstallAccessory` additionally called `accessory->EnterVehicle(_me, seatId)` (the engine's
hardcoded ride aura with the named seat - the mechanism behind the Brutosaur's correct placement) *after* the
existing `HandleSpellClick` board. It made everything worse, live:

* the Brutosaur's passengers went back to standing on the ground;
* the mammoth's and the yak's passengers stood on the ground and **despawned immediately, even while the player
  stayed mounted**.

Cause: re-boarding an accessory that is *already* seated drives `Unit::_EnterVehicle`'s "the unit will reenter in
a new seat" path - it removes the old `SPELL_AURA_CONTROL_VEHICLE` and schedules a fresh `VehicleJoinEvent`, and
when that join does not complete, `VehicleJoinEvent::Abort` **unsummons the accessory** (the same abort path that
swallowed Hakmud when the AI bid for a seat the install had taken). So the rule this item now carries is: **board
an accessory exactly once**, and never add a board beside the existing one.

Reverted the same hour (the commit dropped from `bots`, the image rebuilt from the previous commit, the series back
to 82 patches), which restored the known-good state: the Brutosaur correct (its spellclick call *fails* - 465235 is
not a ride aura - so only its AI's board seats it), and the mammoth and the yak back to standing on the ground with
a correct despawn on dismount.

**VERIFIED LIVE BY THE USER (2026-09-26): the mammoth, the yak and the Brutosaur all work 100%** (re-confirmed the
same night after patch 0083 - all three mounted again with their vendors seated, and `DBErrors.log` carries **no**
`not a valid vehicle enter aura` line: the debug-level message is filtered entirely by the live config's
`Logger.sql.sql=5,DBErrors`, so the mount path logs nothing at all. Worth knowing when verifying a mount: enable
`Logger.entities.vehicle` for the install lines, or judge it in the client) - their vendors
spawn mounted as passengers, despawn correctly on a dismount, **and appear mounted correctly when the player logs
out while mounted and logs back in** (so the persisted-mount path is covered too, not just a fresh summon). Item
closed; the recipe is in AGENTS.md so the next passenger mount is built the same way.

**How it was fixed (2026-09-26, `2026_09_26_05_world_mount_passenger_ai_seating.sql`)** - and the answer
to "why should those two differ from the Brutosaur" is that they need not, which the client data settles. The
Brutosaur is the only correct vendor mount because the installer's board *fails* on it: `Vehicle::InstallAccessory`
boards with `Unit::HandleSpellClick`, which casts the vehicle's `npc_spellclick_spells` spell **and requires a
`SPELL_AURA_CONTROL_VEHICLE`** - and the Brutosaur's row points at `465235`, a *mount* aura, so that call returns
false and the only board is the one the passengers' own AI performs. The mammoth and the yak pointed at *ride*
spells (`61424` / `122729`), so the installer boarded them itself - and that state is what the client draws as a
mounted NPC standing on the ground. So the file:

| vehicle | spellclick spell before -> after | kind (client DB2) |
|---|---|---|
| 32633 Traveler's Tundra Mammoth (A) | 61424 -> **61425** | its mount aura (`MOUNT`, misc1 32633) |
| 32640 Traveler's Tundra Mammoth (H) | 61424 -> **61447** | its mount aura (`MOUNT`, misc1 32640) |
| 62809 Grand Expedition Yak | 122729 -> **84101** | the yak's own spell, no ride aura |
| 305 Trader's Gilded Brutosaur | 465235 (unchanged) | its mount aura - the model |

plus the six passengers' AI board rows (the Brutosaur's `SMART_EVENT_UPDATE (60, 1s)` ->
`SMART_ACTION_ENTER_VEHICLE (155, seat)` -> `SMART_TARGET_OWNER_OR_SUMMONER (23)`, `id = 10`, seats from each NPC's
own accessory row) and `ainame = 'SmartAI'` for the two yak passengers. All four mounts are now in the same state:
the installer's board fails, and exactly one board happens - the AI's. The line that failure logged
(`Spell N specified in npc_spellclick_spells is not a valid vehicle enter aura!`, once per summon, error level)
was noise representing a *legitimate* configuration, so **patch 0083 downgraded it to debug**: `Unit::HandleSpellClick`
keeps it as an error only for the `RideSpellID` case, which is a real misconfiguration. `minion = 1` on the accessory rows is untouched, so the despawn is the
vehicle-uninstall binding the Brutosaur already proves.

The vehicles are never spawned in this world, so pointing their spellclick rows elsewhere has no other effect.

**The measured cause of the misplacement, for the record:**

* the installer boarded via `Unit::HandleSpellClick`, which casts the **database's** `npc_spellclick_spells` spell.
  For a player mount that spell is a *mount* aura cast on the vehicle (mammoth `61424`, yak `122729`): it seats the
  accessory, but where the client draws a "mounted" NPC - standing on the ground beside the mount;
* the Brutosaur was the only mount with the right placement **because its call failed** - its spellclick spell
  `465235` is not a ride aura at all (`DBErrors.log`: `Spell 465235 specified in npc_spellclick_spells is not a
  valid vehicle enter aura!`, twice, once per boot) - so its passengers were seated by `Unit::EnterVehicle`, the
  hardcoded ride aura with the named seat, driven from their own AI;
* so the fix is one call: for a named seat, `accessory->EnterVehicle(_me, seatId)`. Re-seating is handled
  (`Unit::_EnterVehicle` exits the old ride first), and the spellclick call is kept for its conditions and its
  `OnSpellClick` hook so scripted creatures keep their behaviour. **Data untouched**: the mammoth and the yak stay
  exactly as TDB has them, the Brutosaur keeps its verified rows.

**TRIED AND REVERTED the data-side variant the same day - do not re-apply the recipe below.** Applying the Brutosaur's recipe to
all six mammoth/yak NPCs made things **worse**, and the user's live test says exactly why:

* the **yak** kept spawning its passengers on the ground *and lost its despawn* - the automatic install had them
  seated (which is what made `minion 1` work), and the AI's `EnterVehicle` every second unseated them, so the
  vehicle's uninstall had nothing to remove;
* on the **mammoth** only one passenger appeared at all (Gnimo; Hakmud never spawned) - `Vehicle::InstallAccessory`
  **unsummons** an accessory whose seat it cannot take ("if for some reason adding accessory to vehicle fails it
  will unsummon"), so the AI and the install were racing for the same seat.

The difference from the Brutosaur is exactly that: **nothing else seats the Brutosaur's passengers** (its install
cannot complete the join here), so the AI's board has no rival - while the mammoth and the yak are seated by the
install, and any AI re-enter fights it. So this is **not** expressible as data; the placement belongs in
`Vehicle::InstallAccessory`'s seating path, i.e. a core change. Reverted the same evening (the six `id = 10` rows
deleted, the yak's `ainame` back to empty), which restored the known-good state: both mounts spawn their
passengers on the ground again and despawn them on a dismount. Recorded for whoever picks this up - the recipe
below is what *not* to do here, and why.

**The fix is now known, from the Brutosaur (item 63, verified live 2026-09-26).** That mount's passengers
mount *and* place correctly because their seat is driven by their own AI:

```
SMART_EVENT_UPDATE (60, every 1 s)  ->  SMART_ACTION_ENTER_VEHICLE (155, seat id)  ->  SMART_TARGET_OWNER_OR_SUMMONER (23)
```
with `ainame = 'SmartAI'` on the passenger (or the rows load nowhere). The mammoth and the yak rely on the
*automatic* accessory install instead (`Unit::HandleSpellClick` from `Vehicle::InstallAccessory`), which seats them
server-side - that is why they despawn correctly - but places them wrong, which is the "on the ground" half. So
this is a **data** fix, not upstream core behaviour, and a small one:

| mount | passenger NPCs | seats | what is missing |
|---|---|---|---|
| Traveler's Tundra Mammoth | 32638 Hakmud of Argus / 32639 Gnimo (vehicle 32633); 32641 Drix Blackwrench / 32642 Mojodishu (32640) | 1 / 2 | only the `ENTER_VEHICLE` update row - all four already run `SmartAI` (measured: `ainame SmartAI`, one `source_type 0` trigger row each) |
| Grand Expedition Yak | 62821 Mystic Birdhat / 62822 Cousin Slowhands (62809) | 0 / 1 | both parts - measured: `ainame` **empty** and **zero** `smart_scripts` rows, so the yak's passengers have no AI at all |

One `UPDATE`-event `ENTER_VEHICLE` row per NPC (a free `smart_scripts.id`; the mammoth NPCs already carry rows, the
yak's carry none), plus `ainame = 'SmartAI'` for the two yak passengers. **Do not ship this** - see the reverted attempt at the top of this item. **Not applied**: the user called this low priority, and it touches two
mounts that currently despawn correctly - the recipe is recorded so it is a small change whenever it is wanted.

### 66. A worldserver shutdown with bots in the world asserts in `Object.h:411 GetMap` (pre-existing, low priority; live evidence 2026-09-26)

**Observed live** (this stack, twice - once per restart, `docker logs wowmidnight-worldserver`), immediately after
`Halting process...` and therefore on the way *down*, not while running:

```
/home/circleci/project/src/server/game/Entities/Object/Object.h:411 in GetMap ASSERTION FAILED:
  m_currMap
Map name: 'Eastern Kingdoms' MapID: 0 X: -10797.646 Y: 311.3688 Z: 71.91743 O: 5.870207
Player-1-0000001F Entry 0
```

`Player-1-0000001F` is a **bot player** (`Entry 0` = no creature entry), and the same shape was reproduced by
`LfgVerify` in its slice at 18:53:58 *before* its binary was deployed, so it is not any one patch. `live
Server.log` has zero assertions; only stdout carries them (2 occurrences so far, both at shutdown). The process
aborts (the assert kills it) and Docker then starts it cleanly - `World initialized in 0 minutes 8 seconds` - so
the practical cost is that a shutdown is *aborted* rather than graceful, and anything the aborting shutdown had
not yet flushed is saved on the next boot instead.

**Not chased** (deliberately, low priority): the likely shape is a bot player still in a map while its session
finalises - an ordering issue around `WorldSession::LogoutPlayer` / `World::UpdateSessions` teardown vs the bot
framework's session cleanup - but the slice stack that reproduced it was torn down. If it is ever worth chasing,
the first step is a core dump or `gdb` backtrace on a purposeful stop, not reading the log for a guess.

### 67. Chromie Time's confirmation packet never reaches the client (registered `STATUS_UNHANDLED`) (new 2026-09-26) — ✅ **fixed** (0084 + 0085, client-side layers 0087/0090/0093/0095)

**The state half is verified on the user's own character:** `Amelia` (level 16) selected the `df` campaign through
Chromie's gossip in Stormwind, and `characters.chromieTimeExpansionId` reads **16** - the record `.chromietime list`
prints as `16 - df` - with her level inside the entry band (10..69). So the selection applied and persisted.

**The client half is broken, and the live log says exactly why:**

```
Prevented sending disabled opcode [SMSG_CHROMIE_TIME_SELECT_EXPANSION_SUCCESS 0x450305] to [Player: Amelia Player-1-00000002, Account: 1]
```
`Opcodes.cpp` registers the opcode as
`DEFINE_SERVER_OPCODE_HANDLER(SMSG_CHROMIE_TIME_SELECT_EXPANSION_SUCCESS, STATUS_UNHANDLED, CONNECTION_TYPE_REALM)`,
and `WorldSession::SendPacket` refuses to send any opcode whose status is `STATUS_UNHANDLED` - so the packet is
dropped for **every** client, and the client can never show or confirm the campaign the server has actually put it
in. The fix is the registration status (`STATUS_LOGGEDIN`, as the other logged-in server opcodes use) - a one-line
change shipped with this pass as patch 0084.

**Second half, found by the user's own test (2026-09-26):** with 0084 in, the *confirmation* arrives but the client
still showed **nothing** - no sound, no hourglass animation, no campaign state - because the packet that carries the
timeline block was dropped as well:

```
Prevented sending disabled opcode [SMSG_SET_CTR_OPTIONS 0x450373] to [Player: Amelia ...]
```

`SMSG_SET_CTR_OPTIONS` had the same `STATUS_UNHANDLED` registration, **and** it was marked
`CONNECTION_TYPE_INSTANCE` while a normal player has only a realm socket (`WorldSession::SendPacket` indexes
`m_Socket[handler->ConnectionType]`), so it would have been dropped a second way even at the right status. Both
fixed in patch 0085, so the block now reaches the client.

The same pass swept the whole class - every opcode the game code *constructs* (610 of them) intersected with those
registered `STATUS_UNHANDLED` (693) - and found exactly **three** such packets, all fixed in 0085:
`SMSG_SET_CTR_OPTIONS`, `SMSG_ARTIFACT_RESPEC_PROMPT`, `SMSG_TALENTS_INVOLUNTARILY_RESET`.

**Still expected to be missing after 0085:** retail also pushes the campaign's intro quests into the quest log when
a timeline is entered, and this core implements no such push - see item 71, so the quest-log additions are not a
packet problem.

**What a client can still confirm** -

**Original note on the client-side check:** what the client does once that packet arrives -
whether the campaign UI marks the active timeline and whether the CTR block applies cleanly, versus the server-side
fields `UiChromieTimeExpansionID` / `CTROptions` that patch 0065 verified. That check belongs to the reporting user
after the fix is promoted, and is the remaining "only a real client can confirm" gap this item exists for.

**Third layer, found by the user's second test (2026-09-26):** even with both packets sent, entering a campaign played no
animation. The reason is that a selection is not a packet at all - it is a **spell cast**. The client data ships one spell
per timeline whose only effect is `SPELL_EFFECT_SET_CHROMIE_TIME` with the record id in its first misc value
(`12.1.0.69875`: 832117 cata, 832121 tbc, 832122 wotlk, 832120 mop, 832118 wod, 832116 legion, 1040302 sl, 1093521 bfa,
1153218 df; plus nine misc-0 spells that leave), and the client's animation is that cast's visual. `Player::SetChromieTime`
only writes the update fields, so nothing ever played. `Player::CastChromieTimeSpell` (patch 0087) indexes the spells from
`sSpellEffectStore` once and casts the one for the record, with the field write as the fallback - used by the CMSG handler,
`.chromietime`, `.bots chromietime` and the "return to the present" gossip option.
**Fourth layer, and the one that animates (2026-09-26, patch 0090):** the data splits a selection into *two*
spells and only one has a visual. The effect-277 spell (1153218 df, 832117 cata, ...) changes the server state
and has **no** `SpellXSpellVisual` row; the record's own `SpellID` (452212 df, 325537 cata, ...) is the
client-visible half and has one. Casting only the first moved the timeline silently - a live test showed the
gossip window closing with no animation or sound. Both are cast now (verified from the client data with
`dev-tools/wowdb2`: 452212/325537 have exactly one visual row each, 1153218/832117 none).
**Fifth layer: the way back, and the breadcrumbs of the eras you left (2026-09-26, patch 0093, from two live client tests).**
Verified live, on the user's own client session (the log line for a real client switch, not a bot's):

```
Chromie Time: casting the timeline's visual spell 420123 (record 15, player Amelia)
Chromie Time: removing the incomplete 10 intro quest 60971 from the log (player Amelia)
```
and on the bot path: `casting the 'return to the present' visual spell 335595 (player Furybot)`.

**Patch 0095 closed the gap the same client test found:** the hygiene only ran where the *offer* runs, so
`return to the present` left every era's breadcrumb behind, and a *retired* one (`Player::AddQuest` fails a
breadcrumb whose target the character's level cannot reach, and a FAILED row still sits in the log and still
blocks `SatisfyQuestDependentBreadcrumbQuests` for its own target) survived even a switch. It now runs at the
top of `Player::CastChromieTimeSpell` - every explicit timeline change: FAILED goes whichever era is chosen,
INCOMPLETE goes unless it belongs to the era being entered, and the way back keeps none. Measured on the
user's own session before the fix, in one run:

```
casting selection spell 832116 for record 10 (legion)          casting selection spell 1153218 for record 16 (df)
casting the timeline's visual spell 325539                     casting the timeline's visual spell 452212
offering the era's intro quest 60971                           offering the era's intro quest 65436
casting selection spell 832116 for record 10 (back to legion)
removing the incomplete 16 intro quest 65436 from the log (player Amelia)   <- the hygiene, on a switch
offering the era's intro quest 60971
```
`Return to the present` played nothing: there is no `UIChromieTimeExpansionInfo` record for the present and every
*misc-0* selection spell has **no** spell visual (verified in the client data), so the deselect needs its own animation -
spell **335595 "Selected the Present"**, which does carry one (the user's own reference, confirmed in the data). It is a
pure visual (the state is cleared by the misc-0 selection spell), cast only so the client has something to play. And
selecting a campaign now takes the **other eras' incomplete intro quests** out of the log, matching retail: they are
*removed*, not failed, because the offer's own gate is `GetQuestStatus == NONE` - a lingering incomplete breadcrumb
would block its era's next offer.
### 68. A timeline'd character and the LFG random pool's era mask (now observable) (new 2026-09-26)

Patch 0075 restored the random-dungeon pool (the `map != -1` guard), which makes the **era mask** wired by patch
0065 finally observable: `LFGMgr::GetRandomAndSeasonalDungeons(..., chromieTimeExpansionMask)` filters the random
pool to the player's timeline, and a dungeon outside it reports `LFG_LOCKSTATUS_HAS_RESTRICTION`.

The live observation to start from: `Amelia` is in the **`df`** timeline (`chromieTimeExpansionId = 16`) and is
queued for **`Random Classic Dungeon`**. Either the mask is not biting (a defect) or the queue predates the
campaign selection (her client may have offered the entry before Chromie's option was taken). Both are worth
settling, and the answer constrains item 49's group-filling slice in one concrete way: it must not assemble a
**cross-era** group. Note also that the pool bots default to `df` (`Bot.ChromieTime.Expansion`), so a bot filling a
*Classic* queue is a deliberate exception, not an accident.

**Settled 2026-09-26 by the fill slice (`slice/slice-groupfill`, docs in `AGENTS.md` -> *The dungeon filler*).**
The mask is not a defect, and it is not limited to the random pool: `LFGMgr::GetLockedDungeons` reads it for
**every** join (`LFGMgr.cpp:1866`), so a bot in the `df` timeline is refused a Classic dungeon whether it queues
the category or one specific id - `Result: 34` in the `lfg.join` DEBUG line, i.e. `LFG_JOIN_NO_SLOTS` (0x22),
`SMSG_LFG_JOIN_RESULT checkResult: 34` at the client ("You do not meet the requirements for the chosen dungeons").
Measured in the slice's stack: dungeon 14 (Gnomeregan, era 0) refused for all six `df` bots, dungeon 2356
(Neltharus, era 9) accepted by the same bots in the same run. Amelia's own Classic queue is explained the other
way: she carries `chromieTimeExpansionId = 0` (no timeline), so no mask is read for her at all - the "her client
offered the entry before Chromie's option was taken" reading is not the reason.

Consequences, now implemented and recorded:

* the filler **selects** era-compatible bots and prints the lock status as its reason (`a Chromie Time timeline
  outside its era`), and a pool that is era-locked out of a whole random category says exactly that; it does
  **not** rewrite a bot's timeline, so a Classic wait needs the pool era-matched to the human
  (`Bot.ChromieTime.Expansion = off`, or the human queues a `df`-band category such as
  `Random Dungeon (Dragonflight)`, which an untimelined low-level character can also queue);
* two traps found while doing it: `EnsureChromieTime` returns early for a bot that already carries a timeline,
  so `Bot.ChromieTime.Expansion = off` alone does **not** clear a bot's saved
  `characters.chromieTimeExpansionId` ("Bot Chromie Time: disabled" is logged while the bots still queue as
  `df`); and `.bots chromietime <bot> off` is undone again by the very next policy sweep while
  `Bot.ChromieTime.Expansion` is set ("Bot 'Nolen' is now in Chromie Time 0 (none)" followed by
  "Bot 'Nolen' entered Chromie Time 16 (df) at level 17");
* the alternative item 68 contemplated - "make the bots' timeline follow the human's" - was **not** taken: it
  would rewrite a bot's questing era for the sake of a queue entry, the operator already has the knob, and the
  cross-era constraint is the finder's own policy.

### 69. Four of the eight Dragon Isles instances are empty - no spawn source exists in this repository (new 2026-09-26; **researched**, needs the user's call)

With the entrance rows in place (item 49/52, `local_sql_fixes/world/2026_09_26_06_...`), a party now teleports
**into** Neltharus - and finds nothing to fight: `world.creature` has **0** rows for map 2519 (and 0 for 2516, 2520
and 2527); only 2451 (Uldaman), 2515 (Azure Vault), 2521 (Ruby Life Pools) and 2526 (Algeth'ar) ship any spawns.
`DungeonData` measured exactly that while verifying the entrances: after the teleport the party walked 350-1400 yd
inside the instance over plausible ground (which proves both the landing and that the instance's navmesh is there)
but had nothing to attack.

This is **content, not bot code**: creature spawns are server-side world data (`creature` +
`creature_template`), so it needs a content source - the fork's own instance SQL, another TDB release, or an
extraction project of its own. It is also what keeps item 49's next step (`BotGoal::Dungeoning`, i.e. actually
*clearing* an instance) untestable past "walk in and look around". Options: (a) accept entrances-without-mobs for
now - the LFG travel path is proven - (b) source the eight instances' spawns from the fork's data if it has them,
or (c) keep instanced content out of scope and the bots in the open world.

**Research complete 2026-09-26 (the `EmptyInstances` scout): no spawn source exists in this repository, and the
gap is four maps, not eight.** Measured per map (`world.creature` / `world.gameobject`, live):

| map | dungeon | creatures | gameobjects |
|---|---|---|---|
| 2521 | Ruby Life Pools | 306 | 70 |
| 2526 | Algeth'ar Academy | 231 | 29 |
| 2451 | Uldaman: Legacy of Tyr | 227 | 41 |
| 2515 | The Azure Vault | 225 | 19 |
| **2516** | **The Nokhud Offensive** | **0** | **0** |
| **2519** | **Neltharus** | **0** | **0** |
| **2520** | **Brackenhide Hollow** | **0** | **0** |
| **2527** | **Halls of Infusion** | **0** | **0** |

(for scale: Deadmines 421/131, Ragefire Chasm 138/60.)

The scout checked every input the DB is built from - the TDB dump (`tdb/TDB_full_world_1210.26091...`), the image's
TC updates, `local_sql_fixes/world/` (only the Northern Stranglethorn fix inserts `creature` rows, five of them on map
0), both sibling forks (stefalwow ships 145-367 B `spawnDifficulties` stubs for Neltharus/Ruby Life Pools and nothing
else; Voidspark ships bot navigation routes and C++ boss advice, no databases), the client (no `Spawn*` DB2 in the
extracted set and nothing spawn-positional among the reader's 374 tables) and the scripted-spawn sources (the whole
DragonIsles script tree has one summon, Telash's vault runes, on the already-populated 2515). So a Dragon Isles run
into Nokhud/Neltharus/Brackenhide/Halls of Infusion is a walk through an empty room **by data**, and no honest
conversion step exists to fix it from what is here.

**For the user's call, with real costs:** (a) accept it - the four dungeons are enterable and empty, and the *other*
four DI dungeons plus every classic dungeon are complete; (b) hand-author a small *test fixture* on **Neltharus**
(a handful of spawns, one world-SQL file in the established `local_sql_fixes/world/` shape) purely so the
clear-the-instance work of item 49 is testable end to end - not content, a fixture, and clearly labelled as one; or
(c) obtain a spawn source from outside the repository (an external Dragon Isles DB project, or wait for a TDB
release), which is a content project rather than a bug fix.
### 70. `wowdb2`: `LFGDungeons.db2`'s `Name` column decodes one record off — ✅ **fixed 2026-09-26** (`dev-tools/wowdb2/wowdb2/wdc5.py` + `tests/test_answer_localized_names.py`, commit `8250d77`)

Also confirmed 2026-09-26 on `SpellName`: reading it through the package returns suffixes of other strings ("fe", "Ridge", "Despawn Kleia"), i.e. the same localized-string offset is `record_size` bytes off. The numeric columns are unaffected - the effect-277 sweep that found the timeline selection spells (18 rows, `EffectMiscValue[0]` = the record id) read correctly.

Found while deriving the dungeon entrances: `wowdb2` returns the *tail* of the name - `e Hollow` for
`Brackenhide Hollow`, `alls of Infusion` for `Halls of Infusion` - i.e. the string offset resolves one
`record_size` (36 bytes) past the real start. Every *numeric* field of that table is correct (the id -> map /
difficulty pairing taken from it is what the entrance rows were built on, and it cross-checks against the core's
own log), and `Map.db2` decodes correctly, so the workaround today is to take names from `Map.db2` or the core's
log. Small, self-contained fix in `dev-tools/wowdb2` (item 51) - and worth a name assertion in its tests so a
layout drift of this kind fails loudly.

### 71. Entering a Chromie Time campaign pushes no quests (new 2026-09-26) — ✅ **shipped** (0089: a selection hands over the era's intro quest, so the log is touched; `local_sql_fixes/world/2026_09_26_08` makes it startable the ordinary way too)

Retail's campaign activation is *more* than the CTR block: the client is told the timeline (patches 0065/0084/0085)
**and** the campaign's intro quests appear in the quest log. This core implements no quest push for a timeline
change - `Player::SetChromieTime` writes the update fields, the CTR block, the conditional flags and the phasing,
and nothing touches the quest log - so a character entering the Dragon Isles campaign gets the UI state and no
quests. Reported by the user as part of "no indication at all", and recorded rather than dropped.

Doing it properly needs data this world DB does not obviously carry: which quests a campaign pushes (retail drives
it from campaign/QuestLine data and the client's own tables), plus a server-side push with the usual validity checks
(`Player::AddQuest`). Options: (a) accept it - the timeline's *effects* (content tuning, scaling, the dungeon pool,
the CTR block) do not depend on the quest log; (b) wire the Dragon Isles campaign's intro quest manually in world
SQL for each faction, if the guide/quest data supports it; (c) implement a generic per-campaign push from a small
table.

**Note on Battle for Azeroth (user's finding, 2026-09-26):** selecting that campaign offers nothing to the test
character, and that is correct - `CanTakeQuest` refuses the BfA intro (53370/53372) for a level-16 character, and
per the wowhead guide the BfA intro is expected to come from the Hero's Call board anyway. The pair exists in
this world DB with the right faction masks, so it works for a character old enough; the log line proving the
gate (zero `53370`/`53372` offers for that character) is in `logs/worldserver/Server.log`.

**Shipped 2026-09-26 (patch 0089 + `local_sql_fixes/world/2026_09_26_08_world_chromie_intro_quests.sql`).**
`Player::OfferChromieTimeIntroQuest` carries the per-era Alliance/Horde pair (record ids 5..16; both ids of
every pair validated against this world DB - 65436/65435 Dragonflight, 60545/61874 Shadowlands, i.e. the
complete nine eras, and 85026 "Where Legends are Made" exists both-faction for the kill-credit). A selection
also grants `KilledMonsterCredit(167032)`. Called from the CMSG handler, `.chromietime` and `.bots chromietime`,
never from a login restore. Verified live:

```
Chromie Time: casting selection spell 832117 for record 5 (player Nolen)
Chromie Time: offering the era's intro quest 60891 'Cataclysm: Onward to Adventure in the Eastern Kingdoms' (player Nolen)
--> Nolen | 17 | quest 60891 | status 3
```

and the world file's 18 `creature_queststarter` rows applied (`SELECT COUNT(*) ... WHERE id IN (58195,167032)`
= 18), so both Chromies are the quests' ordinary givers too.

`status 3` on that row is `QUEST_STATUS_FAILED`, and it is TC's own breadcrumb housekeeping, not a defect:
`Player::AddQuest` (`Player.cpp:15599-15606`) retires a breadcrumb whose **target quest** the character cannot
take, so a level-17 bot's Cataclysm breadcrumb (whose target quest starts far above it) is failed on arrival
while a level-appropriate character keeps it. That is exactly when a breadcrumb is useful, so the offer needs no
change; what the client draws for the retired row is still worth one look from a real client.
**Implemented 2026-09-26 (patches 0092 + 0094).** It took two gates, and the bot's own ledger detail named both in
one line: `prerequisite quest 26340 not rewarded (it is none); dependent previous quests 26340 (none): the core
wants at least one of them rewarded`. `Player::SatisfyQuestPreviousQuest` **and**
`Player::SatisfyQuestDependentPreviousQuests` now treat a prerequisite whose own race/class mask excludes the
character as satisfied (race and class only - a level band can be outgrown, a race cannot); fixing only the first
left the accept refused one gate later. `BotQuestMgr::GetBlockingPrerequisite` mirrors the rule so the controller is
never stricter than the core, and `BlockingPrerequisiteIsVariantForBot` - which *skipped* such a successor, i.e.
skipped exactly the quests this fixes - is deleted with it.

**A-side, live:** four ledger rows / **73 occurrences** for 583 (`prereq_missing`, `race 1` classes 1/2/5/8, latest
`last_seen` 21:43:00, detail exactly as quoted), against the data `583 AllowableRaces = 18446744073709551615`
(both factions) and `26340 AllowableRaces = 12261800583900083122` (Horde only).

**B-side, live (the same bot, the same quest, no injected quest state):** `Furybot` (human warrior 22, on the
Northern Stranglethorn guide) was parked, its cursor written to the guide's start and its position to the giver's
spawn, then logged in:

```
Bot 'Furybot' step 17/617 (accept) quest 583 npc 0: guide point (-11621, -70) is 0 yd away
Bot 'Furybot' accepted quest 583 (quest level 22, bot level 22)
Bot 'Furybot' step 21/617 (turnin) quest 583 npc 0: guide point (-11644, -67) is 21 yd away
Bot 'Furybot' turned in quest 583 (quest level 22, bot level 22, 380 xp)
```

A note for whoever repeats it: the compiled route interleaves both factions' families and the cursor is an index
into that interleaved array, so a hand-written cursor cannot aim at one step - setting it early and letting the
pre-filter walk is what works (it skipped to index 17 by itself, and `SkipSatisfiedSteps` keeps an accept that may
still be taken, which is why it stopped there).
**Blast radius, measured:** 137 quests are Alliance-blocked by a Horde-only prerequisite and 134 the other way, and
every one of them declares itself open to both factions - i.e. the client already offered them and only this gate
refused. A *narrower* discriminator was looked for and does not exist in this data: `26340` has no
`quest_template_addon` row at all, so there is no breadcrumb-for flag to key on.
### 73. The controller's function-static caches are not thread-safe — ✅ **fixed 2026-09-26** (patch 0096)

`BotQuestMgr.cpp` holds ten function-`static` `std::unordered_map` caches (the spawn check, the loot-source indexes, the
phased-spawn cache, the guide/starter lookups, ...), each looked up and filled without a lock. They are per-*process*
while `MapUpdate.Threads = 4` runs different maps on different threads, so two bots on two maps touching the same cache
concurrently is a data race on `std::unordered_map` - a rehash during another thread's `find` is undefined behaviour.

Pre-existing: the newest cache (`FindCreatureSpawn`, item 72) simply follows the pattern the other nine set. The cheapest
real fix is one mutex per cache or a cache keyed by map - deliberately not taken with item 72, because a controller-wide
caching change has a bigger blast radius than the bug it fixes. Recorded so it stays a choice rather than an oversight.

**Item 70, verified by the batch owner:** the reader took a localized field's string distance from the wrong
record; it now reads from the field's own offset (`string_position`/`string`). The new test fails 16 assertions
against the pre-fix reader and the whole suite is green (`Ran 24 tests ... OK`); `gen_tables.py --check` still
passes, so no layout drifted and `Map.db2`/`ItemSparse` are unchanged controls. Before/after, verbatim:
`LFGDungeons 2356` = `e Hollow` -> **`Neltharus`**, `LFGDungeons 2332/2333/3148` = `dom Dungeon (Dragonflight)` ->
**`The Azure Vault`**, `SpellName 325530` = `Ridge` -> **`Selected Pandaria`**, `SpellName 452212` = `NT]` ->
**`Selected Dragonflight`**. That last family is an independent confirmation of the Chromie work: the timeline
selection spells really are named `Selected <Era>`, and the user's own reference for the way back (335595)
is `Selected the Present`.

**Item 73, with its verification limit stated:** ten caches, one `std::mutex` each, ten insert-only hunks (so
sibling slices touching the same file merge trivially); the caches keep their semantics and no log or diagnostic
changed. A data race cannot be *proven* fixed by a run - the slice's evidence is an A/B on bot behaviour (the same
line shapes, and the bots went further than the unguarded binary) plus a two-map smoke test with `restarts=0` and
no assertion, and it says exactly that.

### 74. The client's Group Finder *list*: the read half is implemented (new 2026-09-26; **read half shipped** as patch 0104, listing half open)

The modern client's Group Finder has two halves: the **queue** (Random / Specific Dungeon, the `CMSG_LFG_*`
opcodes) and the **premade list** (`CMSG_LFG_LIST_*`). This core implements the queue (`LFGMgr`) and nothing of the
list: `CMSG_REQUEST_LFG_LIST_BLACKLIST` and `CMSG_LFG_LIST_GET_STATUS` are registered `STATUS_UNHANDLED` with
`Handle_NULL` (`Opcodes.cpp:656`, `:973`), so a live client opening that UI gets "Received not handled opcode" and an
empty window (observed on the live server 2026-09-26). No `LFGList` source exists in this tree - the `LFG_LIST` hits
are unrelated enums.

Consequence for testing: the LFG work (items 49/52/57) has to be driven through the **queue**, not the premade list.
Implementing the list is a subsystem (listings, applicants, role slots, the search-result packets), not a data or bot
change, and a bot group does not need it to queue and enter.

**Read half shipped 2026-09-26 (patch 0104, the `LfgListRead` slice).** Three new files (`LFGListPackets.{h,cpp}`,
`LFGListHandler.cpp`) plus the registrations: `CMSG_LFG_LIST_GET_STATUS`, `CMSG_LFG_LIST_SEARCH` and
`CMSG_REQUEST_LFG_LIST_BLACKLIST` are now `STATUS_LOGGEDIN` with real handlers, and - the same lesson as patch 0085 -
their three *response* opcodes were `STATUS_UNHANDLED`, which would have dropped the answers, so they are `NEVER` now.
Verified through the real dispatch path (a temporary console probe driving the packets, since no client is available):
A-side logs one `Received not handled opcode` per request and the server sends nothing; B-side sends the three
responses with 4 / 41 / 8 payload bytes, no 'not handled' and no 'disabled opcode' line. The probe was deleted before
the commit, its source kept under `stacks/slice-lfglist-logs-*/` for reproduction.

**What is honest about it:** the response layouts are *inferred* from 7.3.5/8.3.7 shapes and every byte sent is zero, so
the sizes were chosen to be tolerant of either reader (the status entry half is flagged `[INFERENCE]`, the search
result counters written so a 16- and a 32-bit reader both find theirs, the blacklist entry layout unexercised because
the list is always empty). No client was available, so 'the window responds' rests on the responses existing on the
wire plus the client's own Lua naming which event each drives - **the user's client is the only real judge**, and the
cheap check is opening the premade-list tab and seeing whether it errors or draws an empty list.

**The listing half, named by the slice:** the remaining client opcodes (APPLY_TO_GROUP, CANCEL_APPLICATION,
CONFIRM_CENSORED_ACTIVE_ENTRY, DECLINE_APPLICANT, INVITE_APPLICANT, INVITE_RESPONSE, JOIN, LEAVE, UPDATE_REQUEST) and
the server packets they need; the 7.3.5/8.3.7 `GroupFinder/LFGList{,Mgr}` + `LfgListPackets` trio is a complete
working shape to port (in-memory, keyed by the application group, no SQL), but every wire struct must be re-derived
from a 12.x sniff first - `LFGListInfoDocumentation.lua` says what the 12.x structs carry and `PacketLogFile` on the
live stack plus the user's client is the tool that gets the byte order. Two prerequisites it found: the core does not
load the `GroupFinderActivity`/`GroupFinderCategory` DB2s (`GroupFinderActivityMeta` exists in `DB2Metadata.h` but
there is no store in `DB2Stores.cpp`, though the client files are in `data/dbc/enUS`), and `CMSG_LFG_LIST_SEARCH`'s
12.x payload is unread, so nothing currently measures how long a real search request is (`LogUnprocessedTail` logs at
TRACE on `network.opcode`, compiled out of Release) - the listing slice needs that number before it can parse a query.
### 75. A prerequisite this player's race/class can never obtain still blocks (user correction, 2026-09-26)

The user's fact, with wowhead as the source: quest **583 "Welcome to the Jungle"** is takeable by **both factions**;
`PrevQuestID 26340 "The Hunt"` is the **Horde** breadcrumb and is correct as data - Alliance simply has no breadcrumb.
So the item-72 successor skip for a "race/class-variant prerequisite" is wrong for 583 (it skips a quest that is
obtainable), and the real gap is in the core:

`Player::SatisfyQuestPreviousQuest` has no race/class awareness at all - a *positive* `PrevQuestID` demands the
predecessor **rewarded**, a *negative* one demands it **in the log** - so an Alliance player is refused either way on a
Horde-only predecessor, and every quest behind such a quest is unreachable. Fix shape (not yet implemented):

* **core**: skip a prerequisite whose own `AllowableRaces`/`AllowableClasses` excludes this player (race and class only
  - a level band can be outgrown), mirroring retail's breadcrumb semantics; and
* **bot**: `BotQuestMgr::GetBlockingPrerequisite` must apply the same rule, and `BlockingPrerequisiteIsVariantForBot`
  (which currently *skips* the successor) must go, so the controller falls through to the core's own `CanTakeQuest`
  rather than being stricter than it.

Verification planned: park an Alliance bot of sufficient level at Barnil Stonepot (716, spawned) on 583's accept step
and watch it accept (the live ledger's 4 rows / 64 hits for 583 are the A-side). Data checked: `583.PrevQuestID = 26340`,
`quest_template.AllowableRaces` / `quest_template_addon.AllowableClasses` are where the masks live in this schema.

### 76. The group fill leaves its bots queued when the waiting player's session leaves — ✅ **fixed 2026-09-26** (patch 0102)

Found by the live proof of item 49's fill (2026-09-26): the manager queued **4 bots** (tank + 3 damage) for a real
player's wait, then reported `proposal 0` and `Waiting real players: none` while the four stayed queued. The release
path fires when the wait *changes state* ('The dungeon N wait of 'X' is over (old -> new); its fill is released'), so a
wait whose session leaves the sweep without a state transition - a client that cancels, disconnects or relogs - leaves
its fill queued indefinitely. Harmless in practice (a queued bot keeps questing, and the stale entries even help a
next attempt pair faster) but wrong: it holds stale role entries and can mis-report `queued N`.

Fix shape: reconcile the fill against the *current* waiting set every sweep - a fill whose waiting player is no longer
in `LFG_STATE_QUEUED` (or whose session is gone) is released with the same log line - and cover the
cancel/disconnect/relog cases explicitly. `BotDungeonMgr` (`src/server/game/Bots/`) owns this; the slice's own report
marks the inner `LeaveLfg` branch as code-verified only, so the fix should verify it end to end on a stack that can hold
a real session (the live stack can, with the user's client).

**Fixed 2026-09-26 (the `StaleFill` slice).** `BotLfgMgr` now reconciles its fills against the *current* waits every
sweep instead of waiting for a state transition: a fill whose waiting player is gone is released, one whose bots are
still in the finder's handshake is kept (the core requeues them when it resolves, and the same sweep then releases
all of them), and each release says one line. The slice reproduced the leak first with a **synthetic non-bot
`WorldSession`** - the technique worth remembering: the LFG manager only reads a session's LFG state, so a session
created without `SetBotSession(true)` and given a connected loopback socket pair (a socket-less non-bot session is
deleted by `World::UpdateSessions` on its first pass) exercises every human-side path without a client. Its A-side
log carries the *exact* signature seen live (`proposal 0`, `Waiting real players: none`, four fills stuck), and its
disconnect case shows the handshake keep then the requeue-then-release (`Readding Player-1-00000006 to queue.` ->
`Bot 'Trailbot' left the dungeon 2356 queue: the wait of 'Amelia' it filled is over.` -> `queued 0`). The second half
of the slice splits the silent `party.size() >= partySize` skip into its own **surplus** diagnostic, so an
ineligible bot and a surplus one no longer read alike. Its `.bots sim` harness was deliberately reverted before the
commit - the shipped series carries no test scaffolding.
### 77. `objective_no_credit`: a kill step with no creature of its own was skipped (new 2026-09-26, patch 0097)

The largest live non-prerequisite bucket (55 rows / 490 hits) triaged per mechanism by the `ObjectiveNoCredit`
slice. Its biggest single class is **ours**: the compiled route carries `kill` steps whose `npc_id` is NULL
(`26779` kill 492 64 hits, `192` kill 296 40 hits, `26778`, `25235`), the controller's `DoKill` saw no creature
and skipped the step outright, so the quest's MONSTER objectives were never hunted and every turn-in behind them
failed - which is why the bucket's largest entries are *turn-in* rows naming a `kill` step as the cause. The fix
resolves the quest's kill-objective creatures (`GetQuestKillTargets` / `GetKillCreditCreatures` /
`CreatureCreditsKillObjective`) and credits the creature actually killed rather than `step.NpcId`.

The slice's grouping of the whole bucket (hits / rows, live): `26347` collect 58204 71/3, `26209` objective 70/3,
`26779` turnin (kill 492) 64/3, `26736` turnin (3 MONSTER) 57/3, `26720` turnin 49/1, `192` turnin (kill 296) 40/2,
then a long tail (`26503`, `26506`, `26777`, `26674`, `26739`, `26269`, `26727`, `26781`, `26685`, `76`, `26778`,
`176`, `26569`, `5545`, `208`, ...). Its own before/after is on its stack and on a live-HEAD reproduction; the
batch-level check is the ledger: those quests' `last_seen` must stop advancing after the promote while the rows
stay as the A-side record.

**Operational note on the ledger's shape (2026-09-26):** the triage's decisions took `undecided` from 148 rows / 871
hits to **5 rows / 5 hits**, and all five are the Cape of Stranglethorn family again - `26817`/`26825`/`26826`, which
this triage decided `route_artifact`, plus `26808`/`26809`, its next links. They are *new rows*, not missed ones:
`bot_problematic_quests`' primary key is `(quest_id, reason, race, class)`, so a quest already decided reappears as a
fresh `undecided` variant the moment a bot of another race/class hits it. A later pass can sweep whole quest ids
(`UPDATE ... WHERE quest_id IN (...)`) instead of chasing variants one at a time. One of the five is interesting in
its own right: `26808`'s detail says *"prerequisite quest 26819 not rewarded (it is complete)"* - the bot finished
26819 but never handed it in, with patch 0086 live, so that chain deserves a look of its own.
**The defect, measured live** (one level-30 orc shaman, 240 s windows, same camp and weapon; the binary identity proven
with a `strings` check on the deployed binary and the version banner):

| window | what the rotation did |
|---|---|
| Elemental, unpatched | **318038 Flametongue 111 of 148 casts (75 %)** - and the step behind it, 188443, fired **0** times, 12 deaths |
| Enhancement, unpatched | 33757 Windfury **114**, and the spec's *second* imbue 318038 **0** - the first imbue monopolised the GCD |
| Elemental, patched | 318038 **0**, 188443 **58** (plus 57994 13, 462854 10, 443454 4, 462757 1) |

The observable is the weapon's own enchant, not a unit aura: after the fix item 2299's `TEMP` enchant slot read `5400 /
3 376 077 ms` (applied once, ageing), while the unpatched binary read `5400 / 3 599 195 ms` at the end of its window -
i.e. it had been refreshing the enchant every GCD. The skip line names it:
`rotation spell 318038 withholds: its weapon enchant 5400 is already on the main-hand weapon`.

**The fix** (patch 0106, `BotRotationMgr.cpp` only, +183/-8): the default gate reads
`Player::GetWeaponForAttack(...)` -> `Item::GetEnchantmentId(TEMP_ENCHANTMENT_SLOT)` and compares it against the spell's
enchant - with a bridge for the two **script-driven** imbues, because their own `SpellEffect` row is a single DUMMY with
no trigger: 33757 -> 334302 -> enchant 5401, 318038 -> 334294 -> enchant 5400.

**The class sweep** (364 rotation spells through `dev-tools/wowdb2`, effects 54 direct or via a <=4-deep
`EffectTriggerSpell` chain, plus a tooltip sweep for 'imbue'): **0** carry the enchant effect and exactly those two steps
are enchants. The other tooltip imbues (382021 Earthliving, 457481 water shield, 462757 Shield Imbue) and the rogue
poisons (2823/3408/5761/8679/315584/381637/381664) are auras whose id is their own, so the pre-existing
`HasAura(spellInfo->Id)` rule already held - checked rather than assumed, which is why no *third* rule was needed.

**The ordinary case is untouched:** a positive self-aura step (462854) still casts only as its aura drops (12/13/12/10
per window against the imbue's 95-114 before), and 192106 held at 0 casts in every window of both builds while its aura
was up.

**Left open by the slice's own gap:** the positive 'cast once while the aura is missing' half for 192106 could not be
captured - the logout / aura-row-delete / login dance raced the asynchronous logout save.
### 79. A route was loaded for **both** factions' copies of a zone (new 2026-09-26, patch 0103)

Found by the `prereq_missing` second-pass triage (`PrereqUndecided`), and the most structural defect of the day.
`BotGuideMgr::LoadRouteSteps` selected `bot_guide_step` by `source` + `guide` only, but the compiled rows of one key
can hold **both factions' copies of a zone**: Zygor registers `Northern Stranglethorn (10-70)` in the Alliance *and*
the Horde levelling file, the compiler tags every row with its `faction`, and the two copies share one `step_order`
space. `ORDER BY step_order, id` therefore interleaved them into an order that is neither copy's - **617 steps where
the zone has 310** (310 Alliance + 307 Horde), 501 vs 251 for Redridge - and, the actual harm, the interleaved order
reached a successor's `accept` *before* its prerequisite's `turnin`: route step 200 was `accept 188`, step 204 was
`turnin 186`. The controller recorded `prereq_missing` for 188, advanced, and could never take it - **a row that counts
up once per route pass forever**. It also explains the `cannot take the quest: race mask does not allow race 1` noise
seen on Alliance bots in earlier logs: they were walking to Horde-only quests from a copy that was never theirs.

The fix filters the steps by the bot's faction (`Both` always), makes the route cache per `(key, faction)`, and passes
`FactionOf(bot)` at every caller. Live A/B, same bot, same hand-written park, no injected quest state:

```
before: Bot guide chain loaded '...Northern Stranglethorn (10-70)' (zygor): 617 step(s)
        step 200 (accept) quest 188: cannot take the quest: prerequisite quest 187 not rewarded (it is none)
after:  Bot guide chain loaded '...Northern Stranglethorn (10-70)' (zygor): 310 step(s) (faction Alliance only)
        step 100/310 (accept) quest 188: no coordinate
        Bot 'Trailbot' accepted quest 188 (quest level 21, bot level 21)
```

**Confirmed on the live stack (promote `a8740efe3066`):** every route load now names one faction and none loads without
the suffix - `Northern Stranglethorn (10-70)`: **310 step(s) (faction Alliance only)** where the old binary logged 617;
Duskwood 227, The Cape of Stranglethorn 364, Thousand Needles 430 (faction Horde only) - and the log has **zero**
`race mask does not allow` lines since the restart, which was constant noise before. All 20 pool bots relogged and each
resumed its persisted route, so the loader change broke no resume.

**One consequence worth knowing:** a bot's persisted cursor was written against the *interleaved* route, so the same
step number now names a different step of the faction route (Trailbot 242 of 310, where 242 of 617 meant something
else). `SkipSatisfiedSteps` is the correctness net - it re-derives the frontier in one pass, as this boot shows - and
a cursor past the new step count falls back to step 0 by the resume path's own rule. The rows the scramble already
wrote stay in the ledger as the A-side record, which is what the decision UPDATEs were for.
**The triage itself** (148 open `undecided` rows / 871 hits / 81 quests / 31 chain heads, grouped into 14):
`route_artifact` 86 rows/583 hits (the Westfall 26209 super-chain, stale by construction since its head's world fix),
`data_gap` 29/190 (chiefly Redridge/Blackrock, below), `needs_recheck` 27/58 (old 09-25 tails no bot on the slice was
in-zone to re-observe), `bot_gap` 6/40. The decisions are replayed on the live ledger; the triage's own `fixed=1` step
is **held** at its own request - it is an inference until a Westfall bot completes 26209 and a Redridge bot 26503 live.

**Staged and placed world fix** (`local_sql_fixes/world/2026_09_26_10_world_redridge_blackrock_quest_givers.sql`,
commit `f0b1a5e`): five spawn-less Redridge/Blackrock quest givers found the same way as item 72's five -
43458/43508/43611/43733/43496 exist in `creature_template` (npcflag 2) with starter/ender relations but have **zero
`creature` rows**, so their heads can never be accepted. Since the A/B: `giver 43611 not in range` before,
`Bot 'Trailbot' accepted quest 26693` after. Two `creature_queststarter` rows go with them for the same defect one
layer down (the relation names a spawn-less entry while the spawned, same-name NPC stands on the quest's own POI).

**Left for the next pass** (the slice's gaps, verbatim intent): the 27 `needs_recheck` rows need one bot per zone
(Dun Morogh, Gnome starter, Thousand Needles, the Dragon Isles intro); the `fixed=1` half needs its live observation;
and the staged fix surfaced the next link - quest **26692**'s giver 43607 has no spawn either, the same one-line check.
### 78. A weapon imbue re-casts every GCD: its buff carries no unit aura of its own — ✅ **fixed 2026-09-26** (patch 0106)

Found by the `RotationTimer` slice while placing the Voltaic Blaze row (item 2). 33757 Windfury Weapon and 318038
Flametongue Weapon apply a *weapon enchant*, not a unit aura whose id is their own, so
`BotRotationMgr::DefaultGatesPass`'s "skip a positive spell while its own aura is up" rule never holds for them:
a bot re-casts the imbue whenever the GCD allows (measured on a level-30 shaman: 78 casts of 318038 in 235 s, 64 of 33757 in 209 s - ~20 and ~18 a minute), and because the imbue sits
high in Blizzard's priority list, every step behind it is starved - which is how a spec can look like "the rotation
does nothing" while it is in fact firing an imbue at the GCD cap.

Fix shape: the gate needs the imbue's real observable, i.e. the weapon's temporary enchant -
`Player::GetWeaponForAttack(...)` -> `Item::GetEnchantmentId(TEMP_ENCHANTMENT_SLOT)` compared against the spell's
`SPELL_EFFECT_ENCHANT_ITEM_TEMPORARY` id (the same test a human uses to know a rogue poison is up), or an
equivalent per-spell rule in the condition layer. Worth sweeping the whole class with it: any spell whose effect is
an enchant rather than an aura (poisons, sharpening stones, imbues) has the same defect, and the other classes'
rotations pay for it too.

**Load-time validation shipped (patch 0101, the `LfgTargetValidate` slice).** `LFGMgr::LoadLFGDungeons` now checks
every `lfg_dungeon_template` row's map and teleport target against the real bounds (`Trinity::IsValidMapCoord`,
`MAP_HALFSIZE - 0.5f`): a bad row is named with its dungeon, map and values, its target is ignored, and both
downstream branches were shown in one boot - dungeon 205 (Utgarde Pinnacle) rescued by its `areatrigger_teleport`
fallback, dungeon 2356 (Neltharus) named as missing from the finder's pool without one. A pristine dataset loads with
**0** complaints and the same 84 templates as the unpatched baseline, so the check is a no-op on current data and
simply cannot let the `(0,0,0)` class back in silently.

**The mechanism, confirmed line for line against the live log.** The release's condition is
`state == LFG_STATE_QUEUED && !botPlayer->GetGroup()`, and a bot that has just **accepted a proposal** satisfies both
halves: accepting does not create the group (the group appears when the proposal resolves), and `LFGMgr::RemoveProposal`
had re-queued the bots in that window. So the sweep read the four bots it had just *placed* as leftovers and called
`LeaveLfg` on each; four leaves took the group of five down to one member and it disbanded - which is why the bots had
no leader to follow and the client kept a stale party frame.

**A/B on its own stack** (a synthetic non-bot session queuing as healer, the same trick as before), reproducing the live
log's shape exactly:

```
A (unpatched):  Bot 'Everard'/'Levelbot'/'Furybot'/'Trailbot' accepted LFG proposal 2 (Proposal).
                The dungeon 2356 wait of 'Amelia' is over (now proposal, was none), but 4 bot(s) ... kept until they resolve.
                Bot 'Trailbot'/'Furybot'/'Levelbot'/'Everard' left the dungeon 2356 queue: the wait ... is over.
                The dungeon 2356 wait of 'Amelia' is over (now proposal, was none); its fill is released.
B (fixed):      ... the four accepted, then each named once:
                Bot 'Levelbot' stays in the dungeon 2356 queue: it is a bot this fill placed, and the wait of 'Amelia'
                ended in the finder's handshake (proposal), so it is not the leftover this sweep releases.
                -> no `left the dungeon ... queue` line anywhere, and the console still shows
                   `Bots: 4 logged in, 4 queued by this manager` with `| Trailbot | ... | Tank, Leader | 2356 | ... |
                   2356 (wait fill) |` for each.
```

**And the third case the slice checked:** when the wait comes back, the same bots are reused (the fill is not
re-created), and the group that resolves is *not* touched - the `MATCH! Group formed` line and the group's member rows
are intact afterwards.

**What this closes for the user:** with this patch the party survives the dungeon entry, and together with patch 0107
(the client-facing role id) and patch 0108 (a bot in an instance holds its route and follows the group), the whole
user-facing set is live - the next client run is the test, and the promote carrying all three has gone out.
### 80. The group fill gets the party right and the human's role wrong — ✅ **fixed 2026-09-26** (patch 0107)

The user (`Amelia`, level-16 paladin) queued in the Dungeon Finder **as healer**. Within seconds the fill queued four
bots and the client showed a ready proposal - with the user set to enter as **DPS**. The fill's *composition* was
correct: a healer human + 1 tank + 3 damage is a complete 5-man, and the log shows exactly that
(`Bot 'Trailbot' queued ... as Tank (roles 0x03)`, `'Everard'/'Furybot'/'Levelbot' ... as Dps (roles 0x09)`, all `to
fill the wait of 'Amelia'`). So the defect is that the human's own role did not survive into what the client was
shown - and possibly into what the core recorded for her.

Two candidate mechanisms, and the slice that owns this (`LfgRoleFill`) establishes which before fixing: the packet
the client draws that from (`SMSG_LFG_ROLE_CHECK_UPDATE`, whose window shows a role *preselected*, versus
`SMSG_LFG_PROPOSAL_UPDATE`, which carries per-member roles), and whether the fill's own joins touch the waiting
group's or the player's LFG entry (`BotLfgMgr`'s `JoinLfg`/`QueueParty`/`ApplyFill` path). The rule the fix must
satisfy: a waiting player who queued as healer is shown and recorded as healer, and the fill never modifies the
waiting group's roles.

**Still unverified from that same run:** the user stopped at the proposal, so the *teleport into the dungeon* and the
dungeon's contents remain unobserved for a real client - the next live attempt (accepting the proposal, role
cosmetics aside) closes it.

**Root cause: a units bug, not a fill bug.** The client-facing role fields were handed the finder's **internal bitmask**
while the client's own vocabulary for exactly those displays is an **id** (1 = damage, 2 = tank, 3 = healer, per
`GlobalStrings.db2`'s `ROLE_DESCRIPTION1..3`):

| field | before | what the client reads it as |
|---|---|---|
| `SMSG_LFG_PROPOSAL_UPDATE`, member role byte | `0x04` (the internal Healer mask) | an id -> `3` = healer |
| `SMSG_LFG_UPDATE_STATUS`, roles byte | `0x09` (Dps|Leader mask) | an id -> `1` = damage |

Given `4` the client found no string and drew its default label - the 'you will enter as DPS' the user saw while queued
as healer.

**The fill is innocent, and that was proved rather than assumed** (`BotLfgMgr` only reads the waiting player's and the
group's roles; its bots join through their own `JoinLfg` -> `SetRoles(botGuid)`, and `LFGQueue::FindQueueData(guid)`
resolves the *human's* entry). After the fill ran her finder roles and the group's record were unchanged (`0x04`), which
*disproves* the hypothesis this item was opened with - the fill does not touch them.

**Which packet it was, and why only the human was wrong:** `SMSG_LFG_PROPOSAL_UPDATE`, not a role check - a solo join
cannot even create one (`LFGMgr::JoinLfg` builds `RoleChecksStore[gguid]` only `if (grp)`), and the proposal's member
list stays hidden until the player responds, so only her own role was on screen.

**Traced, not changed:** `LFGMgr::CheckGroupRoles` *can* strip a member who declared several roles, to fit 1/1/3 (a
healer+damage declarer beside a healer bot ends as damage). No such member existed in the live run, so it does not
explain the symptom - recorded so nobody re-derives it.

**Tooling note the slice hit while proving it:** `GlobalStrings.db2` has no `DB2LoadInfo` in the core and no layout in
`dev-tools/wowdb2` (it wrote a throwaway reader to read `ROLE_DESCRIPTION1..3`), the same shape as item 74's
`GroupFinderActivity` gap. The live client test that closes this item is the next dungeon run, which the user will do
when back.
**The predicate, and why it cannot misfire:** the bot's map is *instanceable* (`Map::Instanceable()`, i.e. the map's own
`Map.db2` `InstanceType`) **and** the bot's own guide is not for that map. Phasing and Chromie Time are per-player state
that change neither `MapId` nor a map's InstanceType, so a bot questing in a phased open-world zone is on a world map and
is never held. The second half is not dead weight, and that was *measured*: **69 of 841 compiled guides have an
instanceable majority map** - the demon-hunter starter runs in Vault of the Wardens (1493), the garrison follower
guides in Proving Grounds (1148), the Emerald Dream campaign largely in the Emerald Nightmare (1520, 202+32 steps) - and
those keep questing, with a log line saying so. No guide has map 43 as its majority, so inside Wailing Caverns every
route is held.

**While held:** `BotQuestMgr::UpdateBot` returns *before* `MaybeSaveRouteCursor` / `SkipSatisfiedSteps` /
`UpdateRouteTravel` / `Advance` / `MoveTo` - so no step skips, no cursor writes and no world-coordinate moves (the
*damage* the live run showed, not just the walking) - and the hold's first tick stops the spline the teleport left
behind (`StopMoving`/`Clear`/`MoveIdle`). `BotAI` follows the group every tick. The finder state is only *reported*,
never tested, which is why a plain `.bots teleport` into a dungeon (state `none`) is held too: the live failure was the
map, not the queue.

**Verified** on its stack - a party made by SQL, because `.bots invite` needs a client session, with the leader a bot,
across three in-instance episodes:
`Bot 'Levelbot' is inside instance map 43 (LFG state 'none'); holding guide route '...Northern Stranglethorn (10-70)' at
step 115/310 - no step skips, no cursor write, no moves`, with the group intact afterwards (`groups` + 4 `group_member`
rows), and the leader case logging `inside instance map 43 with nobody to follow (it leads the group itself); holding
position`.

**Dependencies and gaps, stated by the slice:** the live LFG path was *not* exercised because item 81's fix had not
landed - an LFG-formed party is dissolved right after it forms, so a live reproduction shows the hold with the 'nobody
to follow' branch until 81 is in. The follow of a *moving human client* is the missing half (the path is identical and
the pre-existing `Leveling` follow already follows humans). The instance-guide exemption is code+data verified but not
run (no demon hunter was levelled into 1493). Battleground/arena maps are instanceable and would also be held+following
(untested; the framework has no BG path). Combat inside the instance still runs - only movement and the quest route
freeze.
### 81. The group fill dissolves the party it just completed — ✅ **fixed 2026-09-26** (patch 0109)

The user queued as healer, the fill produced 1 tank + 3 damage, the proposal formed, the bots accepted, and all five
entered The Wailing Caverns - and then the party fell apart server-side while the client kept a stale party frame.
Verbatim from the live log:

```
Bot 'Everard' accepted LFG proposal 2 (Proposal).      [and the other three bots likewise]
Bot 'Trailbot' left the dungeon 1 queue: the wait of 'Amelia' it filled is over.
Bot 'Furybot'  left the dungeon 1 queue: ...           [and Levelbot, Everard]
The dungeon 1 wait of 'Amelia' is over (now proposal, was none); its fill is released.
[A second round followed: the bots accept proposal 3, then
 'The dungeon 1 wait of 'Amelia' is over (now dungeon, was dungeon); its fill is released.']
```

**Mechanism** (`BotLfgMgr.cpp`'s `ReleaseResolvedFills`, the per-bot `LeaveLfg` branch): its condition is
`state == LFG_STATE_QUEUED && !botPlayer->GetGroup()`, and a bot that has **just accepted a proposal** satisfies both
halves - accepting does not create the group, the group appears when the proposal resolves. So the release reads the
bots as 'leftovers still waiting on their own' and calls `LFGMgr::LeaveLfg`, which removes them from the LFG group they
were joining; four leaves take the group of five down to one member and it disbands. The consequence the user saw: the
bots have no group, so `BotAI` finds no leader (`StopFollow`) and stands them at the instance entrance, while the client
still draws the old party frame. The group-fill slice had flagged this exact branch as *code-verified only* - 'In run C
the wait resolved by forming a group, so the inner LeaveLfg branch ... was not exercised'. The live client exercised it.

**Fix in flight** (`LfgGroupKeep`): the release must tell 'a bot it successfully placed, now part of the resolving
proposal/group' (leave it alone) from 'a genuine leftover still QUEUED on its own' (the case `LeaveLfg` exists for),
and a release firing while the wait is already `DUNGEON` must not touch the formed group. Acceptance includes a
negative case so fills cannot leak.

**Verified after the promote (2026-09-27 04:12 UTC, `880d1ba7317f`):** the fix's own signature is gone. Every new
`prereq_missing` first sighting since the give-up fix says *"prerequisite quest … not rewarded (**it is none**)"* - the
burn this item fixed produced *"it is **complete**"* statements (a quest the bot had finished one step earlier), and not
one has recurred. The fleet is questing meanwhile (`Bot 'Jonah' turned in quest 26824`, `accepted 26821`, …).

**What remains is a different, milder pattern** (new item 84): a chain of five fresh rows in the same Cape family
(`26810`, `26811`, `26812`, `26813`, `26814`, one occurrence each, `first_seen` 03:59-04:07) - a successor's accept
running while its predecessor is still *incomplete*, which is the case `RewindToPrerequisite` records only when its walk
cannot fix it (blocker not in this route, itself given up on, or already rewound once). It needs a look of its own
rather than being folded into this item's verdict.
### 83. A quest give-up burned the next quest's first step (new 2026-09-26, from the Cape chain lead) — ✅ **fixed** (patch 0110)

**The lead's own hypothesis was the wrong one, and the slice disproved it before answering.** The question was whether a
step group's rows run accept-before-turn-in. Measured on the live DB: `CHAR_SEL_BOT_GUIDE_STEPS` orders by
`step_order, id`, **12 995** `(source, guide, faction, step_order)` groups hold both an accept and a turn-in, and of the
**4 078** pairs where the accept's `PrevQuestID` is the turn-in's quest, **4 073 are turn-in-first** and only 5 are
accept-first. The Cape's ids are turn-in-first, so the order was fine - and the five accept-first groups are why the fix
still had to make that case self-heal.

**The real defect:** `BotQuestMgr::RewindToQuestObjectives`' give-up called `AdvancePastQuest` (leaving the cursor on the
first step *after* the quest's own block) **and then returned false**, so its only caller - the turn-in-timeout block -
fell through to its own `Advance()` and **moved the cursor a second time, burning exactly the next quest's first step**.
In the Cape that step is `turnin 26819`; the log shows `step 47 (turnin) timed out after 1000 ms, skipping`, and the
step after it, `accept 26808`, then recorded `prerequisite quest 26819 not rewarded (it is complete)` - a quest the bot
had finished and would have handed in one step later.

**The fix, two halves:** (A) the give-up now *reports* that it moved the cursor (`return true`), so the caller cannot
advance twice - that alone removes the skips; (B) `DoAccept`'s Prerequisite refusal now **walks back** to a prerequisite
the route still owes and whose steps sit behind the cursor (`RewindToPrerequisite`: its turn-in if the quest is COMPLETE,
its accept if NONE, its objective step if INCOMPLETE), once per prerequisite per route pass (`State::PrereqRewound`), and
writes the ledger row only if that walk cannot fix it. (B) is what makes the five accept-first groups - and any cursor
that resumes *inside* a group - self-heal instead of recording a defect.

**A caveat the slice proved rather than assumed:** the live rows' `step_index` values are the **interleaved, pre-0103**
route's numbering (the faction route numbers the same steps 10/11/15/26/46/48/52 where the stale rows say
22/23/29/51/94/96/101), i.e. the binary that wrote them predated the faction fix. The mechanism reproduces 1:1 on the
faction-filtered route, so 26808/26809 are not merely a 0103 artifact - the fix is needed on its own.
### 82. A bot inside an instance runs its open-world route — ✅ **fixed 2026-09-26** (patch 0108)

While the party stood in The Wailing Caverns (map 43), the controller kept advancing each bot's **open-world** route and
moving it toward guide coordinates on that map's other side of the world: `Bot 'Levelbot' step 76/310 (turnin) quest
26736 npc 0: guide point (-11298, -207) is 10371 yd away` and `step 131/310 (collect) quest 26746: guide point
(-11780, 105) is 10841 yd away` - Northern Stranglethorn coordinates on map 0. The movement generator aims there, the
core clamps the target to something reachable, and the bot walks to the instance's edge ('through the ground to the
dungeon exit') and parks there. It also *damaged* the route: it gave up on 26736 for the route, skipped its successor
26737, and moved `Levelbot`'s cursor from ~69/310 to ~131/310 while inside (the give-up set is in-memory per route, so
a restart clears it; the skipped steps were satisfied ones).

**Fix in flight** (`DungeonFollow`): a bot inside an instance must not run - or advance - its world route, and should
follow its group leader instead (the `BotAI` follow path exists but is gated on the `Leveling` goal, while the pool runs
`Questing`). Verified workaround in the meantime, straight from `BotAI.cpp:149`: `.bots goal <bot> leveling` makes a
grouped bot follow the leader - it was the user's setup for this run and the goals did take effect (goal 1 on map 43),
which is how the disband above became the visible cause.

**Both defects' client verification is deferred** until the user is back at the keyboard; the slices' own stack-side
A/Bs stand on their own until then.

## Session 10 (2026-09-27) - the live client run: the role popup, the in-instance follow, the buckets

Four slices landed off one live test run (Amelia, a healer, in the Dungeon Finder with four pool bots):

| slice | branch / commit | outcome | state |
|---|---|---|---|
| `LfgGroupLeader` | `slice/partyanchor` `adc8dc2a80` -> **`bots` `06bff90ec6`** | an in-instance party follows its human, not a bot leader; A/B: all four bots (the leader bot included) stepped 13 yd to land 2 yd behind the human | **DEPLOYED live** (verified: `following 'Morlune' (the group leader)` + the new `with nobody to follow` line) |
| `PrereqWalkResidual` | `slice/prereqwalk` `7efd3b4495` | the five surviving Cape `26810..26814` rows are all one root: the chain head **26809 has no creditable objective in this world DB** (no spawn for either objective, no KillCredit, no spell), so it is given up and the successors cascade; all three `RewindToPrerequisite` refusals + the given-up head's ledger reason now log | committed, not yet picked |
| `IntroQuestItemLeak` | `slice/itemleak` `f05da10f` | leaving Chromie Time left the Dragonflight intro's **provided** item (Lost Dragonscale 205456/205458) in the bags forever - the hygiene called `RemoveActiveQuest` without `Player::TakeQuestSourceItem` | committed, not yet picked |
| `DropSourceResidual` | `slice/dropsource` `7332146b40` -> **`bots` `f46ee053b2`** + outer `be124dc` | the `no_drop_source` bucket: 847 of 986 hits historical; of the 139 live, **105 hits / 8 rows are missing `creature_loot_template` rows** the client's own `creature_questitem` lists on the very creature the guide names (TDB lost the modern item when Cataclysm replaced the legacy quest) - 11 rows staged in `local_sql_fixes/world/2026_09_27_00_world_stranglethorn_quest_item_sources.sql` and **already applied live** | data half committed + live; framework half (the detail names the client's carrier) committed, needs the next restart |

**The follow, exactly (diagnosed end to end).** `BotAI`'s follow was gated `if (goal != BotGoal::Leveling)`, and the pool runs `Questing`; and it targeted the *group leader*, which the fill crowns to a **bot**. Live proof of the mechanism before the fix: switching the four to `leveling` and moving the crowned bot 40 yd made three of them walk 14 yd after it. The fix replaces the gate with "one state overrides the goal: a bot inside an instance behaves as a party member, whatever its goal is" and follows the party's **real player**. Known cosmetics kept: the crown stays on the bot (harmless - the follow no longer uses it), and the client renders that bot as *"Unknown is now the leader"*.

**The role displays are three fields with two encodings - solved 2026-09-27 (`37a3816337`).**
`SMSG_LFG_UPDATE_STATUS.RequestedRoles` is the client's **requested-roles mask** (its role buttons *are* that
mask's bits), while `SMSG_LFG_PROPOSAL_UPDATE.Players[].Roles` is a **0-based id**
(`LFG_ID_TO_ROLES = { "DAMAGER", "TANK", "HEALER" }`). The first fix applied the id to *both*: the mask field
then carried `3` = `0b11` = tank|healer (the human's buttons rendered **tank**) and the id field carried `3`,
one past the table, so the popup fell back to "Damage Dealer" (**damage**). Live bytes from the human's client:
`CMSG_DF_JOIN ... roles: 5` (healer|leader - correct), stored mask `0x05` (correct). `RequestedRoles` now sends
the mask again; `ClientRoleId` is 0-based. Verified live: her buttons hold healer+leader while queued. The
proposal popup's line still needs a proposal to confirm (blocked on item 88).

**Two traps that made a shutdown look like a crash (2026-09-27).** `Appender.Server=2,2,0,/logs/Server.log,w`
opens `Server.log` with **`w`**, so every restart erases the previous crash - two independent "worldserver crashed"
reports in this session turned out to be *shutdown* asserts (each immediately preceded by `Halting process...`),
triggered by a slice's console helper whose `timeout` sent SIGTERM and `docker attach` proxied it into the server.
Rules that follow: read `docker logs <container>` (history survives a restart) rather than `Server.log`; and treat an
assert as real only when **no** `Halting process` precedes it; and never let a `timeout`'s SIGTERM reach a worldserver
piped into by `docker attach`.

**Item 88 lead (recorded live 2026-09-27): the fill does not see a queued human whose stored state is stale.**
`characters.lfg_data` for the queueing human holds `state 5` = `LFG_STATE_DUNGEON` (`LFG.h:80`; QUEUED is 2), while
her client shows a live queue and the log shows `SMSG_LFG_QUEUE_STATUS ... state: Queued, tanks: 1, healers: 0, dps: 3`
going to her - and `.bots dungeon` prints `Waiting real players: none (no non-bot session is in LFG_STATE_QUEUED)`.
The manager's predicate is `GetState(humanGuid) == LFG_STATE_QUEUED` (`BotLfgMgr.cpp:483`/`:516`). The `healers: 0`
in her own status suggests the same entry is read in more than one place.

**Trap: `docker compose up -d --force-recreate worldserver` discards every `dev-loop.sh` deploy.** The container is
then recreated from the *image*, whose binaries are only as new as the last `./build-trinitycore.sh` run - so all the
slices' staged/deployed code silently reverts (live symptom 2026-09-27: the role fix and the follow fix that had just
been confirmed working stopped being present, and the new slot log was silent). Use `./dev-loop.sh`'s own restart
(which keeps the deployed binaries) or `./dev-loop.sh --force` to rebuild+deploy them again; only use
`--force-recreate` deliberately, and re-deploy afterwards. Identity check that settles it in one line:
`cat build/deploy/.last-worldserver.md5` vs `docker exec wowmidnight-worldserver md5sum /usr/local/bin/worldserver`.

## Verified live end to end (2026-09-27): the whole Dungeon Finder chain, a human and four bots

The human formed a **premade party of four bots** (one warrior as tank, rogue/mage/hunter as damage, herself as the
healer) and queued **Wailing Caverns** as a *specific* dungeon. Every step now works, each verified on the live
server:

1. **The role check passes with fitted roles.** The console shows `Bot 'Garth' answered the LFG role check of group
   Party-0-000000000005 with roles 0x0A (Tank, Dps)` and the three damage bots `0x08 (Dps)` - so a human's party is
   answered now (`431fed236c`). Note the composition rule still needs the party to *fit* 1/1/3: four warriors cannot
   (each declares tank), which is why the party was one warrior + three damage-only classes (item 91).
2. **The proposal is accepted by the bots** (`Bot 'Garth'/'Sparky'/'Quiver'/'Shank' accepted LFG proposal 2`) and by
   the human - **the client's eye `Enter` is the accept when the ready popup is suppressed**. All five then
   **teleported into map 43** (Wailing Caverns).
3. **The followers spread into a wedge behind her** - the live BEFORE/AFTER of `d9573c9d61`: on entry they are
   stacked for a second or two, then take their own slots in an arc. The in-instance follow itself
   (`06bff90ec6`) and the role encodings (`37a3816337`) were verified in the same run
   (`client id 2/1/0` = healer/tank/damage).

**Two things this run also settled.** A premade party gets **no ready popup** - it is offered only through the LFG
eye, whose `Enter` is the accept; the suspect is `LFGHandler.cpp:462`'s `silent = !proposal.isNew && gguid ==
proposal.group`, true for any premade party (item 92). And the party must be **selectable for the dungeon**: the
pool's own `Bot.ChromieTime.Expansion` was `df`, which **locks the classic dungeons** (and mismatches the Classic
guides the pool quests); it is now `cata`, and every roster bot's row was set to 5 to match.

**Still open from this run:** item 87 (the bots follow but do not fight - `DungeonAssist`), item 88/92 (the fill's
release, the missing popup and the client/server desync that disables `Leave Queue`), item 90 (the death loop),
item 91 (fitting a human party's roles), and a restart to apply `cata` + the staged fill fix to the live pool.

**Item 90 shipped (staged, `6b793e3183`).** A death at a guide step now counts: after **3** deaths at the same step
the bot gives the quest up for the route, skips its steps, and records a **new ledger reason `step_kills_bot`**
(`died 3 time(s) at this step`) - so the work list shows the content that kills a bot instead of a silent loop.
Before: `48` deaths in 260 s at one Duskwood spot with **zero** step timeouts (each death refreshed the step's own
budget, `KillTimeout = 60 s`), no cursor move, no ledger row. The threshold and the counter live in `BotQuestMgr`
beside `HazardAvoidCount`, and a single death still resumes the step (the slice's control). This is the pool's
Duskwood failure mode: the guide bands are wide (`Duskwood (10-70)`) while the content is 20-25, so a level-15 bot
was handed a step it cannot survive - the *selection* side of that stays open (the roadmaps band note).

### 94. A bot must take the specialization its queued role needs, and rotate for it

**Reported by the user while testing the finder (2026-09-27):** *"Garth, the warrior tank, seems to be still in a
DPS spec and not switched specializations to `Protection` despite queuing as tank. Bots queuing up as specific roles
need to switch to those roles and use the appropriate rotations for those specs to perform those tasks."*

**Why it happens.** A bot never picks a specialization: it keeps the client's **pre-spec "initial"** one for its class
(live: `Garth` warrior `primarySpecialization = 1446`, `Sparky` mage 1449, `Shank` rogue 1453, `Quiver` hunter 1448 -
against the human `Amelia` paladin `65`). Below level 10 `BotRotationMgr` falls back to the compiled **class baseline**
(patch 0014) and above it to the **class default** spec via `bot_rotation_spec` (Fury for a warrior, patch 0025-era
work) - so a bot queued as *tank* fights with a Fury priority list, no shield, no tanking kit, and the gear advisor
scores it as Fury too.

**What has to exist** (all four, or the role is cosmetic):
1. **a role -> spec map per class** - the same class-capability table the finder already uses
   (`BotLfgMgr::AllowedLfgRoles`, mirroring `LFGMgr::FilterClassRoles` from `ChrSpecialization.db2`) already knows which
   roles a class can fill; it needs the spec that fills each one (tank -> Protection, healer -> the class's heal spec,
   damage -> its dps spec). A rogue can only ever be damage - that is a property of the class, not a failure.
2. **applying the spec server-side, and it is load-bearing, not cosmetic** (the user clarified this: *"the bots don't
   just run the rotations as a spec, they need to **choose** the spec, otherwise their rotations are effectively crippled
   because they don't learn/get the spells/abilities their spec rotations require"*). The bot has no talent UI, so the
   server must set the specialization **and learn that spec's kit** - `BotRotationMgr::EnsureSpellsKnown` already teaches
   whichever rotation is selected (plus its passive proc steps, patch 0042), so today a tank learns the Fury kit and
   nothing else, and a spec-gated ability cannot be cast by a character without the spec at all. The spec must therefore
   exist **before** its rotation is selected, idempotently on a later role change (`Bot.Rotation.LearnSpells` already teaches a spec's spells, patch 0013); the
   open question is the *default talents* and the spec's passives, and whether `Player::SetSpecialization` is the right
   entry point on this branch.
3. **the rotation for that spec** - the compiled SBA lists are already per spec (`bot_rotation` holds every spec), so
   the work is selecting the *role's* spec instead of the class default, and keeping `character_bot_rotation`'s
   per-bot override authoritative when set.
4. **the gear advisor follows the spec** - `bot_gear_ruleset` is per spec already, so once the spec changes the autogear
   re-scores (a Protection ruleset wants stamina/armour, not strength/crit).

**Reference implementations, all three present on this machine** (read them for the patterns, not for code to copy):
- **`/home/accoleon/wowmidnight/Voidspark`** - a **12.x TrinityCore playerbot** (its `config/playerbot.conf` and the
  `TrinityCore-12.0.7-PlayerbotV2-EasyPack` dist), i.e. the closest to this tree; check how it picks and applies specs
  and how its rotations are keyed.
- **`/home/accoleon/WoWWrath/azerothcore-wotlk/modules/mod-playerbots`** - the AzerothCore module, the mature
  reference for role/spec/talent handling (its `RandomPlayerbotFactory` and spec/role tables).
- **`/home/accoleon/wowmidnight/stefalwow`** - the sibling fork this repo already ported Chromie Time from; check
  whether it has spec/talent handling worth taking the same way.

**Acceptance**: a bot queued as **tank** enters the instance in a tank specialization **with the speces kit actually
learned** (`character_spell`/`Bot.Rotation.LearnSpells` evidence) **and a tank-rotation cast landing** - a
`SPELL_FAILED_*` on that cast fails the test, the spec id alone does not pass it - plus that spec's rotation selection and
gear; **healer** and **damage** likewise; a class that cannot fill the role is never assigned it (the finder already
refuses that); and a bot with an explicit `.bots rotation` override keeps it. Open-world questing behaviour is
unchanged.

### 95. How `mod-playerbots` gears its bots, and what of it we should take

**Asked for by the user while testing (2026-09-27), verbatim intent:** investigate how `mod-playerbots` does bot
gearing. Their bots are advanced in that they can kill and quest, but they have **no route planning** (no Zygor-like
guides) so they take what is available; they *do* have hooks to keep bots **at a level bracket** (usually around the
player's own level), and they use **`autogear`** - granting random armour of *appropriate item level* periodically as
maintenance, or on a bot command. The user's point: *"a bot that spends its entire time questing is never going to get
tank gear, and when it fills in as tank, it will not have tank gear at all to switch to."*

**Our situation, which makes this matter.** Bots have Zygor routes (our advantage over that reference), but their gear
comes **only from loot**: `BotLootMgr` stores what drops and `BotGearMgr` equips the best of it against the compiled
Zygor weights - and after patch 0062 it also *sells* what the advisor would never wear. So a bot's wardrobe is
whatever its route dropped: a lifelong quester owns questing gear and nothing else, while `bot_gear_ruleset` is
**already per spec** - meaning the advisor would score a Protection set correctly if the bot *had* one. This is the
gear half of item 94 (the spec/rotation half): a role a bot is asked to fill needs the *items* to fill it with, not
just the rotation.

**What to investigate (local reference: `/home/accoleon/WoWWrath/azerothcore-wotlk/modules/mod-playerbots`):**
1. **`autogear`** - how their gear is *chosen* (item level vs stats vs spec), *when* it is granted (periodically, on
   level-up, on a command, on login), and whether it is a *simulated* grant (our tree's established pattern: the free
   repair, the virtual vendor) or a real item grant. Name the files and the data they read.
2. **the level-bracket hooks** - what keeps their bots near the player's level, and whether the same idea helps our
   own case: a *fill* party whose bots can be many levels apart from the human (we hit this live: a level-16 human with
   level-15-30 bots).
3. **the interaction with difficulty** - do they *equip per role* when filling as tank/healer, or does `autogear` just
   keep a generic item-level-appropriate set?

**Deliverable**: a written comparison (file paths + what each mechanism does), then a *recommendation* for us with the
cheapest first step that makes a finder-assigned role usable - e.g. a role-aware gear maintenance pass on the level-up
/ role-assignment hook, in the same simulated form as the free repair, scored by the existing per-spec
`bot_gear_ruleset`. Say explicitly what not to take from the reference (we do not want their random-content model; we
have routes).

### 96. Adopt `mod-playerbots`' dungeon/raid *strategies* (and their per-action patterns); our questing stays route-driven

**The user's framing (2026-09-27), verbatim intent:** the `mod-playerbots` bots *"definitely have strategies to act
and behave in dungeons and raids"*, but in the open world they are *"more simplistic in terms of questing than our
project"*; *"however in individual actions (pathfinding, killing monsters, specs, rotations) it might be better
developed, and we can use their patterns."*

**Why this is the natural next step.** Our in-instance behaviour is three commits old: the follow
(`06bff90ec6`), the follower spread (`d9573c9d61`) and the assist (`a034a408d1`, which attacks exactly three things -
the anchor's victim, anything attacking the anchor, anything attacking the bot - and nothing else). That is a *v1
assist*, not a role: a tank holds no threat deliberately, a healer never heals the party, nobody positions for a boss
ability, and nobody decides *where* to stand. The reference has spent years on exactly that layer - per-role and
per-dungeon strategies with triggers and actions - so taking its *patterns* is cheaper than inventing ours.

**Division of labour to respect (do not trade our strength away):**
- **keep ours**: the Zygor/compiled routes (`bot_guide_step` etc.) drive questing; that is the thing the reference
  deliberately does not have (it takes what content is available, closer to random);
- **take theirs**: the strategy/behaviour model - per-role dungeon behaviour (tank pull/threat/positioning, healer
  party healing and mana discipline, damage focusing the tank's target), *dungeon- and boss-specific* strategies and
  triggers, and whatever per-action patterns (combat movement, kiting, target selection) the investigation shows are
  more developed than ours.

**Investigate (local reference: `/home/accoleon/WoWWrath/azerothcore-wotlk/modules/mod-playerbots`; also
`/home/accoleon/wowmidnight/Voidspark`, a 12.x TrinityCore playerbot):** its strategy/trigger/action layer's shape
(files, how a strategy is attached to a bot, how triggers fire, how a role changes the set), which of it maps onto our
already-shipped pieces (`BotRotationMgr`'s per-spec lists, the assist, `BotLfgMgr`'s roles), and what we would have to
build that has no counterpart there.

**Deliverable**: a comparison with file paths, then a recommendation for our tree ordered by payoff - with the *first*
concrete step named (e.g. a healer that heals the party, or a tank that taunts off the human), and an explicit list of
what *not* to take (anything that assumes their random-content model).

### 97. Route selection must respect the content's real level (the `step_kills_bot` root cause)

Dispatched as `RouteBand`. `step_kills_bot` (shipped today) filled within 18 minutes: **16 defects / 32 hits**, every one
"died 3 time(s) at this step" - and their successors then cascade into `quest_declined` and `prereq_missing` | the live
cursors show pool bots on `Duskwood (10-70)`-style guides and Cape of Stranglethorn quests for **level-15** bots whose
content is ~16-30. Zygor's band labels (`Westfall (5-70)`) are too wide to separate that, and `bot_guide_step.level_min`
is guide-level (the same for every step). The real level is the client's **`ContentTuning` DB2** - the slice has to find
where a quest and a guide step's kill target carry their tuning id on this branch and make *selection* honour it, while
leaving the give-up machinery (the correct last resort) alone.

### 98. The hottest open rows: `prereq_missing` 26775 (132) / 26776 (125) are not skipped as a unit

Dispatched as `PrereqCascade`. Patches 0067/0068/0071 record a successor whose prerequisite was given up on (or cannot be
obtained) **once** and skip it as a unit - yet this pair re-attempts and its occurrence counts climb (both live, 06:35).
The slice names the chain, the head's reason and the exact guard that misses it, and reports how many other
`prereq_missing` rows the same fix should close.

### 99. `objective_no_credit` 26736: a handleable objective that earns nothing

Dispatched as `NoCredit26736`. Detail: `objective total 0 at the give-up after 3 rewind(s); objective 266964 (...)`. 85
open defects / 669 hits share this shape, so the slice must classify it (a credit path we never try, a wrong source, or a
data gap - earlier triage found objectives whose creature entries have no spawn anywhere and quest items with no effect
row) and fix what is ours, with the proving query if it is data.

### 100. The pool's Chromie Time policy: match the human at fill time, or pin the pool to one era?

**Asked by the user (2026-09-27), verbatim intent:** should every bot sit in **`cata`** (even though a human player may
not be), so they can join her in the right phase - or should bots default to **`df`** as normal levelling and a
mechanism **match** them to the player when they are selected to fill her group? After all there may be *more than one*
human looking for a random dungeon. A third way would be enough bots of diverse classes/specs across *different*
campaigns, which she notes would need *hundreds* of bots.

**What the evidence already says.**
- A **mixed-timeline group is refused**: the finder locks a dungeon for a member whose timeline does not cover its era
  (`LFG_LOCKSTATUS_HAS_RESTRICTION`). We hit it live - a level-16 human in `cata` could not queue **Wailing Caverns**
  while three of her bots were in `df`, and the tooltip named the bots. So *matching is mandatory* for a human to be
  joinable, not a preference.
- **Switching is cheap for a bot**: the timeline is a per-character field plus a condition re-evaluation
  (`Player::SetChromieTime`, `.bots chromietime <bot> <era>`), and a bot has no client to re-render, so a fill-time
  switch costs a field write - we did exactly this live for three bots.
- **The timeline does two jobs at once**, which is the real tension: it decides *(a)* which dungeons the finder will
  accept and *(b)* how the open world's content scales. The compiled guides are **Classic (1-70)** content, so a bot
  questing inside `df` is scaled to Dragon Isles levels (we saw the pool do it) - while a `df` bot is locked out of
  Classic dungeons. A bot can only be in one era at a time, so the interesting design keeps *both* jobs satisfied by
  switching per purpose rather than pinning the pool.

**Options to weigh (the slice's job, with the tradeoffs written out):**
1. **pin the pool to `cata`** (today's state): the pool quests its routes correctly and can join a `cata` human, but is
   invisible to a player in any other era;
2. **match at fill time** (the likely answer): the fill/role-check moment sets the bots it seats to the *human's* era,
   and the existing release path puts them back to the route's era when the wait ends - per-wait, so two humans in two
   eras are served by *different* bots (needs a timeline-aware candidate pool, and the pool size then bounds how many
   humans can be served at once);
3. **a bot per era per role** (the user's own objection: hundreds of bots) - say plainly whether the arithmetic kills it
   (9 eras x classes x roles) or whether a *small* version (one era's worth of extra bots) has merit.

Also to settle: what a human with **no timeline** (Chromie Time off, level >= 81) matches against, whether the *random*
dungeon category the human picks must be re-resolved when a bot changes era, and whether a bot should keep a human's era
after the run (so the same human can re-queue quickly) or restore immediately.

**Item 95 result (`GearResearch`, full report at `agent://GearResearch`).** What the reference actually does:
`PlayerbotFactory::InitEquipment` grants **real** items from a random pool **within 10 levels of the bot**
(`delta = min(level, 10)`), with a dice-lowered desired quality, a 25 % chance to skip a slot, and the best random
property picked per item - and the *stat* weights behind the choice come from `StatsWeightCalculator`, which reads
**`PlayerbotAI::IsHeal`/`IsTank`/`IsCaster`/`IsMelee`/`IsRanged`, i.e. the bot's *strategy* (= its spec)**. So their gear
is role-aware, but the role is the bot's *own* (fixed at creation) - **never the finder's fill role**. Their
strategy layer also assigns it (`AiFactory`: a Blood DK gets `blood`, `tank assist`, `pull`, `pull back`). Nothing of
theirs switches gear *per fill*. Recommendation adopted (dispatched as `RoleGear`):
1. **make patch 0062's sell rule role-aware** - keep an item that is an upgrade for the current spec **or for any spec
   the bot's class can be assigned by the finder** (bounded by `AllowedLfgRoles`), so the silt fix (item 43) does not
   reopen. This is a **live defect with a proof**: a Fury warrior's ruleset (72) has **no SHIELD row** while
   Protection's (73) does, so `SellSurplus` destroys exactly the gear the tank role needs;
2. **`BotGearMgr::ProvisionRoleSet(bot, role)`**, modelled on **Voidspark's deterministic generator** (not their dice):
   role -> spec from our own data, an in-memory candidate pool from `sItemSparseStore` filtered by that spec's item
   types and `RequiredLevel <= level`, scored by the existing `ScoreItem`, equipped through `TryEquipUpgrades`, never
   downgrading across quality, displaced items into the bags - and **`INVTYPE_2HWEAPON` excluded from the mainhand for
   a prot warrior/paladin** (or the generated tank gets a 2H plus an unusable shield and loses Shield Slam entirely).

**Item 92 solved (`slice/stuckqueue` -> live `097bb42301`) - three answers, one of them a real bug now fixed.**
- **The refusal was a MapDifficulty condition, not the missing teleport target**:
  `LFGMgr::TeleportPlayer -> Player::TeleportTo -> Map::PlayerCannotEnter -> Player::Satisfy`,
  `MapDifficultyXCondition 358 -> PlayerCondition 77526` whose `FailureDescription` **is** the client's yellow message
  (`MinLevel 110`, the client rendering the tuned 45). A `(0,0,0)` target alone is *not* a refusal - it teleports to the
  map origin (proved against the Dragon Isles slice, `Result: 0`).
- **Why Wailing Caverns works and Eye of Azshara does not**: the **areatrigger fallback**. Map 43 has an
  `areatrigger_teleport` entrance (`PortLocID 3605`), map 1456 has none, and the loader's `continue` left the dungeon in
  `LfgDungeonStore`: `Failed to load dungeon Eye of Azshara (Id: 2858), cant find areatrigger for map 1456` (DBErrors).
- **The Heroic was the client's own selection** (the join carried `Dungeons: 2` - 2637 The Rookery + **2858** = Eye of
  Azshara *Heroic*); the server never upgrades Normal->Heroic. The real bug: **`LFGMgr::GetLockedDungeons` never applied
  the MapDifficulty conditions**, so the finder accepted a queue for a dungeon the player could not enter and the
  refusal landed *after* the group formed. Fixed by `097bb42301` - *the finder checks a dungeon's entry gate before it
  forms the group* - which also removes the wedge that followed it.

**Item 96's findings (full report at `agent://StrategyResearch`) - the behaviour model, and a ranked plan.**
The reference's unit is a `Strategy` (a role type-mask plus default actions, triggers and multipliers); a `Trigger` is a
*polled* named predicate (per-trigger interval) that pushes `NextAction(name, relevance)` pairs; each tick evaluates
triggers, adds the strategies' default actions, and executes the first action that passes `isUseful()`/`isPossible()`,
pushing its prerequisites/alternatives/continuers - so the priority list is a **relevance-ordered graph, not an array**;
and a **`Multiplier` returning `0.0` suppresses an action**, which is how a per-instance mechanic overrides the generic
layer without special-casing it. Strategies attach in exactly two places: from the **talent tab** at construction
(`AiFactory::AddDefaultCombatStrategies`) and from **`PlayerbotAI::ApplyInstanceStrategies(mapId)`**. Ranked
recommendation (each rank is a slice-sized change, not a subsystem):
1. **a healer that heals the party, tank-first, its list authored in SQL** - the only missing behaviour that is *locally
   correct in half-measures* (correctness is the monotone predicate 'this unit is missing health'), and it helps the live
   scenario at once (the human is the tank with nobody healing her). **Dispatched as `HealerRole`**;
2. **threat discipline for the assist** (do not rip aggro off the human; a ceiling, 80 % single / 50 % AoE in the
   reference) - the cheapest change in the report, hinging on our first threat read. **Dispatched as `ThreatDiscipline`**;
3. the **tank role as a set** (taunt off a party member + threat kit + 'tank face' positioning + co-tank guard) - only
   correct as a whole, which is why it is not first;
4. generic **combat movement** (AoE avoidance + role-appropriate flee geometry), contending for the movement slot with
   the follow/assist;
5. **per-instance/per-boss strategies** with mechanic suppression - the largest payoff in the reference and the last
   thing to build (it needs 1-4 to mean anything), keyed by map id as the reference does.

**Item 100 answered (`TimewalkMatch`, full report at `agent://TimewalkMatch`) - and it is a *bounded* change, not a
policy debate.**
- **Keep `cata` as the pool's home era** (it is the only mask covering Classic, which is what both the guides and the
  populated dungeon pool are) and add a **per-wait era match** in `BotLfgMgr`: before `JoinLfg`, switch the bots being
  seated to the record covering the **target dungeon's expansion**; restore them when they leave LFG. **Dispatched as
  `EraMatch`.**
- **Do not pin the pool to `df`; do not build the bot-per-era option**: the arithmetic is **~315 bots** before the level
  ladder, so the user's own hunch was right.
- The gate is **per member and only at JOIN**: `LFGMgr.cpp:2001-2003` compares the member's
  `CtrOptions->ChromieTimeExpansionMask` with the dungeon's expansion and returns `LFG_LOCKSTATUS_HAS_RESTRICTION` (15);
  `GetCompatibleDungeons` then *erases* the dungeon, so the join comes back `LFG_JOIN_NO_SLOTS` and the fill reads it as
  `state NONE after JoinLfg`. An already-queued bot is **never re-validated**, so the era must be right *before*
  `JoinLfg` and a restore must only happen after leaving LFG.
- **The human's random category is resolved once, at her own join, against her own mask** and is never re-resolved, so a
  bot's era change neither needs nor can cause a re-resolution of the human's entry.
- **The era is not what scales the world - the Chromie-Time on/off flag is**: all nine timelines scale the old world
  identically; the specific record only changes the dungeon mask (plus 22 era-conditional world rows). That removes the
  "the guides need cata" worry from the policy question entirely: the *only* reason to care which era a bot is in is
  **which dungeons the finder will accept it for**.
- Two operational notes it produced: **the live fleet has exactly 3 healer-capable bots** (the pool is created with
  `Bot.Test.Class = 1`, and a warrior has no heal spec) - so the healer work needs a created healer; and
  `BotLfgMgr.cpp:115`'s lock wording still says *"a Chronie Time timeline outside its era"* for `HAS_RESTRICTION`,
  which commit `097bb42301` made wrong for two of its three causes (folded into `EraMatch`).

**Item 94 shipped and live (`b9b9cd2623`, deployed + verified): a queued role takes its specialization *and its kit*.**
- The role -> spec map is **derived, not a table**: `BotRotationMgr::GetRoleSpec(class, role)` walks the class's
  specializations below `INITIAL_SPECIALIZATION_INDEX` (bounding on `MAX_SPECIALIZATIONS` would make the `Initial`
  pseudo-spec a *damage* candidate) and matches with **literally the expression `AllowedLfgRoles` builds its mask from**,
  so the map cannot drift from the finder's own filter; a candidate with no compiled `bot_rotation` list is skipped
  (taking one would trade a working rotation for auto-attack). Startup log, all 13 classes:
  `Bot role -> spec map (class: role->spec): 1:Tank->protection|Dps->fury, 2:Tank->protection|Healer->holy|Dps->retribution, ...`
- **Applied through the core's own path**: there is no `Player::SetSpecialization` on this branch - it is
  `Player::ActivateTalentGroup(ChrSpecializationEntry const*)`, which sets the primary spec and talent group,
  `RemoveSpecializationSpells()` then `LearnSpecializationSpells()` (abilities, passives, stances) and mastery; **then**
  the new spec's compiled rotation spells are taught (`EnsureSpellsKnown`) **before** the rotation is selected - the
  user's "load-bearing" point, satisfied. Idempotent, in-combat deferred, below level 10 untouched, `.bots rotation`
  pin still wins. The A side reproduced the report: a warrior queued as *Tank* kept `primarySpecialization 1446` and the
  Fury rotation, casting `23881 Bloodthirst`.

**Item 97 shipped (`a88aac8edb`, deployed): route selection respects the content's *real* level - and its own result is
that this was *not* the live killer.** `quest_template.ContentTuningID` / `creature_template_difficulty.ContentTuningID`
resolved via `sDB2Manager.GetContentTuningData` give a guide's true band, and the labels lie badly (Stormsong `(10-70)`
is really **30..60**, Twilight Highlands `(30-70)` is **30..35**); selection, the chain walk and the resume path now
refuse a guide whose content starts above the bot, and a bot inside its band keeps its cursor. `Bot guide content
levels: 571 guide(s) resolved from 30300 step row(s)`.
**But the live `step_kills_bot` rows sit in guides whose band *contains* those bots' levels** (Duskwood/NST/Cape =
10..30 for level-15 bots), so this fix does not prevent them. The log names the real cause:
`attacking 'Kurzen Jungle Fighter' (entry 937, level 30 (for this bot 19), bot level 19)` - **absolute** level-30 mobs,
i.e. item 45's creature-scaling gap (`Creature::ApplyLevelScaling` passes empty flags to `GetContentTuningData`, so a
spawn keeps its absolute level instead of scaling to its viewer). That is the user's call in the core, so it is worked

NOTE (2026-09-27): the text below is about the **spawn-level** path only. Item 45 is **closed** (patch 0073): the viewer-aware path is `Creature::GetViewerScalingLevels` + `Creature::GetLevelForTarget`, which the update-block serializer samples per receiving player (`ViewerDependentValues.h:617-680`, `UpdateFields.cpp:1044-1048`). `ApplyLevelScaling`'s empty flags are what a spawn's *own* level still uses, which is correct. Re-verified 2026-09-27 on a slice stack: one `Stranglethorn Tiger` (entry 682, spawn level 30) seen by four viewers in the same phase and timeline at levels 60 / 24 / 25 / 12 with hp x4.024/0.768/0.814/0.140 and kill XP 315/123/140/75; swapping the arguments prints the same guid and levels and the update block differs only in the level dwords; three level-18 viewers are byte-identical; a viewer taken out of the timeline reverts to the spawn's own band (level 30, multipliers 1.000, XP 0) while the other stays scaled.
around bot-side:

### 101. A step whose targets are far above the bot must not be walked into

Dispatched as `StepLevelGuard`. The band check cannot see it (the band contains the bot's level), so the guard is on the
step's *targets*: resolve their absolute level (the data item 97 proved reachable) and **defer or skip** the step when
it exceeds the bot's by more than a configurable delta - *before* the first death, with the existing `step_kills_bot`
counter left as the last resort. The slice must also report what the *core* fix (item 45's empty flags) would change,
so the trade can be put to the user.

**Item 99 solved and live (`3d129f798e` + outer `ead6c1c`): the objective was "handleable" only in appearance.**
Quest 26736 *Spared from Madness* (Northern Stranglethorn) has three **MONSTER** objectives - `Rescue Berrin Burnquill`
/ `Emerine Junis` / `Osborn Obnoticus`, `quest_objectives` ids 266964-266966, `ObjectID` 43921/43920/43919 - whose credit
in retail comes from **clicking the `Kurzen Cage`** (gameobject 204828, one spawn at the guide's own coordinate). The
slice proved the entire negative space (no `creature` spawn for any of the three, `KillCredit1/2 = 0`, no matching
`smart_scripts` - its single hit was a *spell* id collision - no spell, no gameobject referencing them) and found the
root of the data half: the cage's **`AIName` was empty, so `SmartAIMgr` refused every `smart_scripts` row for it**
(`SmartScriptMgr.cpp` requires `SmartGameObjectAI`). Fixed both halves - the controller path (a spawn-less MONSTER
objective is credited by the object the guide clicks) and the world SQL - and the quest now credits and turns in.

### 103. The uncreditable-objective class behind item 99: Zygor's `click <gameobject>` lines are dropped by the compiler

The same slice measured the class, and it is large: the guide compiler **drops Zygor's `click <gameobject>##<id>` lines**
(`tools/guide-compiler/compile_guides.py:301`'s verb map plus the `:364` drop rule) - **3 702 dropped clicks** across the
26 Zygor levelling guides, naming **2 073 distinct object ids** (1 740 exist in `gameobject_template`, 333 are stale) and
**1 364 quests**. Of those, **703 have a MONSTER objective**; **660 have one with no spawn and no KillCredit**; **537 name
an object that exists**, and only **14** name one that is already scripted (the world DB holds **73 scripted gameobjects**
in total). So this is a countable, data-shaped work list: author the missing gameobject credit (the object's `AIName` + a
`smart_scripts` row, or a spawn for the objective's creature) in batches, using item 99's fix as the pattern, and close the
ledger rows the bots produce. The compiler side (carrying the click into `bot_guide_step` instead of dropping it) is worth
its own slice, because until then the controller cannot tell a click-objective from a walk-to-coordinate objective.

**Item 102 resolved by *classification*, not by invented data (`DropSourceBatch2`).** Quest 26746's item 60291 is **not**
the loot shape: `creature_questitem` names no carrier for it (a real zero, with a control row proving the table is
populated), and a 34-column `information_schema` sweep over every world column that can reference an item returns exactly
one row - the objective's own `ObjectID`. The client creates it with a single spell, **82324** ('A Lashtail Hatchling:
Create Fetish (A)', `SPELL_EFFECT_CREATE_ITEM`, target **`TARGET_UNIT_SUMMONER`**), and the chain is: the quest hands the
bot item **58165** whose on-use spell **79648** summons NPC **42736 'Lashtail Hatchling'** - which exists in the DB **with
no AI**, so nothing ever casts 82424's parent. The slice authored no loot row (that would have been fabricated data) and
the ledger rows were closed with the classification in the detail. **Dispatched as `CreateItemQuest`** (item 104).

### 104. Quest items created by a spell, not by loot: the summoned caster has no AI

The class behind 26746: a quest item that exists only because a spell creates it (`SPELL_EFFECT_CREATE_ITEM`), usually cast
by a summoned NPC or a triggered object. If the caster is unimplemented (an NPC with no `AIName`/script, as here), the
objective can never be credited and the bot records `no_drop_source` - a *misleading* reason, because there is no loot
gap at all. The slice has to (a) implement the missing cast in the data/scripting idiom (and say whether SmartAI can even
express 'on being summoned' on this branch), and (b) **sweep the class** from the DB2 spell-effect data: every quest item
created by such a spell, classified into implemented / unimplemented / reachable-another-way, with counts. Worth the
earlier reason-name check too: `no_drop_source` should probably not be the key when the item has no loot source *by
design* - a `no_credit_caster`-style key would say what is actually wrong.

**Item 95's implementation shipped (`8da9334e53`): role sets, in two bounded layers.**
- **Layer 1 - the sell rule stops destroying another seat's gear.** `BotLootMgr::SellSurplus` now keeps an item that is
  an `Upgrade || FutureUpgrade` for the **current spec or for any spec the bot's class can be seated in** (evaluated with
  the role's spec). A/B in the slice's own stack, same fixture: the **unpatched** arm sold a shield (`SHIELD is not usable
  by this class/spec` - a Fury warrior's ruleset has no shield row), the **patched** arm logged
  `keeps item 9974 (Overlord's Shield): protection gear for its Tank set (score 23.30)` while still selling the control
  wand - and the swept counts did not grow (2 sold before, 1 after).
- **Layer 2 - a seated bot is given its set**: `BotGearMgr::ProvisionRoleSet(bot, role)` (candidate pool from
  `sItemSparseStore` filtered by the spec's item types and `RequiredLevel <= level`, scored by the existing `ScoreItem`,
  equipped through the existing swap, never downgrading a worn piece, displaced items into the bags, 2H excluded from a
  prot mainhand) plus `BotGearMgr::KeepForRole`. Both are gated by the `Bot.RoleSets.*` config the slice added.
- **The two slices converged, and that is the good news**: item 94 (`RoleSpec`) and this one *independently* built the
  **same** role -> spec map - `uint32 BotRotationMgr::GetRoleSpec(uint8 charClass, uint8 lfgRole) const`, derived from
  `ChrSpecialization.db2` + `bot_rotation_spec` + the compiled rotations, skipping the `Initial` pseudo-spec - with
  identical signatures, so the integration kept one definition and the gear code calls it. **The merge conflict was the
  proof they agreed.** A class that cannot fill a role has no entry (`rogue` holds no Tank/Healer: the provision logs
  `class 4 has no spec for it` and returns 0), which is the negative control by construction.
- Self-corrected during the work: a first draft's blanket 'widen what is kept' was removed after checking
  `Player::FindEquipSlot` (`Player.cpp:9380-9386` - an explicit slot with `swap = true` returns `OFFHAND` regardless of a
  two-hander in the hands), which means a shield with a 2H *is* an `Upgrade` for the Protection seat and the widener was
  unnecessary. Layer 2's live A/B is the slice's own gap: it compiles and reaches its guards, but a full seated-bot
  provisioning run was not finished.

**Item 96's rank 1 shipped (`2a2e060db1` + outer `4971e22`): the party healer - and the first authored heal list in the
project.** A `BotRotationTarget::PartyMember` target kind with `BotRotationMgr::ResolvePartyHealTarget` (skips a dead
member, another map, out of `Bot.Heal.Range`, anyone at or above the row's `target_hp_max`, anyone carrying the row's
`target_aura_missing` aura, and anyone a party member - the human included - is already casting a heal at
(`IsHealInFlightOn`, the reference's `IsTargetOfSpellCast`); among the rest the **tank wins** (`BotLfgMgr::IsPartyTank`),
else the lowest health). The role gate is `IsPartyHealer` = the finder's healer role **or** the bot's primary spec being a
healer, both behind `ClassCanFillHealer` (a warrior can never pass). The cast reuses the existing switch, so readiness,
GCD, facing, `Dismount` and the failed-cast diagnostics all apply unchanged; the step itself is gated on
`Instanceable() && IsPartyHealer`. Anti-overheal is *visible*: `Bot 'X' heals nothing: <reason> (rotation spell S, band B%)`.

**The data half is the finding**: the compiled `bot_rotation` lists come from Blizzard's Single Button Assistant, which
ships **no heal button at all** - `compile_rotations.py` reports `SBA carried -` for every heal step it now injects
(`HEALER_STEPS`, specs 257/256/65/264/105, twelve spells verified against this build with `dev-tools/wowdb2` for a
`SPELL_EFFECT_HEAL`/`SPELL_AURA_PERIODIC_HEAL` effect), plus **14 `target_type = 3` condition rows** in
`local_sql_fixes/characters/2026_09_27_00_characters_bot_rotation_healer.sql` - and **no schema change**: both halves of
the reference's anti-overheal gate ride on existing columns. The same gap will hit any *tank* list (SBA has no
taunt/defensive priority either), so "a role" in this project means *authoring* its list, not selecting one.

**Item 100 shipped (`92ffa5ed39`, clean pick): the bounded per-wait era match.** Bots seated for a wait are moved into
the timeline whose mask covers the **target dungeon's** expansion immediately before their own `JoinLfg`, and put back
only when they leave the finder. `cata` stays the home era (the only mask covering Classic), `Bot.ChromieTime.Expansion`
keeps working, an operator's explicit timeline is never moved (a bot is movable only when its live timeline *equals* the
policy's and carries no live swap of the manager's - the residual ambiguity is stated), and a bot with no timeline is
never given one. It reads the same `expansion` value the gate reads (a new read-only `LFGMgr::GetLFGDungeonExpansion`,
rather than rebuilding it from the DB2 table), re-checks `GetLockedDungeons` *after* the move, and restores the timeline
if the dungeon is still locked - passing the bot over with the reason logged. `.bots dungeon plan` now prints
`(timeline N first)` and the era column shows `6 (back to 5)`. Its BEFORE is clean proof of the mechanism: a home-era
bot's TBC-dungeon join returns `Result: 34` (`LFG_JOIN_NO_SLOTS`) while the same bot on `tbc` queues fine, so the era was
the only blocker.

**Incident + lessons (2026-09-27, ~07:30): a stale `SELECT` on the live `characters` DB blocked the worldserver's whole
startup.** A schema re-apply a slice had committed (an idempotent `ALTER TABLE bot_guide_step ADD COLUMN gameobject_id`,
guarded by an `information_schema` check - well formed) never got its lock, so the log sat on
`Reapplying update "2026_09_24_01_characters_bot_guide_step.sql"` for minutes, `Bot pool brought ...` never appeared and
**the fleet read 0 online**. Diagnosis was one query - `information_schema.processlist`, ordered by `Time` - and it showed
everything queueing on `Waiting for table metadata lock`: the worldserver's `ALTER` (552 s) and `CREATE TABLE IF NOT
EXISTS` (307 s), a `import-routes.sh` row-numbered write (365 s) and another guide-step read (360 s). The **holder** was
`select count(*) as quests_with_an_undeliverable_monster_objective ...` running **29 179 s (8 hours)** from a long-dead
session. `KILL <id>` drained the queue instantly and the startup resumed its normal sequence.
Rules that follow: **any DDL on `bot_guide_step` waits on a metadata lock held by the longest open read**, so (a) a slice
must not leave a long triage `SELECT` connected to the live DB - use a stack's DB, or close the session; (b) never run
`import-routes.sh` (which writes the live `characters` DB by design) while a worldserver is starting; (c) when a startup
stalls on an update line, read `information_schema.processlist` for `Waiting for table metadata lock` and check what the
holder is before assuming a bad migration - this one was a leaked read, not the slice's SQL.
Two operational facts worth keeping: `dev-loop.sh` warns `did not report a new startup within 180s` when this happens
(the deploy itself is fine - the *binary* was in place and md5-identical), and the pool is the last thing to come up, so
an online count of 0 during a long update is expected, not a crash.

**Item 98 solved (`d83a5146d1`, clean pick): the cascade was right - the *set's lifetime* was the bug.**
The pair **is** skipped as a unit within a pass (`giving up on quest 26773 after 3 rewind(s)` followed by
`skipping quest 26774 as well` / `26775` / `26776`), so `DoAccept`'s cascade, `AdvancePastQuest`'s successor walk and
`ClassifyTakeQuestFailure` were all doing their job. What missed is that `State::GivenUpQuests` is **cleared by
`EnsureStarted` on every login** (`BotQuestMgr.cpp:2619-2620`) **and erased by `StopBot` at logout** (`:3156-3158`), so
each relog starts the pass over: the head's rewinds re-run, every successor accept is re-entered and **every ledger row is
re-recorded**. The live evidence is exactly that shape: 8 relogs of one bot in 57 minutes, with the counts climbing by one
per relog (26775 `99 -> 105`, 26776 `92 -> 98`, 26774 `80 -> 86`, head 26773 `14 -> 19`) and no data change at all.

**The fix preserves the set with the route cursor** - `character_bot_route.giveups`, its schema carried inside the patch
(`sql/updates/characters/master/2026_09_27_00_characters_bot_route_giveups.sql`) - and restores it when that cursor is
resumed, **keeping only entries whose head+reason the ledger still holds open** (`fixed = 0`). That keeps two properties
the earlier slices established: `.bots problems fix <quest> <reason>` stays the *retry* channel (closing a row makes the
quest attemptable again), and a fresh route selection still starts clean (no stale give-ups leak into a new guide).

**The generalization worth carrying forward**: any set whose *semantics* are 'this route has given up on X' must outlive a
login, and the route cursor is where route-scoped state belongs; a `State` field that is rebuilt per session will silently
re-pay for the same work on every relog. A bot pool that logs bots in and out on reconcile is a machine for exercising
exactly that mistake.

**Tooling trap (2026-09-27): `dev-loop.sh` deploys *binaries*, not `sql/`.** A slice added a **new** schema file
(`sql/updates/characters/master/2026_09_27_00_characters_bot_route_giveups.sql`, carried inside its patch). The binary
deploy copied the new `worldserver`, whose new prepared statement selects `character_bot_route.giveups` - but the
container's `/home/circleci/project/sql` tree still came from the **image**, so the updater never saw the file, the
column never existed, and the server died at startup with
`Could not prepare statements of the Character database, see log for details.` - then **crash-looped 11 times** while the
pool stayed at 0. The fix is the documented flag: **`./dev-loop.sh --sql`** copies `sql/updates` into the container, and
the auto-updater applies new/changed files on the next start (`Applying update
"2026_09_27_00_characters_bot_route_giveups.sql"` followed by `Bot pool brought 23 of 23`).
Rules: **a slice that adds or changes a file under `sql/updates/` must be integrated with `dev-loop.sh --sql`, not just a
binary deploy** - and `Could not prepare statements of the <db> database` in the startup log means exactly that, not a
corrupt DB. (Note the local `local_sql_fixes/*` trees are bind-mounted and *do* apply without this step, which is why the
custom-dir files never needed it.)

**Item 103's compiler half shipped (`2ef1cc6f72`, outer `b133739`): a Zygor `click <gameobject>##<id>` is a step, and the
controller walks to it and uses it.** The compiler now parses Zygor's `step` blocks (was a flat per-line loop) and gives a
click line the *block's* quest and goto, since the click line itself carries neither; `click` is its own action. The object
is resolved by the `##<id>` when `gameobject_template` has it (**4 449 steps**), else by the line's own *name* when exactly
one gameobject carries it (**98**); **672 stale-id lines keep the `objective` meaning they had**, and the 7 548 no-id lines
are deliberately unchanged (1935 of those name a unique object - measured by compiling with the case allowed, then
reverted). Result: **147 862 steps -> 152 325**, with **4 547 click steps** (84 that used to compile as `objective` plus
4 379 newly emitted), re-imported into the live DB (`bot_guide_step rows: 152325`).

Schema + loader follow patch 0040's `item_id` pattern: `bot_guide_step.gameobject_id` (idempotent `ADD COLUMN`, so the
bind-mounted `local_sql_fixes/characters/2026_09_24_01_...` re-applies cleanly), `CHAR_SEL_BOT_GUIDE_STEPS` selects it,
`BotGuideAction::Click` + `BotGuideStep::GameObjectId`. The controller: `DoClick` validates the entry against
`sObjectMgr->GetGameObjectTemplate` (skips with a reason when absent), walks to the step's own point else the object's
spawn (`FindGameObjectSpawn`, the twin of `FindCreatureSpawn`), walks into `IsWithinDistInMap` and uses it through the two
*existing* paths. Two credit refinements came with it: `CreditGameObjectObjective(questId, goEntryHint)` now prefers the
**guide's own object** and falls back to `KillCreditGO` only when the quest's incomplete GAMEOBJECT objective names that
entry (with a clearer `GameObjectIsScripted || goober || questgiver` test, because a `SmartGameObjectAI` object has no
`ScriptId`); and `CreditGameObjectDeliveredObjective` credits each incomplete **spawn-less MONSTER** objective with
`Player::KilledMonsterCredit(entry, go guid)` when the object's use credits nothing - **item 99's fix, generalized**, which
is the controller half of the 537-object work list. Rejected with reasons: overloading `use` (it means 'use this ITEM' via
`step.ItemId`/`DoUse`, so the controller would have to guess which id it holds) and the no-id click name case.
Re-import discipline applied: the server was **stopped** for the import, so nothing contended for the guide tables (the
lesson from the metadata-lock incident).

### 105. The `no_starter` bucket still has 25 open rows after the gameobject-starter work

Dispatched as `StarterGaps`. `no_starter` is live (25 open / 224 hits, last seen 07:42) even though the controller has
accepted from a `gameobject_queststarter` source since patch 0052 (`BotGuideMgr::GetQuestStarterGameObject` +
`BotQuestMgr::UseGameObjectQuestSource`) and this world DB has 853 gameobject starters over 840 quests. The slice triages
the open rows by what their `detail` actually says (no relation of any kind vs a gameobject the core refuses because its
type is not `QUESTGIVER`), fixes the reachable cases (a missing relation in `local_sql_fixes/world/`, a phased-only spawn
the accept step does not phase into, a creature relation with no spawn), classifies the rest, and closes what it can.

**Also worth noting from the same read**: item 98's fix is working - the hotspot chain (26775/26776/26774) stopped
climbing at 07:24, the moment its fix was deployed - while the *fresh* growth is a different shape: `step_kills_bot`
(22 defects / 85 hits, on item 101) and a new chain `26690 step_kills_bot -> 26691 prereq_missing` whose successor the
give-up persistence should now bound.

**Item 101 shipped (`3245923aad`) - and it refuted its own premise, which is the point.** The guard works: a kill step whose
target's resolved band is above the bot is refused *before* it engages, with a new ledger reason,
`Bot 'Kuthbert' step 207 (kill) refused before engaging: target 'Darkbreak Guard' (entry 42974) is level 35 for this bot
at level 15 (Bot.Questing.MaxTargetLevelDelta = 3); giving quest 26754 up for this route (the ledger row is
'step_target_too_high')`. Controls passed: a step whose target resolves *within* the delta is fought exactly as before, and
the *same* step at level 35 executes (so it is not a blanket skip).

**But the live `step_kills_bot` rows are not a level gap at all**: the core resolves every live target to the bot's own
level (the log's `level 30 (for this bot 19)` means an absolute 30 *scaled to 19 for it*), so no target-level guard can
close them - and the slice says so plainly. Its own live observation matches the log: the pool dies to a *pack* of scaled
content (one `Kurzen Jungle Fighter` at a time, repeatedly), so the lever is **threat/damage of what it fights, not its
level**. The guard's remaining live domain is a bot *outside* Chromie Time, where nothing scales.

### 106. The live `step_kills_bot` rows are a *pack-threat* problem, not a level problem

Follow-on from item 101's refutation, and the item that actually closes those rows. The evidence to build on: a bot whose
target is *correctly scaled* for it still dies three times at a step, in Duskwood / Northern Stranglethorn / The Cape,
against single humanoid mobs (`Kurzen Jungle Fighter`). Investigate, in order of cheapness:
1. **measure the fight** - the scaled health/damage of the specific entries the pool dies to, and whether it is one mob or
   a *pull* of several (the assist makes the bots fight together now, so a pack fight is plausible);
2. **what the reference does about packs** - `mod-playerbots` has `WaitForAttack` (do not open before the tank), threat
   ceilings (shipped, item 96 rank 2) and the rank-4 item *combat movement* (AoE avoidance, role-appropriate flee
   geometry); `Voidspark` may have a simpler retreat rule;
3. **decide data vs behaviour**: a `creature_template_difficulty` modifier change would be a *data* lie for content that is
   fine for a human player; a *retreat/regroup* behaviour (leave the fight when outnumbered or at low health, then
   resume) is the honest fix and is item 96 rank 4's territory - the two should be decided together.
The `step_kills_bot` reason stays the *last resort* it was designed to be; this item is about not needing it.

**Trap (2026-09-27): a duplicate key in `configs/worldserver.conf` is a FATAL startup error, not a warning.** Integrating
item 101 I appended `Bot.Questing.MaxTargetLevelDelta = 3` to the live config - but that slice had already added it, so the
file held the key twice. TrinityCore refuses the file (`Error in config file: duplicate key name
(/configs/worldserver.conf:4506)`, logged in a tight loop), the worldserver **crash-looped (11 restarts)** and the fleet read
**0** - while the container also spent time in `restarting`, so `docker exec` (and therefore `ldd`/`--version`) could not
even run to diagnose it. Removing the second line fixed it instantly (the file is bind-mounted, so the next restart reads
it): `Bot pool brought 23 of 23` again.
Rules: before appending to the live config, **check the key is absent** (`grep -c "^Key ="`), and after any batch of
config edits run the whole-file duplicate check
(`grep -oE '^[A-Za-z][A-Za-z0-9._]* =' configs/worldserver.conf | sort | uniq -d`) - it is one line and it caught nothing
else, which is the point. A **slice must not edit the live config at all**: it belongs to the operator/parent, and two
writers for one key is exactly how this happens.

**Item 104 shipped (`92c643a2b6` + outer `6823f96`): the summoned Lashtail Hatchling creates the fetish - and the objective
is a *quest-bound item*, which is why it looked impossible.**
- **The mechanism, proved with a control**: the objective carries `Flags2 = 1` =
  `QUEST_OBJECTIVE_FLAG_2_QUEST_BOUND_ITEM`, and `Player::StoreNewItem` (`Player.cpp:11330-11334`) credits such an
  objective and then returns `nullptr` **without creating a physical item** - so the objective completes with **zero**
  `item_instance` rows. The item's amount was pinned the same way: spell 8736 'Conjure Food' base 5.0 -> 5 items, so
  `EffectBasePoints` *is* the count, and 82324 creates exactly one fetish per cast.
- **The fix has two halves, each proved necessary by the other's absence**: the world SQL gives NPC 42736 `AIName =
  'SmartAI'` plus two `smart_scripts` rows (cast 82324 on the summoner, which the quest's own provided item 58165
  summons via spell 79648) and the controller half fires the egg; with the SQL disabled by a control `UPDATE`, there are
  no `[create]` lines and the step times out - so the SQL creates the item and the controller fires the egg.
- **A/B on the final clean build**: `accepted quest 26746` -> eight `used quest item 58165 (spell 79648) on itself ...
  (objective item 60291 is not in the bags)` at the 1.5 s item-use throttle -> `skipped 13 already-satisfied step(s)`,
  i.e. the collect objective is satisfied and the route advances.
- **Negative control**: none of the five loot-shape items (60270/60274/58812/58813/58901) has a create-item spell, their
  sources are live loot rows, and none of their quests is in the controller change's impacted set.
- Its world SQL had **already been applied live** by the auto-updater before integration (verified: `AIName='SmartAI'` and
  the two script rows on the live DB).

**Operational note it hit**: Docker's default address pools were exhausted (**31 networks**; the slice had to hand-create
a subnet for its stack). The slice stacks are the cause - each `stack.sh new` leaves a network in use by its containers -
so retiring finished stacks (or pruning when nothing is running) is part of the housekeeping, not an optimisation.

**Item 106 shipped (`4cea1d449f`) with an honest verdict, and it is *live in the pool right now*.** The fight is
**correctly scaled** - measured with the framework's own `.bots scaling` on a live spawn: entry 937 -> spawn level 30,
tuning 18 -> viewer tuning 3011, band [10..90] -> **level 19** with hp x0.488 / dmg x0.479 - so it is *weaker* than an
unscaled level-19 mob and **no data fix would be honest**. The bot loses because **2-5 mobs are on it at once** (the
retreat log lists them: `2 attacker(s) ... Kurzen Medicine Man (940) + Jungle Fighter (937)`, later `5 attacker(s)`; the
world DB holds 13 spawns of 937 + 18 of 940 inside 240x240 yd). The retreat works with real numbers
(`health 27.0% (line 30%), 1 attacker(s) (outnumbered above 1) ... regrouping 40 yd away`, then
`resumes ... (its budget is spent): health 53.0% ... the step's own target is re-resolved`), it cut the death rate, and it
was firing for three pool bots within a minute of the deploy. Its controls passed: the knob off gives zero retreat lines;
a fight it wins is fought to the end; the hook sits *after* the in-instance hold, so an instanced bot never retreats (the
assist and `Bot.Assist.ThreatCeiling` own that fight).

**Its gap is the interesting part**: it could not stop the deaths, because a fleeing bot cannot *break* the fight - and
the same slice found why. **The core has no distance leash for open-world creatures**: outside `AI()->CheckInRoom()`
(`Creature.cpp:861-868` -> `CreatureAI::CheckInRoom` -> `IsInBoundary`, which is *true* when no boundary is set) and the
`NoPath` evade (`:918-925`), a mob follows its victim indefinitely. So retreating only trades damage for distance.

### 107. An open-world fight cannot be broken - no creature leash, so the bot must not start the losing fight

Follow-on from item 106, and the piece that would actually stop the deaths. Three routes, cheapest first:
1. **do not engage a pack** - the bot already knows the density (`BotQuestMgr` can count nearby spawns of the step's
   target entries the way the retreat counts attackers); a kill/collect step should *approach an isolated spawn* rather
   than the nearest one, which is precisely the piece item 106 left undone;
2. **pull awareness** - a `min_targets`-style inverse: refuse to open while more than N hostile spawns of the step's
   entries are within aggro radius, and walk to the nearest edge of the group instead;
3. **a creature leash/evade** - the *core* answer (retail gives open-world mobs a leash), and a genuine behaviour gap in
   this core rather than a bot bug: a creature that has left its spawn area by more than X yd should evade home. This is a
   large change (threat wipe, path back, regen, and every quest that *wants* a mob to follow) and needs the user's call,
   so record it rather than doing it.
Route 1 is the honest first step and it composes with the shipped retreat (which buys the time to disengage) and with the
assist (which is what makes a 5-mob pack survivable when the party fights together).

**Item 105 solved (`33a8b342ae` + its SQL, now live): the `no_starter` bucket is closed, and 111 of its 224 hits were not
defects at all.** The slice triaged the 25 open rows into five groups and verified its own work the rigorous way - it
recomputed the compiled route index from `bot_guide_step` and matched the ledger's `step_index` for all six quests it
worked, so each bot was parked on exactly the right step:
- **A (2 rows / 6 hits)**: a `QUESTGIVER`-flagged NPC with **zero** `creature_queststarter` rows standing on the client's
  own accept marker, which the guide's own talk step names (`1153` Torren Squarejaw for quest 13661, `1449` Witch Doctor
  Unbagwa for 26598) -> **three missing world relations authored**, and a *code* fix: `BotQuestMgr` now prefers the quest's
  own `creature_queststarter` over a **stale talk leg** (+47/-2);
- **B (5 rows / 22 hits)**: the same shape via the item path - a start item with only `QuestRequired=1` loot rows and a
  giver missing one row of his run (`42425` Captain Alpert, who starts 26295/26297/26319 and ends 26292/26595/26296/26297);
- **C (1 row / 1 hit)**: a start item with no loot row anywhere, which the guide kills the dropper for (`43454` "Good-Boy"
  Bruce, item 59143) -> **the loot row authored**;
- **D (13 rows / 111 hits) - *not a defect*: the item IS obtainable** (a live loot row with `QuestRequired=0`); those were
  recordings from *before* the item path existed, so they were closed as stale/superseded. **This is the honest headline:**
  the largest part of the bucket was measurement debris, not broken content;
- **E (4 rows / 7 hits) - not ours / blocked**: Dragonflight - 65995's dropper (186777) has no spawn in this DB,
  72267/72268/72269 have no client-data source *and* no relation, and the guide's accept is an **unspawned** Scouting Map
  (`GAMEOBJECT_TYPE_GENERIC`), while 72269's marker NPC starts only 72406. Classified, not fixed.
Live result: the three relations and the loot row are in the world DB (`creature_queststarter 1153->13661, 1449->26598,
42425->26296`, plus `creature_loot_template(43454, 59143, 100, QuestRequired=0)`), the triage SQL closed the bucket, and
`no_starter` now reads **open 0 / fixed 70 (224 hits)**. A/B on its stack: BEFORE = `no quest giver id (guide named none,
world DB has no source of any kind)` at the accept step; AFTER = `Bot 'Jonah' accepted quest 26598` with no new row.

**Item 108 in flight (`NoCreditBatch`, incomplete with a good grouping).** The open `objective_no_credit` bucket (90 rows /
736 hits, 30 seen today) groups into four `detail` shapes: **F1** 46 rows / 217 hits - the step watchdog's `killTimeout`
budget on a *Collect* step, i.e. the item-drop hunt earned nothing; **F2** 24 / 244 - a turn-in rewind give-up with no
objective named; **F3** 12 rows / **197 hits** - the writer *names* the objective, `objective <id> (creature <entry>) has
no spawn anywhere and no creature_template names <entry> in KillCredit1/KillCredit2`, i.e. a MONSTER objective no kill can
deliver - **this is the biggest fresh group (11 of its 12 rows, 187 hits, still growing)**; **F4** 8 / 78 - the
Objective/Complete/Click budget. Inside F3 only **26736** and **26674** have any deliverer in this world DB
(`smart_scripts`/`event_scripts`/`creature_summon_groups`), so the rest are content that does not exist here.
**The link worth keeping**: F3's list includes `26773` and `26809` - the *chain heads* behind the `prereq_missing` cascade
(their successors are F2/the 26774-26776 rows), so one honest F3 classification explains two buckets and tells the operator
which content to author first. The slice is finishing its fix's verification and classifying F3.

### 109. `RefuseTargetAboveBot` is blind to a `collect` step's resolved target (item 101's guard misses its own case)

Found live by the same slice, and a *real* bug rather than a quest defect: on quest 26599 the hunt resolved `Gorlash`
(entry 1492) as the item's dropper, the step engaged it - `attacking 'Gorlash' (entry 1492, level 30 (for this bot 17),
bot level 17) for item 3932` - and burned its full 240 s before giving up with `objective total 0`, **because
`Bot.Questing.MaxTargetLevelDelta` is only consulted for the *step's own* target and a `collect` step carries none** (the
dropper is resolved at runtime by the hunt). So the guard added for exactly this situation never saw the case it was
written for: a bot walks into an over-levelled dropper and pays the whole watchdog budget.
The fix belongs where the dropper is resolved: apply the same target-level check to the hunt's resolved creature (and to
a resolved gameobject drop source) before engaging, in the same idiom as the step-level guard, with the same config
knob or a sibling. Acceptance: A/B on quest 26599's shape - BEFORE = the bot engages the level-30 dropper and times out
at 240 s with `objective total 0`; AFTER = it refuses before engaging, with the comparison logged, and the step moves on
or picks a different dropper. Negative control: a dropper within the delta is still hunted normally.

**Item 107 route 1 shipped (`6716e892a2`, live with its two config keys): approach an *isolated* spawn instead of the
nearest, and do not open a fight the bot cannot finish.** In the quest controller only (3 files; `BotAI`/`BotRotationMgr`
untouched):
- **scoring** - a new `BotCreatureSpawnPoint` + `GetCreatureSpawnPoints(entry)` (the cached `creature` spawn table, now
  *shared* with `FindCreatureSpawn`, which lost its private cache) and `CountNearbySpawns(...)`; `ChooseEngageTarget(...)`
  picks the live in-range candidate whose neighbourhood holds the **fewest** spawns of the step's target entries (ties by
  distance). Call sites: `DoKill` (was a per-entry `FindNearestCreature` loop) and both item hunts (the old
  `FindItemSourceCreature` is deleted). **With the knob at 0 it is exactly the old nearest pick** - a clean A/B switch.
- **the gate** - `HoldOffPackedFight(...)` before every `EngageObjectiveCreature`: over the limit it does not open, walks to
  the least crowded spawn within 250 yd (logging the score), and on arrival logs `opens the fight it held off ...`; the
  hold is capped at **20 s** and re-issues the walk if the spline stalls; when *every* candidate is packed it logs
  `takes the pack fight ...` and engages - **the honest fallback, so nothing stalls**. New state fields (`EngageHold*`, and
  `EngageHoldStep` so a step change/rewind invalidates a stale hold; `OnBotResurrected` ends it like the retreat).
- **composition** - the controller runs only for `BotGoal::Questing`, so a non-questing bot never reaches the gate; the
  retreat and the in-instance assist keep firing (verified fleet-wide after the deploy).

**Its measurement is the part that makes it trustworthy**: the Kurzen camp really is dense (15 spawns of entry 937, 21 of
940) **and isolated options exist** - a neighbour histogram at 40 yd shows **3 spawns with 0 neighbours**, 1 with 1, and the
rest climbing to 12 with 5 - and the BEFORE window (same seed, unmodified binary) reads: `walking to 'Kurzen Jungle
Fighter' (35 yd away)` -> `retreats ... 3 attacker(s) ... Kurzen War Panther ... Kurzen Wrangler` -> `10 attacker(s)` ->
deaths, with `attacks 5, retreats 12, deaths 5, completed objectives 0`. Live config keys (added once, checked first):
`Bot.Questing.MaxEngageTargets = 1`, `Bot.Questing.EngageDensityRadius = 40.0`.

**Item 107's live verification (minutes after the deploy): the deaths stopped and the fallback is eloquent.** The only
line the gate has produced so far is the honest fallback, and it is exactly the diagnostic an operator wants:
`Bot 'Jonah' takes the pack fight at guide step 175 (kill): every spawn of the step's targets within 250 yd is in a pack
(least crowded one has 2 spawn(s) within 40 yd, limit 1), so 'Maury "Club Foot" Wilkins' (entry 2535, 2 spawn(s) within
40 yd) is engaged`. Measured effect: **`died 3 times at step` = 0 in the window since the deploy** (against 5 per 10
minutes before it) with 33 retreats - the first window with no death-give-up at all. Rough edge worth a follow-up: that
line re-emits per engagement attempt, so a camp where *every* spawn is packed logs it several times a tick-cycle; a
per-step throttle (like the rotation's skip log) would keep it informative without burying other lines.

**Item 108 shipped (`fe1661fb76` + `75c5667616`), and it closed item 109 as well.** Two mechanisms:
- **The quest's own item is the deliverer** (`fe1661fb76`): when *nothing* in the world can deliver a MONSTER objective
  (no spawn, no `KillCredit1/2`), the item the quest gives you is used on itself rather than the step being abandoned -
  proven live: `Bot 'Trailbot' used quest item 59363 (spell 82029) on itself for quest 26674: its MONSTER objective is
  not in this world (objective 253786 (creature 315) has no spawn anywhere ...), so the item's own use is the deliverer`.
  The A/B isolated exactly the change by using `dev-loop`'s `worldserver.prev` (already carrying the item gate, not the
  guard relaxation) with the md5s and the distinguishing string recorded.
- **Item 109 is fixed**: `75c5667616` - *the level guard sees the hunt's drop source* - so a `collect` step no longer
  walks into an over-levelled resolved dropper (the `Gorlash`/26599 case) and burns its whole watchdog budget.

**The slice was blunt that the 108 fix is *necessary but not sufficient***: with the item used, objective 253786 still
reads 0, because the item's `SPELL_EFFECT_SEND_EVENT` (82029 -> `event_scripts` 25759 = `SCRIPT_COMMAND_KILL_CREDIT`
datalong 315) does not move it. It names the three un-diagnosed candidates rather than guessing - whether the core refused
the silent `CastItemUseSpell`, whether `EffectSendEvent` ran, or whether `Player::KilledMonsterCredit(315)` fails to reach
`UpdateQuestObjectiveProgress` for that objective - which is the next concrete step for that quest. Its negative control is
started-but-unfinished (the fixture is prepared) and it says so.

**Its F3 classification is the valuable part** (all 12 rows, with blocked-successor counts): only **26674** needs the new
mechanism; **26736's remaining hits are an artefact** - four live bots *do* credit it (`credited the spawn-less objective of
quest 26736 with gameobject Kurzen Cage: objective total 0 -> 3`) and every failure ends at
`walking to gameobject Kurzen Cage ... (119 yd away)` with the 180 s Click budget already spent; and the rest are **data
gaps** (26727/26739/26760/26773/26809), of which **26773 alone blocks 3 rows / 113 hits** - the cascade behind
`prereq_missing`. 26773's guide step is `Begin the Mind Vision |invehicle`, a vehicle the bot has no driver for.

### 110. A step's budget is spent travelling, so a reachable objective still times out

From the same classification: for quest 26736 the bots *do* credit the objective, yet the ledger keeps rows because the
**180 s Click budget is already spent by the time the bot walks the 119 yd to the `Kurzen Cage`** - the budget covers
travel and interaction together, so a step whose target is far (or whose path is awkward) fails as if the objective were
uncreditable. Two candidate fixes to weigh: charge travel to the *travel* watchdog (which exists for `accept`) rather than
the interaction budget, or start the interaction budget when the bot is in range. The honest acceptance: a bot that can
walk to the object credits it and the ledger row stops being written, while a genuinely unreachable object still times out.

**Item 110 shipped (`8a72067468` + `Bot.Questing.TravelTimeout = 240`): a step's walk is charged to a travel budget, its
interaction to its own.** Two cumulative clocks per step: **TRAVEL** - `WalkToTarget` (20 call sites across 12 step-action
helpers, site map verified by script) sets `State::Phase = Travel` and accumulates `State::TravelChargedMs` against the new
budget; **INTERACTION** - `BeginInteractPhase` at the top of each tick's dispatch flips back and accumulates
`State::InteractChargedMs` against the step's *own* watchdog. That split is what makes it safe: `RecordObjectiveDefect`,
`State::GivenUpQuests`, `AdvancePastQuest`, `RewindToQuestObjectives` and the `step_kills_bot`/hazard counters all keep
acting on the **interaction** budget exactly as before, and the travel check runs *after* the action so the tick that
arrives is an interaction tick and is never skipped.
Not travel-charged, deliberately: `AvoidHazards`, `RetreatFromFight`, `HoldOffPackedFight` and `EngageObjectiveCreature`'s
fight approach. The split set is `{Objective, Complete, Click, Use, Cast, Talk, Target}`; `{Kill, Mob, Collect}` keep their
single `KillTimeout`; `Goto`'s walk *is* the step; `Accept`/`TurnIn` already ran on the travel budget (patch 0024).

**A new ledger reason says what actually happened**: `objective_unreachable` -
`objective total N after <budget> ms of travel: the bot never came into range of what the step walks to; <guide point +
distance>` - fires only when the **travel** clock expires on an *incomplete* quest, while `objective_no_credit` keeps its
meaning for the interaction clock. A travel expiry still gives the quest up for the route and can never end a turn-in. The
arrival is logged once per step (`arrived - the walk charged X ms to travel (budget B ms); its T ms interaction budget runs
from here (Y ms of it spent)`), and the expiry is INFO so it is always visible.

Its own A/B reproduces the live shape at 118 yd (`walking to gameobject 'Kurzen Cage' ... (118 yd away)` -> `giving up on
quest 26736 ... 'objective_no_credit'`) and its binary pair is recorded by md5. Two notes it left that matter for future
work: the live config **must gain `Bot.Questing.TravelTimeout` at promotion** or every tick logs `Missing name ...` (the
240 s default still applies - proven by the arrival line's `budget 240000 ms`), and **a fresh slice stack runs the *image*
binary, which lacks item 103's `click` path** - so a click-step test needs a `dev-loop` deploy first, not just a stack.

**Item 111 solved (`64de2730e0`): `reward_rejected` explained, all 7 rows classified and closed, and the key kept with a
reason.** Two writers: the creature arm (`DoTurnIn`) and the **gameobject arm** (`UseGameObjectQuestSource(..., turnIn=true)`)
- the latter wrote the 26753 row. `DescribeRewardRejection` replays `HandleQuestgiverChooseRewardOpcode`'s gates one by one,
and the one that mattered is subtle: **for a gameobject the core measures no distance** - `IsAtInteractDistance` is a
containment test against the **display box** (5.5555 yd for a `QUESTGIVER`) **unless `GetSpellForLock` returns a spell the
*bot itself* knows whose `OPEN_LOCK` effect matches the object's lock**, in which case that spell's range replaces it (the
arch's lock is `LOCKTYPE_OPEN_KNEELING`, so a bot with such a spell gets 5.0 yd). The controller, meanwhile, decided 'in
range' with `bot->GetDistance(go) <= BOT_GAMEOBJECT_RANGE` - and `GetDistance` **subtracts the combat reach** (1.5 yd) - so
it offered the reward at a raw 5.46 yd while *reporting* "3 yd away". That mismatch is the bug. Worst of all, on the
gameobject arm a false return made `DoTurnIn` call `Advance`, so the quest **stayed COMPLETE forever** and its successors
recorded `prereq_missing` (live: `prerequisite quest 26753 not rewarded (it is complete)`) - the cascade mechanism, named.
The fix closes in before giving up and makes the detail name the gate **and** the condition inside it.

**The reward *picker* is exonerated**: none of the 7 rows can involve `PickBestQuestReward`, because all five quests carry
**zero** reward choices in the world DB (verified). Breakdown: **5 rows / 12 hits** were **stale enders** (a rewind's
`LastInteractNpcId` winning over the quest's real ender - fixed by 0079/item 60), **1 row / 1 hit** the **storage gate**
(the backpack was genuinely full - fixed by the item-60 precheck), **1 row / 3 hits** the **gameobject interact gate** (this
slice). All 7 rows are now closed with that classification in their `detail`.

**The key is kept, deliberately**: `reward_rejected` is the *only* trace of a refused reward transfer - the core's
`HandleQuestgiverChooseRewardOpcode` gates are **silent returns** and nothing else logs them - and its name is not wrong.
The slice considered renaming it (`reward_refused` would read better, since 'rejected' sounds like the bot declined) and
argued the churn across `.bots problems`, the ledger SQL, the docs and item 56's gate list is not worth it. That is the
right kind of judgement to record: the key stays, its detail stays honest.

**Post-deploy check (the growth is progress, not regression).** `step_kills_bot`'s defect count rose (23 -> 50) and
`prereq_missing` kept climbing, so it was worth asking whether something regressed. It did not: the **rate** is stable to
slightly better - **7 give-ups in 10 minutes (0.7/min)** against **54 in 60 (0.9/min)** - while the row *count* grows
because the pool is **reaching new quests** in the same zones (the freshest rows are 26781, 26663, 26344, 26732, all
Northern Stranglethorn / Cape). The pack gate made **258 decisions in ten minutes**, and item 110's new reason is already
live where it should be: `26736 | objective_unreachable | ... Northern Stranglethorn (10-70)` - the `Kurzen Cage` shape
recorded honestly as *travel* rather than as a credit failure. That is the loop working end to end: a reason added for a
specific failure, firing on exactly that failure, with the old reason no longer carrying it.

### 112. `prereq_missing` is the cascade behind content-gap heads - enumerate, classify and close them honestly

Dispatched as `PrereqHeads`. It is the largest open bucket (~414 rows / ~6 200 hits) and item 108's classification showed
what it actually is: successors behind **chain heads whose content does not exist in this world DB** - `26773` (the guide's
step is `Begin the Mind Vision |invehicle`, a **vehicle the bot has no driver for**), `26809`, `26727`, `26739`, `26760` -
each a MONSTER objective whose entry has no spawn anywhere and no `KillCredit1/2`, `event_scripts`, `smart_scripts` or
`creature_summon_groups` row. `26773` alone blocks 3 rows / 113 hits. The slice enumerates the heads, classifies each with
a *proving query*, closes what is proven (with the proof in `detail`, never silently dropping rows), and reports the
negative control - a head that *is* creditable must keep its rows and stay takeable. Item 108's *own-item* path
(`fe1661fb76`) may already cover a head that provides an item, so that is checked before any head is written off.

Its *ours* half is the vehicle gap: a `|invehicle` step is not an *objective* failure, so it wants either its own ledger
reason or a skip that does not burn three rewinds first - recorded rather than papered over.

**Item 112 shipped (`slice/prereqheads`, commit in the inner repo on branch `slice/prereqheads`; outer files
`dev-tools/quest-ledger/item112-heads.tsv`, `dev-tools/quest-ledger/item112-closure.sql`, this file, `AGENTS.md`).**
The bucket is enumerated as **187 heads** (one row each in `item112-heads.tsv`: own rows/hits + reasons, blocked
rows/hits, root, dead objective, provided item, verdict), rooted through both the `prerequisite quest N` names and the
`dependent previous quests` lists - which is what connects the Westfall super-chain's `quest_declined` walls at 26215 to
its root **26209**. Two closures account for nearly all of it: **(a)** the **Westfall super-chain** (161 rows / 2 882
hits) is *fixed* - `2026_09_26_02_world_quest_26209.sql` installed the gossip-select credit for its four spawn-less
objectives at **19:33:29 on 2026-09-26** and the chain's newest row is **17:59:54**, i.e. before the fix, with nothing
since; **(b)** the **proven-dead heads** (26773, 26775, 26297, 26713, 26646, 26760, 26727, 26739, 26809-26813, 26364,
26633, 26085, 26208, 28504, 65436, 66577, 66589 - each with a MONSTER objective whose entry has no `world.creature`
spawn, no `creature_template` KillCredit1/2, no scripted/event delivery and no `creature_summon_groups` entry) have
their *cascade* rows closed with the proof in `detail` while the head's own give-up row stays open - that row is both
the work item and the key `RestoreGivenUpQuests` checks, so closing a *successor* changes no behaviour and closing a
*head* would. **The negative control held:** item 108's own-item path means a head whose `quest_template.StartItem` is
set was not written off - 22 rows behind 26646/26085/26364/26809-26813 were re-opened with
`NOT written off - head N provides its own quest item I` (26674/59363 is the canonical case and was never closed).
**Ledger: open rows 617 -> 402, `prereq_missing` 414 / 5 117 -> 207 / 1 645**, 215 rows closed with a
`CLASSIFIED (item 112)` tail and a `data_gap` decision, nothing deleted. **The `ours` half is a new key,
`objective_step_unactionable`:** 26773's `Begin the Mind Vision |invehicle` line compiles to an `objective` step with
no `|q`, so the step the bot lands on names the objective and nothing it can do (no coordinate, NPC, gameobject or
item); `DoHint` used to advance past it and the turn-in burned three `TurnInTimeout` budgets (nine minutes) before
recording an *objective* failure. `QuestHasActionableStep` now recognises that shape and gives the quest up at the
step with the new reason, and `RewindToQuestObjectives` refuses to rewind into it. Existing keys keep their meaning;
the durable fix for the *cause* (carrying the `|invehicle` marker onto the quest's own step, which needs a route
re-import) is named in `AGENTS.md`, not done here. A/B on the slice stack with one seeded bot, same DB and fixture,
only the binary differing: before = `giving up on quest 26773 after 3 rewind(s) ... 'objective_no_credit'` written at
step 230; after = `giving up on quest 26773 without rewinding ... 'objective_step_unactionable'` written at step 228.

**Item 112 shipped (`a15b3aeec2` + a closure SQL and a head table under `dev-tools/quest-ledger/`): the largest bucket was
enumerated, classified with proof, and closed.**
- **The head set is 187 quests** (any quest another row names as its prerequisite, plus every quest with an open give-up row
  of its own), with verdicts: 65 `own_defect:prereq_missing`, 21 unclassified, 16+15 `objective_no_credit`, 12
  `step_kills_bot`, 8 `quest_declined`, 5 `not_takeable`, 4 `no_starter`, **11 `item_path`** and **10 provably `dead_data`**.
- **The biggest single root was already fixed and its rows are stale**: the Westfall super-chain's `dependent previous
  quest` edges connect 26215 -> 26213/26214 -> the root **26209**, a group of **161 rows / 2 882 hits** - and the world SQL
  that fixes 26209 was applied at **19:33** while every row's `last_seen` is **17:59 or earlier**. Nothing has been written
  since; those rows are history, now closed as such.
- **10 heads are provably dead** with one query (a MONSTER objective whose entry has no `creature` spawn and no
  `KillCredit1/2`, `event_scripts`, `smart_scripts` or `creature_summon_groups` row): 26773, 26775, 26297, 26713, 26646,
  26760, 26727, 26739, 26809 and the 26810-26813 chain, among others.
- **The `|invehicle` head is ours, diagnosed precisely**: Zygor's `Begin the Mind Vision |invehicle |goto ... |q 26773` is
  its own line, and the compiled steps are `objective q=NULL coord(53.45,66.75)` (that line) plus
  `objective q=26773 obj_index=1 coord=NULL` (the 'Complete the Mind Vision' line) - **the bot acts on the second, which
  carries nothing it can do**. The fix (`014590e785`, *a step the controller can never run is not an objective failure*)
  makes a new key fire and the old one stop, same DB and fixture, only the binary differing.
- **The closure is honest and reversible**: 259 `UPDATE`s (no deletes), **215 rows / 3 605 hits closed**, and **22 rows
  re-opened** ('NOT written off') because their head provides its own quest item - item 108's own-item path is the
  remaining route, and that is the negative control working. Idempotent by construction (every statement matches
  `fixed=0` to close, `fixed=1` to re-open).
Ledger effect: **`prereq_missing` 414 -> 207 open**, total open **612 -> 403**.

### 113. `objective_no_credit` (92 rows) - age it before believing it, because its meaning moved under it

Dispatched as `ObjectiveNoCredit`. It is now the largest open bucket (~92 rows / ~760 hits) after item 112 halved
`prereq_missing`, and it is the one bucket whose **meaning changed during this very session** - which the *first* brief got
wrong, so the correction is recorded here: there is **no `quest_completed_unverified`** in this tree, and patches
0076/0077/0078 are unrelated (0076 is the collapsed-spline fix, item 57). The changes that actually moved this bucket are
this session's own commits, best identified by their **deploy moments** -
`docker logs -t wowmidnight-worldserver | grep 'TrinityCore rev'` gives them verbatim: `6a96c890ba` (104), `93d95d3e34`
(105), `fb0a8921b1` (106), `43bbe49d88` (107), `75c566761691` (108, the own-item path), `8a72067468e6` (110, the
travel/interact split and the new **`objective_unreachable`**), `64de2730e0f2` (111) and `014590e7856b` (112, the new
**`objective_step_unactionable`**). So the slice's first job is **arithmetic, not diagnosis**: split the rows by `last_seen`
against those deploy moments and say how many are still being written *now*; a row whose quest now carries a different
reason is a **misclassification**, not a live defect.

Only then classify the live rows (objective type + the world-data proof: is there a deliverer at all, does the quest
provide its own item that the bot never used, is it a `SEQUENCED` gate, an interaction-radius/`GetDistance` mismatch, a
phase, or a coordinate the objective's own DBC data contradicts), close what is stale with the proof in `detail`, re-open
anything item 108's path can now reach (the negative control), and implement the fix only where a credit path exists but is
not used. Data gaps are named as such, not faked.

**Item 113 shipped (`slice/nocredit113`; outer files `dev-tools/quest-ledger/item113-closure.sql` +
`item113-before.tsv`): the bucket was aged first, then closed from the live evidence.**

*The deploy timestamps used* are the live container's own startup revisions (`docker logs -t
wowmidnight-worldserver | grep 'TrinityCore rev'`), not the commit times — each is the moment the
worldserver came back on that binary: item **108** (own item) `75c566761691` at **09:22:54**, item
**110** (travel/interact + `objective_unreachable`) `8a72067468e6` at **09:56:49**, item **111**
`64de2730e0f2` at **10:37:23**, item **112** (`objective_step_unactionable`) `014590e7856b` at
**11:05:03**; earlier today 104 08:09:53, 106 08:31:38, 105 08:37:03, 107 09:11:48. Note that the
dispatch text's "0076/0077/0078" and `quest_completed_unverified` do not exist in this tree
(`grep -rn quest_completed_unverified src/` empty; patch 0076 is the spline fix): the changes that
actually moved this bucket are the inner commits above, and the plan below is against those.

*Age split of the 92 open rows / 691 hits (51 quests)*: **1 row** written in the last 30 min
(26818, 10:55:26), **0** since item 112 went live, **5** since item 110, **11** since item 108, **52**
today, **35** on 2026-09-26 and **5** on 2026-09-25 — i.e. ~43% of the bucket is more than half a day
old and predates every deploy of the code that writes it.

*Misclassification*: **51 rows** are superseded — the same quest carries a *newer* open row under an
accurate key (`step_kills_bot` 30, `prereq_missing` 8, `objective_unreachable` 4, `step_kills_bot` at
a neighbouring step, `not_takeable`, `areatrigger_stale`). 26736 is the clean one: its last
`objective_no_credit` (09:47:21) is 47 min older than its `objective_unreachable` (10:34:18) — item
110's split doing exactly what it was written for.

*Provably dead* (7 rows closed `data_gap`): 26727 (MONSTER 43862 "Stitches"), 26760 (43969 "Cry For
The Moon Credit"), 26739 (42742 "Lashtail Raptor Feeding Credit" x40 — the quest's own item 58165
*is* used on itself and credits nothing), 26695 (ITEM 59524, whose only source is `gameobject_loot_template`
30943 = chest 204587 "Narkk's Handbombs", **unspawned**), 26597 (ITEM 2797, only source creature 1514
"Mokk the Savage", unspawned) — all: no `world.creature` row, no `creature_template.KillCredit1/2`
naming it, no `smart_scripts`/`event_scripts`/`creature_summon_groups` delivery, no GO spawn, no own
item. 26695 and 26597 are `local_sql_fixes/world/` work (spawn the chest / the mob), the rest is the
user's call.

*Negative control (passing)*: 26674, 26731 and 26809 (6 rows) stay **open and undecided** — item 108's
own-item path reaches them and the live log shows the bot doing it: *"Bot 'Nolen' used quest item
59363 (spell 82029) on itself for quest 26674"* (11:16:12), *"Bot 'Morlune' used quest item 58165
(spell 79648) on itself for quest 26746"* (10:55:28), *"Bot 'Levelbot' used quest item 23680 (spell
30015) on itself for quest 26731"* (11:11:29). Their rows have not been rewritten since that deploy.

***Verified and shipped*** (`59a0a59fff7b`, cherry-pick of the slice's `c61e2e4f54`; the verification is
item 114): the stealthed dropper. `Elder Shadowmaw Panther` (1713) carries
`creature_template_addon.auras = '7939 22766'` (Stealth), so `IsValidAttackTarget`
(`WorldObject.cpp:2329`, through `CanSeeOrDetect` -> the stealth range) is false from more than a few
yards, and one cause produced two symptoms: the item hunt reported *"no creature dropping item 58813
within 250 yd"* although 15 of 1713's 20 spawns stand within 250 yd of quest 26818's own guide point
(58812/58813 are 100 % `QuestRequired` drops), and `DoKill`'s interaction-only branch then spun every
250 ms to the step's 240 s `KillTimeout` (live: **897 ticks on 'Haiden'**, **1 521 on 'Jonah'**). The
fix walks to the nearest spawn of a source entry when nothing is *visible*, and only credits a target
the bot can actually see.

The A/B the first slice could not get is now grounded, and the seed was the whole problem: seeding the
cursor *at* a kill step has the pre-filter skip it, so the controller never entered the failing state.
Seeded instead at the live shape - Cape of Stranglethorn (Alliance) **step 32** (`collect` 58812, quest
26818 INCOMPLETE, 58812 4 / 58813 0, bot at the guide point `(-13003, 248)`, `Levelbot` level 25) - the
unmodified HEAD reproduced **both symptoms verbatim**: *"no creature dropping item 58813 within 250 yd
... (guide point (-13003, 248) is 2 yd away)"*, an `objective_no_credit` row of the live row's shape
(`objective total 5 after 240000 ms`), then **1 509** `interacting with 'Elder Shadowmaw Panther' (entry
1713) for quest 26818` ticks ending *"timed out after 240000 ms"*. On the same seed and DB the AFTER
walks -> kills -> loots four times to a **complete objective** (`objective total 5 -> 6 -> 7`), logs
**0** interact ticks, writes **no** new row, and the kill leg names the old bug itself: *"'Elder
Shadowmaw Panther' (entry 1713) is not a kill objective of quest 26818"* - the old
`KilledMonsterCredit` was a no-op there.

Blast radius (five arms, all on the fixed binary): a **normal kill step is unchanged** (the new block
sits behind `!IsValidAttackTarget`, so a visible hostile never reaches it); the **item hunt** fires and
every firing ends in a real kill+loot; an **interaction-only friendly target is preserved** (a visible
NPC still takes the credit branch and is never attacked); and a phased/always-invisible target cannot
loop unboundedly because `MoveTo` de-duplicates its destination (`[INFERENCE]`, code-read only).

*Behaviour change to know about*: on a **stealthed creature whose entry is the quest's own MONSTER
objective** the old branch was not a no-op but a **free credit** - live, `Shadowmaw Panther` (684)
credited quest **192**'s 5-kill objective without a single kill (1/5 -> 5/5 in one second). The fix
replaces that with a real walk and kill, which is the intent, but it changes every stealth-objective
quest's dynamics - re-read quest 192's rows with that in mind.

*Two follow-ups this opened*: the `DoHint` walk tries **one spawn per source entry**, so with a slow
respawn the step can still burn into `objective_no_credit` (it should try the next spawn after a kill);
and there is a **pre-existing, unchanged** spin on a friendly "credit" target whose entry is not in the
quest's objectives at all (quest 26595 / `Ephram "Midriff" Moonfall` 43377), which deserves its own
look.

*Ledger effect*: **`objective_no_credit` 92 rows / 691 hits -> 34 rows / 255 hits**, 58 rows closed
with a `CLASSIFIED (item 113)` tail (never deleted), 28 left open as `needs_recheck`, 6 kept as the
negative control; total open rows unchanged by this slice's closures elsewhere (the table's other
reasons are untouched).

*Rows not classified*: the 28 `needs_recheck` rows are credible objectives with historic rows (the
deliverer is named in each `detail`), and 26616 has no `quest_objectives` row at all (flags 4194314) —
it needs a per-quest re-run, not more static evidence.

### 114. Verify the stealthed-target fix before anyone promotes it (dispatched as `StealthFixVerify`)

A slice (`nocredit113`) diagnosed and fixed a real defect, then **honestly refused to promote it** because its own A/B
could not reproduce the failing state - so item 114 exists to settle it. The defect: `Elder Shadowmaw Panther` (entry
**1713**) carries `creature_template_addon.auras = '7939 22766'` (**Stealth**), so `IsValidAttackTarget` (via
`CanSeeOrDetect` -> stealth range, `Object.cpp:2329`) is false beyond a few yards. Two symptoms, one cause, both on quest
**26818**: `no creature dropping item 58813 within 250 yd` although **15 of 1713's 20 spawns are within 250 yd and 58813 is
a 100% drop**, and `interacting with Elder Shadowmaw Panther` every 250 ms for a whole step budget (**897 ticks**). The
candidate fix (`c61e2e4f54`) has `DoKill` move to a target it cannot see instead of only crediting the interaction, and the
item hunt walk to the nearest spawn of a source entry. The verification must reproduce the BEFORE (the earlier attempt
failed because it seeded the cursor *at* the kill step, which the pre-filter skips as already-satisfied - the seed has to
come from the accept step, quest 192's 48/49 for entry 684, or the live 26818 shape), produce the AFTER, check the blast
radius (a normal kill step, the item hunt, an interaction-only target) and then say promote or reject.

### 115. The bot is routed into content above its level (dispatched as `RouteBand`)

The fastest-growing bucket is **`step_kills_bot`** (60 rows / 261 hits; 23 -> 50 -> 60 during today) and its named root is
**routing**: bots at level 18-25 are sent into level-30 content in The Cape of Stranglethorn (quests 26269 `Vale Howler` and
26344), because patch **0064**'s bands come from Zygor's *wide* labels (`The Cape of Stranglethorn (10-70)`) and within a
band the *fullest* route wins. 0064 recorded the sharper signal as **unavailable** (no `quest_template` level column;
`RewardXPDifficulty` is a player-level tier; creatures carry no level) - but roadmap item **45** (ContentTuning scaling)
landed afterwards, so the slice must **re-check** whether `quest_template.ContentTuningID` -> `ContentTuning` DB2 /
`Quest::GetQuestLevel` now yields a usable per-player content level. Honest alternatives if not: bound a guide's band by its
*quests'* levels, or a *death-driven* re-route (a guide that already gave up on `step_kills_bot` steps is a bad candidate).
The persisted cursor must still win, and a bot in band must keep its route.

**Item 115 shipped (`b7c9f11eb7`, `BotGuideMgr` +238/-25) - and it refuted the brief's premise, which is the useful part.**
- **The named root was wrong.** Item 113's cross-reference blamed a level gap ("level 18-25 bots among level-30 mobs").
  Counted properly, **0 of the 60 `step_kills_bot` quests sit above their observer's level**: every one is content
  `[10..30]` (ContentTuning 13/18/24, each `MinLevel 10 / MaxLevel 30`) and the observers are level 17-30.
- **The sharper per-zone signal is still unusable**, and not for the reason 0064 recorded: **Chromie Time redirects the
  tuning** (`ConditionalContentTuning`: 18 -> 1796 with `MinLevel 10 / MaxLevel 1 / MaxLevelType 3`, i.e. `[10..81]` for
  `Expansion=11`), so `Quest::GetQuestLevel` returns the bot's *own* level for all 60. No level-based routing rule can
  separate these zones. The slice's first attempt (a ceiling from the *unredirected* band) was **reverted before build**.
- **The real cause is the fights themselves**: `takes the pack fight` **3 269** times and `holds off the pack` 746 - the
  targets resolve to the bot's own level and the fights are 2-3 mobs at once, so the deaths are pack fights, not a gap.
- **The only usable per-zone signal is the ledger**, which is loadable byte-exactly: **7 (guide, race, class) groups over 3
  guides** - Cape (1,1) 9 rows/24 hits, Duskwood (1,1) 4/32 and (1,10) 10/36, Northern Stranglethorn (1,1) 21/119, (1,2)
  11/20, (1,5) 5/42, (1,8) 1/5. (Its first fixture copy double-escaped the `guide_key` backslashes and matched nothing; it
  fixed the query and said so.)
- **The fix is death-driven**: route selection refuses a guide the ledger records as killing bots for that race/class,
  while the cursor still wins and a safety-net retry exists so a bot is never left without a route.
- **A/B** (level-12 cursorless human, map 0): BEFORE the Cape of Stranglethorn (364 steps - the guide with 9 rows/24
  `step_kills_bot` hits); AFTER **The Hinterlands (173 steps)**, with `5 candidate(s) skipped for content above the bot, 2
  for recorded bot deaths`. **Negative controls**: a level-18 bot whose guide is *not* in the ledger selects Eastern
  Plaguelands exactly as before (`0 skipped for content above, 0 for recorded deaths`); persisted cursors are never yanked
  (Trailbot 215/310, Levelbot 61/310, Everard 40/310, Furybot 48/310 across boots); and the race/class scoping is right
  (Nolen's (1,10) row is Duskwood's, so the Cape - a (1,1) row - is correctly *not* refused for him).
- **Not observed**: the safety-net retry arm (it needs every other candidate disabled plus a restart); the slice says so
  plainly rather than claiming it.
No config keys, no SQL: the rule is data-driven from the ledger. Its docs commit (`83dd171`) adds
`docs/bot-questing-strategy.md` section 3.7.

### 117. The two follow-ups item 114 opened (dispatched as `InteractFixes`)

Both live in `BotQuestMgr`'s interaction/credit paths and both were found by item 114's blast-radius arms rather than by the
ledger.

- **(a) The item-source hunt tries one spawn per source entry.** The item-114 fix made the hunt walk to the nearest spawn
  of a source entry when nothing is *visible* (a stealthed dropper), and that works - but it resolves **one** spawn, so
  after the kill there the bot waits out that spawn's respawn (~120 s observed) instead of trying the next one, and the step
  can still burn into `objective_no_credit`. It should advance through the entry's spawns within the step, the way the
  multi-target quest-item objectives already finish in one pass.
- **(b) A friendly "credit" target spins (pre-existing).** A `kill` step whose npc is a friendly NPC that is **not** in the
  quest's objectives still logs `interacting with '<npc>' ... for quest <q>` every 250 ms for the whole budget - observed on
  quest **26595** / `Ephram "Midriff" Moonfall` (entry **43377**): **305 ticks over 40 s**, no `attacking` line. The core
  states the diagnosis itself in the sibling case (`'Elder Shadowmaw Panther' (entry 1713) is not a kill objective of quest
  26818`), so the branch can be bounded or refused with a clear line.

Acceptance includes a **negative control for both**: a genuine multi-target objective still completes, and a genuine
interaction-only objective still credits and advances - item 114 observed that the legitimate arm works (305 ticks on a
visible NPC taking the credit branch), so the change must not break it.

### 118. A route that is demonstrably killing the bot should be left, not just avoided at selection

Item 115 refuses a guide the ledger records as killing bots **at selection time**, and deliberately keeps item 49's rule
that a **persisted cursor wins** (so a bot mid-route is never yanked). The live rate shows the gap that leaves:
**`step_kills_bot` wrote 18 rows in 20 minutes** (0.9/min, measured 2026-09-27 while the pool quested) - every bot already
standing in a fatal zone keeps dying and giving up, because its cursor is never re-examined. The rule 115 shipped applies to
a **cursorless** bot only, and the new bots the pool creates are exactly the ones that get routed correctly; the existing 20
keep their zones.

The honest fix is a *narrow* breach of cursor-wins, not a removal of it: when the bot's **own** route accumulates give-ups in
the current session - the signal `BotQuestMgr::AdvancePastQuest` / `State::GivenUpQuests` already holds, keyed to the guide -
the cursor should be re-selected the way a cursorless bot is, so the bot leaves a zone that is repeatedly killing it. The
cursor must still win over an *unrelated* better guide (that is what item 49 protects), and a route that has merely had one
bad step must not be abandoned.

Evidence to build the threshold from: `bot_problematic_quests` groups `step_kills_bot` by guide+race+class (7 groups over 3
guides at the time of item 115: Cape (1,1) 9 rows/24 hits; Duskwood (1,1) 4/32 and (1,10) 10/36; Northern Stranglethorn (1,1)
21/119, (1,2) 11/20, (1,5) 5/42, (1,8) 1/5), and the live log carries the per-bot give-up line to count from. Sequence this
**after item 117** lands: both edit `BotQuestMgr`.

**Item 117 shipped (`1bcdf6478e`, `BotQuestMgr` +204/-29): the item hunt advances through a source entry's spawns, and a
no-op interaction credit is refused.**
- **(a) The hunt now moves on.** `State` remembers the emptied spawns of a `(step, item)` (`HuntSpawnStep`/`HuntSpawnItemId`/
  `HuntEmptiedSpawns`, with `FindCreatureSpawnNear` and `RememberEmptiedHuntSpawn`), a spawn the bot arrives at without a
  dropper visible is marked, and `LootKilledTarget` marks the spawn a looted dropper stood on. A/B on the item-114 seed
  (Cape step 32, `collect` 58813 from 4 spawns at 28/39/55/63 yd, 120 s respawn): **BEFORE 4 kills all at the single nearest
  spawn, cadence 135/129/131 s, the step taking 6 min 49 s**; **AFTER 4 kills at 4 distinct spawns, cadence 14/27/18 s, 1 min
  53 s** - with the new line `walking to the next spawn of a source entry, (... N spawn(s) tried here)`.
- **(b) The no-op credit is refused.** A `kill` step whose friendly NPC is not an objective/starter/ender of the quest now
  logs the reason and advances instead of spinning: **BEFORE 955 `interacting with 'Ephram "Midriff" Moonfall' (entry
  43377)` ticks over the 240 s budget**, AFTER exactly **one** line
  (`'Ephram "Midriff" Moonfall' (entry 43377) is not an objective, starter or ender of quest 26595, so the interaction
  credits nothing; skipping the step`) in the same tick, **0** ticks.
- **Negative controls both pass**: a genuine multi-target kill objective is untouched (quest 187 x5: real `attacking`
  engagements, progress 0->1->2, no refusal - it did not reach 5/5 only because the bot died to a pack, item 115's pattern),
  and a **friendly NPC that *is* the quest's only objective still credits** (quest 28264 / `Archdruid Navarax` 47842: one
  credit, step advanced, `turned in quest 28264`).
- **One necessary change beyond the brief**: the guide-point walk moved *after* the spawn walk, because the seeded guide
  point is not navmesh-reachable - the bot hovered 3.4-5.2 yd short and re-issued that walk every tick, and since that
  branch returned before the spawn walk, an intermediate build "walked 4 spawns in a row *without ever reaching them*"
  (20 lines in 9 s). Trade-off recorded: for a source table with far spawns the bot now walks further than before.
- **Disclosure, verified by the parent**: the slice first edited the **live tree** instead of its worktree, moved the diff to
  its own tree and reverted within ~10 minutes. Checked here: `trinitycore/` is clean, the live binary contains **0** copies
  of the WIP marker, the live revision was the expected `59a0a59fff7b`, and the live config was never written. The mistake
  was real and fully contained - this is how it should be reported.
- **Gaps it states plainly**: the BEFORE did **not** end in `objective_no_credit` on that seed (with 4 spawns the one-spawn
  hunt still finished inside the budget, so the defect is *latency*, not a ledger row - the brief's claim was only partly
  right), the (b) BEFORE wrote **no** ledger row for 26595, and a phased/single-spawn source table was not exercised.
No config keys, no SQL.

### 119. Close out the ledger's tail with proof (dispatched as `LedgerTail`)

Continues items 112/113 on what they left behind: the **28 `needs_recheck` rows** (creditable objectives whose rows stopped
reproducing hours ago - item 113's own stated gap was that they need *a bot on that route*, not more static evidence) plus
the small buckets (`no_drop_source` 11, `areatrigger_stale` 7, `not_takeable` 6, `no_travel_mode` 1,
`objective_unreachable` 1).

Method is the one that worked twice: **age the rows against the real deploy moments** (`docker logs -t | grep 'TrinityCore
rev'` - the roadmap's patch prose has been wrong before), then give each row a verdict - *stale* (the code that caused it is
gone), *superseded* (its real cause now has its own reason key), *data* (no deliverer exists - name it and route it to
`local_sql_fixes/world/` or the user), or *ours* (a bot-side gap worth fixing) - with a proving query or a log line, and
close it `fixed = 1` with the proof in `detail`. Never delete rows. The negative control stays: a row that *is* creditable
keeps its row and its bot still progresses.

**Item 118 shipped (`b915c3ce16`, `BotQuestMgr` +190/-29 + `BotGuideMgr` +43/-35 + `worldserver.conf.dist`), and verified on
the live pool rather than only in a slice.** The rule is `BotQuestMgr::MaybeLeaveFatalRoute`: when the bot's **own** route
pass has accumulated `Bot.Questing.RouteLeaveGiveUps` (default **2**) give-ups that the ledger recorded as
`step_kills_bot`, the route is re-selected exactly as a cursorless bot's is - and the fatal guide is refused because the
leave re-reads the ledger's death rows first (`ReloadLethalGuides`), which is the row this very pass just wrote.

Live evidence (the deploy restart, first ~90 s):

```
Bot 'Jeremiah' leaving guide '...Northern Stranglethorn (10-70)' (316 steps): 10 of its quests each killed the bot 3 times and were given up for this route (Bot.Questing.RouteLeaveGiveUps = 2); taking '...Eastern Plaguelands (15-70)' (432 steps)
Bot 'Raiford'  leaving guide '...Northern Stranglethorn (10-70)':  8 of its quests ... -> '...Eastern Plaguelands (15-70)'
Bot 'Trailbot' leaving guide '...Northern Stranglethorn (10-70)':  6 of its quests ... -> '...Eastern Plaguelands (15-70)'
Bot 'Jonah'    leaving guide '...The Cape of Stranglethorn (10-70)': 6 of its quests ... -> '...Eastern Plaguelands (15-70)'
Bot 'Thibault' leaving guide '...Duskwood (10-70)' (237 steps):     2 of its quests ... -> '...Eastern Plaguelands (15-70)'
```

Exactly the trapped bots left - and the five are the ones the ledger's `step_kills_bot` rows named - while **16 other bots'
persisted cursors resumed untouched** and the pool stayed at 23 with `restarts=0`. This is the *narrow* breach of item 49's
cursor-wins rule working as intended: one bad step still keeps the cursor, a fatal pass does not.

Two notes for honesty: the slice hit its request budget and its main A/B report was replaced by a supplement, so the
claims above are **my own live observation** (the slice's transcript shows the same leave line at 13:32:07 on its stack);
and its own gaps are recorded: no cross-map leave was exercised, `State::ProblemStep`/`ProblemKeys` are deliberately not
cleared by the leave (the Zygor `next` hand-off does not either - a pre-existing wart), and `ReloadLethalGuides` runs one
aggregate query per leave event (not measured under fleet load).

**Item 119 shipped (outer artefacts `dev-tools/quest-ledger/item119-before.tsv`, `item119-verdicts.tsv`,
`item119-closure.sql`; **no inner commit** - its one code change failed its own A/B and was reverted): the ledger's tail is
closed with proof.**

- **Effect: open rows 374 -> 333** (41 closures, each `fixed = 1` + a `Decision` + a `CLASSIFIED (item 119)` proof tail).
  Per bucket: `objective_no_credit` needs_recheck **28 -> 8**, `no_drop_source` **11 -> 3**, `areatrigger_stale` **7 -> 0**,
  `not_takeable` **6 -> 0**, `no_travel_mode` **1 -> 0**.
- **The 28 `needs_recheck` rows were *re-run*, not argued about**: a bot seeded on each quest's own objective step (quest
  INCOMPLETE + partial objective data + the bot at the target spawn, and `character_queststatus_rewarded` **cleared** so
  `SkipSatisfiedSteps` cannot walk past it) - and **20 of them produced a real loot/credit/turn-in line** (e.g. `5545`
  looted `Bundle of Wood` then *turned in*; `26347` objective total 2 -> looted `Chasm Slime` -> 3). They are closed as
  stale.
- **`areatrigger_stale` was never a defect**: the row is written *after* the exploration objective is credited at the guide
  point (`BotQuestMgr.cpp:7743`), so it is blanket ledger noise for exploration quests - 21/18 characters have quests 62/76
  *rewarded* on live. Closed `not_a_defect`.
- **`no_drop_source`'s closures are backed by a shipped world fix**:
  `local_sql_fixes/world/2026_09_27_00_world_stranglethorn_quest_item_sources.sql` adds the missing
  `creature_loot_template` rows (60274 -> 4457..4461, 60270 -> 702, 58901 -> 1490, 58812 -> 772/1713), is applied live, and
  the live bots then completed/turned those quests in (`completed objectives for quest 26730` 11:44:37, `turned in 26818`
  12:31:42).
- **Its code change was reverted on negative evidence**: a `CanCompleteQuest` gate in `DoTurnIn`'s INCOMPLETE branch never
  fired for quest **26616**, which is a **proven data gap** (no `quest_objectives` row, `Flags` carries
  `QUEST_FLAGS_COMPLETION_EVENT`, so `CanCompleteQuest` needs `Explored` that only a scripted event raises - and this world
  has no wiring for it). No bot-side change can complete it.
- **Negative control intact**: 26674 (x2), 26731 (x3), 26809, 26810 stay open with live proof they progress (`used quest
  item 59363 ... on itself for quest 26674` 13:30:33); 9 more rows stayed open with their mechanism written into `detail`.

*Three systemic findings worth acting on:*
1. **Stale `step_index` is not resolvable for old rows.** The live `bot_guide_step` was re-imported after the 2026-09-25/26
   rows were written (the live Cape guide is 382 Alliance steps, the db-template clone 364), so an old row's index can point
   at a different step (**a first mapping put quest 176's row on step 147 = `accept quest 11`**). Rows written before a
   re-import must be re-mapped **by content** (`quest_id`/`action`), never by `step_index`.
2. **The slice DB template is older than live** (template ledger 648/605 vs live 861/358) - any measurement on a fresh
   template must copy the live guide tables and ledger first, or it is measuring a different world.
3. **A systemic data gap family: items listed only in `creature_questitem`.** The client's own quest-item list is never
   shipped as loot, so a quest whose only source is that list can never be looted: `26747`'s item 58179 (only on
   `Gan'zulah` 1061), `26630`'s 59148 (in **no** loot table at all), and a **new live row written during this task**,
   `27368` (item 60983, listed on `Crypt Stalker` 8555 / `Crypt Walker` 8556) - the same shape as the stranglethorn fix that
   already landed. That family is the next item.

**Measured effect of items 115/118 (2026-09-27, ~14:0x, on the live pool): the deaths collapsed.** Ledger writes over a
20-minute window: **`step_kills_bot` 3** (down from **18** in the same window earlier in the day, when the five trapped bots
were still in NST/Cape/Duskwood) - an **83 % drop** in the largest live pressure, with `prereq_missing` 12, `quest_declined`
13, `objective_no_credit` 5, `no_drop_source` 3. The bots that left are *progressing*, not merely surviving: `Trailbot`
116 -> 119 rewarded quests, `Thibault` 81 -> 85, `Raiford` 103, `Jonah` 116, `Jeremiah` 111, all at level 18-25.

**The mechanism's next iteration, observed:** Eastern Plaguelands - where all five went - has **its own** fatal step
(`Trailbot`/`Jonah` *died 3 times at step 20 (kill of quest 27371)*, `Hadrian` at `27372`, `Everard` at 189). That is the
design working as intended rather than failing: item 115 refuses a guide the **ledger** records as lethal, EPL is not
recorded *yet*, and once it is the next leave will avoid it too. The give-up set is per route (cleared when the route
changes), the lethal-guide list is ledger-driven, so the loop **converges** as long as some guide is not fatal - and it is
worth watching whether a bot can ping-pong between two fatal zones before the ledger catches up with both.

**Item 120 shipped (world SQL `local_sql_fixes/world/2026_09_27_04_world_creature_questitem_only_loot_rows.sql`, md5
`888fbe6e51f8f8c0a2a0c57338165b9a`, applied to live by the updater as `'AF0597C'`; artefacts under
`dev-tools/quest-ledger/item120-*`): the `creature_questitem`-only loot family, sized and fixed where it is fixable.**

- **The family is far bigger than the three known quests: 2 476 (item, quest) pairs / 2 183 items / 2 060 quests** - every
  item named in `creature_questitem` with **no row in any loot table** (`creature/gameobject/reference/spell/item/skinning/
  prospecting/milling/pickpocketing/fishing/disenchant/mail/npc_vendor/gameobject_questitem`), joined to `quest_objectives`
  Type 1. The enumeration query is `item120-enumerate.sql`.
- **It split the family instead of blanket-fixing it**, which is the whole value: **A = 178 pairs fixable** (61 that a bot
  guide actually farms + 117 for guides this pool never reaches) -> **287 `creature_loot_template` rows**; **B = 2 218 pairs**
  where *every* carrier has `ctd.LootID = 0` (so the creature has no loot table at all and a row keyed on it would **never
  be consulted**) - reported, not staged; **C = 67 pairs** where the **client itself says a spell creates the item**
  (`SpellEffect.EffectItemType`, e.g. 59147/59148 come from spells 81311/81315) - creature loot is the *wrong* mechanism;
  **D = 13 pairs** where `quest_template.StartItem` + `ProvidedItemCount > 0` hands the item over at accept.
- **One shape was deliberately refused as an over-fix**: item **192493** is listed on **322 creatures, 12 of them
  quest-givers/vendors** - that `creature_questitem` import is *not* a kill list, so adding 322 loot rows (some on friendly
  NPCs) would break content. It is named in `item120-not-touched.tsv`.
- **The SQL is safe by construction and proven so**: 818 lines (a scoped `DELETE` of its own 287 pairs + the `INSERT`),
  `Chance 100 / QuestRequired 1 / LootMode 1` (the precedent's shape, so it is only rolled for a player who *needs* the
  item); **blast radius 0** (no loot table it touches is shared with a creature that is not a client-named carrier); it
  **deletes nothing pre-existing** (live had 0 of those 133 items); and it is **idempotent** (applied twice -> 287 both
  times). Live now holds **298** rows with that comment shape - its 287 plus the 11 from the stranglethorn precedent.
- **Verified end to end on live's own revision** (`b915c3ce16ef`), twice: quest **26733** -> `hunting 'Crystal Spine
  Basilisk' (entry 689) for item 60213` -> `looted` -> `objective total 6` -> `objective step's quest is not active
  (complete)` -> `turned in quest 26733 (quest level 30, bot level 30, 4100 xp)`. The bot's *own* source query was the
  oracle throughout (`58179 -> 1061`, `60983 -> 8555..8558`, `60213 -> 689`, controls 0).
- **It refused to close a single ledger row, and that is the right call**: the fix had not reached the live world DB when it
  finished, so `fixed = 1` on the four open `no_drop_source` rows (26747 x2, 27368 x2) would have been a claim live could
  not back. **Close them once a live bot actually turns 26747 / 27368 in** - the criterion is items 112/113/119's: the row's
  own reason no longer applies.
- **Two honest partials**: quest **26747** is proven as a *source* (the hunt now engages `Gan'zulah` 1061) but not as a
  *completion* - `Gan'zulah` is a **named vehicle creature** (`VehicleId 921`) with `HealthModifier 2`, and the seeded
  level-25/30 bots died to it; and **27368**'s carriers sit in ~level 45-50 content while the pool is level 25-32, so only
  its static side is proven.
- **For the user's decision**: the **2 218 B pairs** (items whose carriers all have `ctd.LootID = 0`; **26 808 creatures**
  carry `creature_questitem` rows with no loot table) are a *different, much larger* data question - assigning `LootID` to
  thousands of creatures - and it is not settled whether that is a TDB import gap or intended.

### 121. Finish item 112's job: the 34 `prereq_missing` rows left at `needs_recheck`, and why the bucket still grows

Dispatched as `PrereqRecheck`. `prereq_missing` is the **largest open bucket (~221 rows)** and it is **still growing** (12
rows in a 20-minute live window at 14:0x) as the pool reaches new quests, so the bucket's *shape* matters more than its size.
Item 112 classified the 187 chain heads and closed 215 rows; item 119's own gap #6 records that **34 of those rows were left
at `decision = needs_recheck`** - these are those.

The slice ages them against the real deploy moments (never the roadmap's patch prose, which has been wrong before), gives each
a verdict with a proving query (*stale* / *superseded* / *data* / *ours*), closes the proven ones with the proof in `detail`,
and - half the deliverable - **explains the growth**: which heads are being written *now* and whether they are a new family
(a zone, a chain shape, a starter kind). That answer decides whether the next item is world data or bot code.

It must respect item 119's systemic caution: **old rows are re-mapped by content (`quest_id` + `action`), never by
`step_index`** - the guide was re-imported (the live Cape guide is 382 steps, the db-template clone 364), so an old index can
point at a different step entirely.

**Item 121 shipped (no code, no world SQL: 30 ledger rows closed in place, 4 deliberately kept open; artefacts
`dev-tools/quest-ledger/item121-{before.tsv,closure.sql,evidence.log}`; slice `slice/item121` @ `b915c3ce16`, built and
deployed to `wow-item121-worldserver`, then torn down).** `needs_recheck` is now **0 rows** for this reason key - the 34 plus
the 5 rows that item 113 had already `fixed = 1` while leaving the stale triage state.

- **The 34 are 20 distinct quests, and the reason key is never the defect.** Every one of them is the *cascade* of a head that
  is (a) dead data, (b) race-gated away from the bot, or (c) a step the bot's own pass gave up on. Verdicts: **data_gap 3
  rows** (147 x3, head 123), **bot_gap 3 rows** (6388, 6391, 26203), **not_a_defect 28 rows** (24 closed as stale/superseded,
  **4 kept open**).
- **The one hard data gap is a missing *item*, and no `local_sql_fixes/world/` file can fix it:** quest **123 'The
  Collector'** - head of 147 'Manhunt' (Elwynn, both in the guide) - has no creature starter and no gameobject starter, and
  its only declared source, `quest_template.StartItem = 2223`, **does not exist**: `hotfixes.item_sparse WHERE ID = 2223` ->
  **0 rows**, no item anywhere starts quest 123 (`item_sparse WHERE StartQuestID = 123` -> 0), and 2223 has no loot/vendor/
  `creature_questitem` row either. Nobody has ever rewarded 123. This branch reads items from the hotfix/DB2 import, so the
  route is the **user** (or a DB2 re-import), not world SQL.
- **The two `bot_gap` families are one code hole each, both provable from data:** `GetBlockingPrerequisite` applies the
  core's own **race/class exemption** to a `PrevQuestID` (so it returns 0 for a prerequisite this bot can never be offered,
  e.g. 27674 'To the Surface' for 26203, AllowableRaces 16448 = Gnome|race 15; 6387 'Honor Students' for 6391/6388,
  AllowableRaces 2116 = Dwarf|Gnome|race 12) - but `ClassifyTakeQuestFailure` and the ledger write do **not**, so the
  successor is recorded as `prereq_missing` with **blocking = 0**, which disables both `RewindToPrerequisite` **and** the
  successor-skip: the accept is re-attempted and the row re-counted on every pass instead of being classified a Variant
  skip. Fix = apply the same exemption in the classification/ledger path. (The row's own `detail` shows it: no "; this route
  already gave up on ..." tail, because there is no blocker to name.)
- **Growth, measured:** in the 80 minutes after the item-118 deploy (13:40) the bucket gained **33 rows over 17 quests in
  exactly two guides - Twilight Highlands (20 rows / 10 quests) and Eastern Plaguelands (13 rows / 7 quests)** - i.e. **the
  whole family is the pool entering two guides it has never walked**, one row per (quest, race, class), not a new shape. The
  rate tracks the entry and then decays (13:40 bucket 18 rows, 14:00 11, 14:20 2, 14:40 2). Cape of Stranglethorn is the same
  story from 09-26 22:46 (27 rows / 27 quests).
- **The Twilight Highlands head is dead data, and it is a *two*-gap chain:** the guide's entry is 28238 'Twilight Shores'
  <- 27106 'A Villain Unmasked' <- 27092 'Cataclysm in the Catacombs' <- 27072. **Neither 27092 nor 27106 appears in any
  `bot_guide_step` row** (`COUNT(*) -> 0`), so no route ever accepts them, and **their givers are unspawned**:
  `creature_queststarter 27092 -> 50049 'Jack Bauden'` with **0** `world.creature` rows, `28238 -> 29611 'King Varian
  Wrynn'` with **0**. So even a bot that had the Stormwind chain would fail the next link. That is the rule for the next
  item: **EPL/TH growth is data + the give-up cascade, not `prereq_missing`**.
- **The EPL roots are the *other* two reason keys, not this one:** 27385/27392 are `quest_declined` (a Structural,
  dependent-quests gate on StartItem-provided quests), and 27371/27372/27384 are `objective_no_credit` / `no_drop_source`
  (27384 "Pamela's Doll" is a genuine `no_drop_source` - item 120's family). The `prereq_missing` rows behind them are
  cascades and clear themselves when the head clears.
- **The negative control held, and it is the reason the count is 34 -> 4 and not 34 -> 0:** quest **26733 'Control Sample'**
  keeps its 4 open rows. Its head **26732 'Bad Medicine'** has content (`creature_queststarter 26732 -> 739 Brother Nimetz`
  with 1 spawn; objective item 2633 with `creature_loot_template` 940/941/942) and **its bot still takes it** - three live
  characters hold 26732 INCOMPLETE (`character_queststatus.quest = 26732, status = 3`: Hadrian, Jeremiah, Kuthbert). A seeded
  re-run on the slice reproduced both halves: seeded at the guide's `collect 26732` step with the quest INCOMPLETE at 3/7, the
  bot logged *"hunting 'Kurzen Medicine Man' (entry 940) for item 2633 of quest 26732 (objective total 3)"* -> *"looted 'Kurzen
  Medicine Man' (entry 940)"*; seeded at the head's own accept step it logged *"step 1/310 (accept) quest 26732"* and walked
  to giver 739. The **live cause** of those rows has its own key (26732/`step_kills_bot`, still open) - which is a
  `superseded`, not a `prereq_missing` defect.
- **The ledger writer will overwrite the classification, so the durable triage state is the `Decision` column.**
  `CHAR_UPS_BOT_PROBLEM` (`CharacterDatabase.cpp:875`) upserts `detail = VALUES(detail)`, so any text appended to a row that
  is re-armed is lost (this is why 26739/26765 still read `needs_recheck` after item 113 set `fixed = 1`). The verdicts here
  therefore live in `Decision` (which the upsert does not touch) + `item121-closure.sql`, and the `detail` proof for the four
  kept-open rows is knowingly transient.
- **Item 119's index caution confirmed, and its rule sharpened:** `step_index` is `state.Step`, i.e. an index into the
  *loaded route*, and the route is not the raw `bot_guide_step` list - the loader drops rows (NSTV Alliance: 316 rows, 310
  route steps), so a recomputed `ROW_NUMBER()` drifts (drift 0 at index 41, -2 by index 46 in Northern Stranglethorn). Of the
  34 rows, the two 26733 siblings written 09-26 13:43 carry `step_index` 56 and 112 for the same quest in the same guide -
  the pre/post-re-import pair.

**Item 121 shipped (outer `508954c` + `dev-tools/quest-ledger/item121-{before.tsv,closure.sql,evidence.log}`; no code
change): item 112's leftover is cleared and the bucket's growth is explained.**

- **Effect**: `prereq_missing` `decision = needs_recheck` **39 -> 0**; **30 rows closed with a verdict** (3 `data_gap`, 3
  `bot_gap`, 24 `not_a_defect`), 4 kept open as the negative control, 5 stale triage states cleared. Open `prereq_missing`
  **238 -> 210**.
- **Age is a real filter here**: **33 of the 34 rows have zero re-arms across all seven in-window deploys**; only one
  (`26733/1/1`) is deliberately live. Deploy moments came from the container's own log (`docker logs -t | grep 'TrinityCore
  rev'`), each mapped to its item by `git log`.
- **`data_gap`: quest 147's head 123 has no starter of *any* kind**, because the quest's own **`StartItem = 2223` does not
  exist** (`item_sparse WHERE ID = 2223` -> 0 rows; 2223 in every loot table + `creature_questitem` -> 0). And it is **not
  routable to `local_sql_fixes/world/`**: this branch reads items from the hotfix/DB2 import, so the route is a DB2
  re-import or the user's call.
- **`bot_gap` (3 rows) is a real code defect**: quests 6388/6391/26203 are **race/class variants**, and because
  `GetBlockingPrerequisite` applies the core's own race/class exemption and returns `blocking = 0`, the ledger write runs
  with nothing blocking - so neither `RewindToPrerequisite` nor the successor-skip fires and the accept is re-attempted and
  **re-counted on every pass** instead of being classified as a variant skip.
- **`not_a_defect` (24 rows) closed individually**: e.g. `239`'s breadcrumb target 11 is rewarded by 18 characters; the
  Gnome Starter six are stale (no bot walks that guide); and the `26794-26797` chain's head is started by gameobject 61,
  which five race-1 bots **hold rewarded**.
- **Negative control**: head **26732** keeps its four successor rows open, and it is proven live - giver 739 *with* a spawn,
  objectives and loot present, **three live bots hold it INCOMPLETE**, and a seeded re-run produced both
  `hunting 'Kurzen Medicine Man' ... looted` and `accepted quest 26732 (quest level 20, bot level 20)`.

**The growth, explained (the part that decides the next item)**: `prereq_missing` grew 33 rows over 17 quests in about an
hour, in **exactly two guides the pool had never walked** - **Twilight Highlands (30-70)** 10 quests/20 rows and **Eastern
Plaguelands (15-70)** 7/13, both entered at 13:40 today - and the rate **decays** as each pass walks past the entry (18 ->
11 -> 2 -> 2 rows per 20-minute bucket, nothing newer than 14:43). The bucket is an **advance indicator, not a leak**. Its
roots split cleanly: **Twilight Highlands is world data** (`28238 <- 27106 <- 27092 <- 27072`, where `bot_guide_step` has
**no** accept for 27092/27106 and `creature_queststarter 27092 -> 50049 'Jack Bauden'` and `28238 -> 29611 King Varian
Wrann` have **zero spawns** - an unspawned Stormwind giver chain), while **Eastern Plaguelands is the give-up cascade** over
27371/27372/27384, whose roots already carry items 120/117/118's keys. So the next item is *not* `prereq_missing` at all.

**Three structural findings it recorded rather than papered over**:
1. **A silent accept failure**. Twilight Highlands' `28597` has **two givers with spawns and no prerequisite**, yet no bot
   ever accepted it and there is **no ledger row at all** - the accept step's failure is *invisible*, which is precisely the
   class of defect the ledger exists to make visible (a guide-coordinate/phase mismatch is the plausible cause, unproven).
2. **Closure proofs are transient by construction**: `CHAR_UPS_BOT_PROBLEM` (`CharacterDatabase.cpp:875`) **overwrites
   `detail` on every re-arm**, so the proof appended to a row a live bot hits again is destroyed - the five stale-state rows
   it found had already lost item 113's proof. Only `Decision` + the closure SQL is durable.
3. **`step_index` is `state.Step` into the *loaded* route**, and the loader drops rows (NSTV Alliance: 316
   `bot_guide_step` rows -> 310 route steps), so a recomputed index drifts (0 at index 41, -2 by 46). Every verdict in this
   pass avoided it.

### 122. Three defects in the ledger's own write path (dispatched as `LedgerWrites`)

All three found by item 121, all in the machinery that *writes* the ledger rather than in questing itself:

1. **A race/class variant is re-counted forever.** Rows `6388/1/1`, `6391/1/1`, `26203/1/1` - quests gated on a
   race/class-restricted prerequisite (`6387 'Honor Students' AllowableRaces = 2116`, `27674 'To the Surface' = 16448`).
   `GetBlockingPrerequisite` applies the core's own exemption and returns `blocking = 0`, so neither
   `RewindToPrerequisite` nor the successor-skip fires and the accept is re-counted **every pass** instead of being a
   *correct* variant skip. The fix is to make the ledger write and `ClassifyTakeQuestFailure` apply the same exemption the
   prerequisite check already computes.
2. **A silently failing accept writes no row.** Twilight Highlands' `28597` has **two givers that exist with spawns**, no
   prerequisite, and no bot has ever accepted it - and there is **no ledger row at all**, so the failure is invisible. This
   is the exact class of defect the ledger exists to expose, and the brief requires the cause to be *proven*, not guessed.
3. **Closure proofs are transient by construction.** `CHAR_UPS_BOT_PROBLEM` overwrites `detail` on every re-arm, so a proof
   a triage pass appends is destroyed the next time a live bot hits the row - item 121 found five rows whose item-113 proof
   had already been lost that way. The durable state today is only the `Decision` marker plus the closure SQL.

Acceptance for each: an A/B (the variant row stops re-counting and logs a variant skip once; the 28597 case becomes visible
with its proven cause; a proof survives a re-arm while `occurrences` still counts up), with negative controls that the
classifications already correct are unchanged - variant skips stay silent, real defects still record.

**Item 122 shipped (`e7a52e77b5`, 8 files +315/-27, plus the migration
`sql/updates/characters/master/2026_09_27_01_characters_bot_problem_proof.sql`): the ledger's own write path.**

- **Defect 1's *premise* was stale, and it proved that before changing anything**: item 75's core patch `fd6d3660fe` already
  makes `Player::SatisfyQuestPreviousQuest` **exempt** a prerequisite the character can never be offered, so the accept now
  *succeeds* - on the unmodified binary `6391` was `accepted` and then `turned in`, and the rows' `last_seen` had not moved
  since 2026-09-25 19:49. The *residual* defect was reproduced by seeding a **second gate** (`6392.NextQuestID = 6391`): the
  row then re-counted (2 -> 3 -> 4) exactly as the ticket described.
- **The fix names the exempt principle and classifies the real gate**:
  `prerequisite quest 6387 cannot be offered to this bot (its own race/class mask excludes it), so the core does not let it
  block` -> `declining quest 6391 (...); skipping its steps`. The `prereq_missing` row then **froze** (occurrences 2,
  `last_seen` 09-25) and a new `quest_declined` row carries the honest outcome - and the slice refused the ticket's own
  wording where it would have been dishonest ("the wording *variant skip* cannot be honest here").
- **Blast radius proven scoped**: only 4 rows / 75 hits change, all quest `583/1/*`, itself frozen by the same core patch.
- **Defect 2's cause is proven and it was a real bug**: `28597`'s accept never walked because `DoAccept` returned on
  `PhaseBotInto`'s `true` when the phases were **merely already entered** - live, `phased into the giver's phase, retrying`
  then `step 18 (accept) timed out after 180000 ms, skipping`, with **no ledger row** (the silent failure). The natural
  control is decisive: another bot 94 yd away `accepted quest 28597`, so the blocker was the swallowed walk, not data, a
  prerequisite or phasing. After the fix the walk happens (one in-place retry, then a real travel plan).
- **Defect 3**: the ledger gains a **`proof` column the writer never assigns**, with `detail` frozen once a proof is present
  while `occurrences`/`last_seen` still count up - so a triage closure survives the next re-arm (item 121 found five rows
  whose item-113 proof had already been destroyed that way).

### 123. The live stack was blind to branch migrations (it crash-looped on item 122), and the recreate reverted the binary

Found the hard way, on the live server, and worth its own item because **every future migration inherits both hazards**.

**Symptom**: after deploying item 122 the worldserver **crash-looped** (`restarts=13`, fleet 0) with
`Could not prepare statements of the Character database` / `In mysql_stmt_prepare() id: 610 ... Unknown column 'proof' in
'field list'`.

**Cause 1 - the live stack never saw the migration.** `docker-compose.yml` mounted only `local_sql_fixes/{world,characters}`,
so the live auto-updater read the **image's** `sql/` - and the image predates the branch's newest migrations. The updater
therefore reported `>> Character database is up-to-date!` and **silently skipped**
`2026_09_27_01_characters_bot_problem_proof.sql`, leaving the freshly built statement referencing a column that did not
exist. The fix (already present in `stacks/compose.slice.yml`, which is why *slices* applied branch migrations while the
*live* stack did not - the irony is the point) is now in the main compose too:
`- ./trinitycore/sql:/home/circleci/project/sql:ro`. Verified: the next boot logged
`>> Applying update "2026_09_27_02_characters_bot_problem_proof.sql" '030C462'`.

**Cause 2 - a colliding update id.** The first cut used `2026_09_27_01_...`, but `2026_09_27_01_characters_no_starter_triage.sql`
already holds that id and is applied; a migration whose id is not newer than the newest applied one is skipped. Renamed to
`2026_09_27_02_characters_bot_problem_proof.sql` (commit `9ce280ac04`, patch 147). **Rule for the future: a new
`sql/updates` file must take a *free* id, and the id must be newer than the newest applied row in that database's `updates`
table** - `SELECT name FROM updates ORDER BY name DESC LIMIT 1` answers it.

**Cause 3 - the recreate reverted the deployed binary.** `docker compose up -d --force-recreate worldserver` (needed to pick
up the new mount) restarts the container **from the image**, and the image's binary was built from `880d1ba7317f` while the
live server had been running the branch HEAD deployed by `./dev-loop.sh`. The fleet briefly ran code eleven items old. The
order that works is **recreate first, then deploy**: `docker compose up -d --force-recreate worldserver` followed by
`./dev-loop.sh --force` - and `worldserver --version` must be checked after any recreate.

**Recovered state**: `9ce280ac04c3 (bots branch)`, `proof` column present, the update recorded, **23/23 bots online,
`restarts=0`**. Both fixes are in the repo (compose mount + renamed migration), so the next migration applies on its own.

**Item 123 prevention shipped (`dev-loop.sh`): a migration preflight that refuses to deploy when a migration would be
silently lost.** `deploy()` now runs `migration_preflight()` first, which encodes both causes and fails closed:

- **cause 2** - for each of the four databases it lists the tree's `sql/updates/<db>/master/*.sql`, skips the ones already
  in that database's `updates` table, and for every *unapplied* file checks that its id (`YYYY_MM_DD_NN`) is **newer** than
  the newest applied row. A file that is not newer is one the updater treats as archived and **will skip**, so the deploy is
  refused with the exact file, id and blocker named; it also warns about ids reused inside the tree.
- **cause 1** - it verifies the target container actually has a mount at `/home/circleci/project/sql` (without it the
  updater reads the *image's* stale copy and skips every migration the image predates).

Verified by exercising the real deploy path (a touched source file forces the rebuild/deploy step), with a synthetic
migration reusing the applied `2026_09_27_01` id present:

```
error: sql/updates/characters/master/2026_09_27_01_characters_zz_preflight_test.sql is unapplied and its id (2026_09_27_01)
       is not newer than the newest applied row (2026_09_27_02_characters_bot_problem_proof.sql), so the updater will skip it.
error: the migration preflight failed (roadmap item 123) - fix the sql/updates id or the sql/ mount, then re-run
restarts=0        <- the live server was never restarted: the refusal happens before any copy
```

A blocked deploy costs seconds; a crash loop costs a fleet. Both fixes plus this guard are committed, so the class is closed
rather than merely understood.

### 124. The route-leave is not durable anywhere (observability, not a defect)

Item 118's leave is the session's most consequential behaviour change - a bot abandons a guide after its own pass accumulated
`Bot.Questing.RouteLeaveGiveUps` death give-ups - and **nothing keeps a record of it**:

- the line is logged at **INFO**, and `Appender.Server=2,2,0` means INFO never reaches `logs/worldserver/Server.log`;
- the container's own stdout is capped (`max-size: 10m, max-file: 3`), so the five leaves observed at 13:40 today are
  **already rotated away** - a fresh `docker logs | grep 'leaving guide'` returns nothing, and a future session cannot answer
  "how often do bots abandon routes, and which ones?" at all;
- the ledger cannot carry it either: `bot_problematic_quests` is keyed on a quest, and a leave is a property of a *route*.

So the mechanism is proven working (five bots left NST/Cape/Duskwood and 16 cursors stayed) but **unmeasurable after the
fact**. Options, cheapest first: (a) log it at ERROR level, which is what reaches `Server.log` - semantically wrong (a leave
is not an error) and it would mix a behaviour signal into the error log; (b) write a ledger row with `quest_id = 0` and a new
reason (`route_left`), which fits the existing write path but stretches the ledger's meaning; (c) add a `leaves` counter
column to `character_bot_route`, which is where the cursor and the give-up set already live - the clean home, but it is a
**migration**, and after today's incident (item 123) a migration is a deliberate act, not polish. Recorded for that decision
rather than done now.

**Item 122's third fix verified live (closing the arm its own slice left PARTIAL).** The slice proved the *BEFORE* half - a
marker appended to `6391/prereq_missing`'s `detail` at 15:42:10 was **gone** after the unpatched writer touched the row - and
confirmed the migration applies idempotently and the patched server runs, but its *clean same-row re-arm* was defeated by run
collisions. That is the arm the live stack can supply, so it was run there:

```
BEFORE  27450/no_drop_source/1/1   occ=10  last=16:01:46  proof=NULL
set     proof='CLASSIFIED (item 122 live check)'  (as a triage pass would)
AFTER   27450/no_drop_source/1/1   occ=13  last=16:14:17  proof='CLASSIFIED (item 122 live ...'
        verdict: detail FROZEN (proof kept)
```

**Three live re-arms in fifteen minutes** (10 -> 13), the proof intact, and `detail` **not** overwritten - the exact fixed
behaviour, on the real fleet rather than a fixture. The test then cleaned up after itself: the synthetic `proof` was cleared
and its marker stripped from `detail` (the freeze had preserved it, which is the fix working), leaving the row with its own
text, `proof = NULL`, `occurrences = 13` and **nothing synthetic anywhere** (`SELECT COUNT(*) ... WHERE detail LIKE '%live
check%' OR proof LIKE '%live check%'` -> 0).

**The ledger, stratified (2026-09-27, the `decision` markers items 61/113/119/121 left).** The raw open count mixes by-design
rows with real defects, so this is the honest reading:

```
step_kills_bot      undecided        79 rows / 408 hits   <- the live pressure (the deaths)
prereq_missing      undecided       150 / 336   data_gap 62 / 788   route_artifact 43 / 349   bot_gap 15 / 137
quest_declined      undecided        47 (by design: item 67 - a structural decline is NOT a defect)
objective_no_credit undecided        27 / 103     needs_recheck 8 / 48
accept_refused      undecided        17 /  25     <- item 122's NEW reason, live
no_drop_source      undecided        10 / 46      data_gap 3 / 19
objective_unreachable undecided       3
```

**`accept_refused` firing is itself the live verification of item 122's silent-accept fix** - the key is new
(`BotQuestMgr.cpp:1423`), it did not exist before that patch, and the formerly-invisible case (`28597`) now has rows. But the
rows name something *new and actionable*: **`CanAddQuest false (quest log full or missing item)`** - the bot **reaches the
giver and is refused because its quest log is full** (27614 was 112 yd from its guide point, 26955 was **4 yd** away, i.e.
already there). A full log stalls the route, and nothing in the controller manages the log. That is the next item.

### 125. A full quest log blocks the route (dispatched as `QuestLogFull`)

The controller tracks the quests it has **given up on** for the route (`State::GivenUpQuests`, persisted with the cursor) and
**skips their steps** - but it never **abandons** them, so they keep occupying quest-log slots. When the log fills, every
accept is refused (`accept_refused` / `CanAddQuest false`, 17 rows) and the bot stands at a giver it cannot use. The slice
establishes the core's log limit and what the observed bots' logs actually hold, then makes the bot abandon what it has given
up on (with a dependency check: never a quest the route still needs, nor one whose successors it will want), and if the log is
*legitimately* full says so with a named policy instead of stalling silently.

**Item 122's first fix verified live, and its `bot_gap` family closed with proof (the `proof` column's first real use).**

- **The variant rows are frozen**: `6388` and `6391` (`prereq_missing`, race 1/class 1) were last written **2026-09-25
  19:49:58/19:49:57** and `26203` at **16:47:38** - none has been re-armed since, which corroborates the slice's own finding
  that the premise had already been fixed by item 75's core patch.
- **The family is closed**: `UPDATE ... SET fixed = 1, proof = 'FIXED by 6346a6e5dc (roadmap item 122): the ledger write now
  applies the same race/class exemption GetBlockingPrerequisite computes ... live re-confirmation is impossible while no bot
  walks those guides (0 of 29 cursors)'` closed exactly **15 rows / 4 quests / 137 hits** - the `bot_gap` share of the
  stratified view - and `prereq_missing`'s `bot_gap` count is now **zero open**. The closure is honest about its own limit:
  no live bot walks a Dun Morogh cursor (0 of 29), which is also why the `quest_declined` row item 122 saw has not appeared
  live.

**And the bucket's growth is confirmed as *advance*, not leakage**: of the 292 open `prereq_missing` rows, **154 predate this
session**, and the newest arrive from zones the pool had just entered - **Vashj'ir 17 rows**, **Western Plaguelands 14**,
Twilight Highlands 9 (all first seen 16:11-16:32 today) - exactly the pattern item 121 predicted ("each refused head writes
one row per (quest, race, class) plus its cascade, and the rate decays as the pass walks past the entry"). A growing ledger
here means the fleet is *reaching new content*, which is the point.

**Item 125 shipped (`f97cb1ed45`, 4 files +463, migration `2026_09_27_03_characters_quest_log_full.sql`): a full quest log no
longer blocks the route - and the cause was not what the ticket said.**

- **The facts first, and they moved the target**: `MAX_QUEST_LOG_SIZE = 35` and the gate is `Player::CanAddQuest ->
  SatisfyQuestLog`, which runs *after* the giver was found and `CanTakeQuest` passed (which is why the live rows are
  in-range refusals). Of the fleet's **558 log rows across 29 routed bots**, only **22 (3.9 %)** were quests the controller
  had given up on - the ticket's premise, and the *small* half. **480 rows (86 %) were `no_step_at_all`**: quests **no step**
  of the bot's own copy of its current guide names - accepted on a guide it has since **left**, never turned in, never
  abandoned, and whose give-up set was **cleared when the route changed**, so nothing remembered them. Of a full log's 35
  slots, **20-23 already carried an open ledger row for that bot's own race/class** (`step_kills_bot`, `objective_no_credit`,
  `prereq_missing`, `no_drop_source`) - the bot's own triage verdicts sitting in its log.
- **The fix** (`BotQuestMgr::FreeQuestLogSlot`, called from `DoAccept` right after `CanTakeQuest` passes and only when the log
  is actually full): **tier 1** abandons every quest of `State::GivenUpQuests` that is on the log, through the core's own
  handler (a synthetic `CMSG_QUEST_LOG_REMOVE_QUEST`, the same trick `DoAccept` uses for accepts) so
  `TakeQuestSourceItem`/`RemoveTimedQuest`/the quest tracker/`OnQuestStatusChange` all still run; **tier 2** (only if still
  full, gated by the new `Bot.Questing.AbandonUnwantedQuests`, default 1) drops quests the current route can **never** use,
  fewest credited objectives first, lowest quest id on a tie.
- **The guards are the part that makes it safe**: never a quest any *remaining* step of the route names; never the current
  step's quest (`ResolveStepQuest`) or the one whose objectives the step has been crediting; never a wanted successor's
  prerequisite (`PrevQuestID`/`DependentPreviousQuests`/`NextQuestID` membership); never one the core keeps
  (`QUEST_FLAGS_EX_NO_ABANDON_ONCE_BEGUN` with a completed objective). One info line per decision names the quest and the
  reason. If nothing is droppable the accept is skipped with a durable **`quest_log_full`** row instead of standing at the
  giver - no silent stall.
- **Verified live, and it closes the loop on the session's other work**: the slot count is reported, and the quests it
  abandons are exactly the ones the ledger indicted -
  `Bot 'Jonah' abandoned quest 27371 to free a quest-log slot: the route gave up on it for this pass [step_kills_bot]` (the
  Eastern Plaguelands step-20 quest measured earlier), `Bot 'Jeremiah' abandoned quest 27368 / 27420 ...
  [objective_no_credit]`, `... freed a quest-log slot for quest 27618 by abandoning what the route had given up on (33 of 35
  slots now used)`. Tier 2's own ledger row is exemplary: *"dropped while accepting 25709: the quest log was full (35/35) with
  quests this route still wants and quests it has no step for; the rule took the quest with the fewest credited objectives
  (0) of 35 unusable ones, lowest quest id on a tie (Bot.Questing.AbandonUnwantedQuests)"*.
- **Its method notes are worth keeping**: computing `wanted_now` needed the *exact* load ordering
  (`ORDER BY step_order, id` with the faction filter), steps are deduped per quest (a guide names one at two indexes), and
  `wanted_now` had to be `COALESCE`d - both were real overcounting bugs found while building the fact table.
New key: `Bot.Questing.AbandonUnwantedQuests` (default 1; `worldserver.conf.dist:4758`, 39-line block; the live config is
untouched). The migration took the **free, newer id `2026_09_27_03`** - and the preflight added after today's incident
validated it on the way in (the deploy proceeded with no complaint, which is the pass case).

### 126. The residual deaths (dispatched as `DeathFrontline`)

`step_kills_bot` is the ledger's largest live bucket (85 rows / 408 hits). Items 115 and 118 cut the *rate* by 83 % (18 -> 3
writes per 20 minutes) without eliminating the cause, and item 125 just freed the log slots those dead quests occupied - so
what is left is the *residual*, and the evidence already frames two questions:

1. **Why does item 101's pack guard never fire?** The live log has **0** `refused before engaging` lines while carrying
   ~3 269 `takes the pack fight` decisions and ~746 `holds off the pack`. Is that guard **dead code** (a bug) or **superseded
   by design** (patch 0136's rule is to engage a pack the quest requires)? A proven "by design", with the patch that made it
   so, is a valid and useful answer.
2. **What is the current frontline** - which guides/steps kill, with the target's spawn density, elite flag and level delta,
   and whether the **retreat** (item 106) fires before the death. The measured case to include is Eastern Plaguelands
   **step 20** (a `kill` for quest **27371**), which killed three bots 3x each today.

Only then a fix, and only one the numbers support - a camp-size gate on the approach, an elite check, or a retreat/re-engage
interaction - with negative controls that a single target behaves exactly as before and that a **quest-required** pack is
still engaged (otherwise the route would stall). If the honest conclusion is that the residuals are ordinary risky fights
and the machinery is already right, that is the answer to prove with the rate.

## User corrections, 2026-09-27 (three, and two of them close open items)

1. **Chromie Time's client rendering: verified by the user ~12 h before this note.** Item 65/67 recorded that "only a real
   client can confirm the rendering" - it now has. That gap is closed; no further client check is needed for the timeline.
2. **The LFG era mask (item 68): closed by the user's observation.** As a **Dragonflight timewalking character** (`Amelia`),
   the LFG offers **only** `Random Dungeon (Dragonflight)` - so the era mask *is* applied. The item's open note ("`Amelia` is
   `df` yet queued `Random Classic Dungeon`") described the state *before* patch 0075 restored the random pool; with the pool
   restored and the mask filtering, the observable matches the design. Item 68 is done - no bug.
3. **The LFG flow itself: the user is right, and my instruction was wrong.** Their words: *"the dungeon run should NOT work
   like this. i want to be able to use LFG and they join my group automatically. I should not need to invite bots manually to
   do so. It was originally a workaround you suggested before the bots group-filling was fixed."* Telling them to `.bots
   invite` / `/invite` was the pre-fill workaround, not the feature. The feature exists and is wired for exactly this:
   `BotLfgMgr` runs a fill sweep on its own clock (its comment: *"How long one waiting human is left alone between two fill
   attempts. The sweep runs on its own clock..."*) and the live config means "fill a waiting human's queue"
   (`Bot.Dungeon.Enabled = 1`, `QueueWithoutPlayer = 0`, `DungeonId = 0`, `PartySize = 5`).

### 127. The LFG must fill a human's group with no manual invites (dispatched as `LfgAutoFill`)

The user's report is the spec: queue through the LFG as a human, and bots join the group **automatically**. The live
`status` output already points at a concrete blocker - **7 bots sit in the LFG `in dungeon` state while questing on the
mainland**, a stale state that removes them from the fill candidate pool (this is the **stuck watchdog** item 49's gap lists
as still open). The slice proves the fill end to end with **zero manual invites**, fixes the stale state (with the candidate
pool counted before and after), confirms what `QueueWithoutPlayer = 0` / `DungeonId = 0` mean for a *human's* queue, and
reports exactly what the user should see in-game - and if anything in the code still makes an invite necessary, that is the
bug to fix rather than to document.

**Item 126 shipped (`8d11e3691925`, `BotQuestMgr` +233/-57, key `Bot.Questing.MaxEngageCamp` = 2 in the dist only): the
engagement gate now measures the *living* camp - and the slice's most valuable output is the two things it refused to claim.**

**Q1 answered: the pack guard is inert by design, not dead code.** `RefuseTargetAboveBot` (`BotQuestMgr.cpp:6434`) is the only
emitter of `refused before engaging`; the live log has **0** of them in 4 h 13 min against 5341 pack-fight / 1270 hold-off /
3194 retreat decisions. Why: **every live bot runs Chromie Time** (`chromieTimeExpansionId = 5` on all 33 rows), so
`ConditionalContentTuning` redirects the death steps' tunings (13/18/35) to **3011 = [10..cap]** and `GetLevelForTarget`
returns the bot's own level. The clincher is empirical: over **2 258** live `attacking` lines (which print both levels),
`|target - bot|` is **0 for 1314 and 1 for 944 and never >= 2**, so the guard's condition is unreachable. Patch 0132 says so
in its own commit message; the effective guard for these deaths is patch 0136's pack gate.

**Q2: the deaths are *bystanders*, and the elite hypothesis is dead.** In the 4.2 h window: 264 give-ups, **99 % with a
retreat on the same step**; last-retreat attacker counts `1:78, 2:106, 3:45, 4:14, >=5:20` - so **90 % are multi-attacker**
and only **27 (10 %) true 1v1 losses**. Attacker occurrences are **normal 2106, elite 60 (2.8 %), boss 5**: the elite check
is **refuted**. And the attackers are mostly not the quest's: **1759 of 3017 attacker slots (58 %) are not the step's target**
(Geologist, Snapjaw Crocolisk, Vale Howler, Skullsplitter Panther, Elder Stranglethorn Tiger...), **117 of 139 windows (84 %)**
had at least one foreign attacker, and one named attacker's nearest spawn was **127 yd away** (a straggler). The retreat
cycle makes it worse: **1537 of 2069 resumes (74 %) re-engaged while attackers were still on the bot**. Rate: 5809 deaths in
4.21 h = **62.7 per bot-hour**, give-ups 2.85 per bot-hour - and the item-115/118 cut **reproduced** (2.8 row-writes per
20 min against the 18 it started from).

**The fix, chosen because the numbers rank it first**: a camp-size gate on the approach widened from the step's *spawn table*
to the **living camp** (`CountNearbyHostiles` over attackable, non-critter living creatures; `Bot.Questing.MaxEngageCamp`,
default 2, `0` = the pre-126 path - audited, not asserted), plus the log throttle that removes the 4780-line flood (which was
**one bot on one step** re-deciding every tick; only 8 (bot, step) pairs produced all 5341 lines).

**Its A/B, including the negative half**: same binary, same seed (NST step 218, `kill 687` for quest 26772, a camp of 3),
only the key differing - BEFORE: attacks 8, retreats 11, deaths 3, **give-ups 1**, max attackers **11**; AFTER: attacks 6,
retreats 6, deaths 3, **give-ups 0**, max attackers **6**, with **17 new refusals and 16 re-opens**. So it halves the
escalation and removes the give-up, but **does not change the death count at that seed** - because those deaths are **1 v 1**
losses, which a camp gate cannot fix ("that residual is the level/rotation/content question, not this one"). Controls: the
**quest-required pack still engages** (EPL step 20, every spawn in a camp of >= 3: 11 attacks, the route does not stall) and
the single-target control is reported as **partially observed** - the slice declines to claim a clean instance it did not get.

**Two corrections, one of them to a previous finding**: (a) the earlier "the ledger's `step_index` is stale" is
**withdrawn** - re-mapped against the computed runtime index it lands within 0-6 (the offset is a collect row versus the kill
leg it feeds) and EPL's `20` *is* the kill-45444 step; (b) the seed bot's eviction was `.bots create` adding it to
`character_bot_roster`, which `BotPoolMgr` then logs out past `Bot.AutoLogin.Max` - even at 11; the slice disables the pool
for an A/B.

**Follow-ups this opened**: the 20 s hold budget is marginal for long walks (the first AFTER hold walked 120 yd, overran
`BOT_ENGAGE_HOLD_MAX_MS` and fell back - a distance-aware budget is worth doing); the 1 v 1 residual is a level/rotation
/content question of its own; and **quest 26772's world objective is `Type = 1 (MONSTER)` with `ObjectID = 3863`, but 3863 is
the *item* 'Jungle Stalker Feather'** (the guide's line is `collect 5 Jungle Stalker Feather##3863 |q 26772/1`), so the kill can
never credit - a world-data fix, not a bot one.

**User-reported, fixed same-hour: the `Global Affix Stalker` (171322) in a normal Dragonflight dungeon**
(`local_sql_fixes/world/2026_09_27_05_world_affix_stalker_mythic_only.sql`, applied live + a restart so the spawn mask is
re-read). The user, a level-16 character in **The Azure Vaults** (map 2526) through the Dungeon Finder, reported it
"constantly hitting me/party members... causing me to lose health and quickly die", and said it should (a) never attack and
(b) exist only on mythic+ - both correct: in retail it is a mythic+ affix *controller*, not a combatant.

The world data proves the intent and the defect at once: its three spawns carry `spawnDifficulties = '1,2,8,23'` (**every**
difficulty; 1 = Normal, 2 = Heroic, 8 = Mythic, 23 = Mythic+), while the sibling spawn `197697` on the same map carries
**`'8,23'`** - the mythic-only pattern TDB already uses. Its template is `faction 14` (hostile) with `unit_flags 33554432`
(no `UNIT_FLAG_NON_ATTACKABLE`), which is why it aggroed and auto-attacked. The fix sets all three spawns to `'8,23'` and the
template to `faction 35` (the friendly faction the world data already uses) `| UNIT_FLAG_NON_ATTACKABLE`. Verified after
applying: three rows `8,23`, `faction 35`, `unit_flags & 2 = 2`, 23 bots back up, `restarts = 0`.

**The "correction to item 126" dispatched with item 128 is itself withdrawn: the datum is explained and item 126's verdict
stands (re-derived on my own count, item 128).** The note read `Bot 'Everard' attacking 'Diamond-Blade Shredder' (entry 45185,
level 35 (for this bot 30), bot level 30)` as a **viewer-visible delta of 5**; the line prints *three* numbers and the 5 is the
wrong pair. `level N` is `Creature::GetLevel()` - the spawn's own level, here tuning 56's `MaxLevel` = 35, and 45185's 27
spawns are all on **map 0**, so the datum is an open-world fight, not an instance one. `(for this bot M)` is
`GetLevelForTarget(bot)`: exactly what the guard reads (`BotQuestMgr::GetStepTargetLevel`, `BotQuestMgr.cpp:6499`, then
`RefuseTargetAboveBot`, `BotQuestMgr.cpp:6513` against `Bot.Questing.MaxTargetLevelDelta` = 3) and what the client is drawn.
Measured myself over the live fleet (402 `attacking '...' (entry N, guid Creature-..., level N (for this bot M), bot level B)`
lines in the current log rotation, rev `880d1ba7317f`): `|M - B|` = **0 x213, 1 x202, never >= 2** (the guard's condition is
unreachable), while `|N - B|` = 0 x26, 1 x103, 3 x10, 4 x24, **5 x120**, 8 x9, **10 x60, 11 x44, 12 x6** - 59 % of the lines
show a spawn >= 5 levels above the bot and 27 % >= 10, and **none of them is a refusal** (`refused before engaging`: 0 in the
live container, 0 in the slice stack). The call site is reached (`objectiveLeg` = Kill|Mob|Collect|Objective|Complete|Use|Cast|
Click, `BotQuestMgr.cpp:3499`; the call at :3665 runs on every objective tick that is not a hazard/retreat/travel/cast hold)
and the refusal log is not hidden (both branches log at INFO under the same `bots` category as the `attacking` lines). **So the
guard is live code the live fleet never trips, because per-viewer projection resolves a step's target to ~the bot's own level -
not dead code**; it *would* fire where a band excludes the viewer (the unfixed DF-dungeon rows below make a level-16 bot's
target resolve to 70, a delta of 55). Item 126's other findings stand unchanged (90 % multi-attacker deaths, 58 % foreign
attacker slots, the elite check refuted, the living-camp gate halving escalation).

**Item 127 shipped (`718ed23ae299`, 6 files +244/-36, new key `Bot.Dungeon.StuckSeconds` = 60 in the dist only): the stale
LFG state cleared, and the user's role bug solved from the client's own data.**

**The stale `in dungeon` state, root-caused**: `LFGMgr::MakeNewGroup` writes `LFG_STATE_DUNGEON` for the group and every
member, `_SaveToDB` persists it, and **only `Group::Disband` deletes the `lfg_data` row** - so a run that ended while the
process was down is **resurrected at boot** (`GroupMgr::LoadGroups` JOINs `lfg_data` -> `Group::LoadGroupFromDB` ->
`LFGMgr::_LoadFromDB` -> `SetState(DUNGEON)` -> `SetupGroupMember`), and nothing ever re-validated the claim for a member
standing on the mainland. The watchdog (`BotLfgMgr::CheckStuckDungeonState`) asks the core's **own** question
(`sLFGMgr->inLfgDungeonMap(guid, mapId, difficulty)`, the test `LFGPlayerScript::OnMapChanged` makes); after
`Bot.Dungeon.StuckSeconds` (60) of contradiction an **all-bot** group is disbanded through the core's path and any other bot
is only `LeaveLfg`'ed. **Verified live**: `in dungeon 10 -> 6 -> 4` as it worked through the remnant groups, with
`Disbanding the stale LFG group (store id 2, 4 bot member(s)); they return to the fill pool`. Its live `lfg_data` snapshot
was exact: rows `(1,1,5)`, `(2,1,5)`; groups with `groupType 12` (`GROUP_FLAG_LFG|LFG_RESTRICTED`);
`group_member` = `1:{9,10}`, `2:{6,7,11,13}` = 6 of the 7 stuck bots.

**The role display, solved from the client's own generated API docs** (not from memory or a forum):
`Blizzard_APIDocumentationGenerated/LFGConstantsDocumentation.lua` defines **`LFGRole { Tank = 0, Healer = 1, Damage = 2 }`**
(`LFG_ROLE_NO_ROLE = -1`, `LFG_ROLE_ANY = 3`), and the ready popup draws `GetLFGProposal()`'s role string via `_G[role]` with
`'NONE' -> 'DAMAGER'` (`Blizzard_GroupFinder/Shared/LFGFrame.lua`, `LFGDungeonReadyPopup_Update`) - so **any value outside
0..2 renders "Damage"**. `lfg::ClientRoleId` was returning a **1-based** 1/2/0, so a healer declaration (mask `0x05`) reached
the popup as `2` = `LFGRole::Damage`: exactly the user's *"Your Role: Damage"*. Item 80's table had the wrong id space (it
read `ROLE_DESCRIPTION1..3`, a *different* enum), which is why a later "live verification" reverted the conversion - the
item's own comment now records the `LFG_ID_TO_ROLES` reading as the third wrong mapping tried.

### 129. The LFG group lifecycle when a *human* leaves (dispatched as `LfgGroupLifecycle`)

The user's spec, verbatim, is the requirement: *"if the bots are configured to dungeon without a player, they need to
re-queue in the group finder to find their missing roles again, to ensure they have a full group. and alternative, if the bots
are configured not to dungeon without a human player, is when a human player leaves the dungeon group, they should all leave
too, except without the dungeon deserter debuffs (there are two: 71041 and 71328, both must be .unaura or find an
alternative in the trinitycore code), so they are freed up to join more dungeons immediately."*

A third case came from the live evidence: after leaving a run the user was **invisible to the fill** - `.bots dungeon status`
reported `Waiting real players: none (no non-bot session is in LFG_STATE_QUEUED)` while they were queued as Healer+Leader,
because their own `LFG_STATE_DUNGEON` was stale. Item 127's watchdog is **bot-only**, so the slice extends the same
re-validation to a **human** whose claim the core's own `inLfgDungeonMap` test contradicts - no relog should be needed.
Negative controls: a human still inside the dungeon is untouched, and a legitimately queued/full group is never disbanded.

**User-reported, root-caused in one query: a bot is leading the fill's group, which is why the dungeon is `Level ??` and
lethal to them.** Live, while the level-16 human was in The Azure Vaults:

```
groups.guid 1  leaderGuid 10 = 'Everard', a level-31 BOT
  members: Levelbot 32, Everard 31, Furybot 30, Trailbot 26, Amelia 16   <- the human, who QUEUED AS LEADER
```

**A dungeon does *not* scale to its leader - item 128 refuted that reading three ways**: the spawn's content band ([70..70] for
the unfixed rows) yields 70 to *any* viewer whatever the group's shape; a single teleported bot with **no group at all**
reproduces it on the same binary; and no path in `Creature::ApplyLevelScaling`/`CreatureTemplate::GetDifficulty`/
`Map::GetDifficultyID`/`Player::GetDifficultyID` reads a leader's level (`ScalingPlayerLevelDelta`/`MaxCreatureScalingLevel`
are never written in this tree). The `??` and the "huge damage on any attack" were the instance's creature data, and **128**
fixed them (world data: the dungeon's own band, projected per viewer, damage included). The fill seating a **bot** as leader of
a group formed to fill a *human's* queue is still wrong on its own merits, so **129** keeps it: seat the **human** as leader
and choose **level-appropriate** candidates (the party is 10-14 levels above the human, which LFG is supposed to match by).
Neither item substitutes for the other: seating the human as leader cannot re-scale a spawn whose band excludes her.

**A second, quantified live finding from the same session: in-instance assist fires for one party and barely for the other.**
Assist lines per party in the same minute: the user's group **Everard 9, Levelbot 7, Furybot 6, Trailbot 3** assists of
`Amelia`, against another LFG party's **Sparky 43, Shank 38, Botwarrior 36** assists of `Quiver` - a ~10x difference on the
same binary. The strongest structural difference between the two parties is the one above (the user's is led by a bot whose
own victim logic may gate everyone else's assist), which is a testable hypothesis rather than a coincidence: **item 131**
(`AssistReliability`) is dispatched to state when assist fires from the code path, explain the 3-9 vs 36-43 gap from it, and
make every member assist an attacked member without breaking the tank's threat discipline or the out-of-combat behaviour.

Also noted from the same session's client log: it sends `CMSG_MYTHIC_PLUS_REQUEST_MAP_STATS` (unhandled), which is adjacent
to the mythic+ affix NPC that was spawning in normal dungeons (fixed today).

### 128. What level a viewer sees: instance creatures, and the guard verdict re-derived (shipped as world data)

The user's report is "every creature in The Azure Vaults reads `Level ??` to my level-16 character, and I take huge damage on
any attack". **Both halves are one mechanism: the same per-viewer projection item 45 gave the open world, starved of a band
that contains the viewer.** Verified live and read-only with the diagnostic item 45 already ships (`.bots scaling <viewer>
<other> <entry>`, `cs_bots.cpp`), rev `880d1ba7317f`:

```
Creature 'Conjured Lasher' (entry 196102, guid Creature-0-1-2515-0-196102-0000000008): spawn level 70, content tuning 2156
  'Quiver' level 16, Chromie Time df (record 16, mask 0x200), flags[0] 1, sees the spawn: yes
    spawn tuning 2156 -> viewer tuning 2156, band [70..70] -> level 70, hp x1.000, dmg x1.000, armor x1.000
    decoded: Level 70, EffectiveLevel 70, ScalingLevelMin 70, ScalingLevelMax 70, ScalingLevelDelta 0
  'Shank' level 15 -> level 70   'Botwarrior' level 30 ('Shrieking Whelp' 187159) -> level 70
```

**Mechanism, with the file:line.** `world.creature_template_difficulty` row `(196102, DifficultyID 1)` carries
`ContentTuningID = 2156`, and `ContentTuning 2156 = MinLevel 70, MaxLevel 70` with **no `ConditionalContentTuning` rows at
all**. The map's difficulty is the LFG dungeon's own (`LFGDungeons` 2332 The Azure Vault `DifficultyID = 1`; `Map::
GetDifficultyID() = i_spawnMode`), `CreatureTemplate::GetDifficulty` (`Creature.cpp:252`) picks that row,
`Creature::ApplyLevelScaling` (`Creature.cpp:3122`) reads the creature's per-difficulty tuning **before** it ever considers
`MapDifficulty` (the map fallback at :3127 runs only when that tuning is 0), `SelectLevel` (`Creature.cpp:1610`) sets the
spawn's own level to the band's `MaxLevel` = 70, and `Creature::GetLevelForTarget` (`Creature.cpp:3230`) clamps each *viewer's*
level into the same band. The projection **is** per-viewer - the number even moves with the viewer's own XP
(`Player::SetXP`, `Player.cpp:2136-2141`: under 50 % to the next level a player sees scalable creatures one level lower) - but
the band excludes every viewer below 70, so 16, 15 and 30 all resolve to 70 and the client draws `Level ??`. **The open world
differs only in its data**: those creatures carry a band that contains (or Chromie-Time-redirects to) the viewer's level -
`Diamond-Blade Shredder` (45185, tuning 56 = [30..35], all 27 spawns on map 0) reads `level 35 (for this bot 30), bot level
30`, and `Stranglethorn Tiger` (682, tuning 18 -> 3011 = [10..90]) measured at one spawn with two viewers: `Hadrian 18 ->
Level 18 (dmg x0.425)` and `Trailbot 21 -> Level 21 (dmg x0.588)`.

**What a viewer reads after the fix** (the `Level`/`EffectiveLevel`/`ScalingLevelMin`/`ScalingLevelMax` the client is sent
through `Creature::WriteUnitDataUpdateForViewer`, plus the multipliers the fight uses):

| viewer | before (normal rows = 2156) | after (normal rows = 2939) |
|---|---|---|
| 16, Chromie Time df | Level 70, band [70..70], hp x1.000, dmg x1.000 | **Level 15, band [10..70], hp x0.067, dmg x0.065** |
| 16, no timeline | Level 70, hp/dmg x1.000 | Level 35, band [35..70], hp x0.293, dmg x0.281 |
| 80, Chromie Time df | Level 70, hp/dmg x1.000 | Level 70, hp/dmg x1.000 (**unchanged**) |
| 80, no timeline | Level 70, hp/dmg x1.000 | Level 70, hp/dmg x1.000 (**unchanged**) |
| open world, any level | per-viewer (18 / 21) | unchanged |

The damage half is that same projection: `Unit::DealDamageMods` (`Unit.cpp:815`) scales the creature's outgoing damage by
`attacker->GetDamageMultiplierForTarget(victim)`, `Unit::DealDamage` (`Unit.cpp:830`) divides the damage it takes by
`victim->GetHealthMultiplierForTarget(attacker)`, and armour goes through `GetArmorMultiplierForTarget` (`Unit.cpp:1695`) -
all `GetLevelForTarget`-derived, which is why "huge damage on any attack" and the `Level ??` were one bug (`dmg x1.000`).

**The fix is world data, no core change** (`local_sql_fixes/world/2026_09_27_06_world_df_dungeon_creature_content_tuning.sql`,
id `2026_09_27_06` = free and newer than the newest applied row; the worldserver's own updater applies it at the next
restart): the Normal-difficulty rows of the three Dragonflight dungeons that have spawns take the **dungeon's own** tuning -
the one its `LFGDungeons` row carries and the one the core's own join check reads (`LFGMgr.cpp:2005`): 2515 The Azure Vault ->
`2939` [35..70], 2526 Algeth'ar Academy -> `2940` [45..70], 2451 Uldaman: Legacy of Tyr -> `2938` [25..70]. Each redirects
under Chromie Time (flags[0] bit 0, set by `Player::SetChromieTimeConditionalFlags`) to a level-up band (2939 -> 2587
[10..70] measured), so a Chromie Time viewer gets **their own level** while a player outside a timeline keeps the dungeon's
advertised band. **TDB already uses exactly this shape for the fourth DF dungeon that has spawns - Ruby Life Pools, map 2521
-> 2548 [10..70] -> 2912 - which is the untouched control, byte-identical before and after**; three of the four had lost it.
580 rows changed (2515: 215x2156 + 3x2157; 2526: 186x2157; 2451: 176x2555). Heroic (difficulty 2) reaches a tuning through
`DifficultyEntry(2).FallbackDifficultyID = 1`, so the migration materializes that fallback as an explicit difficulty-2 row per
entry (192 rows, `INSERT IGNORE` on the `(Entry, DifficultyID)` key) **before** the update: Heroic keeps exactly the values it
resolved before (2156/2157/2555) and only Normal changes. No affected entry spawns on a second map or in the open world
(checked: 0), the DIFFICULTY_NONE rows are unreachable for these spawn masks, the other Normal-row tunings on these maps are left alone (checked and intended: 94 rows of critter `141587 Rat` on 2451 at
tuning 81 = [1..1], which is the critter family - `Unit::IsCritter` = `type 8`, `Unit.h:1037`; friendly `11073 Annora` at 217 =
[15..30]; non-attackable `198172 Ambient Sound Controller` at 2057; the mythic+ controller `171322` at 1279 = [1..max]; and
friendly `196143 Green Dragonflight Alum` at 2552 = [40..70], 5 levels looser than Algeth'ar's 45-floor but no fight), and
re-running the file is a no-op.

**A/B, same binary on both sides** (rev `880d1ba7317f`; the slice stack runs the same worldserver image as live, so only the
DB differs): BEFORE, a level-16 viewer on map 2515 read `spawn tuning 2156 -> viewer tuning 2156, band [70..70] -> level 70,
hp x1.000, dmg x1.000`; AFTER the same viewer on the same spawn reads `spawn tuning 2939 -> viewer tuning 2587, band [10..70]
-> level 15, hp x0.067, dmg x0.065`, with a level-80 viewer still `level 70, hp x1.000`. The updater logged `Applying update
"2026_09_27_06_world_df_dungeon_creature_content_tuning.sql" 'FC3698A'...` and recorded it in `world.updates`. **Negative
controls**: the open-world pair above is *measured*, not inferred (both viewers keep their own level, and the SQL's scope was
checked to contain no map-0 entry); the max-level instance case is unchanged in both timeline states (the band's max is 70
either way).

**Not the leader** (item 129 carries the corrected dispatch): the band yields 70 for any viewer whatever the group's shape, a
lone bot with no group at all reproduces it, and no code path in the scaling chain reads a leader. Seating the human as group
leader is not sufficient for the user's requirement; the per-viewer projection is what carries the level *and* the damage.

**Why a level-16 player was in a 35-70 dungeon at all (separate, still open)**: `GetRandomAndSeasonalDungeons`
(`LFGMgr.cpp:2486`) filters the *random* wrapper (2350, band 2155 = [10..70]) - a level-16 player passes it - while the
specific Azure Vault (2332) is banded [35..70] by its own LFG row. The core's per-dungeon join check *does* use that band
(`LFGMgr.cpp:2005`: MinLevel 35 > 16 would return `LFG_LOCKSTATUS_TOO_LOW_LEVEL`), so **[INFERENCE]** the specific dungeon was
rolled client-side and the fill path did not put the human's join through that check. Handed to the fill's owner rather than
patched here: it is why a level-16 character was in a 35-70 dungeon, and with no timeline even a correctly-banded creature
reads the band's floor (35), not 16.

**Notes for other slices**: `CMSG_MYTHIC_PLUS_REQUEST_MAP_STATS` is registered `STATUS_UNHANDLED`/`Handle_NULL`
(`Opcodes.cpp:811`) - a client stats request with no difficulty handling behind it, unrelated to the affix NPC fix (the
stalker's tunings 1279/749 are outside this file's scope and its spawns are already mythic-only). The in-instance assist gap
is item 131's.

**Gaps, stated rather than fixed**: the drawn glyph (`Level ??` vs a number) is client-side, so I claim the numbers the server
sends, not the pixel. The dungeons' bands come from their `LFGDungeons` rows (TDB's own convention, unverified against retail
in-game). Maps 2516/2519/2520/2527 (Nokhud Offensive, Neltharus, Brackenhide Hollow, Halls of Infusion) have **no creature
spawns at all** in this world DB, so their rows could not be checked. And outside a timeline a viewer below a dungeon's floor
still reads the floor: per-viewer does not mean "no floor".

**Item 128 shipped (world SQL `local_sql_fixes/world/2026_09_27_06_world_df_dungeon_creature_content_tuning.sql`,
applied live + restarted; A/B capture in `dev-tools/instscale/item128-ab.log`): the Dragonflight dungeons' Normal rows
carried max-level tuning, and that is why a low-level character saw `Level ??` and took max-level damage.**

- **Mechanism, confirmed live and reproduced with a single group-less bot**: `Conjured Lasher` (196102) has
  `creature_template_difficulty.ContentTuningID = 2156` at `DifficultyID 1` (Normal, = `Map::GetDifficultyID()` for the LFG
  dungeon), and **2156 is `[70..70]` with ZERO `ConditionalContentTuning` rows** - no Chromie Time redirect, so every viewer
  below 70 is clamped up to 70. The per-viewer projection is `Creature::GetLevelForTarget` (`Creature.cpp:3230`) fed by
  `ViewerDependentValues.h:630-690`, which is what the client draws; `Unit::DealDamageMods` uses the same band, which is the
  "huge damage". The open world differs only because its rows carry bands that contain the viewer (entry 45185 tuning 56 =
  `[30..35]`; entry 682 tuning 18 -> 3011 = `[10..90]`).
- **The fix**: the Normal rows of 2515/2526/2451 (218 + 186 + 176 rows) take the dungeons' own tunings (2939 / 2940 / 2938),
  so they redirect under Chromie Time like the rest of the world. **Ruby Life Pools (2521 -> 2548) was the untouched control
  and was already correct.** Applied live, verified: the three maps now resolve to 2938/2939/2940.
- **A tail is still to be judged** (asked of the slice): a handful of **Normal**-difficulty rows on those same maps carry
  other tunings - `81` x94 on 2451, `217`, `2057`, `1279` x2 on 2515, `2552` x2 on 2526. Either deliberate (a different
  creature family), the same defect the CASE missed, or a deliberate exclusion - recorded rather than assumed.

**Two corrections of my own claims, both caught by this slice - keep this pair in mind, they are the same mistake twice:**
1. **The leader is NOT the mechanism**, and seating the user as leader would not have fixed the `??` (a group-less bot
   reproduces it; `ApplyLevelScaling` reads the creature's own difficulty row and never a leader/average/party level).
2. **My "delta of 5" correction of item 126 was a misread.** `attacking '<mob>' (… level N (for this bot M), bot level B)`
   prints **three** numbers: `GetLevel()` = the spawn's *own* level (N = tuning 56's MaxLevel 35; entry 45185's 27 spawns are
   all map 0, i.e. open world), while **`GetLevelForTarget(bot)` = M = 30 is what the guard reads** (`BotQuestMgr.cpp:6499`)
   and what the client is drawn. `|N - B|` is a number the guard never touches. Re-measured over 402 live lines: the guard's
   input `|M - B|` is 0 x213 / 1 x202 / **never >= 2**, against `|N - B|` reaching 124. **Item 126's "inert by design"
   verdict therefore STANDS**, and the withdrawal I recorded earlier is itself withdrawn.

**Item 128's tail, audited per entry: not the same defect, the CASE missed nothing.** The slice checked every leftover family
against the defect class it had defined ("a **Normal** row whose band cannot contain a low-level viewer *and* belongs to a
**combat** creature"):

- `2451` / tuning 81 / 94 rows = **one entry, `141587 'Rat'`** - a **critter** (`creature_template.type = 8`,
  `Unit::IsCritter()`), whose band is `[1..1]` for every viewer (level 1, no XP, never aggroes; `ApplyLevelScaling` even skips
  the map fallback for critters, `Creature.cpp:3128`). Deliberate - and it cannot hit the user.
- `2451` / 217 = `11073 'Annora'`, a **friendly quest NPC** (`faction 35`), band `[15..30]` with a timeline redirect -
  contains a low-level viewer, correct.
- `2451` / 2057 = `198172 'Ambient Sound Controller'`, non-attackable ambience, no combat.
- `2515` / 1279 = **`171322 'Global Affix Stalker'`** - the mythic+ affix controller fixed earlier today; band `[1..max]`, so it
  scales to any viewer. Nothing to do - a nice confirmation that today's two reports touched the same corner of the data.
- `2526` / 2552 = `196143 'Green Dragonflight Alum'`, a **friendly** dragonkin, band `[40..70]` - not the `[max..max]` class and
  it contains a level-40+ viewer. The only imprecision: Algeth'ar's own band is 45-70, so a level-40..44 viewer floors at 40
  instead of 45 - **a 5-level looseness on a friendly, non-combat NPC**, left alone deliberately.

**And the fix's expected effect for the live user, stated precisely** (their character is a `df` campaign character: live
`Amelia level 16, chromieTimeExpansionId 16`): tuning **2939 redirects to 2587 = `[10..70]`**, so they should read
**Level 15** (16 once past half-way to 17 - the core's own under-half-XP rule, `Player.cpp:2136-2141`) with
`ScalingLevelMin 10 / ScalingLevelMax 70`, and `Conjured Lasher` hits for about **6.5 %** of what it did (`dmg x0.065`,
`hp x0.067`). **Without an active timeline the same row gives 35** (`dmg x0.281`, the dungeon's own floor) - the redirect is
what Chromie Time triggers, so the `df` campaign must be the *active* timeline for the low number to show. The oracle is
read-only and needs both viewers on the creature's map, so it becomes available the moment the user re-enters with a bot
party: `.bots scaling <botA> <botB> 196102` prints the spawn tuning, the band and the client block.

**Item 128 verified by the user in-game (the confirmation the fix needed).** Their words: *"when i joined, we entered azure
vault, the few creatures seem to be level 15 for me"* - exactly the prediction (Level 15 in the `[10..70]` redirect for a
level-16 `df`-campaign character, with damage cut to ~6.5 %). So the `Level ??`/max-level-damage report is closed end to end:
the world-data tuning fix, applied live, observed in a real client.

**Two further LFG bugs from the same session, both in item 129's scope:**
1. **The leader choice is still wrong most of the time.** Three runs with the human queuing as Healer+Leader: `leaderGuid` =
   **Everard** (a level-31 bot), then **Amelia** (the human, correct), then **Quiver** (a level-16 bot). Note the scaling bug
   is *independent* of this (item 128 disproved the leader link), so the impact is not the `??` - it is that a human's group
   is led by a bot when they asked to lead, which the fill must make deterministic.
2. **A stale LFG state on a human is a client-visible dead end**: *"i left, despite leaving the dungeon group it still shows
   me queued, but the `leave queue` button is disabled for me. logging off and logging in again fixed that, but it's a bug."*
   That is the same human-state case item 129 already has, now with the consequence made explicit - the client shows a queue
   the player cannot leave. The slice's acceptance now includes it.

**Still open from the same session**: a bot that *accepts* a proposal then leaves immediately (`Everard`), and a group stuck
at 4/5 where the client's own refill prompt produces nothing even after the stranded bot's `wait fill` marker was cleared by
hand - both reported to item 129 with the live state (three bots queued, none joining, one damage slot open).

**User-reported stand-still rotation, routed to item 131 with a hypothesis.** Their words: *"they tend to stand still in
_non-combat_ mode, if their rotations do not allow a spell or ability to be cast. I notice the Furybot casting thunderclap,
but once it's on cooldown, it just stands still and not auto-attack or use other abilities"*. The live log for that exact bot
in their instance shows it **is** casting (41 rotation casts in 8 min) and **is** assisting (`assists 'Amelia': attacking
'Conjured Lasher' - the leader's victim`), so the report is about a *state* rather than a permanently dead bot. Two mechanisms
are visible and could each produce it: the **threat ceiling** pauses the attack and resumes it
(`resumes attacking ... its threat 12873.0 is 72% of 'Amelia's 17866.2 (ceiling 80%)`) - a bot in a pause attacks nothing,
which reads as standing still - and the rotation is a **"cast the first passing step, else nothing"** walk with no fallback to
auto-attack when every step is gated or on cooldown. The sharpest hypothesis comes from their own phrasing: they may be
quoting our diagnostic `out of combat (every step requires it)`, i.e. the bot is `attacking` a victim while **not
`IsInCombat()`** - which would disable auto-attack *and* gate every `in_combat` step at once. Item 131's acceptance now
includes: a bot with a live target must always be doing something (a cast, an auto-attack, or an explicit reason - a threat
pause is legitimate but must say so), and never stand still silently while its group is being attacked.

**User-confirmed: a bot attacks a *corpse* forever, and it is two composed faults.** Their words: *"Well, `Levelbot` is
attacking a dead monster non-stop."* (and earlier: after killing a `Crystal Fury`, it "seems to be spamming a skill
(whirlwind maybe?) repeatedly, somehow not leaving combat"). Live evidence: **64 casts of `190411` (Whirlwind) on the same
`Crystal Thrasher` within 90 s, and *no* `attacking` line** - so it is the **rotation** casting, not an auto-attack - and the
spell's gate is `min_targets = 2` (`bot_rotation_condition`, spec 72).

So the composition is: **(a) a dead victim is not cleared** (combat never ends, and something re-pins the target), and
**(b) the rotation's `min_targets` count includes dead creatures**, so the AoE step keeps passing - and Whirlwind does not
itself require a living target, so nothing else stops the cast. Item 126's `CountNearbyHostiles` (living, attackable,
non-critter) is the definition the rotation's gate should use too. Routed to item 131 with the acceptance: after the last mob
of a pack dies, the bot leaves combat within a tick or two, stops casting, and the AoE step stops passing - with a negative
control that a pack with living members still gets the filler. This likely also explains the user's earlier "not leaving
combat" report and why bots can look idle or odd after a pack dies.

**Note on process**: the Whirlwind report was first checked against the data and *looked* correct (the cleave gate is present,
and one cast per cooldown on a living target is intended), so it was nearly filed as 'not a bug' - the user's direct
observation of a *dead* target is what turned it into a real defect. Recording it because the same shape will recur: a
gated ability can be right in the data and still fire forever when the *target* is wrong.

**Item 129 shipped (`e1dc2c72b015`, 5 files +592/-5: `BotLfgMgr` +410, `LFGMgr` +39, `LFGQueue` +31, dist +28; new key
`Bot.Dungeon.MaxLevelDelta` = 3): the LFG group lifecycle, and it corrected a third diagnosis of mine with data.**

- **My "watchdog leniency" diagnosis was wrong**: `dungeon 2332 = The Azure Vault, MapID 2515, DifficultyID 1`, so
  `inLfgDungeonMap(guid, 2515, 1)` was **true** for those eight pinned bots - their claim was *not* stale and the map test is
  not "any dungeon map". **The run had simply been abandoned**, which a map test can never see. The fix is better than the
  diagnosis: with `QueueWithoutPlayer = 0` an LFG run whose members are all bots **has no human by definition**, so it is
  abandoned - stateless, no contradiction needed - and `LeaveDungeonRun` clears `TeleportState` before rolling a member out,
  which is the pending teleport that re-placed `Levelbot`/`Sparky`. The `.bots teleport` workaround is no longer needed.
- **(2) `QueueWithoutPlayer = 0` verified**: on the human's departure the bots leave the run **without the deserter** -
  `Bot 'Trailbot' left the dungeon run ... without the deserter: deserter aura no -> removed, random-dungeon cooldown no ->
  removed, and a teleport still in flight was cleared so it cannot re-place it`, x4, with `n_groups 0 / n_lfg_data 0 /
  n_group_member 0` and the only `71041` row being the human's own. BEFORE (same harness, unpatched HEAD) reproduced the
  defect: the bots stayed in the dungeon and the LFG run survived the human's departure.
- **Leadership is now deterministic**: BEFORE `leaderGuid 10 = Everard` (a bot), AFTER `2 = Amelia` (the human). Mechanism:
  the fill **no longer declares `PLAYER_ROLE_LEADER`**, and `LFGQueue::CheckCompatibility` prefers a non-bot between two
  candidates.
- **The accept-then-leave bug the user hit is fixed**: `LFGMgr::TeleportPlayer`'s refusal block now computes `alreadyInRun`
  and `teleportWasPending` and only rolls a member out when neither holds. BEFORE logged exactly their symptom:
  `Player Furybot was refused the teleport into dungeon 2356 ... Result: 6. / Rolling Furybot out of the group so it can be
  queued again.` - leaving the group at four.
- **The level band is finally enforced**: `Bot.Dungeon.MaxLevelDelta` (3) passes over a candidate more than N levels above the
  waiting human. Worth recording *why* it is needed: the dungeon's own DB2 band alone would **not** have refused the live
  level-26-32 bots against a level-16 human (dungeon 2356 -> CT 2937 -> Min 15 / Max 70), so the delta is the part that does.
- **Two honest partials**: (1) the `QueueWithoutPlayer = 1` **re-queue was refused by the finder** and the slice did not pin
  which gate (`LFGMgr::JoinLfg` refuses *silently*, and `Logger.lfg=2` hides its result line) - it falls back to the verified
  leave, and the next step is `Logger.lfg=3` or leaving the instance before re-queueing, as the module reference does;
  (3) the **human stale-claim re-validation is code-path-only** (the harness has no disconnect-path leave), and its note is
  worth keeping: a *solo* human with a stale `DUNGEON` claim can **already** re-queue (`JoinLfg` accepts a player with no group
  whatever their old state), so the observable value is on the **client** (`LeaveLfg`'s dungeon branch now sends
  `LFG_UPDATETYPE_REMOVED_FROM_QUEUE`, which is the disabled `Leave Queue` button) and on the deserter **aura** removal.

**Harness lesson for future slices (worth a line in AGENTS.md, added there):** a slice harness can make a **non-bot** session
testable in a port-less stack - a synthetic `WorldSession` over a loopback socket pair plus a `WorldScript` that answers the
human's proposal and finishes their worldport - and `WorldSession::ResetTimeOutTime(false)` is **required**: a session that
never received a packet reads as idle on its first `WorldSession::Update` and has its realm socket closed, which deletes it
60 s later. The slice reverted its harness before committing and saved it at `/tmp/item129-harness-cs_bots.cpp`.

**Item 131 shipped (`fbf0ef7445af`, 4 files +551/-216: `BotAI` +583, `BotRotMgr` +18, dist +67): the in-instance assist, and
the cause was the threat ceiling's *reference*.**

**Mechanism, and it explains the two-party difference exactly.** The assist was **anchor-keyed**: the anchor resolves to the
leader if it is a real player, else the party's first real player, else the leader bot - so in the user's **bot-led** party
every follower's anchor was **the human**, and `IsRealPlayer(anchor) = true` switched the **80 % threat ceiling on with that
human as the reference**. The live line is the whole bug: `Bot 'Trailbot' holds its swing on 'Shrieking Whelp': its threat
3521.0 is 475% of 'Amelia's 742.0 (ceiling 80%, ...); threat holder: 'Trailbot'` - **the enemy's own threat holder was told
to stop swinging**. Same bots, only the anchor changed: anchored to the human 1-2 assists/min, anchored to a bot leader
7-9/min. So a bot leader is not a *gate* - it is the **absence of a human** in the anchor resolution that turned the ceiling
off, and the human anchor is what turned it on *against the wrong member*. (My earlier leader-vs-assist suspicion was
directionally right and mechanically wrong; the slice's version is the one that survives the data.)

**The fix**: `ResolvePartyAssistTarget` resolves over the **group** (the anchor's victim, then the party **tank's**, then any
member's, else the nearest enemy attacking a member); `IsPartyFighting` keeps a target while *any* member is fighting it; the
leash is measured from the **nearest party member** rather than the follow anchor; and `ResolveThreatReference` uses the
party's **designated tank** when it is in the fight, else the member holding the **most** threat - with the follow anchor
deliberately *not* a ceiling reference of its own (item 96's prevention happens while the human still holds the enemy, so
holding whoever took it from her would only freeze the party). `UpdatePartyAssist` no longer needs an anchor at all: the gate
is "in a group with somebody else on this map", so the group's own **leader bot** assists too, while a solitary bot still
does not.

**And the fourth symptom is fixed**: `BotRotationMgr` now drops a **dead victim** (`AttackStop`) instead of leaving it as
`GetVictim()` when no living attacker happens to be present - the user's *"Levelbot is attacking a dead monster non-stop"*,
which was the rotation casting at a corpse because the AoE gate accepted it. A **held** swing also re-states itself every 10 s
(`BOT_ASSIST_HOLD_RELOG_MS`), so a pause is never silent - the rotation has no auto-attack fallback while held, which is what
made "standing still" invisible in the first place.

**Still to observe live** (the slice's A/B is on its own stack): the assist rate in a party led by a *human* on the deployed
build - the number to watch is assists per minute per member, which was 1-2 with the human as anchor and should now match the
7-9 of the bot-anchored party.

### 132. The live pressure is one zone (dispatched as `LiveZoneStall`)

Measured 2026-09-27 ~18:35 (`last_seen > NOW() - INTERVAL 30 MINUTE`): `prereq_missing` 10, `quest_declined` 7,
`objective_no_credit` 4, `objective_unreachable` 1, `step_kills_bot` 1 - **all but one in `Twilight Highlands (30-70)`**, and
the top open rows read `prerequisite quest N not rewarded (it is incomplete)`, i.e. the prerequisite is *on the log* but
unfinished (26747/26731/26743/26730, 57-76 hits each). Item 121 already recorded TH's roots as `28238 <- 27106 <- 27092 <-
27072` with **zero spawns** for `creature_queststarter 27092 -> 50049 'Jack Bauden'` and `28238 -> 29611 King Varian Wrynn`
and **no accept step** for 27092/27106 in the compiled guide.

The slice quantifies the stall, splits it into ours / data / by-design / the user's call, does the first two (with an A/B or
a verified turn-in), closes what it proves under the established closure convention (`fixed = 1` + the proof + a `Decision`,
never deleting rows) and names what stays open. "This zone is an unspawned giver chain and only a content decision can fix
it" is an acceptable outcome if said with the proving query.

**Outcome (2026-09-27): the live pressure moved to Blasted Lands, and its cause was world data - a viewer-side phase.**
Re-read at 18:35 UTC, the hottest bucket was no longer Twilight Highlands but `prereq_missing` in
`Blasted Lands (15-70)` (10 rows / 44 hits in 30 min), every row reading `prerequisite quest N not rewarded (it is
none)` and naming a chain head: 25714, 25702, 26166, 26170, 26173, 26175. The bot does not rewind into them - it
stands *on* the giver and gives up: `Bot 'Levelbot' step 45 (accept) quest 25714: giver 5393 not in range (guide
point (-11038, -3445) is 0 yd away)`, then `step 45 (accept) timed out after 180000 ms, skipping`, and the successor
writes the ledger row. **The zone was unreachable for everyone in it, not only for bots**: `.bots scaling Levelbot
Furybot 41158` answered `No creature 41158 within 100 yd` for every entry probed (5393, 9540, 5385, 16841, 42298,
42299, 5525, 8022) while the bot stood inside a nest of 70+ Nethergarde Defender spawns, `characters.
character_queststatus`/_rewarded held **no row at all** for any quest in 25700-25730, and the live log has **zero**
combat lines for the zone's mobs.

Root cause, measured with a temporary probe on `slice-blstarter` (since reverted):
`Bot 'Levelbot'` stands on the giver's own spawn point, the creature is **found** with
`FindNearestCreatureWithOptions(..., .IgnorePhases = true)` and **not found** without it, and the probe printed
`bot phases [2801 3971] | target phases [<none>]`. Phase 2801 is `phase_name`'s
*"6.0 Invasion - Blasted Lands (A) Phase"*. `world.phase_area` maps area 4 to 2801/3146/3971/3972, and
`ObjectMgr::LoadAreaPhases` (`ObjectMgr.cpp:10378`) applies them to **every character standing in the zone**;
`PhaseShift::CanSee` (`PhaseShift.cpp:108`) needs both sides unphased or a non-empty *intersection*, so the zone's
own spawns - **2 071 of 2 080 carry no phase** (`SELECT phaseid, COUNT(*) FROM creature WHERE map=0 AND
position_x BETWEEN -12500 AND -10000 AND position_y BETWEEN -4600 AND -2400` -> `0:2071, 169:7, 2801:1, 3146:1,
3971:1, 3972:1`) - are invisible inside the phases those rows impose.

**Shipped as data** (`local_sql_fixes/world/2026_09_27_07_world_blasted_lands_present_phase.sql`): the four
`phase_area` rows for area 4 are deleted (idempotent `DELETE`). The auto-updater applied it at the next boot on the
slice stack (`SELECT COUNT(*) FROM phase_area WHERE AreaId=4` -> 0) and the **A/B** is:

* before: `step 139 (accept) quest 26173: giver 16841 not in range (guide point (-11815, -3195) is 24 yd away)`,
  `.bots scaling` finds nothing, no Blasted Lands quest has ever been taken on this realm;
* after: `Bot 'Furybot' accepted quest 26173 (quest level 20, bot level 20)`, then
  `step 140 (kill) quest 26173 npc 41165: no creature 41165 within 120 yd; walking to the guide point` ->
  `'Shahandana' (entry 41165, 1 spawn(s), 13 living within 40 yd) is engaged`. The negative control is the same run:
  Levelbot resumed its own line (step 63, `accept 26172`) and the route kept moving.

**Kept open, `Decision = 'user_call'`** (`local_sql_fixes/characters/2026_09_27_07_characters_blasted_lands_triage.sql`
closes the giver-chain rows and marks these): `25710`/`25711` need one of 28673/28857 rewarded - 28857 is accepted by
exactly one step in the whole compiled guide set (`Un'Goro Crater (15-70)` index 129) and 28673 only by three Hero's
Call boards no guide clicks; `25715` needs 27919, which has **no** accept step in any guide. Both givers stand on the
map (11118 Innkeeper Vizzie, 17127 Anchorite Avuun), so this is a guide/content call, not phasing and not a spawn
gap.

**Not settled, and named:** (a) the same `phase_area` question for the other 656 rows - each needs the check that the
phased area's spawns are phased too, and only area 4 has been proved; (b) a second, independent defect found while
quantifying: `BotGuideMgr::_questStarters` keeps the **lowest** `creature_queststarter` entry for a quest, so for
25714 (started by both 5393 Quartermaster Lungertz, 135 yd off, and 9540 Enohar Thunderbrew, standing on the guide's
own point) the bot walks to the wrong giver - 137 guide accept steps target a quest with several starters, and
preferring the starter nearest the guide's own coordinate is the shape of a fix (the phase fix alone already lets
the wrong-but-real giver accept, so it is an optimisation, not a blocker); (c) `Bot.Questing.MaxEngageCamp` is
reported missing from `configs/worldserver.conf` on every tick.

### 133. The assist fix, verified on a *human*-anchored party (dispatched as `AssistLiveVerify`)

Item 131's own A/B ran on a slice stack; the live confirmation needs the exact shape that was broken - a party anchored to a
**human** - and item 129 left the tool for it: a slicing harness that creates a **synthetic non-bot `WorldSession`** (loopback
socket pair + a `WorldScript` answering the LFG proposal and the worldport, driven by `.bots sim ...`;
`WorldSession::ResetTimeOutTime(false)` is mandatory or the session is deleted after 60 s). The slice measures assists per
member per minute in that party (**the number to beat: 1-2/min with the human as the ceiling anchor, against 7-9/min for the
same bots anchored to a bot leader**), checks that no bot holds its swing while being the enemy's own threat holder and that
a held swing re-states itself within ~10 s, and confirms the corpse loop is gone (`64 casts on a dead 'Crystal Thrasher' in
90 s` was the old evidence). A BEFORE needs the pre-fix binary, which is worth one extra build here because it is the only way
to show the effect live.

### 134. The Azure Vault's `Leymor` is passive because the encounter's *binding data* is missing (dispatched as
`AzureVaultBoss`)

**User report**: after killing the `Arcane Tender`s casting the stasis ritual, the scripted line fires (`Leymor awakens as the
stasis ritual is interrupted`) but `Leymor` **never attacks**, takes damage down a few percent, then **heals to 100 %** with
**no `evade` message** - "completely passive".

**Diagnosis (mine, before dispatch)**: the boss *does* have `creature_template.ScriptName = 'boss_leymor'` and **our tree does
carry `src/server/scripts/DragonIsles/AzureVault/boss_leymor.cpp`** (a registered `BossAI`), so this is not a missing script.
What the reference fork ships is the **binding data** around it - `stefalwow`'s
`sql/old/10.x/world/23021_2023_04_02/2023_03_02_03_world.sql` sets `ScriptName`s for **Leymor and three encounter trash
creatures** (`191164 npc_arcane_tender` - the ritual casters the user killed, `196559 npc_volatile_sapling`, `190509
`npc_ley_line_sprouts`), adds an **`instance_template` script for map 2515**, **`spell_script_names` for seven boss spells**
(374364, 375652, 375732, 374567, 374720, 375591, 386660), area-trigger templates/actions and `conditions`. Our DB has the
boss's `ScriptName`, **one** `creature_text` row and one area-trigger binding, but the rest is unverified - and our row carries
**`unit_flags2 = 2097152`** with **`RegenHealth = 1`**, which is exactly the shape that reads as "passive, then heals" (a boss
that never enters combat regenerates to full after any damage).

The slice is asked to **prove which dependency is causal** rather than shotgun-apply the patch, to **diff our
`boss_leymor.cpp` against `stefalwow`'s**, to port what the encounter needs in the right layer (`local_sql_fixes/world/` for
data, the inner repo for code), and to verify a live-shaped fight: the boss enters combat, fights back, keeps its damage,
still runs the stasis ritual, and the trash that the encounter depends on behaves. Note for the record: **`voidspark` has no
Leymor content at all** (the greps are empty) - `stefalwow` is the source here.

### 135. A role-specced bot is left unarmed (`Furybot`: Protection, empty slots 15/16) - dispatched as `ArmTheTank`

The user spotted it: *"Furybot, which is speced as a Protection warrior, has no weapon or shield."* Confirmed live and worse
than it reads: `Furybot` is a level-31 warrior with `primarySpecialization = 73` (**Protection**, set by item 94's role -> spec
when the finder seated it as a tank), **equipped slots 15 (main hand) and 16 (off hand) are empty**, and `bots gear Furybot`
reports **"12 item(s) in the bags, 0 usable, 0 upgrade(s)"** - every carried item is a quest item, a Green Hills page, a sack
or the Hearthstone. A Protection warrior without a one-hander and a shield cannot use Shield Slam at all.

**This is exactly the defect item 95 (`GearResearch`) predicted as "a live defect with a proof"**: a Fury warrior's ruleset
(72) has no SHIELD row while Protection's (73) does, so `SellSurplus` destroys the gear the tank role needs - and its second
recommendation, role-aware provisioning, **shipped** (`BotGearMgr::ProvisionRoleSet`, `BotGearMgr.cpp:937`, called at `:847`,
with `needsShield` at `:975` and `INVTYPE_SHIELD` handled at `:71`/`:411`). So the defect is not a missing feature but
**provisioning that is not reaching the bot**: the slice must say why with the bot's own computed numbers (is it only called on
a *seat*, does the pool contain a level-31 one-hander and shield, does it refuse to fill an empty slot or to replace an
equipped two-hander), then arm it - a Protection warrior/paladin with a one-hander *and* a shield, a Fury/Arms warrior with its
two-hander, and a bot specced by a *previous* run must not stay weaponless forever. Item 54's rules (the core's own
`FindEquipSlot`, the off-hand flags) and item 95's 2H exclusion for a prot mainhand stay in force, with a negative control that
an already-armed bot is not re-equipped on every tick.

### 136. Retention must be per **role**, not per spec (user refinement on item 135)

The user refined the autogear retention policy, verbatim: *"classes that have multiple, distinct role possibilities (such as
paladins: can be tank, healer, dps) should keep equipment that all their roles can use. Most of the items in-game have been
itemized to have stats that fulfill multiple roles - e.g. plate armor with both strength and intellect. The code should be
refined for autogearing/retaining equipment such that a fury warrior doesn't just keep 2 2-handed weapons (an arms spec can
use a single 2h weapon, so fury keeping 2 will still equip an arms specialization when it switches), but also a 1h weapon and
shield in its inventory that it doesn't sell, because the class/bots alternate specs can use it. this doesn't mean that the
bot will keep everything (e.g. mages have 3 damage specs - a bot can choose to specialize in any of the three, that are all
damage dealers - depending on the spec, the stat weights may be different, but these bots aren't max-level and aren't smart
enough to worry about min-maxed items just yet)."*

**The rule, as read and sent to item 135's slice for validation**: (1) keep an item when it is an upgrade or future-upgrade
for the **current** spec **or** for **any spec of the class whose role differs** from the current spec's role (the class's
spec -> role map already exists - item 94's `GetRoleSpec` - and `AllowedLfgRoles` bounds the roles the finder can hand out);
(2) **same-role specs do not multiply retention** (a mage's three damage specs share a role, so one damage set, not three -
their own reason: these bots are not min-maxing at these levels), while a paladin's tank/healer/dps roles **do** multiply;
(3) **Fury keeps its two two-handers *and* a one-hander plus a shield** (the 2H pair because Arms uses one, the 1H+shield
because Protection does) - the exact case they named, and the same case item 135 is fixing on the equip side; (4) bounded by
the existing never-sell guards and non-thrashing across sweeps. **Negative control to demand**: a mage does *not* accumulate
three damage sets.

This is the *sell* half of item 95's `GearResearch` recommendation 1, whose *proof* was that a Fury warrior's ruleset (72) has
no SHIELD row while Protection's (73) does - so the two halves together are: an item the class's other roles can use must
neither be sold (this item) nor be missing when the role is actually taken (item 135).

### 137. Bots get no bags at all - give them large ones (dispatched as `BotBags`)

**The finding that reframes the whole space problem**: a live bot has **no bags** - `Furybot`'s bag slots 19-22
(`INVENTORY_SLOT_BAG_START`..`_END`) are **empty**, so every bot has only its **16-slot backpack**. The item-43 silt, the
sell-everything rules and the retention tradeoff I flagged on item 136 are all consequences of that: a bot that loots gear for
its class (and, after item 136, for its class's other roles) has nowhere to put it, which is exactly what produced
`left loot item ... no free inventory slot` and the earlier quality-ceiling sell policy.

**The user's spec, verbatim**: *"a simple fix for bots would be to award them all large bags as soon as they are created -
probably multiple 34-slot bags, to ensure they have a large inventory. it's the simplest way forward to help bots not run out of
inventory space, while its existing rules (auto sell junk, unusable items, keeping multiple roles' equipment) should not
overfill such a large inventory space."*

The slice finds this client's largest container item (naming the entry and its slot count rather than assuming 34), gives four
of them through the **real creation path** so both `.bots create` and the pool's auto-created bots get them, **backfills the
existing roster** (parked bots included, idempotently - a relog must not stack duplicates), and shows the free-slot count
before and after. Item 136's slice was told to treat the space as available and to **implement per-role retention as generously
as the rule states**, recording any weakening as a follow-up instead.

**Item 134 shipped (`64eaf67e7843`, 1 file +12/-1, patch 153, deployed): `Leymor`'s passivity was one wrong number in a
boundary, and the chain is proven end to end.**

`instance_azure_vault.cpp`'s `DATA_LEYMOR` boundary was built as `CircleBoundary(Position(-5129.39f, 1253.30f), 75.0f)` - and
`Position(x, y)` **defaults `m_positionZ` to 0** while the arena sits at `z ~= 555.6`. `CircleBoundary::IsWithinBoundaryArea`
compares `Position::GetExactDistSq` (a **3D** distance) against the squared radius, so `555.588^2 = 308 692 > 75^2 = 5 625` and
the test was false for **every possible target**:

- `BossAI::CanAIAttack` -> `ThreatReference::ShouldBeOffline` true -> every `ThreatReference` is constructed **OFFLINE** and
  never leaves -> `ProcessAIUpdates` never calls `EngagementStart()` -> `CreatureAI::_isEngaged` stays false;
- `CreatureAI::UpdateVictim` returns at `if (!IsEngaged()) return false;` before any event or cast - **so the boss never
  fought**;
- `Creature::Update`'s regen branch (`if (!IsEngaged() || IsPolymorphed()) RegenerateHealth()`) then refilled it after any
  damage - **the user's "heals back to 100 %"**;
- `Creature::SelectVictim()` is the only path to `EnterEvadeMode(NoHostiles)` and it bailed first - **the user's "no evade
  message"**.

One line, three symptoms. The fix carries the room's z (`555.59f`); the instance script has exactly **one** boundary, so this
class is closed. `RegenHealth = 1` was **correct and deliberately left alone** - with the engagement fixed the boss is never in
the `!IsEngaged()` state while fighting, proved by a monotonic `100.0 -> 96.5 %` health trace. Two of my own suspicions were
**refuted** by measurement: `unit_flags2 = 2097152` is `UNIT_FLAG2_LARGE_AOI` (an AOI **performance hint**, consumed only in
`Object.cpp:305-309`), and the missing-instance-script hypothesis was *backwards* - with no instance script there would be no
boundary and the boss would have been **aggressive**.

**The rest of the dungeon (item 138, dispatched)**: `Telash Greywing` is scripted *and* bound (`186737` carries
`boss_telash_greywing`), but `azure_vault.h:44` names `BOSS_TELASH_GREYWING = 199614` and that row exists separately with no
`ScriptName` and `unit_flags 832` - so which entry the encounter uses must be established before anything is called fixed.
**`Azureblade` (186739) and `Umbrelskul` (186738) have no `ScriptName` and no script file in this tree *or* in `stefalwow`**
(our AzureVault directory is byte-identical to theirs), i.e. unported content rather than a binding oversight - the slice's job
is to prove that and size the work, not to fake a script.

**Item 132 shipped (world SQL `local_sql_fixes/world/2026_09_27_07_world_blasted_lands_present_phase.sql`, applied live +
restarted): an ENTIRE ZONE was invisible, and the cause was a phase set on the area with none on its spawns.**

- **The slice overruled the ticket, correctly**: re-read at 18:35 the hottest bucket was **Blasted Lands** (10
  `prereq_missing` rows / 44 hits), not the Twilight Highlands the dispatch named - so it followed the data. That is now the
  recorded lesson: **the ledger's hottest bucket moves within the hour, so the measurement beats the ticket text**.
- **The symptom that gave it away**: a bot stands **on** the giver and gives up -
  `step 45 (accept) quest 25714: giver 5393 not in range (guide point (-11038, -3445) is 0 yd away)`, the same at 26166,
  26170, 26173 and 26175. Not a rewind loop, not a pathing failure: a *visibility* failure.
- **The root cause**: `world.phase_area` maps **AreaId 4 (Blasted Lands)** to the Warlords-of-Draenor present phases
  (**2801**, **3146**, plus the cosmetic 3971/3972), which `ObjectMgr::LoadAreaPhases` (`ObjectMgr.cpp:10378`) applies to every
  character standing in the area - while the zone's **2071 spawns are at `phaseid 0`** (unphased). `PhaseShift::CanSee`
  (`PhaseShift.cpp:108`) is true only for two unphased objects or a non-empty intersection, so one side empty means **the whole
  zone is invisible**: no NPCs, no quest givers, no combat. Corroborated realm-wide: `character_queststatus`/`_rewarded` for
  25700-25730 = **0 rows**, and the log has **no** Blasted Lands combat lines at all - the zone has been dead since the TDB was
  imported, not broken by anything recent.
- **The fix** is four rows: `DELETE FROM phase_area WHERE AreaId = 4 AND PhaseId IN (2801, 3146, 3971, 3972)` (idempotent,
  header citing the code, the phase names and the spawn histogram). Verified applied (`phase_area` for area 4 = **0 rows**) and
  in the A/B: BEFORE `giver 16841 not in range ... 24 yd away` / `No creature 41158 within 100 yd`; AFTER
  **`Bot 'Furybot' accepted quest 26173`**.
- **Four other areas share the shape** - unnamed phase sets applied to a whole area: **10639 (15 rows), 13377 (13), 11013 (9),
  12917 (3)**; the rest are cosmetic-named (`14788`, `16079`, `1519`, `7813`) and look intended. The slice is judging the four
  with the same measurement (area spawn-phase histogram against its `phase_area` set) and fixing only what measures as the
  defect - which also *re-opens* the Twilight Highlands verdict if the same shape turns up there (item 121 called that zone
  "world data"; if its givers are phased the same way, it is a phase bug instead).

**Item 132's follow-up: the four phase candidates ruled out, and the rule *narrowed* (it was measured, not assumed).**

- **The precise defect signature**: `PhaseShift::CanSee` breaks only for a target whose phase set is **empty** - a phased
  viewer *sees* any target that carries at least one phase (the `Intersects` predicate inspects only the viewer's own range)
  and *never* sees an unphased one. So the shape is narrow: **a large unphased population inside an area while `phase_area`
  forces a non-empty set on its visitors** - Blasted Lands had 2071 unphased spawns against 4 phased ones.
- **`12917 Sinfall`** - its own spawns are *in* its set: deliberate. **`10639 "The North Sea"`** - its spawns are in its set
  plus one unmatched id (a second-order miss, not this shape); a spatial caveat remains `[INFERENCE]` because this world DB
  has no area-bounds table, and it "cannot bite a bot either way (no guide routes to map 2261/2222)". **`13377`** (a duplicate
  id of 10639) and **`11013 Vestibule of Eternity`** - **no creature anywhere carries that `areaId`**: inert. The
  cosmetic-named rows (`1519`, `14788`, `16079`, `7813`) are **measured** safe - they sit on top of *phased* content, and
  only unphased targets vanish. **No new area was fixed, correctly.**
- **Twilight Highlands is *not* this defect, so item 121's verdict stands**: its two `phase_area` rows are cosmetic
  ("Twilight Ascension"), its Cataclysm content lives at **phase 169** (Firebeard's Patrol Fire Bunny 46849 x129, Dragonmaw
  Straggler 46851 x25, Subjugated Firestarter 46838 x15, Mullan Gryphon Rider 46813 x17), and - the sharp argument - *phased
  targets are visible to a phased viewer, so the bots do fight there, or they could not have produced the `step_kills_bot`
  rows*. Its only hidden set is the zone box's 93 spawns at `phaseid 0`, and every TH head checked is phased (46591, 46805,
  48046, 45172 at 169 - 45172 also 285; 45192 phased). So TH's `objective_no_credit` is the *guide-target gap*, not phasing.
- **The loop's own query, handed forward** (the next iteration should start from this rather than from any ticket text):
  `SELECT SUBSTRING_INDEX(SUBSTRING_INDEX(guide_key,'\\\\',-1),' (',1) zone, reason, COUNT(*) rows60, SUM(occurrences) hits
  FROM bot_problematic_quests WHERE fixed=0 AND last_seen > NOW() - INTERVAL 60 MINUTE GROUP BY zone, reason ORDER BY hits
  DESC;` - read at 19:0x it shows **`quest_declined` now leading** (TH 7/7, EPL/WPL 6/6), which is the
  choice-hub/exclusive-group shape **by design** (item 48), plus EPL's own heads. That is a *flatter* board than the one this
  session started on, and it means the next hot item is unlikely to be another phase bug.

**Items 133 and 135 verified; item 139 pointed at the reference vocabulary.**

- **Item 135 verified live (`9daee1f320c7`, patch 154)**: `Furybot`, a Protection warrior that held no finder *seat*, was armed
  by the new fallback - `Bot 'Furybot' equipped MACE (item 55386) in slot 15: score 41.13 > 0.00`, `equipped SHIELD (item
  55430) in slot 16: score 35.32 > 0.00`, `role its own spec (spec protection, shield tank yes) set: 2 slot(s) provisioned
  (2193 in the level band, 259 scored, 0 already carried), 2 item(s) conjured, 2 equipped, 0 dropped as surplus.` Its own
  report's diagnosis was that the provisioning *trigger* never fired: `UpdateBot` gated the pass on the LFG seat, the spec from
  item 94's respec is one-way, so spec 73 stayed while the seat vanished and the early return ran every tick forever (zero
  provisioning lines in the whole log). The same slice implemented item 136's retention rule on the sell side (`KeepForRole`
  skips a role whose spec shares the bot's current role, so *"a mage's three damage specs no longer add a second damage set, by
  construction"*, and a slot holding something a role cannot use counts as empty, so a Fury warrior's one-hander is kept beside
  the two-hander that out-scores it).
- **Item 133 verified live with no code change at all** - it used the *live* stack's own log history, which happens to span
  the deploy on the *same* stack with the *same* human-anchored party (18:04:53 pre-fix, 18:28:08 pre-fix, 18:33:55 the fix):
  the old symptom is present verbatim **186 times** before it (`Bot 'Trailbot' holds its swing on 'Shrieking Whelp': its threat
  3521.0 is 475% of 'Amelia's 742.0 (ceiling 80% ...); threat holder: 'Trailbot'`, earliest 17:48:55) and **0** human-referenced
  holds after, with the invariant `holding bot == ceiling reference` at **0 of 32**. So the assist fix is confirmed against the
  user's own party rather than a fixture.
- **Item 139 (combat avoidance) was sent the user's reference directive** and the material it needs: `voidspark-findings.md:188`
  documents PlayerbotV2's dungeon system - `DungeonScript.h` (`DungeonAdvice`, `DungeonScriptMgr`) plus **156 per-map script
  files** - whose vocabulary maps onto the report almost one-for-one: **`dangerous_auras`** (ground hazards),
  **`spread_on_self_auras`**, **`stack_on_cast_spells`**/**`soak_spells`** (the cone/soak family), **`kite_creature_entries`**,
  `pull_separately_entries`, `mandatory_interrupt_spells`, `ignore_entries`, `tight_engage_below_z`; their own measure is that
  *"generic logic clears ~80 % of dungeons with no script"* and the finding judges that **the *vocabulary* is the reusable
  part**. The slice was told to take the vocabulary (not port 156 scripts) and to state which items it implemented, left, or
  cannot support with this data. **`mod-playerbots` is not vendored in this repo** (only referenced), so its report must not
  imply otherwise - `stefalwow/` is a full 12.x tree that can be grepped, plus the two findings digests.

**Item 137 shipped (`c9739424063c`, 3 commits, patch 157) and verified live: every bot now carries four 38-slot bags.**

- **The size was corrected by measurement**: the largest **general-purpose** container this client has is **`240161 'Sunfire
  Silk Backpack'`, 38 slots** (`RequiredLevel 0`, `AllowableClass 65535`, no skill, no spec override, so `CanUseItem` cannot
  refuse it) - the user's "probably 34" is a real bag, not the maximum, and the overall maximum (40) is a *reagent* container
  (`subclass 11`, `InventoryType 18`) that `Player::FindEquipSlot` sends to the reagent slot, not an inventory bag.
- **Where it happens**: inside `BotMgr::EnsureCharacter` **before** `SaveToDB`, so the bags are part of the character's *first*
  persisted inventory - and both creation routes reach it (`.bots create` and `BotPoolMgr::EnsureMinimumRoster`), with a login
  pass that backfills and tops up idempotently. The slice also added a **retry** because a bot can log in *dead*.
- **Verified live**: `Bot 'Kuthbert': gave 4 bag(s) item 240161 (38 slots each); inventory free slots 11 -> 156`, and the
  bots that already had one or two bags were **topped up rather than duplicated** (`Bot 'Alden': gave 2 ... 3 -> 79`,
  `Bot 'Jonah': gave 3 ... 0 -> 114`). The worst case - a bot with **0 free slots** before - now has **114**. That is the end of
  the structural space pressure behind the item-43 silt and the sell-everything rules, and it is what lets item 136's per-role
  retention be generous.
- **Config**: `Bot.Bags.ItemId` (240161) and `Bot.Bags.Count` (4), documented in the dist with sane defaults (the live config
  lacks them, which only logs a benign `Missing name ...` warning because the code uses `GetIntDefault`). **My first read of
  this was wrong** - I queried `character_inventory` and saw zero bags, because the row had not been written yet: the
  periodic-save snapshot again. The log was the truth.

**`mod-playerbots` cloned locally at the user's request (`mod-playerbots/`, shallow, 107 MB, git-ignored alongside
`/stefalwow/` and `/Voidspark/`) - and it contains the exact design item 139 needs.**

The user asked for the clone specifically for dungeon hazard avoidance, and its combat-movement layer answers the two questions
the slice was given:

- **`src/Ai/Base/Actions/MovementActions.h:105`** - `class AvoidAoeAction : public MovementAction`, registered as
  **`"avoid aoe"`** (`ActionContext.h:101`). Their ground-hazard avoidance.
- **`src/Ai/Base/Strategy/CombatStrategy.cpp:63`** - **`NextAction("avoid aoe", ACTION_EMERGENCY)`**: the avoidance is an
  **emergency-relevance** action in the *base combat* strategy, which is the answer to the movement-slot question - it
  pre-empts the ordinary combat/follow movement while triggered and then yields, rather than competing with it.
- **`MovementActions.h:56-68`** - the role-aware flee geometry: `Flee(Unit*)`, **`BestPositionForMeleeToFlee`** and
  **`BestPositionForRangedToFlee`** (melee and ranged get *different* positions - the "role-appropriate flee geometry" item 96
  described, and what keeps avoidance from becoming kiting), `FleePosition(pos, radius, minInterval)`, `CheckLastFlee`, plus a
  dedicated `FleeManager.h`.
- **A per-dungeon example**: `src/Ai/Dungeon/AK/AKActions.h:33` `AvoidShadowCrashAction` (`"avoid shadow crash"`), one of ~156
  dungeon directories - the code form of the `voidspark-findings.md:188` vocabulary (`dangerous_auras`,
  `spread_on_self_auras`, `soak_spells`, `kite_creature_entries`, ...).

**The user's live urgency, passed to the slice verbatim**: *"we just took down `Leymor` in the dungeon, and the bots are still
not avoiding any cone/ground hazards, suffering huge damage"* - i.e. the live build has no avoidance in the combat path yet
(this slice is it), and `Leymor` (fixed by item 134) is a live fixture to test the death count against. If the cone angle turns
out to be underivable from this client's data, the instruction is to ship the ground half plus a "move beside or behind the
caster" rule and state the measurement for each, rather than blocking on the cone.

### 140. The Azure Vault trash after `Leymor` is passive too - but by a different mechanism (dispatched as
`AzureVaultTrash`)

**User report**: *"the trash mobs after `Leymor`, such as `Crystal Fury` and `Crystal Thrasher` are static, passive mobs, not
even moving, and we killed them easily since they don't fight back"*, with
**https://www.wowhead.com/guide/dungeons/azure-vault-strategy** as the behavioural reference.

**Not the Leymor mechanism**: the instance script has exactly **one** boundary (`DATA_LEYMOR`), so no trash creature can be
blocked by `BossAI::CanAIAttack` - whatever stops these is elsewhere. The data shows why that matters: the names map to
**several entries each** and the spawned ones are a *mix*: `187160 Crystal Fury` and `187139 Crystal Thrasher` are
`faction 14` (hostile) with `unit_flags 64`/`unit_flags2 2048`, **`196116 Crystal Fury` carries `faction 0`** (no faction at
all, spawned 6x), `196117 Crystal Thrasher` is `faction 16`, and the two `faction 35` (friendly) `Crystal Fury` entries are
**not spawned** - i.e. some of this is dead data and one live entry has no faction. Ruled out already:
`creature_template_difficulty.StaticFlags1..8` are all **0** (so not `IGNORE_COMBAT`), and the spawns are
`map 2515, PhaseId 0, spawnDifficulties '2,8,23,1'` (so not a phase or difficulty problem, unlike Blasted Lands).
`Conjured Lasher` (`196102`) carries `unit_flags 67108928`, i.e. it is **rooted** - a hint that *immobility* may be correct for
some of these constructs while *passivity* is the defect; the slice is told to separate the two using the reference rather
than making deliberately stationary mobs walk.

**Item 141 recorded + content-gap pattern named.** The Azure Vault's `Book of Translocation` **does not exist in this world
DB at all**: the only "Translocation" objects are unrelated `Orb`/`Portal`/`Sphere` entries from older expansions, and map 2515
holds exactly **20 gameobjects, none a book** - 5 x `Archival Parchment` (385528-385532, `type 10` GOOBER with `Data0`/`Data2`/
`Data3` = 0 and **no `ScriptName`**), doors, collision cylinders, `Font of Power`, `Instance Portal`. So the missing teleport is
a **content gap, not a broken handler**: whatever the client drew as a named book is a creature, a server-side object with no
spawn, or one of those goobers whose server-side name differs from the client's. The user's two strings (the gossip text and
`Proceed onward.`) are the reliable key - the slice greps `npc_text` (15 493 rows), `page_text` (2 900) and `gossip_menu*`
(9 780 options), then wires the option to a **party teleport**, preferring world data and deriving the top-ring coordinates
from the client's own data.

### 142. Sweep The Azure Vault as one audit (dispatched as `AzureVaultSweep`, at the user's request)

Three consecutive content gaps in one dungeon (Leymor's boundary 134, the passive trash 140, the book 141) is a pattern, not
coincidence: this TDB has the Azure Vault under-wired. The user asked for the whole dungeon to be swept instead of one report at
a time. The slice produces **one inventory table** as the primary deliverable - every spawned creature entry (44 entries / 225
spawns) with its `faction`, flags, `StaticFlags`, `AIName`/`ScriptName` and whether a script exists for it anywhere; every
gameobject (all 20); the encounters (`Azureblade`/`Umbrelskul` unported, `Telash`'s entry confusion); every gossip/interaction
point and whether its action is wired; doors, area triggers and instance hooks; and the trash packs' behaviour against the
wowhead strategy reference - each with a verdict (works / broken / missing / by design / needs a client) and its evidence.
Then it fixes what is ours in world data where possible, **defers explicitly** to the sibling slices (138/140/141) instead of
duplicating them, and hands back a **`user_test_list`** so the user can confirm the dungeon is coherent in one pass.

**Dungeon-choice data for the user (asked for at the same time)**: only **four** Dragonflight dungeons have any spawns in this
DB - **2521 Ruby Life Pools (306 spawns / 50 entries)**, 2526 Algeth'ar Academy (231), 2451 (227), 2515 The Azure Vault (225) -
and the roadmap's item 69 empty ones (2519/2516/2520/2527) are confirmed absent by the same query. Of those, only **two have a
script directory in our tree**: `AzureVault/` and **`RubyLifePools/`** (`instance_ruby_life_pools.cpp` + `ruby_life_pools.cpp`
+ header). **Ruby Life Pools is the recommendation**: it has the most content, its code exists, it has **no boundaries at all**
in its instance script (so it cannot carry the Azure Vault's `z = 0` trap), and its **content tuning was already correct** - it
was the untouched control for item 128. Caveat found while checking: **no creature in RLP carries a `ScriptName` in the world DB
either** (`SELECT ... WHERE c.map=2521 AND ct.ScriptName <> ''` is empty), so its bosses are probably unbound the same way - a
small world-data pass would be needed to make it a fair test, and that is proposed rather than assumed.

**Item 138 shipped (`cb7e8c80b575`, 2 files +21/-4, patch 158): Telash's binding, and an upstream-inherited wrong one.**

- **The encounter's boss is `186737`**, and `199614` is a **second, pacified, unscripted scenery spawn**: `unit_flags 832` =
  `UNIT_FLAG_UNK_6 | IMMUNE_TO_PC | IMMUNE_TO_NPC`, i.e. "attackable by nobody". The instance had booked
  `DATA_TELASH_GREYWING` under **the scenery entry** - *"a latent wrong binding, inherited from TC's Leymor-only PR
  `1baa2f4f39`"*, i.e. not our doing. Corroborated four ways: the script's own constants (`TelashJumpPosition` ~z340 matches
  186737's arena, 37 yd from its spawn, while 199614 sits at z≈389 on the platform above and ~250 yd away); `stefalwow`'s SQL
  binds `186737`; 186737's `creature_template_addon` carries aura `389454 'Ice Power'` while 199614 has none (only an emote);
  and a live probe measured the binding change directly (`BEFORE 199614:Creature-...` -> `AFTER 186737:Creature-...`).
- **The encounter works**: the probe's trace shows it engages, casts Frost Bomb (`386781`), builds power to 100 and then jumps
  to the arena centre for the **Absolute Zero** phase (`388008`) with the vault-rune area trigger (`390209` on 197204), keeping
  its damage throughout. One real, deterministic defect was found and fixed: Absolute Zero could strand the boss (the fix is in
  the same commit).
- **What remains unported, and is now doubly recorded**: `Azureblade` (186739) and `Umbrelskul` (186738) have no `ScriptName`
  and no script file in this tree *or* in `stefalwow` - item 142's sweep will confirm and size them rather than fake a script.

### 143. Prepare Ruby Life Pools as the user's next test dungeon (dispatched as `RubyLifePoolsPrep`)

The user asked for a different dungeon to test, and map **2521** is the recommendation on data: the most content of the four
Dragonflight dungeons that exist here (**306 spawns / 50 entries** against 2526's 231, 2451's 227 and 2515's 225;
2516/2519/2520/2527 have zero), one of only two with a script directory in our tree (`DragonIsles/RubyLifePools/`), **no
boundaries at all** in its instance script (so it cannot carry the Azure Vault `z = 0` trap), and **content tuning that was
always correct** - it was item 128's untouched control. Its likely defect is the same under-wiring: `SELECT ... WHERE c.map =
2521 AND ct.ScriptName <> ''` returns **nothing**, so its bosses are probably unbound.

The slice maps the script's expectations to the DB (a **binding table** is half the deliverable), looks for the intended
bindings in `stefalwow/sql` and in a diff of the two trees **before inventing any**, binds what is missing as world data with
every row cited, verifies with a live-shaped fight that the instance script is bound and a boss engages, and hands back a
**`user_test_list`** so the user knows what to try and what should happen. Unported bosses are listed, not faked.

**Item 139 shipped (`48c32d5bf562`, 6 files +662/-178, patch 159): the combat avoidance, with the cone half live-verified and
the ground half honestly not.**

- **The cone is derivable, which was the open question**, and it was measured rather than assumed:
  `SpellTargetRestrictions` has 48 831 rows, `ConeDegrees != 0` on 5 493, and **5 202 spells carry a CONE-category implicit
  target, 4 393 of them with a real angle** (the core defaults the rest to 90 deg, `SpellMgr.cpp:5281`). Leymor's
  `Erupting Fissure` (`386660`, cast at `boss_leymor.cpp:179`) is `TARGET_UNIT_CONE_CASTER_TO_DEST_ENEMY` with
  **`ConeDegrees = 65.0` and a 3000 ms cast** - a 3-second avoidance window. Live: **`Bot 'Everard' steps out of 'Leymor''s
  front arc ('Erupting Fissure', 65 deg, 40.0 yd) - the mechanic pre-empts the assist`**.
- **The escape is a lateral slide, not a retreat**: a cone is an *angle*, so the escape point sits on the arc edge
  (`facing +/- (halfAngle + 0.44 rad)` at `max(distance, 4 yd)`) - inside the cone's own radius, so nothing moves away from the
  fight. A ground effect is left by `radius + 4 + 6` yd, the reference's `FleePosition(pos, radius)` shape.
- **The detector was *lifted*, not duplicated** (this will matter for the next hazard type): the quest-side constants and
  scans moved into a shared **`BotHazard`** (`src/server/game/Bots/BotHazardMgr.{h,cpp}`); `BotQuestMgr::AvoidHazards` now calls
  it and keeps only its quest filters, and `BotQuestMgr.cpp` lost 207 lines. It could not simply be called in place because the
  quest entry point takes `BotQuestMgr::State&` and issues `MoveTo`, while the combat path must not stop the attack.
- **The movement slot is pre-empted the way the reference does it**: the avoidance is checked first in
  `BotAI::UpdateInstanceParty` and **consumes the tick**, so neither the assist's `MoveChase` nor the follow re-issues over the
  escape path; the assist's target and victim are deliberately **not** cleared, so it resumes by itself the moment the hazard
  ends (duration is decided by `BotHazard::StillThreatens`, not by a timer).

**What it honestly could not do, all of it recorded rather than papered over**: the **ground half never fired once on Leymor**
(no `steps out of ground hazard` in any window) because modern ground effects are **AreaTriggers**
(`SPELL_EFFECT_CREATE_AREATRIGGER` = 179 - Consecration 26573 and Leymor's own spells carry it, while Flamestrike 2120 has no
persistent-area-aura effect at all in this client), and the detector only covers the **939 `PERSISTENT_AREA_AURA` (27)** spells
- **dispatched as item 144** with that quote as its brief; the **death-count A/B is inconclusive** (unequal windows 120 s/150 s,
a fixture whose deaths are not cone-dominated, and the interactive console attach shutting the worldserver console down twice
and truncating the log), so no survivability claim is made; a **persistent frontal area aura** has no enumerator in this tree;
there is **no collision check** on the escape point (`Map::CheckCollisionAndGetValidCoords` does not exist in this fork); and
one avoid line is logged per (bot, hazard source) rather than per cast, so the counts under-report.

**Build lesson worth keeping**: a **new source file needs `./dev-loop.sh --configure`** - this tree globs sources, and adding
`BotHazardMgr.{h,cpp}` failed at link (`c++: error: linker command failed with exit code 1`) until cmake was re-run, after which
the build took 6 s.

**Item 140's root cause found (by the slice, mid-flight), plus a cross-slice coordination note.**

- **The trash is static *and* passive because of a stale stun aura**: the 11 spawns of `187160`/`187139` carry
  **`creature_addon.auras = 375407` ("Ready Defense")**, whose only effect is **`SPELL_AURA_MOD_STUN` with duration -1** -
  so `Unit::SetStunned` **roots them, clears their target and `CastStop`s them**, and nothing in this branch removes it. One row
  explains both halves of the user's report. **Measured scope**: `creature_addon` carries 375407 on **exactly 11 rows** and
  `creature_template_addon` on **zero**, so it is a per-spawn defect, not a family - which is what makes the fix small. The
  slice is also asked (and the answer recorded with it) whether the aura is *meant* to be cleared by a script in retail; if so,
  deleting it is a data *workaround* for a missing script and should be labelled as such rather than as a fix.
- **A second, independent defect in the same pack, already fixed by a peer slice**: a file
  `local_sql_fixes/world/2026_09_27_08_world_azure_vault_crystal_fury_faction.sql` (from item 141 or 142's sweep) had set
  `creature_template.faction = 14 WHERE entry = 196116 AND faction = 0` - **`196116 Crystal Fury` shipped with no faction at
  all**, so it could not be hostile. It was untracked, so the live updater had not seen it; the parent applied it to the live
  world DB (`196116 faction = 14`, verified) and is committing the file. The slice independently verified its effect - *"before
  it, the 196116 Fury co-located with a 196117 Thrasher did not engage while the Thrasher did; after it, both engage"* - which is
  the cross-check that makes the claim trustworthy.
- **Operational note worth keeping**: `local_sql_fixes/world/` is bind-mounted **read-only into every slice stack**, so a file one
  slice writes is auto-applied to its siblings' stacks at their next worldserver restart. That is why the slice scoped its own
  file to map 2515's 187160/187139 rows only - a good default for any world-data slice while several run at once.

**Item 140's blast radius proven, and the *real* missing content named.** The slice answered all three questions with
measurements:

- **Not a family**: `creature_addon.auras LIKE '%375407%'` matches **exactly 11 rows, all on map 2515** (the 9 `187160 Crystal
  Fury` and 2 `187139 Crystal Thrasher` spawns) and **no other creature anywhere in the world DB** carries it.
- **Per-spawn, with no collateral**: the aura is on `creature_addon` rows keyed by guid; `creature_template_addon` has **no row
  at all** for 187160/187139/196116/196117; and **each of those four entries is spawned on map 2515 only** - so *"clearing it
  cannot reach any other creature"*. The negative control is equally precise: map 2515 has **zero per-spawn `177645` rows** (the
  `Conjured Lasher`'s Submerged aura is template-level on 196102), so a rooted-by-design creature is structurally untouchable by
  the fix.
- **The label is honest**: *"is a missing script supposed to clear it? Honest answer: unproven, and I will not claim
  otherwise."* Measurable: no `AIName`/`ScriptName` for those entries, **zero `smart_scripts` rows for *any* creature on map
  2515**, no `spell_script_names`/`spell_area` row for 375407, `stefalwow`'s AzureVault tree holding only the three bosses, and
  the wowhead reference describing the mobs **purely as fighting casters** (Piercing Shards / Splintering Shards) with no
  dormant/wake mechanic. So the change is labelled in its SQL header as **a data fix standing in for unimplemented content**,
  not as a reproduction of a retail mechanic - which is the right call and the right wording.

**The missing content it implies, now named**: the **awake twins `196116`/`196117` exist with identical model and tuning** to
the dormant `187160`/`187139`, which is the shape of a **dormant-trash-that-wakes** mechanic: the dormant entry is placed, the
awake one appears when something wakes it, and this branch has neither the script nor the trigger. Clearing the aura makes the
placed mobs fight, which is what the user needs; *implementing the wake* (if the two entries really are a pair) is content work,
and it is recorded as such rather than implied by the fix.

**Item 142 shipped (outer `bd0e457` + `e784cec`; `docs/reference/azure-vault-audit.md`, 267 lines): the whole dungeon in one
inventory, which is what the user asked for after three consecutive surprises.**

The audit covers **all 44 spawned creature entries** (faction, `unit_flags`/2/3 with the bits the core strips, `flags_extra`,
`StaticFlags1..8`, `AIName`, `ScriptName`, spawn `MovementType`, `RegenHealth`, spawn auras, **the AI this core actually
selects**, whether a script exists in this tree / in `stefalwow` / nowhere, and a verdict each), **all 19 gameobjects**, the
encounters, **every gossip menu and whether its action is wired**, and the doors/areatrigger/instance hooks. Its own header is
the instruction to keep: *"Read this before adding Azure Vault content. It says what already works, so the next surprise is a
line in this table rather than another round trip."*

What it establishes, beyond the three fixes already landed:
- **The `196116` defect was worse than "no faction"**: `ObjectMgr.cpp:1022-1027` rewrites an unset faction to the FRIENDLY
  `35` (`FactionTemplate.db2` has no id 0), so six of the map's fifteen Crystal Fury spawns could neither attack nor be
  attacked. Fixed to `14` (the Monster faction its sibling `187160` uses), with an A/B that used the updater's *own* log line
  (`Creature (Entry: 196116) has non-existing faction template (0)`: present before, gone after, back on revert, gone again).
- **Not everything the user saw was broken**: `196117`, `196102` (Conjured Lasher) and `187154` are faction 16 with no aura and
  **aggro and melee correctly** - the audit measured a bot being fought by a Curator and a Thrasher pre-fix. Precision here is
  what makes the rest trustworthy.
- **The other ten post-Book trash entries** (`186740 186741 187155 187240 187242 187246 189555 190510 191739` +
  `187159`/`188100`) are hostile, `AggressorAI`, aura-free and script-less: they aggro, chase and melee but **cast nothing**.
  The audit attributed that to `creature_template_spell` being empty for all 44 entries - which is an *inference* about a table
  that is the *client's* spell list, so **item 145 is dispatched to settle it with the code** and then give the mobs the
  caster behaviour the reference describes (Piercing Shards / Splintering Shards).
- **`Sindragosa` (197081) has a dead interaction too**: gossip `29759` carries **three teleport options with no handler**, she
  is spawned from instance start while retail places her after Leymor, and the destinations are not in this DB at all
  (`spell_target_position` has no map-2515 row). Folded into item 145.
- **`StaticFlags1..8` are zero for every entry on every difficulty** (checked per row at 0/1/2/23, not just difficulty 0),
  `creature_static_flags_override` is empty, and **`smart_scripts` has no row for any creature on the map** - with a
  collision caught: entryorguid `190510`/source_type 1 belongs to the *gameobject* of that id, not the creature.

**Item 143 audited (stack `slice-rlp`, binary `48c32d5bf562+ (slice/slice-rlp branch)`, torn down; no world SQL and no code shipped,
because there was nothing missing to bind): Ruby Life Pools is *fully bound* and *badly under-scripted* - the hypothesis in the dispatch
above is refuted.**

The user asked for a different dungeon to try; RLP is the recommendation (most content of the four Dragonflight dungeons with spawns - 306
spawns / 50 entries - code present, no `CircleBoundary` at all in its instance script, and it was item 128's untouched tuning control).
Item 142 flagged the caveat that **no creature in map 2521 carries a `ScriptName`**, with the hypothesis that its bosses were unbound the
same way the Azure Vault's were. **The hypothesis is refuted: nothing is missing to bind.** The data is complete; what is missing is code -
and it is missing *upstream too*.

**The method (item 138's, repeated): the script's own constants against the DB rows, then the reference's SQL against ours, then a
live-shaped fight.** `trinitycore/src/server/scripts/DragonIsles/RubyLifePools/` holds exactly three files and they are **byte-identical to
`stefalwow`'s** (`diff` on all three: no output). They reference:

| the script's expectation (file:line) | the DB row it needs | live state | verdict |
|---|---|---|---|
| `InstanceMapScript(RLPScriptName, 2521)` - `instance_ruby_life_pools.cpp:44` | `instance_template.map=2521.script` | `2521 / instance_ruby_life_pools` | **bound** |
| `AddSC_instance_ruby_life_pools()` - `dragon_isles_script_loader.cpp:22,42` | C++ registration in the binary | "Loaded 5259 C++ scripts" | **bound** |
| `creatureData`: 188252 -> `DATA_MELIDRUSSA_CHILLWORN` (`:24`) | a spawn of 188252 | 1 (guid 9001489, 1551.33/-257.69/129.78) | **bound** |
| `creatureData`: 189232 -> `DATA_KOKIA_BLAZEHOOF` (`:25`) | a spawn of 189232 | 1 (guid 9001667, 1643.71/-131.70/331.26) | **bound** |
| `creatureData`: **190484** -> `DATA_KYRAKKA_AND_ERKHART_STORMVEIN` (`:26`) | a spawn of **190484** | **0 spawns**; the spawned Kyrakka is **199790** (guid 9001490) | **latent mismatch** |
| `doorData`: GO 377194 <-> `DATA_KOKIA_BLAZEHOOF`, `OpenWhenDone` (`:31`) | GO 377194 spawned + templated | 1 spawn (guid 9000086), `gameobject_template` type 0 (DOOR), `Data0=0` | **bound** (see the door note) |
| `encounters[]` 2609/2606/2623 (`:36-38`) + `LoadDungeonEncounterData` | `DungeonEncounter.db2` rows | the client DB2 has all three for MapID 2521, names exactly `Kokia Blazehoof` / `Melidrussa Chillworn` / `Kyrakka and Erkhart Stormvein` (`wowdb2 get DungeonEncounter --id 2606/2609/2623`) | **bound** |
| `RegisterSpellScript(spell_ruby_life_pools_executed)` - `ruby_life_pools.cpp:98` | `spell_script_names(371652)` | present | **bound** |
| `..._ice_shield` / `..._excavate` / `..._storm_infusion` | `spell_script_names(384933/372793/395029)` | all three present | **bound** |
| - (the script references no creature AI) | `creature_template.ScriptName` / `AIName` on the three bosses | all **empty**, and **no boss AI exists** | **content gap, not a binding** |

**`instance_encounters` is not a defect in this core.** The reference's `2023_01_03_00_world.sql` inserts `instance_encounters` (2609/2606/2623),
and that table **does not exist here at all** (`SHOW TABLES`); this revision resolves encounter credit through `sDungeonEncounterStore`
(`InstanceScript.cpp:213` -> `AssertEntry`), which the client DB2 satisfies. The three rows above are the proof.

**A whole-dungeon row-by-row diff against the reference: we are missing nothing.** The reference's RLP block
(`stefalwow/sql/old/10.x/world/22121_2023_02_03/2023_01_03_00_world.sql`, lines 1-960) was parsed and compared value-by-value with the live DB:
**306 vs 306 creature spawns (identical set - entry + rounded position, after the guid renumbering)**, 265 vs 265 `creature_addon`, **69 vs 70
gameobjects** (ours has a second `252248 Instance Portal` at the same spot), 23 guid-keyed `smart_scripts` (Frost Infusion / Numbing Cold /
Ice Shield / Excavate / Storm Infusion / `bytes_1=8`), 13 `conditions`, `vehicle_template_accessory(199790 -> 199791)`, `npc_spellclick_spells
(199790, 46598)`, `creature_equip_template` for all 21 entries, `creature_template_addon` for 194622/199791, `gameobject_template_addon` for all
14 GO entries, and the gameobject set (the single GO whose `state` is 0 - `377022 Ruby Door` - is the same one in both, and the 69 shared rows
match on entry + position). The reference's own `RubyLifePools_Main.sql` is only a `spawnDifficulties` widening (`'1,2,8,23'` ->
`'1,2,8,23,24,205'`), and ours already covers Normal (1), Heroic (2) and Mythic (8, 23) - the four the LFG hands out.

**The one table the reference "has and we lack" is obsolete and deliberately not ported**: `creature_template_movement` (8 rows for
188252/199790/194667/194687/194736/194737/197697/197698, all of which *are* spawned here). Those rows are written against the **old 9.x
schema** (`Ground, Swim, Flight, Rooted, Chase, Random, InteractionPauseTimer`); this core's table - `trinitycore/sql/base/dev/world_database.sql:1134`,
and `stefalwow`'s own base at `stefalwow/sql/base/dev/world_database.sql:1134` - is `CreatureId, HoverInitiallyEnabled, Chase, Random,
InteractionPauseTimer`, and `CreatureMovementData` (`CreatureData.h:403`) has no Ground/Flight/Rooted fields left. The reference's rows are
dead data **in the reference too**, so importing them would be noise.

**The gap is code, and it is not ours alone**: `BOSS_MELIDRUSSA_CHILLWORN`/`BOSS_KOKIA_BLAZEHOOF`/`BOSS_KYRAKKA` have no AI file in
`trinitycore/src/server/scripts/DragonIsles/RubyLifePools/` (only `instance_ruby_life_pools.cpp` + `ruby_life_pools.cpp` are registered in the
loader), case-insensitive greps for `melidrussa|kokia|kyrakka|stormvein|chillworn|blazehoof` across `trinitycore/src` and `stefalwow/src` hit
nothing but the instance script's own constants, and the **GitHub API listing for `TrinityCore/TrinityCore@master` returns exactly the same three
files**. RLP's bosses are unported upstream, not dropped here - the same verdict item 138 reached for `Azureblade`/`Umbrelskul`, and the same
class of finding item 140 recorded for the Azure Vault's dormant trash.

**Live verification (my own stack `slice-rlp`, binary `48c32d5bf562+ (slice/slice-rlp branch)`, map 2521, instanceId 1).** A temporary console
probe (`/tmp/item143-rlp-probe-cs_bots.diff`; reverted from the worktree before teardown, as items 129/134/138 did) printed the instance the
bot's map is bound to, the boss's combat state and a gameobject's state:

```
RLP-INST bot=Levelbot map=2521 instanceId=1 scriptName='instance_ruby_life_pools' script=bound header='RLP' encounters=3 bossStates=[0,0,0]
RLP-PROBE before bot=Levelbot map=2521 botHP=5811/6650 botCombat=1 | boss=Melidrussa Chillworn entry=188252 guid=5 dist=0.0 hp=855506/860606 bossCombat=1 victim=Levelbot evadeMode=0
RLP-PROBE before bot=Levelbot map=2521 botHP=910/6650  botCombat=1 | boss=Melidrussa Chillworn entry=188252 guid=5 dist=0.0 hp=818441/860606 bossCombat=1 victim=Levelbot evadeMode=0
```

`header='RLP'` and `encounters=3` are the instance script's **own constructor constants** (`SetHeaders(DataHeader)`, `SetBossNumber(EncounterCount)`),
so they cannot come from anywhere else; the two `RLP-PROBE` lines are 9 s apart and show the boss **in combat, targeting the bot, keeping its
damage** (860606 -> 818441, no regen) while the bot takes 5811 -> 910. **The negative control is the same command with the binding removed** -
`UPDATE instance_template SET script='' WHERE map=2521`, worldserver restarted, bot re-entered:

```
RLP-INST bot=Levelbot map=2521 instanceId=1 scriptName='' script=NULL header='' encounters=0 bossStates=[]
RLP-PROBE before bot=Levelbot map=2521 botHP=4752/6650 botCombat=1 | boss=Melidrussa Chillworn entry=188252 guid=5 dist=0.0 hp=850104/860606 bossCombat=1 victim=Levelbot evadeMode=0
```

Same map, same instance id, same bot, same boss - and the boss engages **identically without the instance script**, which is the second half of
the Leymor class of bug *refuted for this dungeon*: RLP's instance script carries no boundary, so there is no `CanAIAttack` path to go passive
through. The binding was restored and re-verified afterwards. Tuning was measured as well (`bots scaling Levelbot Levelbot 188252`):
`spawn level 72, content tuning 2548` -> `viewer tuning 2587, band [10..70] -> level 27, hp x0.176, dmg x0.166` - i.e. **item 128's control claim
holds**.

**What the missing AI actually costs the user (the substance of "a fair test"), all measured or code-cited:**

- **The three bosses melee and nothing else, and drop nothing.** `creature_template_spell` has **no row for 188252/189232/199790**, and map 2521
  has **no loot at all** (`creature_loot_template` joined to the map's 306 spawns: 0 rows; `gameobject_loot_template`: 0 rows; `LootID` is 0 on
  all six boss `creature_template_difficulty` entries) - so the fight above is the entire encounter and kills give nothing.
- **`bossStates=[0,0,0]` never moves**, because state transitions have exactly two producers in this core: `BossAI`
  (`ScriptedCreature.cpp:567/576/594/670`) and SmartAI's `SMART_ACTION_SET_INST_DATA` type 1 (`SmartScript.cpp:986`). RLP's bosses have neither
  a `ScriptName` nor an `AIName`, so **nothing can ever mark an encounter DONE** - which also means the LFG never learns the dungeon was
  completed (`InstanceScript::UpdateLfgEncounterState` is called *only* from the `SetBossState(DONE)` branch, `InstanceScript.cpp:446`).
- **The `Fire Wall` (377194) is spawned closed and only Kokia's DONE opens it.** Measured live:
  `RLP-GOPROBE ... go=Fire Wall entry=377194 guid=36 dist=271.9 goState=1 lootState=1 spawned=1 goType=0` - `GO_STATE_READY = 1`
  (`SharedDefines.h:3278`, "closed door"), which is both the DB row's `state` and what `UpdateDoorState(OpenWhenDone)` computes while Kokia is
  not DONE. The wall is **29 yd from Kokia and within 7 yd of the straight line to Kyrakka** (Kokia 1643.71/-131.70/331.26, wall
  1663.57/-110.25/331.48, Kyrakka 1864.12/14.52/332.15), so **the party is likely sealed in Kokia's room with no way to reach Kyrakka** -
  `[INFERENCE]` for the client's collision, and the one thing the user's walk-through should settle first.
- **The `Kyrakka` entry mismatch is latent and unobservable today**: `DATA_KYRAKKA_AND_ERKHART_STORMVEIN` is booked against 190484, and the
  spawned boss is 199790 (the one with `VehicleId=8026`, the `vehicle_template_accessory` to `199791 Erkhart Stormvein`, the
  `npc_spellclick_spells(199790, 46598)` ride hook and the `Infernocore` spawn aura; 190484 is spawned nowhere in this world DB). Since
  `LoadObjectData` only fills `_objectGuids`/door/minion membership and this script has **no hooks at all**, nothing reads it - so it is a
  one-line fix to make **when** the boss AI is ported (`BOSS_KYRAKKA = 199790`), not something worth changing alone.

**What was deliberately not changed**: no world SQL (there is nothing missing to add - the one candidate table is the obsolete schema above), no
`creature_template.ScriptName`/`AIName` on the bosses (there is no script to name, and a hand-written SmartAI for a boss that has no script
anywhere is inventing content), no code in `trinitycore/` (the Kyrakka constant above has no observable effect until an AI exists; changing it
now would be an unverifiable edit to a file that is byte-identical upstream). The unrelated bindings are untouched by construction, and map
2515's (the Azure Vault's `instance_template`/`spell_script_names`) were read only.

**`user_test_list` - what to try in Ruby Life Pools, and what a coherent dungeon would do:**

1. **Enter it through the Dungeon Finder** (LFG ids 2360/2361/2375/2376/2436/3147/3227 all teleport to the safe loc 1386.2/-169.719/131 inside
   map 2521 - item 49/52's rows). You should land **inside** the crystal cavern, see Melidrussa Chillworn ahead and the instance's ambient
   spawns (306 creatures, 265 of them with their addon auras).
2. **Pull Melidrussa, Kokia Blazehoof, Kyrakka.** Each should turn, chase and fight, and **keep the damage you deal** (no Leymor-style heal-back,
   no evade message) - that is verified. Expect **melee only, no abilities, no phases, no loot**: `Kyrakka and Erkhart Stormvein` will also
   *never* put Erkhart on Kyrakka's back, because the ride needs an AI to trigger it.
3. **Try to walk from Kokia's room on toward Kyrakka.** If you are sealed in by the Fire Wall (377194), that is this item: the wall opens only
   when Kokia's encounter state becomes DONE, and no code can set it. Bypass it with `.bots teleport <bot> 1864.12 14.52 332.15` (the Kyrakka
   platform) - and tell me, because it turns the finding from `[INFERENCE]` into fact.
4. **Watch the dungeon-complete moment.** There should be none: no `DungeonEncounter` credit, no LFG completion, because `bossStates` stays
   `[0,0,0]`. If the client ever draws an encounter-complete banner for this map, that would contradict this audit.
5. **Check the trash's scripted lines** - the guid-keyed `smart_scripts` (Frost Infusion, Numbing Cold, Ice Shield, Excavate, Storm Infusion)
   are all present, so the Flashfrost Chillweavers and the Ruinous Stormbringer should be casting.
6. **The honest expectation to set before you queue**: this is a *melee-only* dungeon in this build. It is a fair test of *bindings* (the
   instance script loads, the doors/encounters/auras/AI-less aggression all work) but not of the retail encounters.

**Item 143 audited (outer commits by the slice), item 147 opened, item 45 dispatched, and one tooling defect
fixed (`cd2b803`).**

**143 - Ruby Life Pools (map 2521) is fully bound and badly under-scripted.** The dispatch hypothesis ("its bosses are
probably unbound like the Azure Vault's") is **refuted**: the world data matches the reference row-for-row - 306/306
creature spawns, 265/265 `creature_addon`, 69 shared gameobjects (ours has one extra Instance Portal), 23 guid-keyed
`smart_scripts`, 13 conditions, `vehicle_template_accessory(199790->199791)`, `npc_spellclick_spells(199790,46598)`, 21
`creature_equip_template`, 3 `creature_template_addon`, 14 `gameobject_template_addon`, `instance_template(2521,
'instance_ruby_life_pools')`, 4 `spell_script_names` - so **nothing was missing to bind**. The one table the reference
"has and we lack" (`creature_template_movement`, 8 rows) is written against the removed 9.x Ground/Swim/Flight/Rooted
columns and is dead data there too. The gap is **code**: no boss AI exists in this tree, in `stefalwow`, or in upstream
TrinityCore master (identical three files), so the bosses are unported content - listed, not faked.

What the user will actually meet in there: bosses **melee only**; **no loot anywhere on the map**
(`creature_loot_template` 0 rows, `gameobject_loot_template` 0, `LootID` 0); **`bossStates` can never leave `[0,0,0]`**,
because only `BossAI` (`ScriptedCreature.cpp:567/576/594/670`) and `SmartAI`'s `SMART_ACTION_SET_INST_DATA` type 1
(`SmartScript.cpp:986`) ever call `SetBossState` - so no encounter-DONE, no DungeonEncounter credit, no LFG completion
(`InstanceScript.cpp:446`) and no Erkhart-on-Kyrakka ride; and the **Fire Wall (377194) is spawned closed** (measured
`goState=1` = `GO_STATE_READY`, `SharedDefines.h:3278`) whose only opener is Kokia becoming DONE, so the party is
probably sealed in Kokia's room `[INFERENCE]` for client collision - the first item on the slice's own user_test_list. It
is an **open** item: port the three boss AIs and move `BOSS_KYRAKKA` to the spawned `199790` at the same time.

**147 - why nothing was ready for ~257 s (new, dispatched).** Slice `RubyLifePoolsPrep` diagnosed why a slice's
`stack.sh up` reported "worldserver not ready after 240s" while the server was demonstrably fine. **The signal and the
boot time are both healthy**: the `World initialized` line is emitted and reachable (its own boot wrote `World
initialized in 0 minutes 11 seconds`; two sibling stacks carry the line in `docker logs`, `grep -c` = 6 and 2), and
nothing about a boot is slow (~11 s world-init, ~25 s container-start to ready). What *is* established: **one `up` waited
the full 240 s and gave up while `docker ps` showed `wow-slice-rlp-worldserver  Up 8 seconds`**, i.e. the container had
(re)started right as the gate expired.

**SOLVED (2026-09-27) - the gate was blind, not the server; fixed in `stack.sh`.** `wait_world_ready` tested readiness
with `docker logs wow-<name>-worldserver 2>&1 | grep -q 'World initialized'`. `grep -q` returns at the first match,
which SIGPIPEs `docker logs`, and the `set -o pipefail` at the top of `stack.sh` then turns that pipeline into **141** -
so once a container has written more than one pipe buffer (**65,536 B**, measured with `fcntl(F_GETPIPE_SZ)`), the gate
*reads the boot line and still concludes "not ready"*. A fresh container passes only while its whole stdout is still
under that buffer; a restarted one keeps its previous run's stdout, so it is already over the buffer before the new boot
writes a line and **every later `up` was blind**. Reproduced end to end on slice stack `loadercrash` (fresh reflink
clone, `bots` branch, `--bots 2`): an `up` waited the full 240 s and returned 1 while the container was `running`,
`RestartCount 0`, `ExitCode 0`, `OOMKilled false`, started 240 s earlier, and **its own log carried `World initialized
in 0 minutes 10 seconds`** (line 2038 of 246,763 bytes of stdout). The gate's pipeline on that exact state: **141**; the
same pipeline on a 12-byte throwaway log: **0** (a 1.29 MB one: 141); and `docker logs wowmidnight-worldserver` alone:
0. After the fix the same `down`/`up` reports `ok (boot line)` in **19-20 s** with 511,633 bytes already in the
container's stdout, and the same window that used to satisfy the gate from a *previous* boot counts 0 lines.
So "nothing was ready for ~257 s" is answered: **nothing needed to be ready** - the read of the ready signal was broken,
and a boot really is ~11-25 s. The `Up 8 seconds` in the original report is the one part that still needs an *extra*
event, since the gate alone reports `started ... restarts 0`: something also restarted that container inside the window.
Separating the cases needs `docker events` and **not** `docker inspect` - a *running* container always reports
`ExitCode=0`, because Docker resets the field when it (re)starts it (measured on the live `wowmidnight-worldserver`:
`running ExitCode=0 RestartCount=1` seconds after its own `die exit=139`). In that capture the worldserver died
**`exit=139` (SIGSEGV)** with *no* `kill`/`stop` action before it and was replaced by the restart policy - three times
in five minutes - whereas a deliberate restart (`dev-loop.sh`'s `docker restart`, or `stack.sh down`'s `compose stop`)
shows `kill` -> `stop` -> `die exit=137` -> `destroy`/`rename`/`start` and **does** leave a shutdown line: this slice's
kept `Server.log` ends in `Halting process...` (`Main.cpp:455`, the clean-shutdown tail) even though the container was
SIGKILLed at docker's 10 s grace and so died `137`. A SIGSEGV skips that tail entirely (and `grep` over `src/` finds no
`std::exit`/`_Exit`/`quick_exit` that could exit 0 without it). So in the slice's incident "something restarted it" is
all that its kept files can say - both signatures exist here - and that crash is its own item, not
`LoadCreatureTemplates`.

**What could not be determined.** Whether the slice's own container also crashed inside that window: the file evidence
cannot show it. `Appender.Server`/`Appender.DBErrors` both open with mode `w`, so each boot truncates the previous
boot's log, and `cmd_rm` keeps only the last file - the failed boots' messages were destroyed by the boots that
followed them, which is *why* the death looked silent in the first place. The durable record for a boot is the
container's stdout (json-file, `max-size 10m`, `max-file 3`), `docker events` and `docker inspect`, none of which are
kept by `cmd_rm`.

**Two of the slice's own inferences are retracted by its second message and must not be re-derived.** The
`DBErrors.log.<utc>` files are **10 MB size rotations** (`Appender.DBErrors=2,2,0,/logs/DBErrors.log,w,10485760`,
`configs/worldserver.conf:4127`): every window is exactly 10,587,420 bytes / 101,687 lines and the windows are
**`cmp`-identical byte for byte**, so their timestamps carry no boot timing and the last line is a byte-budget boundary,
not a stop point. The earlier "died abruptly mid-`LoadCreatureTemplates`" and "two boots in the `up` window" are both
gone. The identical windows do establish the item's strongest prior: the validation output is deterministic, so a
**data-dependent** cause is ruled out - the cause is timing, a race, or a resource. The instruments that would have
answered it are `docker events --filter container=wow-<name>-worldserver` run alongside an `up`, and `docker inspect -f
'{{.State.StartedAt}} {{.RestartCount}} {{.State.ExitCode}} {{.State.OOMKilled}}'` captured **before** teardown - which
is why the `stack.sh` warning below prints the start time and `RestartCount` at failure time: the next occurrence names
itself.
**45 - dispatched.** Per-viewer creature scaling (retail semantics, the user's own request): reconnaissance of every
consumer that must see the viewer's level, the smallest true slice (viewer-dependent projection plus the per-player
update block the map already builds), and live proof that two bots at clearly different levels meet one spawn at
different levels with a same-level negative control.

**Tooling (`cd2b803`): the readiness gate no longer makes a slice abandon a working stack.**
`wait_world_ready` waited only for the `World initialized` line and called `die` on timeout, so the silent restart above
read as a failed boot. It now accepts **either** that line **or** (for a stack that binds one) a connect to the world
port from inside the container, and a timeout is a **warning** that names the container's **start time and
`RestartCount`** - the tell that it died rather than crawled - with `NO SUCH CONTAINER` printed when that is the case.
Verified: `bash -n`; slices bind no port on purpose (`stack.sh:298` writes `WorldServerPort = 0`), so `world_port`
returns 0 there and the gate resolves on the boot line (`wow-transloc-worldserver` -> `ok (boot line)`); the
missing-container path prints the explicit message; 240 s kept (measured boots are 11-29 s of world init).

**`cd2b803` was not enough - the gate's log check was itself broken, and that was item 147's cause.** Two more defects
in the same function, both measured before being changed: (1) `docker logs ... | grep -q` reported **141** on any
container with more than 65,536 B of stdout, so the gate could not see the line it was looking for; it is now a
**count** (`init_boot_lines`, which reads the stream to the end so no producer is SIGPIPEd) scoped to `--since` the
container's own `StartedAt`, so a *previous* boot's line cannot satisfy a *new* one (verified: a window opened after the
line was written counts 0). (2) `port=$(world_port ...)` and `cstate=$(docker inspect ...)` assign from command
substitutions that fail when the container does not exist, and a failing assignment is fatal under `set -e`, which
aborted `wait_world_ready` **silently** in exactly the case the `NO SUCH CONTAINER` warning exists for (measured: it
printed nothing at all, exit 1). Both now carry `|| true`; the warning path prints.

**141 - the Book of Translocation works (item closed; `local_sql_fixes/world/2026_09_27_09_world_azure_vault_
translocation_book.sql`, tracked and applied live).** The Azure Vault's last unwired interaction, and the slice that
did it corrected its own premise first: **the object is a creature, not a gameobject** - `broadcast_text` 228162 ->
`npc_text` 590026 -> `gossip_menu` 28961 -> `creature_template_gossip` (194602 -> 28961) -> `creature_template` 194602
"Book of Translocation", which is why the earlier sweep (which searched gameobjects) missed it. **Thirteen** are spawned
on map 2515; **five gossip** (194602/194712/194713/194714/194715, each with its own menu) and four are cosmetic copies
with no `gossip_menu` row. It was inert because `gossip_menu_option` for 28961 is one row whose every action column is
empty (`GossipOptionID` 56056, OptionID 0, "Proceed onward.", `SpellID` NULL, `ActionMenuID` 0, `BoxMoney` 0), and the
creature carried `AIName` '' / `ScriptName` '' - so the click had nowhere to go.

**The fix is pure world data** (the data layer expresses it): `AIName = 'SmartAI'` on entry **194602 only**, plus one
`smart_scripts` row - `event_type` 62 (`GOSSIP_SELECT`, `event_param1` = menu 28961, `event_param2` = 0, the DB
`OptionID` the core passes as `OrderIndex`) -> `action_type` 62 (`SMART_ACTION_TELEPORT`, map 2515, the top ring at
(-5303.22, 1075.58, 509.26)) -> `target_type` 16 (`SMART_TARGET_INVOKER_PARTY`, i.e. the clicking party). Mechanism
citations from the slice: `SmartAI.cpp:760-765` (`OnGossipSelect`), `SmartScript.cpp:262-271`/`3176-3182` (dispatch; the
holder must be `active`, which `OnInitialize`/`InitTimer` sets for `GOSSIP_SELECT`), `SmartScript.cpp:3579-3586`
(`sender` == menu, `action` == `OrderIndex`), `SmartScript.cpp:1361-1371` (the teleport) and `2859-2877`
(`INVOKER_PARTY`), `NPCHandler.cpp:193-272` (the real select handler) and `ObjectMgr.cpp:9556-9600` (`OptionID` ->
`OrderIndex`).

**Verified live, read-only:** `world.creature_template` now reports `194602 'Book of Translocation' SmartAI` while the
sibling books stay untouched (`194712` and `194713` both still `AIName` ''), so the minimal blast radius is proven on the
live DB and not just argued - no spawn moved and no gossip row changed. The slice's test harness was reverted (inner
tree clean) and its stack (`transloc`) is torn down. What remains listed, not fixed: the four cosmetic book copies, the
five `Archival Parchment` goobers, and `Sindragosa`'s three dead teleport options - all folded into item 145.

**144 shipped (patch 0160, `bots` @ `b9907601fc`; the image rebuild is running).** Item 139's `BotHazardMgr` gained
its **third** scan - area triggers - shared by both consumers (`BotQuestMgr::AvoidHazards` and
`BotAI::UpdateCombatHazardAvoidance`), so there is still exactly one detector.

**The design's virtue is that it reuses the core's own machinery instead of re-deriving anything.** Membership comes from
`AreaTrigger::GetInsideUnits()`, the core's own shape+conditions+action-set filter that `AreaTrigger::Update ->
UpdateTargetList` maintains every tick - so sphere/box/polygon/cylinder/disk/bounded-plane geometry is *not*
re-implemented. Harm comes from the **creating spell** (`AreaTriggerData::SpellID`) through the existing
`IsHarmfulGroundSpell`, or from an `areatrigger_template_actions` `CAST`/`ADDAURA` whose spell is harmful and whose
`TargetType` is `AREATRIGGER_ACTION_USER_ENEMY`/`_ANY` (teleport/tavern/party actions excluded). Hostility is
`Unit::IsValidAttackTarget(bot, spell)` - **the same call `UnitFitToActionRequirement` makes when the trigger fires** -
which is why a friendly paladin's Consecration is correctly *not* a hazard and why the verdicts are the core's answers
rather than a maintained list: `hazard`, `hazard (scripted trigger of a hostile caster)`, `the caster cannot attack this
bot with it`, `nothing about it damages`, `bigger than a step out of it`, `bot is outside it`. A row with a `ScriptId` and
a hostile caster is classified `ScriptedHazard` (its effect is C++). `AT_MAX_RADIUS = 25 yd` bounds the trigger size a
centre-based escape can sensibly leave. Because an area trigger is the one `WorldObject` with no name of its own,
`GetSourceName` names it by the creating spell (live: `'Ley-Line Sprout'`), falling back to `area trigger <entry>`.

**Population measured on this dataset**: 8389 difficulty-0 spells carry `SPELL_EFFECT_CREATE_AREATRIGGER` (179) and 5479
carry `SPELL_AURA_AREATRIGGER` (395), a union of **13 023** distinct create-properties ids - but only **218 of them
(1.7 %)** have a row in `world.areatrigger_create_properties` (379 rows total: sphere 174, box 123, cylinder 66, polygon
14, disk 1, bounded plane 1), so only those can ever produce a live trigger; the rest fail at creation (observed live).
147 of the 379 are scripted, and `areatrigger_template_actions` holds 119 rows (4 `CAST` + 3 `ADDAURA` at `USER_ENEMY`,
8 `CAST` at `USER_ANY`).

**The live config had drifted behind five `Bot.*` keys (fixed, `configs/worldserver.conf`).** The image rebuild for
patch 0160 surfaced it the only way it can surface: the running server logs a `Missing name ... in config file
/configs/worldserver.conf` line **on every read**, and the five keys it named were `Bot.Avoid.CombatHazards`,
`Bot.Bags.ItemId`, `Bot.Bags.Count`, `Bot.Questing.AbandonUnwantedQuests` and `Bot.Questing.MaxEngageCamp`. All five are
documented in `src/server/worldserver/worldserver.conf.dist` (which the patch series *does* carry) and all five have
defaults in code, so **behaviour was already correct** - but an operator could neither see nor change them, the log
carried a warning per read (the `Bot.Bags.*` pair is read per bot per tick), and **every slice clones this file**, so the
drift propagated into each throwaway stack. Restored with the dist's documented values (`1`, `240161`, `4`, `1`, `2`),
placed with their own family's keys; `reload config` then produced zero `Missing name` warnings.

The lesson worth keeping: **the live config is hand-maintained and `worldserver.conf.dist` is not**, so a patch that adds
a `Bot.*` setting is complete in the series and still invisible on this server until someone adds the line here. Add the
live-config line in the same pass as the dist entry, or the next rebuild will log it as missing.

## 148 - SOLVED: bots were logging out after the maps unloaded (shutdown crash, not a questing crash)

**Two of my conclusions in the first write-up were wrong, and the slice that reproduced it corrected both.**

**1. The symbol was wrong.** I resolved `worldserver+0x153d3d0` against the *image* binary and got
`BotGuideMgr::ReloadLethalGuides`. The slice found the 9 cores span **three different containers**, that only one is at
that offset, and that it is the `wow-azurecast-worldserver` one - whose own binary (build-id `173e81a2...`,
`stacks/azurecast/deploy/worldserver.prev`) has `0x153d3d0` inside `std::deque<BotGuideRoute>::emplace_back`, called from
`BotGuideMgr::LoadRoute`. `addr2line` against a different build gives the **nearest symbol, not the fault**. Lesson:
always resolve an offset against the exact binary that produced the core (or the build-id-matched one), never a sibling
build - the layouts differ.

**2. There was no crash loop, and `Bot.Enabled = 0` fixed nothing.** Every `docker stop`/recreate **with bots online**
crashes: `Object.h:411 in GetMap ASSERTION FAILED: m_currMap` (core = SIGSEGV, because `Crash()` is a deliberate null
write), stack `World::~World() -> ~WorldSession -> LogoutPlayer -> OutdoorPvPMgr::HandlePlayerLeaveZone ->
player->GetMap()`. So the six-to-eight cores in three minutes were **one core per container stop** during my rebuilds and
recreates, and "bots off = stable" held only because that container was never stopped again. The `_SaveInventory` /
`pure virtual method called` / `Caught signal 6` lines I read were **other threads in the same teardown storm**, not a
questing failure. `Bot.Enabled` is back to `1`.

**The cause**: commit `8a2ef9cf27` keeps socket-less bot sessions registered until `RequestBotLogout()`, so the shutdown's
`KickAll()` + `UpdateSessions(1)` leave them in `World::m_sessions`; `MapManager::UnloadAll()` then runs `Map::~Map()`
(`RemoveFromWorld`/`ResetMap` on every player still in a map) and `World::~World()` finally deletes those sessions - i.e.
logging out a player whose map is already gone.

**The fix (patch 0161, `4a62116b69`, `World.cpp` +17)**: `BotMgr::Shutdown()` - written long ago and **never called** -
is wired into `World::KickAll()`, so bots log out *before* the maps unload. Verified both ways by the slice: before, each
stop asserted in `Object::GetMap` and left a core; after, two consecutive stops with bots online log
`Halting process...` and exit with no assert and no core, **and the bots still quest**. Note for future slices: a
throwaway stack on a tree without that patch will keep emitting these cores on every dev-loop restart.

**Item 148 verified live (patch 0161, image `4a62116b69f0`, bots back on).** With `Bot.Enabled = 1` and **23 bots
online**, `docker stop wowmidnight-worldserver` was run: **cores 20 before, 20 after** (`coredumpctl list | grep -c
worldserver`) - i.e. **no new core** - the shutdown log contains **zero** `assertion failed` / `m_currMap` lines, and the
last line is `Halting process...`. That is the same action which left a core on every attempt before the fix (the nine
cores that started this investigation were exactly such stops). The bots came back afterwards with `Bot pool brought N of
N bot(s) online`, so the party the user plays alongside is intact.

Worth remembering from this item, because both cost real time: **resolve a crash offset against the exact binary that
produced the core** (`addr2line` on a sibling build returns the *nearest symbol*, which sent this investigation at
`ReloadLethalGuides` when the core belonged to a different stack), and **a core count is not a crash rate** - nine cores
across three containers over ten minutes were nine deliberate stops, not a loop.

### 149. Follower dungeons / story mode - investigated, nothing implements it, and the general path is known

**Verdict: no tree implements follower-dungeon AI, but the feature is fully present as client data, and Voidspark
already contains a general, data-driven dungeon-driving engine for *player* bots - which is what our bots are.** Full
write-up with every citation: [`docs/reference/follower-dungeons.md`](docs/reference/follower-dungeons.md).

**The data exists, unused**: `Difficulty.db2` 205 `Follower` (5-player, fallback 1) and 220 `Story` (10); **27**
`LFGDungeons.db2` rows at difficulty 205, every one 1 tank / 1 healer / 3 damage, including `2653 The Rookery` (map
2648), City of Threads, the Azure Vault, The Stonevault and Magisters' Terrace; `LFGDungeonGroup` blocks `Dragonflight
Follower` / `Midnight Follower` / `Mists of Pandaria Follower`; the `PlayerCondition` texts (*"This dungeon is not
currently available on Follower difficulty."*) and the `GlobalStrings` keys (`LFG_TYPE_FOLLOWER_DUNGEON`,
`ERR_FOLLOWER_DUNGEON_LIMIT_REACHED`). The server parses the rows and branches on none of them - `LfgType`
(`LFGMgr.h:75-83`) has no follower type, so those 27 rows look like ordinary `LFG_TYPE_DUNGEON` rows at an unhandled
difficulty. The named NPCs are AI-less in the data: all **28** `Baelgrim` templates and 20+ `Captain Garrick` templates
are `AIName='' ScriptName=''`, and The Rookery's 93 static spawns are ordinary mobs.

**What exists instead, and what it is worth:** our tree has only a quest-escort `FollowerAI` (3 legacy users) plus our
own follow-the-human/assist/hazard bots - and **an all-bot party's leader deliberately holds position**, which is exactly
the case a dungeon driver has to replace. `stefalwow` is byte-identical here and has no `Bots/` tree at all, so it is
not a source. **Voidspark is** (`/home/accoleon/wowmidnight/Voidspark`, extracted at
`/tmp/vp_src/src/modules/PlayerbotV2`): `DungeonScript.h:7-10` claims its generic logic *"clears 80%+ of dungeons
without any per-dungeon override"*; routes are **data** keyed by `(map_id<<8)|difficulty` and hot-reloadable;
`PveGroupCoordinator` publishes one plan per group (main/off tank, interrupt rotation, soakers, healer focus, kill
target, spread); the pull is a rule (`idle:tank_pull_next`); and `DungeonRunMode { Off, Active, Paused }` auto-arms off
the group leader - the closest thing in any tree to the retail lead/auto toggle. The `ExtraActionButton` itself is
**absent everywhere** as a server concept (no opcode, spell, DB2 field or handler; the only trace is the client keybind).

**If this is picked up, the split is proven**: build the leader/run-mode gate, the tank-pull rule and the per-group
planner **once in code**, and keep routes/advice **as per-map data** - and note that driving *NPC* followers
(`Baelgrim`-style creatures) is a different, authoring-heavy problem nobody on disk has solved, because retail's own
templates for it are empty here.

**Item 148 closed with the complete causal chain** (the slice reproduced it on its own stack, captured a full core and
reported every line). The fault is `Object::GetMap() ASSERT(m_currMap)` (`Object.h:411`), reached from
`OutdoorPvPMgr::HandlePlayerLeaveZone` (`OutdoorPvPMgr.cpp:150`, `m_OutdoorPvPMap.find({ player->GetMap(), zoneid })`)
<- `WorldSession::LogoutPlayer` (`WorldSession.cpp:611`) <- `~WorldSession` <- `World::~World()` (`World.cpp:178`).
Why: `KickPlayer` only closes sockets, and a socket-less bot has none; `WorldSession::Update`
(`WorldSession.cpp:564`) keeps a bot session registered until `IsBotLogoutRequested()` (commit `8a2ef9cf27` = patch
0003), so the shutdown's `KickAll()` + `UpdateSessions(1)` (`Main.cpp:406-407`) leave every bot session in
`World::m_sessions`. `MapManager::UnloadAll()` then runs `Map::~Map()` -> `RemoveFromWorld`/`ResetMap` on every player
still in a map (`Map.cpp:106`), and `WorldObject::ResetMap` nulls `m_currMap` (`Object.cpp:1173`); finally
`World::~World()` deletes those sessions and logs out a map-less player. The fix wires the long-defined but
**never-called** `BotMgr::Shutdown()` (`BotMgr.cpp:329`, declared `BotMgr.h:155` "Called on world shutdown") into
`World::KickAll()`.

**The lesson that made the earlier misdiagnosis possible, worth keeping**: `Trinity::Crash()` is a macro that
deliberately writes through a null pointer (`Errors.cpp:54`: `TrinityAssertionFailedMessage = strdup(message);
*((volatile int*)nullptr) = 0;`). **Every TrinityCore ASSERT therefore presents as a SIGSEGV at the inlined store inside
the *calling* function, and `#1 = 0x0` is systemd-coredump's unwinder giving up on that frame - not a bad vtable.** So a
core that looks like a virtual-call crash on a destroyed object (as mine did) can be an ordinary assertion, and the
reliable read is the *log line* naming the assert, not the core's symbolised frames.

**Also re-verified while closing**: none of the day's other work regressed - `worldserver` is `running` with
`RestartCount = 0`, the pool holds 24 bots, and the shutdown test that produced a core every time now produces none.

## The `prereq_missing` bucket, triaged (the user's other ask)

**The largest ledger bucket is mostly an *echo*, not an independent defect.** 308 defects / 1611 hits, dominated by three
Alliance-starter chains: `26745 -> 26746 -> 26747` (76 hits at the tail), `26729 -> 26730 -> 26731` (75), and
`26742 -> 26743` (62). The ledger's own `detail` says why, verbatim:

> `prerequisite quest 26746 not rewarded (it is incomplete); ... this route already gave up on 26746 (ledger row
> 'objective_no_credit') for this pass, so no walk back can satisfy the prerequisite: the quest is skipped until a later
> pass can finish quest 26746`

and for the others *"already gave up on 26729 (ledger row 'step_kills_bot')"*, *"... on 26742 ('step_kills_bot')"*. So
the successors record `prereq_missing` 60-76 times each **because the controller deliberately gave up on the head of the
chain** - the upstream buckets are `step_kills_bot` (105/443) and `objective_no_credit` (55/176). **Shrinking those two
is what shrinks the biggest bucket**, which is the opposite of fixing `prereq_missing` rows one at a time.

It is not a dead end, either: `character_queststatus` for `26746`/`26730`/`26742` holds **12 `INCOMPLETE` (status 3) and
3 `COMPLETE` (status 1)** rows - note `QUEST_STATUS_COMPLETE = 1`, `QUEST_STATUS_INCOMPLETE = 3` and
`QUEST_STATUS_REWARDED = 6` which `QuestDef.h:149` marks *"Not used in DB"* (a rewarded quest's row is deleted), so
**nothing here is rewarded yet**: three bots finished the objectives without turning in, and the rest are mid-quest.
The give-up is explicitly *per pass*, so a later pass can still finish them - but the chain is not complete today. The remaining genuinely-absent cases are
the small ones (`583 <- 26340`, `26746 <- 26745`, both `it is none`), where the prerequisite was never on the log at all.

## The ledger, looped: bucket 1 is an echo, and two real buckets are now dispatched (items 150 and 151)

**Bucket 1 - `prereq_missing` (308 / 1611): triaged, and it is mostly an *echo*.** See the section above: the successors
log the reason because the controller *deliberately gave up on the head of the chain*. So the loop moved upstream.

**Bucket 2 - `step_kills_bot` (105 / 443): dispatched as item 150.** This is the head of those chains. `detail` reads
`died 3 time(s) at this step`; the hottest rows are `26743` (26), `26742` (25), `26754` (21), `26795` (20), and
`26742`/`26743` are exactly the pair whose successors fill `prereq_missing` (62 and 76 hits). The live log names the
mechanism verbatim - `Bot 'Everard' resurrected at guide step 134 (turnin) - death 1 of 3 there`, `Bot 'Morlune'
resurrected at guide step 45 (accept) - death 2 of 3 there` - so a step tolerates **three deaths** and then gives up, and
death recovery itself works. Item 150 must measure *why* they die (how many creatures, level-appropriateness, whether the
bot flees/heals/consumes, whether hazard avoidance fired) and reduce it, with the knock-on measured on `prereq_missing`.

**Bucket 3 - `quest_log_full` (19 / 32) + `accept_refused` (40 / 91): dispatched as item 151.** Measured on the live DB:
**`Raiford` 35/35 and `Hadrian` 35/35** (the cap), eight more bots at 34, and **12 of ~24 online bots at 30+ entries**. The
ledger's own text: `CanAddQuest false (quest log full or missing item); guide point (-10920, -3408) is 15 yd away` and
`dropped while accepting 25377: the quest log was full (35/35) with quests this route still wants`. A full log means the
bot walks to a giver, cannot accept, and its route stalls - which is itself a fresh `prereq_missing` source. The
interesting part: the policy meant to prevent it is **already on** (`Bot.Questing.AbandonUnwantedQuests = 1`, one of the
five keys that had drifted out of the live config and were restored today), so the policy either does not fire, fires too
narrowly, or something fills the log faster than it drains - which is what 151 has to establish.

### 153. The Azure Vault's untargetable animation props attack and kill the party (user-reported)

After taking the Book of Translocation to the **top ring**, the user reported the animated books/pages *attack* them and
their party, **cannot be targeted or damaged**, and kill people - and that neither wowhead nor Zygor mentions them, so they
look like they should be animation only. Their combat log names them: **`Polymorphic Rune`** and **`Errant Pages`**.

**Both are the same shape, and the mechanism is the AI fallback**:

| entry | name | faction | `unit_flags` | `AIName`/`ScriptName` | spawns on 2515 |
|---|---|---|---|---|---|
| **196205** | Errant Pages | **14 Monster** | `33554432` = `UNIT_FLAG_UNINTERACTIBLE` | **both empty** | 3 (z 509-510 = the top ring) |
| **195638** | Polymorphic Rune | **16 Monster** | `33554432` = `UNIT_FLAG_UNINTERACTIBLE` | **both empty** | 7 (z 508 top ring, z 425) |

With an empty `AIName`, `CreatureAISelector::SelectAI` (`CreatureAISelector.cpp:30-107`) falls through to `AggressorAI`
for a hostile non-civilian, and `AggressorAI::UpdateAI` (`CombatAI.cpp:39-42`) is literally `UpdateVictim()` - so a
creature whose *client* flags hide it from targeting still runs a full attack cycle. That is why the damage is real and
unanswerable.

**Our own audit was wrong about this and must be corrected**: `docs/reference/azure-vault-audit.md` calls 196205 an
*"INERT trigger ... same shape as 195638"* - the damage proves it was never inert. Dispatched as item 153, which must also
settle the user's *"might be a core mistake"*: the **data** is certainly wrong (a prop should not carry a hostile faction
plus an attack-capable AI), but whether the **core** should refuse `AggressorAI` for a client-untargetable creature is a
separate question - a blanket guard would break *deliberate* triggers, of which this dataset has many (`World Trigger`
22515 alone has 208 spawns across 21 maps, `Falling Boulder` 40708 has 269, `Headless Horseman - Fire (DND)` 23537 has
248), so the slice must separate "meant to be inert" from "intended trigger" with a measured criterion.

**The user's refinement, which sets the right target for the fix**: *"Those monsters might have scripted events that our
core does not have scripts/AI for, but that also means they should not be using melee attacks against characters."* So the
goal is **not** to delete or hide the props (a later retail-script port needs them present), **not** a blanket
`UNINTERACTIBLE`-becomes-passive rule (that would break the deliberate triggers), and **not** inventing mechanics we do not
know. It is: **they must not start a fight, so they cannot melee.** The deciding code fact is that `Creature::Update`
calls `DoMeleeAttackIfReady()` for *every* creature (`Creature.cpp:873`), so melee follows from being **in combat**, and
combat is started by the AI (`AggressorAI::UpdateAI` = `UpdateVictim()`). A flag that hides the creature from targeting
therefore does nothing about the swinging - which is precisely the reported bug - while an AI that never engages (or a
passive react state) removes the damage and leaves the entry in the world for a future script. Steered to the slice, which
must also label the change in its SQL header as a data fix standing in for unimplemented content, the way the item-140 and
item-145 headers do.

**The retail mechanic, supplied by the user (icy-veins Azure Vault guide, quoted by them)**: *"You should also beware of
the circles on the ground, as they will activate once you walk on top of them and polymorph you for 20 sec. You have a small
grace period to get out of the circle before you get Polymorphed. The effect is also dispellable!"* Their spec of what
that means: *"they shouldn't be meleeing players, they should have a SmartAI script that makes it act as a trap, then when
a player steps on them, after a short grace period, polymorphs the player(s) still standing on it."*

So **`Polymorphic Rune` is a ground trap, not a combat creature** - and the fix is upgraded from "stop it attacking" to
"implement the trap": no melee, a grace period, then a ~20 s dispellable polymorph for whoever is still inside the circle.
The implementation the user named (**SmartAI**) is exactly the pattern item 141 already used for the `Book of
Translocation` (`AIName='SmartAI'` plus one `smart_scripts` row), so this is a known-good shape here rather than a new
mechanism. The slice is instructed to: pick the SmartAI event that actually ticks for a passive, never-in-combat creature
(an out-of-combat tick - an in-combat one would never fire); target players by range inside the circle; place the grace
period before the polymorph; verify the spell id against the client's own `SpellName.db2` with `dev-tools/wowdb2` the way
item 145 did; choose and justify a radius if the data does not state one; check `Errant Pages` (196205) against the same
guides and either give it the same treatment or apply the minimal non-aggression fix and say the guides are silent; and
label the SQL header as *implementing* the icy-veins mechanic with its source, not as a stand-in for unimplemented content
- this one can be implemented faithfully, which is what lets the next person check it. Proof must show both halves: a
player standing in the circle is polymorphed after the grace period (and can dispel it) **and** takes no melee damage at any
point.

### 154. The Azure Vault awards no loot at all (user-reported)

The user noticed `Leymor` dropped nothing and asked whether the dungeon's loot tables are populated. Measured read-only on
the live world DB:

```
map-2515 creature entries:                        44
of those, with a non-zero LootID:                  0
creature_loot_template rows for those LootIDs:     0
--- world-wide for contrast ---
creature_loot_template total rows:            311,211
creature_template_difficulty rows with LootID<>0: 12,039
```

So **not one of the dungeon's 44 creatures has a loot id**, while the loot system is fully populated elsewhere - a
**content gap in this dungeon**, not a core problem. (On this branch `LootID` lives in `creature_template_difficulty`, and
item data is DB2-only, so the dispatch resolves item ids through `dev-tools/wowdb2`.)

**Dispatched as item 154**, with the user's guide (icy-veins, which does carry the dungeon's loot tables - they pointed at
it for exactly this) as the design source, cross-checked against wowhead per-NPC pages. The dispatch must first answer the
bigger question - **is this one dungeon or a whole content class** - by sampling other 12.x dungeon maps (City of Threads,
The Stonevault, The Rookery, Darkflame Cleft) for how many of their creatures have loot at all, since that decides whether
this is a bounded fix or a content project. Then it populates the Azure Vault as idempotent world data (bosses first, so
the user can see it), resolves every item id against the client DB2 and lists any it cannot, states plainly where a source
gives items but no drop rates rather than inventing percentages, and proves it by killing `Leymor` on its own stack and
looting where nothing dropped before.

### 155. Loot drops are not scaled to the receiving player (user-reported, core side of item 154)

The user's second point about item 154: *"The items should also be scaled for the player receiving them, since it's part of
timewalking and the item ilevels from drops should be scaled."* It is a **core** gap, and it is the loot-side mirror of item
45's per-viewer creature scaling:

- `Item::GetItemLevel(Player const* owner)` **exists** (`Item.h:353`), beside a static
  `Item::GetItemLevel(itemTemplate, bonusData, level, fixedLevel, ..., overrideContentTuningId)` (`Item.h:354`);
- `Item.cpp:102` **already** resolves a scaled level with
  `sDB2Manager.GetContentTuningData(item->GetBonus()->ContentTuningId, player->m_playerData->CtrOptions->ConditionalFlags, true)`
  - the same content-tuning + conditional-flags pattern item 45 uses for creatures;
- **but the loot path bypasses all of it**: `Loot.cpp:642` and `:664` call the *static* form with `bonusData.RequiredLevel`,
  `fixedLevel 0`, `overrideContentTuningId 0` and **no `Player*` at all** - so a drop takes its level from the item
  template rather than from whoever receives it.

**Dispatched as item 155** (patch series side), kept strictly separate from item 154's data work and explicitly forbidden
from faking scaling in loot data (e.g. by choosing lower item ids). The hard part is named in the brief: a loot window is
opened by one player while several may roll, so the slice must decide **whose** level a drop uses - the winning roller, the
loot owner, or a per-receiver resolution at pickup - and say whether the resolution has to move to the point where the
receiver is actually known. Proof is two receivers at clearly different levels on grade-scaled content seeing **two
different item levels for the same drop**, plus a same-level negative control and an unscaled dungeon still dropping at
the template's level.

**Also steered into item 154**: the user pointed at wowhead's per-NPC page for `Leymor`
(`wowhead.com/npc=186644/leymor/normal-encounter-journal`), which carries **item ids and drop-rate percentages** - so the
"do not invent drop rates" constraint is satisfied by a real source rather than a guess, cited per row. The same page's
mechanics description is explicitly **out of scope** for 154 (loot only), and 154's SQL header must state that drops will
arrive at the template's item level until 155 lands, so the next reader is not misled.

**The retail rule for item 155, supplied by the user (verbatim)**: *"the item level of Timewalking dungeon drops is
determined exclusively by the character level of the original loot winner at the moment the item drops. When the roll
winner trades the item to a party member, the item does not re-scale. Item Level Locking: The moment an item drops, its
item level and stats are permanently locked to the level of the character who won it. Trading Constraints: ... if a
max-level player wins a high-ilvl item and trades it to a low-level leveling character, the item keeps its high-level
requirement ...; if a low-level player wins an item and trades it to a max-level player, it stays a low-item-level piece of
gear, useful only for transmog."*

That settles the question the brief left open. **Whose level: the original loot winner's** - not the loot owner, not the
group leader, not the window's opener. **When: once, at the drop/award, then locked into the item** - a trade must not
re-scale it, so the resolved level has to live in the item's *stored* state (bonus/context) rather than being recomputed
from whoever holds it, and the test must demonstrate that a trade leaves the item level unchanged. The brief also now
requires the slice to state where it applies the level, because a loot row may be created before the roll resolves (the
winner is unknown then) and because auto-store and solo pickups have no roll at all. One consequence is recorded as part of
the deliverable rather than left to be rediscovered: **a low-level winner locks a low item level permanently**, so on this
server the bots winning rolls will lock drops low, unlike a party of max-level players - correct behaviour, but exactly the
kind of thing the next person would report as a bug.

### 150. Why the bots die at ordinary guide steps, and the three levers that reduce it (dispatched as `DeathCascade`)

**The mechanism, first.** `DEATH_GIVEUP_COUNT = 3` (`BotQuestMgr.cpp:300`): `BotQuestMgr::OnBotResurrected`
(`BotQuestMgr.cpp:3798`) counts a resurrection and only the first `DEATH_WATCHDOG_REFRESH_MAX = 3` of them hand the
interrupted step a fresh watchdog. At the third death the step's own tick (`BotQuestMgr.cpp:3448`) resolves the step's
quest and, for an objective leg (`Kill`/`Mob`/`Collect`/`Objective`/`Complete`/`Use`/`Cast`/`Click`) whose quest is
`INCOMPLETE`, writes the ledger row `step_kills_bot` (`detail` = *"died 3 time(s) at this step"*), puts the quest into
`State::GivenUpQuests`, and `AdvancePastQuest` skips the quest's whole step block for the rest of the pass. A
non-objective step (`accept`/`talk`/`turnin`/`goto`) only logs *"died 3 times at step N (accept), skipping it"*. That
given-up note is what the successors read: `DoAccept` refuses the next quest in the chain with
`prerequisite quest N not rewarded (it is incomplete); ... this route already gave up on N (ledger row
'step_kills_bot') for this pass` → `prereq_missing`. So the largest bucket is, as the triage already said, an echo of
this one - measured live: `26743` carries **78** `prereq_missing` hits whose detail names `26742`, and `26742` is a
`step_kills_bot` head (25 occurrences).

**What the bot does in the seconds before dying - measured, not inferred.** The live `Server.log` of one boot
(13:52 → 14:2x, 24 bots) holds **73 death events** across 12 bots:

- **45 (62 %) were fights**, and the retreat (item 106) ran in them. Its own census over that window: **179 break-offs,
  133 ends - of which only 15 (11 %) ended the way the feature is designed to ("out of the fight and recovered"); 118
  ended on the 20 s budget, and of those 66 handed the step back below 40 % health and 76 with an attacker still on the
  bot.** The step action resumed there walks the bot straight back into the fight it is losing, at whatever health the
  budget expired on. That is the seconds before the death.
- **28 (38 %) were killed with no fight at all** (`Morlune` 13, `Levelbot` 6, `Everard` 4, `Quiver` 3, `Shank` 1,
  `Sparky` 1): no attacker and no retreat line before the death. The instrumented slice names them: `Morlune`, a
  level-31 human priest, was killed by **Undercity Guardians (entry 36213, level 90)** at `(1750, 51, -53)` - inside
  Undercity, where the travel executor had sent it to use the *Portal to Hellfire Peninsula* (`entry 195142`, cast
  refused with result 172) to reach a quest giver 13 248 yd away in Blasted Lands; and `Levelbot`, level 33, was killed
  while **walking from Stormwind Harbour to Vashj'ir** (guide step 132/874, quest 25459, destination
  `(-4718, 3488)`, 4 540 yd of open sea away): `EnvironmentalDamage` fired repeatedly with `IsInWater 1` - the
  `FATIGUE_TIMER` / `DARKWATER` path (`Player.cpp:779`), i.e. fatigue, three times per pass, which is what wrote its
  `step_kills_bot` row for 25459.

**The measured death the change is built on (slice `slice-deathcascade`, seeded with the live roster, guides, ledger
and cursors).** `Kuthbert`, a level-21 human warrior, was put on the hot row's own step - Northern Stranglethorn guide
index 116, the `kill 697 Bloodscalp Shaman` leg that feeds quest 26742 - at `(-11800, 300)`, with 26742 `INCOMPLETE`.
Verbatim:

> `Bot 'Kuthbert' attacking 'Bloodscalp Scavenger' (entry 702, guid Creature-0-1-0-0-702-000000049A, level 30 (for this bot 20), bot level 21)`
> `Bot 'Kuthbert' retreats from the fight at guide step 136 (kill): health 28.2% (line 30%), 2 attacker(s) - Young Stranglethorn Tiger (entry 681, level 20, 93% hp), Bloodscalp Scavenger (entry 702, level 20, 87% hp); regrouping 40 yd away at (-11598.6, 61.3, 15.7), retreat 1 of this step`
> `Bot 'Kuthbert' retreat trace at step 136: at (-11613.4, 98.5, 17.6), hp 28.2%, 2 attacker(s), dest (-11598.6, 61.3, 15.7) 40.0 yd away, motion 8, moving 1, in combat 1, 16.2 s in`
> `Bot 'Kuthbert' resumes guide step 136 (kill) after the retreat (its budget is spent): health 21.1% (recover line 80%), 2 attacker(s), 20.2 s spent`
> `Bot 'Kuthbert' DIED: killer 'River Crocolisk' (entry 1150, level 30), map 0 at (-11563.6, 35.6, 12.1)`

Read together with the trace's positions the death is fully explained: the fight is *level-appropriate* (the target and
both chasers resolve to level 20 for this bot, which is 21) and the retreat **did** move the bot - 22 yd in 3.2 s
(`(-11613.4, 98.5)` → `(-11600.8, 79.8)`), i.e. the walk is not blocked and the bot is not standing still. What killed
it is *where* the line went: away from the camp is **south into the river**, and a `River Crocolisk` - a creature no
step targets, ten levels above the bot's content band - was on it. Two of the three attackers that finished it were
never part of the step. The retreat's geometry is computed from the attackers' centre alone, so it has no idea whether
the line it picks is safe.

**The three other measured shapes, for the record.** (a) The bot *re-engages while hurt*: the retreat's budget exits
(66 of 118 below 40 % health) are followed on the next action tick by `attacking '...'` - `Kuthbert` did exactly that
at **21.1 %** (the retreat END logged `in combat 1, hp 21.1%` and the very next line is `attacking 'Bloodscalp Scavenger'`),
and `Dfrontline` (item 126's slice) was handed the step back at **0.1 %** and had to break off again 0.3 s later. The framework has **no consumable, no food and no
healer** behind a solo bot (there is no consumable code in `src/server/game/Bots/` at all; `Bot.Heal.*` is the *party*
healer of item 96), so the only thing that restores health between fights is out-of-combat regeneration - and the bot
never waits for it. (b) An escape line can be *blocked*: `Dfrontline`'s four consecutive re-aims all targeted the same
point `(1436, -3074)` while the fight was still on it, which the de-duplication inside `MoveToArriving`
(`BotQuestMgr.cpp:4185`, *"Don't reset an in-flight path to the same destination every tick"*) then cannot re-issue.
(c) The fatigue/guard deaths above are not fights at all, so nothing in the fight machinery can see them coming.

**The change (this slice's commit).** Three levers, all in `BotQuestMgr`, all config-gated and each measurable on its
own in the log:

1. **The retreat runs to a *scored* escape point, not merely "away".** `PickRetreatPoint` tries the
   away-from-the-centre line first and then turns of ±45/90/135° around it (never 180°, which is back into the pack),
   and takes the first line whose destination has no living attackable creature that is **not already attacking the
   bot** within `Bot.Retreat.SafeRadius` (default 30 yd) - the item-107/126 pattern one layer down. That is the
   `River Crocolisk` line above: the bot now refuses it when another candidate is free. `0` restores the pre-150
   straight-away line exactly.
2. **A blocked line is re-chosen instead of re-issued.** Each re-aim now compares the bot's position with where it
   stood at the previous one (`State::RetreatLastX/Y`); under `Bot.Retreat.ProgressYd` (default 2 yd) the line is
   blocked, the direction is re-picked without the failed one and the move is issued with `HasMoveTarget` cleared so
   `MoveTo`'s de-duplication cannot swallow it. While the line *is* working it is kept exactly as before, so the walk
   stays monotone and the scored pick (a creature-grid search per candidate) is not paid every tick.
3. **A hurt bot does not open the next fight.** `EngageObjectiveCreature` attacks at `BOT_APPROACH_RANGE` = 30 yd
   (`BotQuestMgr.cpp:113`), which is *outside* the aggro radius of level-appropriate content, so a bot below
   `Bot.Questing.EngageHealthPct` (default 80 %) that is out of combat simply holds at that standoff and regenerates
   instead of opening the fight the retreat just handed back to it. The step's own watchdog still bounds the wait, so a
   step that cannot be stopped waiting is abandoned rather than looped.

The retreat's 20 s budget is also no longer a *resume-into-the-fight* trigger when the bot is still being hit: it
starts a fresh break-off instead, up to `Bot.Retreat.MaxCycles` (default 3 = at most 60 s per step), after which the
pre-150 behaviour returns. The bound is deliberate: the change's blast radius is "the escape gets a second and a third
chance", not an eternal retreat that would lean on the step watchdog alone.

**The A/B (slice `slice-deathcascade`, its own reflinked copy of the live DB, seeded deterministically from
`/tmp/arm-seed.sql`, 3 bots on the three measured death shapes, 18 minutes per arm, same seed and same bots in both
arms; `occurrences` deltas are the ledger's own, not ticks).**

| metric | arm A (base) | arm B (this change) |
| --- | --- | --- |
| `Bot 'X' DIED:` events | 12 | 17 |
| engagements (`attacking '...'`) | 16 | 12 |
| `step_kills_bot` occurrences delta | 1 | n/a |
| `prereq_missing` occurrences delta | n/a | n/a |
| `objective_no_credit` occurrences delta | n/a | n/a |
| retreat ends "out of the fight and recovered" | 0 | 0 |
| retreat ends on budget, resumed <40 % health | 7 | 10 |
| retreat ends on budget, attacker still on | 15 | 11 |
| "resting before opening the fight" holds | 0 | 7 |
| environmental damage ticks | {} | {} |

****VERDICT (arm B complete, 15 min + ~4 min of pulses, 14:53:18 -> 15:12:35, same seed, same three bots, same
window shape as arm A): the change did NOT reduce deaths.** 17 deaths in arm B against 12 in arm A, engagements 12
against 16, and `step_kills_bot` occurrences **0 against 1** - so the ledger's own number moved the *wrong* way in the
head's own window, and the raw death count rose. Both counts are small enough (12 vs 17 over ~18 min) that this is a
"no measured reduction", not a proven regression - but it is certainly not a reduction, and it is not spun as one.
**Every new mechanism did fire** (that is the part that is proven): 30 of arm B's 35 break-offs scored `that line adds
0 creature(s)` (the scored escape line works), 7 `resting before opening the fight` holds fired, and the blocked-line
re-pick fired too. The death shapes did not change: `Kuthbert` still died to `Panther` x4 and `Bloodscalp Shaman` x3,
`Botwarrior` to `Young Stranglethorn Tiger` x3, `Bloodscalp Scavenger` x2, `Grom'gol Grunt` x2, `Murkgill Forager`,
`Murkgill Warrior` - i.e. the camp plus its wandering neighbours, exactly as in the baseline.

**Why it did not help, and what that means.** The retreat was made honest (it no longer adds attackers: 30/35 lines
scored 0, and the 20 s budget no longer resumes the step into a live fight - `attacker still on` fell 15 -> 11) and the
bot now rests before re-engaging (7 holds) - **but the bot is still a solo character with no healer, no consumable and
no food, fighting 2-4 correctly-scaled creatures at a time, and nothing in this framework heals it.** Measured against
that, a safer escape line and a health line only move *where* the damage is taken; they do not add a single point of
healing. The residual deaths are therefore best read as **ordinary risky fights a solo, ungeared, unhealed bot loses**,
and the two levers the data now points at are (1) **consumables** - level-appropriate food/drink plus a healing potion
on a health line, provisioned through the autogear `conjure` path that already exists - and (2) **pull discipline** so
the bot fights the camp one creature at a time instead of walking into it. `Bot.Retreat.MaxAttackers = 1` is the third:
a bot that breaks off a two-mob fight at 91 % health cannot finish a camp step, so the step can only end in a timeout
or in the death the ledger records. Item 149 (party/follower AI) is the structural answer and was out of scope.** The orchestrator deployed
with `./dev-loop.sh --stack slice-deathcascade` and the loop answered *"no source change since the last cycle (use
--watch to wait for one, --force to rebuild anyway)"* - the earlier `--build-only` runs of mine had already refreshed
its stamp, so the deploy was **skipped** and arm B measured the *pre-fix* binary. That was caught only by grepping the
running binary: `grep -ac "resting before opening the fight" /usr/local/bin/worldserver` returned **0**. With
`--force` the deploy lands and both new strings are present (1 each) while the trimmed slice-only trace is absent (0),
which is the smoke check that the change is live. **Lesson: on a slice, verify the deployed artifact by grepping the
container's binary for a string only the change introduces - `worldserver --version` carries a stale `revision_data.h`
stamp and cannot tell you.** Arm B's 15-minute window was then re-run with the fixed binary.

**Arm A (baseline, 18.5 min, three bots, re-seeded every 5 min) is measured; arm B (the fixed binary, identical seed
and window) was still running when this was written, so the table below starts as the baseline and is filled in place.**
What arm A shows, from the log slice alone: **12 deaths** (Kuthbert 9 - `Panther` x3, `Bloodscalp Shaman` x3, `Elder
Stranglethorn Tiger` x2, `Lashtail Egg` x1; Botwarrior 3 - `River Crocolisk`, `Young Stranglethorn Tiger`, `Bloodscalp
Scavenger`), 16 engagements, and **30 break-offs of which 0 ended the designed way, 17 ended on the budget, 7 of those
resumed below 40 % health and 15 with an attacker still on the bot** - the live fleet's shape, reproduced on the slice.
The ledger's own delta for the window is **`step_kills_bot` +1 occurrence** (and one new row) for 12 deaths, which is the
ticket's own point read the other way: the ledger counts *step entries*, not deaths.

**Two things the slice exposed that this item cannot fix and the next person should have:**
1. **The echoed `prereq_missing` occurrence did not move although its write was logged.** The slice logged
   `Known quest defect hit again (quest 26743, reason prereq_missing, race 1, class 1): ... already gave up on 26742 ...`
   in the same pass, and the head did take its write (`26742`, `step_kills_bot`, race 1 class 1: `occurrences` 25 -> 26,
   `last_seen` 2026-09-27 21:43:08), but `26743`/`prereq_missing`/race 1 class 1 still reads `occurrences 62,
   last_seen 2026-09-27 12:28:17` - i.e. unchanged by that pass. `RecordProblem` upserts with
   `ON DUPLICATE KEY UPDATE occurrences = occurrences + 1` (`CHAR_UPS_BOT_PROBLEM`, `CharacterDatabase.cpp:882`) on the
   async connection, so either that statement was dropped for this row or it matched something else. **Any before/after
   proof that reads `prereq_missing` occurrences inherits that doubt**; `step_kills_bot`'s own rows did increment, so the
   head's number is sound. This needs an `Auth`/`DBErrors` look at the dropped statement, which is a separate item.
2. **`Bot.Retreat.MaxAttackers = 1` is the biggest single lever in the baseline and was not touched.** 5 of the 30
   break-offs started at >= 90 % health purely because two creatures were on the bot.

**The knock-on.** The seed puts `Kuthbert` on the **26742** head with 26742 `INCOMPLETE` and the rest of the chain
untaken, so one pass reproduces both halves of the largest bucket: dying 3× at 26742's `kill` leg writes the
`step_kills_bot` row, and the skip that follows makes the `accept 26743` at guide index 126 refuse with
`prerequisite quest 26742 not rewarded ... this route already gave up on 26742` (`DoAccept`,
`BotQuestMgr.cpp:5864/5938`) - a `prereq_missing` occurrence for 26743. The two deltas above are therefore the head and
its echo *in the same window*. **That chain is already reproduced verbatim on the slice, in one pass** (arm A, 14:33):

> `Known quest defect hit again (quest 26742, reason step_kills_bot, race 1, class 1): died 3 time(s) at this step`
> `Bot 'Kuthbert' died 3 times at step 116 (kill of quest 26742), no progress: giving up on it for this route (the ledger row is 'step_kills_bot'); moving past its steps`
> `Bot 'Kuthbert' step 126 (accept) quest 26743: cannot take the quest: prerequisite quest 26742 not rewarded (it is incomplete); dependent previous quests 26742 (incomplete): the core wants at least one of them rewarded`
> `Known quest defect hit again (quest 26743, reason prereq_missing, race 1, class 1): prerequisite quest 26742 not rewarded (it is incomplete); ... this route already gave up on 26742 (ledger row 'step_kills_bot') for this pass, so no walk back can satisfy the prerequisite: the quest is skipped until a later pass can finish quest 26742`

So the three-death give-up at the 26742 `kill` leg and the `prereq_missing` occurrence it causes on 26743's accept are **the same pass, four log lines apart** - the cascade is not an inference. (The same slice also re-showed the 26746/26747 pair by a different route, `26746` -> `objective_no_credit` -> `26747` `prereq_missing`, which is why the per-reason deltas in the table above matter and not just `step_kills_bot`'s.)

**What this does *not* claim, and what is still unknown (blunt list).**

- **The retreat is still not a guaranteed escape.** Mobs in this core have no distance leash: `Creature::Update`
  (`Creature.cpp:855`) checks `AI()->CheckInRoom()`, which is an *encounter* hook and a no-op for open-world spawns, and
  the aggro is only dropped through `Creature::SelectVictim` -> `EnterEvadeMode(NoHostiles)` (`Creature.cpp:1299`) when
  no attacker is acceptable any more. At equal run speed a bot therefore cannot outrun the chasers - the retreat's
  success is bounded by whether a *different* creature or the terrain breaks them off, and this change only stops the
  retreat from *adding* attackers and from standing still. `Bot.Retreat.MaxAttackers = 1` also means the bot breaks off
  every 2-attacker fight, which is a fight a player wins routinely; that rule was left alone because the A/B above is
  the only evidence for either setting.
- **Consumables are absent, not mis-used.** The honest gap behind the residual is that a solo bot has no potion, no
  food, no bandage and no healer: nothing restores health inside a fight, so a fight entered at 30 % is lost, and
  out-of-combat regeneration is the whole recovery budget. Giving bots level-appropriate food/drink and a healing
  potion (the potion at low health in combat, the food between fights) is the next lever the data supports and is
  **not** implemented here - it needs a provisioning path (the autogear conjure path is the obvious one) and item ids
  chosen per level band.
- **The 38 % non-fight deaths are untouched by this change.** The fatigue walk (`Levelbot` -> Vashj'ir) needs the
  *travel* layer to refuse a `walk`/`mount` leg that crosses dark water (`BotTravelMgr::MeasurePathLength`,
  `BotTravelMgr.cpp:1053`, prices any same-map destination as `Ready`), or a reactive "the bot is in dark water, turn
  back" rule; the Undercity one needs the portal scorer to refuse a portal whose cast is refused (result 172) and whose
  landing is in a hostile capital. Both are separate, smaller changes and both were left to the items they belong to.
- **Not measured**: whether the change helps on the ~5 % of retreats that end *because the bot died anyway* (a death
  during a retreat still counts as `step_kills_bot`), the throughput cost of the `EngageHealthPct` rest on a longer
  window than the A/B, and the queue/party case (item 149) where a healer or a second player changes all of this.
**The shape of the residual (what the arms' logs show, which is the *why* the ticket asked for).** Every fight death in
both arms is the same object: the bot walks into a camp of its own correctly-scaled target and the fight it gets is the
camp, not the target. Verbatim from arm A's first three minutes, `Botwarrior` on the 26743 collect step (`Elder
Stranglethorn Tiger` and `Young Stranglethorn Tiger` are *not* entries any step targets):

> `Bot 'Botwarrior' retreats from the fight at guide step 137 (collect): health 91.1% (line 30%), 2 attacker(s) - Bloodscalp Scavenger (entry 702, level 32, 35% hp), Bloodscalp Scavenger (entry 702, level 32, 100% hp)`
> `Bot 'Botwarrior' retreats from the fight at guide step 137 (collect): health 59.9% (line 30%), 2 attacker(s) - Bloodscalp Scavenger (entry 702, level 32, 45% hp), Elder Stranglethorn Tiger (entry 1085, level 32, 50% hp)`
> `Bot 'Botwarrior' retreats from the fight at guide step 137 (collect): health 6.9% (line 30%), 4 attacker(s) - Elder Stranglethorn Tiger (entry 1085, level 32, 65% hp), ... (entry 1085, 25% hp), ... (1085, 77% hp), ... (1085, 100% hp)`
> `Bot 'Botwarrior' DIED: killer 'Elder Stranglethorn Tiger' (entry 1085, level 30), map 0 at (-12025.8, 171.7, 16.9)`

Note the first line: `Bot.Retreat.MaxAttackers = 1` makes the bot break off a two-mob fight at **91 % health** - it will
never finish the camp step, so the step can only end in a timeout or in the death the ledger records. And note the
`DIED` line's `level 30` next to the retreat line's `level 32`: the former is the spawn's own level (`Unit::GetLevel`),
the latter the level this bot's client is shown (`GetLevelForTarget`) - the two differ under per-viewer content tuning,
which is exactly the confusion item 45 was about. The fight is *not* a level problem: it is 2-4 creatures at once
against a solo bot with no healer and no consumable.


**What the change is worth, bluntly.** The retreat is made *safe* and *honest* (it no longer runs the bot into a
creature that was not in the fight, no longer stands still on a blocked line, and no longer resumes the step at low
health while still being hit), and a hurt bot no longer opens the next fight. What is *not* fixed is the reason the bot
is hurt in the first place: `Bot.Retreat.MaxAttackers = 1` breaks off every fight that is not 1-v-1, the bot body-pulls
2-4 correctly-scaled creatures at a camp step, and nothing in this framework heals it - no consumable, no food, no
healer, and (per item 106 and `Creature::Update`'s `CheckInRoom` no-op) no distance leash that would let it disengage
from equal-speed chasers. The residual deaths are therefore *ordinary risky fights a solo, ungeared, unhealed bot
loses*, and the two changes that would move them further are (1) consumables - level-appropriate food/drink plus a
healing potion on a health line, wired into the same provisioning path the autogear advisor already has - and (2) a
pull discipline that fights the camp one creature at a time instead of walking into it. Item 149 (party/follower AI) is
the structural answer and was explicitly out of scope here.

### 156. Transmog: the outfits exist but the world renders the equipped look (user-reported)

The user can create transmog outfits on their character, but the in-world model shows the **equipped** appearance. That is
the signature of a protocol the *client* implements and the *server* does not, and our tree already shows the shape of it:

- the transmog **opcodes are declared** in `src/server/game/Server/Protocol/Opcodes.h` - `CMSG_TRANSMOG_OUTFIT_NEW`
  (0x3D0044), `CMSG_TRANSMOG_OUTFIT_UPDATE_INFO`, `_UPDATE_SITUATIONS`, `_UPDATE_SLOTS`, `CMSG_TRANSMOGRIFY_ITEMS`, and
  the replies `SMSG_ACCOUNT_TRANSMOG_UPDATE` / `SMSG_ACCOUNT_TRANSMOG_SET_FAVORITES_UPDATE` /
  `SMSG_FORCE_RANDOM_TRANSMOG_TOAST`;
- `Player::SetVisibleItemSlot` (`Player.cpp:11782`) is what builds the appearance the world sees;
- crude greps: **62 files** mention transmog in our tree (mostly packet/database layers) and **68** in `stefalwow`,
  including `CharacterDatabase` - which ours may not touch; `Voidspark`'s hits appear to be Playerbot-side only.

**Declared is not handled**, so the question item 156 must answer per opcode is: handled, stubbed, or absent - plus whether
any table stores a character's chosen appearances and whether the character load/save path reads it. It must also establish
**which mechanism this client actually uses** for appearances (the visible-item fields, or the modern item *appearance
modifier* / bonus path), because that decides whether the fix is a row of data, an item modifier, or a subsystem. The slice
is explicitly told not to ship a partial rework: if the modern appearance protocol is large, the deliverable is the precise
gap plus the smallest credible first step, scoped with evidence - the user has a real client, so a fix must be demonstrated
in game (with what they should see stated) or not claimed at all.

### 152 shipped (patch 0162, `bots` `718996f98d`) - the fight's posture is the party role's, verified on the user's own
scenario

The user's report was that the bots spread in an arc behind them, which is wrong for a tank: *"tanks need to be in melee
range for their attacks and skills (like Thunder Clap) to be effective in gaining and maintaining threat."* The formation
was role-blind by construction (`BotAI.cpp:41-58` = one behind-only arc; `:110-121` built each follower's slot from *its
index among the online followers*, and `grep Role BotAI.cpp` had no hit at all).

**Two changes.** (A) `BotAI::UpdateCombatPosture(target, anchor)` replaces the single `MoveChase(target)` every assisting
member used: the tank and melee specializations close to the game's own melee range, a ranged damage dealer holds
`Bot.Combat.RangedDistance` (25) x 0.8-1.0 from the *victim*, and the healer holds `0.8*Bot.Heal.Range .. Bot.Heal.Range`,
each at its own arc bearing so they fan around the victim - with one log line per posture naming the posture, the measured
distance, the melee reach or band, and the bot's threat. Role comes first via the existing `BotLfgMgr::IsPartyTank` /
`BotRotationMgr::IsPartyHealer`; for damage specs a class + `ChrSpecialization` `OrderIndex` table decides melee vs ranged,
because the client data has **no melee/ranged field** (`DB2Structure.h:922-945`) - the same approximation
`mod-playerbots` makes - and a bot on the `Initial` pseudo-spec (every bot below level 10) keeps the pre-152 behaviour.

**A threat bug fixed on the way**: `ResolveThreatReference`'s tank loop tested `IsPartyMate`, which **excludes `me`**, so the
party tank's own read skipped itself and fell through to the top-threat member - the enemy's holder was never the one told
to keep swinging. It now tests `IsPartyFighter` (`me` included), so `mineIsTheFight` is true for the tank.

**Travel was deliberately left alone**, and the reasoning is recorded in the code: the behind-only arc exists so a follower
cannot overtake the human in a corridor, and the assist never seeks an enemy of its own, so a tank marching ahead would
have nothing to pull. The fight is where the role is observable.

**Verified on the user's scenario** (slice stack, map 2515, `Leymor` entry 186644, 20 yd out, via a synthetic non-bot
session as the AGENTS' "human path without a client" idiom):

```
Bot 'Furybot' is in melee range of 'Leymor' (entry 186644): 0.0 yd (its melee reach 21.3), threat 21410.3
Furybot: 11 melee-posture lines, 0 ranged, 52 rotation casts, 16 holds; 6343 Thunder Clap x9, 190411 x8
Botwarrior (melee control): 11 melee lines, threat 23044.4; 6343 x7, 1464 x8, 190411 x9
Bot 'Morlune' (healer) fights 'Leymor' from range (24.0-30.0 yd): 11.7 yd, threat 0.0      <- negative control
```

That is the user's own example landing: `Thunder Clap` from a tank inside melee range, with the healer correctly staying
back. Published as patch **0162** (`work.sh integrate slice/roleformation`, series applies cleanly to `origin/master`),
image rebuilt with it.

### 151 fixed (`bots` `50a4b1bb6f`, awaiting publish behind item 156) - the log keeps only what the route can use

The root cause was narrower than "the abandon policy is too weak". `BotQuestMgr::FreeQuestLogSlot` (`BotQuestMgr.cpp:5867`)
had **exactly one caller - `DoAccept`** (`:6099`) - so a bot only ever freed a quest-log slot *when an accept asked for
one*. Everything the route abandoned stayed in the log: the slice measured **505 rows parked for up to 65 hours**, and the
cap is `MAX_QUEST_LOG_SIZE 35` (`QuestDef.h:43`, tested first by `Player::CanAddQuest` -> `SatisfyQuestLog`,
`Player.cpp:14528`/`:15491`).

**The fix**: `SweepUnwantedLogQuests` (`:5826`, called from `UpdateBot` `:3342` on a 10 s clock) runs the same two rules
and drops **all** candidates rather than the single slot an accept wanted, with **no occupancy test** - as the slice put
it, a quest no step of the current route names is dead weight whether or not the log is full, and gating on a full log is
precisely what left those rows parked. It writes no ledger row, since nothing is blocked: `quest_log_full` still belongs to
the accept that cannot be made.

**Evidence**: two slice arms, **401 rows before vs 35 after** (the 35 being legitimately in-progress or complete-not-turned-
in quests), projecting the live pool from **34-35 entries to 0-13**. The live after-state is not yet measured (the slice was
correctly told not to rebuild the live stack), so that projection is the [INFERENCE] carried here.

**Open, noted honestly**: the residual live `accept_refused` rows cannot be split retroactively because the framework's
detail (`BotQuestMgr.cpp:971`) conflates "log full" with "missing/unstorable source item" and the moment's log/inventory
state is not recorded - worth separating in a later pass. The 92 COMPLETE-not-turned-in off-route rows are kept, because
dropping them would lose the completed objectives for good.

**A serial-integration blocker worth recording**, because it is the house flow working as intended: `work.sh publish`
refused with `trinitycore/ has local changes` - a *peer* slice's in-flight edits to `Player.cpp` and the new
`Transmog/TransmogMgr.{cpp,h}` (89 + 450 lines). The slice left them untouched rather than destroying another slice's work
and escalated. So 151 sits committed on `bots` until item 156 lands; then one publish + build carries both.

### 157. The other four `Book of Translocation` props are still dead (user-reported, finishing item 141)

The user reports the **top-ring** book in the Crystal Chambers says it should teleport the party to the **middle ring**, but
clicking `Proceed onward.` does nothing - and asks for the same fix item 141 applied to the one that reaches the top ring.

That is accurate, and the gap was recorded when 141 shipped: its SQL is literally `SET AIName='SmartAI' WHERE entry =
194602`, and its report listed the other four gossiping books as left alone. Rings by height on map 2515:

| z | entry | spawns | menu | state |
|---|---|---|---|---|
| 511 | 194602 | 1 | 28961 | **SmartAI - the one item 141 fixed** |
| 509 | **194712** | 3 | **29009** | `AIName=''` -> dead (the user's top-ring book) |
| 508 | 194618 | 1 | none | cosmetic copy |
| 426-427 | **194713** / 195432 / 195434 | 1 / 1 / 1 | 29011 (194713) | 194713 dead; the other two have no menu row |
| 340-345 | **194714** / **194715** / 199545 | 1 / 3 / 1 | 29012 / 29013 | both dead; 199545 has none |

**Five books gossip, one has an AI.** Dispatched as item 157, reusing item 141's exact shape (`AIName='SmartAI'` plus one
`smart_scripts` row per book: `GOSSIP_SELECT` on that book's own menu -> `SMART_ACTION_TELEPORT` to map 2515 at the
destination -> `SMART_TARGET_INVOKER_PARTY`), with the destination taken from **each book's own gossip text** - the chain
141 already walked (`creature_template_gossip` -> `gossip_menu` -> `npc_text` -> `broadcast_text`), whose first book says
*"...take you to the top ring within the Crystal Chambers"* - and cross-checked against the ring heights above so a text and
a geometry that disagree are reported rather than averaged. The four cosmetic copies (194618, 195432, 195434, 199545, no
`gossip_menu` row) must be left alone and said to be. The slice is also told to stay inside `local_sql_fixes/world/`, since
a peer slice still holds `trinitycore/` with uncommitted `Player.cpp` and `Transmog/TransmogMgr.{cpp,h}` - the serial-
integration rule that item 151's slice already had to respect.

### 156 fixed (patch 0164, `bots` `41a03045d2`) - and my premise was wrong

**Two corrections first.** I told the user our tree had the transmog *opcodes declared but not handled*. That was wrong. The
tree carries a **complete modern transmog system** from upstream TrinityCore 12.0.5 (Shauren, `db8552567d` / `4c14988578`):
`Transmog/TransmogMgr.{h,cpp}` (DB2 index + validators, `Load()` called from `World.cpp:2079-2080`),
`Handlers/TransmogrificationHandler.cpp` (618 lines, 5 handlers + `SendOpenTransmogrifier`),
`Server/Packets/TransmogrificationPackets.{h,cpp}`, the `character_transmog_outfit`/`_situation`/`_slot` tables (all present
in the live DB) with their load/save path (`Player::_LoadTransmogOutfits` `Player.cpp:17771`, the save at `:20651`/`:20803`),
and the appearance path in `Player::SetVisibleItemSlot` (`:11782`) reading `ViewedOutfit` (`:11848`/`:11882`/`:11886`).
**All five client requests are registered to real implemented handlers** - `CMSG_TRANSMOGRIFY_ITEMS` ->
`HandleTransmogrifyItems` (`TransmogrificationHandler.cpp:29`), and the four outfit opcodes likewise. Nothing is stubbed.

**The real defect** is one missing assignment: nothing ever *sets* the active outfit, so
`TransmogMetadata.TransmogOutfitID` stays 0, `ViewedOutfit` is rebuilt as the equipped baseline, and the world renders the
equipped appearance - while the client's outfit UI works perfectly, which is exactly the user's report.

**The fix (17 lines, `Player.cpp` +7 / `TransmogMgr.cpp` +9 / `.h` +1)**: when the active outfit id is 0 or not owned, fall
back to the DB2 outfit flagged `TransmogOutfitEntryFlags::IsDefaultEquipped` - **a flag TrinityCore declared and never
read**. Proven by A/B on a slice stack: before, every equipped slot shows `activeOutfit 0` / `hasTransmog false` / the
equipped item's appearance; after, `activeOutfit 2` / `hasTransmog true` / the outfit's appearance.

**Cross-tree as asked**: `stefalwow` is **byte-identical** for all five transmog files (one file differs only by an extra
`#include "Log.h"`) - nothing to learn there. `Voidspark` mentions transmog in exactly one file (its Playerbot patch), and
all 15 hits are comments inside `PlayerbotV2` - including `OocConsumableRules.cpp:349-353` *"bots don't collect appearances;
PASS on transmog-only rolls"* - plus feature wishlists. No opcode, packet, table or appearance code; not worth more time.

**Open question worth stating rather than implying**: the fix establishes the *default* fallback. Whether explicitly
*switching* outfits in-game then updates the world live is a separate path (something must set the active outfit id on that
request) and was not demonstrated, so the user has been told what to look for and asked to report if switching still does
not show.

**Carried with it**: item 151 (`50a4b1bb6f`), which had been blocked from publishing only because this slice held
`trinitycore/` uncommitted. Both went in as one publish - **164 patches**, series applies cleanly to `origin/master`.

### 153 shipped and live - the props are a trap and an animation (user-reported)

**Mechanism, cited both halves.** *Why they attacked*: an empty `AIName` makes `CreatureAISelector::SelectAI`
(`CreatureAISelector.cpp:84-107`) fall to `SelectFactory` (`:46`) where `AggressorAI::Permissible` returns
`PERMIT_BASE_REACTIVE 100` for a hostile non-civilian (`CombatAI.cpp:32-37`), beating `NullCreatureAI`'s IDLE and
`ReactorAI`'s NO; factions 14/16 qualify because `FactionTemplate 14 'Monster'` has `EnemyGroup 1`. *Why they were
untargetable*: `UNIT_FLAG_UNINTERACTIBLE` (`UnitDefines.h:192`) blocks being attacked everywhere (`isTargetableForAttack`,
`IsValidAttackTarget`, `_IsTargetAcceptable`, `CanAssistTo`) and the client refuses selection. **Why that did not stop the
swing** - and this is the whole bug - nothing in the creature's *own* attack path reads the flag:
`Creature::CanStartAttack` (`Creature.cpp:2111-2150`) checks only the victim and the creature's own immune/civilian bits,
`CanCreatureAttack` only asks about the *victim*, and melee then follows from being in combat at all
(`Creature::Update` -> `DoMeleeAttackIfReady()`, `Creature.cpp:873`). Untargetable and still attacking are not
contradictory; the damage was plain melee (`Unit::AttackerStateUpdate`). It also cleared two red herrings:
`UNIT_FLAG_NON_ATTACKABLE` is unset and would not help, and `unit_flags2 0x02000000` is unused by this core and stripped at
load, so it never hid the damage server-side.

**The fix is live** (`local_sql_fixes/world/2026_09_27_13_world_azure_vault_polymorphic_rune_trap.sql`, applied by the
updater): `Polymorphic Rune` (195638) became a real trap - `AIName='SmartAI'`, `REACT_PASSIVE` on respawn, an out-of-combat
tick every second, an action list that waits the spell's own 3 s cast time and then casts **spell 386368** on players within
4 yd. `Errant Pages` (196205) became `NullCreatureAI` - animation only, present but never engaging, which is what the user
asked for. The spell was chosen from the client's own data (`dev-tools/wowdb2`, the item-145 method):
`SPELL_AURA_TRANSFORM` into creature 16369 'Polymorphed Chicken' plus `MOD_CONFUSE`, `DispelType 1` = `DISPEL_MAGIC` (the
guide's "dispellable"), `Mechanic 17` = `MECHANIC_POLYMORPH`, `SpellDuration 1119` = **20000 ms** (the guide's "20 sec") -
and the grace period is that same 3000 ms cast time rather than an invented number, applied **triggered** so the target
list is re-resolved at the end of the grace: only players still standing on the rune are polymorphed. The alternative (let
the client's 3 s cast be the warning) was rejected with a reason - `SpellRange 6` is 0-100 yd, so walking out would not
have saved anyone.

### 155 shipped (patches 0165/0166) - and the premise I gave it was wrong

I told the slice `Loot.cpp:642`/`:664` bypassed the scaling. It does not: those are the only two `GetItemLevel` calls in
`Loot.cpp`, they decide the *disenchant* roll option and material, and they deliberately ignore temporary scaling
(`Item.cpp:2418`). A drop's level is never resolved there at all. **The real gap** was that `Item::SetFixedLevel(uint8)`
clamped through `sDB2Manager.GetContentTuningData(_bonusData.ContentTuningId, {}, true)` - **empty** `CtrOptions` flags -
and `Item::GetItemLevel(Player const*)` passed `overrideContentTuningId = GetModifier(ITEM_MODIFIER_CONTENT_TUNING_ID)`, a
modifier nothing in the core writes (so the offset-curve `RestrictScalingToContentTuning` clamp was dead code too). A
Timewalking/Chromie Time receiver was therefore clamped into the *item's* own band instead of the band their timeline
redirects it to - the item-45/item-128 pattern, `GetRedirectedContentTuningId(tuning, CtrOptions->ConditionalFlags)`.
Fixed with `Item::SetFixedLevel(Player const* owner)` resolving the tuning through the owner's flags and taking the level
from the owner.

**The user's retail rule is implemented exactly**: the level is the receiving player's, resolved at the award
(`Player::StoreNewItem`, the only point where a loot award has a receiver - reached by a solo click, a roll winner, a bot's
auto-loot and `AutoStore` alike), written as `ITEM_MODIFIER_TIMEWALKER_LEVEL`, persisted by `SaveToDB` into
`item_instance_modifiers.fixedScalingLevel`, and preferred on every later read (`Item.cpp:2324`), so a trade moves the same
`Item*` and **never re-scales** - which is what "locked" means. The no-roll cases resolve at the same site; the disenchant
vote mask keeps the base level deliberately, being decided before any winner exists.

**Integration under contention, worth recording**: the shared `trinitycore/` worktree was dirty with a peer's transmog work
(committed as `41a03045d2` mid-flight), so `work.sh integrate` could not run. The slice replayed its two commits in a
throwaway worktree, moved `refs/heads/bots` with `update-ref`, refreshed exactly the five paths its commits touch, and
verified the result equals the diff it measured - leaving the main worktree clean and no one's work lost. Series is 166
patches and applies cleanly.

**Live verification of the day's landed fixes (image `e9f09692b20b` = items 148/151/152/155/156 + the Azure Vault world
data).** Stack healthy: `Bot pool brought 23 of 23 bot(s) online at startup`, world init 9 s, and **`RestartCount = 0` for
worldserver/bnetserver/db** (item 148's shutdown fix holding).

- **151's effect is visible**: the quest-log saturation is gone - **0 bots at the 35 cap and 3 at 30+ entries** (34, 32, 30,
  then 18, 18, 17, 16, 7), against **2 bots at 35, 6 at 34 and 12 of ~24 at 30+** in the morning's reading. Caveat stated
  plainly: the pool composition changed between the two reads (different bot names), so this is not a same-bot A/B - the
  controlled comparison remains the slice's own arms (401 rows -> 35).
- **152 is observable**: the role-posture lines fire live (8 in a five-minute window), which is the formation placing
  members by role in a real party.
- **153 is live**: `195638 Polymorphic Rune` -> `SmartAI` and `196205 Errant Pages` -> `NullCreatureAI`, with the script rows
  present (`195638` respawn -> `REACT_PASSIVE`, an OOC tick -> action list `19563801` -> spell 386368). No polymorph has
  fired yet (no bot has walked onto a rune - they are questing outside the instance), so the user remains the test.
- **155 is in the binary**: the item-scaling symbols are present in the running worldserver.

### 154 shipped and live - and it is a whole content class, not one dungeon

The user noticed `Leymor` dropped nothing. Measured per dungeon map (entries with a non-zero `LootID` / loot rows):

```
2515 The Azure Vault     44 / 0 / 0      2660 Ara-Kara            38 / 0 / 0
2521 Ruby Life Pools     50 / 0 / 0      2661 Cinderbrew Meadery   39 / 0 / 0
2648 The Rookery         28 / 0 / 0      2662 The Dawnbreaker      12 / 0 / 0
2649 Priory of the Sacred Flame 47 / 0 / 0   2669 City of Threads     106 / 0 / 0
2651 Darkflame Cleft     54 / 0 / 0      2830 Eco-Dome Al'dani     34 / 0 / 0
2652 The Stonevault      34 / 0 / 0
```

**Every modern dungeon is empty.** World-wide only 101 maps have any lootable spawn, all legacy; above map 2000 just two
maps carry anything at all (2175 with 12 entries, 2552 with 3). Dragonflight/Midnight dungeon loot was simply never
imported - so this is a content project, not a one-dungeon bug.

**Fix**: `local_sql_fixes/world/2026_09_27_14_world_azure_vault_boss_loot.sql` (295 lines) - 4 `LootID` updates, 25 boss
gear rows and 7 client-declared quest-item rows, every source, count and rate cited in the header. Applied live (the
updater logged `Reapplying update "2026_09_27_14_world_azure_vault_boss_loot.sql"`), and all four bosses now carry a
`LootID` on every difficulty (0/1/2/23). Leymor's table as the user will see it: 193633 Unstable Arcane Loop 21.11 %,
193636 6.31 %, 193637 6.27 %, 193635 5.16 %, 193634 Burgeoning Seed 3.73 %, 193638 Ley-Line Tracer 3.14 %, plus 194449
Giant Core x5 for quest 66950.

**A/B on a throwaway clone**: before, `[LOOTPROBE] kill of Leymor ... loot id 0, 0 item(s)`; after, `loot id 186644, 1
item(s): 193633x1`, with the loader going 310,929 -> 310,961 rows and no errors.

**Rates are honest, not invented**: the guide states no percentages, so the rows quote wowhead's observed counts per item
(e.g. Leymor's ring 1108/5249 = 21.11 %), and they sum to 45.7 / 69.8 / 62.9 / 51.5 % per boss - so **a kill can
legitimately yield nothing**, stated in the header rather than padded to 100 %. All 23 item names resolved exactly against
`ItemSparse` + wowhead's encounter-journal ids; none unresolved.

**Not populated, named rather than hidden**: wowhead's junk/fishing/zone-wide rows and the trash-only quest declarations
(the 40 non-boss entries still have no `LootID`), and item 155's scaling is what makes these drops arrive at the right item
level - which landed live in the same session, so this table's 25 items (all ilvl 250, quality 3) now scale to the
receiver. Only Leymor could be killed for the proof: Azureblade and Umbrelskul have no `ScriptName` (item 138) and Telash
sits behind the Book of Translocation (item 141, being finished as item 157).

### 150 - the death cascade measured, with an honest no-reduction (patches 0167/0168)

**Verdict: no measured reduction, and the slice refuses to spin it as one.** Arm A (base binary, 18.5 min): **12 deaths**,
16 engagements. Arm B (fixed binary, 15 min): **17 deaths**, 12 engagements - and the ledger's own `step_kills_bot`
occurrences went 0 against 1 in the head's window. Both counts are small, so this is "no reduction", not a proven
regression - but it is not a reduction. What *is* proven is that all three new mechanisms fire, and one measured number
did improve: `attacker still on` at retreat start fell **15 -> 11**, i.e. the retreat is now honest about who is still
chasing.

**The structural conclusion the ticket allows**: the residual deaths are ordinary risky fights a *solo, unhealed,
*unconsumed* bot loses - the camp plus its wandering neighbours, in both arms. None of the three levers adds healing, so the
next real lever is party support rather than another retreat knob (see item 149's party-AI investigation).

**The cascade is reproduced with quoted logs**, confirming the triage above: `Bot 'Kuthbert'` dies three times at step 116
(the kill step of quest 26742), the tick after the third death writes `step_kills_bot` and gives the quest up for the route,
`AdvancePastQuest` skips its block, and `DoAccept` then refuses successor 26743 with `prerequisite quest 26742 not rewarded
(it is incomplete)` - which the ledger records as another `prereq_missing` hit. Mechanism cited: `DEATH_GIVEUP_COUNT = 3`
(`BotQuestMgr.cpp:300`), `OnBotResurrected` (`:3786`) refreshing the watchdog only for the first
`DEATH_WATCHDOG_REFRESH_MAX = 3`, and the third-death tick at `:3448`.

**Two harness defects it found in its own numbers, worth keeping**: (1) the `budget re-break-offs` metric reads 0 in both
arms because the analysis regex expects `breaking off again instead of resuming` while the code logs `breaking off again
(N) instead of resuming` - the metric is dead, not the feature; (2) `lines adding new mobs` is one-sided because the phrase
is new code, so only arm B's 30-of-35 `adds 0` means anything. And a method lesson with teeth: **`worldserver --version`
shows a stale `revision_data.h` stamp**, so a `dev-loop` run that answered `no source change since the last cycle` silently
measured the *pre-fix* binary - caught only by grepping a new string out of the deployed binary inside the container. Verify
the deployed binary, not the version string.

### Config drift, both directions, closed (patch 0169 + the live config)

A live-vs-dist audit found the two files behind each other: the **dist** lacked `Bot.Retreat.MaxCycles`,
`Bot.Retreat.SafeRadius`, `Bot.Retreat.ProgressYd` and `Bot.Questing.EngageHealthPct` (all read by `BotQuestMgr` with code
defaults, so they worked but were undocumented and absent from any fresh config), while the **live config** lacked
`Bot.Dungeon.MaxLevelDelta`, `Bot.Dungeon.StuckSeconds` and `Bot.Questing.RouteLeaveGiveUps`. The dist half belongs in the
tree (it ships with the series) and the live half in this repo; both are now fixed and hold the **same 79 `Bot.*` keys**,
with every documented default quoted from the constant the code passes to `GetFloat/IntDefault`. This is the same class as
the five keys restored earlier today, in the opposite direction - worth checking whenever a `Bot.*` setting is added.

**The config audit was done the wrong way round first (patch 0170).** Comparing the live config against the dist closed the
keys each was missing from the *other* - but it can never find a key missing from **both**, and exactly one such key existed:
`Bot.Combat.RangedDistance`, read at `BotAI.cpp:1157` with `BOT_COMBAT_RANGED_DISTANCE = 25.0f` (`BotAI.cpp:95`), added by
item 152. The correct audit starts from the code - every `Bot.*` string the Bots code passes to
`GetFloat/Int/BoolDefault` - and against that, the dist and the live config now agree with each other **and** with the code:
**zero keys missing in any direction** (code 79, dist 80, live 80; the extra documented key is one the code reads through a
different call shape), and the running server logs **no `Missing name` warnings** after a `reload config`.

That is the third config-drift correction today and they were all the same lesson from different angles: the live config is
hand-maintained, the dist ships with the series, and neither is generated - so *the code is the only authority for what keys
must exist*. When a `Bot.*` setting is added, assert it against the code, not against the other file.
