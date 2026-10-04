# Delivered-items narrative (archive)

Moved out of [`ROADMAP-done.md`](../../ROADMAP-done.md) on 2026-09-27 (user-approved
housekeeping) so that the delivered list carries only *status* and the artifact, not the
essay around it. **Nothing was edited**: the text is verbatim, in its original order, and is
the record of the design, the live evidence and the traps each item found. For the one-line
status use [`../../ROADMAP-done.md`](../../ROADMAP-done.md) and
[`../../ROADMAP.md`](../../ROADMAP.md).

---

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



**Follow-up (item 72, 2026-09-26).** The same shape one link later: a gameobject-started quest (26793 "The
Weathered Grave", gameobject 61) was accepted and completed, and its successor 26794 recorded `prereq_missing`
with the prerequisite *complete*. Its `turnin` step has a coordinate and the ender (268) is spawned, so this one
is not the coordinate-less family item 72 fixes - the cursor left the step with no turn-in line at all (skipped
as already given up for the route) and the group is left `needs_recheck`.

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


### 45. Creature levels scale per viewer (retail semantics) — ✅ done 2026-09-26 (patch 0073)

**Why it matters.** The timeline scales *quests* (`Player::GetQuestLevel` evaluates the quest's
content tuning with the player's `CtrOptions` flags) but not *creatures*: `Creature::ApplyLevelScaling`
resolved the tuning **once at spawn** with an empty redirect list
(`GetContentTuningData(contentTuningId, {})`) and stored that band in the update fields, so every
viewer of a spawn was clamped into the timeline-less band. The timeline was half-applied — a bot's
quests scaled, the world it fought did not — which is exactly what item 45's monitoring found
(`Bot 'X' attacking '<mob>' (entry E, level 5, bot level 16)`).

**What was wrong, measured** (entry **701** *Bloodscalp Mystic*, guid
`Creature-0-1-0-0-701-00000002D4`, map 0, spawn level 30, content tuning **18**):

| viewer | flags[0] | resolved tuning | band | projected level | hp/dmg/armor × | base kill XP |
|---|---|---|---|---|---|---|
| level 12, df timeline | 1 | **3011** | **10..90** | **11** | 0.110 / 0.129 / 0.613 | 61 |
| level 60, df timeline | 1 | **3011** | **10..90** | **59** | 2.433 / 2.448 / 1.690 | 292 |
| level 5, no timeline | 0 | 18 (= spawn) | 10..30 | 10 | 0.086 / 0.105 / 0.581 | 48 |
| level 40, no timeline | 0 | 18 (= spawn) | 10..30 | 30 | 1.000 / 1.000 / 1.000 | 0 |

Before the patch every viewer was resolved with the empty flag list, i.e. the `10..30` row, for
every viewer: a level-60 bot fought a level-**30** mob (`clamp(60-1, 10, 30)`) while its own quests
were level 60, and item 45's kobold case was `level 5` for a level-16 bot. `ScalingLevelDelta` is 0
for this spawn; the difference between the level-12 viewer's 11 and its level comes from
`ScalingPlayerLevelDelta` (−1 for a player below max level with under 50% XP — `Player::SetXP`),
which `GetLevelForTarget` already honoured.

**What shipped** (patch `0073-Bots-scale-creature-levels-per-viewer-roadmap-item-4.patch`):

* `Creature::GetViewerScalingLevels(Player const*)` — resolves the spawn's tuning through
  `sDB2Manager.GetRedirectedContentTuningId(contentTuningId, viewer->m_playerData->CtrOptions->ConditionalFlags)`
  and caches `min/max` per **redirected** tuning id (one entry per distinct viewer timeline, dropped
  in `ApplyLevelScaling`). `Creature::GetScalingLevelMinFor/MaxFor` expose it;
  `Creature::GetLevelForTarget` clamps `viewerLevel + ScalingPlayerLevelDelta` into **that** band.
  A viewer whose flags do not redirect the tuning resolves the spawn's own band, i.e. the previous
  behaviour exactly (the `flags[0] = 0` rows above).
* **Nothing else in the combat/XP chain needed a change** — it was already viewer-aware and only
  starved of the viewer's band: `GetHealthMultiplierForTarget`/`GetDamageMultiplierForTarget`/
  `GetArmorMultiplierForTarget` (`Unit.cpp:815/830/853`), `Trinity::XP::Gain`
  (`Formulas.h`, `BaseGain(playerLevel, victim->GetLevelForTarget(player))`),
  `KillRewarder::_InitGroupData`'s gray check, reputation gain, aggro radius and the melee/spell hit
  tables all call `GetLevelForTarget`. The XP path the item named as the likely follow-up was
  already correct, so it was left alone (verified by the per-viewer base XP above).
* **Client-visible fields, per viewer** — `UF::UnitData::Level`, `EffectiveLevel`, `ScalingLevelMin`
  and `ScalingLevelMax` are now `ViewerDependentValue` tags with specializations in the core's own
  `ViewerDependentValues.h`, wired into the generated `UpdateFields.cpp` create and update paths.
  Each viewer's block therefore carries that viewer's level and band; `ScalingLevelDelta` stays the
  spawn's own random value and `MaxHealth` stays the shared pool (see gaps).
* **Diagnostics** — the controller's attack line now prints the viewer's level next to the spawn
  level and the spawn's guid (`level 30 (for this bot 11), bot level 12`), and `.bots scaling
  <botA> <botB> <entry>` (RBAC 1014, `sql/updates/auth/master/2026_09_26_01_auth.sql`) prints, for
  one creature guid: each viewer's timeline/record/mask, `flags[0]`, whether it sees and is attacking
  the spawn, the resolved tuning, the band, the projected level, the per-target
  health/damage/armor multipliers, the base kill XP and the exact bytes that viewer's client
  receives for those five fields.

**Evidence (live, dev-loop binary, pool at `Bot.AutoLogin.Min/Max = 20/40`, `RestartCount = 0`).**

The natural questing flow, two bots on one spawn guid:

```
Bot 'Furybot' attacking 'Bloodscalp Mystic' (entry 701, guid Creature-0-1-0-0-701-00000002FC, level 30 (for this bot 20), bot level 20)
Bot 'Haiden' attacking 'Bloodscalp Mystic' (entry 701, guid Creature-0-1-0-0-701-00000002FC, level 30 (for this bot 11), bot level 12)
Bot 'Levelbot' attacking 'Stranglethorn Tiger' (entry 682, guid Creature-0-1-0-0-682-0000000334, level 30 (for this bot 24), bot level 25)
Bot 'Botwarrior' attacking 'Stranglethorn Tiger' (entry 682, guid Creature-0-1-0-0-682-0000000334, level 30 (for this bot 19), bot level 19)
```

`.bots scaling Dallin Bruce 701` (level 12 and level 60, both in the df timeline, same spawn guid):

```
  'Dallin' level 12, Chromie Time df (record 16, mask 0x200), flags[0] 1, sees the spawn: yes, attacking it: no
    spawn tuning 18 -> viewer tuning 3011, band [10..90] -> level 12, hp x0.140, dmg x0.158, armor x0.639, base kill XP 75
  block for 'Dallin' (25 bytes): 02 00 00 3b 01 0c 00 00 00 0c 00 00 00 0a 00 00 00 5a 00 00 00 00 00 00 00
    decoded: Level 12, EffectiveLevel 12, ScalingLevelMin 10, ScalingLevelMax 90, ScalingLevelDelta 0
  'Bruce' level 60, Chromie Time df (record 16, mask 0x200), flags[0] 1, sees the spawn: yes, attacking it: no
    spawn tuning 18 -> viewer tuning 3011, band [10..90] -> level 59, hp x2.433, dmg x2.448, armor x1.690, base kill XP 292
  block for 'Bruce' (25 bytes): 02 00 00 3b 01 3b 00 00 00 3b 00 00 00 0a 00 00 00 5a 00 00 00 00 00 00 00
    decoded: Level 59, EffectiveLevel 59, ScalingLevelMin 10, ScalingLevelMax 90, ScalingLevelDelta 0
```

`.bots scaling Bruce Dallin 701` with the level-40 viewer *outside* the campaign (the payload differs
in the level **and** in the band, and outside a campaign every multiplier is exactly 1):

```
  'Bruce' level 40, Chromie Time off, flags[0] 0, sees the spawn: yes, attacking it: yes
    spawn tuning 18 -> viewer tuning 18, band [10..30] -> level 30, hp x1.000, dmg x1.000, armor x1.000, base kill XP 0
  block for 'Bruce' (25 bytes): 02 00 00 3b 01 1e 00 00 00 1e 00 00 00 0a 00 00 00 1e 00 00 00 00 00 00 00
    decoded: Level 30, EffectiveLevel 30, ScalingLevelMin 10, ScalingLevelMax 30, ScalingLevelDelta 0
  'Dallin' level 12, Chromie Time df (record 16, mask 0x200), flags[0] 1, sees the spawn: no, attacking it: no
    spawn tuning 18 -> viewer tuning 3011, band [10..90] -> level 11, hp x0.110, dmg x0.129, armor x0.613, base kill XP 61
```

* **A/B**: same guid, two levels, two projections (12 and 59) with their bands; the per-target
  damage multipliers (0.158 vs 2.448) and the XP formula's per-viewer base (75 vs 292) are the
  numbers from two different-level bots.
* **C**: the viewer's `CtrOptions->ConditionalFlags` is what moves the band — `flags[0] 1` →
  tuning 3011 → `[10..90]`, `flags[0] 0` → tuning 18 → `[10..30]` — printed together with
  `chromieTimeExpansionId` (16 vs 0).
* **D**: the update payload a viewer's client receives (built through
  `Creature::WriteUnitDataUpdateForViewer` → `UF::UnitData::WriteUpdate`, the same call and
  per-viewer filtering the production block uses) is byte-different per viewer: the
  `Level`/`EffectiveLevel` dwords `0c 00 00 00` vs `3b 00 00 00`, and the band words
  `0a .. 5a` vs `0a .. 1e`.
* **E**: `RestartCount` 0 for worldserver/bnetserver/db, 20 pool bots questing (~120
  `attacking '<mob>'` lines in the session), `apply-patches.sh --check` OK, `work.sh status` clean on
  `bots` with 73 published patches.

**Gaps, recorded:**

* **One health pool.** A spawn has a single `MaxHealth`/`Health`, so the per-viewer level exists
  only as a projection: health percentages are shared, and the client of a low-level viewer sees a
  high-level creature's health bar. `GetHealthMultiplierForTarget` (the per-attacker damage-taken
  factor) is what makes combat correct; per-viewer health would need a per-viewer health model the
  core does not have, and faking the field was explicitly out of scope.
* **The ported `ConditionalFlags` are one bit, so two *different* campaigns resolve the same band.**
  `Player::SetChromieTimeConditionalFlags` sets bit 0 for any timeline, and
  `ConditionalContentTuning.RedirectEnum` only redirects on that bit, so a Cata-timeline player and a
  DF-timeline player get the same redirect target (3011 for tuning 18) — the difference item 45
  promises is per *level* (and timeline vs no timeline), not per campaign. Recorded rather than
  papered over; making it per campaign means encoding the timeline in `ConditionalFlags`, which is a
  change to the Chromie Time port (patch 0065), not to this item.
* **A per-campaign (or rolled-back) band cannot be observed for `Delta`/`MaxHealth`**, and the
  numbers above come from one spawn with `ScalingLevelDelta = 0`; a spawn with a non-zero delta
  would add that constant to every viewer equally (it is per spawn by design, as in retail).
* **The generated files are hand-edited.** `UpdateFields.h`/`UpdateFields.cpp` carry an "automatically
  generated" header; the four new `ViewerDependentValue` tags and their call sites are hand-written,
  because the generator (out of tree) has no "viewer dependent" attribute for these fields. A future
  regeneration would drop the tags and fail to compile (the specializations in the hand-written
  `ViewerDependentValues.h` would name a missing tag) rather than silently regress.
* **B has no raw combat-log line.** The framework logs no per-hit damage and no per-kill XP, so B is
  shown through the core's own per-target factors for both viewers (the functions the combat and XP
  paths call) rather than through damage numbers scraped from a log.
* `_checkPathLengths` spline warnings still appear for long bot paths (94 in the session log, mostly
  from the test teleport into Stranglethorn and the pool's chase paths): pre-existing, unrelated to
  this change (patch 0072's `BOT_APPROACH_RANGE` exists because of them).

**Test state**: `Dallin` (level 10, map 0 at (-8871.6, -122, 81), `chromieTimeExpansionId = 0`) and
`Bruce` (level 12, map 0 at (-9475.9, 64.1, 56), `chromieTimeExpansionId = 0`) are parked
(`enabled = 0`) in their original state; `Bot.AutoLogin.Min/Max` are untouched (20/40).

**Re-verified 2026-09-27 (independent pass, no code changed).** Run on a slice stack
(`./stack.sh new scaling45 --bots 2`, branch `slice/scaling45` off `bots`); the mechanism is the same
source as the live build — `git diff 110a8834f0..b9907601fc` over `Creature.cpp`, `Creature.h`,
`ViewerDependentValues.h`, `UpdateFields.h/.cpp` and `cs_bots.cpp` shows no change to the viewer
half. Four viewers parked on **one** spawn — `Creature-0-1-0-0-682-0000000591` (Stranglethorn Tiger,
entry 682, spawn level 30, tuning 18), map 0, no phase difference, all four in the same timeline
(record 16, `flags[0] 1`):

| viewer | level | resolved tuning | band | projected level | hp / dmg / armor × | payload `Level` |
|---|---|---|---|---|---|---|
| Havoctest | 60 | 3011 | [10..90] | **60** | 4.024 / 4.382 / 6.910 | `3c 00 00 00` |
| Everard | 25 | 3011 | [10..90] | **24** | 0.768 / 0.734 / 0.923 | `18 00 00 00` |
| Levelbot | 25 | 3011 | [10..90] | **25** | 0.814 / 0.781 / 0.935 | `19 00 00 00` |
| Haiden | 12 | 3011 | [10..90] | **12** | 0.140 / 0.158 / 0.639 | `0c 00 00 00` |

Re-running the command with the arguments swapped printed the same guid and the same two levels, and
the 25-byte block differs only in the two level dwords. **Negative control**: three level-18 viewers
(`Hadrian`, `Jonah`, `Raiford`), same timeline, one spawn (`…682-0000000579`) → all **18**, with
byte-identical payloads. **Viewer-side band toggle**: `.bots chromietime Havoctest off` took
`flags[0]` to 0, the resolved tuning from 3011 back to **18**, the band from [10..90] to **[10..30]**,
and the projection from 60 to **30** (hp/dmg/armor exactly 1.000) while the level-12 viewer stayed in
the timeline at 12 — the flags-0 case reproduces the pre-patch spawn band exactly. Console-free
evidence, two bots on one guid in the ordinary quest loop:

```
Bot 'Furybot' attacking 'Kurzen Jungle Fighter' (entry 937, guid Creature-0-1-0-0-937-0000000187, level 30 (for this bot 20), bot level 20)
Bot 'Jonah'   attacking 'Kurzen Jungle Fighter' (entry 937, guid Creature-0-1-0-0-937-0000000187, level 30 (for this bot 18), bot level 18)
```

**New caveat the control exposed.** `ScalingPlayerLevelDelta` is per *viewer* and derived from that
viewer's XP (`Player::SetXP`, `Player.cpp:2131-2141`: `-1` while `xp < NextLevelXP/2` and the level is
under the cap), so an equal-level pair is only a clean control when both viewers' deltas agree: the
two level-25 viewers above were shown 24 and 25, and the same bot at level 17 (`Nolen`) was shown 17
for two `Skeletal Warrior` spawns and 16 for a third two minutes later (20:29:37 → 20:31:38, bot
level 17 in all three lines). Per-viewer input, not a defect of the projection.

**Cost, measured on the same dataset.** 196 022 of 262 603 spawns (74.7 %) resolve a
`creature_template_difficulty` row with a tuning, so the viewer branch is the common path rather than
an exception. It adds no packet, no copy and no allocation: the map already builds one `UpdateData`
per receiving player (`Map::SendObjectUpdates`), the four fields are serializer-time substitutions
(`UpdateFields.cpp:1044-1048`, in **both** `WriteCreate` and `WriteUpdate`), and the block is 25
bytes for every viewer. The per-creature band cache holds one entry per distinct redirected tuning
(one entry here; dropped in `ApplyLevelScaling`).

→ `AGENTS.md` *Per-viewer creature scaling*.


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



## Shipped: item 51 — one maintained client-data (DB2/WDC5) reader (2026-09-26)

`dev-tools/wowdb2/` is the project's DB2 reader, plus the oh-my-pi tool `.omp/tools/wow_db2.ts`.
Requested and designed in *51*; this is what landed and what it proves.

**What it is.** `wowdb2/wdc5.py` mirrors `DB2FileLoader.cpp`: both physical layouts (regular
fixed-size records *and* the sparse catalog layout `ItemSparse.db2`/`Spell.db2` use), all five
column compressions (none, immediate, signed-immediate, common-data, pallet, pallet-array), the
packed-data area, the string storage (a distance from the field in the regular layout, an inline
NUL-terminated string in the sparse one), the id table (including the loader's broken-table
`MinId + offset` repair), the record-copy table (keyed by **id**, bounded by `MaxId + 1` — the
index-table size `DB2Store` passes in) and the parent lookup. `wowdb2/tables.py` is **generated** from
`trinitycore/.../DB2Metadata.h` + `DB2LoadInfo.h` by `gen_tables.py`, so the core's metadata stays
the single source of truth; every file is validated against its layout on open with the exact check
`DB2FileLoader::LoadHeaders` performs (`TotalFieldCount + (1 when the parent id is not in the file)
== FieldCount`, plus the layout hash and the file's own field count). CLI:
`dev-tools/wowdb2/bin/wowdb2 {tables,fields,get,find,item,quest,check}`.

**The answer that started it.** `wowdb2 quest 26353`:

```
quest 26353 client-data starters:
  item 1357     Captain Sanders' Treasure Map            ItemSparse.StartQuestID
```

so the item link no longer has to come from the comment in
`local_sql_fixes/world/2026_09_26_01_world_quest_relations.sql`. `wowdb2 item 1357` gives
`Display "Captain Sanders' Treasure Map"`, `OverallQualityID 1`, `Item.ClassID 12` (Quest),
`StartQuestID 26353` — cross-checked against the running server
(`TC> 1357 - Captain Sanders' Treasure Map`).

**The acceptance's literal chain does not exist in this client build** (measured, and pinned by a
test so a future build says so): `ItemXItemEffect` has **no** row with `ItemID = 1357`, and no
`SpellEffect` row anywhere in the file has `Effect = 150` (SPELL_EFFECT_QUEST_START) with
`EffectMiscValue1 = 26353`. Item 1357's quest link is `ItemSparse.StartQuestID`; the
SPELL_EFFECT_QUEST_START machinery the acceptance describes was proven on real rows instead:
`ItemXItemEffect(ItemID=127003) → ItemEffectID 25501 → ItemEffect.SpellID 185907 → SpellEffect
(Effect=150, EffectMiscValue1=38443)` = "Liadrin's Scouting Report" starts quest 38443
(`wowdb2 quest 38443` reports it through both mechanisms, and reports that quest 1357's item starts
it through `StartQuestID` only).

**Independent validation (the reader vs the server's own decode).** SELECT-only cross-checks against
the hotfix mirror the running worldserver built from the same files:

| table | rows compared | result |
|---|---|---|
| `hotfixes.item_effect` | 13 (all cached rows, incl. 4 that only exist via record copies) | 13/13 equal on all 9 fields |
| `hotfixes.item_x_item_effect` | 7 | 7/7 equal (id table, `ItemEffectID` column, `ItemID` parent lookup) |
| `hotfixes.item_sparse` | 563 | 561 equal on name/quality/item level/StartQuestID; the 2 absent ids (208392, 242709) are not in `ItemSparse.db2` at all — hotfix-only rows |
| `hotfixes.item` | 561 | 561/561 equal on class/subclass/inventory type/icon |

**Compilers re-pointed, byte-identical.** `compile_rotations.py` and `compile_gear.py` now read
through the package and their local reader is deleted (`compile_classcodex.py` never decoded DB2 —
it consumes the compiled `rotations.sql`, so the "three ad-hoc readers" were one reader with two
consumers). Re-running the pre-change compilers (from `git show HEAD:...`) and the new ones into the
same output directory:

```
$ diff <before>/rotations.sql <after>/rotations.sql            # identical
$ diff <before>/rotations_utility.sql <after>/...              # identical
$ diff <before>/rotations.json <after>/rotations.json          # identical
$ diff <before>/gear.sql <after>/gear.sql                      # identical
$ diff <before>/gear.json <after>/gear.json                    # identical
$ diff <before>/stdout.txt <after>/stdout.txt                  # identical (both compilers)
$ compile_gear.py --check                                      # exit 0, "classes: 13, rulesets: 53,
                                                               #  stat rows: 565, item-type rows: 411"
$ compile_classcodex.py ...                                    # report + draft byte-identical
```

**Tests** — `python3 -m unittest discover -s dev-tools/wowdb2/tests` (15 tests, OK): the quest/starter
answers, the item lookup (3 ids cross-checked against `.lookup item id` plus 4 against the hotfix
mirror), the layout drift check for all 14 tables **plus a negative case** (a wrong field count or
layout hash must raise) and `gen_tables.py --check`, and the compilers' client-data reads (recorded
values from the pre-re-point reader) with all three compilers running end to end.

**Decode problems solved along the way** (each with the DB2 feature that caused it): `ItemSparse`
is a **sparse** file (`flags & 0x1`) — fixed-size record walking cannot read it, which is why it "did
not decode at all"; `ItemEffect`/`Item`/`SpellEffect`/`ItemXItemEffect` have **no in-file id column**
(`IndexField == -1`), so their row id comes from the id table (the ad-hoc reader keyed them by file
column 0 and got the wrong number); `ItemXItemEffect`'s item id comes from the **parent lookup**;
compressed values must be **narrowed to the declared type** (a pallet-compressed `Charges` reads
`-1`, not `0xFFFF0000`) because `RecordGetVarInt<T>` memcpys only `sizeof(T)` bytes; rows inside
**encrypted TACT sections** are absent, exactly as on the server (the ad-hoc reader counted them).

**Not verified in-session:** the oh-my-pi tool `.omp/tools/wow_db2.ts` is discovered by omp's
filesystem scan of `.omp/tools/*.ts`, which happens at session start — it could not be *called* in
the session that wrote it. What was verified: the module's shape against `omp://custom-tools.md` (a
`export default` factory, `pi.zod` schema, `pi.exec` to the CLI, deterministic `details`,
`loadMode: "essential"`), that every command the tool can build is exercised by the CLI tests above,
and that the CLI path it executes (`dev-tools/wowdb2/bin/wowdb2`) is the same one the compilers
import.

