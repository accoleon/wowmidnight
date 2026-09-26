# WoW: Midnight — bots: shipped roadmap items

The finished half of [`ROADMAP.md`](ROADMAP.md), which is the live list (open work + the current
handoff). Each item keeps the **number** it has in the live file and in `AGENTS.md`, so a
reference such as "roadmap item 4" resolves here once the item has shipped; the design prose,
the live evidence and the patch stay with it.

## Ranking as of 2026-09-25 (all rows, kept for provenance)

The ranking the live file inherits. Rows 1–5, 7 and 8 have since shipped; their evidence is in
the sections below.


| # | item | ease | payoff | live evidence |
|---|---|---|---|---|
| 1 | **37** gameobject quest giver/ender (new) | S–M | **L** | ✅ **done 2026-09-25 (patch 0052)** — `no_starter` 50 defects / 83 hits (4 fixed), `no_ender` 3 / 23, and the head of the `prereq_missing` cascade (102 / 266 — the largest bucket) |
| 2 | **36** `.bots teleport` / `position` / `save` | S | M–L (leverage) | ✅ **done 2026-09-25 (patch 0053)** — and it exposed a real bug: a bot teleport neither moved the bot nor cleared `WaitingForTeleportAck`, so every later one was refused |
| 3 | **4** residual — autogear weapon slots + quest-reward picks | S–M | M | ✅ **done 2026-09-25 (patch 0054)** — and it found that bots never learn the Dual Wield / Titan's Grip flags, so the whole off-hand slot was unusable |
| 4 | **9** residual — Victory Rush's "kill that yields XP" gate | S | S–M | ✅ **done 2026-09-25, no code needed** — the engine's `CasterAuraState` check *is* the gate (47 live casts of `34428` prove the chain runs) |
| 5 | **6** residual — `CRITERIA_TREE`, then `PROGRESS_BAR` | M–L | M (deferred) | ✅ **explained 2026-09-25 (patch 0055)** — both are **core-credited** (`QuestObjectiveCriteriaMgr` / `IsQuestObjectiveProgressBarComplete`), so the "handler" the item asked for must not be written (it would fake progress); the ledger now names the unmet criterion instead. 1 727 guide steps, 0 live ledger rows |
| 6 | **2** — ClassCodex per-spec condition rows | M–L | M–L | 🔶 the **placement** half (2026-09-25, `PRIORITY_OVERRIDES`) and the **situation** half (the same day: the codex's per-situation lists turned six AoE-on-a-single-target steps into `min_targets` gates, plus havoc's demon-form steps) are done and verified live; what remains is the *stack/proc* gates, which need a `self_aura_stacks` column and the spec's proc passives learned |
| 7 | **5** residual — taxi / flight master, then mount-for-real | M | **L** | ✅ **done 2026-09-25 (patches 0057/0058)** — the taxi flies the guide's hops over the core's own graph (`node 2 -> 582 … boarded the taxi … landed from the taxi`) and the mount is real (`already mounted, 14.0 yd/s`); what is left is the portal/boat/transit edge data and the cross-map taxi boundary handshake |
| 8 | **10** residual — phase the bot into its target's phase | M–L | S (today) | ✅ **done 2026-09-25 (patch 0056)** — the bot steps into the target's phase for the step and `Advance` removes it; verified on the phase-169 Dun Morogh target that patch 0050 could only report |
| 9 | **12** Chromie Time port | **L** | L (structural) | ✅ **done 2026-09-26 (patch 0065)** — the state, its persistence, `CONDITION_CHROMIE_TIME` (61), the LFG timeline mask, the CMSF select shell and `.bots chromietime` all landed; the LFG mask is wired but the dataset has no loadable random dungeons, and the client-side gossip wire has no client here to confirm |
| 10 | **43** — sell what the autogear pass does not wear (added later, 2026-09-25) | S–M | M | ✅ **done 2026-09-25 (patch 0062)** — the advisor's verdict replaced the quality ceiling: the pool's first sweep sold 64 items across five bots (carried items 12–16 → 1–4), quest items/bags/worn gear/zero-price items untouched |


## Shipped items, in full

The items below were the *open* list until they shipped; the live file keeps only what is still
open.


### 4. Bot autogearing runtime (`BotGearMgr`) — ✅ done 2026-09-25 (patch 0041)

The levelling bot looted and auto-sold but never *wore* anything, so it fought to 60 in starter
rags. `BotGearMgr` closes that: it scores a carried item against the compiled Zygor weights for
the bot's rotation spec, validates it (mapped type, the positive min-level limit and the
negative armour-type tolerance, core `CanUseItem`, uniqueness, quest-item and heirloom
protection) and equips the best candidate per slot — hooked immediately after
`BotLootMgr::LootCreature`, on a 5 s `BotAI` catch-all (which also covers login and level-up)
and on logout. `Bot.AutoGear.Enabled` / `MinQuality` / `SellReplaced` configure it, and
`.bots gear <botname> [<limit>]` (RBAC 1008) prints the verdict for every carried item.

The one defect the first live run found is fixed: the equip sequence now mirrors
`HandleAutoEquipItemOpcode` (`CanEquipItem` → `RemoveItem` the candidate out of its bag →
`EquipItem` → `StoreItem` the replaced item into that bag slot). `EquipItem` alone only applies
the mods/visuals and leaves the item in the bag, so the bot re-equipped the same item on every
pass (`score 0.0 > 0.0`, five times). Verified live: `Bot 'Levelbot' equipped MACE (item 781)
in slot 15: score 5.1 > 3.4` with `character_inventory` holding the mace in slot 15 and the
replaced item back in the bags; a granted cloak fills the empty back slot once and stays there;
the verdict path refuses real loot by type (`MAIL is not usable by this class/spec` for a frost
mage, `TH_AXE`, `MISCARM` for a holy paladin) and refuses non-equipment (Hearthstone, a sack,
water, a gem). The armour/stamina weights are small by design (0.01), so the log prints two
decimals. → `AGENTS.md` *Bot autogearing*.

**Residual (item 4) is now done too (patch 0054, 2026-09-25).** The hand-rolled weapon-slot
heuristic is gone: `GetCandidateSlots` mirrors the addon's `get_slots_by_type` + `GetValidSlots`
(ranged/relic in the **main** hand — the old mapping named the ranged slot this client no longer
has, so a bow could never be equipped — thrown in the off hand, the rogue-subtlety /
rogue-outlaw / enhancement-shaman off-hand weapons, `CanDualWield` mirroring
`CanPlayerDualWield` including Fury's Titan's Grip from 14), and `GetTargetSlot` then asks
`Player::FindEquipSlot` which candidate this bot may actually use, so the core owns dual wield,
Titan's Grip, "another two-hander is in use" and the shield/holdable rules. The piece that made
it work is `EnsureOffHandAbility`: the core gates the off hand on `CanDualWield` /
`CanTitanGrip`, which the Dual Wield passive and the Titan's Grip talent set — and a bot never
learns either, so `FindEquipSlot` refused the off hand outright. The advisor's own table now
grants the flags (Titan's Grip without the talent's damage penalty). Quest **rewards are
picked**: `PickBestQuestRewardIndex` scores every item choice with the equip path's own scorer
(a temporary item in `ItemContext::Quest_Reward`) and the turn-in takes that index instead of
always the first, logged as `picks reward N of M for quest Q: item I`. Verified live:
`equipped TH_SWORD (item 2204) in slot 15` **and** `in slot 16` (Titan's Grip, twice), and
`picks reward 1 of 2 for quest 46: item 4476` with the injected choice order reversed (the
frost mage took the second choice; the old code always took the first).

**Still open (G5):** only a per-item/per-set protection list (nothing live has been observed to
be wrongly replaced or sold — quest items, keys, `ITEM_FLAG_NO_USER_DESTROY` items and
heirlooms are already protected).


### 4b. Bot autogearing runtime (`BotGearMgr`) — original design

Data is done: the Zygor gear advisor is compiled by `tools/gear-compiler/` into
`characters.bot_gear*` — `bot_gear_ruleset` / `bot_gear_stat_weight` /
`bot_gear_itemtype_weight` plus the key→core-data map tables (53 rulesets / 565 stat
weights / 411 item-type rows, all 21 item keys matching real `Item.db2` entries; item data
is DB2-only on this branch, there is no `world.item_template`).

**Next:** the runtime `BotGearMgr` (scoring, `IsUsable`, `IsUpgrade`, equip-from-bags)
with `Bot.AutoGear.Enabled` / `MinQuality` / `SellReplaced`, hooked after
`BotLootMgr::LootCreature`, on login and on level-up; then weapon-slot rules (dual-wield /
Titan's Grip / rogue off-hand), quest-reward picks and an item protection list. Design +
the addon's exact rules (armour-type level limits, 2H/1H mismatch, uniqueness, quest-item
protection, heirloom protection) are in
[`docs/bot-autogearing.md`](docs/bot-autogearing.md).


### 7. `bot_problematic_quests`: a live triage list of quest defects — done

Implemented 2026-09-25 as patch 0036 - see **item 25** in the *Done* list below, and the AGENTS.md section
*Quest-defect triage ledger (`bot_problematic_quests`, patch 0036)* for the design, the
reason keys and the live evidence. The optional `.bots problems [--fixed]` command (RBAC, like `.bots rotation`) to list and
close rows without SQL is **done** — see item 28 (patch 0039).


### 8. Carry the item id in the compiled guide route — ✅ done 2026-09-25 (patch 0040; see item 29)

Patch 0015 follow-up. `bot_guide_step` has no `item_id` column, so the guide compiler drops
the `##<id>` on `use`/`cast` steps and the runtime infers the quest item from the inventory
(`ITEM_CLASS_QUEST` + `ITEM_SPELLTRIGGER_ON_USE`). Add an `item_id` column to the schema,
emit it from `tools/guide-compiler/compile_guides.py`, load it through
`CHAR_SEL_BOT_GUIDE_STEPS`, and prefer it in `DoUse` so a bot carrying several usable quest
items always uses the one the guide names.


### 9. Victory Rush in the baseline warrior rotation — ✅ done 2026-09-25 (patch 0042 + verified; no further change needed)

`Victory Rush` (34428) is a warrior ability that is only usable within 20 s after the bot
lands a killing blow that yields experience/honor, and it "strikes the target, causing
(47.2 % of Attack Power) damage and healing you for **10 % of your maximum health**"
(Wowhead; the extracted `SpellEffect.db2` entry carries the matching `0.1` heal
coefficient). **Partly done (2026-09-25):**

* *Data* (shipped): 34428 is step 0 of the warrior baseline list (spec `100001`) with
  `min_level = 5`, and
  `local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql` gates it
  with `target = victim` + `self_hp_max = 90` (the 10 % heal is only worth a GCD below 90 %
  health).
* *The learn path was the open question, and it is answered.* The core implements the
  chain - `spell_warr_victorious_state` (passive `32215`, `SPELL_AURA_PROC_TRIGGER_SPELL`)
  procs the Victorious aura `32216`, and `spell_warr_victory_rush` (34428) heals and
  removes it - but bots knew **neither** spell: `EnsureSpellsKnown` learned only the
  rotation's own steps and *skipped passives* (so the proc provider could never be
  granted), and it skipped silently. `BotRotationMgr::EnsureSpellsKnown` now learns
  passive steps too (marked `passive, proc provider` in the debug log) and logs the
  *reason* it skipped a step (`level N < M`, `unknown spell`). Live evidence from the
  instrumentation: `Bot 'Trailbot' does not know rotation spell 34428 yet (level 1 < 5)` -
  i.e. the guard that had hid Victory Rush from every bot was the level floor, not the
  data, and from level 5 the spell is taught. This change is on the local `bots` branch
  on the `bots` branch and shipped as **patch 0042** - a follow-up to 0022 rather than a
  rewrite of it, so the series' numbering stayed valid.
