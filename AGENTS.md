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

> **Extended 2026-09-28: the feature/patch sections moved out too.** 37 sections that had grown
> inside this file — the per-patch and per-slice investigations (the LFG/dungeon work, the
> rotations/ClassCodex/talents work, the quest-ledger triages, the Cape chain, the mount forensics)
> plus the `### Files` table and the patch catalog — are now verbatim in
> [`docs/history/framework-log.md`](docs/history/framework-log.md) under *Moved out of AGENTS.md
> (2026-09-28)*, in their original order, with an index of what moved. Nothing was edited and
> nothing was lost: the union of this file and that block is byte-identical to the AGENTS.md of
> 2026-09-28. What is left here is current state, architecture, the `Bot.*` reference, the command
> lists, the process rules and the traps. For the narrative behind any feature:
> `grep -n '<topic>' docs/history/framework-log.md`.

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

> **Status (2026-09-28).** The series is **188 patches** at `bots` `71c8a597a0c9`, every one
> published **and committed** in this repository, and it still applies cleanly to
> `origin/master` (`edabc454d0`; the local `master` is level with it). The
> live image and worldserver run `TrinityCore rev. edabc454d02b+` (built 2026-09-28) — that master
> plus the whole series; the batch promoted with it is the dungeon goal (patches 0186/0188, item
> 49), the damage-spec policy (0187, item 178) and two guide-step give-ups — a step whose item has
> no loot source anywhere, and the `objective_no_credit` bucket (0184/0185). 23 bots
> were online at last read. Open work and
> decisions waiting on you: [`ROADMAP.md`](ROADMAP.md). Delivered items: [`ROADMAP-done.md`](ROADMAP-done.md).

| Component | Status |
|---|---|
| TrinityCore source (`trinitycore/`) | ✅ `origin/master` = `edabc454d0` (the local `master` is level with it); the framework is on `bots` = `71c8a597a0c9` — an **188-patch series** that applies cleanly to `origin/master` |
| Docker image | ✅ `trinitycore/trinitycore:local` and live `worldserver` = `edabc454d02b+` (built 2026-09-28: `edabc454d0` + the whole 188-patch series) |
| Bot framework (latest batch, patches 0184–0188) | ✅ a step whose item has no loot source anywhere gives its quest up at the step instead of walking the travel budget (0184); the `objective_no_credit` ledger bucket stops mis-attributing unspawned givers (0185); the dungeon goal — an in-instance party tank-pulls, assists, loots and advances (0186, 0188; item 49); the damage-spec policy, a bot that never chose a specialization takes the class's least-represented damage one (0187; item 178) |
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
`local_sql_fixes/cpp/patches/` (rebased on `master` `edabc454d0`). It runs on top of the
existing Midnight stack; the base server instructions above are unaffected unless
`Bot.Enabled` is on.

> **Packaging (current: the 2026-09-24 hybrid workflow).** The framework is developed on a local
> **`bots`** branch in `trinitycore/` (HEAD `71c8a597a0c9`, **188 commits**, promoted to the live stack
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
> re-snapshotted from the live state (`./stack.sh template --with-db-stop`, at revision
> `e0574a5767`, 183 patches) so a new slice starts with the talent rows, the Cape world data and the
> current roster instead of the 2026-09-26 template. It was re-snapshotted again on **2026-09-28**,
> after the master pull, so the snapshot matches the live stack again: `REVISION` reads
> `master @ edabc454d0`, **188 patches**, datadir 6.0G, CoW cost 32 MB — a slice now starts from the
> current logic, world SQL and roster.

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

Current state — series tip **0188** (`bots` `71c8a597a0c9`, **188 patches**, all published and all
committed in this repository). The live image and running worldserver print
`TrinityCore rev. edabc454d02b+` (built 2026-09-28: master `edabc454d0` plus the whole series). The
local `master` is `edabc454d0` — level with `origin/master` — and the series applies cleanly to it.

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
   follows its group leader (see *Bot goals* below); a bot with no goal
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
  selectable route - see patch 0064) into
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
for a parked bot) - patch 0053.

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

- The **patch catalog** that used to be listed here (one `00NN-*.patch` line per patch, with what each
  one changed) is verbatim in
  [`docs/history/framework-log.md`](docs/history/framework-log.md) under *Moved out of AGENTS.md
  (2026-09-28)*. The series itself is the source of truth — `local_sql_fixes/cpp/patches/` — and
  `local_sql_fixes/cpp/work.sh status` prints the branch, the tip and the patch count.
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

### LFG teleport diagnostics: `Result: 6` is a *skipped* teleport, not a failure

`LFGMgr::TeleportPlayer` takes its `else` branch (`error = LFG_TELEPORT_RESULT_NO_RETURN_LOCATION` = 6, plus
`SMSG_LFG_TELEPORT_DENIED reason: 6`) whenever the member is **already on the dungeon's map**, and it still logs
`is being teleported in to map N (x: .., y: .., z: ..) Result: 6` for the teleport it skipped. So a party that is
already inside reads `Result: 6` for every member; only a first teleport from another map reads `Result: 0`. Worth
knowing before reading a log tail as "the party failed to enter" - `DungeonData` hit exactly this while verifying
the Dragon Isles entrances (both cases are kept in `stacks/slice-dungeondata-logs-*/`).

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
