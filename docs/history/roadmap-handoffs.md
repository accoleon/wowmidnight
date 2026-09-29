# Roadmap handoffs (archive)

Moved out of `ROADMAP.md` on 2026-09-26 (user-approved housekeeping), verbatim and in order.
These are dated session notes - the record of how the work was sequenced - not the current
plan; see [`../../ROADMAP.md`](../../ROADMAP.md) for open work and
[`../../ROADMAP-done.md`](../../ROADMAP-done.md) for shipped items.

---

## Handoff update (2026-09-25, session 3)

**Series: 59 patches** (`0059-Bots-dismount-before-a-cast-a-mounted-player-casts-n.patch`);
`trinitycore/` is back on `master` (the `bots` dev branch carries the commits);
`apply-patches.sh --check` OK; `import-rotations.sh --check` → `bot_rotation rows: 549`,
`bot_rotation_condition rows: 100` (77 of them the generated utility layer). The five-bot pool
is up (`Trailbot`, `Furybot`, `Levelbot`, `Everard`, `Hadrian`), `RestartCount = 0`.

* **Item 42 was removed** from this roadmap on the user's instruction (2026-09-25); its
  investigation (`.gps` is `Console::No` and shift-link based, `.bots position` is the
  name-based answer for a bot) is in this file's history and in `AGENTS.md`'s *Verification
  practice*.
* **Item 2's situation half landed** — see the item: the codex's per-situation lists turned six
  "AoE step cast on one target" defects into `min_targets` gates (verified A/B on a frost mage)
  and carried havoc's demon-form steps (verified in a Meta window). Both are in
  `local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql` +
  `CLASSDEX_EXTRA_STEPS`; the reader bugs and the review table are in
  `tools/rotation-compiler/README.md`. **Next for the item:** `self_aura_stacks` (an aura stack
  count) + learning a spec's proc passives, which is what the remaining codex steps need.
* **Patch 0059 came out of that verification: a mounted bot casts nothing.** The rotation, the
  quest-item use and the hearthstone were all refused with `SPELL_FAILED_NOT_MOUNTED` while the
  bot rode (13 786 failed-cast lines live) — it had been masking every rotation observation.
  Three `Unit::Dismount()` calls; the pool went from ~0 to 31 casts in the first minute.
* **The ledger re-read (2026-09-25, the ranking's tie-breaker) is not the improvement item 37
  predicted**: 261 rows / 241 open, and the largest bucket is still `prereq_missing`
  (**161 defects / 608 hits**, 0 fixed) while `no_starter` fell to 55 / 91 and `no_ender` to
  3 / 23. The gameobject fix landed and the *chain head* is still blocked somewhere else, so the
  next triage step is to rank those 161 rows by the prerequisite quest they name and check the
  head's starter kind (the residual 37 case: a `GOOBER`/`CHEST`/`GENERIC` source the core
  refuses to a player, 77 of the 840 GO-only starters) rather than to keep fixing quests one by
  one. `no_drop_source` (5 / 315, 4 fixed) and `not_takeable` (21 / 264) are the next two.
* **Test state left behind:** the havoc test bot `Havoctest` (guid 20, level 20) is parked;
  `Bot.AutoLogin.Max` is back to 5. See `AGENTS.md`'s *Test bots left in the roster*.


## Handoff update (2026-09-25, session 4)

**Series: 61 patches** (`0061-Bots-dismount-before-an-attack-a-mounted-player-cann.patch`);
`trinitycore/` is back on `master`; `apply-patches.sh --check` OK; the local image was rebuilt from
the series.

