# Voidspark — reference findings (roadmap item 53)

Reference clone for **bot behaviour, pathing and LFG dungeons**, mined the same way
`nokrebcore-findings.md` (deleted 2026-09-29, the repack had no source) mined the Windows repack. Everything below is read from the cloned tree at
`third-party-cores/Voidspark/` (it was `Voidspark/` at the repo root until 2026-09-29); every
`Voidspark/...` path below is repo-root-relative, so prefix it with `third-party-cores/`. Nothing was
copied into `trinitycore/` and no file of ours was edited except the `.gitignore` line.

**Rotations, measured separately.** `docs/third-party-cores/voidspark-apl-family-findings.md` measures
the whole `Combat/Apl` family (57 files, 1 245 rules, all 39 specs). **One claim below is contradicted
there**: this file's item-2 row reads the missing layer as *"a `self_aura_stacks` column"* — that
column, plus `target_aura_stacks` and both `*_remaining_max_ms` aura-timer windows, landed in our
schema on 2026-09-26, so those gates are **expressible today**; what is missing is the *rules* that
use them. The rotation pointers here (57 files, one APL per (class, spec), `BotSnapshotView.h:186`,
`is_ready`) otherwise check out against that measurement. The mine is generic; the port is one spec.

**Evidence convention.** Every *pointer* and every quoted sentence in this report is read directly
from the clone or from the extracted patch (the extraction method is in §9). Anything that is my
*judgement* rather than a read fact — the "verdict" column's comparison against our framework, the
version-gap/reuse conclusions, and any statement about intent — is marked `[INFERENCE]`. Verdicts are
comparative assessments, so the word `portable insight` in a verdict column always carries that
reading; the file/function pointer next to it does not.

---

## 1. Provenance and licence — read this before anything else

| Field | Value |
|---|---|
| Upstream | `https://github.com/Nasris8583/Voidspark` |
| Clone HEAD | `cb13b0d29096e67f333bb4cf7f7ff1c1a5012844` ("Release 12.1 startup crash fix pack 1.0.2", branch `main`) |
| Clone | `--depth 50`, single branch `main`, 305 MB on disk (of which ~115 MB is the six `dist/*.zip` EasyPack binaries; the tracked source is ~12 MB) |
| **Licence** | **GNU GPL v2** — `COPYING` is the verbatim GPL-2.0 text, and `README.md` §*License and legal notice*: *"The TrinityCore-derived source adaptation is distributed under the GNU General Public License v2; see COPYING. Bundled third-party runtime libraries retain their respective upstream licenses."* |
| Licence verdict | **A licence IS present** (GPLv2). No "no licence" caveat. `[INFERENCE]` Code reuse is therefore licence-compatible with our GPLv2 TrinityCore fork, *with attribution* — every source file in `src/modules/PlayerbotV2/Bot/Dungeon/DungeonScript.h`-style headers and every new `src/server/game/Movement/{dtQueryFilterTC,HandcraftedRoadGraph}.*` file carries the standard TrinityCore GPL header ("This file is part of the TrinityCore Project"). **This report still keeps everything at the insight level and copies no code**, because our write set for item 53 excludes our source trees. |

### What it actually is (the brief's "TrinityCore 2.0.7" is a mislabel)

The task description calls it a *"playerbot system for TrinityCore 2.0.7"*. The repository says
something materially different, and the difference matters:

* `README.md:3` — *"Voidspark is a TrinityCore Playerbot V2 compatibility project and Windows
  easy-installer"*; the current release *"targets TrinityCore 12.1.0 / client build 69404"*, and it
  *"ports the Playerbot V2 system to the TrinityCore **12.0.7** API"*. So the author's label is
  **12.0.7** (and 12.1.0), not 2.0.7 — `[INFERENCE]` a transcription slip in the brief. Verified: a
  standalone `2.0.7` occurs **0 times** in the tree and no `TrinityCore 2.x` string exists at all;
  the only `TrinityCore <major.minor.patch>` strings present are `12.0.7` (20×) and `12.1.0` (6×).
* **Voidspark is not the bot system's author.** `docs/trinitycore-12.0.7-playerbots-assessment.md`
  names the upstream it ported:
  * `agatho/TrinityCore`, branch **`playerbot-v2`** at commit `57655680a93c9cf1284cc0dced3da9c9f05e51d1`
    (2026-07-27) — *"used as a public retail-port reference"*. That is a **TrinityCore fork**, not a
    module bolted onto stock TC (the assessment: *"A valid port is a versioned TrinityCore fork plus a
    retail Playerbots rewrite"*).
  * `mod-playerbots/mod-playerbots` — the AzerothCore 3.3.5a lineage, explicitly rejected as
    non-portable (*"requires a custom AzerothCore fork"*).
* This clone is a **packaging + patch repository**, not a source tree: no top-level `src/`. The
  module ships as an apply-ready patch against upstream TC (`patches/0001-Port-Playerbot-V2-to-
  TrinityCore-12.1.0.69404.patch`, 11.7 MB, **572 files**) plus Windows installer scripts and
  prebuilt `dist/*.zip` EasyPacks. The older `patches/trinitycore-playerbot-v2-12.0.7.patch`
  (43 files) is the earlier delta on top of the `agatho` fork.

### Base core version and the gap against our 12.x tree

| | Voidspark | Ours |
|---|---|---|
| Core line | TrinityCore **12.1.0** (client 69404); earlier package **12.0.7** | TrinityCore 12.x master + local bot patches |
| Source revision it was ported against | `4b7f8f62124c` (12.1 README), `57655680` / July-2026 master (12.0.7 assessment) | current `trinitycore/` |
| Bot architecture | per-bot snapshot → intent queue → `PlayerbotAPI` on the world thread; AI worker pool + snapshot-build workers + optional fleet thread | our `BotMgr`/`BotAI`/`BotQuestMgr`/`BotRotationMgr`/… |

**Verdict on the gap: small.** `[INFERENCE]` This is the same core generation as ours, so unlike the
binary-only NokrebCore mine the portable items below are *code-level* portable (file + function), not just
conceptual; the spell/talent/DB2 assumptions (12.1 class specs, hero talents, retail LFG) ought to
line up with our tree, though I compiled nothing from this clone to prove it. The
one real incompatibility is structural: Voidspark's bot system is a **TrinityCore fork** (it edits
`src/server/game/**` core files directly), whereas ours is a patch series on a shared fork — so the
*core-side* changes are adoptable as patches, and the *module-side* changes are adoptable as
standalone code, but their CMake/module plumbing (`src/modules/Common`, `ModuleManager`, `modules/
CMakeLists.txt`) is theirs, not ours.

**Practical caveat on the docs**: `v2/ARCHITECTURE.md`, `v2/FEATURE_MATRIX.md`, `v2/SYSTEM_FEATURES.md`
etc. (6 607 lines in `v2/*.md`) are a **"Pass A — medium fidelity" design specification, not the
shipped system**. Verified: `v2/FEATURE_MATRIX.md` routes LFG through `Fleet/LfgMediator.cpp` and
dungeons through `Instance/DungeonRunner.cpp`, `Instance/RaidRunner.cpp`, `Group/GroupRoleResolver.cpp`
— **none of those four files exist anywhere in the patch**. The shipped equivalents are
`Fleet/BotQueueFiller.cpp` + `Fleet/BotGroupBuilder.cpp` + `Bot/Dungeon/*`. `[INFERENCE]` Only the
code is evidence here; the docs are best read as the authors' *intent* record, and any feature that
appears only in `v2/*.md` should be treated as unshipped until a file proves otherwise.

---

## 2. Survey of the bot subsystem

### Layout (from the 12.1 patch's file list)

