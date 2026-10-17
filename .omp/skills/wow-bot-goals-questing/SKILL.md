---
name: wow-bot-goals-questing
description: `BotGoal` goals + the M1/M2 questing strategy (Zygor route tables, guide compiler, route/frontier). Read when changing bot goal routing or questing behaviour.
---

### Bot goals (`BotGoal`, patches 0007/0008)

Every bot pursues one **overarching goal** (`enum class BotGoal`,
`src/server/game/Bots/BotMgr.h`) that decides what its AI does:

| Goal | Meaning | Current behaviour |
|---|---|---|
| `None` | No goal (e.g. max level, until another goal is selected) | idle |
| `Leveling` | Gain experience towards max level | follow the group leader (the only implemented activity) |
| `Raiding` | Raid content | placeholder (roadmap) |
| `Dungeoning` | Dungeon content | placeholder (roadmap) |
| `PvPing` | Battlegrounds/arena/world PvP | placeholder (roadmap) |

`BotMgr::GetBotGoal(Player*)` returns the **persisted** goal, stored per character in
`characters.character_bot_goal` (`guid`, `goal`;
`sql/updates/characters/master/2026_09_24_00_characters.sql`). `BotMgr` caches it (`_botGoals`),
loads on login (`LoadBotGoal`), writes back via `SetBotGoalByName`/`SaveBotGoal`. No stored goal ->
the level-derived default (`Leveling` below `sWorld->getIntConfig(CONFIG_MAX_PLAYER_LEVEL)`, else
`None`), persisted on the next login, so row and `state goal` agree across restarts; `Leveling` reads
as `None` at max level. `BotAI::UpdateAI()` consults the goal each tick.

`.bots goal <botname> <goal>` sets and persists it (works offline; accepts `none`,
`leveling`/`level`, `raiding`/`raid`, `dungeoning`/`dungeon`, `pvping`/`pvp`); a logged-in bot's cache
updates too, so `state goal` answers without a relog. RBAC 1005 (`RBAC_PERM_COMMAND_BOTS_GOAL`,
`sql/updates/auth/master/2026_09_24_00_auth.sql` -> role 192 = GM level 3).

**`state goal` chat command.** Bots never receive packets, so cannot process client chat.
`WorldSession::HandleChatMessage` (party + raid branches,
`src/server/game/Handlers/ChatHandler.cpp`) calls `sBotMgr->HandleGroupChat(sender, group, msg)` after
broadcasting. `HandleGroupChat` ignores every message except exactly `state goal` (trimmed,
case-insensitive), walks the group, picks live bot sessions (`WorldSession::IsBotSession()` +
`BotMgr::IsBotLoggedIn`) and broadcasts a line **as that bot** in the arriving channel
(`CHAT_MSG_PARTY`/`CHAT_MSG_RAID`) reading `My current goal is <goal>.` Only bots grouped with the
speaker answer; `.bots list` also prints each bot's goal.

### Questing strategy (M1 + M2, 2026-09-24)

Patch 0009 adds `BotGoal::Questing` and a `BotQuestMgr` controller walking a hard-coded server-side
route (M1); full design and roadmap in
[`docs/bot-questing-strategy.md`](../../../docs/bot-questing-strategy.md).

- **RestedXP (`RXPGuides`)** and **Zygor (`ZygorGuidesViewer`)** ship with the client as optimized
  leveling routes; their ids resolve against this server's `world` DB.
- Guides are **licensed content**, so only our tooling is committed: `tools/guide-compiler/`
  (`compile_guides.py`) parses both, resolves faction/level bands, emits
  `routes.jsonl`/`routes.sql` + DB coverage; `build/guide-routes/` is git-ignored, never
  redistributed.
- **Guides give the route, the server DB gives the mechanics**: offline compiler -> `bot_guide*`
  tables -> `BotQuestMgr` + `BotGoal::Questing` state machine (`SELECT -> MOVE -> INTERACT -> FIGHT -> LOOT -> TURNIN`, skip-if-done, grinding fallback);
  accept/turn-in use the real quest-giver handlers via synthetic packets, coordinates resolve
  server-side (`DB2Manager::Zone2MapCoordinates`).
- Milestones: **M0** compiler/schema -> **M1** hand-authored Northshire route -> **M2**
  compiler-driven racial-start route -> **M3** generic objective engine + fallback -> **M4**
  travel/class combat -> **M5** group/multibox -> **M6** endgame + raiding/dungeoning/pvping goals.
- **M1 (patch 0009):** `BotQuestMgr` drives the real quest-giver handlers with synthetic packets
  (`CMSG_QUEST_GIVER_ACCEPT_QUEST` / `CMSG_QUEST_GIVER_CHOOSE_REWARD`), moves with `MotionMaster`,
  faces targets (`SetInFront`); the hard-coded Northshire route is 28766 -> 28774.
  `Bot.Questing.Enabled` gates it; `.bots goal <name> questing` (alias `quest`) selects it.
