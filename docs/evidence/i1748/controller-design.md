# Per-instance dungeon/raid controller: design

Status: design for review. Code is cited at the `bots` branch tip as read for this design
(`trinitycore/src/server/game/...`); line numbers drift, the function names do not.
Paths below are relative to `trinitycore/src/server/game/` unless they start with a repository directory.

Terms used here:

- **controller**: the proposed per-instance object (`BotInstanceController`).
- **board**: the controller's in-memory order board (one per instance).
- **executor**: the per-bot side that carries orders out (`BotAI`, `BotRotationMgr`, the DSL).
- **movement owner**: the one named layer allowed to install a movement generator on a bot at a time.

---

## 1. Inventory: group-level coordination today

### 1.1 Threads

| caller | thread | evidence |
|---|---|---|
| `BotAI::UpdateAI` (every bot, every tick) | the bot's map worker: `Map::Update` → `Player::Update` → `Unit::AIUpdateTick` | `Maps/Map.cpp:721`, `Entities/Unit/Unit.cpp:10670` |
| `InstanceMap::Update` (instance script, scenario, timeline) | the same map worker, after `Map::Update` | `Maps/Map.cpp:3095-3121` |
| `BotDungeonMgr::Update` (run closing), `BotGroupStuckMgr::Update`, `BotLfgMgr::WorldTick` | world thread, from `BotMgr::Update` | `Bots/BotMgr.cpp:500-525` |
| `BotTimeline::Sweep` (fight summaries) | world thread, once a second | `Bots/BotTimeline.h` (`Sweep`), `Bots/BotTimeline.cpp:541` |
| spell effects and aura hooks (`Spell::EffectInterruptCast`, `Unit::_ApplyAura`, `Unit::_UnapplyAura`) | the map worker of the caster/target | `Spells/SpellEffects.cpp:3060`, `Entities/Unit/Unit.cpp:3794,3854` |

Every bot of one instance, the instance's creatures and its `InstanceScript` update on that instance
map's worker. The existing group state is nevertheless held in process-wide singletons behind mutexes,
because bots on *different* maps update concurrently and share the singleton:
`BotDungeonMgr::_runMutex` (`Bots/BotDungeonMgr.h:1783-1792`), `BotRotationMgr::_interruptMutex`
(`Bots/BotRotationMgr.h:879-883`), `BotTimeline::_lock` (`Bots/BotTimeline.h`, `_lock`),
`BotEncounter`'s `TacticMutex` (`Bots/BotEncounter.cpp:1109`) and `HazardSidesLock`
(`Bots/BotEncounter.cpp:582`).

### 1.2 Run state: `BotDungeonMgr`'s `Run`

| what | where | owns | reads / writes | threads |
|---|---|---|---|---|
| `Run` struct | `Bots/BotDungeonMgr.h:496-1040` | per group: map/instance id, tank, pack, the book of creatures (`Book`, `BookCounted`, `Lootable`), pulls/kills/deaths, hold spot (`HoldX/Y/Z`, `HoldTarget`), sight pull (`Sight*`), gather clocks (`WalkGather`, `PullGather`, `LinkGather`), healer hold, conjure, human leash, entry quests, wipe/recovery, shelter, guide cursor (`Guide`, `GuideOrder`, gate spawns), ending | written by any member's tick through `UpdateBot` | every map worker, under `_runMutex` |
| `_runs`, `_botRun` | `Bots/BotDungeonMgr.h:1789-1792` | group guid → `Run`, bot → group | | `_runMutex` |
| `UpdateBot` | `Bots/BotDungeonMgr.cpp:1601` | the per-bot entry: `UpdateTankless`, `UpdateCross`, `UpdateStallProbe`, `UpdateWipe`, `UpdateCompletion`, `UpdatePack`, `UpdateEnding`, `UpdateShelter`, `UpdateEntryQuests`, `UpdateConjure`, `UpdatePuller` (in that order, each may consume the tick) | | map worker |
| `EnsureRun` | `Bots/BotDungeonMgr.cpp:1583` | creates the `Run` on the first member's tick | | |
| `LeaveRun` / `EndRun` | `Bots/BotDungeonMgr.cpp:10712`, `:10786` | membership end, summary row | | map worker and world thread (`Update`) |
| `Update` | `Bots/BotDungeonMgr.cpp:10839` | closes runs whose party is gone | | world thread |

### 1.3 Pulls, pull holds, ready and healer holds

| what | where | owns |
|---|---|---|
| `UpdatePuller` | `Bots/BotDungeonMgr.cpp:4044` | the tank's march and pull: `PickNextPack`, `PatrolGate`, guide steps (`WalkToGuideStep`, `GateEval`/`GateAct`), `PartyHoldHolds`, `OpenOn` |
| `PartyHoldHolds` | `Bots/BotDungeonMgr.cpp:9404` | the ready check before a walk or pull: gather, conjure, healer, human leash |
| `GatherHold` | `Bots/BotDungeonMgr.cpp:9551` | the gather clocks |
| `HealerReadyHolds` | `Bots/BotDungeonMgr.cpp:2076` | healer mana floor hold (`HealerManaFloor`) |
| `HoldHumanLeash` / `LeaveOnHumanLeash` | `Bots/BotDungeonMgr.cpp:10288`, `:10408` | holds for a human member who is far behind; `LeashChat` (`:10455`) says so in chat |
| `OpenAllowed` | `Bots/BotDungeonMgr.cpp:8593` | only the tank opens; read by `BotAI::EngageTarget` (`Bots/BotAI.cpp:5358`) and the pet gate (`Bots/BotAI.cpp:886`) |
| `MemberMoveAllowed` | `Bots/BotDungeonMgr.cpp:8246` | a member's walk that would aggro an un-engaged pack is refused; read by the rotation's gap-closer gate (`Bots/BotRotationMgrTick.cpp:4754`) |
| `TankHoldsSpot` / `TankHoldsSpotLocked` | `Bots/BotDungeonMgr.cpp:8639`, `:8657` | the tank fights at the hold spot instead of chasing |
| `OpenOn` | `Bots/BotDungeonMgr.cpp:10645` | `Attack` + `MoveChase` for the puller (stands down with `movementOverridden`, `:10671`) |
| `AnnounceGuideStep` / `GuideChat` | `Bots/BotDungeonMgr.cpp:7680`, `:7661` | the guide's party/raid chat lines (a voice per role) |

