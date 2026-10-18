---
name: wow-bot-framework
description: The server-side player-bot framework: status, first-login gotchas, the mod-playerbots comparison, login/flow architecture; bot lifecycle, sessions, framework internals.
---

The **server-side player bot framework** for TrinityCore master: an **out-of-tree branch** (`bots`,
rebased on `master` `edabc454d0`), whose release authority is the clone's **committed
`refs/heads/bots`**; `framework/work.sh publish` exports that branch as the thin bundle
`framework/bots.bundle` for distribution/recovery only, so `trinitycore/` stays clean on `master` and
`./update-trinitycore.sh` fast-forwards —
the `wow-packaging` skill, `framework/README.md`,
`docs/dev-stacks.md`.

**Slices (2026-09-28; archive policy 2026-10-01).** `stacks/active/<name>`; `./stack.sh rm <name>` keeps
the branch only — it used to leave the teardown's logs in `stacks/<name>-logs-<stamp>/`, and 232 of those
(17 GB) were deleted on 2026-10-01 with none created since. The 2026-09-27 batch (`tankaggro`,
`rolesmoke`, `poisonpac`, …)
was integrated and torn down - no slice runs (only the live stack has containers). `stacks/db-template`
re-snapshotted 2026-09-28 after the master pull (`REVISION`; prior `e0574a5767`, 183 patches).

Open work: `roadmap list` (master `$RUNTIME_ROOT/roadmap/items.sqlite`, outside git, tool-only); delivered: `roadmap search`/`show` (same item numbers);
evidence: `docs/history/`. If a patch number and a roadmap item disagree, the roadmap master owns the
*item*, `framework/patch-map.tsv` (or the `bots` log) the *patch*.

> **P0 run, verified live (2026-09-24):** `skipped 21 already-satisfied step(s), now at 29/155`;
> `attacking 'Kobold Miner' (entry 40) for item 773 of quest 47` / `looted 'Kobold Miner' (entry 40)`;
> `completed objectives for quest 47`; `turned in quest 47`/`60`/`62`, all `status = 1`; `credited the exploration at
> the guide point instead of its bound trigger(s) (id 88 (map 0, -9843, 127, 5, radius 10, ...))`. The
> stuck chain then cascaded — `turned in quest 26150`
> (`PrevQuestID` 60), then `accepted quest 106`/`85`/`88`/`76`. Rewarded quests/bot: 18/18/19/19/15.

### Status

**308 commits** on `bots` at `5fe36f9f6ae8`, published here as the thin bundle
`framework/bots.bundle` (in sync with the branch; it replays onto `origin/master`
`edabc454d0`). Local `master` `edabc454d0` is level with `origin/master`; image/worldserver print
`TrinityCore rev. 5fe36f9f6ae8 ... (bots branch)` — the `+` dirty marker no longer appears, because
the builder checks out the committed `bots` revision on a clean tree. The retired `patch NNNN` numbering is frozen in
`framework/patch-map.tsv`; bot logs: `Logger.bots` writes `logs/worldserver/Bots.log` (rotated by size,
10 MiB per file), so read it through `tools/observe/observe <t> logs --log Bots.log --since-boot --grep
'rotation|resurrected|repaired|hazard'` - `--since-boot` spans this boot's rotated copies (item 665); a
plain grep of `Bots.log` misses every line before the last rotation. A restart renames the file too
(`Bots.log.<UTC stamp>`, nothing is wiped): a previous boot's lines are in the copy stamped at that restart.

