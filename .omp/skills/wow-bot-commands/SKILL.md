---
name: wow-bot-commands
description: `.bots` GM/console commands + RBAC ids, quest-defect triage ledger, party/raid invites; read when operating/debugging bots from the console.
---

### GM commands (`.bots`)

Patch 0002 added the `.bots` command file as `src/server/scripts/Commands/cs_bots.cpp`; **commit
`805a647d4b` (item 303, "the `.bots` command file moves into the framework's own directory") moved it
to `src/server/game/Bots/BotCommands.cpp`**, where `class bots_commandscript : public CommandScript`
and the `botsCommandTable` registered as `"bots"` now live. It is a TrinityCore `CommandScript` like
`.ahbot`/`.server` - bots at runtime without `Bot.Enabled` edits; fourteen RBAC permissions gate the verbs:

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
.bots list                                    # pool state (`active, 5 enabled of 9 rostered, 5 online`) + sessions (account, goal, rotation, frontier)
```

Names are case-insensitive (`normalizePlayerName`). `create` = **dedicated game account** under
`Bot.Test.Email`; `login` reuses `BotMgr::LoginBot`; `logout` **parks** the bot
(`character_bot_roster.enabled = 0`, session removed by `World::UpdateSessions()`, patch 0003) until
`.bots login`; `problems` = the ledger (patch 0039); `goal` persists to `character_bot_goal`
(patch 0008).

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

All fourteen link to role **192** (`administrator`) = level **3** (`SEC_ADMINISTRATOR`) via
`rbac_default_permissions`. Installed by `sql/updates/auth/master/` `2026_09_23_01_auth.sql`
(login/logout), `2026_09_23_02_auth.sql` (invite), `2026_09_23_03_auth.sql` (create/list),
`2026_09_24_00_auth.sql` (goal), `2026_09_25_00_auth.sql` (rotation), `2026_09_25_01_auth.sql`
(problems), `2026_09_25_02_auth.sql` (gear) and `2026_09_25_03_auth.sql` (teleport/position/save),
the auto-updater applies them; GM level 3 only.

### Quest-defect triage ledger (`bot_problematic_quests`, patch 0078)

Patch 0078 adds the triage **`Decision`** column (`VARCHAR(32) NOT NULL DEFAULT 'undecided'`,
`sql/updates/characters/master/2026_09_26_03_characters_bot_problem_decision.sql`);
`BotMgr::IsKnownProblemDecision` owns its vocabulary: `undecided` (default), `not_a_defect`,
`bot_gap`, `data_gap`, `route_artifact`, `needs_recheck`, `wont_fix`. `fixed` is separate, reserved
for a defect a shipped fix removed; a decision never touches it.

`.bots problems decide …` sets one (case-insensitive, canonical).
`.bots problems` prints the column + a `By decision:` summary beside `By reason:` (200-row cap):
`bot_gap 9; data_gap 12; needs_recheck 3; not_a_defect 7; route_artifact 97; undecided 72`. Open
after the 2026-09-26 pass: `route_artifact` 204, `undecided` 205, `data_gap` 24, `not_a_defect` 23,
`bot_gap` 20, `needs_recheck` 6. Rules:

* `no_drop_source` 2 / `no_starter` 34 -> fixed (fix shipped / relation exists).
* `not_takeable`-structural 22 -> patch 0067 gave it `quest_declined`.
* `prereq_missing` 106 -> prerequisite rewarded by >=1 character now.
* `quest_declined` 19 + four Exile's Reach condition-gated quests -> `not_a_defect`.
* live `reward_rejected`/`quest_item_missing` + `prereq_missing` with prerequisite COMPLETE -> `bot_gap`.
* live `prereq_missing` -> `route_artifact` (prereq incomplete, or none but obtainable).
* no-starter relations -> `data_gap` (stale) or `needs_recheck` (live).
* rest left `undecided`.

### Party/raid invites (`Bot.AcceptInvites`)

Patch 0004: bots answer group invites clientlessly (`/invite <botname>` in-game):

- `WorldSession::HandlePartyInviteOpcode` calls `sBotMgr->HandleBotGroupInvite(...)` after sending
  `SMSG_PARTY_INVITE` to the invited player.
- Socket-less bot sessions read `Bot.AcceptInvites`: `1` (default) feeds a synthetic
  `CMSG_PARTY_INVITE_RESPONSE` (`Accept = true`) through `HandlePartyInviteResponseOpcode` (joins the
  group); `0` calls `Player::UninviteFromGroup()`, dropping it (retryable).
- Only bot sessions (`IsBotSession()`); real players untouched.
- `.bots invite <botname>` (patch 0004) wraps a `PartyInviteClient` + `HandlePartyInviteOpcode` for
  the invoking player (group leader, group full, level checks), then accepts. In-game only
  (`Console::No`).

### Dungeon Finder and the character's Chromie Time era (item 257)

A character in Chromie Time may only queue the expansions its era's mask covers: `LFGMgr::GetLockedDungeons`
marks every dungeon outside it `LFG_LOCKSTATUS_HAS_RESTRICTION`, the client greys it out, and the dungeon
list "will not accept a selection" - with no other symptom. The fix is an era whose record mask includes
the dungeon's expansion, then a relog (`/camp`) so the client rebuilds the list:

```
.chromietime list                     # the timeline records + masks this client ships
.chromietime cata                     # set it on the selected player; `off` leaves the timeline
.bots chromietime <botname> cata      # same for a bot / pool character (RBAC 1013)
```

An era's coverage is its `ExpansionMask` (`chromietime list` prints it): in this client the Cataclysm
record (id 5, `0x009`) is the **only** record carrying the Classic bit, so a Classic dungeon needs `cata`
- `classic` is not a shipped record. `.chromietime` (RBAC 1012) is level-3 GM only. The worldserver also
logs the reason: when a real player's lock list is built and their era locks dungeons, an INFO line on the
`lfg` logger names the player, the era and the locked dungeons, and points at `.chromietime list` for the
timeline that covers the dungeon you want.
