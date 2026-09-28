---
name: wow-bot-framework
description: The server-side player-bot framework: current status, first-login gotchas, the mod-playerbots comparison and the login/flow architecture. Read when working on bot lifecycle, sessions or framework internals.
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

