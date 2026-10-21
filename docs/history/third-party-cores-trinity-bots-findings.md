# Trinity-Bots / NPCBots (trickerer) — third-party findings

Reference clone of **NPCBots**, the creature-based bot mod for TrinityCore 3.3.5 / AzerothCore WotLK,
read 2026-10-20 for roadmap item 765. The checkout is `third-party-cores/Trinity-Bots/`, clone tip
`b50a9b6` (2026-10-17, "NPCBots v5.4.667a. Merge. Bugfix", `--depth 1`) of
`https://github.com/trickerer/Trinity-Bots`. The README pins it to TrinityCore-3.3.5-with-NPCBots
`44d8df1e2a` (17 Oct 2026). The code ships as one patch, `NPCBots.patch` (5.3 MB, 213 file diffs, 65 of
them new files under `src/server/game/AI/NpcBots/`, 79,116 lines in total there; `bot_ai.cpp` alone is
21,486). I extracted the files into a scratch dir (new files from their `+` lines, modified core files as
raw hunks). Nothing was copied into our tree, and no file of ours was edited.

**Path convention.** A bare `file.cpp:Function:line` is a file under `src/server/game/AI/NpcBots/` in
the patch. A `patch:<path>` anchor is any other file in the patch (`worldserver.conf.dist` hunks, the
SQL). `SQL/...` and `README.md` are relative to the clone root. A `bots:<path>:line` anchor is our
framework at the `bots` branch tip `ea7b340` (2026-10-20), read from a `--depth 1` clone of
`refs/heads/bots`. All of those paths are under `src/server/game/Bots/` unless they say otherwise.

**Evidence convention.** I read every anchor from the extracted tree or from `bots`, and I re-checked
every line number cited here with `grep -n` before writing it down. No claim comes from a summary. I
mark judgement `[INFERENCE]`. **The model gap.** NPCBots are `Creature`s driven by a `CreatureAI`
subclass (`bot_ai.h:51`: `class bot_ai : public CreatureAI`). Ours are `Player`s with a session and a
`PlayerAI`. So everything that rests on creature-only machinery does not port: the spell-mod hooks that
fake talents, the remove-and-re-add teleport, the template/outfit display hacks, and the speed boosts.
The behaviour logic on top of it often does port.

---

## 1. What it is

* **A hireling mod, not a population sim.** The README calls them "hireable pet-like minions"
  (`README.md:51`). The core loop is: a bot follows its owner, buffs, heals, fights the owner's
  targets and resurrects. 312 bots ship as pre-placed creatures that a player hires through gossip
  (`README.md:1014`). They come in 10 player classes plus 9 custom "extra" classes (Blademaster,
  Archmage, Dreadlord, ...), with one `bot_<class>_ai.cpp` each.
* **A second, autonomous mode: wandering bots** (`README.md:751-754`). These are unowned bots that
  roam the continents on a hand-authored node graph (§3) and fill battleground queues
  (`NpcBot.WanderingBots.BG.Enable`). They give "small reward for kill and bonus experience" (§3).
