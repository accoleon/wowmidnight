---
name: wow-bot-framework
description: "Bot framework architecture: socket-less sessions, BotMgr/pool lifecycle, the login flow, and how it differs from mod-playerbots."
---

The **server-side player bot framework** for TrinityCore master is an out-of-tree branch (`bots`); how it
is built, bundled and published: the `wow-packaging` skill and `framework/README.md`. Slices: `stacks/active/<name>`;
`./stack.sh rm <name>` keeps the branch only, so a slice commits its evidence before it is
reaped (`docs/dev-stacks.md`).

Open work: `roadmap list`; delivered: `roadmap search`/`show` (the master is tool-only, outside git). If a patch number and a roadmap item disagree, the roadmap master owns the
*item*, `framework/patch-map.tsv` (or the `bots` log) the *patch*.

The branch tip, the bundle sync and the live `worldserver --version` are read with `tools/status/status`; an
image prints `TrinityCore rev. <sha> ... (bots branch)` with no `+`, because the builder checks out the
committed `bots` revision on a clean tree.

Bot logs: `Logger.bots` writes `logs/worldserver/Bots.log` (rotated by size, 10 MiB per file), so read it
through `tools/observe/observe <t> logs --log Bots.log --since-boot --grep 'rotation|resurrected|repaired|hazard'` -
`--since-boot` spans this boot's rotated copies; a plain grep of `Bots.log` misses every line before the
last rotation. A restart renames the file too (`Bots.log.<UTC stamp>`, nothing is wiped): a previous
boot's lines are in the copy stamped at that restart.

### Where the code is

`src/server/game/Bots/` in the `bots` tree; one manager per concern:

| Concern | Files |
|---|---|
| Lifecycle, sessions, goals, accounts, roster | `BotMgr`, `BotPoolMgr` (auto-login pool `Bot.AutoLogin.Min/Max`) |
| Per-bot tick | `BotAI` and the managers it calls |
| Questing, guide routes, dungeons | `BotQuestMgr`, `BotGuideMgr`, `BotInstanceController` (`wow-bot-goals-questing`) |
| Combat, rotations, gear | `BotRotationMgr`, `BotFightMgr`, `BotGearMgr`, `BotSpecMgr`, `BotTalentMgr` |
| Movement, travel, hazards | `BotTravelMgr`, `BotRouter`, `BotHazardMgr`, `BotGroupStuckMgr` |
| Dungeon Finder, loot, vendors | `BotLfgMgr`, `BotLootMgr`, `BotVendorMgr` |
| Console commands | `BotCommands.cpp`, `BotRbac.h` (`wow-bot-commands`) |
| Options | `configs/bots.d/bots.conf` (`wow-bot-config`) |

### Where a change belongs

Each fix goes in the layer that owns the behaviour, so one encounter's work never lands in shared bot code:

| what the change is | where it goes |
|---|---|
| an encounter's own mechanics: a boss's abilities, timers, damage, adds, areas | the instance's boss script and its world SQL |
| bot behaviour specific to one encounter: which tank holds which boss, swaps, soaks, stands, spreads, walk-outs, raid cooldown windows, kill order, hazard rows, nav links | the instance's guide file (`dungeon_guides/<instance>.guide`, `encounter` block), executed by the `BotInstanceController`'s lanes; a new need adds a general guide line and lane, never encounter ids or names in bot C++ |
| a class, spec or item mechanic: a talent, proc, set bonus, pet or trinket | the class's spell script (`spell_<class>.cpp`), `spell_item.cpp` and their world SQL |
| how a spec plays: its priority and gates | the rotation DSL (`contrib/bots/rotations/`, the `wow-rotation-dsl` skill) |
| a mechanism every encounter uses: liquid avoidance, hazard shapes, reach, pending impacts, movement | the per-bot engine in `src/server/game/Bots/` |

The Nek'zali the Soulcoiler block in `dungeon_guides/the-venomous-abyss.guide` is the worked example of an encounter
built this way.

### Rules for creating and logging in a bot

1. **Bot character names are alphabetic.** `Player::Create` does not run `ObjectMgr::CheckPlayerName`, but
   `Player::LoadFromDB` rejects an invalid name (sets `AT_LOGIN_RENAME`, returns false) and the login
   bounces. `EnsureCharacter` calls `ObjectMgr::CheckPlayerName(..., true)` first; digits (e.g.
   `Botwarrior2`) are invalid.
2. **The character insert is committed and waited on before login.** `Player::SaveToDB(true)` commits
   asynchronously, so an immediate login races the insert (`LoadFromDB: not found`). `EnsureCharacter`
   uses `CharacterDatabase.AsyncCommitTransaction(...)` and waits on the future. Never
   `DatabaseWorkerPool::DirectCommitTransaction` here: it asserts (`m_mStmt`) because the free connection
   it grabs has not prepared the character-insert statements.
3. **The creation and login sessions are different objects.** The creation session is temporary and
   deleted after `SaveToDB`; `LoginBot` creates a fresh socket-less session registered with the world.

### Reference: mod-playerbots vs TrinityCore

Upstream: <https://github.com/mod-playerbots/mod-playerbots> (an **AzerothCore** module). Checked out
locally at `third-party-cores/azerothcore-wotlk/modules/mod-playerbots/`, inside the fork's own tree
(`third-party-cores/azerothcore-wotlk/`, branch `Playerbot`) - refresh both with
`tools/framework/framework cores pull`:

- `src/Bot/Factory/RandomPlayerbotFactory.cpp`: accounts via `sAccountMgr->CreateAccount`, characters via
  `new Player(session)` + `player->Create(guid, characterInfo)` + `SaveToDB`, then
  `AddCharacterCacheEntry`.