```
src/modules/PlayerbotV2/
  Bot/            BotAI (680 .cpp / 4 568 .h), BotSnapshot(+Builder/View/ResetCheck),
                  ClassTables, BotIntent(+Emitter/Executor), BotCommandParser, BotPersonality,
                  BotArchetype, BotRng, BotRegistry, BotChatReactor, BotAddressResolver,
                  QuestReverseIndex, QuestDoable, BagSizeTable
  Bot/States/     State_Idle (16 337 lines), State_InCombat, State_InGroup, State_Dead, State_Stubs
  Bot/States/Rules/  AmbientRules, CoreFlowRules, QuestRules, DungeonBgRules, GuildRules,
                  VendorRules, ElevatorRules, FarTravelRules, HearthRules, SurvivalRules, … (22 files)
  Bot/Dungeon/    DungeonScript(+Mgr), PveGroupCoordinator, GroupWedgeWatchdog,
                  Scripts/ (156 per-dungeon scripts)
  Bot/Battleground/ BattlegroundScript(+Mgr), BgTeamCoordinator, Scripts/ (16 BG scripts)
  Bot/World/      ZonePicker, ZonesByLevel, CapitalsTable, LearnFlightpaths, MountsByRace,
                  HunterPetsByRace, NavmeshPrewarm
  Combat/Apl/     1 baseline per class + 1 per (class,spec): 57 files
  Group/          GroupSnapshot(+Builder)
  Fleet/          BotQueueFiller, BotGroupBuilder, BotPopulationManager, BotCharacterFactory,
                  BotAccountMgr, BotIdentityRegistry, BotComposition, BotNamePool, BotGuild*,
                  BotCoordinationBus, JunkQuestResolver, StarterQuestAutocomplete, CraftOrderBoard
  Session/        BotSession, BotSessionMgr
  Threading/      IntentQueue, AiWorkerPool, snapshot-build pipeline
  Travel/         UnifiedTravelGraph, PortalIndex, PortalPocketIndex, ElevatorIndex,
                  QuestHubDatabase, RegionMapper, RepairVendorIndex
  Persistence/    PlayerbotMigrationMgr (versioned character-DB migrations)
  Diagnostics/    PerfCounters, WedgeWatchdog, BotInspector, HealthEndpoint
  Addon/PlayerbotControl/  optional client addon (server integration documented as STUBBED)
  tools/          gen_dungeon_routes.py
  conf/           playerbot.conf.dist

src/server/game/Playerbot/   core-facing facade (added by the patch)
  PlayerbotAPI.{h,cpp} (945 / 7 096)   the only surface the module calls
  PlayerbotHooks.{h,cpp}               ≤30 hook insertion sites in core
  PlayerbotMovement.{h,cpp}            movement helpers / SEH guards
  BotItemScorer.{h,cpp}
```

Core files the patch edits: `DungeonFinding/LFGMgr.{h,cpp}`, `Handlers/{LFGHandler,ChatHandler,
BattleGroundHandler,CharacterHandler}.cpp`, `Battlegrounds/BattlegroundQueue.*`, `Groups/{Group,
GroupMgr}.h`, `Movement/PathGenerator.*`, `Maps/{Map,MapUpdater,TerrainMgr,HandcraftedRoadStorage}.*`,
`Server/WorldSession.*`, `Entities/{Player,Unit,GameObject}`, `AuctionHouse/AuctionHouseMgr`,
`Loot/Loot.h`, `Guilds/Guild.cpp`, `World/World.cpp`, `scripts/Commands/cs_playerbot_v2.cpp`.

### How a bot is created and logged in — no client

* `Session/BotSessionMgr.h` owns one **headless `WorldSession` per bot** and ticks
  `WorldSession::Update(diff)` from the module's `OnWorldUpdate` so async login callbacks fire.
  Deliberate design note: bot sessions are **not** registered with `sWorld->AddSession()`, *"which
  would kick any other session sharing the same account id, which would log out the GM that is
  spawning bots from their own characters"* — a parallel session list is kept instead.
  API: `LoginBot(guid)`, `LogoutBot(guid)`, `LoginAll(cap)`, `LogoutAll()`, `ShutdownAllNow()`.
* Character creation: `Fleet/BotCharacterFactory::Create(ownerSession, name, race, cls, gender)` +
  `BotComposition::Roll(race_hint, cls_hint)` + `BotNamePool` / `BotIdentityRegistry`
  (`playerbot_v2_character`, `playerbot_v2_account` tables; `is_pool_account()`).
* Bring-up: `Fleet/BotSetupPipeline` + `BotPopulationManager::{DeferLogin,ProtectFromKick,Reconcile}`
  (two live bugs baked into comments: `SaveToDB` is async so a same-tick login loses the race —
  hence deferred login; the overflow reconcile would log a freshly-spawned bot straight back out —
  hence a 10-min kick-protection lease).
* **A client is required for nothing.** The optional `Addon/PlayerbotControl` UI is explicitly
  stubbed server-side (`Addon/PlayerbotControl/SERVER_INTEGRATION_STUBS.md`).
* Config surface: module `conf/playerbot.conf.dist` = **42 `PlayerbotV2.*` keys** in groups
  `Combat, Move, GroupWedge, WedgeWatchdog, PullGate, SnapshotBuildThreads, ParallelSnapshotBuild,
  SessionRhythm, Guilds, Economy, Archetype, Alert, MaxAltsAsBots`; the repo also ships tuned
  profiles `config/playerbot.conf` (40-bot/16 GB) and `config/playerbot-100bots-64gb.conf`.
  **There is no `PlayerbotV2.Lfg.*` key** — the fill is unconditional-on-hook, and the
  `Playerbot.Lfg.AutoFillEnabled` / `.MaxBotsPerGroup` / `.QueueThrottleMs` keys from
  `v2/CONFIG.md` never landed in code.

### How it decides "what next" — a flat, prioritized rule registry

Not the "12 named states" of `v2/ARCHITECTURE.md`. The shipped loop is a **per-state prioritized
list of `IdleRule{name, priority, gate, fire}`**; the registry walks it and the **first rule whose
gate passes and whose fire returns true consumes the tick**. Registrations in
`Bot/States/Rules/*.cpp` expose the real priority bands (`CoreFlowRules.cpp:438-531`):

| Priority | Rule | Meaning |
|---|---|---|
| 870 | `idle:swim_stuck` | unstuck while swimming |
| 865 | `idle:water_escape` | leave water |
| 860–853 | `group_convert_to_raid`, `group_invite_accept`, `guild_invite_accept` | social intake |
| **850** | **`idle:lfg_proposal_accept`** | accept the dungeon-ready popup |
| **847** | `idle:bg_port_accept` | enter the BG |
| 846 | `idle:bg_jit_staging` | JIT bot confinement (do nothing but its purpose) |
| **840** | `idle:rejoin_group_instance` | teleport back to a group already in the instance |
| **836** | **`idle:dungeon_loop_requeue`** | re-queue the same dungeon |
| 830 | `idle:invite_nearby_player` | social |
| **720 / 718** | **`idle:dungeon_dispatch` / `idle:bg_dispatch`** | the whole dungeon / BG sub-rule cascades (`DungeonBgRules.cpp:109,117`) |
| 60 / 50 | `legacy_vendor_dispatch` / `idle:autoact_dispatch` | bottom-of-tick travel/quest/vendor cascade |

Quest rules register in the low band (`QuestRules.cpp:910-1026`: `walk_to_known_hub`,
`quest_turnin`, `wq_turnin`, `quest_accept`, `quest_auto_accept`, `wq_accept`,
`quest_abandon_unachievable`, `resolve_junk_quests`, `quest_abandon_overlevel`, `pursue_quest_goal`).

---

## 3. Area A — bot behaviour / AI

