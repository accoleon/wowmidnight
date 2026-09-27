# Follower Dungeons - what exists on this disk (investigated 2026-09-27)

**Question asked:** retail has Follower Dungeons / story mode - a full party of computer-controlled members
(e.g. The Rookery with `Baelgrim` as tank, `Captain Garrick` as another), plus an `ExtraActionButton` that decides
whether the AI leads (pulls) or the player does. Do `trinitycore` (ours), `stefalwow` or `Voidspark` implement AI for
those NPCs, and can it generalise to _any_ dungeon?

**Answer in one line:** the *feature* is fully present in this dataset as **client data** and **no tree implements any of
it** - but **Voidspark already contains a general, data-driven dungeon-driving engine** that generalises to any dungeon
by design, driving **player** bots - which is what our bots are. What *nobody* has is creature-side party AI.

## The data is all there; the server ignores it

| What | Evidence |
|---|---|
| `Difficulty.db2` id **205** = `Follower` (`InstanceType=1`, `FallbackDifficultyID=1`, 5 players); id **220** = `Story` (10) | read via `dev-tools/wowdb2` |
| **27** `LFGDungeons.db2` rows at `DifficultyID=205`, every one `CountTank=1 CountHealer=1 CountDamage=3` + `RequiredPlayerConditionId` - incl. `2653 'The Rookery'` (map 2648), City of Threads, **The Azure Vault**, The Stonevault, Magisters' Terrace | `LFGDungeonGroup` blocks read `Dragonflight Follower` / `Midnight Follower` / `Mists of Pandaria Follower` |
| `PlayerCondition.db2` strings: *"This dungeon is not currently available on Follower difficulty."*, *"Follower Temple of the Jade Serpent is not yet available."* | - |
| `GlobalStrings.db2`: `LFG_TYPE_FOLLOWER_DUNGEON`, `LFD_FOLLOWER_EXPLANATION`, `LFG_FOLLOWER_NAME_PREFIX`, `ERR_FOLLOWER_DUNGEON_INVALID_TRANSFER_REQUEST`, `ERR_FOLLOWER_DUNGEON_LIMIT_REACHED`; *"You've entered too many follower dungeons recently."* | - |
| **The server parses it and branches on none of it**: `LFGDungeonsEntry` carries `DifficultyID` + `CountTank/CountHealer/CountDamage`, and `LfgType` (`LFGMgr.h:75-83`) has no follower type, so the 27 rows look like ordinary `LFG_TYPE_DUNGEON` rows at a difficulty no code understands | `DB2Structure.h:2796` |
| **The NPCs are AI-less**: all **28** `creature_template` rows named `Baelgrim` (211859 … 230102) are `AIName='' ScriptName=''`; `Captain Garrick` 20+ rows blank except `149917` (`npc_healed_by_leader_alliance_beach`); 0 templates named `Dungeon Guide`. The Rookery's **93 static spawns on map 2648 are ordinary mobs** - no follower NPCs spawn statically | world DB, read-only |
| `ERR_FOLLOWER_DUNGEON_INVALID_TRANSFER_REQUEST` is **declared and never used** (`SharedDefines.h:8726`; 0 `.cpp` hits) | same in `stefalwow:8744` |

## Per tree