### 1.4 Encounter rules: `BotEncounter` and the `BotAI` layers that apply them

`BotEncounter` (`Bots/BotEncounter.h`) holds the compiled policies (`Policies`, `LoadPolicies`,
`Bots/BotEncounter.cpp:106,112`) and stateless queries over the engaged boss (`ActivePolicy` `:386`,
`EngagedBosses` `:374`, `ActiveNoGo` `:440`, `ActiveArena` `:776`, `DetourFor` `:818`,
`RaidCooldownWindow` `:511`, `DispelHeld` `:525`). Its mutable shared state:

| state | where | written by |
|---|---|---|
| tactic claims, tactic targets, last cast per verb, kit log | `TacticClaims`/`TacticTargets`/`TacticLastCast`/`TacticKitLogged` behind `TacticMutex`, `Bots/BotEncounter.cpp:1109-1135`; `ClaimTactic` `:1273`, `TacticGapHeld` `:1284`, `TacticTargetOf` `:1303`, `SetTacticTarget` `:1316` | `BotRotationMgr::RunEncounterTactics` (`Bots/BotRotationMgrTick.cpp:6588`) |
| hazard detour sides | `HazardSides` behind `HazardSidesLock`, `Bots/BotEncounter.cpp:582-583` | `HazardDetour` (`:603`) |
| carried-aura burst spots | `NoteCarriedEnd`, `Bots/BotEncounter.cpp:936`, called from `Unit::_UnapplyAura` (`Entities/Unit/Unit.cpp:3873`) | core aura removal |

The policies are applied per bot inside `BotAI`, each bot deciding alone from the same policy:

| rule | where (per-bot) | decides | moves the bot |
|---|---|---|---|
| priority adds, marks | `UpdateEncounterMarks` `Bots/BotAI.cpp:12049`; `EncounterShieldedTankPick` `:12193`; `PickMarkedTarget` `:3618` | the marking tank puts Skull/Cross | no |
| spread adds | `EncounterSpreadPick` `:12236` | each damage dealer's walking add | via the assist chase |
| tank swap | `UpdateEncounterTankSwap` `:12504` | which tank taunts and when (`OtherTankCanTaunt` `:12645`, `WalkOutLandedOnTank` `:12626`) | `EncounterMoveTo` |
| intercept | `UpdateEncounterIntercept` `:12673` | nearest non-tank, non-healer per fragment | `MovePoint` |
| arena | `UpdateEncounterArena` `:12759` | walk back onto the floor | `EncounterMoveTo` |
| soak | `UpdateEncounterSoak` `:12785` | the `Soakers` nearest | `MovePoint` |
| walk out | `UpdateEncounterWalkOut` `:13087` | the cast's target walks `Yards` out; short step when no other tank can taunt (`:13176`) | `EncounterMoveTo` (`:13000`) |
| stand | `UpdateEncounterTankStand` `:13334`, `UpdateEncounterMeleeRim` `:13419`, `UpdateEncounterRoleStand` `:13565` | stand spots per role | `EncounterMoveTo` / `MoveIdle` |
| carried aura | `UpdateCarriedAreaAvoidance` `:9375` (from `UpdateCombatHazardAvoidance` `:8501`), `DispelHeld` | where the bearer drops it, when a dispel waits | `BotSteer::MoveTo` |
| tactics (slow/root/stun/knockback/grip) | `BotRotationMgr::RunEncounterTactics` `Bots/BotRotationMgrTick.cpp:6588`, called at `:6538` before the spec rotation | first ready ability per verb, claim per target (`ClaimTactic`) | no |
| raid cooldown window | gate `raid_cooldown_window` → `BotEncounter::RaidCooldownWindow` (`Bots/BotRotationMgr.cpp:2483-2484`) | the healers' rows decide | no |

### 1.5 Timeline claims and kick assignment

