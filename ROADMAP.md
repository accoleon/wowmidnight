# WoW: Midnight — bots: handoff & roadmap

Planning state for the **player bot framework** workstream, moved out of
[`AGENTS.md`](AGENTS.md) on 2026-09-24 (legacy item `4.14`). `AGENTS.md` keeps the current
status, the architecture/feature sections, the configuration and the build/verify
commands; this file keeps the flat, priority-ordered roadmap and the context-cleared
handoff (a snapshot as of 2026-09-25, at the end of the file).

**The roadmap is one flat list.** *Open work* comes first, ranked, each item with its
full plan; then *Done*, one line per finished item with its patch and a pointer to the
`AGENTS.md` section that documents what shipped. Nothing is nested any more, and every
item shows its **legacy number**, so references written under the old two-level scheme
(*roadmap item 6/7/11/13*) still resolve — see *Legacy reference map*.

---

## Open work

Ranks **2–5** follow the payoff order recorded in the handoff block (rotation conditions →
gear → travel); **6, 8, 9** are independent follow-ups the block never ranked, so reorder
those freely. (Items 1, 3 and 7 — the target-side rotation gate, the M4 utility layer and the
quest-defect triage ledger — are done; see items 26, 27 and 25. What item 3 left behind is
*per-spec* condition rows, which is item 2's job.)

### 11. Mine the NokrebCore repack for portable fixes and features (requested 2026-09-25)

`NokrebCore/` is a shipped **Windows repack** (no C++ sources): `worldserver.exe` (29 MB),
its `worldserver.conf.dist`, an `install_patch.py` patch installer and a `patch/` tree of SQL
patches (`auth`, `characters`, `world`, `hotfixes`, `high_prority`, `npcbot`, `FSB`), plus a
192 KB `SQL Fixe.sql` in the repository root. It clearly contains work we do not have —
`high_prority/Custom_DemonHunter_Spell_Fixes_patch.sql` (38 KB),
`ArmorTalentHotfixes_patch.sql`, `characters/ChromieTime_characters.sql`,
`characters/Warband/`, `characters/TradingPostClubFinder/`, `characters/Archeology_characters.sql`
and a 700 KB `FSB/followship_database.sql`.

**Deliverable:** `nokrebcore-findings.md` — a per-file catalogue (what each patch fixes, the
target database, and whether it is portable data or depends on their custom C++), the config
surface they have that we do not, the feature list the binary exposes (ChromieTime, NPCBots,
FSB, Warband, …), and a ranked shortlist of what to port with the evidence for each claim.

**Constraint:** their fixes target *their* build (a fork of an unknown TrinityCore revision),
so nothing is applied blindly: every candidate is re-validated against our live world/
characters DB before it goes into `local_sql_fixes/`.

### 2. Rotation priority lists authored from ClassCodex (legacy `4.11`)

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

### 4. Bot autogearing runtime (`BotGearMgr`) (legacy `4.8`) — ⏸ PAUSED 2026-09-25

> **Paused by request.** The runtime exists and compiles, but it is **not published to the
> patch series** — it lives on the local `bots` branch as commit `WIP (paused): BotGearMgr`
> (branch 41 commits vs 40 published patches; `work.sh status` says so). `Bot.AutoGear.Enabled`
> is `0` in `configs/worldserver.conf`, and the running containers are on the **last verified
> image** (patches 0001-0040), so nothing about the paused work is live.
>
> **Done:** `BotGearMgr.{h,cpp}` (Load / ScoreItem / Evaluate / TryEquipUpgrades / UpdateBot /
> DescribeItem / GetGearSpec), the five `bot_gear*` statements, hooks at
> `BotLootMgr::LootCreature`, `BotAI::UpdateAI` (5 s catch-all: also covers login and
> level-up) and `BotMgr::LogoutBot`, `.bots gear <botname> [<limit>]` (RBAC 1008 +
> `sql/updates/auth/master/2026_09_25_02_auth.sql`), `Bot.AutoGear.*` in the dist config.
> Verified live: the manager loads (`53 ruleset(s), 565 stat weight(s), 21 item type(s),
> 16 stat key(s)`) and `.bots gear` gives correct verdicts on real bags (Hearthstone, the
> quest extinguisher and water "not equippable"; a shirt "not a mapped type").
>
> **Resume here (in this order):**
> 1. **Fix the equip loop found in the first live run.** A bot re-equipped the same item over
>    and over: `Bot 'Furybot' equipped CLOTH (item 11475) in slot 14: score 0.0 > 0.0` (five
>    times in one pass). Two bugs behind it: the swap does not free the item from the bags
>    (so the next scan sees it again) and the comparison logged `0.0 > 0.0` (either
>    `ItemTemplate::GetArmor(itemLevel)` returns 0 for a low-level scaled item, or the
>    "already equipped" detection is wrong). Re-check the `CanEquipItem`/`dest`/`EquipItem`
>    pattern against core usage (`cs_misc`'s `.additem`/`HandleEquipItemCommand` is the
>    reference) before anything else.
> 2. Verify `docs/bot-autogearing.md` §6 end to end: an upgrade from a loot drop logged as
>    `equipped <TYPE> (item N) in slot S: score a > b` with `character_inventory` matching;
>    then the negative cases (cloth for a warrior, an agility weapon for a frost mage, a
>    level-20 item for a level-10 bot, the `CLOTH=-27` armour transition) and
>    `Bot.AutoGear.Enabled = 0` leaving equipment untouched.
> 3. Only then `work.sh publish` (patch 0041), rebuild the image, recreate the containers
>    (which also applies the RBAC 1008 auth update) and un-pause the config.
>
> **Known polish:** an item that is mapped to a type only for another inventory type (a
> shirt) reports *"item class 4 subclass 0 is not a mapped type"* — right in effect, poor
> wording. `itemKey` lookups for `MISCARM` need the inventory-type check that `GetTypeKey`
> already does.

### 4b. Bot autogearing runtime (`BotGearMgr`) — original design (legacy `4.8`)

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

### 5. Travel optimizer: flight master vs walking vs mount vs hearthstone (legacy `4.7`) — ⏸ PAUSED 2026-09-25 (not started)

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

**First slice:** a `BotTravelMgr::EstimateTravelTime(bot, dest)` with just
`walk` + `mount` + `hearth`, logged next to the guide's `goto` steps, so the estimates can
be compared with reality before any mode is *executed*. Until the executor exists, long
cross-zone `goto` steps stay watchdog-bounded.

### 6. Objective types with no handler (legacy `4.10` residual) — ⏸ PAUSED 2026-09-25 (not started)

The ITEM objective path is done (item 18), but the other objective types are still
unhandled — for those the guide step only walks to its hint coordinate and times out:

|objective type|guide steps|quests|
|---|---|---|
|`GAMEOBJECT`|3 078|816|
|`CRITERIA_TREE`|1 059|428|
|`PROGRESS_BAR`|668|242|
|`TALKTO`|630|185|

`AREA_TRIGGER_ENTER`/`EXIT` (19/20) are credited by *area trigger entities*
(`AreaTrigger.cpp` → `UpdateQuestObjectiveProgress`), which is server-side and needs no
client packet — untested here. `AREATRIGGER` exploration quests are credited at the guide
point (patch 0031). Next: a game-object objective handler (spawn search by
`gameobject_questitem` / the objective's `ObjectID`, walk into interaction range, credit)
and the same triage the ITEM path got. The `bot_problematic_quests` ledger (item 7 → 25)
already records the steps that fail for this reason as `objective_unhandled` rows, with the
objective type and id in `detail`, so the work list fills up as the bots hit them.

### 7. `bot_problematic_quests`: a live triage list of quest defects (legacy `4.15`) — done

Implemented 2026-09-25 as patch 0036 - see **item 25** below, and the AGENTS.md section
*Quest-defect triage ledger (`bot_problematic_quests`, patch 0036)* for the design, the
reason keys and the live evidence. The optional `.bots problems [--fixed]` command (RBAC, like `.bots rotation`) to list and
close rows without SQL is **done** — see item 28 (patch 0039).

### 10. Phase-aware target search (found during item 27 verification)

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

### 8. Carry the item id in the compiled guide route (legacy `4.5`)

Patch 0015 follow-up. `bot_guide_step` has no `item_id` column, so the guide compiler drops
the `##<id>` on `use`/`cast` steps and the runtime infers the quest item from the inventory
(`ITEM_CLASS_QUEST` + `ITEM_SPELLTRIGGER_ON_USE`). Add an `item_id` column to the schema,
emit it from `tools/guide-compiler/compile_guides.py`, load it through
`CHAR_SEL_BOT_GUIDE_STEPS`, and prefer it in `DoUse` so a bot carrying several usable quest
items always uses the one the guide names.

### 9. Victory Rush in the baseline warrior rotation (legacy `4.4`)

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
  (commit after the paused `BotGearMgr` WIP) and must be folded **into patch 0022** at the
  next `work.sh publish`, not shipped as a patch of its own.
* *Still open:* the "killing blow that yields experience" gate. `bot_rotation_condition`
  cannot express it, so until a condition column (e.g. `recent_kill_with_yield`) or a
  bot-side grant exists, the step is gated only by the Victorious aura the core's own
  passive provides - correct data, but it cannot fire until the proc exists. Verify by
  watching a warrior bot's `character_aura` for `32216` after a kill. (M4)

---

## Done

One line per finished item: what shipped, the patch, and the `AGENTS.md` section that
documents the behaviour.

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

## Legacy reference map

Before this restructure the roadmap had two levels: top-level items `1`–`6`, and items
`1`–`15` nested inside top-level `4` (the questing/rotation priorities). A bare reference
such as *roadmap item 6* meant the **nested** item `4.6`; the top-level items were always
referenced in context (`.bots` commands, packaging, …). Bare numbers in the handoff block
below, in the `AGENTS.md` prose written before this pass, and in the commit messages of
patches 0035 therefore resolve through the `4.N` rows.

| legacy | item | now |
|---|---|---|
| top-level `1` | verify the initial goal end-to-end | 10 |
| top-level `2` | `.bots` commands | 11 |
| top-level `3` | per-bot AI loop | 12 |
| top-level `4` | bot goals + questing (the container item) | 13 |
| top-level `5` | persisted bot roster | 21 |
| top-level `6` | packaging | 23 |
| `4.1` | looting + simulated auto-sell | 14 |
| `4.2` | ground-effect avoidance | 15 |
| `4.3` | class ability rotations (engine/level gating/baseline) | 16 — utility residual done as 27, spec rows in 2 |
| `4.4` | Victory Rush in the baseline rotation | 9 |
| `4.5` | item id in the compiled guide route | 8 |
| `4.6` | auto-login pool + relogin | 22 |
| `4.7` | travel optimizer (`LibRover` model) | 5 |
| `4.8` | bot autogearing (data done, runtime open) | 4 |
| `4.9` | rotation condition layer for the class defaults | 17 — follow-up in 1, done as 26 |
| `4.10` | M3 collect/loot objectives | 18 — residual work in 6 |
| `4.11` | rotation priority lists from ClassCodex | 2 |
| `4.12` | skip already-satisfied guide steps | 19 |
| `4.13` | persist the guide cursor and resume it | 20 |
| `4.14` | split the roadmap out of `AGENTS.md` | 24 |
| `4.15` | `bot_problematic_quests` triage ledger | 7 → 25 (done 2026-09-25) |

---

## Handoff (context-cleared resume block, 2026-09-25)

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
superseded by *Open work* above (the series is **37 patches** now, with
`Bot.AutoLogin.Min = Max = 5`). Of the items it lists: `4.14` (this split) is **done**
(item 24), `4.15` (`bot_problematic_quests`) is **done** (item 25), `4.9`'s target-side
follow-up is **done** (item 26, patch 0037), `4.3`'s utility residual is **done** (item 27,
patch 0038 — what is left of it is per-spec rows, item 2), and the bare numbers
`(6)`, `(7)`, `(11)` resolve through *Legacy reference map* to items 22, 5 and 2.
