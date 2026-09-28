# WoW: Midnight — TrinityCore Docker stack + player-bot framework (project context)

> **Where things are recorded.** This file = current state, architecture, configuration and
> commands. [`ROADMAP.md`](ROADMAP.md) = **open work only** (status + what it needs + the
> decisions waiting on the user) and [`ROADMAP-done.md`](ROADMAP-done.md) = **delivered items
> only** (one line each + the artifact that carries it), both under the **same item numbering**,
> so "item 5" resolves in one of them. They are status lists on purpose; the designs, the live
> evidence and the traps are verbatim in
> [`docs/history/`](docs/history/) — `roadmap-narrative.md` and `roadmap-done-narrative.md`
> (moved out 2026-09-27), `framework-log.md`, `roadmap-handoffs.md`. `docs/` = tool guides
> ([`build-tooling.md`](docs/build-tooling.md), [`dev-stacks.md`](docs/dev-stacks.md),
> [`bot-questing-strategy.md`](docs/bot-questing-strategy.md),
> [`bot-autogearing.md`](docs/bot-autogearing.md)). `*-findings.md` at the root = reference mines
> (proprietary repacks and third-party forks). `dev-tools/wowdb2` = client-data queries.
> **Reading order for a new task:** the *TL;DR* table below, then the section for the subsystem you
> touch, then the matching `ROADMAP-done.md` item. The append-only, patch-ordered narrative that used
> to make this file 6 000 lines long is now in
> [`docs/history/framework-log.md`](docs/history/framework-log.md) (verbatim) — read it only when you
> need to know *how* a decision was reached.

> **History moved out (2026-09-26, extended 2026-09-27).** The patch-by-patch narrative that
> used to live here - the dated "Last updated" summary, every "Verified result" section and
> every section naming a patch - is in
> [`docs/history/framework-log.md`](docs/history/framework-log.md), verbatim, newest last. The
> two roadmap files' narrative followed on 2026-09-27, verbatim:
> [`docs/history/roadmap-narrative.md`](docs/history/roadmap-narrative.md) (from `ROADMAP.md`)
> and [`docs/history/roadmap-done-narrative.md`](docs/history/roadmap-done-narrative.md) (from
> `ROADMAP-done.md`), which now hold **status only** — delivered or not, plus the artifact.
> Read this file for current state, `ROADMAP.md` for open work, `ROADMAP-done.md` for what is
> delivered, and the history only when you need to know *how* something was decided.

Project to stand up a TrinityCore **master** (12.x / Midnight, live client build **12.1.0.69933** —
`auth.realmlist.gamebuild` = 69933 and `build_info` carries it) server on this machine using Docker
Compose, per <https://trinitycore.info/install/Core-Installation/Docker>.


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

> **Status (2026-09-28).** The series is **183 patches** at `bots` `e0574a5767`, every one
> published **and committed** in this repository, and it still applies cleanly to
> `origin/master` (`7fd1b8105496`; the local `master` is 17 behind — `./work.sh rebase`). The
> live image and worldserver run `TrinityCore rev. e0574a576739` (built 2026-09-28); the batch
> promoted with it is the compiled combat talents, the rogue poison classes, the dungeon-tank
> threat priority, the stale-run teardown and the Cape vision chain (items 84, 175-179). 23 bots
> were online at last read. Open work and
> decisions waiting on you: [`ROADMAP.md`](ROADMAP.md). Delivered items: [`ROADMAP-done.md`](ROADMAP-done.md).

| Component | Status |
|---|---|
| TrinityCore source (`trinitycore/`) | ✅ `origin/master` = `7fd1b8105496`; the framework is on `bots` = `e0574a5767` — a **183-patch series** that applies cleanly to `origin/master` (the local `master` is 17 behind — `./work.sh rebase`) |
| Docker image | ✅ `trinitycore/trinitycore:local` and live `worldserver` = `e0574a576739` (built 2026-09-28), with patch **0183** |
| Bot framework (latest batch, patches 0174–0183) | ✅ dungeon-tank threat priority and melee posture; a persisted dungeon run with no human torn down and a stranded bot sent home; one lethal + one non-lethal rogue poison; the compiled Zygor leveling talent builds applied per spec; an auto-complete quest turned in from the player; the Cape vision chain's world data; the travel budget raised to cover a 1 868 yd guide walk |
| Per-slice stacks (parallel agents) | ✅ `./stack.sh` + `./dev-loop.sh --stack` + `./work.sh integrate\|promote` ([docs/dev-stacks.md](docs/dev-stacks.md)) — portless stacks on btrfs-reflinked DB clones |
| Client-data queries | ✅ `dev-tools/wowdb2` (and the `wow_db2` oh-my-pi tool): 374 DB2 layouts, drift-checked |
| MySQL 8.0 (`wowmidnight-db`) | ✅ running, healthy |
| worldserver (`wowmidnight-worldserver`) | ✅ running, `worldserver-daemon` **ready** |
| bnetserver (`wowmidnight-bnetserver`) | ✅ running, realm "Trinity" registered |
| Databases (auth/characters/world/hotfixes) | ✅ auto-updated; auth accepts build **69933** (and the older 69875/69814) |
| Client (CoW copy at `client/`) | ✅ btrfs reflink copy of the live client, **12.1.0.69933** (`./update-client.sh --check` prints live vs copy) |
| Client data | ✅ extracted from the **69933** client: `dbc` (1125 files — the DB2 the worldserver loads), `maps`, `vmaps`, `mmaps`, `cameras`, `gt`; the stale 69814 `dbc`/`cameras`/`gt` were re-extracted on **2026-09-26** and the pre-69933 copies kept as `data/{dbc,cameras,gt}.69814` (rollback) |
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

> **Packaging (current: the 2026-09-24 hybrid workflow).** The framework is developed on a local
> **`bots`** branch in `trinitycore/` (HEAD `e0574a5767`, **183 commits**, promoted to the live stack
> 2026-09-28) and **published** as the
> out-of-tree series `local_sql_fixes/cpp/patches/` by `local_sql_fixes/cpp/work.sh publish`
> (`integrate` replays `slice/*` branches onto `bots` first; `promote` rebuilds the image and
> re-stands the live stack). `docker/Dockerfile.trinitycore` applies `patches/` at build time and
> **skips** that step when the copied tree already carries the framework, so `trinitycore/` can
> stay on `master` and `./update-trinitycore.sh` keeps fast-forwarding. See *C++ / script fixes*,
> `local_sql_fixes/cpp/README.md` and [`docs/dev-stacks.md`](docs/dev-stacks.md).
>
> **Slice lifecycle (as of 2026-09-28).** The 2026-09-27 batch's ten slice stacks (`tankaggro`,
> `stalerun`, `roguepoison`, `genfill`, `erafill`, `fillwedge`, `rolesmoke`, `capechain`,
> `cape84verify`, `poisonpac`) were **integrated into `bots` and torn down** (`./stack.sh rm <name>` —
> the branches survive, and each teardown kept its logs in `stacks/<name>-logs-<stamp>/`), so no slice
> is running: the live stack is the only one with containers. `stacks/db-template` was then
> re-snapshotted from the live state (`./stack.sh template --with-db-stop`, now revision
> `e0574a5767`, 183 patches) so a new slice starts with the talent rows, the Cape world data and the
> current roster instead of the 2026-09-26 template.

> **Open work lives in [`ROADMAP.md`](ROADMAP.md)** (status: what is still open and what it
> needs, plus the decisions waiting on you) and **the delivered items in
> [`ROADMAP-done.md`](ROADMAP-done.md)** (same item numbers, one line and one artifact each).
> Both are status lists; the designs, the live evidence and the traps are in
> [`docs/history/`](docs/history/). This file keeps the current
> status, the architecture/feature sections, the configuration and the build/verify
> commands. Where a patch
> number and a roadmap item number disagree, `ROADMAP.md`/`ROADMAP-done.md` are
> authoritative for the *item* and `local_sql_fixes/cpp/patches/` for the *patch*.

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

Current state — series tip **0183** (`bots` `e0574a5767`, **183 patches**, all published and all
committed in this repository). The live image and running worldserver print
`TrinityCore rev. e0574a576739` (built 2026-09-28). `origin/master` is `7fd1b8105496`, the local
`master` is 17 behind (`./work.sh rebase`), and the series applies cleanly to `origin/master`.

**Delivered:** [`ROADMAP-done.md`](ROADMAP-done.md) — one line and one artifact per item.
**Open:** [`ROADMAP.md`](ROADMAP.md) — what is left and what it needs, plus the decisions waiting
on you. **Why:** the measurements, A/Bs and traps behind both are in
[`docs/history/`](docs/history/).

| Area | What is there |
|---|---|
| Framework core | socket-less `WorldSession` + `BotMgr` lifecycle; per-bot game accounts under the shared Battle.net account; persisted roster (`character_bot_roster`) with an auto-login pool (`Bot.AutoLogin.Min/Max`) |
| Goals & routes | `BotGoal` (persisted, `character_bot_goal`); Zygor routes in `bot_guide_step` (645 guides / 147 862 steps) with band+faction selection and the `next=` chain; persisted cursor (`character_bot_route`) resumed on login |
| Questing | accept/turn-in from **creature, gameobject and item** sources (12 099 / 854 / 1 754 entries); kill + collect hunting over `creature_loot_template` and `gameobject_loot_template`; GAMEOBJECT / TALKTO / AREATRIGGER credit; quest-item use; rewind + give-up for quests the server cannot run |
| Combat & gear | compiled SBA rotations per spec + pre-spec class baselines, `bot_rotation_condition` gates (aura, aura **stacks**, hp, power, target count, victim casting) with default gates for un-gated steps; Zygor-weight autogearing and sell-surplus; corpse recovery; free auto-repair |
| Movement & travel | walk / mount / taxi / portal / transit / **teleport spell** / hearthstone executors over the core's own graphs, priced with measured hop times (`bot_travel_hop`); ground-hazard avoidance; rejected-spline retry |
| World integration | **per-viewer creature level scaling** (0073); Chromie Time per bot (`.bots chromietime`); LFG random pool restored (0075); Dungeon Finder bot queues and human-first fill (`BotLfgMgr`, 0080/0091); missing human-wait role/level slots generate a faction/era-compatible, level-matched bot asynchronously (0173), with class diversity preference (0173/roadmap 174); the Brutosaur's vehicle seats (world SQL `2026_09_26_03`) |
| Ledger & observability | `bot_problematic_quests` (`problem_type`, `reward_rejected`, full gate breakdown) + `.bots problems` and its triage `Decision` column with `.bots problems decide` (0078); `.bots list / gear / rotation / position / teleport / save / scaling / dungeon` |
| Tooling | `./dev-loop.sh` (24 s C++ cycles) and `./stack.sh` per-slice stacks (`docs/dev-stacks.md`); `dev-tools/wowdb2` for client-data queries; the guide/rotation/gear compilers |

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
| `src/server/game/Bots/BotLootMgr.h` | `BotLootMgr` singleton (`sBotLootMgr`): `LootCreature` (money + items + quest credit) and the simulated vendor sale (`SellJunk` as shipped; **`SellSurplus` since patch 0062** — what the gear advisor does not wear). |
| `src/server/game/Bots/BotLootMgr.cpp` | Drives `Player::SendLoot` / `HandleLootMoneyOpcode` / `StoreLootItem` / `DoLootRelease`; sells carried surplus, crediting the vendor sell price. |

Modified (by patch 0011):

| File | Change |
|---|---|
| `src/server/game/Bots/BotQuestMgr.cpp` | `DoKill` loots the corpse of the creature it just killed before selecting a new target. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Loot.Enabled`, `Bot.Loot.Money`, `Bot.AutoSell.Enabled`, `Bot.AutoSell.Interval`, `Bot.AutoSell.MaxQuality`. |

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

Added (by patch 0035 — persisted bot roster + auto-login pool):

| File | Purpose |
|---|---|
| `src/server/game/Bots/BotPoolMgr.h` | `BotPoolMgr` singleton (`sBotPoolMgr`): the persisted roster (`guid` ↔ game account ↔ `enabled`), the startup pool (`AdoptExistingBots`, `EnsureMinimumRoster` for `Bot.AutoLogin.Min`, `StartPool` for `Max`) and the reconcile (`Reconcile`: desired online set, park a disabled/online bot, relogin a lost one, log out a surplus, retry with backoff). |
| `src/server/game/Bots/BotPoolMgr.cpp` | Roster load + boot adoption from the shared Battle.net account, the reconcile loop and its per-bot retry/backoff bookkeeping. |
| `sql/updates/characters/master/2026_09_25_02_characters.sql` | `character_bot_roster` (`guid`, `account_id`, `enabled`, `last_login`, `last_logout`). |

Modified (by patch 0035):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `Initialize` starts the pool (and skips `SpawnTestBot` while it is active), `Update` ticks it, `Shutdown` stops it; `CreateBot` registers the bot in the roster; `LoginBot`/`LogoutBot` record `last_login`/`last_logout`; `LoginBotByName`/`LogoutBotByName` enable/park the roster entry. |
| `src/server/database/Database/Implementation/CharacterDatabase.{h,cpp}` | `CHAR_SEL_BOT_ROSTER`, `CHAR_UPS_BOT_ROSTER`, `CHAR_UPD_BOT_ROSTER_LOGIN`, `CHAR_UPD_BOT_ROSTER_LOGOUT`. |
| `src/server/scripts/Commands/cs_bots.cpp` | `.bots list` prints the pool state; `.bots login`/`logout` report roster membership/parking. |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.AutoLogin.Min` / `Bot.AutoLogin.Max`. |

Added (by patch 0036 — quest-defect triage ledger):

| File | Purpose |
|---|---|
| `sql/updates/characters/master/2026_09_25_03_characters.sql` | `bot_problematic_quests`: one row per distinct structural quest defect (`quest_id`, `reason`, `race`, `class` = PK, plus `detail`, `guide_key`, `step_index`, `occurrences`, `first_seen`, `last_seen`, `fixed`). |

Modified (by patch 0036):

| File | Change |
|---|---|
| `src/server/game/Bots/BotMgr.{h,cpp}` | `LoadBotProblems` (called from `Initialize`) fills the in-memory known-defect set from the table; `RecordQuestProblem` is the single write path — first sighting inserts + `TC_LOG_ERROR`, a known defect only counts `occurrences`/`last_seen` up (one `INSERT … ON DUPLICATE KEY UPDATE`) and logs at debug level; `Bot.Questing.LogProblems = 0` keeps the error lines and skips the persistence. |
| `src/server/game/Bots/BotQuestMgr.{h,cpp}` | The `PROBLEM_*` reason keys (incl. item 112's `objective_step_unactionable`: a step the controller can never run, recorded instead of an objective failure), `ClassifyTakeQuestFailure` (class/race/level variants are correct skips, prerequisites and every other gate are defects), the helper details (`DescribeMissingStarter`/`DescribeMissingEnder` separate "no starter at all" from "only a gameobject one"; `DescribeMissingDropSource` does the same for `gameobject_loot_template`; `DescribeUnhandledObjectives` names the objective types the controller cannot credit), `RecordProblem` (throttled to one record per step + reason) and its call sites at the `DoAccept`/`DoTurnIn`/`DoHint`/`DoUse` exits plus the `UpdateBot` step watchdog. |
| `src/server/database/Database/Implementation/CharacterDatabase.{h,cpp}` | `CHAR_SEL_BOT_PROBLEMS` (load the known defects), `CHAR_UPS_BOT_PROBLEM` (insert-or-count-up). |
| `src/server/worldserver/worldserver.conf.dist` | Documents `Bot.Questing.LogProblems`. |

Packaging files (outside `trinitycore/`, tracked normally):

| File | Purpose |
|---|---|
| `local_sql_fixes/cpp/patches/000{1,2,3,4,5,6,7,8}-*.patch` | The framework + `.bots` commands + logout fix + invite support + per-bot accounts + follow AI + bot goals + goal persistence as a `git format-patch` series (source of truth), applied in lexical order. Patch 0010 adds the DB-driven Zygor routes, patch 0011 adds looting + the simulated vendor sale, patch 0012 adds harmful ground-effect avoidance, patch 0013 adds the class ability rotation engine (M4, Fury first), patch 0014 adds the pre-spec class baseline rotation and patch 0036 adds the quest-defect triage ledger (the full list is in *Packaging: dev branch + out-of-tree C++ patch series*). |
| `local_sql_fixes/cpp/apply-patches.sh` | `--check` / `--apply` / `--revert` / `--list` helper for the series. |
| `local_sql_fixes/cpp/README.md` | Packaging strategy + rebase/authoring workflow. |
| `docker/Dockerfile.trinitycore` | Copies `patches/` and `git apply`s it in the builder (`APPLY_LOCAL_PATCHES` build arg, default `1`). |
| `dev-tools/wowdb2/` | **The project's client-data (DB2/WDC5) reader** (roadmap item 51, owner: this repository). `wowdb2/wdc5.py` is the format (both physical layouts, all five compressions, strings, id/record-copy/parent-lookup tables), `wowdb2/tables.py` is **generated** from `DB2Metadata.h` + `DB2LoadInfo.h` by `gen_tables.py`, and every file is validated against its layout on open (the drift check `wowdb2 check` runs) so the C++ metadata stays the single source of truth. CLI: `dev-tools/wowdb2/bin/wowdb2 {tables,fields,get,find,item,quest,check}`; oh-my-pi tool: `.omp/tools/wow_db2.ts`. Extend *this* package instead of adding another DB2 reader. |
| `tools/rotation-compiler/compile_rotations.py` | Reads the `AssistedCombat*` DB2 files (through `dev-tools/wowdb2`) and emits the per-spec spell priority list into `characters.bot_rotation` (local data, not committed); also builds the per-class pre-spec baseline rotation under spec ids `100000 + class`. |
| `tools/rotation-compiler/import-rotations.sh` | Applies the rotation schema and imports the compiled data into the live `characters` DB. |
| `local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql` | Rotation schema + hand-authored Fury conditions + class default spec map. |
|`local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql`|Hand-authored conditions for the pre-spec class baseline rotation (patch 0014).|
|`local_sql_fixes/characters/2026_09_25_03_characters_bot_gear.sql`|Schema + Zygor-key→core-data maps for autogearing (`bot_gear_ruleset`, `bot_gear_stat_weight`, `bot_gear_itemtype_weight`, `bot_gear_stat_map`, `bot_gear_itemtype_map`). The stat weights themselves are compiled locally and never committed.|
|`tools/gear-compiler/compile_gear.py`|Parses Zygor's `Item-Statweights.lua` into `bot_gear*` rows (reads `ChrSpecialization`/`Item` through `dev-tools/wowdb2`); `--check` / `--coverage` report ruleset counts and how many client items each mapped item type matches.|
|`tools/gear-compiler/import-gear.sh`|Applies the gear schema, compiles the stat weights and imports them (idempotent).|
|`docs/bot-autogearing.md`|Autogearing design: the addon's scoring/validity/equip rules, what the server replaces, the `BotGearMgr` runtime plan and the verification plan.|
|`build-trinitycore.sh`|Adds `--no-patches` and `--print-plan`; preflights the series before compiling and detects a working tree that already carries the framework (no double `git apply`); warns when local `master` is not `origin/master`.|
| `update-trinitycore.sh` | Fast-forward guard + `origin/master` patch preflight; `--no-patches` passthrough; reports/rebase (`--rebase-bots`) the local `bots` dev branch. |
|`local_sql_fixes/cpp/work.sh`|Hybrid workflow: `start` (branch seeded one commit per patch), `status`, `rebase` (fetch + rebase onto `origin/master`), `publish` (re-export `patches/` with stable names/numbers, verify against `master`), `finish` (back to `master`), `log`.|

### Flow (what the framework does)

1. `World::SetInitialWorldSettings()` calls `sBotMgr->Initialize()`, which loads the guide
   routes and rotations, then `sBotPoolMgr->Initialize()`: the persisted roster is loaded,
   the bot characters of the shared Battle.net account are adopted into it, and — when
   `Bot.AutoLogin.Min`/`Max` configure a pool — the missing bots are created and up to
   `Max` of them are logged in. With the pool inactive but `Bot.Enabled=1`, `SpawnTestBot()`
   logs in the single `Bot.Test.CharacterName` bot instead.
2. `CreateBot()` → `EnsureBattlenetAccount()` (creates `Bot.Test.Email` + its first game
   account if needed), `EnsureBotGameAccount()` (reuses the character's account or an empty
   one, else creates a new `<bnetId>#N` game account), then `EnsureCharacter()`. Every bot
   this creates — like every bot `.bots create` creates — is registered in the persisted
   roster (`character_bot_roster`).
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
6. `BotMgr::Update()` (called from `World::Update()`, before `sMapMgr->Update()`) first ticks
   `sBotPoolMgr->Update()` — the roster reconcile: relog an enabled bot whose session is
   gone, log out a bot the roster disabled, tear down and retry a login that never produced
   a player (parking the bot after repeated failures) — and then attaches a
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
| `Bot.Enabled` | `0` | Start the bot framework on world startup. Starts the auto-login pool (see `Bot.AutoLogin.*`), or the single `Bot.Test.CharacterName` bot when the pool is inactive. The live `configs/worldserver.conf` sets `1`. |
| `Bot.AutoLogin.Min` | `0` | Size of the auto-login pool (patch 0035): at startup the framework creates bots (random `NameGen.db2` names, `Bot.Test.Race/Class/Gender/UseNPE`) until the persisted roster holds `Min` enabled bots, then logs in up to `Max`. Live config: `20`. |
| `Bot.AutoLogin.Max` | `0` | Most bots the pool keeps online. `0` = no cap (every enabled roster bot comes up). Both `0` leaves the pool inactive and keeps the single-bot `Bot.Test.CharacterName` path. Live config: `40` (the 20 enabled bots come up; the cap allows growth). |
| `Bot.Test.Email` | `bot@bot` | Shared Battle.net account owning all bots (each bot gets its own game account under it). Its characters are adopted into the roster at startup. |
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
| `Bot.AutoSell.Enabled` | `1` | Simulate a vendor sale for a bot with no vendor to visit (patch 0062): everything the bot carries that the gear advisor would not wear — not an upgrade for its slot, and not an upgrade it will be able to wear at a higher level — is destroyed and its vendor sell price credited. Quest/key/protected items, heirlooms and containers are never sold and worn equipment is never touched. `0` leaves loot the bot cannot carry on the corpse. |
| `Bot.AutoSell.Interval` | `60` | Seconds between "sell what the advisor does not wear" sweeps (`BotAI`, patch 0062), run after the gear pass so anything the advisor wants is already worn. This is what keeps the money accumulating instead of waiting for a full bag. `0` keeps only the sale made when a loot needs the room. |
| `Bot.AutoSell.MaxQuality` | `1` | **Fallback only**: the ceiling used when the gear advisor cannot judge the bot (`bot_gear*` not loaded, or no ruleset for its class/spec). With advisor data loaded the quality of an item plays no part — it is sold because the advisor would never wear it. `0` = Poor, `1` = Common, `2` = Uncommon, ... |
| `Bot.Avoid.Hazards` | `1` | Walk the questing bot out of harmful ground effects (persistent area auras and creatures with damaging periodic-trigger auras). Positive ground effects are ignored. |
| `Bot.Travel.Enabled` | `1` | Execute the picked travel mode when starting it needs an action (patch 0051). The only such mode is the **hearthstone**: when the destination is at least 100 yd closer to the homebind than the bot, item **6948** is carried, the spell history is ready (`SpellHistory::IsReady`, i.e. a charge is available) and the priced trip beats the walk by more than 60 s, the bot casts it and walks on from its homebind. At most one attempt per guide step. `0` leaves bots walking everywhere and only prices the modes. |
| `Bot.Travel.Taxi` | `1` | Execute a flight (taxi) when it beats walking (patch 0057). The bot walks to the nearest flight-master node of its faction, learns the route's nodes on its taximask (what the flight master's gossip window would have taught it) and starts the core's own flight (`Player::ActivateTaxiPathTo` with no flight master - no known-node, level or distance check, only a route and the fare). Chosen when it beats the walk by more than 30 s; a guide step marked `|noway` must not be walked at all, so there any ready mode is taken and a hop with no mode left is recorded in the ledger as `no_travel_mode`. `0` prices the taxi but never flies it. |
| `Bot.Travel.Portal` | `1` | Use a portal gameobject when it beats walking (patch 0060). The index is built from the world DB: every spawned gameobject of type `SPELLCASTER` whose spell actually teleports (a `TELEPORT_UNITS` effect with a `spell_target_position` row) and whose destination is a world map. The bot walks to the portal that lands on the destination's map, runs the `GameObject::Use` a client's click ends in and continues from the landing — including across maps. Chosen when it beats the walk by more than 20 s, or when walking is impossible. `0` prices the portal but never uses it. |
| `Bot.Travel.Transit` | `1` | Ride a boat/zeppelin/tram when it beats walking (patch 0061). Routes come from the core's own transports (the `transports` table + the transport path the core builds); the docks are the path's STOP nodes with the scheduled arrival/departure the core computes per segment, so the wait is priced from the transport's own cycle timer. The bot walks to the pier, waits, boards (becoming a passenger the transport repositions every tick — a cross-continent route teleports it along) and steps off at the landing pier. Chosen when it beats the walk by more than 30 s, or when walking is impossible. `0` prices the transit but never boards. |
| `Bot.Travel.Estimates` | `1` | Price the candidate travel modes (walk / mount / hearthstone / taxi / portal / transit) in seconds for every guide travel target and log the estimate next to the step (debug level `bots`, `BotTravelMgr`, patch 0043). **Estimation only** — no mode is executed by this switch, so the prices can be compared with what the bot does. Walk/mount = the mmaps path over the bot's own run speed (mount = ×1.6 plus a 2 s mount-up), hearth = the spell's cast time plus Zygor's 55 s price plus the walk from the homebind, taxi = the walk to the flight master + the flight over the core's taxi graph + the walk from the landing, portal = the walk to the gameobject + a 10 s portal price + the walk from the landing, transit = the walk to the pier + the wait from the transport's own cycle + the ride over the core's scheduled dock times + the walk from the landing pier. A destination on another map reports `DifferentMap` for the modes that cannot cross. `0` disables the estimate and its line. |
| `Bot.Questing.Debug` | `0` | Explain why a guide step cannot proceed — which accept check failed (`ExplainAcceptFailure`), a kill target that is not a quest objective, the quest's objective total while killing, turn-in/objective fallbacks — once per step and reason. Diagnostic only. **(patch 0023)** |
| `Bot.Questing.LogProblems` | `1` | Record the structural quest defects a bot hits in `characters.bot_problematic_quests` (one row per distinct defect, `occurrences` counted up; the first sighting also logs an error, repeats only at debug level). Correct skips (class/race variants, already-rewarded content) are never recorded. `0` keeps the error lines but turns the persistence off. **(patch 0036)** |
| `Bot.Questing.MaxTargetLevelDelta` | `3` | How many levels above the bot a kill/collect/objective step's *target creatures* may resolve to and still be fought. The level compared is the one the core will use for this bot (`Creature::GetLevelForTarget`: the target's content-tuning band, resolved through **this bot's own Chromie Time `CtrOptions` flags**, clamped into the bot's level) - *not* the spawn's own level, which is its band's max and makes every creature of a 10..30 zone "level 30". A band the bot sits inside therefore resolves to its own level and is fought as before; only a band that *starts* above the bot refuses. A refused objective step of an incomplete quest is given up for the route pass (ledger reason `step_target_too_high`) and its steps are skipped as a unit; any other step is skipped. `step_kills_bot` (the death counter) stays the last resort. **Inert for a bot in Chromie Time** - the era's redirect gives every open-world tuning a band that contains the viewer (`tuning 18 -> 3011, band [10..90]`), which is also why the live `step_kills_bot` rows are *not* a level gap. Negative = off. **(roadmap item 101)** |
| `Bot.Rotation.Enabled` | `1` | Execute the bot's class ability rotation (patch 0013). The ordered spell list is compiled from Blizzard's Single Button Assistant data into `characters.bot_rotation`. `0` leaves bots on auto-attack only. |
| `Bot.Rotation.LearnSpells` | `1` | Teach a bot the spells of its selected rotation. Bots never use the talent/spec UI, so without this they know no abilities at all. |
| `Bot.Rotation.Debug` | `0` | Log every successful rotation cast, the first failed attempt per `(bot, spell)` (both at debug level) and why the rotation is idle for a bot — `no rotation spec`, `spec has no steps`, `casting/channeling`, `out of combat (every step requires it)` — once per bot + reason per level. Used when tuning `bot_rotation_condition` and when a bot "just stands there". |
| `Bot.CorpseRecovery.Enabled` | `1` | Bring a dead/ghost bot back to life at full health after a short delay, clearing its corpse/ghost flag. Runs for every bot, whatever its goal. |
| `Bot.AutoRepair.Enabled` | `1` | Simulated free repair of a bot's equipment. Bots have no vendor to visit, so damaged items are restored to full durability; without it a weapon breaks and the bot silently loses its weapon abilities. |
| `Bot.AutoGear.Enabled` | `1` | Run the autogear advisor: score the items a bot carries against its rotation spec's compiled Zygor weights and equip the best candidate per slot (patch 0041). `0` leaves the equipment untouched. |
| `Bot.AutoGear.MinQuality` | `1` | Lowest item quality the advisor may equip (`0` = Poor, `1` = Common, `2` = Uncommon, ...). |
| `Bot.AutoGear.SellReplaced` | `1` | Auto-sell the item a swap replaced (through the simulated vendor sale) instead of keeping it in the bags. |
|`Bot.ChromieTime.Expansion`|`df` (dist and live)|The Chromie Time (Timewalking Campaigns) timeline every bot without one is put into once it is old enough for one (patch 0066) — an era (`classic`, `tbc`, `wotlk`, `cata`, `mop`, `wod`, `legion`, `bfa`, `sl`, `df`), a `UIChromieTimeExpansionInfo` record id (`.chromietime list` prints this client's), or `0`/`off` to leave bots out. A bot that already carries a timeline (an explicit `.bots chromietime`, a restored row) is not touched, so the command stays authoritative for one bot while the policy covers the pool. Re-read every 30 s, so `.reload config` reaches it. The live config uses `df`: at level 60 the same Elwynn quests report quest level 60 / 8150 XP in it and level 30 / 410 XP without. The **fill matches a wait's era per bot** (patch 0129, roadmap item 100, the user's decision 2026-09-27): a bot seated for a real player's wait is moved into the timeline whose mask covers the *target dungeon's* expansion just before its own `JoinLfg`, and put back when it leaves the finder; only a bot whose live timeline is the policy's (or one this manager moved for a wait) is moved — an explicit `.bots chromietime` is never moved — and a bot with no timeline is never given one. A post-move `GetLockedDungeons` re-read puts the timeline back and passes the bot over when the era was not the lock, and **every path that drops the assignment carrying the restore record puts the timeline back first** (the stale-claim clears, the no-longer-in-the-finder sweep, a torn-down run, logout) or the bot would sit in the dungeon's era for ever and read as an operator's explicit choice. `.bots dungeon plan` prints `(timeline N first)`; `.bots dungeon status`'s era column shows `6 (back to 5)`.|
| `Bot.Bags.ItemId` | `240161` | The container each bot is given at creation and topped up at login (`240161` "Sunfire Silk Backpack" is the largest this client ships - 38 slots - and has no level, class, race or skill requirement; must be an `INVTYPE_BAG` container of subclass `CONTAINER`). An already-bagged bot is never given duplicates (patch 0137). |
| `Bot.Bags.Count` | `4` | How many of `Bot.Bags.ItemId` a bot carries (four 38-slot bags by default). |
| `Bot.Combat.RangedDistance` | `25.0` | The furthest a ranged damage bot holds from its victim when it fights (in yards; the band is this down to a fraction of it, so the bot drifts inside rather than standing still). Healers use Bot.Heal.Range instead, and a tank or melee specialization ignores both and closes to melee.  Default: 25.0 |
| `Bot.Retreat.Distance` | `40.0` | How far (in yards) from the attackers' centre the bot walks to break contact. The walk is re-aimed along the same direction while the mobs keep chasing, so this is the gap the bot keeps opening, not a destination it has to reach.  Default: 40.0 |
| `Bot.Retreat.SafeRadius` | `30.0` | How far (in yards) a retreat destination must be from every creature that was on the bot before the retreat will settle there. The log line names it when no such place is found.  Default: 30.0 |
| `Bot.Retreat.MaxCycles` | `3` | How many times one quest step may break contact and re-engage before the step is left to its watchdog, so a fight the bot cannot win does not cycle for ever.  Default: 3 |
| `Bot.Retreat.ProgressYd` | `2.0` | How much closer (in yards) the bot must get to its retreat destination between ticks to count as making progress; below it the retreat re-chooses its line instead of resuming a blocked one.  Default: 2.0 |
| `Bot.Questing.EngageHealthPct` | `80` | The health percent below which a bot finishing one fight will not immediately open the next one - it rests first. 100 would always rest, 0 never does.  Default: 80 |
| `Bot.Questing.AbandonUnwantedQuests` | `1` | Roadmap items 125 and 151. A bot whose quest log fills up is refused by *every* accept at the core's last gate (`Player::CanAddQuest` -> `SatisfyQuestLog`, over `MAX_QUEST_LOG_SIZE` = 35 slots), so the route stalls at a giver it can walk to and cannot use. Two sweeps hand the slots back, both guarded so nothing the route still needs is ever dropped: 1. the quests the route pass has *given up on* (`State::GivenUpQuests`: the controller skips their steps but left them on the log) are always abandoned, whatever this setting says; 2. with this setting on, the quests the route can no longer use at all - absent from every step of its guide, so no accept, no objective step for a rewind and no turn-in (`RewindToUnfinishedQuest` scans the whole step list) can reach them - are dropped lowest-credited-objectives first (lowest quest id on a tie). This is the live shape: a bot's slots are mostly held by quests an *earlier* guide's give-up left behind, whose defect rows the ledger already holds. Sweep 2 runs on the bot's own clock, ten seconds apart, and drops *all* of its candidates at once (roadmap item 151) - not only while an accept is being refused and not one slot per accept, which is what let a fleet holding ~500 such rows give back three of them in twenty minutes. It records nothing in the ledger: nothing is blocked, so there is no defect to write; the `quest_log_full` row belongs to an accept that cannot be made and is what sweep 2's accept-time form records. Never dropped, either way: a quest a remaining step of the route names (unless this pass has already given up on it - the walk skips every one of its steps as a unit, so the slot is dead weight), the quest the current step is working on, a quest whose state a wanted successor is judged by (`PrevQuestID` / `DependentPreviousQuests` / its own `NextQuestID`), and one the core's own gate keeps (`QUEST_FLAGS_EX_NO_ABANDON_ONCE_BEGUN` with an objective complete). Each decision is one INFO line naming the quest and the reason; if nothing is droppable at an accept, the accept is skipped with the `quest_log_full` row instead of standing at the giver for the whole interaction budget. 0 leaves only the give-up sweep of (1): the dead weight then stays on the log, and a log legitimately full of quests the route still wants is skipped, not emptied by policy.  Default: 1 - (Enabled) |
| `Bot.Questing.MaxEngageCamp` | `2` | Roadmap item 126. How many *living, attackable* creatures may stand within `Bot.Questing.EngageDensityRadius` of a spot for the bot to open a fight there - the whole camp, whatever entry it is, not only the step's own spawn table. This is the other half of the item-107 gate: `Bot.Questing.MaxEngageTargets` counts the step's *own* entries at their spawn points and its own conf text has said since item 107 that "a camp's other mobs ... are not counted". Measured live over 4 h 13 min (264 death give-ups): 76 % of those windows had at least one attacking entry the spawn table never counted, 13 % of the named attackers had no spawn of their own entry within 100 yd of the bot (a patrolling or still-chasing mob), and only 2.8 % of the attacker entries were elite - so the deaths are ordinary local camps, not an elite or level problem. Critters and totems are not camp (they never join a fight). Countered per spot: the living count is the tie-breaker among the statically least crowded walk targets, and a spot over the limit is not opened until the honest fallback takes the fight anyway (refusing forever would stall the step). 2 refuses a fight of three or more (62 % of the measured death windows); 1 refuses a fight of two or more (90 %); 0 turns the measurement off, which is the "exactly as before item 126" control.  Default: 2 |
| `Bot.Questing.RouteLeaveGiveUps` | `2` | Roadmap item 118. Item 115 refuses a guide the ledger already records as killing bots *when a route is selected*, and the cursor-wins rule keeps a bot already inside one on it - so a bot parked in a zone that repeatedly kills it keeps dying there until the zone is closed by hand. This is the count of death give-ups the bot's *own* route pass may accumulate before it is abandoned: each give-up in it is a quest the pass gave up on because it killed the bot three times with no objective progress (reason `step_kills_bot` in the ledger). At or above the threshold the route is re-selected the way a *cursorless* bot selects one - so the ledger's bot-killer refusal, the content-level gate and the map preference all apply - and the persisted cursor moves to the guide that wins. Give-ups recorded for any other reason (a data gap, a declined quest, a missing prerequisite) are not counted: they are not a verdict on the route. Two is the smallest count the data supports: the ledger's smallest per-guide group is a *single* recorded killer quest (the "one bad step" shape, which must keep its cursor), every live bot the fleet's log shows parked in the fatal Classic zones (Northern Stranglethorn / Cape of Stranglethorn / Duskwood) accumulated two or more, and each give-up already costs three deaths plus the walk back. A single bad step therefore keeps the route, and a re-selection that hands the same guide back (the ledger records deaths in every guide the bot matches) leaves the cursor alone instead of churning. 0 disables the leave (the pre-item-118 rule: a persisted cursor always wins).  Default: 2 |
| `Bot.Avoid.CombatHazards` | `1` | Walk an in-instance party member out of the same harmful ground effects - and out of the front arc of a cone spell an enemy is casting at it - while it is *fighting*, not only while questing (roadmap item 139). A front arc is left *sideways*, never by running, so the avoidance cannot turn the bot into a kiter; the assist is only pre-empted while the effect lasts, and its enemy is kept. Positive ground effects and ally cones are ignored. 0 restores the pre-139 behaviour (the bot stands in whatever is cast at it) without disabling the questing half above.  Default: 1 - (Enabled) |
| `Bot.Dungeon.MaxLevelDelta` | `3` | How many levels above the *waiting human* a fill candidate may be before it is passed over. The dungeon's own level band (LFGDungeons.db2's ContentTuningID -> ContentTuning.db2 MinLevel..MaxLevel, the very band LFGMgr::GetLockedDungeons refuses a join with) is always required; this is the tighter bound for the party itself, because the instance's content is scaled to the party and a bot several levels above the human is not a valid Dungeon Finder match even though a leveling dungeon's band can span dozens of levels. The bound is one-sided on purpose: a bot *below* the human is scaled up by the content the way any retail LFG member is, and only the ones above trivialize the run for the human - or, when they lead it, put them in content scaled to the bot instead of to the player. Refused candidates are named with their reason in `.bots dungeon status` / `plan` (`passed:` lines). A negative value turns the bound off; the dungeon's own band is checked regardless.  Default: 3 |
| `Bot.Dungeon.StuckSeconds` | `60` | The stuck watchdog. A bot's LFG state can say DUNGEON while the bot is demonstrably not in that dungeon: LFGMgr::MakeNewGroup writes the state for the group and every member and saves it to `lfg_data`, so a run that ended while the server was down is resurrected at the next boot (GroupMgr::LoadGroups -> LFGMgr::_LoadFromDB -> SetupGroupMember) with its members standing on the mainland - in a group (which a fill candidate must not be) and in an LFG state (which it must not be either), so nothing ever picks them up again. The state is written a moment *before* the teleport lands, so the contradiction is tolerated for this many seconds and then cleared: a bot-only LFG group in that state is disbanded through the core's own path, and any other bot is only taken out of the finder. 0 clears the contradiction as soon as it is seen. The same grace covers a *real player's* contradicted dungeon claim, which is what the player's own client reads: a player whose LFG state says DUNGEON while they are in no LFG group and on a map that is not that dungeon's (the run's teardown never ran - only `Group::Disband` deletes a `lfg_data` row) has that state cleared, and the deserter aura (LFG_SPELL_DUNGEON_DESERTER) and random-dungeon cooldown (LFG_SPELL_DUNGEON_COOLDOWN) of the run that state claims are removed with it - the finder refuses a join while either is up, so without them the player is not queueable again and the fill cannot see them.  Default: 60 |