---

## Session append 2026-09-26 (patch 0074): the ledger's reward path, give-up path, gate list and kind

(Appended at the end of the file: the blocks above are other sessions' write-ups and this session
appends rather than reorders them. The full write-up is `ROADMAP.md` item 56 and item 47.)

### 47. Every created character carries weekly auto-push quest 55660 "Time Trials" — ✅ filtered 2026-09-26 (patch 0074)

The bot framework no longer triages it: `BotMgr::RecordQuestProblem` refuses any quest the core
auto-pushes (`Quest::IsAutoPush()`), logged once per quest, so 55660 cannot reach the work list
whatever a guide does. The remaining half of the item is a *data* decision (a weekly the core hands
out and completes by itself, with no ender in this world DB), still the user's call.

```
2026-09-26 16:36:12 startup, targeted test
Not recording a quest defect for 55660 ('Time Trials'): the core auto-pushes it at login (FlagsEx AUTO_PUSH), so no guide runs it and it has nothing to be turned in at
Quest defect (quest 999999, reason guard_test, kind quest, race 0, class 0, guide 'guard-test' step 0): auto-push guard test: an ordinary quest defect
mysql> SELECT COUNT(*) FROM characters.bot_problematic_quests WHERE quest_id = 55660;
0
mysql> SELECT COUNT(*) FROM characters.bot_problematic_quests p JOIN world.quest_template q ON q.ID = p.quest_id WHERE q.FlagsEx & 0x04000000;
0
```

### 56. The triage ledger's reward path, give-up path, gate list and document kind — ✅ done 2026-09-26 (patch 0074)

* **`reward_rejected`** (new reason key): a reward the core refused. The detail names the gate.
  ```
  Bot 'Dyrius' step 91 (turnin) quest 35: reward refused (the reward source 'Deputy Rainer' (Creature-0-1-0-0-963-0000001474) does not have quest 35 involved (no creature_questender / gameobject_questender row for it))
  Bot 'Morlune' step 614 (turnin) quest 26780: reward refused (the reward source 'Ghaliri' (Creature-0-1-0-0-44021-0000000885) does not have quest 26780 involved (no creature_questender / gameobject_questender row for it))
  mysql> SELECT quest_id, reason, race, class, detail, occurrences FROM characters.bot_problematic_quests WHERE reason='reward_rejected';
  35    reward_rejected 1 1 the reward source 'Deputy Rainer' (Creature-0-1-0-0-963-0000001474) does not have quest 35 involved (no creature_questender / gameobject_questender row for it); guide point (-9610, -1033) is 1723 yd away  2
  26780 reward_rejected 1 5 the reward source 'Ghaliri' (Creature-0-1-0-0-44021-0000000885) does not have quest 26780 involved (no creature_questender / gameobject_questender row for it); guide point (-12839, -429) is 8 yd away  1
  ```
  A successful turn-in of the *same* quest is unaffected (both from the same code path, minutes
  apart - the success has no row):
  ```
  Bot 'Jayson' turned in quest 35 (quest level 16, bot level 16, 280 xp)
  ```
* **Give-up rows**: `RecordObjectiveDefect` is the one writer for "this quest's objectives credited
  nothing", used by the step watchdog and both give-up paths; the lines report the row.
  ```
  Bot 'Conjurus' giving up on quest 26616 after 3 rewind(s) with no objective progress (objective total 0): the ledger row is 'objective_no_credit'; moving past its steps
  Bot 'Trailbot' giving up on quest 26779 after 3 rewind(s) with no objective progress (objective total 2): the ledger row is 'objective_no_credit'; moving past its steps
  mysql> SELECT quest_id, reason, problem_type, race, class, detail, occurrences, first_seen FROM characters.bot_problematic_quests WHERE quest_id=26616;
  26616 objective_no_credit quest 1 1 objective total 0 at the give-up after 3 rewind(s)  1  2026-09-26 16:45:03
  ```
* **Every gate named** (the 26215 test case):
  ```
  Bot 'Dallin' step 27 (accept) quest 26215: cannot take the quest: dependent previous quests 26214 (none), 26213 (none); exclusive group -26213 is each-from-all, so the core demands every member rewarded: 26214 (none), 26213 (none)
  Bot 'Dallin' declining quest 26215 (dependent previous quests 26214 (none), 26213 (none); exclusive group -26213 is each-from-all, so the core demands every member rewarded: 26214 (none), 26213 (none)); skipping its steps
  mysql> SELECT detail FROM characters.bot_problematic_quests WHERE quest_id=26215 AND reason='quest_declined' AND class=4;
  dependent previous quests 26214 (none), 26213 (none); exclusive group -26213 is each-from-all, so the core demands every member rewarded: 26214 (none), 26213 (none)
  ```
* **`problem_type`** written by the same writer (`quest` on every row above): the ledger can carry
  item 49's dungeon defects without a rename or a key change
  (`sql/updates/characters/master/2026_09_26_01_characters.sql`).

**Follow-up (same day): the generator's name mapping, and `LFGDungeons`.** Item 49's table was
*not* queryable — `wowdb2 find LFGDungeons --where TypeID=6` answered `no layout for table`. Root
cause: `gen_tables.py` inferred the metadata name from the DB2 **file name**
(`<File>Meta`/`<File>LoadInfo`), but the file is `LFGDungeons.db2` while the core's metadata is
`LfgDungeonsMeta` / `LfgDungeonsLoadInfo`; every such spelling difference was silently dropped. Fix
(not a hand-add): the generator now *discovers* its tables from the store declarations in
`DB2Stores.cpp` (`DB2Storage<Entry> sX("File.db2", &LoadInfo::Instance)`), which is the only place
that ties a file to its metadata, and takes the metadata name from the `LoadInfo` body itself —
**374 tables** now (`wowdb2 check`: 374/374 ok, exit 0; the check runs in ~11 s). Files the core does
not load through a store are listed in `EXTRA_FILES` with a reason (`Spell`: metadata but no
`DB2LoadInfo`; `AssistedCombat`/`AssistedCombatStep`: read by the rotation compiler). One more
format fix fell out of it: a few extracted files declare their fields but ship **no column
metadata** (`SpellItemEnchantmentCondition.db2`: 6 fields, 0 records, `ColumnMetaSize = 0`), which
`DB2FileLoader` tolerates (`if (_header.ColumnMetaSize)`) — the reader now mirrors that guard, and
the layout check runs before the physical parse so a bad file reports drift instead of a parse error.

Item 49 / 52's fact, proven with the CLI:

```
$ dev-tools/wowdb2/bin/wowdb2 find LFGDungeons --where TypeID=6 | wc -l
67
$ dev-tools/wowdb2/bin/wowdb2 find LFGDungeons --where TypeID=6 | head -1
258 Name=g Crusade Dungeon TypeID=6 Subtype=1 Faction=-1 ... MapID=-1 DifficultyID=1 ... Flags1=67 Flags2=528
# every one of the 67: distinct MapID = {-1}; distinct DifficultyID = {0,1,2,11,12,17,24,38,39,40}
$ dev-tools/wowdb2/bin/wowdb2 find LFGDungeons --json | (TypeID histogram)
  TypeID 0      4
  TypeID 1   1521
  TypeID 2    155
  TypeID 4     59
  TypeID 6     67
```

so the 67 random records exist, carry a difficulty, and are unloadable only because `MapID` is -1
(the `GetMapDifficultyData(-1, difficulty)` miss that empties the pool). Pinned by
`dev-tools/wowdb2/tests/test_answer_lfg_random_pool.py` (CLI row count, histogram, MapID) and by a
store-discovery test in `test_layouts_drift.py`; the full suite is 20 tests, OK. The compilers were
re-verified byte-identical after all of this.

### 58. Per-slice stacks - parallel agents without shared-resource serialization (built 2026-09-26)

**Design**: `ROADMAP.md` item 58 (the four shared resources that forced one-at-a-time work, the btrfs
cost math, the topology). **Built**: this entry.

| artefact | what it does |
|---|---|
| `stack.sh` | `template` / `new` / `list` / `live` / `status` / `logs` / `console` / `exec` / `db` / `bots` / `up` / `down` / `rm [--all]` - a slice's whole lifecycle |
| `stacks/compose.slice.yml` | the compose override: distinct container names, **`ports: !reset []`**, per-stack bind mounts, `data/` + `local_sql_fixes/` + `tdb/` **read-only**, 512 MB DB pool, bnetserver behind a `bnetserver` profile |
| `stacks/<slice>/` (gitignored) | the git worktree (`tree/`, branch `slice/<slice>`), reflinked `mysql/`, `configs/`, `logs/`, `deploy/`, `.env`, `README.md` |
| `dev-loop.sh --stack <name>` | the incremental loop pointed at a slice's worktree + containers + deploy dir (own builder container, **shared** ccache); skips a target container that does not exist (a slice has no bnetserver) |
| `work.sh integrate [branch...]` | replays `slice/*` branches onto `bots` in order and publishes the series once - **parallel implementation, serial integration** |
| `work.sh promote [--check]` | rebuilds the image from the series tip and re-stands the **live** stack (the only one publishing ports), reporting drift before and after |
| `docs/dev-stacks.md` | usage guide: topology, commands, the subagent workflow (stand up -> change/build/deploy -> monitor -> tear down), resource notes, caveats |

**CoW, measured.** `stack.sh template` reflink-clones the live datadir; a slice's clone then cost
**1 % of its size from the filesystem** (`mysql: .../mysql (1% of its 5 GiB came from the filesystem -
the rest is shared with the template)`). `cp -a --reflink=always` cannot silently fall back, so its
exit status is the primary proof and the `df` delta is the reading.

**Verified end to end** (`slice-smoke`, 2026-09-26):

```
=== Creating stack 'slice-smoke' ... ===
  worktree: stacks/slice-smoke/tree (slice/slice-smoke @ a50ae6262d)
  mysql: stacks/slice-smoke/mysql (1% of its 5 GiB came from the filesystem - the rest is shared ...)
  WorldServerPort = 0 / Bot.AutoLogin.Min = 2 / Bot.AutoLogin.Max = 4
  waiting for wow-slice-smoke-db to be healthy ok
  waiting for wow-slice-smoke-worldserver to initialize ok          (~15 s)
  binary: TrinityCore rev. a50ae6262d95 ... (bots branch)   bots online: 4
ports on the slice: []      # the live stack kept 8086/8185/1119/8181/3307
```

**The loop inside a slice, and the identity stamp** (`slice-smoke`, second cycle): `build: 5s` ->
`worldserver: deployed to wow-slice-smoke-worldserver (48M)` -> `ready again after 23s`, i.e. **28 s** per
changed translation unit against **99 s** for the first cold cycle in a fresh worktree (cmake configure
plus a full compile through the shared ccache). The deployed binary reports
`TrinityCore rev. a50ae6262d95+ ... (slice/slice-smoke branch)` - commit, dirty marker **and** the
slice's own branch name, which is the identity guarantee every piece of evidence in this repo rests on.
Two further defects had to be fixed for that: (5) a worktree's `.git` is a *file* pointing into the main
repository's `.git/worktrees/<name>`, which the builder did not mount, so `genrev` stamped
`unknown 1970-01-01 (Archived)` - the builder now mounts that git dir read-only and recreates itself when
its mounts predate the fix; (6) with that mount read-only git tries to refresh the worktree index and the
revision loses its `+`, so the builder runs with `GIT_OPTIONAL_LOCKS=0`. `stack.sh rm` also removes the
slice's builder container and its build volume (the shared ccache volume deliberately stays). Teardown
after the run left no containers, volumes, stack directory or `slice/*` branches, and the live stack was
intact with its 20 bots throughout.

`work.sh integrate` was verified in a throwaway clone (`stacks/_itest`, removed again): two fake slice
branches replayed onto `bots` in order (`9df60ad537 -> a9b9a8c800 -> a50ae6262d`), the series
re-published (74 -> 76 patches, each named after its slice commit), `apply-patches.sh --check` reported
*OK: series applies cleanly to origin/master*, and the real `patches/` was untouched (74).

**Four real bugs the build found, all fixed:** (1) the MySQL datadir is uid 999 with mode-700
subdirectories, so the host user cannot read it - every datadir operation now runs as root inside a
throwaway container over the same bind mount (`COPY_IMAGE` + `root_run`/`copy_reflink`/`root_rm`), and
the earlier "`mysql/` is 1.5 GB" figure was that permission failure misreading `du`: it is **5.4 GB**;
(2) a `set -e` exit inside `stack.sh template` left the source stack's db **and** worldserver stopped -
an EXIT trap now always brings them back; (3) relative bind paths in the override need a leading `./`
or compose reads them as *named volumes* (`refers to undefined volume stacks/<name>/configs`), and the
inherited bnetserver collides with the live stack's container name - now profile-gated per stack;
(4) `work.sh`'s dispatch is a top-level `case`, so `local` is illegal there (the first
`promote --check` proved it).

### 52. `stefalwow/`'s `LFG_TYPE_RANDOM` exemption, and the lock-map guard it needs — ✅ done 2026-09-26 (patch 0075)

**The design the fork had, ported as it stands.** `LFGMgr::LoadLFGDungeons` gated every record on
`sDB2Manager.GetMapDifficultyData(dungeon->MapID, Difficulty(dungeon->DifficultyID))`, and all 67
`LFG_TYPE_RANDOM` rows carry `MapID = -1` (the DB2 field is `int16`, so `LFGDungeonData::map` is
`4294967295`) with no `MapDifficulty` row for that id — so the random pool was empty for every viewer,
which is why Chromie Time's LFG timeline mask had nothing to filter. The fork's whole policy difference
is that one line; it is now ours (patch 0075, two hunks, no data and no config):

