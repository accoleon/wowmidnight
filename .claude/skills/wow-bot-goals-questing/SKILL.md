---
name: wow-bot-goals-questing
description: "`BotGoal` goals, guide-route questing (Zygor/RXP compiler, `bot_guide_step`, route history) and dungeon guides. Read when changing bot goal routing, questing behaviour or the guide data."
---

### Bot goals (`BotGoal`)

Every bot pursues one **overarching goal** (`enum class BotGoal`, `src/server/game/Bots/BotMgr.h`) that
decides what its AI does; `BotAI::UpdateAI()` consults it each tick. The enum is the source of truth:

- `None` — idle (e.g. max level, until another goal is selected).
- `Leveling` — gain experience; follows the group leader.
- `Raiding`, `PvPing` — selectable, with no dedicated activity.
- `Dungeoning` — dungeon content, driven by `BotInstanceController` (see "Dungeon guides").
- `Questing` — the guide-route controller `BotQuestMgr`, gated by `Bot.Questing.Enabled`.
- `Archaeology` — the dig loop (`BotArchaeologyMgr`).

`BotMgr::GetBotGoal(Player*)` returns the **persisted** goal, stored per character in
`characters.character_bot_goal` (`guid`, `goal`). `BotMgr` caches it (`_botGoals`), loads on login
(`LoadBotGoal`), writes back via `SetBotGoalByName`/`SaveBotGoal`. No stored goal -> the level-derived
default (`Leveling` below `CONFIG_MAX_PLAYER_LEVEL`, else `None`), persisted on the next login.

