# WoW: Midnight — bots: handoff & roadmap

Planning state for the **player bot framework** workstream, moved out of
[`AGENTS.md`](AGENTS.md) on 2026-09-24 (legacy item `4.14`). `AGENTS.md` keeps the current
status, the architecture/feature sections, the configuration and the build/verify
commands; this file keeps the flat, priority-ordered roadmap and the context-cleared
handoff (a snapshot as of 2026-09-25, at the end of the file).

**The roadmap is one flat list.** *Open work* comes first, ranked, each item with its
full plan; then *Done*, one line per finished item with its patch and a pointer to the
`AGENTS.md` section that documents what shipped. Nothing is nested any more, and every
item shows its **legacy number**, so references written under the old two-level scheme
(*roadmap item 6/7/11/13*) still resolve — see *Legacy reference map*.

---

## Open work

**Work list, ranked by payoff ÷ effort (2026-09-25).** This supersedes the earlier narrative
payoff order. The ranking is against the goal — a bot that finishes its Zygor route
unattended — and its tie-breaker is the live `characters.bot_problematic_quests` ledger
(261 rows, 241 open, measured 2026-09-25; the largest bucket is `prereq_missing` at
161 defects / 608 hits, so item 37's gameobject fix did *not* end that cascade — see the
handoff note at the end of this file):

| # | item | ease | payoff | live evidence |
|---|---|---|---|---|
| 1 | **37** gameobject quest giver/ender (new) | S–M | **L** | ✅ **done 2026-09-25 (patch 0052)** — `no_starter` 50 defects / 83 hits (4 fixed), `no_ender` 3 / 23, and the head of the `prereq_missing` cascade (102 / 266 — the largest bucket) |
| 2 | **36** `.bots teleport` / `position` / `save` | S | M–L (leverage) | ✅ **done 2026-09-25 (patch 0053)** — and it exposed a real bug: a bot teleport neither moved the bot nor cleared `WaitingForTeleportAck`, so every later one was refused |
| 3 | **4** residual — autogear weapon slots + quest-reward picks | S–M | M | ✅ **done 2026-09-25 (patch 0054)** — and it found that bots never learn the Dual Wield / Titan's Grip flags, so the whole off-hand slot was unusable |
| 4 | **9** residual — Victory Rush's "kill that yields XP" gate | S | S–M | ✅ **done 2026-09-25, no code needed** — the engine's `CasterAuraState` check *is* the gate (47 live casts of `34428` prove the chain runs) |
| 5 | **6** residual — `CRITERIA_TREE`, then `PROGRESS_BAR` | M–L | M (deferred) | ✅ **explained 2026-09-25 (patch 0055)** — both are **core-credited** (`QuestObjectiveCriteriaMgr` / `IsQuestObjectiveProgressBarComplete`), so the "handler" the item asked for must not be written (it would fake progress); the ledger now names the unmet criterion instead. 1 727 guide steps, 0 live ledger rows |
| 6 | **2** — ClassCodex per-spec condition rows | M–L | M–L | 🔶 the **placement** half (2026-09-25, `PRIORITY_OVERRIDES`) and the **situation** half (the same day: the codex's per-situation lists turned six AoE-on-a-single-target steps into `min_targets` gates, plus havoc's demon-form steps) are done and verified live; what remains is the *stack/proc* gates, which need a `self_aura_stacks` column and the spec's proc passives learned |
| 7 | **5** residual — taxi / flight master, then mount-for-real | M | **L** | ✅ **done 2026-09-25 (patches 0057/0058)** — the taxi flies the guide's hops over the core's own graph (`node 2 -> 582 … boarded the taxi … landed from the taxi`) and the mount is real (`already mounted, 14.0 yd/s`); what is left is the portal/boat/transit edge data and the cross-map taxi boundary handshake |
| 8 | **10** residual — phase the bot into its target's phase | M–L | S (today) | ✅ **done 2026-09-25 (patch 0056)** — the bot steps into the target's phase for the step and `Advance` removes it; verified on the phase-169 Dun Morogh target that patch 0050 could only report |
| 9 | **12** Chromie Time port | **L** | L (structural) | prerequisite for scaled levelling and the `Dungeoning` goal, not a current blocker |

Item `4b` below is the *design* of the already-delivered item 4 — kept for the rationale only.
Items 1, 3, 4, 7 and 11 are done (see items 26, 27, 28 and 25); what item 3 left behind is
*per-spec* condition rows, which is item 2's job.

---

### 37. GameObject quest starters/enders — accept and turn in through a gameobject (new 2026-09-25, rank 1) — ✅ done 2026-09-25 (patch 0052)

The controller only ever accepts from and turns in to a **creature**: `DoAccept` resolves
`creature_queststarter`, `DoTurnIn` `creature_questender`. A quest whose only relation is a
`gameobject_queststarter`/`gameobject_questender` row — the Elwynn wanted posters (quests 184,
46, 123, 26152), quest 37, and everything behind them — is recorded as `no_starter`/`no_ender`
(with a detail that already says "only a gameobject_queststarter row"), and every successor in
its chain is then recorded as `prereq_missing`. That is the single largest bucket on the
board: **one controller gap is the head of 60 % of the ledger's hits** (`prereq_missing`
102 defects / 266 hits, `no_starter` 50 / 83, `no_ender` 3 / 23), and AGENTS.md had already
named it the root cause of the Elwynn/Exile's Reach chains.

The **core side already supports it**: `WorldSession::HandleQuestgiverAcceptQuestOpcode`,
`...ChooseRewardOpcode`, `...QueryQuest` and `...RequestReward` all resolve their source
through `ObjectAccessor::GetObjectByTypeMask(..., TYPEMASK_UNIT | TYPEMASK_GAMEOBJECT |
TYPEMASK_ITEM)` and validate `object->hasQuest` / `hasInvolvedQuest`
(`QuestHandler.cpp:47/95/203/349/387/515`). A gameobject guid is a first-class quest source
in the core; only the bot's *resolution* of it is missing.

Plan:
1. **Resolve.** Give the starter/ender lookup a gameobject branch: the quest's
   `gameobject_queststarter` / `gameobject_questender` entries, then the nearest spawned,
   phase-compatible gameobject of that entry — the spawn search + phase filter patch 0047
   already uses for `CreditGameObjectObjective`.
2. **Interact.** Walk into interaction range, face it, and take the *faithful* path first
   (patch 0031's precedent): `GameObject::Use` (what a client's click runs, and what a
   scripted goober expects), then the existing synthetic accept/turn-in path with the
   **gameobject guid** — the same packet builder `DoAccept`/`DoTurnIn` already use for a
   creature guid.
3. **Stop reporting.** `DescribeMissingStarter`/`DescribeMissingEnder` no longer classify the
   gameobject case as a defect; keep the "no relation at all" case.
4. **Verify by the ledger.** Quests 37/45/59/71 and 184/46/123 must leave
   `no_starter`/`no_ender`, and their chains stop producing `prereq_missing`. The ledger
   reading is the acceptance test, not a log line (see *Verification practice* in AGENTS.md).

**Shipped as patch 0052.** `BotGuideMgr::GetQuestStarterGameObject` builds the reverse map from
`ObjectMgr`'s `_goQuestRelations` (entry → quest only; the ender side has
`GetGOQuestInvolvedRelationReverseBounds`), loading **853** gameobject starters — the
distinct-quest count of the table. `BotQuestMgr::UseGameObjectQuestSource` walks to the source,
runs `GameObject::Use` and then the synthetic accept / choose-reward with the gameobject's guid;
`DoAccept`/`DoTurnIn` try the creature first and fall through, and the reward packet became one
shared file-local `SendQuestReward`. A source the core refuses (a non-`QUESTGIVER` gameobject —
a player may only interact with that type) still reaches the ledger, now naming the entry and
type.

Verified live on the bot parked on exactly this defect (`Everard`, cursor 109 = the quest-37
turn-in, `no_ender` ×18):

```
Bot 'Everard' turned in quest 37 at gameobject 'A half-eaten body' (entry 55)
Bot 'Everard' accepted quest 45 from gameobject 'A half-eaten body' (entry 55)
Bot 'Everard' step 113 (turnin) quest 45: walking to gameobject 'Rolf's corpse' (entry 56) to turn in quest 45 (119 yd away)
Bot 'Everard' turned in quest 45 at gameobject 'Rolf's corpse' (entry 56)
Bot 'Everard' accepted quest 71 from gameobject 'Rolf's corpse' (entry 56)
```

Quests 37/45/71 are rewarded, the cursor moved 109 → 134, and `no_starter`/`no_ender` stopped
being written at 18:14–18:16 while `prereq_missing` kept arriving at 18:24 — the ledger stayed
live, so the absence is the fix, not a stalled bot. Both directions and the walk branch fired.
Remaining: the GOOBER/CHEST/GENERIC sources (77 of the 840 GO-only starters, 4 ender
relations) stay on the triage list, since the core's interaction rule refuses them for a human
too.

### 2. Rotation priority lists authored from ClassCodex (legacy `4.11`)

Requested 2026-09-25. The rotation system already *is* a priority list: `bot_rotation`
rows are an ordered list per spec (`step_index`, `spell_id`, `min_level`), loaded from SQL
into an in-memory vector per spec (`BotRotationMgr::_stepsBySpec`), and `UpdateBot` walks
it in order and fires the **first** spell whose gates pass — i.e. "take the next action in
the priority list". Baseline rows (`100000 + class`) and spec rows use the same structure,
and `character_bot_rotation` overrides per bot. Two things are thin: the source list is
Blizzard's Single Button Assistant, which deliberately omits utility (interrupts,
defensives, racials, pets, hero talents), and only Fury + the four baseline self-buffs have
hand-authored `bot_rotation_condition` rows (everything else relies on
`DefaultGatesPass`).

Reference for authoring: the client ships **ClassCodex**
(`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`, 13 001 lines, plus
`Sections/Rotation.lua` + `Shared/RotationFormat.lua`). It holds, per class → spec →
**hero-talent variant** (`heroRequired`/`heroExcluded`) → level band, an **ordered `steps`
list of human-readable priority entries** with `{spellId}` placeholders, e.g. *"Cast
{43265} if you have a {81136} proc and {434157} is not currently active"*, *"in AoE (5 or
more targets)"*, *"Cast {49028} on cooldown"*, *"Use {206930} as a filler"*. It is prose
for human players, so it cannot be executed directly — but it is exactly the knowledge our
condition layer lacks (and it covers utility the SBA list never had).

**Step (a) is done (2026-09-25):** `tools/rotation-compiler/compile_classcodex.py` reads the
addon prose (via `lua`) and emits a reviewable draft (`build/rotation/classcodex_conditions_
draft.sql`, every row carrying its source text) plus a per-spec report of everything it
refused to map. Guards that make the draft trustworthy: instructions only (not threshold
notes), self-vs-target kept apart, hero-talent steps skipped, self-defeating gates dropped
(*"Rip requires Rip"*), rows only for spells in that spec's compiled list, DoT-upkeep steps
left to the engine's default gate, and `--safe-only` for gates that hold for a **talent-less**
bot. Two findings from doing it:

