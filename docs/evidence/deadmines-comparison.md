# Deadmines: our player-bot framework vs stefalwow's FollowshipBots

2026-10-04. Two live runs, one per bot system, on Deadmines (map 36, 5-man normal), with the same
client build (12.1.0.69933) and the same in-dungeon cap (30 minutes). Sides:

- **Ours** — branch `slice/deadmines-30b` (`docs/evidence/deadmines-run30b/EVIDENCE.md`, commit
  `25400a6c90`), on our core (`bots` @ `27b67ddceb`), a real player character led by an agent plus
  four player-bots filled by the LFG manager.
- **FSB** — the standalone stefalwow stack (`docker/Dockerfile.stefalwow`,
  `docker-compose.stefalwow.yml`), evidence `docs/evidence/stefalwow-fsb-deadmines.md`: a player
  owner plus four *creature* hirelings hired by gossip.

## Not apples-to-apples, and why it still compares

Three real asymmetries, recorded rather than smoothed over:

1. **Different cores.** FSB is static-linked into its own fork's worldserver; ours runs on this
   tree. Nothing was ported between them.
2. **Different dungeon content.** The fork's Deadmines is its own rework
   (`Custom_Instance_Deadmines.*`: Glubtok, Helix Gearbreaker, Foe Reaper 5000, Admiral Ripsnarl,
   Captain Cookie, Vanessa). Our side runs the stock instance script. Boss *counts* are therefore
   not directly comparable; routine behaviour and failure modes are.
3. **Different driving.** Our owner was agent-driven with the headless client (keyboard + the
   restored pointer); FSB's owner was agent-driven the same way, but FSB keeps fighting when its
   owner stops, while our run-driver is explicitly leash-gated on the human.

The venue was forced by FSB: `FSBDungeon::Maps` has exactly one constant (`Deadmines = 36`,
`Followship_bots_dungeon_handler.h:78-81`), so Deadmines is the only place its encounter logic runs.

## Entry

| | ours | FSB |
|---|---|---|
| open | `key i` (Group Finder) | walk to a hireable NPC (gossip) |
| select | **click** the Deadmines row (`click 259 319`), untick the stale entry | — |
| join / hire | **click** Find Group (`click 388 499`) → `CMSG_DF_JOIN roles: 8, Dungeons: 1`; click the proposal's Enter (`click 575 300`) | 4 hires; `followship.bot_owners` gets 4 persistent rows (`HirePersistentBot` ×4) |
| travel | LFG teleport: 4 × `Result: 0` (+ Everard `Result: 6`, a failed fill teleport) | world portal `entry 214516` in Westfall → map 36 |