| `Bot.Spec.AutoAssign` | `1` | The specialization policy (patch 0187, item 178): a bot still on its class's `Initial` pseudo-spec takes a real **damage** spec, the class's least-represented one (class default on a tie), once, and never against an operator's `.bots rotation` pin. `0` leaves those bots on `Initial` (and therefore without talents). |
| `Bot.Dungeon.Goal.Enabled` | `1` | The dungeon goal (patch 0186, item 49): a bot whose LFG state is `dungeon` **and** which stands on that group's dungeon map runs the instance - the party's tank pulls packs of the instance's own creatures, the rest follow and assist, they loot, then advance. `0` keeps the pre-0186 behaviour (an in-instance party holds its route and follows whoever is there). |
| `Bot.Dungeon.PullRange` | `60` | The furthest the puller looks for a pack (yards). The nearest *eligible, path-reachable* candidate wins. |
| `Bot.Dungeon.PackRadius` / `Bot.Dungeon.MaxPackSize` | `12` / `3` | What counts as one pack: creatures within this radius of the chosen target, capped by the size - and capped by the engagement gate's own density rule (`Bot.Questing.MaxEngageCamp`), so a run never opens a fight the open world would refuse. |
| `Bot.Dungeon.PartyGatherRadius` | `30` | How close every other living member must be before the puller opens on the pack (the party marches as a group, not in a line). |
| `Bot.Dungeon.LootSeconds` | `4` | The loot window after a pack dies, in which every member loots corpses in range through the normal loot path. |
| `Bot.Dungeon.PackProbes` | `8` | How many of the nearest candidates the puller path-probes with the core's own `PathGenerator` before committing - a pack it cannot walk to is passed over (the Shadowfang Keep floor case). |
| `Bot.Dungeon.PullTimeoutSeconds` | `25` | The pull watchdog: a pull the puller never closes on is abandoned and the next pack is chosen, so a run cannot wedge on one mob. |
**A new `Bot.*` key must be added to *both* `worldserver.conf.dist` and the live `configs/worldserver.conf`.**
The live config is hand-maintained and had drifted from the `.dist`; several managers read config on the
hot path **by design** (they exist for `.reload config`), and `ConfigMgr::GetOption` logs
`Missing name X in config file ...` **once per call**, not once per boot. Patch 0080 reads four
`Bot.Dungeon.*` keys on the per-bot tick, so the live stack - whose file lacked them - wrote **125,016**
such lines in five minutes (plus `ExtendedAccountNameLengthLimit`). Appending the four keys
(`Bot.Dungeon.Enabled = 0`, `QueueWithoutPlayer = 0`, `DungeonId = 0`, `PartySize = 5`) and restarting
cleared it: two live samples afterwards show **0** warnings. A missing key is never silent - treat the
live config as part of the change, not an afterthought.

The bot's account is **not** a GM account and has no password special-casing: it is a
normal Battle.net/game account created exactly like `.bnetaccount create` would.

### GM commands (`.bots`)

Patch 0002 adds `src/server/scripts/Commands/cs_bots.cpp`, a regular TrinityCore
`CommandScript` (the same mechanism as `.ahbot` / `.server`), so bots can be driven at
runtime without editing `Bot.Enabled`:

```
.bots create <name|random> [race] [class] [gender]  # create a bot (own game account) offline
.bots login  <botname>                        # enable the bot in the roster + log it in
.bots logout <botname>                        # log the bot out and park it (roster: disabled)
.bots invite <botname>                        # invite the bot to your group (in-game only)
.bots goal   <botname> <goal>                 # set + persist the bot's goal (none|leveling|raiding|dungeoning|pvping)
.bots rotation <botname> [spec]               # show / set + persist the bot's rotation (auto|fury|arms|protection|...)
.bots gear   <botname> [<limit>]              # what the autogear advisor thinks of the items it carries
.bots problems [open|fixed] [<limit>]         # the quest-defect ledger (work list)
.bots problems fix <questId> <reason>         # mark a defect fixed
.bots problems decide <questId> <reason> <decision>  # set the defect's triage decision
.bots teleport <botname> <x> <y> [z] [map]    # put a bot at a position (online: teleport; parked: write the row)
.bots teleport <botname> <game_tele name>     # ... or at a `game_tele` target (`.tele` names)
.bots teleport <botname> quest <id>           # ... or at a quest's point of interest
.bots teleport <botname> creature <entry>     # ... or at the nearest spawn of a creature entry
.bots position <botname>                      # where the bot is NOW (live for an online bot)
.bots save   [<botname>]                      # flush the character row, so a DB read is trustworthy
.bots chromietime <botname> [<era|id>|off]    # the bot's Chromie Time timeline (online: applied live; parked: written)
.bots list                                    # pool state + active bot sessions (account, goal, rotation, frontier)
```

The name is resolved through the character cache and is **case-insensitive**
(`normalizePlayerName`); the character's game account, Battle.net account and email are
derived automatically. `create` allocates a **dedicated game account** for the bot under the
shared `Bot.Test.Email` Battle.net account (see below) and reports it; `login` enables the
bot in the persisted roster and reuses the same `BotMgr::LoginBot` path as the startup pool;
`logout` **parks** the bot (`character_bot_roster.enabled = 0`) and marks the session for
removal by `World::UpdateSessions()` (patch 0003), so the auto-login pool leaves it offline
until `.bots login`; `invite` runs the normal party-invite path (patch 0004); `problems`
reads and closes the quest-defect ledger (patch 0039, see *Quest-defect triage ledger*). `list` starts
with the pool state (`active, 5 enabled of 9 rostered, 5 online`) and then prints each
session's name, guid, game account, goal, rotation and route frontier
(`Human Starter@29/155`, patch 0034) plus its world state. `goal` persists the goal to
`character_bot_goal` (patch 0008; see *Bot goals*).

Access is gated by eight new RBAC permissions in the reserved **custom 1000+ range**:

| Permission | Id | Command |
|---|---|---|
| `RBAC_PERM_COMMAND_BOTS_LOGIN` | 1000 | `.bots login` |
| `RBAC_PERM_COMMAND_BOTS_LOGOUT` | 1001 | `.bots logout` |
| `RBAC_PERM_COMMAND_BOTS_INVITE` | 1002 | `.bots invite` |
| `RBAC_PERM_COMMAND_BOTS_CREATE` | 1003 | `.bots create` |
| `RBAC_PERM_COMMAND_BOTS_LIST` | 1004 | `.bots list` |
| `RBAC_PERM_COMMAND_BOTS_GOAL` | 1005 | `.bots goal` |
| `RBAC_PERM_COMMAND_BOTS_ROTATION` | 1006 | `.bots rotation` |
| `RBAC_PERM_COMMAND_BOTS_PROBLEMS` | 1007 | `.bots problems` |
| `RBAC_PERM_COMMAND_BOTS_GEAR` | 1008 | `.bots gear` |
| `RBAC_PERM_COMMAND_BOTS_TELEPORT` | 1009 | `.bots teleport` |
| `RBAC_PERM_COMMAND_BOTS_POSITION` | 1010 | `.bots position` |
| `RBAC_PERM_COMMAND_BOTS_SAVE` | 1011 | `.bots save` |
| `RBAC_PERM_COMMAND_CHROMIE_TIME` | 1012 | `.chromietime` |
| `RBAC_PERM_COMMAND_BOTS_CHROMIE_TIME` | 1013 | `.bots chromietime` |

All fourteen are linked to role **192** (`administrator`), which
`rbac_default_permissions` maps to security level **3** (`SEC_ADMINISTRATOR`) only. The
rows are installed by `sql/updates/auth/master/2026_09_23_01_auth.sql` (login/logout),
`.../2026_09_23_02_auth.sql` (invite), `.../2026_09_23_03_auth.sql` (create/list),
`.../2026_09_24_00_auth.sql` (goal), `.../2026_09_25_00_auth.sql` (rotation),
`.../2026_09_25_01_auth.sql` (problems), `.../2026_09_25_02_auth.sql` (gear) and
`.../2026_09_25_03_auth.sql` (teleport/position/save), applied
by the worldserver auto-updater, so a GM level 3 account gets the commands while lower
GM levels do not.

### Quest-defect triage ledger (`bot_problematic_quests`, patch 0078)

Patch 0078 adds the ledger's triage **`Decision`** column and the vocabulary for it:
`VARCHAR(32) NOT NULL DEFAULT 'undecided'`, documented in
`sql/updates/characters/master/2026_09_26_03_characters_bot_problem_decision.sql`. The vocabulary is
owned by `BotMgr::IsKnownProblemDecision`: `undecided` (default), `not_a_defect`, `bot_gap`,
`data_gap`, `route_artifact`, `needs_recheck`, `wont_fix`. `fixed` is unchanged in meaning and
deliberately reserved for a defect a shipped fix actually removed; a decision never touches it.

A decision is set with `.bots problems decide <questId> <reason> <decision>` (case-insensitive,
stored canonically, applied to every observed variant of a defect); `.bots problems` prints the
column and a `By decision:` summary next to its `By reason:` one.

The 2026-09-26 pass over the live ledger took it from **646 open rows to 482 open / 185 fixed**, and
over the open rows the distribution is `route_artifact` 204, `undecided` 205, `data_gap` 24,
`not_a_defect` 23, `bot_gap` 20, `needs_recheck` 6. The rules of that pass:

* `no_drop_source` 2 and `no_starter` 34 closed as fixed - the shipped world fix / the DB relation
  now exists.
* `not_takeable` / structural 22 closed - patch 0067 moved that classification to its own
  `quest_declined` reason.
* `prereq_missing` 106 closed - the prerequisite named in the detail is rewarded by at least one
  character now.
* `quest_declined` 19 plus four Exile's Reach condition-gated quests marked `not_a_defect`.
* live `reward_rejected` and `quest_item_missing`, plus the `prereq_missing` whose prerequisite sits
  COMPLETE, marked `bot_gap`.
* live `prereq_missing` marked `route_artifact` (prerequisite incomplete, or none but obtainable).
* no-starter relations marked `data_gap` (stale) or `needs_recheck` (live).
* everything else deliberately left `undecided`.

**Verified end to end on the live stack (2026-09-26, after the promote).** `bots problems` prints the
decision column and its `By decision:` line — `bot_gap 9; data_gap 12; needs_recheck 3; not_a_defect 7;
route_artifact 97; undecided 72` (a 200-row listing cap, by design, so the per-decision counts cover the
first page only) — and `.bots problems decide 26209 objective_no_credit bot_gap` answered *"is now
'bot_gap' (fixed is unchanged)"*, with the DB confirming all three observed variants of that
`(quest, reason)` pair moved and the unrelated `objective_unhandled` row left `undecided`. The live
table is now **669 rows / 484 open** (the two rows recorded since the pass); `fixed` stayed 185.

Why the ledger's old "hottest first" ranking misled: `occurrences` is cumulative and `fixed = 0` only
means nobody closed the row, so ranking by hits put *resolved* defects first - quest 26569's 743 hits
stopped at 08:55 the day its world fix landed, and its newest rows show progress (4 of 5 items
collected). Recency is the honest live signal: 186 of 645 open rows had been seen in the preceding 3
hours.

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
  841 guides / 147,862 steps at the time; the same steps now come out as **645 guides** after a
  later re-import collapsed the variant keys, and since patch 0064 *every* one of them is a
  selectable route - see *Guide selection: every compiled guide is a candidate*) into
  `characters.bot_guide_step`;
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

**Target-side gap (found here, fixed in patch 0037).** The same defect class on
the *target* side: a *negative* spell with no row was re-cast on a victim that
already carried its debuff (live: `Morlune` re-applied Vampiric Touch `34914`
eleven times in a row, then Shadow Word: Pain `589`). Patch 0037 gives
`DefaultGatesPass` the symmetric gate: a spell that keeps a **periodic damage /
leech aura** on its target is only re-applied when that aura is within
`DOT_REFRESH_WINDOW_MS` (3 s, capped at a quarter of the aura's own duration) of
falling off. Measured live on the shipped image (Morlune, shadow priest 11,
fighting Elwynn murlocs): one `34914` per aura lifetime and no per-tick re-cast,
against 48 casts of `34914` on one training dummy before the fix.

Two wrong turns are worth recording, because the obvious test does not work:

* *"the spell has no direct damage effect"* is **wrong on this branch** — the
  first cut of the gate used it, and it exempted exactly the spells that needed
  it. A temporary `DefaultGatesPass` diagnostic (spell effect signature per
  attempted step, since removed) showed the real data:
  `34914` = `[APPLY_AURA, APPLY_AURA, 30, SCHOOL_DAMAGE]`,
  `589` = `[SCHOOL_DAMAGE, APPLY_AURA, 30, APPLY_AURA]`,
  `335467` = `[HEALTH_LEECH, APPLY_AURA, APPLY_AURA]` — modern retail DoTs carry
  an initial hit as well, so "has a direct hit" does **not** mean "cast for the
  hit".
* classifying by the *periodic* aura keeps real damage abilities out of the gate:
  Thunder Clap's/Whirlwind's slow is not periodic, so they keep firing (verified
  live: monk `Nolen` still spams Tiger Palm `100780` / Blackout Kick `100784` on
  the same murloc, and the shadow priest still cycles `8092`/`15407`/`263165`).
  A step with a hand-authored `bot_rotation_condition` row is not gated at all.

The `bot_rotation_condition.target_aura_missing` column remains the surgical
alternative for a spell whose cadence needs something other than "refresh near
expiry" — the default gate is the class-wide floor, not a replacement.

**Race note (re-confirmed):** `.character level <bot> <n>` is an **async** DB
write, so issuing it in the same console batch as `.bots login <bot>` loses the
level (Morlune came up at level 6 and had to be re-levelled with the bot offline
and the UPDATE committed first). Same class of bug as the documented
goal/rotation `REPLACE` race.

### ClassCodex condition drafts (2026-09-25, roadmap item 2)

The Single Button Assistant data the rotation compiler consumes is a *damage* priority list
with no gates and no utility, so the condition layer is filled by hand. The client also ships
**ClassCodex** (`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`), which holds, per class →
spec → hero-talent variant → situation (`single-target`, `aoe`, `pvp`, openers), an ordered
list of priority steps written for humans:

```
"Cast {184367} with more than 100 Rage or if {184361} is not active"
"Keep {34914} and {589} active at all times."
"Cast {32379} if any pet is active or the target is below 20% health."
```

`tools/rotation-compiler/compile_classcodex.py` (new tool, `lua`-based extraction) turns that
prose into a **reviewable SQL draft** — `build/rotation/classcodex_conditions_draft.sql`, with
every row carrying its source text, plus `classcodex_report.txt` (per spec: steps seen, rows
drafted, and every step it refused to map with the reason). Nothing is auto-applied.

The guards are what make the draft trustworthy; each one exists because the naive mapping
produced a *silently broken* row:

* only **instructions** are mapped (`Cast`/`Use`/`Keep`/... at the start) — the corpus also
  holds notes like *"12+ targets: threshold for manually DoTing targets"*, which must not
  become a cast condition;
* a rule only fires when the prose says **whose** aura/health/power it is (self vs current
  victim); the bare `{X} is not active` form is mapped to the self side and reported;
* **hero-talent steps are skipped** (97 of 115 steps in the warrior Fury list carry
  `heroRequired`; bots have no hero talents);
* a gate on the spell's **own** aura is dropped as self-defeating (*"Rip requires Rip active on
  the target"* would gate spell `1079` on aura `1079`, i.e. never fire);
* a row is only emitted for a spell that is in that spec's compiled `bot_rotation` list;
* **"Keep {X} active" is never drafted**: that is DoT upkeep, which the engine's default gate
  already handles (patch 0037 refreshes a running DoT near expiry), and a
  `target_aura_missing` row would be *worse* — it would wait for the aura to fall off
  completely;
* `--safe-only` keeps only the gates that hold for a **talent-less** bot (resource threshold,
  execute range, cleave count).

That last point is the hazard worth knowing about this data: the prose describes a *talented*
character, so a proc/aura gate ("Cast X with a Y proc") can **silence** an ability for a bot
that never gets the proc. Those rows stay review-only; the first reviewed result committed to
the hand-authored layer is Shadow Word: Death's execute gate for the shadow priest
(`target_hp_max = 20`, which both the single-target and AoE lists agree on), in
`local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql`.

Run it with `tools/rotation-compiler/compile_classcodex.py [--safe-only] [--situation aoe]
[--spec 258] [--show-steps]`; the tool is documented in
[`tools/rotation-compiler/README.md`](tools/rotation-compiler/README.md).

### ClassCodex → the compiled rotation (2026-09-25, roadmap item 2's second half)

The draft is the review input; this is what the review *did*. Two things were wrong with the
reader (both fixed in `compile_classcodex.py`, see the tool README's *What the reader gets wrong*
table): a step that is nothing but a spell id (`{47568}`, `{49020}`, …) was not read as an
instruction — the whole Frost DK / Devastation / Beast Mastery / Assassination / Windwalker
lists were invisible — and *every* `{id}` in a step was treated as a spell the step names, so
`"Cast {391528}. Always line up with {106951} and {5217}"` drafted three rows, two of them for
spells the step merely requires. With those fixed the draft is 16 rows / 0 false positives
(was 21 rows including the bogus ones), and a passive id in a `Cast` line (`{228264}` Voidform)
is classified instead of drafted.

**The one automatic, safe improvement: the SBA list is not situation-aware.** Blizzard's list
is one order for every situation, so several specs list an AoE spell ahead of their
single-target fillers, and the engine's "cast the first step whose gates pass" walk then used
it on one mob. ClassCodex ships a **separate list per situation**, so "the AoE list names it,
the single-target list does not" is a derivable cleave gate:

| spec | step | gate |
|---|---|---|
| 64 frost mage | `190356` Blizzard | `min_targets 2` |
| 251 frost death knight | `207230` Frostscythe | `min_targets 2` |
| 103 feral druid | `285381` Primal Wrath, `213764` Swipe | `min_targets 2` |
| 262 assassination rogue | `1247227` Crimson Tempest | `min_targets 2` |
| 1467 devastation evoker | `357211` Pyre | `min_targets 3` ("on everything 3 targets or above, switch to `356995` at 2") |

They live in `local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql`
(scoped `DELETE`s, idempotent, re-applied by the worldserver updater and by
`import-rotations.sh`). Verified live with a controlled A/B on the frost mage: parked on a
single `Bandit`, `205021 Ray of Frost` and the self buffs only, **no** `190356`; teleported into
a murloc camp with five spawns inside 12 yd, `190356` **×4** on the pack (plus `116` Frostbolt
×8, `84714` Frozen Orb, `45438` Ice Block).

**Two codex steps were carried as steps, not gates.** `CLASSDEX_EXTRA_STEPS` in
`compile_rotations.py` inserts a spell immediately *before* the button it upgrades;
`local_sql_fixes/characters/2026_09_25_04_...` gates it. The only entry is havoc's
`210152` Death Sweep and `201427` Annihilation — the codex's *"Cast {210152} / {188499}"* and
*"Cast {201427} / {344862}"*, i.e. the same buttons the client swaps to in demon form. Three
live rounds were needed and each one corrected a wrong assumption:

* gating on the cast spell's own id (`191427`) never fired: the demon form is the **transform
  aura 162264** (`spell_dh.cpp`: `SPELL_DH_METAMORPHOSIS_TRANSFORM`, applied by the 191427
  dummy). With `162264` both steps are reached, and `rotation cast spell 210152 on 'Murloc'`
  landed in a Meta window;
* the steps were also **power-gated** (`min_power` 35/40) after both were attempted and refused
  with `SPELL_FAILED_NO_POWER` (108): a demon form holding less Fury than the button costs can
  only fail the cast, while a clean skip lets the engine fall through to the base form in the
  same tick;
* the test also exposed a **data** gap for the spec: a level-20 havoc DH's only Fury builders
  are Immolation Aura and Felblade, because *neither* the SBA list nor the codex entry names
  **Demon's Bite** — a havoc bot is Fury-starved by the data, not by the engine.

**Deliberately not carried** (reviewed, with the reason recorded in `compile_rotations.py` so
the next pass does not redo it): the codex's remaining steps all need a gate the layer cannot
express yet — an **aura stack count** (`199786` Glacial Spike needs 5 Icicles, `30455` Ice Lance
2 Fingers of Frost), a **timer** (`470057` Voltaic Blaze when Flame Shock has ≤6 s), or a
**proc provider** the bot may not have learned (`433082` Slicing Winds, `198590` Drain Soul,
`431044` Frostfire Bolt). Appended behind an always-ready filler they are dead data; put in
front they *replace* a working filler with a talent the bot does not have. `232670` "Shadow
Bolt" is the same spell the list already ships as `686` (a duplicate, not a gap), and the
retribution/windwalker hero-talent steps (`383327` Final Verdict, `406647` Templar Slash) are
unusable by a bot with no hero talents. The next concrete step for item 2 was therefore a
`self_aura_stacks` column (plus learning a spec's proc passives, the patch-0042 trick), not more
drafts.

**The stack half shipped (2026-09-26, patch 0069).** `bot_rotation_condition` has
`self_aura_stacks` / `target_aura_stacks` (0 = the old presence-only behaviour, so every existing
row is unchanged), the two aura gates compare `Aura::GetStackAmount()` against them, and a gate
that *withholds* a cast says so once per bot + spell per level
(`rotation spell 30455 waits for 2 stack(s) of its own aura 44544 (has 1)`) — a stack gate is
otherwise indistinguishable from an ability that never fires. The first reviewed row is frost mage
**Ice Lance** (`local_sql_fixes/characters/2026_09_26_00_characters_bot_rotation_stacks.sql`):
spec 64, spell 30455, **2 stacks of aura 44544** (Fingers of Frost — the aura, not the `112965`
passive the prose names, and a *stack* count and not a charge count because 44544's
`SpellAuraOptions` is `CumulativeAura 2 / ProcCharges 0`). The placement half applies with it:
`PRIORITY_OVERRIDES` moves 30455 from index 6 to index 2, i.e. behind only the interrupt and the
defensive, because a proc consumer that sits behind the fillers is never reached — exactly the
shadow `SW:D` lesson. `compile_classcodex.py` now drafts stack gates from the prose ("you have N
stacks of {id}", self side only; a target-side count is reported instead of guessed).

Nothing else from the codex became expressible: this tree has **no Icicles/Freezing code at all**
(the sibling `stefalwow` tree does), so a Glacial Spike (5 Icicles) or Freezing-stack row would be
dead data; the unlearned proc providers stay open on item 2 (the **timer half** followed as patch 0100 -
`self_aura_remaining_max_ms`/`target_aura_remaining_max_ms` plus the spec-263 Voltaic Blaze/Flame Shock
row; see *Aura timer gates*).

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

**The runtime shipped (patch 0041, roadmap item 4): `BotGearMgr`.** It loads the rulesets and
the two Zygor-key maps (`53 ruleset(s), 565 stat weight(s), 21 item type(s), 16 stat key(s)`),
scores a carried item for the bot's rotation spec (stats read from the item instance,
armour/DPS at the ruleset's `ARMOR`/`DAMAGE_PER_SECOND` weight else `white_score_weight`,
sockets, and the armour-type level grace), validates usability (mapped type, the positive
min-level limit, the negative tolerance limit, core `CanUseItem`, uniqueness, heirloom and
quest-item protection) and equips the best candidate per slot, best score first, at most one
item per slot per pass.

The move sequence is the core's own, from `HandleAutoEquipItemOpcode`: `CanEquipItem` (with
`swap`, so a full bag refuses the change up front) → `RemoveItem` the candidate out of its bag
→ `EquipItem` → `StoreItem` the replaced item into that bag slot. `EquipItem` alone only applies
the mods and visuals and *leaves the item in the bag*, which is why the first live run equipped
the same cloak on every pass (`score 0.0 > 0.0`, five times) - the manager now logs two decimals
because the Zygor armour/stamina weights are intentionally tiny (`ARMOR 0.01`, `STAMINA 0.01`).

Hooks: `BotLootMgr::LootCreature` (immediately after a loot), `BotAI::UpdateAI` (a 5 s
catch-all, which also covers login and level-up), `BotMgr::Initialize` (`Load`) and
`BotMgr::LogoutBot`. `Bot.AutoGear.Enabled` / `MinQuality` / `SellReplaced` gate it and
`.bots gear <botname> [<limit>]` (RBAC 1008, `sql/updates/auth/master/2026_09_25_02_auth.sql`)
prints the verdict for every carried item.

Verified live (2026-09-25): `Bot 'Levelbot' equipped MACE (item 781) in slot 15: score 5.1 >
3.4`, with `character_inventory` holding the mace in slot 15 and the replaced item back in a bag
slot; a granted cloak (`11475`) filled the empty back slot *once* and stayed there;
`.bots gear` refused real loot by type (a frost mage: `MAIL is not usable by this class/spec`,
`TH_AXE ...`; a holy paladin: `MISCARM ...`) and refused non-equipment (`not equippable`:
Hearthstone, a sack, water, a gem). `RestartCount = 0`.

**Weapon slots, the off hand and quest rewards (patch 0054, 2026-09-25).** Item 4's residual.

*Weapon slots are the core's now.* `GetCandidateSlots` mirrors the addon's `get_slots_by_type`
+ `GetValidSlots` — the candidate slots are a property of the *item* — and `GetTargetSlot` asks
`Player::FindEquipSlot` which of them this *bot* may use, so dual wield, Titan's Grip, "another
two-hander is in use", a shield/holdable off hand and the class/level rules are the core's
rather than a second implementation. Fixed by that: a modern ranged/relic weapon goes to the
**main** hand (the old mapping named the ranged slot this client no longer has, which
`CanEquipItem` always refuses, so a bow could never be equipped) and a thrown weapon to the off
hand; the addon's weapon exceptions are implemented (rogue subtlety's non-dagger one-handers and
rogue-outlaw / enhancement-shaman daggers are off-hand weapons, the latter also main-hand below
10/20); and `CanDualWield` now mirrors `CanPlayerDualWield` exactly — the level-10 gate plus
Fury's Titan's Grip from 14. A one-hander is no longer offered the off hand while a two-hander
occupies the main hand (`EQUIP_ERR_CANT_EQUIP_WITH_TWOHANDED`; `FindEquipSlot`'s explicit-slot
path does not model it).

