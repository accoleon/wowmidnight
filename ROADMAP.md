# WoW: Midnight — bots: open work

**Status only: what is not delivered, and what it needs.**

**The LFG family serves one rule (user, 2026-09-27): the human player is the centre and the bots
exist to make that player's queue resolve — any queue, DPS included, which is the one every retail
realm leaves waiting. Items 100/68 (per-wait era matching) and 173/174 (generate uncovered role/level seats with class
diversity preference) are delivered; the fill's own gates (`Bot.Dungeon.*`) are live.

Delivered items are in
[`ROADMAP-done.md`](ROADMAP-done.md) under the **same item numbers**; current behaviour,
architecture and configuration are in [`AGENTS.md`](AGENTS.md); the narrative — designs, live
evidence, A/Bs and the traps — is verbatim in
[`docs/history/roadmap-narrative.md`](docs/history/roadmap-narrative.md).

## Waiting on you

| item | the decision or the run |
|---|---|
| 94/96/133/139 | **the dungeon run, first pass done 2026-09-29** (Amelia queued as *damage*, specific dungeon `Gnomeregan` id 14, fill = Trailbot tank + Morlune healer + Everard/Shank damage + the human). **94 and 133 verified** (`took specialization 'discipline' for its LFG role`, 67 assist lines, every reason party-scoped). **96 and 139 failed in that pass, both root-caused and fixed since**: 194 (the compiled heal ladder was never imported, mistweaver/preservation were authored nowhere, and disc's Penance self-cast) and 195 (the hazard detector made the tank abandon its own victim) are live on the promoted series (patches 0190/0192; `Bot rotation manager loaded 52 spec(s), 569 step(s), 124 condition(s)`). **A re-run now closes 96 and 139.** Still pending: the *landed* `heals '<member>' …` line, which needs a fight - the human-driven run gets one (the party follows you into packs), while the human-free guide-driven run currently stalls on a quest step (item 201). Roll and constraints: only a **Classic** dungeon is reachable on the live characters (the human's own level gate: normal Dragon Isles `ContentTuning` = `MinLevel 35 / MaxLevel 70`, and the Midnight LFG rows have no `lfg_dungeon_template` entry); the *bots* are queued by the fill and do not go through that gate (Morlune 37 and Everard 42 were seated for Gnomeregan's band). |
| 120 | **`LootID = 0`, a data policy**: 2 218 (item, quest) pairs across 26 808 creatures carry `creature_questitem` rows naming an item whose difficulty has no loot table. The 287 fixable rows are done; assigning `LootID` at that scale is your call. |
| 121 | **Twilight Highlands is an unspawned giver chain** (`28238 ← 27106 ← 27092 ← 27072`, zero spawns for its givers) **and the compiled guide has no accept step for 27092/27106 at all** — so that zone's `prereq_missing` cascade is world data plus a guide gap. |
| 121 | **items absent from the item data**: quest 147's head **123** can never be taken because its `StartItem = 2223` has no `item_sparse` row. Not fixable from `local_sql_fixes/world/` (this branch reads items from the hotfix/DB2 import) — a DB2 re-import or an accepted gap. |
| 69 | **the Dragon Isles instances are empty**: `world.creature` has 0 spawns for maps 2519/2516/2520/2527, so a party can enter Neltharus and find nothing to fight. |
| 149 | **follower dungeons / party AI — worth starting?** The biggest remaining lever (item 126's residual deaths; every "bots cannot run an instance" gap) and the largest authoring left (a data-driven dungeon-driving engine plus creature-follower authoring nobody has done). A go/no-go is yours. |
| 84 | **priority call on the compiler's `\|invehicle` step**: carrying the marker turns every scene/vehicle guide leg into a step the controller skips instead of walking (the Cape chain's 1 868 yd walk is the worst case; the budget raise is the stopgap). Small and self-contained. |

## Open items

Ordered by priority. "Delivered so far" names the half that already exists (detail in
`ROADMAP-done.md`).

| # | what is left | delivered so far |
|---|---|---|
| 149 | **follower dungeons / party AI**: nothing implements it on disk. Voidspark's data-driven engine for *player* bots generalises; driving *creature* followers is authoring nobody has done. The next lever for item 126 | investigation (`docs/reference/follower-dungeons.md`) |
| 154 | **every modern dungeon has zero loot** (sampled 11 Dragonflight/Midnight maps: Azure Vault 44 creatures with 0 loot ids; only 101 maps world-wide have any lootable spawn). The Azure Vault's bosses now drop; its trash and the others do not | Azure Vault bosses (world SQL `2026_09_27_14`) |
| 143 | **Ruby Life Pools' three boss AIs are unported**, so the encounters cannot complete (`bossStates` never leaves `[0,0,0]`); the Fire Wall spawns closed on Kokia's DONE. Listed, not faked | the investigation (slice `RubyLifePoolsPrep`); the trash's casts (world SQL `2026_09_27_12`, item 145) |
| 126 | **the residual deaths**: arm A 12 deaths vs arm B 17 — "no reduction", not a regression; the retreat mechanisms are proven to fire. Ordinary risky fights a solo, unhealed bot loses, so the next lever is party support (item 149) | the engagement gate + the retreat (patches 0149, 0167, 0168) |
| 49 | **the dungeon goal's residual**: a run is *the nearest eligible reachable pack, then the next* — no bosses, no instance routes/waypoints, no completion handshake, no loot rules, no wipe policy | patches 0186, 0188; slice `dungoal`; `docs/history/framework-log.md` → *Bots run the instance* |
| 62 | **the world-data half — verified, and deliberately *not* changed (2026-09-29)**: quest 26674's objective 253786 is creature **315 `Stalvan Mistmantle`**, a scripted Duskwood NPC with no spawn anywhere (`creature` has none, no `creature_template` row names it in `KillCredit1/KillCredit2`), so the objective is credited through the controller's own-item path (patch 0105). The ledger's own row states it and is **kept open on purpose as the detector's negative control**; its last `objective_no_credit` write is 2026-09-27 08:53, *before* that path deployed at 09:22, and 7 bots hold the quest now. 26720's objective is creature **43860 `Lurking Worgen Kill Credit`** and its row is already `fixed`/`not_a_defect` (a `prereq_missing` row of 2 hits remains undecided). What is actually left is optional fidelity - a real spawn for 315 instead of the workaround - which touches other content's scripting | the controller half (patch 0105) |
| 74 | **the listing half** of the client's Group Finder list (the read half answers the client) | patch 0104 |
| 2 | **proc passives this tree does not produce** (no Icicles/Freezing code), the elemental Voltaic Blaze copy (Blizzard's elemental list omits 470057), 470057's dead Flame Shock application | the placement, situation, stack and timer halves (patches 0069, 0100) |
| 84 | **the compiler still drops a guide's `\|invehicle` scene/vehicle step**, so such a leg is skipped instead of walked. Left: a `bot_guide_step` marker column plus its handling | world SQL `2026_09_28_02`; patches 0181-0183; slice `cape84verify`; `dev-tools/quest-ledger/item84-closure.sql` |
| — | **`Cosmetic Barrier Stalker` (196211)** needs a human's call: it is the third untargetable-hostile prop, it does damage (`AttackerStateUpdate: … for 205 dmg`), and nothing names what it should do. One decision, then it is a one-row fix like item 153's | — |
| 191 | **human-in-the-loop: instruct, don't replay** (item 190). *Overlay*: the agent draws a line into the client (`./client.sh <slice> type '/wth overlay <text>'`). *Learn*: record the session (`./client.sh <slice> record` + a semantic timeline) so scenarios re-run semantically | item 190 |
| 196 | **an all-bot dungeon run driven by the compiled Zygor *dungeon* guides.** **Delivered** (patch 0190, slice `dungeonguide`): the compiler parses the whole dungeon corpus from **every** guide file (`Dungeon Guides\Classic Dungeons\Gnomeregan` lives in `ZygorDungeonAllianceMOP.lua:1550`; also `Midnight Dungeons` (9), Outland/Northrend/Cataclysm/Draenor/Legion/BFA/Dragonflight + Raids/Scenarios), 279 guides keyed to 187 instance maps with 110 Gnomeregan steps and 13 051 role-tagged `tip` steps; each `\|goto` percentage is resolved to world coordinates through the client's `UiMapAssignment` (`dev-tools/wowdb2`) and cross-checked against `world.creature` spawns (0-8 yd); floors, arrival radii, `\|only if`/`\|q`/`\|scenariogoal` and the `_TANK_`/`_HEALER_`/`_DPS_`/`_EVERYONE_` role tags are carried as data behind a new `bot_dungeon_guide` instance-map key plus step columns (characters SQL `2026_09_29_00_characters_bot_guide_dungeon.sql`); `BotGuideMgr` + `BotDungeonMgr` drive the run along the guide's boss order and coordinates, take the step's own creature as the pull target, and hand each step's role tips to the members holding that role (`.bots dungeon status` prints the guide, its step and each member's last tip). A 5-bot party with **no human session** queues, forms, teleports and runs (verified: `Player Trailbot is being teleported in to map 90 … Result: 0` ×5, `Instance runs: 1`, `puller Trailbot`). **The boss-pull half is now proven too** (slice `slice-guide-steps`, patch 0194): the run walks the guide's own points, skips its quest rows, gives up a blocked point with a named reason, pulls and kills - the earlier runs never reached a fight because of item 200 (torn down 60-119 s in, patch 0193) and item 201 (the cursor parked on an un-actionable row, patch 0194) — plus a live promote of the series and the compiled data (imported into the live DB 2026-09-29) **Guide coverage measured 2026-09-29** (a guide keyed to the dungeon's *own* map, creature spawns in brackets): Gnomeregan 90 (410), Blackrock Depths 230 (1 103), Dire Maul 429 (942), Shadowfang Keep 33 (468), Stratholme 329 (461), Scholomance 1007 (382), Zul'Farrak 209 (268), Razorfen Downs 129 (261), Scarlet Halls 1001 (208), Razorfen Kraul 47 (190), The Stockade 34 (143), Ragefire Chasm 389 (138), The Azure Vault 2515 (225), Uldaman 2451 (227), Ruby Life Pools 2521 (306), Algeth'ar Academy 2526 (231), The Rookery 2648 (93), and the rest of the Dragon Isles/Midnight sets (City of Echoes 2660 (408), Priory of the Sacred Flame 2649 (357), Cinderbrew Meadery 2661 (282), Darkflame Cleft 2651 (277), Eco-Dome Al'dani 2830 (167), The Dawnbreaker 2662 (44)). Two data caveats: the Midnight/DF rows still have **no** `lfg_dungeon_template` entrance (the item-49 batch covered the Dragon Isles; Midnight maps are absent, so those runs need a row or a direct entry), and some guides resolved to a **continent** map instead of the instance (Wailing Caverns -> 1, several MoP dungeons -> 870), which can never host a run. | patches 0190, 0191; slice `dungeonguide`; item 49's run driver (0186/0188) |
| 199 | **an accepted proposal that produces no teleport (measured, not fixed).** On 2026-09-29 a self-queue party accepted `LFG proposal 2` for Azure Vault and sat on map 0 in `dungeon` state for minutes with zero `is being teleported in to map` lines. The teleport is **synchronous with the last accept** (`LFGMgr::UpdateProposal` -> `MakeNewGroup` -> `playersToTeleport` -> `LFGMgr::TeleportPlayer`, same tick; a socket-less bot's arrival completes on its own next tick via patch 0053's ack) and was reproduced end to end (5x `Player <bot> is being teleported in to map 90 ... Result: 0` immediately), so it is *not* a wait, retry or sweep. Only two paths reach `LFG_STATE_DUNGEON` with no teleport line: `MakeNewGroup`'s `playersToTeleport` empty because the members already are that group with `GetOldState == LFG_STATE_DUNGEON` (`LFGQueue.cpp:539` -> `LFGMgr.cpp:1033`, the re-queued-existing-group path), or a refused `Player::TeleportTo` (the documented `Result: 6`, `LFGMgr.cpp:1590-1615`). The live trigger was not reproduced, so nothing was changed - the condition is recorded for the next occurrence | patch 0053 (the synthetic teleport ack), 0151 (the self-queue) |
## The ledger's ranking query (operational)

The ranking signal is recency, not cumulative hits (hits only accumulate; `fixed = 0` means nobody
closed the row, so hottest-first put resolved defects first). The 2026-09-28 snapshot it produced is
in `docs/history/roadmap-narrative.md`.

```bash
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits, SUM(last_seen > NOW() - INTERVAL 3 HOUR) live3h
     FROM bot_problematic_quests WHERE fixed = 0 GROUP BY reason ORDER BY live3h DESC;"
```

## Resuming

```bash
local_sql_fixes/cpp/work.sh status              # branch / series / upstream drift FIRST
local_sql_fixes/cpp/work.sh rebase              # re-fetch + rebase the bots branch onto origin/master
local_sql_fixes/cpp/apply-patches.sh --check    # series still applies (189 patches)
./build-trinitycore.sh --print-plan             # build mode (series vs tree)
./dev-loop.sh                                   # 24 s C++ cycle: build + deploy + restart
docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version   # which commit is live
printf 'bots problems\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
```
