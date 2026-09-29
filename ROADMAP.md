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
| 94/96/133/139 | **a dungeon run.** The finder, the role check, the earned role's specialization and gear (94), in-instance follow/spread/assist (87, 133, 139) and a party healer (96/128) are deployed and code-verified; only a client can exercise them. Form a party, queue a Classic dungeon, click the eye's *Enter*, fight something. Item 88 (the proposal popup, and the client/server desync that disables *Leave Queue*) is the same test. **The client side is no longer the blocker (item 190): `./stack.sh new <name> --with-client` + `./client.sh <name> launch` puts a real client on the slice's own server in ~20 s, `enter-world` presses in, and `shot`/`addon dump` give an agent the screen and the drawn popup text. The run itself is still yours.** |
| 120 | **`LootID = 0`, a data policy.** 2 218 (item, quest) pairs across 26 808 creatures whose `creature_questitem` rows name an item but whose difficulty carries no loot table, so a loot row keyed on them is never consulted. The 287 fixable rows are done; assigning `LootID` at that scale is your call. |
| 121 | **Twilight Highlands is an unspawned giver chain** (`28238 ← 27106 ← 27092 ← 27072`, zero spawns for its givers) **and the compiled guide has no accept step for 27092/27106 at all** — so that zone's `prereq_missing` cascade is world data plus a guide gap. |
| 121 | **items absent from the item data**: quest 147's head **123** can never be taken because its `StartItem = 2223` has no `item_sparse` row. Not fixable from `local_sql_fixes/world/` (this branch reads items from the hotfix/DB2 import) — a DB2 re-import or an accepted gap. |
| 69 | **the Dragon Isles instances are empty**: `world.creature` has 0 spawns for maps 2519/2516/2520/2527, so a party can enter Neltharus and find nothing to fight. |
| 149 | **follower dungeons / party AI — worth starting?** It is the biggest remaining lever (the residual deaths of item 126 and every "the bots cannot run an instance" gap hang off it) and the largest piece of authoring on the list (a data-driven dungeon-driving engine, plus creature-follower authoring nobody has done). A go/no-go is yours. |
| 84 | **priority call on the compiler's `\|invehicle` step**: carrying the marker turns every scene/vehicle guide leg into a step the controller skips instead of walking (the Cape chain's 1 868 yd walk is the worst case; the budget raise is the stopgap). Small, self-contained, affects only such legs. |

## Open items

Ordered by priority. "Delivered so far" names the half that already exists (detail in
`ROADMAP-done.md`).