*`EnsureOffHandAbility` is what made the off hand work at all.* The core gates it on
`CanDualWield` / `CanTitanGrip`, which the Dual Wield passive and the Titan's Grip talent set
(`SpellEffects::EffectDualWield` / `EffectTitanGrip`) — and a bot never learns either (no talent
UI, and neither is a rotation step), so `Player::FindEquipSlot` refused the off hand outright and
the whole slot went unused. The advisor's own class/spec/level table now grants the two flags
(idempotently, from the 5 s gear tick and every equip pass). Titan's Grip is granted *without*
the talent's damage penalty — a bot has no talent to pay it with, the same "the bot has the
talent" model as the free repairs and the virtual vendor.

*Quest rewards are picked, not taken.* `BotGearMgr::PickBestQuestRewardIndex` scores every item
choice of the quest with the same scorer the equip path uses — a temporary item created in
`ItemContext::Quest_Reward`, the context `Player::RewardQuest` hands the reward out in — and
`SendQuestReward` takes that index instead of always index 0: a socket-less bot never sees the
reward list, so it used to take a cloth glove over its own armour type. The first item choice
stays the fallback (advisor not loaded, nothing scorable) and the pick is logged:
`Bot 'X' picks reward N of M for quest Q: item I`.

Verified live:
```
Bot 'Levelbot' equipped TH_SWORD (item 2204) in slot 15: score 33.10 > 6.96   (main hand)
Bot 'Levelbot' equipped TH_SWORD (item 2204) in slot 16: score 33.10 > 0.00   (off hand - Titan's Grip, twice)
Bot 'Everard' picks reward 1 of 2 for quest 46: item 4476                     (order injected reversed)
```
A level-14 Fury warrior took a two-hander in **both** hands — the off hand was refused outright
before the fix — and a frost mage, with the injected choice order reversed (2H sword first, its
cloth robe second), took the *second* choice: the old code always took the first. The same quest
with the robe first picked index 0, so the pick is score-driven, not positional. `.bots gear`
also refused a `SHIELD` for Fury and accepted a `CLOTH` item at the ruleset's grace
(`score 2.47`, slot 6 = legs).

The ranged/relic mapping is code-verified only: it is `Player::FindEquipSlot`'s own answer and
the pool has no hunter to observe a bow with. The verification's injected items (two loot
tables, one quest's reward choices) were removed again and reloaded; the pool is back at 5/5 and
the rogue created for the test is parked (`Dallin`, guid 17).

### Quest reward selection: Zygor's rule, its reason, and what the ledger's stalled quests really hit (patch 0082, 2026-09-26, roadmap item 59)

**What the addon actually does.** The reward auto-select is *not* in `Item-Upgrades.lua`: it is
`QuestItem:GetQuestRewardIndex` in **`Item-Quest.lua:79-121`**, driven from `QuestAutoAccept.lua:239-262`
(`QuestAuto:Complete`). Per choice it reads `sellPrice` from `GetItemInfo` and the stack count from
`GetQuestItemInfo("choice", i)`, then:

* **bails out entirely on a context token** — `if classID==5 and subclassID==2 then return nil,"Context token" end`
  (class 5 = `ITEM_CLASS_REAGENT`, subclass 2 = `ITEM_SUBCLASS_CONTEXT_TOKEN`, `ItemTemplate.h:582-587`): the
  addon refuses to guess a token's value, so for such a quest it highlights and selects *nothing*;
* keeps the **upgrade with the biggest score change** — `ItemScore.Upgrades:IsUpgrade(link,{keeptype=true,rawvalues=true})`
  (`Item-Upgrades.lua:323-417`); `rawvalues` is the raw delta against the worn item, not the absolute score,
  and the `future` option is deliberately *not* passed on this path, so a level-locked choice is not "an upgrade";
* else the biggest **`sellPrice * itemStackCount`**;
* returns `(index, "upgrade"|"money")`, or `nil` + `"Error"` when neither exists — **there is no "take index 0"
  fallback**, and with `autoselectitem` on a failed pick *aborts* the turn-in rather than guessing
  (`QuestAutoAccept.lua:265-268`).

The pick is shown as a glow (arrow icon for `upgrade`, coin for `money`, `ShowQuestRewardGlow`) and clicked
for the human only when `autoselectitem` is enabled: `questitemselector` ("Highlight recommended quest
rewards") defaults **true**, `autoselectitem` ("Auto-select quest rewards") defaults **false** and its tooltip
says *"You'll still have to click 'Complete Quest'"* (`Options.lua:1275-1276`). So the *rule* runs for every
choice quest; the *click* is opt-in.

**What we ship.** `BotGearMgr::PickBestQuestReward` (patch 0054's `PickBestQuestRewardIndex` renamed) returns
`BotRewardPick{Index, Reason}` and applies that comparison with the bot's own advisor: the
`BotGearVerdict::Upgrade` choice with the biggest score change, else a `BotGearVerdict::FutureUpgrade`
(patch 0062's rule - the sell path keeps those, so a choice the bot will be able to wear beats money; a
deliberate divergence from the addon, which has no future upgrade on the reward screen), else the choice with
the biggest `Item::GetSellPrice(bot, true) * RewardChoiceItemCount` (the number `BotLootMgr::SellSurplus`
credits), else the first item choice. `SendQuestReward` logs the reason:

```
Bot 'X' picks reward N of M for quest Q: item I (upgrade | future upgrade | sells for N copper | nothing scorable)
```

A currency choice is skipped (no item to score or sell - the addon has nothing to compare for it either). The
addon's context-token bail has **no instance in this data**: of the 636 quests with reward choices in this
world DB, none names a `class 5 / subclass 2` item. A bot still has to hand the quest in, so unlike the addon
we keep comparing what we can and fall back to the first item choice ("nothing scorable").
`DescribeRewardRejection` and the `reward_rejected` gate list (patch 0074) needed no change and still name the
refusing gate.

**Verified in slice stack `slice/slice-reward59`** (branch `slice/slice-reward59`, binary `ae91169c5dc9+`,
`RestartCount = 0`). Quest 26571's reward-choice row was injected per run and **restored** afterwards
(`RewardChoiceItemID1..3 = 0`); the bot's cursor was parked on the guide's turn-in step and the bot placed at
the ender with `.bots teleport <bot> creature 43221` (the log-in position trick), because 26571's own turn-in
step carries no coordinate (see below).

*All non-upgrade choices - the highest **money** wins, and it is the count that decides:*
```
Bot 'Trailbot' picks reward 2 of 3 for quest 26571: item 4306 (sells for 750 copper)
Bot 'Trailbot' turned in quest 26571 (quest level 21, bot level 21, 2900 xp)
Bot 'Trailbot' picks reward 2 of 3 for quest 26571: item 4338 (sells for 250 copper)
```

The first run's choices were Linen Cloth `2589` x20, Mageweave Cloth `4338` x2, Silk Cloth `4306` x5 -> the
pick was Silk (`150 x 5 = 750`) even though Mageweave's *unit* price is higher (`250`): the comparison is the
addon's `sellPrice * stackCount`. The second run used one of each (Linen x1, Silk x1, Mageweave x1) and the
pick moved to Mageweave with the highest unit price. The logged prices are the runtime
`Item::GetSellPrice(bot, true)` and match the client's own `ItemSparse.SellPrice` (`dev-tools/wowdb2 item`:
2589 = 13, 4306 = 150, 4338 = 250).

*An upgrade present - it wins even when a money choice is worth far more:*

```
Bot 'Trailbot' picks reward 0 of 3 for quest 26571: item 12549 (upgrade)
Bot 'Trailbot' turned in quest 26571 (quest level 22, bot level 22, 3050 xp)
Bot 'Furybot'  picks reward 1 of 2 for quest 26571: item 12549 (future upgrade)
Bot 'Furybot'  turned in quest 26571 (quest level 20, bot level 20, 2750 xp)
```

`12549` is a mail head (`RequiredLevel 22`) and the money choice in both runs was Linen Cloth x2000
(`26000 copper`); Trailbot (level 22) can wear it and the head slot was empty, so it is the upgrade;
Furybot (level 20) is one level short, so it is the `FutureUpgrade` branch. The reward is real, not just
logged: `character_inventory` slot 0 of Trailbot holds item `12549` after the turn-in (the autogear pass then
equipped it, so the pick and the equip path agree).

*Nothing scorable, and the refusal still names its gate:*

```
Bot 'Levelbot' picks reward 0 of 2 for quest 26571: item 6948 (nothing scorable)
Bot 'Levelbot' step 117 (turnin) quest 26571: reward refused (the reward cannot be handed out (no room in the bags, or a unique-copy/currency limit))
Quest defect (quest 26571, reason reward_rejected, kind quest, race 1, class 1, guide '...Redridge Mountains (7-70)' step 117): the reward cannot be handed ...
```

Both injected choices (Hearthstone `6948`, `5460`) have a zero vendor price, so the fallback picked the first
item choice and said why; the core then refused it (the bot already carries the unique Hearthstone) and
`DescribeRewardRejection` named that gate and wrote the ledger row - the legibility half of item 59 in one run.

**The seven `COMPLETE` quests in the item's evidence are not a choice problem at all.** `26571`, `26728`,
`194`, `26378`, `186`, `191` and `26645` have `RewardChoiceItemID1..6 = 0` *and* `RewardItem1 = 0` in
`world.quest_template` - they reward money only, so the picker never runs for them. Their stall is the
**turn-in step's missing coordinate** (the leveling guide's own step is `turnin Weapons of War##26571` with no
`|goto`, while the Mounts guide's copy has one - so it is guide data, not the compiler):

```
Bot 'Everard' resumed guide route 'Leveling Guides\Classic (1-70)\Eastern Kingdoms\Redridge Mountains (7-70)' at step 117/251
Bot 'Everard' step 117/251 (turnin) quest 26571 npc 0: no coordinate
Bot 'Everard' step 117 (turnin) quest 26571: ender 43221 not in range (the step has no coordinate, so there is nothing to walk to)
Bot 'Everard' step 117 (turnin) quest 26571: no usable coordinate to travel to; skipping
Bot 'Everard' step 118 (accept) quest 26573: cannot take the quest: prerequisite quest 26571 not rewarded (it is complete); dependent previous quests 26571 (complete): the core wants at least one of them rewarded
```

With the bot at the ender (`ender 43221` = creature spawn `334814` at `-9212.2, -2215.4, 66.2` map 0), the same
step completes and the quest leaves the class: `Bot 'Everard' turned in quest 26571 (quest level 25, bot level
25, 3450 xp)` with `character_queststatus_rewarded (10, 26571)` afterwards. **Walking to the ender's own spawn
when the turn-in step has no coordinate** was deliberately not folded into this slice (it is adjacent to
roadmap item 60, which owns *which* source the reward is offered to, patch 0079, not a reward-selection
question) - it shipped separately as **patch 0086** (`MoveToResolved` falls back to the giver/ender's nearest
spawn; verified live in `slice-prereq`: `Bot 'Levelbot' turned in quest 195`, `Bot 'Everard' turned in quest 186`).

Hunks: `BotGearMgr.{h,cpp}` (the pick and its `BotRewardPick`), and `BotQuestMgr.cpp` **only** inside
`SendQuestReward` (its doc comment and the pick/log block, lines ~1281-1316) - disjoint from patch 0079's
`DoTurnIn` hunk.

### Two stall fixes (2026-09-25, patches 0044/0045)

Two defects found while watching the five-bot pool, both now shipped.

**The rotation skip log flooded the file (patch 0044).** Patch 0042's skip diagnostics logged
one line *per rotation tick* for every gated step: 9 405 of the last 9 913 lines in
`Server.log`, ~150 lines/second across five bots, which buried every other diagnostic. The
throttle is now one line per `(bot, spell)`, and it resets when the bot's level changes (a
level-up ungates steps) or it logs out. Measured after the change: 7 skip lines in the first
minute, 1 275 log lines total against 9 405/9 913 before.

**A bot with no chosen goal idled forever (patch 0045).** The derived goal default was
`Leveling`, documented as follow-the-group-leader — so every bot the auto-login pool creates
(no leader, no group) stood still forever: `Trailbot`, `Halian` and every future pool bot sat
at level 1 with zero quest events while `.bots list` showed them `in world`. Below max level the
default now derives `Questing`, so a bot without a stored goal runs the guide routes;
`Leveling` stays available via `.bots goal` for grouped play. Verified live: the idle pool bots
started questing (the Elwynn chain cascades from there).

### GAMEOBJECT and TALKTO objectives (2026-09-25, patches 0047/0048)

Two objective types with core credit helpers were still unhandled, so the step walked to its
hint coordinate and burned its budget: GAMEOBJECT (3 078 guide steps / 816 quests) and TALKTO
(630 / 185).

* **`BotQuestMgr::CreditGameObjectObjective`** finds the incomplete GAMEOBJECT objective's
  entry (its `ObjectID`), sits the nearest spawn of that entry — the grid search filters on
  phase, so only gameobjects the bot can see are picked — walks into interaction range, and
  then takes the faithful path first (patch 0031's precedent): a goober credits its own
  objective inside `GameObject::Use`, which is what a client's click triggers, and a scripted
  gameobject gets to credit it too. Only when the objective is still pending afterwards is it
  credited directly with `Player::KillCreditGO`, the helper the goober path itself calls.
* **`BotQuestMgr::CreditTalkToObjective`** finds the incomplete TALKTO objective's creature
  entry, walks into interaction range and credits `Player::TalkedToCreature` — what a quest
  script's TALK event calls. It is called from a `talk`/`target` step (the leg that carries the
  interaction, when it has an npc id) and from the objective steps, so either step credits it.
* `DescribeUnhandledObjectives` no longer classifies GAMEOBJECT as unhandled (it is handled now,
  with or without a quest item); TALKTO was already outside the list and is now genuinely
  credited instead of falling through to `objective_no_credit`.
* `State::GameObjectTarget` remembers the gameobject a step is working on, as `AttackTarget`
  does for a creature, so neither path re-runs a grid search every action tick.

**One refused credit used to repeat forever (patch 0048).** Both paths re-ran the interaction on
every action tick whether or not the core credited anything. Quest 69899's `Explorer's Crate`
sits behind six monster kills and is flagged `SEQUENCED`, so
`Player::IsQuestObjectiveCompletable` refuses it while they are incomplete: live, one crate was
used plus a credit attempt **four times a second** for the whole step budget, with none of the
step's own diagnostics visible. `State::ObjectiveCreditStalled` is now set when an attempt moves
no objective total, checked at the top of both credit helpers and cleared by `Advance`; the
helper logs one `gave up on <gameobject|talk> objective ... for this step` line with the reason,
and the step finishes (a quest the objective still blocks is rewound from its turn-in as
before).

Verified live end to end, on a bot parked at each objective's own gameobject/creature:

| objective | evidence |
|---|---|
| GAMEOBJECT | `Bot 'Varien' used gameobject 'Bubbling Fissure' (entry 3737) for quest 877`, no fallback line — the goober credited it inside `Use` — then the step advanced; `character_queststatus` left quest 877 **`status = 1` (COMPLETE)** with objective data `1` |
| TALKTO | `Bot 'Varien' talked to 'Sanitron 500' (entry 46185) for quest 27635`, the step advanced, and the bot walked to the giver and ran `turned in quest 27635` |
| refused credit (patch 0048) | `used gameobject 'Explorer's Crate'` **1×**, `credited gameobject objective ... (the gameobject's use did not credit it)` **1×**, `gave up on gameobject objective of quest 69899 ... for this step` **1×** — against a minute of repeating pairs before |

The test state (the injected quest rows, position and route cursor) was removed again and the
parked test bot `Varien` restored to its Elwynn frontier; `RestartCount = 0` for
worldserver/bnetserver/db throughout, and the live config's `Bot.AutoLogin.Min = Max = 5` was
restored after the pool had been parked for the controlled logins.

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

### Verification practice: the `characters` row is a *snapshot* (2026-09-25)

A DB read right after an in-game action can be **stale**: TrinityCore writes the character row at
specific points only, so the table shows the last save, not the live state. Reading it during a
test looks like "the change did nothing" and costs a debugging round (it did exactly that during
the travel-executor work: after a successful hearthstone teleport the row still held the old
position, and only the logout write showed the homebind).

| what writes the character row | where |
|---|---|
| **periodic save** — every `PlayerSaveInterval` (`worldserver.conf.dist:393`, 90000 ms = 90 s; the *first* interval is randomized to `[45 s, 135 s]` at login, `Player.cpp:18558`) | `Player::Update` → `SaveToDB()` (`Player.cpp:1035`) |
| **logout** — `WorldSession::LogoutPlayer(save)` → `_player->SaveToDB()` (`WorldSession.cpp:660`); a bot logout goes through it | the bot's `.bots logout` / a roster park |
| **`.saveall`** (`cs_misc.cpp:865`, `Console::Yes`, so usable from the worldserver console) → `ObjectAccessor::SaveAllPlayers()` → every online player's `SaveToDB()` | a cheap flush before reading the DB |
| **teleport — *not* immediate**: `Player::TeleportTo` only stores `m_teleport_dest` ("this will be used instead of the current location in `SaveToDB`", `Player.cpp:1321/1453`), so the *next* save writes the destination | a DB read right after a teleport shows the **old** position |
| quest/objective/item progress | queued into the character transaction and written by the next save, unless the code path saves its own table at action time (e.g. the quest-defect ledger's `INSERT … ON DUPLICATE KEY UPDATE`, which is immediate) |

So, when verifying a change: prefer **live evidence** over the DB — the `bots`-logger lines
(`travelling by hearthstone`, `used quest item`, `credited gameobject objective`, the `DiagStep`
distances), which are produced by the running process — and when the *persistent* state is what
matters, force a save first (`printf 'saveall\n' | timeout 5 script -qec "docker attach
wowmidnight-worldserver" /dev/null`, or log the bot out) and read the row after that.

Since patch 0053 both halves are one console line: `.bots save [<botname>]` flushes the row and
`.bots position <botname>` reads the live coordinates (falling back to the saved row, labelled,
for a parked bot) - see *The bot transport helper* above.

### Dungeon bots via the Dungeon Finder — the queue slice (`BotLfgMgr`, patch 0080, 2026-09-26, roadmap item 49)

A bot has no client, so it never sends `CMSG_DF_JOIN` and never answers `SMSG_LFG_PROPOSAL` /
`SMSG_LFG_ROLE_CHECK_UPDATE`. `BotLfgMgr` (`src/server/game/Bots/BotLfgMgr.{h,cpp}`, a singleton like the
other `Bot*Mgr`s, ticked from `BotAI::UpdateAI` before the goal dispatch) drives the same state machine
**server-side**, through `LFGMgr`'s own entry points, and **never builds or sends a packet**:

```
Bot tick ─▶ QueueParty()          JoinLfg(bot, role | PLAYER_ROLE_LEADER, {dungeonId}) per bot, then re-read the state
          ─▶ AnswerProposal()     GetActiveProposalIdForPlayer ▶ (deferred, staggered) ▶ UpdateProposal(id, bot, true)
          ─▶ AnswerRoleCheck()    IsRoleCheckPending ▶ UpdateRoleCheck(group, bot, role)
```

**Roles come from the *class*, not the active spec - that decides the whole design.** `LFGMgr::JoinLfg`
sanitizes what a joiner declares through `FilterClassRoles` (`LFGMgr.cpp:1943`), which builds the allowed
mask from the class's specializations in `ChrSpecialization.db2` (`1 << (spec role + 1)` over
`GetChrSpecializationByIndex`), **never from `Player::GetActiveTalentGroup`/the active spec**. So a
warrior may declare tank while specced Fury, a shaman may declare healer while specced Elemental - and a
pure-damage class (rogue, mage, hunter, warlock) cannot declare anything but damage, because the mask has
no tank/healer bit for it and `JoinLfg` then returns silently ("At least 1 role must be selected").
**No respec (`ActivateTalentGroup`) is needed**, and the party simply has to contain classes that carry
the roles: `BotLfgMgr` mirrors `FilterClassRoles` (`AllowedLfgRoles`) and fills 1 tank + 1 healer + the
rest damage, which is exactly what `LFGQueue::CheckGroupRoles` accepts for a 5-member dungeon group.

What the manager does per attempt (`Bot.Dungeon.*` enabled + `QueueWithoutPlayer`):

* **Pre-gate** every online bot: alive, not in a battleground/arena or its queue, no deserter aura
  (`71041`) / random-dungeon cooldown (`71328`), and not in a refused-join backoff. The gates are the
  ones `JoinLfg` would reject on, applied early so the refusal is logged as a *reason*.
* **Queue each bot individually** for `Bot.Dungeon.DungeonId` with its role plus `PLAYER_ROLE_LEADER`
  (`0x03` tank, `0x05` healer, `0x09` damage) - the finder merges those solo queue entries into one group
  itself, which is why the manager never forms a party. A **specific** dungeon id is always used, never a
  random category: a category expands through `CachedDungeonMapStore`, which is empty for the Dragon Isles
  maps (no `areatrigger_teleport` row here), so a category join is refused with `LFG_JOIN_NO_SLOTS`.
* **Re-read the state after every `JoinLfg`** and log the silent reject: `JoinLfg` returns without a
  result whenever a gate matches, and the state is its only diagnostic. A refused bot frees its slot and
  is not retried for 60 s, so the party seats a replacement instead of stalling on a locked member.
* **Answer the proposal deferred and staggered.** The manager does not hook `LFGMgr::AddProposal` or
  `Update` at all: the bot's own tick polls `GetActiveProposalIdForPlayer`, waits `guid % 800` ms
  (deterministic per bot, so a party does not answer in one tick), re-checks the proposal is still active
  and only then calls `UpdateProposal` - never from inside the queue/proposal iteration, and never on a
  proposal that has already gone (where `UpdateProposal` would silently no-op).
* **Answer a role check it owns** (`IsRoleCheckPending` → `UpdateRoleCheck` with the role it queued that
  bot with). This slice's flow joins solo, so no role check arises (the logs show `state queued` →
  `proposal` directly); the path exists for a group join, e.g. the leader-only re-queue of the next slice.
* **Keep the party queued**: a member in an LFG state (queued / role check / proposal / in the dungeon)
  is left alone, a member back at `LFG_STATE_NONE` is re-queued on the next attempt (5 s apart).

Two small **read-only `LFGMgr` accessors** came with it (`GetActiveProposalIdForPlayer`,
`IsRoleCheckPending`), plus a real fix: `GetState` / `GetOldState` / `IsVoteKickActive` used
`Store[guid]`, and `operator[]` **default-constructs and inserts** - so polling one bot's state every tick
leaked a junk `LfgPlayerData`/`LfgGroupData` entry for every bot that is not in LFG, bloating the stores
and every later `LFGMgr::Update` pass (the Voidspark reference found the same bug). They use `find()` now
and answer `LFG_STATE_NONE` for an absent guid, which is what the join path already assumed (`SetState` is
what creates entries). `GetRoles`/`GetSelectedDungeons` still default-construct, so the new `.bots dungeon`
command only reads them for a bot whose state is not `NONE`.

| Option | Default | Meaning |
|---|---|---|
| `Bot.Dungeon.Enabled` | `0` | Drive the Dungeon Finder for bots (queue + proposal/role-check handshakes). `0` disables the layer. |
| `Bot.Dungeon.QueueWithoutPlayer` | `0` | Queue bots even when **no real player** is queued (the flag that lets an all-bot party exercise the path unattended). With `0` the manager only answers handshakes for a queue somebody else filled. |
| `Bot.Dungeon.DungeonId` | `0` | The specific `LFGDungeons.db2` id to queue for. `0` logs an error and does nothing. |
| `Bot.Dungeon.PartySize` | `5` | Members to keep queued (1 tank, 1 healer, rest damage). Only `5` can resolve for a dungeon - the finder's own constants are 1/1/3 - so any other value queues a party that cannot form a group (logged as a warning). |

`.bots dungeon [status]` (new RBAC permission `RBAC_PERM_COMMAND_BOTS_DUNGEON = 1015`, the next free id in
the reserved 1000+ range, linked to role **192** by `sql/updates/auth/master/2026_09_26_02_auth.sql`) is the
observability the slice needed: the effective config, then per logged-in bot its LFG state, the roles the
finder holds for it, the dungeon it queued for, the proposal it still owes an answer and the role this
manager queued it with. Read-only - it never queues, leaves or answers anything.

**Verified in a slice stack (`./stack.sh new slice-lfgq --bots 6`, `Bot.Dungeon.DungeonId = 2356` =
Neltharus, map 2519), no client session anywhere in the loop** (`grep` on
`stacks/slice-lfgq/logs/worldserver/Server.log`):

```
Player-1-00000006 joined (player), Members: Trailbot. Dungeons (1): 2356          # ×5: 6, 7, 9, 10, 11
Bot 'Trailbot' queued for dungeon 2356 as Tank (roles 0x03, state queued).
Guids: (Player-1-00000006 Tank|Player-1-00000007 Dps|Player-1-00000009 Dps|Player-1-0000000A Dps|Player-1-0000000B Healer) MATCH! Group formed
SMSG_LFG_PROPOSAL_UPDATE [Player: Trailbot Player-1-00000006, Account: 4] state: 0
Player-1-00000006, Proposal 2, Selection: true
Bot 'Trailbot' accepted LFG proposal 2 (Proposal).                               # ×4, then the last:
Bot 'Hadrian' accepted LFG proposal 2 (In dungeon).
SMSG_LFG_PROPOSAL_UPDATE [Player: ...] state: 2                                  # success, ×5
Bot 'Trailbot' is already in LFG state dungeon (5); not joining again.            # ×5: the party is in
```

and the group then **entered Neltharus**: the bots' questing travel estimates read `map 2519`, the core
logs `Could not load MMAP name:Neltharus, id:2519, …` for that map, and `.bots position` reads four of the
five party members on `map 2519` (the fifth, `Levelbot`, stayed on `map 0` - its own LFG teleport was
refused, see below). The teleport target is the dungeon map's origin - the log line is
`Player Trailbot is being teleported in to map 2519 (x: 0, y: 0, z: 0) Result: 0` - because this world DB
has no `areatrigger_teleport`/`lfg_dungeon_template` row for the Dragon Isles dungeons (item 52's recorded
gap; the coordinates do exist in `game_tele`). Three findings came out of the run, all outside this slice's
code:

* **The LFG teleport races the bot's own travel teleport**: two of the five (`Levelbot`, `Hadrian`) were
  logged `SMSG_LFG_TELEPORT_DENIED reason: 6` / `Result: 6` (`Player::TeleportTo` returned false,
  `LFGMgr.cpp:1468`), and `Levelbot` was still on `map 0` afterwards. The core does not name which early
  return it was; `GetTeleportState() != NotTeleporting` (a bot already mid-teleport from the questing
  travel layer) is the per-bot one. Item 49's dungeon step owns this.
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

**Re-proved by `LfgVerify` on the integrated tree (2026-09-26).** The whole acceptance was re-run against
the shipped 0080 slice, with the logs kept at `stacks/slice-lfgverify-logs-20260926-122636/` (7 claims,
every one *"proved"*): five bots queue dungeon 2356 with **no human anywhere** (1 tank + 1 healer +
3 damage, `PLAYER_ROLE_LEADER` on each), the proposal is answered from the bot's own tick with **no
packet built**, the core forms the group and all five reach LFG state `dungeon`, 4 of 5 land on **map
2519**, and the **role-check handshake** - the previous slice's one untested path - is exercised: the only
thing that creates a role check is `LFGMgr::JoinLfg`'s **group** branch (`RoleChecksStore[gguid]` is built
under `if (grp)`), which is why the manager reaches it by re-queueing an existing group and never by a solo
join. The same run found item 64 (a refused teleport strands a member "in the dungeon" forever).

