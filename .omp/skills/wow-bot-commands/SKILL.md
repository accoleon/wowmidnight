---
name: wow-bot-commands
description: The GM/console `.bots` command reference and its RBAC table, the quest-defect triage ledger and party/raid invite handling. Read when operating or debugging bots from the console.
---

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