| # | what is left | delivered so far |
|---|---|---|
| 149 | **follower dungeons / party AI**: nothing implements it anywhere on disk. Voidspark holds a general, data-driven dungeon-driving engine for *player* bots (generic tank-pull/planner/routes-as-data) that generalises; driving *creature* followers is authoring nobody has done. This is the next lever for the residual deaths (item 126). See `docs/reference/follower-dungeons.md` | investigation (`docs/reference/follower-dungeons.md`) |
| 154 | **every modern dungeon has zero loot** (sampled 11 Dragonflight/Midnight maps: Azure Vault 44 creatures with 0 loot ids, City of Threads 106 with 0, …; world-wide only 101 maps have any lootable spawn, all legacy). The Azure Vault's bosses now drop; its trash and the other dungeons do not. A content project needing a decision, not a bug fix | Azure Vault bosses (world SQL `2026_09_27_14`) |
| 143 | **Ruby Life Pools' three boss AIs are unported** here, in `stefalwow` and in upstream alike, so the encounters cannot complete (`bossStates` never leaves `[0,0,0]`); the Fire Wall spawns closed on Kokia's DONE. Listed, not faked | the investigation (slice `RubyLifePoolsPrep`); the trash's casts (world SQL `2026_09_27_12`, item 145) |
| 126 | **the residual deaths**: arm A 12 deaths vs arm B 17 — "no reduction", not a regression. What is proven is that the three retreat mechanisms fire. These are ordinary risky fights a solo, unhealed, unconsumed bot loses, so the next lever is party support (item 149), not another retreat knob | the engagement gate + the retreat (patches 0149, 0167, 0168) |
| 49 | **the dungeon goal's residual**: a run today is *the nearest eligible reachable pack, then the next* - no bosses, no instance routes/waypoints (a run stops where its search radius stops), no dungeon scripting awareness, no completion handshake, no loot rules and no wipe policy. Delivered: the goal itself - an in-instance LFG party pulls packs of the instance's own creatures (path-probed, density-capped), gathers, fights with the existing assist/taunt posture, loots, advances, recovers its dead and sums the run (`instance run: 4 pull(s), 13 death(s) … 9 creature(s) killed` in Shadowfang Keep) | patches 0186, 0188; slice `dungoal`; AGENTS.md *Bots run the instance* |
| 62 | **the world-data half**: an objective whose quest item the bot cannot obtain (quests 26674, 26720) | the controller half (patch 0105) |
| 74 | **the listing half** of the client's Group Finder list (the read half answers the client) | patch 0104 |
| 2 | **proc passives this tree does not produce** (no Icicles/Freezing code), the elemental Voltaic Blaze copy (Blizzard's elemental list omits 470057), 470057's dead Flame Shock application | the placement, situation, stack and timer halves (patches 0069, 0100) |
| 66 | **a worldserver shutdown with bots in the world asserts in `Object.h:411 GetMap`** — recorded open and low priority, but item 148's fix (bots now log out before the maps unload, patch 0161) covers the bot-in-world shutdown crash, so this row needs a re-check before anyone works it | — |
| 84 | **the compiler still drops a guide's `\|invehicle` scene/vehicle step** (Zygor's `Begin the Mind Vision \|invehicle` shape), which is what made the Cape vision chain's 26812 a plain objective step followed by a **1 868 yd walk** to the vision area. Delivered for the chain itself: the four `Zanzil's Portal` spawns + credit script + the `26814` starter (world SQL `2026_09_28_02`), the auto-complete turn-in (patch 0181), the instance exit (patch 0182), and `Bot.Questing.TravelTimeout` 240 → 900 (patch 0183) as the stopgap - 26810–26814 verified end to end in slice `cape84verify`, and the ledger rows closed. What is left is the general form: a `bot_guide_step` column carrying the marker plus the controller's handling of it, so any such leg is never walked at all (the same shape item 112's `objective_step_unactionable` records when the step has nothing executable) | world SQL `2026_09_28_02`; patches 0181-0183; slice `cape84verify`; `dev-tools/quest-ledger/item84-closure.sql` |
| 88 | **the fill's proposal popup — its role line is not what we send.** A real client (item 190) queued as **Healer** and drew **"Your Role: Damage"**; four combinations were then measured on that seat — the proposal's per-member `Roles` as the finder's mask, as 0/1/2 ids, and as the client's own 1/2/3 ids, crossed with `SMSG_LFG_UPDATE_STATUS.RequestedRoles` as mask and as id — and the line stayed "Damage" in **every** one, so neither role field drives it (the framework's four earlier id-space attempts were therefore chasing the wrong thing). The client looks like it never parses our proposal payload: `GetLFGProposal()`'s first return is a boolean, `GetLFGProposalMember(i)` is nil for every i, its `role` read `NONE`, and the popup renders **no member rows** where Blizzard's shows the group — it draws from the queue state. Next, cheapest first: (1) print *all* returns of `GetLFGProposal()` with the popup up, to see whether the client parses `numMembers` at all (no build); (2) if not, compare our per-player serialization against a retail-tracking open source (CypherCore) — `LFGProposalUpdate.PromisedShortageRolePriority` is in the class and never written; (3) send `SMSG_LFG_ROLE_CHOSEN` for the local seat at proposal time (a solo queue never triggers a role check); (4) re-check the corrected id space (`LFG_ID_TO_ROLES` = 1:DAMAGER 2:TANK 3:HEALER, vs the committed 0/1/2) against the ready-check rows once the payload parses. The **desync half** reproduced too: after an unanswered proposal the session sat at `state: Proposal` with no popup while the fill reported `Waiting real players: none`; and the proposal window is ~40 s (`You have been returned to the front of the queue`). Harness: `tools/client-testing/lfg-role-probe.sh <slice> <label> [healer\|tank\|dps]`; the corrected-id diff is saved at `tools/client-testing/lfg-role-ids.patch` (slice-local, uncommitted) | item 92's stuck-claim clearing (patch 0150); the client slice (item 190) and its test addon |
| — | **`Cosmetic Barrier Stalker` (196211)** needs a human's call: it is the third untargetable-hostile prop, it does damage (`AttackerStateUpdate: … for 205 dmg`), and nothing names what it should do. One decision, then it is a one-row fix like item 153's | — |
| 191 | **human-in-the-loop: instruct, don't replay** (refinement of item 190, from the user). (a) *Overlay*: the agent draws its instructions **into the client** - an addon frame rendering a line the agent sets (the mechanism already exists: `./client.sh <slice> type '/wth overlay <text>'`, an addon-side top frame). (b) *Learn, don't replay*: the agent records the human's session (`./client.sh <slice> record` for the mp4 plus the test addon's semantic timeline - quest accepted, spell cast, frame opened, target/aura change, LFG event) so a scenario is captured as *steps* and re-run semantically, instead of replaying mouse coordinates and timing, which is flaky. Nothing is built yet; what exists is input injection, mp4 capture and the addon's JSON dump. Needs your call on which interaction families matter first (questing? vendor/trainer? the LFG popup?) | the pieces above (item 190) |
| 192 | **agent pixels under Wayland.** `wayland` mode (item 190) is the human's: it sends nothing and costs ~half the X11 path's CPU (measured 50 % vs 114 % on the same scene), but a Wayland client cannot read another surface or inject events, so the agent has no `shot`/input there - only state (sockets, `logs`, `addon dump`, DB). To close that gap: KDE's `org.kde.KWin.ScreenShot2` DBus API (what Spectacle uses) can capture a window with the user's consent, and `gamescope` would give a nested compositor that presents natively to KWin *and* exposes an X display for `xdotool` (host has gamescope 3.16.30; Debian trixie does not package it, so this needs an Arch-based client image or a vendored binary). `addon dump` in wayland mode already works the other way round: it asks the human to type `/wth dump` + `/reload` and waits for the SavedVariables file - the smallest form of item 191 | the measurement and the mode (item 190) |
| 193 | **a `--bots 2` slice cannot resolve a *tank*-queued human's wait** (measured 2026-09-28, item 88's loop). The fill saw the wait (`Waiting real players: 1`) and queued 3 dps bots for it, then stopped: `still missing: 0 tank, 1 healer, 0 damage` · `generation blocked: the pool is at Bot.AutoLogin.Max = 4 (23 bot(s) enabled in the roster): the pool's reconcile logs out an enabled bot beyond that cap, and a bot created now is the last in guid order, so it would be logged out again with the seat it was created for` · `passed: Levelbot: its class can declare Tank, Dps and the wait still needs 1 healer`. So a human who queues as the role the online bots *lack* waits forever, while a healer-queued wait completes in ~2 s. Either the generation cap should be evaluated against the wait's missing roles (create the seat the wait needs, even at the cap) or `--with-client` slices should default to a pool that covers all roles — a house rule, not a protocol gap | the fill itself and its diagnostics (`.bots dungeon status`), patches per items 173/174 |