- **M2 (patch 0010):** the Zygor compiler output (841 guides / 147,862 steps then; **645 guides**
  now after a re-import collapsed variant keys, and since patch 0064 every one is selectable) is
  imported into `characters.bot_guide_step` by
  `local_sql_fixes/characters/2026_09_24_01_..._bot_guide_step.sql` + `...02_..._bot_guide_map.sql`
  (tables + race/class/level -> guide mapping). `BotGuideMgr` loads them, `BotQuestMgr` executes the
  route via the real handlers, skipping untakeable class/race variants. Live: Botwarrior ran
  `Human Starter` through 28766/28774/28789/28797/28813/28823 (level 3->4).
- **Core discovery (0009):** socket-less bot sessions never send
  `CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE`, so the client time-sync queue stays empty and
  `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` is unset - `Player::CanNeverSee` then returns
  `true` for **every** object, so a bot could path to a creature but never select or attack it.
  `WorldSession::HandlePlayerLogin` sets the flag for `IsBotSession()`.
- **Route history (item 485, `bot_route_history`, characters DB):** one row per guide-route exit,
  written async by `BotQuestMgr::WriteRouteExit`. `exit_reason`: `next_chain` (Zygor `next`),
  `reselect` (no successor, another guide chosen), `park` (nothing fits), `fatal_leave` (item 118),
  `travel_reselect` (cross-map arrival re-selected an on-map guide), `logout` (`StopBot`),
  `goal_change` (queued by `OnGoalChange`, written on the bot's tick by `ConsumeGoalChange`).
  `xp_*` = total XP across levels; `active_ms` = wall time on the route minus `travel_ms`;
  `steps_skipped` = steps passed minus `Advance()` calls. At login `EnsureStarted` seeds
  `FinishedRoutes` from the `reselect`/`park` rows, so a *fresh* selection skips guides finished in
  earlier sessions (a resumed cursor still wins). Rank guides:
  ```sql
  SELECT route_key, COUNT(*) n, ROUND(SUM(active_ms)/3.6e6,3) h, SUM(deaths) d,
         ROUND((SUM(xp_exit)-SUM(xp_entry))/GREATEST(SUM(active_ms)/3.6e6,0.001)) xp_per_h
  FROM bot_route_history WHERE exit_reason <> 'goal_change' GROUP BY route_key
  HAVING h >= 0.5 ORDER BY xp_per_h DESC;
  ```
  The `HAVING` floor matters: a route with seconds of `active_ms` divides into millions of xp/h.
  Full notes: `docs/evidence/routehist485/NOTES.md` in the `bots` tree.

### Dungeon guides (item 49's guide slice, patches 0190-0197)

The Zygor **dungeon** bodies (`Dungeon Guides\...`, parsed from every guide file, not a
`Dungeons`-only one) compile into the same `bot_guide_step` table behind a new
`bot_dungeon_guide(instance_map, source, guide)` key, plus the dungeon-only columns
(`instance_map`, `floor`, `world_x/world_y` resolved from the `|goto` percentage through the client's
`UiMapAssignment`, `arrive_radius`, `role`, `tip`, `outcome_id`, `guide_text`). `BotGuideMgr` loads a
guide by the *instance map* the party stands on, not by the leveling route; `BotDungeonMgr` drives it.

Data contract, when the compiler is next touched:

- **A boss row's `npc_id` is resolved from its name where Zygor names none.** `kill 1 X##7079` carries
  the entry verbatim, but the outcome line `Defeat X |scenariogoal 24959` carries none and a
  summon-only event boss (Gnomeregan's `Grubbis`, 7361) has no id-bearing line at all. A NULL `npc_id`
  makes the row un-killable (`BotDungeonMgr::GuideStepDone` kill-gates only through
  `run.GuideKilled` + `step.NpcId`), so `resolve_dungeon_npc_ids` fills it: a name exactly one
  `creature_template` entry carries wins (Grubbis), a name several carry is decided by its spawn on the
  instance map (`Hogger` 448 Elwynn / 46254 Stockade), anything still ambiguous is left NULL and named
  in `coverage.txt` rather than guessed at.
- **`guide_text` is the guide's own words** - directives stripped (`|q`, `|goto`, `|only if`,
  `|scenariogoal`, `|grouprole`, colour codes), a kill line's leading count and `##` suffix removed,
  a tactic line's `|tip` payload. It is what the run's chat says. Leave prose numbers alone (`Phase 2`,
  `WAVE 3`): the count strip is limited to the acquisition verbs.
- **A `click` row whose object does not resolve is not a step.** 417 of the 780 compiled dungeon
  `click` rows are Zygor's informational buttons (`Click here to skip Bael'Gar |confirm`); the runtime
  logs and steps over them (`IsUncompletableGuideStep`) instead of walking to the point and holding.
- The `(N step(s) of the guide's order followed so far)` number on a `walks the party to guide step …`
  line is `run.GuideKilled.size()` - it is the cheap oracle for "has any guide-named creature died".

Runtime policies that bite: `Bot.Dungeon.GuideChat` speaks the step and the role-addressed tactics
(one speaker per role, the tank is the voice); `Bot.Dungeon.GuideWalkTimeoutSeconds` bounds a step
with no progress; `Bot.Dungeon.MaxPackSize` decides which boss rooms can be opened at all (a room of
5 now opens at the default 5, but a 6-14 creature room still refuses every pull - 21 984 pass-overs in
one run at the old default 3, and the boss's step then times out at 8 yd; the cluster, not the cap, is
roadmap item 206).