| area | pointer (file : function) | what it does | verdict vs our framework |
|---|---|---|---|
| Decision loop | `Bot/States/Rules/*.cpp`, `IdleRuleRegistry`, `RegisterCoreFlowRules` (`CoreFlowRules.cpp:438`), `RegisterDungeonBgRules` (`DungeonBgRules.cpp:107`) | Flat prioritized `{gate, fire}` rules per state; first true fire consumes the tick; priority bands reserve the top for life-critical/queue actions | **portable insight** — cleaner "what next" than our per-subsystem managers; our item 2's "first passing step" walker is the same shape one level down |
| Bot tick / snapshot | `Bot/BotAI.cpp/h`, `BotSnapshot.{h,cpp}`, `BotSnapshotBuilder`, `BotSnapshotView`, `BotIntent{,Emitter,Executor}` | World thread builds an immutable per-bot snapshot; AI workers reason read-only and emit intents; world thread drains them through `PlayerbotAPI` | **portable insight** (the snapshot→intent split is why they can run AI workers without core locks; our framework mutates state in-line) |
| Rotations | `Combat/Apl/Apl_<Class>_<Spec>.cpp` (57 files), `Apl_Baseline_Common.h`, `ApRotation.h`, `ApRegistry.h` | One APL per (class, spec), `Should/Do` pairs of `{predicate(ctx), intent}` evaluated top-to-bottom — **identical encoding to SimC**; class baselines + spec overrides share `baseline_common` helpers | **portable insight** — same architecture family as our `bot_rotation` + `bot_rotation_condition`, but their predicates are C++ against a rich snapshot instead of SQL rows; the *content* (spell ids, gates) is same-generation and largely reusable |
| Rotation readiness semantics | `Apl_Baseline_Common.h` `BASELINE_SPELL_RULE` and the audit note | `ctx.bot.is_ready(SPELL)` folds `knows_spell` + GCD + stun + cast-in-progress + depleted charges. Their audit found *"31 baseline rules across 11 class files starved their own fillers"* by testing `knows_spell` only | **portable insight, and it corroborates our item 2 placement finding** — a rule that is *reachable* but never *ready* starves the list exactly like one placed too late |
| **Proc / aura-stack gates** | `Bot/BotSnapshotView.h:186` `aura_stacks(spell_id, on)`; consumers `Apl_Mage_Frost.cpp:317` (Glacial Spike requires **5** Icicles), `Apl_Mage_Arcane.cpp:108` (Arcane Barrage at **4** charges), `Apl_Shaman_Enhancement.cpp:111` (Maelstrom Weapon **5**), `Apl_Warlock_Demonology.cpp:354` (Demonic Core **2**) | First-class aura **count** predicate in the snapshot view, used to gate spenders on proc stacks | **portable insight — this is exactly item 2's missing layer.** The roadmap says the next step is *"a `self_aura_stacks` column plus learning a spec's proc passives"*; Voidspark implements the equivalent as a snapshot predicate and lists the same specs' stack thresholds |
| Encounter scripts | `Bot/Dungeon/DungeonScript.h` (`DungeonAdvice`, `DungeonScriptMgr`), `Bot/Dungeon/Scripts/*.cpp` (156 files) | Per-map/difficulty advice: `high_priority_kill_entries`, `mandatory_interrupt_spells`, `cc_priority_entries`, `dangerous_auras`, `kite_creature_entries`, `spread_on_self_auras`, `stack_on_cast_spells`, `dispel_priority_spells`, `pull_separately_entries`/`_auras`, `dispel_enemy_priority_spells`, `tank_swap_on_spells`, `soak_spells`, `bosses`, `ignore_entries`, `use_go_entries`, `progression_waypoints`, `route_waypoints`, `tight_engage_below_z`; generic logic clears ~80 % of dungeons with no script | **portable insight (high value)** — the *vocabulary* is the reusable part; `ignore_entries` solves "bot loops forever on an unkillable environmental object" and `use_go_entries` solves "boss behind a lever-door stalls 0/N" |
| Group play | `Bot/Dungeon/PveGroupCoordinator.{h,cpp}` | One plan per group per `kPlanIntervalMs` on the world thread: main/off-tank designation, an **interrupt rotation** (rank 0 kicks, rank 1 backs up, rest HOLD), designated soakers, healer focus assignments, a synchronized kill target, spread slots. Human members are never *ordered* but **occupy duties**; `active == false` degrades to legacy per-bot behaviour | **portable insight** — we have per-bot group handling only; the "don't let five bots burn one kick / stack one soak" problem is the same and the plan-published-via-snapshot shape fits our architecture |
| Wipe / wedge diagnosis | `Bot/Dungeon/GroupWedgeWatchdog.{h,cpp}` (read-only), `Diagnostics/WedgeWatchdog.{h,cpp}` | Group-level no-progress classifier emitting one `[group_wedge]` line per episode, categories `stranded \| split \| cohered_idle \| false_combat`; deliberately diagnose-only so it cannot regress working dungeons; remediation separately config-gated (`PlayerbotV2.GroupWedge.RemediationEnabled`) | **portable insight** — our item 46 and the ledger want exactly this classification; the "ship the watchdog before the fix" discipline is worth copying |
| Questing | `Bot/World/ZonePicker.{h,cpp}`, `ZonesByLevel.{h,cpp}`, `Bot/QuestDoable.h`, `Bot/QuestReverseIndex.{h,cpp}`, quest rule set above | Level-bracket → destination zone distribution, expansion-gate starter quest detection, doable-quest filtering, and a **reverse index** from objective/credit entity → quest | **different approach — not applicable** as a whole (no Zygor; nothing guide-route-shaped in the tree). `QuestReverseIndex` **is** portable for our `objective_no_credit` / credit-alias work |
| Personality / determinism | `Bot/BotPersonality.{h,cpp}`, `BotArchetype.{h,cpp}`, `Bot/BotRng.h` | Personality traits + per-bot deterministic RNG **seeded from the bot id** (so a replay is reproducible) | **portable insight (small)** |
| Chat / social | `Bot/BotChatReactor.{h,cpp}`, `BotCommandParser.{h,cpp}` | One-responder-per-area cooldowns; bots never recursively trigger bots (echo-storm guard); `;command` address resolution incl. `;run`/`;squadrun`/`;dungeonrun` | **same as ours** in spirit (we have `BotMgr` chat + `BotGuideMgr`); the echo-storm guard is a cheap idea |

---

## 4. Area B — pathing / movement

This is where Voidspark pays for itself most `[INFERENCE]` (my call): it hit **our exact residual bug**
and left the root cause in a comment.