* `LFGMgr.cpp:203` — `if (dungeon->TypeID != LFG_TYPE_RANDOM && !sDB2Manager.GetMapDifficultyData(...)) continue;`
* `LFGMgr.cpp:1756-1764` — the two `DisableMgr` checks **and** `sInstanceLockMgr.FindActiveInstanceLock`
  inside `if (dungeon->map != uint32(-1)) { ... }`.

**Why the second hunk is mandatory.** `LoadLFGDungeons` inserts *every* loaded record into
`CachedDungeonMapStore[0]` (the `type != LFG_TYPE_RANDOM` guard only keeps random ids out of
`[group]`), and `GetLockedDungeons` iterates `GetDungeonsByRandom(0)` = that set, calling
`FindActiveInstanceLock(guid, { dungeon->map, Difficulty(dungeon->difficulty) })`; the brace-init
constructs `MapDb2Entries`, whose `Map(sMapStore.AssertEntry(mapId))` (`InstanceLockMgr.cpp:74-76`)
asserts in `DB2Store.h:82` (`ASSERT(record != nullptr, "LookupEntry(%u)", id)`), and `ASSERT` is live
here (no `PERFORMANCE_PROFILING` in `docker/Dockerfile.trinitycore`). Hunk 1 alone therefore put 67
records with `map = 4294967295` into that loop: **any session holding
`RBAC_PERM_JOIN_DUNGEON_FINDER` opening the finder (`CMSG_DF_GET_SYSTEM_INFO` →
`SendLfgPlayerLockInfo` → `GetLockedDungeons`) or joining aborts the worldserver**. The two
`DisableMgr` lookups cannot assert (plain map lookups), but their `DISABLE_TYPE_MAP` branch dereferences
`sMapStore.LookupEntry(entry)` without a null check, so `map = -1` is kept out of them too — the same
single site the fork guards.

**Every other `dungeon->map` use of the loaded set was audited and left alone, because a random record
cannot reach it**: the areatrigger/coordinate block already exempts random (`LFGMgr.cpp:256`);
`GetCompatibleDungeons`' own `MapDb2Entries` (`:844`) only sees the ids of the set `JoinLfg` passes,
which expands a random category through `GetDungeonsByRandom` first (and no random row has
`GroupID = 0`, so that lookup can never return the whole `[0]` set); `TeleportPlayer`,
`GetDungeonMapId`, `FinishDungeon` and `inLfgDungeonMap` only see the concrete dungeon a finished
proposal stored; `GetAccessRequirement(map, difficulty)` is a plain `_accessRequirementStore` lookup.

**Live evidence** (20-bot pool, `trinitycore/` @ 0074 + this change; the console was
`printf 'cmd\n' | timeout 25 script -qec "docker attach wowmidnight-worldserver" /dev/null`; the probe
that printed these lines was a temporary read-only `.lfg probe|sysinfo|join|proposal|restore` command
set, deleted before publishing — the published patch is LFGMgr.cpp only, and `git diff` after the
deletion showed exactly the two hunks):

* **The gate.** `db2 rows 1899 randomRows 67 randomRowsWithMapDifficulty 0 nonRandomDroppedByGate 230`,
  and the loaded set `store all 331 store random 0` → **`store all 398 store random 67`**.
* **No abort on the path that used to abort.** `SendLfgPlayerLockInfo(Trailbot)` — the body of
  `CMSG_DF_GET_SYSTEM_INFO`'s `Player` branch — on a session with
  `joinPerm yes` (the bot accounts are sec level 0, whose default RBAC permission `195` links
  `6 Join Dungeon Finder`): `[lfgprobe] SendLfgPlayerLockInfo(Trailbot) begin` /
  `[lfgprobe] SendLfgPlayerLockInfo(Trailbot) returned`; afterwards `RestartCount = 0` for
  worldserver/db/bnetserver and `Bot pool: active, 20 enabled of 26 rostered, 20 online, 0 loading`.
* **The pool is non-empty, and 2350 is unlocked.** For a level-20 Dragonflight-timeline bot
  (`chromieMask 0x200`, `expansion 11`):
  `pool chromieMask 0x200 count 2: 2350(entry 100665646 type 6 map 4294967295 group 172 exp 9 tuning 2155 seasonal no cache 0) 3143(entry 100666439 type 6 map 4294967295 group 44 exp 9 tuning 6052 seasonal yes cache 3)`.
  `3143` is a *seasonal* category and `GetLockedDungeons` reports it `status 1031`
  (`LFG_LOCKSTATUS_NOT_IN_SEASON`), so **2350 is the one joinable category**; for `2350` the lock map
  says `random2350Entry 100665646 random2350Locked no` — absent, i.e. **unlocked, not
  `HAS_RESTRICTION`**. With no timeline (`chromieMask 0x0`) the same viewer is offered **39**
  categories (`258 … 3354`) instead of none.
* **No regression for real ids.** The lock map grew 331 → 397 entries; comparing id → status for the
  331 ids present before the change: **0 changed status, 0 disappeared**; the **66 additions are all
  `type 6`** (64 `HAS_RESTRICTION`, 1 `TOO_LOW_LEVEL`, 1 `NOT_IN_SEASON`). Those 66 are exactly the
  records that now take the guarded branch instead of `FindActiveInstanceLock(4294967295, …)`.
* **Bot placement.** `JoinLfg(bot, roles | PLAYER_ROLE_LEADER, {2350})` is **refused**:
  `Player-1-00000006 joining with 1 members. Result: 34, Dungeons:` (`34` = `LFG_JOIN_NO_SLOTS`) with
  `stateAfter None` — see the gap below. A five-bot queue on the single concrete member does fill
  (`Furybot` 3 = tank|leader, `Hadrian` 5 = healer|leader, `Alden`/`Trailbot`/`Morlune` 9 = damage|leader):
  `join … stateAfter Queued selectedAfter: 2356(entry 2356 type 1 map 2519 group 172 exp 9 tuning 2937 …)`
  ×5, then `proposal id 4 dungeonId 2356 rawId 2356 state 0 players 5` — `2356` is one of the three
  ids this item predicted. A category join *does* expand when its group has cache members: with the
  timeline cleared (`.bots chromietime Trailbot off`; the framework's auto-enter put ct 16 back by
  itself), `JoinLfg(Trailbot, 3, {258})` → `stateAfter Queued selectedAfter: 258(entry 258 type 6 map
  4294967295 group 1 exp 0 tuning 825 seasonal no cache 31)`. All five bots were restored
  (`restore … stateAfter None selectedAfter 0`), and `characters.lfg_data` holds 0 rows.

**Gap found here, recorded not fixed (it is data, and this item added none): the Dragonflight
categories are offered but cannot be queued.** `GetDungeonsByRandom(2350)` is `cache 0`, because all
11 concrete members of group 172 are dropped from `CachedDungeonMapStore` by the *areatrigger* step,
not by this gate — `LoadLFGDungeons` logs one line per record and the world DB has no
`areatrigger_teleport` row for their maps:

```
$ grep -E "Id: (2332|2350|2356|2361|2362|2364|2366|2368|2385|2390|2403|2502)\)" logs/worldserver/DBErrors.log
Failed to load dungeon Vault of the Incarnates (Id: 2390), cant find areatrigger for map 2522
Failed to load dungeon The Nokhud Offensive (Id: 2368), cant find areatrigger for map 2516
Failed to load dungeon Neltharus (Id: 2356), cant find areatrigger for map 2519
Failed to load dungeon Ruby Life Pools (Id: 2361), cant find areatrigger for map 2521
… 11 lines for maps 2451/2515/2516/2519/2520/2521/2522/2526/2527/2549/2569
```

so this item's blast-radius estimate ("3 concrete dungeons placeable at level 20: 2356/2361/2368")
was measured on `LfgDungeonStore`, and the cache is the stricter set. Item 49's next step therefore
needs those 11 rows (an areatrigger or `lfg_dungeon_template` row per map), which is data work and out
of scope here; the same step also still has to accept that the 10 seasonal/TW categories stay
`NOT_IN_SEASON` (`IsSeasonActive` knows only holidays 285-288) and that 62 of the 67 categories have no
reward row. What this patch *does* prove is that the absence is data, not code: a category whose group
has cache members (258 → `cache 31`) queues normally.

### 57. `_checkPathLengths() failed` - the collapsed path end and the near-coincident interior points — ✅ done 2026-09-26 (patch 0076)

**Why it matters.** `MoveSplineInitArgs::_checkPathLengths()` (`MoveSpline.cpp:287`) rejects the
**entire** spline when any segment inside it is shorter than 0.1 yd
(`(path[i + 1] - path[i]).squaredLength() < 0.01f`, for `i` in `1 .. n - 2` - the *final* segment is
checked, the first one is not, which is why a 2-point path is always safe), and
`MoveSplineInit::Launch()` (`MoveSplineInit.cpp:158`) answers that with `return 0` **before sending
anything**: the unit does not move that tick, the movement generator cannot see the failure, and the
point generator is left installed but motionless. Patches 0032 (retry the approach) and 0072
(`BOT_APPROACH_RANGE`) exist to work around exactly this symptom.

**What was wrong, measured.** First 6 minutes after a restart of the previous build:

```
$ docker logs --since 2026-09-26T17:24:03Z --until 2026-09-26T17:30:03Z wowmidnight-worldserver \
    2>&1 | grep -c _checkPathLengths
755                      # 734 creature + 19 bot + 2 of the diagnostic's own replays
```