**`trinitycore` (ours).** `ScriptedFollowerAI` (`ScriptedFollowerAI.h:35`) is a **quest-escort** base
(`StartFollow(Player*, faction, quest)`), with exactly 3 users, all legacy quest followers (Ariok in Draenor, Tooga in
Tanaris, a Borean Tundra include). `npc_follower` does not exist (the only hit is Naxxramas' `NPC_FOLLOWER_WORSHIPPER`).
`Baelgrim` appears **nowhere in code** - only 11.x hotfix dialogue text. The Rookery has **no dungeon script at all**
(`scripts/KhazAlgar/` holds CityOfThreads, DarkflameCleft, NerubarPalace, TheStoneVault - no TheRookery). Our own bots are
`PlayerAI`-driven (`BotAI.h:26`) with follow-the-human / assist / hazard avoidance, and **an all-bot party's leader
deliberately holds position** (`BotAI.cpp:371-404`) - exactly the case a dungeon driver would have to replace.
`BotLfgMgr` is a Dungeon Finder *composition* controller (queue + 1/1/3 role fill), not dungeon-driving AI.

**`stefalwow`.** Byte-identical to ours on every follower-dungeon term, and it has **no `Bots/` tree at all**. It is not
the tree to mine for this.

**`Voidspark`** (`/home/accoleon/wowmidnight/Voidspark`, HEAD `cb13b0d29096`; a patch repo - `patches/0001-Port-
Playerbot-V2-to-TrinityCore-12.1.0.69404.patch`, extracted at `/tmp/vp_src/src/modules/PlayerbotV2`). **No follower or
creature-side AI whatsoever** (its one `Garrick` hit is a bot-name list row). But it has the **general engine**:

- `Bot/Dungeon/DungeonScript.h:7-10`: *"Generic dungeon logic (tank pulls IsDungeonBoss, DPS assists tank, healer keeps
  tank up, all interrupt + CC marked targets) clears 80%+ of dungeons without any per-dungeon override. Scripts are pure
  overrides for the bespoke 20%."*
- **Routes are data, not code**: `playerbot_dungeon_routes` keyed by `(map_id<<8)|difficulty`, injected generically and
  hot-reloadable (`.playerbot reloadroutes`) - *"the DB is the single route source - no script authors chains anymore"*
  (`DungeonScript.h:269-280`). 156 per-map `Scripts/*Script.cpp` files remain as *advice* overrides keyed by `map_id()`.
- **Group-level plan** (`PveGroupCoordinator.h:24-40`): one plan per group on the world thread every `kPlanIntervalMs` -
  main/off tank, an interrupt rotation (rank 0 kicks, rank 1 backs up, rest hold), soakers, healer focus, a synchronized
  kill target, spread slots. *"Human members are never ordered, but they OCCUPY duties."*
- **The pull is a rule**, not a script: `State_Idle.cpp:8060-8132` (`idle:tank_pull_next`, advice-gated, with callouts).
- **The leader policy**: `DungeonRunMode { Off, Active, Paused }` (`BotAI.h:573`), auto-armed when the bot holds the group
  leader in a dungeon, or via `/squadrun` - and it runs non-leader bots too when a human holds lead
  (`State_Idle.cpp:16158-16215`). This is the closest thing in any tree to "the AI leads vs the player leads".

## The `ExtraActionButton`

**Absent as a server concept in all three trees** - no opcode, no spell, no DB2 field, no handler. The only generic
primitive that exists is the action-bar override aura, `SPELL_AURA_OVERRIDE_ACTIONBAR_SPELLS = 332` /
`_TRIGGERED = 333` (`SpellAuraDefines.h:419-420`; 608 spells use 332 - druid forms, vehicles), which follower dungeons do
not use. The only trace of the feature in the whole dataset is the client keybind `BINDING_NAME_EXTRAACTIONBUTTON1`.
`[INFERENCE]` the retail client's button probably sends a CMSG the core has not named; unverifiable without the Blizzard
Interface source, which is not on this disk.

## Generalisation (the actual answer)

- **Ours: nothing generalises.** What a general driver needs is a *build backlog*: (1) a leader/run-mode flag on the bot
  AI, (2) a tank-pull rule with an eligibility filter, (3) a per-group planner publishing concrete duties, (4) DB-keyed
  per-map route chains, (5) an optional per-map advice table for spell/entry ids. **1-3 are code written once; 4-5 are
  data per map** - the split Voidspark already proves works.
- **Voidspark already generalises by design** and is licence-compatible with our GPLv2 fork, so its *patterns* (not
  necessarily its code) are the shortest path for us.
- **Nobody generalises creature-side followers.** No tree has any NPC-party AI, and the creature templates retail uses
  for it are literally AI-less in this data - driving `Baelgrim`-style NPCs would be authoring, not porting.

**Next tree if this is ever picked up for real:** an 11.x+ fork that actually handles Follower Dungeons (look for a
`DifficultyID == 205` branch or a `LFG_TYPE_FOLLOWER_DUNGEON` LFG type), or the retail client's Interface source. Not
anything already on this disk.