Both entry paths work with an agent alone now. FSB's *encounter* set only starts on a real portal
entry: a raw `.go xyz` into map 36 left Glubtok absent even standing on his spawn; a worldserver
restart plus a portal crossing produced him. (This is the fork's own gate, not a client issue.)

## Outcome inside the 30-minute cap

| | ours (run 1) | ours (run 2) | FSB |
|---|---|---|---|
| in-dungeon | 210 s | 394 s | **14 m 21 s** |
| terminal state | human leash stand-down | human leash stand-down after a wipe | 2/5 bosses dead (`Glubtok`, `Helix Gearbreaker`) |
| pulls / kills / deaths | 0 / 2 / 0 | 0 / 7 / 5 (full wipe) | encounter-driven; 16 `JustEngagedWith` |
| cap reached? | no | no | no (driving stopped) |

Neither of our runs was ended by the cap; both were ended by the framework's own human leash
(`Bot.Dungeon.HumanLeashYards = 15`, `HumanLeashWaitSeconds = 180`, `GraceSeconds = 30`, item 261):
`the run stood down on its human leash: 'Ownertirty' stayed more than 15 yd behind the puller … for
210 s and did not move at all during the 30 s grace`. FSB has no equivalent gate — its hirelings
kept fighting and its owner could die and re-enter without ending the run.

## How each system actually plays the dungeon

**Ours (BotDungeonMgr, player-bots):**

- An **entry settle** holds the party at the landing until every live member has landed;
  `Everard` never arrived (`Result: 6`), the 60 s safety net expired and the run proceeded 4/5.
- Guide-driven: `walks the party to guide step 2 ('objective', objective floor 1) at
  (-187.6, -427.5) - 179 yd to go`, 198 compiled guides keyed by instance map.
- Rotation work is real: **63 verified rotation casts**, 2 refused by the core
  (`SPELL_FAILED_LINE_OF_SIGHT` at `BotRotationMgr.cpp:4381`), assist lines throughout; 9 kills in
  the second take (`kill n of the run`).
- The human is load-bearing: the follow anchor suspends on her, hundreds of
  `starts following 'Ownertirty'` lines pinned the party to a stationary player after the wipe,
  and the run dissolved (`its 5 member(s) leave the finder group and are sent out of instance
  map 36`).
- Wipe handling: 5 deaths incl. the owner, then the group is rolled out to map 0 — no in-place
  recovery this run.

**FSB (creature hirelings, table-driven 1 Hz):**

- **526 `SpellHitTarget`**, 267 `BotICTryOffensiveSpell`, `GetNextAttackTarget` 4432,
  `GenerateRageFromDamageTaken` 245 (resource tracking); damage measured on one hireling:
  43 652 over 147 hits.
- Movement is follow-heavy and tolerant: `EnsureInRange` 4704, and **14 `BotTeleport`** (e.g.
  `Teleported bot Ashley Blank to player Fsbowner due to distance > 100`) — bots that fall behind
  are teleported to the owner rather than the run stalling.
- Death/revive: the *owner* died in the Mast Room → released → ghost at Moonbrook, and all four
  hirelings logged `leaves the party`; after `.revive` and a portal re-entry the party re-united
  with the objectives intact (tracker still 1/1 Glubtok + 1/1 Helix). No hireling death occurred, so
  the fork's dungeon-entrance revive (`Followship_bots_death_handler.cpp:276`) was not exercised.
- Boss progress: 2 of 5 before driving stopped; the remaining three need the foundry/cove
  area-trigger chains (`AT 6350` etc.), which a passive/GM-teleport traversal does not drive.

## Verdict

- **Breadth vs. depth, measured.** FSB's routines are broad: per-spec spell tables, ~120
  situational gates, urgency-scored heals, but random-filtered damage with no threat model or
  rotation state. Ours has fewer moving parts per bot (rotation ladders + guides) but a real
  run-driver (pull selection, guide steps, entry settle, leash, deserter logic).
- **Robustness to a passive owner differs sharply.** FSB re-summons, teleports and re-unites around
  an owner who dies or stops; our run-driver turns a stationary player into a *stand-down* within
  210 s and dissolves the party. That is a design choice (item 261's leash) meeting an agent-driven
  owner, not a defect.
- **On the measured window neither system cleared the dungeon**, and neither run hit the 30-minute
  cap: FSB's ended on the agent's driving budget after 2/5 bosses, ours ended on the leash after
  0 pulls. A full-window comparison needs the owner walked through the whole instance — the
  click-to-move finding below makes that possible for a future pass.
- **Content caveat stands**: FSB's Deadmines is the fork's rework, ours is stock. Do not read the
  boss counts as a like-for-like score.

## Tooling findings that fell out of the runs (usable later)

- **Click-to-move is `autoInteract` + a RIGHT-click.** `SetCVar("autoInteract","1")` (the
  Options → Controls → "Mouse" subsection's "Click-to-Move" checkbox) makes a right-click
  (`button 273`) on terrain move the character — measured **4.0 yd** (DB); left-clicks move 0 yd.
  Obstructions block, so a walk needs repeat clicks.
- **This 12.1 client hides unit values from insecure Lua**: the harness state bar decodes
  `health_max`/`power_max`/`lfg_state`/… but not `health`/`power`/`x`/`y`/`z`/`facing`, so the DB
  (`.saveall` + `characters.position_*`) is the only position oracle.
- **A modal dialog captures the pointer**: with `Resurrect Now?` up, pointer clicks at its button
  and `key Return` both failed to dismiss it; the owner stayed undrivable until the run was
  abandoned.
- The LFG click path (`key i` → click the row → click Find Group → click Enter) is the supported
  queue route; the `QueueProbe` addon that briefly existed for this was removed as unnecessary.