from **80 distinct units**, dominated by whole spawns repeating (`Creature-0-1-0-0-688-0000000144` 45x,
`43923-000000001B` 42x, `45614-0000001311` 41x, `43923-0000001C6E` 38x, `1150-0000000431` 38x), with the
per-minute profile `17:10 37 · 17:11 49 · 17:12 261 · 17:13 322 · 17:14 221 · 17:15 45` (the line is
bursty - it follows the pool's aggro phase - so only matched windows compare).

**It is not a DB waypoint defect**: all eight entries that dominate the flood (588 Bloodscalp Scout,
595 Bloodscalp Hunter, 687 Jungle Stalker, 937 Kurzen Jungle Fighter, 942 Kurzen Witch Doctor, 1150
River Crocolisk, 43923 Forlorn Spirit, 45614 Anguished Spirit) have `movementType = 0`
(`IDLE_MOTION_TYPE`) for every one of their **163** spawns, so their splines cannot come from
`WaypointMovementGenerator` node lists - they come from the combat generators, i.e. `PathGenerator`.

**Two producers, both in `PathGenerator`, both reproduced live** (a temporary diagnostic dumped every
rejected spline and every collapsed shortening; deleted before publishing):

| # | producer | count in the window | example |
|---|---|---|---|
| 1 | `ShortenPathUntilDist` moves the path end onto its predecessor when the too-far vertex sits at the `dist` boundary | 714 collapses (`kind=tail`) | `Creature-0-1-0-0-45614-0000000019` chasing a target 3.65 yd away: final segment **0.0811 yd**, and the same build then rejected it (`size=4 offender=2 kind=tail seg2=0.006570`) |
| 2 | the smooth-path walker appends two points within rounding distance (off-mesh entry at `PathGenerator.cpp:929` then `:943`, or `NormalizePath()` snapping two heights) | 40 live (`kind=interior`) | `size=8 offender=1 kind=interior seg2=0.001856` at `(-11515.1973 -121.3451 36.2733)` ... - that segment 0.0431 yd |

**The repro is deterministic and falsifiable** (same input, same tree, only the fix differing):
pre-shortening path `(11,0,0) (10,0,0) (6,0,0)`, target `(0,0,0)`, `dist = 9.95`; `|p1-target| = 10.0000`
(too far), `|p2-target| = 6.0000`, so the endpoint is moved 0.9500 yd to `(9.9500,0,0)` - **0.0500 yd
(squared 0.002500)** in front of `p1`. Replayed through the real `ShortenPathUntilDist` and judged by the
real `MoveSplineInitArgs::Validate()`:

```
# before the fix
[pathfix_repro] case=terminal ... dist=9.9500 out=(11.0000 0.0000 0.0000) (10.0000 0.0000 0.0000) (9.9500 0.0000 0.0000) size=3 min_seg2=0.002500 spline=REJECTED
[pathfix_repro] case=interior-analytic ... out=(0.0000 0.0000 0.0000) (10.0000 0.0000 0.0000) (10.0500 0.0000 0.0000) (20.0000 0.0000 0.0000) size=4 min_seg2=0.002500 spline=REJECTED
# after the fix
[pathfix_repro] case=terminal ... out=(11.0000 0.0000 0.0000) (10.0000 0.0000 0.0000) size=2 min_seg2=1.000000 spline=ACCEPTED
[pathfix_repro] case=interior-analytic ... out=(0.0000 0.0000 0.0000) (10.0000 0.0000 0.0000) (20.0000 0.0000 0.0000) size=3 min_seg2=99.000000 spline=ACCEPTED
[pathfix_repro] case=interior-live  ... out=(-11515.1973 -121.3451 36.2733) (-11511.9258 -121.9752 39.4150) (-11514.7822 -124.7753 35.9431) (-11517.6387 -127.5753 34.4558) (-11518.7041 -128.6198 34.2066) size=5 min_seg2=2.288210 spline=ACCEPTED
```

(`interior-live` is the 8-point path frozen verbatim from the live capture above: 8 → 5 points, the
near-coincident cluster at its start removed; `min_seg2=99.0` in the second line is the diagnostic's own
initial value - every remaining segment there is 1.0 yd or longer.)

**What shipped** (`0076-Bots-drop-a-collapsed-or-near-coincident-path-point-.patch`, branch `bots`
`496dafee79`): the collapsed endpoint is dropped and its predecessor becomes the path end
(`if (i >= 2 && (_pathPoints[i] - _pathPoints[i-1]).squaredLength() < 0.01f) --i;`), and
`RemoveNearCoincidentPathPoints()` compacts sub-0.1 yd consecutive points in place (no allocation; first
and last point always preserved) at the end of `BuildPointPath()` - the only site that builds a path with
more than two points, so the complete path and the `PATHFIND_INCOMPLETE` partial corridor are deduped
alike (this tree sets the INCOMPLETE flag in `BuildPolyPath` before calling there, so there is no
separate branch to patch), placed after the `_forceDestination` override so that override cannot
reintroduce a collapsed tail either.

**After** - the same 6 minute window of a fresh restart of the fixed build (`docker logs --since
2026-09-26T17:31:53Z --until 2026-09-26T17:37:53Z ... | grep -c _checkPathLengths`): **0** (from 755)
while the boundary case itself still occurs at the same rate (COLLAPSE detections 714 → 358 across 49
distinct owners) - it is now dropped instead of shipped. On the final build without the diagnostics,
`... --since 2026-09-26T17:39:17Z --until 17:45:17Z | grep -c _checkPathLengths` = **0** as well, 21 bots
online, `RestartCount = 0`, the pool questing (`Bot 'Trailbot' looted 'Lashtail Raptor' (entry 686)`,
step counters advancing). `apply-patches.sh --check`: OK (76 patches).

**How to check it again.** `docker logs --since <restart>Z --until <restart+6m>Z wowmidnight-worldserver
2>&1 | grep -c _checkPathLengths`, with the restart at the same point in the lifecycle for both builds.
Use `docker logs`, not `logs/worldserver/Server.log`: `Appender.Server` is configured with mode `w`
(`configs/worldserver.conf:4125`), so the file is rewritten whenever it is reopened and its window is not
the container's. `docker logs --since` needs the `Z` (a naive timestamp is read as local time).

**Gotchas, recorded not bundled.**

* The **74-poly cap stays**. `MAX_PATH_LENGTH`/`MAX_POINT_PATH_LENGTH` are unchanged and the comment above
  them now records why: Voidspark raised the pair to 256 for distant flight masters, routing improved
  (route_ok ~18 % → ~52 %) and the world thread froze past the 60 s `FreezeDetector` (the travel-graph
  snapshot build runs a per-node Detour probe and a 256-poly probe costs ~3.5x the A*). The
  INCOMPLETE-with-net-progress acceptance is a separate item and was not bundled either.
* `world.waypoint_path_node` carries its own near-coincident pairs: **1445** consecutive node pairs closer
  than 0.1 yd (of 163 583 nodes; **681** of 9271 paths), and **16** of those paths are flagged
  `ExactSplinePath` (`WaypointDefines.h:41`), which splines the raw DB nodes with pathfinding disabled, so
  nothing between the DB and the spline dedupes them. None of the spawns on those paths belongs to the
  entries flooding here - a small, independent, DB-content follow-up.
* `_checkPathLengths()` also sets `flags.UncompressedPath` in the same loop, so a shorter path can switch
  the packet to uncompressed; intended and unaffected by the dedupe.

## Shipped: item 54 — an item that starts a quest is a quest source (2026-09-26)

Patch **0077**. Quest 26353 ("Captain Sanders' Hidden Treasure") has neither a `creature_queststarter`
nor a `gameobject_queststarter` row: the only thing that starts it is **item 1357** ("Captain Sanders'
Treasure Map", `ItemSparse.StartQuestID = 26353`), which the core handles exactly like a creature or
gameobject giver (`Item::hasQuest` is `GetTemplate()->GetStartQuest() == questId`, `Item.h:348`; the
accept handler resolves an item guid through `TYPEMASK_UNIT | TYPEMASK_GAMEOBJECT | TYPEMASK_ITEM`,
`QuestHandler.cpp:96` -> `Player::GetItemByGuid`; `Player::CanInteractWithQuestGiver` for an item is only
`IsAlive()`). The controller never looked for one and recorded `no_starter` for it, four race/class rows,
37 hits.

**What landed.**

* `BotGuideMgr::GetQuestStarterItem(questId)` and `_questItemStarters` — the third quest -> source map
  (after creature and gameobject), built in one pass over the loaded item templates'
  `StartQuestID` in `BotGuideMgr::Load` (this branch has no `world.item_template`; the data is
  `ItemSparse.db2`). The load line now reports it: `1754 item starter(s)`.
* `BotQuestMgr::UseItemQuestSource(bot, state, step, itemId)` — **bags first**: `Player::GetItemByEntry`
  finds the carried item and the same synthetic `QuestGiverAcceptQuest` packet patch 0052 uses is driven
  with the **item's guid**, so every core check (CanTakeQuest, CanAddQuest, and
  `Player::AddQuestAndCheckCompletion`'s own `TYPEID_ITEM` branch) stays in play. **Else the item is a
  hunt**: the `collect` step's drop-source machinery (`creature_loot_template` -> creature entries ->
  kill and loot, `EngageObjectiveCreature`; else a gameobject's loot table via `LootQuestGameObject`),
  restricted to rows the core can roll for a player who is *not* on the quest
  (`QuestRequired = 0` — `GetItemSource{Creatures,GameObjects}(itemId, withoutQuest)`,
  `IsItemSource*`/`FindItemSource*` gained the same defaulted parameter). `LootItem::AllowedForPlayer`
  skips a `QuestRequired = 1` row for such a player, and an accept step is by definition in that
  position.
* `BotQuestMgr::DoAccept` resolves `itemEntry` alongside `goEntry` and **falls through** to it: a
  creature the guide named approximately, or `state.LastInteractNpcId` left over from the last `talk`
  leg, no longer ends the step when it has no relation to this quest (`npcIsGuess`) or refuses the
  accept. The ledger wording follows: `DescribeMissingStarter` names all three source tables, and
  `DescribeItemQuestSource` names the item and the reason it could not be used (carried but refused /
  only `QuestRequired = 1` rows / no drop source at all). The successor-skip test that calls a
  prerequisite "unobtainable" now also asks `GetQuestStarterItem`.
* `Player::AddQuestAndCheckCompletion`'s item branch **destroys the item that started the quest** unless
  it is an objective of the quest or equals `SrcItemId` (both false for 26353) — so a bot that accepts
  from a carried map loses it, exactly as a client's right-click would. Observed, not worked around.

**Acceptance, live (2026-09-26, HEAD before the change 496dafee79, after `dev-loop.sh`).**

```
Bot guide manager loaded 624 route candidate(s), 12099 quest starter(s), 854 gameobject starter(s), 1754 item starter(s), 107 guide chain link(s)
Bot 'Everard' resumed guide route 'Leveling Guides\Classic (1-70)\Eastern Kingdoms\Westfall (5-70)' at step 205/229
Bot 'Everard' step 205/229 (accept) quest 26353 npc 0: guide point (-11327, 1868) is 0 yd away
Bot 'Everard' accepted quest 26353 from item 'Captain Sanders' Treasure Map' (entry 1357, quest level 25, bot level 25)
Bot 'Everard' turned in quest 26353 at gameobject 'Captain's Footlocker' (entry 35, quest level 25, bot level 25, 1700 xp)
Bot 'Everard' accepted quest 26354 from gameobject 'Captain's Footlocker' (entry 35, quest level 25, bot level 25)
```
```
Bot 'Trailbot' step 205/229 (accept) quest 26353 npc 0: guide point (-11327, 1868) is 36 yd away
Bot 'Trailbot' step 205 (accept) quest 26353: hunting 'Murloc Tidehunter' (entry 127) for item 1357 of quest 26353 (objective total 0)
Bot 'Trailbot' looted 'Murloc Tidehunter' (entry 127)
Bot 'Trailbot' accepted quest 26353 from item 'Captain Sanders' Treasure Map' (entry 1357, quest level 21, bot level 21)
Bot 'Trailbot' turned in quest 26353 at gameobject 'Captain's Footlocker' (entry 35, ...)
Bot 'Trailbot' accepted quest 26354 from gameobject 'Captain's Footlocker' (entry 35, ...)
Bot 'Trailbot' turned in quest 26354 at gameobject 'Broken Barrel' (entry 36, ...)  [and 26355 at 'Old Jug' 34, 26356 accepted there]
```
Everard carried item 1357 (looted naturally earlier); Trailbot did not, so it hunted and looted entry 127
(one of the 11 `creature_loot_template` rows, 12-84 yd from the guide point) first. Both bots then ran
the whole Captain Sanders chain. `character_queststatus_rewarded` for guid 10 before: no 26353/26354 row;
after `.bots save Everard`: `10 | 26353 | 1`. The ledger's `no_starter` rows for 26353 (race1/class1 18,
class5 7, class8 11, class10 1, `last_seen` <= 13:08:33) were **unchanged** while three bots ran that
step at 17:47-17:58 — they stopped growing.

**Negative control.** Quest **13661** (Loch Modan, 15 of the EK accept steps that have no source of any
kind), parked bot, one tick:
```
13661 | no_starter | 1 | 10 | 1 | quest 13661: no creature_queststarter row, no gameobject_queststarter row and no item whose StartQuestID is this quest; guide point (-5340, -3020) is 5910 yd away
```
**The one case deliberately left out: `QuestRequired = 1` starter items.** Quest **26296**'s item 58117
("Red Bandana") has exactly one loot row and it is `QuestRequired = 1`, i.e. the core will only roll it
for a player already on 26296 — a chicken-and-egg starter no hunt can fix. The code recognises that
(`withoutQuest = true` yields no source) and *reports* it instead of hunting forever:
```
26296 | no_starter | 1 | 1 | 7 -> 8 | item 58117 'Red Bandana' is the only thing that starts this quest and the bot does not carry it: its loot can only be rolled for a player already on this quest (creature_loot_template / gameobject_loot_template QuestRequired = 1), so it can never drop before the quest is taken; guide point (-10974, 1564) is 1528 yd away
```
**Scope, measured.** Of the 42 quests that have ever recorded `no_starter`, **7 are item-started**
(123 -> 1307, 184 -> 1972, 26252 -> 57935, 26296 -> 58117, 26353 -> 1357, 26519 -> 58898,
65995 -> 193874) and **35 are not** — the negative-control family. Of the EK accept steps with no
creature and no gameobject starter, 20 of 35 are item-started. During the test window the only new
`no_starter` rows were 13661 (the control), 26296 class1/class8 (the case above) and one transient for
26356 class8 (a `gameobject_queststarter` the core refused once at 3 yd — patch 0052's own behaviour;
Trailbot accepted the same quest from the same gameobject minutes later). `RestartCount = 0`, 20 roster
bots online before and after, `apply-patches.sh --check` OK with 77 patches.

**Test state (changed and restored).** Three bots were parked and their `character_bot_route` cursor
restored afterwards (guid 6 -> NSTV 492, 7 -> NSTV 369, 10 -> NSTV 493, 12 -> Duskwood 69; 12 was only
used for the control run and is back on Duskwood 69); all four `character_bot_roster.enabled = 1` and
online. `Bot.AutoLogin.*` untouched. Item 1357's 11 `creature_loot_template` rows were temporarily set
to `Chance = 100` for the hunt half and restored to `Chance = 1` with `.reload creature_loot_template`
(verified row by row afterwards). Item state: the two test bots carry **no** 1357 at the end (the core
destroyed the starter item on accept, above); five other pool bots (9, 11, 12, 25, 29) carry one each
from natural play before the test — not injected. The quest log is the one thing not unwound, and it is
stated rather than hidden: both tested bots ended with 26353, 26354 and 26355 **rewarded** and 26356
accepted-but-unfinished (their route cursors were restored mid-chain), and the control quest 13661 is in
no bot's log (only in the ledger).

## Client-side confirmation of item 52 (2026-09-26, from the user's game client)

The patch-0075 slice listed "client-side rendering of the finder" as unverifiable here (no game client).
Checked on `Andra` (level 90 paladin, `chromieTimeExpansionId = 0` - no timeline): the Dungeon Finder now
**renders the random categories** - `Follower Dungeons`, `Specific Dungeons`, `Random Dungeon (Midnight)`,
`Random Heroic (Midnight: Season 1)`, `Random Heroic (Midnight: Season 2)`, `Random Heroic (Midnight)`,
`Random Timerunning Dungeon (Legion)`, `Random Heroic Timerunning Dungeon (Legion)`, `Random Timerunning
Raid (Legion)` all enabled - while `Random Dungeon (Dragonflight)` and `Random Heroic (Dragonflight)` are
present but greyed, tooltip **"Your level is too high"** / "You may not queue for this", and further
out-of-band categories (Shadowlands, Legion, ...) are greyed too.

Read against the data, the grey-outs are the **level/expansion gate**, not a missing category: the
Dragonflight category's band is 10..70 (`ContentTuning 2155`) and this character is level 90 with no
timeline, so "level is too high" is exactly right, while the Midnight categories are current content and
level-appropriate, hence enabled. Before patch 0075 the same window showed **no** random entry at all
(`SendLfgPlayerLockInfo` builds `LfgPlayerInfo.Dungeon` from `GetRandomAndSeasonalDungeons` alone, and that
pool was empty for every level and timeline) - this is the fix working end to end in the client.

Server side in the same session: **no assert/abort** since the promote (`RestartCount = 0`, 20 bots
online), so the `dungeon->map != uint32(-1)` guard holds against a real client session. Two **modern LFG
opcodes the core does not answer** appeared while the window was open - `CMSG_LFG_LIST_GET_STATUS` and
`CMSG_REQUEST_LFG_LIST_BLACKLIST` ("Received not handled opcode") - and the server also logs
`Prevented sending disabled opcode [SMSG_SET_CTR_OPTIONS]` (the Chromie-Time CTR block is not delivered to
this client build). The first two belong to the newer LFG *list* UI (Follower Dungeons included), i.e.
item 49 scope: today the window renders what the older `SMSG_LFG_PLAYER_INFO` path provides.

### 49. Dungeon bots via LFG - the **queue slice** (new 2026-09-26) - ✅ done 2026-09-26 (patch **0080**), re-proved by `LfgVerify`

Item 49's approved first slice: **bots join the Dungeon Finder, the queue fills, a proposal appears and the
bots accept it**, with a config flag so bots may queue with no real player - and no client session anywhere
in the loop. The rest of item 49 (filling a *human's* group, `BotGoal::Dungeoning`, running the instance,
the stuck watchdog) stays open.

**Delivered** (branch `slice/slice-lfgq` on top of `bots`): `BotLfgMgr`
(`src/server/game/Bots/BotLfgMgr.{h,cpp}`, a singleton ticked from `BotAI::UpdateAI`), the two read-only
`LFGMgr` accessors it needs plus the `operator[]` leak fix, `Bot.Dungeon.*`, `.bots dungeon [status]`
(RBAC `1015`), and the docs. The full design is in `AGENTS.md` -> *Dungeon bots via the Dungeon Finder*.

**The role question item 49 left open - are declared roles validated against the bot's spec? Answered from
the code: validated against the *class*, never the active spec.** `LFGMgr::JoinLfg` masks what a joiner
declares with `FilterClassRoles` (`LFGMgr.cpp:1943`), which builds the allowed mask from the class's
specializations in `ChrSpecialization.db2` (`1 << (spec role + 1)` over `GetChrSpecializationByIndex`) -
so a warrior may declare **tank** while specced Fury and a shaman **healer** while specced Elemental, while
a pure-damage class (rogue, mage, hunter, warlock) has no tank/healer bit at all and its `JoinLfg` call
returns silently. **No inline respec (`ActivateTalentGroup`) is needed** - the reference's respec machinery
is not required; the party only has to contain classes that carry the roles, which `BotLfgMgr` fills as
1 tank + 1 healer + the rest damage (what `LFGQueue::CheckGroupRoles` accepts for a 5-member dungeon group).

**The queue mechanics, verified end to end without a human** (`./stack.sh new slice-lfgq --bots 6`, the
slice's own config: `Bot.Dungeon.Enabled = 1`, `QueueWithoutPlayer = 1`, `DungeonId = 2356` (Neltharus,
map 2519), `PartySize = 5`, `Logger.lfg = 2`; evidence in
`stacks/slice-lfgq/logs/worldserver/Server.log`, the `Appender.Server` file - `Appender.Console` stops at
info, so `docker logs` never shows the `lfg.*` debug lines). Five bots (a warrior tank, a paladin healer,
three damage) queued **individually**, so the finder itself merged them:

```
Player-1-00000006 joined (player), Members: Trailbot. Dungeons (1): 2356
Bot 'Trailbot' queued for dungeon 2356 as Tank (roles 0x03, state queued).        # Tank = Trait|leader
SMSG_LFG_QUEUE_STATUS [Player: Trailbot ...] state: Queued, dungeon: 2356, queuedTime: 14, ...
Guids: (Player-1-00000006 Tank|Player-1-00000007 Dps|Player-1-00000009 Dps|Player-1-0000000A Dps|Player-1-0000000B Healer) MATCH! Group formed
SMSG_LFG_PROPOSAL_UPDATE [Player: Trailbot Player-1-00000006, Account: 4] state: 0
Player-1-00000006, Proposal 2, Selection: true
Bot 'Trailbot' accepted LFG proposal 2 (Proposal).
Bot 'Hadrian' accepted LFG proposal 2 (In dungeon).                               # the 5th/last answer
SMSG_LFG_PROPOSAL_UPDATE [Player: ...] state: 2                                   # LFG_PROPOSAL_SUCCESS
Bot 'Trailbot' is already in LFG state dungeon (5); not joining again.             # the party is in the dungeon
```

(each of the five lines has a per-bot twin; the `SMSG_LFG_QUEUE_STATUS` block above comes from a second
run with `PartySize = 4`, which is the only way to hold a queue open past the 15 s
`LFG_QUEUEUPDATE_INTERVAL` - a 5-bot party fills and resolves in ~2 s). Every claim is reproduced by
`grep` on `Server.log`; `characters.lfg_data` holds 0 rows throughout (it is not a liveness oracle), the
slice's containers end `RestartCount = 0`, the live stack was never touched (its containers, config hashes
and DB datadir are unchanged), and no client session was involved in any of it.

**The group then entered Neltharus, four bots of the five.** The LFG teleport line is
`Player Trailbot is being teleported in to map 2519 (x: 0, y: 0, z: 0) Result: 0` - the target is the
dungeon map's **origin**, because this world DB has neither an `areatrigger_teleport` nor an
`lfg_dungeon_template` row for the Dragon Isles dungeons (item 52's recorded gap; `game_tele` does carry
`NeltharusDungeon`/`TheNokhudOffensiveDungeon`, so the coordinates exist in the DB, just not where
`LFGMgr::LoadLFGDungeons` looks). Two of the five were refused on the way -
`SMSG_LFG_TELEPORT_DENIED reason: 6` / `Result: 6` for `Levelbot` and `Hadrian`, which is
`Player::TeleportTo` returning false (`LFGMgr.cpp:1468`; the core does not name which early return) - and
`.bots position` afterwards reads `Trailbot`/`Furybot`/`Everard`/`Hadrian` on **map 2519** at coordinates
near that origin while `Levelbot` is still on **map 0**. The bots' questing travel estimators report
`map 2519` and the core logs `Could not load MMAP name:Neltharus, id:2519, ...` (only 6 of that map's mmap
tiles exist here). The slice's scope ends at the accepted proposal; the teleport race and running the
instance are item 49's next step. Two more findings, both outside this slice's code:

* **Stopping the worldserver with bots online trips an assertion at shutdown** -
  `Object.h:411 in GetMap ASSERTION FAILED: m_currMap` - and it is **pre-existing**: it happened at
  18:53:58 with a bot on Eastern Kingdoms, *before* this slice's binary was deployed, and again at
  18:55:03 with the party in Neltharus. It only affects the shutdown path (the process was stopping
  anyway).
