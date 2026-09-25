# WoW: Midnight — TrinityCore Docker Stack (PROGRESS)

Project to stand up a TrinityCore **master** (12.x / Midnight, client build **69875**)
server on this machine using Docker Compose, per
<https://trinitycore.info/install/Core-Installation/Docker>.

Last updated: **2026-09-24 21:40 PDT** (patch 0034: the questing frontier is persisted in
`characters.character_bot_route` and resumed on login; **hybrid C++ workflow** — develop on
a local `bots` branch, publish to the patch series, see *Packaging* and
`local_sql_fixes/cpp/README.md`; the GM/console command list is vendored at
[`docs/reference/gm-commands.md`](docs/reference/gm-commands.md))

> **Build host:** this machine is an **AMD Ryzen 9 9950X3D with 192 GB DDR5**. Builds
> are fast (the bot patch series rebuilds in a couple of minutes, not tens of minutes);
> don't avoid `./build-trinitycore.sh` out of build-time concerns. The persistent
> BuildKit `ccache` mount means only changed translation units compile.

> **Dual-stack note:** This stack now runs **simultaneously** with a separate AzerothCore
> (WotLK 3.3.5a, ChromieCraft HD client) stack at `/home/accoleon/WoWWrath/azerothcore-wotlk`
> (`ac-*` containers + `ollama`). To avoid port clashes the Midnight ports were remapped —
> see *Issue #5* below and the updated port list.

---

## TL;DR / Current status