| area | pointer (file : function) | what it does | verdict |
|---|---|---|---|
| **`_checkPathLengths() failed` root cause + fix** | `src/server/game/Movement/PathGenerator.cpp` (patch hunks `@ -586,-666,-1032`), `PathGenerator.h` (`RemoveNearCoincidentPathPoints`), callers `BuildPointPath` / `ShortenPathUntilDist` | Comment verbatim: *"The shortened endpoint can land within <0.1y of its predecessor when the 'too far' vertex [i-1] sits right at the `dist` boundary … A sub-0.1y final segment makes `MoveSplineInitArgs::_checkPathLengths()` reject the WHOLE spline, so the unit never moves — **root cause of bots/creatures/vehicles wedged mid-chase and during boss approach on 12.0.7 (a flood of `_checkPathLengths() failed`)**."* Fix = drop the collapsed endpoint (`if (i >= 2 && (_pathPoints[i] - _pathPoints[i-1]).squaredLength() < 0.01f) --i;`) and **`RemoveNearCoincidentPathPoints()`** drops sub-0.1y *interior* points on **both** the complete and the INCOMPLETE path | **portable insight — directly targets our live `_checkPathLengths() failed` log.** This is a core patch against `PathGenerator`, not module code; the version gap is nil for it |
| Long-path handling / rejected paths | `Bot/States/State_Idle.cpp:~3930-4090` (dungeon stepper; `allow_incomplete_progress`) | Genuine failure (`PATHFIND_NOPATH \| SHORTCUT \| FARFROMPOLY`) is **always** rejected. `PATHFIND_INCOMPLETE` is normally rejected too, but the long boss approach **accepts** it behind a **net-progress gate**: the truncated on-mesh end must be ≥12y closer to the target than self, otherwise the bot parks instead of grinding into a wall. Live-verified note: *"the Helix probe was INCOMPLETE at pts=71-73 (right at the cap) yet its end sat 6.5y from the boss"* | **portable insight — this is the shape our long bot paths need.** Strict mode also requires the path end within 13y of the exact target |
| Partial result from the core | `PathGenerator.cpp` `FindSmoothPath` | When the surface walk fails but real progress was made (`displacement > 4 × SMOOTH_PATH_STEP_SIZE`), returns `DT_SUCCESS \| DT_PARTIAL_RESULT` so `BuildPointPath` marks the path INCOMPLETE and movement advances to the partial end and **re-paths from closer** — *"incremental, like a player walking a long route"* | **portable insight** |
| **Do NOT raise `MAX_PATH_LENGTH`** | `PathGenerator.h:22-32` (comment block), `Travel/UnifiedTravelGraph.cpp:956-971` | They tried raising the 74-poly cap to 256 to fix `from_attach=0` flight masters 300-600y away. It *worked for routing* (18 %→52 %) but **froze the world thread** — the snapshot-build phase runs `UnifiedTravelGraph::FindRoute → sourceWalkable` per-node Detour builds and at 256 polys each probe does ~3.5× the A* work; one map's build task exceeded the 60 s `FreezeDetector` (run_and_wait hang, 21:22 dump). Reverted to 74; comment: *"Do NOT re-raise this without bounding the build-phase probe cost."* The working fix was instead to accept a **progressing** INCOMPLETE path in the reachability probe (`d_end + 10000 < d_start && d_end < d_start * 0.5`) | **portable insight and an explicit warning** for our item 5's residual — it tells us which lever *not* to pull |
| Navmesh query threading | `PathGenerator.cpp` `NavExecLock(mapId)` (64 stripes), wrapped around `BuildPolyPath` | The `dtNavMeshQuery` is shared and **not thread-safe** (`MMapManager`). Three contexts reached it concurrently (world thread via `move_to`, AI workers via reachability, `MapUpdater` via creature pathing) and corrupted `dtNodePool::m_next` into a cycle → `getNode` spins → 60 s hang + `0xC0000005` (observed 2026-06-27 Deadmines harbour). Fix: a **striped per-map mutex** around `findPath` + `moveAlongSurface`; `findNearestPoly` deliberately left **unguarded** (read-only on the navmesh) so spatial probes don't contend | **portable insight** — check whether our AI worker pool can reach `PathGenerator` concurrently before diagnosing any "pathing hang" |
| Detour access-violation guard | `src/server/game/Playerbot/PlayerbotMovement.h` `SehSafeCalculatePath`, `SehSafeNearestPolyProbe` | Detour `dtNavMeshQuery` *"can ACCESS_VIOLATION when a navmesh tile gets unloaded mid-query"*; MSVC `/EHsc` can't translate SEH, so they wrap the call in `__try/__except` in a destructor-free helper frame; `-1` = SEH fault treated as path-failed. The diag probe shipped without it and *"crashed the world thread twice within minutes of boot"* | **portable insight** (Linux: the equivalent is a crash-dump/`-fno-exceptions` analysis or simply not probing half-loaded tiles) |
| Off-mesh crossing detection | `PathGenerator.h` `PathTraversesOffMesh()` / `GetFirstOffMeshLanding()`; consumer `State_Idle.cpp:~4040-4090` | `FindSmoothPath` records whether the path crosses an off-mesh connection and the **world position of the first landing**, which *"survives path dedupe / NormalizePath mutations"*. The stepper flags a crossing when any smoothed segment is **>15y** *or* its far vertex matches the landing on XY (<2y), then returns that far vertex as an **uninterruptible** "cross" | **portable insight** — the length heuristic false-positived on Shadowfang Keep (see the route generator below), which is why the authoritative landing position exists |
| DB traversal links (off-mesh gaps) | `Bot/Dungeon/DungeonScript.h` `struct NavLink`, `DungeonScriptMgr::LoadNavLinks`, `State_Idle.cpp:3826 DungeonNavLinkHop`, `:1529 DungeonHonorCross`; table `playerbot_nav_links` (`sql/playerbot_v2/auxiliary/0003/0005`, module `sql/shared/0003/0005`) | Author-edited rows `{map, A, B, radius, bidirectional}` meaning *"from A you can just MOVE to B"*. Consumed only when the on-mesh path is `NOPATH`, `INCOMPLETE`, or dead-ends at a link mouth; the crossing is committed as a `set_dungeon_cross` + `DungeonHonorCross` **uninterruptible hop** with a per-(bot,link) cooldown. Hot-reloadable via `.playerbot reloadroutes` (atomic shared_ptr swap). Principle: *"the behavioral alternative to baking off-mesh connections into the binary mmap tiles … the shipped mmaps remain byte-identical to stock TC data"* | **portable insight (high value)** — repeatable, editor-driven, no mmap regeneration, and it addresses the class of gap that produces `_checkPathLengths`/`INCOMPLETE` wedges |
| Custom Detour cost filter | `src/server/game/Movement/dtQueryFilterTC.{h,cpp}` (new, GPL/TC header), `PathGenerator::CreateFilter`; config `Pathfinding.PreferRoads`, `Pathfinding.SlopeCoefficient` | `dtQueryFilter` subclass with **slope penalty** (`1 + slopeDeg × coeff / 100`, default coeff 1.0) and a **per-filter road-bonus disable** (`SetDisableRoadBonus(true)` for tank-pulling / healer-following, so `NAV_AREA_ROAD` cost reverts to 1.0 for that bot's queries only) | **portable insight** — self-contained core files, plus it explains the `Pathfinding.*` config keys the CHANGELOG back-fills into `worldserver.conf` |
| Handcrafted road graph | `src/server/game/Movement/HandcraftedRoadGraph.{h,cpp}` (399/152), `Maps/HandcraftedRoadStorage.{h,cpp}`, `Maps/ObjectMgr.cpp`, `sql/playerbot_v2/0016_handcrafted_road.sql` | Authored road centerlines become a routable graph (coincident endpoints collapse into junctions); `ComputeRoute` snaps to the nearest node, A*s the graph and returns `[entry, …intermediate…, exit, end]` with Z resolved from the live map; lazy per-map cache invalidated by `HandcraftedRoadStorage::Generation()` | **portable insight but shipped OFF** — `docs/CHANGES-AND-LIMITS.md`: *"Handcrafted road graph disabled because the tested dataset produced no successful routes."* Read the *design* (DATA-bias vs centerline-A*) and its stats counters (`fbShort`/… for diagnosing 0 % usage); don't expect a working dataset |
| Unified travel router | `Travel/UnifiedTravelGraph.{h,cpp}` | Single A* graph unifying walk/taxi/portal/ship/hearth/elevator across maps: node kinds `FlightMaster, Portal, Dock, DungeonEntry, Capital, QuestHub, Bridge, Hearth, ElevatorStop, AreaTriggerTel`; edge kinds `Walk, Taxi, Portal, Ship, Hearth, Teleport, Elevator`. `RouteRequest{validate_source_walk, skip_trivial, allow_hearth, max_visited=4000}`; per-bot route memo in `BotAI`; diagnostics `from_attach_count`/`to_attach_count` distinguish "no seed near the endpoint" (coverage gap) from "seeds exist but disconnected" | **portable insight** — the closest analogue to our `BotTravelMgr`; same modes, plus **elevators** and **areatrigger teleports** we have not modelled, plus the two attachment diagnostics |
| Movement safety helpers | `src/server/game/Playerbot/PlayerbotMovement.{h,cpp}` | `SnapToGround` (3-layer Z fallback), `NearestNavPoint` (lateral off-mesh re-snap, e.g. the elevator-platform rim), `LineIsClear` (single vmap raycast for jumps/charge), `SafeNearTeleport`, `SafeTeleport` (destination ground probe; >50y above ground → snap + WARN), `PostTeleportSnap`, `TryUnstickJump` (**bearing fan** current / ±90° / 180°, first with ground + clear arc), `ClassifyDestinationLiquid` → `Dry/Wadeable/Swim/Hazard` + `IsLiquidImpassableForWalk` (framed against the bot's real collision height, floored at `DEFAULT_COLLISION_HEIGHT`) | **portable insight** — each is a small self-contained function solving a wedge class we log |
| Path telemetry | `Diagnostics/PerfCounters.h` `enum class PathOutcome {Ok, NoPath, FarFromPolyStart, FarFromPolyEnd, Incomplete, Short}`; `Hooks::OnPathOutcome` fired from `PlayerbotAPI::move_to` | Every bot move outcome is tallied so *"sustained `_nopath` / `_farfrompoly_*` signal mmap coverage gaps for those zones/coords"* | **portable insight** — cheap, and it is how they found which maps needed links |
| Dungeon route generator | `src/modules/PlayerbotV2/tools/gen_dungeon_routes.py` + external `mmap_probe.exe` | **Offline** (no world-thread pathfinding risk): snap the LFG entrance to the mesh with a ring/Z offset search, chain-pathfind entrance → boss1 → … → bossN, drop crumbs whenever a hop exceeds the ~74-poly/~292y cap, then **validate every consecutive crumb pair is followable** and only then write `playerbot_dungeon_routes`. `POLY_CAP = 74`; `MAP_STEP_OVERRIDE = {33: (12.0, 14.0)}` for Shadowfang Keep because *"DungeonTargetReachableAndStep flags ANY smoothed path segment >15y as an off-mesh JUMP"* and on the SFK cell→Silverlaine leg the far vertex is the z73.9 lower terrace, so the tank fell off the courtyard floor into false combat | **portable insight (high value)** — an offline generator + a followability write-gate is exactly the tooling shape our item 51 wants, and the SFK note is a concrete failure mode of the >15y heuristic |
| Navmesh warming | `Bot/World/NavmeshPrewarm.{h,cpp}`, `Maps/TerrainMgr.*` | On-demand navmesh/terrain loading (also the memory fix: *"eager common-zone and battleground terrain pinning removed"*) with a prewarm pass | **same as ours** (we already load per 8×8 tile on demand); the prewarm idea is minor |

---

## 5. Area C — LFG / dungeons (the highest-value area; answers items 49/52)

**Headline: Voidspark contains a complete, live-tuned LFG implementation — and it does *not* do the
`SMSG_LFG_PROPOSAL` / `CMSG_LFG_PROPOSAL_RESPONSE` handshake at all.** It drives `sLFGMgr` directly
from server-side code with the bot's `Player*`. That is the single most useful thing in the whole
clone for us: items 49/52 need a way to get bots queued, matched, role-checked and admitted, and the
answer here is "call the manager, don't emulate the client".

### 5.1 The path a player-triggered LFG fill takes

| # | pointer | what happens |
|---|---|---|
| 1 | `src/server/game/Handlers/LFGHandler.cpp` (added lines) | In `HandleLfgJoinOpcode`, after the dungeon set is built: `if (!IsBot() && !newDungeons.empty()) Playerbot::Hooks::OnPlayerJoinedLfg(GetPlayer(), *newDungeons.begin(), uint8(dfJoin.Roles));` — bots themselves no-op the hook |
| 2 | `PlayerbotV2.cpp:2517 Module::OnPlayerJoinedLfg` | Ignores bot joiners. Derives composition from `LFGDungeonsEntry`: `CountTank+CountHealer+CountDamage` ≤5 → `Dungeon5` (1T/1H/3D), 6–12 → `Raid10` (2T/3H/5D), >12 → `Raid20` (2T/4H/14D). Target level = the dungeon's `ContentTuningID` midpoint via `sDB2Manager.GetContentTuningData`, else **the queueing player's exact level** (comment explains why: `BracketMidpoint` maps L21 → bracket 2 → level 35, and a L21 in Wailing Caverns had *175 horde bots rejected by a ±5 filter around midpoint 35*). Sets `req.instance_id = dungeon_id` and calls `BotQueueFiller::Fill(req)` |
| 3 | `PlayerbotV2.cpp:2517` (tail) + `Fleet/BotQueueFiller.cpp` | Also persists a `PendingLfgRefill` keyed on the player guid (replacing any earlier entry) and publishes `CoordSignal::LfgTankNeeded/LfgHealerNeeded/LfgDpsNeeded` on `BotCoordinationBus` for `BotGroupBuilder` and friends |
| 4 | `Fleet/BotQueueFiller.cpp` `Fill()` | Online-first pass over `Services::Lifecycle().snapshot_ids()`, then a hybrid-respec pass, then JIT-spawn for the shortfall (described below). Pushes `QueueIntent{LfgQueueIntent{instance_id, Role}}` per selected bot |
| 5 | `Bot/BotIntentExecutor.cpp:243-261` | Maps `Role::{Tank,Healer,Dps}` → LFG bitmask and **always ORs `PLAYER_ROLE_LEADER (1)`**: *"solo queueing requires the bot to be its own leader so role-check passes; in a group, the bit is harmless. Without LEADER, `sLFGMgr->JoinLfg` silently rejects the entry."* → `api.lfg_queue(dungeon_or_bg_id, lfg_role)` |
| 6 | `PlayerbotAPI.cpp:5106 API::lfg_queue(dungeon_id, roles)` | Pre-gates: alive, not `InBattleground`, and `sLFGMgr->GetState` not `QUEUED/PROPOSAL/DUNGEON/FINISHED_DUNGEON`. Then `lfg::LfgDungeonSet dungeons{dungeon_id}; sLFGMgr->JoinLfg(p_, roles, dungeons);` — **a single-element set = a specific dungeon id, never a random type.** Immediately after, **post-state verification**: if the state is not `QUEUED`/`ROLECHECK`/`PROPOSAL` it returns `Result::ServerRefused` and logs `JoinLfg silently rejected … check LFG eligibility gates (level/gear/deserter/freeze/rbac)`. Their comment states the purpose: *"the diagnostic that lets us answer 'filler queued 4, only 2 in queue — why?' without grepping LFGMgr internals."* |
| 7 | `PlayerbotV2.cpp:2884 Module::TopUpPendingLfg` | 30 s per-entry cron. Drops entries older than 15 min or whose player no longer reads `LFG_STATE_QUEUED`. Walks online V2 bots in `LFG_STATE_QUEUED` whose `GetSelectedDungeons` contains this instance, buckets them by `sLFGMgr->GetRoles` (`PLAYER_ROLE_TANK` / `PLAYER_ROLE_HEALER` / else DPS), computes the deficit against 1T/1H/3D (or the raid target), and re-calls `BotQueueFiller::Fill` with `needs_*_override`. This is the retry that keeps a queue alive when the first fill lost bots to an LFG gate |
| 8 | `PlayerbotAPI.cpp:5100-5160` | `lfg_leave_queue()` → `sLFGMgr->LeaveLfg(p_->GetGUID())`; also `sLFGMgr->LeaveLfg` on the rejoin/leave paths (`cs_playerbot_v2.cpp:2142,2413`) |

### 5.2 The proposal / role-check handshake

| # | pointer | what happens |
|---|---|---|
| 1 | `src/server/game/DungeonFinding/LFGMgr.cpp` (added lines, in `MakeNewGroup`) + `PlayerbotHooks.h:98` | When TC forms the LFG group, core code fires `Playerbot::Hooks::OnLfgProposalReceived(candidate, proposalId)` from `LFGMgr::AddProposal` / `UpdateProposal`, *"the instant TC sends a proposal to a candidate"*. Documented reason for a hook rather than polling: *"the snapshot-poll idle:lfg_proposal_accept rule races the timer at scale; this hook collapses the response latency from ~50ms-1s to one world tick."* |
| 2 | `PlayerbotV2.cpp:2820 Module::OnLfgProposalReceived` | **Does not answer inline.** Comment: *"The proposal table is mid-iteration here so we MUST NOT call `sLFGMgr->UpdateProposal` directly — push an LfgProposalRespondIntent which drains safely on the next world-tick DrainIntents pass."* Pushes `{now_ms, bot_id, proposal_id}` into `pending_lfg_accepts_` and calls `ai->set_lfg_proposal_acked_id(proposal_id)` to **suppress the snapshot-poll rule** so it cannot double-fire |
| 3 | `PlayerbotV2.cpp:2846 Module::FireDueLfgAccepts` | Drains the pending list with a **0–800 ms deterministic per-bot stagger** (`bot_id % 800`) and a **35 s expiry** (TC's `LFG_TIME_PROPOSAL` is 40 s), emitting `QueueIntent{LfgProposalRespondIntent{proposal_id, true}}` |
| 4 | `PlayerbotAPI.cpp:5998 API::lfg_proposal_respond(proposal_id, accept)` | Because *"`sLFGMgr->UpdateProposal` silently no-ops on missing proposal"*, it first re-checks `sLFGMgr->GetActiveProposalIdForPlayer(p_->GetGUID()) == proposal_id` and returns `Locked` otherwise; only then `sLFGMgr->UpdateProposal(proposal_id, p_->GetGUID(), accept)` |
| 5 | `Bot/States/Rules/CoreFlowRules.cpp:177 LfgProposalAcceptGate` / `:204 LfgProposalAcceptFire` — rule `idle:lfg_proposal_accept`, priority **850** | The **snapshot-poll fallback** (used when the hook didn't fire, e.g. after a reload). Reads `s.lfg_proposal_id()` (snapshot field from `GetActiveProposalIdForPlayer`) and applies an artificial **800–3000 ms hesitation**: `jitter = 800 + (bot_id * 2654435761) % 2200`, *"real players see the LFG popup and pause to read the role/dungeon line … Without it the entire queued group accepts inside 100ms, which is impossible for a human-played party of 5."* Then `emit.lfg_proposal_respond(pid, true)` |
| 6 | `PlayerbotAPI.cpp:5982 API::lfg_role_check(roles)` — `LfgRoleCheckIntent` | If `sLFGMgr->IsRoleCheckPending(group, player)` → `sLFGMgr->UpdateRoleCheck(group, player, roles)`. **Else** → `g->SetLfgRoles(player, roles)`, because *"dungeon groups formed outside the LFG queue look like a flat party (no role icons), and `Group::SetLfgRoles` is the same call LFG itself uses on a successful role-check round"* |
| 7 | `src/server/game/DungeonFinding/LFGMgr.{h,cpp}` (added) | Two **read-only** accessors added so the AI can see the handshake without touching internals: `uint32 GetActiveProposalIdForPlayer(ObjectGuid) const` (walks `ProposalsStore`, returns the id where the player's `accept == LFG_ANSWER_PENDING`) and `bool IsRoleCheckPending(ObjectGuid group, ObjectGuid player) const` (walks `RoleChecksStore`; pending = the player's role is absent or `PLAYER_ROLE_NONE`) |
| 8 | `Bot/BotSnapshot.h:682 struct LfgState` + `BotSnapshotBuilder.cpp:2089-2108` | Snapshot fields `proposal_id`, `role_check_pending`, `published_role`, `in_queue`, `in_dungeon`, `vote_kick_active`. Builder comment records a real bug and its fix: the `sLFGMgr` getters *"ran for EVERY bot every build"*; the block is now gated on `isLFGGroup()` (pure flag). The matching core fix is in `LFGMgr::GetState/GetOldState/IsVoteKickActive` — they were converted from `operator[]` to **non-inserting `find()`**, because the per-bot getter leaked a junk `LfgPlayerData`/`LfgGroupData` for *every* non-LFG bot, *"bloating memory + every LFGMgr::Update iteration"* |

### 5.3 Building a group with bots, and JIT-spawning to fill

| area | pointer | what it does | verdict |
|---|---|---|---|
| Composition + eligibility | `Fleet/BotQueueFiller.cpp` `Fill` (first pass) | Filters, with a rejection histogram per reason (`faction/level/grouped/combat/dungeon/no_qslot/role_full/deserter`, log line `[QueueFill] pool faction=… online_seen=… queued=…T/…H/…D`): faction; level **±3** for LFG (`±15` for BG, or strict PVPDifficulty bracket bounds when supplied); `IsAlive`; not `GetGroup`; not `IsInCombat`; not on a dungeon map; **not an owner's alt / not on a non-pool account** (*"Never draft a real player's alt into a BG/LFG queue"*); not deserter (`HasAura(71041)` LFG_SPELL_DUNGEON_DESERTER / `HasAura(71328)` LFG_SPELL_DUNGEON_COOLDOWN); **not in any battleground queue** (*"LFGMgr::JoinLfg rejects any player in BattlegroundQueue with LFG_JOIN_CANT_USE_DUNGEONS, silently"* — this filter fixed a live `"filler queued 3D, only 1D in LFG queue"`); `HasFreeBattlegroundQueueId`; and `sLFGMgr->GetState` not already active | **portable insight (high value)** — this is the checklist of silent LFG gates, each with the observed symptom it caused |
| Role assignment by respec | same file, first pass `try_queue_role` + `QueueFillRespec` lockout, and a **second pass** | Priority T > H > D; a hybrid class whose native spec doesn't match an open role is **respec'd inline** (`ActivateTalentGroup(sChrSpecializationStore.LookupEntry(target))`). Rationale in code: *"pass 1 queues a Shadow Priest as DPS, then pass 2 wants to convert them to Healer but the bot is already LFG-queued → JoinLfg's 'already queued' guard rejects the second call. Net: bot is Holy-spec but registered as DPS in TC's LFG → matcher never picks them as a healer."* Pass 2 converts DPS-spec hybrids for still-unmet T/H quotas. A per-bot lockout (`ActionKind::QueueFillRespec`) exists because *"some passive auras (e.g. Monk Coalescence 450529) hit a TC core assertion when re-applied while already active"* | **portable insight (high value)** — directly relevant to item 52: a bot pool drifts to DPS specs and **inline respec is what makes 1T/1H reachable without spawning** |
| JIT spawn / reuse | same file, `spawn_jit` | Before creating anything it **reuses offline pool characters** (`SELECT … FROM characters c JOIN playerbot_v2_character pv … WHERE c.online=0 AND c.totaltime>0 AND c.level BETWEEN … AND c.race IN (…) [AND c.class IN (…)]`), re-tags them and `DeferLogin`s. Only the remainder is created via `BotCharacterFactory::Create`, with a **name-collision retry that varies the race** (name pools are per race/gender). Every bot is tagged `playerbot_v2_character.jit_for_queue = '<KIND>:<INSTANCE_ID>:<ROLE>'` (e.g. `LFG:271:HEAL`) and given a 10-min `ProtectFromKick` lease; the setup-pipeline completion hook fires the real queue intent | **portable insight** — the JIT-and-reuse pattern plus the tag format is reusable verbatim |
| Generic group assembly | `Fleet/BotGroupBuilder.{h,cpp}` | One shared `BuildGroup(GroupRequest{required, want_tank/healer/dps, faction_mask, level_min/max, guild_id, leader_low, content_id, arena_type})` for *"LFG queue auto-fill, BG team formation, guild RaidNight/DungeonNight, owner squad ;all run, world-boss response, M+ keystone"*, driven off `BotCoordinationBus` signals; invites via `InviteToGroupIntent` (invitees auto-accept through the normal invite handler); `DrainPending` fires the content-specific follow-up (leader emits `LfgQueueIntent` etc.) ~10 s later, with `kPendingFinishMaxAgeMs = 240 s` because *"at 60s it equalled the [BotGuildMgr::Tick] tick, so the FIRST drain pass saw age≈60s > max and aged EVERY record out"* | **portable insight** — the "invite, wait, then the leader queues" two-phase pattern is exactly our item 52 gap |
| Bot-initiated dungeon queueing | `Bot/BotCommandParser.cpp:1272` (`;run` / `;squadrun` / `;dungeonrun` with `pause`/`stop`/`loop on|off|toggle`) + `CoreFlowRules.cpp:340-390` rule `idle:dungeon_loop_requeue` (priority 836) + `BotAI::dungeon_run_mode()/dungeon_loop_mode()/last_lfg_dungeon_id()` | `;run` sets `DungeonRunMode::Active` (bot drives the dungeon execution rules); `;run loop on` enables post-completion re-queue. The requeue rule fires when `dungeon_loop_mode` is on, a `last_lfg_dungeon_id` is known, the run mode is **off** (i.e. outside the instance), the bot is alive/out-of-combat/not-casting/not in an instance, throttled to 10 s, and **only for the group leader** — *"TC's `HandleLfgJoinOpcode` rejects LFG-join from non-leaders — group queues as a whole, only leader drives it. Skip the emit when grouped and non-leader so we don't spam an intent the server will reject (5 bots × every 10s = 30 rejected joins/min per 5-bot dungeon party)"*. Then `emit.lfg_queue(last_lfg_dungeon_id, role)` with the role from `ai.effective_role(s)` falling back to `s.my_role()` then DPS | **portable insight (high value for 52)** — the leader-only + 10 s throttle + role fallback is the exact shape of "bots run dungeons in a loop" |

### 5.4 Dungeon play: advancing, clearing, leaving

| area | pointer | what it does | verdict |
|---|---|---|---|
| Advice-driven generic play | `Bot/Dungeon/DungeonScript.h` + 156 `Scripts/*.cpp` | Generic logic: *"tank pulls IsDungeonBoss, DPS assists tank, healer keeps tank up, all interrupt + CC marked targets — clears 80 %+ of dungeons without any per-dungeon override."* Scripts are pure overrides | **portable insight** |
| Boss progression | `DungeonAdvice::{bosses, progression_waypoints, route_waypoints, tight_engage_below_z, use_go_entries, ignore_entries}`; consumer `State_Idle.cpp` dungeon stepper | Ordered `bosses` for "which boss is next"; `progression_waypoints` walked by tank-advance; `route_waypoints` are **non-boss-aligned stepping stones only for approaches farther than the 74-poly cap** (*"instead of string-pulling along a raw truncated path (which on the Deadmines foundry→harbor descent cuts across an off-mesh ledge and drops the tank)"*); `tight_engage_below_z` switches to a tight formation below a world Z (Deadmines harbour z<30) with a ≤18y healer gate, ≤25y member gate, 10y advance step and CC suppressed in favour of focus-killing | **portable insight** — the `tight_engage_below_z` idea is a neat, reusable knob for chokepoint wings |
| Completion | `Bot/BotSnapshotBuilder.cpp:3500-3541` | From the instance script's encounter list: `bosses_done_count` / `bosses_total_count` / `any_boss_in_special`. **5-man dungeons complete on FULL CLEAR** (owner directive: *"all bosses should be killed"*); the final-boss shortcut is kept only for **raids** (optional wing bosses). Event-summoned bosses (Skyriss, Baron Rivendare, Urok Doomhowl) have no static spawn and can never leave `NOT_STARTED` for a clientless squad, so a per-script `event_summoned_bosses()` list is subtracted: `full_clear = any_boss_known && (not_done <= phantom_k)`, `dungeon_complete = full_clear \|\| (is_raid_map && final_done)` | **portable insight (high value)** — the phantom-boss rule is precisely the "clientless bots can't trigger the summon event" problem our dungeon work will hit |
| Leaving / staying | `Bot/States/State_Idle.cpp:4734-4795` | On `dungeon_complete()`, not in combat, not casting, **and no human member inside the instance**: use a nearby teleport GO within 5y (`teleport_dest_map != here`); else walk to the 30y attract band; else `hearth()`; then `set_dungeon_run_mode(Off)`. If a human *is* in the instance the bots stay: *"While the human stays, bots stay: follow, fight, and keep advancing"* | **portable insight** |
| Re-entry after a crash | `CoreFlowRules.cpp:262` rule `idle:rejoin_group_instance` (priority 840) + `BotSnapshot.h:698 lfg.in_dungeon` | Finds a groupmate inside a dungeon/raid map who isn't a bot (preferring a human) and emits `TeleportToIntent` to them. The snapshot's `lfg.in_dungeon` is deliberately sourced from **`sLFGMgr` state, not the group flag**, because it *"SURVIVES a worldserver restart"* and is the *"restart-robust signal for re-arming dungeon-run mode on non-leader followers after a crash/reload"* | **portable insight** |
| Group-level duties in-dungeon | `Bot/Dungeon/PveGroupCoordinator.{h,cpp}`; `Bot/Dungeon/GroupWedgeWatchdog.{h,cpp}` | See §3 — interrupt rotation, soak/spread/healer duties, and the `stranded\|split\|cohered_idle\|false_combat` classifier | **portable insight** |
| Dungeon route data | `sql/playerbot_v2/auxiliary/0001_dungeon_route_waypoints.sql`, `0004_..._data.sql`, `0003_nav_links.sql`, `0005_nav_links_data.sql`; module `sql/shared/0001/0004`, `sql/world/0005`; `tools/gen_dungeon_routes.py` | `playerbot_dungeon_routes` keyed by `(map_id<<8)|difficulty`, injected by `DungeonScriptMgr::GetAdvice` for dungeons whose script left `route_waypoints` empty (*"the DB is the single route source"*), plus `playerbot_nav_links`. Both hot-reloadable via `.playerbot reloadroutes` | **portable insight** |

### 5.5 Direct answers to the LFG questions items 49/52 raise

* **Queueing** — yes, and the mechanism is `sLFGMgr->JoinLfg(player, roleBitmask, LfgDungeonSet{dungeonId})` called directly from `PlayerbotAPI::lfg_queue` (`PlayerbotAPI.cpp:5106`), reached through an `LfgQueueIntent`. The `PLAYER_ROLE_LEADER` bit **must** be set or the call silently rejects. Every silent rejection is caught by comparing `sLFGMgr->GetState` before/after.
* **The `SMSG_LFG_PROPOSAL` / `CMSG_LFG_PROPOSAL_RESPONSE` handshake** — **not emulated at all; absent from the tree.** There is no packet construction or parsing for LFG anywhere. The proposal is answered by calling `sLFGMgr->UpdateProposal(proposal_id, guid, accept)` with the bot's own `Player*`, and the pending proposal is *discovered* through a new read-only `LFGMgr::GetActiveProposalIdForPlayer`. The role check likewise goes through `sLFGMgr->UpdateRoleCheck(group, player, roles)` and a new `LFGMgr::IsRoleCheckPending`. `[INFERENCE]` **Conclusion for item 49/52: we do not need to fake client packets; we need (a) three small read-only accessors + a hook in `LFGMgr::AddProposal`, and (b) intent → `JoinLfg`/`UpdateRoleCheck`/`UpdateProposal` with the bot's session.** Inferred from the *absence* of any LFG packet code plus the working path that replaced it — strong, but not a live-verified claim about our tree.
* **Building a group with bots** — three layers, all present: `BotQueueFiller` (pick/queue/JIT-spawn by role, with inline respec), `BotGroupBuilder` (shared invite-then-lead two-phase group assembly with a deferred follow-up), and the JIT tag `jit_for_queue='LFG:<id>:<ROLE>'` so a bot created for the queue lands in the queue after the setup pipeline finishes.
* **Entering/clearing a dungeon** — entry is TC's own LFG teleport (nothing bot-specific beyond post-teleport snapping); clearing is `idle:dungeon_dispatch` → boss progression waypoints / boss-Cell scan, with full-clear completion (5-man) minus `event_summoned_bosses`; leaving is teleport-GO → walk → hearth, suppressed while a human is inside.
* **`LFG_TYPE_RANDOM` handling — absent.** Verified by grep over the whole patch and SQL: no `LFG_TYPE_RANDOM`, no random-dungeon selection, no `is_random`. Every LFG queue in Voidspark uses a **concrete `dungeon_id`**: either the id the player selected (`*newDungeons.begin()`) or the `last_lfg_dungeon_id` a bot previously ran. So the random-dungeon path — which typically goes through a different `LfgDungeonSet` / reward path — is untested and unaddressed here. This is a **documented absence, not a negative**: it means our item 49/52 will have to work that part out ourselves.

---

## 6. Answers to our other open roadmap items

`[INFERENCE]` The pointers below are read facts; the "reading" column compares them against our
framework and is a judgement.

| our item | Voidspark pointer | reading |
|---|---|---|
| **2** — rotation gating / procs (`self_aura_stacks` missing) | `Bot/BotSnapshotView.h:186 aura_stacks(spell_id, on)`; gates at `Apl_Mage_Frost.cpp:317` (5 Icicles), `Apl_Mage_Arcane.cpp:108` (4 Arcane Charges), `Apl_Shaman_Enhancement.cpp:111` (Maelstrom Weapon 5), `Apl_Warlock_Demonology.cpp:354` (2 Demonic Core); `Apl_Baseline_Common.h` `is_ready` comment (31 rules starved their fillers) | **The gap is closable and the shape is known: expose a stack-count predicate and gate the spender on it.** Their example specs are the same ones our roadmap names (Glacial Spike at 5 Icicles, Ice Lance-class procs). Their second finding — an always-unimplemented "knows but not ready" predicate starves the list — corroborates our placement finding. Version gap: nil (same spec generation). |
| **46** — `objective_no_credit`, credit aliases | `Bot/QuestReverseIndex.{h,cpp}`; `BotSnapshot.h:147 credit_alias_entries`, `Bot/BotSnapshotBuilder.cpp:4104`; `State_Idle.cpp:12480 talk_credit`, `:13700-13800` TALKTO/talk-credit execution (`idle:quest_talk:no_credit_option` when no plain-talk gossip option exists, then close gossip and blacklist); `ai.objective_blacklisted(quest, obj, now_ms)` | **Portable insight.** Three concrete mechanisms: (a) a **reverse index** objective/credit entity → quest (for MONSTER objectives the credit creature is often not the spawn the POI names), (b) an explicit **`talk_credit` flag** for "Speak with X" objectives whose target is friendly and credits via a gossip *script*, executed as an interact→gossip→select instead of a kill, and (c) **per-objective blacklisting** so a no-credit objective is skipped and retried later rather than looping. Version gap: nil. |
| **54** — item-sourced quests | `Bot/BotSnapshot.h:792 struct StartingItem{item_entry, quest_id}` in `QuestDiscoveryState::quest_starting_items`; populated in `Bot/BotSnapshotBuilder.cpp:2533-2581` via `tmpl->GetStartQuest()`; consumed by the quest-accept rules; `PlayerbotAPI.cpp:3983-4016` keeps quest-starting items in the bag (`tmpl->GetStartQuest() != 0`) | **Same solution as ours, confirmed.** They surface every bag item with `ItemTemplate::GetStartQuest()` into the snapshot as a first-class discovery row and let the normal accept path fire. Version gap: nil — `GetStartQuest()` exists in our tree too. |
| **5 residual** — travel / long paths | `Movement/PathGenerator.cpp` (+ the `RemoveNearCoincidentPathPoints` / collapsed-endpoint fix), `Travel/UnifiedTravelGraph.{h,cpp}`, `Travel/ElevatorIndex`, `Travel/AreaTriggerTel` nodes, `PlayerbotMovement::{SafeTeleport,NearestNavPoint,TryUnstickJump,ClassifyDestinationLiquid}`, `tools/gen_dungeon_routes.py`, `Pathfinding.{PreferRoads,SlopeCoefficient}` via `dtQueryFilterTC` | **Portable insight on every sub-problem.** The explicit warning not to raise `MAX_PATH_LENGTH` (256 froze the world thread) is as valuable as the fixes; the INCOMPLETE-with-net-progress acceptance and the DB nav-link hop cover the two classes of long-path wedge. Elevators and area-trigger teleports are travel modes our estimator does not model. |
| **ledger** (`characters.bot_problematic_quests`) | `sql/playerbot_v2/0014_stuck_objective.sql` `playerbot_v2_stuck_objective (quest_id, obj_id, category, hit_count, first_seen, last_seen, sample_map, sample_zone, sample_x, sample_y, sample_bot)`; writer `Diagnostics/WedgeWatchdog.cpp:468-572` (`INSERT … ON DUPLICATE KEY UPDATE hit_count = hit_count + VALUES(hit_count)`); `Diagnostics/WedgeWatchdog.h:216` | **Comparable design, one idea worth taking.** Their ledger is keyed `(quest_id, obj_id)` with a cumulative `hit_count`, first/last seen and a sample location+bot — same family as ours. The extra thing is that it is fed by a **self-remediating** watchdog: a wedged objective is *abandoned* under a 5-minute in-memory blacklist and **retried automatically when the blacklist expires**; the ledger records fleet-wide, across restarts, which content strands bots. Our item 46/ledger work currently records; theirs also acts. Their `category` is coarser than our defect taxonomy (`GoalUnreachable`/`CombatLoop` vs our `prereq_missing`/`objective_no_credit`/…), so ours is the better axis — keep it. |
| **51** — one DB2/WDC5 reader under `dev-tools/` | `tools/gen_dungeon_routes.py` + external `mmap_probe.exe` (batch, stdin/stdout, loads the mesh once) | Not DB2, but the same **"offline tool + report mode + write gate, zero world-thread risk"** discipline: `--report` writes nothing, `--dump` prints, only a fully validated route set is written. Worth mirroring for the item-51 reader. |

---

## 7. Top insights worth acting on (each tied to a roadmap item)

`[INFERENCE]` This section is judgement, not measurement: every pointer in each entry is a read fact,
but the ranking and the "worth acting on" framing are my assessment against our open items.

1. **Drop the sub-0.1y final path segment — this is our `_checkPathLengths() failed` flood.**
   `PathGenerator::BuildPointPath`/`ShortenPathUntilDist` + `RemoveNearCoincidentPathPoints()`
   (`Movement/PathGenerator.{cpp,h}`). Their comment names our exact symptom ("a flood of
   `_checkPathLengths() failed`", bots "wedged mid-chase and during boss approach on 12.0.7").
   → **roadmap item 5 residual / our live `_checkPathLengths() failed` log.**
2. **Accept a `PATHFIND_INCOMPLETE` path when it makes net progress; re-path from closer.**
   `State_Idle.cpp:~3940` (`allow_incomplete_progress`, ≥12y-closer gate) and
   `UnifiedTravelGraph.cpp:968` (`d_end + 10000 < d_start && d_end < d_start * 0.5`).
   → **item 5 residual — the actual "long bot path" mechanism, instead of raising the poly cap.**
3. **`self_aura_stacks` is the right abstraction for item 2.** `BotSnapshotView::aura_stacks(spell, on)`
   with the four concrete gates they shipped (Icicles 5, Arcane Charges 4, Maelstrom Weapon 5,
   Demonic Core 2). → **item 2.**
4. **LFG needs no packet emulation: drive `sLFGMgr` directly and verify the post-state.**
   `PlayerbotAPI::{lfg_queue,lfg_leave_queue,lfg_role_check,lfg_proposal_respond}` +
   `LFGMgr::{GetActiveProposalIdForPlayer,IsRoleCheckPending}` + the `OnLfgProposalReceived` hook in
   `LFGMgr::AddProposal` + the mandatory `PLAYER_ROLE_LEADER` bit + the
   "post-state not QUEUED ⇒ silently rejected" diagnostic. → **items 49/52.**
5. **A 30-second deficit top-up cron, counting bots already queued for *that* dungeon by role.**
   `PlayerbotV2::TopUpPendingLfg` with `needs_*_override`. → **items 49/52** (the difference between
   "the queue never fills" and "the queue always fills").
6. **Group assembly must be invite-then-lead, and only the leader queues.**
   `BotGroupBuilder::BuildGroup`/`DrainPending` + `idle:dungeon_loop_requeue`'s leader guard.
   → **item 52.**
7. **DB-authored nav links beat mmap regeneration for off-mesh gaps.**
   `playerbot_nav_links` + `DungeonNavLinkHop`/`DungeonHonorCross`, hot-reloadable, mmaps untouched.
   → **item 5 residual.**
8. **Never raise `MAX_PATH_LENGTH` without bounding build-phase probe cost.** Their 256-poly attempt
   froze the world thread (60 s `FreezeDetector`) because the snapshot build runs per-node path
   probes. → **item 5 / item 51** (a warning about the obvious-looking fix).
9. **5-man completion is full-clear minus event-summoned bosses.**
   `BotSnapshotBuilder.cpp:3520-3541` + `DungeonScript::event_summoned_bosses()`.
   → **items 49/52** ("clear a dungeon") — clientless bots can never fire a summon event.
10. **A read-only, diagnose-only group wedge watchdog that ships before the fix, and a ledger it feeds.**
    `GroupWedgeWatchdog` (`stranded|split|cohered_idle|false_combat`), `WedgeWatchdog` →
    `playerbot_v2_stuck_objective`, with auto-abandon + retry-on-expiry. → **item 46 / the ledger.**
11. **`aura_stacks` + `is_ready` semantics, and their starvation finding, corroborate our item-2
    placement conclusion.** A rule that is *reachable* but never *ready* starves the list identically
    to one placed too late. → **item 2.**

---

## 8. What is not there / checked and found absent

* **`LFG_TYPE_RANDOM` / random-dungeon queueing — absent.** No `LFG_TYPE_RANDOM`, no random pool
  selection, no `is_random` anywhere in `src/` or `sql/`. Only concrete `dungeon_id`s.
* **Packet-level LFG handshake — absent.** No `SMSG_LFG_PROPOSAL` / `CMSG_LFG_PROPOSAL_RESPONSE`
  construction or parsing; the only occurrence of `LFG_JOIN` in the bot code is a comment about
  `LFG_JOIN_CANT_USE_DUNGEONS`. They operate the manager directly.
* **No `PlayerbotV2.Lfg.*` configuration.** The shipped `conf/playerbot.conf.dist` has 42 keys, none
  for LFG; de-facto behaviour is fixed (fill-on-hook, specific dungeon, 30 s top-up). The
  `Playerbot.Lfg.AutoFillEnabled` / `.MaxBotsPerGroup` / `.QueueThrottleMs` keys in `v2/CONFIG.md`
  are design, not code.
* **No Zygor / RestedXP / guide-route questing.** Nothing guide-shaped in the tree; their questing is
  `ZonePicker` + `ZonesByLevel` + `QuestDoable` + `QuestReverseIndex` (level-bracket zone selection
  and doable-quest filtering). **Our guide replay has no counterpart here.**
* **The `v2/*.md` design's file names do not exist**: `Fleet/LfgMediator.cpp`,
  `Instance/DungeonRunner.cpp`, `Instance/RaidRunner.cpp`, `Group/GroupRoleResolver.cpp`,
  `Group/GroupTacticsPolicy.cpp`, `NeighborhoodPopulator` — zero occurrences in the patch. The docs
  are a "Pass A — medium fidelity" spec; only `Fleet/BotQueueFiller.cpp`,
  `Fleet/BotGroupBuilder.cpp` and `Bot/Dungeon/*` shipped.
* **The "12 named states" state machine is design-only.** Shipped states are `State_Idle`,
  `State_InCombat`, `State_InGroup`, `State_Dead` (+ `State_Stubs`), with the real dispatch being the
  prioritized rule registry described in §2.
* **Delves, M+ keystones, housing/neighbourhood, a web dashboard, mercenary-mode arena, LFR
  verification** — present in `v2/SYSTEM_FEATURES.md` as requirements; no shipped implementation in
  this clone. Battlegrounds, by contrast, **are** implemented (16 `Bot/Battleground/Scripts/*.cpp`
  + `BgTeamCoordinator`) — out of scope for this task but noted so the absence list is not misread.
* **The handcrafted road graph is shipped but disabled**: `docs/CHANGES-AND-LIMITS.md` — *"Handcrafted
  road graph disabled because the tested dataset produced no successful routes."* Treat it as a
  design + tooling reference, not a working feature.
* **No licence ambiguity, and no separate licence for the bot system.** The whole tree (Voidspark's
  own work, the ported `agatho/TrinityCore` `playerbot-v2` module, and the modified core files) is
  covered by the single GPLv2 `COPYING`; the new core files carry the TrinityCore GPL header. There
  is therefore **no "read-for-insight only" restriction** — but nothing was copied.
* **No live evidence of our exact LFG blocker.** `[INFERENCE]` Their code contains live-tuned fixes
  and observed symptoms for the *silent-gate* and *queue-drift* classes, but nothing about a
  `LFG_TYPE_RANDOM` path, and the assessment explicitly lists *"LFG, battleground, auction, mail, guild, and
  high-population concurrency require live runtime testing"* — so treat the LFG code as a strong
  blueprint with unverified edges, not as a proven drop-in.

---

## 9. Reproducing this reading

```bash
git -C Voidspark log --oneline -1                       # cb13b0d Release 12.1 startup crash fix pack 1.0.2
grep -a "^diff --git" Voidspark/patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch   # 572 files
```

The patch's added-file bodies were extracted to a scratch directory with a ~25-line Python splitter
(on `diff --git` / `+++` / `@@` / leading `+`) so real `grep`/`read` could run against the module
source; modified-file hunks are partial by construction, so all pointers above name the *file* and
the *function*, and where a line number is given it is the number in the extracted added-lines view
of that file — treat it as a locator, not a stable address. The extracted tree and the clone are the
only artefacts; `trinitycore/`, `third-party-cores/stefalwow/`, `tools/`, `dev-tools/` and all SQL are
untouched.

## 10. Resurrection — roadmap item 247 (read 2026-09-30)

The 12.1 patch answers *"how does a bot accept a resurrection at all"* in one place, and it is the
shape item 247 arrived at independently. From
`0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch` (~line 273736):

```cpp
Result API::accept_rez()
{
    if (!p_) return Result::Other;
    if (p_->IsAlive()) return Result::Ok;            // already alive
    if (!p_->IsResurrectRequested()) return Result::Locked;
    p_->ResurrectUsingRequestData();
    return Result::Ok;
}
```

`Result::Locked` is the "the world is not ready for this step, retry later" signal its state machine
polls on, so the accept is an *action*, not an event. The dead-state machine also carries the request
in its snapshot — `snap->death.has_resurrect_request = p->IsResurrectRequested();` (same patch,
~line 141049) — which is what lets it hold release while a healer could still raise the bot.

Two facts worth carrying into our tree:

* `Player::ResurrectUsingRequestData()` is a public core entry point (the same call
  `Player.cpp:1577`'s delayed-operation path makes), so a bot completes its own request with **no
  packet** and without re-entering the spell path. The whole mechanism is four lines.
* This patch does **not** fabricate a `CMSG_RESURRECT_RESPONSE`; it calls the player method directly.
  The sibling mine does the opposite and drives `WorldSession::HandleResurrectResponseOpcode` with a
  synthesized packet (`playerbots-findings.md`) — both work, and the difference is only whether the
  core handler's own guards are re-run. [INFERENCE] For us the direct call plus an explicit mirror of
  those guards is the smaller change: our bots have a socket-less session, and
  `BotMgr::AcknowledgeTeleport` is already the precedent for a member of the "the client never says X"
  family.

Also searched for and **absent** here: any per-encounter battle-res allowance, and any
`SPELL_EFFECT_RESURRECT`-scanning corpse selector — the rezzer side in this patch is the same
`accept_rez`-style API surface, not a policy.