* *Closed 2026-09-25 (no code change).* The open question - "the killing-blow-that-yields-XP
  gate cannot be expressed, so the step cannot fire until the proc exists" - is answered by
  observation: **the chain is live**, the pool warriors having cast `34428` **47 times**
  (`Bot 'Trailbot' rotation cast spell 34428 on 'Gruff Swiftbite'`, `... on 'Riverpaw
  Outrunner'`, `... on 'Murloc Streamrunner'`). The gate the data file documents *is* the
  engine's own: `Spell::CheckCast` refuses a spell whose `CasterAuraState` is set while the
  caster lacks that state (`Spell.cpp:5875`), `34428`'s resolves to `AURA_STATE_VICTORIOUS`
  (`SpellInfo.cpp:2751`, whose only source is aura **32216** "Victorious"), and only the proc of
  the learned passive 32215 applies it on a kill. A cast therefore proves the whole chain ran
  (proc → aura → engine allows → the cast consumes the aura), and a refused attempt costs no
  cooldown, so the rotation simply walks on. A `recent_kill_with_yield` column would duplicate
  the engine's check rather than express something new; the "yields experience" nuance is the
  core's own proc data. → `AGENTS.md` *bot victory*.


### 10. Phase-aware target search — ✅ done 2026-09-25 (patch 0050 named the pathological case, patch 0056 steps the bot into the phase; see item 41)

