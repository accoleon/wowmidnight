---
name: wow-bot-goals-questing
description: BotGoal goals and the M1/M2 questing strategy. Read when changing bot goal routing or questing behaviour.
---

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