* **Hazard:** the prose describes a *talented* character, so an aura/proc gate ("Cast X with a
  Y proc") can *silence* an ability for a bot that never gets the proc. Those rows are
  review-only; the first committed row is talent-independent (shadow `SW:D` execute gate,
  `target_hp_max = 20`).
* **Placement, not just gates:** the engine casts the **first** step whose gates pass, and in
  the compiled SBA list the execute ability sits at step 13 of the shadow list — behind
  thirteen steps that are ready almost every tick — so a *correct* gate there is nearly
  unreachable (verified live: `32379` was never reached in a murloc fight until it was
  temporarily moved to index 0). Making the drafts actionable therefore needs a per-spec
  **priority override** in the compiler (execute/high-priority threshold steps early,
  fillers late), not only new condition rows.

Note (2026-09-25): patch 0038 already covers the *class-wide* utility layer — one interrupt
and one defensive per class, generated by the compiler, verified live (item 27). What is left
for this item is the *spec/talent-level* refinement: the per-spec gated steps (Arms/Protection
warrior, the defensive each spec actually wants, `Fury`'s `Die by the Sword` vs `Shield Wall`,
...) that the ClassCodex prose describes, reviewed row by row as above.

Plan: (a) a `tools/rotation-compiler` pass that pattern-matches the prose and emits a
**reviewable SQL draft** of `bot_rotation_condition` rows (`if you have a {X} proc` →
`self_aura = X`; `N or more targets` → `min_targets = N`; `on cooldown` → `in_combat = 1`;
`below N %`/`about to die` → `self_hp_max`; `filler` → lowest priority), never
auto-applied, with the matched source text kept as a comment so a human can audit it;
(b) use it to fill Arms/Protection and the other class defaults, plus utility steps
(interrupt/defensive) as explicitly gated low-priority entries; (c) treat hero-talent
variants as a later refinement (bots have no hero talents selected, so the current default
variant is fine). **Explicitly keep the runtime as the "first passing step" walker** — no
new queue machinery is needed; that framing is already the design.

**The placement half is done (2026-09-25).** The item's own finding was that a *correct* gate
placed too late is indistinguishable from a row that does not fire (the shadow execute sat at
index 13 behind thirteen always-ready steps and never fired until it was temporarily moved to
index 0). `tools/rotation-compiler/compile_rotations.py` now carries a per-spec
`PRIORITY_OVERRIDES` table that moves such steps to the front of the compiled list (everything
else keeps its SBA order) — `258: [32379]` for the shadow priest — and since the utility layer
is injected afterwards, an overridden spell ends up behind only the interrupt (index 0) and the
defensive (index 1), both of which are closed almost all of the time. Verified live: SW:D moved
13 → 2 and the shadow priest then logged `rotation cast spell 32379 on 'Riverpaw Mongrel'` in an
ordinary fight. The table is for placement only; whether a step may fire stays the condition
layer's job.

**The situation half is done too (2026-09-25)**, and it was the *biggest* thing the codex had
to give — but not the one the plan expected. Reviewing drafts against the engine found three
reader bugs first (a bare-spell step `{47568}` was not read as an instruction, so five specs'
lists looked empty; *every* `{id}` in a step counted as a spell the step names, so
`"Cast {391528}. Always line up with {106951} and {5217}"` drafted three rows; a passive id in a
`Cast` line was drafted). With those fixed the real finding is: **the SBA list is not
situation-aware.** Blizzard ships one order for every situation, so six AoE steps sat ahead of
their spec's single-target fillers and the engine - which casts the first step whose gates pass -
used them on one mob (frost mage `190356` Blizzard before Ice Lance/Frostbolt, frost DK `207230`
Frostscythe, feral `285381`/`213764`, devastation `357211` Pyre, assassination `1247227` Crimson
Tempest). ClassCodex's **per-situation** lists make "AoE list names it, single-target list does
not" a derivable gate, so those six now carry `min_targets` (Pyre 3 - the prose's own number -
the rest 2) in `local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql`.
Verified live on a parked frost mage: no `190356` against one `Bandit`, `190356` ×4 in a five-mob
murloc camp. Two steps were carried as *steps* rather than gates (`CLASSDEX_EXTRA_STEPS` in the
compiler): havoc's `210152` Death Sweep / `201427` Annihilation, gated on the demon-form
transform aura **162264** (not the cast spell's own `191427`, which never fires) and on
`min_power`, verified with `rotation cast spell 210152 on 'Murloc'`.

**What is left is a layer gap, not a data gap.** Every remaining codex step needs a gate
`bot_rotation_condition` cannot express: an **aura stack count** (Glacial Spike at 5 Icicles,
Ice Lance at 2 Fingers of Frost), a **timer** (Voltaic Blaze when Flame Shock has ≤6 s), or a
**proc provider** the bot has not learned (Slicing Winds, Drain Soul, Frostfire Bolt). The next
concrete step is therefore a `self_aura_stacks` column plus learning a spec's proc passives (the
patch-0042 trick that made Victory Rush work) - then those rows can be carried too. Two data
findings from the same pass: `232670` "Shadow Bolt" is the list's own `686` under a second id (a
duplicate, not a gap), and **neither the SBA list nor the codex Havoc entry names Demon's Bite**,
so a havoc bot is Fury-starved by data. The full review table is in
`tools/rotation-compiler/README.md`.

**A prerequisite bug found while verifying any of this (patch 0059).** A mounted player cannot
cast anything (`SPELL_FAILED_NOT_MOUNTED`, 88) and the travel mount executor never dismounted, so
the rotation, the quest-item use and the hearthstone were all refused for a mounted bot - 13 786
failed-cast lines and five pool bots killing by auto-attack. Three `Unit::Dismount()` calls took
the pool from ~0 to 31 casts in the first minute. Nothing in this item's data work could have
been observed before that.

### 4. Bot autogearing runtime (`BotGearMgr`) (legacy `4.8`) — ✅ done 2026-09-25 (patch 0041)

The levelling bot looted and auto-sold but never *wore* anything, so it fought to 60 in starter
rags. `BotGearMgr` closes that: it scores a carried item against the compiled Zygor weights for
the bot's rotation spec, validates it (mapped type, the positive min-level limit and the
negative armour-type tolerance, core `CanUseItem`, uniqueness, quest-item and heirloom
protection) and equips the best candidate per slot — hooked immediately after
`BotLootMgr::LootCreature`, on a 5 s `BotAI` catch-all (which also covers login and level-up)
and on logout. `Bot.AutoGear.Enabled` / `MinQuality` / `SellReplaced` configure it, and
`.bots gear <botname> [<limit>]` (RBAC 1008) prints the verdict for every carried item.

The one defect the first live run found is fixed: the equip sequence now mirrors
`HandleAutoEquipItemOpcode` (`CanEquipItem` → `RemoveItem` the candidate out of its bag →
`EquipItem` → `StoreItem` the replaced item into that bag slot). `EquipItem` alone only applies
the mods/visuals and leaves the item in the bag, so the bot re-equipped the same item on every
pass (`score 0.0 > 0.0`, five times). Verified live: `Bot 'Levelbot' equipped MACE (item 781)
in slot 15: score 5.1 > 3.4` with `character_inventory` holding the mace in slot 15 and the
replaced item back in the bags; a granted cloak fills the empty back slot once and stays there;
the verdict path refuses real loot by type (`MAIL is not usable by this class/spec` for a frost
mage, `TH_AXE`, `MISCARM` for a holy paladin) and refuses non-equipment (Hearthstone, a sack,
water, a gem). The armour/stamina weights are small by design (0.01), so the log prints two
decimals. → `AGENTS.md` *Bot autogearing*.

**Residual (item 4) is now done too (patch 0054, 2026-09-25).** The hand-rolled weapon-slot
heuristic is gone: `GetCandidateSlots` mirrors the addon's `get_slots_by_type` + `GetValidSlots`
(ranged/relic in the **main** hand — the old mapping named the ranged slot this client no longer
has, so a bow could never be equipped — thrown in the off hand, the rogue-subtlety /
rogue-outlaw / enhancement-shaman off-hand weapons, `CanDualWield` mirroring
`CanPlayerDualWield` including Fury's Titan's Grip from 14), and `GetTargetSlot` then asks
`Player::FindEquipSlot` which candidate this bot may actually use, so the core owns dual wield,
Titan's Grip, "another two-hander is in use" and the shield/holdable rules. The piece that made
it work is `EnsureOffHandAbility`: the core gates the off hand on `CanDualWield` /
`CanTitanGrip`, which the Dual Wield passive and the Titan's Grip talent set — and a bot never
learns either, so `FindEquipSlot` refused the off hand outright. The advisor's own table now
grants the flags (Titan's Grip without the talent's damage penalty). Quest **rewards are
picked**: `PickBestQuestRewardIndex` scores every item choice with the equip path's own scorer
(a temporary item in `ItemContext::Quest_Reward`) and the turn-in takes that index instead of
always the first, logged as `picks reward N of M for quest Q: item I`. Verified live:
`equipped TH_SWORD (item 2204) in slot 15` **and** `in slot 16` (Titan's Grip, twice), and
`picks reward 1 of 2 for quest 46: item 4476` with the injected choice order reversed (the
frost mage took the second choice; the old code always took the first).

**Still open (G5):** only a per-item/per-set protection list (nothing live has been observed to
be wrongly replaced or sold — quest items, keys, `ITEM_FLAG_NO_USER_DESTROY` items and
heirlooms are already protected).

### 4b. Bot autogearing runtime (`BotGearMgr`) — original design (legacy `4.8`; delivered in patch 0041, design rationale only — the work item is 4)

Data is done: the Zygor gear advisor is compiled by `tools/gear-compiler/` into
`characters.bot_gear*` — `bot_gear_ruleset` / `bot_gear_stat_weight` /
`bot_gear_itemtype_weight` plus the key→core-data map tables (53 rulesets / 565 stat
weights / 411 item-type rows, all 21 item keys matching real `Item.db2` entries; item data
is DB2-only on this branch, there is no `world.item_template`).

**Next:** the runtime `BotGearMgr` (scoring, `IsUsable`, `IsUpgrade`, equip-from-bags)
with `Bot.AutoGear.Enabled` / `MinQuality` / `SellReplaced`, hooked after
`BotLootMgr::LootCreature`, on login and on level-up; then weapon-slot rules (dual-wield /
Titan's Grip / rogue off-hand), quest-reward picks and an item protection list. Design +
the addon's exact rules (armour-type level limits, 2H/1H mismatch, uniqueness, quest-item
protection, heirloom protection) are in
[`docs/bot-autogearing.md`](docs/bot-autogearing.md).

### 5. Travel optimizer: flight master vs walking vs mount vs hearthstone (legacy `4.7`) — 🔶 slice 1 (estimates, patch 0043) and slice 2 (the hearthstone executor, patch 0051) ✅ done 2026-09-25; taxi/mount/portal + the flight-master check open

Investigated 2026-09-25. Zygor does *not* hardcode a mode: guide steps only say **where**
to go (`fly <name>`, `goto <name>`, and a per-step `nohearth` switch), and the addon's
**`LibRover`** router decides **how** to get there. Our compiler currently flattens all of
that into a plain `goto`, so a bot tries to *run* across zones (e.g. Elwynn's *Continue to
Stormwind*, quest 26394) instead of taking the flight.

What `Libs/LibRover-1.0` actually does (examined in the client addon):
* a **Dijkstra over a travel graph** (`NodeSetHeap`, `Node.lua`) whose nodes are
  waypoints, zone borders, taxi nodes, ships/zeppelins/trams (`data_transit.lua`),
  portals, inns (`data_inns.lua`, 1 095 lines), dungeon entrances and floor crossings —
  each *edge* has a cost in seconds;
* **modes**: `walk`, `fly` (own mount/dragonriding), `taxi`, `hearth`/`ghearth`/`dhearth`,
  `portal`, `teleport` (mage), `astralrecall`, `useitem` (whistle/teleport items), `tram`,
  ship/transit;
* **speed model** in yd/sec (source comment): run 7, ground mount 11.2, fast ground 14,
  fly 17.5, fast fly 28.7 — resolved **per zone** (`Lib.maxspeedinzone[map]`), so
  no-fly/indoor zones penalise `fly`;
* **fixed costs/penalties**: mount-up `COST_MOUNTUP = 2`, portal 10, mage teleport 20,
  item 30, ship 240, tram 300, cross-continent 20, `COST_FORCED`/`COST_FAILURE = 100000`; a
  **hearthstone is deliberately priced** (`hearthlink.cost = 55`, tuned so it does not beat
  a short taxi) and every instant mode adds its **remaining cooldown** to the cost, so a
  hearth on cooldown is simply not chosen;
* **taxi times are measured, not estimated**: `Libs/LibTaxi-1.0` records the real
  wall-clock duration of each taxi hop (`traveltime_dep` → arrival) and caches it per node
  pair (`Data-Retail/LibRoverCache_*.lua`), falling back to estimates otherwise;
* options feeding the decision: `travelprefertaxi` ("Prefer flight paths"), `travelusehs`,
  `traveluseitems`, `pathfinding_speed`.

Plan for the bots: add a `BotTravelMgr` with the same shape — enumerate the candidate
modes for (bot, destination), price each in seconds (walk: **mmaps path length /
`Player::GetSpeed`**; mount: same after summoning, if known and allowed; taxi:
`TaxiPathNode` chain length / taxi speed — TrinityCore already ships the taxi graph in
DB2, no compile needed; hearthstone: only if the item is off cooldown
(`Player::HasSpellCooldown(8690)`) and the target is near the bound inn, then cost = cast +
the walk from the inn), pick the cheapest and execute it (`ActivateTaxiPathTo` for the taxi
path, mount spell, `CastSpell(8690)`, or `MovePoint`). Compile from the addon only what the
server lacks: **transit edges** (ships/zeppelins/trams/portals with endpoints and
durations) and the **inn list** (hearthstone targets); `data_transit.lua`, `data_inns.lua`
and the learned cache are all plain tables, so the existing `tools/*-compiler` pattern
applies.

**Slice 1 shipped (patch 0043, 2026-09-25): `BotTravelMgr::EstimateTravelTime(bot, dest)` with
`walk` + `mount` + `hearth`, logged next to the guide's travel targets, estimation only.** It
returns one candidate mode per price — a state (`Ready` / `LevelTooLow` / `OnCooldown` /
`MissingItem` / `DifferentMap` / `DestinationFar`), a cost in seconds and the reason — and
executes nothing at all (no `ActivateTaxiPathTo`, no `CastSpell(8690)`, no mount, no move):

* **walk** = the **core's own mmaps path** (`PathGenerator`, the path the movement generators
  walk) over `Player::GetSpeed(MOVE_RUN)`; when no navmesh path can be built (the modern mmaps
  manager loads tiles per 8×8 grid, so a distant destination has no loaded tile) it falls back
  to the great-circle distance and *says* so in the reason and in the log — the same fallback
  the movement generator itself takes for that destination;