* **A slice stack's log directory is not writable by the worldserver** (`stack.sh new` leaves
  `stacks/<name>/logs/{worldserver,bnetserver}` at `755` owned by the host user while the container runs as
  uid 1001), so `Appender.Server` silently produces **no `Server.log`** and every `Logger.*` debug line is
  lost - `./stack.sh logs <stack>` then prints an empty file. `chmod -R 777 stacks/<name>/logs` fixes it
  for a running stack; `stack.sh` should do that itself (the live stack's dir is `777` for the same reason).
  This is what the first attempt at the run hit: the flow happened, but its lines only reached the
  non-debug `Appender.Console` (`docker logs`), which is why the run was repeated after the chmod.

**Re-proved on the integrated tree by `LfgVerify` (2026-09-26, after the slice was integrated as patch
0080).** Seven acceptance claims, all *"proved"*, logs kept at
`stacks/slice-lfgverify-logs-20260926-122636/`: five bots queue dungeon 2356 with **no human anywhere**
(1 tank + 1 healer + 3 damage, `PLAYER_ROLE_LEADER` on each), the proposal is answered from the bot's own
tick with **no packet built**, the core forms the group and all five reach LFG state `dungeon`, 4 of 5 land
on **map 2519**, and the **role-check handshake** - the one path the slice-lfgq run never reached - is
exercised: the only thing that creates a role check is `LFGMgr::JoinLfg`'s **group** branch
(`RoleChecksStore[gguid]` is built under `if (grp)`), which is why a solo join never produces one and why
`BotLfgMgr` reaches it only by re-queueing an existing group. The same run produced roadmap item 64 (a
refused teleport strands a member "in the dungeon" forever).

## Shipped: item 61 — the triage ledger's `Decision` column and the first decision pass (2026-09-26, patch 0078)

Patch **0078**, branch `bots`, commit `4dacbc59c8` (the series is now **78 patches**). `ROADMAP.md` item
61 is the design and what remains; this is the shipped half, plus the first pass that used it.

The ledger's triage state used to live nowhere: `MarkQuestProblemFixed` was the only write, so "this row
is correct behaviour" or "this one needs world data" could only be a note outside the database.
`Decision` is that state — additive, `'undecided'` by default (the honest "not judged yet"), and
**independent of `fixed`**, which keeps its meaning: reserved for a defect a shipped fix actually
removed.

**The schema and its vocabulary.** `bot_problematic_quests.Decision` — `VARCHAR(32) NOT NULL DEFAULT
'undecided'` — added by
`sql/updates/characters/master/2026_09_26_03_characters_bot_problem_decision.sql` (idempotent: the
`ALTER` is prepared only when `information_schema.COLUMNS` has no such column). The vocabulary is owned
by `BotMgr::IsKnownProblemDecision` (with `BotMgr::GetProblemDecisions` /
`BotMgr::GetProblemDecisionNames`): `undecided` (first, the column default), `not_a_defect`, `bot_gap`,
`data_gap`, `route_artifact`, `needs_recheck`, `wont_fix`.

**Reader, writer, statements.** The listing's SELECT (`CHAR_SEL_BOT_PROBLEM_LIST`) now carries
`Decision`, and `BotMgr::GetQuestProblems` maps it onto `Problem.Decision`; the in-memory known set
(`BotMgr::LoadBotProblems`, `CHAR_SEL_BOT_PROBLEMS`) is deliberately unchanged - a decision says what an
operator concluded, not whether the defect has been seen before. `CHAR_UPD_BOT_PROBLEM_DECISION` is one
prepared `UPDATE bot_problematic_quests SET Decision = ? WHERE quest_id = ? AND reason = ?`, executed
blocking (`DirectExecute`, like `MarkQuestProblemFixed`) by `BotMgr::SetQuestProblemDecision`: it matches
the value to the vocabulary case-insensitively, stores the canonical spelling, and writes **every
observed variant** of a `(quest_id, reason)` pair; a value outside the vocabulary, or a quest/reason with
no row, is a named error.

**`.bots problems decide <questId> <reason> <decision>` (RBAC 1007, like `fix`)** sets a decision;
`.bots problems` prints the column per row and a `By decision:` summary next to its `By reason:` one.

**The first decision pass (2026-09-26)** over the live table: **646 open rows -> 482 open / 185 fixed**;
over the open rows `route_artifact` 204, `undecided` 205, `data_gap` 24, `not_a_defect` 23, `bot_gap`
20, `needs_recheck` 6. The per-reason rules and the ranking-signal finding (`occurrences` is cumulative
and `fixed = 0` only means nobody closed the row, so recency is the live signal) are in `AGENTS.md`
(*Quest-defect triage ledger*) and `ROADMAP.md` item 61.

**Not shipped:** the recency view in the listing, and the re-verification of the `needs_recheck` rows and
the `undecided` backlog - both left open as `ROADMAP.md` item 61. The audit SQL stays a one-off
(`/tmp/ledger_triage.sql`, `/tmp/ledger_triage2.sql`) and must not become an `updates/` file: it would
re-close rows that recur later.

### 46. Quest 26209 ("The Murder of Furlbrow") is credited by the homeless NPCs' paid gossip option — ✅ done 2026-09-26 (world SQL `2026_09_26_02` + patch 0081)

The item listed three options: **(a)** add four invented spawns for the clue entries, **(b)** leave the
quest to the ledger, **(c)** hunt the missing item effect for item 841. The user's own measurement of
retail (Wowhead) showed that none of them is the mechanic: the clue is an **interaction** - talk to the
homeless NPCs around the Jansen Stead and pay the gossip option, with a chance per attempt - so this was
a *controller* gap, not a data gap, and the data half was small.

What was actually missing in this dataset (all measured on the live DB, then on the slice's clone):

```
world.creature_template:  42383 Transient / 42384,42386 Homeless Stormwind Citizen /
                          42391 West Plains Drifter                  npcflag 0, ainame ''
world.creature_template_gossip:  42383,42384,42386,42391 -> menu 11635   (already bound)
world.gossip_menu_option:  11635 / GossipOptionID 38009, OrderIndex 0, BoxMoney 0    "Did you see who killed the Furlbrows?"
                           11635 / GossipOptionID 38008, OrderIndex 1, BoxMoney 2    "Maybe a couple copper will loosen your tongue..."
world.creature:            42384 at (-9822.6, 946.1) etc. -- 5 yd from the guide's own point (59.0,18.2)
world.quest_objectives:    26209 type 0 -> 42414..42417, and 0 spawns for those four entries
world.quest_template:      26209 Flags 8, FlagsEx 0, LogTitle "Murder Was The Case That They Gave Me"
world.smart_scripts:       nothing for 42383/42384/42386/42391
```

* `npcflag = 0` is why a client could never open the window at all:
  `Player::GetNPCIfCanInteractWith(guid, UNIT_NPC_FLAG_GOSSIP, ...)` sits in front of both
  `WorldSession::HandleGossipHelloOpcode` and `HandleGossipSelectOptionOpcode`
  (`Handlers/NPCHandler.cpp:158/207`). `ainame` empty is why no script could run: `SmartAIMgr` skips the
  rows of a creature whose `AIName` is not `SmartAI` (`SmartScriptMgr.cpp:113`).
* the guide the bots compile says the same thing as the user:
  `ZygorGuidesViewer/Guides-Retail/Leveling/ZygorLevelingAllianceCATA.lua:1174-1175` -
  `'|clicknpc West Plains Drifter##42391, Transient##42383, Homeless Stormwind Citizen##42384,
  Homeless Stormwind Citizen##42386` / `Select _"Maybe a couple copper will loosen your tongue..."_
  |gossip 38008`, and `Obtain Clue #N |q 26209/N |goto Westfall/0 59.0,18.2` for N = 1..4 (`:1355`
  says the Homeless are "Homeless Stormwind Citizens, West Plains Drifters, and Transients").
* item 841 played no part: the Wowhead page and the guide both credit the clue through the *NPC*
  conversation, so the missing `ItemEffect` row for the watch is a separate (cosmetic) gap, left alone.

**Data** (`local_sql_fixes/world/2026_09_26_02_world_quest_26209.sql`, idempotent, evidence comments in
the file): `npcflag |= 1` (UNIT_NPC_FLAG_GOSSIP) and `ainame = 'SmartAI'` on the four entries, plus five
SmartAI lines per entry on the priced option (`SMART_EVENT_GOSSIP_SELECT`, menu 11635 / OrderIndex 1):
one line rolls a random event phase 1..5, four lines gated on `event_phase_mask` 1/2/4/8 credit
42414..42417 with `SMART_ACTION_CALL_KILLEDMONSTER` (target 7 = the player who selected). Phase 5 matches
no line, so 1 bribe in 5 buys nothing and the player pays again - the chance per attempt the quest is
about, with one clue per successful bribe. The four clue entries get **no spawn**: the core credits the
objective by id (`Player::KilledMonsterCredit` -> `UpdateQuestObjectiveProgress(QUEST_OBJECTIVE_MONSTER,
entry, 1, guid)`), and the only guard against a spawn-less credit is
`QUEST_FLAGS_EX_NO_CREDIT_FOR_PROXY` (`Player.cpp:16791`), which quest 26209 does not carry.

**Controller** (patch **0081**, `BotQuestMgr::CreditGossipObjective`): a `MONSTER` objective whose creature
entry has no spawn in `world.creature` cannot be hunted, so at the step's own guide point the bot sends
the two packets a client sends - `CMSG_TALK_TO_GOSSIP` (this client's gossip-open opcode) and then
`CMSG_GOSSIP_SELECT_OPTION` for the **priced** option of the menu it was offered - and lets the core take
the money and the NPC's SmartAI credit. Repeatable: an attempt that credits nothing is retried (one a
second, at most 12 per step). Gated: the priced NPC is only accepted within 60 yd of the guide point, so
one of the dataset's 22 priced gossip options in a town cannot be mistaken for the quest's.

**Verified** in the `slice-clue46` stack, bot `Levelbot` (guid 9, warrior 25, cursor pointed at the
guide's Westfall block):

```
Bot 'Levelbot' step 10 (objective) quest 26209: walking to 'Homeless Stormwind Citizen' (entry 42384) to pay for quest 26209
Bot 'Levelbot' paid 'Homeless Stormwind Citizen' (entry 42384, 2 copper) for quest 26209: objective total 0 -> 1
Bot 'Levelbot' paid 'West Plains Drifter' (entry 42391, 2 copper) for quest 26209: objective total 1 -> 2
Bot 'Levelbot' paid 'West Plains Drifter' (entry 42391, 2 copper) for quest 26209: objective total 2 -> 3
Bot 'Levelbot' paid 'Homeless Stormwind Citizen' (entry 42386, 2 copper) for quest 26209: objective total 3 -> 4
Bot 'Levelbot' turned in quest 26209 (quest level 26, bot level 26, 3600 xp)
```

`characters.character_queststatus_rewarded` then holds `(9, 26209)`, and the ledger's
`objective_no_credit` row for 26209 (`occurrences = 66`, `last_seen = 2026-09-26 10:23:59`) did not
change across the run - the route no longer stalls on the quest. A second run (bot `Trailbot`, parked at a
hobo) caught a refused bribe and the retry that followed it:

```
Bot 'Trailbot' step 10 (objective) quest 26209: paid 'West Plains Drifter' (entry 42391, 2 copper) and quest 26209 credited nothing (attempt 3/12)
Bot 'Trailbot' paid 'Homeless Stormwind Citizen' (entry 42386, 2 copper) for quest 26209: objective total 2 -> 3
```

Re-applying the SQL file a second time leaves exactly the same 20 `smart_scripts` rows (same state MD5),
i.e. it is idempotent as the updater requires. Details, the caveats (the option costs **2** copper, not
1 - `BoxMoney` and Wowpedia's own box text agree) and the retry evidence are in `AGENTS.md` *The homeless
NPCs' paid gossip clue*.

### 60. The reward goes to the quest's own ender, not a stale `LastInteractNpcId` — ✅ done 2026-09-26 (patch **0079**)

Patch **0079** (`0079-Bots-the-reward-goes-to-the-quest-s-own-ender.patch`), one hunk in
`src/server/game/Bots/BotQuestMgr.cpp` (`DoTurnIn`) plus its `IsQuestEnderCreature` helper — 32 insertions,
3 deletions. Live on the promoted stack with the rest of the 0078–0082 batch.

**The defect.** `DoTurnIn` resolved the reward's source as *the guide step's `NpcId`, else
`state.LastInteractNpcId`, else the quest's ender*, so whatever the bot last spoke to - a stale
interaction left over from the previous `talk` leg - **won over the quest's real ender**; the core then
refused the reward (`HandleQuestgiverChooseRewardOpcode` -> `Object::hasInvolvedQuest`) and the quest stayed
`COMPLETE` and un-rewarded. That is the ledger's `reward_rejected` detail *"the reward source 'X' does not
have quest Q involved"* for quests **26780** (`Ghaliri` x3), **26728** (`Watcher Ladimore`) and **35**
(`Deputy Rainer`) - five characters parked on 35 - which in turn block every successor behind them
(`prereq_missing` with the prerequisite `(complete)`). `ROADMAP.md` item 60 has the live rows.

**The fix.** A source may only be used if the loaded `creature_questender` relation names it:
`IsQuestEnderCreature(questId, npcEntry)` scans
`sObjectMgr->GetCreatureQuestInvolvedRelationReverseBounds(questId)` (entry `0` is never an ender), and the
precedence is now:

1. the guide step's `NpcId`, **only when** it is an ender of that quest;
2. the quest's own ender from the DB (`BotGuideMgr::GetQuestEnder(questId)`);
3. `state.LastInteractNpcId`, only when that too is an ender.

A source that cannot succeed is never picked, so the walk leg runs instead of a refused reward. The
`SendQuestReward` hunk of patch 0082 (item 59) is a different function and does not touch this one.

## Shipped: item 59 — quest reward selection (Zygor's rule) (2026-09-26, patch 0082)

Branch **`slice/slice-reward59`** on top of `bots`, shipped as patch **0082** (patch 0079, the item-60 ender
fix, is a *different* slice's and touches a disjoint `DoTurnIn` hunk).
Diff: `BotGearMgr.{h,cpp}` + `BotQuestMgr.cpp` (`SendQuestReward` only).

**The rule, mirrored rather than re-invented.** `BotGearMgr::PickBestQuestReward` replaces
`PickBestQuestRewardIndex` and returns `BotRewardPick{Index, Reason}`. It applies Zygor's own
`QuestItem:GetQuestRewardIndex` (`Item-Quest.lua:79-121`, driven from `QuestAutoAccept.lua:239-262`):

* the `BotGearVerdict::Upgrade` choice with the biggest **score change** (`Score - EquippedScore`, the addon's
  `rawvalues` delta), else
* a `BotGearVerdict::FutureUpgrade` (patch 0062's rule; the addon has no future upgrade on this screen, which
  is the one deliberate divergence),
* else the biggest **`Item::GetSellPrice(bot, true) * RewardChoiceItemCount`** — the same number
  `BotLootMgr::SellSurplus` credits, and the addon's `sellPrice * itemStackCount`,
* else the first item choice.

The addon's other two behaviours, read out of `Item-Quest.lua` and `Options.lua`: a **context token** choice
(`classID==5 && subclassID==2` = `ITEM_CLASS_REAGENT`/`ITEM_SUBCLASS_CONTEXT_TOKEN`) makes it bail out
(`return nil,"Context token"`) — and no choice item in this world DB's 636 choice quests is one (checked), so
the guard has no instance; and a failed pick returns `nil` rather than index 0, which for a bot would silently
drop the reward, so the first item choice stays as our last resort. A currency choice carries no item and is
skipped (the addon has nothing comparable for it either). `questitemselector` (highlight) defaults on,
`autoselectitem` (click the reward for the human) defaults **off** — the addon's summary "auto-selects for a
human" is the opt-in half.

**Legibility.** `SendQuestReward` logs the reason with the pick, and `DescribeRewardRejection` / the
`reward_rejected` detail (patch 0074) were left untouched and re-observed naming the gate.

**Verified** in `stacks/slice-reward59` (binary `ae91169c5dc9+` on `slice/slice-reward59`, `RestartCount = 0`),
quest **26571**'s choice row injected per run and restored afterwards; the bot's route cursor parked on the
guide's turn-in step and its log-in position set to the ender with `.bots teleport <bot> creature 43221`:

```
Bot 'Trailbot' picks reward 2 of 3 for quest 26571: item 4306 (sells for 750 copper)      Linen x20 / Mageweave x2 / Silk x5
Bot 'Trailbot' picks reward 2 of 3 for quest 26571: item 4338 (sells for 250 copper)      Linen x1 / Silk x1 / Mageweave x1
Bot 'Trailbot' picks reward 0 of 3 for quest 26571: item 12549 (upgrade)                  money choice Linen x2000 = 26000 copper
Bot 'Furybot'  picks reward 1 of 2 for quest 26571: item 12549 (future upgrade)           Furybot is level 20, the head needs 22
Bot 'Levelbot' picks reward 0 of 2 for quest 26571: item 6948 (nothing scorable)          both injected choices have a 0 vendor price
Bot 'Levelbot' step 117 (turnin) quest 26571: reward refused (the reward cannot be handed out (no room in the bags, or a unique-copy/currency limit))
Quest defect (quest 26571, reason reward_rejected, kind quest, race 1, class 1, guide '...Redridge Mountains (7-70)' step 117): the reward cannot be handed ...
Bot 'Trailbot' turned in quest 26571 (quest level 22, bot level 22, 3050 xp)
```

Every run also shows the turn-in completing (`turned in quest 26571 ...`) and the reward landing: after the
upgrade run, `characters.character_inventory` slot 0 of Trailbot holds item `12549` (the autogear pass then
equipped it). The four reason strings are therefore all observed, and each pick is the highest-value choice
*under its rule*: the 750-vs-500-vs-260 run proves the count is part of the comparison, the equal-count run
picks the highest unit price (`4338`, 250), and the two `12549` runs show the advisor's verdict beating a
26000-copper money choice. Runtime `GetSellPrice` matches the client's `ItemSparse.SellPrice`
(`dev-tools/wowdb2 item`: 2589 = 13, 4306 = 150, 4338 = 250; head item `12549` = level 22 mail).

Two negative results worth keeping:

* the first upgrade attempt used item `188820` ("Emerald Winglord's Coif"), which a warrior can never wear
  (`AllowableClass 4164` excludes warrior) - `Evaluate` correctly reported no upgrade and the money rule took
  over. A choice the bot already wears is likewise not an upgrade (the first `1445` attempt: Trailbot had
  looted and equipped Blackrock Pauldrons in the meantime).
* **the seven `COMPLETE` quests in the item's own evidence have no reward choice at all.** 26571, 26728, 194,
  26378, 186, 191, 26645: `RewardChoiceItemID1..6 = 0`, `RewardItem1 = 0` - money only. Their stall is the
  turn-in step's missing coordinate (the leveling guide's step is `turnin Weapons of War##26571` with no
  `|goto`; the Mounts guide's copy has one):

```
Bot 'Everard' step 117/251 (turnin) quest 26571 npc 0: no coordinate
Bot 'Everard' step 117 (turnin) quest 26571: ender 43221 not in range (the step has no coordinate, so there is nothing to walk to)
Bot 'Everard' step 117 (turnin) quest 26571: no usable coordinate to travel to; skipping
Bot 'Everard' step 118 (accept) quest 26573: cannot take the quest: prerequisite quest 26571 not rewarded (it is complete); dependent previous quests 26571 (complete): the core wants at least one of them rewarded
```

  With the bot at the ender it completes the same step and leaves the class: `Bot 'Everard' turned in quest
  26571 (quest level 25, bot level 25, 3450 xp)`, and `character_queststatus_rewarded` gains `(10, 26571)`
  (`money` 2 680 063 copper at the time). The travel gap - walk to the ender's own spawn when the turn-in step
  has no coordinate - is **still open** and is not part of the reward rule (item 60 owns the source choice).

`RestartCount = 0` for both slice containers, and the live stack was never touched
(`wowmidnight-worldserver` `StartedAt = 2026-09-26T18:25:40Z`, i.e. before this slice was created at 18:49Z,
`RestartCount = 0`; `wowmidnight-db` 17:05:06Z). Injected test state was restored in place - quest 26571's
choice row back to six zeros, the four test bots' route cursors back to their snapshot values - and the stack
with its datadir (which held the one bag item hijacked for the `Evaluate` diagnosis of item 188820, by then
sold by the autogear pass as a duplicate) was torn down.

### 49 + 52. The Dragon Isles dungeon entrances - an LFG teleport now lands inside the instance — ✅ done 2026-09-26 (world SQL `2026_09_26_06`, `slice/slice-dungeondata`)

The queue slice (0080) fills a group for dungeon 2356 and takes it to LFG state `dungeon` with no client
anywhere, but the teleport put the party at the map's origin (`… is being teleported in to map 2519 (x: 0, y:
0, z: 0) Result: 0`, the `LfgVerify` logs): this world DB had 37 `lfg_dungeon_template` rows and none for a
Dragon Isles map, and `LFGMgr::LoadLFGDungeons`'s coordinate fallback (`sObjectMgr->GetMapEntranceTrigger(map)`
→ `areatrigger_teleport`) has nothing either - **zero** `areatrigger_teleport` rows point at a
`world_safe_locs` row on a Dragon Isles instance map, and the failed lookup `continue`s, which also left those
dungeons out of `CachedDungeonMapStore[group]` (the reason a random *category* join was refused with
`LFG_JOIN_NO_SLOTS` - item 52's recorded blocker).

The 49 missing rows are one per LFG id of the eight five-man maps, derived from the client's own data and
staged at `local_sql_fixes/world-staging/2026_09_26_06_world_lfg_dragon_isles_entrances.sql`; the derivation,
the client rows it uses and the recipe are in `AGENTS.md` ("The Dragon Isles dungeon entrances - where an LFG
teleport lands"). In one paragraph: `LFGDungeons.db2` gives each id its `MapID`/`DifficultyID` (2356→2519
Neltharus, 2361→2521 Ruby Life Pools, 2362→2520 Brackenhide Hollow, 2364→2527 Halls of Infusion, 2366→2526
Algeth'ar Academy, 2368→2516 The Nokhud Offensive, 2332→2515 The Azure Vault, 2352/2385→2451 Uldaman: Legacy
of Tyr); `MapDifficulty.db2` supplies the gate the core itself applies (`GetMapDifficultyData`), so only ids
the core actually loads are written; the coordinates are each map's **single `world_safe_locs` row on that
map** - the instance-entrance safe loc (`Player::GetInstanceEntrance` reads the same table) - corroborated by
`game_tele`'s `<X>Dungeon` rows (same 24 floats exactly; their `orientation` is the safe loc's `Facing *
pi/180` to <5e-6 rad), and the orientation written is that `game_tele` value.

**The id set is confirmed by the core itself.** The live server's `DBErrors.log` lists exactly those 49 ids as
the ones it cannot place - `Failed to load dungeon Neltharus (Id: 2357), cant find areatrigger for map 2519`
and 48 more - and `comm` on the two id lists is empty in both directions. Those lines also print the correct
dungeon *names* for the ids (`Ruby Life Pools (Id: 2360) … 2521`, `Algeth'ar Academy (Id: 3119) … 2526`),
which is what the id→map pairing was cross-checked against.

**Applied to a slice and verified end to end** (`./stack.sh new slice-dungeondata --bots 6`, own reflinked DB,
binary `dd69faa7a798` (bots branch), slice-local config `Bot.Dungeon.{Enabled,QueueWithoutPlayer}=1`,
`DungeonId=2356`, `PartySize=5`, `Bot.AutoLogin.Min=Max=6`, `Logger.lfg=2,Console Server`; the SQL applied by
hand and the worldserver restarted - no build was needed, the data is all of it):

```
>> Loaded 84 lfg dungeon templates in 0 ms                                     # 86 rows in the table; the 49 new ones all resolve
Player-1-00000006 joined (player), Members: Trailbot. Dungeons (1): 2356
Bot 'Trailbot' queued for dungeon 2356 as Tank (roles 0x03, state queued).     # ×5: Tank, Dps, Dps, Dps, Healer
Guids: (Player-1-00000006 Tank|Player-1-00000007 Dps|Player-1-00000009 Dps|Player-1-0000000A Dps|Player-1-0000000B Healer) MATCH! Group formed
Player-1-00000006, Proposal 2, Selection: true
Bot 'Trailbot' accepted LFG proposal 2 (Proposal).                             # ×5, no human anywhere
Player Trailbot is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0
Player Furybot  is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0
Player Levelbot is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0
Player Everard  is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0
Player Hadrian  is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0
```

and the party is **inside Neltharus and walking** (`.bots position`, twice, ~20 s apart; the landing spot is
`(70.6, -779.1)`):

```
Bot 'Trailbot' is online at (-470.1, -724.5, 71.3) map 2519, orientation 3.04.
Bot 'Trailbot' is online at (-832.4, -687.9, 70.4) map 2519, orientation 3.04.
Bot 'Levelbot' is online at (-1030.9, -721.7, 67.5) map 2519, orientation 3.09.
Bot 'Levelbot' is online at (-1394.6, -702.8, 65.8) map 2519, orientation 3.09.
Bot dungeon queue: Bot.Dungeon.Enabled = 1, QueueWithoutPlayer = 1, DungeonId = 2356, PartySize = 5.
Bots: 6 logged in, 5 in the LFG party (queued 0, role check 0, proposal 0, in dungeon 5).
| Trailbot | Player-1-00000006 | dungeon | Tank, Leader   | 2356 | - | Tank   |
| Furybot  | Player-1-00000007 | dungeon | Dps, Leader    | 2356 | - | Dps    |
| Levelbot | Player-1-00000009 | dungeon | Dps, Leader    | 2356 | - | Dps    |
| Everard  | Player-1-0000000A | dungeon | Dps, Leader    | 2356 | - | Dps    |
| Hadrian  | Player-1-0000000B | dungeon | Healer, Leader | 2356 | - | Healer |
```

**Item 52's category blocker is closed by the same rows** - a *random* join now expands and teleports (kept at
`stacks/slice-dungeondata-logs-*/worldserver/Server-category-2350-run.log`, config `DungeonId=2350`):

```
Player-1-0000000A joined (player), Members: Everard. Dungeons (1): 2350
SMSG_LFG_JOIN_RESULT [Player: Hadrian Player-1-0000000B, Account: 8] checkResult: 0 checkValue: 0
Bot 'Everard' queued for dungeon 2350 as Dps (roles 0x09, state queued).
Guids: (… ) MATCH! Group formed
Player Trailbot is being teleported in to map 2527 (x: -0.370431, y: 228.269, z: 20.8162) Result: 0   # ×5, Halls of Infusion
```

(the finder expanded 2350 through `CachedDungeonMapStore[172]`, now 7 dungeons, and the concrete dungeon it
chose is 2364 = map 2527, whose entrance is the second map's row - so two different dungeons were landed on.)

**Three things the runs settled beyond the acceptance:**

* **`Result: 6` in the LFG teleport line does not mean the party failed to enter.** `LFGMgr::TeleportPlayer`
  takes the `else` branch - `error = LFG_TELEPORT_RESULT_NO_RETURN_LOCATION` and a
  `SMSG_LFG_TELEPORT_DENIED reason: 6` - whenever `player->GetMapId() == dungeon->map`, i.e. the member is
  *already* inside, and then logs `Result: 6` for a teleport it correctly skipped. A re-run in which the party
  was already on 2519 logged exactly that for all five (kept as
  `…/Server-2356-already-inside.log`) while the party was standing in the instance; only a first teleport from
  another map reads `Result: 0`. Reading the tail of the log without the earlier `Result: 0` batch invites the
  wrong conclusion.
* **Fighting is what still blocks, and it is content, not data.** `world.creature` has **0** rows for map 2519
  (2516, 2519, 2520 and 2527 are all empty; only 2451, 2515, 2521 and 2526 ship creature spawns), and no bot
  code runs an instance yet (`BotGoal::Dungeoning` is still a placeholder), so the party walks toward its
  quest-guide point instead of fighting. The `Could not load MMAP name:Neltharus, id:2519, x:NN, y:NN …
  result: 2` lines are the tiles **outside** the extracted navmesh (`mmaps/2519_*.mmtile` exists for 31_33,
  31_34, 32_32-34 and 33_33 only) - the tiles the party walks in load, which is why it moves at all.
* **`wowdb2`'s `LFGDungeons` `Name` decodes one `record_size` (36 bytes) too far** (names come out as suffixes -
  `e Hollow` for 2356 - while every number is correct). The core's own log prints the right names, and `Map.db2`
  decodes correctly, so names in the SQL come from `Map.db2`; recorded for the tool's owner.

`RestartCount = 0` on all four containers and the live stack was never touched (`wowmidnight-worldserver`
`StartedAt = 2026-09-26T20:41:27Z`, before this slice was created at 20:51:49Z; `wowmidnight-db`
17:05:06Z). Nothing outside the slice's own reflinked datadir and its (discarded) configs was written: the
bots' LFG group/`lfg_data` rows and their in-instance positions lived in that datadir only, and the staged SQL
is the one new file in the outer repo. The stack was torn down (`slice/slice-dungeondata` had no commit of its
own, so `stack.sh rm` deleted the branch - the deliverable is world SQL plus docs, not a core patch); its logs
are kept at `stacks/slice-dungeondata-logs-20260926-140822/worldserver/` (`Server.log` = the acceptance run,
plus `Server-category-2350-run.log` and `Server-2356-already-inside.log`).


### 72. `prereq_missing`, triaged per chain head: a coordinate-less guide step had no walk target, and the successor cascade missed a variant prerequisite (new 2026-09-26, slice `slice-prereq`)

**What it is.** The ledger's biggest reason (`prereq_missing`: 364 open rows / 4 516 hits) is the *successor*
side of nine blocked chain heads. Walking each row's `detail` back to its head (and re-reading the live table by
**recency**, not by hits) shows four classes and only two that are ours:

| head | blocks | class |
|---|---|---|
| 26729, 26742, 26745, 26749 (+26772-26776), 26723 (+26722/26724/26725/26753/26754) | givers **43885 / 43886 / 42736 / 43884 / 43861 have no `creature` spawn** (template, `npcflag` 2 and a `creature_queststarter` row all exist) | **data** — staged |
| 26340 "The Hunt" → 583 | the prerequisite is Horde-masked (12261800583900083122) while the Alliance family of the merged guide accepts 583 straight from Barnil Stonepot (716) | **ours** → `route_artifact` |
| 195/196 → 197 (and 187/188/191/192 across Northern Stranglethorn) | the `turnin` step carries **no coordinate**, so a COMPLETE quest is never handed in and its successor records `prereq_missing` | **ours** → `bot_gap` |
| 26209 (the whole Westfall chain, 96 rows / 1 693 hits, stale), 26720 (item 62), 26793 (unverified) | another bucket's head: item 46's uncreditable 26209 objectives, item 62's quest item, and a head whose step was skipped as already given up | not this patch |

**Design.** Two changes in `BotQuestMgr`, both in the shape of 0068/0071:

1. `MoveToResolved(bot, state, step, npcId)` — when a step carries no coordinate of its own, fall back to the
   nearest spawn of the giver/ender the caller already resolved (`FindCreatureSpawn`, one cached `world.creature`
   query per entry, bot's own map only). The compiled routes are full of those steps — **1 455 `accept` and
   1 449 `turnin` rows** have `coord_frame IS NULL` (Zygor keeps the coordinate on a sibling `talk`/`kill` row) —
   and the old code logged `no usable coordinate to travel to; skipping` and advanced where the bot stood, so the
   giver was never reached or the ender never reached. The quest's own `quest_poi -1` blob is the cross-check:
   quest 187's is `(-11636,-81,16)`, ender 717's spawn is `(-11636.2,-80.8,16.3)`.
2. `DoAccept`'s cascade (0068's "given up on", 0071's "no starter of any kind") now also skips a successor whose
   blocking prerequisite is **offered only to another race or class** (`BlockingPrerequisiteIsVariantForBot` —
   race/class masks only; a level band can be outgrown, so it is deliberately not part of it).

**Deliberately not changed.** The count-up itself. A row behind a bot whose cursor is already *past* an
unaccepted head (measured: 26730 went 12 → 13 `occurrences` in one ~6-minute route pass, not per tick) cannot be
walked to; the successor *is* already skipped as a unit for the rest of the route, and dropping the count-up
would delete the only signal that the route is still stuck there.

**Evidence** (verbatim, `stacks/slice-prereq/logs/worldserver/Server.log`; the slice's own reflinked DB, the
staged SQL applied by hand, two bots parked and their cursor/position written by hand — no quest state the bot
did not earn):

```
Bot 'Furybot' step 224 (accept) quest 26745: giver 42736 not in range (the step has no coordinate, so there is nothing to walk to)
Bot 'Furybot' accepted quest 26745 (quest level 20, bot level 20)
Bot 'Levelbot' step 283 (turnin) quest 195: ender 715 not in range (the step has no coordinate, so there is nothing to walk to)
Bot 'Levelbot' turned in quest 195 (quest level 26, bot level 26, 3600 xp)
```

`grep -c "no usable coordinate to travel to; skipping"` over the whole run: **0** — on the pre-patch live
binary the same two steps printed it and the quests were never taken/handed in. One regression the run itself
exposed and the patch fixes: the fallback's own `DiagStep` alternated with the caller's, and `DiagStep`'s
throttle is keyed by `(step, reason)`, so a long walk logged both lines every tick — the fallback is now silent.

**Staged data fix**: `local_sql_fixes/world-staging/2026_09_26_01_world_northern_stranglethorn_quest_givers.sql`
— five `creature` rows (guids 397130-397134, a verified-free block) for 43885/43886/43884/42736/43861 at their
quest POIs, per-row evidence in the header, idempotent.

**Decisions** written in the slice and confirmed by `.bots problems decide …` (see `AGENTS.md` for the SQL the
live ledger needs): `data_gap` ×15 successor quests, `bot_gap` ×6, `route_artifact` ×4, `needs_recheck` ×7.

## Session append 2026-09-26 (slice-precheck, this slice's patch): the six live `reward_rejected` rows, triaged and closed

**Item 60 × item 43.** The ledger's `reward_rejected` bucket was six rows over three days of work; five of
them name a *reward source that is not the quest's ender* (26728 → 'Watcher Ladimore', 26780 → 'Ghaliri' ×3,
35 → 'Deputy Rainer') and one names the *storage* gate (26356 "Captain Sanders' Hidden Treasure"). The five
are the class patch **0079** fixed, and no live binary could have contained 0079 when they were written: the
last of them is stamped `19:10:31` UTC and the first image built with 0079 (`acfe74d71261`, whose ancestry
includes `6dc635a311`) was built at 12:32:40 PDT = 19:32:40 UTC — the rows were the ledger, not the
controller. The mechanism itself is not a bad NPC in the guide: `BotQuestMgr::RewindToUnfinishedQuest` (run
when the cursor passes a route's end) requeues onto the first still-open quest's `TurnIn` step and **skips
the `talk <real ender>` leg in between**, so `state.LastInteractNpcId` still holds the last NPC that zone's
route talked to - Watcher Ladimore (20 yd from 26728's turn-in point), Deputy Rainer (1723 yd from 35's),
Ghaliri (8 yd from 26780's), exactly the distances the live `detail` strings print. Reproduced verbatim in
the slice with `DoTurnIn`'s resolution reverted to its pre-0079 form (the ledger's live text byte for byte),
and re-verified fixed at HEAD: the same park turns the quest in at its own ender (`ender 264` →
`turned in quest 26728`), with no new row.

**The sixth row was a different gate entirely, and it was ours.** `CanRewardQuest(quest,
LootItemType::Item, choice)` refused because the backpack was *full*: reproduced in the slice by filling a
bot's 16-slot backpack (35..50 - injecting past 50 gets mail back, `reason 9`) with the quest COMPLETE at the
`Locked Chest` (gameobject 33) turn-in. The loot path and the periodic sweep both sell surplus
(`BotLootMgr::SellSurplus`, patch 0062 / item 43) and the reward path did not, so the quest sat COMPLETE and
every successor behind it stayed blocked. This slice's patch adds the missing half of item 43 to the reward
path: on a storage refusal that *room* can fix (`EQUIP_ERR_INV_FULL`, limit category) it sells once and asks
again - verified: `sold 3 surplus item(s) to make room for quest 26356's reward and asks again` →
`turned in quest 26356 at gameobject 'Locked Chest'` - and never for the refusals a vendor sale cannot fix
(a unique copy the bot already carries, an item the item store does not have), which the new detail now names
instead of the old four-way guess (`no free inventory slot for reward item 2842 x1 (… returned 51)`,
`already carries as many as it may for reward item 3343 x1 (… returned 17)`), the same "name the real reason"
rule the loot path already follows.

**No data gap.** All three reward items exist in the item store (`2842`, `3342`, `3343`), every relation the
rows name exists, so nothing is staged in `local_sql_fixes/world-staging/`; the live ledger needs `fixed = 1`
on the six rows (two statements in *AGENTS.md*).

**Adjacent, handed over (not this slice's):** quest 26356's second `gameobject_questender` ender `307340` has
no spawn anywhere in the world DB while `BotGuideMgr::GetQuestEnderGameObject` returns whichever loader row
comes first (33 in practice) - the creature-side defect class 0079 closed, on the gameobject side, and it
writes no ledger row; and the accept-path `no_starter` row for the same quest mislabels a *source-side*
refusal (GO 34 is spawned and is a QUESTGIVER), reported to the accept-path owner.


## Shipped: item 49 — the **fill slice**: bots fill a waiting real player's LFG queue (2026-09-26, `slice/slice-groupfill`)

Item 49's second slice (the first, patch 0080, was the *bot* half: a party of bots queues with nobody waiting).
This one is the half the item's direction actually asks for - "bots queue for dungeons when a real player
queues through LFG: the party-filler model" - and it is the last thing between the framework and
`BotGoal::Dungeoning` running the instance.

**Delivered** (`src/server/game/Bots/BotLfgMgr.{h,cpp}`, `src/server/scripts/Commands/cs_bots.cpp`,
`src/server/game/DungeonFinding/LFGQueue.{h,cpp}`, `LFGMgr.{h,cpp}`, `worldserver.conf.dist`):

* a slow sweep (`BotLfgMgr::UpdateHumanQueues`, 2 s, from the bots' own tick but **not** per bot) over
  `sWorld->GetAllSessions()` that takes every session which is not `IsBotSession()` and whose player is in
  `LFG_STATE_QUEUED` (a role check, a proposal or a dungeon is already grouped and needs no filler), each wait
  throttled to one attempt per 5 s so a sweep cannot spam `JoinLfg`;
* `PlanFill` - the target dungeon (`Bot.Dungeon.DungeonId`, or with `0` the resolved dungeon the most
  candidates can queue for, ties to the lowest id, sticky while a fill runs), the deficit (`1 tank + 1 healer +
  3 damage` minus the wait's own queue entry and the bots a previous sweep queued for the same dungeon), and
  the bots (online, alive, out of a battleground, no deserter/random-dungeon cooldown, not in a group, **not
  already in any LFG state**, not in the refused backoff, lock-clear for the target), slots assigned
  most-constrained-first. Every candidate skipped is a `passed:` line and a short fill says which roles are
  missing - `LFGMgr::JoinLfg` refuses silently, so the reason is the only diagnostic there is;
* `FillPlayer` / `ApplyFill` - one **individual** queue entry per chosen bot with
  `role | PLAYER_ROLE_LEADER`, the LFG state re-read after each join (the silent-refusal check patch 0080
  established), a per-bot refused backoff, and the proposal/role-check handshakes untouched (the bots are in
  `_assignment`, so patch 0080's answering path already covers them);
* `ReleaseResolvedFills` - when a wait is no longer `LFG_STATE_QUEUED` (group formed, human left, timed out or
  disconnected) every bot of that fill that is *still waiting on its own* is `LeaveLfg`ed; one that made it
  into the group is in the dungeon and is left alone. A wait that re-queues for another dungeon releases the
  bots of the old target too;
* `.bots dungeon [status | plan <name> | fill <name>]` - `status` keeps the bot table and adds the human side
  (per waiting real player: state, roles, selected entry, the resolved dungeon set, the fill target and the
  rule that chose it, what is still missing, the bots already queued for it, the ones it would queue now, a
  `why:` line and one `passed:` line per candidate skipped). `plan` prints that computation for a named player
  and changes nothing; `fill` does it and queues. Both accept a **bot** name on purpose (a port-less stack can
  hold no client session, so a self-queued bot is the only stand-in a synthetic case can use);
* `LFGQueue::FindQueueData` + `LFGMgr::GetQueuedDungeons` / `GetQueuedRoles` - the *resolved* dungeon set of a
  queue entry, which no accessor exposed before (the player's own selected set holds the random category);
* `LFGMgr::GetRoles` / `GetSelectedDungeons` are `find()`-safe now, the same fix patch 0080 applied to
  `GetState`/`GetOldState`/`IsVoteKickActive` (a fleet-wide poll must not insert a junk `LfgPlayerData` per
  guid; every caller was checked and none depends on the insert - 0 and the empty set are what the
  default-constructed entry answered anyway).

**The random-entry question, answered.** A random entry *is* resolved at join time:
`LFGMgr::JoinLfg` expands it (`dungeons = GetDungeonsByRandom(rDungeonId)`), filters it against the joiner's
own lock map (`GetCompatibleDungeons`) and hands the concrete ids to the queue, while the player's selected
set keeps the category (which is why the join log prints `Dungeons (1): 258` for `Random Classic Dungeon`).
The resolved set is what a filler needs, so the two read-only accessors above expose it. The *final* dungeon is
only picked when a group matches - `LFGQueue::CheckCompatibility`:
`proposal.dungeonId = SelectRandomContainerElement(proposalDungeons)`, the intersection of the members' dungeon
sets - so an entry holding one dungeon forces it, which is why the fill targets one resolved dungeon rather
than the category.

**The era mask is not sidestepped by a specific id (the one thing this slice started from was wrong).** The
route "queue the bots for the resolved specific dungeon" was expected to avoid Chromie Time entirely, because
the mask is also read by `GetRandomAndSeasonalDungeons` - which only feeds the client's *offers*. It is not:
`LFGMgr::GetLockedDungeons` (`LFGMgr.cpp:1866`) reads it for **every** join, the locked dungeon is then removed
by `GetCompatibleDungeons` and the join is refused with `LFG_JOIN_NO_SLOTS`. Measured in this slice's own stack
(pool in the default `df` timeline, `chromieTimeExpansionId = 16`):

```
Player-1-00000018 joining with 1 members. Result: 34, Dungeons:            # dungeon 14 (classic), specific id
Bot 'Kuthbert' was rejected by the dungeon finder for dungeon 14 (roles 0x03, state none -> none): one of the join gates refused it. Its party slot is freed and it is not retried for 60 s.
Player-1-0000000C joining with 1 members. Result: 34, Dungeons:            # dungeon 258 = Random Classic Dungeon
SMSG_LFG_JOIN_RESULT [Player: Nolen Player-1-0000000C, Account: 9] checkResult: 34 checkValue: 0
Bot 'Nolen' queued for dungeon 2356 as Tank (roles 0x03, state queued).    # Neltharus lies inside df: joins
```

(`Result: 34` is `LFG_JOIN_NO_SLOTS` = 0x22 - `lfg.join` prints the enum as a decimal number.) The fill
therefore *selects* era-compatible bots using the finder's own lock map and reports the lock status as its
reason; it never rewrites a bot's timeline. A Classic wait needs the pool era-matched to the human, which is
item 68's answer (see there for the two traps: a saved timeline survives `Bot.ChromieTime.Expansion = off`,
and `.bots chromietime <bot> off` is re-applied by the next policy sweep).

**Verified in the slice's own stack** (`./stack.sh new slice-groupfill --bots 6`, its own reflinked DB,
no client anywhere; `Bot.AutoLogin.Min = 0` and six explicit `.bots login`s pin the pool; `Logger.lfg = 2`,
`Logger.bots = 2` -> the `Appender.Server` file `logs/worldserver/Server.log`):

* **Run A - the self-queue half still works, on the very dungeon `LfgVerify` used** (`Enabled = 1`,
  `QueueWithoutPlayer = 1`, `DungeonId = 2356` (Neltharus), `PartySize = 5`, the pool in its default `df`
  timeline, no waiting human): five bots queued **individually** - one tank, one healer, three damage - the
  finder matched them, all five accepted the proposal and all five teleported in. This is the "nothing
  regresses" half of the acceptance, run on the built change.

```
Player-1-00000006 joined (player), Members: Trailbot. Dungeons (1): 2356
Bot 'Trailbot' queued for dungeon 2356 as Tank (roles 0x03, state queued).
Bot 'Hadrian' queued for dungeon 2356 as Healer (roles 0x05, state queued).
Guids: (Player-1-00000006 Tank|Player-1-00000007 Dps|Player-1-00000009 Dps|Player-1-0000000A Dps|Player-1-0000000B Healer) MATCH! Group formed
Player-1-00000006, Proposal 2, Selection: true
Bot 'Trailbot' accepted LFG proposal 2 (Proposal).
Bot 'Hadrian' accepted LFG proposal 2 (In dungeon).
Player Trailbot is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0
Bot 'Trailbot' is already in LFG state dungeon (5); not joining again.
```

* **Run B - the era gate, same pool, same binary** (`DungeonId = 14` (Gnomeregan, classic)): 22 refusals,
  `Result: 34` (`LFG_JOIN_NO_SLOTS`, 0x22), not one bot queued - while run A queued 2356 without complaint.
  Verbatim in `AGENTS.md` -> *The dungeon filler*.
* **Run C - the composition math and the fill's join path, end to end** (`DungeonId = 2356`, `PartySize = 1`,
  so exactly one bot - Trailbot, a warrior - waits in the queue as the **stand-in for a real player**, which is
  the only way to exercise the human half in a stack that publishes no ports):

```
Dungeon fill for 'Trailbot' - a bot, so this is a synthetic stand-in for a waiting real player (after applying the fill):
| Trailbot       | Player-1-00000006        | queued         | Tank, Lead | selected 2356 |
    the wait resolved to 1 dungeon(s): 2356
    fill target: dungeon 2356 (Bot.Dungeon.DungeonId)
    still missing: 0 tank, 1 healer, 3 damage (a 5-man needs 1/1/3 minus the wait and the bots already queued for it)
    would queue now: Hadrian as Healer, Everard as Dps, Furybot as Dps, Levelbot as Dps
Bot 'Hadrian' queued for dungeon 2356 as Healer (roles 0x05, state queued) to fill the wait of 'Trailbot'.
Bot 'Everard' queued for dungeon 2356 as Dps (roles 0x09, state queued) to fill the wait of 'Trailbot'.
Guids: (Player-1-00000006 Tank|Player-1-00000007 Dps|Player-1-00000009 Dps|Player-1-0000000A Dps|Player-1-0000000B Healer) MATCH! Group formed
Player Hadrian is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0
The dungeon 2356 wait of 'Trailbot' is over (dungeon -> dungeon); its fill is released.
```

  The `still missing` line is the composition math (a wait that already covers the tank slot needs
  `1 healer + 3 damage`; a healer wait needs `1 tank + 3 damage`), the `MATCH` line plus the two proposal
  answers are the join path through patch 0080's handshakes, and the last line is the cleanup - the four bots
  that went into the group keep their seats and only a fill bot still waiting on its own reads the inner
  `left the dungeon N queue` line.

**What could not be verified here, and what the live test settles.** A slice stack publishes no ports, so it
cannot hold a non-bot session at all: the sweep's `IsBotSession` filter, its per-human retry gate and its
apply step are covered by reading, `.bots dungeon plan/fill <name>` (the same `PlanFill`/`FillPlayer` the sweep
calls) standing in for them; and the LFG *match with a real human* was not run (the queued player in run C was
a bot). An era-matched **Classic** fill was planned as a further run and not executed - the era *gate* that
motivates it is measured in run B. So the final acceptance is the user's, on the live stack after promotion:
`Amelia` re-queues as a healer and four bots appear as a tank and three damage. Two prerequisites come out of
the era finding: the live config needs `Bot.Dungeon.Enabled = 1` with `Bot.Dungeon.DungeonId = 0` (both are
off/`0` today), and the wait must be in an era the pool can join - a `df`-pool bot cannot queue a Classic
dungeon, so either the pool is era-matched (`Bot.ChromieTime.Expansion = off` **and** the bots' saved
`characters.chromieTimeExpansionId` cleared) or the character queues the `df`-band
`Random Dungeon (Dragonflight)`, which an untimelined low-level character can queue too. Item 68 in
`ROADMAP.md` carries the detail.

**Two operational notes this slice produced** (each cost a re-run):

* **`Server.log` is truncated on every worldserver start *and* on every `.reload config`** in this stack
  (`Appender.Server=2,2,0,/logs/Server.log,w`): copy or quote the log before either.
* **A leftover LFG group survives a bot logout and a restart** - logout calls
  `LeaveLfg(guid, disconnected = true)`, which deliberately leaves a `dungeon` state alone, and the group is
  restored from `characters.groups`/`lfg_data` on login. To reset a slice: with the bots offline delete the
  `group_member`/`groups`/`lfg_data` rows, restart, log them back in. (`.group disband` is `Console::No`.)

**RestartCount 0** on both the slice's containers at teardown; the live stack was not touched; the slice's
logs are kept in `stacks/slice-groupfill-logs-*`.

### 71. Entering a Chromie Time campaign hands over the era's intro quest (shipped 2026-09-26, patch 0089)

Design, evidence and the client-side open question are in `ROADMAP.md` item 71; the short version: the
per-era Alliance/Horde pair is validated against this world DB (nine complete eras, including the
Shadowlands pair the reference deferred), handed over by `Player::OfferChromieTimeIntroQuest` on every
explicit selection together with `KilledMonsterCredit(167032)`, and the world file
`2026_09_26_08_world_chromie_intro_quests.sql` makes both Chromies the quests' ordinary givers as well.
Verified live on `Nolen` (quest 60891 in the log, 18 starter rows applied).

Also shipped with it and recorded in AGENTS.md: **patch 0090** - a selection casts the timeline's own
visual spell as well as the effect-277 state spell, because only the former carries a `SpellXSpellVisual`
row and the state half alone animates nothing - and **patch 0091**, the group-fill half of item 49
(`BotDungeonMgr`, `.bots dungeon status`), whose own entry is item 49's in this file.

### 116. The patch series had drifted 31 commits behind the branch (found while auditing the docs)

Auditing the docs against the tree (a brief of mine had cited patch numbers that do not resolve - the lesson from item
113) turned up a real hazard rather than a typo: `work.sh status` reported **`bots` 141 commits ahead of `origin/master`
but only 110 patches published**, i.e. **31 commits unpublished**. That is not cosmetic - `docker/Dockerfile.trinitycore`
applies the *published series*, so a rebuild (`./build-trinitycore.sh`, or `update-trinitycore.sh --restart`) would have
produced a binary **older than the one the live server is running**, silently dropping everything since patch 0110.
It also explains the three doc citations of "patch 0111" that did not resolve on disk: they were correct in *anticipation*
and simply unpublished.

`local_sql_fixes/cpp/work.sh publish` re-exported the series: **141 patches**, it matches the branch commit count again, and
`apply-patches.sh --check` still reports *OK: series applies cleanly to origin/master*. The stale handoff summary in
`AGENTS.md` ("the series is 65 patches, five human bots level...", from the 2026-09-26 era) is corrected to 141 patches and
the current 20-23-bot pool, and now records the rule for the drift: where a patch number and a roadmap item number
disagree, the roadmap files are authoritative for the *item*, `patches/` for the *patch*.

**Worth keeping in mind for the next session**: publishing is part of landing a slice, not an optional cleanup - the
series is what the image builds from, so an unpublished branch means the deployed binary and the reproducible build no
longer agree.

---

## Session 12 - 2026-09-27 (items 140-157, the Azure Vault day)

Moved verbatim from `ROADMAP.md` during housekeeping; `ROADMAP.md` keeps only open work.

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

### 66. The shutdown assert re-checked against patch 0161 - closed, with the revert as the control (2026-09-28, slice `slice-item66`)

**Verdict: closed.** Item 66 was the *pre-existing* observation of item 148's crash from the other side
(the assert was recorded before the fix existed), and item 148's own row asked for a re-check rather
than a fix. The slice re-checked it on a fresh tree off `bots` `c00e6e82e9` and **proved the fix rather
than assuming it**: patch 0161's hunk is exactly reversible there (`git apply -R --check` on
`0161-*.patch` succeeds; `sBotMgr->Shutdown()` is at `World.cpp:2636`, inside `World::KickAll()`),
so the same slice could run both arms.

**Scenario** (all live, never a DB read): three bots online, one at the exact original coordinates
(`.bots position Trailbot` -> `(-10797.6, 311.4, 71.9) map 0`, the `Eastern Kingdoms` frame of the
original assert), one inside instance map 2519 (`.bots teleport Furybot NeltharusDungeon` ->
`(70.6, -779.1, 72.6) map 2519`, `is inside instance map 2519`), one elsewhere on map 0.

**CASE A (fixed tree), two consecutive clean stops with bots online:** both `docker compose stop`s
exited **0**; the full container stdout (1028 lines) and the debug `Server.log` have **zero** matches
for `ASSERT|ASSERTION|Signal|SIGSEGV|SIGABRT|core dumped|pure virtual|_SaveInventory|m_currMap`; the
last stdout line is `Halting process...`; the core inventory (`coredumpctl list | grep -c worldserver`,
the container writes no cores dir) stayed **0 -> 0**. After each restart
`Bot pool brought 3 of 3 bot(s) online at startup` and the bots went back to questing.

**CASE B (control - the reverted hunk, rebuilt):** the first stop exited **137**, the core count went
**0 -> 1** (`SIGSEGV ... /usr/local/bin/worldserver`), and the log carried the original frame verbatim:

```
/src/src/server/game/Entities/Object/Object.h:411 in GetMap ASSERTION FAILED:
  m_currMap
Map name: 'Eastern Kingdoms' MapID: 0 X: 1097.4138 Y: -2557.211 Z: 59.31974 O: 4.207703
Player-1-00000009 Entry 0
Name: Levelbot
```

and a second time on the dev-loop build-restart stop (**1 -> 2**, the same `Name: Levelbot` block).
That is the instrument check: the same counter that stays flat on the fixed tree increments on the
reverted one.

**CASE C (the dev-loop path):** a real `./dev-loop.sh --stack` build + deploy + restart on the fixed
binary with the three bots online added **no** core (**2 -> 2**) and no assert; the last
`Halting process...` is followed directly by the next clean boot banner. `docker kill` (SIGKILL)
exits 137 with no core and no assert - destructors never run, so that path cannot carry the bug.

**Mechanism confirmed in code:** `BotMgr::LoginBot` registers `_botSessions[guid]` before
`sWorld->AddSession(session)` (`BotMgr.cpp:919-922`); `WorldSession::Update`
(`WorldSession.cpp:558-564`) logs out a logout-requested socket-less bot **while its map is still
loaded** and returns false so `World::UpdateSessions` erases it in the same pass; `Main.cpp:406-407`
runs `KickAll()` + `UpdateSessions(1)` before `MapManager::UnloadAll()`/`~World()`.

**Not exercised, and why it does not matter for the close:** an OOM kill or a hard SIGSEGV *during*
shutdown never reaches `~WorldSession` (no destructors run), so the assert is unreachable there; a
crash between `KickAll()` and `MapManager::UnloadAll()` would be a different bug. **No guard belongs
in `OutdoorPvPMgr::HandlePlayerLeaveZone`**: its `player->GetMap()` (`OutdoorPvPMgr.cpp:150`) is only
one of several `Object::GetMap()` consumers in `WorldSession::LogoutPlayer` (`GetBattleground`,
`RemovePet`, `ExitAllAreaTriggers`, `SaveToDB`, and `Player::ResetMap`'s own
`GetMap()->UpdateIteratorBack`) - a guard there would only move the next `ASSERT(m_currMap)`
downstream. Defense in depth, if ever wanted, belongs at the invariant
(`LogoutPlayer` skipping the world-dependent block when `!_player->FindMap()`).

Raw captures: `stacks/slice-item66-logs-20260928-230705/` (`item66-runA1.log`, `item66-runA2.log`,
`item66-ctrl.log`, `item66-after-fixbuild.log`, `item66-caseC.log`).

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

**157 completed (the four remaining books), live-verified.** The slice made no commit, created no branch and touched no
`trinitycore/` file - the deliverable is the world-data file alone, which is why it respected the serial-integration note.
Each destination is anchored to something the client itself places, and each book's own gossip text names it:

| book (own ring) | its text (client broadcast_text) | destination | anchor |
|---|---|---|---|
| 194712 (top, 509) | "...to the middle ring within the Crystal Chambers." | (-5336.90, 1004.59, 425.67) |
the position of the client's own book that stands on the middle ring (guid 9001906) |
| 194713 (middle, 425) | "...to the Mausoleum of Legends Entrance." | (-5336.72, 952.38, 426.69) |
the shaft-facing edge of the Mausoleum of Legends surface, where the client's own "Return from Mausoleum" book (195432) sits |
| 194714 (bottom-ish, 344) | "...to the bottom ring within the Crystal Chambers." | (-5312.38, 1066.58, 340.53) |
the client's own book on the bottom ring (guid 9002015) |
| 194715 (bottom, 340) | "...to Sindragosa's Lament." | (-5318.85, 1097.99, 339.55) |
the client's own AreaPOI.db2 label for that exact name (id 7115) |

**Verified in the live DB**: all four rows present with `event_type` 62 (`GOSSIP_SELECT`) on each book's own menu,
`action_type` 62 (`TELEPORT`) to map 2515 at those coordinates and `target_type` 16 (`INVOKER_PARTY`); all five books now
`SmartAI`; the four cosmetic copies (194618, 195432, 195434, 199545) still have no `AIName` and no
`creature_template_gossip` row, as instructed. The updater applied the file itself (`world.updates` hash `1CAF1008...`,
state `RELEASED`).

**Two destinations the slice could not pin exactly, flagged rather than smoothed over.** (1) `194713`'s "Entrance" has
**no coordinate in any client data**: the client labels two places "Mausoleum of Legends" and neither is an entrance, so
it used the wing's shaft-facing edge and marked the alternative (`AreaPOI 7114`, 162 yd away inside the same navmesh
surface) as an `[INFERENCE]`. (2) `194715`'s "Sindragosa's Lament" sits at the **same ring height** as the book's own
spawns (339.5 vs 340.5), 33 yd away on a neighbouring surface - a real move, but not a change of floor; LittleWigs labels
that leg "Proceed to Crystal Chambers" while the gossip text names Sindragosa's Lament, and the slice followed the text
and said so. It also notes the party half of `SMART_TARGET_INVOKER_PARTY` was exercised only solo (that target type is
item 141's, user-confirmed in game), and that its measurement harness edits are throwaway and not in the file.

### 88 shipped (patch 0189, `bots` `c00e6e82e9`) - the ready popup draws the role it is sent

**The item had been chased in the wrong place.** The Dungeon Finder's "Dungeon is ready" popup
draws its "Your Role" line from `GetLFGProposal()`'s role string, and four different encodings of
`SMSG_LFG_PROPOSAL_UPDATE.Players[].Roles` had been sent live (the `LFG_ID_TO_ROLES` table read as
an id space, the 1-based damage-first ids, the modern `LFGRole`, the raw mask) without the line ever
changing - because the client was not reading that field at all.

**Root cause: one misplaced bit block.** The packet's three header bits (`ValidCompletedMask`,
`ProposalSilent`, `FailedByMyParty`) sat between the member count and the member records (the 7.x
layout this struct was reverse engineered from in 2017). The 12.1.0 client expects them **after**
the records - the shape TC's own 12.1.0 passes gave the sibling LFG packets (`LfgPlayerDungeonInfo`,
`LFGRoleCheckUpdate`, `LFGUpdateStatus`) - so it read the member array **one byte early**: every
`Players[].Roles` it saw was the previous seat's *flag* byte, `Me` landed on the wrong seat, and
`GetLFGProposal()`'s role was always `NONE`, which the client's own fallback draws as "Damage".
Once the bits were moved, the same field read as the client's `PLAYER_ROLE_*` **mask**
(`1 -> NONE, 2 -> TANK, 3 -> TANK, 4 -> HEALER, 5 -> HEALER, 8 -> DAMAGER, 24 -> DAMAGER`), so
`lfg::ClientRoleId` (patch 0150's 0/1/2, and the later 2/3/1) was not only wrong but destructive -
it turned a healer's `0x04` into `Leader|Tank` and a dps's `0x08` into a bare `Leader`. It is
deleted and the finder's mask goes out unconverted.

**How it was measured** (this is the transferable part): a throwaway server-side override of the
per-member `Roles`/flag bytes (a file `SendLfgUpdateProposal` read), plus the test addon's new
on-screen readout (`/wth overlay`, `Modules/Overlay.lua`) that shows the raw tuple and every member
string next to the drawn label. The *drawn text alone cannot tell `NONE` from `DAMAGER`* - the
client rewrites the former into the latter - and the popup is drawn once per proposal and never
redraws, so every earlier "the line stayed Damage" reading was consistent with several hypotheses at
once.

**Verified live** on the slice's headless client, all three seats: Tank -> "Your Role: Tank",
Healer -> "Healer", Damage -> "Damage" (whose tuple reads `DAMAGER`, not `NONE`), with every member
row reading the role its mask names. Screenshots and crops are in
`stacks/wlprobe/client-evidence/` (`20260928-195001-final-tank.png` + `ov-final-tank.png`,
`20260928-195120-final-healer2.png` + `ov-final-healer2.png`, and
`20260928-200525-frame-state.png` for the dps seat, whose overlay reads
`role=DAMAGER ... 1:DAMAGER 2:TANK 3:DAMAGER 4:DAMAGER 5:HEALER`).

Two side findings recorded in `ROADMAP.md`: a slice whose pool has no healer-capable bot online can
never resolve a tank-queued human's wait (item 193; `Bot.AutoLogin.Max = 8` fixed the slice run),
and a stale dungeon *selection* in the client's frame makes the server refuse the join with
`LFG_JOIN_NO_SLOTS` - client-side, not a server defect.


## Moved out of ROADMAP-done.md (2026-09-28, status-only pass)

- ROADMAP-done.md row (item 190, verbatim): | 190 | **the client slice**: a slice can run a real headless game client on its own server - Xvfb 1280x720 on the 3090 (CDI), the stack's own Wine/Proton prefix and a reflinked copy of the 126 GB client tree (0 new bytes each), driven by `./client.sh` (`launch` ≈20 s to the character list, `enter-world`, `shot`/`record`, `key|type|click`, `logs`, `addon install|dump`, `evidence`), with three display modes (`headless`, `visible` = Xvfb + x11vnc on 127.0.0.1 for the human, `host` = a window on the host's own display) and one network namespace for worldserver+bnetserver+client so every address is `127.0.0.1` like the live stack. Verified end to end: auto-login via `login.txt`, character select, world entry (`characters.online`), screenshots an agent can read, VNC handshake accepted, the test addon's LFG dump (`LFGDungeonReadyDialogRoleLabel` next to the queued roles) | `docker/Dockerfile.wowclient`, `docker/client-entry.sh`, `client.sh`, `stack.sh --with-client`/`--client-display`, `stacks/compose.slice.yml`, `stacks/compose.client-vnc.yml`, `stacks/compose.client-hostx.yml`, `tools/client-testing/addons/WowTestHarness`, `.omp/skills/wow-client-slice`, `docs/dev-stacks.md` (*Client slice*) |

- ROADMAP-done.md row (item 192, verbatim): | 192 | **an X-free client slice**: `--client-display sway` runs a headless **sway** compositor inside the client container (no X server, no XWayland), the client rendering through `winewayland.drv`, so the agent gets pixels (`grim`, `wf-recorder`) and input (`wlrctl` for the pointer, `dotool` for keys) at 13 % of a core against Xvfb+X11's 110 %.  Four requirements, each documented with its failure mode: a GPU renderer (`GBM_BACKENDS_PATH` - Mesa's only knob), a libseat session (`seatd` + `SEATD_VTBOUND=0`), the device cgroup for the created input nodes, and a uinput device on the seat before the client starts.  Residual: `wayvnc` (the human's viewer) is in the recipe but not wired into the mode, and uinput input is kernel-global by nature - the door out is the virtual-input protocols (used for the pointer) or `libei` | `docker/Dockerfile.wowclient`; `stacks/compose.client-sway.yml`; `docker/client-entry.sh`; `client.sh`; `etc/sway/config.headless`; slice `wlprobe` |



## Session append 2026-09-29 (evening) - item 218's two open halves, the loot batch boots, the compile loop

**Why an A/B at all.** The cascade (0210-0213) had never been measured *with the revive off*, and that
is the experiment's whole point: with the 4 s in-place corpse revive already on, a wiped party comes back
where it fell, so a wipe never forms and the cascade's own trigger (`Bot.Dungeon.WipeDeaths = 3`
simultaneous dead) is unreachable - the pile-up is dispersed before it grows. Turning the in-dungeon revive
off (`Bot.CorpseRecovery.InDungeons = 0`, patch 0213) let a real wipe form, and the cascade fired end to
end: the latch at 3/5 dead, 6 `wipe disengage` lines over 0-75 s, `stood down on its wipe policy` at 90 s,
then `instance run: 2 pull(s), 9 death(s) ... (the group is gone)`. Two findings came out of it, and both
were defects rather than measurements:

- **zero dead members came back by any path** in those windows - the run's own book had no recovery at all;
- **the run controller is ticked only from a living member**: `BotAI::UpdateAI` returns at the
  corpse-recovery gate before `BotDungeonMgr::UpdateBot` runs, so with the last survivor down neither
  recovery nor R8's 90 s bound could fire - a wedge that froze a run permanently (the last arm stayed
  frozen to teardown).