* **Questing: none, confirmed.** No NpcBots source calls a quest-state API: `grep` for
  `GetQuestStatus|AddQuest(|CanTakeQuest|RewardQuest|KilledMonsterCredit|QUEST_STATUS` over every
  `*.cpp`/`*.h` in `AI/NpcBots/` returns nothing. The only quest touch-points are these:
  * the looter role picks up quest items **for the owner** (`bot_ai.cpp:11775-11790`, reading
    `loot.GetPlayerQuestItems()` keyed by the player's guid);
  * a quest link formatter for chat (`bot_ai.cpp:_AddQuestLink:15494`);
  * the `HealTargetIconMask` config, which the README pitches for escort quests (bots treat a marked
    NPC as a party member, `README.md` §Config, `NpcBot.HealTargetIconsMask`).

  A wanderer "levels" by a kill counter, not by XP or quests (`bot_ai.cpp:2170`:
  `_baseLevel + _killsCount * XPGainMod / (level*20)`).

## 2. Routing and movement

### 2.1 Following the owner (the main mode)

* **The formation is role-shaped** (`bot_ai.cpp:_calculatePos:849`). Tanks spread over a ±π/6 arc in
  front (`:855-862`). Ranged spread over ±π/3.5 behind (`:864-871`, `angle += M_PI`). Melee DPS go to
  the sides (`:874-883`, `±M_PI/2`). Each bot's slot comes from the owner's per-role roster
  (`GetNpcBotSlotByRole`). The gap scales with the follow distance setting (`:890`).
* **Look-ahead.** While the leader moves forward, the follow point is pushed `max(followdist*0.08, 6)`
  yd ahead along the leader's facing, and kept only if it is in the leader's LOS (`bot_ai.cpp:930-938`).
  Flyers step the point inward up to 5 times until it is in LOS (`:906-923`). Walkers use
  `GetFirstCollisionPosition` (`:926`).
* **Catch-up speed.** The bot gets 1.25/1.5/2.0x run speed at 10/30/50 yd behind (`bot_ai.cpp:957-964`).
  This is a creature-only cheat: a Player's speed is client-visible movement state. Not applicable.
* **Re-path hysteresis.** Following uses repeated `MovePoint`, not `MoveFollow` (`bot_ai.cpp:981`).
  The point is re-issued only when the current destination drifts from the new formation point by more
  than `followdist × {0.125 forward-moving, 0.03125 moving, 0.25 standing}` (min 3 yd)
  (`bot_ai.cpp:18424-18433`).
* **Owner too far.** `BotMgr::Update` teleports the bot to the owner when it is on another map or more
  than `SIZE_OF_GRIDS` (533 yd) away and not on STAY (`botmgr.cpp:Update:229-236`). It also does so
  while "restricted", which includes the owner being on a taxi (`botmgr.cpp:RestrictBots:264`). So bots
  do not fly taxis: they are re-placed when the owner lands [INFERENCE from the restrict→teleport
  path]. Instance entry goes through `BotMgr::OnTeleportFar` (`botmgr.cpp:530`), with group
  membership required for dungeons (`RestrictBots:259-300`).
* **Transports.** When the master is on a transport and the bot is within 20 yd, the bot is
  `AddPassenger`ed onto the same one at the master's offset and gets `UNIT_STATE_IGNORE_PATHFINDING`
  (`bot_ai.cpp:17974-17990`).
* **Flying.** Bots fly only by copying the master's flying mount (`SetCanFly`/`SetDisableGravity` on
  mount aura, `bot_ai.cpp:7414-7424`). There is no flight pathing. Swimming has no special logic beyond
  a trace log (`bot_ai.cpp:18840`). `PATHFIND_NOT_USING_PATH` is accepted as "swimming"
  (`:18844`).
* **Vehicles.** Per-vehicle hand-written tactics for 7 WotLK vehicles (`README.md:689-700`;
  `bot_ai.cpp:DoVehicleActions:17402`, `DoSkytalonVehicleStrats:16751`).

### 2.2 Chasing, stuck and unstuck

* **Impossible chase** (`bot_ai.cpp:UpdateImpossibleChase:15688`), for unowned bots only. Every
  `_chaseTimer` (5 s for a wanderer, 20 s otherwise, `:15729-15732`):
  * a target that is out of reach or out of LOS bumps `_unreachableCount` and gets a non-pathed
    `MovePoint` (`:15703-15716`);
  * after 5 of those the bot does a ballistic `MoveJump` onto the target (`:15725`,
    `BotMovement BOT_MOVE_JUMP:1001-1004`);
  * after 3 jumps it drops the target and evades (`:15696-15701`).
* **Reachable sub-goal on NOPATH** (`bot_ai.cpp:GetNextEvadeMovePoint:18793`).
  1. Cap the leg at the core's path budget: `(MAX_POINT_PATH_LENGTH-1)*SMOOTH_PATH_STEP_SIZE-2`
     (`:18800`). That is ~290 yd on our core too (`PathGenerator.h:38,40` on master: 74 points × 4 yd).
  2. If `PathGenerator` returns NOPATH/SHORT/SHORTCUT, move the probe point back along the same bearing
     (`fulldist *= 0.72`, `:18829`), re-snapping z to ground or floor, until a path exists or the leg
     is under 25 yd.
  3. Shorten the accepted path by a random 5-15 yd (`ShortenPathUntilDist`, `:18847,18859`).