Explicitly **not** in this slice (roadmap item 49's later steps): filling a *real player's* group
(`QueueWithoutPlayer = 0` is accepted but nothing queues bots for a human yet), `BotGoal::Dungeoning` /
running the instance, the stuck watchdog and `dungeon` ledger rows, and completion semantics.

### Restored dungeon runs and bots stranded in instances (patch 0176, items 175/177)

`GroupMgr::LoadGroups` and `LFGMgr::_LoadFromDB` restore `groups` / `group_member` /
`lfg_data` on boot, including an old `DUNGEON` claim. A group whose run was **restored**
but has no real player present is watched for `Bot.Dungeon.StuckSeconds`; when its bots
are parked on that run's own map without progress, `BotLfgMgr::CheckResurrectedLfgRuns`
uses `Group::Disband`, which removes the persisted rows and member LFG claims through
the core. The `LFGMgr::IsRestoredFromDB` mark distinguishes this from a bot-only run
formed in the current process; a live-formed group is not torn down for having no
human. Bots orphaned in an instance with no run are separately sent out so they can
return to the fill pool. Do not delete the SQL rows while the process still owns
the group: its in-memory state can write them back.

The `stalerun` slice observed four bots parked on Azure Vault map 2515 with group 1 /
dungeon 2332 and no human. After the 60 s grace the restored group disbanded:
`groups`, `group_member`, `lfg_data` counts all became zero, four bots left the run
without deserter and `.bots dungeon status` reported zero in-dungeon bots. A
new five-bot Neltharus run formed in the same process kept its group and claim
after 150 s; the final `IsRestoredFromDB` check further narrows teardown.

**The same thing, verified live (2026-09-27, and it found the exit's own trap).** The live
stack still held group `Party-0-000000000001` (`lfg_data` dungeon 1, state 5) with four bots
standing on map 43 (Wailing Caverns). At boot:
`The dungeon 1 run of group Party-0-000000000001 was restored from its persisted lfg_data row
(the human member 'Amelia' is not in it …): its 4 bot member(s) are standing on the run's own
map 43 and have not moved - watching it for 60 s …`, then the teardown through the core
(`LFGScripts::OnRemoveMember … Reason: its run is a persisted LFG group that no real player is
in` ×4, `LFGScripts::OnDisband`), and `groups`/`group_member`/`lfg_data` were 0/0/0 afterwards -
so the queue can no longer match a waiting player into that run (item 177).

Getting the bots *out* needed one more fix (patch 0182). The core's own way out is the run's
entry point (`TeleportToBGEntryPoint`), and a bot whose remembered entry point is the instance
map itself teleports to where it already stands - the live log had exactly that
(`Player Quiver is being teleported out. Current Map 43 - Expected Map 43`) - after which the
petition was considered satisfied and forgotten. `SendBotOutOfInstanceIfStuck` now accepts the
entry point only when it is on **another** map and otherwise uses the homebind. Verified on the
same stack: the parked sweep logged
`Bot 'Furybot' has been parked on instance map 43 in no group and in no LFG state for 60 s at
(-158.4, 131.6, -74.3); nothing drives it there … Sending it to its homebind`, and all four were
back on the mainland walking their routes (`bots position`: Furybot map 0, Levelbot/Morlune/
Quiver map 1) within a minute.

**Do not hand-delete the rows while the process still owns the group** - the in-memory group
re-writes `lfg_data` on its next run; the teardown has to go through `Group::Disband` as above.

### Dungeon tank threat priority and melee posture (2026-09-27, item 179)

`BotAI::ResolvePartyAssistTarget` selects an attacker of the party healer before one attacking
another member; the tank can replace its current assist only when the new target threatens a
higher-priority member. `TryTankTaunt` uses the class's own taunt (warrior 355, paladin 62124,
death knight 56222, druid 6795, monk 115546, demon hunter 185245) when its current victim is
another party member. A socket-less bot learns that missing utility spell on demand, checks
readiness and the GCD, and does not retry more than once per second. The dungeon tank's rotation
runs after target selection and taunt, and holds ranged/AoE damage until it is within melee reach;
a stopped or stale-target chase is reissued. `AssistHoldsForThreat` does not suppress the
**tank's** attacks when it has more threat than the healer; non-tank assists retain their
threat cap and sticky targets.

In `tankaggro` (five-bot Azure Vault group), Trailbot selected the Lasher attacking healer
Hadrian at 29.7 yd, taunted with spell 355, reached 0.0 yd and used Protection attacks.
After the threat-cap correction the same run logged a healer rescue/taunt, reached 0.5 yd
and cast Devastate 20243 with 130862 threat; it also taunted a mob attacking Furybot.
Before that correction the tank logged a hold at 3910% of Hadrian's threat; after it,
the inspected slice log contained no tank hold. These are actual instance-bot observations,
not proof of a human client's UI or every class taunt.

### The specialization a queued role needs (2026-09-27, roadmap item 94)

Reported by the user while testing the finder: *"Garth, the warrior tank, seems to be still in a DPS spec
and not switched specializations to `Protection` despite queuing as tank."* A bot never picked a
specialization, so it kept `ChrSpecialization`'s pre-spec **`Initial`** entry (`OrderIndex = 4`: warrior
1446, mage 1449, ...) and ran the **class default** rotation from `bot_rotation_spec` (Fury for a warrior).
A warrior queued as *tank* therefore fought with a Fury priority list, no shield and the wrong gear weights,
and the specialization is not cosmetic: it is what *creates* the kit. `bot_rotation`'s Protection list
(spec 73) is a list the Fury-specced bot cannot use - `SpecializationSpells` for 73 carries 20243 Devastate,
5301 Revenge, **71 Defensive Stance** and the mastery, none of which the bot has.

**The role -> spec map is derived, not tabulated.** `BotRotationMgr::GetRoleSpec(charClass, lfgRole)` walks
the *selectable* specializations (`GetChrSpecializationByIndex(cls, i)`, `i < INITIAL_SPECIALIZATION_INDEX`
- a bound of `MAX_SPECIALIZATIONS` (5) would make the `Initial` pseudo-spec a damage candidate) and matches
the role with literally the same expression `BotLfgMgr::AllowedLfgRoles` builds the class's capability mask
from: `lfgRole & (1 << (uint8(spec->GetRole()) + 1))`. A tie (priest Discipline/Holy, warrior Arms/Fury)
resolves to the class's `bot_rotation_spec` default when it is a candidate - the existing "which dps spec
does this class use" decision - else the lowest `OrderIndex`, and a candidate with no compiled rotation is
skipped (taking a spec with no list would trade a working rotation for auto-attack). A class that cannot
fill a role has no spec of that role, so the map cannot disagree with the finder's own filter: the negative
control is structural, not a second table that can drift. The derivation is logged once at startup
(`Bot role -> spec map (class: role->spec): 1:Tank->protection|Dps->fury, 2:Tank->protection|Healer->holy|...`).

**Applying it server-side.** There is no `Player::SetSpecialization` on this branch; the spec-change entry
point is `Player::ActivateTalentGroup(ChrSpecializationEntry const*)` (`Player.cpp`, also reached by
`SPELL_EFFECT_TALENT_ACTIVATE_SPEC` -> `Spell::EffectActivateSpec`). `BotRotationMgr::ApplyRoleSpec` calls
it, which sets the primary specialization *and* learns the spec kit (`LearnSpecializationSpells()` -> the
spec's abilities/passives/stances + the mastery spells; `RemoveSpecializationSpells()` drops the old spec's),
then teaches the new spec's compiled rotation spells (`LearnRotationSpells` -> `EnsureSpellsKnown`, the same
path the per-tick upkeep uses) so the rotation selected right after is one the bot can cast. Ordering is
therefore explicit: **spec + kit first, rotation selection second.** It is idempotent (a bot already in the
role's spec only re-teaches spells, so a later role change and a level-up both converge), skips a bot below
`BASELINE_MAX_LEVEL` (10) - the pre-spec class baseline is untouched, and `Player::InitTalentForLevel` would
reset a sub-10 bot anyway - and defers while in combat (the gate `Player::LearnTalent` applies), retrying on
the next tick.

**Where it is called.** `BotLfgMgr::UpdateBot` calls the new `BotLfgMgr::ApplyQueuedRoleSpec(bot)` after the
role-check/proposal handshakes: the role comes from this manager's `_assignment` (one exact bit) or, for a
bot it did not queue (a member of a human's premade party), from the finder once its state is settled -
`LFGMgr::UpdateRoleCheck` stores the role `CheckGroupRoles` narrowed the hybrid declarations to, with the
same tank > healer > damage preference `PrimaryLfgRole` reads. **No role, no spec**: a bot the finder holds
no role for is never respecced, so the open-world questing path is untouched (a questing bot keeps the
`Initial` spec and its class-default rotation).

**The per-bot override stays authoritative.** `.bots rotation <bot> <spec>` (`character_bot_rotation`) is
read *before* the primary specialization by `GetRotationSpec`, and `ApplyRoleSpec` deliberately does not
move the specialization of a pinned bot: specializing it would pair a spec with a rotation the operator did
not ask for (a Fury list on a Protection-specced warrior). One INFO line names the skip.

**What patch 0123 deliberately left out.** It set the specialization and learned the
specialization's baseline kit, but did not select a retail `TraitConfig`: dungeon bots
therefore had no purchased talents (item 178, addressed separately). Gear *re-scoring*
needed no code: `BotGearMgr::GetGearSpec` returns
`sBotRotationMgr->GetRotationSpec(bot)`, so the spec change moves a warrior tank to the
Protection ruleset (spec 73: `PLATE`/`SHIELD` weight 1, other armour types -27) on the
next autogear pass. The tank's separate threat-priority, taunt and melee-posture path
is item 179 above; defensive cooldowns are not gated on incoming damage by that path.
The Single Button Assistant data `bot_rotation` also shipped no heal button at the time;
item 96's `HEALER_STEPS` injected heal steps into the compiled rotations for specs
257/256/65/264/105. The spec change supplies the heal kit; the data supplies its steps.

#### Reference implementations read for this (all three on this machine)

* **`Voidspark/patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch`** - the closest (12.x).
  * `Bot/ClassTables.cpp`: `IsTankSpec`/`IsHealerSpec`/`TankSpecForClass`/`HealerSpecForClass` - a
    **hardcoded** role->spec table (tanks 73/66/250/104/268/581, healers 65/257/105/264/270/1468). It agrees
    with this branch's derived map except the priest healer tie (Voidspark canonicalises to Holy 257, this
    slice takes the lowest `OrderIndex`, Discipline 256). Taking it from `ChrSpecialization.db2` keeps it
    from drifting from `AllowedLfgRoles`, which is the same table.
  * `Fleet/BotQueueFiller.cpp`: `p->ActivateTalentGroup(spec_entry)` *before* the bot joins the queue, with
    the comment that a "Tank Warrior" queued as Arms fails the finder's role validation - the same entry
    point and the same queue-time placement this slice uses.
  * `PlayerbotAPI.cpp`: `EnsureRealSpec` - "promote the bot to a REAL specialization if it still sits on the
    class's Initial placeholder", `if (GetLevel() < 10) return false`, same `ActivateTalentGroup`. Confirms
    the level gate and that promoting off the `Initial` pseudo-spec is the intended 12.x behaviour.
  * Talents: `playerbot_v2_talent_build(class_id, spec_id, context, entries_json)` +
    `TraitMgr::InitializeStarterBuildTraitConfig`/`ValidateConfig`/`Player::UpdateTraitConfig` - the full
    tree, out of scope here.
* **`WoWWrath/azerothcore-wotlk/modules/mod-playerbots`** - WotLK-era, so it has no specialization system at
  all and the dependency runs the *other* way: the (weighted-random) talent **tab** decides the role
  (`AiFactory::GetPlayerSpecTab` -> `BOT_ROLE_TANK/HEALER/DPS`, `LfgActions.cpp::GetRoles()`), and talents are
  fully auto-spent with `LearnTalent` loops (`PlayerbotFactory::InitTalentsTree`). Useful only as the
  auto-spend reference, which this slice does not take.
* **`stefalwow/`** - no bot framework whatsoever (its only bot-ish system is the creature-based
  `scripts/Custom/FollowshipBots` hireling script); **no spec/talent handling to port**.

**Verified in a slice stack** (`./stack.sh new rolespec`, `Bot.Dungeon.{Enabled,QueueWithoutPlayer} = 1`,
`DungeonId = 2356`, `PartySize = 5`; logs kept at `stacks/rolespec/evidence/`). One hostile spawn was added
on `map 2519` for the run (`stacks/rolespec/experiment-instance-mob.sql`) because this world DB has **zero**
creature spawns on Neltharus - without it the party stands in the instance with nothing to fight and no cast
can be observed. Before/after on the same stack:

* **A (unpatched image):** `Bot 'Trailbot' queued for dungeon 2356 as Tank (roles 0x03, state queued)`,
  `bots rotation Trailbot` -> `fury`, DB row `primarySpecialization = 1446`; the tank fought with the Fury
  list (`rotation cast spell 23881` Bloodthirst, `1464` Slam).
* **B (this change):** the same seat takes the spec -
  `Bot 'Trailbot' (level 21, class 1) took specialization 'protection' for its LFG role; primary
  specialization initial -> protection`; `bots rotation Trailbot` -> `protection`; after `.bots save`,
  `primarySpecialization = 73, activeTalentGroup = 2`. Paired the same way for the other seats:
  `as Dps` -> `fury` (Levelbot 72, Botwarrior 72), `as Healer` -> `mistweaver` (Nolen 270),
  `as Dps` (priest) -> `shadow` (Morlune 258), DH tank -> `vengeance` (Havoctest).
* **The kit, not just the id.** In the instance the tank cast its own list, all `SPELL_CAST_OK`: `23922`
  Shield Slam, `20243` Devastate, `6572` Revenge, `228920` Ravager, `435222` Thunder Blast, `436358`
  Demolish, `107574` Avatar. The only `failed with result` lines for it are resource/target refusals
  (`6572`/`163201` = 108 `NO_POWER`, `385952` = 13 `BAD_TARGETS`) - never 87 `NOT_KNOWN` or 34
  `EQUIPPED_ITEM_CLASS`. The persisted set moved with it (Fury's `5308`/`190411` removed,
  `6572`/`228920`/`385952`/`435222`/`436358` added), and the boot log names the six rotation steps the spec
  kit did not already cover (`Bot 'Trailbot' learned rotation spell 228920`, ...).
* **Idempotent across restart + relogin:** restarted mid-run, the bots came back and the manager reported
  `protection`/`mistweaver`/`fury`/`shadow` with no LFG role at all (the spec is persisted); the next
  round's newly seated bots took their specs with no re-apply for those already in them.
* **The override wins:** `Bot 'Alden' queued for dungeon 2356 as Tank (roles 0x03, state queued)` then
  `Bot 'Alden' keeps its pinned rotation 'fury' (spec stays 'initial'); the LFG role 'protection' does not
  respec it.` - spec stayed `1446`, `bots rotation Alden` -> `fury`, persisted set stayed Fury's.
* **Nothing fires without a role:** bots the finder never seated kept `Initial` + their class-default
  rotation (`Furybot` 1446, `Everard` 1449, `Hadrian` 1451 across every run); a level-7 warrior is on the
  `baseline` path and untouched (`Varien`: `baseline`, spec 1446) and cannot be seated at all.
* **Negative control:** the derived map has no `Tank`/`Healer` entry for hunter/rogue/mage/warlock
  (`8:Dps->frost` is the mage's whole line) and `ChrSpecialization.db2` has no `Role = 0` row for them at all
  (`OrderIndex < 4` -> `[2]` only), so `GetRoleSpec(mage, TANK)` has nothing to return - unreachable in the
  spec map exactly as `AllowedLfgRoles`/`FilterClassRoles` refuse it.

**What the spec is load-bearing for** (checked, not assumed): there is **no cast-time spec gate** on this
branch. `Spell::CheckCast`'s only spec verdict is `SPELL_FAILED_NO_SPEC` for the
`SPELL_EFFECT_TALENT_SPEC_SELECT` effect itself (`Spell.cpp:6631`) plus the glyph checks
(`Spell.cpp:6202-6227`). The gate is **knowledge**, and the spec decides it:
`Player::LearnSpecializationSpells()` (`Player.cpp:30736`) learns only the **active** spec's
`SpecializationSpells` rows and `RemoveSpecializationSpells()` (`Player.cpp:30754`) strips every other
spec's. Measured in this client build: the warrior `Initial` spec **1446 has 1** such row, Protection **73
has 16** (`71` Defensive Stance, mastery `76857`, `20243` Devastate, `5301` Revenge, `231847`), Fury 72 has
14 - and no such passive is in a Single Button Assistant list, so the rotation alone can never supply them.
A *skill-line* ability still needs no spec: a level-7 warrior has Shield Slam (`23922`, baseline at
`min_level 3`) and casts it with no specialization at all
(`Bot 'Varien' rotation cast spell 23922 on 'Vile Spray'`). Equip requirements are loose too:
`Player::HasItemFitToSpellRequirements` (`Player.cpp:26259`) waives an `ITEM_CLASS_ARMOR` shield requirement
for a non-passive spell carrying *any* aura effect (`Player.cpp:26292-26296`), so Shield Slam/Devastate/
Revenge land with no shield equipped (observed with an empty off-hand slot).

### Combat talents from the compiled builds (patches 0178/0179, 2026-09-27, roadmap item 178)

Patch 0123 gave a role-specced bot its specialization and that spec's **baseline kit** - and nothing
else. A retail character also *selects* a `TraitConfig`, and most of a modern kit lives in the nodes
bought there. Measured on the live stack before this work: **every** bot had 3 core-created trait
configs and **zero** ranked entries, so a Protection warrior had Defensive Stance and no talents at all.

**The data.** The ZygorGuidesViewer addon ships, per class → spec → hero side, an ordered leveling build
(`Guides-Retail/TalentAdvisor-Builds.lua`: `classtalents`, `spectalents`, `herolefttalents`,
`herorighttalents`) plus the coordinate table that positions every talent
(`Code-Retail/TalentAdvisor-Data.lua`: `[class][spec][hero][Name] = "x,y,choice"`).
`tools/talent-compiler/compile_talents.py` resolves each entry against the client's own
`TraitNode` / `TraitNodeEntry` / `TraitDefinition` / `SpellName` data - by **name and coordinate
together**, because several specs share one class tree and their roots overlap - and emits

```sql
INSERT INTO `bot_talent_build` (`spec_id`, `step_order`, `trait_node_id`, `trait_node_entry_id`) VALUES …
```

One row is **one rank**, `step_order` is the purchase order, and the hero subtree's own
`SubTreeSelection` entry is emitted before its nodes (this core activates a hero subtree only when the
config carries that selection entry, `TraitMgr::ValidateConfig`). A build the compiler cannot resolve
unambiguously is **refused whole and named** - a half-resolved tree is a different tree, not an
incomplete one. Coverage today: **37 of 38** suggested specializations, 3 035 ranks; Augmentation
Evoker is refused because its class-tree pick `Time Spiral` (`3900,6900,2`) matches no node entry in
this client's data. The rows are compiled addon content and are **never committed** - only the schema
(`local_sql_fixes/characters/2026_09_28_00_characters_bot_talent_build.sql`) and the tool are;
`tools/talent-compiler/import-talents.sh` applies the schema, compiles and imports.

**The runtime** (`BotTalentMgr`, `bot_talent_build` loaded once at world startup). `BotAI` calls
`UpdateBot` for every bot tick, and it acts only for a bot session, at level ≥ 10, whose
`primarySpecialization` has a compiled build. It replays the ordered steps and commits a rank **only
when the core's own `TraitMgr::ValidateConfig` accepts the resulting prefix**, so node gates, parents,
choice nodes, rank limits and the three separate level-unlocked currencies (class / spec / hero) are the
core's rules, not a second implementation. An unaffordable step is **skipped, not fatal** (patch 0179):
a build interleaves three trees whose currencies unlock at different levels, so one blocked hero step
must not hide valid purchases in the class tree; it is retried on the next level-up (the manager
re-checks when the level, spec or active config changes, and never per tick).

* the bot's spec has no config yet → `CreateTraitConfig` + `SetActiveCombatTraitConfigID` +
  `ApplyTraitConfig` (creating alone does not apply spells);
* a config exists → the same `UpdateTraitConfig` path a client's edit uses, which the core finalizes
  through `ApplyTraitEntryChanges` → `ApplyTraitEntry` → `LearnSpell`;
* **ownership**: the manager writes its own mark (`LocalIdentifier = -0x424F54`) and refuses to touch a
  config that is non-empty and unmarked - a human's build, or one an operator pinned - and it never
  creates a config for a spec that is not the bot's active one.
* spells granted this way are learned as *trait* spells (`LearnSpell(..., temporary = true, ...)`), so
  they are **not** rows in `character_spell`: the trait config is the source of truth and the core
  re-applies it at every login (`Player::ActivateTalentGroup` → the `ActiveForSpec` config →
  `ApplyTraitConfig`). A `character_spell` query is therefore the wrong oracle for "does the bot have
  its talents" - `character_trait_entry` (and the `ActiveForSpec` flag on the config) is the right one.

**Verified live (2026-09-27, image `411442dad81b`, after `import-talents.sh`):**
`Loaded 37 bot talent builds (3035 purchase steps, 0 rejected)` at boot, then
`Applied compiled talent selection to bot 'Trailbot' (spec 73, level 27)` and 18 more; the
`character_trait_config` rows the manager wrote carry `chrSpecializationId` = the bot's spec,
`combatConfigFlags = 1` (`ActiveForSpec`) and `localIdentifier = -4345684` (18 bots), and the ranked
`character_trait_entry` counts scale with level as a retail character's talent budget does
(`Havoctest` 45 at level 60, `Levelbot` 25 at 34, `Trailbot` 18 at 27, `Shank` 0 because its rogue
rotation has no build for the *Initial* pseudo-spec it still carries).

**What was not covered, and the policy for it (decided 2026-09-28).** A bot whose specialization is
still the `Initial` placeholder (`OrderIndex 4`: warrior 1446, paladin 1451, …) has no build, because
there is no real tree to fill - and those are precisely the open-world questing bots that never took
a role spec. **They now get a real specialization: a damage spec, and when the class has more than
one, the least-represented damage spec among the bots of that class** (diversity). It is applied only
to a bot on the `Initial` placeholder, never to one with a real spec and never against a pinned
`.bots rotation`, and the managers follow on their own: the rotation resolves from the new spec,
`BotTalentMgr` applies its compiled build, autogear re-scores on the next pass. The decision itself is
what matters here; the mechanism is the `BotSpecMgr` of slice `specpolicy` (the next patch of the
series once integrated) and its `.bots spec <bot> [<spec>]` command.

### The Cape vision chain: one object the guide names, four points the route stands on (patches 0181/0182, world SQL `2026_09_28_02`, item 84)

The Cape of Stranglethorn chain `26809 → 26810 Eliminate the Outcast → 26811 Through the Troll Hole →
26812 High Priestess Jeklik → 26813 Plunging Into Zul'Gurub → 26814 High Priest Venoxis` is a **vision of
Zul'Gurub**: the guide's own steps for 26811 and 26813 are `click …##204386` ("Zanzil's Portal"), and the five
objectives behind them are credit placeholders or actors this world database never spawns
(43245 / 43253 / 43257 / 43321 / 43323: zero `creature` rows each, no `KillCredit` mapping, no summoning
spell cast anywhere). `gameobject` had no `204386` row either, so the two `click` steps found nothing.

`local_sql_fixes/world/2026_09_28_02_world_cape_zulgurub_vision_chain.sql` spawns the object the guide
itself names - **one per point the route's steps stand on** (guids 397150…397153; two of those points are
16-20 yd apart on *different levels* of the same building, and a bot standing on one cannot walk to the
other, which showed up as `objective_unreachable` until the fourth spawn existed) - and gives it the
`OnGossipHello` → `CALL_KILLEDMONSTER` script (the quest-26736 shape) crediting all five placeholder
objectives to the player who uses it. `creature_queststarter (44084, 26814)` adds the one starter the chain
was missing (26814's declared starter 43323 has no spawn; Maywiki hands the whole chain over and is already
its ender). 26810-26813 carry `QUEST_FLAGS_AUTO_COMPLETE`, so they are turned in **from the player** - which
needed patch 0181 (`DoTurnIn` uses the bot's own guid as the reward source for such a quest, exactly what
`WorldSession::HandleQuestgiverChooseRewardOpcode` does with `object = _player`); no ender relation was
invented for them.

**Verified in the `cape84verify` slice** (level-30 human warrior, cursor on `accept 26810`, no manual
teleport): 26810, 26811, 26812, 26813 and 26814 each accept, credit, turn in and land in
`character_queststatus_rewarded`; 26813's own lines are
`guide point (-12230, -1450) is 17 yd away` → `walk 3 s` → `used gameobject 'Zanzil's Portal' (entry 204386)
for quest 26813` → `credited the spawn-less objective … objective total 0 -> 1` → `turned in quest 26813`,
and `objective_unreachable` no longer appears anywhere.

**The travel budget was raised for it (patch 0183, 2026-09-28).** 26812's step walks **1 868 yd** to the
vision area - 279 899 ms measured - while `Bot.Questing.TravelTimeout` was 240 s, so under the old default
the bot gave up 218 yd short (`objective_unreachable`) and 26813/26814 cascaded behind it. The default (and
the live config) is now **900 s**, which covers the longest legitimate guide walk measured with ~3x margin;
the price is that a genuinely stuck walk burns 900 s before the step is abandoned. The *real* fix for that
leg is the compiler carrying the guide's own `|invehicle` scene/vehicle step (the same gap item 112 recorded
for quest 26773) - the budget is the stopgap that makes the chain completable on the live settings today.

### The homeless NPCs' paid gossip clue — quest 26209 (patch 0081, 2026-09-26, roadmap item 46)

Quest 26209 "Murder Was The Case That They Gave Me" (Westfall) was not missing content: it is an
**interaction**, and the ledger's `objective_no_credit` row for it was a *controller* gap, not a data
gap. Its four objectives are `QUEST_OBJECTIVE_MONSTER` rows whose `ObjectID`s (42414-42417, "Furlbrow
Murder Info 001-004") have **no spawn anywhere**, so `Player::KilledMonsterCredit` is the only thing
that can credit them (credit is by *entry*: `UpdateQuestObjectiveProgress(QUEST_OBJECTIVE_MONSTER, entry,
1, guid)`), and what delivers it in retail is the homeless NPCs around the Jansen Stead. They were
already in this data, spawned, with the gossip menu - but unreachable:

* `creature_template.npcflag = 0` on 42383 (Transient), 42384/42386 (Homeless Stormwind Citizen) and
  42391 (West Plains Drifter), so `Player::GetNPCIfCanInteractWith(..., UNIT_NPC_FLAG_GOSSIP, ...)`
  refused the window (both `HandleGossipHelloOpcode` and `HandleGossipSelectOptionOpcode` go through
  it, `NPCHandler.cpp:158/207`); `ainame` was empty, so no script could run either;
* `gossip_menu` 11635 and its two options already existed and were already bound to those four entries
  through `creature_template_gossip`: `GossipOptionID 38009` (free, "Did you see who killed the
  Furlbrows?") and **`38008`** ("Maybe a couple copper will loosen your tongue...", `BoxMoney = 2` -
  copper, taken by the core itself: `Player::OnGossipSelect` ends with `ModifyMoney(-cost)`);
* the guide the bots compile names exactly that option - `ZygorGuidesViewer/Guides-Retail/Leveling/
  ZygorLevelingAllianceCATA.lua:1174-1175`: `'|clicknpc West Plains Drifter##42391, Transient##42383,
  Homeless Stormwind Citizen##42384, Homeless Stormwind Citizen##42386` then `Select _"Maybe a couple
  copper will loosen your tongue. Now tell me, did you see who killed the Furlbrows?"_ |gossip 38008`,
  and `Obtain Clue #N |q 26209/N |goto Westfall/0 59.0,18.2` for N = 1..4.

**Data** - `local_sql_fixes/world/2026_09_26_02_world_quest_26209.sql` (idempotent, evidence comments in
the file): `npcflag |= 1` and `ainame = 'SmartAI'` on the four entries, plus SmartAI on the priced option
(event 62, menu 11635 / OrderIndex 1):

* one line rolls a random event phase 1..5 (`SMART_ACTION_RANDOM_PHASE_RANGE`);
* four lines, gated by `event_phase_mask` 1/2/4/8, credit clue 42414..42417 with
  `SMART_ACTION_CALL_KILLEDMONSTER` (target type 7 = the player who selected the option,
  `SmartScript.cpp:2851`). `Player::KilledMonsterCredit` accepts the entry with no spawn (only a quest
  flagged `QUEST_FLAGS_EX_NO_CREDIT_FOR_PROXY` would refuse an empty guid, and 26209 has `FlagsEx = 0`);
* phase 5 matches no line, so **1 bribe in 5 buys nothing** and the player bribes again - the "chance per
  attempt, a character may need to try an NPC more than once" the quest is about. One successful bribe
  grants *one* clue, never several;
* no spawn is added for 42414-42417 on purpose: the objective is credited by id, and a spawn would only
  create four killable, meaningless NPCs (the option is what grants the clue).

**Controller** (patch **0081**'s `BotQuestMgr::CreditGossipObjective`): an objective step whose quest has an
incomplete MONSTER objective whose creature entry has **no spawn in `world.creature`** is a credit
placeholder - there is nothing to hunt - so the bot walks to the step's own guide point and sends the two
packets a client sends: `CMSG_TALK_TO_GOSSIP` (this client's gossip-open opcode; the handler reads the
`NPC::Hello` form) and then `CMSG_GOSSIP_SELECT_OPTION` **for the menu's priced option**, read from the
menu the bot was actually offered. The core takes the money, the NPC's SmartAI credits. A bribe that
credits nothing is *retried* (throttled to one attempt a second, `BOT_PAID_GOSSIP_MAX_ATTEMPTS = 12` per
step) - that is expected behaviour here, not a refused credit; the priced NPC is only accepted within
`BOT_PAID_GOSSIP_RANGE = 60` yd of the guide point, which is what keeps a priced option in a town from
being mistaken for the quest's (this dataset has 22 priced gossip options in total, and the four hobos
stand 5 yd from the guide point `(-9824, 951)`).

**Verified** in the `slice-clue46` stack (`logs/worldserver/Server.log`; the bot's cursor was pointed at
the guide's Westfall block through `character_bot_route`):

```
Bot 'Levelbot' step 10 (objective) quest 26209: walking to 'Homeless Stormwind Citizen' (entry 42384) to pay for quest 26209
Bot 'Levelbot' paid 'Homeless Stormwind Citizen' (entry 42384, 2 copper) for quest 26209: objective total 0 -> 1
Bot 'Levelbot' paid 'West Plains Drifter' (entry 42391, 2 copper) for quest 26209: objective total 1 -> 2
Bot 'Levelbot' paid 'West Plains Drifter' (entry 42391, 2 copper) for quest 26209: objective total 2 -> 3
Bot 'Levelbot' paid 'Homeless Stormwind Citizen' (entry 42386, 2 copper) for quest 26209: objective total 3 -> 4
Bot 'Levelbot' turned in quest 26209 (quest level 26, bot level 26, 3600 xp)
```

`characters.character_queststatus_rewarded` holds `(9, 26209)` afterwards, and the ledger's
`objective_no_credit` row for 26209 (**occurrences = 66, last_seen = 2026-09-26 10:23:59**) did **not**
grow across the run - the bot's route no longer stalls on the quest. A second run (`Trailbot`, parked at
a hobo) caught the quest's *chance* in the act - a bribe that bought nothing, immediately followed by the
retry that bought the clue:

```
Bot 'Trailbot' step 10 (objective) quest 26209: paid 'West Plains Drifter' (entry 42391, 2 copper) and quest 26209 credited nothing (attempt 3/12)
Bot 'Trailbot' paid 'Homeless Stormwind Citizen' (entry 42386, 2 copper) for quest 26209: objective total 2 -> 3
```

The option's price is **2 copper**, not the 1 copper the request mentioned: `gossip_menu_option.BoxMoney`
and Wowpedia's own box text ("Are you sure you want to give this hobo money? 2 copper") agree on 2, so the
existing retail row was left alone - the bot's log line reports the menu's own `BoxMoney`, and the
deduction is the core's (`Player::OnGossipSelect` -> `ModifyMoney(-cost)`; not measured on a bot's money
separately). The free option 38009 credits nothing (retail's free branch is the one that mostly turns the
hobo hostile); the priced one is what the guide instructs and what the quest is completable through.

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

# quick C++ iteration (no image, no container recreate): incremental build in a
# long-lived builder container, then only the artifacts are copied into the
# running worldserver and it is restarted. See docs/build-tooling.md.
./dev-loop.sh --status            # builder container + artifact state
./dev-loop.sh                     # build the working tree, deploy, restart
./dev-loop.sh --watch             # ... and repeat on every source change
./dev-loop.sh --reset             # drop the builder container + its volumes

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

# Chromie Time (patch 0065) - the records the client ships, a bot's timeline, its row
printf 'chromietime list\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
printf 'bots chromietime <botname>\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT name, level, chromieTimeExpansionId FROM characters WHERE online = 1;"
# a wrong timeline id is rejected at load with "has non existing UiChromieTimeExpansionInfo
# id in value1" - the log to check when a world-data row does nothing
grep -i 'UiChromieTimeExpansionInfo' logs/worldserver/DBErrors.log

# bot roster + auto-login pool (patch 0035)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT r.guid, c.name, r.account_id, r.enabled, r.last_login, r.last_logout
     FROM character_bot_roster r LEFT JOIN characters c ON c.guid = r.guid
     ORDER BY r.guid;"
docker logs wowmidnight-worldserver 2>&1 | grep -E 'Bot pool|roster'

# park a bot / bring it back (the roster is the pool's desired state)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "UPDATE character_bot_roster SET enabled = 0 WHERE guid = 14;"   # -> logged out
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "UPDATE character_bot_roster SET enabled = 1 WHERE guid = 14;"   # -> logged in again

# autogearing data (Zygor gear advisor -> bot_gear*)
tools/gear-compiler/import-gear.sh --check
tools/gear-compiler/compile_gear.py --check --coverage

# quest-defect triage ledger (patch 0036) - the work list of quests the server
# cannot run for a bot; most recent/hottest defects first
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT quest_id, reason, race, class, occurrences, last_seen, fixed
     FROM bot_problematic_quests ORDER BY fixed, occurrences DESC, last_seen DESC;"
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits
     FROM bot_problematic_quests WHERE fixed = 0 GROUP BY reason;"