`.bots goal <botname> <goal>` sets and persists it (works offline; a logged-in bot's cache updates too).
The accepted names and aliases are `ParseBotGoal` in `BotMgr.cpp` (`level`, `raid`, `dungeon(s)`, `pvp`,
`quest`, `arch`, ...). Permission: `BotRbac.h`.

**`state goal` chat command.** Bots never receive packets, so cannot process client chat.
`WorldSession::HandleChatMessage` (party + raid branches,
`src/server/game/Handlers/ChatHandler.cpp`) calls `sBotMgr->HandleGroupChat(sender, group, msg)` after
broadcasting. `HandleGroupChat` ignores every message except exactly `state goal` (trimmed,
case-insensitive), walks the group, picks live bot sessions (`WorldSession::IsBotSession()` +
`BotMgr::IsBotLoggedIn`) and broadcasts a line **as that bot** in the arriving channel
(`CHAT_MSG_PARTY`/`CHAT_MSG_RAID`) reading `My current goal is <goal>.` Only bots grouped with the
speaker answer; `.bots list` also prints each bot's goal.

### Guide-route questing

`BotGoal::Questing` and `BotQuestMgr` walk a guide route; the design is
[`docs/bot-questing-strategy.md`](../../../docs/bot-questing-strategy.md) and the Zygor step-line
vocabulary is [`docs/zygor-directives.md`](../../../docs/zygor-directives.md). **Before fixing a quest
defect**, research it (`third-party-cores/`, the questing addons, Questie, TrinityCore upstream): the
`wow-roadmap` skill's "Research before design".

- **RestedXP (`RXPGuides`)** and **Zygor (`ZygorGuidesViewer`)** ship with the client as optimized
  leveling routes; their ids resolve against this server's `world` DB.
- Guides are **licensed content**, so only our tooling is committed: `tools/guide-compiler/`
  (`compile_guides.py`) parses both, resolves faction/level bands, emits
  `routes.jsonl`/`routes.sql` + DB coverage; `build/guide-routes/` is git-ignored, never
  redistributed.
- **Guides give the route, the server DB gives the mechanics**: offline compiler -> `bot_guide*`
  tables (`bot_guide_step`, `bot_guide_map`, `bot_guide_next`) -> `BotGuideMgr` loads them ->
  `BotQuestMgr` state machine (`SELECT -> MOVE -> INTERACT -> FIGHT -> LOOT -> TURNIN`, skip-if-done,
  grinding fallback). Accept/turn-in use the real quest-giver handlers via synthetic packets
  (`CMSG_QUEST_GIVER_ACCEPT_QUEST` / `CMSG_QUEST_GIVER_CHOOSE_REWARD`), movement uses `MotionMaster`,
  coordinates resolve server-side (`DB2Manager::Zone2MapCoordinates`); untakeable class/race variants
  are skipped. `.bots goal <name> questing` selects it.
- **Socket-less sessions need the transport-time flag.** They never send
  `CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE`, so the time-sync queue stays empty and
  `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` would stay unset - `Player::CanNeverSee` then
  returns `true` for **every** object and a bot paths to a creature but never selects or attacks it.
  `WorldSession::HandlePlayerLogin` sets the flag for `IsBotSession()`; keep that.
- **Route history (`bot_route_history`, characters DB):** one row per guide-route exit, written async by
  `BotQuestMgr::WriteRouteExit`. `exit_reason`: `next_chain` (Zygor `next`), `reselect` (no successor,
  another guide chosen), `park` (nothing fits), `fatal_leave`, `travel_reselect` (cross-map arrival
  re-selected an on-map guide), `logout` (`StopBot`), `goal_change` (queued by `OnGoalChange`, written on
  the bot's tick by `ConsumeGoalChange`). `xp_*` = total XP across levels; `active_ms` = wall time on the
  route minus `travel_ms`; `xp_travel` = the part of `xp_exit - xp_entry` earned while a trip was active
  (not the guide's); `steps_skipped` = steps passed minus `Advance()` calls. At login `EnsureStarted`
  seeds `FinishedRoutes` from the `reselect`/`park` rows, so a *fresh* selection skips guides finished in
  earlier sessions (a resumed cursor still wins). Rank guides:
  ```sql
  SELECT route_key, COUNT(*) n, ROUND(SUM(active_ms)/3.6e6,3) h, SUM(deaths) d,
         ROUND((SUM(xp_exit)-SUM(xp_entry)-SUM(xp_travel))/GREATEST(SUM(active_ms)/3.6e6,0.001)) xp_per_h
  FROM bot_route_history WHERE exit_reason <> 'goal_change' GROUP BY route_key
  HAVING h >= 0.5 ORDER BY xp_per_h DESC;
  ```
  The `HAVING` floor matters: a route with seconds of `active_ms` divides into millions of xp/h.
  Which of two routes levels faster is measured with `tools/bot-race/bot-race`; a route's own XP and time are its
  `bot_route_history` rows.

### Dungeon guides

A dungeon with a native guide (`dungeon_guides/<dungeon>.guide`, grammar in `tools/dungeon-guide/README.md`) uses
it in place of the Zygor guide for its instance map; its `encounter` blocks hold the policy the bots fight each
boss by, and a raid's file (`raid NAME`) holds encounter blocks only. The Zygor dungeon bodies below serve a
dungeon without one.

The Zygor **dungeon** bodies (`Dungeon Guides\...`, parsed from every guide file, not a
`Dungeons`-only one) compile into the same `bot_guide_step` table behind a
`bot_dungeon_guide(instance_map, source, guide)` key, plus the dungeon-only columns
(`instance_map`, `floor`, `world_x/world_y` resolved from the `|goto` percentage through the client's
`UiMapAssignment`, `arrive_radius`, `role`, `tip`, `outcome_id`, `guide_text`). `BotGuideMgr` loads a
guide by the *instance map* the party stands on, not by the leveling route; `BotInstanceController` drives it.

Data contract for the compiler:

- **A boss row's `npc_id` is resolved from its name where Zygor names none.** `kill 1 X##<npc>` carries
  the entry verbatim, but the outcome line `Defeat X |scenariogoal <id>` carries none and a
  summon-only event boss has no id-bearing line at all. A NULL `npc_id` makes the row un-killable
  (`BotGuideWalkOrders::GuideStepDone` kill-gates only through `run.GuideKilled` + `step.NpcId`), so
  `resolve_dungeon_npc_ids` fills it: a name exactly one `creature_template` entry carries wins, a name
  several carry is decided by its spawn on the instance map, anything still ambiguous is left NULL and
  named in `coverage.txt` rather than guessed at.
- **`guide_text` is the guide's own words** - directives stripped (`|q`, `|goto`, `|only if`,
  `|scenariogoal`, `|grouprole`, colour codes), a kill line's leading count and `##` suffix removed,
  a tactic line's `|tip` payload. It is what the run's chat says. Prose numbers stay (`Phase 2`,
  `WAVE 3`): the count strip is limited to the acquisition verbs.
- **A `click` row whose object does not resolve is not a step.** Many compiled dungeon `click` rows are
  Zygor's informational buttons (`Click here to skip Bael'Gar |confirm`); the runtime logs and steps over
  them (`IsUncompletableGuideStep`) instead of walking to the point and holding.
- The `(N step(s) of the guide's order followed so far)` number on a `walks the party to guide step …`
  line is `run.GuideKilled.size()` - the cheap oracle for "has any guide-named creature died".

Runtime policies that bite: `Bot.Dungeon.GuideChat` speaks the step and the role-addressed tactics
(one speaker per role, the tank is the voice); `Bot.Dungeon.GuideWalkTimeoutSeconds` bounds a step
with no progress; `Bot.Dungeon.MaxPackSize` decides which boss rooms can be opened at all (a room with
more creatures than the cap refuses every pull, and the boss's step then times out short of the boss).