## Live pressure (measured 2026-09-28, after the day's batch was promoted)

`characters.bot_problematic_quests`: 1 560 rows, **914 open** / 646 fixed. The open rows seen in
the last 3 hours, by reason:

| reason | live 3 h | open | note |
|---|---|---|---|
| `prereq_missing` | 29 | 406 | the successor side of a blocked chain head — triage per head, not per row (item 108); the heads closed on 2026-09-27 were 26773/26809-26814/26599 classes (items 112/113, item 84) |
| `objective_no_credit` | 19 | 114 | item 99/113 class — a spawn-less MONSTER objective, each needing its own credit path |
| `quest_declined` | 12 | 137 | a **correct skip** by design (items 48/67), not a defect |
| `step_kills_bot` | 7 | 133 | item 126 — the residual risky fights; the next lever is party support (item 149) |
| `no_starter` | 4 | 4 | item 105's bucket; new rows after its closure want a look |
| `objective_unreachable` | 5 | 15 | a walk that spent its travel budget (`Bot.Questing.TravelTimeout`, now 900 s) |
| `accept_refused` | 3 | 43 | the core refused the accept itself |
| `no_drop_source` | 2 | 22 | a `collect` step whose item has no loot table |
| `quest_log_full` | **0** | 27 | item 151's sweeps hold — the 14 live-3h rows of 2026-09-27 are gone |

**Worked on 2026-09-28 (five streams, one slice each; the closures are applied to the live ledger):**

| stream | slice | what the run proved | artifacts |
|---|---|---|---|
| `prereq_missing` heads | `prereqheads2` | 16 roots triaged with a proving query each; the four unspawned declared givers spawns added - **25815→25816** and **25638→25794** complete end to end, 25884 accept + 8/12 kills; **25395 and 25854 refuted** as data defects (they complete with the world data untouched) | world SQL `2026_09_29_30`; `prereqheads2-heads.tsv`; `prereqheads2-closure.sql` (16 roots / 40 live rows) |
| `objective_no_credit` | `objcredit2` | 111 open rows ranked with a verdict each; **7 rows fixed and verified** (27693, 28202, 27795, 27843, 27849) - the Stone Slab, the Tailor's Table, the Stonard spawns; 48 rows are an ITEM objective with no loot row anywhere (item 120's decision), 46 have a source and are a hunt artifact | world SQL `2026_09_29_20`; patches 0185; `objcredit2-verdicts.tsv`; `objcredit2-closure.sql` |
| `no_starter` + `accept_refused` | `nostarter2` (in flight), parent | **25707 "The Future of the Rockpool" fixed** (23 live rows): the Bloodwash Crate had `creature_queststarter` but no `UNIT_NPC_FLAG_QUESTGIVER`; 40716/28656 need a giver no data here carries | world SQL `2026_09_29_40`; `acceptrefused-closure.sql` |
| item 126's cascade | parent | the head table's cascade rows labelled `route_artifact`/`data_gap` with the proof | `prereqheads2-closure.sql` (48 rows marked) |
| the `no_drop_source` waste | `nosource` (parent) | a step whose item has no loot source anywhere now gives the quest up at the step instead of walking the whole travel budget; the crate fix above | patch 0184; `2026_09_29_40` |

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
local_sql_fixes/cpp/work.sh rebase              # re-fetch + rebase the bots branch onto origin/master
local_sql_fixes/cpp/apply-patches.sh --check    # series still applies (188 patches)
./build-trinitycore.sh --print-plan             # build mode (series vs tree)
./dev-loop.sh                                   # 24 s C++ cycle: build + deploy + restart
docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version   # which commit is live
printf 'bots problems\n' | timeout 20 script -qec "docker attach wowmidnight-worldserver" /dev/null
```