* **Stuck → teleport.** `_evadeCount` goes up on each evade tick the bot is not moving (`:18675`).
  * A wanderer casts a hearthstone visual and teleports to its current node (`:18632-18641`,
    `OnSpellHit WANDERER_HEARTHSTONE:7397-7404`) when any of these holds:
    * `_evadeCount >= 50`;
    * it is > 800 yd from the node (`MAX_WANDER_NODE_DISTANCE`, `botdatamgr.h:35`);
    * z is invalid;
    * it is 2D-near but 3D-far (`dist2d < 20 && dist3d > 100`, wrong floor/cave, `:18633`).
  * An owned or home bot teleports home after `_evadeCount >= 10` or half a grid away (`:18644-18657`).

### 2.3 Long-range travel: the wander graph

* **Data.** `creature_template_npcbot_wander_nodes` (`patch:sql/base/world_npcbots.sql:777`) has these
  columns: id, name, map, zone, area, min/max level, min/max wait, proximity, flags, xyz/o, and `links`
  as a text list of `id:weight`. The base dump holds **5,098 nodes**: map 0 (Eastern Kingdoms) 814,
  1 (Kalimdor) 1,507, 530 (Outland) 1,361, 571 (Northrend) 1,260, and about 150 across BG maps (counted
  from the INSERT rows). All are hand-placed, with names like `hellfire001`
  (`SQL/updates/world/2024_10_31_creature_template_wander_nodes.sql`).
* **Flags** (`botwanderful.h:21-65`) cover:
  * spawn points;
  * faction-only nodes;
  * `CAN_BACKTRACK_FROM`;
  * `MOVEMENT_IGNORES_PATHING`, which skips mmaps between a flagged pair (`bot_ai.cpp:18690-18694`);
  * `FORCE_JUMP_BEGIN/END`, which jumps a cliff edge instead of walking it (`:18680-18688`);
  * `NOT_A_START_POINT`;
  * a set of BG objective markers.
* **Links are same-map only.** The loader rejects a cross-map link (`botdatamgr.cpp:LoadWanderMap`,
  the "ON A DIFFERENT MAP" error at `:1786`). It also validates self-links, missing targets and
  near-zero weights (`:1770-1818`).
* **Movement on the graph is a weighted random walk, not a route.**
  `bot_ai.cpp:GetNextWanderNode:19122` takes the current node's links and keeps those whose level band
  fits (`lvl+2 >= min && lvl <= max`, `:19130-19132`) and whose faction matches. It drops the node it
  came from unless the node is flagged backtrack (`:19174-19175`), then picks by link weight
  (`SelectRandomWeightedContainerElement`, `:19178`). With no viable link ("overleveled or died",
  `:19182`), it picks a random level-fitting spawn node to teleport to.
* **A BFS exists, but only for battlegrounds.** `WanderNode::GetShortestPathLinks`
  (`botwanderful.cpp:224`) is a hop-count BFS from each first-hop link. Its only callers are the BG
  objective logic in `bot_ai.cpp:GetNextBGTravelNode` (`:19317-19811`).
* **No taxi, portal, boat or hearth routing.** Map changes for wanderers are teleports
  (`bot_ai.cpp:18571`).
* **Editing tools.** `.npcbot wp` has 16 subcommands: spawnall/add/del/move/setlinks/setweights/
  setflags/setlevels [z]/... (`botcommands.cpp:500-518`). Nodes are shown as spawned creatures, and
  links as beam auras (`WP_SPELL_ID_LINK_TO/FROM = 64034/64036`, `botwanderful.h:75-76`;
  `SetupLinkToAura:436`).

**Verdict vs ours.** Our long-range planner is far beyond this:
* `BotRouter` is a Dijkstra over compiled `bot_travel_edge` rows plus the item 701 walk-graph tables
  (`bots:BotRouter.h:1-8`). It is still shadow-only, behind `Bot.Travel.Router` (default 0).
* `BotTravelMgr` prices walk, mount, hearth, taxi, portal, teleport, transit and air
  (`bots:BotTravelMgr.h:25-48`).