**0214, the two halves.** (a) `BotAI::UpdateAI` now runs the wipe policy for a *downed* bot too, before
its corpse-recovery gate (`BotAI::HandleDungeonDeath` -> `BotDungeonMgr::UpdateWipeDowned`), so the book
advances when **every** member is down and R8's bound fires - all five deaths are recorded instead of the
run freezing. (b) A death on a dungeon map is handled **server-wide**: a human revives at the dungeon's
entrance through `Player::RepopAtGraveyard`, a bot through
`BotAI::HandleDungeonDeath`/`ReviveAtDungeonEntrance`, and the entrance is resolved per map from the map's
own areatrigger - `ObjectMgr::GetMapEntranceTrigger` -> `world_safe_locs`; map 34 (The Stockade) resolves
to `world_safe_locs` 3599, "Stormwind Jail Entrance Target". New key `Death.DungeonReviveAtEntrance`
(default 1).

**The corpse run that was deliberately not built.** The mine's answer to a dungeon death is a *corpse
run* - release, spirit-heal, walk back. The user rejected it as too error-prone (the walk needs pathing
through a packed instance the bots only half understand), so the revive-at-entrance rule replaced it and
R4's `Bot.Dungeon.WipeReviveOffsetYards` offset stays for the open world only. Verified live after
promotion (slice `slice-wipe218c`): a 131 s Stockade run reached its summary with members dead, all 5
deaths were recorded, and a non-recoverable wipe ended the run instead of spinning.