# the error line of a first sighting is in Server.log (Appender.Server is the
# debug-level appender; Appender.Console stops at info)
grep -E "Quest defect|Known quest defect" logs/worldserver/Server.log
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
  stored key, and `.bots list` shows the frontier), and
  `0035-Bots-persist-the-bot-roster-and-auto-login-pool.patch` (the
  `character_bot_roster` roster + `BotPoolMgr`: adoption of the existing bots at
  startup, `Bot.AutoLogin.Min`/`Max` sizing and logins at startup, and the
  reconcile that relogs a lost bot, parks a disabled/online one and retries a
  login that never produced a player with a backoff; `.bots login`/`logout`
  enable/park the roster entry and `.bots list` prints the pool state), and
  `0036-Bots-record-quest-defects-in-a-triage-ledger.patch` (the
  `bot_problematic_quests` ledger: `BotMgr::LoadBotProblems`/`RecordQuestProblem`
  with the in-memory known set, the `PROBLEM_*` reason keys and the
  `ClassifyTakeQuestFailure` variant filter in `BotQuestMgr`, the
  `CHAR_SEL_BOT_PROBLEMS`/`CHAR_UPS_BOT_PROBLEM` statements and
  `Bot.Questing.LogProblems`), and
  `0037-Bots-don-t-re-apply-a-running-damage-over-time-aura-.patch` (the target-side
  half of `BotRotationMgr::DefaultGatesPass`: a step without a condition row whose
  spell keeps a periodic damage/leech aura is only re-applied within
  `DOT_REFRESH_WINDOW_MS` of that aura's expiry, so a DoT is not recast on every
  tick; `IsPeriodicDamageSpell` + `ShouldRefreshDot`), and
  `0038-Bots-let-a-rotation-step-require-the-victim-to-be-ca.patch`
  (`bot_rotation_condition.target_casting` + `BotRotationCondition::TargetCasting`,
  the `BotRotationMgr::IsCastingInterruptible` test that mirrors
  `Spell::EffectInterruptCast`, and the widened condition `SELECT`), and
  `0039-Scripts-Commands-read-and-close-the-quest-defect-led.patch`
  (`.bots problems [open|fixed] [<limit>]` / `fix <questId> <reason>`:
  `BotMgr::GetQuestProblems`/`MarkQuestProblemFixed`, the three ledger prepared
  statements, RBAC 1007 and its auth update).
  `0041-Bots-Zygor-driven-autogearing-runtime-BotGearMgr.patch` (the `BotGearMgr` runtime:
  `bot_gear*` loading, scoring and validation, the core's equip/swap sequence, the loot / 5 s /
  logout hooks, `.bots gear` + RBAC 1008), and
  `0042-Bots-learn-passive-rotation-steps-and-log-why-a-step.patch` (the rotation learns passive
  steps as proc providers and logs why a step was skipped - a follow-up to patch 0022), and
  `0043-Bots-bot-travel-time-estimates-walk-mount-hearth.patch` (roadmap item 5's first slice:
  `BotTravelMgr` / `sBotTravelMgr` with `EstimateTravelTime` pricing walk (mmaps path over
  `Player::GetSpeed(MOVE_RUN)`, great-circle fallback marked), mount (x1.6 at level 10, +2 s
  mount-up) and hearth (cast time + Zygor's 55 s + the walk from the homebind, gated on item
  6948, the 8690 cooldown, the maps and a 100 yd gain), the per-mode state/price/reason
  structs, `Bot.Travel.Estimates` and the single throttled step-entry hook
  `BotQuestMgr::LogTravelEstimate`), and
  `0044-Bots-log-a-rotation-skip-once-per-spell-instead-of-e.patch` (the rotation's
  skip diagnostics log one line per `(bot, spell)` instead of one per tick, reset on a
  level change and on logout), and
  `0045-Bots-a-bot-with-no-chosen-goal-quests-instead-of-idl.patch` (the derived goal
  default below max level is `Questing`, so a pool bot with no leader quests instead of
  standing still), and
  `0046-Bots-hunt-gameobject-loot-sources-for-item-objective.patch` (the gameobject
  half of the ITEM-objective hunt: `BotLootMgr::LootGameObject` clicking the core's own
  `GameObject::Use`, the shared `StoreLootView`, the `gameobject_loot_template` /
  `GameObjectTemplate` loot-id resolution and the creature-first ordering), and
  `0047-Bots-credit-GAMEOBJECT-and-TALKTO-objectives.patch`
  (`BotQuestMgr::CreditGameObjectObjective` — walk to the objective's gameobject, the
  goober/script path first, `Player::KillCreditGO` as the fallback — and
  `CreditTalkToObjective` with `Player::TalkedToCreature`, called from the
  `talk`/`target` step and from the objective steps; GAMEOBJECT leaves
  `DescribeUnhandledObjectives`), and
  `0048-Bots-stop-re-using-a-gameobject-the-core-refused-to-.patch`
  (`State::ObjectiveCreditStalled`, so a refused GAMEOBJECT/TALKTO credit is attempted
  once per step and logged once, instead of every action tick), and
  `0049-Bots-keep-a-route-on-the-map-the-bot-is-standing-on.patch` (the map a guide's
  content is on - `BotGuideRoute::MapId` from `AreaTable.ContinentID`, plus `_guideMaps`
  and `CHAR_SEL_BOT_GUIDE_MAPS` for every imported guide - and the map-aware
  `SelectRoute` chain walk, `ResumeRouteCursor` rejection and `GetNextRoute` cross-map
  guard), and
  `0050-Bots-name-a-target-whose-spawns-are-all-in-another-.patch` (the `target_phased`
  ledger key: `DescribePhasedSpawns` asks the world DB for a target's spawn phases and
  the kill / item-hunt / talk / gameobject exits record the ones no default-phase search
  can ever reach, roadmap item 10's investigation), and
  `0051-Bots-travel-executor-spend-the-hearthstone-when-it-.patch` (the executor:
  `BotTravelMgr::TryStartTravel` + `TravelEnabled`/`Bot.Travel.Enabled`, the charge-aware
  `IsReady` gate and the `recharging` note, the standstill requirement before the cast and the
  quest controller's casting hold around it), and
  `0052-Bots-accept-from-and-turn-in-to-a-gameobject-quest-s.patch` (the gameobject quest
  source: `BotGuideMgr::GetQuestStarterGameObject`/`GetQuestEnderGameObject` from
  `_goQuestRelations` and `GetGOQuestInvolvedRelationReverseBounds`,
  `BotQuestMgr::UseGameObjectQuestSource` walking to the source and driving
  `GameObject::Use` + the synthetic accept/choose-reward with the gameobject's guid, the
  creature-first fall-through in `DoAccept`/`DoTurnIn`, the shared file-local
  `SendQuestReward` and the `no_starter`/`no_ender` details that name a non-QUESTGIVER type),
  and
  `0053-Bots-a-transport-helper-.bots-teleport-position-save.patch` (the transport helper:
  `.bots teleport` in four destination forms + `.bots position` + `.bots save`,
  `BotMgr::GetBotLocation`/`TeleportBotTo`/`SaveBots`, `CHAR_SEL_CHARACTER_POSITION` /
  `CHAR_UPD_BOT_CHARACTER_POSITION`, RBAC 1009-1011, and
  `BotMgr::AcknowledgeTeleport` - the synthetic `CMSG_MOVE_TELEPORT_ACK` a socket-less bot
  never sends, without which a near teleport neither moves the bot nor clears
  `WaitingForTeleportAck`), and
  `0054-Bots-weapon-slot-rules-off-hand-abilities-and-quest-r.patch` (item 4's residual:
  `GetCandidateSlots`/`GetTargetSlot` delegating the slot rules to
  `Player::FindEquipSlot` (ranged/relic in the main hand, the addon's rogue/enhancement
  off-hand weapons, no one-hander beside a two-hander), `CanDualWield` mirroring
  `CanPlayerDualWield` with `CanTitanGrip` from 14, `EnsureOffHandAbility` granting the
  `CanDualWield`/`CanTitanGrip` flags a bot never learns, and
  `PickBestQuestRewardIndex` + the turn-in log line that pick the reward by score), and
  `0055-Bots-the-ledger-explains-a-CRITERIA_TREE-PROGRESS_BAR.patch` (the corrected
  `DescribeUnhandledObjectives` wording: a `CRITERIA_TREE` objective is credited by the core
  from its tree (`QuestObjectiveCriteriaMgr`) and a `PROGRESS_BAR` is the core's own aggregate,
  so the ledger names what did not complete rather than "no handler" — no bot-side credit path
  by design), and
  `0056-Bots-step-into-a-target-s-phase-instead-of-only-report.patch` (roadmap item 10's
  phasing follow-up: `BotQuestMgr::PhaseBotInto` + `State::AddedPhases` + the shared
  `GetPhasedSpawnInfo`, wired into the kill step, the item hunt, TALKTO, the GAMEOBJECT
  objective and the giver/ender searches, with the already-phased case treated as "not a phase
  defect" so the walk continues and no misleading `target_phased` row is written), and
  `0057-Bots-execute-a-flight-and-a-mount-when-they-beat-wal.patch` (the travel executor's
  remaining actionable modes: the compiled `|noway` marker (`bot_guide_step.no_walk` +
  `BotGuideStep::NoWalk`, the hop's destination being the next step's coordinate), the taxi
  (`BotTravelMgr` pricing over `TaxiPathGraph`/`PLAYER_FLIGHT_SPEED`/`TaxiPath.Cost`,
  `BotTravelMgr::BoardTaxi` learning the route's nodes and flying
  `Player::ActivateTaxiPathTo(nodes, nullptr, 0)`, and the controller's plan
  `BotQuestMgr::UpdateTravelPlan`), `BotTravelMgr::PickTravelMode` + the `no_travel_mode`
  ledger key, the mount (`EnsureMountAbility`'s level-tier riding and core-verified mount
  pick, `TryStartMount`), and the far-teleport completion in `BotMgr::AcknowledgeTeleport`
  via `WorldSession::HandleMoveWorldportAck`), and
  `0058-Bots-clear-a-travel-plan-wherever-the-cursor-moves.patch` (a travel plan belongs to the
  step that chose it, and three paths move the cursor without going through the step's own action
  - `Advance`, the two quest rewinds and the guide transition - so the reset became one helper
  `BotQuestMgr::ClearTravelPlan` called from all four; before this, a rewind could leave the bot
  walking or flying towards a node the new step no longer wanted), and
  `0060-Bots-a-portal-and-transit-travel-mode-and-travel-to-.patch` (roadmap item 5's last
  executable modes and their consumer: the portal index (world-DB `SPELLCASTER` gameobjects whose
  spell really teleports, `BotTravelMgr::LoadPortals`) and the transit index (`transports` + the
  core's own `TransportTemplate` paths, whose `TAXI_PATH_NODE_FLAG_STOP` nodes are the docks and
  whose `TransportPathLeg::Segments` carry the scheduled arrival/departure, `LoadTransit`), their
  prices (`PricePortal`/`PriceTransit`, the wait from the live transport's cycle timer, the ride
  from the scheduled arrivals) and their plans (`UpdatePortalPlan`/`UpdateTransitPlan` +
  `FinishTravelPlan`), the cross-map route travel (`BotGuideMgr::GetNextRouteRaw`,
  `BotTravelMgr::CanTravelTo`, `BotQuestMgr::UpdateRouteTravel`, `State::RouteTravelActive`, the
  `MAX_ROUTE_TRAVEL_ATTEMPTS` give-up and its `no_travel_mode` ledger row), and the sentinel fix
  that let map 0 (the Eastern Kingdoms) stop reading as "unresolved"
  (`BotGuideRoute::MAP_UNKNOWN`, `BotGuideMgr::FindZoneMapId` resolving through
  `DB2Manager::Zone2MapCoordinates`, 533 → 569 guides with a map)), and
  `0061-Bots-dismount-before-an-attack-a-mounted-player-cann.patch` (a mounted bot cannot attack:
  `Unit::Dismount()` before `Attack` at both attack sites - `BotQuestMgr::EngageObjectiveCreature`
  for a `kill` step and the item hunt, and the rotation's self-defence attack - because
  `Unit::Attack` returns false while `IsMounted()` and the mount executor keeps a questing bot
  mounted, plus the loot-store failure line naming its `InventoryResult` instead of claiming
  "no room" for every result), and
  `0062-Bots-sell-what-the-gear-advisor-does-not-wear-roadma.patch` (roadmap item 43: the sell
  decision is the gear advisor's verdict instead of a quality ceiling - `BotLootMgr::SellSurplus`
  keeps an item only when `BotGearMgr::Evaluate` calls it an upgrade or a `FutureUpgrade` (a
  type-level or `EQUIP_ERR_CANT_EQUIP_LEVEL_I` gate), never sells quest/key/protected/heirloom
  items, containers or zero-price items, does not scan worn equipment, and runs both under bag
  pressure and on a `Bot.AutoSell.Interval` sweep from `BotAI`; `Bot.AutoSell.MaxQuality` becomes
  the fallback for a bot the advisor cannot judge), and
  `0063-Bots-the-cross-map-taxi-the-map-change-a-client-trig.patch` (item 5's residual, the taxi
  half: the estimate prices an off-map hop (source node on the bot's map, destination node on the
  destination's map, a map-changing leg at `TAXI_MAP_CHANGE_SECONDS`, the landing walk marked
  `approx`), `BotQuestMgr::UpdateRouteTravel` acts on a picked taxi,
  `BotMgr::ContinueTaxiAtMapBoundary` performs the map-boundary step that only the client's
  `CMSG_MOVE_SPLINE_DONE` would trigger, the plan watchdog leaves a plan that is demonstrably under
  way alone, and the route travel waits for the landing before it resumes), and
  `0064-Bots-every-compiled-guide-is-a-selectable-route-band.patch` (the coverage check's follow-up:
  `bot_guide_map` is derived from the guides' own data - one candidate per levelling guide, faction
  from the steps, band from Zygor's label or the steps', `priority = min_level * 1000 + steps`, the
  starter rows in their own tier - and `BotGuideMgr` keeps those candidates light (key/band/faction
  only) and loads just the winner, so 622 candidates replace the 57 guides Zygor's `next=` chain used
  to reach; `SelectRoute` walks candidates in two map passes, then the chain, then anywhere).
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

Open work is tracked in [`ROADMAP.md`](ROADMAP.md) — **status only**: what is still open, what it
needs, and the decisions waiting on the user. Delivered items are in
[`ROADMAP-done.md`](ROADMAP-done.md) under the **same item numbers**, one line and one artifact
each, so a reference such as `roadmap item 5` resolves by number in one of the two files. The
designs, measurements and traps behind both are verbatim in
[`docs/history/`](docs/history/) (`roadmap-narrative.md`, `roadmap-done-narrative.md`,
`framework-log.md`, `roadmap-handoffs.md`). The
*Status* table above and the feature sections in this file describe what is implemented.

### Notes / risks

- **A `sql/updates` migration must take a FREE id, and an id newer than the newest applied row** (`SELECT name FROM
  updates ORDER BY name DESC LIMIT 1` in that database). A file whose id is not newer is **skipped silently** - and if the
  new binary prepares a statement that uses its column, the worldserver **crash-loops** with `Could not prepare statements
  of the Character database` / `Unknown column ... in 'field list'`. Found 2026-09-27 (item 123): item 122's proof migration
  first used `2026_09_27_01`, which `2026_09_27_01_characters_no_starter_triage.sql` already held.
- **Both the live stack and a slice must mount the branch tree's `sql/`, or the auto-updater reads the *image's* stale copy
  and skips branch migrations.** The live stack only gained this on 2026-09-27 (`docker-compose.yml`:
  `./trinitycore/sql:/home/circleci/project/sql:ro`; the slice override had it earlier, which is why slices applied branch
  migrations while the live stack did not).
- **`docker compose up -d --force-recreate worldserver` restores the IMAGE's binaries**, silently reverting a
  dev-loop-deployed branch build. Order that works: recreate (if a mount/config changed) **then** `./dev-loop.sh --force` -
  and always confirm with `docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version` afterwards.

- **Client-data skew: resolved 2026-09-26.** `data/dbc` + `cameras` + `gt` had been extracted from
  client **69814** while the live client was **69933**; they were re-extracted from 69933 (the
  extractor announced `Detected client build 69933`) and validated before the worldserver restarted:
  `wowdb2 check` = 374/374 layouts ok, item 1357 → `StartQuestID 26353`, spells 30455/44544/190356
  present, the Chromie gossip link intact (records 32282/31216 → `GossipOptionID` 51901/51902), the
  gear item-type coverage unchanged (13 classes / 53 rulesets / 565 stat rows / 411 item-type rows),
  `DBErrors.log` did not grow. Rollback copies: `data/{dbc,cameras,gt}.69814`.
- **Extraction mask gotcha:** use the tested `mapextractor … -e 15` (dbc + maps + cameras + gt).
  `-e 13` extracts **cameras and gt only** and leaves `data/dbc` **empty** — after any manual
  extraction, check `find data/dbc -type f | wc -l` (expect 1125) before restarting the server.
- **Image vs dev-loop drift:** the live stack can silently run a `dev-loop.sh` binary instead of the
  image. `./stack.sh live` and `./work.sh promote --check` print that drift (`…+` in the version
  banner), and `./work.sh promote` rebuilds the image and re-stands the stack on the committed series.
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
├── dev-loop.sh                  # fast C++ loop: incremental build + artifact deploy (docs/build-tooling.md)
├── stack.sh                     # per-slice stacks: worktree + reflinked DB + portless compose (docs/dev-stacks.md)
├── stacks/                      # per-slice state (gitignored except compose.slice.yml): trees, DB clones, logs
├── AGENTS.md                    # this file: auto-loaded project context (current state, architecture, config, commands)
├── ROADMAP.md                   # open work only: status, what it needs, the calls waiting on you
├── ROADMAP-done.md              # delivered items only: one line + the artifact per item number
├── configs/                     # bnetserver.conf, worldserver.conf
├── data/                        # extracted dbc, maps, vmaps, cameras, gt, mmaps
├── initdb/01-create-databases.sh# mysql first-boot init (DBs + trinity user)
├── mysql/                       # MySQL data directory (persistent)
├── tdb/                         # TDB_full_{world,hotfixes}_1210.26091_*.sql
├── local_sql_fixes/             # local DB fixes (world/characters) + cpp/ (patch series + work.sh branch workflow)
├── tools/                       # guide-compiler + rotation-compiler + gear-compiler (local data import)
├── dev-tools/wowdb2/            # one maintained DB2/WDC5 reader + CLI (client-data queries; roadmap item 51)
├── .omp/tools/wow_db2.ts        # the same reader exposed to oh-my-pi as a custom tool
├── docs/                        # designs + guides (bot-questing-strategy, bot-autogearing, build-tooling, dev-stacks)
│   ├── history/                 # the moved append-only narrative (framework-log.md, roadmap-handoffs.md)
│   └── reference/               # vendored upstream reference material (gm-commands.md)
├── nokrebcore-findings.md       # reference mine: the NokrebCore Windows repack (portability verdicts)
├── voidspark-findings.md        # reference mine: Voidspark / Playerbot V2 (LFG + dungeon design, GPLv2)
├── roleplaycore-findings.md     # reference mine: RoleplayCore (retail systems + portable stock fixes)
├── stefalwow/                   # gitignored reference fork (source of the Chromie Time port)
├── Voidspark/                   # gitignored reference tree (a Playerbot V2 port)
├── RoleplayCore/                # gitignored reference fork (same upstream base; see roleplaycore-findings.md)
├── client/                      # btrfs reflink (CoW) copy of the 12.x client
├── logs/                        # extraction logs + worldserver/, bnetserver/ appender logs
├── extract-client-data.sh       # 4-stage extraction pipeline
├── update-client.sh             # reflink ./client to the live (patched) game client
├── update-trinitycore.sh        # pull master source + rebuild local Docker image (self-update)
├── update-tdb.sh                # fetch latest TDB release + repoint compose
└── trinitycore/                 # TrinityCore master git clone
```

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

# fast C++ / SQL iteration (incremental build + artifact deploy; docs/build-tooling.md)
./dev-loop.sh --status
./dev-loop.sh --watch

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

Two syntax traps the vendored table hides, both of which cost a round here:

* **`.lookup item <text>` looks up by *name*, not by id** (`$itemname`, and a partial — even
  multi-word — name matches: `.lookup item Chasm Ooze` → `58204 - Chasm Ooze`). Handed an id it
  simply answers `No items found`, which reads exactly like "the item does not exist"; the id
  form is **`.lookup item id <id>`** (`58204 - Chasm Ooze`). The wiki table lists the name form
  and `.lookup spell id` but not the item one, although the code has it. Used correctly it is the
  cheap oracle for "does the *server* know this item" — it is what settled quest 26347's blocked
  loot as a full bag rather than a missing item template.
* the per-command `timeout` is load-bearing and the attach does not detach on EOF, so several
  commands in one pipe are fine but a command that waits for input will eat the rest.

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
|`2026_09_26_00_world_chromie_time.sql`|Chromie Time world data (patch 0065) reviewed per row: 19 `CONDITION_CHROMIE_TIME` (61) terrain-swap conditions (an era's terrain is hidden in the timelines that must not show it), Chromie's gossip menu 25426 options with their state conditions, and the `npc_chromie_timewalking` script binding on creature 167032.|
|`2026_09_26_02_world_quest_26209.sql`|Item 46 / patch 0081: `npcflag \|= 1` + `ainame = 'SmartAI'` on the four homeless NPCs (42383/42384/42386/42391), and SmartAI on the priced **2-copper** gossip option 38008 (menu 11635, `OrderIndex 1`) — a random phase 1..5, four phase-gated `SMART_ACTION_CALL_KILLEDMONSTER` rows crediting 42414..42417 with target 7, so one bribe in five buys nothing and one successful bribe grants one clue. Live 19:33:29; 20 `smart_scripts` rows; idempotent (re-applying leaves the same state MD5).|
|`2026_09_26_03_world_brutosaur_vehicle.sql`|Item 63: the Trader's Gilded Brutosaur (`465235`) — `creature_template 305.VehicleId = 8702`, the two `vehicle_template_accessory` rows (`231086` Melanie seat 0, `231085` Killia seat 1, `summontype 6, summontimer 30000`), the auctioneer (`2097152`) / mail (`67108864`) npcflags, and the `vehicle_seat_addon` exits for seats 24814/24815. It deliberately takes nothing else from `SQL Fixe.sql` (no `REPLACE INTO creature_template`, no spellclick row). Live 19:33:29; the seated passengers are server-side observable, the auction/mail **frames** need a real client, so the summon-and-look check is the reporting user's.|
|`2026_09_27_09_world_azure_vault_crystal_trash_dormant_stun.sql`|Item 140, the root cause of the Azure Vault (map 2515) Crystal Fury/Crystal Thrasher passivity: the **11 spawns** of `187160`/`187139` carry `creature_addon.auras = 375407` ("Ready Defense"), whose only effect is `SPELL_AURA_MOD_STUN` at duration `-1` — `AuraEffect::HandleAuraModStun` → `Unit::SetStunned` roots the creature, clears its target, `CastStop`s it, and `Unit::CanFreeMove()` is false while stunned, so it can neither move nor fight. A per-**spawn** aura (no `creature_template_addon` row for these entries, and no other creature in the world database carries 375407), cleared for exactly those 11 spawns. Nothing in this branch or in `stefalwow` ever removed it (no `AIName`/`ScriptName`, zero `smart_scripts` rows on map 2515, no `spell_script_names`/`spell_area` row), so it is inert data standing in for unimplemented content, not a running mechanic. The *other* half of item 140 — `196116`'s `faction 0`, which `ObjectMgr::CheckCreatureTemplate` rewrites to the friendly faction 35 — is the sibling file `2026_09_27_08_world_azure_vault_crystal_fury_faction.sql` (faction 14). Verified in the `azuretrash` slice stack (branch `slice/azuretrash`, rev `c9739424063c`): a bot standing on the pack produced no engagement for 45 s before, and engages after.|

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


### `SQL Fixe.sql` — the mount fixes: the foreign file was not applied (item 63 shipped its own, 2026-09-26)

`SQL Fixe.sql` (repo root, 590 lines, tracked) is foreign data from an older build: its own first line says
*"The lines have not been updated on the new server"*, its `VerifiedBuild`s are 56110/64502 and ours are 69497.
Its mount sections (lines 353-441) cover the Traveler's Tundra Mammoth (H `61447` / A `61425`), the Trader's
Gilded Brutosaur (`465235`) and the Grand Expedition Yak (`84101`). **Verdict: not cleanly applicable - nothing
from it was applied**, because every column it needs exists here (so it would apply *silently*) while our data is
already newer:

* **The mammoths are fully wired in our TDB**: `creature_template` 32640/32633 with `VehicleId` 313/312, the
  passengers 32641 `Drix Blackwrench` / 32642 `Mojodishu` / 32638 `Hakmud of Argus` / 32639 `Gnimo` with their
  npcflags, the `vehicle_template_accessory` pairings, and the SmartAI at the very same `entryorguid`s the file
  writes (`source_type 0` triggers 32638/32639/32641/32642 and `source_type 9` bodies 3263800/3263900/3264100/
  3264200). Its `REPLACE INTO` rows would replace current rows with older ones.
* **The Brutosaur block is not applicable as written**: it repurposes entry **305 `White Stallion`** as the mount's
  vehicle (`creature_template` REPLACE + `vehicle_template_accessory` -> 231085/231086 + `npc_spellclick_spells
  (305, 465235, 1, 0)` + seat exits 24814/24815). Its *entry choice* turned out to be faithful - the mount aura's
  `EffectMiscValue1` **is** 305 (see the shipped file below) - but the block rewrites 305 from an older build and
  adds a spellclick row the mount does not need, which would make the one *spawned* 305 (map 1, `-8336 770`)
  clickable to mount. Its author hacked around the same missing-template gap roadmap item 63 records.
* **The Yak is wired too** (`62809` -> `62821 Mystic Birdhat` seat 0, `62822 Cousin Slowhands` seat 1). What we lack
  is only flavour: `creature_text` for 62821/62822 is empty, and so is `vehicle_seat_addon` for seats
  11333/11334 (yak; the brutosaur's own 24814/24815 exits shipped with item 63). That addition is safe (pure
  addition, no overwrite) and is *not applied* either - it fixes nothing that is broken.
* **Its "dungeon finder entrances" block (lines 40-334, 291 `lfg_dungeon_template` rows) does not cover the
  Dragon Isles dungeons**: it carries legacy ids (204 ... 2290, 61609-era) and no `2356`/Neltharus/map 2519, so it
  does **not** close the gap that leaves the LFG teleport target at `(0,0,0)` (roadmap items 49/52). Our DB has
  37 `lfg_dungeon_template` rows and none for those dungeons.
* Unassessed (per-row only, same "overwrite with an older build" pattern): Haranir races, NPC Morae 17434, a
  `class_expansion_requirement` row, two self-labelled *temporary* spell fixes (Glacial Advance 194913, Frozen
  Dominion 377226) and quest 78531 Urgent Recovery.

**Item 63 shipped from this assessment (world SQL `2026_09_26_03_world_brutosaur_vehicle.sql`, live 2026-09-26
19:33:29).** The client's own data decided the ids: `SpellEffect` for `465235` has `EffectMiscValue1 = 305`, i.e.
**305 *is* the creature the mount aura creates** - compare the working passenger mounts (`61447` -> `32640`, whose
`VehicleId 313` is what makes the mammoth work) - so the shipped file gives 305 `VehicleId = 8702` (the kit with
seats 24814/24815), the two `vehicle_template_accessory` rows in our working mounts' `summontype 6, summontimer
30000` shape (Melanie `231086` seat 0, Killia `231085` seat 1), the auctioneer/mail npcflags and the seat exits,
and takes nothing else from the foreign file - no `REPLACE INTO creature_template`, no `npc_spellclick_spells`
row. The seated passengers are server-side observable; the auction and mail **frames** need a real client, so the
summon-and-look check is the reporting user's. File inventory: *Current fixes* above.


### Passenger mounts (vendor passengers): the recipe (verified live 2026-09-26)

A mount that carries passengers (`vehicle_template_accessory`) needs all four of these - each was load-bearing on
the Traveler's Tundra Mammoth, the Grand Expedition Yak and the Trader's Gilded Brutosaur:

1. `creature_template.<vehicle>.VehicleId` = the kit the client's own mount aura names (read it with
   `dev-tools/wowdb2 get Vehicle --id <kit>`; the spell's `EffectMiscValue1` is the creature the mount creates).
2. a `npc_spellclick_spells` row for that vehicle **whose spell is *not* a ride aura** - the mount's own
   `SPELL_AURA_MOUNTED` spell is the right choice. This is the crux and it is counter-intuitive:
   `Vehicle::InstallAccessory` boards accessories itself with `Unit::HandleSpellClick`, which requires the row's
   spell to carry a control-vehicle aura. When that call **succeeds**, the client draws the passenger as a mounted
   NPC *standing on the ground* beside the vehicle. Pointing the row at a mount aura makes the call fail, leaving
   the passengers' own AI as the only board - which is the placement that works. (That call then fails on every summon, which is the intended state; before patch 0083 it wrote the
   error-level line `Spell N specified in npc_spellclick_spells is not a valid vehicle enter aura!`, and the patch
   downgraded it to debug - a non-ride spell here is a legitimate configuration, not a defect.)
3. `creature_template.ainame = 'SmartAI'` on every passenger plus one row each:
   `SMART_EVENT_UPDATE (60, 1s)` -> `SMART_ACTION_ENTER_VEHICLE (155, seat)` ->
   `SMART_TARGET_OWNER_OR_SUMMONER (23)`, the seat taken from that NPC's own accessory row. Without `ainame` the
   rows are skipped at load (`SmartAIMgr: Creature entry N is not using SmartAI, skipped loading`).
4. the accessory rows themselves with `minion = 1` - the fate binding: the vehicle's uninstall removes the
   passenger on a dismount.

**Never add a second board** beside the installer's one: re-boarding an already-seated accessory drives
`Unit::_EnterVehicle`'s "reenter in a new seat" path, and a join that does not complete is aborted by
`VehicleJoinEvent::Abort`, which **unsummons** the accessory (that is how a passenger disappears mid-ride, and how
the mammoth's Hakmud vanished in the first attempt).

Shipped as `local_sql_fixes/world/2026_09_26_03_world_brutosaur_vehicle.sql` (vehicle 305) and
`..._2026_09_26_05_world_mount_passenger_ai_seating.sql` (32633/32640/62809); roadmap items 63 and 65.

### The Dragon Isles dungeon entrances — where an LFG teleport lands (`slice/slice-dungeondata`, 2026-09-26, roadmap items 49 + 52)

`BotLfgMgr` (patch 0080) can fill a queue and take a five-bot party to LFG state `dungeon` with no client
anywhere, but the **teleport target** was missing: with no `lfg_dungeon_template` row (and no usable
`areatrigger_teleport`) for a Dragon Isles dungeon, the party landed at the map's origin — the kept
`LfgVerify` logs show `Player Trailbot is being teleported in to map 2519 (x: 0, y: 0, z: 0) Result: 0`.
The data gap is closed; the derivation and the recipe are below.

**The code path (all of it is world data, no C++)**

* `LFGMgr::LoadLFGDungeons` (`LFGMgr.cpp:218-269`) reads `lfg_dungeon_template` and copies the row's
  `position_x/y/z/orientation` into `LFGDungeonData::x/y/z/o` — that table is the *only* source of the LFG
  teleport target (`.name` is informational; the map comes from `LFGDungeons.db2`).
* `LFGMgr::TeleportPlayer` (`LFGMgr.cpp:1437-1461`) teleports to exactly those values:
  `player->TeleportTo({ .Location = WorldLocation(mapid, x, y, z, orientation), .LfGDungeonsId = dungeon->id })`
  (`fromOpcode` = the bot's own server-side call, so no group member's position is borrowed).
* A dungeon whose row is *absent* (or all-zero) falls back to `sObjectMgr->GetMapEntranceTrigger(dungeon.map)`
  (`ObjectMgr.cpp:7295`), which scans `areatrigger_teleport`. This world DB has **zero** `areatrigger_teleport`
  rows whose `PortLocID` is a `world_safe_locs` row on a Dragon Isles instance map, so the fallback logs
  `Failed to load dungeon <name> (Id: <id>), cant find areatrigger for map <map>` and `continue`s — and that
  `continue` **also skips the `CachedDungeonMapStore[...]` insert two lines below** (`LFGMgr.cpp:276-277`),
  which is why a random *category* join (`JoinLfg(bot, roles, {2350})` → `GetDungeonsByRandom(2350)` →
  `CachedDungeonMapStore[172]`) was refused with `Result: 34` / `LFG_JOIN_NO_SLOTS` and why the fixed rows fix
  the category path too.

**Deriving the rows from the client's own data** (49 rows, one per LFG id; the file is
`local_sql_fixes/world-staging/2026_09_26_06_world_lfg_dragon_isles_entrances.sql`, evidence in its header)

1. `LFGDungeons.db2` gives each id's `TypeID`/`MapID`/`DifficultyID`/`GroupID`/`RandomID` — the eight five-man
   maps are 2451 Uldaman, 2515 Azure Vault, 2516 Nokhud Offensive, 2519 Neltharus, 2520 Brackenhide Hollow,
   2521 Ruby Life Pools, 2526 Algeth'ar Academy, 2527 Halls of Infusion. `Map.db2` names them and confirms
   `InstanceType = 1` / `ExpansionID = 9`; `MapDifficulty.db2` supplies the gate the core itself applies
   (`if (TypeID != LFG_TYPE_RANDOM && !GetMapDifficultyData(MapID, DifficultyID)) continue;`), so only ids the
   core actually loads are written.
2. Each of those maps has **exactly one** `world_safe_locs` row *on that map* — the instance-entrance safe loc
   the client's own entrance areatrigger resolves to (`Player::GetInstanceEntrance` reads the same table):
   `100028` Neltharus (70.6448, -779.064, 72.6027), `100030` Ruby Life Pools, `100024` Brackenhide Hollow,
   `100020` Halls of Infusion, `100026` Nokhud, `100018` Algeth'ar, `100022` Azure Vault, `100032` Uldaman.
   `world_safe_locs` is this server's copy of the client's WorldSafeLocs data (TDB import; ids 1/2/100 are the
   classic DBC ids), and it is corroborated twice: `game_tele` ships a `<X>Dungeon` row per dungeon at the
   **same** coordinates (delta 0.0 on all 24 floats) whose `orientation` is `Facing * pi/180` to <5e-6 rad, and
   the map-2444 open-world half of each pair sits adjacent in id order.
3. Not derivable, so **not** written: `areatrigger_teleport` (the open-world AreaTrigger id → safe loc pair).
   `AreaTrigger.db2` has no row on map 2444 within 80 yd of any of the eight portal positions, and the client's
   modern entrance teleports live in `AreaTriggerCreateProperties` / `TieredEntrance` / `JournalInstanceQueueLoc`,
   none of which this core loads (wowdb2 has no layout for them). It is also not needed: with a
   coordinate-bearing row the fallback is never reached. Not covered either: the three raid maps (2522 Vault of
   the Incarnates, 2549 Amirdrassil, 2569 Aberrus) and 2579 Dawn of the Infinite — no `world_safe_locs` entrance
   row exists on 2522/2549/2579 at all, and 2569's single row is a raid entrance (outside item 49's ask).

**A reader quirk found on the way (wowdb2, for the owner to fix).** `LFGDungeons.db2`'s `Name` column decodes
**one `record_size` (36 bytes) past** the real string start, so names come out as suffixes (`e Hollow` for
2356, `alls of Infusion` for 2360) — while every *numeric* field is correct. Cross-check: the core's own load
errors print the right names and the right maps for exactly those ids (`Failed to load dungeon Neltharus
(Id: 2357), cant find areatrigger for map 2519`, `Ruby Life Pools (Id: 2360) … 2521`, `Algeth'ar Academy (Id:
3119) … 2526`), and the 49 ids the core lists there are **exactly** the 49 ids the file writes. `Map.db2`
strings decode correctly, so names were taken from there. Any future LFG/client-data question should read
`Name` from `Map.db2` or the core log, not from `wowdb2 … LFGDungeons`.

**Verified end to end in `slice/slice-dungeondata`** (its own reflinked DB, patch-0080 binary
`dd69faa7a798`, config `Bot.Dungeon.{Enabled,QueueWithoutPlayer}=1`, `DungeonId=2356`, `PartySize=5`,
`Bot.AutoLogin.Min=Max=6`, `Logger.lfg=2,Console Server`; SQL applied by hand, worldserver restarted):
`>> Loaded 84 lfg dungeon templates in 1 ms` (86 rows in the table: the 49 new ones all resolve, the 2
pre-existing bad ids are the same 2 the live stack drops), **zero** `contains coordinates for wrong dungeon`
lines, five bots with no human take LFG dungeon 2356, and all five teleports now read
`Player <bot> is being teleported in to map 2519 (x: 70.6448, y: -779.064, z: 72.6027) Result: 0`.
`.bots position` then reads the party **on map 2519 inside the instance** and they walk (`Trailbot`
`(-470.1, -724.5, 71.3)` → `(-832.4, -687.9, 70.4)`; `Levelbot` `(-1030.9, -721.7, 67.5)` →
`(-1394.6, -702.8, 65.8)`; the landing spot is `(70.6, -779.1)`). The `Could not load MMAP
name:Neltharus, id:2519, x:31, y:32 … result: 2` lines are the tiles *outside* the extracted navmesh
(`mmaps/2519_*.mmtile` exists for 31_33, 31_34, 32_32-34 and 33_33 only; the tiles the party walks in
load), not a blocker. What still blocks past the landing: **fighting**.
Map 2519 has **no creature spawns in this world DB** (`world.creature` count 0; 2516/2519/2520/2527 are all
empty — only 2451, 2515, 2521 and 2526 ship creatures), and no bot code runs an instance yet
(`BotGoal::Dungeoning` is still a placeholder, item 49's later step), so the party simply walks toward its
quest-guide point. The entrance data is done; the instance population and the dungeon goal are not.

**Two log-reading gotchas, and item 52's category blocker closes with the same rows.**

* A `Result: 6` LFG teleport line does **not** mean the party failed to enter. `LFGMgr::TeleportPlayer`
  takes the `else` branch — `error = LFG_TELEPORT_RESULT_NO_RETURN_LOCATION` (6) plus a
  `SMSG_LFG_TELEPORT_DENIED reason: 6` — whenever the member is *already* on `dungeon->map`, and still logs
  `Result: 6` for the teleport it correctly skipped. A re-run whose party was already inside Neltharus logged
  exactly that for all five while they stood in the instance (kept as `Server-2356-already-inside.log`); only a
  teleport from another map reads `Result: 0`.
* With a coordinate-bearing row present, the `continue` that used to skip the
  `CachedDungeonMapStore[group]` insert (`LFGMgr.cpp:276-277`) never fires, so the *random category* path is
  restored too: `Bot.Dungeon.DungeonId = 2350` (Random Dungeon (Dragonflight)) now queues
  (`SMSG_LFG_JOIN_RESULT … checkResult: 0`), forms the group and teleports the party to the concrete dungeon
  the finder picked — `map 2527 (x: -0.370431, y: 228.269, z: 20.8162) Result: 0`, i.e. 2364 Halls of Infusion
  (kept as `Server-category-2350-run.log`) — where item 52 recorded `LFG_JOIN_NO_SLOTS` for the same call.

### `prereq_missing` triaged per chain head (2026-09-26, slice `slice-prereq`)

The ledger's biggest bucket (`prereq_missing`, 364 open rows / 4 516 `occurrences`) is **not** one defect: it is
the successor side of whatever blocks a chain head. Triage therefore walks each row's `detail` back to the head
it hangs off and asks what the *head* actually is. Re-read the live table with recency, never with hits:

```bash
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits,
          SUM(last_seen > NOW() - INTERVAL 3 HOUR) live FROM bot_problematic_quests
     WHERE fixed=0 GROUP BY reason ORDER BY hits DESC;"
# the rows the *running process* saw (its start time is in the banner: 2026-09-26 13:40:17 -0700):
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT quest_id, LEFT(detail,90) detail, occurrences, decision, last_seen
     FROM bot_problematic_quests WHERE reason='prereq_missing' AND fixed=0
      AND last_seen > '2026-09-26 20:40:00' ORDER BY last_seen DESC;"
```

**Measured 2026-09-26 21:09 UTC**: 670 rows total, 485 open / 185 fixed; `prereq_missing` 364 open / 4 516 hits,
of which **43 rows / 848 hits are inside the current process run** (the rest is a stale tail whose `last_seen`
predates it, mostly Westfall). Every one of the 43 hangs off **nine** heads:

| head | what blocks it | class | live rows / hits |
|---|---|---|---|
| 26729 `Water Elementals` (+26730) | giver **43885 has no `creature` spawn** | data | 6 / 120 |
| 26742 `Bloodscalp Insight` | giver **43886 has no spawn** | data | 3 / 60 |
| 26745 `Favored Skull` (+26746) | giver **42736 has no spawn** | data | 6 / 109 |
| 26749 `Priestess Thaalia` (+26772-26776) | giver **43884 has no spawn** | data | 13 / 242 |
| 26723 `The Fate of Morbent Fel` (+26722/26724/26725/26753/26754) | giver **43861 has no spawn** | data | 5 / 90 |
| 26340 `The Hunt` (→ 583) | the prerequisite is Horde-masked, the Alliance route accepts 583 straight from Barnil Stonepot | ours → route artifact | 3 / 64 |
| 195/196 `Raptor Prowess` (→ 197) | **the `turnin` step carries no coordinate**, so a COMPLETE quest is never handed in | ours → bot_gap | 1 / 39 |
| 26720 `A Curse We Cannot Lift` (→ 26760) | item 62's own `quest_item_missing` (the head sits INCOMPLETE) | other bucket | 1 / 31 |
| 26793 `The Weathered Grave` (→ 26794-26797) | head reported COMPLETE, `turnin` coordinate *and* ender fine, cursor left the step with no turn-in line | unverified → needs_recheck | 4 / 65 |

The two `ours` findings are controller gaps, both fixed by that patch:

* **A guide step with no coordinate had no walk target at all.** Zygor puts the coordinate on a sibling
  `talk`/`kill` row, and the compiled routes keep that shape: **1 455 `accept` and 1 449 `turnin` rows** in
  `characters.bot_guide_step` carry `coord_frame IS NULL` (2 of the 24 437/23 970 of those actions; the
  Northern Stranglethorn "Tiger/Raptor" chain 186-197 is entirely made of them). `MoveToResolved` then logged
  `no usable coordinate to travel to; skipping` and advanced, so the giver was never reached (the quest stays
  NONE behind its `accept`) or the ender never reached (a COMPLETE quest stays COMPLETE and every successor
  records `prereq_missing`). `MoveToResolved(bot, state, step, npcId)` now falls back to the nearest spawn of
  the giver/ender the caller already resolved (`FindCreatureSpawn`, cached per entry, bot's map only). The
  quest's own POI confirms the target: 187's `quest_poi -1` blob is `(-11636,-81,16)` and 717's spawn is
  `(-11636.2,-80.8,16.3)`.
* **The successor cascade did not cover a prerequisite this bot can never take.** 0068/0071 skip a successor
  whose blocking quest was given up on or has no starter of any kind; 583 "Welcome to the Jungle" instead sits
  behind 26340 "The Hunt", whose race mask (12261800583900083122) excludes every Alliance race while the
  Alliance family of the same compiled guide accepts 583 from Barnil Stonepot (716). `DoAccept`'s cascade now
  also skips when `BlockingPrerequisiteIsVariantForBot` (race/class mask; deliberately not level, which a bot
  can outgrow) holds.

**The residual is not the controller's to fix, and the numbers say so.** The Westfall super-chain
(26209 → 26214 → 26215 → … → 26761, 96 open rows / 1 693 hits, `last_seen` ≤ 17:59) is downstream of quest
26209's uncreditable objectives (item 46's fix, world SQL `2026_09_26_02` + patch 0081); every one of its rows
is `route_artifact`. And a successor whose bot cursor is already *past* an unaccepted head (Trailbot at step
236, `accept 26730`, with 26729 never taken) cannot be helped by any walk: the rewind only targets quests *on the
log*, so the row is re-recorded **once per route pass** — measured: 26730 (race 1, class 1) went from 12 to 13
`occurrences` in one pass (~6 min), not per tick, because `GivenUpQuests` skips the successor as a unit for the
rest of the route (0068/0071). Changing that count-up (`occurrences`) would delete the only signal that says the
route is still stuck there, so it was deliberately left alone.

**Data fix staged**: `local_sql_fixes/world-staging/2026_09_26_01_world_northern_stranglethorn_quest_givers.sql`
— five `creature` spawns (guids 397130-397134, a verified-free block) for 43885/43886/43884/42736 at their quest
POIs (and 43861 at Sven Yorgen's) with the per-row evidence in the header. Applied by hand to the slice
(clone DB) and verified there, not applied to the world DB.

**Decisions written** (`.bots problems decide <quest> prereq_missing <decision>`, 32 rows, all confirmed with
"is now '<decision>' (fixed is unchanged)"); the same effect as SQL for the live ledger:

```sql
UPDATE bot_problematic_quests SET decision='data_gap' WHERE reason='prereq_missing'
  AND quest_id IN (26722,26724,26725,26730,26731,26743,26746,26747,26753,26754,26772,26773,26774,26775,26776);
UPDATE bot_problematic_quests SET decision='bot_gap' WHERE reason='prereq_missing'
  AND quest_id IN (187,188,192,195,196,197);
UPDATE bot_problematic_quests SET decision='route_artifact' WHERE reason='prereq_missing'
  AND quest_id IN (193,26737,26760,583);
UPDATE bot_problematic_quests SET decision='needs_recheck' WHERE reason='prereq_missing'
  AND quest_id IN (26733,26739,26765,26794,26795,26796,26797);
```

**Verified in `slice/slice-prereq`** (own reflinked DB, the `slice-prereq` binary, `Bot.AutoLogin.Min=Max=4`, the
staging SQL applied by hand, worldserver restarted; two bots parked with `.bots logout`, their
`character_bot_route` cursor and `characters` position written by hand — nothing injected into a quest state
that the bot did not earn). Both `prereq_missing` mechanisms, verbatim:

```
# accept half: the giver is not spawned before the fix and is 660 yd away after it (bot at (-11850,183))
Bot 'Furybot' step 224/617 (accept) quest 26745 npc 0: no coordinate
Bot 'Furybot' step 224 (accept) quest 26745: giver 42736 not in range (the step has no coordinate, so there is nothing to walk to)
Bot 'Furybot' accepted quest 26745 (quest level 20, bot level 20)

# turn-in half: 195 COMPLETE on the log, cursor on its coordinate-less turn-in step, 1249 yd from the ender
Bot 'Levelbot' step 283/617 (turnin) quest 195 npc 0: no coordinate
Bot 'Levelbot' step 283 (turnin) quest 195: ender 715 not in range (the step has no coordinate, so there is nothing to walk to)
Bot 'Levelbot' turned in quest 195 (quest level 26, bot level 26, 3600 xp)
Bot 'Levelbot' skipped 5 already-satisfied step(s), now at 289/617     # …and 196's kill step ran: 197's chain is live again
```

`grep -c "no usable coordinate to travel to; skipping"` over that whole run: **0** (the live stack, on the
pre-patch binary, printed it for every one of those steps: `Bot 'Jonah' step 224 (accept) quest 26745: giver
42736 not in range …` / `… no usable coordinate to travel to; skipping`). One regression found *by* that run and
fixed in the same patch: MoveToResolved's own `DiagStep` line alternated with the caller's, and `DiagStep`'s
throttle is keyed by `(step, reason)`, so the pair logged both lines every tick of a long walk — the fallback is
now deliberately silent.

### The give-up set survives a relog (2026-09-27, slice `PrereqCascade`, roadmap item 98)

`prereq_missing` **26775** (99 occurrences) / **26776** (92) were the hottest open rows and still live although
0067/0068/0071 record a successor whose prerequisite was abandoned **once** and skip it as a unit. The skip was
working: within one pass the successor's accept is entered once, the cascade's `emplace(...).second` branch fires
and `AdvancePastQuest` skips the rest of its steps. What the pair shows is the **lifetime of the guard those
branches rest on** — `State::GivenUpQuests` is cleared by `EnsureStarted` on every login
(`BotQuestMgr.cpp:2620`) and the whole state is erased by `StopBot` at logout (`:3156`) — so a bot resuming the
*same guide* started the pass over: it re-ran the head's rewinds, re-attempted every successor accept and
re-recorded every row. Measured live with no data change: 26775 99 -> **105** and 26776 92 -> **98** between
06:35 and 07:22 UTC, each re-hit within seconds of a relog (the live log's `06:31:12 give up on 26773` ->
`06:31:15 skipping 26776` sequence repeats once per session, and the route's own `requeueing unfinished quest
26736 at step 61` leaves the cursor *before* the chain again, so the next pass walks straight back into it).

`character_bot_route` — already the bot's per-guide memory that survives a restart (`guide_key`, `step`, `goal`)
— now carries the give-ups too, in the new `giveups` column (`quest=head:reason` entries): written by
`SaveRouteCursor` (throttled with the cursor, and on logout through `FlushRouteCursor`) and restored into
`State::GivenUpQuests` when the cursor is resumed. An entry is restored only while the ledger still holds its
head + reason **open** (`BotMgr::HasOpenQuestProblem`, the new reader of the `fixed` flag), so `.bots problems
fix` remains the retry channel: closing the row makes the quest attemptable again at the next login, and a route
selected from scratch still starts with nothing abandoned.

Measured on `slice/prereqcascade` (Human Warrior 25, race 1 class 1, seeded onto the live chain: 26773
INCOMPLETE, cursor at step 227 of the 310-step Northern Stranglethorn route, the zone content between the chain's
accepts rewarded as the live bots have it), three relogs per arm:

| arm | 26773 `objective_no_credit` | 26774 | 26775 | 26776 |
|---|---|---|---|---|
| before | 1 -> 2 -> 3 | 9 -> 10 -> 11 | 14 -> 15 -> 16 | 9 -> 10 -> 11 |
| after | 4 (once) | 12 (once) | 17 (once) | 12 (once) |

Every *before* relog re-ran `giving up on quest 26773 after 3 rewind(s)` and re-recorded all three successors;
after, the first session (empty cursor blob) records each row once and every later relog logs `resumed 4
quest(s) … had already given up on for it` and records nothing (the rows stay at 26775 oc 17 / 26776 oc 12 while
the bot walks on). The class this closes is every row a bot's own route abandoned: 589 open guide-scoped rows
carry 6 274 hits of which **5 685 are repeats** - the give-up reasons alone are 530 rows / 5 882 hits / 5 352
repeats (`prereq_missing` 397 / 4 990, `objective_no_credit` 85 / 704, `quest_declined` 27 / 122,
`step_kills_bot` 21 / 66; 07:21 UTC). The chains already carrying a head note are 26773 ->
26774/26775/26776, 26730 -> 26731, 26746 -> 26747, 26795 -> 26796/26797, 26742 -> 26743, 26729 -> 26730,
26736 -> 26737, 26809 -> 26810-26814, 26599 -> 26600/26602, 26732 -> 26733, 26684 -> 26685.

**Trade-off, deliberately taken:** a row's `occurrences` no longer counts up once per relog. The "this route is
stuck here" signal is the open row itself (still written once, with `last_seen`, `detail` naming the head) plus
the per-login resume line — the previous note in this file ("changing that count-up would delete the only
signal") is what item 98 was filed against, and the roadmap asked for the once-only recording.

### The chain heads behind `prereq_missing`, classified and closed (2026-09-27, slice `prereqheads`, roadmap item 112)

`prereq_missing` (414 open rows / 5 117 hits at 2026-09-27 09:00 UTC) is the *successor* side of whatever blocks a
chain head. The head of a row is the quest its own `detail` names (`prerequisite quest N not rewarded (it is
none|incomplete|complete)`); a head may itself be a blocked successor, so the *root* is found by following both
the `prerequisite quest N` names and the `dependent previous quests ...` lists the structural refusals carry (the
Westfall super-chain only reaches its root through the latter: 26215 is refused for 26214+26213, which are refused
for 26209). The table is regenerated by `dev-tools/quest-ledger/item112-heads.tsv`'s own script (187 heads
post-closure, one row each: own rows/hits + reasons, blocked rows/hits, root, dead objective, provided item,
verdict), and the closure applied to the live ledger is
`dev-tools/quest-ledger/item112-closure.sql` (215 rows / 3 605 hits closed, 22 re-opened).

**Proving queries.** The three that decided every row:

```sql
-- 1. a head that can never be completed: its own MONSTER objective has no deliverer anywhere
SELECT qo.ID, qo.ObjectID,
       (SELECT COUNT(*) FROM world.creature c WHERE c.id=qo.ObjectID)                                   AS spawns,
       (SELECT COUNT(*) FROM world.creature_template ct WHERE ct.KillCredit1=qo.ObjectID
              OR ct.KillCredit2=qo.ObjectID)                                                            AS killcredit,
       (SELECT COUNT(*) FROM world.smart_scripts ss WHERE ss.action_type IN (12,33)
              AND ss.action_param1=qo.ObjectID)                                                         AS scripted,
       (SELECT COUNT(*) FROM world.event_scripts es WHERE es.command IN (8,10)
              AND es.datalong=qo.ObjectID)                                                              AS event_script,
       (SELECT COUNT(*) FROM world.creature_summon_groups csg WHERE csg.entry=qo.ObjectID)              AS summon_group
FROM world.quest_objectives qo WHERE qo.QuestID = <head> AND qo.Type = 0;
-- all-zero => the objective can only be delivered by a scripted interaction, which for this data does not exist

-- 2. a head whose giver never spawned (the slice-prereq class), fixed live on 2026-09-26
SELECT cqs.id, (SELECT COUNT(*) FROM world.creature c WHERE c.id = cqs.id)
FROM world.creature_queststarter cqs WHERE cqs.quest = <head>;
-- 43884/43885/43886/42736/43861 (quests 26749/26729/26742/26745/26723) were 0 until
-- local_sql_fixes/world/2026_09_26_07_world_northern_stranglethorn_quest_givers.sql, applied 2026-09-26 21:31:32

-- 3. the retry channel's own clock: `world.updates.timestamp` vs the rows' `last_seen`
SELECT name, timestamp FROM world.updates WHERE name IN ('2026_09_26_02_world_quest_26209.sql');
SELECT MAX(last_seen) FROM characters.bot_problematic_quests
 WHERE fixed=0 AND reason='prereq_missing' AND quest_id BETWEEN 26200 AND 26800;   -- 2026-09-26 17:59:54
```

**The two big closures.** (a) The **Westfall super-chain** (161 rows / 2 882 hits, root 26209) is *fixed*: the
quest's four spawn-less objectives (42414-42417, the "Clue #N obtained" placeholders) are credited by the
gossip-select SmartAI rows `2026_09_26_02_world_quest_26209.sql` installed at 19:33:29, and the chain's newest row
predates it by an hour and a half. (b) The **proven-dead heads** — 26773 (creature 42840 "Captured Lashtail
Hatchling"), 26775 (42881-42884), 26297 (42680), 26713 (486/334), 26646 (43574), 26760 (43969), 26727 (43862),
26739 (42742), 26809-26813, 26364, 26633, 26085, 26208, 28504, 65436, 66577, 66589 — where query 1 returns all
zeros: their *cascade* rows are closed with the proof in `detail` and `decision='data_gap'` while the head's own
give-up row stays open, because that row is both the work item and what `RestoreGivenUpQuests` checks
(`HasOpenQuestProblem(head, reason)`) — closing a *successor* changes no behaviour, closing a *head* does.

**The negative control, and why 22 rows were re-opened.** Item 108's own-item path
(`BotQuestMgr::TryUseQuestItemOnObjective`) is the remaining route for any head the quest hands its own tool to,
so a head whose `quest_template.StartItem` is set was **not** written off: 26646 (60384), 26085 (56809), 26364
(58253), 26809-26813 (58963/60374) kept their rows (22 rows / 111 hits re-opened with
`CLASSIFIED (item 112): NOT written off - head N provides its own quest item I`). 26674 (59363) is the canonical
case and was never closed. The five `26773`/`26774`/`26775`/`26776` and `26814` rows that *were* closed are heads
with `StartItem = 0`.

**The `|invehicle` half is ours: a new ledger key, `objective_step_unactionable` (patch `slice/prereqheads`).**
26773's Zygor block is `accept See Raptor##26773` / **`Begin the Mind Vision |invehicle`** / `Complete the Mind
Vision |q 26773/1` / `turnin See Raptor##26773`, and the compiler maps `Begin the Mind Vision` to an `objective`
step of its own **with no `|q`** (`tools/guide-compiler/compile_guides.py:402-408`), so the step the bot lands on
carries quest 26773's objective index and *nothing it can do*: no coordinate, no NPC, no gameobject, no item.
`DoHint`'s tail advanced past it, the turn-in found the objectives pending, and `RewindToQuestObjectives` burned
`REWINDS_BEFORE_GIVING_UP` (3) turn-in budgets — nine minutes at the default `Bot.Questing.TurnInTimeout = 180` —
before recording an **objective** failure for a step that was never attempted. `BotQuestMgr::QuestHasActionableStep`
now asks whether the quest's own steps offer anything executable at all (a kill/mob/collect/use/cast/click step, a
hint step with a coordinate / NPC / gameobject / item, or a gameobject `click` inside the quest's own block that
the compiler could not bind to it); when they do not *and* the remaining objective is undeliverable
(`DescribeUndeliverableObjectives`), `DoHint` records `objective_step_unactionable` and gives the quest up at the
step, and `RewindToQuestObjectives` refuses to rewind into such a quest at all. No existing key changed meaning:
`objective_no_credit` still means "the objective credited nothing", `objective_unreachable` "the walk never
arrived", and the new one says the step was never executable. The honest durable fix for the *cause* is for the
compiler to carry the `|invehicle` marker onto the quest's own objective step (a new `bot_guide_step` column), which
needs a route re-import; this patch makes the ledger tell the truth without that migration.

**A/B on `slice/prereqheads`** (own reflinked DB, one bot seeded onto the chain: cursor at the block's objective
step, quest 26773 INCOMPLETE, `giveups` cleared; `Bot.Questing.TurnInTimeout = 20` so the before-arm's three
rewinds fit the observation window; same DB, same fixture, only the binary differs — md5 of the two artifacts in
`stacks/prereqheads/deploy/`):

```
# before (image binary 880d1ba7317f, bots branch) - the row is written at the TURN-IN (step 230)
Bot 'Trailbot' retrying quest 26773 objectives (step 228, objective, attempt 2)
Bot 'Trailbot' step 228/310 (objective) quest 26773 npc 0: no coordinate
Bot 'Trailbot' step 228 (objective) quest 26773: objective step without a coordinate, no usable quest item and no matching NPC
Bot 'Trailbot' step 230 (turnin) quest 26773: objectives still pending (objective total 0)
Bot 'Trailbot' giving up on quest 26773 after 3 rewind(s) with no objective progress (objective total 0): the ledger row is 'objective_no_credit'; moving past its steps
#   ledger: 26773 objective_no_credit race 1 class 1, step_index 230, first_seen 2026-09-27 11:01:06

# after (slice/prereqheads 64de2730e0f2+) - the row is written at the STEP (228), no rewind
Bot 'Trailbot' step 228/310 (objective) quest 26773 npc 0: no coordinate
Bot 'Trailbot' step 228 (objective) quest 26773: objective step without a coordinate, no usable quest item and no matching NPC
Quest defect (quest 26773, reason objective_step_unactionable, kind quest, race 1, class 1, guide '...Northern Stranglethorn (10-70)' step 228): the step this quest's objective lands on is an objective with no coordinate, no NPC, no gameobject and no item, so the controller never runs it (the guide's own line for it is an interaction the compiled route does not carry - Zygor's `|invehicle` vehicle/scene step is the shape); objective 265426 (creature 42840) has no spawn anywhere and no creature_template names 42840 in KillCredit1/KillCredit2, so nothing can credit it
Bot 'Trailbot' giving up on quest 26773 without rewinding: every step of it the controller could run is spent (objective total 0): the ledger row is 'objective_step_unactionable'; moving past its steps
#   ledger: 26773 objective_step_unactionable race 1 class 1, step_index 228, first_seen 2026-09-27 10:54:59
```

**Ledger before/after** (`SELECT reason, COUNT(*), SUM(occurrences) ... WHERE fixed=0`): open rows 617 -> 402;
`prereq_missing` 414 / 5 117 -> **207 / 1 645**; `quest_declined` 27 / 135 -> 22 / 72; closed rows 230 -> 445.
Nothing was deleted: every one of the 215 closed rows keeps its history and gained a
`CLASSIFIED (item 112): ...` tail naming the head and the proving query's result, plus a decision
(`data_gap`). **Left open on purpose:** 77 of the 187 heads still carry their own unresolved defect — 21
unclassified (no own row and no dead objective: they are blocked by a *successor* that has one),
`step_kills_bot` 12+, `not_takeable` 5, `no_starter` 4, and every head whose `StartItem` is set. The blunt gap
list is the `verdict` column of the head table.

### The ready popup's *pre-accept* role line is the client's, and cannot be driven from the server (2026-09-27)

The Dungeon Finder's **"Dungeon is ready"** popup draws its `Your Role` line from the client's own proposal data, and
before the group exists that data holds **no role at all** — `GetLFGProposal()`'s role comes back `"NONE"` (measured live
via `/run`), the member list is a stub (names `nil`), and the client's Lua turns `"NONE"` into `"DAMAGER"`
(`LFGDungeonReadyPopup_Update`). Once the proposal is accepted and the group exists the same client is **correct**:
`UnitGroupRolesAssigned("player")` reads `HEALER`/`TANK`/`DAMAGER` for the whole party.