The wander graph has nothing to teach the planner: it is a random walk on a same-map graph with
teleport fallbacks. **Not applicable** as a planner. **Idea only** for three pieces: the in-game
node editor with link beams, the per-edge `IGNORES_PATHING`/`FORCE_JUMP` flags, and the load-time
graph validator. Our walk-graph side tables (item 701) are authored offline. An in-game
`.bots wp`-style editor would let a human fix one bad edge where it is [INFERENCE].

The NOPATH sub-goal search (§2.2) is **portable**. Our quest walker issues one
`MovePoint(dest)` for the whole leg and only skips the re-issue while the same destination is in
flight (`bots:BotQuestMgr.cpp:MoveToArriving:5851-5880`). I found no fallback in it for a destination
mmaps cannot reach. Our NOPATH handling lives in the dungeon and wedge code (`bots:BotDungeonMgr.cpp:1699`,
`bots:BotWedgeMgr.cpp:339`) and in travel pricing (`bots:BotTravelMgr.cpp:1095-1104`), not in the walker.
The length cap itself is probably harmless for us: a finished partial `MovePoint` gets re-issued from
the new position on the next tick, which segments the walk anyway [INFERENCE]. The gain is the
shrink-along-bearing retry for NOPATH/SHORTCUT.

Our stuck handling is all at coarser grain:
* level and step stall timers (`bots:BotQuestMgr.cpp:5284-5312`, `.bots stuck`);
* the archaeology walker's own stuck detector (`bots:BotArchaeologyMgr.cpp:280`);
* the read-only party wedge watchdog (`bots:BotWedgeMgr.h`).

The evade-count idea is **idea only**: "N ticks with a point move installed and no displacement →
escalate". An escalation that teleports a Player is a visible tell. Prefer the sub-goal retry and
then a give-up/re-route.

**Follow.** Ours is `MoveFollow` with a role-agnostic, behind-only arc that is deliberately never in
front of the anchor (`bots:BotAI.cpp:ResolveFollowSlot:269`, the item 152 comment `:255-260`;
`StartFollow:2098-2119`).
* The role-shaped formation is **not applicable**. Tanks in front contradicts the item 152 decision
  for travel.
* The look-ahead point and the re-issue hysteresis are **idea only**. They only matter if we ever drop
  `MoveFollow`, whose generator already re-targets itself.

## 3. World population: the wandering bots

* **Spawning.** `BotDataMgr::GenerateWanderingBots` (`botdatamgr.cpp:1867`) asks for
  `NpcBot.WanderingBots.Continents.Count` bots (default 0, `patch:.../worldserver.conf.dist:602`).
  Names and visuals are cloned from un-spawned bot templates. Wanderers are **not saved** (conf comment
  `:596-600`).
* **Placement.** Bots are placed at SPAWN-flagged nodes by faction (`botdatamgr.cpp:522-540`). The
  level comes from per-10-level bracket percentages (`NpcBot.WanderingBots.Continents.Levels`,
  `:588`), and the loader warns about a level that has no spawn node (`:1756`).
* **Throughput is paced:** one spawn per 500 ms (`botdatamgr.cpp:Update:877-886`).
* **Behaviour.** A wanderer walks node to node and waits `min/maxwaittime` at each (`bot_ai.cpp:18755`).
  It attacks what its target search finds (the wanderer branch of `_getTargets`, `:4416`). When it
  dies it revives and is placed at a new node (`:18551-18578`). Mages Blink forward to travel faster
  (`bot_mage_ai.cpp:CheckBlink:711-721`).
* **Battlegrounds.** A wanderer team fills a BG queue (`GenerateBattlegroundBots:1947`). Node flags
  name flags, bases and boss rooms, which the BG travel picker routes to (`GetNextBGTravelNode`, §2.3).
  It is hand-written per BG: AV/WS/AB/EY in `OnWanderNodeReached:20179`.

**Verdict.** **Not applicable** as a design: our population is real Player characters doing real
quests (`bots:BotPoolMgr.h:72-76`, the roster and auto-login pool). The 500 ms spawn pacing is
**idea only**, already covered by our auto-login pool's own pacing [INFERENCE, not re-read]. BG play is a
whole feature we do not have. Its node-flag design (objective markers on a graph) is the cheapest shape
for it if one is ever wanted. **Idea only.**

## 4. Combat

### 4.1 Structure and spell selection

