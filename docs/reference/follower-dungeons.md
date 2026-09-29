# Follower Dungeons - what exists on this disk (investigated 2026-09-27)

**Question.** Does `trinitycore` (ours), `stefalwow` or `Voidspark` implement AI for retail's Follower Dungeons / story
mode (party of computer-controlled members - Rookery's `Baelgrim` tank, `Captain Garrick` another - plus an
`ExtraActionButton` picking AI-led (pull) vs player-led), and does it generalise to _any_ dungeon?

**Answer.** Client data carries it; no tree implements it, but **Voidspark has a general,
data-driven dungeon-driving engine** - any dungeon, by design, driving **player** bots (ours); the `ExtraActionButton`
is absent server-side (only trace: keybind `BINDING_NAME_EXTRAACTIONBUTTON1`).

## The data is all there; the server ignores it

- `Difficulty.db2` **205**=`Follower` (`InstanceType=1`, `FallbackDifficultyID=1`, 5 players), **220**=`Story` (10), via
  `dev-tools/wowdb2`.
- **27** `LFGDungeons.db2` rows at `DifficultyID=205`, all `CountTank=1 CountHealer=1 CountDamage=3` +
  `RequiredPlayerConditionId`: `2653 'The Rookery'` (map 2648), City of Threads, The Azure Vault, The Stonevault,
  Magisters' Terrace; `LFGDungeonGroup` groups `Dragonflight Follower` / `Midnight Follower` / `Mists of Pandaria
  Follower`.
- `GlobalStrings.db2`: `LFG_TYPE_FOLLOWER_DUNGEON`, `LFD_FOLLOWER_EXPLANATION`, `LFG_FOLLOWER_NAME_PREFIX`,
  `ERR_FOLLOWER_DUNGEON_INVALID_TRANSFER_REQUEST`, `ERR_FOLLOWER_DUNGEON_LIMIT_REACHED`; *"You've entered too many
  follower dungeons recently."*
- Parsed, no branch: `LFGDungeonsEntry` carries `DifficultyID` + `CountTank/CountHealer/CountDamage`; `LfgType`
  (`LFGMgr.h:75-83`) has no follower type, so the 27 rows are plain `LFG_TYPE_DUNGEON` at an unimplemented difficulty
  (`DB2Structure.h:2796`).
- NPCs AI-less: all **28** `creature_template` `Baelgrim` rows (211859 … 230102) are `AIName='' ScriptName=''`;
  `Captain Garrick` 20+ rows blank except `149917` (`npc_healed_by_leader_alliance_beach`); 0 `Dungeon Guide` templates;
  Rookery's **93 static spawns on map 2648** ordinary mobs (world DB).
- `ERR_FOLLOWER_DUNGEON_INVALID_TRANSFER_REQUEST` declared, unused (`SharedDefines.h:8726`; 0 `.cpp` hits; same in
  `stefalwow:8744`).

## Per tree

`trinitycore` (ours): `ScriptedFollowerAI` (`ScriptedFollowerAI.h:35`) = quest-escort base
(`StartFollow(Player*, faction, quest)`), 3 legacy users: Ariok/Draenor, Tooga/Tanaris, Borean Tundra; no
`npc_follower` (only Naxxramas' `NPC_FOLLOWER_WORSHIPPER`). `Baelgrim` nowhere in code (11.x hotfix dialogue only).
Rookery: no dungeon script (`scripts/KhazAlgar/`: CityOfThreads, DarkflameCleft, NerubarPalace, TheStoneVault). Bots
`PlayerAI`-driven (`BotAI.h:26`: follow-the-human / assist / hazard avoidance); an all-bot party's leader holds position
(`BotAI.cpp:371-404`), which a driver must replace. `BotLfgMgr` = Dungeon Finder composition controller
(queue + 1/1/3 role fill), not a driver.

`stefalwow`: byte-identical on all follower-dungeon terms, no `Bots/` tree - not a source.

`Voidspark` (the moved checkout: `third-party-cores/Voidspark`, HEAD `cb13b0d29096`; patch repo -
`patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch`, extracted
`/tmp/vp_src/src/modules/PlayerbotV2`): no follower/creature-side AI (`Garrick` hit = a bot-name row), but a general
engine:

- `Bot/Dungeon/DungeonScript.h:7-10`: *"Generic dungeon logic (tank pulls IsDungeonBoss, DPS assists tank, healer keeps
  tank up, all interrupt + CC marked targets) clears 80%+ of dungeons without any per-dungeon override. Scripts are pure
  overrides for the bespoke 20%."*
- Routes = data: `playerbot_dungeon_routes` keyed by `(map_id<<8)|difficulty`, generic, hot-reloadable
  (`.playerbot reloadroutes`): *"the DB is the single route source - no script authors chains anymore"*
  (`DungeonScript.h:269-280`); 156 per-map `Scripts/*Script.cpp` advice overrides keyed by `map_id()`.
- Group plan (`PveGroupCoordinator.h:24-40`): one plan/group on the world thread per `kPlanIntervalMs`; main/off tank,
  interrupt rotation (rank 0 kicks, rank 1 backs up, rest hold), soakers, healer focus, synchronized kill target, spread
  slots. *"Human members are never ordered, but they OCCUPY duties."*
- Pull = a rule: `State_Idle.cpp:8060-8132` (`idle:tank_pull_next`, advice-gated, with callouts).
- Leader policy `DungeonRunMode { Off, Active, Paused }` (`BotAI.h:573`), auto-armed off the group leader in a dungeon
  or `/squadrun`; runs non-leader bots under a human lead (`State_Idle.cpp:16158-16215`) - closest in any tree to "the
  AI leads vs the player leads".

## Generalisation (the actual answer)

- Ours: nothing generalises. A general driver needs a build backlog: (1) leader/run-mode flag on the bot AI, (2)
  tank-pull rule with an eligibility filter, (3) per-group planner publishing concrete duties, (4) DB-keyed per-map route
  chains, (5) optional per-map advice table for spell/entry ids. 1-3 = code once; 4-5 = data per map (Voidspark proves
  the split).
- Voidspark generalises by design, licence-compatible with our GPLv2 fork: its patterns (not necessarily its code) are
  our shortest path.
- Nobody generalises creature-side followers: no NPC-party AI in any tree, and retail's templates for it are AI-less
  here - driving `Baelgrim`-style NPCs is authoring, not porting.

**Next tree if picked up:** an 11.x+ fork handling Follower Dungeons (a `DifficultyID == 205` branch or a
`LFG_TYPE_FOLLOWER_DUNGEON` LFG type), or the retail client's Interface source - not on this disk.
