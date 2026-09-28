# WoW: Midnight — bots: open work

**Status only: what is not delivered, and what it needs.** Delivered items are in
[`ROADMAP-done.md`](ROADMAP-done.md) under the **same item numbers**; current behaviour,
architecture and configuration are in [`AGENTS.md`](AGENTS.md); the narrative — designs, live
evidence, A/Bs and the traps — is verbatim in
[`docs/history/roadmap-narrative.md`](docs/history/roadmap-narrative.md).

## Waiting on you

| item | the decision or the run |
|---|---|
| 94/96/133/139 | **a dungeon run.** The finder, the role check, the earned role's specialization and gear (94), in-instance follow/spread/assist (87, 133, 139) and a party healer (96/128) are deployed and code-verified; only a client can exercise them. Form a party, queue a Classic dungeon, click the eye's *Enter*, fight something. Item 88 (the proposal popup, and the client/server desync that disables *Leave Queue*) is the same test. |
| 120 | **`LootID = 0`, a data policy.** 2 218 (item, quest) pairs across 26 808 creatures whose `creature_questitem` rows name an item but whose difficulty carries no loot table, so a loot row keyed on them is never consulted. The 287 fixable rows are done; assigning `LootID` at that scale is your call. |
| 121 | **Twilight Highlands is an unspawned giver chain** (`28238 ← 27106 ← 27092 ← 27072`, zero spawns for its givers) **and the compiled guide has no accept step for 27092/27106 at all** — so that zone's `prereq_missing` cascade is world data plus a guide gap. |
| 121 | **items absent from the item data**: quest 147's head **123** can never be taken because its `StartItem = 2223` has no `item_sparse` row. Not fixable from `local_sql_fixes/world/` (this branch reads items from the hotfix/DB2 import) — a DB2 re-import or an accepted gap. |
| 69 | **the Dragon Isles instances are empty**: `world.creature` has 0 spawns for maps 2519/2516/2520/2527, so a party can enter Neltharus and find nothing to fight. |
| 100 | **the pool's Chromie Time policy**: pin every bot to one era (so they can join a human there), or keep the pool in `df` and match a bot to the waiting player's era at fill time? A **mixed-timeline group is refused** by the finder, so matching is mandatory for a human to be joined (item 68). |

## Open items

Ordered by priority. "Delivered so far" names the half that already exists (detail in
`ROADMAP-done.md`).

