---
name: wow-bot-commands
description: "`.bots` GM/console commands and where their RBAC ids live, the quest-defect triage ledger, party/raid invites and the Chromie Time era; read when operating/debugging bots from the console."
---

### GM commands (`.bots`)

`.bots` is a TrinityCore `CommandScript` (`class bots_commandscript`, `botsCommandTable` in
`trinitycore/src/server/game/Bots/BotCommands.cpp`) - bots at runtime without `Bot.Enabled` edits. The
command table in that file is the verb list; `.help bots` prints it in game or on the console. Verbs
are grouped into sub-tables (roster/pool, goal/rotation/gear, teleport/position/save, simulation).

Behaviour that is not obvious from the table:

- Names are case-insensitive (`normalizePlayerName`).
- `create` makes a **dedicated game account** under `Bot.Test.Email`; `login` reuses `BotMgr::LoginBot`.
- `logout` **parks** the bot (`character_bot_roster.enabled = 0`, session removed by
  `World::UpdateSessions()`) until `.bots login`. On an offline roster bot it parks the row too and
  replies `Bot '<name>' was already offline; it is parked ...`.
- `mode <botname> [auto|staged]` (RBAC 1026) sets the bot's pool mode (`character_bot_roster.mode`);
  with no mode it prints it: `Bot '<name>' mode: staged.` / `mode: auto.`. A **staged** bot (a test's or
  an agent's) is outside `Bot.AutoLogin.Max`: the pool never counts, caps or sweeps it, and logs it in
  (again) only while its row is enabled and no guide stop keeps it out. `auto` is the pool's own bot.
- `delete <botname>` erases a **roster** bot (a non-roster character is refused; `.character erase` is the
  player path): the character, every bot row keyed by its guid (`character_bot_*`, `bot_daring`,
  `bot_stopped`, `bot_level_history`, `bot_route_history`, `bot_fight*`) and its pool entry; the game
  account stays for the next bot created. An online bot is logged out without a save and erased a few
  seconds later, once its session is gone; the
  `Bot '<name>' (...) deleted (.bots delete)` line in `Bots.log` confirms it. Use it instead of SQL.
- `goal` persists to `character_bot_goal` (`wow-bot-goals-questing`); `rotation` persists to
  `character_bot_rotation`.
- `teleport` on an online bot teleports it; on a parked bot it writes the row. `position` reads the live
  position for an online bot; `save` flushes the character row so a DB read is trustworthy.
- `invite` runs from the console too; there the leader is the second argument.
- `lfg join <character> <dungeonId> [tank|healer|damage]` queues an online player character (the client's own or a
  self-bot's; a bot the framework drives is refused) for one LFGDungeons id - a dungeon, a random entry or a raid
  finder wing - through `LFGMgr::JoinLfg`, with the role named or the active specialization's role. The reply is
  `LFG join ok: ...` or `LFG join refused: ...: <LfgJoinResult name> (<code>)` plus one line per member lock
  (`locked by LFG_LOCKSTATUS_TOO_LOW_GEAR_SCORE (4), required item level 273, current 208.7`). `lfg leave
  <character>` takes it, or the group it leads, out of the queue, role check or proposal. `help bots
  teleport|invite|lfg join` print the argument order.
- `guide stage <bot> <step_order> [guideKey]` puts an online questing bot on a guide step: it resets the
  in-memory route state (`BotQuestMgr::StageAtStep`), then saves the cursor. The key defaults to the bot's
  current route. With `quest <bot> add|complete|reward|remove <questId>` (`.quest`'s sequence on a named
  online bot; `reward` also adds and completes a quest the bot lacks) it is the GM staging for a slice test.
- `gear <bot|all> provision [tank|healer|dps] [normal|heroic|mythic|mplus <N>|raid]`
  (`BotGearMgr::ProvisionOnCommand`) equips a whole set for the bot's spec, or for the spec the role resolves
  to, and prints the equipped average item level. A context word generates each piece as a drop of that
  ItemContext (`ItemBonusMgr::GetBonusListsForItem`), at the current season's upgrade track for it
  (`mplus <N>`: the keystone level's track), and never picks a PvP item (a bonus list of type
  `ITEM_BONUS_PVP_ITEM_LEVEL_BASE`). Without one, it is the level-band set capped by
  `Bot.AutoGear.RoleSets.MaxQuality`. A worn piece of at least the pick's item level is kept, so a second pass
  equips nothing; a bot a `GearChangeBlocker` holds (combat, stunned, charmed, casting, channeling) is refused
  with the reason. `gear <bot>` alone reports what the bot carries, `gear all` the average per level band.
- `give <bot> <itemId> [count] [context]` stores an item through `Player::StoreNewItem`, as `.additem` does; a
  context creates it with that ItemContext's bonus lists, as a real drop.

### Stage named bots (a slice party)

A test's named set is staged from a stage file (the `wow-bot-staging` skill). Its bots are pool mode
`staged`, outside the pool's slots, and its `party`/`raid` block forms the group. The roster recipe below
is for a set of the pool's own existing bots.

The pool keeps the first `TargetOnline() = min(Bot.AutoLogin.Max, enabled roster rows)` **enabled** roster
bots online **in guid order** (`BotPoolMgr` reconcile every 5 s, roster re-read every 30 s); `Max = 0` means
no cap, and `Min = 0` with `Max = 0` turns the pool off. `.bots login <name>` only sets `enabled = 1`, so a bot
whose guid is past the first `Max` enabled rows is logged straight out again (`online beyond
Bot.AutoLogin.Max`). `Min` only *creates* characters, at startup, until that many rows are enabled. So a
named set is staged through the roster, not through `.bots login`. `tools/observe/observe <target> pool`
prints this arithmetic for a running stack: the slots, how many of them stopped bots hold (by kind and
reason), the bots outside the slots (beyond `Max`, staged) and one line per stopped bot; `observe snapshot`
and `./stack.sh live` carry the same lines under the bot count. To stage a named set:

1. `Bot.AutoLogin.Min = 0` and `Bot.AutoLogin.Max = N` (the set size) in the slice's
   `configs/bots.d/bots.conf`, then `tools/observe/observe <slice> console "reload config"` - the pool
   resizes without a restart, on its next roster re-read (up to 30 s; `Bot pool resized: ...` in the
   fresh `Bots.log`: a config reload also rolls the log files).
2. `.bots goal <bot> none` for each bot of the set (an offline bot works too). A questing bot hits guide
   stops (`bot_stopped`), and a stopped bot goes offline until `.bots resume` and keeps its pool slot, so
   no other bot replaces it. `party` leaves goals alone; the queue's candidate filter ignores the goal.
3. `./stack.sh party <slice> A,B,C,D,E` - refuses a name that is not a roster bot, one stopped on a guide
   step (`bot_stopped`; `.bots resume` it first) and a running `Max` below the set; then
   `UPDATE character_bot_roster SET enabled = IF(guid IN (<set>), 1, 0)`, prints each bot's predicted seat,
   and waits until `.bots list` shows exactly the set in world twice 40 s apart; a bot of the set that
   hits a guide stop during the wait ends it with the stop's reason.
4. **Guid order decides the seats.** The all-bot queue (`QueueWithoutPlayer`) and a bot party's own role
   check seat members in guid order, each taking the first of tank -> healer -> damage its **class** can
   fill (`TakePartySlot`; every ChrSpecialization role of the class, not its active spec). A paladin, monk
   or druid with the lowest guid tanks even when the test wants it healing: pick the set so the guid order
   lands the roles you want. A dead, battleground or dungeon-locked bot (level, Chromie Time era) is
   skipped and the seats below it shift.
5. **No restart once queued.** A restart empties the finder's queue and the bots' party, and with `Min > 0`
   creates enabled bots up to Min. Change the queue's behaviour with `Bot.Dungeon.*` in the same
   `bots.conf` + `reload config` instead: those keys are read at each use, not cached at startup.

RBAC permission ids are defined in `BotRbac.h` (appended at 1000+) and every one is linked to role
**192** (`administrator`, level 3 `SEC_ADMINISTRATOR`) by a `sql/updates/auth/master/` migration the
auto-updater applies; GM level 3 only.

### Quest-defect triage ledger (`bot_problematic_quests`)

The table carries a triage **`Decision`** column (`VARCHAR(32) NOT NULL DEFAULT 'undecided'`);
`BotMgr::IsKnownProblemDecision` owns its vocabulary: `undecided` (default), `not_a_defect`,
`bot_gap`, `data_gap`, `route_artifact`, `needs_recheck`, `wont_fix`. `fixed` is separate, reserved
for a defect a shipped fix removed; a decision never touches it.

`.bots problems [open|fixed] [<limit>]` prints the column + a `By decision:` summary beside `By reason:`
(200-row cap); `.bots problems fix <questId> <reason>` marks a defect fixed;
`.bots problems decide <questId> <reason> <decision>` sets one (case-insensitive, canonical). Triage rules:

* `no_drop_source` / `no_starter` -> `fixed` once the fix shipped / the relation exists.
* `not_takeable` that is structural -> `quest_declined`; `quest_declined` and condition-gated quests -> `not_a_defect`.
* `prereq_missing` -> fixed when a character has rewarded the prerequisite.
* live `reward_rejected`/`quest_item_missing`, and `prereq_missing` with the prerequisite COMPLETE -> `bot_gap`.
* live `prereq_missing` (prerequisite incomplete, or none but obtainable) -> `route_artifact`.
* no-starter relations -> `data_gap` (stale) or `needs_recheck` (live).
* the rest stay `undecided`.

### Party/raid invites (`Bot.AcceptInvites`)

Bots answer group invites clientlessly (`/invite <botname>` in-game):

- `WorldSession::HandlePartyInviteOpcode` calls `sBotMgr->HandleBotGroupInvite(...)` after sending
  `SMSG_PARTY_INVITE` to the invited player.
- Socket-less bot sessions read `Bot.AcceptInvites`: `1` (default) feeds a synthetic
  `CMSG_PARTY_INVITE_RESPONSE` (`Accept = true`) through `HandlePartyInviteResponseOpcode` (joins the
  group); `0` calls `Player::UninviteFromGroup()`, dropping it (retryable).
- Only bot sessions (`IsBotSession()`); real players untouched.
- `.bots invite <botname>` wraps a `PartyInviteClient` + `HandlePartyInviteOpcode` for
  the invoking player (group leader, group full, level checks), then accepts. In-game only
  (`Console::No`).

### Dungeon Finder and the character's Chromie Time era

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