**Do not chase it.** Every field that could plausibly drive that line was varied live on a *fresh* popup (the popup is
drawn once per proposal and never redraws — walking a value while it is open proves nothing, which cost this session
several rounds) and **none** changed it:

| field (all varied, fresh popup each) | result |
|---|---|
| the proposal's per-member role byte — the raw mask, then every id from the four candidate spaces (a 0..9 walk), and a `uint32`+bits / `uint8`+bytes / `uint32`+bytes record layout | still "Damage" |
| the proposal's **promised-shortage-role** byte (`4`) | still "Damage" |
| the three tail flags written *before* that byte (the one-byte-shift hypothesis) | still "Damage" |
| `SMSG_LFG_UPDATE_STATUS.RequestedRoles` as a *single* role bit (`4`) | still "Damage" |
| `SMSG_LFG_ROLE_CHOSEN` and `SMSG_LFG_ROLE_CHECK_UPDATE` (the packets a *party* join gets and a solo queue does not) | the client decodes them (it prints *"Amelia has chosen: Healer"*) but the popup stays "Damage" |
| the proposal's `Slot` — the concrete dungeon instead of the queued random category | the popup names the concrete instance correctly, role still "Damage" |

Our `LFGPackets.h` is **byte-identical to upstream TrinityCore master**, so the packet is not something this project
broke. The line is cosmetic (`Enter World`/the dungeon itself are unaffected), and the honest record is: this client's
pre-accept popup role needs something TC does not send. **Do not re-open the four id spaces** — `LFG_ID_TO_ROLES`
(`{DAMAGER, TANK, HEALER}`, a 1-based Lua array), the 1-based damage-first ids, `LFGRole`
(`{Tank = 0, Healer = 1, Damage = 2}`, the modern `Enum.LFGRole` behind `LFG_STRING_FROM_ENUM`) and the client's LFD
role *button* ids were all sent live and all read back "Damage"; so did `promised` and `requested`.

**The two defects the same session did find** (both live-verified, neither in the packet):