* **One hand-written C++ AI per class**, with no data-driven layer. For example
  `bot_priest_ai.cpp:UpdateAI:391-472` is a fixed sequence of procedures: `Disperse`, `doDefend`,
  `MassGroupHeal`, `ShieldGroup`, `BuffAndHealGroup`, `CureGroup`, `CheckSilence`, `CheckShackles`, and
  so on. Each procedure has inline conditions and `Rand()` gates. The spells are rank-1 ids mapped to
  the highest learned rank (`bot_ai.cpp:InitSpellMap:6799`, `GetSpell:6863`).
* **Talents are faked.** Each class AI overrides about 15 `ApplyClass*Mods` hooks (crit, damage, cost,
  cast time, cooldown, radius, ...) that hard-code talent and glyph effects (`bot_priest_ai.cpp:1067-1571`).
  The patch hooks these into the core's spell code.
* **Engage delay.** `NpcBot.EngageDelay.DPS/Heal` (`patch:.../worldserver.conf.dist:352-362`).
* **Verdict.**
  * Rotations: **not applicable**. Our ladder is data (`bot_rotations_dsl/` → `BotRotationDsl.h`), on
    12.x spells, with real talents. Their rotations are 3.3.5 spell ids and imperative code.
  * The faked-talent hooks: **not applicable**, since our bots are Players with real talents.
  * The engage delay: we already have it as `AssistHoldsForThreat` (`bots:BotAI.cpp:1245`).

### 4.2 Targeting