| Area | What is there |
|---|---|
| Framework core | socket-less `WorldSession` + `BotMgr` lifecycle; per-bot game accounts under the shared Battle.net account; persisted roster (`character_bot_roster`), auto-login pool (`Bot.AutoLogin.Min/Max`) |
| Goals & routes | `BotGoal` (persisted, `character_bot_goal`); Zygor routes in `bot_guide_step` (645 guides / 147 862 steps), band+faction selection, the `next=` chain; persisted cursor (`character_bot_route`) resumed on login |
| Questing | accept/turn-in from **creature, gameobject and item** sources (12 099 / 854 / 1 754 entries); kill + collect hunting over `creature_loot_template`/`gameobject_loot_template`; GAMEOBJECT / TALKTO / AREATRIGGER credit; quest-item use; rewind + give-up for quests the server cannot run |
| Combat & gear | compiled SBA rotations per spec + pre-spec class baselines, `bot_rotation_condition` gates (aura, aura **stacks**, hp, power, target count, victim casting) with default gates for un-gated steps; Zygor-weight autogearing and sell-surplus; corpse recovery; free auto-repair |
| Movement & travel | walk / mount / taxi / portal / transit / **teleport spell** / hearthstone executors over the core's own graphs, priced with measured hop times (`bot_travel_hop`); ground-hazard avoidance; rejected-spline retry |
| World integration | **per-viewer creature level scaling** (0073); Chromie Time per bot (`.bots chromietime`); LFG random pool restored (0075); Dungeon Finder bot queues and human-first fill (`BotLfgMgr`, 0080/0091); missing human-wait role/level slots generate a faction/era-compatible, level-matched bot asynchronously (0173), preferring class diversity (0173/roadmap 174); Brutosaur vehicle seats (world SQL `2026_09_26_03`) |
| Ledger & observability | `bot_problematic_quests` (`problem_type`, `reward_rejected`, full gate breakdown) + `.bots problems` with its triage `Decision` column and `.bots problems decide` (0078); `.bots list / gear / rotation / position / teleport / save / scaling / dungeon` |
| Tooling | `./dev-loop.sh` (16.6 s C++ cycles, 2026-09-30 — `docs/build-tooling.md`), `./stack.sh` per-slice stacks (`docs/dev-stacks.md`), `dev-tools/wowdb2` client-data queries, the guide/rotation/gear compilers |

### Gotchas: getting the first login working

1. **Bot character names must be alphabetic.** The name went straight to `Player::Create`, which does
   *not* run `ObjectMgr::CheckPlayerName`; the row was created, but `Player::LoadFromDB` rejects an
   invalid name (sets `AT_LOGIN_RENAME`, returns false), so the login bounced. `EnsureCharacter`
   now calls `ObjectMgr::CheckPlayerName(..., true)` first and logs a clear error; digits (e.g.
   `Botwarrior2`) are invalid.
2. **Character insert must be committed before login.** `Player::SaveToDB(true)` commits asynchronously;
   logging in immediately could race the insert (`LoadFromDB: not found`). `EnsureCharacter` uses
   `CharacterDatabase.AsyncCommitTransaction(...)` and waits on `TransactionCallback::m_future`.
3. **`DatabaseWorkerPool::DirectCommitTransaction` is not safe here.** It asserts
   (`ASSERTION FAILED: m_mStmt`) — the free connection it grabs has not prepared the character-insert
   statements. Use `AsyncCommitTransaction` + a future wait (the core's own path).
4. **The creation and login sessions are different objects.** The creation session is temporary and
   deleted after `SaveToDB`; `LoginBot` creates a fresh socket-less session registered with the world.

### Reference: mod-playerbots vs TrinityCore

Upstream: <https://github.com/mod-playerbots/mod-playerbots> (an **AzerothCore** module; 1400+ files).
Checked out locally at `third-party-cores/azerothcore-wotlk/modules/mod-playerbots/`, inside the
fork's own tree (`third-party-cores/azerothcore-wotlk/`, branch `Playerbot`) - refresh both with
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
   normal `Player::Update()` → `Unit::AIUpdateTick()` path; the goal dictates behaviour (leveling goal:
   a grouped bot follows its group leader — the `wow-bot-goals-questing` skill; no goal, e.g. max level → idle).
7. Every `BotAI::UpdateAI()` tick also calls `sBotRotationMgr->UpdateBot()` (patch 0013): keeps self buffs up out of combat and, in combat, casts the first usable spell from the
   selected spec's `bot_rotation` list whose `bot_rotation_condition` gates pass.