* **mount** = the same distance at ×1.6 run speed (Apprentice Riding's +60 %, the same pair
  LibRover prices: run 7 / ground mount 11.2 yd/s) plus LibRover's `COST_MOUNTUP = 2`;
  `MOUNT_MIN_LEVEL = 10` is the availability gate, since this slice summons nothing;
* **hearth** = `SpellInfo::CalcCastTime` (10 s) + Zygor's deliberate `hearthlink.cost = 55`
  (so a hearth does not beat a short taxi) + the walk from the homebind; the mode needs
  hearthstone **item 6948**, an off-cooldown spell **8690** (`SpellHistory`) and a destination
  at least 100 yd closer to the homebind than to the bot.

One hook in `BotQuestMgr` (`LogTravelEstimate`, at step entry next to `DiagEnterStep`, i.e.
where the `step N/M (goto) ...` and `guide point (...) is N yd away` lines are produced), gated
by `Bot.Travel.Estimates`, throttled like patch 0025: recomputed at most every 5 s (one or two
path queries) and logged once per step + destination + availability, never per price. The
compiled Zygor routes have **no** bare `goto` rows (the coordinate rides on the content step),
so in practice the guide point of `MoveToResolved` is what fires. Design, constants and the
live evidence are in AGENTS.md, *Travel time estimates*.

**Flight masters — are they part of the estimator/executor at all?** (requested 2026-09-25.)
Today they are **not**: no mode in `BotTravelMgr` touches a flight master, and the executor
slice only casts the hearthstone, so a bot that should take a taxi still walks (the guide's
`fly <name>` step compiles to a plain `goto`). The addon has the logic — check it before
designing the mode, because it is the reference for *how* a taxi is priced and chosen:

* **`Libs/LibRover-1.0`** — `taxi` is one of its modes with an edge cost in seconds, so a taxi
  node is a graph node like any waypoint; the per-zone speed table (`Lib.maxspeedinzone`) and
  `COST_MOUNTUP`/`COST_FORCED` show how a mode's cost is assembled.
* **`Libs/LibTaxi-1.0`** — the part worth having: it *measures* every hop's wall-clock duration
  (`traveltime_dep` → arrival, cached per node pair in `Data-Retail/LibRoverCache_*.lua`)
  instead of estimating it, and falls back to estimates for unmeasured pairs.
* **`data_transit.lua`** (ships/trams/zeppelins) is the same kind of edge data for the
  non-taxi transit modes.

**Answered (2026-09-25): everything the mode needs is server-side, and a bot keeps what it
learns.** Checked in the source and the live DB:

* **The graph is in DB2** — `sTaxiNodesStore` (node → map + position + name),
  `sTaxiPathStore` (path → from/to node) and `sTaxiPathNodeStore` (`PathID`, `NodeIndex`,
  map + position, and a per-node `Delay` plus `ArrivalEventID`/`DepartureEventID`). No addon
  compile: the same edges `LibRover` uses are already loaded, *including* the taxi's own delay
  data, so a price can be the summed segment lengths over the taxi speed plus Σ `Delay` - and
  `LibTaxi`'s measured per-hop cache is only a refinement on top.
* **The player side exists too** — `Player::m_taxi` (`PlayerTaxi`): `InitTaxiNodesForLevel(race,
  class, level)` is called at login (`Player.h:1293`) and seeds the racial defaults,
  `SetTaximaskNode(node)` learns a node (that is what the flight-master handler does,
  `TaxiHandler.cpp:137/155`), `SetPath(nodes, ...)` validates a multi-hop list and
  `Player::ActivateTaxiPathTo(nodes | pathId, npc, spellId, mountDisplay, speed, ...)` flies it.
* **Known nodes persist** — the mask is a `characters.taximask` column (840 chars live,
  `Player.cpp:18588` loads it at login *before* `InitTaxiNodesForLevel`), so a bot that learns a
  flight point keeps it across logins; only a *brand new* bot starts with its racial nodes.
  `characters.taxi_path` (the last path) is 0 for every bot today: no bot has ever flown.
* **What a bot still needs** — (a) walking to the flight master at the source node (the guide's
  `fly <name>` step names a node, whose world position comes from `sTaxiNodesStore`; the guide's
  `fly` currently compiles to a plain `goto`, so the compiler must carry the flag/mode), (b)
  learning the destination node without a client gossip (`m_taxi.SetTaximaskNode` directly,
  the same trick the framework uses for quest accept and loot), and (c) feeding the landing
  node into the collector's walk to the guide point. Then the mode and its executor step.

So the mode is a *compiler + estimator + executor* slice, not a research item; the addon files
to keep reading are `Libs/LibRover-1.0` (edge costs, `maxspeedinzone`) and `Libs/LibTaxi-1.0`
(measured hops).

**Slice 2 shipped (patch 0051, 2026-09-25): the executor, for the mode that needs an action.**
`BotTravelMgr::TryStartTravel` + `Bot.Travel.Enabled` cast the hearthstone when it beats the
walk by >60 s and every estimate gate passes, from the step-entry hook next to the estimator.
Getting the cast to land took three live-found fixes — the readiness gate had to become the
core's own charge-aware `SpellHistory::IsReady` (this client's hearthstone has 2 charges,
`ChargeCategoryId 2309`, 25 min recharge each), the bot has to stand still before the cast (a
Movement-interrupt cast begun mid-walk spends the charge and teleports nobody), and `BotQuestMgr`
must hold its own movement while a cast is in flight (the step's action cancelled it in the same
tick). Verified live: `hearth 225 s beats walk 743 s` → homebind, one charge spent, then
`recharging`. Details in AGENTS.md, *Travel time estimates* (slice 2).

**Slice 3 + 4 shipped (patches 0057/0058, 2026-09-25): the taxi and the mount execute.** See
`AGENTS.md`, *Travel executor: the taxi, the mount and the `|noway` hop*. In short: the compiler
carries Zygor's `|noway` marker (`bot_guide_step.no_walk`, 683 steps) and such a hop must not be
walked at all - its travel target is the *next* step's coordinate; `BotTravelMgr::PickTravelMode`
picks the cheapest ready actionable mode (taxi 30 s / hearth 60 s margins, or any ready mode for a
`|noway` hop) and the controller drives the taxi as a **plan** (walk to the flight master →
`BoardTaxi` learns the route's nodes and flies the core's own
`Player::ActivateTaxiPathTo(nodes, nullptr, 0)` → hold while `m_taxi` is not empty → advance),
priced over `TaxiPathGraph`'s Dijkstra at `PLAYER_FLIGHT_SPEED` (32 yd/s) plus the node `Delay`s
and the fare; the mount is summoned by the bot itself (`TryStartMount`, with the riding tier and
the mount *resolved by asking the core* what it can summon) and an already-mounted bot is priced
at the speed it really has. The **far teleport** also had to be completed for this
(`BotMgr::AcknowledgeTeleport` → `WorldSession::HandleMoveWorldportAck`), because a socket-less
session parks in `WaitingForSuspendTokenResponse` forever. Verified live: `travelling by taxi: 65 s
vs walk 137 s (node 2 -> 582 …)` → `boarded the taxi` → `landed from the taxi (node 582)`, and a
bot 626 yd from any node records the new `no_travel_mode` ledger key instead.