| Component | Status |
|---|---|
| TrinityCore master source (`trinitycore/`) | ✅ HEAD `a352b1fa90` (2026-09-25, == `origin/master`) |
| Docker image | ✅ **built locally from source** `trinitycore/trinitycore:local` (`a352b1fa9017+` = upstream + the local patch series) |
| MySQL 8.0 (`wowmidnight-db`) | ✅ running, healthy |
| worldserver (`wowmidnight-worldserver`) | ✅ running, `worldserver-daemon` **ready** |
| bnetserver (`wowmidnight-bnetserver`) | ✅ running, realm "Trinity" registered |
| Databases (auth/characters/world/hotfixes) | ✅ auto-updated; auth allows build **69875** |
| Client (CoW copy at `client/`) | ✅ reflinked to **12.1.0.69875** (`update-client.sh`) |
| Client data (dbc/maps/vmaps/cameras/gt) | ✅ re-extracted from 69875 (`logs/extraction-69875.log`) |
| mmaps | ✅ regenerated — 17 GB, 27,856 tiles in 46m43s |
| Pathfinding | ✅ enabled (`mmap.enablePathFinding = 1`) |
| Live login / play test | ✅ Midnight client (Burralis) logs in **and enters world**; AzerothCore 3.3.5a (ChromieCraft HD) also OK |
| Coexists with AzerothCore stack | ✅ both stacks up at once via remapped Midnight ports (Issue #5) |
| Test account | ✅ `test@test` / `test`, game acct `1#1`, GM level 3 |

**The server is fully operational.**

The server image is **no longer pulled from Docker Hub**. It is compiled from the
`trinitycore/` source tree by `docker/Dockerfile.trinitycore` (a local reproduction of
the upstream CircleCI `pch` job + `contrib/Docker/Dockerfile` packaging), driven by
`./build-trinitycore.sh`. `docker-compose.yml` points at `trinitycore/trinitycore:local`
and carries a matching `build:` stanza, so `docker compose build`/`up --build` also works.

Servers are listening on the host (Midnight stack; ports **remapped 2026-09-21** to coexist
with the AzerothCore stack — see *Issue #5*):

- `1119` — bnetserver auth (unchanged)
- `8181` — bnetserver LoginREST (`LoginREST.Port = 8181`)
- `8185` — worldserver (`WorldServerPort = 8185`)
- `8086` — worldserver (aux/metric)
- `3307` — MySQL (`3306` inside the compose network)

The neighbouring AzerothCore stack keeps the original `3724`/`8085`/`3306`/`7878`/`8081`/`8082`.

---

## Project: bots — player bot framework (NEW)

A second, independent workstream in this repository: a **server-side player bot framework**
for TrinityCore master, shipped as an **out-of-tree C++ patch series** in
`local_sql_fixes/cpp/patches/` (rebased on `master` `6155a12ae8f4`). It runs on top of the
existing Midnight stack; the base server instructions above are unaffected unless
`Bot.Enabled` is on.

> **Packaging (2026-09-23):** the framework is no longer kept on a `bots` branch. It is
> `patches/0001-Bots-server-side-player-bot-framework-initial-login-.patch`, applied by
> `docker/Dockerfile.trinitycore` at build time, so `trinitycore/` stays on vanilla
> `origin/master` and `./update-trinitycore.sh` can keep fast-forwarding. See
> *C++ / script fixes* and `local_sql_fixes/cpp/README.md`.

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
>
> **Live stack state at handoff:** `Botwarrior` (guid 14, level 9, questing
> `Elwynn Forest (1-70)` at step 104/155) online; `RestartCount = 0` for
> worldserver/bnetserver/db; series is **34 patches** and `apply-patches.sh --check` is OK;
> `trinitycore/` is clean on `master` (`a352b1fa90`, == `origin/master`) and also carries a
> local **`bots` branch** (34 commits ahead, the hybrid dev branch — see *Packaging* and
> `local_sql_fixes/cpp/README.md`); image `trinitycore/trinitycore:local` (`a352b1fa9017+`).
> `Bot.Questing.Debug=1` and `Bot.Rotation.Debug=1` are left ON in the dev
> `configs/worldserver.conf`.

> **Verified live in the P0 run (2026-09-24):** `skipped 21 already-satisfied step(s),
> now at 29/155` (the pre-filter jumps to the frontier in one tick);
> `attacking 'Kobold Miner' (entry 40) for item 773 of quest 47` and
> `looted 'Kobold Miner' (entry 40)` (the item hunt, five bots at once);
> `completed objectives for quest 47`; `turned in quest 47`, `turned in quest 60`,
> `turned in quest 62`; `credited the exploration at the guide point instead of its
> bound trigger(s) (id 88 (map 0, -9843, 127, 5, radius 10, ...))`; quests 47/60/62 all
> reach `status = 1`. The previously stuck prerequisite chain then cascades exactly as
> the old handoff hypothesised: `turned in quest 26150` (its `PrevQuestID` is 60) and
> then `accepted quest 106`, `accepted quest 85`, `accepted quest 88`,
> `accepted quest 76` — quests no bot could ever take before, because their chain head
> never completed. Rewarded quests per bot: 18/18/19/19/15.
>
> **Resume commands:**
> ```bash
> local_sql_fixes/cpp/work.sh status                  # branch / series / upstream state FIRST
> local_sql_fixes/cpp/work.sh publish                 # if you worked on the bots branch
> local_sql_fixes/cpp/apply-patches.sh --check        # series still applies
> ./build-trinitycore.sh --print-plan                 # which build mode (series vs tree)
> ./build-trinitycore.sh                             # rebuild local image (ccache is fast)
> docker compose up -d --force-recreate worldserver bnetserver
> tools/rotation-compiler/import-rotations.sh        # if bot_rotation data changed
> tools/gear-compiler/import-gear.sh                 # compile + import bot_gear* data
> tools/gear-compiler/import-gear.sh --check         # row counts only
> docker logs wowmidnight-worldserver 2>&1 | grep -i bot
> tail -f logs/worldserver/Server.log | grep -iE 'rotation|resurrected|repaired|hazard'
> ```

### Status

| Component | Status |
|---|---|
| Out-of-tree patch series (`local_sql_fixes/cpp/patches/`) | ✅ extracted from the old `bots` commit; `bots` branch retired |
| Patch applied by the Docker build (host tree stays clean) | ✅ `docker/Dockerfile.trinitycore` + `APPLY_LOCAL_PATCHES` build arg |
| `update-trinitycore.sh` patch-aware fast-forward | ✅ preflights the series against `origin/master`, aborts before building on conflict |
| Reference study of `mod-playerbots` (AzerothCore) | ✅ done — integration points mapped |
| `src/server/game/Bots/` subsystem (`BotMgr`) | ✅ written (patch 0001) |
| Socket-less `WorldSession` support in core | ✅ written (patch 0001) |
| `Bot.*` config | ✅ written (dist in patch 0001 + live config) |
| Local image rebuilt from patched `master` | ✅ built (`trinitycore/trinitycore:local`, `worldserver --version` = `6155a12ae8f4+ ... (master branch)`) |
| **Initial goal** (account `bot@bot`/`bot` → human warrior → Elwynn start → login) | ✅ **achieved and verified** |
| GM commands `.bots login/logout` (RBAC, GM level 3) | ✅ implemented + verified (patch 0002, permissions 1000/1001 → role 192) |
| Bot session cleanup on logout | ✅ fixed (patch 0003 — no more dangling `World::m_sessions` pointer) |
| Party/raid invites (`.bots invite`, `/invite`, `Bot.AcceptInvites`) | ✅ implemented + verified (patch 0004, permission 1002 → role 192) |
| Per-bot game accounts (several bots online at once) | ✅ implemented + verified (patch 0005) |
| Commands `.bots create` / `.bots list` | ✅ implemented + verified (patch 0005, permissions 1003/1004 → role 192) |
| **Per-bot AI loop** (`BotAI` — grouped bots follow the group leader) | ✅ **implemented + verified (patch 0006)** |
| **Bot goals** (`BotGoal` — one overarching goal per bot; `leveling` active below max level) | ✅ **implemented + verified (patch 0007)** |
| `state goal` party/raid chat reply | ✅ **implemented + verified (patch 0007)** |
| **Goal persistence** (`character_bot_goal` DB table + `.bots goal` command) | ✅ **implemented + verified (patch 0008)** |
| **Questing controller** (`BotGoal::Questing` + `BotQuestMgr`, M1 route) | ✅ **implemented + verified (patch 0009)** |
| **Bot object visibility fix** (`PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` for bot sessions) | ✅ **fixed + verified (patch 0009)** |
| **Guide compiler output imported** (`characters.bot_guide_step`, Zygor-only: 147,862 rows / 841 guides) | ✅ **run + imported + verified (2026-09-24)** |
| **M2: DB-driven guide routes** (`BotGuideMgr` + `bot_guide_map`, patch 0010) | ✅ **implemented + verified live (2026-09-24)** |
| **Looting + simulated auto-sell** (`BotLootMgr`, patch 0011) | ✅ **implemented + verified live (2026-09-24)** |
| **Ground-effect avoidance** (`BotQuestMgr::AvoidHazards`, patch 0012) | ✅ **implemented + verified live (2026-09-24)** |
| **Class ability rotation (M4)** (`BotRotationMgr` + `bot_rotation*`, SBA data, Fury first) | ✅ **implemented + verified live (2026-09-25, patch 0013)** |
| `.bots rotation` command + `state rotation` chat reply (RBAC 1006) | ✅ **implemented (2026-09-25, patch 0013)** |
| Level-gated rotation (`bot_rotation.min_level`) | ✅ **implemented + verified live (2026-09-25)** |
|**Pre-spec baseline rotation** (`bot_rotation` spec ids `100000 + class`, patch 0014)|✅ **implemented + verified live (2026-09-25)**|
|**Class-default rotation for every class** (`bot_rotation_spec`; bots stay on the pre-spec "initial" specialization, so without a row per class every non-warrior bot went auto-attack-only at level 10)|✅ **implemented + verified live (2026-09-25)**|
|**Default gates** for rotation steps without a `bot_rotation_condition` row (`DefaultGatesPass`: no recast while the spell's aura is up, heals only below 90 % HP; patch 0022)|✅ **implemented + verified live (2026-09-25)**|
|**Gear advisor data** (Zygor stat weights → `bot_gear*`, `tools/gear-compiler/`)|✅ **compiled + imported + verified (2026-09-25); runtime `BotGearMgr` not written (M-autogear G1+)**|
| General corpse recovery (`BotAI`, `Bot.CorpseRecovery.Enabled`) | ✅ **implemented + verified live (2026-09-25)** |
| Simulated free auto-repair (`BotLootMgr::RepairEquipment`, `Bot.AutoRepair.Enabled`) | ✅ **implemented + verified live (2026-09-25)** |
| Ground-effect avoidance stall fix (`HazardAvoidCount`) | ✅ **implemented + verified live (2026-09-25)** |
| **Quest-item use on objectives** (`BotQuestMgr::TryUseQuestItemOnObjective` / `DoUse`, patch 0015) | ✅ **implemented + verified live (2026-09-25)** |
| **Turn-in retry** (`RewindToQuestObjectives` / `RewindToUnfinishedQuest`, patch 0015) | ✅ **implemented + verified live (2026-09-25)** |
| **Random bot names** (`.bots create random` via `sDB2Manager.GetNameGenEntry`, patch 0016) | ✅ **implemented + verified live (2026-09-25)** |
| **Five bots leveling at once** (human warrior/mage/paladin/monk/priest) | ✅ **verified live (2026-09-25)** |
| **Kill-step quest resolution** (patch 0017; kill gated by its own quest, not the last `objective`) | ✅ **implemented + verified live (2026-09-25)** |
| Multi-target objective step no longer abandoned halfway (`HasIncompleteQuestItemObjective`, patch 0020) | ✅ **implemented + verified live (2026-09-25)** |
| Quest step timeouts configurable (`Bot.Questing.*`, patch 0019) | ✅ **implemented (2026-09-25)** |
|**Zygor next-guide chaining** (`bot_guide_next` + `BotGuideMgr::GetNextRoute`, patch 0021)|✅ **implemented + verified live (2026-09-25)**|
|**Auto-login every bot at server start** (`Bot.AutoLogin.Min`/`Max`) | ❌ **not implemented** — today only `Bot.Test.CharacterName` (`Botwarrior`) logs in on startup; the rest need a manual `.bots login`. Roadmap item 6, requested 2026-09-25 |
|**Bot travel optimizer** (walk / mount / taxi / hearthstone / portal, Zygor `LibRover` model) | ❌ **not implemented** — guide travel steps compile to a plain `goto`. Roadmap item 7, investigated 2026-09-25 |
|**Rotation priority lists authored from ClassCodex** (client addon's per class/spec priority prose → `bot_rotation_condition` SQL drafts) | ❌ **not implemented** — reference located and format examined 2026-09-25. Roadmap item 11 |
|**Step diagnostics** (`Bot.Questing.Debug`: step cursor + why a step cannot proceed; patches 0023/0025/0026) | ✅ **implemented + verified live (2026-09-25)** |
|**Distant accept travels to its giver** (accept gets the travel watchdog, NPC search 400 yd; patch 0024) | ✅ **implemented + verified live (2026-09-25)** — quest 37112 accepted + turned in |
|**Every skipped quest step explains itself** (accept gate breakdown incl. `CanTakeQuest`'s checks, turn-in/objective/kill/use guards, unresolved `goto`, `talk`, unknown actions; patch 0027) | ✅ **implemented + verified live (2026-09-24)** — the "silent skips" it exposed are correct class/race-variant and already-rewarded skips |
|**Item objectives are hunted** (`collect` steps resolve their drop source via `creature_loot_template` → `creature_template_difficulty.LootID` and kill+loot it; shared `LootKilledTarget`; patch 0027) | ✅ **implemented + verified live (2026-09-24)** — `attacking 'Kobold Miner' (entry 40) for item 773 of quest 47` |
|**Distant objective creatures are walked to, not chased** (point move beyond 30 yd; `MoveChase` silently stalls on a rejected long spline; patch 0029) | ✅ **implemented + verified live (2026-09-24)** — root cause of the 150 yd stand-still found in the log (25 rejected player splines) |
|**Hunt keeps its target** (no per-tick 250 yd grid re-scan; patch 0030) | ✅ **implemented (2026-09-24)** |
|**AREATRIGGER ("explore") objectives are credited** (guide's own exploration point via the core's own credit calls, incl. `AreaExploredOrEventHappens` for `QUEST_FLAGS_COMPLETION_AREA_TRIGGER`; faithful trigger announce kept when a bound trigger is at that point; patch 0031) | ✅ **implemented + verified live (2026-09-24)** — quest 62 credited for all five bots and turned in (`turned in quest 62`); the bound rows are stale (server-side: trigger 88 at `-9843, 127, z 5`, 197 at `-9796, 157, z 25`, i.e. deep underground vs. the kobold camp at z 62-71) |
|**Rejected approach splines are retried** (a dropped spline leaves the point generator installed but motionless; retry when the target does not get closer; patch 0032) | ✅ **implemented (2026-09-24)** — 32 `_checkPathLengths` rejections seen live |
|**Route pre-filter** (`SkipSatisfiedSteps`: the cursor seeks past steps the bot has already satisfied instead of re-walking them after every restart; patch 0033) | ✅ **implemented + verified live (2026-09-24)** — `skipped 21 already-satisfied step(s), now at 29/155` in one tick (was a ~12-minute walk); motivated by 340/160/96/60 already-done steps logged in one run |
|**Persisted route cursor** (`character_bot_route`: guide key + step + goal, written as the cursor moves and on logout, resumed on login when the goal is unchanged; patch 0034) | ✅ **implemented + verified live (2026-09-24)** — see *Persisted guide cursor* |
|**Item objectives complete and turn in** (the hunt's end-to-end result) | ✅ **verified live (2026-09-24)** — quests 47 (10× Gold Dust) and 60 (8× Large Candle) reach `status = 1` and log `turned in quest 47` / `turned in quest 60` for several bots |

### Verified result (2026-09-23)

`Bot.Enabled = 1` is set in `configs/worldserver.conf`; after
`./build-trinitycore.sh` + `docker compose up -d --force-recreate worldserver`:

```
Initialize Bot framework...
Bot framework enabled, spawning test bot...
Character 'Botwarrior' already exists (Player-1-00000005)
Bot login holder queued for Player-1-00000005 (account 2)
Logging in bot 'Player-1-00000005' on account 2 (2#1)
Bot login holder ready for account 2 ([Player: Account: 2])
```

```
+----+----------+--------+-------------------+-----------------+
| id | username | online | battlenet_account | battlenet_index |
|  2 | 2#1      |      1 |                 2 |               1 |
+----+----------+--------+-------------------+-----------------+

+------+---------+------------+------+-------+-------+--------+------------+-----+-------------+-------------+
| guid | account | name       | race | class | level | online | createMode | map | position_x  | position_y  |
|    5 |       2 | Botwarrior |    1 |     1 |     1 |      1 |          0 |   0 | -8914.57    | -133.909    |
+------+---------+------------+------+-------+-------+--------+------------+-----+-------------+-------------+
```

The position is **Northshire/Elwynn Forest** (map 0, human racial start) and
`createMode = 0` = `PlayerCreateMode::Normal` → the Elwynn experience, not Exile's Reach.
A full *create-then-login* run (fresh account + fresh character + login in one startup)
was also verified end-to-end.

### Verified result: `.bots` commands (2026-09-23)

Patch 0002/0003 built into `trinitycore/trinitycore:local` and applied with
`docker compose up -d --force-recreate worldserver bnetserver`. The auth auto-updater
applied `2026_09_23_01_auth.sql`:

```
>> Applying update "2026_09_23_01_auth.sql" '3E951C3'...
```

```
id    name
1000  Command: bots login
1001  Command: bots logout

id   linkedId
192  1000
192  1001
```

Running the commands on the worldserver console (`Console::Yes`; in-game the same commands
use the `.` prefix):

```
TC> bots login Botwarrior
Logging in bot 'Player-1-00000005' on account 2 (2#1)
TC> Bot 'Botwarrior' is logging in.
TC> Bot login holder ready for account 2 ([Player: Account: 2])

TC> bots logout Botwarrior
TC> Bot 'Botwarrior' has been logged out.

TC> bots login Botwarrior
TC> Bot 'Botwarrior' is already logged in.
TC> bots logout Botwarrior
TC> Bot 'Botwarrior' is not currently logged in.
TC> bots login Nobodyy
TC> No character named 'Nobodyy' exists.
```

After the logout→login cycle the character is back online (`online = 1`, map 0,
Elwynn start position) and the worldserver keeps running — before patch 0003 this cycle
crashed the server (dangling `World::m_sessions` pointer) and Docker restarted it.

### Verified result: party/raid invites (2026-09-23)

Patch 0004 was verified on the live stack by logging in a second bot (`Chana`, account 1)
and driving the invite path. `Bot.AcceptInvites = 1`:

```
TC> bots testrawinvite Chana Botwarrior
TEST: raw invite sent
Bot 'Botwarrior' accepting group invite
```

```
mysql> SELECT * FROM group_member;
guid  memberGuid  memberFlags  subgroup  roles
1     1           0            0         0
1     5           0            0         0
```

`Bot.AcceptInvites = 0` (worldserver restarted so the config is re-read):

```
TC> bots testrawinvite Chana Botwarrior
TEST: raw invite sent
Bot 'Botwarrior' ignoring group invite (Bot.AcceptInvites = 0)
    -> group_member stays empty (bot not grouped)

TC> bots testinvite Chana Botwarrior
Bot invites are disabled (Bot.AcceptInvites = 0).
```

The two `test*invite` commands were temporary console helpers used only for this test
(so the flow could be driven without a live client); they are **not** part of patch 0004.
The shipped command is in-game-only `.bots invite <botname>`.

### Verified result: per-bot accounts + `.bots create`/`list` (2026-09-23)

Patch 0005 was verified on the live stack (worldserver console; the same commands use the
`.` prefix in-game):

```
TC> bots list
Logged-in bots (1):
| Botwarrior     | Player-1-00000005        | 2#1          | in world |

TC> bots create Trailbot
Created bot 'Trailbot' (guid Player-1-00000006) on game account 2#2.

TC> bots create Trailbot
Bot 'Trailbot' already exists (guid Player-1-00000006) on game account 2#2.

TC> bots login Trailbot
Bot 'Trailbot' is logging in.

TC> bots list
Logged-in bots (2):
| Botwarrior     | Player-1-00000005        | 2#1          | in world |
| Trailbot       | Player-1-00000006        | 2#2          | in world |
```

```
mysql> SELECT id, username, battlenet_account, battlenet_index FROM auth.account;
id  username  battlenet_account  battlenet_index
1   1#1       1                  1
2   2#1       2                  1
4   2#2       2                  2

mysql> SELECT guid, account, name, online FROM characters WHERE name IN ('Botwarrior','Trailbot');
guid  account  name        online
5     2        Botwarrior  1
6     4        Trailbot    1
```

Both bots are online at the same time on separate game accounts (`2#1` and `2#2`) under the
same Battle.net account `2`, with `restarts=0` — the old single-account limitation is gone.
`Trailbot` was logged out afterwards to restore the documented baseline (`Botwarrior`
only); its character and `2#2` account remain for further testing.

### Verified result: per-bot AI loop / follow-the-leader (2026-09-23)

Patch 0006 adds the per-bot AI loop. `BotMgr::Update()` attaches a `BotAI`
(`PlayerAI` subclass) to every bot that has entered the world; the AI is then
ticked by the normal `Player::Update()` → `Unit::AIUpdateTick()` path. A bot that
is a member of a group follows the group leader (normally the human player); a
bot with no group, that is dead/off-world, or that is the leader itself stays
idle. The target is re-evaluated every tick, so group/leader changes, leader
logout and map changes are handled.

Because the worldserver console cannot run the in-game-only `.bots invite`
command, the flow was driven with a temporary console helper (`bots testgroup`)
that calls the same `BotMgr::InviteBotToGroup` path. Two bots were logged in
(`Botwarrior` `2#1`, `Trailbot` `2#2`), then grouped and the leader moved:

```
TC> bots testgroup Botwarrior Trailbot
Bot 'Trailbot' accepting group invite
Formed group: 'Botwarrior' leads, 'Trailbot' follows.

TC> bots testpos Botwarrior
'Botwarrior' pos (-8884.57, -133.91, 80.80) map 0 leader Player-1-00000005
TC> bots testpos Trailbot
'Trailbot' pos (-8889.46, -134.93, 80.81) map 0 leader Player-1-00000005
```

`Botwarrior` had been moved to `-8884.57, -133.91` (its original position was
`-8914.57, -133.91`); `Trailbot` followed and stopped ~5 yards behind it
(2-yard follow distance plus combat reach/pathing lag). Logging the leader out
left `Trailbot` with an offline leader guid, so its `BotAI` stopped following.
`restarts=0` throughout. The temporary `testgroup`/`testpos`/`testmove` helpers
were **not** shipped; they are not part of patch 0006.

### Verified result: bot goals / `state goal` (2026-09-24)

Patch 0007 was built into `trinitycore/trinitycore:local` (clean checkout; the Dockerfile
reported `Applied 7 local patch(es)`) and verified on the live stack:

- `.bots list` prints the derived goal for every bot:

  ```
  TC> bots list
  Logged-in bots (1):
  | Botwarrior     | Player-1-00000005        | 2#1          | leveling   | in world |
  ```

- The full party-chat path was driven with a temporary console helper that calls the same
  `WorldSession::HandleChatMessage(CHAT_MSG_PARTY, LANG_COMMON, "state goal")` a human
  client uses. Two bots (`Botwarrior` `2#1`, `Trailbot` `2#2`) were online and in a group;
  every bot in the group answered in party chat and the worldserver logged:

  ```
  TC> bots testgoalstate Botwarrior
  Bot 'Trailbot' answered 'state goal' in group chat with 'leveling'
  Bot 'Botwarrior' answered 'state goal' in group chat with 'leveling'
  ```

  (The sender is itself a bot in this test, so it also answered; a human sender is not a
  bot session and would not. The bot's `Server.log` records the same lines.)

- The temporary `testgroup`/`testgoalstate` helpers were **not** shipped: they were removed,
  the host tree reset to vanilla `master`, and the final image was rebuilt from the patch
  series. The console then lists only the real subcommands and the goal still reports as
  `leveling`.

### Verified result: goal persistence (2026-09-24)

Patch 0008 was built into `trinitycore/trinitycore:local` (clean checkout; the Dockerfile
reported `Applied 8 local patch(es)`) and verified on the live stack. The worldserver
auto-updater created the table and the RBAC row:

```
>> Applying update "2026_09_24_00_auth.sql" '38ACBB0'...
>> Applying update "2026_09_24_00_characters.sql" 'FA567A3'...
```

```
CREATE TABLE `character_bot_goal` (
  `guid` bigint unsigned NOT NULL,
  `goal` tinyint unsigned NOT NULL DEFAULT '0',
  PRIMARY KEY (`guid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

mysql> SELECT c.guid, c.name, c.level, g.goal FROM characters c
         LEFT JOIN character_bot_goal g ON g.guid = c.guid;
+------+------------+-------+------+
| guid | name       | level | goal |
+------+------------+-------+------+
|    5 | Botwarrior |     1 |    1 |
|    6 | Trailbot   |     1 | NULL |   -- offline: row created on next login
+------+------------+-------+------+
```

- When `Bot.Enabled` logged the test bot in, `LoadBotGoal` inserted the derived default
  (`goal = 1` = leveling).
- `.bots goal Botwarrior raiding` set and persisted a non-default goal:

  ```
  TC> bots goal Botwarrior raiding
  Bot 'Botwarrior' goal set to 'raiding'.
  TC> bots list
  | Botwarrior     | Player-1-00000005        | 2#1          | raiding    | in world |
  ```

  and `characters.character_bot_goal` then held `goal = 2`.
- `docker compose restart worldserver` reloaded the bot with the stored goal: after the
  restart `.bots list` still showed `raiding`, proving the value was read from the DB
  rather than re-derived from the level.
- The goal was set back to `leveling` to restore the documented baseline, and the final
  image was rebuilt clean from the patch series (`Applied 8 local patch(es)`);
  `restarts=0`.

### Verified result: questing controller / M1 (2026-09-24)

Patch 0009 adds `BotGoal::Questing` and `BotQuestMgr` and was built into
`trinitycore/trinitycore:local` (clean build, Dockerfile reported
`Applied 9 local patch(es)`). The bot was given the questing goal
(`character_bot_goal.goal = 5`, equivalent to `.bots goal Botwarrior questing`) and
restarted. On the live stack it ran the hard-coded human-warrior Northshire route
end-to-end:

```
Attached BotAI to bot 'Botwarrior'
Bot 'Botwarrior' starting quest route 'human-warrior-northshire'
Bot 'Botwarrior' attacking 'Blackrock Worg' (entry 49871)
Bot 'Botwarrior' completed objectives for quest 28766
Bot 'Botwarrior' turned in quest 28766
Bot 'Botwarrior' attacking 'Blackrock Spy' (entry 49874)
Bot 'Botwarrior' completed objectives for quest 28774
Bot 'Botwarrior' turned in quest 28774
Bot 'Botwarrior' finished quest route 'human-warrior-northshire'
```

- `characters` went from level 1 to **level 3**; MySQL `characters.character_queststatus`
  no longer held 28766/28774 (both rewarded).
- No crash: `docker inspect` `RestartCount = 0` across the whole run.
- The route is **idempotent**: after a later restart the controller re-selected the same
  guide, saw both quests were already rewarded, and finished immediately (no re-grind).

**Blocking core bug found and fixed (patch 0009).** The bot could path to and follow a
Blackrock Worg but never actually attack it (`validTarget=false`, `canSee=false`). The
cause was not phasing, invisibility, stealth or conditions — all of those passed. It was
`Player::CanNeverSee`:

```cpp
// WorldSession::HandlePlayerLogin only set the flag when the client's time-sync
// queue was non-empty; a socket-less bot never fills it.
return !HasPlayerLocalFlag(PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME)
    || WorldObject::CanNeverSee(obj, ignorePhaseShift);
```

With the flag unset this returns `true` for every object, so `IsValidAttackTarget` ->
`CanSeeOrDetect` failed and `DoMeleeAttackIfReady` never swung. `HandlePlayerLogin` now
sets `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` for `IsBotSession()`. Every
future bot target/interaction feature depends on this fix.

### Gotchas discovered while getting the first login working

1. **Bot character names must be alphabetic.** The name was passed straight to
   `Player::Create`, which does *not* run `ObjectMgr::CheckPlayerName`. The row was
   created, but `Player::LoadFromDB` rejects an invalid name (it sets `AT_LOGIN_RENAME`
   and returns false), so the login silently bounced. `EnsureCharacter` now calls
   `ObjectMgr::CheckPlayerName(..., true)` first and logs a clear error. Names with
   digits (e.g. `Botwarrior2`) are invalid.
2. **Character insert must be committed before login.** `Player::SaveToDB(true)` commits
   asynchronously; logging in immediately could race the insert (`LoadFromDB: not found`).
   `EnsureCharacter` now uses `CharacterDatabase.AsyncCommitTransaction(...)` and waits on
   the returned `TransactionCallback::m_future` before returning.
3. **`DatabaseWorkerPool::DirectCommitTransaction` is not safe here.** It is unused
   elsewhere in TrinityCore and asserts (`ASSERTION FAILED: m_mStmt`) because the free
   connection it grabs has not prepared the character-insert statements. Use
   `AsyncCommitTransaction` + a future wait instead (the same path the core character
   create handler uses).
4. **The creation session and the login session are different objects.** The creation
   session is temporary and deleted after `SaveToDB`; `LoginBot` creates a fresh
   socket-less session that is registered with the world.

### Initial goal (this milestone)

Use account user **`bot@bot`** / password **`bot`** to create a **new human warrior**,
choose the **Elwynn Forest** starting experience (i.e. the racial start, **not** Exile's
Reach), and **log in** (enter the world). Success criteria:

1. `auth.battlenet_accounts` gets a `BOT@BOT` row; `auth.account` gets its game account
   (`<bnetId>#1`, password `bot`).
2. `characters.characters` contains a level-1 human (`race=1`) warrior (`class=1`)
   with `createMode = Normal` (not NPE) at the Northshire/Elwynn position.
3. The character is online (`characters.online = 1`), present in the world, and
   `worldserver` logs the normal login banner for it.

### Reference: how mod-playerbots does it (and how TC differs)

The upstream reference is <https://github.com/mod-playerbots/mod-playerbots> (an
**AzerothCore** module; 1400+ files). The relevant skeleton is small:

- `src/Bot/Factory/RandomPlayerbotFactory.cpp` creates accounts
  (`sAccountMgr->CreateAccount`) and characters (`new Player(session)` +
  `player->Create(guid, characterInfo)` + `SaveToDB`), then
  `AddCharacterCacheEntry`.
- `src/Bot/PlayerbotMgr.cpp` logs a bot in with a socket-less `WorldSession` and calls
  `session->HandlePlayerLoginFromDB(holder)` — an **AzerothCore-only** core entry point
  that loads the character from a `LoginQueryHolder` without the network handshake.

**TrinityCore master is not an AzerothCore fork**, so neither the module system nor
`HandlePlayerLoginFromDB` exists:

- TrinityCore has **no AzerothCore-style `modules/` system**. The game library is
  populated by CMake globbing (`CollectAndAddSourceFiles`/`CollectIncludeDirectories` in
  `cmake/macros/AutoCollect.cmake`), so a new directory under `src/server/game/` is
  compiled and its headers are on the include path with **no CMake changes**.
  The natural home is therefore **`src/server/game/Bots/`**, alongside the existing
  TrinityCore-native `AuctionHouseBot/` subsystem (same singleton + `World` wiring
  pattern).
- TrinityCore's real login entry point is `WorldSession::HandlePlayerLogin(LoginQueryHolder const&)`
  (`src/server/game/Handlers/CharacterHandler.cpp`). It is public, but `LoginQueryHolder`
  is file-local to that translation unit, so bots cannot build one from outside. We added
  a tiny public wrapper **`WorldSession::HandleBotPlayerLogin(ObjectGuid)`** in the same
  `.cpp` that constructs the holder and registers it via `AddQueryHolderCallback`.
- Bots are **socket-less**. `World::UpdateSessions()` deletes any session whose
  `WorldSession::Update()` returns false, and `Update()` returns false whenever
  `m_Socket[CONNECTION_TYPE_REALM]` is null — which would immediately destroy a bot. A new
  per-session **`_isBotSession`** flag makes `Update()` skip the idle-kick and keep
  socket-less bot sessions alive, and makes `SendPacket()` silently drop all outgoing
  packets (there is no client).

### Files

All of the `src/` changes below live in the out-of-tree patch series under
`local_sql_fixes/cpp/patches/`, **not** in `trinitycore/` itself. The Dockerfile applies
the series (in lexical order) during the build; see *Packaging: out-of-tree C++ patches*
below.

Added (by patch 0001):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotMgr.h` | `BotMgr` singleton (`sBotMgr`): framework lifecycle + account/character/login APIs. |
| `src/server/game/Bots/BotMgr.cpp` | Implementation. Account creation, character creation/save, login, logout, `Bot.Test.*` spawn. |

Modified (minimal core hooks, by patch 0001):

| File | Change |
|---|---|
| `src/server/game/Server/WorldSession.h` | `_isBotSession` flag + `SetBotSession`/`IsBotSession`; declares `HandleBotPlayerLogin(ObjectGuid)`. |
| `src/server/game/Server/WorldSession.cpp` | Init the flag; skip idle-kick for bots; keep bots in the session map; drop bot packets in `SendPacket`. |
| `src/server/game/Handlers/CharacterHandler.cpp` | `WorldSession::HandleBotPlayerLogin` — builds `LoginQueryHolder`, calls `HandlePlayerLogin`. |
| `src/server/game/World/World.cpp` | `sBotMgr->Initialize()` in `SetInitialWorldSettings()`; `sBotMgr->Update(diff)` in `World::Update()`. |
| `src/server/worldserver/worldserver.conf.dist` | Documents the `Bot.*` options. |
| `configs/worldserver.conf` | Live stack config with the `Bot.*` options (test bot enabled) — **not** part of the patch (bind-mounted). |

Added (by patch 0002 — GM commands):

| File | Purpose |
|---|---|
| `src/server/scripts/Commands/cs_bots.cpp` | `bots_commandscript` with `.bots login <name>` / `.bots logout <name>`. |
| `sql/updates/auth/master/2026_09_23_01_auth.sql` | RBAC permissions `1000`/`1001`, linked to role `192` (administrator, security level 3). |

Modified (by patch 0002):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `LoginBotByName` / `LogoutBotByName` (character-cache lookup, case-insensitive, resolves the Battle.net account). |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_LOGIN = 1000`, `RBAC_PERM_COMMAND_BOTS_LOGOUT = 1001` (custom 1000+ range). |
| `src/server/scripts/Commands/cs_script_loader.cpp` | Registers `AddSC_bots_commandscript()`. |

Modified (by patch 0003 — logout session cleanup):

| File | Change |
|---|---|
| `src/server/game/Server/WorldSession.h` | `_botLogoutRequested` flag + `RequestBotLogout`/`IsBotLogoutRequested`. |
| `src/server/game/Server/WorldSession.cpp` | Bot sessions stay alive until logout is requested, then return `false` so `World::UpdateSessions()` erases and deletes them (saving a freshly loaded player first). |
| `src/server/game/Bots/BotMgr.cpp` | `LogoutBot` marks the session for removal instead of deleting it while World still owns it. |

Added (by patch 0004 — party/raid invites):

| File | Purpose |
|---|---|
| `sql/updates/auth/master/2026_09_23_02_auth.sql` | RBAC permission `1002` (`.bots invite`), linked to role `192`. |

Modified (by patch 0004):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `HandleBotGroupInvite` (accept or ignore, driven by `Bot.AcceptInvites`) and `InviteBotToGroup` (feeds the normal invite path). |
| `src/server/game/Handlers/GroupHandler.cpp` | `HandlePartyInviteOpcode` calls `sBotMgr->HandleBotGroupInvite(...)` after sending `SMSG_PARTY_INVITE`. |
| `src/server/scripts/Commands/cs_bots.cpp` | Adds `.bots invite <name>` (`Console::No`, needs a player). |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_INVITE = 1002`. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.AcceptInvites`. |

Added (by patch 0005 — per-bot accounts + create/list):

| File | Purpose |
|---|---|
| `sql/updates/auth/master/2026_09_23_03_auth.sql` | RBAC permissions `1003`/`1004` (`.bots create` / `.bots list`), linked to role `192`. |

Modified (by patch 0005):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | New `BotInfo`/`BotCreationResult`; `EnsureBattlenetAccount`, `EnsureBotGameAccount` (per-bot game accounts), `CreateBot`, `GetBotInfos`; `LoginBot`/`EnsureCharacter` resolve the real game account name. `EnsureAccount` removed. |
| `src/server/scripts/Commands/cs_bots.cpp` | Adds `.bots create <name> [race] [class] [gender]` and `.bots list`. |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_CREATE = 1003`, `RBAC_PERM_COMMAND_BOTS_LIST = 1004`. |
| `src/server/worldserver/worldserver.conf.dist` | Clarifies `Bot.Test.Email`/`Password` as the shared account and `Bot.Test.*` as `.bots create` defaults. |

Added (by patch 0006 — per-bot AI loop):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotAI.h` | `BotAI` (`PlayerAI` subclass): per-bot AI loop. |
| `src/server/game/Bots/BotAI.cpp` | Follow-the-group-leader logic (`Bot.Follow.Enabled`/`Bot.Follow.Distance`). |

Modified (by patch 0006):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `Update()` attaches a `BotAI` to every in-world bot player (idempotent, guarded by `GetAI()`). |
| `src/server/game/Entities/Player/Player.h` | Public `SetPlayerAI(UnitAI*)` wrapper around the protected `Unit::SetAI()`. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Follow.Enabled` / `Bot.Follow.Distance`. |

Modified (by patch 0007 — bot goals; no new files):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.h` | `enum class BotGoal { None, Leveling, Raiding, Dungeoning, PvPing }`, `GetBotGoalName`, `BotMgr::GetBotGoal(Player*)`, `BotMgr::HandleGroupChat`, `BotInfo::Goal`. |
| `src/server/game/Bots/BotMgr.cpp` | Derives `Leveling` below max level; answers the `state goal` party/raid chat command as each bot; `GetBotInfos` reports the goal. |
| `src/server/game/Bots/BotAI.cpp` | Consults the goal before acting (leveling → follow; no goal → idle). |
| `src/server/game/Handlers/ChatHandler.cpp` | `CHAT_MSG_PARTY`/`CHAT_MSG_RAID` broadcast calls `sBotMgr->HandleGroupChat(...)`. |
| `src/server/scripts/Commands/cs_bots.cpp` | `.bots list` prints the current goal. |

Added (by patch 0008 — goal persistence):

| File | Purpose |
|---|---|
| `sql/updates/characters/master/2026_09_24_00_characters.sql` | Creates `character_bot_goal` (`guid`, `goal`) — the persisted per-character goal. |
| `sql/updates/auth/master/2026_09_24_00_auth.sql` | RBAC permission `1005` (`.bots goal`), linked to role `192`. |

Modified (by patch 0008):

| File | Change |
|---|---|
| `src/server/database/Database/Implementation/CharacterDatabase.{h,cpp}` | `CHAR_SEL_CHARACTER_BOT_GOAL` / `CHAR_REP_CHARACTER_BOT_GOAL` prepared statements. |
| `src/server/game/Bots/BotMgr.{h,cpp}` | `_botGoals` cache; `LoadBotGoal` (load or derive+persist on login), `SaveBotGoal`, `SetBotGoalByName`, `ParseBotGoal`; `GetBotGoal` returns the persisted goal. |
| `src/server/scripts/Commands/cs_bots.cpp` | Adds `.bots goal <name> <goal>`. |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_GOAL = 1005`. |

Added (by patch 0011 — looting + simulated auto-sell):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotLootMgr.h` | `BotLootMgr` singleton (`sBotLootMgr`): `LootCreature` (money + items + quest credit) and `SellJunk` (simulated vendor sale). |
| `src/server/game/Bots/BotLootMgr.cpp` | Drives `Player::SendLoot` / `HandleLootMoneyOpcode` / `StoreLootItem` / `DoLootRelease`; collects and destroys low-quality junk, crediting the vendor sell price. |

Modified (by patch 0011):

| File | Change |
|---|---|
| `src/server/game/Bots/BotQuestMgr.cpp` | `DoKill` loots the corpse of the creature it just killed before selecting a new target. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Loot.Enabled`, `Bot.Loot.Money`, `Bot.AutoSell.Enabled`, `Bot.AutoSell.MaxQuality`. |

Modified (by patch 0012 — ground-effect avoidance; no new files):

| File | Change |
|---|---|
| `src/server/game/Bots/BotQuestMgr.h` | `State::HazardAvoidActive`/`HazardSource`; `AvoidHazards` declaration. |
| `src/server/game/Bots/BotQuestMgr.cpp` | `IsHarmfulGroundSpell`, `GetCreatureHazardRadius` and `AvoidHazards`; called before each guide step. Scans dynamic objects and creatures with harmful periodic-trigger auras, moves out of the effect. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Avoid.Hazards`. |

Added (by patch 0013 — class ability rotations, M4):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotRotationMgr.h` | `BotRotationMgr` singleton (`sBotRotationMgr`): target/combat/condition structs, spec resolution, `.bots rotation`/`state rotation` helpers. |
| `src/server/game/Bots/BotRotationMgr.cpp` | Loads `bot_rotation`/`bot_rotation_condition`/`bot_rotation_spec`, teaches the bot its spec kit, evaluates the condition layer and casts the first usable spell. |
| `sql/updates/auth/master/2026_09_25_00_auth.sql` | RBAC permission `1006` (`.bots rotation`), linked to role `192`. |

Modified (by patch 0013):

| File | Change |
|---|---|
| `src/server/game/Bots/BotAI.cpp` | Calls `sBotRotationMgr->UpdateBot(me, diff)` for every bot (general combat layer, all goals). |
| `src/server/game/Bots/BotMgr.{h,cpp}` | Loads the rotation override on login, stops the manager on logout, adds the rotation column to `.bots list`, handles the `state rotation` chat reply and delegates `GetBotRotationSpec`/`SetBotRotationByName`. |
| `src/server/database/Database/Implementation/CharacterDatabase.{h,cpp}` | `CHAR_SEL_BOT_ROTATION`, `CHAR_SEL_BOT_ROTATION_CONDITIONS`, `CHAR_SEL_BOT_ROTATION_SPEC`, `CHAR_SEL_CHARACTER_BOT_ROTATION`, `CHAR_REP_CHARACTER_BOT_ROTATION`. |
| `src/server/game/Accounts/RBAC.h` | `RBAC_PERM_COMMAND_BOTS_ROTATION = 1006`. |
| `src/server/scripts/Commands/cs_bots.cpp` | Adds `.bots rotation <botname> [spec]` and the rotation column in `.bots list`. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Rotation.Enabled` / `Bot.Rotation.LearnSpells` / `Bot.Rotation.Debug`. |

Packaging files (outside `trinitycore/`, tracked normally):

| File | Purpose |
|---|---|
| `local_sql_fixes/cpp/patches/000{1,2,3,4,5,6,7,8}-*.patch` | The framework + `.bots` commands + logout fix + invite support + per-bot accounts + follow AI + bot goals + goal persistence as a `git format-patch` series (source of truth), applied in lexical order. Patch 0010 adds the DB-driven Zygor routes, patch 0011 adds looting + the simulated vendor sale, patch 0012 adds harmful ground-effect avoidance, patch 0013 adds the class ability rotation engine (M4, Fury first) and patch 0014 adds the pre-spec class baseline rotation. |
| `local_sql_fixes/cpp/apply-patches.sh` | `--check` / `--apply` / `--revert` / `--list` helper for the series. |
| `local_sql_fixes/cpp/README.md` | Packaging strategy + rebase/authoring workflow. |
| `docker/Dockerfile.trinitycore` | Copies `patches/` and `git apply`s it in the builder (`APPLY_LOCAL_PATCHES` build arg, default `1`). |
| `tools/rotation-compiler/compile_rotations.py` | Reads the `AssistedCombat*` DB2 files and emits the per-spec spell priority list into `characters.bot_rotation` (local data, not committed); also builds the per-class pre-spec baseline rotation under spec ids `100000 + class`. |
| `tools/rotation-compiler/import-rotations.sh` | Applies the rotation schema and imports the compiled data into the live `characters` DB. |
| `local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql` | Rotation schema + hand-authored Fury conditions + class default spec map. |
|`local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql`|Hand-authored conditions for the pre-spec class baseline rotation (patch 0014).|
|`local_sql_fixes/characters/2026_09_25_03_characters_bot_gear.sql`|Schema + Zygor-key→core-data maps for autogearing (`bot_gear_ruleset`, `bot_gear_stat_weight`, `bot_gear_itemtype_weight`, `bot_gear_stat_map`, `bot_gear_itemtype_map`). The stat weights themselves are compiled locally and never committed.|
|`tools/gear-compiler/compile_gear.py`|Parses Zygor's `Item-Statweights.lua` into `bot_gear*` rows (reuses the rotation compiler's WDC5 reader); `--check` / `--coverage` report ruleset counts and how many client items each mapped item type matches.|
|`tools/gear-compiler/import-gear.sh`|Applies the gear schema, compiles the stat weights and imports them (idempotent).|
|`docs/bot-autogearing.md`|Autogearing design: the addon's scoring/validity/equip rules, what the server replaces, the `BotGearMgr` runtime plan and the verification plan.|
|`build-trinitycore.sh`|Adds `--no-patches` and `--print-plan`; preflights the series before compiling and detects a working tree that already carries the framework (no double `git apply`); warns when local `master` is not `origin/master`.|
| `update-trinitycore.sh` | Fast-forward guard + `origin/master` patch preflight; `--no-patches` passthrough; reports/rebase (`--rebase-bots`) the local `bots` dev branch. |
|`local_sql_fixes/cpp/work.sh`|Hybrid workflow: `start` (branch seeded one commit per patch), `status`, `rebase` (fetch + rebase onto `origin/master`), `publish` (re-export `patches/` with stable names/numbers, verify against `master`), `finish` (back to `master`), `log`.|

### Flow (what the framework does)

1. `World::SetInitialWorldSettings()` calls `sBotMgr->Initialize()`; if `Bot.Enabled=1` it
   calls `SpawnTestBot()`.
2. `CreateBot()` → `EnsureBattlenetAccount()` (creates `Bot.Test.Email` + its first game
   account if needed), `EnsureBotGameAccount()` (reuses the character's account or an empty
   one, else creates a new `<bnetId>#N` game account), then `EnsureCharacter()`.
3. `EnsureCharacter(...)` → `new Player(session)` + `Player::Create(guid, &createInfo)` +
   `ObjectMgr::CheckPlayerName` + transactional `SaveToDB` (waited to completion) +
   `sCharacterCache->AddCharacterCacheEntry(...)`. `UseNPE=false` selects
   the Normal (racial) create mode → human starts in **Northshire/Elwynn Forest**.
4. `LoginBot(...)` restores the bot's persisted goal (`LoadBotGoal`, deriving and storing
   the default if the bot has no row yet), creates a socket-less `WorldSession` flagged as
   a bot, registers it with `sWorld->AddSession()`, then calls
   `session->HandleBotPlayerLogin(guid)`.
5. On the next `World::UpdateSessions()` tick the login query holder resolves and
   `WorldSession::HandlePlayerLogin()` loads the character and adds it to its map — the bot
   is in the world. The framework owns the session in `_botSessions` and can log it out.
6. `BotMgr::Update()` (called from `World::Update()`, before `sMapMgr->Update()`) attaches a
   `BotAI` to every bot player that has entered the world and does not already have an AI.
   `BotAI::UpdateAI()` then runs from the normal `Player::Update()` → `Unit::AIUpdateTick()`
   path: the bot's goal dictates the behaviour. Under the leveling goal a grouped bot
   follows its group leader (see *Per-bot AI loop* / *Bot goals* below); a bot with no goal
   (e.g. max level) idles.
7. Every `BotAI::UpdateAI()` tick also calls `sBotRotationMgr->UpdateBot()` (patch 0013),
   the general combat layer: it keeps self buffs up out of combat and, in combat, casts
   the first usable spell from the selected spec's `bot_rotation` list whose
   `bot_rotation_condition` gates pass.

### Configuration (`Bot.*`)

| Option | Default | Meaning |
|---|---|---|
| `Bot.Enabled` | `0` | Auto-spawn the test bot on world startup. The live `configs/worldserver.conf` sets `1`. |
| `Bot.Test.Email` | `bot@bot` | Shared Battle.net account owning all bots (each bot gets its own game account under it). |
| `Bot.Test.Password` | `bot` | Password of the shared Battle.net account and the per-bot game accounts. |
| `Bot.Test.CharacterName` | `Botwarrior` | Auto-spawned test bot character. |
| `Bot.Test.Race` | `1` | Default race for the test bot and `.bots create`. |
| `Bot.Test.Class` | `1` | Default class for the test bot and `.bots create`. |
| `Bot.Test.Gender` | `0` | Default gender for the test bot and `.bots create`. |
| `Bot.Test.UseNPE` | `0` | `0` = racial start (Elwynn), `1` = Exile's Reach (test bot and `.bots create`). |
| `Bot.AcceptInvites` | `1` | How the bot answers party/raid invites (in-game `/invite` and `.bots invite`): `1` = accept, `0` = ignore. |
| `Bot.Follow.Enabled` | `1` | Enable the per-bot follow AI (grouped bots follow the group leader). `0` disables it. |
| `Bot.Follow.Distance` | `2.0` | Distance in yards the bot tries to keep behind the leader while following. |
| `Bot.Loot.Enabled` | `1` | Loot corpses the questing bot kills (money, items and quest credit). `0` disables looting. |
| `Bot.Loot.Money` | `1` | Also take the money on a corpse, not just the items. |
| `Bot.AutoSell.Enabled` | `1` | When a loot item does not fit, simulate a vendor sale by destroying low-quality junk and crediting its vendor sell price. `0` leaves the loot on the corpse. |
| `Bot.AutoSell.MaxQuality` | `1` | Highest item quality that may be auto-sold (`0` = Poor, `1` = Common, `2` = Uncommon, ...). Quest/key/protected items are never sold. |
| `Bot.Avoid.Hazards` | `1` | Walk the questing bot out of harmful ground effects (persistent area auras and creatures with damaging periodic-trigger auras). Positive ground effects are ignored. |
| `Bot.Questing.Debug` | `0` | Explain why a guide step cannot proceed — which accept check failed (`ExplainAcceptFailure`), a kill target that is not a quest objective, the quest's objective total while killing, turn-in/objective fallbacks — once per step and reason. Diagnostic only. **(patch 0023)** |
| `Bot.Rotation.Enabled` | `1` | Execute the bot's class ability rotation (patch 0013). The ordered spell list is compiled from Blizzard's Single Button Assistant data into `characters.bot_rotation`. `0` leaves bots on auto-attack only. |
| `Bot.Rotation.LearnSpells` | `1` | Teach a bot the spells of its selected rotation. Bots never use the talent/spec UI, so without this they know no abilities at all. |
| `Bot.Rotation.Debug` | `0` | Log every successful rotation cast (failed attempts at debug level). Used when tuning `bot_rotation_condition`. |
| `Bot.CorpseRecovery.Enabled` | `1` | Bring a dead/ghost bot back to life at full health after a short delay, clearing its corpse/ghost flag. Runs for every bot, whatever its goal. |
| `Bot.AutoRepair.Enabled` | `1` | Simulated free repair of a bot's equipment. Bots have no vendor to visit, so damaged items are restored to full durability; without it a weapon breaks and the bot silently loses its weapon abilities. |

The bot's account is **not** a GM account and has no password special-casing: it is a
normal Battle.net/game account created exactly like `.bnetaccount create` would.

### GM commands (`.bots`)

Patch 0002 adds `src/server/scripts/Commands/cs_bots.cpp`, a regular TrinityCore
`CommandScript` (the same mechanism as `.ahbot` / `.server`), so bots can be driven at
runtime without editing `Bot.Enabled`:

```
.bots create <name|random> [race] [class] [gender]  # create a bot (own game account) offline
.bots login  <botname>                        # log an existing character in as a bot
.bots logout <botname>                        # log the bot out (saves, frees its session)
.bots invite <botname>                        # invite the bot to your group (in-game only)
.bots goal   <botname> <goal>                 # set + persist the bot's goal (none|leveling|raiding|dungeoning|pvping)
.bots rotation <botname> [spec]               # show / set + persist the bot's rotation (auto|fury|arms|protection|...)
.bots list                                    # list active bot sessions + accounts + goal + rotation
```

The name is resolved through the character cache and is **case-insensitive**
(`normalizePlayerName`); the character's game account, Battle.net account and email are
derived automatically. `create` allocates a **dedicated game account** for the bot under the
shared `Bot.Test.Email` Battle.net account (see below) and reports it; `login` reuses the
same `BotMgr::LoginBot` path as the startup test bot; `logout` marks the session for
removal by `World::UpdateSessions()` (patch 0003); `invite` runs the normal party-invite
path (patch 0004). `list` prints each session's name, guid, game account, goal, rotation
and route frontier (`Human Starter@29/155`, patch 0034) plus its world state. `goal`
persists the goal to `character_bot_goal` (patch 0008; see *Bot goals*).

Access is gated by five new RBAC permissions in the reserved **custom 1000+ range**:

| Permission | Id | Command |
|---|---|---|
| `RBAC_PERM_COMMAND_BOTS_LOGIN` | 1000 | `.bots login` |
| `RBAC_PERM_COMMAND_BOTS_LOGOUT` | 1001 | `.bots logout` |
| `RBAC_PERM_COMMAND_BOTS_INVITE` | 1002 | `.bots invite` |
| `RBAC_PERM_COMMAND_BOTS_CREATE` | 1003 | `.bots create` |
| `RBAC_PERM_COMMAND_BOTS_LIST` | 1004 | `.bots list` |
| `RBAC_PERM_COMMAND_BOTS_GOAL` | 1005 | `.bots goal` |
| `RBAC_PERM_COMMAND_BOTS_ROTATION` | 1006 | `.bots rotation` |

All seven are linked to role **192** (`administrator`), which
`rbac_default_permissions` maps to security level **3** (`SEC_ADMINISTRATOR`) only. The
rows are installed by `sql/updates/auth/master/2026_09_23_01_auth.sql` (login/logout),
`.../2026_09_23_02_auth.sql` (invite), `.../2026_09_23_03_auth.sql` (create/list),
`.../2026_09_24_00_auth.sql` (goal) and `.../2026_09_25_00_auth.sql` (rotation), applied
by the worldserver auto-updater, so a GM level 3 account gets the commands while lower
GM levels do not.

### Per-bot game accounts (patch 0005)

Originally every bot under `Bot.Test.Email` shared game account `<bnetId>#1`, so only one
could be online at a time. `BotMgr::EnsureBotGameAccount` now gives each bot its own game
account under that Battle.net account:

1. if the character already exists, its game account is authoritative (reused);
2. otherwise an existing **empty** game account of the Battle.net account is reused (e.g.
   left behind by an earlier failed create);
3. otherwise a new `<bnetId>#N` game account is created via `AccountMgr::CreateAccount(
   ..., bnetAccountId, bnetIndex)`.

`LoginBot` and `EnsureCharacter` now resolve the real account name via `AccountMgr::GetName`
instead of assuming `#1`. Verified with two bots online at once on `2#1` and `2#2`.

### Party/raid invites (`Bot.AcceptInvites`)

Patch 0004 makes bots answer group invites themselves, so ordinary in-game
`/invite <botname>` works without a client on the bot side:

- `WorldSession::HandlePartyInviteOpcode` calls `sBotMgr->HandleBotGroupInvite(...)` after
  sending `SMSG_PARTY_INVITE` to the invited player.
- For a socket-less bot session, `HandleBotGroupInvite` reads `Bot.AcceptInvites`:
  - `1` (default): feeds a synthetic `CMSG_PARTY_INVITE_RESPONSE` (`Accept = true`)
    through the bot session's normal `HandlePartyInviteResponseOpcode`, joining the group.
  - `0`: calls `Player::UninviteFromGroup()` so the invite is silently dropped (the
    inviter can invite again later).
- Only bot sessions are affected (`IsBotSession()`); real players are untouched.

The `.bots invite <botname>` command (patch 0004) reuses the same path: it builds a
`PartyInviteClient` for the invoking player and runs `HandlePartyInviteOpcode`, so all the
usual checks (group leader, group full, level) apply and the bot then accepts. It is
in-game only (`Console::No`) because it needs the invoking player's group.

### Per-bot AI loop (`BotAI`, patch 0006)

Patch 0006 gives each bot a real AI controller. `BotAI` derives from
`PlayerAI`, so it runs from the standard `Player::Update()` →
`Unit::AIUpdateTick()` path with no extra per-tick wiring; `BotMgr::Update()`
just installs it once per bot via the new public `Player::SetPlayerAI(UnitAI*)`
wrapper (a thin layer over the protected `Unit::SetAI()`):

- On every tick `BotAI::UpdateAI()` resolves the desired follow target: the
  current group's leader, unless the bot itself is the leader.
- If the leader exists, is connected/in-world and on the same map, the bot
  issues `MoveFollow(leader, Bot.Follow.Distance, ChaseAngle(M_PI))` (behind the
  leader). The follow target is only re-issued when the leader changes or the
  active motion generator is no longer a follow.
- If there is no group, the bot is dead/off-world, or the leader is disconnected
  or on another map, the bot stops following. `Bot.Follow.Enabled=0` disables the
  whole behaviour.

Because bots never receive packets, the follow movement is generated server-side
by the ordinary `FollowMovementGenerator`; the resulting movement updates are
broadcast to nearby players (and silently dropped for the bot's own session).

### Bot goals (`BotGoal`, patches 0007/0008)

Every bot pursues exactly one **overarching goal** at a time, which is what its
AI uses to decide what to do. The goal is represented by `enum class BotGoal`
(in `src/server/game/Bots/BotMgr.h`):

| Goal | Meaning | Current behaviour |
|---|---|---|
| `None` | No goal (e.g. max level, until another goal is selected) | idle |
| `Leveling` | Gain experience towards max level | follow the group leader (the only implemented activity) |
| `Raiding` | Raid content | placeholder (roadmap) |
| `Dungeoning` | Dungeon content | placeholder (roadmap) |
| `PvPing` | Battlegrounds/arena/world PvP | placeholder (roadmap) |

`BotMgr::GetBotGoal(Player*)` returns the bot's **persisted** goal. The goal is
stored per character in `characters.character_bot_goal` (`guid`, `goal`) — created
by `sql/updates/characters/master/2026_09_24_00_characters.sql` and applied by the
worldserver auto-updater. `BotMgr` keeps an in-memory cache (`_botGoals`), loads it
on login (`LoadBotGoal`) and writes it back via `SetBotGoalByName`/`SaveBotGoal`.
If a bot has no stored goal it falls back to the level-derived default (`Leveling`
below `sWorld->getIntConfig(CONFIG_MAX_PLAYER_LEVEL)`, else `None`); a `Leveling`
goal is also reported as `None` once the bot reaches max level. A bot without a row
is given (and persisted) the derived default on its next login, so the stored value
and `state goal` stay consistent across restarts.

`.bots goal <botname> <goal>` sets and persists the goal (works for offline bots
too; accepts `none`, `leveling`/`level`, `raiding`/`raid`, `dungeoning`/`dungeon`,
`pvping`/`pvp`). Setting the goal of a logged-in bot also updates the cache, so it
answers `state goal` with the new value immediately without a relog. RBAC permission
1005 (`RBAC_PERM_COMMAND_BOTS_GOAL`, installed by
`sql/updates/auth/master/2026_09_24_00_auth.sql` → role 192 = GM level 3).
`BotAI::UpdateAI()` consults the goal each tick, so the goal is what actually
dictates the bot's behaviour.

**`state goal` chat command.** Socket-less bots never receive packets, so they
cannot process client chat themselves. Instead, `WorldSession::HandleChatMessage`
(party and raid branches in `src/server/game/Handlers/ChatHandler.cpp`) calls
`sBotMgr->HandleGroupChat(sender, group, msg)` right after broadcasting the
message to the group. `HandleGroupChat`:

1. ignores every message except exactly `state goal` (whitespace-trimmed,
   case-insensitive);
2. walks the group's members and picks those that are live bot sessions
   (`WorldSession::IsBotSession()` + `BotMgr::IsBotLoggedIn`);
3. for each, broadcasts a chat line **as that bot** in the channel the command
   arrived on (`CHAT_MSG_PARTY` in a party, `CHAT_MSG_RAID` in a raid) reading
   `My current goal is <goal>.`

Only bots that are grouped/partied/raiding with the speaker answer — a bot with
no group never sees the command. `.bots list` also prints each bot's current goal.

### Questing strategy (M1 + M2, 2026-09-24)

The `leveling`/`questing` goal now **actually quests**: patch 0009 adds
`BotGoal::Questing` and a `BotQuestMgr` controller that walks a hard-coded
server-side route (M1). The full proposal and roadmap are in
[`docs/bot-questing-strategy.md`](docs/bot-questing-strategy.md); the short version:

- The game client ships two optimized leveling-route addons — **RestedXP
  (`RXPGuides`)** and **Zygor (`ZygorGuidesViewer`)**. Both are step lists of
  `(go here) → (accept quest) → (kill/collect) → (turn in)`, i.e. exactly the
  "what to do next" layer the bots lack.
- A feasibility analysis found the routes are directly usable: **99.3 %** of the
  guide quest ids (18 654 / 18 791) and **100 %** of the guide kill-NPC ids exist
  in this server's `world` DB (`quest_template`, `creature_template`), with
  `quest_objectives`/`creature_queststarter`/`creature_questender` present for most.
- The guides are **licensed content**, so only our tooling is committed. A working
  prototype compiler is in [`tools/guide-compiler/`](tools/guide-compiler/)
  (`compile_guides.py`); it parses both formats, resolves faction/level bands,
  emits normalized `routes.jsonl`/`routes.sql`, and reports DB coverage. Its output
  (`build/guide-routes/`) is git-ignored and never redistributed.
- Recommended architecture: **guides give the route, the server DB gives the
  mechanics.** Offline compiler → `bot_guide*` tables → new `BotQuestMgr` +
  `BotGoal::Questing` implemented by a `BotQuestMgr` state machine
  (`SELECT → MOVE → INTERACT → FIGHT → LOOT → TURNIN`, with skip-if-done and a
  grinding fallback). Accept/turn-in go through the real quest-giver handlers via
  synthetic packets (same trick as the party-invite code); coordinates are resolved
  server-side from `UiMapAssignment.db2` (`sUiMapAssignmentStore`) and
  `DB2Manager::Zone2MapCoordinates`.
- Milestones: **M0** compiler/schema → **M1** hand-authored Northshire route proving the
  loop → **M2** compiler-driven racial-start route → **M3** generic objective engine +
  fallback → **M4** travel/class combat → **M5** group/multibox → **M6** endgame and
  the raiding/dungeoning/pvping goals.
- **M1 done (patch 0009).** `BotQuestMgr` drives the real quest-giver handlers with
  synthetic packets (`CMSG_QUEST_GIVER_ACCEPT_QUEST` / `CMSG_QUEST_GIVER_CHOOSE_REWARD`,
  same trick as the invite path), walks to the NPCs with `MotionMaster`, faces the target
  (`SetInFront`) so auto-attack lands, and kills the objective creatures. The hard-coded
  route is the human-warrior Northshire chain (28766 "Beating Them Back!" → kill 6
  Blackrock Worg, then 28774 "Lions for Lambs" → kill 8 Blackrock Spy). `Bot.Questing.Enabled`
  gates it; `.bots goal <name> questing` selects it (alias `quest`).
- **M2 done (2026-09-24, patch 0010):** the compiler output is imported (Zygor-only:
  841 guides / 147,862 steps) into `characters.bot_guide_step`;
  `local_sql_fixes/characters/2026_09_24_01_..._bot_guide_step.sql` +
  `...02_..._bot_guide_map.sql` define the tables and the race/class/level → guide mapping.
  `BotGuideMgr` loads them and `BotQuestMgr` executes the route (accept/kill/turnin/talk/
  objective) using the real quest-giver handlers, skipping class/race variants it cannot
  take and timing out unsupported steps. **Verified live:** Botwarrior ran the Zygor
  `Human Starter` route from the DB through 28766/28774/28789/28797/28813/28823
  (level 3→4), including an interaction objective and the unsupported item-use step being
  skipped by the watchdog. RestedXP is no longer used.
- **Critical core discovery (patch 0009):** a socket-less bot session never sends
  `CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE`, so the client time-sync queue stays empty and
  `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` was never set. `Player::CanNeverSee`
  returns `true` for **every** object while that flag is unset, so a bot could path to a
  creature but never select or attack it. `WorldSession::HandlePlayerLogin` now sets the
  flag for `IsBotSession()`. Every future bot target/interaction feature depends on this.

### Looting + simulated auto-sell (`BotLootMgr`, patch 0011, 2026-09-24)

A bot has no client, so it could not open a corpse and click the loot slots; before patch
0011 it never looted, which meant item-collection objectives (e.g. *Blackrock Invasion*:
8x `Blackrock Orc Weapon`) could never complete. Patch 0011 adds a `BotLootMgr` that drives
the ordinary loot path **server-side**:

- `Player::SendLoot` opens the loot view and registers it in the bot's `AELootView`; the
  outgoing `SMSG_LOOT_RESPONSE` is silently dropped by the socket-less session.
- Money is taken through `WorldSession::HandleLootMoneyOpcode`, so group money sharing and
  criteria stay in core code.
- Items are stored through `Player::StoreLootItem` (the same call
  `HandleAutostoreLootItemOpcode` makes for a real client), so quest credit
  (`ItemAddedQuestCheck`), criteria and the *new item* toast path all run normally.
- The loot view is released afterwards via `DoLootRelease`.
`BotQuestMgr::DoKill` calls `LootCreature` for the corpse of the creature it just killed
(before it picks a new target), so looting happens automatically during a quest run. The
loot range and the allowed-looter checks mirror the client's `CMSG_LOOT` handler
(`Player::isAllowedToLoot`, `Loot::HasAllowedLooter`); items under a group roll / master loot
are skipped, and anything that still does not fit is left on the corpse for a real player.

**Simulated vendor sale.** A bot cannot run back to a vendor. When a loot item does not fit
(`CanStoreNewItem` fails), `BotLootMgr::SellJunk` is invoked: it walks the bot's **inventory**
(`Player::ForEachItem(ItemSearchLocation::Inventory)`), selects every item whose quality is
`<= Bot.AutoSell.MaxQuality` that is **not** a quest/key item or protected
(`ITEM_FLAG_NO_USER_DESTROY`) and has a vendor sell price, then destroys them and credits
`Item::GetSellPrice(bot, true) * count` to the bot's money (plus the
`MoneyEarnedFromSales` / `SellItemsToVendors` criteria). The cheapest junk is sold first so
the bot keeps the most valuable of it. The loot item is then retried; if the bags are still
full it is left for a real player.

### Ground-effect avoidance (`BotQuestMgr::AvoidHazards`, patch 0012, 2026-09-24)

A questing bot used to stand in the Northshire Vineyard fires and die. `BotQuestMgr`
now runs `AvoidHazards` at the top of every action tick (before the current guide step).
It builds a list of harmful ground effects the bot is inside or too close to:

- **Dynamic objects** (persistent area auras created by `SPELL_EFFECT_PERSISTENT_AREA_AURA`:
  Flamestrike, Blizzard, Consecration, ...). A dynamic object is a hazard when its spell
  is not positive, or when it has a direct/periodic damage effect (`IsHarmfulGroundSpell`).
- **Creatures carrying a periodic-trigger aura** that fires a harmful spell. The Vineyard
  fire is exactly this: the trigger creature (`42940`) carries aura `80175`
  (`SPELL_AURA_PERIODIC_TRIGGER_SPELL`) which every 3 s casts `80187` (direct fire damage,
  radius 3) at nearby enemies. `GetCreatureHazardRadius` resolves the triggered spell,
  treats the creature as a hazard when that spell is harmful, and uses the aura effect's
  radius. The bot's current victim is never treated as a hazard.
- **A dynamic-object periodic damage aura already applied to the bot**, as a fallback.

The bot picks the effect it is most deeply inside of (smallest `distance - radius`), stops
attacking/`MoveChase`ing and runs directly away from the centre to a point past
`radius + margin + buffer` (`MoveTo`, so it paths around obstacles), then resumes the
interrupted step with a fresh watchdog budget. Positive ground effects are ignored.
Gated by `Bot.Avoid.Hazards` (default `1`). Grid scans are throttled to the controller's
normal 250 ms action interval.

### Class ability rotations (`BotRotationMgr`, patch 0013, 2026-09-25)

The `leveling`/`questing` bot used to be auto-attack-only. Patch 0013 adds a real
server-side ability rotation (M4), built on Blizzard's **Single Button Assistant** data.

**Data path.** The client ships the SBA as three DB2 files (`AssistedCombat`,
`AssistedCombatRule`, `AssistedCombatStep`) describing an ordered, condition-gated spell
priority list per specialization. TrinityCore has no server-side SBA. The
`tools/rotation-compiler/compile_rotations.py` tool reads `AssistedCombat` (spec ->
root) and `AssistedCombatStep` (root -> spell + order), de-duplicates the list and emits
`characters.bot_rotation` (`spec_id`, `step_index`, `spell_id`); the output is local data
and is not committed. The client's rule engine is deliberately not ported: a small
hand-authored `bot_rotation_condition` layer expresses the gates with core APIs (target
type, min/max nearby targets, self/target aura present-or-missing, HP percent windows,
primary-power threshold, in/out of combat). `bot_rotation_spec` maps a class to its
default rotation (all 13 classes; warrior → Fury 72), needed because bots keep the
client's pre-spec "initial" specialization (1446 for a warrior), which ships no SBA
list — see *Class-default rotations* below. `character_bot_rotation` stores a per-bot
override.

**Engine.** `BotRotationMgr` (ticked from `BotAI::UpdateAI`, so it is a general combat
layer for every goal) picks the spec list, keeps self buffs up out of combat, and in
combat walks the list in order and casts the first spell whose conditions pass and whose
`SpellHistory` says it is ready (no GCD). The list *is* the priority queue: SQL rows per
spec → an in-memory ordered vector (`_stepsBySpec`) → "fire off the first action whose
gates pass". For authoring the gates the client also ships **ClassCodex**
(`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`: per class → spec → hero-talent
variant → level band, an ordered list of priority steps written for humans, e.g. *"Cast
{43265} if you have a {81136} proc"*) — see roadmap item 11. Because bots have no
talent/spec UI and therefore no abilities, `Bot.Rotation.LearnSpells` (default 1) teaches
the selected spec's spells. Shell: `.bots rotation <bot> [spec]` (RBAC 1006) and the `state rotation`
party/raid chat reply.

**Verified live.** `Furybot` (a fresh level-1 human warrior with the class default Fury
rotation) ran the Human Starter guide route and fought Blackrock Worgs entirely with
abilities:

```
Bot 'Furybot' rotation cast spell 6673 on 'Furybot'         (Battle Shout, out of combat)
Bot 'Furybot' starting guide route '...Human Starter' (185 steps)
Bot 'Furybot' accepted quest 28766
Bot 'Furybot' attacking 'Blackrock Worg' (entry 49871)
Bot 'Furybot' rotation cast spell 6343 on 'Blackrock Worg'   (Thunder Clap, 2+ targets)
Bot 'Furybot' rotation cast spell 1719 on 'Furybot'          (Recklessness)
Bot 'Furybot' rotation cast spell 107574 on 'Furybot'        (Avatar)
Bot 'Furybot' rotation cast spell 190411 on 'Blackrock Worg' (Whirlwind)
Bot 'Furybot' rotation cast spell 385059 on 'Blackrock Worg'
Bot 'Furybot' rotation cast spell 23881 on 'Blackrock Worg'  (Bloodthirst)
Bot 'Furybot' rotation cast spell 1464 on 'Blackrock Worg'   (Slam)
Bot 'Furybot' rotation cast spell 5308 on 'Blackrock Worg'   (Execute, <35%)
Bot 'Furybot' completed objectives for quest 28766
```

`RestartCount = 0` for worldserver/bnetserver/db, and the rotation manager loaded
`40 spec(s), 436 step(s), 8 condition(s), 1 class default(s)`. `.bots rotation`
get/set/auto was exercised against the live server. `Bot.Rotation.Debug` was set to 1
for the test and restored to 0 afterwards; the test character `Furybot` was logged out
(its character/account remain, like `Trailbot`).

**Known rough edge (pre-existing):** the goal/rotation `REPLACE` writes are async, so
setting a value and immediately logging the bot in can race and lose the change
(observed once with `.bots goal`). Set the value and log in with separate console
commands.

### Bot stability & level-appropriate abilities (2026-09-25, patch 0013 follow-ups)

Live testing of the rotation exposed three reasons a low-level bot would "silently do
nothing" or look auto-attack-only. All are fixed in patch 0013:

1. **Bots never recovered from death.** The original corpse recovery lived in
   `BotQuestMgr` and only ran for the `Questing` goal, so a bot that died on `Leveling`
   (or any other goal) stayed a ghost forever (`playerFlags` GHOST, health 1). Recovery
   now runs as a general `BotAI` layer, before any goal logic: after ~4 s a dead/ghost
   bot is resurrected at full health, its corpse/ghost flag cleared, combat dropped and
   movement reset; `BotQuestMgr::OnBotResurrected` gives the interrupted guide step a
   fresh watchdog budget. `Bot.CorpseRecovery.Enabled` gates it.
2. **Bots never repaired.** Repeated combat broke the starter weapon; `Spell::CheckCast`
   then returns `SPELL_FAILED_EQUIPPED_ITEM_CLASS` for every weapon ability, so the bot
   fell back to (reduced) auto-attack with no visible reason. `BotLootMgr::RepairEquipment`
   now simulates a free vendor repair (`Player::DurabilityRepairAll(false, ...)`) on a
   15 s throttle and on resurrection, gated by `Bot.AutoRepair.Enabled`.
3. **The ground-effect avoidance could stall forever.** `AvoidHazards` reset the current
   step's watchdog every time the bot got clear, so a step whose destination sits inside
   the Northshire Vineyards fire (`objective` step 173) made the bot oscillate
   avoid -> clear -> walk back in indefinitely. The step watchdog is now checked *before*
   avoidance and is no longer reset on clear, and a per-step `HazardAvoidCount` skips a
   step after 5 avoidance interruptions. `Botwarrior` went from stuck as a level-4 ghost
   to level 5 and progressing.

**Level-appropriate abilities.** The rotation's first version taught the whole Fury kit
at level 1. `bot_rotation` now has a `min_level` (compiled from `SkillLineAbility` +
`SpellLevels`, with a level-10 floor for spec/talent abilities) and `BotRotationMgr` only
teaches/casts steps at or below the bot's level. A level-1 warrior therefore gets no
Fury spec abilities and, below level 10, runs the class baseline rotation instead (see
below); the full Fury kit appears at 10 — verified live (`Levelbot`: empty
`character_spell` at 1, the Fury spells at 10). See
`tools/rotation-compiler/README.md` (*Level gating*).

Verified live after the fixes: Botwarrior (level 5) recovers from death, repairs broken
gear (`Bot 'Botwarrior' repaired broken equipment`), fights and logs
`Bot 'Botwarrior' rotation cast spell 1464 on 'Blackrock Invader'`; remaining failures
are only `SPELL_FAILED_NO_POWER` (rage not yet available), and `BotRotationMgr` now faces
the victim before each cast to avoid `SPELL_FAILED_UNIT_NOT_INFRONT`. `RestartCount = 0`.

### Pre-specialization baseline rotation (2026-09-25, patch 0014)

A specialization cannot be chosen before level 10, and the SBA lists only describe a
*spec*: the warrior Fury list is all level 10+ except Slam. The class abilities a real
character learns **automatically** before level 10 (Charge 2, Shield Slam 3, Hamstring
4, Victory Rush 5, ...) are in no SBA list, so a low-level bot used to cast only Slam.

Patch 0014 makes `BotRotationMgr` run a **class baseline rotation** while the bot is
below level 10 (`BASELINE_MAX_LEVEL`):

* The baseline lists live in `characters.bot_rotation` under synthetic spec ids
  `100000 + class` (`BotRotationMgr::BASELINE_SPEC_BASE`, e.g. `100001` = warrior;
  real `ChrSpecialization` ids are in the low thousands, so the range cannot collide).
* `tools/rotation-compiler/compile_rotations.py` builds them from a curated per-class
  list (`BASELINE_ROTATIONS`, the abilities the SBA data lacks, e.g. warrior Charge)
  merged with every sub-level-10 spell the class's specializations ship (e.g. warrior
  Shield Slam, Slam), each with its real `SkillLineAbility`/`SpellLevels` unlock level.
* `GetRotationSpec` returns the baseline id below level 10, before the persisted
  override / real spec / class-default (`bot_rotation_spec`) lookup; `GetSpecName`
  reports it as `baseline`, so `.bots list`, `.bots rotation <bot>` and the
  `state rotation` chat reply all show `baseline` for a low-level bot.
* `EnsureSpellsKnown` learns the baseline spells (gated by `min_level`), so the bot
  actually has Charge/Shield Slam/Slam as soon as a real character would.
* Utility (taunts, interrupts, defensives, heals) and pet summons are deliberately left
  out of the baseline priority list; the hand-authored conditions in
  `local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql` gate
  the baseline self-buffs (apply once, out of combat) and force Charge's enemy target.

Verified live (`Botwarrior`, level 5), `RestartCount = 0`:

```
Bot rotation manager loaded 52 spec(s), 469 step(s), 13 condition(s), 1 class default(s)
Bot 'Botwarrior' rotation cast spell 100 on 'Blackrock Invader'    (Charge)
Bot 'Botwarrior' rotation cast spell 23922 on 'Blackrock Invader'  (Shield Slam)
Bot 'Botwarrior' rotation cast spell 1464 on 'Blackrock Invader'   (Slam)
TC> bots list
| Botwarrior | Player-1-00000005 | 2#1 | questing | baseline | in world |
TC> bots rotation Botwarrior
Bot 'Botwarrior' rotation: baseline.
```

`apply-patches.sh --check` reports the 14-patch series applies cleanly, and the image
was rebuilt through the normal Docker patch path (`worldserver --version` =
`09cb31a5e330+ ... (master branch)`).

### Class-default rotations (2026-09-25, local SQL)

**Every playable class needs a `bot_rotation_spec` row.** Bots never open the
specialization UI, so `characters.primarySpecialization` stays at the class's
pre-spec *initial* specialization (client `ChrSpecialization.OrderIndex = 4`:
warrior 1446, mage 1449, paladin 1451, monk 1450, priest 1452, DK 1455, rogue
1453, hunter 1448, shaman 1444, warlock 1454, druid 1447, DH 1456, evoker 1465).
Those ids ship **no Single Button Assistant list**, so `GetRotationSpec` fell
through to the class default — and only warrior had a row. Result: from level 10
(`BASELINE_MAX_LEVEL`) upwards every non-warrior bot returned spec `0`,
`BotRotationMgr::UpdateBot` bailed out immediately, `EnsureSpellsKnown` taught
nothing and the bot silently reverted to auto-attack (`.bots list` showed `none`).

Observed before the fix (live, 2026-09-25): `Levelbot` (warrior, 11) worked
because of the warrior row; `Kath` (evoker, 10, primary spec 1465) reported
`none`. The five-bot levelling group sat at level 6, i.e. one level below the
cliff.

`local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql` now seeds
all 13 classes with a levelling-friendly DPS spec (Fury, Retribution, Beast
Mastery, Assassination, Shadow, Frost DK, Elemental, Frost mage, Affliction,
Windwalker, Feral, Havoc, Devastation) — the table can never be "one row short"
again.

Verified live after `docker compose restart worldserver` (the auto-updater
re-applied the file: `Reapplying update "2026_09_25_00_characters_bot_rotation.sql"
'C495CF5' -> '2F0BCDF'`, `rotation manager loaded 52 spec(s), 469 step(s), 13
condition(s), 13 class default(s)`):

```
TC> bots rotation Kath          -> Bot 'Kath' rotation: devastation.      (was: none)
TC> bots rotation Everard       -> Bot 'Everard' rotation: frost.         (mage, level 10)
TC> bots rotation Morlune       -> Bot 'Morlune' rotation: shadow.        (priest, level 10)
TC> bots rotation Hadrian       -> Bot 'Hadrian' rotation: baseline.      (paladin, level 6)
TC> bots list
| Everard  | Player-1-0000000A | 2#5 | questing | frost    | in world |
| Morlune  | Player-1-0000000D | 2#8 | questing | shadow   | in world |
| Botwarrior | Player-1-0000000E | 2#1 | questing | baseline | in world |
```

**Condition-layer gap found here, fixed in patch 0022.** With the class defaults
in place, an unguarded *positive self* spell fell back to "cast on self, in
combat", so `Everard` recast its first step (1459, Arcane Intellect) every
rotation tick — fourteen consecutive casts in seconds. Patch 0022 adds
`DefaultGatesPass` in `BotRotationMgr.cpp` (file-local, no header change): a
positive spell is skipped while its own aura is up, and a positive heal is only
cast below `DEFAULT_HEAL_HP_PCT` (90). Measured live after the rebuild:
`cast spell 1459` **1×** instead of 14× in a row, `21562` (Power Word:
Fortitude) once per login, and the bot still casts its offensive spells
(`205021`, `84714`) — steps with an explicit condition row are untouched.

**Still open (same defect class, target side):** a *negative* spell with no row is
re-cast on a target that already has its debuff (live: `Morlune` re-applied
Vampiric Touch `34914` eleven times in a row, then Shadow Word: Pain `589`).
Either add `target_aura_missing` rows per spec or extend `DefaultGatesPass` with
the symmetric gate — deliberately not folded into patch 0022.

**Race note (re-confirmed):** `.character level <bot> <n>` is an **async** DB
write, so issuing it in the same console batch as `.bots login <bot>` loses the
level (Morlune came up at level 6 and had to be re-levelled with the bot offline
and the UPDATE committed first). Same class of bug as the documented
goal/rotation `REPLACE` race.

### Bot autogearing — Zygor gear advisor compiled (2026-09-25)

Full design: [`docs/bot-autogearing.md`](docs/bot-autogearing.md). A levelling bot
loots and auto-sells but never *wears* anything, so it fights to 60 in starter
rags. The Zygor addon already solves "is this drop an upgrade for my class/spec"
with two data files that ship inside the client we extract:

| File | What it holds |
|---|---|
| `Data-Retail/Item-Statweights.lua` | 53 rulesets (40 specs + one "before choosing spec" per class): `stats` weights, `itemtypes` usability **and armour-type level limits**, `primary` stat |
| `Item-ItemScore.lua` | scoring (`Σ stat×weight`, armour/DPS at `whiteScoreWeight`, armour-level multipliers), `IsValidItem` |
| `Item-Upgrades.lua` | the equip decision (slots, 2H/dual-wield, uniqueness, quest-item protection) |
| `Code-Retail/Item-ItemScore.lua` | `InventoryType`→slot map, `CanPlayerDualWield`/Titan's Grip |

`tools/gear-compiler/compile_gear.py` parses the statweights file (reusing the
rotation compiler's WDC5 reader) and emits three tables; the Zygor
key→TrinityCore mapping lives in committed SQL, so no addon key is hardcoded in
C++:

| Table | Content |
|---|---|
| `bot_gear_ruleset` | `spec_id` (same ids as `bot_rotation`, `100000 + class` = pre-spec), class, Zygor index, name, primary stat, `white_score_weight` |
| `bot_gear_stat_weight` | `spec_id`, `stat_key`, `weight` |
| `bot_gear_itemtype_weight` | `spec_id`, `item_key`, `weight` (>0 = min level, <0 = "acceptable until level -weight") |
| `bot_gear_stat_map` | `stat_key` → `ITEM_MOD_*` / armour / DPS / socket source |
| `bot_gear_itemtype_map` | `item_key` → `ItemClass`/`ItemSubClass`/`InventoryType` |

Verified (2026-09-25): `classes: 13, rulesets: 53, stat rows: 565, item-type rows:
411`, imported by `tools/gear-compiler/import-gear.sh`; spot checks
`72 Fury → primary STRENGTH, STRENGTH 2.28, DPS 8.79, CLOTH/LEATHER/MAIL -27`,
`64 Frost → primary INTELLECT`, `1480 Devourer` present; and every one of the 21
item keys matches real client items (`PLATE 2098 … WARGLAIVE 63`, from
`Item.db2` — item data is DB2-only on this branch, the world DB has no
`item_template`).

The runtime (`BotGearMgr`, `Bot.AutoGear.*`, patch 0023) is specified in the doc
and **not written yet**: score a bag item for the bot's rotation spec, validate
it (type limits, `AllowableClass`, `RequiredLevel`, `CanUseItem`), compare with
the equipped item(s) using the addon's rules (2H/1H mismatch, dual-wield /
Titan's Grip, unique-equipped, strictly-better), then `Player::EquipItem` and
hand the replaced item to the bags or `BotLootMgr::SellJunk`.

### Quest-item objectives + turn-in retry (2026-09-25, patch 0015)

A questing bot could not finish interaction objectives that require using a quest item:
Zygor's `use the Milly's Fire Extinguisher##58362` step compiled to a bare `use` action
(the compiler drops the item id; `bot_guide_step` has no `item_id` column), and the
following `objective 26391` step only walked to the guide coordinate. Worse, the guide
coordinate sits inside the vineyard fire, so `AvoidHazards` kept walking the bot back out
and the step was skipped; the trailing `turnin 26391` then timed out with the objectives
still pending and the route moved on, never retrying it.

Patch 0015 fixes both:

* **Quest-item use.** `BotQuestMgr::DoUse` handles the `use`/`cast` actions and
  `DoHint` (objective/collect/complete) calls the same helper first.
  `FindUsableQuestItem` scans the bot's bags for a `ITEM_CLASS_QUEST` item with an
  `ITEM_SPELLTRIGGER_ON_USE` effect; for quest 26391 that is item **58362**
  (Milly's Fire Extinguisher), whose on-use spell is **80199** (`Spray Water`, a 1 s
  self aura that triggers **80208**, the `TARGET_UNIT_CONE_ENTRY` "spray water" hit the
  fire trigger's SmartAI reacts to). `GetQuestItemCastSpell` unwraps that wrapper so the
  triggered spell is aimed at the objective target directly.
* **Stand next to the hazard.** The item's effect is a short-range spray, so the bot
  closes to `BOT_QUEST_ITEM_RANGE` (4 yd, just outside the fire's own 3 yd damage
  radius), stops, faces the target and casts. `AvoidHazards` now ignores a creature that
  is the target of an incomplete objective while the bot carries a usable quest item, so
  it is not chased back out of the fire it is supposed to extinguish.
* **Turn-in retry.** `TURNIN_STEP_TIMEOUT_MS` (180 s) gives the bot time to walk back to
  the giver. On timeout, `RewindToQuestObjectives` rewinds an `INCOMPLETE` quest to its
  objective step (bounded by `MAX_QUEST_RETRIES`), and a `COMPLETE` quest simply retries
  the turn-in instead of being skipped. If the route ends with quests still open,
  `RewindToUnfinishedQuest` requeues the earliest unresolved quest step
  (`MAX_ROUTE_REWINDS`). `BotRotationMgr::UpdateBot` also now bails while the bot is
  casting/channeling, so the rotation cannot interrupt the extinguisher channel.

**Verified live (2026-09-25).** `Botwarrior` re-ran the Human Starter route, used the
quest item on the vineyard fires, `completed objectives for quest 26391`, walked back and
`turned in quest 26391`, then `finished guide route`. The player character `Andra`
watched it extinguish the fires and return to the giver. `RestartCount = 0`. The series
is now 15 patches; `apply-patches.sh --check` is OK and the image was rebuilt through the
normal Docker patch path (`worldserver --version` = `09cb31a5e330+ ... (master branch)`).

The known limitation: the item is inferred from the inventory (class + on-use spell)
because the compiled route does not carry an `item_id`; if the bot carried several usable
quest items it could pick the wrong one. Adding an `item_id` column to
`bot_guide_step` + the guide compiler is the follow-up (see the roadmap).

### Random bot names + five-bot leveling test (2026-09-25, patch 0016)

`.bots create` required a hand-picked name, which made standing up a bot group tedious.
Patch 0016 lets the name be the literal `random` (also `-` / `?`): the command calls
`BotMgr::GenerateBotName`, which draws from the client's **`NameGen.db2`** via
`sDB2Manager.GetNameGenEntry(race, gender)` — the same data behind the character-creation
screen's randomize button. It retries until the name passes `ObjectMgr::CheckPlayerName`
and is absent from `sCharacterCache`, so a run of `.bots create random 1 <class> 0` in a
row yields distinct valid names. (Names are a single token; the client's randomize button
can combine first/last, but a single token is valid and simpler.)

**Five-bot leveling verification (2026-09-25).** Four new human bots were created with
random names and `Botwarrior` was erased and recreated at level 1:

| Bot | Class | Game account |
|---|---|---|
| `Everard` | Mage (8) | 2#5 |
| `Hadrian` | Paladin (2) | 2#6 |
| `Nolen` | Monk (10) | 2#7 |
| `Morlune` | Priest (5) | 2#8 |
| `Botwarrior` | Warrior (1) | 2#1 |

All five were set to the `questing` goal (`.bots goal <name> questing`), then logged in
one by one. `.bots list` shows all five `in world` with `questing` / `baseline`:

```
TC> bots list
Logged-in bots (5):
| Everard        | Player-1-0000000A | 2#5 | questing | baseline | in world |
| Hadrian        | Player-1-0000000B | 2#6 | questing | baseline | in world |
| Nolen          | Player-1-0000000C | 2#7 | questing | baseline | in world |
| Morlune        | Player-1-0000000D | 2#8 | questing | baseline | in world |
| Botwarrior     | Player-1-0000000E | 2#1 | questing | baseline | in world |
```

Within ~5 minutes of logging in they had all independently run the `Human Starter` guide,
fought Blackrock Worgs with their class rotations and looted them:

```
Bot 'Everard' rotation cast spell 116 on 'Blackrock Worg'      (Frostbolt)
Bot 'Hadrian' rotation cast spell 35395 on 'Blackrock Worg'    (Crusader Strike)
Bot 'Nolen' rotation cast spell 100780 on 'Blackrock Worg'     (Tiger Palm)
Bot 'Morlune' rotation cast spell 585 on 'Blackrock Worg'      (Smite)
```

Levels after the test: `Botwarrior` 4, `Hadrian` 4, `Morlune` 4, `Everard` 4,
`Nolen` 4, each with several quests rewarded. `RestartCount = 0` for worldserver,
bnetserver and db. This confirms `BotMgr::Update()` can attach and tick five independent
`BotAI`/`BotQuestMgr` controllers in the same map.

**Known rough edge:** the movement code intermittently logs
`MoveSplineInitArgs::Validate: expression '_checkPathLengths()' failed for Player-1-0000000E`
when a guide `goto`/objective point is far or awkward; the point move is dropped for that
tick and retried, and the bots still progress, but it is worth tightening
(`BotQuestMgr::MoveTo` distance clamping / path checks) later.

### Guide chaining + quest-step tuning (2026-09-25, patches 0017-0021)

Standing up five bots exposed several questing-controller bugs, and finishing the
starter guide exposed the missing **next-guide transition**.

* **Kill steps inherited the wrong quest (patch 0017).** Zygor puts ``kill <creature>``
  (no quest id) immediately before the ``collect ... |q <quest>/<objective>`` it feeds.
  `DoKill` used the last `state.CurrentQuest`, which the preceding fire objective set to
  26391, so the Blackrock Invader kills were gated by the fire quest and never ended.
  `BotQuestMgr::ResolveStepQuest` now prefers a quest-bearing step in the same `Order`
  group (e.g. 26389 Blackrock Invasion). The objective watchdog for `objective`/`complete`
  steps was also raised (`OBJECTIVE_STEP_TIMEOUT_MS`).
* **Fast retry for pending turn-ins (patches 0018/0019).** A turn-in whose objectives are
  still pending had nothing to do but waited the full 180 s travel timeout before
  rewinding. It now rewinds after `Bot.Questing.TurnInRetry` (10 s). All step budgets are
  runtime-configurable (`Bot.Questing.StepTimeout`/`KillTimeout`/`ObjectiveTimeout`/
  `TurnInTimeout`/`TurnInRetry`, all in **seconds**), so tuning does not need a rebuild;
  edit `configs/worldserver.conf` and `.reload config`.
* **Multi-target objectives finish in one pass (patch 0020).** The fire objective used to
  advance as soon as the bot reached the hint coordinate, flipping to the turn-in after
  one fire. `HasIncompleteQuestItemObjective` keeps the bot on the step while an
  incomplete monster/gameobject objective still has a usable quest item; the quest-item
  search radius was widened to 250 yd so every fire is reachable from the one guide
  coordinate; and `BotQuestMgr` resets the step watchdog + quest retry budget whenever the
  stored objective total grows. `MAX_QUEST_RETRIES` was raised to 30.
* **Next-guide chaining (patch 0021).** The compiler hardcoded `"next": None`; it now
  reads Zygor's `next="..."` from the `RegisterGuide` metadata block and emits a new
  `bot_guide_next` table (`source`, `guide`, `next_guide`; `tools/guide-compiler/`).
  `BotGuideMgr::Load` loads the 107 links and `GetNextRoute` lazily loads the successor's
  steps on demand; `_routes` is a `std::deque` so the returned pointers survive later
  insertions. When a route ends, `BotQuestMgr` advances to the next guide (bounded by
  `MAX_ROUTE_TRANSITIONS`) instead of setting `Finished`. The new schema is
  `local_sql_fixes/characters/2026_09_25_02_characters_bot_guide_next.sql`; the guide data
  is (re)imported by `tools/guide-compiler/import-routes.sh --compile`.

**Verified live (2026-09-25):** the five human bots ran the `Human Starter` route to the
end and all advanced to `Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest
(1-70)` (155 steps), then kept leveling. Sample:

```
Bot 'Botwarrior' advancing to next guide 'Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest (1-70)' (155 steps)
Bot guide manager loaded 15 route(s), 12072 quest starter(s), 107 guide chain link(s)
```

`RestartCount = 0`. The chain is real data: `Human Starter`'s `next` is
`Elwynn Forest (1-70)`, exactly what the client suggests.

### Quest-step diagnostics, item and exploration objectives (2026-09-24, patches 0027-0031)

The prioritised roadmap's P0 ("unblock questing") is patches 0027-0031. Everything
below was found by the instrumentation itself; the section exists because three
*different* root causes were hiding behind one symptom ("bots sit at Elwynn step ~30
and nothing happens").

**Patch 0027 — every skipped quest step names itself.** The four `DoAccept` exits that
were still silent now report, and the fourth (`!CanTakeQuest`) prints a full gate
breakdown built from `Player::CanTakeQuest`'s checks — level (against
`GetQuestMinLevel`, i.e. the client's `ContentTuning`), race mask, class mask, skill,
min/max reputation, prerequisite quest (with the state of that quest), breadcrumb
target, `CONDITION_SOURCE_TYPE_QUEST_AVAILABLE` conditions, the `disables` table and
the expansion gate — plus the same treatment for `DoTurnIn`, `DoHint`, `DoKill`, a
`goto` with no resolvable coordinate, a `talk` step that only records its NPC, and any
action with no handler. A rejected accept also runs the core's own failure path
(`CanTakeQuest(quest, true)`), so `Logger.misc` can name the exact core reason.

Live result: the "silent skips" the previous handoff suspected are **not** a blocker.
The overwhelming majority are correct skips of the compiler-flattened **class/race
variants** of a guide step group (`class mask 128 excludes this class` — the human
mage's variant of a warrior step) and of already-rewarded content
(`quest is already in the log, nothing to accept (rewarded)`). The real blocker was a
different thing entirely: an unfinished quest chain the route kept re-entering.

**Patch 0027 — item objectives are hunted, not skipped.** A `collect` step carries no
creature id (8,077/8,077 of them in the imported guides), so an *item* objective
("8x Large Candle", "10x Gold Dust") could never be progressed: the step advanced and
its turn-in looped forever. `BotQuestMgr` now resolves the drop source from the world
DB — `creature_loot_template` → `creature_template_difficulty.LootID` (that is where a
creature's loot id lives on this branch; `creature_template` has no `lootid`), with one
level of `reference_loot_template` — and kills + loots it exactly like a `kill` step.
Corpse looting moved out of `DoKill` into a shared `LootKilledTarget` that runs once
per action tick for *every* step, because a `collect` step can land the killing blow
too. Coverage: **8,401 of the imported guide steps (3,953 quests)** have an ITEM
objective. Verified live: `Bot 'Botwarrior' attacking 'Kobold Miner' (entry 40) for
item 773 of quest 47`.

**Patch 0029 — a distant objective creature is walked to, not chased.** The first item
hunt stalled: five bots stood still 150 yd from the nearest Kobold Miner, losing
health, with every rotation cast failing (`failed with result 118`/`13`) on an
out-of-range target. The log held the cause — **25 rejected player moves**:

```
MoveSplineInitArgs::Validate: expression '_checkPathLengths()' failed for Player-1-0000000C
```

`MoveChase` calculates a path whose length does not match the straight line, the spline
is dropped, `ChaseMovementGenerator` never retries, and `EngageObjectiveCreature`'s
"already chasing" guard then keeps the bot there forever. Beyond 30 yd the bot now uses
a **point move** — the mechanism every guide step already travels hundreds of yards
with — and only attacks and faces the target inside that range. The hunt also looks for
its drop source *before* walking to the guide's hint coordinate: once the approach is
under way the bot is moving away from that point, so insisting on it made the two
movements fight each other every tick.

**Patch 0031 — AREATRIGGER ("explore") objectives are credited at the guide's point.**
Quest 62 *The Fargodeep Mine* is "Scout through the Fargodeep Mine (1)" (wowhead), it
carries `QUEST_FLAGS_COMPLETION_AREA_TRIGGER` (`Flags = 12`), it has no `ScriptName`,
and its objective is `QUEST_OBJECTIVE_AREATRIGGER` (type 10, `ObjectID = -1`). In
TrinityCore that objective is credited **only** when the client announces entering the
trigger the quest is bound to (`WorldSession::HandleAreaTriggerOpcode`); there is no
server-side auto-credit and the objective has no usable id of its own. A socket-less
bot never sends that packet, so the objective stayed at 0 and the turn-in looped —
which is what wedged the whole Goldshire chain (47/60/62) behind it.

Patch 0028 first tried the faithful route (walk to the bound trigger and send the
packet), and the live run rejected it: three bots walked 600 yd to trigger 88, ended at
`(-9830.3, 123.3, 4.6)` — under the world, inside the mine — and died. The
`areatrigger_involvedrelation` rows for quest 62 (triggers 88 and 197) sit at
`(x, 0, 0)`; the mine's tunnel (38 `Kobold Tunneler` spawns, z 3-54) runs from
(-9907…-9733, y 82…238), so the sphere is in solid rock. **The relation data is stale,
this is not missing core functionality** — so the bot now walks the guide's *own*
exploration point (on the surface, where Zygor says to scout) and credits the objective
with the core's own sequence, the same one the handler performs after a client
announcement: `Player::SetQuestObjectiveData(objective, 1)` +
`SendQuestUpdateAddCreditSimple(objective)`, then `AreaExploredOrEventHappens` for a
`QUEST_FLAGS_COMPLETION_AREA_TRIGGER` quest, then `CompleteQuest` when
`CanCompleteQuest` allows — exactly the sequence `HandleAreaTriggerOpcode` performs
after the client announces its presence. The explored flag is the part that matters:
`CanCompleteQuest` refuses such a quest while `QuestStatusData::Explored` is false, so
crediting the objective alone left quest 62 INCOMPLETE with its turn-in looping. The
handling is driven by "is this an incomplete exploration quest" (AREATRIGGER objective
or the completion-area-trigger flag), not by "is the objective uncredited", so a bot
whose objective an earlier run already credited still gets its quest finished; every
call on that path is idempotent.

The faithful path stays **first** and is picked up automatically if the data is ever
fixed: a trigger the bot already stands inside is announced, and one within 40 yd of the
guide's point is walked to and announced; only the "600 yd away, under the world" rows
are refused.

**Patch 0030 — the hunt keeps its target** instead of re-scanning the grids within
250 yd four times a second (a kill step already cached its target in
`State::AttackTarget`; the hunt does now too).

**Patch 0032 — a rejected approach spline is retried.** When a rejected spline
(`_checkPathLengths()`) leaves the point generator installed but motionless, `MoveTo`'s
own de-duplication would skip every retry and the bot would stand still for the rest of
the step. `EngageObjectiveCreature` now re-issues the move when the distance to its
target has not shrunk, throttled to one retry every two seconds. 32 rejections were
logged in ten minutes of live play.

**Patch 0033 — the route cursor seeks past what the bot has already done.** Every
restart re-selects a bot's guide from step 0, so it walked hundreds of yards to accepts,
turn-ins, objectives and travel hints whose quests it had already finished, and only
learned that on arrival — that is what made every verification round look like a stall.
`SkipSatisfiedSteps` now advances the cursor past steps that can never do anything again
(quest rewarded or not on the log, objective already complete, `accept` already taken),
up to 64 steps per tick, logging one summary line per run. Quest-less steps — the
expensive travel hints and `talk` legs — follow the quest their guide step group names,
else the last quest the guide mentioned, else (for a step that opens the route) the first
quest-bearing step ahead, which is how the controller resolves them at runtime anyway.
Deliberately conservative: an `accept` the step may still take, a
`collect`/`kill` whose objective is unfinished, and an INCOMPLETE turn-in (which is what
rewinds to its objective) are *not* satisfied, so the cursor stops at the live frontier.

Measured before/after (one ten-minute window, five bots): 340
`quest is not in the log, nothing to turn in`, 160 `kill step's quest is not in the log`,
96 `quest is already in the log, nothing to accept (rewarded)`, 60
`objective step's quest is not active` — i.e. the majority of the route was a re-walk
that the pre-filter now skips.

Objective-type coverage of the imported guides, for the follow-up work: MONSTER 17,431
steps / 6,457 quests, ITEM 8,401 / 3,953, GAMEOBJECT 3,078 / 816, CRITERIA_TREE 1,059 /
428, AREA_TRIGGER_ENTER 684 / 213, PROGRESS_BAR 668 / 242, TALKTO 630 / 185, AREATRIGGER
65 / 47. AREA_TRIGGER_ENTER/EXIT (19/20) are credited by *area trigger entities*
(`AreaTrigger.cpp` → `UpdateQuestObjectiveProgress`), which are server-side, so those
need no client packet — untested here.

### Persisted guide cursor (2026-09-24, patch 0034)

`BotQuestMgr`'s route cursor used to live in memory only, so every worldserver
start re-selected a guide from step 0 and relied on the patch-0033 pre-filter to
walk the route back to the frontier. Patch 0034 persists the frontier itself.

**Storage.** `characters.character_bot_route` (`guid` PK, `guide_key`, `step`,
`goal`) — schema shipped by the patch
(`sql/updates/characters/master/2026_09_25_01_characters.sql`, applied by the
worldserver auto-updater like `character_bot_goal`). `BotMgr` owns the access
(`LoadBotRoute` on login, `SaveBotRoute`, `BotRouteCursor` cache) exactly as it
owns the goal; `BotQuestMgr` decides when to write.

**Writing.** `BotQuestMgr::Advance` marks the cursor dirty and
`MaybeSaveRouteCursor` (run once per controller tick) flushes it at most once
per `ROUTE_CURSOR_SAVE_MS` (2 s). A guide transition is written **immediately**
(`SaveRouteCursor` in the `next`-guide branch): the stored key and step must
never be persisted apart, or a resume would execute a step of the wrong guide.
Logout flushes unconditionally — `BotMgr::LogoutBot` calls
`BotQuestMgr::FlushRouteCursor` *before* it drops the cursor cache, so whatever
the bot was doing when it stopped is what the next login resumes. The two rewind
paths (`RewindToQuestObjectives`, `RewindToUnfinishedQuest`) mark the cursor
dirty too, since they move it backwards.

**Resuming.** `BotQuestMgr::ResumeRouteCursor` runs once, in the `!state.Started`
branch, before the normal `BotGuideMgr::SelectRoute` fallback:

* no row, or the recorded `goal` is not the bot's current goal → the normal
  selection (a goal change reselects the route from scratch);
* a guide key that is not loaded / not importable (`BotGuideMgr::GetRouteByKey`
  returning null) → the normal selection, never a guessed guide;
* `step > Steps.size()` (stale after a re-import) → step 0 of the stored guide;
* otherwise → that guide + step. `step == Steps.size()` is the legitimate
  "route finished" cursor: the route-end handling (unfinished-quest rewind,
  Zygor `next` chaining) runs right away instead of a full re-walk.

The pre-filter stays as the correctness net, so a stale-but-valid cursor
self-corrects on the first pass. `.bots list` shows the live frontier as a
column (`Human Starter@29/155`; `BotQuestMgr::GetFrontier`, which replaced the
never-called `GetRouteName`), and the resume logs
`Bot 'X' resumed guide route '...' at step N/M`. The same information is visible
directly in the DB:

```sql
SELECT c.name, r.guide_key, r.step, r.goal
  FROM characters c JOIN character_bot_route r ON r.guid = c.guid;
```

### Build / run / verify

```bash
cd /home/accoleon/wowmidnight

# verify the out-of-tree patch series still applies to the current checkout
local_sql_fixes/cpp/apply-patches.sh --check

# which branch the checkout is on, and branch/series/upstream drift
local_sql_fixes/cpp/work.sh status

# rebuild the local image with the framework (PCH change => effectively a full game build)
./build-trinitycore.sh

# recreate the servers so they pick up the new image + Bot.Enabled=1
docker compose up -d --force-recreate worldserver bnetserver

# watch the framework
docker logs -f wowmidnight-worldserver 2>&1 | grep -i bot
tail -f logs/worldserver/Server.log | grep -i bot

# DB checks
docker exec wowmidnight-db mysql -uroot -ptrinitycore -e \
  "SELECT id, username, bnet_account_id FROM auth.account;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT guid, account, name, race, class, level, online, createMode FROM characters;"

# rotation data (M4)
tools/rotation-compiler/import-rotations.sh --check

# persisted guide frontier of every bot (patch 0034)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT c.name, r.guide_key, r.step, r.goal FROM characters c
     JOIN character_bot_route r ON r.guid = c.guid;"

# autogearing data (Zygor gear advisor -> bot_gear*)
tools/gear-compiler/import-gear.sh --check
tools/gear-compiler/compile_gear.py --check --coverage
```

### Packaging: dev branch + out-of-tree C++ patch series (2026-09-24)

The framework is carried by a **patch series** that is *developed on a local
`bots` branch* and *published* into `patches/`. The shipped artifact is still the
series, because `trinitycore/` is a nested clone this repo ignores
(`.gitignore: /trinitycore/`) whose only remote is upstream — a branch there
cannot be pushed or backed up, while the series lives in *this* repo's history
and is what the Dockerfile applies.

- `trinitycore/` stays on `master` and clean; the framework is carried by the series
  `0001-Bots-server-side-player-bot-framework-initial-login-.patch` (the old `bots`
  branch commit `ef310a144b` exported with `git format-patch`), plus
  `0002-Scripts-Commands-Add-bots-login-logout-commands.patch` (the `.bots` GM commands)
  and `0003-Bots-remove-bot-sessions-through-the-world-update-lo.patch` (logout session
  cleanup), and `0004-Bots-accept-party-raid-invites-Bot.AcceptInvites.patch` (party/raid
  invites + `.bots invite`), and `0005-Bots-per-bot-game-accounts-bots-create-and-list.patch`
  (per-bot game accounts + `.bots create`/`list`), and
  `0006-Bots-per-bot-AI-loop-follow-group-leader.patch` (the `BotAI` follow-the-leader
  loop + `Bot.Follow.*`), and `0007-Bots-goal-framework-leveling-state-goal-party-raid-c.patch`
  (the `BotGoal` goal framework + `state goal` party/raid chat reply), and
  `0008-Bots-persist-bot-goals-in-the-characters-database.patch` (the
  `character_bot_goal` table, `BotMgr::LoadBotGoal`/`SetBotGoalByName`, `ParseBotGoal` and
  `.bots goal` + RBAC 1005), and
  `0010-Bots-DB-driven-Zygor-quest-routes-M2.patch` (the `BotGuideMgr` route loader +
  rewritten `BotQuestMgr` + `CHAR_SEL_BOT_GUIDE_MAP`/`CHAR_SEL_BOT_GUIDE_STEPS`), and
  `0013-Bots-class-ability-rotations-M4-Fury-first.patch` (the `BotRotationMgr` engine +
  `bot_rotation`/`bot_rotation_condition`/`bot_rotation_spec`/`character_bot_rotation`
  tables, the SBA compiler hooks, `.bots rotation` + RBAC 1006 and the `state rotation`
  chat reply), and
  `0014-Bots-pre-specialization-class-baseline-ability-rotat.patch` (the
  `BotRotationMgr::BASELINE_SPEC_BASE` baseline-spec selection below level 10 and the
  `baseline` display name), and
  `0015-Bots-use-quest-items-on-objectives-and-retry-unfinished-que.patch` (the
  `BotQuestMgr::DoUse`/`TryUseQuestItemOnObjective` quest-item use, the quest-item
  hazard-avoidance exemption, the `TURNIN_STEP_TIMEOUT_MS` rewrite and the
  `RewindToQuestObjectives`/`RewindToUnfinishedQuest` retry paths, plus the
  `BotRotationMgr` cast/channel guard and `BOT_QUEST_ITEM_RANGE`), and
  `0016-Bots-random-NameGen.db2-names-for-.bots-create.patch` (the
  `BotMgr::GenerateBotName` NameGen draw + the `.bots create random` option), and
  `0017-Bots-resolve-kill-step-quest-and-longer-objective-tim.patch` (kill/collect steps
  resolve their quest from the same `Order` group, plus a longer multi-target objective
  watchdog), and
  `0018-Bots-retry-incomplete-turn-in-after-10s.patch` (a pending turn-in rewinds after
  10 s instead of the full travel timeout), and
  `0019-Bots-make-quest-step-timeouts-configurable.patch` (`Bot.Questing.StepTimeout`,
  `KillTimeout`, `ObjectiveTimeout`, `TurnInTimeout`, `TurnInRetry`), and
  `0020-Bots-finish-multi-target-quest-item-objectives.patch`
  (`HasIncompleteQuestItemObjective`, a 250 yd quest-item search range and progress-based
  watchdog/retry resets, so 8 fires finish in one pass), and
  `0021-Bots-follow-Zygor-next-guide-chain.patch` (the `bot_guide_next` chain +
  `BotGuideMgr::GetNextRoute` + the `BotQuestMgr` route transition), and
  `0022-Bots-default-gates-for-rotation-steps-without-a-cond.patch` (the
  `BotRotationMgr::DefaultGatesPass` gates for steps that have no
  `bot_rotation_condition` row: no re-cast while the spell's own aura is up, and
  heals only below `DEFAULT_HEAL_HP_PCT`), and
  `0023-Bots-explain-why-a-quest-step-cannot-proceed-Bot.Que.patch`
  (`BotQuestMgr::DiagStep` + `Bot.Questing.Debug`: names the failing accept
  check, a kill target that is not a quest objective, the quest's objective
  total while killing, and turn-in/objective fallbacks), and
  `0024-Bots-let-a-distant-accept-travel-to-its-quest-giver.patch` (an `accept`
  gets the travel watchdog instead of `StepTimeout`, quest-NPC search range
  200 → 400 yd, and `MoveToResolved`/giver diagnostics that say what there is to
  walk to), and
  `0025-Bots-keep-the-step-diagnostic-throttle-key-stable.patch` (the diagnostic
  throttle key is now the stable reason; the changing travel distance is only a
  detail, so a travelling step logs once), and
  `0026-Bots-log-the-guide-step-cursor-Bot.Questing.Debug.patch` (logs every step
  entry — index/total, action, quest, npc, travel target — because a step that
  neither fails nor times out left no trace), and
  `0027-Bots-explain-skipped-quest-steps-and-hunt-item-objective.patch` (every
  remaining silent `DoAccept`/`DoTurnIn`/`DoHint`/`DoKill`/`DoUse` exit names itself,
  including a full `Player::CanTakeQuest` gate breakdown; a `collect` step with an
  uncollected ITEM objective resolves its drop source from
  `creature_loot_template` → `creature_template_difficulty.LootID` and hunts it, with
  corpse looting shared as `LootKilledTarget`), and
  `0028-Bots-credit-exploration-objectives-by-announcing-area-triggers.patch`
  (first cut of the AREATRIGGER handling: walk to the bound trigger and send the
  packet the client sends), and
  `0029-Bots-walk-to-a-distant-objective-creature-instead-of-chasing.patch` (beyond
  30 yd a target is approached with a point move, because `MoveChase`'s spline is
  dropped for long paths and the chase generator then never retries), and
  `0030-Bots-keep-the-hunted-drop-source-between-ticks.patch` (the hunt caches
  `State::AttackTarget` instead of re-scanning 250 yd of grids every tick), and
  `0031-Bots-credit-exploration-objectives-at-the-guide-point.patch` (replaces 0028's
  trigger walk — the bound rows are stale — with the core's own objective-credit
  sequence at the guide's exploration point, including
  `AreaExploredOrEventHappens` for a `QUEST_FLAGS_COMPLETION_AREA_TRIGGER` quest,
  keeping the announce path for a trigger at that point), and
  `0032-Bots-retry-an-approach-whose-spline-was-rejected.patch` (a rejected spline
  leaves the point generator installed but motionless, so the approach is re-issued
  when the target does not get closer), and
  `0033-Bots-seek-the-route-cursor-past-steps-the-bot-has-already-done.patch`
  (`SkipSatisfiedSteps` seeks the cursor past steps that can never do anything again,
  so a restart does not re-walk a finished route), and
  `0034-Bots-persist-the-guide-route-cursor-and-resume-it-on.patch` (the
  `character_bot_route` cursor — guide key + step + the goal it was recorded
  under — written by `BotMgr::SaveBotRoute` as the route advances (throttled, and
  immediately on a guide transition) and on logout via
  `BotQuestMgr::FlushRouteCursor`; `BotQuestMgr::ResumeRouteCursor` resumes it on
  login when the goal still matches, `BotGuideMgr::GetRouteByKey` resolves the
  stored key, and `.bots list` shows the frontier).
  Patches are applied in lexical order.
- **Development happens on a local `bots` branch** in `trinitycore/`, managed by
  `local_sql_fixes/cpp/work.sh` (`start` seeds the branch from the series with one commit
  per patch, `status`, `rebase` for upstream, `publish` to re-export `patches/`, `finish`
  to return to `master`). `publish` preserves each number's file name and ignores the
  cosmetic `From <sha>` mail line, so a publish is a no-op unless code changed and the
  `patch 00NN` numbering used throughout these notes stays valid. The branch is disposable:
  everything published is reproducible from the series alone. Full workflow in
  `local_sql_fixes/cpp/README.md`.
- `docker/Dockerfile.trinitycore` copies the patch directory into the builder stage and
  `git apply`s each `*.patch` before cmake runs, so the host tree is never modified and a
  killed build cannot dirty it. `APPLY_LOCAL_PATCHES=0` (or `--no-patches`) builds vanilla
  upstream for comparison, and the Dockerfile's own application step is skipped
  automatically when the copied tree already carries the framework (the applied working
  tree, or the `bots` branch): `./build-trinitycore.sh --print-plan` reports which mode a
  build takes. The resulting `worldserver --version` is `<upstream-sha>+ ... (master
  branch)` from the series (the `+` marks the dirty tree) or `<branch-sha> ... (bots
  branch)` from the branch.
- `./build-trinitycore.sh` preflights the series (`apply-patches.sh --check`) before the
  long compile; `update-trinitycore.sh` does the same against `origin/master` **before**
  fast-forwarding, so an upstream conflict aborts with a rebase hint and leaves the current
  build intact. `update-trinitycore.sh` also reports how far the local `bots` branch is
  behind (`--rebase-bots` rebases it).
- For hands-on work: `apply-patches.sh --apply` puts the series in `trinitycore/` for
  editing, `--revert` removes it, `--check` verifies in a throwaway `git worktree`.
  `--apply` refuses when the framework sources are already present (committed branch or
  applied series) and `--revert` refuses to reverse-apply a committed branch, so the two
  workflows cannot silently double up. Adding a patch, rebasing a conflict and
  regenerating the series are documented in
  `local_sql_fixes/cpp/README.md`.

### Roadmap / next steps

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
5. Persist bot accounts/characters metadata and support pools of bots (mirroring
   `RandomPlayerbotMgr`), plus relogin-on-disconnect.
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

### Notes / risks

- **PCH blast radius:** `WorldSession.h` is in the game PCH (`gamePCH.h`), so changing it
  forces a near-full rebuild of `game` + scripts. That is expected for this milestone but
  makes each core-header tweak expensive.
- **Packet noise is suppressed, not absent:** bot sessions never receive packets. Code that
  depends on a client acknowledgement (e.g. the `SMSG_CONNECT_TO`/`CMSG_RESUME_COMMS`
  handshake) is bypassed entirely; the login path used is the post-handshake
  `HandlePlayerLogin`.
- **Account name assumption:** ~~bots created with `withGameAccount=true` use game-account
  index 1 named `<bnetId>#1`~~ **Resolved (2026-09-23, patch 0005):** every bot now gets
  its own game account (`<bnetId>#1`, `#2`, …) under the shared `Bot.Test.Email`
  Battle.net account, so multiple bots can be online at once. `EnsureBotGameAccount`
  reuses the character's existing account (or an empty one) and creates a new account only
  when needed; `LoginBot`/`EnsureCharacter` resolve the real account name instead of
  assuming `#1`.
- **Bot persistence:** bot characters are ordinary saved characters, so they survive
  restarts; only the in-memory sessions are recreated on each `Bot.Enabled` startup.

---

## Repository layout

```
wowmidnight/
├── docker-compose.yml           # db + worldserver + bnetserver (image: trinitycore/trinitycore:local)
├── docker/
│   └── Dockerfile.trinitycore   # builds the server image from ./trinitycore (CircleCI-equivalent)
├── .dockerignore               # keeps the build context to ./trinitycore
├── build-trinitycore.sh         # compile ./trinitycore into the local Docker image
├── PROGRESS.md                  # this file
├── configs/                     # bnetserver.conf, worldserver.conf
├── data/                        # extracted dbc, maps, vmaps, cameras, gt, mmaps
├── initdb/01-create-databases.sh# mysql first-boot init (DBs + trinity user)
├── mysql/                       # MySQL data directory (persistent)
├── tdb/                         # TDB_full_{world,hotfixes}_1210.26091_*.sql
├── local_sql_fixes/             # local DB fixes (world/characters) + cpp/ (patch series + work.sh branch workflow)
├── tools/                       # guide-compiler + rotation-compiler + gear-compiler (local data import)
├── docs/                        # designs (bot-questing-strategy, bot-autogearing)
│   └── reference/               # vendored upstream reference material (gm-commands.md)
├── client/                      # btrfs reflink (CoW) copy of the 12.x client
├── logs/                        # extraction logs + worldserver/, bnetserver/ appender logs
├── extract-client-data.sh       # 4-stage extraction pipeline
├── update-client.sh             # reflink ./client to the live (patched) game client
├── update-trinitycore.sh        # pull master source + rebuild local Docker image (self-update)
├── update-tdb.sh                # fetch latest TDB release + repoint compose
└── trinitycore/                 # TrinityCore master git clone
```

---

## What was done

### 1. Source + image
- `git clone --branch master --single-branch https://github.com/TrinityCore/TrinityCore.git trinitycore`
  - Original HEAD: `9fe7fe44df9943d3ea72f1e3f0cd877b16a10dae` (client 69814)
  - **2026-09-20** fast-forwarded to `1f70838eff72` (8 commits, incl. *"Core: Updated
    allowed build to 12.1.0.69875"*); image `trinitycore/trinitycore:master` rebuilt to
    the same commit, so binaries/SQL are in sync.
- **Note:** the wiki Docker page documents the **3.3.5** image (`authserver`, mysql:5.7).
  Master differs: `bnetserver` + 4 DBs (`auth`, `characters`, `world`, `hotfixes`),
  MySQL 8.0, and TDB base populated by the worldserver auto-updater.

### 1b. Local image build (no Docker Hub) — 2026-09-23
The stack previously ran the published `trinitycore/trinitycore:master` image. It now
builds the server image locally from `trinitycore/`:

- `docker/Dockerfile.trinitycore` is a two-stage build that reproduces what CircleCI's
  `pch` job does (`.circleci/config.yml`) and the packaging done by
  `contrib/Docker/Dockerfile`:
  - **builder stage:** `trinitycore/circle-ci:debian-13-builder`, then the exact cmake
    configuration from CI (`Release`, clean `-DWITH_WARNINGS*`, `-DUSE_COREPCH=1`,
    `-DUSE_SCRIPTPCH=1`, `-DTOOLS=1`, `-DSCRIPTS=static`, `-DSERVERS=1`, `-DNOJEM=0`,
    `-DCMAKE_INSTALL_PREFIX=bin/check_install`, `-DCMAKE_INSTALL_RPATH=$ORIGIN/../lib`),
    followed by `make -k -j$(nproc)` and `make install`. A persistent BuildKit
    `ccache` cache mount makes rebuilds fast.
  - **runtime stage:** `trinitycore/circle-ci:debian-13-runner`, copying
    `bin/check_install/{bin,lib}`, the `sql/` tree and `contrib/Docker/README.md` into
    the same locations as the upstream image (`/usr/local/bin`, `/usr/local/lib`,
    `/home/circleci/project/sql`).
- `./build-trinitycore.sh` drives it: verifies the source, builds with BuildKit, tags
  `trinitycore/trinitycore:local` **and** `trinitycore/trinitycore:<short-commit>`, then
  prints the baked-in `worldserver --version` revision.
- `docker-compose.yml` uses `image: trinitycore/trinitycore:local` for both servers and
  adds a matching `build:` stanza, so `docker compose build` / `up --build` builds from
  source if the image is absent.
- `.dockerignore` keeps the build context to `./trinitycore` (the client, DB, extracted
  data and logs are excluded). `.git` is *kept* so `cmake/genrev.cmake` stamps the real
  commit hash (the Dockerfile runs `git update-index --refresh` first so a fresh COPY is
  not misreported as a dirty tree).
- `extract-client-data.sh` and `update-trinitycore.sh` were repointed at the local image;
  `extract-client-data.sh` aborts with a hint to run `./build-trinitycore.sh` if it is
  missing.
- Result: image `trinitycore/trinitycore:local`, ~6.1 GB, `worldserver --version` =
  `TrinityCore rev. 6155a12ae8f4 ... (master branch) (Release, Static)`. Because the
  local source is ahead of the last Docker Hub build, the auto-updater applied
  `2026_09_23_00_auth.sql` and `2026_09_23_00_world.sql` on first start.

### 2. Databases (TDB 1210.26091)
- DB server: **MySQL 8.0** (`mysql:8.0`) rather than MariaDB, to match the client library
  in the TrinityCore image (`libmysqlclient24`).
- `initdb/01-create-databases.sh` creates the 4 schemas + `trinity@'%'` user and grants.
- Base schemas and content are **not** imported by hand. The worldserver's auto-updater
  (`Updates.EnableDatabases = 15`, `Updates.AutoSetup = 1`) populated everything:
  - `auth` ← `sql/base/auth_database.sql` (+ updates)
  - `characters` ← `sql/base/characters_database.sql` (+ updates)
  - `world` ← `TDB_full_world_1210.26091_2026_09_09.sql` (+ 11 updates)
  - `hotfixes` ← `TDB_full_hotfixes_1210.26091_2026_09_09.sql` (+ updates)
- TDB downloaded from GitHub release `TDB1210.26091` and extracted into `tdb/`.
- `SourceDirectory` in `worldserver.conf` set to `/home/circleci/project` so the updater
  finds the image's bundled `sql/` (the default build-time path no longer exists).

### 3. Client data extraction
The retail client lives in a Steam Proton prefix:
`.../compatdata/3138993175/pfx/drive_c/Program Files (x86)/World of Warcraft`
(client **12.1.0.69875** as of 2026-09-20, previously 69814; `Data/` ≈ 125 GB).
The extraction client is a writable btrfs reflink copy at `./client`, refreshed with
`./update-client.sh` (see *Client patch updates* below).

`extract-client-data.sh` runs the image's tools:
1. `mapextractor -i /wowclient -o /trinity/data -e 15` → `dbc/`, `maps/`, `cameras/`, `gt/`
2. `vmap4extractor -d /wowclient -p wow` → `Buildings/`
3. `vmap4assembler /trinity/data/Buildings /trinity/data/vmaps`
4. `mmaps_generator --input /trinity/data --output /trinity/data --threads $(nproc)`

### 4. Stack
`docker compose up -d` starts `db` → `worldserver` → `bnetserver`. Configs are bind-mounted
at `/configs`, extracted data at `/trinity/data`. `worldserver.conf`:
- `DataDir = "/trinity/data"`
- DB host = `db` (compose network)
- `mmap.enablePathFinding = 1` (pathfinding active)
- `Console.Enable = 1` with `stdin_open`/`tty` for the in-game command console

Test account: `bnetaccount create test@test test` then `account set gmlevel 1#1 3 -1`.

### 5. Logging & performance tuning (2026-09-18)
- **Log noise:** `Logger.sql.sql` no longer duplicates TDB content-validation errors to
  stdout (`Logger.sql.sql=5,DBErrors`). `docker logs` dropped from ~356k lines / 37 MB to
  ~0.9k lines. Appenders write to `/logs` (`logs/worldserver`, `logs/bnetserver` on the
  host) with `DBErrors.log` capped at 10 MB (auto-rotates). All services have
  `json-file` log caps (`max-size: 10m`, `max-file: 3`).
- **Performance:** `MapUpdate.Threads = 4`, DB worker threads 2/4/4/2, and MySQL tuned
  (`innodb-buffer-pool-size=4G`, `innodb-flush-log-at-trx-commit=2`,
  `innodb-log-file-size=1G`, `max-connections=300`, `skip-name-resolve`,
  `performance-schema=OFF`).
- **Playability:** `MinPetitionSigns = 0` (instant guild creation).

### 6. Client build 69875 + CoW refresh (2026-09-20)
The Steam/Proton client under `compatdata/3138993175` was patched `12.1.0.69814` →
`12.1.0.69875`. `./update-client.sh` was added to re-point the extraction client without
duplicating the 125 GB store:
- Reflinks `Data/` wholesale (`cp -a --reflink=always`), replaces `.build.info`, reflinks
  `_retail_/Wow.exe` (75,754,192 bytes), its required `_retail_/wow_loader.dll` and the
  root launcher/db files.
- Verified: `btrfs filesystem du -s client/Data` → **Exclusive 0.00 B / Set shared
  123.93 GiB**, and `filefrag` reports the data extents `shared`. Refresh takes < 1 s.
- Smoke-tested with `mapextractor -e 4` against the new copy: *"Detected client build:
  69875"*, 27 cameras extracted.
- Server side: `./update-trinitycore.sh` advanced source+image to `1f70838eff72`, then
  `docker compose up -d` auto-applied `2026_09_19_00_auth.sql` (adds build `69875` to
  `build_info`/`build_auth_key`, sets `realmlist.gamebuild = 69875`) plus the five
  `2026_09_20_*` world updates. Confirmed in DB: `realmlist.gamebuild = 69875`.
- `./extract-client-data.sh` was restarted against the 69875 copy to regenerate
  `dbc/maps/vmaps` and the mmaps (worldserver stopped during regeneration to avoid
  reading mmaps mid-write). The script now `rm -rf`s `data/Buildings`, `data/vmaps` and
  `data/mmaps` before the corresponding stage, so re-extraction over an existing `data/`
  no longer trips the extractors' *"output directory seems to be polluted"* guard.

---

## Issues encountered & resolutions

### 1. CASC storage failed to open on a read-only bind mount (major)
**Symptom:** `mapextractor` printed
`Error opening casc storage '/wowclient/Data': FILE_NOT_FOUND` / `No locales detected`,
even though the client was complete and readable.

**Diagnosis:** ran the extractor under `strace` inside a throwaway container. The real
failure was:
```
openat(AT_FDCWD, "/wowclient/.build.info", O_RDWR) = -1 EROFS (Read-only file system)
```
CascLib opens `.build.info` with `O_RDWR` while probing for the build file. On a
`:ro` bind mount even opening an existing file for read-write returns `EROFS`, so CascLib
never finds the build file and reports `FILE_NOT_FOUND`.

**Fix:** use a **writable btrfs reflink (CoW) copy** of the client instead of a read-only
mount. `cp -a --reflink=auto <client>/.build.info <client>/Data client/` finished in
~0.24 s for 125 GB because the blocks are shared; `df` confirms no real space consumed.
The original Proton client is left untouched.

### 2. Official Docker wiki is only for 3.3.5
The published compose example uses `authserver`, `mysql:5.7` and mounts configs to
`/home/circleci/project/bin/check_install/etc`, none of which apply to master. Adapted to
`bnetserver`, MySQL 8.0, config at `/configs` passed via `-c`, data at `/trinity/data`.

### 3. Auto-updater prompt
`DBUpdater::Create` asks on stdin before creating a database. Because the init script
pre-creates the four schemas, the prompt is never reached; population runs non-interactively.

### 4. Client 12.1.0.69875 hung at startup via Burralis launcher (stale `wow_loader.dll`) (2026-09-20)
**Symptom:** the Burralis launcher (`Burralis Game Launcher.exe`, a non-Steam shortcut run
through Proton, prefix `compatdata/3631701727`) printed `Starting WoW client...` /
`Refreshing client data...` and then hung at `Waiting for game process...` (and, from the
UI, `Waiting for client initialization...`). `Wow.exe` was running but wrote no
`Logs/*.log`, opened no `Data/` files and made no network connections.

**Root cause:** `Wow.exe` statically imports `Wow_loader.dll` — the two are a matched
pair from the same client build. The 2026-09-20 `update-client.sh` refresh reflinked the
new `Wow.exe` (build 69875) but not `wow_loader.dll`, leaving the Sep 12 (69814-era)
loader in `./client/_retail_/`. The mismatched pair makes the client hang before it even
initialises logging, so the launcher's loader/injection handshake never completes.

**Fix:** reflink the live prefix's matching `wow_loader.dll`
(`compatdata/3138993175/.../World of Warcraft/_retail_/wow_loader.dll`, 41,009,360 bytes)
into `./client/_retail_/`, and teach `update-client.sh` to always reflink it alongside
`Wow.exe`. After the fix the launcher reached `[Version URL 1] Patching...` …
`Done :) You can login now.` and the client wrote fresh `Logs/` and loaded.

### 5. Remapped Midnight ports + Enter-World hang on `SMSG_CONNECT_TO` (2026-09-21)
**Context:** The Midnight stack had to run at the same time as a separate AzerothCore
WotLK stack (`/home/accoleon/WoWWrath/azerothcore-wotlk`) that already owned host ports
`3306`, `8081` and `8085`. Midnight's ports were remapped on the **host side** of
`docker-compose.yml` to `3307`/`8181`/`8185`, and `auth.realmlist.port` was set to `8185`.

**Symptom:** login and character-select worked, but clicking **Enter World** hung at ~70%
loading and the character never entered the world. `account.online` stayed `1` with no
`characters.online` row and no player in `account onlinelist`; the worldserver stayed idle
(~0.4% CPU) and logged nothing after the character-list opcodes.

**Root cause:** On Enter World, `WorldSession::SendConnectToInstance`
(`src/server/game/Handlers/CharacterHandler.cpp`) sends the client a `SMSG_CONNECT_TO`
telling it to reconnect to **`auth.realmlist.address` + `WorldServerPort`**. The client
obeyed and connected to `192.168.1.120:8085` — which after the remap was the *AzerothCore*
worldserver, not TrinityCore — so it hung waiting for a world session that never came. The
character-list connection had already used the realmlist port (8185), which is why only the
post-char-select step failed. The earlier `LoginREST` remap was the same class of bug: the
port the server **advertises/redirects to** must equal the port **published on the host**.

**Fix:** make each advertised port equal its published host port:
- `configs/worldserver.conf`: `WorldServerPort = 8185` (was `8085`) + compose `8185:8185`
- `configs/bnetserver.conf`: `LoginREST.Port = 8181` (was `8081`) + compose `8181:8181`
- `auth.realmlist.port = 8185` (was `8085`); container-internal `3306` stays via compose DNS `db:3306`

Verified: Midnight client enters world; AzerothCore client unaffected.

---

## Remaining work / next steps

All primary goals are complete, including the 2026-09-20 client 12.1.0.69875 refresh and
data re-extraction. Remaining items are polish/hardening:

1. ~~Known minor gap — dev-flagged maps have no mmaps.~~ **Resolved / misdiagnosed
   (2026-09-18).** Every `.mmap` in this build is a 40-byte `MmapNavMeshHeader`
   (`sizeof == 40`); that is the *normal* header size and is **not** an indicator of a
   tile-less map — the actual tiles are the separate `MMMM_XX_YY.mmtile` files.
   Re-verified against the live data:
   - Map **2175** has `2175.mmap` (`maxTiles=1202`) + **329** valid `.mmtile` files.
   - Map **609** has `0609.mmap` (`maxTiles=53`) + **42** valid `.mmtile` files.
   - All **27,856** `.mmtile` files pass a header (magic `PAMM`, v16, dt v7) and
     declared-size-vs-file-size check — zero corrupt tiles.
   - Cross-checking every creature/gameobject spawn position against the mmap tile
     index shows **100% coverage** of occupied tiles on 2175 and 609 (and on every
     map that has its own extracted terrain).
   - The maps that *do* lack mmaps (e.g. 749, 747, 623, 2524, 594, 622, 2261, 584,
     2671, 1353, 1354, 1371 …) have **empty `.tilelist` files** (or no `maps/*.map`
     at all): the extractor produced no terrain, so there is nothing for
     `mmaps_generator` to build. `--skipJunkMaps 0` would not change this, and these
     are phased/child/battleground maps handled via the parent-terrain path.
   - Regenerating the named maps (`mmaps_generator 2175 …`, `… 609 …`) added no new
     tiles, confirming the originals were already complete. Their `.mmap` headers were
     rewritten with identical, valid params.

   Net result: **the mmaps were already complete; the previous note was incorrect.**
   The `Could not load MMAP` debug lines that may appear for individual empty ocean
   tiles are expected TrinityCore behaviour and are not actionable.
2. **Client setup:** done via the Burralis launcher. bnetserver advertises
   `192.168.1.120`; the realmlist row is also `192.168.1.120`. Change both to the
   public/LAN IP if the client runs on another machine.
3. Optional hardening: replace the default `trinity`/`trinity` DB password and the
   bnetserver self-signed cert (`/usr/local/bin/bnetserver.{cert,key}.pem` in the image).

---

## Useful commands

```bash
cd /home/accoleon/wowmidnight

# status / logs
docker compose ps
docker logs -f wowmidnight-worldserver            # console/startup (SQL validation noise removed)
tail -f logs/worldserver/Server.log              # info log
tail -f logs/worldserver/DBErrors.log            # DB content warnings (capped 10 MB)
tail -f logs/bnetserver/Bnet.log
tail -f logs/extraction.log

# restart a service
docker compose restart worldserver

# worldserver console (container has tty enabled; pipe needs a pty)
printf 'help\n' | timeout 10 script -qec "docker attach wowmidnight-worldserver" /dev/null

# DB shell
docker exec -it wowmidnight-db mysql -uroot -ptrinitycore auth

# full down / up
docker compose down
docker compose up -d
```

---

### GM / console command reference

- Upstream list: <https://trinitycore.info/how-to/gm-commands> ·
  source: <https://github.com/TrinityCore/tc-wiki/blob/main/how-to/gm-commands.md>
- **Local copy:** [`docs/reference/gm-commands.md`](docs/reference/gm-commands.md)
  (fetched 2026-09-24 from `TrinityCore/tc-wiki` @ `9bc42dab`; the file carries the
  provenance header and an unmodified table below it).

Why it matters here: verification on this stack is done **without a game client**, so
every check that a console-capable command can perform is cheaper than logging the
Burralis client in. The wiki list does not say who may call a command — the
`Console::Yes`/`Console::No` flag in `trinitycore/src/server/scripts/Commands/*.cpp`
(plus the caller's RBAC permission) does. Console-capable commands run from this host
with:

```bash
printf 'server info\n' | timeout 5 script -qec "docker attach wowmidnight-worldserver" /dev/null
```

`script -qec` supplies the pty the TrinityCore console needs; without it the attach
consumes stdin and the command is never read (and the per-command `timeout` matters:
the attach does not detach on EOF, it just blocks). Commands that need a *selected*
target/player or a live client session (`.gm on`, `.tele` on self, target-based
`.character` subcommands) cannot be driven this way; `.character <name> ...` forms that
name their target can. This stack's `.bots login|logout|create|list|goal|rotation` are
console-capable, `.bots invite` is not (needs an invoking player in a group). For
anything the console cannot express on a **bot**, use the bot's synthetic-packet path
(`BotMgr`/`BotQuestMgr` already drive quest accept/turn-in and loot that way) — bots
never receive packets, so a GM command cannot act *as* a bot.

## Self-updating

Helper scripts cover the independent update streams. All are idempotent and safe to
re-run; none of them touch `data/`. `./build-trinitycore.sh` compiles the server image,
`./update-trinitycore.sh` orchestrates source-update + rebuild, `./update-tdb.sh` handles
TDB content releases, and `./update-client.sh` covers the game client itself.

### 1. TrinityCore code + image — `./update-trinitycore.sh`

```bash
./update-trinitycore.sh              # git pull source + rebuild local image, report only
./update-trinitycore.sh --restart    # ...then `docker compose up -d`
./update-trinitycore.sh --skip-build # only fetch source, don't rebuild
```

It delegates compilation to `./build-trinitycore.sh`, which uses
`docker/Dockerfile.trinitycore` (the CircleCI-equivalent two-stage build). See
*What was done → 1b* for the build details.

What `update-trinitycore.sh` does:
1. `git fetch` + fast-forward `trinitycore/` to `origin/master` (aborts on local changes).
2. Runs `./build-trinitycore.sh --tag trinitycore/trinitycore:local` to compile the
   updated tree into a fresh image (BuildKit + ccache make rebuilds fast).
3. Prints the source HEAD and the image's baked-in commit (`worldserver --version`);
   with a local build these match by construction (no more Docker Hub lag).
4. Reads the TDB filenames expected by the image out of the worldserver binary and
   checks they exist under `tdb/`.
5. With `--restart`, recreates the two server containers
   (`docker compose up -d --force-recreate worldserver bnetserver`) so they pick up the
   new image and the worldserver auto-updater applies the new `sql/updates/*` queries
   (auth/characters/world/hotfixes). The force-recreate matters because Compose only
   tracks the image *tag*, not its digest, so a plain `up` would leave the old container
   running after a rebuild.

### 1b. Compile the server image — `./build-trinitycore.sh`

```bash
./build-trinitycore.sh                       # Release, all cores, ccache on
./build-trinitycore.sh -j 16                # limit parallel jobs
./build-trinitycore.sh --build-type Debug   # debug build
./build-trinitycore.sh --no-cache            # ignore Docker layer cache
./build-trinitycore.sh --tag my/tc:test     # custom tag
```

Builds `docker/Dockerfile.trinitycore` against the current `trinitycore/` working tree
and tags both `trinitycore/trinitycore:local` and `trinitycore/trinitycore:<short-commit>`.
Because `docker-compose.yml` also declares a `build:` stanza, `docker compose build` and
`docker compose up --build` are equivalent ways to (re)build the image.

### 2. TDB content release — `./update-tdb.sh`

```bash
./update-tdb.sh              # download latest matching TDB, extract, update compose
./update-tdb.sh --reset-db   # ...then wipe ./mysql and auto-populate (DESTRUCTIVE)
```

What it does:
1. Reads the expected `TDB_full_world_*.sql` / `TDB_full_hotfixes_*.sql` names from the
   image binary and derives the branch prefix (currently `1210` = 12.1.x Midnight).
2. Queries the GitHub releases API for the newest `TDB<prefix>.*` tag and downloads its
   `.7z` into `tdb/` (skipped if already present).
3. Extracts with `7z` and edits the two bind mounts in `docker-compose.yml` to the new
   filenames (backup written to `docker-compose.yml.bak`).
4. `--reset-db` prompts for confirmation, stops the stack, moves `mysql/` to
   `mysql.bak.<timestamp>`, and starts it again so the empty DBs are auto-populated
   from the new baseline.

**Important:** the full TDB is only imported when a database is *empty*. A running
server receives new content through the image's incremental `sql/updates` (step 1), so you
normally only use `update-tdb.sh` when standing up a fresh world or deliberately resetting.

### Client patch updates

A retail client patch changes `dbc/maps/vmaps`; regenerate them (and the mmaps) afterwards.
The client lives in a Steam Proton prefix (app id `3138993175`,
`"World of Warcraft: Battle.net"`); the extractors read `./client`, a **writable** btrfs
reflink copy of it (required because CascLib opens `.build.info` `O_RDWR` and the tools
must not touch the live game install).

```bash
./update-client.sh --check          # show live vs ./client build, change nothing
./update-client.sh --test           # reflink Data/ + Wow.exe, then smoke-test CASC
./extract-client-data.sh            # re-extract dbc/maps/vmaps + regenerate mmaps
```

`update-client.sh` reflinks (`cp -a --reflink=always`) the whole `Data/` store from the
prefix into `./client/Data`, plus `.build.info`, `_retail_/Wow.exe`, its required
`_retail_/wow_loader.dll` (they must match; see *Issues* #4) and the root launcher/db
files. Because it is copy-on-write, all unchanged 125 GB stays physically
shared with the live client — only metadata and changed blocks are new. Local launcher
customisations under `_retail_/` (e.g. `Burralis Game Launcher.exe`, `login.txt`) are
left untouched. The script prints `btrfs filesystem du` and a `filefrag` sample so the
shared-extent behaviour is visible.

---

## Local SQL fixes (`local_sql_fixes/`)

Content gaps in TDB that are not covered by TrinityCore's `sql/updates` (e.g. missing
quest-giver relations) are patched with local SQL files. These are applied
automatically by the worldserver's built-in DB updater — no manual import.

### Mechanism

The updater reads `updates_include` from each database, which already contains:

```
$/sql/custom/world        RELEASED
$/sql/custom/characters   RELEASED
```

`$` expands to `SourceDirectory` (`/home/circleci/project`), so the updater scans
`/home/circleci/project/sql/custom/{world,characters}`. `docker-compose.yml` bind-mounts
the repo's matching subdirectories onto those paths:

```yaml
- ./local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro
- ./local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro
```

On every worldserver start the updater scans each directory recursively, compares each
file name + content hash against the matching `updates` table, and applies new/changed
files. Because the hash is checked, **editing a file re-applies it** on the next restart.
All local fixes are written to be idempotent.

### Adding a fix

1. Drop `YYYY_MM_DD_NN_world.sql` (or `..._characters.sql`) in the matching
   `local_sql_fixes/<db>/` directory (idempotent SQL: `DELETE`+`INSERT`,
   `ON DUPLICATE KEY UPDATE`, or `INSERT ... WHERE NOT EXISTS`).
2. Apply it:

   ```bash
   docker compose up -d          # recreates worldserver if a mount changed
   docker logs wowmidnight-worldserver 2>&1 | grep -i "Applying update"
   ```

3. To force re-application, edit the file, or delete its row from
   `world.updates`/`characters.updates` and restart.

Full details in `local_sql_fixes/README.md`.

### Current fixes

| File | Purpose |
|---|---|
| `2026_09_18_00_world_a_paladins_service.sql` | Restores Exile's Reach quest **A Paladin's Service** (58923), which TDB shipped without any NPC wiring: Private Cole (156801) quest-giver relation, Yorah (162998) turn-in relation, `UNIT_NPC_FLAG_QUESTGIVER` on both, paladin class restriction, and a spawn for Yorah (she had none). Verified working in game. |
| `2026_09_18_01_world_who_lurks_in_the_pit.sql` | Restores Exile's Reach quest **Who Lurks in the Pit** (55639): Alaria (156803) quest-giver relation, Lady Jaina Proudmoore (156807)/Captain Garrick (245394) turn-in relations + quest-giver flags, prerequisite Westward Bound (55965) via `quest_template_addon`, and marks the unimplemented scripted "Ride Ralia" objective (393740) optional so the quest can complete. Alaria now offers the quest in game (verified). |
| `2026_09_18_02_world_pit_ambience_scene.sql` | Disables the broken Exile's Reach pit area aura (spell `312605`, "Ambience (DNT)", effect *Apply Aura: Play Scene (2380)*). TrinityCore replays the scene on every login and has no script to finish it, leaving characters stuck in a non-interactive scene. Removes the `spell_area` row for area 10527. Verified: Amelia can move normally on login. |
| `2026_09_18_00_characters_pit_ambience_scene.sql` | Companion fix: removes the already-applied `312605` play-scene aura from `character_aura` so offline characters are not stuck on their next login. Verified working in game. |
| `2026_09_21_00_world_ring_of_valor_removed.sql` | Removes stale **The Ring of Valor** data from TDB that the 12.x client no longer ships: `battleground_template` ID 11 and `battleground_scripts` map 618 (`arena_ring_of_valor`). Silences the startup errors *"Battleground ID 11 could not be found in BattlemasterList.dbc"* and *"LoadBattlegroundScriptTemplate: bad mapid 618"*. (The C++ `RegisterBattlegroundMapScript(..., 618)` still logs *"Invalid BattlegroundMapScript for 618"* — that one is upstream and not DB-fixable.) |
| `2026_09_18_04_world_pit_scene_trigger_revert.sql` | Reverts the temporary `SmartQuest` trigger for 55639 after investigation. **Scene 2380 is the client scene package "NPE 9 - Hrun's Tomb Escape - (STM)"**, an escape sequence whose client script blocks on `WaitForTrigger("...")` / calls `scene:TriggerServerEvent("Teleport")`. TrinityCore only implements `SMSG_PLAY_SCENE`/`SMSG_CANCEL_SCENE` (no server→client scene trigger), so that scene can never finish — it is what produced the original stuck cinematic. Clears `quest_template_addon.ScriptName` and the `smart_scripts` row. |
| `2026_09_25_00_characters_bot_rotation.sql` | Schema + hand-authored data for the M4 class ability rotation: `bot_rotation` (compiled SBA spell priority list), `bot_rotation_condition` (hand-authored gates, Fury first), `bot_rotation_spec` (class default per class: warrior → Fury 72, mage → Frost 64, ...) and `character_bot_rotation` (per-bot override). The spell list itself is imported locally by `tools/rotation-compiler/import-rotations.sh` and is not committed. |
| `2026_09_25_01_characters_bot_rotation_baseline.sql` | Hand-authored condition layer for the pre-specialization class baseline rotation (patch 0014): gates the baseline self-buffs so they are applied once, out of combat (`Power Word: Fortitude`, `Lightning Shield`, `Arcane Intellect`, `Mark of the Wild`), and forces `Charge`'s enemy target. Baseline spell lists live in `bot_rotation` under spec ids `100000 + class`. |
|`2026_09_25_02_characters_bot_guide_next.sql`|Schema for the Zygor guide chain (patch 0021): `bot_guide_next (source, guide, next_guide)`. The 107 links are compiled locally from the `RegisterGuide` `next=` metadata and imported by `tools/guide-compiler/import-routes.sh --compile`; this schema is the only committed part.|
|`2026_09_25_03_characters_bot_gear.sql`|Autogearing schema + the two hand-authored mapping tables: `bot_gear_ruleset` / `bot_gear_stat_weight` / `bot_gear_itemtype_weight` (compiled locally by `tools/gear-compiler/import-gear.sh`), `bot_gear_stat_map` (Zygor stat key → `ITEM_MOD_*` / armour / DPS / socket) and `bot_gear_itemtype_map` (Zygor item key → `ItemClass`/`ItemSubClass`/`InventoryType`).|

**Note on the pit scene:** the `2026_09_18_02/00` fixes delete the `spell_area` row for spell `312605` (area 10527). That area aura was the root cause of the login-stuck scene, because `SPELL_AURA_PLAY_SCENE` re-fires on every aura apply. Investigation (2026-09-18) showed the aura was playing scene `2380`, the **Hrun's Tomb Escape** scene, which is client-scripted with `WaitForTrigger` and cannot complete under TrinityCore. Do **not** re-add the aura or a `SMART_ACTION_SCENE_PLAY(2380)` trigger. If the escape visual is wanted later it needs a dedicated TC `SceneScript` plus a new server→client scene-trigger packet, or a non-scene DB implementation (teleport + objective credit).

### C++ / script fixes (only if SQL cannot express it)

DB fixes (including SmartAI rows) are still preferred: they are applied automatically by
the worldserver updater with no rebuild. Since 2026-09-23 the server image is compiled
locally (`./build-trinitycore.sh`), so custom C++ no longer requires a rebuilt upstream
image. Local C++ is shipped as an **out-of-tree patch series**:

```
local_sql_fixes/cpp/
├── patches/
│   └── 0001-*.patch     # git format-patch output, applied in lexical order
├── apply-patches.sh     # --check / --apply / --revert / --list
└── README.md            # authoring + rebase workflow
```

`docker/Dockerfile.trinitycore` copies `patches/` into the builder and `git apply`s it
before cmake, so `trinitycore/` is never modified on the host and stays fast-forwardable.
`build-trinitycore.sh` and `update-trinitycore.sh` preflight the series
(`apply-patches.sh --check`) before a long compile; the update script checks it against
`origin/master` **before** fast-forwarding and aborts with a rebase hint if upstream
changed the same lines. Pass `--no-patches` to build vanilla upstream. Keep patches small
and isolated to minimise rebases, and regenerate the series after a conflict (see
`local_sql_fixes/cpp/README.md`).
**For the pit escape scene this would also require a new server→client scene-trigger
packet, which TrinityCore currently lacks, so it is not a small change.**

---

## Verified results

```
worldserver: World initialized ... worldserver-daemon ready...
             >> Auth database is up-to-date!   >> Character database is up-to-date!
             >> Applied 11 queries (world)      >> Hotfixes database is up-to-date!
bnetserver:  Added realm "Trinity" at 192.168.1.120 (port 8185).
             GET http://127.0.0.1:8181/bnetserver/login/ -> HTTP 200
auth:        build_info=410, build_auth_key=1117, realmlist=1
accounts:    battlenet_accounts: TEST@TEST (id 1) -> account 1#1 -> account_access level 3
mmaps:       Finished. MMAPS were built in 49 Minutes 31 Seconds. (17 GB, 27,856 .mmtile)
mmaps check: 2026-09-18: 27,856/27,856 .mmtile valid (PAMM v16/dt v7, size field == file size);
             0 buildable maps missing .mmap; all creature/GO spawn tiles covered on
             2175 & 609. Re-ran generator for 2175, 609, 2671, 1353, 1354, 1371 -> no new tiles.
live:        New low-level characters created and played via Burralis launcher.
quests:      2026-09-18: "A Paladin's Service" (58923) now offered by Private Cole and
             "Who Lurks in the Pit" (55639) now offered by Alaria - both verified in game
             via local_sql_fixes (auto-applied by the worldserver DB updater).
scene:       2026-09-18: login-stuck pit scene fixed by removing the `spell_area` aura for
             spell 312605 (`SPELL_AURA_PLAY_SCENE(2380)`); Amelia can move normally on login
             (verified). Scene 2380 identified as "NPE 9 - Hrun's Tomb Escape", a client
             `WaitForTrigger` scene that TC cannot complete; the SmartQuest trigger was
             reverted (see local_sql_fixes/world/2026_09_18_04_...).
stack:       2026-09-18 16:0x: `docker compose up -d` -> db healthy, worldserver ready,
             bnetserver up; 1119/8081/8085/8086/3306 listening.
source:      2026-09-20: `trinitycore/` + image fast-forwarded 9fe7fe44df99 -> 1f70838eff72
             (incl. "Core: Updated allowed build to 12.1.0.69875").
auth 69875:  2026-09-20: auto-applied 2026_09_19_00_auth.sql; auth.build_info now contains
             69875, build_auth_key has 69875 Win/x64, realmlist.gamebuild = 69875.
client:      2026-09-20: ./update-client.sh reflinked ./client to 12.1.0.69875;
             `btrfs filesystem du` Exclusive 0.00 B / shared 123.93 GiB; Wow.exe 75,754,192 B;
             mapextractor smoke test detected build 69875.
re-extract:  2026-09-20: ./extract-client-data.sh ran against 69875 to completion
             (mmaps 46m43s); resulting DB: dbc 1125, maps 45,097, vmaps 187,354,
             mmaps 27,856 tiles; worldserver restarted and reported daemon ready;
             all ports 1119/8081/8085/8086/3306 listening.
source 2026: 2026-09-21: `trinitycore/` + image fast-forwarded 1f70838eff72 -> c7a513fcc5a8;
             auto-applied world updates 2026_09_21_00_world.sql / 2026_09_21_01_world.sql.
source 2026b:2026-09-21 17:35: `./update-trinitycore.sh` -> source + image at 18b50b492db6
             (2 further C++ spell commits: Expurgation, Shard Instability; no new SQL).
             Running containers already on that image (`sha256:5a416c5809fd`); world DB
             latest applied = 2026_09_21_03_world.sql, auth = 2026_09_19_00_auth.sql;
             `./update-client.sh --check` -> live + extraction client both 12.1.0.69875;
             TDB1210.26091 is the newest matching release. No updates required.
dual-stack:  2026-09-21: Midnight remapped to 3307/8181/8185 and run alongside the
             AzerothCore stack (unchanged 3306/8081/8085/3724/7878/8082); no port clashes.
             Fixed the Enter-World hang (`WorldServerPort`/`LoginREST` advertisement, Issue #5).
             Verified live: Midnight client (Burralis) logs in and enters world; AzerothCore
             3.3.5a (ChromieCraft HD client) logs in and enters world.
local build: 2026-09-23: built `trinitycore/trinitycore:local` from source HEAD 6155a12ae8f4
             via `./build-trinitycore.sh` (`docker/Dockerfile.trinitycore`; CircleCI `pch`
             equivalent + `contrib/Docker` packaging). Image ~6.1 GB; `worldserver --version`
             =
             "6155a12ae8f4 2026-09-24 00:19:11 +0200 (master branch) (Linux, x86_64, Release, Static)".
             `docker compose up -d` recreated worldserver/bnetserver on the local image; the
             auto-updater applied 2026_09_23_00_auth.sql + 2026_09_23_00_world.sql; both
             servers ready and ports 1119/8181/8185/8086/3307 listening. No Docker Hub image
             is used any more.
packaging:  2026-09-23: framework moved off the `bots` branch into the out-of-tree series
             `local_sql_fixes/cpp/patches/0001-Bots-...patch` (git format-patch of ef310a144b).
             `apply-patches.sh --check` passed; applying it to master reproduced the commit
             exactly (`git diff --cached bots` empty) and `--revert` restored a clean tree;
             the `bots` branch was then deleted. `./build-trinitycore.sh` rebuilt
             `trinitycore/trinitycore:local` with the Dockerfile applying the patch
             (`worldserver --version` = `6155a12ae8f4+ ... (master branch)`), and
             `docker compose up -d --force-recreate worldserver bnetserver` brought the bot
             online (`Botwarrior`, account 2, online=1, createMode=0). `trinitycore/` is left
             clean on `master` at 6155a12ae8f4.
bot cmds:   2026-09-23: added patch 0002 (`cs_bots.cpp` + BotMgr::LoginBotByName/LogoutBotByName)
             with RBAC permissions 1000/1001 linked to role 192 (SEC_ADMINISTRATOR, GM level
             3), installed by `sql/updates/auth/master/2026_09_23_01_auth.sql`. Verified on
             the worldserver console: login -> online=1, logout -> online=0, re-login ->
             online=1; duplicate login/logout and unknown-name paths return clear errors.
bot fix:    2026-09-23: patch 0003 fixes `BotMgr::LogoutBot` deleting a WorldSession that
             `World::m_sessions` still referenced. A new `WorldSession::_botLogoutRequested`
             flag makes `Update()` return false on request so `World::UpdateSessions()` owns
             the erase/delete. Before the fix `.bots logout` followed by `.bots login`
             crashed the server (Docker restarted it); after the fix `restarts=0` across the
             full cycle, with the character saved and back online.
bot invite: 2026-09-23: patch 0004 adds `Bot.AcceptInvites` (1 = accept, 0 = ignore) and
             hooks `HandlePartyInviteOpcode` -> `BotMgr::HandleBotGroupInvite`, so in-game
             `/invite <botname>` works with no client on the bot side; also adds the
             in-game `.bots invite <botname>` command (RBAC 1002 -> role 192, GM 3,
             `sql/updates/auth/master/2026_09_23_02_auth.sql`). Verified live with a second
             bot: config=1 -> both characters in the same `group_member` group and the log
             shows "accepting group invite"; config=0 -> "ignoring group invite
             (Bot.AcceptInvites = 0)" and the bot stays ungrouped, while `.bots invite`
             reports "Bot invites are disabled".
bot accts:  2026-09-23: patch 0005 removes the single-game-account limit. `CreateBot` now
             allocates a dedicated game account per bot under the shared `Bot.Test.Email`
             Battle.net account (`EnsureBotGameAccount`: reuse character's account / an
             empty account, else create `<bnetId>#N`), and `LoginBot`/`EnsureCharacter`
             resolve the real account name. Adds `.bots create <name> [race] [class]
             [gender]` and `.bots list` (RBAC 1003/1004 -> role 192, GM 3,
             `2026_09_23_03_auth.sql`). Verified live: `bots create Trailbot` -> account
             `2#2`, `bots login Trailbot` -> both `Botwarrior` (`2#1`) and `Trailbot`
             (`2#2`) online simultaneously, `bots list` shows both, `restarts=0`.
bot ai:     2026-09-23: patch 0006 adds the per-bot AI loop. `BotAI` (`PlayerAI` subclass)
             is installed by `BotMgr::Update()` on every in-world bot (via the new public
             `Player::SetPlayerAI(UnitAI*)`) and ticked from `Player::Update()`.
             `Bot.Follow.Enabled`/`Bot.Follow.Distance` control follow-the-leader: a grouped
             bot follows its group leader, an ungrouped/leaderless bot idles. Verified live
             with two bots: `Botwarrior` led, `Trailbot` followed to ~5 yards behind after
             the leader was moved from `-8914.57, -133.91` to `-8884.57, -133.91`; logging
             the leader out made the follower stop (offline leader). Temporary
             `testgroup`/`testpos`/`testmove` console helpers were used for the test only
             and are not shipped. `restarts=0`; final image built through the normal Docker
             patch path ("Applied 6 local patch(es)").
bot goals:  2026-09-24: patch 0007 adds `enum class BotGoal` and `BotMgr::GetBotGoal`
             (below `MaxPlayerLevel` -> `Leveling`, else `None`); `BotAI` consults the goal
             (leveling -> follow, no goal -> idle) and `.bots list` prints it. Party/raid
             chat is wired to `BotMgr::HandleGroupChat`: when a group member says
             `state goal`, every bot in the group broadcasts
             `My current goal is leveling.` in the same channel. Verified on the live
             stack with two grouped bots (temporary console helper calling the same
             `HandleChatMessage(CHAT_MSG_PARTY, LANG_COMMON, "state goal")` a client uses):
             `Bot 'Trailbot' answered 'state goal' in group chat with 'leveling'` and
             `Bot 'Botwarrior' answered 'state goal' ...`. Temp helpers removed; final image
             rebuilt clean ("Applied 7 local patch(es)").
bot goals db: 2026-09-24: patch 0008 persists the goal per character in
             `characters.character_bot_goal` (created by
             `sql/updates/characters/master/2026_09_24_00_characters.sql`). `LoginBot` calls
             `LoadBotGoal` (reads the row, or derives + stores the level-based default);
             `GetBotGoal` returns the stored value (reporting `Leveling` as `None` at max
             level). New `.bots goal <botname> <goal>` command (aliases level/raid/dungeon/
             pvp/none; RBAC 1005 -> role 192, `2026_09_24_00_auth.sql`) writes the DB and
             updates the cache. Verified live: `.bots goal Botwarrior raiding` -> `.bots
             list` = `raiding`, DB `goal=2`, and a worldserver restart still showed `raiding`
             (loaded from the DB). Goal reset to `leveling`; final image rebuilt clean
             ("Applied 8 local patch(es)"); `restarts=0`.
bot quest:  2026-09-24: patch 0009 adds `BotGoal::Questing` + `BotQuestMgr` (M1).
             `BotMgr::GetBotGoal`/`ParseBotGoal`/`GetBotGoalName` accept questing/quest;
             `.bots goal <name> questing` selects it; `Bot.Questing.Enabled` gates it.
             BotQuestMgr drives the real quest-giver handlers with synthetic
             CMSG_QUEST_GIVER_ACCEPT_QUEST / CMSG_QUEST_GIVER_CHOOSE_REWARD packets, moves
             with MotionMaster (point/chase), faces the target with SetInFront, and uses
             Player::Attack. Verified live on the human-warrior Northshire route: accepted
             28766 "Beating Them Back!", killed 6 Blackrock Worg, turned in (level 2),
             accepted 28774 "Lions for Lambs", killed 8 Blackrock Spy, turned in (level 3),
             then "finished quest route". `RestartCount = 0`; idempotent on restart.
bot vis:    2026-09-24: patch 0009 fixes a core bot visibility bug. Socket-less sessions
             never send CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE, so the time-sync queue stayed
             empty and WorldSession::HandlePlayerLogin never set
             PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME. `Player::CanNeverSee` returns
             true for every object while that flag is unset, so the bot could path to a
             creature but never see/attack it (validTarget=false, canSee=false; phase,
             invisibility, stealth, conditions and private-object checks all passed).
             HandlePlayerLogin now sets the flag for IsBotSession(). After the fix
             validTarget=true, canSee=true and target HP dropped as auto-attack landed.
             Final image rebuilt clean ("Applied 9 local patch(es)"); `restarts=0`.
bot loot:   2026-09-24: patch 0011 adds `BotLootMgr` (loot a corpse + simulated vendor
             sale) and hooks it into `BotQuestMgr::DoKill`. Verified live with temporary
             console helpers (removed before the final build, as in earlier milestones):
             `testloot` summoned a creature, registered the bot as its tapper, killed it and
             called `LootCreature` — money went through `HandleLootMoneyOpcode` (entry 6
             gold 4 -> money 365075->365079; entry 285 gold 8 -> +8) and the item landed in
             `character_inventory` (slot 37, entry 2590). `testfill` filled the bags with
             Linen Cloth and `testsell` sold 14 junk stacks for 182000 copper
             (money 183075->365075). The integrated path was verified by filling the bags
             and then looting creature 708, which logged
             "Bot 'Botwarrior' auto-sold 14 junk item(s) for 182000 copper (inventory full)"
             and still stored the loot item (`looted=1`, money +182000). Final image built
             clean through the normal Docker patch path ("Applied 11 local patch(es)"),
             `worldserver --version` = `09cb31a5e330+ ... (master branch)`; `restarts=0`.
bot hazard: 2026-09-24: patch 0012 adds `BotQuestMgr::AvoidHazards` and `Bot.Avoid.Hazards`.
             Investigated the actual Northshire Vineyard fire: creature `42940` (fire trigger)
             spawns with aura `80175` (`SPELL_AURA_PERIODIC_TRIGGER_SPELL`, radius 3) which
             triggers `80187` (direct fire damage; `positive=0`, `onlyDamage=1`) every 3 s.
             It is neither a dynamic object nor an aura on the bot, so the detector also
             classifies creatures whose periodic-trigger aura fires a harmful spell. Verified
             live with temporary console helpers (removed before the final build): with the
             bot 2-7 y from a fire trigger it logged
             "Bot 'Botwarrior' avoiding ground hazard 'Northshire Vineyards Fire Trigger'
             (radius 3.0)" and "Bot 'Botwarrior' is clear of ground hazards", moving out of
             the 3 y effect. Final image built through the normal Docker patch path
             ("Applied 12 local patch(es)"), `worldserver --version` = `09cb31a5e330+ ...
             (master branch)`; the shipped image re-confirmed the avoidance log; `restarts=0`.
bot rotate: 2026-09-25: patch 0013 adds server-side class ability rotations (M4, Fury
             first) built on Blizzard's Single Button Assistant data. `BotRotationMgr`
             loads the compiled per-spec spell list (`bot_rotation`, produced locally by
             `tools/rotation-compiler/` from `AssistedCombat`/`AssistedCombatStep`) plus a
             hand-authored condition layer (`bot_rotation_condition`) and casts the first
             usable spell in priority order with `Unit::CastSpell`. It is a general
             `BotAI` combat layer, so any bot fights with abilities; `Bot.Rotation.LearnSpells`
             grants the spec kit because bots never use the talent UI. `.bots rotation` +
             RBAC 1006 and the `state rotation` chat reply were added. Verified live on a
             fresh level-1 warrior (`Furybot`, class default Fury 72): it ran the Human
             Starter route and logged 6673/6343/1719/107574/190411/385059/23881/1464/5308
             casts on Blackrock Worgs and completed quest 28766, `RestartCount = 0`;
             rotation manager loaded 40 spec(s), 436 step(s), 8 condition(s). Image built
             through the normal Docker patch path ("Applied 13 local patch(es)"),
             `worldserver --version` = `09cb31a5e330+ ... (master branch)`. `Bot.Rotation.Debug`
             restored to 0 and `Furybot` logged out afterwards.
bot stability: 2026-09-25: patch 0013 follow-ups fix three reasons low-level bots looked
             auto-attack-only. (1) Corpse recovery moved out of `BotQuestMgr` (which only
             ran for the Questing goal) into a general `BotAI` layer, so a dead/ghost bot
             on any goal is resurrected at full health after ~4 s
             (`Bot.CorpseRecovery.Enabled`). (2) `BotLootMgr::RepairEquipment` simulates a
             free vendor repair on a 15 s throttle and on resurrection
             (`Bot.AutoRepair.Enabled`), because broken weapons make `Spell::CheckCast`
             return `SPELL_FAILED_EQUIPPED_ITEM_CLASS` and silently disable weapon
             abilities. (3) The ground-effect watchdog is now checked before avoidance and
             no longer reset on clear, and a per-step `HazardAvoidCount` skips a step
             after 5 avoidance interruptions, ending the Northshire Vineyards fire
             oscillation. `bot_rotation.min_level` (compiled from `SkillLineAbility` /
             `SpellLevels`, floor 10 for spec/talent abilities) makes the rotation
             level-appropriate: a level-1 warrior has only Slam (empty `character_spell`)
             and gets the Fury kit at 10. Verified live: Botwarrior went from a stuck
             level-4 ghost to level 5, repaired its gear and logged
             `rotation cast spell 1464 on 'Blackrock Invader'`; `RestartCount = 0`.
             `Logger.bots=2` and `Bot.Rotation.Debug=1` are intentionally left on in the
             live dev config.
bot baseline:2026-09-25: patch 0014 adds the pre-specialization class baseline rotation.
             Below level 10 `BotRotationMgr::GetRotationSpec` now returns the class
             baseline spec (`BotRotationMgr::BASELINE_SPEC_BASE + class` = 100000 + class)
             instead of the class-default spec rotation, whose steps are all level-gated.
             The baseline list is compiled by
             `tools/rotation-compiler/compile_rotations.py` into `characters.bot_rotation`
             from a curated per-class list (auto-learned abilities missing from SBA, e.g.
             warrior Charge) merged with every sub-level-10 spell the class's
             specializations ship (warrior Shield Slam, Slam), each with its real unlock
             level. `GetSpecName` reports it as `baseline`; the hand-authored conditions
             in `local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql`
             gate the baseline self-buffs (once, out of combat) and force Charge's enemy
             target. Utility (Taunt/Pummel/Shield Block/Hamstring) is intentionally
             excluded from the priority list. Verified live on `Botwarrior` (level 5):
             `rotation cast spell 100` (Charge), `23922` (Shield Slam) and `1464` (Slam);
             `.bots list` / `.bots rotation Botwarrior` report `baseline`;
             `RestartCount = 0`. Series is now 14 patches; `apply-patches.sh --check` OK;
             image rebuilt via the Docker patch path (`worldserver --version` =
             `09cb31a5e330+ ... (master branch)`).
bot questitem: 2026-09-25: patch 0015 makes a questing bot use quest items on
             interaction objectives and retries skipped turn-ins. `DoUse` handles the
             guide's `use`/`cast` steps and `DoHint` (objective/collect/complete) tries
             the same: `FindUsableQuestItem` finds a `ITEM_CLASS_QUEST` item with an
             `ITEM_SPELLTRIGGER_ON_USE` effect (Milly's Fire Extinguisher, 58362) and
             `GetQuestItemCastSpell` unwraps its self periodic-trigger aura
             (80199 -> 80208) so the triggered hit is aimed at the objective. The bot
             closes to `BOT_QUEST_ITEM_RANGE` (4 yd, just outside the fire's 3 yd damage
             radius), stops, faces the target and casts; `AvoidHazards` no longer flees a
             creature that is the target of an incomplete objective while the bot carries
             the item. `TURNIN_STEP_TIMEOUT_MS` (180 s) covers the walk back; on timeout an
             `INCOMPLETE` quest rewinds to its objective step via
             `RewindToQuestObjectives`, a `COMPLETE` quest retries the turn-in, and
             `RewindToUnfinishedQuest` requeues unresolved quests when the route ends
             (`BotRotationMgr` also bails while casting/channeling). Verified live:
             `Botwarrior` used 58362 on the Northshire Vineyard fires and logged
             `completed objectives for quest 26391` then `turned in quest 26391`, then
             `finished guide route`; the player `Andra` watched it in game;
             `RestartCount = 0`. Series is now 15 patches; `apply-patches.sh --check` OK;
             image rebuilt via the Docker patch path (`worldserver --version` =
             `09cb31a5e330+ ... (master branch)`).
bot names:  2026-09-25: patch 0016 adds random bot names. `.bots create random` (also
             `-`/`?`) calls `BotMgr::GenerateBotName`, which draws from the client's
             `NameGen.db2` via `sDB2Manager.GetNameGenEntry(race, gender)` (the same
             data as the character-creation randomize button) and retries until the
             name passes `ObjectMgr::CheckPlayerName` and is not in `sCharacterCache`.
             Verified live: `.bots create random 1 8 0` -> `Created bot 'Everard'` and
             consecutive creates produced `Hadrian`, `Nolen`, `Morlune` (Mage, Paladin,
             Monk, Priest). Series is now 16 patches; `apply-patches.sh --check` OK;
             image rebuilt via the Docker patch path (`worldserver --version` =
             `09cb31a5e330+ ... (master branch)`).
bot 5xlevel:2026-09-25: five human bots leveling at once. `Everard` (mage), `Hadrian`
             (paladin), `Nolen` (monk) and `Morlune` (priest) were created with random
             names, `Botwarrior` (warrior) was erased and recreated level 1, and all five
             were set to the `questing` goal and logged in. `.bots list` showed all five
             `in world` / `questing` / `baseline`; within ~5 minutes each had
             independently run the `Human Starter` guide, fought and looted Blackrock
             Worgs with its class rotation (`116` Frostbolt, `35395` Crusader Strike,
             `100780` Tiger Palm, `585` Smite) and reached level 4. `RestartCount = 0`
             for worldserver/bnetserver/db. Known rough edge: intermittent
             `MoveSplineInitArgs::Validate: _checkPathLengths() failed` for a recreated
             bot's point moves (dropped for the tick, retried; progress continues).
bot fix17:  2026-09-25: patches 0017-0020 fix the questing controller for multi-bot
             runs. (0017) `ResolveStepQuest` gates a bare `kill` by a quest-bearing
             step in the same `Order` group, so Blackrock Invader kills end with
             `Blackrock Invasion` instead of being tied to the fire quest (bots no
             longer stand still killing invaders forever); the objective watchdog was
             raised for multi-target objectives. (0018/0019) a pending turn-in retries
             after `Bot.Questing.TurnInRetry` (10 s) instead of the 180 s travel
             timeout, and all quest step budgets are now runtime config
             (`Bot.Questing.StepTimeout/KillTimeout/ObjectiveTimeout/TurnInTimeout/
             TurnInRetry`, seconds; edit `configs/worldserver.conf` + `.reload config`).
             (0020) `HasIncompleteQuestItemObjective` keeps the bot on a quest-item
             objective, the quest-item search reaches 250 yd, and the watchdog/retry
             budget resets on objective progress, so all 8 vineyard fires finish in one
             pass. Verified live with the five bots; `RestartCount = 0`.
bot chain:  2026-09-25: patch 0021 follows Zygor's `next` guide chain. The compiler now
             parses `next="..."` from the `RegisterGuide` metadata and emits
             `bot_guide_next` (107 links); `BotGuideMgr::Load` loads them and
             `GetNextRoute` lazily loads the successor's steps on demand (`_routes` is a
             `std::deque` so pointers stay valid). When a route ends, `BotQuestMgr`
             advances to the next guide instead of idling. Verified live: all five human
             bots finished `Human Starter` and advanced to
             `Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest (1-70)` (155
             steps), then kept leveling. New schema
             `local_sql_fixes/characters/2026_09_25_02_characters_bot_guide_next.sql`;
             data re-imported with `tools/guide-compiler/import-routes.sh --compile`.
             `RestartCount = 0`. Series is now 21 patches; `apply-patches.sh --check` OK.
bot default:2026-09-25: every class now has a `bot_rotation_spec` default. Bots keep the
             client's pre-spec "initial" specialization (1446/1449/1451/1450/1452/...), which
             has no SBA list, so `GetRotationSpec` used to return 0 at level 10+ for every
             class except warrior (its default existed): `UpdateBot` bailed out and the bot
             was silently auto-attack-only with no spells learned (`.bots list` = `none`;
             live case `Kath`, evoker, level 10). The committed rotation schema now seeds
             all 13 classes (Fury/Retribution/Beast Mastery/Assassination/Shadow/Frost DK/
             Elemental/Frost/Affliction/Windwalker/Feral/Havoc/Devastation). After
             `docker compose restart worldserver` the updater re-applied the file
             (`Reapplying update "2026_09_25_00_characters_bot_rotation.sql"
             'C495CF5' -> '2F0BCDF'`) and the manager logged `52 spec(s), 469 step(s),
             13 condition(s), 13 class default(s)` (was 1). Verified live: `bots rotation
             Kath` -> `devastation` (was `none`), `Everard` (mage 10) -> `frost`, `Morlune`
             (priest 10) -> `shadow`, `Hadrian`/`Botwarrior` (6) stay `baseline`;
             `Everard` cast `319836`/`1449` before the change and Frost spells after.
             New evidence for the condition layer: an unguarded positive self-spell falls
             back to "cast on self, in combat", so `Everard` recast 1459 (Arcane Intellect)
             fourteen times in a row — see roadmap item 9 (generic self-aura gate). Also
             re-confirmed the async race: `.character level <bot> 10` in the same console
             batch as `.bots login` loses the level (same as the goal/rotation `REPLACE`).
bot gear:   2026-09-25: the ZygorGuidesViewer gear advisor is compiled into
             `characters.bot_gear*` by the new `tools/gear-compiler/` (reusing the rotation
             compiler's WDC5 reader): `Data-Retail/Item-Statweights.lua` -> 13 classes /
             53 rulesets (40 specs + one pre-spec ruleset per class) / 565 stat weights /
             411 item-type weights, keyed by the same spec ids as `bot_rotation`
             (`100000 + class` = pre-spec, so below level 10 the bot is scored by the
             class's "before choosing spec" ruleset). Verified: `import-gear.sh` imported
             53 rulesets; spot checks `72 Fury -> primary STRENGTH, STRENGTH 2.28,
             DPS 8.79, CLOTH/LEATHER/MAIL -27`, `64 Frost -> primary INTELLECT`, `1480
             Devourer` present; all 21 mapped item keys match real client items in
             `Item.db2` (`PLATE 2098 ... WARGLAIVE 63`) — item data is DB2-only on this
             branch, there is no `world.item_template`. The scoring/validity/equip rules
             (armour-type level limits with a 10-level grace, 2H/1H mismatch, dual-wield /
             Titan's Grip, unique-equipped, quest-item and heirloom protection) and the
             `BotGearMgr` runtime plan are documented in `docs/bot-autogearing.md`; the
             runtime itself is not written yet.
bot gates:  2026-09-25: patch 0022 adds `BotRotationMgr::DefaultGatesPass` (file-local
             helper, no header change) for rotation steps that have no
             `bot_rotation_condition` row: a positive spell is skipped while its own
             aura is up, and a positive heal (`SPELL_EFFECT_HEAL`/`HEAL_PCT`/
             `HEAL_MECHANICAL`/`HEAL_MAX_HEALTH`) is only cast below
             `DEFAULT_HEAL_HP_PCT` (90). Motivated by live evidence: with the new
             class defaults in place, `Everard` (Frost mage, 10) recast `1459` (Arcane
             Intellect) 14 times in a row because an unguarded positive spell falls back
             to "cast on self, in combat". Series is now 22 patches
             (`apply-patches.sh --check` OK, `0022-Bots-default-gates-for-rotation-steps-without-a-cond.patch`);
             image rebuilt through the normal Docker patch path (`worldserver --version`
             = `09cb31a5e330+`), `docker compose up -d --force-recreate worldserver
             bnetserver`. Verified live after the rebuild: `cast spell 1459` **1×**
             (was 14 consecutive), `21562` once per login, `Everard` still casts its
             offensive Frost spells (`205021`, `84714`), `.bots list` = `Everard
             questing/frost`, `Morlune questing/shadow`, `Botwarrior questing/baseline`
             online; `RestartCount = 0` for worldserver/bnetserver/db. New observation in
             the same defect class (not fixed here): a negative spell without a row is
             re-cast on a target that already has its debuff (`Morlune` re-applied
             `34914` eleven times).
bot diag:   2026-09-25: patches 0023-0026 make a stuck quest step explain itself
             (`Bot.Questing.Debug`, once per step + reason; step cursor logged on
             entry). Findings from the live run:
             * the guide point for `accept 37112` resolves **exactly onto the giver's
               spawn** (`-9073, -40` = Falkhaan Isenstrider), but the bots sat 271-439 yd
               away while `DoAccept` searches 200 yd and gave the step the 30 s
               `StepTimeout`: the step was skipped mid-run, the quest was never taken and
               every later step of that quest silently did nothing. Patch 0024 gives an
               `accept` the 180 s travel budget (`Bot.Questing.TurnInTimeout`) and a
               400 yd NPC search; verified live: `Bot 'Botwarrior' accepted quest 37112`
               then `turned in quest 37112`, `Bot 'Morlune' accepted quest 37112` — the
               first quest events of the session.
             * the distance in the diagnostic key defeated the once-per-step throttle
               (patch 0025 splits the stable key from the appended detail): 4 lines
               instead of hundreds.
             * the step cursor (patch 0026) shows the real remaining problem: the Elwynn
               (1-70) guide has **38** distinct accept quests, Everard has only **3**
               rewarded, **35** are untracked — yet the cursor races through them
               (step 17→24, 182→184→0→2) with **zero** quest events and **zero** logged
               reasons. So the remaining silent exits in `DoAccept`/`DoTurnIn`/`DoHint`
               (`!CanTakeQuest`, `!quest`, status guards) are the instrumentation gap: the
               first real blocker is a step that exits without a diagnostic, most likely
               the head of a prerequisite chain (a quest whose `PrevQuestID` was never
               taken cascades into silent skips for every successor). **Next:** instrument
               those guards (patch 0027) and then fix the step that actually fails.
               `RestartCount = 0` for worldserver/bnetserver/db; series is 26 patches,
               `apply-patches.sh --check` OK.
bot route:  2026-09-24: patch 0034 persists the questing frontier. New
             `characters.character_bot_route` (guid, guide_key, step, goal;
             `sql/updates/characters/master/2026_09_25_01_characters.sql`, applied by the
             auto-updater: `Applying update "2026_09_25_01_characters.sql" 'BF08D07'`),
             written by `BotMgr::SaveBotRoute` as the cursor moves (throttled to
             `ROUTE_CURSOR_SAVE_MS` = 2 s, immediately on a guide transition) and flushed
             on logout from `BotMgr::LogoutBot`; resumed on login by
             `BotQuestMgr::ResumeRouteCursor`, with `BotGuideMgr::GetRouteByKey`
             resolving the stored guide. `.bots list` shows the frontier
             (`Elwynn Forest (1-70)@81/155`). Verified live (image
             `09cb31a5e330+`, `RestartCount = 0`):
             * writes: a bot running the Elwynn (1-70) guide wrote step 60, then 81, then
               82 as it quested (matching `character_bot_route` at each check), and the
               row survived a container recreate;
             * **resume across a worldserver restart**: `docker compose up -d
               --force-recreate worldserver` -> `Bot 'Botwarrior' resumed guide route
               'Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest (1-70)' at
               step 81/155` (no `starting guide route` line), i.e. the bot continued at
               the frontier instead of step 0;
             * exact step honoured: row edited to step 30 while the bot was offline ->
               `resumed guide route '...' at step 30/155`, then the pre-filter skipped
               30 -> 34 -> 40 -> 79 as it re-derived the frontier;
             * step past the end: row set to 99999 -> `persisted step 99999 is past the
               end of guide '...' (155 steps), restarting it` + `resumed ... at step
               0/155`;
             * goal mismatch: row's goal set to `raiding` -> `ignoring persisted guide
               '...' step 79 (recorded for goal 'raiding', now 'questing')` + a fresh
               `starting guide route`;
             * unknown guide: row's key set to `Nonexistent\Guide` -> `persisted guide
               'Nonexistent\Guide' is not loaded, selecting a route from scratch` +
               `starting guide route 'Human Starter' (185 steps)`.
             (Method note: the injected values must be written while the bot is *offline*
             - a logged-in bot re-writes the row under its own live cursor, goal
             included, so an update made in the same batch as the login is overwritten
             before the resume reads it.) Series is now 34 patches;
             `apply-patches.sh --check` OK.
workflow:   2026-09-24: hybrid packaging — develop on a local `bots` branch in
             `trinitycore/`, publish to the shipped patch series. New
             `local_sql_fixes/cpp/work.sh` (`start` seeds the branch from the series with
             one `git am` commit per patch, `status`, `rebase` = fetch + rebase onto
             `origin/master`, `publish` = re-export `patches/` + verify, `finish` = back to
             `master`, `log`); `apply-patches.sh`, `build-trinitycore.sh` (mode detection +
             `--print-plan` + local-master warning) and `update-trinitycore.sh` (bots-branch
             behind/ahead report, `--rebase-bots`) were extended; README rewritten around
             the loop. Verified:
             * `work.sh start` -> local `bots` branch, **34 commits**, order preserved
               (`git log origin/master..bots`);
             * `publish` twice in a row = "Series already up to date (34 patch(es))" with
               identical checksums; a test commit published as `0035-Bots-...`, and after
               resetting the branch the next publish reported
               `Only in current: 0035-...` and removed it (`--check` OK afterwards);
             * **fidelity**: after the branch had been re-seeded from the series, 24 of the
               26 previously committed patches came back byte-identical (the other two
               differ only by their legacy `-- / 2.55.0` signature trailer), and the
               decisive check — commit the published series onto `origin/master`, then
               `git diff` that tree against the `bots` tip — is **empty** (identical trees),
               i.e. series ≡ branch;
             * **real upstream move**: the fetch inside `work.sh rebase` pulled 2 new
               upstream commits (`a352b1fa90` Disruptive Rounds, `b5422527b8` Dracthyr
               starting level) and `git rebase origin/master` replayed all 34 framework
               commits cleanly in one command (the case the old `git am`-over-34-patches
               flow handled worst); the re-exported series applies to the new base and the
               trees still match;
             * build detection (`--print-plan`): clean `master` -> `APPLY_LOCAL_PATCHES=1`;
               on `bots` -> `0`; series applied to the tree -> `0`; a real build from the
               `bots` branch produced a working image whose
               `worldserver --version` reads `... (bots branch)` (no `+`), i.e. the
               Dockerfile no longer re-applies the series onto a tree that has it (the old
               README recipe would have failed at `git apply` here);
             * `apply-patches.sh --apply` refuses on the branch / on an applied tree and
               `--revert` refuses a committed branch, so the two workflows cannot double up.
             Incident found and fixed during verification: `git reset --hard` while a
             previous `publish` had left the checkout on `master` moved **master** onto a
             framework commit; restored with `git -C trinitycore branch -f master
             origin/master`. `publish` now leaves the checkout where it found it, `status`
             reports ahead/behind/diverged for local `master`, and `build-trinitycore.sh`
             warns about it.
             Follow-up the same day: `./update-trinitycore.sh --restart` fast-forwarded
             `master` to the new upstream head `a352b1fa90`, preflighted the series, rebuilt
             `trinitycore/trinitycore:local` (`worldserver --version` = `a352b1fa9017+ ...
             (master branch)`, "image includes the local C++ patch series") and recreated the
             servers; the auto-updater applied upstream's `2026_09_24_00_world.sql`,
             `RestartCount = 0`, and the bot resumed on the new image:
             `Bot 'Botwarrior' resumed guide route '...Elwynn Forest (1-70)' at step
             102/155` (minutes later: `.bots list` = `Elwynn Forest (1-70)@104/155`,
             DB row step 104 / goal 5) - i.e. the series still applies to a moved upstream
             base with no rework. The re-export after that rebase differs from the
             pre-rebase series only in hunk-header offsets (upstream moved line numbers in
             `World.cpp` etc.) plus the `From`/`index` provenance lines: `git diff` on the
             patch files shows **no changed content line**, and the decisive check above
             (series applied to `origin/master` vs the `bots` tip) is still empty.
```