| what | where | owns | lock |
|---|---|---|---|
| the party's enemy ability list | `BotTimeline::Fresh`/`Publish` `Bots/BotTimeline.cpp:80,127`; built by `AcquireTimeline` → `BuildTimeline` `Bots/BotRotationMgrTick.cpp:2093,1505` by the first reader of a refresh period | per (group, map) | `BotTimeline::_lock` |
| external claims | `BotTimeline::ExternalClaim`, `TakeExternal` `:394`, `ClaimsFor` `:384`; taken by `OnTimelineExternalCast` / `OnTimelineDefensiveCast` `Bots/BotRotationMgrTick.cpp:5642,5700` from the cast site `:5140-5147` | one protection per predicted hit | `_lock` |
| group cooldown claims | `GroupClaim`, `TakeGroup` `:406`, `GroupClaimed` `:417`, `NoteGroupDeadly` `:426`; taken by `OnTimelineGroupCooldownCast` `Bots/BotRotationMgrTick.cpp:5747`; healers-first rule in `GroupCooldownBlocked` `:5622` | one group cooldown per window | `_lock` |
| survival view | `TimelineViewOf` `Bots/BotRotationMgrTick.cpp:5510` (a cast with an open kick assignment counts 0) → `BotTimeline::Evaluate` `Bots/BotTimeline.cpp:271` | | |
| kick assignment | `UpdateKickAssignments` `Bots/BotRotationMgrTick.cpp:5835` (party pass once per list `:5980-5990`, ranked kickers `:5996-6014`, ranked casts `:6017-6040`, assignment `:6228-6247`, `kick_assign` event `:6243`); per-bot part: step-in walk `:5853-5887`, engage `:5890-5910`, outcome `:5912-5937`, way back `:5940-5970` | `_interruptClaims` (by victim), `_stepIn`, `_kickEngageMs`, `_kickPassBuilt`, `_interruptRank` (`Bots/BotRotationMgr.h:1256-1287`) | `_interruptMutex` |
| the rotation's kick | `IsCastingInterruptible` → `KickAssignVerdict` (`Bots/BotRotationMgr.cpp:256`, `Bots/BotRotationMgrTick.cpp:5809`); `ClaimInterruptCast` `Bots/BotRotationMgr.cpp:3496` at the cast site `Bots/BotRotationMgrTick.cpp:5043-5045`; `MarkInterruptClaimKicked` `Bots/BotRotationMgr.cpp:3524`; `ReleaseInterruptClaim` `:3621`; `RefreshInterruptRanks` `:3673` | | `_interruptMutex` |