**The loot batch's method, and the calibration that makes it checkable.** The nine gear files
(`2026_09_29_80`-`88`, 148 rows) are the first loot in this repo authored from an external observation
rather than from the client's own tables. wowhead's per-NPC *normal-encounter-journal* lists give a count
and an `outof` for each item, so a row's chance is a measured rate (`Chance = count/outof*100`) and not a
guess; the method was calibrated against a file already in the tree (the Azure Vault's `193633` =
1108/5249 = 21.11) and every one of the 148 item ids was resolved against the client's `ItemSparse` **by
name** before it was written. `GroupId 0` is deliberate and documented in each file's header: it
reproduces wowhead's independent per-item rolls, so a kill can legitimately yield nothing - the *expected*
count is right, the *variance* is not retail's (that shape is question D2). The spawn pass (`90`-`95`, 7
rows, guids 11800156-11800162) authored the bosses that existed as `creature_template` rows and were
spawned nowhere; their coordinates come from the guide rows (measured 2.9-121.4 yd error) with z/facing
copied from the nearest same-area spawn, which is why only their placement is still unverified.

**The carrier check, and the verdict that was not a data defect (l5).** Before authoring loot for the
Azure Vault's boss kill rows, the rows were checked for a carrier: 2515's step 2 kills `199614`, and
`199614` is a *second* `Telash Greywing` - `UNIT_FLAG_IMMUNE_TO_PC|IMMUNE_TO_NPC`, no `ScriptName`, only
the map-wide quest item declared - standing as scenery (our own `azure_vault.h:45-54` says so). It is
**not** a loot carrier and no loot was authored for it (dead data, and it would double-roll if it ever
became killable). The real defect is upstream of the loot: the guide's 2515 step 2 should kill the
scripted `186737` (`boss_telash_greywing`, `LootID = 186737`, same display model), not the scenery. The l4
rule ("key the guide to what is actually spawned") is satisfied by 199614, so it cannot decide the tie -
that is question D1.