Observed while setting up the item-27 live test: Westfall's `Defias Pillager` spawns carry
`creature.PhaseId = 226` in the world DB, so a bot that is not in that phase cannot see them
at all — no aggro, no fight, no `MoveChase` target. The bot-side target searches
(`BotQuestMgr`'s creature lookup, `BotRotationMgr::FindNearbyAttacker`, the quest-item hunt)
all use plain grid searches, i.e. they inherit whatever the *bot's* phase set is, and a guide
kill or loot target that only exists in another phase would show up as an objective that
never gets credit (the `objective_no_credit` / `no_drop_source` rows the triage ledger
already collects).

**Not yet verified as a questing blocker** — the phase rows may well be content the guide
never names. Next: check whether any `bot_guide_step`-referenced creature has a spawn only in
a non-default phase (join the guide's npc ids against `creature.PhaseId`), and if so, either
phase the bot in (`Player::SetPhaseMask`/`PhasingHandler` for the step's target) or record the
defect in the ledger so it shows up as a work item instead of a silent stall.

**The investigation is answered, and it is not a corner case.** Joining the guide-referenced
entries against the spawn phases: of **6 583** creature entries a `bot_guide_step` names,
**1 130** have *no* default-phase spawn at all (517 kill/collect/objective steps), and **27 of
the 257** GAMEOBJECT-objective entries are the same. None of them are in the Classic starter
guides the pool bots run (the affected steps are expansion content: Northrend's phase 169/170,
Cataclysm's 238, …), which is why no live ledger row ever named the cause.

**Done (patch 0050): the defect is no longer silent.** `DescribePhasedSpawns` (world DB,
cached per entry, per table) asks for a target's spawn phases and explains only the
pathological case — an entry with at least one default-phase spawn is never reported, so a
target that merely has not been reached yet cannot produce a false row. The failed searches
raise the new `target_phased` ledger key with the phase ids: the kill step, the item hunt
(creature *and* gameobject droppers), the TALKTO credit and the GAMEOBJECT objective. Verified
live: `entry 41762 only spawns in phase(s) 169 (creature.PhaseId); the bot is not phased there
and cannot see it` for quest 25979's Dun Morogh kill step.

**Shipped (patch 0056, 2026-09-25): the bot steps into the phase.** Every site that used to
only *record* a phase-blocked target now calls `BotQuestMgr::PhaseBotInto(bot, state, table,
entry)` first: the entry's phases come from the same cached lookup
(`GetPhasedSpawnPhases`), `PhasingHandler::AddPhase` applies them, and `Advance` removes them
again, so the change is bounded to the step that needed it (what a client does implicitly
through the quest, area or scenario that grants the phase). The sites are the kill step, the
item hunt (creature *and* gameobject droppers), the TALKTO credit, the GAMEOBJECT objective and
the accept/turn-in giver/ender searches. `PhaseBotInto` returns true both when it just added the
phases and when the step is already in every one of them - a search that still fails then is a
*distance* problem, so the site walks on and does not record `target_phased` (found live: the
first version returned false for the already-phased case, so every tick after the first wrote a
misleading ledger row).

Verified live with patch 0050's own scenario - quest 25979's Dun Morogh `kill` step for entry
41762 (`Helm's Bed Surger`), whose only spawns are phase 169: `Bot 'Levelbot' phased into
phase(s) of creature entry 41762 for its current step`, and the bot then fought the creature
(`rotation cast spell 23881 on 'Helm's Bed Surger'`, …) - a target patch 0050 could only record
as unreachable. The `target_phased` row's `last_seen` did not move during the re-run, i.e. the
defect is no longer reported once the bot can reach it.


### 36. Bot transport helper: reuse the `.tele` / `.go xyz` mechanisms (requested 2026-09-25) — ✅ done 2026-09-25 (patch 0053)

**Why.** Every verification that needs a bot somewhere specific is expensive today: the
strand, hearth and phase tests all parked a bot (`character_bot_roster.enabled = 0`), flipped
`Bot.AutoLogin.Min/Max` so the pool would not fight the manual login, edited
`characters.position_x/y/z/map` in SQL, pointed `character_bot_route` at a guide step, relogged
and then restored all of it - ~5 minutes of setup and cleanup per scenario, and a walk of tens
of minutes when the scenario needs the bot *far* from its destination (the hearth test).

**Investigate** what TrinityCore's own commands use, and whether that mechanism can be called
on a bot player (all of it is server-side, so a bot's missing client is irrelevant):

| command | where | mechanism |
|---|---|---|
| `.tele <name>` / `.teleport` | `cs_tele.cpp` | `ObjectMgr::GetGameTele(name)` (the `game_tele` table) then `Player::TeleportTo(WorldLocation, TELE_TO_NOT_LEAVE_TRANSPORT)` - named, human-readable destinations ("goldshire") |
| `.go xyz <x> <y> [z] [map]` | `cs_misc.cpp` | parses the coordinates and calls the same `Player::TeleportTo` |
| `.go zonexy <x> <y> [zone]`, `.go quest <id>`, `.go creature <entry>` | `cs_misc.cpp` | the zone/quest/creature lookups the guide compiler already uses (`sUiMapAssignmentStore`/`Zone2MapCoordinates`, `quest_template`, `creature` spawns) - i.e. what a test wants to say is "wherever quest X's giver is" |
| `.gm teleport` / `.recall` | `cs_misc.cpp` | `game_tele`/`character` recall columns |

**Deliverable.** A bot-side command that reuses those mechanisms instead of SQL, e.g.
`.bots teleport <botname> <x> <y> <z> [map]`, `.bots teleport <botname> <game_tele name>`
(`.tele`), and optionally `.bots teleport <botname> quest <id>` / `creature <entry>`
(`.go quest`/`creature`), with RBAC in the reserved `1009+` range. Notes to settle while doing
it: a bot must be online for `TeleportTo` (otherwise write the position and let the login load
it - which is what the SQL dance does today, so the helper should accept both: "teleport now"
for an online bot, "set the position for the next login" for a parked one); `TeleportTo` puts
the bot on the map *at* those coordinates, which is exactly what the tests need (no path, no
walking, no guide step); and whether the `.go quest`/`creature` variants are worth it at all
versus keeping a `game_tele` name in the command line.

**Payoff.** Every future scenario test (travel executor modes, a hearth that is `Ready`, a
stranded bot, a phase-blocked target, a far loot source) becomes one console line instead of a
SQL/roster/relog dance, and the test can leave the pool alone.

**Same helper should answer "where is it *now*".** The `characters` row is only a snapshot
(periodic 90 s save, logout, or `.saveall`; a teleport is written by the next save — see
AGENTS.md, *Verification practice*), so a test that moves a bot and immediately reads the DB can
be misled. A `.bots position <botname>` (live coordinates + map from the in-memory player) and /
or a `.bots save [<botname>]` (flush before reading) would make the check reliable instead of
forcing a logout.

**Shipped as patch 0053**, with `.bots teleport` in four destination forms:

|form|mechanism|
|---|---|
|`.bots teleport <botname> <x> <y> [z] [map]`|`Player::TeleportTo` for an online bot; a written `characters` row for a parked one. `z` defaults to the terrain/water height, the map to the bot's own (`.go xyz`)|
|`.bots teleport <botname> <game_tele name>`|`ObjectMgr::GetGameTeleExactName` - the `.tele` mechanism, 2 286 rows live|
|`.bots teleport <botname> quest <id>`|the quest's point of interest (`.go quest`)|
|`.bots teleport <botname> creature <entry>`|the nearest spawn of an entry, preferring the bot's map (`.go creature id` takes the world-first)|

plus `.bots position <botname>` (live for an online bot, the saved row labelled otherwise) and
`.bots save [<botname>]` (flush before reading). `BotMgr::GetBotLocation`/`TeleportBotTo`/
`SaveBots` own it, with `CHAR_SEL_CHARACTER_POSITION` / `CHAR_UPD_BOT_CHARACTER_POSITION` and
RBAC 1009-1011 → role 192.

**It found a real bug, fixed in the same patch.** `Player::TeleportTo` does not apply a near
teleport itself: it records the destination and waits for the client's
`CMSG_MOVE_TELEPORT_ACK`, which is what moves the player and clears
`TeleportState::WaitingForTeleportAck` (`MovementHandler.cpp:426`). A socket-less bot never
sends it, so the bot stayed put *and* in a state that refuses every later teleport - live:
`Bot 'Everard' teleported to (-9448.5, 68.2, 56.3)` logged while `.bots position` still showed
the old coordinates, then `The core refused to teleport 'Everard' to (-8833.07, 622.778) on map
0`. `BotMgr::Update` now calls `AcknowledgeTeleport` (a synthetic ack, the trick the
quest-accept path uses) for any bot with a pending ack, and again just before a new teleport.
Same defect class as patch 0009's login flag and patch 0051's charge gate: *the client never
says X*.

**Still open (recorded for item 5):** a **far** (cross-map) teleport runs through
`WaitingForSuspendTokenResponse` → `WaitingForWorldPortAck` (`Player.cpp:1455`,
`MovementHandler.cpp:181/407`) - two more client responses a bot cannot send. Nothing needs one
yet; the taxi/portal/transit executor will, and `.bots teleport` across maps will need the same
two synthetic responses.

Verified live: all four forms landed (Goldshire tele, an explicit `100 -200 5 0`, quest 46's
POI, creature entry 40 spawn 281514) with `.bots position` reporting the bot walking from each
destination; a parked bot's row was written and read back; `.bots save` made the DB row hold
exactly the teleport destination; RBAC 1009/1010/1011 → role 192 installed by the updater;
`RestartCount = 0` and the test bot's position restored.

---


### 37. GameObject quest starters/enders — accept and turn in through a gameobject (new 2026-09-25, rank 1) — ✅ done 2026-09-25 (patch 0052)

The controller only ever accepts from and turns in to a **creature**: `DoAccept` resolves
`creature_queststarter`, `DoTurnIn` `creature_questender`. A quest whose only relation is a
`gameobject_queststarter`/`gameobject_questender` row — the Elwynn wanted posters (quests 184,
46, 123, 26152), quest 37, and everything behind them — is recorded as `no_starter`/`no_ender`
(with a detail that already says "only a gameobject_queststarter row"), and every successor in
its chain is then recorded as `prereq_missing`. That is the single largest bucket on the
board: **one controller gap is the head of 60 % of the ledger's hits** (`prereq_missing`
102 defects / 266 hits, `no_starter` 50 / 83, `no_ender` 3 / 23), and AGENTS.md had already
named it the root cause of the Elwynn/Exile's Reach chains.

The **core side already supports it**: `WorldSession::HandleQuestgiverAcceptQuestOpcode`,
`...ChooseRewardOpcode`, `...QueryQuest` and `...RequestReward` all resolve their source
through `ObjectAccessor::GetObjectByTypeMask(..., TYPEMASK_UNIT | TYPEMASK_GAMEOBJECT |
TYPEMASK_ITEM)` and validate `object->hasQuest` / `hasInvolvedQuest`
(`QuestHandler.cpp:47/95/203/349/387/515`). A gameobject guid is a first-class quest source
in the core; only the bot's *resolution* of it is missing.

Plan:
1. **Resolve.** Give the starter/ender lookup a gameobject branch: the quest's
   `gameobject_queststarter` / `gameobject_questender` entries, then the nearest spawned,
   phase-compatible gameobject of that entry — the spawn search + phase filter patch 0047
   already uses for `CreditGameObjectObjective`.
2. **Interact.** Walk into interaction range, face it, and take the *faithful* path first
   (patch 0031's precedent): `GameObject::Use` (what a client's click runs, and what a
   scripted goober expects), then the existing synthetic accept/turn-in path with the
   **gameobject guid** — the same packet builder `DoAccept`/`DoTurnIn` already use for a
   creature guid.
3. **Stop reporting.** `DescribeMissingStarter`/`DescribeMissingEnder` no longer classify the
   gameobject case as a defect; keep the "no relation at all" case.
4. **Verify by the ledger.** Quests 37/45/59/71 and 184/46/123 must leave
   `no_starter`/`no_ender`, and their chains stop producing `prereq_missing`. The ledger
   reading is the acceptance test, not a log line (see *Verification practice* in AGENTS.md).

**Shipped as patch 0052.** `BotGuideMgr::GetQuestStarterGameObject` builds the reverse map from
`ObjectMgr`'s `_goQuestRelations` (entry → quest only; the ender side has
`GetGOQuestInvolvedRelationReverseBounds`), loading **853** gameobject starters — the
distinct-quest count of the table. `BotQuestMgr::UseGameObjectQuestSource` walks to the source,
runs `GameObject::Use` and then the synthetic accept / choose-reward with the gameobject's guid;
`DoAccept`/`DoTurnIn` try the creature first and fall through, and the reward packet became one
shared file-local `SendQuestReward`. A source the core refuses (a non-`QUESTGIVER` gameobject —
a player may only interact with that type) still reaches the ledger, now naming the entry and
type.

Verified live on the bot parked on exactly this defect (`Everard`, cursor 109 = the quest-37
turn-in, `no_ender` ×18):

```
Bot 'Everard' turned in quest 37 at gameobject 'A half-eaten body' (entry 55)
Bot 'Everard' accepted quest 45 from gameobject 'A half-eaten body' (entry 55)
Bot 'Everard' step 113 (turnin) quest 45: walking to gameobject 'Rolf's corpse' (entry 56) to turn in quest 45 (119 yd away)
Bot 'Everard' turned in quest 45 at gameobject 'Rolf's corpse' (entry 56)
Bot 'Everard' accepted quest 71 from gameobject 'Rolf's corpse' (entry 56)
```

Quests 37/45/71 are rewarded, the cursor moved 109 → 134, and `no_starter`/`no_ender` stopped
being written at 18:14–18:16 while `prereq_missing` kept arriving at 18:24 — the ledger stayed
live, so the absence is the fix, not a stalled bot. Both directions and the walk branch fired.
Remaining: the GOOBER/CHEST/GENERIC sources (77 of the 840 GO-only starters, 4 ender
relations) stay on the triage list, since the core's interaction rule refuses them for a human
too.


### 43. Sell the gear the autogear pass does not wear — ✅ done 2026-09-25 (patch 0062)

Requested 2026-09-25, and it turned out to be the far end of the Chasm Slime investigation (item 41
here): the bags silted up until a quest item no longer fitted, and a quest item needs a slot
(`Player::CanStoreNewItem` has no quest-item exception), so the whole ITEM-objective path stalled —
`Everard` and `Furybot` sat at **16/16 backpack slots with both bags full** and carried exactly the
ledger's biggest `objective_no_credit` counts (quest 26347: mage 37 / warrior 27; 26209: warrior
30).

**Why the old rule could not fix it.** `SellJunk` vendored `Bot.AutoSell.MaxQuality` and below
(live: 1 = Common) and only when a slot was needed, so the sink — *uncommon* gear — was never
touched. Measured with a throwaway `.bots gear <bot> 999` diagnostic that printed
quality/class/subclass/inventory type straight from `ItemTemplate` (the world DB has no item data,
and `ItemSparse.db2` is the one DB2 table the repo's reader cannot decode): `Furybot` carried
**9× Ghoulfang (`1387`) and 7× Brashclaw's Skewer (`2204`)** — duplicates of one uncommon
two-handed sword its advisor scores `17.70`/`24.16` against the `24.16` it already wears — plus
`2575` (Red Linen Shirt) and `12054` (Demon Band), which are `item class 4 subclass 0`, a type the
Zygor map has no key for, so the advisor neither wore them nor flagged them and they were
permanent. `Everard`'s slots held only protected or unsellable things (Hearthstone, two
`Quest`-class maps, water, two scrolls), so the two bots failed on *different* items and a quality
ceiling would clear neither.

**What shipped.** `BotLootMgr::SellSurplus` (renamed from `SellJunk`) keeps an item only when
`BotGearMgr::Evaluate` calls it an upgrade for its slot or a **`FutureUpgrade`** — the new
`BotGearVerdict` flag, set by the ruleset's type-level gate *and* by `CanUseItem`'s
`EQUIP_ERR_CANT_EQUIP_LEVEL_I`, so a looted item the bot has not the level for yet is not vendored
before it can grow into it. Everything else the bot carries is destroyed for its vendor price
(`MoneyEarnedFromSales` / `SellItemsToVendors` as before). Never sold: quest and key items,
`ITEM_FLAG_NO_USER_DESTROY` items, heirlooms/tokens, containers and zero-price items; worn
equipment is not scanned at all. The sale runs under bag pressure (the loot path) **and** on a
`BotAI` sweep whose period is the new `Bot.AutoSell.Interval` (default 60 s), after the gear pass,
so whatever the advisor wants is already worn when the sweep looks. `Bot.AutoSell.MaxQuality`
survives only as the fallback for a bot the advisor cannot judge (no `bot_gear*` data, or no
ruleset for its class/spec).

**Evidence (live, first sweep on the five-bot pool).** `Trailbot` 11 items for 1776 copper,
`Furybot` 20 for 1315, `Levelbot` 15 for 1699, `Hadrian` 16 for 585, `Everard` 2 for 74; carried
items fell from 12–16 per bot to 1–4; `Furybot`'s duplicate swords and both unmapped-type pieces
are gone; worn equipment is identical for both bots; `Everard` kept both `Quest`-class maps and
both bags, and the Hearthstone and its 8× Refreshing Spring Water stayed because their vendor price
is 0 (the `955`/`1180` scrolls, which do have a price, went). The bots stuck on quest 26209 still
carry the quest item they need (`58362`) — nothing protected was sold. The config's stopgap
(`Bot.AutoSell.MaxQuality = 3`) was reverted to `1`; live config and dist both carry the new
`Bot.AutoSell.Interval = 60`.

**Left open next to it** (the ledger's item 7 triage): a bot on quest 26209 logs `waiting to use
the quest item on the remaining objective (objective total 0)` *with* the item in its bags, so that
objective's credit path is the next quest-side defect to look at.
→ `AGENTS.md` *Selling what the advisor does not wear*.


### 44. Every compiled guide is a selectable route — ✅ done 2026-09-25 (patch 0064)

Not a planned item but the answer to "how much of Zygor's guides is usable as bot routes?": the
*data* was nearly complete and the *selection* was not.

**Measured before.** 645 guides / 147 862 steps compiled, **17 950 of 17 951** referenced quests
present in `quest_template` (only 39989 missing), 569 guides resolved to a world map from 426 zones,
and all eight step actions handled — but only **57 of the 645** guides were reachable, because
`bot_guide_map` held just the 13 hand-authored race starter guides and everything else had to come
from Zygor's sparse `next=` metadata (107 links). A bot that outgrew its starter band fell back to a
starter-zone guide.

**What shipped.** The band data was already compiled and unused (`bot_guide_step.level_min` /
`level_max` on 94 % of steps, `faction` on all of them, plus Zygor's own `(<min>-<max>)` label on 86
guides' last key segment), so `local_sql_fixes/characters/2026_09_25_05_characters_bot_guide_map_bands.sql`
derives one selection row per levelling guide (the starters stay hand-authored and race-specific) and
is applied *after* a guide import by `tools/guide-compiler/import-routes.sh`:

* `faction` from the guide's steps, *ignoring* shared `Both` steps when deciding — 15 guides are
  `Both` + `Horde`, and reading them as "any" handed a Horde zone guide to an Alliance bot, which
  then skipped every step of it as a faction variant;
* `min_level` / `max_level` from the label when the last key segment has one, else the band its
  steps carry;
* `priority = min_level * 1000 + steps`, which makes the loader's existing
  `ORDER BY priority DESC, id ASC` do the work: the band closest *below* the bot's level first, and
  within it the **fullest** route — a zone guide has hundreds of steps, a side guide (a warfront
  extra, a follower, a questline) tens, so a side guide cannot win a band by accident. The 15 starter
  rows moved to their own tier (`100000`) so they still win levels 1–10.

`BotGuideMgr::SelectRoute` walks the *candidates* now (the loaded routes start empty) in two passes —
in band on the bot's map, then in band with *no* resolved map (a map-less guide is a guess and must
not outrank one known to be here) — then the chain walk from a band-matching candidate, then the
first band match anywhere. `Load` keeps the candidates light (key + band + faction) and `LoadRoute`
loads only the winner, so 622 candidates do not pull 147 862 steps into memory at startup.

**Evidence.** `Bot guide manager loaded 624 route candidate(s), 12 072 quest starter(s), 853
gameobject starter(s), 107 guide chain link(s)`; selectable guides per level band (band + faction,
before the on-map filter): **292** (Alliance 12), **313** (Alliance 20), **308** (Horde 45), **47**
(level 75) — against 57 reachable before. Live: `Halian` (level 1, no cursor) → `Human Starter` (185
steps); `Bruce` (level 12, map 0) → `The Cape of Stranglethorn (10-70)` (697); `Havoctest` (level 20,
Horde, Kalimdor) → `Thousand Needles (15-70)` (823); all five pool bots resumed their persisted
cursors unchanged (the cursor still wins over selection).

**Recorded limitation.** Zygor's labels are wide — `Westfall (5-70)` and `The Cape of Stranglethorn
(10-70)` differ by their *entry* level, not their content — so within one band the fullest route wins
and a cursorless bot can be handed a zone above its own level. The sharper signal is not in this
database: quest and creature levels are client `ContentTuning` DB2 data, `quest_template` has no
level column, `RewardXPDifficulty` is a *player-level* tier that spans 0–7 in every zone, and
`creature_template` / `creature_template_difficulty` carry no level either. A bot with a cursor —
every pool bot — follows Zygor's `next=` chain as before and is unaffected.
→ `AGENTS.md` *Guide selection: every compiled guide is a candidate*.


### 12. Chromie Time (Timewalking Campaigns) server support — ✅ done 2026-09-26 (patch 0065)

**Why it matters.** The Zygor/RXP routes are written assuming a timeline: each guide is a *band* of
an expansion's content, and the bots level inside one (`Leveling Guides\Classic (1-70)\Eastern
Kingdoms\Elwynn Forest (1-70)`). Without a timeline a bot that out-levels its band sees grey quests
(XP collapses) while the guide keeps pointing at them, and the guides' dungeon legs and the
`Dungeoning` goal have no expansion-scoped LFG pool to use. It is the structural prerequisite for
scaled levelling.

**What upstream already had** (so the port is smaller than it looks) and **what the fork supplied**
(`stefalwow/`, HEAD `b5d94105`, a readable 12.x fork): the design table is in `ROADMAP.md`'s history
and in the commit message. Upstream had the update fields
(`ActivePlayerData::UiChromieTimeExpansionID`, `CTROptions::ChromieTimeExpansionMask` +
`ConditionalFlags`), the DB2 metadata, `GossipOptionNpc::ChromieTimeNpc` (= 40) with its
`PlayerInteractionType`, both opcodes, `SPELL_EFFECT_SET_CHROMIE_TIME` (277) and the ModifierTree
300/301/304 cases in `AchievementMgr::ModifierTreeSatisfied` (which read exactly the two fields this
patch writes, so PlayerConditions gated on a timeline already work). The fork supplied the shape of
every missing layer: the DB2 store + hotfix tables, `SetChromieTime` + the level band, the
persistence column, `CONDITION_CHROMIE_TIME`, the LFG mask, the CMSG handler, the gossip-40 shell and
the world data.

**What shipped.** One patch (`0065-Bots-Chromie-Time-Timewalking-Campaigns-server-suppo.patch`), all
layers:

* **DB2 store** — `UIChromieTimeExpansionInfoEntry` + its load info, the store and `LOAD_DB2`, the
  three hotfix statements and the two hotfix tables
  (`sql/updates/hotfixes/master/2026_09_26_00_hotfixes.sql`). The records are the client's: no data
  is compiled from the addon. *Accept:* `.chromietime list` prints the 9 records the store holds.
* **Player state** — `Player::SetChromieTime(int32)` (writes
  `UiChromieTimeExpansionID` + the record's `ExpansionMask` into `CTROptions`, sets the
  `ConditionalFlags[0]` bit and re-evaluates phasing), `SetChromieTimeConditionalFlags`, the
  `[previous, current]` CTR block packet, the entry band 10..69, the hard exit at 81 (clear + return
  to the faction capital) and the era helpers (`GetChromieTimeEraName` from the mask's highest bit,
  `ResolveChromieTimeExpansion` for era keywords or a record id).
* **Persistence** — `characters.chromieTimeExpansionId`
  (`sql/updates/characters/master/2026_09_26_00_characters.sql`, `smallint` — the ids run to the
  thousands, which the fork's `tinyint` cannot hold), the SELECT/INSERT/UPDATE columns, the login
  re-apply (which a character at or above the deactivation level skips, so a stale row cannot
  resurrect a timeline) and the save.
* **`CONDITION_CHROMIE_TIME` (61)** — `Condition::Meets` (0 = any timeline, else the record id), the
  searcher-type mask, the `isConditionTypeValid` check against the store and the
  `StaticConditionTypeData` entry (without which the values would be rejected as unused).
* **LFG timeline filter** — `GetRandomAndSeasonalDungeons(..., uint32 chromieTimeExpansionMask = 0)`
  (mask bits are `Expansions` values, so the Cataclysm timeline's `0x09` keeps Classic + Cata), the
  `LFG_LOCKSTATUS_HAS_RESTRICTION` in the lock-status path and the caller passing the player's mask.
* **`SPELL_EFFECT_SET_CHROMIE_TIME` (277)** — `Spell::EffectSetChromieTime` instead of `EffectNULL`.
* **The client-driven shell** — `WorldSession::HandleChromieTimeSelectExpansion` (validates the
  gossip vendor, the open `ChromieTime` interaction, the band and the record), the success packet,
  the opcode registration, `GossipOptionNpc::ChromieTimeNpc` now starting its interaction, the
  `npc_chromie_timewalking` deselect script (script binding in the world data) and
  `.chromietime [list | off | <era|record id>]` (RBAC 1012).
* **The bot-facing path** — bots never receive packets, so `.bots chromietime <botname> [<era|record
  id>|off]` (RBAC 1013, console-capable) goes through `BotMgr::Get/SetBotChromieTime`: applied live
  to an online bot, written to the row of a parked one (the same online/parked split as
  `.bots teleport`).
* **World data** (`local_sql_fixes/world/2026_09_26_00_world_chromie_time.sql`, reviewed per row):
  19 terrain-swap conditions ("this era's terrain is not shown in that timeline" — Blasted Lands WoD,
  Silithus Wound, both MoP gunships, Dragonmaw Port, Mount Hyjal), Chromie's gossip menu 25426
  options (the menu this TDB already binds her to, which had none, so the timeline UI was
  unreachable) with their state conditions, and the deselect script binding.

**Evidence (live, dev-loop binary, 5-bot pool, `RestartCount = 0`):**

```
TC> chromietime list
|cffffd0005|r - cata (expansion mask 0x9, content tuning 1702)
|cffffd0006|r - tbc (expansion mask 0x2, content tuning 1700)
... (9 records: 5 cata, 6 tbc, 7 wotlk, 8 mop, 9 wod, 10 legion, 14 sl, 15 bfa, 16 df)
TC> bots chromietime Levelbot
Bot 'Levelbot' is not in Chromie Time.
TC> bots chromietime Levelbot cata
Bot 'Levelbot' is now in Chromie Time 5 (cata).
TC> bots testchromie Levelbot          (temporary helper, removed before publishing)
CT: field=5 mask=0x9 flags0=1 level=80
  terrain swap 1190 applies: no        (was "yes" with field=0 — the shipped row, flipped)
```

* the **condition rules evaluate**: the shipped terrain-swap row for 1190 goes from `applies: yes`
  (no timeline) to `no` (Cataclysm) through the core's real
  `IsObjectMeetingNotGroupedConditions(CONDITION_SOURCE_TYPE_TERRAIN_SWAP, ...)` path;
* **persistence**: `.bots save` + `.bots logout` leave `chromieTimeExpansionId = 5` in the row, and
  the next `.bots login` restores `field=5 mask=0x9 flags0=1` (the login apply path);
* **the deactivation level**: `.character level Levelbot 81` cleared it (`.bots chromietime Levelbot`
  → "is not in Chromie Time"), the row saved `0`, and the bot stood in Stormwind;
* **validation is real**: the first cut of the world data used ids read out of
  `UIChromieTimeExpansionInfo.db2` with an ad-hoc WDC5 reader (the file has no ID column, so the
  reader invented 254/508/772/…); all 19 rows were rejected at load —
  `has non existing UiChromieTimeExpansionInfo id in value1 (508), skipped` in
  `logs/worldserver/DBErrors.log` — and the corrected file (ids 5..16) loads with zero rejections.
  The server store, not the .db2, is the authority for these ids.

**Gaps, recorded:**

* **The LFG mask filter cannot be observed in this dataset.** 67 `LFG_TYPE_RANDOM` records exist in
  `LFGDungeons.db2` and **0** of them have a map difficulty, so `LFGMgr::LoadLFGDungeons` drops every
  one of them and `GetRandomAndSeasonalDungeons` returns an empty pool for any mask and any level
  (measured at 10/20/…/80 with and without a timeline). The parameter and the filter are wired
  (and the lock-status path reports `HAS_RESTRICTION` outside the timeline); re-verifying them needs
  a dataset whose random entries survive that gate.
* **Only a real client can confirm the rendering.** The option → client-UI link is settled from this
  client's own data: `GossipNPCOption.db2` record **32282** is `GossipNpcOption 40` +
  `GossipOptionID 51901` and record **31216** the same option with `51902`, which is what the shipped
  `gossip_menu_option` rows carry (the option texts are the fork's 12.0.5 sniff strings). The server
  half is verified as far as a socket-less session allows; what stays client-verifiable only is the
  client drawing its timeline list and accepting the CTR block packet (needs the Burralis client).
* **Nothing enters a timeline automatically.** A bot keeps whatever the roster/SQL/command set; a
  policy (e.g. "pick the timeline of the guide band a questing bot runs") is deliberately not part of
  this patch.
* The fork's `timerunningSeasonId` column, its phase 16439/16440 rows (absent from this client's
  `Phase.db2`) and its Orgrimmar Chromie spawn (this TDB spawns her in Stormwind and binds menu
  25426) were left out on purpose.

→ `AGENTS.md` *Chromie Time (Timewalking Campaigns)*.


## Done

One line per finished item: what shipped, the patch, and the `AGENTS.md` section that
documents the behaviour.

42. **Chromie Time (Timewalking Campaigns), item 12** — ✅ 2026-09-26, patch 0065. The whole
    feature: the DB2 store, `Player::SetChromieTime` + the 10..69 band and the level-81 hard exit,
    `characters.chromieTimeExpansionId`, `CONDITION_CHROMIE_TIME` (61), the LFG timeline mask,
    `SPELL_EFFECT_SET_CHROMIE_TIME`, the CMSG select handler + gossip-40 + `.chromietime`, and
    `.bots chromietime` (RBAC 1012/1013) for the bots. World data (terrain swaps per timeline,
    Chromie's menu options, the deselect script) in
    `local_sql_fixes/world/2026_09_26_00_world_chromie_time.sql`. Verified live; the LFG pool is
    empty dataset-wide and the client wire is unconfirmed — both recorded above.

41. **Step into a target's phase (item 10's phasing half)** — ✅ 2026-09-25, patch 0056.
    `BotQuestMgr::PhaseBotInto` applies the target's spawn phases for the step
    (`PhasingHandler::AddPhase`, removed by `Advance`) at every site that used to only report a
    phase-blocked target — the kill step, the item hunt (creature and gameobject droppers),
    TALKTO, the GAMEOBJECT objective, and the accept/turn-in giver/ender searches. An
    already-phased step is treated as "not a phase defect" so it keeps walking (the first
    version wrote a misleading `target_phased` row every tick after the first). Verified live on
    quest 25979's phase-169 Dun Morogh `Helm's Bed Surger`, which patch 0050 could only record
    as unreachable: `phased into phase(s) of creature entry 41762` and then the fight.
    → `ROADMAP.md` item 10 / `AGENTS.md` *Quest-defect triage ledger*.

40. **Rotation priority overrides (item 2's placement half)** — ✅ 2026-09-25, repo-side
    (`tools/rotation-compiler/compile_rotations.py` + its README; not a core patch): a
    per-spec `PRIORITY_OVERRIDES` table moves a tightly-gated step to the front of the compiled
    SBA list, because the engine casts the *first* passing step — the shadow execute `32379`
    moved from index 13 to index 2 (behind only the injected interrupt and defensive) and the
    shadow priest then cast it live. Left: review more ClassCodex rows (data, no code).
    → `tools/rotation-compiler/README.md` *Priority overrides*.

39. **Victory Rush's kill gate (item 9's last question)** — ✅ 2026-09-25, verified with **no
    code change**: the gate is the engine's own `CasterAuraState` check (`Spell.cpp:5875`)
    against `AURA_STATE_VICTORIOUS`, whose only source is aura 32216, applied by the learned
    passive 32215's proc - and the pool warriors have cast `34428` **47 times** live, which
    proves the whole chain. A `recent_kill_with_yield` column would duplicate the engine's
    check. → `AGENTS.md` *bot victory*.

38. **Autogear: weapon slots, off-hand abilities and quest-reward picks** — ✅ 2026-09-25,
    patch 0054 (item 4's residual, rank 3 of the payoff ranking). The hand-rolled slot
    heuristic is replaced by the addon's candidate list plus `Player::FindEquipSlot` as the
    arbiter (ranged/relic → main hand, thrown → off hand, the rogue-subtlety /
    rogue-outlaw / enhancement-shaman off-hand weapons, no one-hander beside a two-hander),
    and `CanDualWield` now mirrors `CanPlayerDualWield` with Titan's Grip from level 14. The
    off hand only became usable at all through `EnsureOffHandAbility`: the core gates it on
    flags the Dual Wield passive and the Titan's Grip talent set, which a bot never learns -
    live proof `equipped TH_SWORD (item 2204) in slot 16` (a two-hander in *each* hand).
    Quest turn-ins now pick the reward their spec scores best
    (`picks reward 1 of 2 for quest 46: item 4476` with the choices injected in reverse order,
    where the old code always took the first). Remaining: only a per-item/per-set protection
    list. → `AGENTS.md` *Bot autogearing*.

36. **Bot transport helper (`.bots teleport` / `position` / `save`)** — ✅ 2026-09-25, patch
    0053 (rank 2 of the payoff ranking). Put a bot where a test needs it in one console line
    instead of the roster-park + `characters` UPDATE + route-cursor UPDATE + relog + restore
    dance: coordinates, a `game_tele` name, a quest's point of interest or the nearest spawn of
    a creature entry, for an online bot (`Player::TeleportTo`) or a parked one (the written
    row). `.bots position` answers from the live world object and `.bots save` flushes the row,
    so a DB read is trustworthy. It also **found and fixed a real bug**: a socket-less session
    never sends `CMSG_MOVE_TELEPORT_ACK`, so a near teleport neither moved the bot nor cleared
    `WaitingForTeleportAck` - and every later teleport was refused.
    → `AGENTS.md` *The bot transport helper + the teleport ack*.

37. **Gameobject quest givers/enders (the ledger's largest bucket)** — ✅ 2026-09-25, patch
    0052 (rank 1 of the payoff ranking). The controller accepted from and turned in to
    creatures only, so the 840 quests whose only `gameobject_queststarter` (or 980, ender)
    relation is a gameobject - wanted posters, corpses, the bounty board - were unstartable
    and everything behind them recorded `prereq_missing`. `BotGuideMgr` gained the reverse
    gameobject maps (the starter side built from `_goQuestRelations`, 853 entries loaded),
    `BotQuestMgr::UseGameObjectQuestSource` walks to the source, runs the core's own
    `GameObject::Use` and then the synthetic accept / choose-reward with the gameobject's
    guid, `DoAccept`/`DoTurnIn` try the creature first and fall through, and the reward packet
    moved into one shared `SendQuestReward`. Verified live: Elwynn's `37 → 45 → 71` chain ran
    through gameobjects 55/56 and all three are rewarded; the ledger's `no_starter`/`no_ender`
    rows stopped while `prereq_missing` kept arriving. → `AGENTS.md` *GameObject quest givers
    and enders*.

31. **Gameobject loot sources + GAMEOBJECT/TALKTO objectives** — ✅ 2026-09-25, patches
    0046/0047/0048 (item 6's gameobject/talk half). The ITEM-objective hunt gained a
    gameobject path (`BotLootMgr::LootGameObject` driving the core's own `GameObject::Use`,
    one shared `StoreLootView`, the `gameobject_loot_template` → `GameObjectTemplate`
    loot-id resolution, creature-first ordering), so a chest/node/clickable-object item is
    collected instead of looping on `no_drop_source` (quest 5545 item 13872 ×10 looted and
    turned in; quest 26508 item 10958 looted). GAMEOBJECT objectives are credited by
    reaching their gameobject (goober `Use` first, `Player::KillCreditGO` as the fallback)
    and TALKTO objectives by `Player::TalkedToCreature`; a refused credit is attempted once
    per step (`State::ObjectiveCreditStalled`, patch 0048) instead of four times a second.
    Verified live on the shipped image: quest 877 left COMPLETE, quest 27635 credited and
    turned in, and the refused-credit scenario logged exactly one use + one give-up line.
    → `AGENTS.md` *GameObject loot sources* / *GAMEOBJECT and TALKTO objectives*.

33. **Map-aware route selection (the stranded bots)** — ✅ 2026-09-25, patch 0049. A bot can
    only walk content on its own map until travelling between maps exists (item 5), and two
    pool bots held a persisted cursor on the Dragonflight intro guide (map 2444) while
    standing on map 0: every move was dropped (`_checkPathLengths()`) and one wandered to
    Undercity after a 6 210 yd "guide point". `BotGuideRoute::MapId` (the majority
    `AreaTable.ContinentID` of a guide's zone coordinates) plus `_guideMaps`
    (`CHAR_SEL_BOT_GUIDE_MAPS`, 533 guides / 426 zones in one query) make selection
    map-aware: `SelectRoute` prefers the bot's map and walks a candidate's Zygor `next` chain
    for the on-map guide (needed because `bot_guide_map` seeds only one starter guide per
    race), `ResumeRouteCursor` drops an off-map cursor when an on-map route exists, and
    `GetNextRoute` refuses a cross-map chain link. Verified live: both stranded bots
    re-routed onto map 0 (`Elwynn Forest (1-70)` via the chain for the level-13 bot, `Human
    Starter` for the level-8 one) and their travel targets became Elwynn coordinates again;
    the other three resumed unchanged. Known limit: the chain walk takes the *first* on-map
    guide (the imported bands are wide, e.g. `Elwynn Forest (1-70)`); item 5's executor is
    the real fix. → `AGENTS.md` *Map-aware route selection*.

35. **Travel executor: spend the hearthstone** — ✅ 2026-09-25, patch 0051 (item 5's second
    slice). `BotTravelMgr::TryStartTravel` + `Bot.Travel.Enabled` cast the hearthstone when its
    priced trip beats the walk by more than 60 s and the estimate's gates pass, from the
    step-entry hook next to the estimator; at most one attempt per step. Three live-found fixes
    were needed to land the cast: the readiness gate must be the core's own charge-aware
    `SpellHistory::IsReady` (this client's hearthstone has `ChargeCategoryId 2309`, 2 charges,
    25 min recharge - a cooldown-only lookup called a spent hearthstone ready and the cast was
    refused with `SPELL_FAILED_NOT_READY`), the bot must stand still before the cast (the charge
    is spent at cast start, so a mid-walk cast burned it and teleported nobody), and `BotQuestMgr`
    holds its own movement while a cast is in flight (the step's action cancelled it in the same
    tick; the same hold protects the quest-item channel of patch 0015). Verified live:
    `hearth 225 s beats walk 743 s` → the bot on its homebind (`-8915, -134` after the logout
    write) with one charge spent, then `hearth n/a (recharging)`. → `AGENTS.md` *Travel time
    estimates* (slice 2) and the `bot travelex:` verified-results entry.

34. **Phase-blocked targets name themselves (roadmap item 10's investigation)** — ✅
    2026-09-25, patch 0050. The question ("do guide targets exist only in non-default
    phases?") is answered yes and quantified: 1 130 of the 6 583 guide-referenced creature
    entries have no default-phase spawn at all (517 steps), 27 of 257 GAMEOBJECT-objective
    entries likewise, concentrated in expansion content. `DescribePhasedSpawns` (cached world
    DB lookup, reported only when *every* spawn is phased) and the new `target_phased` ledger
    key turn those silent stalls into a work list entry with the phase ids; wired into the
    kill step, the item hunt, TALKTO and the GAMEOBJECT objective. Verified live on the
    Dun Morogh quest 25979 kill step (phase 169). Phasing the bot into the target's phase
    stays open (item 10). → `AGENTS.md` *Quest-defect triage ledger* and the `bot phased:`
    verified-results entry.

32. **Two stalls: the rotation skip log and the idle pool bots** — ✅ 2026-09-25, patches
    0044/0045. Patch 0042's skip diagnostics logged per rotation tick (9 405 of the last
    9 913 `Server.log` lines); the throttle is now one line per `(bot, spell)`, reset on a
    level change and on logout (7 skip lines in the first minute after). The derived goal
    default was the leader-following `Leveling`, so every bot the auto-login pool created
    stood still forever at level 1 with zero quest events; below max level it now derives
    `Questing` and the pool bots run the guide routes. → `AGENTS.md` *Two stall fixes*.


30. **Mine the NokrebCore repack for portable fixes and features** - [OK] 2026-09-25 (requested;
    `nokrebcore-findings.md`). 88 patch SQL files + `SQL Fixe.sql` catalogued per target DB with a
    portability verdict, the config/feature surface diffed (5 shipped custom config groups, plus
    the live-only `NPCBots.*`/`NpcLLM.*`/`NPCVilian.*`/`NPCHero.*`/`PlayerBot.*`/`Season.*` keys),
    and the binary mined with `strings` — revision `fcfc239b8929+` (dirty, Windows x64) and, via
    the embedded author paths, the fork itself: it is public (`stevebone/StefalWoW`, cloned to
    `stefalwow/`, git-ignored). Verdict: standard-table *data* is adoptable (LFG entrance anchors,
    game-event windows, Haranir class unlocks, Midnight sniff quest relations, seasonal vendors)
    but **nothing closes a ledger row** — their whole SQL tree holds no quest relation for any
    blocked quest, no gameobject quest-giver/ender handling and no Victory Rush work. Read the
    per-class spell fixes (`Custom/Class/**`) and the zone SQL (`sql/custom/world/World/**`, 117
    files) as reference. -> `nokrebcore-findings.md` §§1-8.

10. **Verify the initial goal end-to-end** — ✅ 2026-09-23 (legacy: top-level `1`). Account
    `bot@bot`/`bot`, level-1 human warrior, Elwynn start (`createMode = Normal`, not
    Exile's Reach), logged in and in world. → *Verified result (2026-09-23)*.
11. **Runtime `.bots` commands** — ✅ 2026-09-23, patches 0002/0004/0005 (legacy: top-level
    `2`). `.bots create|login|logout|invite|list`, registered in `cs_script_loader.cpp`,
    RBAC 1000–1004 → role 192 (GM level 3); dedicated per-bot game accounts so several bots
    are online at once. → *GM commands (`.bots`)*.
12. **Per-bot AI loop** — ✅ 2026-09-23, patch 0006 (legacy: top-level `3`). `BotAI`
    (`PlayerAI` subclass) installed by `BotMgr::Update()` on every in-world bot; grouped
    bots follow the group leader (`Bot.Follow.Enabled`/`Distance`), ungrouped bots idle.
    Verified live with two bots. → *Per-bot AI loop (`BotAI`, patch 0006)*.
13. **Bot goals + questing controller (M1/M2)** — ✅ 2026-09-24, patches 0007–0010 (legacy:
    top-level `4`). `enum class BotGoal`, `character_bot_goal`, `.bots goal` (RBAC 1005),
    the `state goal` chat reply; `BotGoal::Questing` + `BotQuestMgr` run the M1 hand-coded
    Northshire route (level 1→3) and then DB-driven Zygor routes (`BotGuideMgr`; 841 guides
    / 147 862 steps imported); also fixes the bot-session
    `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` visibility bug that made every
    target invisible. → *Bot goals*, *Questing strategy (M1 + M2)*.
14. **Looting + simulated auto-sell** — ✅ 2026-09-24, patch 0011 (legacy: `4.1`).
    `BotLootMgr` opens the corpse loot view (`Player::SendLoot`), takes money
    (`HandleLootMoneyOpcode`) and items (`Player::StoreLootItem`, which credits quest
    objectives); a loot item that does not fit triggers the simulated vendor sale
    (low-quality junk destroyed for its sell price). → *Looting + simulated auto-sell*.
15. **Ground-effect avoidance** — ✅ 2026-09-24, patch 0012 (legacy: `4.2`).
    `BotQuestMgr::AvoidHazards` walks the bot out of harmful persistent area auras (dynamic
    objects) and creature periodic-trigger fires (the Northshire Vineyard fire trigger);
    never flees the mob it is fighting; gated by `Bot.Avoid.Hazards`. → *Ground-effect
    avoidance*.
16. **Class ability rotations (engine + level gating + baseline)** — ✅ 2026-09-25, patches
    0013/0014 (legacy: `4.3`). The SBA `AssistedCombat*` priority lists are compiled into
    `characters.bot_rotation` and replayed by `BotRotationMgr` (first passing step) with a
    hand-authored condition layer; `min_level` gating (floor 10 for spec/talent abilities);
    below level 10 the synthetic class baseline spec `100000 + class`; `.bots rotation`
    (RBAC 1006) + the `state rotation` reply; `bot_rotation_spec` seeds all 13 classes.
    Verified live (Fury `6673`/`6343`/`190411`/`23881`/`1464`…; level-5 `baseline`
    Charge/Shield Slam/Slam). Missing coverage → item 3. → *Class ability rotations*,
    *Pre-specialization baseline rotation*, *Class-default rotations*.
17. **Rotation default gates for steps without a condition row** — ✅ 2026-09-25, patch 0022
    (legacy: `4.9`). `BotRotationMgr::DefaultGatesPass`: skip a positive spell while its
    own aura is up, heals only below 90 % HP (`1459` 14× in a row → 1×). Target-side
    follow-up → item 1, done as item 26. → *Class-default rotations*.
18. **M3 collect/loot objectives resolve and hunt** — ✅ 2026-09-24, patches
    0027/0029/0030 (legacy: `4.10`). A `collect` step's ITEM objective drop source
    resolves from `creature_loot_template` → `creature_template_difficulty.LootID` (8 401
    steps / 3 953 quests) and is killed + looted; distant targets are approached with a
    point move (`MoveChase` stalls on a rejected long spline); the hunted creature is
    cached (`State::AttackTarget`) instead of re-scanning 250 yd of grids. Verified:
    `attacking 'Kobold Miner' (entry 40) for item 773 of quest 47`. Remaining objective
    types → item 6. → *Quest-step diagnostics, item and exploration objectives*.
19. **Route pre-filter (skip already-satisfied steps)** — ✅ 2026-09-24, patch 0033
    (legacy: `4.12`). `IsStepSatisfied` + `SkipSatisfiedSteps` (≤ `MAX_STEP_SKIP` = 64
    steps per tick, one summary log line per run) seeks the cursor to the live frontier
    instead of re-walking the route; quest-less steps follow their `Order` group, else the
    last quest mentioned, else the first quest-bearing step ahead. Verified: `7/155 →
    29/155` in one tick (`skipped 21 already-satisfied step(s)`). → *Route pre-filter*.
20. **Persisted route cursor** — ✅ 2026-09-24, patch 0034 (legacy: `4.13`).
    `characters.character_bot_route` (`guid`, `guide_key`, `step`, `goal`) is written by
    `BotMgr::SaveBotRoute` as the cursor moves (throttled to 2 s, immediately on a guide
    transition, unconditionally on logout) and resumed by
    `BotQuestMgr::ResumeRouteCursor` (goal must match; unknown/not-imported guide → normal
    selection, never a guessed guide; step past the end → step 0, then the pre-filter
    re-derives the frontier); `.bots list` shows the frontier
    (`Elwynn Forest (1-70)@81/155`). → *Persisted guide cursor (2026-09-24, patch 0034)*.
21. **Persisted bot roster** — ✅ 2026-09-25, patch 0035 (legacy: top-level `5`).
    `characters.character_bot_roster` (`guid`, `account_id`, `enabled`, `last_login`,
    `last_logout`); bots the framework creates are registered as they are created and the
    shared Battle.net account's existing bot characters are adopted at startup (idempotent),
    so the framework no longer re-derives "which characters are bots" on every start. →
    *Bot roster + auto-login pool (`BotPoolMgr`, patch 0035)*.
22. **Auto-login pool + relogin on disconnect** — ✅ 2026-09-25, patch 0035 (legacy: `4.6`).
    `BotPoolMgr` sizes the pool from `Bot.AutoLogin.Min`/`Max` (create up to `Min` with
    random `NameGen.db2` names, keep up to `Max` online, `0` = no cap, both `0` = inactive)
    and reconciles every 5 s from the deterministic desired set (the first
    `min(Max, enabled)` bots in roster order): relogin a wanted bot with no session, park a
    disabled one, log out a surplus one, tear down + retry a login that never produced a
    player with a growing backoff (park after 6 failures). `.bots login`/`logout`
    enable/park the roster entry, so an explicit logout is not undone by the pool;
    `.bots list` prints the pool state. → *Bot roster + auto-login pool*.
23. **Packaging: out-of-tree patch series + hybrid `bots` branch** — ✅ resolved 2026-09-23,
    extended 2026-09-24 (legacy: top-level `6`). The framework ships as
    `local_sql_fixes/cpp/patches/`, applied by `docker/Dockerfile.trinitycore` at build
    time, so `trinitycore/` stays on vanilla `master` and `update-trinitycore.sh` can
    fast-forward it; development happens on a local `bots` branch inside `trinitycore/`,
    managed by `local_sql_fixes/cpp/work.sh` (`start`/`status`/`rebase`/`publish`/`finish`),
    where `publish` re-exports the series under stable names and numbers, and
    `build-trinitycore.sh --print-plan` reports which mode a build takes. → *Packaging: dev
    branch + out-of-tree C++ patch series*.
24. **Split the roadmap out of `AGENTS.md`** — ✅ 2026-09-24 (legacy: `4.14`). The handoff
    block and the roadmap moved here; `AGENTS.md` keeps the current-status table, the
    feature sections, the configuration and the build/verify commands (3334 → 2817 lines).
    The optional *Status*-table split was not done — its rows are current per-feature state,
    not a per-patch log. → `AGENTS.md` *Roadmap / next steps*.

25. **`bot_problematic_quests` triage ledger** — ✅ 2026-09-25, patch 0036 (legacy: `4.15`,
    was open item 7). `characters.bot_problematic_quests` records every *structural* quest
    defect a bot hits — one row per distinct `(quest_id, reason, race, class)` (10 reason
    keys, plus `detail`, `guide_key`, `step_index`, `occurrences`, `first_seen`, `last_seen`,
    `fixed`) — written by `BotMgr::RecordQuestProblem` from `BotQuestMgr::RecordProblem` at
    the exits that used to be silent, so the table doubles as the work list for questing
    fixes. The known defects are loaded once at startup (`BotMgr::LoadBotProblems`), so a
    first sighting inserts + logs an error while a repeat only counts up (debug level), and
    `Bot.Questing.LogProblems = 0` keeps the lines but turns the persistence off. Verified
    live on the running bots: `no_starter` (both detail variants, incl. the gameobject-poster
    case and a quest with no starter relation at all), `no_ender`, `no_drop_source`,
    `prereq_missing`/`not_takeable` chains, `objective_unhandled` (with a controlled
    `CRITERIA_TREE` objective, deleted afterwards), the repeat/debug path, the
    `LogProblems` 0/1 legs, and the class/race-variant exclusion (3 variant skips in the log,
    0 rows). The `.bots problems` command it left open shipped as patch 0039 (item 28). →
    *Quest-defect triage ledger (`bot_problematic_quests`, patch 0036)*.

26. **Target-side rotation gate (don't re-apply a running DoT)** — ✅ 2026-09-25, patch 0037
    (legacy: `4.9` follow-up, was open item 1). `BotRotationMgr::DefaultGatesPass` now has
    the symmetric, target-side gate: a rotation step with no `bot_rotation_condition` row
    whose spell keeps a **periodic damage/leech aura** on its target is only re-applied
    when that aura is within `DOT_REFRESH_WINDOW_MS` (3 s, capped at a quarter of the
    aura's own duration) of expiry. A/B on one stable training dummy: **48** `34914`
    (Vampiric Touch) casts, one per 200 ms tick, before → one cast per aura lifetime after;
    `589` (Shadow Word: Pain) likewise, while `8092`/`15407`/`263165` and the self buffs
    are unchanged. The first cut ("skip a spell with no direct damage effect") was wrong
    and a temporary gate diagnostic showed why: modern retail DoTs carry an initial hit
    (`34914` = `[APPLY_AURA, APPLY_AURA, 30, SCHOOL_DAMAGE]`, `589` =
    `[SCHOOL_DAMAGE, APPLY_AURA, 30, APPLY_AURA]`, `335467` =
    `[HEALTH_LEECH, APPLY_AURA, APPLY_AURA]`), so that test exempted exactly the spells
    that needed the gate — hence the periodic-aura classification, which also leaves
    *non-periodic* debuff abilities alone (monk `100780`/`100784` and warrior
    `6343`/`1464` keep firing). Re-confirmed live on the shipped 37-patch image (shadow
    priest `Morlune` vs Elwynn murlocs: ~one `34914` per mob killed, no per-tick loop).
    The `target_aura_missing` rows remain available for a spell whose cadence needs
    something other than "refresh near expiry" (item 3). → `AGENTS.md` *Class-default
    rotations* (Target-side gap) and the `bot dotgate:` verified-results entry.

28. **`.bots problems`: read and close the quest-defect ledger** — ✅ 2026-09-25, patch 0039
    (legacy: the residual of `4.15`, was open item 7's follow-up). `.bots problems
    [open|fixed] [<limit>]` prints the hottest-first rows plus a per-reason summary, and
    `.bots problems fix <questId> <reason>` marks every observed variant of a defect fixed.
    Marking one fixed also drops it from `BotMgr`'s in-memory known set, so a recurrence is
    logged as a *first sighting* again — the table stays a work list. The write is a blocking
    `DirectExecute` so the command's own follow-up read sees it (the async `Execute` made the
    first version report a row as still open). RBAC 1007 → role 192. Verified live: 66 open
    rows with the per-reason summary, four rows moved to `fixed` by one command, the fixed
    listing showing their detail and timestamps, and the open count dropping by exactly those
    four in the same batch. → *Quest-defect triage ledger* and the `bot problems:`
    verified-results entry.

29. **Carry the item id in the compiled guide route** — ✅ 2026-09-25, patch 0040 (was open
    item 8). `bot_guide_step.item_id` (schema + idempotent `ALTER`) is filled from the
    guide's `use …##<id>` by `tools/guide-compiler/compile_guides.py` (a `cast` step's `##` is
    a spell id and stays unmapped), loaded through `CHAR_SEL_BOT_GUIDE_STEPS` into
    `BotGuideStep::ItemId`, and preferred by
    `BotQuestMgr::FindUsableQuestItem(bot, preferredItemId)` — the inventory scan stays as the
    fallback for steps without an id. `TryUseQuestItemOnObjective` logs which item it used.
    Re-import: 3 747 of 4 638 `use` steps carry an id (`Human Starter` step 13 → item
    `58362`). → `AGENTS.md` *The item id in the route* and the `bot itemid:`
    verified-results entry.

27. **M4 utility layer: interrupts + defensives** — ✅ 2026-09-25, patch 0038 (legacy: `4.3`
    residual, was open item 3). The condition layer gained exactly one new gate,
    `bot_rotation_condition.target_casting` — "the victim is casting something an interrupt
    can stop", enforced by `BotRotationMgr::IsCastingInterruptible` (the same test
    `Spell::EffectInterruptCast` uses) — because a defensive is an `self_hp_max` window and a
    stance/aura swap is `self_aura_missing` + `in_combat`, both of which already existed. The
    rotation compiler's new `CLASS_UTILITY` table then injects one interrupt and one
    defensive into **every specialization** of each of the 13 classes (never the pre-spec
    baseline, whose spells are clamped to level 9) and generates their condition rows into
    `build/rotation/rotations_utility.sql`, imported with the SBA data in one transaction.
    Placement: interrupt at index 0, defensive at index 1 — the engine casts the first
    *passing* step, so a defensive at the bottom of the list (the original plan) would be
    reached only when every filler above it was uncastable; the tight gates make both
    no-ops the rest of the time. Verified live: `Pummel` (`6552`) as the first cast of three
    fights on a casting `Defias Pillager` (and never between its 15 s cooldowns), `Enraged
    Regeneration` (`184364`) the moment health crossed the 35 % gate after being blocked at
    54.3/43.1/41.2 %, both re-confirmed on the shipped 38-patch image. 24 ids were verified
    by name from the server console and levelled from `SpellLevels.db2`; warlock has no bot
    interrupt (Spell Lock / Axe Toss are pet abilities). Spec/talent-level refinement (which
    defensive a given spec wants) stays with item 2. → `AGENTS.md` *Utility layer:
    interrupts + defensives* and the `bot utility:` verified-results entry.

---

## Handoff (context-cleared resume block, 2026-09-25) — historical snapshot


> ### ⏯ RESUME HERE (context-cleared handoff, 2026-09-25)
>
> **State:** patch series is `0001`–`0013`; `trinitycore/` is clean on vanilla `master`;
> the 13-patch series applies (`local_sql_fixes/cpp/apply-patches.sh --check` OK); the
> local image was rebuilt and deployed (`docker compose up -d --force-recreate
> worldserver bnetserver`), `RestartCount = 0`; `Botwarrior` is online, **level 5**,
> alive, repaired, questing and casting Slam.
>
> **Done this session (all inside patch 0013 + local files):**
> 1. **M4 class ability rotations** — `BotRotationMgr` replays Blizzard's SBA spell
>    priority lists (compiled by `tools/rotation-compiler/` into
>    `characters.bot_rotation`), gated by a hand-authored `bot_rotation_condition`
>    layer. Fury is the first spec; `.bots rotation` (RBAC 1006) and `state rotation`
>    added. See *Class ability rotations* below.
> 2. **Level gating** — `bot_rotation.min_level` (from `SkillLineAbility` + SpellLevels;
>    level-10 floor for spec/talent abilities), plus documented unlock levels. See the
>    *Level gating* section in `tools/rotation-compiler/README.md`.
> 3. **General corpse recovery** — moved from `BotQuestMgr` (Questing-only) into a
>    goal-independent `BotAI` layer (`Bot.CorpseRecovery.Enabled`).
> 4. **Simulated free auto-repair** — `BotLootMgr::RepairEquipment`
>    (`Bot.AutoRepair.Enabled`); broken weapons were making all weapon abilities fail
>    with `SPELL_FAILED_EQUIPPED_ITEM_CLASS`.
> 5. **Ground-effect stall fix** — watchdog checked before avoidance, not reset on clear,
>    per-step `HazardAvoidCount` skip. See *Bot stability & level-appropriate abilities*.
>
> **Dev flags left ON intentionally** in `configs/worldserver.conf`:
> `Logger.bots=2,Console Server`, `Bot.Rotation.Debug=1`, `Bot.Questing.Debug=1`,
> `Bot.CorpseRecovery.Enabled=1`,
> `Bot.AutoRepair.Enabled=1`. The shipped defaults in `worldserver.conf.dist` are quieter
> (`Logger` untouched, `Bot.Rotation.Debug=0`, `Bot.Questing.Debug=0`).
>
> **Done (2026-09-25, patch 0014):** the pre-spec/class-baseline rotation is implemented.
> Below level 10 `BotRotationMgr` now runs the *class baseline* rotation
> (`bot_rotation` rows under synthetic spec ids `100000 + class`) instead of the
> class-default spec rotation, so a low-level warrior uses **Charge**, **Shield Slam**
> and **Slam** (its real auto-learned kit) as soon as they unlock. The list is compiled
> by `tools/rotation-compiler/compile_rotations.py` from the class's auto-learned abilities
> merged with any sub-10 spells its initial specialization ships. Hamstring/Taunt/Pummel/
> Victory Rush are deliberately left out of the priority list (utility) — see the
> *Class ability rotations* section.
>
> **Done (2026-09-25, local SQL): class defaults for every class.** Bots keep the
> client's pre-spec "initial" specialization (1446 warrior, 1449 mage, ...), which ships
> no SBA list, so `GetRotationSpec` returned 0 from level 10 up for every class except
> warrior and the bot silently went auto-attack-only (live case: `Kath`, evoker, 10).
> `bot_rotation_spec` now seeds all 13 classes. Verified live: `Kath` → `devastation`,
> `Everard` (mage 10) → `frost`, `Morlune` (priest 10) → `shadow`, `Hadrian`/
> `Botwarrior` (6) → `baseline`. **Whenever you add a class/spec, keep this table in
> sync** — a missing row is silent.
>
> **Done (2026-09-25): Zygor gear advisor compiled.** `tools/gear-compiler/` +
> `local_sql_fixes/characters/2026_09_25_03_characters_bot_gear.sql` give
> `characters.bot_gear*` (53 rulesets / 565 stat weights / 411 item-type weights, keyed
> by the same spec ids as `bot_rotation`), with the Zygor key → `ItemClass`/`ItemSubClass`
> /`ITEM_MOD_*` mappings in committed SQL. The runtime `BotGearMgr` is **not** written
> yet; design is in `docs/bot-autogearing.md`.
>
> **Done (2026-09-25, session 2): rotation defaults, quest-step diagnostics.**
> * `bot_rotation_spec` now seeds **all 13 classes** (was warrior only). Bots keep
>   the client's pre-spec "initial" specialization, which ships no SBA list, so
>   every non-warrior bot silently went auto-attack-only at level 10 (verified:
>   `Kath` evoker 10 was `none`, now `devastation`; `Everard` → `frost`,
>   `Morlune` → `shadow`). Keep this table complete when adding a class.
> * Patch 0022: `BotRotationMgr::DefaultGatesPass` — a step without a
>   `bot_rotation_condition` row no longer recasts a buff every tick (`1459` went
>   from 14× in a row to 1×) and only heals below 90 % health.
> * Patches 0023/0025/0026: `Bot.Questing.Debug` step diagnostics — **every early
>   exit is supposed to name itself** (accept-check failures, no giver id, no
>   creature in range, a kill target that is not an objective, objective totals,
>   turn-in/objective fallbacks) plus the **step cursor** on entry. This is now the
>   primary debugging tool for questing; turn it on with
>   `Bot.Questing.Debug = 1` + `.reload config`.
> * Patch 0024: an `accept` gets the 180 s travel watchdog (it is a walk-to-an-NPC
>   step; the 30 s `StepTimeout` skipped distant givers) and the NPC search is
>   400 yd. Verified: `Botwarrior`/`Morlune` `accepted quest 37112`, `Botwarrior`
>   `turned in quest 37112` — the first quest events of the session.
>
> **Done (2026-09-24, P0 of the prioritised roadmap: patch 0027–0031).** The
> roadmap's P0 (unblock questing) is implemented. Three root causes were found by
> the instrumentation and fixed; see the *Quest-step diagnostics, item and
> exploration objectives* section.
> * **0027 — every skipped quest step explains itself.** The four `DoAccept`
>   exits now report (including a full breakdown of `Player::CanTakeQuest`'s
>   gates: level/race/class/skill/reputation/prerequisite/breadcrumb/conditions/
>   expansion), plus `DoTurnIn`, `DoHint`, `DoKill`, `DoUse`, an unresolved
>   `goto`, a `talk` step that only records its NPC, and any action with no
>   handler.
> * **0027 — item objectives are hunted, not skipped.** A `collect` step whose
>   quest has an uncollected ITEM objective resolves the drop source from the
>   world DB (`creature_loot_template` → `creature_template_difficulty.LootID`)
>   and kills + loots it; the corpse looting moved to a shared
>   `LootKilledTarget` that runs for every step. Covers 8,401 guide steps /
>   3,953 quests.
> * **0029 — distant targets are walked to, not chased.** `MoveChase` for a
>   150 yd dropper produced `MoveSplineInitArgs::Validate: _checkPathLengths()
>   failed`, the chase generator never retried, and the bot stood still while its
>   rotation failed every cast on an out-of-range target. Beyond 30 yd the bot
>   now uses a point move.
> * **0031 — AREATRIGGER ("explore") objectives are credited at the guide
>   point.** The client-only `CMSG_AREA_TRIGGER` never arrives from a bot; the
>   bound `areatrigger_involvedrelation` rows for quest 62 point at triggers
>   under the world, and a bot walking to them died. The credit now mirrors
>   `HandleAreaTriggerOpcode` at the guide's own coordinate, announcing a trigger
>   only when the bot is already inside one.
> * **0030 — the hunt keeps its target** instead of re-scanning 250 yd of grids
>   four times a second.
> * Also verified: the "silent accept skips" the roadmap suspected are mostly
>   **correct** skips of the compiler-flattened class/race variants
>   (`class mask 128 excludes this class`) and of already-rewarded content — the
>   real blocker was the unfinished 47/60/62 Goldshire chain.
>
> **Next:** the remaining prioritised items are (in payoff order) the target-side
> rotation gate (a negative spell without a condition row is re-cast on a target that
> already has its debuff), the auto-login bot pool, ClassCodex-authored rotation
> conditions, `BotGearMgr`, and the travel optimizer. Questing itself now progresses
> (item objectives are hunted, exploration objectives are credited, and the route
> cursor skips what the bot has already done).
>
> **Other follow-ups:** the target-side variant of the rotation gate (a negative
> spell without a condition row is re-cast on a target that already has its debuff —
> `Morlune` re-applied `34914` eleven times; one line in `DefaultGatesPass` or
> `target_aura_missing` rows per spec); hand-authored conditions for the class
> defaults and for utility (Arms/Protection, interrupts, defensives, racials — M4);
> the pre-existing async race when setting a goal/rotation/**level** and logging the
> bot in with the same piped console session (set the value, wait, then log in);
> and the roadmap items requested earlier — (6) auto-login every bot at server start,
> (7) the `LibRover`-style travel optimizer, (11) rotation priority lists authored
> from ClassCodex. (12) *skipping already-satisfied guide steps up front* is **done**,
> patch 0033; (13) *persisting each bot's guide + step so a login resumes at the
> frontier* is **done**, patch 0034 (`characters.character_bot_route`; verified live —
> `Bot 'Botwarrior' resumed guide route '...' at step 81/155` across a worldserver
> recreate, plus the four fallback paths). (14) *splitting the roadmap out to
> `ROADMAP.md`* is requested but not done — `AGENTS.md` is ~3 200 lines and loads on
> every task; see the roadmap entry for the requirements (content-preserving move,
> stable item numbers, `AGENTS.md` keeps only status/architecture/config/commands).
> (15) *a `bot_problematic_quests` ledger* is requested: record every structural quest
> defect a bot hits (no starter/ender, no drop source, unimplemented objective type, no
> AREATRIGGER credit) as one deduped row, and log to the error log only on first
> sighting — a live todo list of quests to fix, with the correct class/race-variant
> skips explicitly excluded.
>
> **Live stack state at handoff:** `Botwarrior` (guid 14, level 9, questing
> `Elwynn Forest (1-70)` at step 104/155) online; `RestartCount = 0` for
> worldserver/bnetserver/db; series is **34 patches** and `apply-patches.sh --check` is OK;
> `trinitycore/` is clean on `master` (`a352b1fa90`, == `origin/master`) and also carries a
> local **`bots` branch** (34 commits ahead, the hybrid dev branch — see *Packaging* and
> `local_sql_fixes/cpp/README.md`); image `trinitycore/trinitycore:local` (`a352b1fa9017+`).
> `Bot.Questing.Debug=1` and `Bot.Rotation.Debug=1` are left ON in the dev
> `configs/worldserver.conf`.

**Updates since this block was written:** this block is a snapshot — its *Next* and *Other
follow-ups* lists and its patch count / live stack state (34 patches, `a352b1fa9017+`) are
superseded by `ROADMAP.md`'s *Open work* (the series is **37 patches** now, with
`Bot.AutoLogin.Min = Max = 5`). Of the items it lists: `4.14` (this split) is **done**
(item 24), `4.15` (`bot_problematic_quests`) is **done** (item 25), `4.9`'s target-side
follow-up is **done** (item 26, patch 0037), `4.3`'s utility residual is **done** (item 27,
patch 0038 — what is left of it is per-spec rows, item 2), and the bare numbers
`(6)`, `(7)` and `(11)` are items 22, 5 and 2.

---


