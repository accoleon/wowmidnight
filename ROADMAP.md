# WoW: Midnight \u2014 bots: handoff & roadmap

Planning state for the **player bot framework** workstream, moved verbatim out of
[`AGENTS.md`](AGENTS.md) on 2026-09-24 (roadmap item 14). `AGENTS.md` keeps the current
status, the architecture/feature sections, the configuration and the build/verify
commands; this file keeps the context-cleared handoff and the prioritised roadmap.

**Numbering is stable**: items 1-6 are top level, and items 1-15 are nested inside item 4
(the questing/rotation priorities) — references such as *roadmap item 6/7/11/13* mean the
nested items. Every item keeps its plan and its status (`Done (date, patch NNNN)` once
implemented), so the numbers always resolve.

## Handoff (context-cleared resume block)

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

**Updates since this block was written:** item 14 below is **done** — this file *is* the
split. Item 15 (`bot_problematic_quests`) is still open, and the patch count / live stack
state in the block above are as of the move (34 patches, `a352b1fa9017+`).

## Roadmap / next steps

1. Verify the initial goal end-to-end (account + level-1 human warrior + Elwynn + online).
2. ~~Add a console/GM command (`.bot create|login|logout|list`) so bots can be driven at
   runtime without a config change.~~ **Done (2026-09-23):** `.bots create`, `.bots login`,
   `.bots logout`, `.bots invite` and `.bots list` are implemented in patches 0002/0004/0005,
   registered in `cs_script_loader.cpp` and backed by RBAC permissions 1000–1004 (GM level
   3). Bots now get dedicated game accounts, so several can be online at once.
3. ~~Add a per-bot AI loop (`BotMgr::Update`) — first a no-op/tick, then a minimal
   idle/wander `PlayerAI`-style controller driven from the world update.~~ **Done
   (2026-09-23):** patch 0006 adds `BotAI` (`PlayerAI` subclass). `BotMgr::Update()`
   installs it on every in-world bot; grouped bots follow their group leader
   (`Bot.Follow.Enabled`/`Bot.Follow.Distance`), ungrouped bots idle. Verified live with
   two bots (leader moved, follower followed and stopped ~5 yards behind).