There is no `assigned_kick` DSL gate today: the assignment reaches the rotation only as a veto inside
`kick_target` (`G_KickTarget`, `Bots/BotRotationMgr.cpp:2204`) through `KickAssignVerdict` (2 = another
bot's cast). `AssignedKickCaster` (`Bots/BotRotationMgrTick.cpp:5792`) is read by the step-in and the
`kick` event only.

### 1.6 The DSL gates that read group state

| gate | table entry | evaluation | reads |
|---|---|---|---|
| `external_claimed`, `target_external_claimed` | `Bots/BotRotationMgr.cpp:732,739` | `:2462-2467` → `TimelineGate` `:1814` | `BotTimeline::ClaimsFor` |
| `group_cooldown_claimed` | `:733` | `:2468-2469` → `GroupCooldownBlocked` | `BotTimeline::GroupClaimed`, `NoteGroupDeadly` |
| `raid_cooldown_window` | `:736` | `:2483-2484` | `BotEncounter::RaidCooldownWindow` (engaged boss's last cast time) |
| `self_deadly`, `target_deadly`, `deadly_count` … | `:728-738` | `:2420-2480` | `TimelineViewOf` |
| `tactic_target`, `walking_add_grip_target` | `:583-585` | `:2691-2692` | `BotEncounter::TacticTargetOf`, `WalkingAddGripTarget` |
| `kick_target` | `:588` | `:2204` | `KickAssignVerdict` |

### 1.7 Hazard avoidance

`BotAI::UpdateCombatHazardAvoidance` (`Bots/BotAI.cpp:8331`) is per bot: shared hazards are collected
by `BotHazard::CollectShared` (`Bots/BotHazardMgr.h`), the escape spot is the bot's own; carried areas
(`:9375`) and charge blocks (`UpdateChargeBlock` `:9156`, called at `:8528`) live inside it. It sets
`_hazardAvoidActive`, which the dungeon manager reads as `movementOverridden` (`Bots/BotAI.cpp:1039`) and
the rotation reads through `IsHazardEscaping` (`Bots/BotAI.h:574`, `Bots/BotRotationMgrTick.cpp:4813`,
gate at `Bots/BotRotationMgr.cpp:1965`). Liquid and breath (`UpdateLiquidHazard` `:8028`,
`UpdateBreath` `:8189`) run earlier in `UpdateAI` and consume the tick. Hazards stay per bot in this
design; only their ownership of movement is named (2.7).

### 1.8 Movement: every caller that moves a bot during a run

The order of one in-instance tick (`BotAI::UpdateAI`, `Bots/BotAI.cpp:655-1078`):

1. `UpdateFaceHold` (`:666` → `:11104`): may `RestoreFaceHoldChase` (`:11075`, `:11224` → `MoveChase` `:11100`), or `Clear`/`StopMoving` (`BeginFaceHoldStrafe` `:10929`, `IssueFaceHoldStrafe` `:10688`).
2. `UpdateLiquidHazard` (`:933` → `BotSteer::MoveTo`), `UpdateBreath` (`:938`): consume the tick.
3. `UpdateSpacing` (`:944` → `:2912`): the caster retreat `MoveChase` (`:2975`) is skipped in a dungeon group (`:2957`); the de-stack step `BotSteer::MoveTo` (`:3119`).
4. `UpdateInstanceParty` (`:1031` → `:3239`), in this order, each one may `return`:
   `UpdateEncounterSoak` (`MovePoint`) → `UpdateEncounterIntercept` (`MovePoint`) → `UpdateEncounterArena` (`EncounterMoveTo`) →
   `UpdateEncounterWalkOut` (`EncounterMoveTo`) → `UpdateCombatHazardAvoidance` (`BotSteer::MoveTo`, carried, charge block) →
   wipe stop (`StopFollow`) → nav-link crossing (dungeon manager owns) → conjure (dungeon manager owns) →
   `UpdateEncounterTankSwap` (`EncounterMoveTo`) → `UpdatePartyAssist` → `AssistEngageTarget` → `UpdateCombatPosture`
   (`:7328`: `MoveChase` `:7501,7504,7584`, `MovePoint` `:7362`, `BotSteer::MoveTo` `:7493`, `TankStepBack` `:7661`,
   `MeleeGateHolds`/`MeleeGatePick` `:7006,7165`, `UpdateEncounterTankStand`/`MeleeRim` `:7399,7402`,
   `UpdateInterferenceClose` `:5604` (`MoveChase` `:5642`), `UpdateStandSpot` `:5969` (incl. `UpdateEncounterRoleStand` `:5993`),
   `UpdateHealerSpot` `:5834`, `TakeBandLineOfSight` `:5486`) → shelter → `TryNavLinkCross`/`TryNavLinkApproach` →
   `FollowPartyAnchor` (`StartFollow` → `MoveFollow`, `PickFollowStop`, `WalkToStop`, `UpdateStopFollow`, `StopUnstick`).
5. `BotDungeonMgr::UpdateBot(me, diff, _hazardAvoidActive || _encounterWalkOut)` (`:1039`): `UpdateCross` (`MovePoint`/`MoveTo`),
   `WipeRegroup` (`MoveTo`), `UpdateShelter`, `UpdateEntryQuests`, `UpdateConjure` (`MovePoint`), `UpdatePuller` →
   `WalkToGuideStep`/`AdvanceRoute`/`GateAct` (`MoveTo`), `HoldAnchor` (`MoveIdle`), `TankHoldsSpotLocked`/`TankSightPull`
   (`MovePoint`/`MoveIdle`), `OpenOn` (`MoveChase` `:10693`). `OpenOn` and the march honour `movementOverridden`.
6. `BotRotationMgr::UpdateBot` (`:1047` → `Bots/BotRotationMgrTick.cpp:6298`):
   - `UpdateKickAssignments` (`:6331`): kick step-in `EngageTarget(bot, caster)` (`:5884`), kick engage (`:5907`), way back `EngageTarget(bot, previous)` (`:5965`);
   - the no-victim engage `EngageTarget(bot, victim)` (`:6509`);
   - `RunEncounterTactics` (`:6538`) then the spec program `RunDslRotation` (`:4458`), whose `start_attack` action calls `EngageTarget` (`:4573`) on every evaluation it is reached;
   - a gap closer (charge/leap): the core moves the bot; refused while walking out (`:4760-4763`) and when it lands in the no-go disk (`:4765-4780`).
7. `CombatFacingTail` → `UpdateCombatFacing` (`:11495`): `RelaunchSplineWithFacing` (`:11892`) re-launches the current spline with a facing; it keeps the destination.

`BotAI::EngageTarget` (`:5358`) checks only the vehicle seat, a flight leg and `OpenAllowed`, then
`Attack` + `ChaseForEngage` (`:5229`), which calls `MoveChase` unless a facing hold is active. It does
not check `_encounterWalkOut`, `_hazardAvoidActive` or any other owner.

**The chase that replaces the encounter walk-out.** On a walk-out tick `UpdateInstanceParty` returns after
`EncounterMoveTo`, and the dungeon manager stands down; three later callers still install a chase in the
same tick with no walk-out check:

1. the spec program's `start_attack` (`Bots/BotRotationMgrTick.cpp:4557-4573`): every native tank rotation ends in
   `when in_combat -> start_attack victim else current_target` (`bot_rotations_dsl/native/73_protection.dsl:76`,
   `66_protection.dsl:68`, `104_guardian.dsl:68`, `268_brewmaster.dsl:62`, `250_blood.dsl:74`, `581_vengeance.dsl:72`), and
   every voidspark rotation has the same rule with a longer chain. When no earlier rule casts (global cooldown,
   no resource), the walk reaches it and `EngageTarget` → `MoveChase(victim)` replaces the walk-out's `MovePoint`.
   The walk-out's target is usually the tank the boss is on, which is the case this rule reaches most;
2. the kick step-in and kick engage (`:5884`, `:5907`) for a bot holding a kick assignment;
3. `RestoreFaceHoldChase` (`Bots/BotAI.cpp:11100`) at the start of the next tick, when a facing cast ends.

`EncounterMoveTo` already re-issues its move when "another layer replaced" it (`Bots/BotAI.cpp:13009`) and
logs `prev_active_type` / `prev_ours` on `Combat.encounter.move` (`:13045-13047`), so a replacement shows as
`prev_ours=false prev_active_type=6` (chase); the event does not name the caller. The candidate list is
proposed: it is the code reading, not a measured cause. Step 1's movement owner names the caller of
every replaced move (2.7), which settles it on the next staged pull.

---

## 2. Target architecture

### 2.1 The controller and its lifetime

`BotInstanceController` (new files `Bots/BotInstanceController.{h,cpp}`), one per `InstanceMap` that holds
a bot group.

- **Created** on the first tick of a bot of a driven run on that instance (`BotDungeonMgr::EnsureRun`'s
  place today), looked up by instance id in a registry owned by `BotMgr`. Creation at `InstanceMap`
  construction would build controllers for every human-only instance.
- **Ticked** from the instance map's update (2.8).
- **Destroyed** in `InstanceMap::~InstanceMap` (`Maps/Map.cpp:2981`) or when the run ends and no bot is left
  on the map (`LeaveRun`/`EndRun` today). A group that leaves and re-enters the same instance finds its
  controller again; a new instance id is a new controller.

State it owns (moved, not copied):

| part | from |
|---|---|
| `Run` per group on the instance (an instance normally has one) | `BotDungeonMgr::_runs` |
| the active encounter: policy, engaged bosses, tactic claims, tactic targets, carried burst spots, hazard sides | `BotEncounter`'s static maps |
| the party's timeline list and its claims (external, group cooldown) | `BotTimeline::_fights`, `_externalClaims`, `_groupClaims`, `_groupDeadlySince` for this instance's map key |
| kick ranks and assignments, step-in state | `BotRotationMgr::_interruptRank`, `_interruptClaims`, `_stepIn`, `_kickEngageMs`, `_kickPassBuilt` for members on this instance |
| the board (2.3) and its event log cursor | new |
| the leader (2.5) and the chat throttle | new (`GuideChat`'s speaker choice today) |
| per-bot movement owner (2.7) | new |

`BotEncounter`'s compiled policies, `BotTimeline`'s config and `BotDungeonMgr`'s loaded tables (nav links,
gates, entry quests, event-summoned bosses) stay process-wide and read-only.

### 2.2 The per-tick loop

```
tick(now):
  snap   = Snapshot::Take(map, groups)          // read only: units, casts, auras, positions, cooldown readiness, board acks
  events = inbox.Drain()                         // cast/interrupt/aura/chat events since last tick, in arrival order
  board.Apply(events, now)                       // acks and outcomes move order states (2.4)
  plan   = Planner::Plan(snap, board.View(), policy, now)   // pure
  board.Commit(plan.orders, now)                 // new, kept, cancelled orders; reassignment
  chat.Post(plan.notes, now)                     // throttled view (2.5)
  log(snap digest, events, plan)                 // Group.controller.* events, replayable
```

- **Snapshot** is a plain value: per member (guid, bot or human, role, position, alive, stunned/rooted, casting,
  ready interrupt spell and its range, ready taunt, ready externals), per enemy (guid, entry, position, current
  cast id/spell/remaining, interruptible), the timeline list (`BotTimeline::List`, already immutable), the
  active policy pointer and the engaged bosses.
- **Planner** is `Plan Planner::Plan(Snapshot const&, BoardView const&, Policy const*, uint32 now)` with no
  access to `ObjectAccessor`, the map or any singleton, so a unit test feeds it fixtures, and a replay feeds
  it the snapshots and events read back from the event log.
- The timeline list is still built by `BuildTimeline`; the controller becomes its only builder (one build per
  refresh period, no first-reader race).

### 2.3 Orders and the board

One board per instance, in memory, written only on the instance map's worker.

```
struct Order {
  uint64      Id;
  ObjectGuid  Bot;               // the executor (a bot; a human only on an observed record)
  OrderKind   Kind;              // Kick, Taunt, External, GroupCooldown, Tactic, Move, Soak, WalkOut, Stand, Dispel
  ObjectGuid  Target;            // the caster to kick, the boss to taunt, the member to protect, the add to stun
  uint32      Spell;             // the spell the bot is to use (0 = any of its kind, the executor picks)
  ObjectGuid  CastId;            // Kick: the enemy cast instance (Spell::m_castId); 0 otherwise
  uint32      DriverSpell;       // External/GroupCooldown: the predicted hit or window it answers
  Position    Spot;              // Move/Soak/WalkOut/Stand
  uint32      IssuedMs, DeadlineMs;   // fire by DeadlineMs (Kick: the cast's end minus a margin)
  uint32      ExpireMs;          // the record's end (Move: arrival or the mechanic's end)
  uint8       Priority;          // the kick danger rank (1 deadly .. 5), or the policy's rule rank
  MoveOwner   Movement;          // the owner this order grants (None for Kick from range, Taunt, External)
  OrderState  State;             // 2.4
  AckReason   Reason;            // refused: Cooldown, Range, Stunned, Dead, Resource, Busy, Unknown
  uint64      Replaces;          // the order a reassignment replaces
  uint8       Attempt;           // reassignments of the same need
};
```

The existing records become board records: `InterruptClaim` (assigned) → `Kick`; the rotation's own
unassigned claim (`ClaimInterruptCast` with `Assigned=false`) → a `Kick` order issued by the executor with
`State=Fired` (a bot that kicked on its own is recorded, not ordered); `ExternalClaim` → `External`;
`GroupClaim` → `GroupCooldown`; `ClaimTactic` → `Tactic`.

### 2.4 Acknowledgement and outcome

States: `Issued → Accepted | Refused → Fired → Landed | Missed | Expired`, plus `Cancelled` (the planner
dropped the need: the cast ended, the add died).

- **Acknowledgement.** On its next tick the executor reads its open orders and writes `Accepted` or
  `Refused{reason}` into the record. The check is the one the executor would make to carry the order out:
  `ReadyKickSpell` (cooldown), `EvaluateKicker` (range, step-in), unit state (stunned, silenced, pacified,
  dead), power. Timeout: an order still `Issued` after 2 bot ticks (about 400 ms at the default tick) counts as
  `Refused{Unknown}`.
- **Firing.** The executor marks `Fired` when the core accepted the cast (`SPELL_CAST_OK` at the cast site,
  where `MarkInterruptClaimKicked` is called today) or the move was installed.
- **Outcome** comes from game events, never from the executor's word:

| order kind | fired | landed / missed |
|---|---|---|
| Kick | `Combat.rotation.interrupt what=kick` (`Bots/BotRotationMgrTick.cpp:5180`) | `Spell::EffectInterruptCast` result (`Spells/SpellEffects.cpp:3060-3121`, `interrupt_outcome` `:3119`: `interrupted` / `not-interruptible` / `not-casting`); a cast that ended without it is `Missed`; the existing `kick_result` (`Bots/BotRotationMgrTick.cpp:5934`) is retired into this |
| Taunt | `cast_verified` (`Bots/BotRotationMgrTick.cpp:4300-4346`) | the boss's victim is the taunter on the next snapshot (`ThreatVictimOf`) |
| External, defensive, group cooldown | `cast_verified` | the aura applied on the target (`Unit::_ApplyAura`, `Entities/Unit/Unit.cpp:3794`: a new bot hook beside `NoteCarriedEnd` `:3873`) |
| Tactic (slow, root, stun, knockback, grip) | `cast_verified` | the mechanic aura on the target (`_ApplyAura`), or the knockback/grip movement (`BotAI::NoteKnockback` `Bots/BotAI.cpp:11383` for bots; position change for a creature); immune → `Missed` (`BotAI::NoteDamageAvoided` `Spells/Spell.cpp:2836`) |
| Move, WalkOut, Soak, Stand | generator installed under the order's owner | arrival within the order's radius before `DeadlineMs` (snapshot); `Combat.encounter.walk_out_landed` (`Bots/BotAI.cpp:13162`) for a walk-out |
| Dispel | `cast_verified` | the aura's removal (`Unit::_UnapplyAura` `Entities/Unit/Unit.cpp:3854`) |

- **Reassignment** on `Refused`, `Missed` or `Expired` while the need still holds: the planner picks the next
  candidate (the next kicker in rank for a kick), issues a new order with `Replaces` set and
  `Attempt+1`. A `Missed` kick whose cast still runs keeps the existing `BOT_INTERRUPT_CLAIM_MISS_GRACE_MS`
  (150 ms, `Bots/BotRotationMgrInternal.h:68`) before the backup is ordered.
- **Events into the controller.** The hooks above run on the instance's worker (caster and target are on that
  map); they push into the controller's inbox without a lock.

### 2.5 The leader and the chat view

- **Leader.** At the run's start the controller picks a bot tank, else a bot healer (lowest guid among equals);
  a new leader is picked when the leader dies or leaves. It speaks through `GuideChat`'s broadcast path
  (`Bots/BotDungeonMgr.cpp:7661`: one `WorldPackets::Chat::Chat` as `CHAT_MSG_PARTY` or `CHAT_MSG_RAID`,
  `group->BroadcastPacket`).
- **What it posts.** Orders a person can act on and the notes that explain a change:
  - `Kick: Vorgufen → Soul Transfer (2nd)` (who, the cast, the order of the kick in the rotation of kickers);
  - `Kick: Vorgufen refused (cooldown) → Raereil`;
  - `Taunt: Hornarbris on Nek'zali at 3 stacks`;
  - `Walk out: Vorgufen (Possession Barrage)`;
  - `Soak: Raereil, Kriadrar → Hungering Pyre`;
  - `CD: Baehelk Tranquility 85s` (raid cooldown on the next damage window).
  Bot-only bookkeeping (accepted acks, landed kicks) is not posted.
- **Message size.** The client's chat line is 255 bytes; the server refuses longer addon text at
  `Handlers/ChatHandler.cpp:540`. The view keeps one line ≤ 255 bytes, groups same-kind orders into one line
  (`Kick: A → X (1st), B → X (2nd), C → Y`) and drops the lowest-priority items when a line would overflow; the
  full order is in the event log.
- **Throttle.** `GuideChat` builds its packet itself, so the core's `ChatFlood.MessageCount` /
  `ChatFlood.MessageDelay` (`worldserver/worldserver.conf.dist:2172-2183`) never mutes the leader; the controller
  throttles itself: at most one line per kind per 2 s and 3 lines per 2 s overall, a repeated identical line
  suppressed for 10 s, refusal and reassignment notes merged into the next line of their kind. The limits are
  `Bot.Controller.Chat.*` keys. The chat view is off by default for an all-bot group (no reader), on when a human
  is a member.
- **Output only.** The chat view informs human players of what the controller is doing. It never orders a bot
  (orders go through the board) and never reads a human's reply: no chat line is parsed into the board.

### 2.6 The executor-side interface

DSL gates (new rows in `Bots/BotRotationMgr.cpp`'s gate table, evaluated against the bot's open orders):

| gate | value |
|---|---|
| `assigned_kick` | 1 while the bot holds an accepted, unfired `Kick` order; the target kind `assigned_kick_target` is the caster |
| `assigned_taunt`, `assigned_taunt_target` | the same for `Taunt` |
| `assigned_external`, `assigned_external_target`, `assigned_external_spell` | the member and the spell to use |
| `assigned_tactic`, `tactic_target` (exists) | the `Tactic` order; `RunEncounterTactics` reads it instead of `TacticTargetFor` |
| `external_claimed`, `group_cooldown_claimed`, `raid_cooldown_window` | unchanged names, answered from the board |

A rotation row such as `when assigned_kick and ready(6552) -> cast 6552 assigned_kick_target` carries out the
order; `kick_target`'s veto (`KickAssignVerdict`) answers from the board, so rotations without the new rows keep
working.

Executor API (C++, in `BotAI`/`BotRotationMgr`): `OpenOrders(bot)`, `Ack(orderId, Accepted|Refused, reason)`,
`MarkFired(orderId)`.

### 2.7 Movement ownership

One owner per bot at a time, held on `BotAI`:

```
enum class MoveOwner : uint8 { None, Hazard, Liquid, Breath, FaceHold, Soak, Intercept, Arena, WalkOut,
                               TankSwap, Stand, Kick, Assist, Follow, Run, Order };
bool BotAI::ClaimMove(MoveOwner owner, char const* caller, uint32 untilMs);
void BotAI::ReleaseMove(MoveOwner owner);
bool BotAI::MayMove(MoveOwner asker, char const* caller);   // false: logs Movement.owner.refused {owner, asker, caller}
```

- Every caller listed in 1.8 asks `MayMove` before it installs a generator (`EngageTarget`, `ChaseForEngage`,
  `EncounterMoveTo`, `OpenOn`, `StartFollow`, `BotSteer::MoveTo`, the `MovePoint`/`MoveChase` sites in
  `UpdateCombatPosture`, `RestoreFaceHoldChase`, the kick step-in).
- A controller order with a movement owner (`WalkOut`, `Soak`, `Stand`, `Move`) claims for its expiry; the
  per-bot mechanics (liquid, breath, hazard) keep their precedence and claim for as long as they last.
- The rank (which owner may take over which) is one table, the current order of `UpdateInstanceParty`: Liquid >
  Breath > Soak > Intercept > Arena > WalkOut > Hazard > TankSwap > Kick > Stand > Assist > Run > Follow.
- `Attack` without a move is never refused: a bot keeps its victim and its rotation while an owner holds its feet.

### 2.8 Threading

- The controller runs on the instance map's worker, which is where every bot of the instance already updates
  (`Maps/Map.cpp:721`). Its state needs no lock against the bots of its instance.
- Proposed hook: a bot hook at the end of `InstanceMap::Update` (`Maps/Map.cpp:3095`), after `Map::Update` has
  ticked the players, so orders written now are read by every bot's next tick (one tick of latency, the same as a
  claim taken by one bot's tick and read by another's today). Without a core hook, the first bot of the instance
  to tick in a map update runs the controller (a per-map update counter); the result is the same thread, with an
  order of up to one tick older for the bots before it.