* **a forgotten fill bot wedges the queue.** `ReleaseResolvedFills` erases a bot from its fill the moment it is in a
  group or a dungeon ("the group is the point"), and when that group later dissolves while the finder hands the bot its
  queue entry back (a failed/declined proposal re-adds every member), nothing tracks it any more. Four such bots sat
  queued for **dungeon 1** while the waiting player queued a Dragonflight dungeon: their entries could match nothing,
  the fill counted them as covering the wait's roles (`still missing: 0` / `would queue now: none`), and the wait could
  never form. The queue store is in memory, so **`docker compose restart worldserver` clears it**; a proper fix (leave a
  bot whose queue entry intersects no live wait) is fixed in patch 0172: `BotLfgMgr::ReleaseUnheldQueueEntries` leaves a
  queued bot whose entry intersects no live wait (exempt: a fill's own stand-in, and the configured
  `Bot.Dungeon.DungeonId` party), restoring a timeline a fill moved first.
* **a levelling human cannot be filled by a high-level pool** at the fill's own gate: with `Bot.Dungeon.MaxLevelDelta = 3`
  a level-17 character is refused by every bot ("it is level 26 and the waiting player is level 17, more than the 3 levels
  above them the fill allows"), and `.bots dungeon plan <name>` prints exactly that per candidate. The live stack now
  runs `60` so the whole pool is eligible.

### LFG teleport diagnostics: `Result: 6` is a *skipped* teleport, not a failure

`LFGMgr::TeleportPlayer` takes its `else` branch (`error = LFG_TELEPORT_RESULT_NO_RETURN_LOCATION` = 6, plus
`SMSG_LFG_TELEPORT_DENIED reason: 6`) whenever the member is **already on the dungeon's map**, and it still logs
`is being teleported in to map N (x: .., y: .., z: ..) Result: 6` for the teleport it skipped. So a party that is
already inside reads `Result: 6` for every member; only a first teleport from another map reads `Result: 0`. Worth
knowing before reading a log tail as "the party failed to enter" - `DungeonData` hit exactly this while verifying
the Dragon Isles entrances (both cases are kept in `stacks/slice-dungeondata-logs-*/`).

### `reward_rejected` triaged: five stale-source rows (pre-0079) and one storage row (this patch)

`slice-precheck` re-read the six live `characters.bot_problematic_quests` rows for
`reason='reward_rejected'` and reproduced each mechanism end to end. Times below are **UTC** (what the
ledger's `NOW()` writes); PDT is UTC-7.

| row (`quest`, race, class) | hits / `last_seen` | `detail` mechanism | call site and gate | verdict |
|---|---|---|---|---|
| 26728 (1,1) | 5 / 19:10:31 | *the reward source 'Watcher Ladimore' … does not have quest 26728 involved* | `DoTurnIn`'s creature arm → `DescribeRewardRejection` gate 2 (`Object::hasInvolvedQuest`) | **ours** (a source that can never succeed was picked); the class patch **0079** fixed it - no row postdates the first live binary that could contain 0079 |
| 26780 (1,8) 1 / 18:14:15, (1,1) 3 / 18:02:02, (1,5) 1 / 16:39:09 | 3 rows | same, source *'Ghaliri'* | same | same |
| 35 (1,1) | 2 / 16:41:20 | same, source *'Deputy Rainer'* | same | same |
| 26356 (1,1) | 1 / 17:58:46 | *the reward cannot be handed out (no room in the bags, or a unique-copy/currency limit)* | the `Locked Chest` (gameobject 33) turn-in → `SendQuestReward` → gate 4b `CanRewardQuest(quest, LootItemType::Item, choice)`, i.e. the **storage** gate - the source and the interaction were fine | **ours**, state-dependent: the backpack was genuinely full and the reward path had no way to make room (this patch) |

**No data gap, so nothing staged in `world-staging/`.** All three reward items exist in the item store
(`2842` Silver Bar, `3342` Captain Sanders' Shirt, `3343` Captain Sanders' Booty Bag - the last with
`MaxCount` 1), every ender the rows name exists in `creature_questender`/`gameobject_questender`, and
`quest_template` needs no change. Neither `264`'s absence nor a wrong relation is involved: the *source
the controller picked* was the problem, not the world data.

**Why they were still appearing after 0079 shipped.** 0079's commit is 12:05:25 PDT, but a *binary* with it
reached the live stack only with the image built 12:32:40 PDT (`trinitycore/trinitycore:acfe74d71261`;
`git merge-base --is-ancestor 6dc635a311 acfe74d712` = yes, and *no* for the previous image
`4dacbc59c8a3`, built 12:02:48). `dev-loop.sh` deploys artifacts without building an image, and the last
artifact deploy is `build/deploy/worldserver`, built 10:44:23 PDT. Every live row is at or before
12:10:31 PDT = **19:10:31 UTC**, twenty-two minutes before that image existed, and no `reward_rejected`
row has been written since. The rows do not clear themselves: they need `fixed`/`Decision` (see the
handover note below).

**How a stale source reaches a turn-in step** (what 0074's note guessed as "the requeue jumps past the
`talk <real ender>` step"): the compiled route ends a zone with that zone's last side quests, and
`BotQuestMgr::RewindToUnfinishedQuest` runs when `state.Step >= Steps.size()`. It scans the route from index
0 and moves the cursor to the first quest still open - for a COMPLETE quest, its `TurnIn` step - **skipping
every leg in between, including the `talk` leg that names the quest's real ender**. `state.LastInteractNpcId`
therefore still holds whatever NPC the route last talked to; for these three quests that is exactly the
source the live rows name, and the ledger's own "guide point … is *N* yd away" is the distance from that
NPC to the turn-in point:

* 26728 (Duskwood; turn-in at index 4, Commander Althea Ebonlocke `264`): `talk Watcher Ladimore` (`576`)
  at index 223, the route's last talk - 20 yd from Althea;
* 35 (Elwynn; index 91, Guard Thomas `261`): `talk Deputy Rainer` (`963`) at indices 143/153 - 1723 yd
  (Deputy Rainer's spawn is at (-9662, 694), Guard Thomas's at (-9610, -1033));
* 26780 (Northern Stranglethorn; index 614, Kinnel `44043`): `talk Ghaliri` (`44021`) at indices
  610/1231/1461 - 8 yd.

All three are non-enders (`creature_questender`: 26728→264, 35→261, 26780→44043), so pre-0079 the packet
went to a source the core must refuse (`Object::hasInvolvedQuest`) and the quest stayed COMPLETE on every
character whose route reached that state.

**Verified in `slice-precheck`** (own worktree/DB/containers; a bot parked by hand and its cursor written by
hand, no quest state a bot did not earn):

*A - the stale source (`26728`, a human warrior with the quest COMPLETE, cursor parked on the Duskwood
route's last talk).* Throwaway build with `DoTurnIn`'s resolution reverted to its pre-0079 form:

```
Bot 'Dyrius' step 223 (talk) quest 0: recorded interaction NPC 576 for the next objective step
Bot 'Dyrius' requeueing unfinished quest 26728 at step 4 (turnin), rewind 1
Bot 'Dyrius' step 4/227 (turnin) quest 26728 npc 0: guide point (-10560, -1151) is 16 yd away
Bot 'Dyrius' step 4 (turnin) quest 26728: reward refused (the reward source 'Watcher Ladimore' (Creature-0-1-0-0-576-0000001451) does not have quest 26728 involved (no creature_questender / gameobject_questender row for it))
```

and the ledger row that write produced, against the live row:

```
slice: the reward source 'Watcher Ladimore' (Creature-0-1-0-0-576-0000001451) does not have quest 26728 involved (no creature_questender / gameobject_questender row for it); guide point (-10560, -1151) is 16 yd away
live : the reward source 'Watcher Ladimore' (Creature-0-1-0-0-576-000000002A) does not have quest 26728 involved (no creature_questender / gameobject_questender row for it); guide point (-10560, -1151) is 20 yd away
```

Same bot, same park, HEAD build (0079 + this patch):

```
Bot 'Dyrius' step 4/227 (turnin) quest 26728 npc 0: guide point (-10560, -1151) is 16 yd away
Bot 'Dyrius' turned in quest 26728 (quest level 14, bot level 14, 250 xp)
```

The ender the controller then uses is the quest's own (`ender 264 not in range …` → walks there → turns it
in); the stale `576` is ignored, and no new row is written.

*B - the storage gate (`26356`, backpack 16/16).* HEAD build without this patch:

```
Bot 'Trailbot' step 214 (turnin) quest 26356 npc 0: guide point (-9794, 2106) is 0 yd away
Bot 'Trailbot' step 214 (turnin) quest 26356: reward refused (the reward cannot be handed out (no room in the bags, or a unique-copy/currency limit))
```

which is the live row's text again. With this patch, and three of the backpack's unsellable quest pages
swapped for three vendor-trash vests:

```
Bot 'Trailbot' sold 3 surplus item(s) for 6 copper
Bot 'Trailbot' sold 3 surplus item(s) to make room for quest 26356's reward and asks again
Bot 'Trailbot' turned in quest 26356 at gameobject 'Locked Chest' (entry 33, quest level 22, bot level 22, 3050 xp)
```

and when the backpack is full of things `SellSurplus` may not sell (13 class-QUEST pages; the sweep skips
`ITEM_CLASS_QUEST`, and so does the reward path), the same build names the gate instead of the four-way
guess:

```
the reward cannot be handed out: no free inventory slot for reward item 2842 x1 (the core's CanStoreNewItem returned 51); guide point (-9794, 2106) is 0 yd away
```

`51` is `EQUIP_ERR_INV_FULL`. In this build `Player::GetInventorySlotCount()` is 16, so the bot's effective
backpack is slots 35..50 - injecting items past 50 gets them mailed back (`Player::_LoadInventory: … can't be
loaded into inventory … reason 9`), which is what "the bag is full" means here.

A third instance fell out of the same test once the first reward had been taken: Trailbot then legitimately
holds `3343` (`MaxCount` 1), so the *same* step refuses for a different reason - and the new detail says
which one, with **no** selling attempted (this is the class a vendor sale cannot fix):

```
Bot 'Trailbot' step 214 (turnin) quest 26356: reward refused (the reward cannot be handed out: the bot already carries as many as it may for reward item 3343 x1 (the core's CanStoreNewItem returned 17))
```

`17` is `EQUIP_ERR_ITEM_MAX_COUNT`. That also rules the unique copy out as the *live* row's cause: no live
character carries any of the quest's reward items (`character_inventory` has only its start item `1362`, on
two characters) and `character_queststatus_rewarded` has no 26356 row for anyone, so the live refusal was the
full backpack. The same final-artifact run re-verified *A* as well (`Bot 'Dyrius' turned in quest 26728 …`
again, from the ender, after the patch's rebuild).

**The patch (this slice's, `BotQuestMgr.cpp` only).** Two additions on the reward path:
`FindRewardStorageFailure`/`DescribeRewardStorageFailure` replay `CanRewardQuest`'s own item list (the chosen
choice item, then the quest's fixed reward items) with the core's `CanStoreNewItem` and put the item id and
the core's own result in the ledger detail; and `SendQuestReward`, when the reward was refused and the
storage gate is what refused it *for want of room* (`EQUIP_ERR_INV_FULL` or a limit category), calls
`BotLootMgr::SellSurplus` once and asks again. Selling is deliberately not attempted for the two refusals a
vendor sale cannot fix (a unique copy the bot already carries, an item the item store does not have) - those
stay in the ledger, now named. This is the same rule the loot path already had (`BotLootMgr`'s reason names)
and the same shape as patch 0082's "the refusal says why".

**Not fixed here, handed over.**

* `gameobject_questender` gives quest 26356 **two** enders: 33 ("Locked Chest", spawned at (-9794.49,
  2107.64)) and **307340** (same name, no `gameobject` row anywhere in this world DB).
  `BotGuideMgr::GetQuestEnderGameObject` returns whichever row the loader put first - 33 in both the live run
  and the slice (the bot's own diagnostic names it) - but a spawn-less ender being *eligible at all* is the
  same defect class 0079 closed on the creature side ("a source that cannot succeed must not be picked").
  It produces no `reward_rejected` row (the bot walks to the guide point forever), so it is out of this
  row-by-row triage; the fix is a spawn-aware preference or a per-ender retry in the turn-in path.
* The accept-path dishonesty around the same quest: the live `(26356, no_starter, race 1, class 8)` row's
  detail says *"only a gameobject_queststarter row (gameobject entry 34, type 2); guide point (-9797, 1594)
  is 3 yd away"* - but GO 34 "Old Jug" is spawned there and *is* a valid QUESTGIVER source. `DoAccept`'s
  gameobject branch records `no_starter` without naming which core gate refused the accept, while the
  creature branch has `ExplainAcceptFailure` for exactly that. Reported to the accept-path owner
  (roadmap item 56's family); not taken here.

**Live-ledger handover** (the batch owner owns the live DB; no file is staged, the ledger is in
`characters`):

```sql
-- 0079 removed the wrong-source mechanism (verified in slice-precheck: the same park turns in at the
-- quest's own ender); the six rows do not clear themselves.
UPDATE bot_problematic_quests SET fixed = 1
 WHERE reason = 'reward_rejected' AND quest_id <> 26356;
-- this patch: the storage refusal now makes room and asks again, and names the item + result when it cannot.
UPDATE bot_problematic_quests SET fixed = 1, `Decision` = 'bot_gap'
 WHERE reason = 'reward_rejected' AND quest_id = 26356;
```

The characters still parked on those quests (live, 2026-09-26 21:0x UTC: 26728 COMPLETE on 11, rewarded on 7;
35 COMPLETE on 4, rewarded on 11; 26356 COMPLETE on 2, rewarded on 0) resolve themselves as their route
reaches its end and `RewindToUnfinishedQuest` requeues them onto the turn-in step - which is exactly the
path the slice used to verify the fix. Nothing is needed in the world DB or in the roster.

### The dungeon filler: a waiting real player's queue gets bots (`slice/slice-groupfill`, 2026-09-26, roadmap item 49)

Patch 0080 shipped the *bot* half of the Dungeon Finder layer: `BotLfgMgr` queues an all-bot party with nobody
waiting and answers its own proposal. Nothing looked at a **real player's** queue, which is the half item 49's
direction actually asks for ("bots queue for dungeons when a real player queues through LFG: the
party-filler model"). This slice is that half - `BotLfgMgr` plus two read-only `LFGMgr` accessors and a
`.bots dungeon` extension - and it is the last thing between the framework and `BotGoal::Dungeoning`.

**A random category resolves at join time, and the resolved id is now observable.** `LFGMgr::JoinLfg` expands
a random entry *at join* (`dungeons = GetDungeonsByRandom(rDungeonId)`, `LFGMgr.cpp:522`), filters the result
against the joiner's own lock map (`GetCompatibleDungeons`) and hands the **concrete** ids to the queue
(`queue.AddQueueData(guid, time, dungeons, rolesMap)`), while the player's own *selected* set keeps the
**category** (`SetSelectedDungeons(guid, {rDungeonId})` - which is why the join log prints `Dungeons (1): 258`
for `Random Classic Dungeon`). Until this slice that resolved set lived only inside the queue's private
`QueueDataStore`:

* `LFGQueue::FindQueueData(guid)` - the queue entry a player waits in, `nullptr` when there is none (a group
  join stores it under the group's guid and lists the members in the entry's role map, so the lookup falls
  back to a scan over those maps). Read-only: plain `find()`, never `operator[]`.
* `LFGMgr::GetQueuedDungeons(guid)` / `GetQueuedRoles(guid)` - that entry's dungeon set and roles map, each
  with a function-local static empty returned for a guid that is not queued.

The *final* dungeon is only picked when a group matches (`LFGQueue::CheckCompatibility`:
`proposal.dungeonId = SelectRandomContainerElement(proposalDungeons)`, where `proposalDungeons` is the
**intersection** of the members' sets), so an entry holding one dungeon forces that dungeon - which is the
route the fill takes.

**The era mask is read for a specific-id join too - the resolved-dungeon route does not sidestep it.** The
slice started from the theory that queueing the bots for the resolved *specific* dungeon avoids Chromie Time
(the mask also feeds `GetRandomAndSeasonalDungeons`, which only ever builds the client's *offers*). It does
not: `LFGMgr::GetLockedDungeons` (`LFGMgr.cpp:1866`) reads it for **every** join, the dungeon is then removed
from the join set by `GetCompatibleDungeons` and the join is refused with `LFG_JOIN_NO_SLOTS` (`0x22`, which
the `lfg.join` DEBUG line prints as the decimal `Result: 34`). Measured in this slice's stack, whose pool
carries the default `df` timeline (`Bot.ChromieTime.Expansion`, timeline 16 = mask `0x200`):

```
Player-1-00000018 joining with 1 members. Result: 34, Dungeons:            # dungeon 14 (Gnomeregan, classic)
Bot 'Kuthbert' was rejected by the dungeon finder for dungeon 14 (roles 0x03, state none -> none): one of the join gates refused it. Its party slot is freed and it is not retried for 60 s.
Player-1-0000000C joining with 1 members. Result: 34, Dungeons:            # dungeon 258 = Random Classic Dungeon
SMSG_LFG_JOIN_RESULT [Player: Nolen Player-1-0000000C, Account: 9] checkResult: 34 checkValue: 0
Bot 'Nolen' queued for dungeon 2356 as Tank (roles 0x03, state queued).    # 2356 = Neltharus, inside df: joins
```

The fill therefore **selects** era-compatible bots - `LFGMgr::GetLockedDungeons` is its gate, the finder's own
answer, which covers era, level band, gear and instance locks at once - and reports the lock status as its
reason when nobody qualifies. It deliberately does **not** rewrite a bot's timeline: a Classic wait needs the
pool era-matched to the human, which is item 68's answer in `ROADMAP.md`, and that item also records the two
traps found here (`Bot.ChromieTime.Expansion = off` alone does not clear a bot's saved timeline, and
`.bots chromietime <bot> off` is re-applied by the next policy sweep).

**The fill itself.** Once per 2 s (`BOT_LFG_HUMAN_SWEEP_INTERVAL_MS`) from the bots' own tick but *not* per
bot, `BotLfgMgr::UpdateHumanQueues` releases the fills whose wait is over and then walks
`sWorld->GetAllSessions()` taking every session that is **not** `IsBotSession()` whose player is in
`LFG_STATE_QUEUED` (the only state that needs a filler - a role check, a proposal or a dungeon has already been
grouped by the finder). Each wait is throttled to one attempt per 5 s (`BOT_LFG_HUMAN_RETRY_MS`), and
`BotLfgMgr::PlanFill` computes:

* **the target dungeon** - `Bot.Dungeon.DungeonId` when set (`0` means "follow the wait", and a configured id
  has to be one the wait resolved to or the two queue entries could never be matched), otherwise the resolved
  dungeon the most candidates can queue for (ties to the lowest id), sticky while a fill is running so a
  re-queue does not shuffle the seated bots;
* **the deficit** - `1 tank + 1 healer + 3 damage` (`LFG_TANKS_NEEDED`/`LFG_HEALERS_NEEDED`/`LFG_DPS_NEEDED`)
  minus what the wait already covers: the roles of everyone in its queue entry (a premade party joins as one
  entry, so its members count) plus the bots a previous sweep queued for that same dungeon. A member covers
  one slot, most specific role first, mirroring `LFGMgr::CheckGroupRoles`;
* **the bots** - online, alive, out of a battleground, no deserter/random-dungeon cooldown, **not in a group**
  (their join would queue the whole group), **not already in any LFG state** (nothing is ever re-queued), not
  in the refused backoff, and lock-clear for the target - with the slots assigned most-constrained-first (a
  mage takes a damage slot, a warrior the tank slot, a paladin the healer slot rather than the other way
  round). Every candidate skipped becomes a `passed:` line and a short fill names the missing roles, which is
  the only diagnostic there is: `LFGMgr::JoinLfg` refuses silently.

`FillPlayer`/`ApplyFill` then joins each chosen bot **individually** with `role | PLAYER_ROLE_LEADER` - one
solo queue entry per bot, the way an LFG fill works - and re-reads the LFG state after each join, the
silent-refusal check patch 0080 established. Each fill is remembered per waiting human (`_fills`), and
`ReleaseResolvedFills` keeps the queue clean: when the wait is no longer `LFG_STATE_QUEUED` (the group formed,
the human left, timed out or disconnected), every bot of that fill that is *still waiting on its own* is
`LeaveLfg`ed, while one that made it into the group is in the dungeon and is left alone. A wait that re-queues
for another dungeon releases the bots of the old target too. The proposal and role-check paths are untouched:
the fill's bots sit in the same `_assignment` map, so patch 0080's deferred, staggered answering already
covers them.

**Two `LFGMgr` getters were fixed the way patch 0080 fixed `GetState`.** `GetRoles` and `GetSelectedDungeons`
still used `PlayersStore[guid]`, so a fleet-wide poll (every bot, most of them not queued - exactly what
`.bots dungeon status` and the fill's own bookkeeping do) inserted a junk `LfgPlayerData` per guid. Both are
`find()`-safe now (`PLAYER_ROLE_NONE` and a static empty set); the caller analysis is what makes that safe -
no caller depends on the insert, and `0`/empty are what the default-constructed entry answered anyway.

**`.bots dungeon [status | plan <name> | fill <name>]`** is the observability. `status` keeps the bot table and
adds the human side: per waiting real player its state, roles and selected entry, the resolved dungeon set,
the fill target and the rule that chose it, what is still missing, the bots already queued for it, the bots it
would queue now, one `why:` line and one `passed:` line per candidate skipped. `plan <name>` prints that
computation for one named player and changes nothing; `fill <name>` does it and queues. Both accept a **bot**
name on purpose: a port-less stack holds no client session, so a bot queued through the self-queue half is the
only stand-in a synthetic case can use (the command says "a synthetic stand-in for a waiting real player" when
it is one).

**Verified in this slice's own stack** (`./stack.sh new slice-groupfill --bots 6`, its own reflinked DB, no
client anywhere; `Bot.AutoLogin.Min = 0` plus six explicit `.bots login`s pin the pool, `Logger.lfg = 2`,
`Logger.bots = 2` -> `Appender.Server` = `logs/worldserver/Server.log`):

* **The self-queue half still works, on the very dungeon `LfgVerify` used** (run A: `Enabled = 1`,
  `QueueWithoutPlayer = 1`, `DungeonId = 2356`, `PartySize = 5`, pool in its default `df` timeline, no waiting
  human): five bots queued individually - one tank, one healer, three damage - the finder matched them, all
  five accepted the proposal and all five teleported in.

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

* **The fill's plan and join path, end to end** (run C: `DungeonId = 2356`, `PartySize = 1`, so exactly one bot
  - Trailbot, a warrior - waits in the queue as the stand-in for a real player; `.bots dungeon plan` then
  `.bots dungeon fill` on it):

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

  The `still missing` line is the composition math this item asked for (a wait that already covers the tank
  slot needs `1 healer + 3 damage`; a healer wait needs `1 tank + 3 damage`), the `MATCH`/proposal/teleport
  lines are the join path, and the last line is the cleanup - the four bots that went into the group are left
  alone, and only a fill bot still waiting on its own reads the inner `left the dungeon N queue` line. (The
  final source spells that line `(now {state}, was {old state})`; the LFG's own old state after a second
  `SetState(DUNGEON)` is `dungeon`, which is why the run above reads `dungeon -> dungeon`.)

* **The era gate, same pool, same binary** (run B: `DungeonId = 14`, classic): the block quoted above - 22
  refusals, `Result: 34`, not one bot queued, while run A queued 2356 without complaint.
* **Not exercised here:** the *detection* half. A slice stack publishes no ports, so it cannot hold a non-bot
  session at all - the session filter (`IsBotSession`), the per-human retry gate and the sweep's own apply
  step are covered by reading, with `.bots dungeon plan/fill <name>` (the same `PlanFill`/`FillPlayer` the
  sweep calls) standing in for them; and the LFG *match with a real human* was not run either (the queued
  player was a bot). An era-matched **Classic** fill was planned as a further run and not executed; the era
  *gate* that motivates it is measured above.
* **The user's live test is what settles the rest:** `Amelia` re-queues as a healer and four bots appear as a
  tank and three damage. Two prerequisites come out of the era finding: the live config needs
  `Bot.Dungeon.Enabled = 1` with `Bot.Dungeon.DungeonId = 0` (it is `0`/off today), and the wait must be in an
  era the pool can join - a `df`-pool bot cannot queue a Classic dungeon, so either the pool is era-matched
  (`Bot.ChromieTime.Expansion = off` *and* the bots' saved `chromieTimeExpansionId` cleared) or the character
  queues the `df`-band `Random Dungeon (Dragonflight)`, which an untimelined low-level character can also
  queue.

**Two operational notes this slice produced** (each cost a re-run):

* **`Server.log` is truncated on every worldserver start *and* on every `.reload config`**
  (`Appender.Server=2,2,0,/logs/Server.log,w`): copy or quote the log before either, or the evidence is gone
  (the console appender keeps nothing above info and `DBErrors.log` is the only appender that rotates).
* **A leftover LFG group survives a bot logout and a worldserver restart**: logout calls
  `LeaveLfg(guid, disconnected = true)`, which deliberately leaves a `dungeon` state alone, and the group is
  restored from `characters.groups`/`lfg_data` on login. To reset a slice: with the bots offline delete the
  `group_member`/`groups`/`lfg_data` rows, restart, log them back in. (`.group disband` is `Console::No` and
  `.lfg clean` only clears the queue store.)

### A Chromie Time selection is two spell casts, and only one animates (patch 0090, 2026-09-26)

Entering a campaign looked like it worked (the gossip window closed, the timeline changed) but played
nothing. The client data splits one selection into two spells and only the second has a visual:

| role | Dragonflight | Cataclysm | `SpellXSpellVisual` |
|---|---|---|---|
| server state (`SPELL_EFFECT_SET_CHROMIE_TIME`, misc = the record id) | 1153218 | 832117 | **none** |
| client visual (the `UIChromieTimeExpansionInfo` record's own `SpellID`) | 452212 | 325537 | **one** |

`Player::CastChromieTimeSpell` casts both (patch 0090; the state half alone was 0087 - which is exactly
why the window closed silently). The nine era pairs and the nine misc-0 "leave" spells are indexed once
from `sSpellEffectStore` (18 rows in 12.1.0.69875 -> 10 distinct misc values, so the live log says
`10 timeline selection spell(s) indexed from the client data`). Reading this data needed
`dev-tools/wowdb2` (`SpellEffect Effect=277`, `SpellXSpellVisual`); its localized-string decode is off
for `SpellName` too (see ROADMAP item 70), while the numeric columns it answered with are correct.

The era's **intro quest** is handed over on the same path (patch 0089,
`Player::OfferChromieTimeIntroQuest`): per record id, the Alliance/Horde pair (5: 60891/60887 cata,
6: 60959/60961 tbc, 7: 60962/60963 wotlk, 8: 60125/60126 mop, 9: 60969/60968 wod, 10: 60971/60970 legion,
14: 60545/61874 sl, 15: 53370/53372 bfa, 16: 65436/65435 df - **every id verified in this world DB
against its faction mask**), plus `KilledMonsterCredit(167032)` for quest 85026 "Where Legends are Made".
The quest is handed over rather than offered by a starter relation (retail's Chromie tells you where to
go); the world data (`local_sql_fixes/world/2026_09_26_08_world_chromie_intro_quests.sql`) adds the 18
`creature_queststarter` rows and gives 58195 the questgiver flag, so both Chromies are the ordinary
givers too. Verified live: `Chromie Time: offering the era's intro quest 60891 'Cataclysm: Onward to
Adventure in the Eastern Kingdoms' (player Nolen)` -> `Nolen | 17 | quest 60891 | status 3`.

### The bots fill a waiting real player's LFG queue (patch 0091, 2026-09-26)

`BotDungeonMgr` sweeps every 2 s for an online **non-bot** session in `LFG_STATE_QUEUED`, resolves the
dungeon it waits on, composes 1 tank + 1 healer + 3 damage minus what the waiting group already covers,
queues level/era-compatible bots individually with `PLAYER_ROLE_LEADER`, lets the untouched patch-0080
handshake accept the proposal, and releases the fill when the wait resolves. `.bots dungeon status`
reports the human side (state, roles, selected dungeon, still-missing roles, the bots it chose, or why it
chose none). The slice's own run C proved the join path end to end on a synthetic stand-in -
`still missing: 0 tank, 1 healer, 3 damage` -> `would queue now: Hadrian as Healer, Everard as Dps,
Furybot as Dps, Levelbot as Dps` -> group formed -> `being teleported in to map 2519 (x: 70.6448,
y: -779.064, z: 72.6027)`, i.e. the entrance landing the Dragon Isles data provides. Its human detection
(`session->IsBotSession()`) is code-verified only - a port-less slice stack holds no real client session,
so the first real exercise is a live client test.

### The way back out of Chromie Time, and the breadcrumbs of the eras you left (patches 0093/0095, 2026-09-26)

Two client-test findings, both fixed at the top of `Player::CastChromieTimeSpell`, i.e. for *every* explicit
timeline change (the CMSG handler, `.chromietime`, `.bots chromietime`, the "return to the present" gossip).

**The deselect animates too.** No `UIChromieTimeExpansionInfo` record exists for the present and every misc-0
selection spell has **no** `SpellXSpellVisual` row (verified in the client data), so the way back needed its own
animation: spell **335595 "Selected the Present"**, which does carry one. It is a pure visual - the state is
cleared by the misc-0 selection spell - so it is cast only so the client has something to play. The user's own
session confirms it (`casting the 'return to the present' visual spell 335595 (player Amelia)`).

**Only the chosen era's breadcrumb survives.** `RemoveStaleChromieIntroQuests` takes the others out of the log:
an era's *incomplete* intro quest goes when another era is entered (and all of them go on the way back, which is
what "return to the present" means), and a *retired* one (`Player::AddQuest` fails a breadcrumb whose target the
character's level cannot reach - the row stays in the log and still blocks `SatisfyQuestDependentBreadcrumbQuests`
for its own target) goes whichever era is chosen. A rewarded or completed one stays. This is also what makes the
re-offer work: `Player::OfferChromieTimeIntroQuest` only hands a quest over while `GetQuestStatus` is `NONE`.
Observed on the user's session: `off` produced `removing the incomplete 16 intro quest 65436 from the log`, and
re-selecting Dragonflight produced `offering the era's intro quest 65436 'The Dragon Isles Await'` again.

Battle for Azeroth is a level gate, not a gap: the offer is silently refused for a level-16 character
(`CanTakeQuest` against a Battle-for-Azeroth intro), and per the wowhead guide that intro is picked up from the
Hero's Call board anyway. Zero `53370`/`53372` offers appear in the log for that character.

### A prerequisite may not narrow a quest's own declared availability (patches 0092/0094, 2026-09-26)

Retail's 583 "Welcome to the Jungle" is gated on 26340 "The Hunt", which is Horde-only, and **both** factions
take it: the other faction has no breadcrumb into it, and the *quest's own* `AllowableRaces` - what the client
shows - decides. This core had no such rule, so a positive `PrevQuestID` demanded a rewarded quest the character
could never be offered and everything behind such a prerequisite was unreachable. It took **two** gates, and the
bot's own accept diagnostic named both in one line: `prerequisite quest 26340 not rewarded (it is none); dependent
previous quests 26340 (none): the core wants at least one of them rewarded`. `Player::SatisfyQuestPreviousQuest`
and `Player::SatisfyQuestDependentPreviousQuests` now treat such a prerequisite as satisfied (race and class only
- a level band can be outgrown, a race cannot), and `BotQuestMgr::GetBlockingPrerequisite` mirrors the rule so the
controller is never stricter than the core. `BlockingPrerequisiteIsVariantForBot`, which *skipped* such a
successor - exactly the quests this fixes - is deleted with it.

Blast radius on this world DB, measured: 137 quests are Alliance-blocked by a Horde-only prerequisite and 134 the
other way, and every one of them declares itself open to both factions, so this gate was the only thing refusing
what the client already offers. A narrower discriminator does not exist in the data: 26340 has no
`quest_template_addon` row at all, so there is no breadcrumb-for flag to key on.

Verified live, same bot and quest, no injected quest state: `Bot 'Furybot' accepted quest 583 (quest level 22,
bot level 22)` then `turned in quest 583` - against 4 ledger rows / 73 occurrences of `prereq_missing` for 583
before it (A-side). When repeating it, note that a hand-written route cursor cannot aim at one step: the compiled
guide interleaves both factions' families and `SkipSatisfiedSteps` keeps an `accept` that may still be taken, so
setting the cursor early and letting the pre-filter walk is what reaches the step (it skipped to index 17 alone).

### Aura timer gates (2026-09-26, roadmap item 2's remaining half)

`bot_rotation_condition` now carries the aura **timer** window: `self_aura_remaining_max_ms` /
`target_aura_remaining_max_ms` (0 = no constraint, so every pre-existing row is unchanged). The column
refines the matching presence column (`self_aura` / `target_aura`) exactly like the stack columns do, so it
can only hold a step *closed*, never open one. The remaining time is the aura's own countdown
(`Aura::GetDuration()`, what the default DoT refresh gate reads too) - the manager keeps no clock. A
withholding gate logs why once per bot + spell per level, with the milliseconds
(`rotation spell 470057 withholds: aura 188389 on 'Bloodscalp Mystic' has 17609 ms left (wants <= 6000)`),
and the absent-aura case says that too, because a timer gate that never opens is otherwise
indistinguishable from an ability that never fires. The load line reports how many rows carry a window:
`... 549 step(s), 103 condition(s), 1 timer gate(s), 13 class default(s)`.

The first reviewed row is the ClassCodex pair *"Cast {470057} Voltaic Blaze when {188389} Flame Shock has 6
seconds or less remaining"*, shipped for **spec 263 (enhancement)** - the only spec whose compiled SBA list
contains 470057 - with `PRIORITY_OVERRIDES[263] = [470057, 470411]` and one companion row (470411, the Flame
Shock button, cast while 188389 is missing), because in this build casting Voltaic Blaze does not apply Flame
Shock and nothing else puts the DoT on a bot. Live A/B, one mob: the row withholds the instant the DoT lands
(`has 17609 ms left (wants <= 6000)`) and casts 13 s later in the last 6 s, while the pre-change binary on the
identical DB cast it **one second** after the DoT landed.

Three data facts the review found, all from this build rather than the prose:

* `470057`'s Flame Shock application is **dead**: the server prints `Spell `470057` Effect `Index: EFFECT_0,
  Effect: SPELL_EFFECT_2` of script `spell_sha_voltaic_blaze` did not match dbc effect data - handler bound to
  hook `OnEffectHitTarget` of SpellScript won't be executed`, because `spell_shaman.cpp`'s `spell_sha_voltaic_blaze` (the class at line 3233) registers `ApplyFlameShock` (line 3261) on EFFECT_0 + school damage while the client's effect 0 is a DUMMY. Its damage (1259101) hangs off
  the hero/talent-gated override aura 470058, so a talent-less bot's only gain from it is Maelstrom Weapon.
* Blizzard's **elemental** SBA list does not ship `470057` at all, although the codex's elemental single-target
  list is where the timer prose lives; carrying it there needs a `CLASSDEX_EXTRA_STEPS` entry (text in the
  slice's report, `ROADMAP.md` item 2).
* The Flame Shock button is **starved by the imbues**: 33757 Windfury Weapon and 318038 Flametongue Weapon
  apply no unit aura carrying their own id, so the default "skip while its own aura is up" gate never holds and
  the bot re-casts the imbue every GCD (measured: 78 casts of 318038 in a 235 s elemental window and 64 of 33757 in 209 s, i.e. ~20 and ~18 a minute - whenever the GCD allows). That is a *spec-wide* gap - it starves
  every step behind the imbues - and it is roadmap item 78.

### The rogue poison gate (patches 0177/0180, 2026-09-27, roadmap item 176)

A rogue's poisons are **self-auras whose id is the poison's own spell** in this client - nothing applies a
temporary weapon enchant (measured through a whole rogue rotation: `TEMP_ENCHANTMENT_SLOT` reads 0 on both
hands), so the weapon-imbue gate (patch 0106) can never hold a poison, and the poisons *replace each other
inside their class*: casting Instant `315584` drops Amplifying `381664`. With only "skip while the spell's own
aura is up", every later poison step found its own aura missing and rewrote the one before it - live, `Dallin`
alternated 36 × `381664` and 36 × `315584` in five minutes while the rest of the rotation cast once.

`BotRotationMgr::DefaultGatesPass` therefore recognises a poison from the client's own `SpellLabel`
(**869** lethal - 2818/2823/8679/8680/315584/323659/381664/383414/394328 - and **870** non-lethal -
3408/3409/5760/5761/381637/392388; the split `spell_rogue.cpp`'s `IsLethalPoison` hand-copies) and withholds a
poison step while an aura of **its own label** is up (`GetRoguePoisonLabel` / `GetCarriedRoguePoison`). The
first usable step of each class applies once and is kept; a poison that is gone (expired, dispelled) lets that
class apply again. The withhold logs once per (bot, spell, level):
`rotation spell 315584 withholds: poison 381664 is already up on it`.

**This build has no per-weapon poison state** - one aura, not one per hand - so the rule yields one lethal
and one non-lethal aura for the whole weapon set rather than retail's per-weapon pair; the label split is used
to *recognise* a poison, and it is what keeps the two classes from silencing each other.

**Verified in a slice (`poisonpac`, one level-10 assassination rogue in combat with Blackrock Worgs).** With
its poison auras deleted while parked and the bot logged back in, a 390 s combat window produced **exactly two**
poison casts - `rotation cast spell 381664 on 'Dallin'` (lethal, label 869) and
`rotation cast spell 381637 on 'Dallin'` (non-lethal, 870) - and no more; the two *same-class* steps were
withheld with the carried poison named (`rotation spell 315584 withholds: poison 381664 is already up on it`,
`rotation spell 3408 withholds: poison 381637 is already up on it`), while 18 non-poison rotation casts ran in
the same window. `character_aura` afterwards holds exactly one 869 aura and one 870 aura. The control - both
auras already carried at login - produced **zero** poison casts in 150 s of the same fight. That the
non-lethal cast happened at all is the discriminator against the patch-0177 "any poison" rule, which would
have withheld it because the lethal aura was already up.

On the live stack the same end state is visible directly: the rogue `Shank` (guid 33, assassination 259)
carries exactly `3408` (non-lethal, 870) and `381664` (lethal, 869) in `character_aura` and nothing else
poisonous.

### Testing a human-side path without a client (2026-09-26)

The `StaleFill` slice needed a *non-bot* session to exercise the group fill's human detection, and a slice stack
has no client. The trick, worth reusing: create a `WorldSession` with the public constructor that takes a
`shared_ptr<WorldSocket>` - a **connected loopback socket pair**, because a socket-less session that is not
flagged `IsBotSession()` is deleted by `World::UpdateSessions` on its first pass - do **not** call
`SetBotSession(true)`, register it with `sWorld->AddSession(GUID)` and drive
`WorldSession::HandleBotPlayerLogin(guid)` for an offline character. Such a session is not in
`BotMgr::_botSessions`, so no `BotAI` ticks it: it behaves like a client that opened a dialog and never
answered, which is exactly what the LFG fill's human side has to cope with. The character's level may need SQL
first (dungeon 2356's content tuning band starts at 15).

### A guide key's compiled rows can hold both factions' zone copies (2026-09-26)

`bot_guide_step` is keyed by `(source, guide)` and the compiler tags each row with its `faction`, but Zygor
registers a zone in the Alliance **and** the Horde levelling file and the two copies share one `step_order`
space. So `ORDER BY step_order, id` interleaves them into an order that is neither copy's (Northern
Stranglethorn: 617 rows where the zone has 310, and a successor's `accept` landing before its prerequisite's
`turnin`). Any loader of that table must filter by the bot's faction (`Both` always) and cache per
`(key, faction)` - `BotGuideMgr` does since patch 0103, and `_guideMaps` deliberately stays per key because
both copies are the same zone by construction.

### A spawn-less MONSTER objective credited by an object: quest 26736 (`slice/nocredit26736`, 2026-09-27, roadmap item 99)

The ledger's biggest `objective_no_credit` shape is a MONSTER objective the world cannot deliver by killing. Quest
**26736 "Spared from Madness"** (Northern Stranglethorn, Alliance) is the second case of it whose *mechanism* is now
implemented, after 26209's priced gossip.

**What the objective is.** `world.quest_objectives` holds three `QUEST_OBJECTIVE_MONSTER` (type 0) rows - 266964 ->
43921 Berrin Burnquill, 266965 -> 43920 Emerine Junis, 266966 -> 43919 Osborn Obnoticus - and `world.creature` has
**no spawn for any of the three entries** (`SELECT COUNT(*) FROM creature WHERE id IN (43919,43920,43921)` = 0), no
`creature_template` names them in `KillCredit1`/`KillCredit2`, no `smart_scripts` row summons them (the one row whose
`action_param1` is 43919 is `CAST_SPELL` of the *spell* 43919) and their templates carry `npcflag = 0` (they are not
clickable). No `gameobject_template` row mentions the three in any `Data0..Data34`, no `spell` row carries them in
`EffectMiscValue1..3`, and no spell is named "Kurzen"/"Rescue"/"Free Prisoner". So `Player::KilledMonsterCredit` -
credit by *entry*, the only thing a MONSTER objective reacts to - has nothing at all to deliver it.

**The interaction the guide names.** Zygor's own step for those three objectives is a *gameobject click*
(`ZygorGuidesViewer/Guides-Retail/Leveling/ZygorLevelingAllianceCATA.lua:3332`: `click Kurzen Cage##4154`, then the
three `Rescue ... |q 26736/N |goto Northern Stranglethorn/0 56.5,20.3` lines), and the wiki's notes say the same
("All three are found at [56.4, 20.2], upstairs in the house at Kurzen's Compound. Interact with the Kurzen Cage to
free them"). The object is in this data: `gameobject_template` **204828 "Kurzen Cage"** (type 0 = door), one spawn
(guid 200314) at `(-11571.2, -568.727, 33.6836)` map 0 - the compound's upstairs house, i.e. the guide's coordinate
(resolved to `(-11571, -572)` by the bot). Zygor's own id 4154 is stale (it is the creature template "Salt Flats
Scavenger" here); the object is found by its *place*, not by that id.

**Two gaps, both ours.**

* *Route:* the compiler drops the line. `tools/guide-compiler/compile_guides.py` maps `talk|speak|clicknpc` to the
  `talk` action and everything else to `objective` (`:301`), then drops an `objective` row that carries no
  quest/target/map (`:364`) - so `click Kurzen Cage##4154` (no `|q`, no `|goto` on its own line) disappears entirely
  and the three `Rescue ...` lines survive as `objective` steps with a coordinate and nothing else. Measured over the
  26 Zygor levelling guides: **3 702** `click <gameobject>##<id>` lines are dropped, naming 1 364 quests, **703** of
  which have a MONSTER objective and **660** of which have one whose creature entry has no spawn and no KillCredit
  mapping - the same shape as 26736 (of the 2 073 distinct object ids those lines name, 333 no longer exist in
  `gameobject_template` at all, which is why the *coordinate* and not the id is what the fix keys on). Of those 660,
  537 name an object that does exist in the DB and only **14** name one that is *already scripted* - the whole world
  DB holds 73 scripted gameobjects - so the controller path is the enabler, while the bulk of the class needs the same
  per-quest world data this file adds for 26736. The limitation is documented in `tools/guide-compiler/README.md`.
* *Controller:* `DoHint`'s only spawn-less MONSTER path was the priced gossip (`CreditGossipObjective`, patch 0081),
  so at the cage the bot logged `no gossip NPC with a priced option within 60 yd of the objective point`, then
  `objective hint reached, nothing left to credit`, the turn-in rewound three times and the quest was given up -
  the ledger row, reproduced verbatim in the slice stack on 2026-09-27 07:01:36 (`occurrences` 3 -> 4):

  ```
  Bot 'Levelbot' retrying quest 26736 objectives (step 63, objective, attempt 3)
  Bot 'Levelbot' step 63/310 (objective) quest 26736 npc 0: guide point (-11571, -572) is 0 yd away
  Bot 'Levelbot' step 63 (objective) quest 26736: no gossip NPC with a priced option within 60 yd of the objective point for quest 26736
  Bot 'Levelbot' step 63 (objective) quest 26736: objective hint reached, nothing left to credit
  Bot 'Levelbot' step 76 (turnin) quest 26736: objectives still pending (objective total 0)
  Bot 'Levelbot' giving up on quest 26736 after 3 rewind(s) with no objective progress (objective total 0): the ledger row is 'objective_no_credit'; moving past its steps
  ```

  The fix is `BotQuestMgr::CreditGameObjectDeliveredObjective`, called from `DoHint` after the gossip path: for a
  step whose quest has a spawn-less MONSTER objective, the bot waits until it stands on the step's own guide point
  (`BOT_ARRIVE_RANGE`), finds the nearest **scripted** gameobject within `BOT_OBJECTIVE_OBJECT_RANGE` (60 yd) of that
  point - `AIName == "SmartGameObjectAI"` or a `ScriptId` - and drives the *faithful* interaction, `GameObject::Use`,
  which is what `WorldSession::HandleGameObjectUseOpcode` calls for a client's click. Nothing is credited directly:
  the object's own script has to grant it, and if it credits nothing the step stalls (`State::ObjectiveCreditStalled`)
  and the quest is given up exactly as before. The gossip path keeps its precedence, so 26209's shape is untouched
  (and no scripted gameobject stands within 60 yd of its four homeless NPCs, checked on the live DB).

**The data.** `local_sql_fixes/world/2026_09_27_01_world_quest_26736_kurzen_cage.sql` gives the cage the script the
click runs - `AIName = 'SmartGameObjectAI'` (empty before, so `SmartAIMgr` refused every row for the entry) plus three
`smart_scripts` rows: `SMART_EVENT_GOSSIP_HELLO` (64) with filter 1 (`OnGossipHello` only - `GameObject::Use`, not
the spell-click `OnReportUse`), `SMART_ACTION_CALL_KILLEDMONSTER` (33) for 43921/43920/43919 and
`SMART_TARGET_ACTION_INVOKER` (7), which is the player using the object (`SmartScript.cpp:320` stores the event's
unit as the invoker, and `Player::KilledMonsterCredit` then credits each objective by entry). All three credit on the
one use - the quest's own notes describe one interaction freeing the three. The prisoners are deliberately **not**
spawned: they are the credit targets, and `GetSpawnlessMonsterObjectives` gates this path on "the entry has no spawn
anywhere", so a spawn would switch the bot to the kill path, where a friendly prisoner can never be killed.

**The class.** Of the 85 open `objective_no_credit` rows (682 hits) 13 quests / 21 rows / 390 hits carry at least one
MONSTER objective with no spawn and no KillCredit mapping - the shape this path exists for:

```sql
SELECT p.quest_id, COUNT(*) AS rows_open, SUM(p.occurrences) AS hits
FROM characters.bot_problematic_quests p
WHERE p.reason = 'objective_no_credit' AND p.fixed = 0
  AND EXISTS (SELECT 1 FROM world.quest_objectives qo
              LEFT JOIN world.creature c ON c.id = qo.ObjectID
              LEFT JOIN world.creature_template ct ON ct.entry = qo.ObjectID
              WHERE qo.QuestID = p.quest_id AND qo.Type = 0
                AND (ct.KillCredit1 IS NULL OR ct.KillCredit1 = 0)
                AND (ct.KillCredit2 IS NULL OR ct.KillCredit2 = 0)
                AND c.id IS NULL);
```

They are 26736 (93 hits, this file), 26209 (70, fixed already - only its row was never closed), 26779 (64), 26720 (56),
26773 (24), 26777 (23), 26674 (20), 26739 (16), 26727 (15), 26778 (4), 26760 (2), 26809 (2), 25235 (1). The
controller path is what makes each of them *fixable*: an interaction at the objective's own point is now attempted
and its outcome named in the log, so the remaining ones need the same kind of per-quest world data (the object and
its credit script), not more C++.

- **Testing a *human* path in a port-less stack (item 129's harness, 2026-09-27).** A slice can exercise code that needs a
  real (non-bot) session without a client: a synthetic `WorldSession` over a **loopback socket pair**, plus a `WorldScript`
  that answers the human's LFG proposal and finishes their worldport, driven by `.bots sim <login|join|leave|status> <name>`.
  **`WorldSession::ResetTimeOutTime(false)` is mandatory** - a session that never received a packet reads as idle on its first
  `WorldSession::Update`, has its realm socket closed, and is deleted 60 s later. The harness lives in `cs_bots.cpp` for the
  slice and is reverted before the commit (a copy at `/tmp/item129-harness-cs_bots.cpp`).

### The `objective_no_credit` bucket worked by shape, and the two gaps behind it (2026-09-28, slice `objcredit2`)

The bucket held **111 open rows / 264 hits** (18 rows seen in the previous 3 h), the biggest live bucket
after `prereq_missing`. `dev-tools/quest-ledger/objcredit2-verdicts.tsv` ranks every open row by recency
and carries a verdict per row plus the facts that decide it (per-objective spawn / KillCredit / summon /
scripted / item-source counts, and the guide step the row was recorded on). The shapes:

* **48 rows - an ITEM objective with no loot row anywhere** (`creature_loot_template`,
  `gameobject_loot_template`, `reference_loot_template`, `spell_loot_template` all 0 and no
  `creature_questitem` carrier). That is item 120's families B/C, which that item deliberately did not
  fix (assigning `ctd.LootID` to 26 808 creatures, or spell effects, is a separate decision).
* **46 rows - an item objective whose source exists**: no data defect; the row is a hunt/watchdog
  artifact (kept open as the negative control, the same call items 113/119 made).
* **23 rows - a spawn-less MONSTER objective with no mechanism in this data** (see the closure file).
* **9 + 11 rows - a placed creature the bot credited nothing for / credited only in part**: again the
  hunt, not the data.
* **7 rows - fixed by this slice** (27693, 28202, 27795, 27843, 27849).

**The world half** is `local_sql_fixes/world/2026_09_29_20_world_objective_credit_paths.sql`, all of it
the item-99 shape or the same "the client names the row and it is lost" shape as item 120:

* 27693 - the **Stone Slab** (gameobject 206335, at the guide's own accept/objective point) gets
  `SmartGameObjectAI` + `SMART_EVENT_GOSSIP_HELLO`(64)/filter 1 -> `SMART_ACTION_CALL_KILLEDMONSTER`(33)
  `46339`/`SMART_TARGET_ACTION_INVOKER`(7), plus the `gameobject_questender` relation the client's own
  turn-in POI (`quest_poi_points`, ObjectiveIndex 32 at (-6965,-3445) - the slab's spot, as for 27796/27883)
  names and the DB lacks.
* 28202 - the same script on the **Tailor's Table** (206947, 4.4 yd from the objective point) for 47910,
  plus the spawn of its ender **48109 John J. Keeshan**, which the world places nowhere while
  `creature_questender` names it for 28202-28205 (his position is the client's own giver POI for 28239,
  the quest *he* gives: (-8072,-1893), 0.3 yd from the camp's questgiver hub 48085).
* 27795 / 27843 / 27849 - **the Stonard kill objectives**: creatures 46765 "Stonard Ogre", 46770
  "Stonard Warlock" and 46870 "Stonard Defender" have no `creature` row anywhere, no KillCredit mapping
  and no summon, while the rest of the garrison is spawned and all three carry a complete combat
  SmartAI. The 19 spawns are placed on the client's own `quest_poi_points` for those objectives (the Z is
  sampled from the nearest existing *land* spawn, since the POI carries none and three of the markers
  touch the lake).

**The controller half** (`stacks/objcredit2/tree/src/server/game/Bots/BotQuestMgr.cpp`, upstreamed as
this section's patch) is two gaps the data fix otherwise cannot cross:

1. *Accept* - a quest whose `creature_queststarter` entry has **no spawn anywhere** and which has a
   gameobject (or item) source fell into "giver N not in range" and walked at a creature that cannot
   exist for its whole budget (`giver 46339 not in range (guide point (-6964, -3445) is 39 yd away)`,
   quest 27693). A giver with no spawn is now treated like a guild guess: with another source to try it
   says `giver 46339 not in range and has no spawn anywhere for this quest; using its gameobject source
   instead` and takes the gameobject path; with no other source it walks exactly as before.
2. *Kill hunt* - `DoKill`'s search measures from the **bot** (`BOT_CREATURE_SEARCH_RANGE` = 120 yd) while
   its failure path walked to the guide point: a bot already standing there (so the walk is a no-op)
   with the entry's spawns spread wider than 120 yd burned the whole watchdog (`no creature 46770 within
   120 yd for quest 27843; walking to the guide point` - 27795's ogre markers sit 47..144 yd from
   Zygor's kill coordinate). From the point, the step now walks to the **nearest spawn of the entry**
   (`FindCreatureSpawn`), the same destination `MoveToResolved` resolves for a coordinate-less step;
   with no spawn at all it falls back to the old walk.

**Verified in the slice** (`stacks/objcredit2/evidence.log`, verbatim): 28202 credits and turns in -
`credited the spawn-less objective of quest 28202 with gameobject 'Tailor's Table' (entry 206947):
objective total 0 -> 1` and `turned in quest 28202 (quest level 31, bot level 31, 5300 xp)` - after the
pre-fix run recorded the row (occurrences 1 -> 2 at 07:03:49); 27843's spawned Warlock is engaged and
credited (`objective progress 1 for quest 27843 (killing entry 46770)`). **Not verified:** 27693's credit
(the bot paces 30..34 yd from the slab because the bot's own ground at that point is z = 228.05 while the
slab's spawn is z = 200.632 - an object-height/terrain-sample question left open rather than guessed),
and the 27795/27849 turn-ins (the same file and controller as 27843; the level 27 protection warrior
retreats from the Warlock + Imp pair, so the full three-kill sequence did not fit the window).

`dev-tools/quest-ledger/objcredit2-closure.sql` closes the 15 rows over 9 quests this pass proves are
*not* fixable inside this world data - the quests with no `quest_objectives` row and
`QUEST_FLAGS_COMPLETION_EVENT` (26170, 26616, 27200) and the scene/vehicle objectives no object at the
step's own point can carry (25164, 27373, 27516, 27714, 27715, 27770) - with the proof in `detail` and
`Decision = 'data_gap'`; left open on purpose: every row whose objective has a spawn or KillCredit
carrier, and 27776 / 26953 / 27845, where the client or the quest item names the mechanism (spell 88809,
83879, 87293) and only the *caster/aura script* is missing.

### A step whose item has no loot source anywhere is not walked (2026-09-28, patch 0184, slice `nosource`)

`BotQuestMgr::DoHint` has detected the `no_drop_source` shape for a while: an incomplete ITEM objective
whose item neither `creature_loot_template` nor `gameobject_loot_template` names (nor one level of
`reference_loot_template` under either), so the hunt has nothing to resolve. It **recorded the row and
then fell through to the hint handling**, which walked the step's coordinate for the whole travel budget
(`Bot.Questing.TravelTimeout`, 900 s since patch 0183) and recorded `objective_no_credit` /
`objective_unreachable` on top - the walk blamed for a defect of the data.

Now the step gives the quest up where it stands, the same shape `objective_step_unactionable` uses, and
the give-up is **recoverable**: `character_bot_route.giveups` restores it only while this row is open
(patch 0130), so a data fix - or a mechanism the runtime does not model (a reward handed out by another
turn-in, a spell) - retries on the next route pass, and `.bots problems fix` is the retry switch.

Measured in slice `nosource`, quest 28632 "Fresh From The Hills" (item 64662 Pure Glacier Ice: zero rows
in `creature_loot_template`, `gameobject_loot_template`, `reference_loot_template`, `gameobject_questitem`
- the item exists in the client data, `dev-tools/wowdb2 item 64662`):

```
# before (unpatched binary)
Bot 'Trailbot' step 128/312 (collect) quest 28632 npc 0: guide point (6696, -5341) is 723 yd away
Known quest defect hit again (quest 28632, reason no_drop_source, ...): item 64662 has no drop source ...
Known quest defect hit again (quest 28632, reason objective_no_credit, ...): objective total 0 after 30000 ms
Bot 'Trailbot' giving up on quest 28632 for this route (objective total 0): the ledger row is 'objective_no_credit'

# after
Quest defect (quest 28632, reason no_drop_source, ...): item 64662 has no drop source ...
Bot 'Trailbot' giving up on quest 28632: nothing in this world loots item 64662 (the ledger row is
'no_drop_source'), so walking to its objective cannot credit it; moving past its steps
```

- no walk, no budget line, and only the `no_drop_source` row in the ledger. Items whose source *does*
  resolve (quest 25853's 56082, quest 28828's 65890 - both have `gameobject_loot_template` rows) are
  untouched by this change: their live rows are a different defect (the hunt's walk), not this one.

**A quest giver that is `creature_queststarter` but lacks `UNIT_NPC_FLAG_QUESTGIVER`** is the same kind of
"the data says one thing, the flag says another" defect, and it is fixed **per entry, never in bulk**:
joining `creature_queststarter` to a template without the flag matches **217** entries in this world, but
the bulk of those are ordinary mobs whose starter row means "drops the item that starts the quest"
(`682 Stranglethorn Tiger` 18 spawns, `684 Shadowmaw Panther` 13, `687 Jungle Stalker` 52, `9999 Ringo`) -
giving them flag 2 would grow a quest-giver "!" and an empty gossip menu on a plain mob. The one a live
ledger row blames is creature **41402 "Abandoned Bloodwash Crate"** (quest 25707 "The Future of the
Rockpool", 23 live `accept_refused` rows): it had `npcflag = 1` (gossip) and the crate is the quest's only
source (no item starts it), so world SQL `2026_09_29_40_world_quest_starter_npcflags.sql` sets
`npcflag |= 2`. Verified in slice `nosource`: with the giver 5 yd away,
`cannot interact with giver (distance, npc flag or state)` before, `accepted quest 25707 (quest level 27,
bot level 27)` after.

### A bot that never chose a specialization takes a damage spec, by class diversity (patch 0187, 2026-09-28, item 178)

The talent work (patch 0178) gave every bot that *has* a real specialization its compiled build - and left
out exactly the solo questing bots, which still carry the class's `Initial` pseudo-spec (`OrderIndex 4`:
warrior 1446, paladin 1451, …) and therefore have no tree to fill. Patch 0187's `BotSpecMgr` closes that:
a logged-in bot on the `Initial` entry takes a real **damage** specialization
(`Role == Dps`, `OrderIndex < 4`, and one that `bot_rotation` actually compiles), picking the class's
**least-represented damage spec** among the bots of that class - the point being a fleet that is not all
Fury warriors. A tie resolves to the `bot_rotation_spec` class default when it is a candidate, else the
lowest `OrderIndex`. `.bots spec <bot> [<spec>]` shows/sets it (RBAC 1016,
`sql/updates/auth/master/2026_09_27_00_auth.sql`), and `Bot.Spec.AutoAssign` (default 1) gates the policy.

It is applied only to a bot on the `Initial` placeholder, at most once per character (5 s cadence), never to
one that already has a real spec and **never against an operator's pin**: a bot with a `character_bot_rotation`
override keeps its `Initial` spec and the command says so. The mechanics are the ones the LFG role path
already used - `BotRotationMgr::TakeSpecialization` (`Player::ActivateTalentGroup` + `LearnRotationSpells`),
which `ApplyRoleSpec` now delegates to, so no spell is granted by hand and the managers follow on their own:
the rotation resolves from the new spec, `BotTalentMgr` applies that spec's compiled build, `BotGearMgr`
re-scores on the next pass.

Verified in slice `specpolicy` (all four criteria): a level-28 warrior on `Initial` took `fury` and the DB
shows `primarySpecialization 72` after `.bots save`; with 6 arms / 7 fury the next warrior took **arms**
(`Bot 'Thibault' took damage specialization 'arms' (class 1: 6 arms, 7 fury)`) and a mage with 1 fire / 1
frost / 0 arcane took **arcane**; a relog, a level-up and a level-up that *reached* level 10 produced no
second assignment, and the pinned bot `Harold` was refused both automatically and by `.bots spec Harold
fury`; and the talents followed (`Applied 1 compiled talent ranks to bot 'Halian' (spec 72, level 11)` plus
`character_trait_config` rows with the bot-owned `-0x424F54` identifier for the new specs).

**Live (2026-09-28, image `221c8fc89157`):** the pool went from `1446 ×8 / no Arms` to **`71 Arms ×4` and
`1446 ×4`**, i.e. four warriors took Arms because Fury was already represented six times, and a paladin
`Initial` (1451) became **Retribution (70)**.

### Bots run the instance: the dungeon goal (patches 0186/0188, 2026-09-28, item 49)

A bot whose LFG state is `dungeon` **and** which stands on its group's dungeon map (the watchdog's own
`LFGMgr::inLfgDungeonMap` test) now runs the instance instead of holding its guide route: that is
`BotDungeonMgr`, one run per LFG group, gated by `Bot.Dungeon.Goal.Enabled` (default 1-; `FINISHED_DUNGEON`
deliberately stands it down). What it does per tick:

* **The party's tank is the march anchor** (`BotLfgMgr::IsPartyTank`), replacing the leader-bot fallback
  inside a run: everyone else follows the puller, and the puller follows nobody - it is moved by the run.
  That is what fixes the live "an all-bot party stands inert at the entrance" symptom.
* **The puller picks the nearest eligible *reachable* pack**: alive/attackable creatures (no critters,
  totems or non-combat pets) within `Bot.Dungeon.PullRange`, clustered to at most `Bot.Dungeon.MaxPackSize`
  inside `Bot.Dungeon.PackRadius`, **path-probed** with the core's own `PathGenerator` for its
  `Bot.Dungeon.PackProbes` nearest candidates (a pack it cannot walk to is passed over - the Shadowfang Keep
  case where the flat-distance pick was a mob on the floor above, `z=100.2` against the entrance's `z=76.9`),
  and never over the engagement gate's density rule (`Bot.Questing.MaxEngageCamp`), so a run cannot open a
  fight the open world would refuse. A pack it never closes on is abandoned after
  `Bot.Dungeon.PullTimeoutSeconds`.
* **It waits for the party** (`Bot.Dungeon.PartyGatherRadius`) and then attacks - dismounting first - while
  the fight itself stays the existing assist/taunt/leash posture.
* **After the pack**: kill lines per creature, `cleared the pack, moving to the next`, a
  `Bot.Dungeon.LootSeconds` loot window in which every member loots corpses in range through the normal loot
  path, then the next pack. `.bots dungeon status` prints every live run (group, dungeon, map, puller,
  members, pack, pulls/kills/deaths), and `BotDungeonMgr::Update` (a 2 s sweep from `BotMgr::Update`) closes
  runs whose party is gone - including a member the core took out of the world and never put back.

**Verified in slice `dungoal`** (Shadowfang Keep, LFG id 8, map 33 - chosen because Wailing Caverns' mmaps
are incomplete: only 4 tiles for map 43, which is why the first attempt's tank could not chase):
`pulling 'Corpse Eater' (entry 47134) with 4 in the pack … pull 2 of the run`, the gather line
(`5 of 5 member(s) within 30 yd`) and its strung-out transition, `killed 'Frantic Geist' (entry 47131) in
the dungeon run - kill 1 of the run` through kill 9, `cleared the pack, moving to the next: 8 creature(s)
killed in the run so far (3 pull(s), 13 death(s))`, 13 deaths each recovered in place
(`resurrected at full health`), and `instance run: 4 pull(s), 13 death(s) … 9 creature(s) killed`. The path
probe prints its own rejections (`passes over 'Sorcerous Skeleton' (entry 47140): the pathfinder finds no
walk …`), and so does the density gate (`passes over 'Stone Sleeper' (entry 3870): its pack is 8
creature(s), over Bot.Dungeon.MaxPackSize = 6`).

Two honesty notes. The acceptance run used the **slice's own tuning** (`MaxPackSize` 6 and no gather limit,
so the puller commits with a straggler on another level); the shipped defaults are stricter and were shown
in the first pass to *wait* for the party, which is the intended behaviour. And the first pass's kill
counter was wrong - Shadowfang Keep's `Corpse Eater` is reaped and respawns under the party, so every reap
counted as a kill (831 for 3 pulls); patch 0188 counts each pack guid once, which the second pass shows as a
monotonic kill 1..9. What is **not** there yet: bosses, a completion handshake, loot rules, instance
routes/waypoints (a run stops where its search radius stops), dungeon scripting awareness and a wipe policy.