* **A mounted bot attacks nothing (patch 0061)** — the other half of patch 0059. `Unit::Attack`
  refuses a mounted player before it looks at the victim, so a mounted bot never entered combat:
  `Everard` logged `attacking 'Chasm Slime'` **2 196** times for quest 26347 with `objective total
  0` and the rotation reported `idle: out of combat (every step requires it)`. `Unit::Dismount()`
  now precedes `Attack` in `BotQuestMgr::EngageObjectiveCreature` (the `kill` step *and* the item
  hunt) and in the rotation's self-defence attack. Verified live: the mage dismounted, fought,
  killed, looted and **finished quest 26347** (`objective total 1 → 3 → 4` → step 220 turn-in).
  Worth recording: the mount **survives a relog** (it is a persisted aura — `character_aura` holds
  spell 458), which is what made a "log it out and back in" experiment look like a dismount when it
  was not; the mount-executor reference for this work is also mod-playerbots' `CheckMountStateAction`
  (dismount by distance to the target, mount only out of combat), which is the same shape.
* **The same step had a second, independent blocker: a full bag.** `Everard`'s and `Furybot`'s bags
  were 100 % full (16/16 backpack slots *plus* both equipped bags) of items the sell policy keeps
  (`Bot.AutoSell.MaxQuality = 1`, and only under bag pressure), and they are exactly the two bots
  holding the ledger's `objective_no_credit` hits (26347: mage 37 / warrior 27; 26209: warrior 30).
  A quest item still needs a free slot, so those bots could not loot *any* ITEM objective:
  `left loot item 58204 (1x) in the container: no free inventory slot`. Measured stopgap:
  `Bot.AutoSell.MaxQuality = 3` in the live config freed 26 items for 3 622 copper and the very next
  kill looted → `objective total 1`; the live config keeps `3` until **item 43** lands (the sell
  decision should be the gear advisor's verdict, not a quality ceiling). The loot-failure line now
  names its `InventoryResult` instead of claiming "no room" for every result, and the server's own
  oracle agrees the template exists (`.lookup item id 58204` → `58204 - Chasm Ooze`), so the
  refusal was space, not a missing item.
* **Also observed, not investigated: a turn-in of that quest is rejected with
  `choose-reward rejected, CanRewardQuest=true`** (`Trailbot` and `Furybot` at step 220 of quest
  26347 on the shipped image): the quest is complete and rewardable, yet the synthetic
  `CMSG_QUEST_GIVER_CHOOSE_REWARD` path (patch 0054's `SendQuestReward` / reward pick) does not
  land, so both bots sit on that step forever. No ledger reason key covers a bot-side packet
  failure; it needs its own look.
* **Test state:** `Bot.AutoSell.MaxQuality = 3` (live config only — the patched dist default stays
  `1`; **superseded by session 5 below, which reverted it to `1` when item 43 landed**); `Everard`
  is on quest 26347's turn-in step; `Bot.AutoLogin.Min/Max = 5/5`; the parked test
  bots are unchanged; `RestartCount = 0` for worldserver/bnetserver/db.


## Handoff update (2026-09-25, session 5)

**Series: 62 patches** (`0062-Bots-sell-what-the-gear-advisor-does-not-wear-roadma.patch`);
`trinitycore/` is back on `master` and the series applies cleanly; the image was rebuilt from the
series; the live config's stopgap `Bot.AutoSell.MaxQuality = 3` was reverted to `1` and the new
`Bot.AutoSell.Interval = 60` is set (the dist file documents both).

* **Item 43 shipped** — the sell decision is the gear advisor's verdict now, not a quality ceiling:
  an item is kept when `BotGearMgr::Evaluate` calls it an upgrade or a **`FutureUpgrade`** (a new
  `BotGearVerdict` flag, set by the ruleset's type-level gate *and* by `CanUseItem`'s
  `EQUIP_ERR_CANT_EQUIP_LEVEL_I`, so a looted item the bot cannot wear *yet* is not vendored before
  it can grow into it); everything else carried is sold for its vendor price, both under bag
  pressure (the loot path) and on the `Bot.AutoSell.Interval` sweep after the gear pass.
  Quest/key/protected/heirloom items, containers and zero-price items are never sold and worn
  equipment is not scanned. Verified live: `Trailbot` 11 / `Furybot` 20 / `Levelbot` 15 / `Hadrian`
  16 / `Everard` 2 items sold, carried items 12–16 → **1–4**, worn gear identical, both
  `Quest`-class maps and both bags kept, Hearthstone and water kept (vendor price 0) while the two
  scrolls went. Design + evidence: `ROADMAP-done.md` item 43, `AGENTS.md` *Selling what the advisor
  does not wear*.
* **The bag sink is gone**, so the ITEM-objective path can no longer stall on a full bag: quest
  26347 (the Chasm Slime objective of patch 0061) completed with the earlier stopgap and the pool
  now carries 1–4 items each.
* **Next quest-side defect, found while verifying this**: a bot on quest 26209 logs `waiting to use
  the quest item on the remaining objective (objective total 0)` **with** the quest item (`58362`)
  in its bags — that objective's credit path is the next thing to look at, and its ledger row
  (`objective_no_credit`, 33 hits, class 1) is the work-list entry.
* **For the next investigator:** the throwaway `.bots gear <bot> 999` item dump was removed again,
  so there is still no console way to print an item's quality/type — `.lookup item id <id>` gives
  the *name* only, and `ItemSparse.db2` (where `ItemTemplate::Quality` comes from) is the one DB2
  table the repo's reader cannot decode. Re-adding the dump is ~20 lines in `cs_bots.cpp`'s
  `.bots gear` handler: print `proto->GetQuality()/GetClass()/GetSubClass()/GetInventoryType()` for
  `ForEachItem(ItemSearchLocation::Inventory)` plus the equipment (`EQUIPMENT_SLOT_START..END`) and
  container (`INVENTORY_SLOT_BAG_START..REAGENT_BAG_SLOT_END`) slots.


## Handoff update (2026-09-25, session 6)

**Series: 63 patches** (`0063-Bots-the-cross-map-taxi-the-map-change-a-client-trig.patch`);
`trinitycore/` is back on `master` and the series applies cleanly; the image was rebuilt from the
series; the live config's test-only `Bot.AutoLogin.Max = 20` is back to `5` and the test bots are
parked.

* **Item 5's two named gaps are closed** (the item carries the detail):
  * **the portal lands a bot** — the earlier "accepts the cast and never moves the bot" was the
    *manual probe*, not the portal: the spell has a cast time and ends in a far teleport, which the
    plan's phase 2 waits out. Driven by the plan, a bot in the Stormwind portal room took `Portal to
    Valdrakken` (entry 620458, spell 393590) and **landed on map 2444 at (248, -1065)**, then
    continued the route there.
  * **the cross-map taxi flies** — the mode was *disabled*, not broken (the estimate refused off-map
    destinations; the route travel acted only on portal/transit). Now: off-map pricing (a
    map-changing leg at `TAXI_MAP_CHANGE_SECONDS`, the landing walk marked `approx`), the route-travel
    taxi branch, and `BotMgr::ContinueTaxiAtMapBoundary` doing the map-boundary work of
    `CMSG_MOVE_SPLINE_DONE`. Verified: `Varien` Goldshire → Auberdine (11 hops, 965 s of air, fare
    80 182 copper) → `taxi flight reached the map boundary; continuing onto map 1 at node 7 of path
    2301` → `arrived on map 1 for guide '...Darkshore (5-70)'`.
* **Cost of a crossing, measured**: the fare is the core's own `TaxiPath.Cost` — 80 182 copper for
  Stormwind → Auberdine — so a levelling bot takes the boat; the taxi is a rich bot's mode.
* **Trap for the next travel verification**: a bot logged out *mid-flight* comes back flying
  (`characters.taxi_path` restored, the rest of the route rebuilt) and the taxi plan *waits* for that
  flight — clear `characters.taxi_path` first or the run watches someone else's flight (which cost
  half an hour here before the reset).
* **What is left in item 5**: teleport items / mage `Teleport:` spells, Zygor's per-step `nohearth`,
  measured (LibTaxi-style) hop times, scripted rides / vehicles.
* **Test state**: `Bruce` (parked, moved to the Stormwind portal room on map 0) and `Varien` (parked
  on map 1 with the Darkshore cursor; its money was raised to 200 000 for the fare test and is back
  to 4 200) — both `enabled = 0`, so the documented five-bot pool is unchanged.



## Handoff update (2026-09-25, session 7)

**Series: 64 patches** (`0064-Bots-every-compiled-guide-is-a-selectable-route-band.patch`);
`trinitycore/` is back on `master` and the series applies cleanly; the image was rebuilt from the
series; the live config's test-only `Bot.AutoLogin.Max = 8` is back to `5`.

* **The guide-coverage check answered "is nearly all of Zygor compiled and usable?" with *no /
  nearly***: the *data* is nearly complete (645 guides / 147 862 steps, 17 950 of 17 951 referenced
  quests present in `quest_template`, 569 guides map-resolved from 426 zones, all eight step actions
  handled), while the *usable routes* were **57 of 645** — `bot_guide_map` held only the 13
  hand-authored race starter guides and everything else had to be found through Zygor's sparse
  `next=` metadata (107 links). Patch 0064 derives the selection rows from the guides' own
  band/faction data (the band data was already compiled and unused) and keeps the candidates light,
  so **292–313 guides are selectable per level band** — design, numbers and the recorded limitation
  in `ROADMAP-done.md` item 44 and `AGENTS.md` *Guide selection: every compiled guide is a
  candidate*.
* **Nothing else in the guide layer changed**: the persisted cursor still wins over selection, the
  `next=` chain still drives progression for a bot that has one, and the pool's five bots resumed
  their cursors unchanged through the session.
* **Test state**: `Bruce` (parked; moved to Goldshire on map 0 for the selection test), `Halian`
  (parked, level 1) and `Havoctest` (parked on map 1, level 20) — all `enabled = 0`; their cursors
  were cleared for the test and now carry whatever the test selected.
* **Next**: the open items are unchanged (item 2's stack/proc gates, item 5's teleport items /
  `nohearth` / measured hop times, item 6's `PROGRESS_BAR`), plus the two quest-side defects from the
  session-6 handoff (quest 26209's item-use objective and quest 26347's rejected choose-reward).

## Handoff update (2026-09-26, session 8)

**Series: 65 patches** (`0065-Bots-Chromie-Time-Timewalking-Campaigns-server-suppo.patch`, applied by
the image build; `apply-patches.sh --check` OK); `trinitycore/` is on the `bots` dev branch with the
commit (`433fa05169`) published, and the local image is rebuilt from it (the C++ is in the image; the
world data is bind-mounted and re-applied by the updater). The five-bot pool is up
(`RestartCount = 0`) and item 12 — **Chromie Time** — **shipped**: the design, the evidence and the
gaps are in `ROADMAP-done.md` item 12 and `AGENTS.md` *Chromie Time (Timewalking Campaigns)*.

* **What landed**: the UIChromieTimeExpansionInfo DB2 store (client data + the two hotfix tables),
  `Player::SetChromieTime` + the level band (entry 10..69, hard exit at 81 with the return to the
  capital), `characters.chromieTimeExpansionId` with its save/load, `CONDITION_CHROMIE_TIME` (61),
  the LFG timeline mask, `SPELL_EFFECT_SET_CHROMIE_TIME`, the CMSG select handler + gossip-40 shell +
  the `npc_chromie_timewalking` deselect script, `.chromietime [list|off|<era|id>]` (RBAC 1012) and
  **`.bots chromietime <botname> [<era|record id>|off]`** (RBAC 1013) — the path a bot uses, since
  bots never receive packets.
* **Verified live**: the state round-trips through the character row (`field=5 mask=0x9 flags0=1`
  before and after a relog), the shipped world condition rows flip with it (terrain swap 1190
  "applies: yes" → "no" in the Cataclysm timeline), and `.character level <bot> 81` clears it.
* **Known gaps (both recorded in `ROADMAP-done.md` item 12)**: the LFG random pool is empty for
  *everyone* in this dataset (67 `LFG_TYPE_RANDOM` records, 0 with a map difficulty, so
  `LoadLFGDungeons` drops them all), so the mask filter is wired but unobservable; and the client's
  own rendering (the timeline list opening, the CTR packet being accepted) can only be seen with a
  game client — the option → client-UI ids themselves come from this client's `GossipNPCOption.db2`
  (records 32282/31216 for options 51901/51902).
* **Test state**: `Levelbot` was levelled to 80/81 and back to 16 and left with the timeline off;
  `Hadrian` had a timeline set and cleared. Every bot's `chromieTimeExpansionId` is 0 and the 5-bot
  pool is intact. **Chromie Time is a `Player` state, so players and bots share it** — a human picks
  a timeline from Chromie's gossip menu (option 51901/51902 → the client's own timeline UI, then
  CMSG_CHROMIE_TIME_SELECT_EXPANSION), a bot gets it from `.bots chromietime` (or its row); nothing
  auto-selects one for either side, and both are bound by the same entry band 10..69 and the level-81
  hard exit.
* **Next**: unchanged open items (item 2's stack/proc gates, item 5's remaining crossing modes, item
  6's `PROGRESS_BAR`), and — now that the state exists — a *bot policy* decision: whether the pool
  should enter a timeline on its own (nothing sets one automatically today).

## Handoff update (2026-09-26, session 9) — extended (patches 0067-0070 + data)

**Series: 66 patches** (`0066-Bots-enter-Chromie-Time-automatically-and-log-th.patch` on top of the
0065 port); the image is rebuilt from it. **The pool now runs `Bot.AutoLogin.Min = 20` /
`Max = 40`** at the user's instruction (25 rostered, 20 enabled, 20 online at the time of writing),
and every bot enters the **Dragon Isles** timeline (16) automatically on reaching level 10
(`Bot.ChromieTime.Expansion = "df"`).

* **Chromie Time is shipped and measured** (items 12 + 45): quests scale 30 → 60 and 410 → 8150 XP at
  bot level 60 between no timeline and `df`; creatures do not scale (item 45, needs a decision).
* **The pool is stalling on a known quest defect** (quest 26209's item-use objective — the `use` step
  reports `objective total 0` and the turn-in rewind loops), which is the top workstream: fixing it is
  what turns the fleet's leveling from "some bots progress" into "the route advances". The triage
  ledger is the work list (`characters.bot_problematic_quests`).
* **The controller stopped grinding on quests the server cannot run (patch 0067)** - the fleet had
  three bots looping on quest 26209 for hours (its objectives are spawn-less, item 46): a rewind that
  finds no objective progress across 3 round trips now gives the quest up for the route, the step
  watchdog does the same, the step dispatcher refuses a quest in that set, and a *declined* quest
  (new `quest_declined` reason, item 48) skips its steps instead of being re-attempted. The same
  patch makes a quest item have to be *this quest's* item (all vanilla quest items look alike) and
  stops reading a `PROGRESS_BAR` objective as if it were trackable (item 6's last slice). Live effect:
  `Bot 'X' giving up on quest 26569 after 3 rewind(s) with no objective progress` /
  `Bot 'X' declining quest 26215 (...)` / `Bot 'X' skipping quest 26228 as well: its prerequisite
  26215 was given up on for this route`, and the log's dominant activity turned into
  `step 30 (collect) quest 47: hunting 'Kobold Miner'` - the fleet quests again.
* **Parallel work**: the four read-only design investigations finished (item 2's stack/proc gates,
  item 5's travel residual, item 6's `PROGRESS_BAR` - now implemented, and the quest-defect triage);
  their findings are items 45-49 and the designs the next patches follow.

### Session 9, second half: what the monitoring pass turned into

**Series: 72 patches** (`0067` through `0072`); the world-data fixes are a local SQL file, and the
rotation data/tooling is committed beside the series. The pool runs `Bot.AutoLogin.Min = 20` /
`Max = 40` (21 online while a test bot was being used, 5-bot era is over) and every bot enters the
**Dragon Isles timeline** on reaching level 10.

| what | patch / file | live evidence |
|---|---|---|
| The controller stops grinding on quests the server cannot run | `0067` | `giving up on quest 26209 after 3 rewind(s) with no objective progress`; `declining quest 26215 (...)`; the log's dominant activity became `step 30 (collect) quest 47: hunting 'Kobold Miner'` and the Westfall cursor went step 14 → 141 |
| A declined quest's successors are skipped too | `0068` | 40 × `skipping quest 26228 as well: its prerequisite 26215 was given up on for this route` |
| Rotation condition stack gates (item 2) + the frost mage Ice Lance row | `0069` + `tools/rotation-compiler/*` + `local_sql_fixes/characters/2026_09_26_00_*` | `rotation spell 30455 waits for 2 stack(s) of its own aura 44544 (has 1)` then `rotation cast spell 30455`; the row is `spec 64, spell 30455, self_aura 44544, self_aura_stacks 2` and the spell moved from index 6 to 2 |
| The teleport travel mode (item 5) | `0070` | `teleport 19 s vs walk 322 s (teleport 'Dustwallow to Stormwind Teleport' (spell 42710), 62 yd from the landing)` → `took the teleport spell 42710 and landed on map 0 at (-8388, 263)` |
| Measured hop times (item 5's last slice) | `0072` + `local_sql_fixes/characters/2026_09_26_02_*` | `measured hop kind 1 (596 -> 5, stops 0/0) took 43 s; its average is now 43 s`; `4 measured travel hop(s) loaded`; `taxi 90 s (node 583 -> 584, 2 hop(s), 53 s in the air (measured)` |
| A prerequisite that can never be taken cascades to its successors | `0071` | `skipping quest 26257 as well: its prerequisite 26252 cannot be obtained (no starter of any kind)` |
| World data: 27 quest starters, 1 gameobject starter, 1 drop source | `local_sql_fixes/world/2026_09_26_01_world_quest_relations.sql` | the file applied as RELEASED with no updater error; `creature_queststarter` for the sampled quests 65118/65120/65992/70124/72709 present, `gameobject_queststarter` for 66000 present, `creature_loot_template.Item = 58952` present (the fork's own row); every row carries its evidence and the file lists what it deliberately did **not** touch |

**New roadmap items recorded this session** (all with the evidence in their section): **45** creature
levels do not scale with a timeline (needs the user's call: per-player scaling vs a bot-side policy vs
accept it), **46** quest 26209's objectives are spawn-less and its item has no effect (needs the
user's call), **47** every created character carries weekly auto-push quest 55660 "Time Trials" as
COMPLETE with no ender, **49** the LFG random pool is empty dataset-wide (67 random records, 0 with a
map difficulty), **50** the declined-quest cascade (fixed by `0068`).

**Shipped image verified (2026-09-26):** `worldserver --version` = the series tip
(`47a045474623`, bots branch), `RestartCount = 0`, and on the *image* binary: `.chromietime list`
returns the 9 records, `.bots chromietime Trailbot` → `is in Chromie Time 16 - df (expansion mask
0x200, content tuning 2907)`, the manager loads `101 condition(s)` (the stack gate), the travel
manager logs `7 travel modes ... 709 teleport spell(s) indexed`, and the pool is `20 enabled of 26
rostered, 20 online`.

**Items 5 and 6 are complete** (teleport mode + measured hop times; the `PROGRESS_BAR` read fix).
What is left of the *open* list is small and mostly not implementation work:

* **item 2's tail** - a `self_aura_timer` column (Voltaic Blaze needs "Flame Shock has ≤6 s left") and
  the proc-provider passives this tree's spell scripts do not produce (there is **no Icicles/Freezing
  code anywhere**, so Glacial Spike/Freezing rows would be dead data). A timer column is implementable
  without the data gap; the stack half shipped as `0069`.
* **item 45** (creature levels do not scale with a timeline) and **item 46** (quest 26209's
  spawn-less objectives) - both need the user's call, recorded in their sections.
* **items 47/49** (the auto-pushed quest 55660 with no ender, the empty LFG random pool) - data
  projects, not bot work. The questing side now has a healthy feedback loop: the triage ledger is
the work list, the controller retires what the server cannot run, and the world-data fixes in
`local_sql_fixes/world/` are what make the quests *work* instead of merely being skipped.

## 2026-09-29 (late) - the dungeon-death round: 0200-0207 live, the wipe loop open (handoff)

**Resume from this state.** Live == image == `TrinityCore rev. 9ee4123f3280`; series **207 patches** at
`bots` `9ee4123f32`, applies cleanly to `origin/master` `edabc454d0`; 23 bots online, `RestartCount 0`,
no cores; the live conf carries `Bot.Dungeon.MaxPackSize = 5` plus the two guide keys patch 0196 reads.
Everything is committed here (outer tree clean) and in `local_sql_fixes/cpp/patches/` (0200-0207). **No
slice is running and no slice branch is left**: the four stale stacks from earlier sessions, the
orphaned `cape84finish` worktree and 89 delivered branches were reaped (`wow-prune-slices` is the tool
for that now, not a prose rule in AGENTS.md).

**Verified by a run.** The departure teleport (0201/0202) and the pull hold (0204): `slice-stockade2`
tore a live run down four times - every member back on map 0, 0 assertions, 0 segfaults,
`RestartCount 0`, the hold firing and releasing at 8 s (proved against
`Bot.CorpseRecovery.Enabled = 0`). The tank coverage and the healer-never-the-reference rules (0205):
0 healer-reference lines, 34 coverage picks. The stand-off (0203) mechanism: the band is re-issued and
re-established at 24.5 yd; its mortality effect is unmeasured (the baseline and the new runs are not
comparable workloads).

**Not verified by a run.** 0206 and 0207 (the two ceiling rules that follow from the taunt finding) are
live on the strength of the compiled code plus the slice evidence that motivated them, not of a
passing A/B - the operator stopped the work.

**The next piece of work is item 218, the wipe policy.** The deaths are the loop, not the pull: one
Stockade run on the 0207-era binary measured **30 deaths in 494 s** (1 pull, 4 kills, killers spread
over seven creatures), and the round before **26 deaths in 452 s** with deaths 2-7 inside one
engagement at the same two coordinates to 0.1 yd (corpse recovery revives in place, the party never
breaks contact). Port one of two reference implementations: Voidspark's `State_Idle` disengage +
regroup-at-entrance with `State_Dead`'s reclaim-away-from-camp, or stefalwow's `HandleDeathInDungeon`
(revive at `GetEntranceLocation()`) with its healer resurrect queue. Also open: **219** the guide
table's keying and duplicates (map 870 keeps 1 of 25 guides, raid guides keyed to continents, Tomb of
Sargeras ×6) and **220** the LFG/tank items the mines do better (offline-pool fills, ack on the
proposal send, the tank peel chain, the widened condition key).

**Tools** (each `.omp/tools/*.ts`, mounted as `xd://<name>` at session start): `wow_stack` (slices),
`wow_client` (headless client), `wow_db2` (client data), `wow-update-third-party-cores` (fetch/update
the five mines), `wow-prune-slices` (prune delivered `slice/*` branches). The narrative of this round
is `docs/history/framework-log.md` -> *The dungeon-death round*; the per-item evidence is in
`ROADMAP-done.md` (209, 212-217) and `ROADMAP.md` (218-220).