**The compile loop, measured rather than guessed.** `dev-loop.sh`'s fast cycle hid a real cost on a fresh
worktree: clang bakes each input file's mtime/inode into the PCH, `git worktree add` stamps every header
with its checkout time, and ccache keys on the PCH - so two slices produced 117 389 888- vs
117 389 912-byte PCHs from md5-identical inputs and flags, leaving 1 229 of 1 617 objects unshareable and
a lifetime hit rate of **6.96 %**. Three fixes (decision w4): `-fno-pch-timestamp` at both configure
sites, `CCACHE_MAXSIZE=30G` (the shared volume was pinned at its 5 GiB default with 784 lifetime
evictions), and a `JOBS = 28/N` budget instead of `-j32` per builder, so N slices cannot oversubscribe
16c/32t and jitter a live run's measurement. One trap came out of it: the bare `-fno-pch-timestamp` is a
**`-cc1`** option and clang 19's *driver* rejects it (`did you mean '-Xclang -fno-pch-timestamp'?`);
commit `47c4fad` fixed both sites, and the Dockerfile's copy is the ungated one `wow-promotion` exercises.

## Session append 2026-09-30 (evening) - item 269: the audit, the last two hard-coded spell tables, and a derived-spell token

**The question was an audit** ("are there still hard-coded rotations/spell casts, or is it all
DSL-from-SQL now?") and the answer was *almost*: one cast site (`RunDslLadder`), 56 rows / 53 ladders /
606 rules / `0 refused`, `bot_rotation` + `bot_rotation_condition` + `bot_strategy` dropped - and
exactly **three** C++ tables still naming spell ids, two of them combat. Both went, and the audit is
what made the change small: knowing there is *one* cast site is knowing there is one place a spell can
come from.

**The measurement decided the design, twice.**

* *Taunt.* `SpellEffect.Effect = 114` (`SPELL_EFFECT_ATTACK_ME`) is carried by **5 of the 6** class
  taunts as real `SkillLineAbility` class abilities (355 warrior, 62124 paladin, 56222 DK, 6795
  druid, 185245 DH) - so the six-id switch could become a *derivation*. The sixth, the monk's 115546,
  **cannot** be discovered: it is a class ability (mask 0x200) whose only effect is `Effect = 3`
  (`SPELL_EFFECT_DUMMY`, `TriggerSpell = 0`), and its taunt sits on 116189, which the core's monk
  script casts and which has **no ability row at all**. That is why the engine keeps exactly one id
  (`CLASS_MONK -> 115546`) with the measurement in the comment: one id that says why beats six that do
  not, and the alternative - pasting 115546 into the monk's ladders - would have hidden the same id in
  the data with no explanation.
* *Imbue.* `GetSpellWeaponEnchants` was **already** reading the spell's own
  `SPELL_EFFECT_ENCHANT_ITEM_TEMPORARY`; the two-row `GetWeaponEnchantSpell` was only the fallback for
  the pair whose enchant a core **script** applies. 33757 and 318038 are a bare `SPELL_EFFECT_DUMMY` in
  DB2, and `spell_shaman.cpp` casts 334294/334302 (each `Effect = 54`, enchant ids 5400/5401). So there
  was nothing to discover - the *ladder* names the enchant spell now, and the bridge table is gone.
  The instruction was "discover from spell effect"; the honest answer is that for these two the effect
  is one hop away in C++ and not in the data, so the fix is to name the right spell.

**The grammar answer the user asked for: yes, one token.** The productions are `'cast' id [target]`
with `id` a number, and a bare name is already an atom (`SYMBOLS[]`), so `ready(x)` parses today - what
was missing is a name whose value is a **function of the bot**. `taunt` is that: legal as the action's
id *and* as an expression atom, resolved through the same function, and declared in the C++
`DERIVED_SPELLS[]` so `dslcheck.py --check-engine` cross-checks it exactly like the gate vocabulary
(the cross-check caught this session's own first regex, which assumed an unqualified enumerator - the
drift alarm earning its keep before the change was recorded). It also collapses what would have been
six ids pasted into 23 ladders plus a regenerated row for every one: a class with no taunt resolves the
token to `0`, which every gate and the cast path answer false for.

**What the slice proved, and what it did not.** `slice/taunt269` (16m36s) deleted the two tables, added
the token, and proved it live: a warrior tank cast **355 from a ladder line carrying no literal id** (30
lines, with the SQL showing no `355` anywhere in the ladder text), and the per-class matrix resolved
the monk's 115546 and the ability-walk ids (355 x3, 62124). Not run, and said so rather than papered
over: the `peels with ladder spell` line (no arrangement got a party member under attack inside the
tank's range within the cap), the runtime-teach branch (every pool bot already carried its taunt, so
the `LearnSpell` guard short-circuited - the log's other learn lines prove the absence is real, not
filtered), and the shaman imbue arm (no shaman in that pool). The token's *casting* is proven; the
peel's *targeting* is not, and that is the residual to carry.

**The row change is an edit to an applied migration, and that is the mechanism, not a mistake.**
`2026_09_30_23` is generator output ("do not edit this file; edit the .dsl and recompile"), so
regenerating it is the designed flow; the updater re-applies a migration whose **content hash moved**,
and the file is a full `DELETE + INSERT` per row, so the re-run is idempotent by construction. The live
`updates.timestamp` for `_23` moved to the promote's own boot (19:42:05), which is that mechanism
observed rather than assumed - and the hand-written cutover tail (the two drops) was re-appended
verbatim.

**Deferred, then landed the same day: `peel_taunt` (269c, patch 0312).** The column's only reader was
the deleted engine peel, so the policy field, the `SELECT` entry, the DSL directive and the column all
went. It was held back from the row change's promote on purpose: a `DROP COLUMN` is the one part of
item 269 a *stale* binary cannot survive - it prepares `CHAR_SEL_BOT_ROTATION_STRATEGIES`, which named
the column - so a restart during the rebuild would crash-loop it, where the row change only degrades
rotations. Isolated, that hazard is a diagnosis rather than a mystery, and the live check afterwards
was the point of the split: `bot_rotation_strategies` is 9 columns, the boot still reads
`53 DSL ladder(s) of 629 rule(s) and 0 refused`, and `RestartCount` stayed 0 on both services.

**The five calls, vetted.** The design was chosen under the autonomy mandate and then put in front of
the user as a digest after the promote - all five confirmed what had landed: the `taunt` token (the
grammar answer), the one documented monk id (the class discovery cannot reach), the ladder naming the
enchant spell (the imbue, where the data has no relation to discover), the 23-ladder placement, and the
full `peel_taunt` retirement. Worth recording *why* the digest was needed at all: two of the five are
places where the instruction ("discover it, like Resurrect"; "discover from spell effect") and the
client data disagreed, and the measurement - not preference - is what decided them.

> **2026-10-04:** `ROADMAP-done.md` was removed; this archive and [`roadmap-index-intros-2026-10-04.md`](roadmap-index-intros-2026-10-04.md) are where its prose lives now.