4. ~~Give bots an overarching **goal** (`leveling`/`raiding`/`dungeoning`/`pvping`) that
   dictates what they do, starting with `leveling` (active below max level), and answer
   `state goal` in party/raid chat.~~ **Done (2026-09-24):** patch 0007 adds
   `enum class BotGoal` + `BotMgr::GetBotGoal` (below `MaxPlayerLevel` → `Leveling`, else
   `None`), makes `BotAI` consult the goal (leveling → follow, no goal → idle), and adds
   `BotMgr::HandleGroupChat` wired to the party/raid chat handler: when someone says
   `state goal`, every bot in the group replies in the same channel with
   `My current goal is leveling.`. `.bots list` shows the goal. **Also done (2026-09-24):**
   patch 0008 persists the goal per character (`character_bot_goal`), loads/derives it on
   login, and adds `.bots goal <botname> <goal>` (RBAC 1005) to select it. **Questing
   started (2026-09-24):** patch 0009 adds `BotGoal::Questing` + `BotQuestMgr` and the
   M1 hard-coded Northshire route, verified live (level 1→3, `restarts=0`); it also fixes
   the bot-session `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` visibility bug.
   **M2 done (2026-09-24, patch 0010):** DB-driven Zygor routes; `BotGuideMgr` selects a
   route by race/class/level from `bot_guide_map` and `BotQuestMgr` executes it; verified
   live through six rewarded quests (level 3→4). See *Questing strategy (M1+M2)* and
   `docs/bot-questing-strategy.md`.

   **Near-term priorities after the M2 live test (2026-09-24):**
   1. ~~**Looting (highest priority)** — the bot never loots corpses, so item objectives
      (e.g. *Blackrock Invasion*: 8× `Blackrock Orc Weapon`) never complete. Open the
      corpse loot window and auto-store quest items (`Player::SendLoot` + `Loot::AutoStore`).~~
      **Done (2026-09-24, patch 0011):** `BotLootMgr` opens the corpse loot view via
      `Player::SendLoot` and takes money (`HandleLootMoneyOpcode`) and items
      (`Player::StoreLootItem`, which credits quest objectives); when a loot item does not
      fit it simulates a vendor sale by destroying low-quality junk and crediting the
      vendor price. Verified live; see *Looting + simulated auto-sell*.
   2. ~~**Ground-effect avoidance** — the bot stands in the Blackrock camp fires and dies
      repeatedly; detect and avoid harmful dynamic objects / area auras.~~ **Done
      (2026-09-24, patch 0012):** `BotQuestMgr::AvoidHazards` walks the bot out of harmful
      persistent area auras (dynamic objects) and creature periodic-trigger fires (the
      Northshire Vineyard fire trigger); the bot never flees the mob it is fighting.
      Verified live. See *Ground-effect avoidance*.
   3. ~~**Class abilities / rotation** — the bot is auto-attack-only, so it loses to
      same-level mobs. TrinityCore has **no server-side Single Button Assistant** (only
      unused `AssistedCombat*` DB2 metadata; the feature and its 25 % cast throttle are
      client-side).~~ **Done (2026-09-25, patch 0013):** the `AssistedCombat*` spell
      priority lists are compiled into `characters.bot_rotation` and replayed by
      `BotRotationMgr` with a hand-authored condition layer; **Fury** was verified live
      on a fresh level-1 warrior that quested and fought with abilities. **Baseline
      (2026-09-25, patch 0014):** below level 10 the bot now runs its **class baseline**
      rotation (auto-learned abilities compiled into `bot_rotation` under
      `100000 + class`), so a low-level warrior uses Charge/Shield Slam/Slam instead of
      casting Slam only. **Next:** add the condition rows for Arms/Protection and the
      other classes, then M4's combat refinements (interrupts, defensives, racials,
      stance handling). (M4)
   4. **Victory Rush in the baseline warrior rotation (roadmap).** `Victory Rush`
      (34428) is an auto-learned warrior ability that is only usable within 20 s
      after the bot lands a killing blow that yields experience/honor, and it
      "strikes the target, causing (47.2 % of Attack Power) damage and healing
      you for **10 % of your maximum health**" (Wowhead; the extracted
      `SpellEffect.db2` entry for 34428 carries the matching `0.1` heal
      coefficient). It is deliberately left out of the current class baseline
      priority list (`BASELINE_ROTATIONS` / the compiled `bot_rotation` rows
      under spec `100001`) because the condition layer cannot yet express
      "usable after a kill". Add it as a **low-priority** baseline step gated by:
      the bot knows the spell and it is off cooldown, the recent-kill proc
      (`Victory Rush!`-style aura) is present, **and** `self_hp_max = 90` so it is
      only cast when current health is under 90 % of maximum and the 10 % heal is
      not wasted. Verify the effect against `SpellEffect.db2` (spell 34428)
      before wiring the condition rows; the hand-authored conditions live in
      `local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql`.
      (M4)
   5. **Carry the item id in the compiled guide route (patch 0015 follow-up).**
      `bot_guide_step` has no `item_id` column, so the guide compiler drops the
      `##<id>` on `use`/`cast` steps and the runtime infers the quest item from the
      inventory (`ITEM_CLASS_QUEST` + `ITEM_SPELLTRIGGER_ON_USE`). Add an `item_id`
      column to the schema, emit it from `tools/guide-compiler/compile_guides.py`,
      load it through `CHAR_SEL_BOT_GUIDE_STEPS`, and prefer it in `DoUse` so a bot
      carrying several usable quest items always uses the one the guide names.
   6. **Auto-login every bot at server start (roadmap; explicitly requested
      2026-09-25).** Today `Bot.Enabled = 1` spawns **only**
      `Bot.Test.CharacterName` (`Botwarrior`); every other bot needs a manual
      console/`.bots login <botname>` after each worldserver start, which is both
      tedious and the reason each verification round in this session needed
      three console commands plus a wait. Desired behaviour: with `Bot.Enabled`
      on, the framework brings the whole pool up by itself. Add
      `Bot.AutoLogin.Min` / `Bot.AutoLogin.Max` (defaults `0`/`0`; **target
      `Min = 5`**) and at startup: select the bot characters (game accounts under
      the shared `Bot.Test.Email` Battle.net account, in a stable order), create
      new human characters with random `NameGen.db2` names
      (`sDB2Manager.GetNameGenEntry(race, gender)`) when the pool is short of
      `Min`, log them all in up to `Max`, and park the rest. Keep the count topped
      up afterwards (relogin on disconnect / logout, item 5) so a crashed bot does
      not silently shrink the group. `Bot.Test.CharacterName` stays as the
      single-bot compatibility path when `Min`/`Max` are 0.
      **Done (2026-09-25, patch 0035):** `BotPoolMgr` reads `Bot.AutoLogin.Min`/
      `Max`, adopts the existing bot characters of the shared `Bot.Test.Email`
      Battle.net account into `characters.character_bot_roster` (stable guid
      order), creates bots with random `NameGen.db2` names while fewer than
      `Min` are enabled, and logs in up to `Max` at startup; afterwards the
      5-second reconcile keeps the group topped up (relogin an enabled bot whose
      session is gone) and parks a bot the roster disabled, so a bot that was
      logged out explicitly (`.bots logout`) or failed 6 logins stays offline.
      Live config: `Min = 5`, `Max = 5`.
   7. **Travel optimizer: flight master vs walking vs mount vs hearthstone
      (roadmap; investigated 2026-09-25).** Zygor does *not* hardcode a mode:
      guide steps only say **where** to go (`fly <name>`, `goto <name>`, and a
      per-step `nohearth` switch), and the addon's **`LibRover`** router decides
      **how** to get there. Our compiler currently flattens all of that into a
      plain `goto`, so a bot tries to *run* across zones (e.g. Elwynn's
      *Continue to Stormwind*, quest 26394) instead of taking the flight.

      What `Libs/LibRover-1.0` actually does (examined in the client addon):
      * a **Dijkstra over a travel graph** (`NodeSetHeap`, `Node.lua`) whose
        nodes are waypoints, zone borders, taxi nodes, ships/zeppelins/trams
        (`data_transit.lua`), portals, inns (`data_inns.lua`, 1 095 lines),
        dungeon entrances and floor crossings — each *edge* has a cost in
        seconds;
      * **modes**: `walk`, `fly` (own mount/dragonriding), `taxi`,
        `hearth`/`ghearth`/`dhearth`, `portal`, `teleport` (mage),
        `astralrecall`, `useitem` (whistle/teleport items), `tram`, ship/transit;
      * **speed model** in yd/sec (source comment): run 7, ground mount 11.2,
        fast ground 14, fly 17.5, fast fly 28.7 — resolved **per zone**
        (`Lib.maxspeedinzone[map]`), so no-fly/indoor zones penalise `fly`;
      * **fixed costs/penalties**: mount-up `COST_MOUNTUP = 2`, portal 10, mage
        teleport 20, item 30, ship 240, tram 300, cross-continent 20,
        `COST_FORCED`/`COST_FAILURE = 100000`; a **hearthstone is deliberately
        priced** (`hearthlink.cost = 55`, tuned so it does not beat a short taxi)
        and every instant mode adds its **remaining cooldown** to the cost, so a
        hearth on cooldown is simply not chosen;
      * **taxi times are measured, not estimated**: `Libs/LibTaxi-1.0` records
        the real wall-clock duration of each taxi hop (`traveltime_dep` →
        arrival) and caches it per node pair (`Data-Retail/LibRoverCache_*.lua`),
        falling back to estimates otherwise;
      * options feeding the decision: `travelprefertaxi` ("Prefer flight
        paths"), `travelusehs`, `traveluseitems`, `pathfinding_speed`.

      Plan for the bots: add a `BotTravelMgr` with the same shape — enumerate
      the candidate modes for (bot, destination), price each in seconds
      (walk: **mmaps path length / `Player::GetSpeed`**; mount: same after
      summoning, if known and allowed; taxi: `TaxiPathNode` chain length / taxi
      speed — TrinityCore already ships the taxi graph in DB2, no compile
      needed; hearthstone: only if the item is off cooldown
      (`Player::HasSpellCooldown(8690)`) and the target is near the bound inn,
      then cost = cast + the walk from the inn), pick the cheapest and execute it
      (`ActivateTaxiPathTo` for the taxi path, mount spell, `CastSpell(8690)`,
      or `MovePoint`). Compile from the addon only what the server lacks:
      **transit edges** (ships/zeppelins/trams/portals with endpoints and
      durations) and the **inn list** (hearthstone targets); `data_transit.lua`,
      `data_inns.lua` and the learned cache are all plain tables, so the
      existing `tools/*-compiler` pattern applies.
      **First slice:** a `BotTravelMgr::EstimateTravelTime(bot, dest)` with just
      `walk` + `mount` + `hearth`, logged next to the guide's `goto` steps, so
      the estimates can be compared with reality before any mode is *executed*.
      Until the executor exists, long cross-zone `goto` steps stay
      watchdog-bounded (see the previous behaviour note).
   8. **Bot autogearing (partly done).** The Zygor gear advisor is compiled:
      `bot_gear_ruleset` / `bot_gear_stat_weight` / `bot_gear_itemtype_weight` +
      the key→core-data map tables, built by `tools/gear-compiler/` and verified
      (53 rulesets / 565 stat weights / 411 item-type rows, all 21 item keys
      matching real `Item.db2` entries). **Next:** the runtime `BotGearMgr`
      (scoring, `IsUsable`, `IsUpgrade`, equip-from-bags) with
      `Bot.AutoGear.Enabled` / `MinQuality` / `SellReplaced`, hooked after
      `BotLootMgr::LootCreature`, on login and on level-up; then weapon-slot
      rules (dual-wield / Titan's Grip / rogue off-hand), quest-reward picks and
      an item protection list. Design + the addon's exact rules (armour-type
      level limits, 2H/1H mismatch, uniqueness, quest-item protection, heirloom
      protection) are in [`docs/bot-autogearing.md`](docs/bot-autogearing.md).
   9. ~~**Rotation condition layer for the class defaults.**~~ **Done
      (2026-09-25, patch 0022):** `BotRotationMgr::DefaultGatesPass` gates steps
      that have no `bot_rotation_condition` row — a positive spell is skipped
      while its own aura is up and a positive heal only fires below 90 % health
      (verified: `1459` 14× in a row before, 1× after). Hand-authored rows are
      now only needed for smarter behaviour (out-of-combat buffs, cooldowns,
      cleave/AoE, power thresholds, execute windows). **New follow-up:** the
      symmetric *target* case — a negative spell without a row is re-cast on a
      target that already has its debuff (`Morlune` re-applied `34914` eleven
      times then `589`); fix with `target_aura_missing` rows per spec or by
      extending `DefaultGatesPass` with the same one-line gate.
   10. ~~**M3: collect/loot objectives can stall (observed).**~~ **Done (2026-09-24,
      patches 0027/0029/0030):** `BotQuestMgr` resolves a `collect` step's ITEM
      objective drop source from the world DB (`creature_loot_template` →
      `creature_template_difficulty.LootID`) and hunts it like a kill step, walks to
      distant targets with a point move (`MoveChase` stalls on a rejected long
      spline), and caches the hunted creature. Verified live:
      `attacking 'Kobold Miner' (entry 40) for item 773 of quest 47`. GAMEOBJECT
      objectives (3,078 steps) are still unhandled — the hint-coordinate walk is
      all there is.
   11. **Rotation priority lists + ClassCodex as the authoring reference
      (requested 2026-09-25).** The rotation system already *is* a priority
      list: `bot_rotation` rows are an ordered list per spec (`step_index`,
      `spell_id`, `min_level`), loaded from SQL into an in-memory vector per spec
      (`BotRotationMgr::_stepsBySpec`), and `UpdateBot` walks it in order and
      fires the **first** spell whose gates pass — i.e. "take the next action in
      the priority list". Baseline rows (`100000 + class`) and spec rows use the
      same structure, and `character_bot_rotation` overrides per bot. Two things
      are thin: the source list is Blizzard's Single Button Assistant, which
      deliberately omits utility (interrupts, defensives, racials, pets, hero
      talents), and only Fury + the four baseline self-buffs have hand-authored
      `bot_rotation_condition` rows (everything else relies on
      `DefaultGatesPass`).

      Reference for authoring: the client ships **ClassCodex**
      (`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`, 13 001 lines, plus
      `Sections/Rotation.lua` + `Shared/RotationFormat.lua`). It holds, per class
      → spec → **hero-talent variant** (`heroRequired`/`heroExcluded`) → level
      band, an **ordered `steps` list of human-readable priority entries** with
      `{spellId}` placeholders, e.g. *"Cast {43265} if you have a {81136} proc
      and {434157} is not currently active"*, *"in AoE (5 or more targets)"*,
      *"Cast {49028} on cooldown"*, *"Use {206930} as a filler"*. It is prose for
      human players, so it cannot be executed directly — but it is exactly the
      knowledge our condition layer lacks (and it covers utility the SBA list
      never had).

      Plan: (a) a `tools/rotation-compiler` pass that pattern-matches the prose
      and emits a **reviewable SQL draft** of `bot_rotation_condition` rows
      (`if you have a {X} proc` → `self_aura = X`; `N or more targets` →
      `min_targets = N`; `on cooldown` → `in_combat = 1`; `below N %`/`about to
      die` → `self_hp_max`; `filler` → lowest priority), never auto-applied, with
      the matched source text kept as a comment so a human can audit it;
      (b) use it to fill Arms/Protection and the other class defaults, plus
      utility steps (interrupt/defensive) as explicitly gated low-priority
      entries; (c) treat hero-talent variants as a later refinement (bots have no
      hero talents selected, so the current default variant is fine).
      **Explicitly keep the runtime as the "first passing step" walker** — no
      new queue machinery is needed; that framing is already the design.
   12. **Skip already-satisfied guide steps up front (requested 2026-09-25).**
      Zygor filters each step natively (its steps carry `isOnQuest` /
      `isQuestComplete` guards and the `#completewith`/`requires` graph), so the
      addon jumps straight to the live frontier. Our controller instead
      *discovers* satisfaction by running the step and then advancing
      (`DoAccept`/`DoTurnIn`/`DoHint`/`DoKill` all do
      `GetQuestStatus != NONE → Advance`), which costs one 250 ms tick per step
      plus, for steps with no quest link (`Goto`, bare `talk`), an actual
      walk/interaction before the cursor moves on. Live evidence: three bots had
      only **4** tracked quests each (3 rewarded + 1 complete) yet raced the
      155-step Elwynn cursor from step 17→24 and 182→184→0→2 while producing
      **zero** quest events.

      Plan: a **route pre-filter** at route selection/transition
      (`BotGuideMgr::SelectRoute` + `BotQuestMgr`):
      (a) classify every step once per (bot, guide) — a step is *satisfied* when
      its quest id is already rewarded (`QUEST_STATUS_REWARDED`), when its
      objective counters are already met, or when it is a `talk`/`goto` anchor of
      a satisfied quest (needs the step→quest linkage the compiler already has
      for kill/collect/reward steps, plus the guide's `Order` grouping);
      (b) seek the cursor directly to the first non-satisfied step instead of
      walking there, and bulk-advance runs of satisfied steps inside one tick
      (bounded) so a mostly-done route costs one pass, not 100 ticks;
      (c) recompute lazily when the bot's quest status changes (accept/turn-in)
      and on route transitions, and keep the per-step diagnostics
      (`Bot.Questing.Debug`) reporting how many steps the filter skipped.
      This also shortens the "route exhausted → idle" window after a restart and
      keeps the bots near the real frontier of their guide.
      **Done (2026-09-24, patch 0033):** `IsStepSatisfied` + `SkipSatisfiedSteps`
      (up to `MAX_STEP_SKIP` = 64 steps per tick, one summary log line per run).
      Quest-less steps follow their guide step group, else the last quest
      mentioned, else the first quest-bearing step ahead. Steps that could still
      do something (an `accept` the step itself may take, an unfinished
      `collect`/`kill`, an INCOMPLETE turn-in) are deliberately not skipped.
      Verified live: the five bots jumped `7/155 → 29/155` in one tick
      (`skipped 21 already-satisfied step(s)`), reaching the live frontier within
      a minute of login instead of re-walking the route for twelve.
   13. **Persist the bot's current guide and step; resume on login (requested
      2026-09-24; type: questing optimization).** Today `BotQuestMgr` keeps the
      cursor in memory only, so every worldserver start re-selects a guide from
      step 0 and relies on the patch-0033 pre-filter to walk the route back to
      the frontier. Persist `(guid, guide_key, step)` per bot (e.g.
      `character_bot_route`, written on `Advance` and on route transitions) and,
      for the `questing`/`leveling` goal, resume at that guide+step on login.
      Conditions and fallbacks:
      * the stored cursor is only used while the bot's **goal is unchanged**
        (`character_bot_goal`); a goal change reselects the route from scratch;
      * if the stored guide key is not among the loaded `bot_guide_step` guides,
        or the step index is out of range for it, fall back to **step 0 of that
        guide** and let the pre-filter (patch 0033) skip whatever is already done
        — never fail the login or guess a different guide;
      * the pre-filter stays as the correctness net, so a stale-but-valid cursor
        self-corrects on the first pass instead of trusting the DB blindly;
      * guidance to self-check (the requests above): if the retrieved guide/step
        is "incorrect" for the loaded routes, start at step 0 of that guide and
        re-derive the frontier from quest completions.
      Payoff: one guide load + a cursor jump instead of a full route walk after
      every restart; it also makes the live frontier observable in the DB.
      **Done (2026-09-24, patch 0034):** `characters.character_bot_route`
      (`guid`, `guide_key`, `step`, `goal`; schema shipped by the patch,
      `sql/updates/characters/master/2026_09_25_01_characters.sql`) is written by
      `BotMgr::SaveBotRoute` as the cursor moves — throttled to one write per 2 s
      (`ROUTE_CURSOR_SAVE_MS`), immediately when the guide changes (a guide key
      and a step must never be persisted apart) and unconditionally on logout
      (`BotQuestMgr::FlushRouteCursor`, called from `BotMgr::LogoutBot`).
      `BotQuestMgr::ResumeRouteCursor` (run once, when the controller first ticks
      a bot) applies the conditions above: the row is ignored when its recorded
      `goal` is not the bot's current goal, an unknown/not-imported guide key
      falls back to `BotGuideMgr::SelectRoute` (never a guessed guide), and a step
      past the end of the guide restarts that guide at step 0 — the patch-0033
      pre-filter then re-derives the frontier. `step == Steps.size()` is kept as
      the legitimate "route finished" cursor, so the route-end handling
      (unfinished-quest rewind, Zygor `next` chaining) runs instead of a re-walk.
      `BotGuideMgr::GetRouteByKey` resolves the stored key, loading the guide on
      demand. `.bots list` gained a frontier column
      (`Human Starter@29/155`, `BotQuestMgr::GetFrontier`); `GetRouteName` (which
      had no callers) was replaced by it.
   14. **Split the roadmap out of `AGENTS.md` (requested 2026-09-24).** The
      documentation in `AGENTS.md` has grown to ~3 000 lines: the *RESUME HERE*
      handoff block, the per-feature sections and the *Roadmap / next steps*
      list all live in one file that is loaded into context on every task, so
      the roadmap is buried in history and every agent turn pays for ~90 KB it
      does not need. Move the planning material to a sibling **`ROADMAP.md`**
      (the resume/handoff block + the prioritised item list with their plans
      and statuses; the *Verified results* log stays) and leave a short
      pointer in `AGENTS.md` — the current-status table, the *RESUME HERE*
      summary line and a link such as
      *"Open work: see [`ROADMAP.md`](ROADMAP.md)"*. Requirements: no content
      loss (the git history is the only backup, so the move must be a
      `git mv`-style relocation, not a rewrite), the roadmap keeps its stable
      item numbers so existing references (`roadmap item 6/7/11/13`) still
      resolve, and `AGENTS.md` shrinks to the parts a task actually needs
      (status, architecture, config, build/verify commands). Split in the same
      pass if the *Status* table is also too long: move per-patch *Verified
      results* rows to a `CHANGELOG.md` section of `ROADMAP.md` and keep only
      the current-state rows in `AGENTS.md`.
      **Done (2026-09-24):** `ROADMAP.md` (this file) now carries the resume
      handoff block and this roadmap verbatim — the move is exactly invertible
      (re-inserting the two blocks into `AGENTS.md` reproduces the pre-split
      file byte-for-byte), item numbers are unchanged, and `AGENTS.md` keeps a
      short pointer plus the current-status table, the feature sections, the
      configuration and the build/verify commands (3334 → 2817 lines). The
      optional *Status*-table split was **not** done: its rows are current
      per-feature state, not a per-patch log, so it stayed in `AGENTS.md`.
   15. **`bot_problematic_quests`: a live triage list of quest defects found while
      bots quest (requested 2026-09-24).** Today a bot that hits a *content* defect
      — a quest the guide names but the server cannot run — either spins until a
      watchdog fires or silently skips, and the only trace is a
      `Bot.Questing.Debug` line that scrolls away. Instead, record it in a table
      that doubles as the work list for future questing fixes, and only write to
      the **error** log the first time a given defect is seen.

      *Table* (shipped by the patch series, `sql/updates/characters/master/`,
      applied by the auto-updater like `character_bot_route`; one row per defect,
      not per occurrence):
      `bot_problematic_quests` with `quest_id`, `reason` (stable machine
      key), `detail` (the human-readable context the diagnostic already builds),
      `race`/`class` (0 = any — the flattened class/race guide variants make many
      defects specific to one), `guide_key`, `step_index`, `occurrences`,
      `first_seen`, `last_seen`, `fixed` (tinyint, for triage; a fixed row stays
      as history). Primary key `(quest_id, reason, race, class)`.

      *Write path* (`BotQuestMgr`, next to `DiagStep`): the reason keys are the
      **structural** failures only — quest has no starter in
      `creature_queststarter` (the classic "no giver" case), no ender, the quest
      is not takeable for a reason that is not a class/race/level variant, an
      ITEM objective has no drop source in `creature_loot_template`, an objective
      type has no handler (GAMEOBJECT/CRITERIA_TREE/PROGRESS_BAR), an objective
      got no credit after the step budget, a quest-item objective could not be
      resolved to an item, an AREATRIGGER objective whose bound rows are stale.
      **Correct skips must not be recorded**: a class/race variant this bot cannot
      take (`class mask ... excludes this class`), already-rewarded content and
      the "step in progress" travel diagnostics are not defects — that
      distinction is the whole value of the list.

      *Dedup*: keep the known defects in an in-memory set loaded once at
      `BotMgr::Initialize` (same pattern as `_botGoals`), so the decision "have I
      seen this?" never round-trips to the DB. First sighting → `INSERT` **and**
      `TC_LOG_ERROR("bots", ...)` with the quest id, reason and detail; a known
      one → increment `occurrences`/`last_seen` asynchronously and log at debug
      level only. A `Bot.Questing.LogProblems` config (default 1) can turn the
      persistence off for a noisy investigation without losing the error lines.

      *Coverage this would have given today*: quest 62's stale
      `areatrigger_involvedrelation` rows (the defect that wedged the whole
      Goldshire chain), quest 37112's giver that needs an `accept` to travel, and
      the 8,401 ITEM objectives whose drop source had to be reverse-engineered
      from `creature_loot_template` — each would have been one row to look at
      instead of a log hunt. Optional follow-up once the table has rows: a
      `.bots problems [--fixed]` command (RBAC, like `.bots rotation`) to list and
      close them without SQL.
5. Persist bot accounts/characters metadata and support pools of bots (mirroring
   `RandomPlayerbotMgr`), plus relogin-on-disconnect.
   **Done (2026-09-25, patch 0035; with nested item 6, which is its autologin
   half):** `characters.character_bot_roster` persists, per bot character, the
   game account it logs in on, whether the pool keeps it online (`enabled`) and
   the last login/logout; bots the framework creates are registered as they are
   created and the existing bot characters of the shared Battle.net account are
   adopted at startup, so the framework no longer re-derives "which characters
   are bots" on every start. `BotPoolMgr` sizes the pool from
   `Bot.AutoLogin.Min`/`Max` (create up to `Min` with random `NameGen.db2`
   names, keep up to `Max` online, `0` = no cap, both `0` = inactive) and
   reconciles the roster with the live sessions every 5 s: relogin an enabled
   bot whose session is gone, log out (park) a bot the roster disabled, and tear
   down + retry a login that never produced a player with a growing backoff -
   parking the bot after 6 failures instead of spinning. `.bots login`/`logout`
   enable/park the roster entry (so an explicit logout is not undone by the
   pool) and `.bots list` prints the pool state.
6. ~~Decide the long-term packaging.~~ **Resolved (2026-09-23):** the framework is an
   out-of-tree patch series in `local_sql_fixes/cpp/patches/`, applied by the Docker build.
   `trinitycore/` stays on vanilla `master` and `update-trinitycore.sh` fast-forwards it.
   The in-repo `bots` branch was retired.
   **Extended (2026-09-24, hybrid workflow):** development moved back onto a local `bots`
   branch *inside* `trinitycore/` (managed by `local_sql_fixes/cpp/work.sh`), with the patch
   series kept as the shipped artifact — `work.sh publish` re-exports it with stable names
   and numbers, and the build handles either state (`build-trinitycore.sh --print-plan`).
   Rationale: `trinitycore/` is gitignored by this repo and its only remote is upstream, so
   a branch there is neither pushable nor backed up, while the series is committed history
   here; and the branch makes upstream integration one `git rebase` instead of a `git am`
   over 34 patches. See `local_sql_fixes/cpp/README.md`.