| # | what is left | delivered so far |
|---|---|---|
| 172 | **a forgotten fill bot wedges the whole queue.** `ReleaseResolvedFills` erases a bot from its fill as soon as it is in a group or a dungeon, and if that group later dissolves while the finder hands the bot its queue entry back (a failed/declined proposal re-adds every member), nothing owns the entry any more: it stays queued for a dungeon nobody waits for, the fill counts it as covering the wait's roles (`still missing: 0` / `would queue now: none`) and the wait can never form. Measured live 2026-09-27: four bots queued for **dungeon 1** while the human queued a Dragonflight dungeon; the queue is in memory, so `docker compose restart worldserver` clears it. The fix to make: in the bot-side upkeep, leave a bot (and clear its `_assignment`) whose finder queue entry's dungeons intersect **no live wait** — neither a waiting real player's queued set nor this manager's own `Bot.Dungeon.DungeonId` party — exempting a fill's own waiting stand-in | `BotLfgMgr`; the state is recorded in `AGENTS.md` (*The ready popup's pre-accept role line*) |
| 149 | **follower dungeons / party AI**: nothing implements it anywhere on disk. Voidspark holds a general, data-driven dungeon-driving engine for *player* bots (generic tank-pull/planner/routes-as-data) that generalises; driving *creature* followers is authoring nobody has done. This is the next lever for the residual deaths (item 126). See `docs/reference/follower-dungeons.md` | investigation (`docs/reference/follower-dungeons.md`) |
| 154 | **every modern dungeon has zero loot** (sampled 11 Dragonflight/Midnight maps: Azure Vault 44 creatures with 0 loot ids, City of Threads 106 with 0, …; world-wide only 101 maps have any lootable spawn, all legacy). The Azure Vault's bosses now drop; its trash and the other dungeons do not. A content project needing a decision, not a bug fix | Azure Vault bosses (world SQL `2026_09_27_14`) |
| 143 | **Ruby Life Pools' three boss AIs are unported** here, in `stefalwow` and in upstream alike, so the encounters cannot complete (`bossStates` never leaves `[0,0,0]`); the Fire Wall spawns closed on Kokia's DONE. Listed, not faked | the investigation (slice `RubyLifePoolsPrep`); the trash's casts (world SQL `2026_09_27_12`, item 145) |
| 126 | **the residual deaths**: arm A 12 deaths vs arm B 17 — "no reduction", not a regression. What is proven is that the three retreat mechanisms fire. These are ordinary risky fights a solo, unhealed, unconsumed bot loses, so the next lever is party support (item 149), not another retreat knob | the engagement gate + the retreat (patches 0149, 0167, 0168) |
| 68 | **a timeline'd character and the LFG random pool's era mask**: the finder refuses a group whose members' timelines do not cover the dungeon's era, which is what blocks item 100's answer | the random pool restored (patch 0075) |
| 49 | **`BotGoal::Dungeoning`** — running the instance itself (the queue, the fill, the role→spec, the stuck watchdog and the entrance data are done) | patches 0080, 0091, 0123, 0150; world SQL `2026_09_26_06` |
| 62 | **the world-data half**: an objective whose quest item the bot cannot obtain (quests 26674, 26720) | the controller half (patch 0105) |
| 74 | **the listing half** of the client's Group Finder list (the read half answers the client) | patch 0104 |
| 2 | **proc passives this tree does not produce** (no Icicles/Freezing code), the elemental Voltaic Blaze copy (Blizzard's elemental list omits 470057), 470057's dead Flame Shock application | the placement, situation, stack and timer halves (patches 0069, 0100) |
| 171 | **the `Polymorphic Rune` trap is permanent and its grace is the cast cycle's own offset**: 64 spawns on map 2515 each re-arm a ~3 s cycle for ever, and the polymorph is 6 s at the live dungeon's difficulty 1, so a character confused inside the circle can never walk off it. Needs a **one-shot, per-spawn** rune plus a **~1.5 s per-player grace**; `Errant Pages` and `Cosmetic Barrier Stalker` stay untouched. **Recorded only — do not work on this now** (user, 2026-09-27) | the trap itself (world SQL `2026_09_27_13`) |
| 66 | **a worldserver shutdown with bots in the world asserts in `Object.h:411 GetMap`** — recorded open and low priority, but item 148's fix (bots now log out before the maps unload, patch 0161) covers the bot-in-world shutdown crash, so this row needs a re-check before anyone works it | — |
| 84 | **a milder `prereq_missing` pattern**: a chain of five fresh rows in the same Cape family | — |
| 88 | **the fill's proposal popup**, and the client/server desync that disables *Leave Queue* — needs a client (the same run as items 94/96/133/139) | item 92's stuck-claim clearing (patch 0150) |
| 131 | the assist's own-victim logic may gate everyone else's assist (a testable hypothesis, dispatched; no delivery record) | — |
| — | **`Cosmetic Barrier Stalker` (196211)** needs a human's call: it is the third untargetable-hostile prop, it does damage (`AttackerStateUpdate: … for 205 dmg`), and nothing names what it should do. One decision, then it is a one-row fix like item 153's | — |

## Live pressure (measured 2026-09-27)

`characters.bot_problematic_quests`: 1 360 rows, **745 open** / 615 fixed. The open rows seen in
the last 3 hours, by reason:

| reason | live 3 h | note |
|---|---|---|
| `prereq_missing` | 50 | the successor side of a blocked chain head — triage per head, not per row (item 108) |
| `quest_declined` | 28 | a **correct skip** by design (items 48/67), not a defect |
| `objective_no_credit` | 18 | item 99/113 class |
| `step_kills_bot` | 14 | item 126 — the residual risky fights |
| `quest_log_full` | 14 | 0 fixed although the sweeps shipped (item 151); worth a look |
| other reasons | ≤ 2 each | `no_drop_source`, `objective_unreachable`, `quest_item_missing`, `accept_refused` |

```bash
# the ranking signal is recency, not cumulative hits (hits only accumulate; fixed=0 means
# nobody closed the row, so hottest-first put resolved defects first)
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -e \
  "SELECT reason, COUNT(*) defects, SUM(occurrences) hits, SUM(last_seen > NOW() - INTERVAL 3 HOUR) live3h
     FROM bot_problematic_quests WHERE fixed = 0 GROUP BY reason ORDER BY live3h DESC;"
```

## Resuming

```bash
local_sql_fixes/cpp/work.sh status              # branch / series / upstream drift FIRST
local_sql_fixes/cpp/work.sh rebase              # local master is 17 behind origin/master
local_sql_fixes/cpp/apply-patches.sh --check    # series still applies (170 patches)
./build-trinitycore.sh --print-plan             # build mode (series vs tree)
./dev-loop.sh                                   # 24 s C++ cycle: build + deploy + restart
docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version   # which commit is live
printf 'bots problems\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
```
