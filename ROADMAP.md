# WoW: Midnight — bots: open work

**Status only: what is not delivered, and what it needs.**

**The LFG family serves one rule (user, 2026-09-27): the human player is the centre and the bots
exist to make that player's queue resolve — any queue, DPS included, which is the one every retail
realm leaves waiting.** Items 100/68 (the fill matches a wait's era per bot, delivered), 173
(generate the bots the pool lacks so the wait still resolves) and the fill's own gates
(`Bot.Dungeon.*`) all exist for that.

Delivered items are in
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

## Open items

Ordered by priority. "Delivered so far" names the half that already exists (detail in
`ROADMAP-done.md`).

| # | what is left | delivered so far |
|---|---|---|
| 177 | **the finder put the human into the dead Azure Vault run** (user report, 2026-09-27: queued as healer and *"joined a stale group already more than halfway through azure vault, and it has 3 dps and no tank"*): the run item 175's parked bots belong to is a **persisted LFG group** (`characters.groups` guid 1 — leader the human, members the human + 4 bots — with `lfg_data` state 5 for dungeon 2332) that a boot resurrects, and the queue matched her into it instead of forming a fresh group, teleporting her into map 2515 mid-run. Needs: a persisted LFG group whose run is over (no member of it stands on the dungeon's map, or no real player's session is in it) is torn down — `Group::Disband` through the core so the `groups` / `group_member` / `lfg_data` rows go — before the finder can match anyone into it, plus the bots' stale claim (item 175's half). Live cleanup of the current dead run was done by hand (rows removed, the parked bots walked out; see the narrative) | item 175 (the same group's parked bots); `characters.groups` / `group_member` / `lfg_data`; `LFGMgr::SetupGroupMember` |
| 175 | **bots parked inside an instance keep a claim the stale watchdog cannot call stale** (live, 2026-09-27): four bots sit inside **The Azure Vault** (map 2515) with a *legitimate* `dungeon 2332` state — `CheckStuckDungeonState`'s first condition reads satisfied (a group still exists and the map *is* that dungeon's), so nothing ever clears them — and a fifth (`Furybot`) is inside with no group and no LFG state at all. They hold their guide route frozen (`inside instance map 2515 with nobody to follow`), the grouped ones are out of the fill pool, and the run's group holds no real player on the map. Needs a rule for "a run whose group holds no human and whose members have not moved for N minutes leaves the finder, leaves the instance (entrance/homebind) and rejoins the pool" — the item-49 family, not the stale-claim check; **this is the same group a human was matched into (item 177)** | the stale-claim watchdog (patch 0150) and the in-instance follow (patches 0108, 0111) |
| 176 | **a rogue rewrites its poisons every few seconds** (user report, 2026-09-27, bot `Shank`): the bot *continuously* applies a different poison, replacing what its weapon already carries, in and out of combat. The SBA rogue list carries several poison buttons and the weapon-imbue gate (patch 0106: `DefaultGateResult::WeaponImbued`, the spell's own temporary enchant on the weapon, `Item::GetEnchantmentId(TEMP_ENCHANTMENT_SLOT)`) only silences the *same* poison — so the walk reaches the next poison button and swaps the enchant again, for ever. Needed: a rogue settles on one poison per weapon (the first usable step) and re-applies only while the weapon carries none of its own; the poisons' enchant ids come from the client data, so the fix is the gate (and possibly the rogue list) | the weapon-imbue gate (patch 0106) and the rogue lists (`bot_rotation` specs 259/260/261) |
| 149 | **follower dungeons / party AI**: nothing implements it anywhere on disk. Voidspark holds a general, data-driven dungeon-driving engine for *player* bots (generic tank-pull/planner/routes-as-data) that generalises; driving *creature* followers is authoring nobody has done. This is the next lever for the residual deaths (item 126). See `docs/reference/follower-dungeons.md` | investigation (`docs/reference/follower-dungeons.md`) |
| 154 | **every modern dungeon has zero loot** (sampled 11 Dragonflight/Midnight maps: Azure Vault 44 creatures with 0 loot ids, City of Threads 106 with 0, …; world-wide only 101 maps have any lootable spawn, all legacy). The Azure Vault's bosses now drop; its trash and the other dungeons do not. A content project needing a decision, not a bug fix | Azure Vault bosses (world SQL `2026_09_27_14`) |
| 143 | **Ruby Life Pools' three boss AIs are unported** here, in `stefalwow` and in upstream alike, so the encounters cannot complete (`bossStates` never leaves `[0,0,0]`); the Fire Wall spawns closed on Kokia's DONE. Listed, not faked | the investigation (slice `RubyLifePoolsPrep`); the trash's casts (world SQL `2026_09_27_12`, item 145) |
| 126 | **the residual deaths**: arm A 12 deaths vs arm B 17 — "no reduction", not a regression. What is proven is that the three retreat mechanisms fire. These are ordinary risky fights a solo, unhealed, unconsumed bot loses, so the next lever is party support (item 149), not another retreat knob | the engagement gate + the retreat (patches 0149, 0167, 0168) |
| 49 | **`BotGoal::Dungeoning`** — running the instance itself (the queue, the fill, the role→spec, the stuck watchdog and the entrance data are done) | patches 0080, 0091, 0123, 0150; world SQL `2026_09_26_06` |
| 62 | **the world-data half**: an objective whose quest item the bot cannot obtain (quests 26674, 26720) | the controller half (patch 0105) |
| 74 | **the listing half** of the client's Group Finder list (the read half answers the client) | patch 0104 |
| 2 | **proc passives this tree does not produce** (no Icicles/Freezing code), the elemental Voltaic Blaze copy (Blizzard's elemental list omits 470057), 470057's dead Flame Shock application | the placement, situation, stack and timer halves (patches 0069, 0100) |
| 171 | **the `Polymorphic Rune` trap repeats instead of being consumed**: 64 spawns on map 2515 each re-arm a ~3 s cycle for ever, and the polymorph is 6 s at the live dungeon's difficulty 1, so a character confused inside the circle can never walk off it. After the polymorph effect successfully triggers, that rune must be disabled or removed so it cannot trigger again; it is a **one-shot, per-spawn trap**, not a recurring aura. Also needs the requested **~1.5 s per-player grace** before it fires. `Errant Pages` and `Cosmetic Barrier Stalker` stay untouched. **Recorded only — do not work on this now** (user, 2026-09-27) | the trap itself (world SQL `2026_09_27_13`) |
| 66 | **a worldserver shutdown with bots in the world asserts in `Object.h:411 GetMap`** — recorded open and low priority, but item 148's fix (bots now log out before the maps unload, patch 0161) covers the bot-in-world shutdown crash, so this row needs a re-check before anyone works it | — |
| 84 | **a milder `prereq_missing` pattern**: a chain of five fresh rows in the same Cape family | — |
| 88 | **the fill's proposal popup**, and the client/server desync that disables *Leave Queue* — needs a client (the same run as items 94/96/133/139) | item 92's stuck-claim clearing (patch 0150) |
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
local_sql_fixes/cpp/apply-patches.sh --check    # series still applies (173 patches)
./build-trinitycore.sh --print-plan             # build mode (series vs tree)
./dev-loop.sh                                   # 24 s C++ cycle: build + deploy + restart
docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version   # which commit is live
printf 'bots problems\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
```