* `bot_ai.cpp:_getTargets:3855` checks, in this order:
  1. queued orders;
  2. hard-coded encounter targets (24 `GetMapId() == N` special cases in `bot_ai.cpp`; e.g. ICC
     Marrowgar bone spikes `:3949`, Sindragosa ice tombs `:4017`, LK val'kyr `:4050`);
  3. **raid-icon priorities**, per role: off-tank `:4079-4136`, tank `:4141-4198`, DPS/ranged
     `:4205-4260`, from config bit masks (`NpcBot.TankTargetIconMask` and the others,
     `patch:.../worldserver.conf.dist:196-201`);
  4. the master's victim (`:4268`);
  5. its own victim, then party members' victims (`:4345-4395`);
  6. its own attackers (`:4405-4413`).
* **Verdict.** **Portable: raid-icon priority targeting.** Ours has no raid-marker read: no
  `TargetIcon`/marker hit under `bots:src/server/game/Bots/`. Master's `Group` keeps
  `m_targetIcons[TARGET_ICONS_COUNT]` (`trinitycore Group.h:54,443`) with a setter but no public
  getter, so the port is a one-line accessor plus a step in `BotAI::ResolvePartyAssistTarget`
  (`bots:BotAI.cpp:979`): skull/cross first for DPS, a "tank this mark" rule for the tank. This is
  how a human steers a bot party without commands [INFERENCE about value]. The encounter special
  cases are **not applicable** (3.3.5 bosses).

### 4.3 Threat and tanking

* **Tank facing.** `bot_ai.cpp:AdjustTankingPosition:5628`. With 2+ attackers and any of them meleeing
  the tank from behind (`!me->HasInArc(M_PI, u)`, `:5663`), the tank steps back about one combat reach
  at up to 6 trial angles, so all attackers end up in its front arc. It is randomised (`Rand() >
  10+20*IsDungeon` skips it).
* **Melee behind target.** `bot_ai.cpp:MoveBehind:5733`. A non-tank melee whose target is not attacking
  it (rogue/cat: also not CC'd or a player) steps to the target's back at combat reach. It skips
  positions inside an AoE spot (`:5751`) and re-checks every 1-2 s for rogue/cat, 1-4 s for others
  (`:5756`).
* **Verdict.** **Portable, both.**
  * Ours: melee simply `MoveChase`s at default range. The only chase angle comes from the follow arc
    "re-centred on the enemy", and only for ranged (`bots:BotAI.cpp:UpdateCombatPosture:1796`, melee
    branch `:1810-1825`, ranged bearing `:1837-1844`).
  * Behind-target for melee DPS is `MoveChase(target, {}, ChaseAngle(M_PI, tol))` when
    `target->GetVictim() != me`. That one-branch change in `UpdateCombatPosture` matters for 12.x
    (parry/frontals) [INFERENCE].
  * Tank facing is a small addition to the tank branch of the same function.

### 4.4 Healing triage

* **Candidate pool.** `bot_ai.cpp:BuffAndHealGroup:1220` collects the members at or below the bot's
  heal threshold, plus tanks (`:1254-1290`), and then picks **at random** among them
  (`SelectRandomContainerElement(targets3)`, `:1294`; group path `:1408`).
* **Predicted health.** The class `HealTarget` then gates and chooses using a **predicted health**:
  `bot_priest_ai.cpp:HealTarget:581` computes `hps = GetHPS(target)` (heal-in minus damage-in per
  second, `:594`) and `xppct = hp% + hppct/s × 2-2.5 s` (`:598`). It skips the heal when the projection
  is ≥95% and hp ≥25 (`:601-602`), and fires Guardian Spirit and Pain Suppression on a falling
  projection (`:604-625`).
* **The rolling window.** HPS comes from `DPSTracker` (`botdpstracker.h:7-12`): per-guid damage taken
  in 10 × 500 ms buckets (5 s window), reset after 5 s of party inactivity, fed by the owner's
  `BotMgr::Update` (`botmgr.cpp:185`).
* **Ours.** `ResolvePartyHealTarget` picks the highest urgency score: role weight × (100 − hp%), skipping
  targets that a heal is already being cast at (`bots:BotRotationMgr.cpp:4070`, item 207). That beats
  their random pick. But ours reads **only current health**. `BotCombatMetrics` keeps per-run totals
  and periodic threat snapshots (`bots:BotCombatMetrics.h:32-51`), not a rolling per-target rate.
* **Verdict.** **Portable: the rolling damage-taken window and the projected-health term.**
  * Add a 5 s ring buffer per guid beside the existing `Unit::DealDamage` hook (`BotCombatMetrics::OnDamage`,
    `bots:BotCombatMetrics.h:105`).
  * Feed the projection into the urgency score, so a tank at 70% losing 20%/s outranks a DPS at 50%
    that is holding.
  * Expose it as a DSL gate (e.g. `target_dtps_pct > N`) for emergency cooldowns.

### 4.5 Interrupts, dispels, CC

* **Interrupts.** `bot_ai.cpp:FindCastingTarget:6573` returns a **random** hostile caster in range
  (`:6590`), preferring one marked no-DPS. The filter (`bot_GridNotifiers.h:CastingUnitCheck:614-680`)
  checks immunity and real interruptibility (`CastInterruptionCheck:686`: mechanic-immune mask,
  `SPELL_PREVENTION_TYPE_SILENCE`, interrupt flags on the current spell). Ours is ahead: party interrupt
  ranks and per-cast claims (`bots:BotRotationMgr.h:545-598`). **Not applicable.**
* **Dispels.** `bot_ai.cpp:_canCureTarget:1734` derives the mask from the cure spell's
  `SPELL_EFFECT_DISPEL` misc values, and `_getBotDispellableAuraList` keeps auras whose dispel type
  matches. It skips positive auras on friends and negative ones on enemies (`:1786`), and has an explicit
  **don't-dispel list**: Vampiric Touch for healers (`:1790`), and diseases under Unholy Blight (`:1769`).
  Ours has the dispel-type gates in the DSL (`bots:BotRotationMgr.cpp:742-767`, `G_DispelCandidate`,
  `G_DispelMagic*`). **Idea only:** a data-side "do not dispel" spell list (12.x has its
  dispel-punishing debuffs) as a DSL-visible filter [INFERENCE: I did not check whether ours already
  filters any].
* **CC.** Per-type finders: `FindPolyTarget:6466`, `FindFearTarget:6486`, `FindUndeadCCTarget:6526`,
  `FindRootTarget:6549`. They filter by creature type in `CastingUnitCheck` (`:647-669`). Ours has
  `G_CcTarget` (`bots:BotRotationMgr.cpp:759`). Nothing new.

### 4.6 AoE avoidance and combat positioning

* **AoE spots** (`bot_ai.cpp:CalculateAoeSpots:4964`): the hostile periodic-damage dynamic objects
  within 60 yd, radius-padded (`:4981-4985`). Hard-coded GO hazards are added for MC/AQ20 and others
  (`:4988-5023`). For owned bots the owner's `BotMgr::Update` computes them **once per party per tick**
  (`botmgr.cpp:195`).
* **Attack position** (`CalculateAttackPos:5330`, ranged): it rotates and shortens the candidate point
  until it is in LOS, not too far from the master and outside every AoE spot. Failing that, it picks
  the nearest of `CalculateAoeSafeSpots` (`:5202`, used at `:5439`) that still allows the attack. An
  "avoid frontal AoE" angle mode is per owner (`:5344`).
* **Ours.** `BotHazardMgr` sees more: dynamic objects, harmful periodic-trigger creatures, hostile
  area triggers and front-arc casts (`bots:BotHazardMgr.h:33-47`). It escapes to a single computed
  point (`GetEscapePoint:181`).
* **Verdict.**
  * Detection: nothing to port.
  * **Idea only:** pick the escape among several candidate safe spots, and require that the bot can
    still attack from it. Our item 195 already checks "still able to act" for one point
    (`bots:BotAI.cpp:1897-1903`).
  * **Idea only:** compute the hazard scan once per party instead of per bot (their `botmgr.cpp:195`
    shape) [INFERENCE: I did not measure our per-bot scan cost].

### 4.7 Cooldowns and kiting

* **Cooldowns** are inline per class, gated by projected health (§4.4), `Rand()` and situation. For
  example Mage `CheckIceBlock:800` and `CheckColdSnap:826`.
* **Kiting** is limited to escapes. Mage Blink when rooted/stunned or with a melee within 5-7 yd
  (`bot_mage_ai.cpp:CheckBlink:675-735`), plus a generic "ranged don't run from a player constantly"
  guard (`bot_ai.cpp:5588`).
* Ours has the caster retreat (`bots:BotAI.cpp:UpdateSpacing:566`, item 323) and the DSL cooldown gates.
  Nothing to port.

## 5. Group and dungeon behaviour

* **Bots are real group members.** The patch adds `GroupBotReference` (`botdatamgr.cpp:1931` iterates
  `GetFirstBotMember`) and party stat packets (`botmgr.cpp:BuildBotPartyMemberStatsPacket:1340`), and it
  touches `Group.cpp`, `LFGMgr.cpp` and the BG queue (213-file patch index).
* **LFG fill.** `NpcBot.DungeonBots.Enable` generates bots to fill a non-full LFG group by missing
  role (`botdatamgr.cpp:GenerateDungeonBots:1898-1930`).
* **No autonomous dungeon run.** In a dungeon the bots follow and assist the human. The README is frank:
  "expect them being stupid in there" (`README.md:51`). The only dungeon intelligence is hand-scripted
  encounter targeting and vehicles (§4.2, §2.1). A few boss scripts are patched for bots: ICC gunship
  and Sindragosa, Four Horsemen, Volkhan, Najentus, Hyjal.
* **Verdict.** **Not applicable.** We have an autonomous run controller (`bots:BotDungeonMgr.cpp`), the
  LFG fill (`bots:BotLfgMgr.cpp`) and a wedge watchdog. Theirs is the "human leads" model.

## 6. Engineering pieces

* **Update throttling.** `bot_ai.cpp:Wait:7570` skips AI cycles on a randomised timer:
  * free bots: 500 ms in combat or BG, otherwise `(_rand+100)*20` ms;
  * owned bots on a world map out of combat: `min(50*(botcount−1)+rand, 500)` ms;
  * otherwise `_rand`.
  All of these get `NpcBot.UpdateDelay.Base` on top (`:7576-7582`, conf `:342-349`). Slow work runs on
  staggered long timers: `_updateTimerLong/Ex1/Ex2` start at random 15-25/12-15/8-12 s
  (`bot_ai.cpp:168-170`). DB writes are debounced to 5 s (`GlobalUpdate:17638-17656`). Owned bots are
  ticked from the owner's `BotMgr::Update` (`botmgr.cpp:183-237`), not by the map.
  * Ours ticks the rotation every `Player::Update` (`bots:BotRotationMgr.h:238-240`). Sub-managers keep
  their own intervals. `BotPerf` measures (`bots:BotPerf.h`) but nothing adapts. **Idea only:** an
  out-of-combat decision cadence scaled by bot count, with per-bot phase jitter, and `BotPerf` would
  show whether it buys anything. It would also be a "reaction time" knob [INFERENCE: no evidence that
  our tick cost needs it].
* **Config.** 158 `NpcBot.*` keys (`patch:.../worldserver.conf.dist`). Most are balance multipliers per
  class and per level bracket, class toggles, costs, and wanderer/BG counts. Ours is 179 `Bot.*` keys
  in one documented file (`configs/bots.d/bots.conf`). Nothing to port.
* **Commands.** `.npcbot` has 95 handlers (`botcommands.cpp`): hire/list/delete, command
  stay/follow/walk, order, recall, send-to-point, vehicle eject, dump, the wp editor (§2.3), debug.
  The useful idea is **`sendto`**: point-and-click "go here" for one bot (`npcbotSendToCommandTable`,
  `:634-645`). Ours steers by goals and console. **Idea only.**
* **Persistence.**
  * `characters_npcbot` (owner, roles, spec, faction, per-slot item guids, disabled spells,
    miscvalues), plus `_group_member`, `_gear_set(_item)`, `_gear_storage`, `_logs`, `_settings`,
    `_stats` and `_transmog` (`patch:sql/base/characters_npcbots.sql:6-178`).
  * World: appearance, extras (race/class), disabled items, wander nodes and outfits
    (`patch:sql/base/world_npcbots.sql`).
  * Not applicable to us: a Player bot persists through the core's own character tables.
* **Logging.** `characters_npcbot_logs` (`NpcBot.LogToDB`) is a per-bot event log in the DB. Ours has
  the ledgers (`bot_problematic_quests`, `bot_group_wedge`). Nothing new.

## 7. Worth porting (ranked)

1. **Rolling damage-taken window → projected-health heal priority and emergency gates.**
   * Source: `botdpstracker.h:7-12`, `bot_priest_ai.cpp:HealTarget:594-602`.
   * Target: a 5 s ring per guid beside `BotCombatMetrics::OnDamage` (`bots:BotCombatMetrics.h:105`);
     a projection term in `ResolvePartyHealTarget` (`bots:BotRotationMgr.cpp:4070`); a DSL gate.
   * This is the largest healer gain for the least code [INFERENCE].
2. **Melee DPS behind the target, and tank faces all attackers.**
   * Source: `bot_ai.cpp:MoveBehind:5733`, `AdjustTankingPosition:5628`.
   * Target: `BotAI::UpdateCombatPosture` (`bots:BotAI.cpp:1796`), melee branch only.
3. **Raid-icon priority targeting.**
   * Source: `bot_ai.cpp:_getTargets:4079-4260`.
   * Target: a `Group` icon accessor plus a step in `BotAI::ResolvePartyAssistTarget`
     (`bots:BotAI.cpp:979`).
4. **NOPATH sub-goal retry for point walks.**
   * Source: `bot_ai.cpp:GetNextEvadeMovePoint:18793-18860`.
   * Target: `BotQuestMgr::MoveToArriving` (`bots:BotQuestMgr.cpp:5851`). When `PathGenerator` says
     NOPATH/SHORTCUT, walk to the farthest reachable point on the bearing, then re-plan. Do not adopt
     their teleport escalation for Players.
5. **Idea only.**
   * An in-game walk-graph editor with link beams, and per-edge `IGNORES_PATHING`/`FORCE_JUMP` flags,
     for the item 701 tables (`botcommands.cpp:500-518`, `botwanderful.h:21-45`).
   * A multi-candidate safe-spot pick for hazard escape (`bot_ai.cpp:CalculateAoeSafeSpots:5202`).
   * A party-shared hazard scan (`botmgr.cpp:195`).
   * A do-not-dispel list (`bot_ai.cpp:1790`).
   * A count-scaled idle AI cadence (`bot_ai.cpp:Wait:7570`).

Not worth porting: the wander graph as a planner (ours routes multi-modally), the class AIs and
faked talents (3.3.5 spells, creature-only), catch-up speed and creature teleport, the encounter and
vehicle special cases, and the BG wanderer system. None of these fit a 12.x Player-bot framework.