- Cross-thread entry points: the world thread (`BotDungeonMgr::Update`'s run closing, GM commands such as
  `.bots encounter`) posts to a mutex-guarded inbox per controller; the registry of controllers
  is behind its own mutex, taken only to find or remove a controller.
- What stays process-wide: the singletons keep their loaded tables and their out-of-instance roles (open-world
  timeline for a solo bot, battleground kicks).

### 2.9 A human group member

- Observed: position, health, casts (a new hook at `Spell::_cast`, `Spells/Spell.cpp:3786`, for a player caster in a
  controlled instance), interrupts (`Spell::EffectInterruptCast` today reports a bot kicker only,
  `Spells/SpellEffects.cpp:3072-3074`; the controller's hook takes any player), auras.
- Counted only through what it did, read from game events: a human's kick that landed on a cast a bot holds makes that
  bot's order `Cancelled{done by other}` and is recorded as a board record with `Bot = the human`, `State=Landed`; a
  cooldown or external a human spent (the aura applied, the cast seen) is recorded the same way, so the planner plans
  the next window around it.
- Never commanded and never the holder of an open order: every need the planner sees is ordered to a bot; a human who
  acts first only cancels that order.
- The human leash (`HoldHumanLeash`) and the guide tips move into the controller unchanged.

---

## 3. Migration plan

### Step 1: move ownership, no behaviour change

Moves:

| from | to |
|---|---|
| `BotDungeonMgr::_runs`, `_botRun`, `EnsureRun`, `SyncRun`, `LeaveRun`, `EndRun`, `WriteRunEnd`, `Update`'s run closing | `BotInstanceController` (run part); `BotDungeonMgr` keeps the per-bot steps (`UpdatePuller` and the rest) as functions taking the controller's `Run&` |
| `BotEncounter` `TacticClaims`, `TacticTargets`, `TacticLastCast`, `TacticKitLogged`, `HazardSides`, `NoteCarriedEnd`'s burst spots | controller (encounter part); `BotEncounter` keeps the policies and stateless queries |
| `BotTimeline::_fights`, `_externalClaims`, `_groupClaims`, `_groupDeadlySince`, `_groupDeadlyLastMs` for instance maps; `TakeExternal`, `TakeGroup`, `GroupClaimed`, `NoteGroupDeadly` | controller (board); `BotTimeline` keeps the list type, `Evaluate`, the config and the open-world cache |
| `BotRotationMgr::_interruptRank`, `_interruptClaims`, `_stepIn`, `_kickEngageMs`, `_kickPassBuilt`; the party pass of `UpdateKickAssignments` (`:5976-6250`) and `RefreshInterruptRanks` | controller (planner + board); the per-bot part (`:5841-5970`) stays in the executor |
| the movement callers of 1.8 | unchanged behaviour, but each goes through `MayMove` with the current precedence encoded as the rank table; the only new output is `Movement.owner.*` events |

The planner in step 1 is the old code moved, not rewritten: same inputs, same order, same thresholds.

Measured "no change", on the same staged Nek'zali pull (`docs/reference/wcl/3470-raid-finder-nekzali.stage`)
before and after, on the same build flags and stage:

- `telemetry <slice> encounter ID --ref` for both pulls and `telemetry <slice> encounter A,B --compare`: result,
  duration, damage, healing, damage taken by ability, deaths within the pull-to-pull spread of the current build
  (two pulls before the change give that spread);
- run events: the counts per name of `Group.run.*`, `Group.pull.*`, `Combat.encounter.*`, `Combat.timeline.*`
  (`kick_assign`, `kick_skip`, `external`, `group_cooldown`), `Combat.rotation.interrupt` equal in kind and close
  in number;
- `Movement.owner.refused` = 0 for callers that the precedence table already ordered (a refusal there is a
  behaviour change), and its rows for the walk-out name the chase's caller.

Risk: medium. The ownership move touches every in-instance tick; a missed lock removal or a run read from the world
thread is a crash or a race. Observable: the run summary and the encounter report differ, or the server log shows a
`Group.run` row for a run the controller does not hold.

### Step 2: planned interrupts

- The planner assigns kicks against the timeline: the casts expected inside the horizon (`update_ic`,
  `boss_event` entries, not only open cast bars) get a kicker and an order 1st/2nd/3rd per caster; a kicker is not
  given a cast its interrupt will not be ready for.
- The executor reads `assigned_kick`; acks, refusals and reassignment as in 2.4.
- Acceptance against the reference kill: casts interrupted (count per spell) ≥ the reference's; kicks doubled
  (two landed kicks on one cast instance) = 0; kicks wasted (fired at a cast that was not casting, or not
  interruptible, `interrupt_outcome result=not-casting|not-interruptible`) = 0.
- Prerequisite: the encounter report and the reference carry neither interrupts nor boss cast times today
  (`docs/evidence/i1723/encounter-8-vs-reference.txt:630`, no interrupt row in
  `docs/reference/wcl/3470-raid-finder-nekzali.json`). Step 2 adds an interrupt table to the encounter report
  (from `interrupt_outcome` and the controller's board log) and the reference's interrupt events from
  Warcraft Logs (`tools/wcl-ref`).
- Encounter choice: Nek'zali's candidate casts in client data are Soul Transfer 1292248 / 1293211 (cast by Echo of
  Jawae, `SpellInterrupts` rows 241828 / 242157 with `InterruptFlags=41`), Ritual of Awakening 1295124
  (1500 ms cast) and Hungering Pyre 1289855; whether the bosses are immune to interrupt mechanics is not in these
  rows, so a dungeon with kickable trash casts may serve better (open question 3).

Risk: medium. A bad plan leaves casts unkicked that today's per-bot claim would have kicked. Observable: the
interrupt table against the reference, `Group.controller.order` rows with `Refused`/`Expired`, deaths to a cast
that held an order.

### Later steps

| step | what | risk | observable |
|---|---|---|---|
| 3 stun/slow/root chaining | the planner sequences `Tactic` orders on a target so diminishing returns and durations chain (the next order's deadline is the previous aura's end); replaces `BotGapMs` spreading | low-medium: a missing link lets a walking add reach its boss | aura uptime on the target per verb, walking adds that reach the boss's home (`IsWalkingSpreadAdd` adds arriving) |
| 4 cooldown sequencing | `External`, `GroupCooldown` and raid cooldown orders planned over the timeline's damage windows instead of first-come claims; healers-first becomes a planner rule | medium: two cooldowns on one window, none on the next | deaths and the lowest health per window; `Combat.timeline.group_cooldown` counts per window against the reference's cooldown table |
| 5 positions and soaks | `Soak`, `Stand`, `WalkOut` assigned by the planner with movement owners; the per-bot `UpdateEncounter*` layers become executors of `Move` orders | high: movement regressions are the most frequent fault class | `Combat.encounter.move`/`walk_out_*`/`stand_sample`, `Movement.owner.refused`, soak hits and damage taken by mechanic |

---

## 4. Open questions

1. **Where the controller ticks.** A bot hook at the end of `InstanceMap::Update` (`Maps/Map.cpp:3095`), or the
   first bot of the instance to tick in each map update. Recommendation: the `InstanceMap::Update` hook. It is one
   line on the `bots` branch, it gives a fixed place in the tick and the controller runs even when the bots return
   early (a wiped party).
2. **Step 1's movement owner: refuse or only log.** With refusal on, the walk-out chase stops in step 1, which is
   a behaviour change. Recommendation: step 1 logs `Movement.owner.refused` with the caller and does not refuse
   (log-only); the refusal is switched on in its own change once the log names the caller, measured on the walk-out.
3. **Step 2's acceptance encounter.** Nek'zali's interruptible casts are unconfirmed (the boss and Echo of Jawae may be
   immune). Recommendation: confirm on a staged pull with `.bots timeline` which Nek'zali casts are `interruptible`;
   if none are, measure step 2 on a dungeon whose reference kill has interrupts.
4. **Chat for an all-bot group.** Posting orders costs nothing but fills the event log and the server log.
   Recommendation: the chat view is on only while a human is in the group; the board's own log carries every order
   either way.
5. **Several groups on one instance** (a raid that is two bot groups, a bot group with a separate human group).
   Recommendation: one controller per instance, one `Run` per group inside it, and the planner plans per group; a
   cross-group plan is out of scope until a stage needs it.