- `src/Bot/PlayerbotMgr.cpp`: logs a bot in with a socket-less `WorldSession` calling
  `session->HandlePlayerLoginFromDB(holder)` — **AzerothCore-only**, loading the character from a
  `LoginQueryHolder`, no network handshake.

**TrinityCore master is not an AzerothCore fork**, so neither `modules/` nor `HandlePlayerLoginFromDB`
exists:

- **No AzerothCore-style `modules/` system.** CMake globbing (`CollectAndAddSourceFiles`/
  `CollectIncludeDirectories`, `cmake/macros/AutoCollect.cmake`) compiles a new directory under
  `src/server/game/`, headers on the include path, **no CMake changes** — home:
  **`src/server/game/Bots/`**, beside the TrinityCore-native `AuctionHouseBot/` (same singleton + `World`
  wiring pattern).
- Real login entry point: `WorldSession::HandlePlayerLogin(LoginQueryHolder const&)`
  (`src/server/game/Handlers/CharacterHandler.cpp`) — public, but `LoginQueryHolder` is file-local to that
  unit, so bots cannot build one; the wrapper **`WorldSession::HandleBotPlayerLogin(ObjectGuid)`** in the
  same `.cpp` constructs the holder, registering it via `AddQueryHolderCallback`.
- Bots are **socket-less**: `World::UpdateSessions()` deletes any session whose `WorldSession::Update()`
  is false, and `Update()` is false whenever `m_Socket[CONNECTION_TYPE_REALM]` is null. Per-session
  **`_isBotSession`** makes `Update()` skip the idle-kick and `SendPacket()` silently drop outgoing
  packets (no client).

### Reference: the `pbot` bots (RomanKern89, TrinityCore 12.0.7)

`third-party-cores/wow-midnight-server/bots/src/` - socket-less `Player` bots on
TrinityCore master like ours, written as scripts (`Custom/Bots/`) with one core
patch. Where it differs:

- **Goals**: one fixed priority ladder per tick (`PbotAI::UpdateAutonomous`,
  `pbot_ai.cpp`) - death, battleground, retreat, combat, delivery, migrate,
  rest, loot, journey, hunt, gather, upkeep, market, craft, quest, travel,
  wander - weighted by per-guid personality traits; nothing persisted.
- **Quests**: opportunistic - a questgiver within 120 yd, every quest
  `CanTakeQuest` allows; objectives from `quest_poi` blobs and kill-target
  spawns; kill and creature-drop item objectives only; no guide route.
- **Movement**: `MotionMaster::MovePoint` hops of at most 50 yd on a straight
  bearing, same-continent taxi; cross-continent travel, hearth, migration,
  death recovery and remote turn-in are `TeleportTo`.
- **Stuck**: a 5-minute / 8 yd watchdog (lift to the ground, home, another
  zone) and per-errand walk budgets that mark a spot unreachable.
- **Group content**: no dungeon finder, dungeon or raid behaviour;
  battlegrounds only from `.pbot world bg` (flag carry).

### Flow

1. `World::SetInitialWorldSettings()` → `sBotMgr->Initialize()` (guide routes + rotations) →
   `sBotPoolMgr->Initialize()`: roster loaded, the account's bot characters adopted, and — when
   `Bot.AutoLogin.Min`/`Max` configure a pool — missing bots created and up to `Max` logged in.
   Pool inactive, `Bot.Enabled=1`: `SpawnTestBot()` logs in the single `Bot.Test.CharacterName` bot.
2. `CreateBot()` → `EnsureBattlenetAccount()` (creates `Bot.Test.Email` + its first game account) →
   `EnsureBotGameAccount()` (reuses the character's or an empty account, else a new `<bnetId>#N`) →
   `EnsureCharacter()`; every bot created here — like every `.bots create` bot — goes into
   `character_bot_roster`.
3. `EnsureCharacter(...)` → `new Player(session)` + `Player::Create(guid, &createInfo)` +
   `ObjectMgr::CheckPlayerName` + transactional `SaveToDB` (waited to completion) +
   `sCharacterCache->AddCharacterCacheEntry(...)`; `UseNPE=false` = Normal (racial) create mode → a human
   starts in **Northshire/Elwynn Forest**.
4. `LoginBot(...)` restores the persisted goal (`LoadBotGoal`, storing the default if the bot has no
   row), creates a socket-less `WorldSession` flagged as a bot, registers it with
   `sWorld->AddSession()`, then `session->HandleBotPlayerLogin(guid)`.
5. Next `World::UpdateSessions()` tick: the login query holder resolves, `WorldSession::HandlePlayerLogin()`
   loads the character into its map — the bot is in the world; the framework owns the session in
   `_botSessions` and can log it out.
6. `BotMgr::Update()` (from `World::Update()`, before `sMapMgr->Update()`) ticks `sBotPoolMgr->Update()`
   — the roster reconcile: relog an enabled bot whose session is gone, log out a roster-disabled bot,
   tear down and retry a login that never produced a player (parking it after repeated failures) — then
   attaches a `BotAI` to every bot player in the world without one. `BotAI::UpdateAI()` runs via the
   normal `Player::Update()` → `Unit::AIUpdateTick()` path; the goal dictates behaviour
   (`wow-bot-goals-questing`; no goal, e.g. max level → idle).
7. Every `BotAI::UpdateAI()` tick also calls `sBotRotationMgr->UpdateBot()`: keeps self buffs up out of
   combat and, in combat, casts the first usable spell from the selected spec's rotation whose gates
   pass.