**Still open (the rest of this item).** **Portal / teleport-item / transit** (the addon-side
`data_transit.lua` + `data_inns.lua` edge lists: ships, zeppelins, trams, portals), the **Zygor
per-step `nohearth`** switch, measuring taxi hops instead of estimating them (`LibTaxi`-style
learned cache - today the flight time is the path geometry over the flight generator's speed plus
the scheduled delays), and the **cross-map taxi**: a flight whose path leaves the map needs the
generator's own boundary handshake (`CMSG_MOVE_SPLINE_DONE`) in addition to the far acks patch
0057 now synthesizes. Until those land, such a hop is what the ledger's `no_travel_mode` rows are
for. The item 33 wide-band limit (a bot resumes the earliest on-map guide of its race's chain) is
the same root and is also waiting for cross-map travel.

**A cross-map mode has one prerequisite the near-teleport work exposed (patch 0053).** A *near*
teleport needs the client's `CMSG_MOVE_TELEPORT_ACK`, which a bot never sends; patch 0053 fixes
that with a synthetic ack (`BotMgr::AcknowledgeTeleport`) and that is why `.bots teleport`
within a map works. A **far** (cross-map) teleport runs through two more client responses -
`TeleportState::WaitingForSuspendTokenResponse` → `WaitingForWorldPortAck` (`Player.cpp:1455`,
`MovementHandler.cpp:181/407`) - so a taxi landing, a portal, a cross-continent hearthstone and
a cross-map `.bots teleport` all need those two synthetic responses as well. Build them with the
mode that first needs one (the taxi), and verify the bot really lands on the new map rather than
only that the cast/log line happened.

### 6. Objective types with no handler (legacy `4.10` residual) — 🔶 GAMEOBJECT + TALKTO done 2026-09-25 (patches 0046-0048); CRITERIA_TREE + PROGRESS_BAR open

The ITEM objective path was done first (item 18); the gameobject and talk halves followed on
2026-09-25 (see item 31). What is left of the table:

|objective type|guide steps|quests|state|
|---|---|---|---|
|`GAMEOBJECT`|3 078|816|✅ handled (patch 0047) — the objective's gameobject is walked to and used; a refused credit is attempted once per step (0048)|
|`TALKTO`|630|185|✅ handled (patch 0047) — `Player::TalkedToCreature` from the talk/objective step|
|`CRITERIA_TREE`|1 059|428|🔶 no bot-side handler is needed — the **core credits it**: the criteria behind the tree are evaluated by `CriteriaHandler` (the bot's own kills/loot/talk/explore advance them) and `QuestObjectiveCriteriaMgr::CompletedObjective` then calls `Player::KillCreditCriteriaTreeObjective` (`QuestObjectiveCriteriaMgr.cpp:212` → `Player.cpp:16702`). What can still stall is an individual criterion, which is what the ledger row is for; a premature bot-side credit would fake progress and is deliberately absent (patch 0055 corrects the ledger wording, which claimed "no handler")|
|`PROGRESS_BAR`|668|242|❌ open — the objective is a progress-bar aggregate over other objectives; partial credit exists, the completion condition does not|

`AREA_TRIGGER_ENTER`/`EXIT` (19/20) are credited by *area trigger entities*
(`AreaTrigger.cpp` → `UpdateQuestObjectiveProgress`), which is server-side and needs no
client packet — untested here. `AREATRIGGER` exploration quests are credited at the guide
point (patch 0031). Next: the PROGRESS_BAR completion check, with the same triage the ITEM path
got. The `bot_problematic_quests`
ledger (item 7 → 25) records the steps that still fail for this reason as
`objective_unhandled` rows, with the objective type and id in `detail`, so the work list
fills up as the bots hit them.

### 12. Chromie Time (Timewalking Campaigns) server support — port from the StefalWoW fork (new 2026-09-25)

**Why it matters for the bots.** The Zygor/RXP routes are written assuming Chromie Time is
active: each guide is a *band* of scaled expansion content, and our bots are running
`Leveling Guides\Classic (1-70)\…Elwynn Forest (1-70)` today. Without CT a bot that out-levels
the band sees grey quests (XP collapses) while the guide keeps pointing at them, the guides'
dungeon legs and the `Dungeoning` goal have no expansion-scoped LFG pool to use, and the
CT conditional/terrain flags are the same phasing dimension item 10's phase-aware target search
would otherwise trip over silently. It is the structural prerequisite for scaled levelling, not
a nicety.

**What upstream already gives us** (so the port is smaller than it looks): the update fields
`UF::ActivePlayerData::UiChromieTimeExpansionID` (`UpdateFields.h:1454`) and
`UF::CTROptions::ChromieTimeExpansionMask` (`:542`), the gossip option id
`GossipOptionNpc::ChromieTimeNpc = 40 /*NYI*/` (`GossipDef.h:79`), the `DBCEnums.h` Chromie Time
constants, the `UIChromieTimeExpansionInfo` DB2 store + metadata, and the ModifierTree 300/301/304
cases in `CriteriaHandler.cpp`. **Missing**: the packet + handler, `CONDITION_CHROMIE_TIME`, the
gossip-40 implementation, `Player::SetChromieTime` + its level gates, the persistence column and
its save/load, the LFG mask parameter, the hotfix loader, the `.chromietime` command and the data.

**What the fork provides** (`stefalwow/`, HEAD `b5d94105`; found 2026-09-25, replacing the
"NokrebCore's ChromieTime needs their C++" verdict with readable sources):

| Layer | Fork reference |
|---|---|
| Packet + handler | `WorldSession::HandleChromieTimeSelectExpansion` (`MiscHandler.cpp:1382`) with `ChromieTimeSelectExpansion`/`…Success` packets; validates the `PlayerInteractionType::ChromieTime` interaction, the level band, and that the value is a `UIChromieTimeExpansionInfo.ID` (DB2 record id, **not** an `Expansions` enum); id `0` = deselect |
| Player state | `Player::SetChromieTime(int32)` + `SetChromieTimeConditionalFlags(bool)` (`Player.cpp:33601`), writing `UiChromieTimeExpansionID` + `ChromieTimeExpansionMask` (`Player.cpp:18825-18838`) |
| Level gates | min `10`, entry max `70`, force-cleared at `81` (`Player.h:2520-2522`, `Player.cpp:2320`), citing the 12.0.1 patch note |
| Persistence | `characters.chromieTimeExpansionId` (+ `timerunningSeasonId`), saved/loaded at `Player.cpp:21337/21490`, re-applied at login |
| Gossip + command | `GossipOptionNpc::ChromieTimeNpc` handled (`Player.cpp:14661`), the NPC script in `scripts/World/npcs_special.cpp`, `.chromietime` in `cs_misc.cpp` (their RBAC is **1000** — collides with our `.bots` range) |
| Condition | `CONDITION_CHROMIE_TIME = 61` (`ConditionMgr.h:123`), `ConditionValue1` = a `UIChromieTimeExpansionInfo` id validated against the DB2 store (`0` = any), evaluated at `ConditionMgr.cpp:710/946` |
| LFG | `GetRandomAndSeasonalDungeons(…, uint32 chromieTimeExpansionMask = 0)` + the filter `!(mask & (1u << dungeon.expansion))` (`LFGMgr.cpp:1766-1772`, `:2233`), caller passing `CtrOptions->ChromieTimeExpansionMask` (`LFGHandler.cpp:148`) |
| Data | `sql/custom/characters/ChromieTime_characters.sql` (the columns), `sql/custom/hotfixes/ChromieTime_hotfixes.sql` (`ui_chromie_time_expansion_info` as a hotfix table + the loader at `HotfixDatabase.cpp:2219`), `sql/custom/world/Systems/ChromieTime_world.sql` (145 lines of `conditions` rows with type 61 gating world content per CT, e.g. *"Blasted Lands WoD terrain: not active in TBC CT"*) |

**Bot-relevant shortcut:** bots never receive packets or open gossip, so the bot-facing core is
only *state + conditions + LFG filter* — settable server-side (`SetChromieTime(id)` on login, or a
`.bots chromietime <botname> <expansion|off>` command with RBAC `1009`). The packet and gossip-40
paths are the human-facing shell and can land in a second patch.

**Port plan (in order, each step with its acceptance check):**
1. **Data first.** Read our client's `ui_chromie_time_expansion_info` records from build **69875**
   and record the mapping (CT id ↔ `Expansions` enum ↔ the guide bands). Decide client-data-only
   vs the fork's hotfix-table route (the hotfix path buys shippable custom entries + the loader).
2. **Persistence + state.** The `characters` column, the SEL/REP statements, `SetChromieTime` and
   the login re-apply, the level gates. *Accept:* set the state, relog, the field and the
   `character` row still match; a level-81 character has it cleared.
3. **Condition type 61.** Add, validate and evaluate `CONDITION_CHROMIE_TIME`. *Accept:* a
   `conditions` row with type 61 flips a canary (a creature/GO condition) when the state changes.
4. **LFG filter.** Add the mask parameter + the filter and pass it from the handler. *Accept:* the
   random-dungeon pool for a bot in CT-`Cata` contains no Classic/Wrath dungeons.
5. **Bot command.** `.bots chromietime <botname> <expansion|off>` (RBAC `1009`) so the state can be
   driven without a client.
6. **Packet + gossip-40 + `.chromietime`** for human players (the fork's shell), RBAC renumbered.
7. **Data rows**: review the fork's world conditions file per row (terrain swaps), and add the CT
   NPC spawn/gossip rows only if the live NPC is wanted.
8. **End-to-end verify:** a bot with CT set earns XP on a quest the same bot would find grey
   without it; the state survives a restart; the LFG pool is expansion-scoped; a terrain row
   flips; nothing changes for a character past the deactivation level.

**Risks / gotchas:** their client is 68887 (repack) vs our **69875** — take the expansion records
from our DB2, never their hotfix rows; `lfg_dungeon_data.expansion` must actually be populated
before the filter does anything; RBAC `1000` collides with `.bots` (`1000-1008`) — use `1009`;
the CHROMIE_TIME condition is server-side, so bots need no client support; `CTROptions`
conditional flags interact with item 10's phase-aware search.

**Packaging:** our own patch(es) in the series (the travel estimator takes `0043`, so this starts
at `0044`), authored on the `bots` branch and published with `work.sh publish` like everything
else. → `AGENTS.md` (a *Chromie Time* section once it lands).

### 7. `bot_problematic_quests`: a live triage list of quest defects (legacy `4.15`) — done

Implemented 2026-09-25 as patch 0036 - see **item 25** below, and the AGENTS.md section
*Quest-defect triage ledger (`bot_problematic_quests`, patch 0036)* for the design, the
reason keys and the live evidence. The optional `.bots problems [--fixed]` command (RBAC, like `.bots rotation`) to list and
close rows without SQL is **done** — see item 28 (patch 0039).

### 10. Phase-aware target search — ✅ done 2026-09-25 (patch 0050 named the pathological case, patch 0056 steps the bot into the phase; see item 41)

Observed while setting up the item-27 live test: Westfall's `Defias Pillager` spawns carry
`creature.PhaseId = 226` in the world DB, so a bot that is not in that phase cannot see them
at all — no aggro, no fight, no `MoveChase` target. The bot-side target searches
(`BotQuestMgr`'s creature lookup, `BotRotationMgr::FindNearbyAttacker`, the quest-item hunt)
all use plain grid searches, i.e. they inherit whatever the *bot's* phase set is, and a guide
kill or loot target that only exists in another phase would show up as an objective that
never gets credit (the `objective_no_credit` / `no_drop_source` rows the triage ledger
already collects).

**Not yet verified as a questing blocker** — the phase rows may well be content the guide
never names. Next: check whether any `bot_guide_step`-referenced creature has a spawn only in
a non-default phase (join the guide's npc ids against `creature.PhaseId`), and if so, either
phase the bot in (`Player::SetPhaseMask`/`PhasingHandler` for the step's target) or record the
defect in the ledger so it shows up as a work item instead of a silent stall.

**The investigation is answered, and it is not a corner case.** Joining the guide-referenced
entries against the spawn phases: of **6 583** creature entries a `bot_guide_step` names,
**1 130** have *no* default-phase spawn at all (517 kill/collect/objective steps), and **27 of
the 257** GAMEOBJECT-objective entries are the same. None of them are in the Classic starter
guides the pool bots run (the affected steps are expansion content: Northrend's phase 169/170,
Cataclysm's 238, …), which is why no live ledger row ever named the cause.

**Done (patch 0050): the defect is no longer silent.** `DescribePhasedSpawns` (world DB,
cached per entry, per table) asks for a target's spawn phases and explains only the
pathological case — an entry with at least one default-phase spawn is never reported, so a
target that merely has not been reached yet cannot produce a false row. The failed searches
raise the new `target_phased` ledger key with the phase ids: the kill step, the item hunt
(creature *and* gameobject droppers), the TALKTO credit and the GAMEOBJECT objective. Verified
live: `entry 41762 only spawns in phase(s) 169 (creature.PhaseId); the bot is not phased there
and cannot see it` for quest 25979's Dun Morogh kill step.

**Shipped (patch 0056, 2026-09-25): the bot steps into the phase.** Every site that used to
only *record* a phase-blocked target now calls `BotQuestMgr::PhaseBotInto(bot, state, table,
entry)` first: the entry's phases come from the same cached lookup
(`GetPhasedSpawnPhases`), `PhasingHandler::AddPhase` applies them, and `Advance` removes them
again, so the change is bounded to the step that needed it (what a client does implicitly
through the quest, area or scenario that grants the phase). The sites are the kill step, the
item hunt (creature *and* gameobject droppers), the TALKTO credit, the GAMEOBJECT objective and
the accept/turn-in giver/ender searches. `PhaseBotInto` returns true both when it just added the
phases and when the step is already in every one of them - a search that still fails then is a
*distance* problem, so the site walks on and does not record `target_phased` (found live: the
first version returned false for the already-phased case, so every tick after the first wrote a
misleading ledger row).

Verified live with patch 0050's own scenario - quest 25979's Dun Morogh `kill` step for entry
41762 (`Helm's Bed Surger`), whose only spawns are phase 169: `Bot 'Levelbot' phased into
phase(s) of creature entry 41762 for its current step`, and the bot then fought the creature
(`rotation cast spell 23881 on 'Helm's Bed Surger'`, …) - a target patch 0050 could only record
as unreachable. The `target_phased` row's `last_seen` did not move during the re-run, i.e. the
defect is no longer reported once the bot can reach it.

### 8. Carry the item id in the compiled guide route (legacy `4.5`) — ✅ done 2026-09-25 (patch 0040; see item 29)

Patch 0015 follow-up. `bot_guide_step` has no `item_id` column, so the guide compiler drops
the `##<id>` on `use`/`cast` steps and the runtime infers the quest item from the inventory
(`ITEM_CLASS_QUEST` + `ITEM_SPELLTRIGGER_ON_USE`). Add an `item_id` column to the schema,
emit it from `tools/guide-compiler/compile_guides.py`, load it through
`CHAR_SEL_BOT_GUIDE_STEPS`, and prefer it in `DoUse` so a bot carrying several usable quest
items always uses the one the guide names.

### 9. Victory Rush in the baseline warrior rotation (legacy `4.4`) — ✅ done 2026-09-25 (patch 0042 + verified; no further change needed)

`Victory Rush` (34428) is a warrior ability that is only usable within 20 s after the bot
lands a killing blow that yields experience/honor, and it "strikes the target, causing
(47.2 % of Attack Power) damage and healing you for **10 % of your maximum health**"
(Wowhead; the extracted `SpellEffect.db2` entry carries the matching `0.1` heal
coefficient). **Partly done (2026-09-25):**

* *Data* (shipped): 34428 is step 0 of the warrior baseline list (spec `100001`) with
  `min_level = 5`, and
  `local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql` gates it
  with `target = victim` + `self_hp_max = 90` (the 10 % heal is only worth a GCD below 90 %
  health).
* *The learn path was the open question, and it is answered.* The core implements the
  chain - `spell_warr_victorious_state` (passive `32215`, `SPELL_AURA_PROC_TRIGGER_SPELL`)
  procs the Victorious aura `32216`, and `spell_warr_victory_rush` (34428) heals and
  removes it - but bots knew **neither** spell: `EnsureSpellsKnown` learned only the
  rotation's own steps and *skipped passives* (so the proc provider could never be
  granted), and it skipped silently. `BotRotationMgr::EnsureSpellsKnown` now learns
  passive steps too (marked `passive, proc provider` in the debug log) and logs the
  *reason* it skipped a step (`level N < M`, `unknown spell`). Live evidence from the
  instrumentation: `Bot 'Trailbot' does not know rotation spell 34428 yet (level 1 < 5)` -
  i.e. the guard that had hid Victory Rush from every bot was the level floor, not the
  data, and from level 5 the spell is taught. This change is on the local `bots` branch
  on the `bots` branch and shipped as **patch 0042** - a follow-up to 0022 rather than a
  rewrite of it, so the series' numbering stayed valid.
* *Closed 2026-09-25 (no code change).* The open question - "the killing-blow-that-yields-XP
  gate cannot be expressed, so the step cannot fire until the proc exists" - is answered by
  observation: **the chain is live**, the pool warriors having cast `34428` **47 times**
  (`Bot 'Trailbot' rotation cast spell 34428 on 'Gruff Swiftbite'`, `... on 'Riverpaw
  Outrunner'`, `... on 'Murloc Streamrunner'`). The gate the data file documents *is* the
  engine's own: `Spell::CheckCast` refuses a spell whose `CasterAuraState` is set while the
  caster lacks that state (`Spell.cpp:5875`), `34428`'s resolves to `AURA_STATE_VICTORIOUS`
  (`SpellInfo.cpp:2751`, whose only source is aura **32216** "Victorious"), and only the proc of
  the learned passive 32215 applies it on a kill. A cast therefore proves the whole chain ran
  (proc → aura → engine allows → the cast consumes the aura), and a refused attempt costs no
  cooldown, so the rotation simply walks on. A `recent_kill_with_yield` column would duplicate
  the engine's check rather than express something new; the "yields experience" nuance is the
  core's own proc data. → `AGENTS.md` *bot victory*.

### 36. Bot transport helper: reuse the `.tele` / `.go xyz` mechanisms (requested 2026-09-25) — ✅ done 2026-09-25 (patch 0053)

**Why.** Every verification that needs a bot somewhere specific is expensive today: the
strand, hearth and phase tests all parked a bot (`character_bot_roster.enabled = 0`), flipped
`Bot.AutoLogin.Min/Max` so the pool would not fight the manual login, edited
`characters.position_x/y/z/map` in SQL, pointed `character_bot_route` at a guide step, relogged
and then restored all of it - ~5 minutes of setup and cleanup per scenario, and a walk of tens
of minutes when the scenario needs the bot *far* from its destination (the hearth test).

**Investigate** what TrinityCore's own commands use, and whether that mechanism can be called
on a bot player (all of it is server-side, so a bot's missing client is irrelevant):

| command | where | mechanism |
|---|---|---|
| `.tele <name>` / `.teleport` | `cs_tele.cpp` | `ObjectMgr::GetGameTele(name)` (the `game_tele` table) then `Player::TeleportTo(WorldLocation, TELE_TO_NOT_LEAVE_TRANSPORT)` - named, human-readable destinations ("goldshire") |
| `.go xyz <x> <y> [z] [map]` | `cs_misc.cpp` | parses the coordinates and calls the same `Player::TeleportTo` |
| `.go zonexy <x> <y> [zone]`, `.go quest <id>`, `.go creature <entry>` | `cs_misc.cpp` | the zone/quest/creature lookups the guide compiler already uses (`sUiMapAssignmentStore`/`Zone2MapCoordinates`, `quest_template`, `creature` spawns) - i.e. what a test wants to say is "wherever quest X's giver is" |
| `.gm teleport` / `.recall` | `cs_misc.cpp` | `game_tele`/`character` recall columns |

**Deliverable.** A bot-side command that reuses those mechanisms instead of SQL, e.g.
`.bots teleport <botname> <x> <y> <z> [map]`, `.bots teleport <botname> <game_tele name>`
(`.tele`), and optionally `.bots teleport <botname> quest <id>` / `creature <entry>`
(`.go quest`/`creature`), with RBAC in the reserved `1009+` range. Notes to settle while doing
it: a bot must be online for `TeleportTo` (otherwise write the position and let the login load
it - which is what the SQL dance does today, so the helper should accept both: "teleport now"
for an online bot, "set the position for the next login" for a parked one); `TeleportTo` puts
the bot on the map *at* those coordinates, which is exactly what the tests need (no path, no
walking, no guide step); and whether the `.go quest`/`creature` variants are worth it at all
versus keeping a `game_tele` name in the command line.

**Payoff.** Every future scenario test (travel executor modes, a hearth that is `Ready`, a
stranded bot, a phase-blocked target, a far loot source) becomes one console line instead of a
SQL/roster/relog dance, and the test can leave the pool alone.

**Same helper should answer "where is it *now*".** The `characters` row is only a snapshot
(periodic 90 s save, logout, or `.saveall`; a teleport is written by the next save — see
AGENTS.md, *Verification practice*), so a test that moves a bot and immediately reads the DB can
be misled. A `.bots position <botname>` (live coordinates + map from the in-memory player) and /
or a `.bots save [<botname>]` (flush before reading) would make the check reliable instead of
forcing a logout.

**Shipped as patch 0053**, with `.bots teleport` in four destination forms:

|form|mechanism|
|---|---|
|`.bots teleport <botname> <x> <y> [z] [map]`|`Player::TeleportTo` for an online bot; a written `characters` row for a parked one. `z` defaults to the terrain/water height, the map to the bot's own (`.go xyz`)|
|`.bots teleport <botname> <game_tele name>`|`ObjectMgr::GetGameTeleExactName` - the `.tele` mechanism, 2 286 rows live|
|`.bots teleport <botname> quest <id>`|the quest's point of interest (`.go quest`)|
|`.bots teleport <botname> creature <entry>`|the nearest spawn of an entry, preferring the bot's map (`.go creature id` takes the world-first)|

plus `.bots position <botname>` (live for an online bot, the saved row labelled otherwise) and
`.bots save [<botname>]` (flush before reading). `BotMgr::GetBotLocation`/`TeleportBotTo`/
`SaveBots` own it, with `CHAR_SEL_CHARACTER_POSITION` / `CHAR_UPD_BOT_CHARACTER_POSITION` and
RBAC 1009-1011 → role 192.

**It found a real bug, fixed in the same patch.** `Player::TeleportTo` does not apply a near
teleport itself: it records the destination and waits for the client's
`CMSG_MOVE_TELEPORT_ACK`, which is what moves the player and clears
`TeleportState::WaitingForTeleportAck` (`MovementHandler.cpp:426`). A socket-less bot never
sends it, so the bot stayed put *and* in a state that refuses every later teleport - live:
`Bot 'Everard' teleported to (-9448.5, 68.2, 56.3)` logged while `.bots position` still showed
the old coordinates, then `The core refused to teleport 'Everard' to (-8833.07, 622.778) on map
0`. `BotMgr::Update` now calls `AcknowledgeTeleport` (a synthetic ack, the trick the
quest-accept path uses) for any bot with a pending ack, and again just before a new teleport.
Same defect class as patch 0009's login flag and patch 0051's charge gate: *the client never
says X*.

**Still open (recorded for item 5):** a **far** (cross-map) teleport runs through
`WaitingForSuspendTokenResponse` → `WaitingForWorldPortAck` (`Player.cpp:1455`,
`MovementHandler.cpp:181/407`) - two more client responses a bot cannot send. Nothing needs one
yet; the taxi/portal/transit executor will, and `.bots teleport` across maps will need the same
two synthetic responses.

Verified live: all four forms landed (Goldshire tele, an explicit `100 -200 5 0`, quest 46's
POI, creature entry 40 spawn 281514) with `.bots position` reporting the bot walking from each
destination; a parked bot's row was written and read back; `.bots save` made the DB row hold
exactly the teleport destination; RBAC 1009/1010/1011 → role 192 installed by the updater;
`RestartCount = 0` and the test bot's position restored.

---

## Done

One line per finished item: what shipped, the patch, and the `AGENTS.md` section that
documents the behaviour.

41. **Step into a target's phase (item 10's phasing half)** — ✅ 2026-09-25, patch 0056.
    `BotQuestMgr::PhaseBotInto` applies the target's spawn phases for the step
    (`PhasingHandler::AddPhase`, removed by `Advance`) at every site that used to only report a
    phase-blocked target — the kill step, the item hunt (creature and gameobject droppers),
    TALKTO, the GAMEOBJECT objective, and the accept/turn-in giver/ender searches. An
    already-phased step is treated as "not a phase defect" so it keeps walking (the first
    version wrote a misleading `target_phased` row every tick after the first). Verified live on
    quest 25979's phase-169 Dun Morogh `Helm's Bed Surger`, which patch 0050 could only record
    as unreachable: `phased into phase(s) of creature entry 41762` and then the fight.
    → `ROADMAP.md` item 10 / `AGENTS.md` *Quest-defect triage ledger*.

40. **Rotation priority overrides (item 2's placement half)** — ✅ 2026-09-25, repo-side
    (`tools/rotation-compiler/compile_rotations.py` + its README; not a core patch): a
    per-spec `PRIORITY_OVERRIDES` table moves a tightly-gated step to the front of the compiled
    SBA list, because the engine casts the *first* passing step — the shadow execute `32379`
    moved from index 13 to index 2 (behind only the injected interrupt and defensive) and the
    shadow priest then cast it live. Left: review more ClassCodex rows (data, no code).
    → `tools/rotation-compiler/README.md` *Priority overrides*.

39. **Victory Rush's kill gate (item 9's last question)** — ✅ 2026-09-25, verified with **no
    code change**: the gate is the engine's own `CasterAuraState` check (`Spell.cpp:5875`)
    against `AURA_STATE_VICTORIOUS`, whose only source is aura 32216, applied by the learned
    passive 32215's proc - and the pool warriors have cast `34428` **47 times** live, which
    proves the whole chain. A `recent_kill_with_yield` column would duplicate the engine's
    check. → `AGENTS.md` *bot victory*.

38. **Autogear: weapon slots, off-hand abilities and quest-reward picks** — ✅ 2026-09-25,
    patch 0054 (item 4's residual, rank 3 of the payoff ranking). The hand-rolled slot
    heuristic is replaced by the addon's candidate list plus `Player::FindEquipSlot` as the
    arbiter (ranged/relic → main hand, thrown → off hand, the rogue-subtlety /
    rogue-outlaw / enhancement-shaman off-hand weapons, no one-hander beside a two-hander),
    and `CanDualWield` now mirrors `CanPlayerDualWield` with Titan's Grip from level 14. The
    off hand only became usable at all through `EnsureOffHandAbility`: the core gates it on
    flags the Dual Wield passive and the Titan's Grip talent set, which a bot never learns -
    live proof `equipped TH_SWORD (item 2204) in slot 16` (a two-hander in *each* hand).
    Quest turn-ins now pick the reward their spec scores best
    (`picks reward 1 of 2 for quest 46: item 4476` with the choices injected in reverse order,
    where the old code always took the first). Remaining: only a per-item/per-set protection
    list. → `AGENTS.md` *Bot autogearing*.

36. **Bot transport helper (`.bots teleport` / `position` / `save`)** — ✅ 2026-09-25, patch
    0053 (rank 2 of the payoff ranking). Put a bot where a test needs it in one console line
    instead of the roster-park + `characters` UPDATE + route-cursor UPDATE + relog + restore
    dance: coordinates, a `game_tele` name, a quest's point of interest or the nearest spawn of
    a creature entry, for an online bot (`Player::TeleportTo`) or a parked one (the written
    row). `.bots position` answers from the live world object and `.bots save` flushes the row,
    so a DB read is trustworthy. It also **found and fixed a real bug**: a socket-less session
    never sends `CMSG_MOVE_TELEPORT_ACK`, so a near teleport neither moved the bot nor cleared
    `WaitingForTeleportAck` - and every later teleport was refused.
    → `AGENTS.md` *The bot transport helper + the teleport ack*.

37. **Gameobject quest givers/enders (the ledger's largest bucket)** — ✅ 2026-09-25, patch
    0052 (rank 1 of the payoff ranking). The controller accepted from and turned in to
    creatures only, so the 840 quests whose only `gameobject_queststarter` (or 980, ender)
    relation is a gameobject - wanted posters, corpses, the bounty board - were unstartable
    and everything behind them recorded `prereq_missing`. `BotGuideMgr` gained the reverse
    gameobject maps (the starter side built from `_goQuestRelations`, 853 entries loaded),
    `BotQuestMgr::UseGameObjectQuestSource` walks to the source, runs the core's own
    `GameObject::Use` and then the synthetic accept / choose-reward with the gameobject's
    guid, `DoAccept`/`DoTurnIn` try the creature first and fall through, and the reward packet
    moved into one shared `SendQuestReward`. Verified live: Elwynn's `37 → 45 → 71` chain ran
    through gameobjects 55/56 and all three are rewarded; the ledger's `no_starter`/`no_ender`
    rows stopped while `prereq_missing` kept arriving. → `AGENTS.md` *GameObject quest givers
    and enders*.

31. **Gameobject loot sources + GAMEOBJECT/TALKTO objectives** — ✅ 2026-09-25, patches
    0046/0047/0048 (item 6's gameobject/talk half). The ITEM-objective hunt gained a
    gameobject path (`BotLootMgr::LootGameObject` driving the core's own `GameObject::Use`,
    one shared `StoreLootView`, the `gameobject_loot_template` → `GameObjectTemplate`
    loot-id resolution, creature-first ordering), so a chest/node/clickable-object item is
    collected instead of looping on `no_drop_source` (quest 5545 item 13872 ×10 looted and
    turned in; quest 26508 item 10958 looted). GAMEOBJECT objectives are credited by
    reaching their gameobject (goober `Use` first, `Player::KillCreditGO` as the fallback)
    and TALKTO objectives by `Player::TalkedToCreature`; a refused credit is attempted once
    per step (`State::ObjectiveCreditStalled`, patch 0048) instead of four times a second.
    Verified live on the shipped image: quest 877 left COMPLETE, quest 27635 credited and
    turned in, and the refused-credit scenario logged exactly one use + one give-up line.
    → `AGENTS.md` *GameObject loot sources* / *GAMEOBJECT and TALKTO objectives*.

33. **Map-aware route selection (the stranded bots)** — ✅ 2026-09-25, patch 0049. A bot can
    only walk content on its own map until travelling between maps exists (item 5), and two
    pool bots held a persisted cursor on the Dragonflight intro guide (map 2444) while
    standing on map 0: every move was dropped (`_checkPathLengths()`) and one wandered to
    Undercity after a 6 210 yd "guide point". `BotGuideRoute::MapId` (the majority
    `AreaTable.ContinentID` of a guide's zone coordinates) plus `_guideMaps`
    (`CHAR_SEL_BOT_GUIDE_MAPS`, 533 guides / 426 zones in one query) make selection
    map-aware: `SelectRoute` prefers the bot's map and walks a candidate's Zygor `next` chain
    for the on-map guide (needed because `bot_guide_map` seeds only one starter guide per
    race), `ResumeRouteCursor` drops an off-map cursor when an on-map route exists, and
    `GetNextRoute` refuses a cross-map chain link. Verified live: both stranded bots
    re-routed onto map 0 (`Elwynn Forest (1-70)` via the chain for the level-13 bot, `Human
    Starter` for the level-8 one) and their travel targets became Elwynn coordinates again;
    the other three resumed unchanged. Known limit: the chain walk takes the *first* on-map
    guide (the imported bands are wide, e.g. `Elwynn Forest (1-70)`); item 5's executor is
    the real fix. → `AGENTS.md` *Map-aware route selection*.

35. **Travel executor: spend the hearthstone** — ✅ 2026-09-25, patch 0051 (item 5's second
    slice). `BotTravelMgr::TryStartTravel` + `Bot.Travel.Enabled` cast the hearthstone when its
    priced trip beats the walk by more than 60 s and the estimate's gates pass, from the
    step-entry hook next to the estimator; at most one attempt per step. Three live-found fixes
    were needed to land the cast: the readiness gate must be the core's own charge-aware
    `SpellHistory::IsReady` (this client's hearthstone has `ChargeCategoryId 2309`, 2 charges,
    25 min recharge - a cooldown-only lookup called a spent hearthstone ready and the cast was
    refused with `SPELL_FAILED_NOT_READY`), the bot must stand still before the cast (the charge
    is spent at cast start, so a mid-walk cast burned it and teleported nobody), and `BotQuestMgr`
    holds its own movement while a cast is in flight (the step's action cancelled it in the same
    tick; the same hold protects the quest-item channel of patch 0015). Verified live:
    `hearth 225 s beats walk 743 s` → the bot on its homebind (`-8915, -134` after the logout
    write) with one charge spent, then `hearth n/a (recharging)`. → `AGENTS.md` *Travel time
    estimates* (slice 2) and the `bot travelex:` verified-results entry.

34. **Phase-blocked targets name themselves (roadmap item 10's investigation)** — ✅
    2026-09-25, patch 0050. The question ("do guide targets exist only in non-default
    phases?") is answered yes and quantified: 1 130 of the 6 583 guide-referenced creature
    entries have no default-phase spawn at all (517 steps), 27 of 257 GAMEOBJECT-objective
    entries likewise, concentrated in expansion content. `DescribePhasedSpawns` (cached world
    DB lookup, reported only when *every* spawn is phased) and the new `target_phased` ledger
    key turn those silent stalls into a work list entry with the phase ids; wired into the
    kill step, the item hunt, TALKTO and the GAMEOBJECT objective. Verified live on the
    Dun Morogh quest 25979 kill step (phase 169). Phasing the bot into the target's phase
    stays open (item 10). → `AGENTS.md` *Quest-defect triage ledger* and the `bot phased:`
    verified-results entry.

32. **Two stalls: the rotation skip log and the idle pool bots** — ✅ 2026-09-25, patches
    0044/0045. Patch 0042's skip diagnostics logged per rotation tick (9 405 of the last
    9 913 `Server.log` lines); the throttle is now one line per `(bot, spell)`, reset on a
    level change and on logout (7 skip lines in the first minute after). The derived goal
    default was the leader-following `Leveling`, so every bot the auto-login pool created
    stood still forever at level 1 with zero quest events; below max level it now derives
    `Questing` and the pool bots run the guide routes. → `AGENTS.md` *Two stall fixes*.


30. **Mine the NokrebCore repack for portable fixes and features** - [OK] 2026-09-25 (requested;
    `nokrebcore-findings.md`). 88 patch SQL files + `SQL Fixe.sql` catalogued per target DB with a
    portability verdict, the config/feature surface diffed (5 shipped custom config groups, plus
    the live-only `NPCBots.*`/`NpcLLM.*`/`NPCVilian.*`/`NPCHero.*`/`PlayerBot.*`/`Season.*` keys),
    and the binary mined with `strings` — revision `fcfc239b8929+` (dirty, Windows x64) and, via
    the embedded author paths, the fork itself: it is public (`stevebone/StefalWoW`, cloned to
    `stefalwow/`, git-ignored). Verdict: standard-table *data* is adoptable (LFG entrance anchors,
    game-event windows, Haranir class unlocks, Midnight sniff quest relations, seasonal vendors)
    but **nothing closes a ledger row** — their whole SQL tree holds no quest relation for any
    blocked quest, no gameobject quest-giver/ender handling and no Victory Rush work. Read the
    per-class spell fixes (`Custom/Class/**`) and the zone SQL (`sql/custom/world/World/**`, 117
    files) as reference. -> `nokrebcore-findings.md` §§1-8.

10. **Verify the initial goal end-to-end** — ✅ 2026-09-23 (legacy: top-level `1`). Account
    `bot@bot`/`bot`, level-1 human warrior, Elwynn start (`createMode = Normal`, not
    Exile's Reach), logged in and in world. → *Verified result (2026-09-23)*.
11. **Runtime `.bots` commands** — ✅ 2026-09-23, patches 0002/0004/0005 (legacy: top-level
    `2`). `.bots create|login|logout|invite|list`, registered in `cs_script_loader.cpp`,
    RBAC 1000–1004 → role 192 (GM level 3); dedicated per-bot game accounts so several bots
    are online at once. → *GM commands (`.bots`)*.
12. **Per-bot AI loop** — ✅ 2026-09-23, patch 0006 (legacy: top-level `3`). `BotAI`
    (`PlayerAI` subclass) installed by `BotMgr::Update()` on every in-world bot; grouped
    bots follow the group leader (`Bot.Follow.Enabled`/`Distance`), ungrouped bots idle.
    Verified live with two bots. → *Per-bot AI loop (`BotAI`, patch 0006)*.
13. **Bot goals + questing controller (M1/M2)** — ✅ 2026-09-24, patches 0007–0010 (legacy:
    top-level `4`). `enum class BotGoal`, `character_bot_goal`, `.bots goal` (RBAC 1005),
    the `state goal` chat reply; `BotGoal::Questing` + `BotQuestMgr` run the M1 hand-coded
    Northshire route (level 1→3) and then DB-driven Zygor routes (`BotGuideMgr`; 841 guides
    / 147 862 steps imported); also fixes the bot-session
    `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` visibility bug that made every
    target invisible. → *Bot goals*, *Questing strategy (M1 + M2)*.
14. **Looting + simulated auto-sell** — ✅ 2026-09-24, patch 0011 (legacy: `4.1`).
    `BotLootMgr` opens the corpse loot view (`Player::SendLoot`), takes money
    (`HandleLootMoneyOpcode`) and items (`Player::StoreLootItem`, which credits quest
    objectives); a loot item that does not fit triggers the simulated vendor sale
    (low-quality junk destroyed for its sell price). → *Looting + simulated auto-sell*.
15. **Ground-effect avoidance** — ✅ 2026-09-24, patch 0012 (legacy: `4.2`).
    `BotQuestMgr::AvoidHazards` walks the bot out of harmful persistent area auras (dynamic
    objects) and creature periodic-trigger fires (the Northshire Vineyard fire trigger);
    never flees the mob it is fighting; gated by `Bot.Avoid.Hazards`. → *Ground-effect
    avoidance*.
16. **Class ability rotations (engine + level gating + baseline)** — ✅ 2026-09-25, patches
    0013/0014 (legacy: `4.3`). The SBA `AssistedCombat*` priority lists are compiled into
    `characters.bot_rotation` and replayed by `BotRotationMgr` (first passing step) with a
    hand-authored condition layer; `min_level` gating (floor 10 for spec/talent abilities);
    below level 10 the synthetic class baseline spec `100000 + class`; `.bots rotation`
    (RBAC 1006) + the `state rotation` reply; `bot_rotation_spec` seeds all 13 classes.
    Verified live (Fury `6673`/`6343`/`190411`/`23881`/`1464`…; level-5 `baseline`
    Charge/Shield Slam/Slam). Missing coverage → item 3. → *Class ability rotations*,
    *Pre-specialization baseline rotation*, *Class-default rotations*.
17. **Rotation default gates for steps without a condition row** — ✅ 2026-09-25, patch 0022
    (legacy: `4.9`). `BotRotationMgr::DefaultGatesPass`: skip a positive spell while its
    own aura is up, heals only below 90 % HP (`1459` 14× in a row → 1×). Target-side
    follow-up → item 1, done as item 26. → *Class-default rotations*.
18. **M3 collect/loot objectives resolve and hunt** — ✅ 2026-09-24, patches
    0027/0029/0030 (legacy: `4.10`). A `collect` step's ITEM objective drop source
    resolves from `creature_loot_template` → `creature_template_difficulty.LootID` (8 401
    steps / 3 953 quests) and is killed + looted; distant targets are approached with a
    point move (`MoveChase` stalls on a rejected long spline); the hunted creature is
    cached (`State::AttackTarget`) instead of re-scanning 250 yd of grids. Verified:
    `attacking 'Kobold Miner' (entry 40) for item 773 of quest 47`. Remaining objective
    types → item 6. → *Quest-step diagnostics, item and exploration objectives*.
19. **Route pre-filter (skip already-satisfied steps)** — ✅ 2026-09-24, patch 0033
    (legacy: `4.12`). `IsStepSatisfied` + `SkipSatisfiedSteps` (≤ `MAX_STEP_SKIP` = 64
    steps per tick, one summary log line per run) seeks the cursor to the live frontier
    instead of re-walking the route; quest-less steps follow their `Order` group, else the
    last quest mentioned, else the first quest-bearing step ahead. Verified: `7/155 →
    29/155` in one tick (`skipped 21 already-satisfied step(s)`). → *Route pre-filter*.
20. **Persisted route cursor** — ✅ 2026-09-24, patch 0034 (legacy: `4.13`).
    `characters.character_bot_route` (`guid`, `guide_key`, `step`, `goal`) is written by
    `BotMgr::SaveBotRoute` as the cursor moves (throttled to 2 s, immediately on a guide
    transition, unconditionally on logout) and resumed by
    `BotQuestMgr::ResumeRouteCursor` (goal must match; unknown/not-imported guide → normal
    selection, never a guessed guide; step past the end → step 0, then the pre-filter
    re-derives the frontier); `.bots list` shows the frontier
    (`Elwynn Forest (1-70)@81/155`). → *Persisted guide cursor (2026-09-24, patch 0034)*.
21. **Persisted bot roster** — ✅ 2026-09-25, patch 0035 (legacy: top-level `5`).
    `characters.character_bot_roster` (`guid`, `account_id`, `enabled`, `last_login`,
    `last_logout`); bots the framework creates are registered as they are created and the
    shared Battle.net account's existing bot characters are adopted at startup (idempotent),
    so the framework no longer re-derives "which characters are bots" on every start. →
    *Bot roster + auto-login pool (`BotPoolMgr`, patch 0035)*.
22. **Auto-login pool + relogin on disconnect** — ✅ 2026-09-25, patch 0035 (legacy: `4.6`).
    `BotPoolMgr` sizes the pool from `Bot.AutoLogin.Min`/`Max` (create up to `Min` with
    random `NameGen.db2` names, keep up to `Max` online, `0` = no cap, both `0` = inactive)
    and reconciles every 5 s from the deterministic desired set (the first
    `min(Max, enabled)` bots in roster order): relogin a wanted bot with no session, park a
    disabled one, log out a surplus one, tear down + retry a login that never produced a
    player with a growing backoff (park after 6 failures). `.bots login`/`logout`
    enable/park the roster entry, so an explicit logout is not undone by the pool;
    `.bots list` prints the pool state. → *Bot roster + auto-login pool*.
23. **Packaging: out-of-tree patch series + hybrid `bots` branch** — ✅ resolved 2026-09-23,
    extended 2026-09-24 (legacy: top-level `6`). The framework ships as
    `local_sql_fixes/cpp/patches/`, applied by `docker/Dockerfile.trinitycore` at build
    time, so `trinitycore/` stays on vanilla `master` and `update-trinitycore.sh` can
    fast-forward it; development happens on a local `bots` branch inside `trinitycore/`,
    managed by `local_sql_fixes/cpp/work.sh` (`start`/`status`/`rebase`/`publish`/`finish`),
    where `publish` re-exports the series under stable names and numbers, and
    `build-trinitycore.sh --print-plan` reports which mode a build takes. → *Packaging: dev
    branch + out-of-tree C++ patch series*.
24. **Split the roadmap out of `AGENTS.md`** — ✅ 2026-09-24 (legacy: `4.14`). The handoff
    block and the roadmap moved here; `AGENTS.md` keeps the current-status table, the
    feature sections, the configuration and the build/verify commands (3334 → 2817 lines).
    The optional *Status*-table split was not done — its rows are current per-feature state,
    not a per-patch log. → `AGENTS.md` *Roadmap / next steps*.

25. **`bot_problematic_quests` triage ledger** — ✅ 2026-09-25, patch 0036 (legacy: `4.15`,
    was open item 7). `characters.bot_problematic_quests` records every *structural* quest
    defect a bot hits — one row per distinct `(quest_id, reason, race, class)` (10 reason
    keys, plus `detail`, `guide_key`, `step_index`, `occurrences`, `first_seen`, `last_seen`,
    `fixed`) — written by `BotMgr::RecordQuestProblem` from `BotQuestMgr::RecordProblem` at
    the exits that used to be silent, so the table doubles as the work list for questing
    fixes. The known defects are loaded once at startup (`BotMgr::LoadBotProblems`), so a
    first sighting inserts + logs an error while a repeat only counts up (debug level), and
    `Bot.Questing.LogProblems = 0` keeps the lines but turns the persistence off. Verified
    live on the running bots: `no_starter` (both detail variants, incl. the gameobject-poster
    case and a quest with no starter relation at all), `no_ender`, `no_drop_source`,
    `prereq_missing`/`not_takeable` chains, `objective_unhandled` (with a controlled
    `CRITERIA_TREE` objective, deleted afterwards), the repeat/debug path, the
    `LogProblems` 0/1 legs, and the class/race-variant exclusion (3 variant skips in the log,
    0 rows). The `.bots problems` command it left open shipped as patch 0039 (item 28). →
    *Quest-defect triage ledger (`bot_problematic_quests`, patch 0036)*.

26. **Target-side rotation gate (don't re-apply a running DoT)** — ✅ 2026-09-25, patch 0037
    (legacy: `4.9` follow-up, was open item 1). `BotRotationMgr::DefaultGatesPass` now has
    the symmetric, target-side gate: a rotation step with no `bot_rotation_condition` row
    whose spell keeps a **periodic damage/leech aura** on its target is only re-applied
    when that aura is within `DOT_REFRESH_WINDOW_MS` (3 s, capped at a quarter of the
    aura's own duration) of expiry. A/B on one stable training dummy: **48** `34914`
    (Vampiric Touch) casts, one per 200 ms tick, before → one cast per aura lifetime after;
    `589` (Shadow Word: Pain) likewise, while `8092`/`15407`/`263165` and the self buffs
    are unchanged. The first cut ("skip a spell with no direct damage effect") was wrong
    and a temporary gate diagnostic showed why: modern retail DoTs carry an initial hit
    (`34914` = `[APPLY_AURA, APPLY_AURA, 30, SCHOOL_DAMAGE]`, `589` =
    `[SCHOOL_DAMAGE, APPLY_AURA, 30, APPLY_AURA]`, `335467` =
    `[HEALTH_LEECH, APPLY_AURA, APPLY_AURA]`), so that test exempted exactly the spells
    that needed the gate — hence the periodic-aura classification, which also leaves
    *non-periodic* debuff abilities alone (monk `100780`/`100784` and warrior
    `6343`/`1464` keep firing). Re-confirmed live on the shipped 37-patch image (shadow
    priest `Morlune` vs Elwynn murlocs: ~one `34914` per mob killed, no per-tick loop).
    The `target_aura_missing` rows remain available for a spell whose cadence needs
    something other than "refresh near expiry" (item 3). → `AGENTS.md` *Class-default
    rotations* (Target-side gap) and the `bot dotgate:` verified-results entry.

28. **`.bots problems`: read and close the quest-defect ledger** — ✅ 2026-09-25, patch 0039
    (legacy: the residual of `4.15`, was open item 7's follow-up). `.bots problems
    [open|fixed] [<limit>]` prints the hottest-first rows plus a per-reason summary, and
    `.bots problems fix <questId> <reason>` marks every observed variant of a defect fixed.
    Marking one fixed also drops it from `BotMgr`'s in-memory known set, so a recurrence is
    logged as a *first sighting* again — the table stays a work list. The write is a blocking
    `DirectExecute` so the command's own follow-up read sees it (the async `Execute` made the
    first version report a row as still open). RBAC 1007 → role 192. Verified live: 66 open
    rows with the per-reason summary, four rows moved to `fixed` by one command, the fixed
    listing showing their detail and timestamps, and the open count dropping by exactly those
    four in the same batch. → *Quest-defect triage ledger* and the `bot problems:`
    verified-results entry.

29. **Carry the item id in the compiled guide route** — ✅ 2026-09-25, patch 0040 (was open
    item 8). `bot_guide_step.item_id` (schema + idempotent `ALTER`) is filled from the
    guide's `use …##<id>` by `tools/guide-compiler/compile_guides.py` (a `cast` step's `##` is
    a spell id and stays unmapped), loaded through `CHAR_SEL_BOT_GUIDE_STEPS` into
    `BotGuideStep::ItemId`, and preferred by
    `BotQuestMgr::FindUsableQuestItem(bot, preferredItemId)` — the inventory scan stays as the
    fallback for steps without an id. `TryUseQuestItemOnObjective` logs which item it used.
    Re-import: 3 747 of 4 638 `use` steps carry an id (`Human Starter` step 13 → item
    `58362`). → `AGENTS.md` *The item id in the route* and the `bot itemid:`
    verified-results entry.

27. **M4 utility layer: interrupts + defensives** — ✅ 2026-09-25, patch 0038 (legacy: `4.3`
    residual, was open item 3). The condition layer gained exactly one new gate,
    `bot_rotation_condition.target_casting` — "the victim is casting something an interrupt
    can stop", enforced by `BotRotationMgr::IsCastingInterruptible` (the same test
    `Spell::EffectInterruptCast` uses) — because a defensive is an `self_hp_max` window and a
    stance/aura swap is `self_aura_missing` + `in_combat`, both of which already existed. The
    rotation compiler's new `CLASS_UTILITY` table then injects one interrupt and one
    defensive into **every specialization** of each of the 13 classes (never the pre-spec
    baseline, whose spells are clamped to level 9) and generates their condition rows into
    `build/rotation/rotations_utility.sql`, imported with the SBA data in one transaction.
    Placement: interrupt at index 0, defensive at index 1 — the engine casts the first
    *passing* step, so a defensive at the bottom of the list (the original plan) would be
    reached only when every filler above it was uncastable; the tight gates make both
    no-ops the rest of the time. Verified live: `Pummel` (`6552`) as the first cast of three
    fights on a casting `Defias Pillager` (and never between its 15 s cooldowns), `Enraged
    Regeneration` (`184364`) the moment health crossed the 35 % gate after being blocked at
    54.3/43.1/41.2 %, both re-confirmed on the shipped 38-patch image. 24 ids were verified
    by name from the server console and levelled from `SpellLevels.db2`; warlock has no bot
    interrupt (Spell Lock / Axe Toss are pet abilities). Spec/talent-level refinement (which
    defensive a given spec wants) stays with item 2. → `AGENTS.md` *Utility layer:
    interrupts + defensives* and the `bot utility:` verified-results entry.

---

## Legacy reference map

Before this restructure the roadmap had two levels: top-level items `1`–`6`, and items
`1`–`15` nested inside top-level `4` (the questing/rotation priorities). A bare reference
such as *roadmap item 6* meant the **nested** item `4.6`; the top-level items were always
referenced in context (`.bots` commands, packaging, …). Bare numbers in the handoff block
below, in the `AGENTS.md` prose written before this pass, and in the commit messages of
patches 0035 therefore resolve through the `4.N` rows.

| legacy | item | now |
|---|---|---|
| top-level `1` | verify the initial goal end-to-end | 10 |
| top-level `2` | `.bots` commands | 11 |
| top-level `3` | per-bot AI loop | 12 |
| top-level `4` | bot goals + questing (the container item) | 13 |
| top-level `5` | persisted bot roster | 21 |
| top-level `6` | packaging | 23 |
| `4.1` | looting + simulated auto-sell | 14 |
| `4.2` | ground-effect avoidance | 15 |
| `4.3` | class ability rotations (engine/level gating/baseline) | 16 — utility residual done as 27, spec rows in 2 |
| `4.4` | Victory Rush in the baseline rotation | 9 |
| `4.5` | item id in the compiled guide route | 8 |
| `4.6` | auto-login pool + relogin | 22 |
| `4.7` | travel optimizer (`LibRover` model) | 5 |
| `4.8` | bot autogearing (data done, runtime open) | 4 |
| `4.9` | rotation condition layer for the class defaults | 17 — follow-up in 1, done as 26 |
| `4.10` | M3 collect/loot objectives | 18 — residual work in 6 |
| `4.11` | rotation priority lists from ClassCodex | 2 |
| `4.12` | skip already-satisfied guide steps | 19 |
| `4.13` | persist the guide cursor and resume it | 20 |
| `4.14` | split the roadmap out of `AGENTS.md` | 24 |
| `4.15` | `bot_problematic_quests` triage ledger | 7 → 25 (done 2026-09-25) |

---

## Handoff (context-cleared resume block, 2026-09-25)

> ### ⏯ RESUME HERE (context-cleared handoff, 2026-09-25)
>
> **State:** patch series is `0001`–`0013`; `trinitycore/` is clean on vanilla `master`;
> the 13-patch series applies (`local_sql_fixes/cpp/apply-patches.sh --check` OK); the
> local image was rebuilt and deployed (`docker compose up -d --force-recreate
> worldserver bnetserver`), `RestartCount = 0`; `Botwarrior` is online, **level 5**,
> alive, repaired, questing and casting Slam.
>
> **Done this session (all inside patch 0013 + local files):**
> 1. **M4 class ability rotations** — `BotRotationMgr` replays Blizzard's SBA spell
>    priority lists (compiled by `tools/rotation-compiler/` into
>    `characters.bot_rotation`), gated by a hand-authored `bot_rotation_condition`
>    layer. Fury is the first spec; `.bots rotation` (RBAC 1006) and `state rotation`
>    added. See *Class ability rotations* below.
> 2. **Level gating** — `bot_rotation.min_level` (from `SkillLineAbility` + SpellLevels;
>    level-10 floor for spec/talent abilities), plus documented unlock levels. See the
>    *Level gating* section in `tools/rotation-compiler/README.md`.
> 3. **General corpse recovery** — moved from `BotQuestMgr` (Questing-only) into a
>    goal-independent `BotAI` layer (`Bot.CorpseRecovery.Enabled`).
> 4. **Simulated free auto-repair** — `BotLootMgr::RepairEquipment`
>    (`Bot.AutoRepair.Enabled`); broken weapons were making all weapon abilities fail
>    with `SPELL_FAILED_EQUIPPED_ITEM_CLASS`.
> 5. **Ground-effect stall fix** — watchdog checked before avoidance, not reset on clear,
>    per-step `HazardAvoidCount` skip. See *Bot stability & level-appropriate abilities*.
>
> **Dev flags left ON intentionally** in `configs/worldserver.conf`:
> `Logger.bots=2,Console Server`, `Bot.Rotation.Debug=1`, `Bot.Questing.Debug=1`,
> `Bot.CorpseRecovery.Enabled=1`,
> `Bot.AutoRepair.Enabled=1`. The shipped defaults in `worldserver.conf.dist` are quieter
> (`Logger` untouched, `Bot.Rotation.Debug=0`, `Bot.Questing.Debug=0`).
>
> **Done (2026-09-25, patch 0014):** the pre-spec/class-baseline rotation is implemented.
> Below level 10 `BotRotationMgr` now runs the *class baseline* rotation
> (`bot_rotation` rows under synthetic spec ids `100000 + class`) instead of the
> class-default spec rotation, so a low-level warrior uses **Charge**, **Shield Slam**
> and **Slam** (its real auto-learned kit) as soon as they unlock. The list is compiled
> by `tools/rotation-compiler/compile_rotations.py` from the class's auto-learned abilities
> merged with any sub-10 spells its initial specialization ships. Hamstring/Taunt/Pummel/
> Victory Rush are deliberately left out of the priority list (utility) — see the
> *Class ability rotations* section.
>
> **Done (2026-09-25, local SQL): class defaults for every class.** Bots keep the
> client's pre-spec "initial" specialization (1446 warrior, 1449 mage, ...), which ships
> no SBA list, so `GetRotationSpec` returned 0 from level 10 up for every class except
> warrior and the bot silently went auto-attack-only (live case: `Kath`, evoker, 10).
> `bot_rotation_spec` now seeds all 13 classes. Verified live: `Kath` → `devastation`,
> `Everard` (mage 10) → `frost`, `Morlune` (priest 10) → `shadow`, `Hadrian`/
> `Botwarrior` (6) → `baseline`. **Whenever you add a class/spec, keep this table in
> sync** — a missing row is silent.
>
> **Done (2026-09-25): Zygor gear advisor compiled.** `tools/gear-compiler/` +
> `local_sql_fixes/characters/2026_09_25_03_characters_bot_gear.sql` give
> `characters.bot_gear*` (53 rulesets / 565 stat weights / 411 item-type weights, keyed
> by the same spec ids as `bot_rotation`), with the Zygor key → `ItemClass`/`ItemSubClass`
> /`ITEM_MOD_*` mappings in committed SQL. The runtime `BotGearMgr` is **not** written
> yet; design is in `docs/bot-autogearing.md`.
>
> **Done (2026-09-25, session 2): rotation defaults, quest-step diagnostics.**
> * `bot_rotation_spec` now seeds **all 13 classes** (was warrior only). Bots keep
>   the client's pre-spec "initial" specialization, which ships no SBA list, so
>   every non-warrior bot silently went auto-attack-only at level 10 (verified:
>   `Kath` evoker 10 was `none`, now `devastation`; `Everard` → `frost`,
>   `Morlune` → `shadow`). Keep this table complete when adding a class.
> * Patch 0022: `BotRotationMgr::DefaultGatesPass` — a step without a
>   `bot_rotation_condition` row no longer recasts a buff every tick (`1459` went
>   from 14× in a row to 1×) and only heals below 90 % health.
> * Patches 0023/0025/0026: `Bot.Questing.Debug` step diagnostics — **every early
>   exit is supposed to name itself** (accept-check failures, no giver id, no
>   creature in range, a kill target that is not an objective, objective totals,
>   turn-in/objective fallbacks) plus the **step cursor** on entry. This is now the
>   primary debugging tool for questing; turn it on with
>   `Bot.Questing.Debug = 1` + `.reload config`.
> * Patch 0024: an `accept` gets the 180 s travel watchdog (it is a walk-to-an-NPC
>   step; the 30 s `StepTimeout` skipped distant givers) and the NPC search is
>   400 yd. Verified: `Botwarrior`/`Morlune` `accepted quest 37112`, `Botwarrior`
>   `turned in quest 37112` — the first quest events of the session.
>
> **Done (2026-09-24, P0 of the prioritised roadmap: patch 0027–0031).** The
> roadmap's P0 (unblock questing) is implemented. Three root causes were found by
> the instrumentation and fixed; see the *Quest-step diagnostics, item and
> exploration objectives* section.
> * **0027 — every skipped quest step explains itself.** The four `DoAccept`
>   exits now report (including a full breakdown of `Player::CanTakeQuest`'s
>   gates: level/race/class/skill/reputation/prerequisite/breadcrumb/conditions/
>   expansion), plus `DoTurnIn`, `DoHint`, `DoKill`, `DoUse`, an unresolved
>   `goto`, a `talk` step that only records its NPC, and any action with no
>   handler.
> * **0027 — item objectives are hunted, not skipped.** A `collect` step whose
>   quest has an uncollected ITEM objective resolves the drop source from the
>   world DB (`creature_loot_template` → `creature_template_difficulty.LootID`)
>   and kills + loots it; the corpse looting moved to a shared
>   `LootKilledTarget` that runs for every step. Covers 8,401 guide steps /
>   3,953 quests.
> * **0029 — distant targets are walked to, not chased.** `MoveChase` for a
>   150 yd dropper produced `MoveSplineInitArgs::Validate: _checkPathLengths()
>   failed`, the chase generator never retried, and the bot stood still while its
>   rotation failed every cast on an out-of-range target. Beyond 30 yd the bot
>   now uses a point move.
> * **0031 — AREATRIGGER ("explore") objectives are credited at the guide
>   point.** The client-only `CMSG_AREA_TRIGGER` never arrives from a bot; the
>   bound `areatrigger_involvedrelation` rows for quest 62 point at triggers
>   under the world, and a bot walking to them died. The credit now mirrors
>   `HandleAreaTriggerOpcode` at the guide's own coordinate, announcing a trigger
>   only when the bot is already inside one.
> * **0030 — the hunt keeps its target** instead of re-scanning 250 yd of grids
>   four times a second.
> * Also verified: the "silent accept skips" the roadmap suspected are mostly
>   **correct** skips of the compiler-flattened class/race variants
>   (`class mask 128 excludes this class`) and of already-rewarded content — the
>   real blocker was the unfinished 47/60/62 Goldshire chain.
>
> **Next:** the remaining prioritised items are (in payoff order) the target-side
> rotation gate (a negative spell without a condition row is re-cast on a target that
> already has its debuff), the auto-login bot pool, ClassCodex-authored rotation
> conditions, `BotGearMgr`, and the travel optimizer. Questing itself now progresses
> (item objectives are hunted, exploration objectives are credited, and the route
> cursor skips what the bot has already done).
>
> **Other follow-ups:** the target-side variant of the rotation gate (a negative
> spell without a condition row is re-cast on a target that already has its debuff —
> `Morlune` re-applied `34914` eleven times; one line in `DefaultGatesPass` or
> `target_aura_missing` rows per spec); hand-authored conditions for the class
> defaults and for utility (Arms/Protection, interrupts, defensives, racials — M4);
> the pre-existing async race when setting a goal/rotation/**level** and logging the
> bot in with the same piped console session (set the value, wait, then log in);
> and the roadmap items requested earlier — (6) auto-login every bot at server start,
> (7) the `LibRover`-style travel optimizer, (11) rotation priority lists authored
> from ClassCodex. (12) *skipping already-satisfied guide steps up front* is **done**,
> patch 0033; (13) *persisting each bot's guide + step so a login resumes at the
> frontier* is **done**, patch 0034 (`characters.character_bot_route`; verified live —
> `Bot 'Botwarrior' resumed guide route '...' at step 81/155` across a worldserver
> recreate, plus the four fallback paths). (14) *splitting the roadmap out to
> `ROADMAP.md`* is requested but not done — `AGENTS.md` is ~3 200 lines and loads on
> every task; see the roadmap entry for the requirements (content-preserving move,
> stable item numbers, `AGENTS.md` keeps only status/architecture/config/commands).
> (15) *a `bot_problematic_quests` ledger* is requested: record every structural quest
> defect a bot hits (no starter/ender, no drop source, unimplemented objective type, no
> AREATRIGGER credit) as one deduped row, and log to the error log only on first
> sighting — a live todo list of quests to fix, with the correct class/race-variant
> skips explicitly excluded.
>
> **Live stack state at handoff:** `Botwarrior` (guid 14, level 9, questing
> `Elwynn Forest (1-70)` at step 104/155) online; `RestartCount = 0` for
> worldserver/bnetserver/db; series is **34 patches** and `apply-patches.sh --check` is OK;
> `trinitycore/` is clean on `master` (`a352b1fa90`, == `origin/master`) and also carries a
> local **`bots` branch** (34 commits ahead, the hybrid dev branch — see *Packaging* and
> `local_sql_fixes/cpp/README.md`); image `trinitycore/trinitycore:local` (`a352b1fa9017+`).
> `Bot.Questing.Debug=1` and `Bot.Rotation.Debug=1` are left ON in the dev
> `configs/worldserver.conf`.

**Updates since this block was written:** this block is a snapshot — its *Next* and *Other
follow-ups* lists and its patch count / live stack state (34 patches, `a352b1fa9017+`) are
superseded by *Open work* above (the series is **37 patches** now, with
`Bot.AutoLogin.Min = Max = 5`). Of the items it lists: `4.14` (this split) is **done**
(item 24), `4.15` (`bot_problematic_quests`) is **done** (item 25), `4.9`'s target-side
follow-up is **done** (item 26, patch 0037), `4.3`'s utility residual is **done** (item 27,
patch 0038 — what is left of it is per-spec rows, item 2), and the bare numbers
`(6)`, `(7)`, `(11)` resolve through *Legacy reference map* to items 22, 5 and 2.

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
