# Bot Questing Strategy

**Status:** proposal / roadmap — M1 + M2 implemented 2026-09-24 (patches 0009/0010)
**Scope:** how the server-side player-bot framework (`src/server/game/Bots/`) should
implement a real `leveling`/`questing` goal from the **RestedXP (`RXPGuides`)** and
**Zygor (`ZygorGuidesViewer`)** route data already shipped inside the game client.

> **M1 + M2 done (2026-09-24, patches 0009/0010).** Patch 0009 adds `BotGoal::Questing`, the
> `BotQuestMgr` controller (human-warrior Northshire route) and the core bot-visibility fix
> (§3.5a) later features depend on; patch 0010 adds `BotGuideMgr` (route per race/class/level
> from `bot_guide_map`) + the route-executing `BotQuestMgr`. RestedXP is no longer used;
> `tools/guide-compiler/import-routes.sh [--compile]` recompiles + imports; verified runs in
> roadmap items 13/16 (`roadmap show 13`) and `docs/history/framework-log.md`.

Install locations (in the extraction client):

```
client/_retail_/Interface/AddOns/RXPGuides/Guides/Retail/...      (77 MB)
client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/ (145 MB)
```

---

## 1. What the two addons actually provide

### 1.1 RestedXP (RXPGuides)

`RXPGuides.RegisterGuide([[...]])` plain-text blocks: header `#group`, `#subgroup` (the level
band, e.g. `(1-90)`), `#name`, `#displayname`, `#next`, `#requires`, `#optional`; a line that
is exactly `step` separates steps, `.`-lines are commands, `>>`-lines display text. Counts
across all RestedXP retail leveling + Remix Legion + Midnight guide files:

| Command | Count | Server meaning |
|---|---:|---|
| `.goto <uiMapId>,<x>,<y>[,<o>]` | 50 901 | move bot to point |
| `.complete <questId>,<objIdx>` | 20 406 | objective progress check |
| `.target <name>` | 16 822 | target/interact NPC |
| `.turnin <questId>` | 11 160 | turn in quest |
| `.accept <questId>` | 10 501 | accept quest |
| `.mob <name>` | 10 456 | creature to kill |
| `.use` | 3 658 | item use |
| `.isOnQuest`, `.isQuestComplete` … | 3 105 / … | condition guards (skip if done) |
| `.skipgossipid`, `.gossipoption` | 2 388 / 152 | gossip choice to accept/turn in |
| `.zone <uiMapId>` | 940 | enter/teleport to a map |
| `.cast`, `.collect`, `.train`, `.buy`, `.vendor`, `.hs` … | … | interactions, travel, items |

### 1.2 Zygor

`ZygorGuidesViewer:RegisterGuide("<Path\\Name>", { description=…, condition_suggested=function() … end, next=… }, [[ …steps… ]])`
Lua blocks; the path name encodes zone + level band (e.g.
`Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest (1-70)`), and
`condition_suggested` is the level/faction/prerequisite predicate. Steps are separated by
`step`; every line carries an **explicit numeric id** after `##` or a coordinate after
`|goto`:

```
accept Murloc Mania##55122 |goto Exile's Reach/0 61.88,82.89
kill Murloc Watershaper##150229, Murloc Spearhunter##150228
Recover #6# First Aid Kits |q 55122/1 |goto Exile's Reach/0 59.96,79.38
turnin Murloc Mania##55122 |goto Exile's Reach/0 61.88,82.89
```

| Directive | Example | Meaning |
|---|---|---|
| `accept <Name>##<npcId>` | `accept Murloc Mania##55122` | accept (id = quest) |
| `turnin <Name>##<npcId>` | `turnin ...##55122` | turn in (id = quest) |
| `kill <Name>##<npcId>` | `kill ...##150229` | kill list (id = creature) |
| `collect …##<itemId> \|q <quest>/<n>` | `collect 4 Tender Boar Ribs##60496 \|q 384/1` | loot objective |
| `talk <Name>##<npcId>` | `talk Lyssabel Dawnpetal##233063` | interact |
| `\|goto <Zone>/<map> <x>,<y>` | `\|goto Elwynn Forest/0 53.9,50.6` | move (zone % coords) |
| `\|q <quest>/<n>` | `\|q 384/1` | objective counter |

Also `condition`, `next`, `stickystart`/`stickyend`, `|usable`, `|gossip`, `|complete`,
etc. — control flow and cosmetics.

### 1.3 Coverage against *this* server's world DB

| Source | Distinct quest ids | Present in `world.quest_template` | Distinct NPC ids | Present in `creature_template` |
|---|---:|---:|---:|---:|
| Zygor leveling | 17 951 | **17 950 (100.0 %)** | 10 203 kill NPCs | **10 200 (100.0 %)** |
| RestedXP retail | 6 995 | 6 859 (98.1 %) | — | — |
| **Union** | **18 791** | **18 654 (99.3 %)** | — | — |

Aggregate from the prototype compiler over *all* leveling files of both addons (1 728
guides / 303 771 steps): 19 274 distinct quests, **97.8 %** in `world.quest_template`,
**78.3 %** with `quest_objectives` rows, **44.1 %** with a `creature_queststarter`, **60.2 %**
with a `creature_questender`, **100 %** of the 20 629 NPC ids in `creature_template`.

> **Conclusion:** the routes are directly usable; what remains is runtime quest execution
> (movement, interaction, combat).

---

## 2. Design decisions

1. **Guides give the route; the server DB gives the mechanics.** Compile only the structured
   fields (quest, action, NPC, objective, coordinate, level band, prereq order);
   `quest_template` / `quest_objectives` / `creature_queststarter` say what an objective is.

2. **Prefer the normal core paths over shortcuts.** Accept/turn-in go through the
   quest-giver handlers (synthetic packets, like the party-invite code), so phasing,
   conditions, rewards, scripts and objective updates behave as for a human; direct
   `AddQuest`/`RewardQuest` is the auto-accept fallback.

3. **Compiled route data derives from licensed content and stays out of version control.**
   Zygor is commercial, RestedXP paid/freemium; the compiler is in-repo and its output
   (`build/guide-routes/`) is local-only, `.gitignore`d. `local_sql_fixes/` may not embed
   raw guide text.

4. **Hybrid, not literal, execution.** The runtime walks the guide order as a
   *priority-ordered quest set*: if the next step cannot be done (unsupported script,
   missing phase, dead NPC), it falls back to an available objective in the same hub, or
   grinds nearby mobs, then resumes — the client guide assumes client features TC does not
   model (scenes, conversations, vehicles, some phasing).

5. **One new goal, not a repurposed one.** Keep `BotGoal::Leveling` = "stay with the group
   leader"; add `BotGoal::Questing` for the route runner. (`Raiding`, `Dungeoning`, `PvPing`
   reuse the same primitives later.)

---

## 3. Architecture

```
        client AddOns (Zygor, RestedXP)          [licensed, local only]
                    |
                    v
   +-------------------------------+
   | tools/guide-compiler (Python) |  offline, run by hand / update-client.sh
   |  - parse both formats         |
   |  - normalise steps            |
   |  - resolve faction/level band |
   +---------------+---------------+
                   | routes.jsonl / routes.sql / coverage.txt
                   v
   +-------------------------------+
   | bot_guide / bot_guide_step    |  characters DB (local, not redistributed)
   +---------------+---------------+
                   v
   +-----------------------------------------------------------+
   | BotQuestMgr (singleton, new in patch series)              |
   |  - route table (M1 hard-coded; SQL-driven from M2)        |
   |  - per-bot State (route id, step cursor, attack target)   |
   |  - UpdateBot(): SELECT -> MOVE -> INTERACT -> FIGHT ->    |
   |                 LOOT -> TURNIN -> next step / fallback    |
   |  ticked from BotAI::UpdateAI() inside Player::Update()    |
   +---------------+-------------------------------------------+
                   v
   TrinityCore core: MotionMaster, Player quest methods,
   DB2Manager coordinate mapping, ObjectAccessor, spell/combat
```

### 3.1 Offline compiler (`tools/guide-compiler/compile_guides.py`)

Parses only **Zygor** guides (explicit NPC/quest/objective ids); RestedXP is no longer used.
It:

* walks `ZygorGuidesViewer/Guides-Retail/Leveling`;
* parses each guide into a header (source, group, level band, faction, `next`) + ordered
  steps;
* emits per step: `source, guide, faction, level_min, level_max, order, action, quest_id,
  objective_index, npc_id, npc_name, item_id, coords`;
* cross-checks ids against the live `world` DB (`--coverage`) and emits an importable
  `routes.sql` (`--sql`) for `bot_guide_step`.

Run it after every `./update-client.sh` (guides update with the client), then import:

```bash
tools/guide-compiler/import-routes.sh --compile
```

`import-routes.sh` applies the committed `bot_guide_step` schema, runs the compiler with
`--coverage --sql`, and pipes `build/guide-routes/routes.sql` into the live `characters` DB
(it starts with `TRUNCATE TABLE bot_guide_step;`, so importing is idempotent). The raw SQL
(licensed guide text) is never committed.

### 3.2 Coordinate resolution

Both frames resolve **server-side** from DB2 data the server already loads:

* **RXP** `.goto <uiMapId>,<x>,<y>`: `UiMap` ids + 0–100 percentages.
  `sUiMapAssignmentStore` (`UiMapAssignmentEntry`: `UiMapID`, `UiMin`, `UiMax`, `Region[2]`,
  `MapID`, `AreaID`) maps the `UiMin..UiMax` box linearly onto `Region[0]..Region[1]`
  (`Region[].Z` = height); `DB2Manager::GetUiMapPosition(...)` is the inverse (sanity-check).
* **Zygor** `|goto <Zone>/<n> <x>,<y>`: resolve the zone name to an `AreaTable` id and call
  `DB2Manager::Zone2MapCoordinates(areaId, x, y)`; `/n` is a map/floor hint for multi-map
  zones.

Store the **native** frame and resolve at runtime so it stays correct across client/DB2
updates; with no coordinate, derive one from the target NPC's spawn (`creature` /
`gameobject`) or `creature_queststarter` + `quest_poi_points`.

### 3.3 Route / step data model

Minimal `characters` tables (local, applied by the existing `local_sql_fixes` updater):

> **Implemented as `bot_guide_step` (2026-09-24)**, schema
> `local_sql_fixes/characters/2026_09_24_01_characters_bot_guide_step.sql`; one denormalized
> row per step (source, guide, faction, level band, action, quest/objective/NPC, coordinate),
> imported by `tools/guide-compiler/import-routes.sh`. Per-bot progress
> (`character_bot_quest_progress`) and the richer `bot_guide` header table below are still to
> come.

```sql
CREATE TABLE bot_guide (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  source        ENUM('rxp','zygor') NOT NULL,
  guide_key     VARCHAR(255) NOT NULL,   -- guide name/path (unique within source)
  guide_group   VARCHAR(128) NOT NULL,
  faction       ENUM('Alliance','Horde','Both') NOT NULL DEFAULT 'Both',
  level_min     SMALLINT UNSIGNED NULL,
  level_max     SMALLINT UNSIGNED NULL,
  next_guide    VARCHAR(255) NULL,
  step_count    INT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (id), UNIQUE KEY (source, guide_key)
);

CREATE TABLE bot_guide_step (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  guide_id        INT UNSIGNED NOT NULL,
  step_order      INT UNSIGNED NOT NULL,
  action          VARCHAR(32) NOT NULL,
  quest_id        INT UNSIGNED NULL,
  objective_index INT NULL,
  npc_id          INT UNSIGNED NULL,
  npc_name        VARCHAR(255) NULL,
  coord_frame     ENUM('uimap','zone','world') NULL,
  coord_map       VARCHAR(64) NULL,
  x               FLOAT NULL,
  y               FLOAT NULL,
  z               FLOAT NULL,
  conditions      JSON NULL,             -- parsed #requires/#completewith/level guards
  PRIMARY KEY (id), KEY (guide_id, step_order), KEY (quest_id), KEY (npc_id)
);
```

Per-bot progress lives in `characters.character_bot_quest_progress (guid, guide_id,
step_order, updated_at)` so a bot resumes after a restart; the quest log is already
persisted by the core.

### 3.4 Runtime state machine (`BotQuestMgr`)

A bot pursues one of a few states, re-evaluated every tick (the `BotAI` pattern):

```
IDLE -- goal==Questing --> SELECT_STEP
SELECT_STEP:  skip steps already satisfied (quest turned in / objective complete /
              level moved past the guide); abort guide when its level band is exceeded;
              pick the next executable step; else FALLBACK
MOVE:         MotionMaster::MovePoint(world pos) with pathfinding (mmaps are present);
              arrival on distance <= interact range or MovePoint event
INTERACT:     locate the NPC/GO (guide npc_id, else creature_queststarter/ender for the
              quest, else nearest matching objective object), run the quest handler
FIGHT:        target the objective creature/MOB_NAME, Attack() + basic rotation,
              LOS/evade handling; re-target until objective credit increments
LOOT / USE:   loot the corpse, use item/spell (DoCastSpellIfCan), use the gameobject
              (UpdateQuestObjectiveProgress(QUEST_OBJECTIVE_GAMEOBJECT,...))
TURNIN:       travel to the ender, choose reward, RewardQuest via handler
ADVANCE:      step_order += 1; persist; back to SELECT_STEP
FALLBACK:     no step executable -> turn in every complete quest, take any available quest
              at the current hub, else grind nearby quest mobs, else idle
```

Key rules:

* **Skip-if-done** makes literal guide order safe: before an `accept`, `GetQuestStatus(quest)
  == NONE`; a `kill`/`complete`, `GetQuestObjectiveData(quest, objective)`; a `turnin`,
  `CanRewardQuest`.
* **Group-aware:** grouped with a human leader, follow them (`BotAI` behaviour) and let them
  drive; solo, run the route.
* **Interruptible:** combat or a leader-inserted teleport pre-empts a step, cursor intact.
* **Rate limited:** one step action per N ms; DB/NPC lookups cached per bot.

### 3.5 Core integration points

| Need | Existing API |
|---|---|
| accept / turn in / choose reward | `WorldSession::HandleQuestgiverAcceptQuestOpcode`, `HandleQuestgiverCompleteQuest`, `HandleQuestgiverChooseRewardOpcode` (synthetic packets, same trick as `CMSG_PARTY_INVITE_RESPONSE`) |
| auto-accept / scripted | `Player::AddQuestAndCheckCompletion`, `Player::AddQuest` |
| quest state | `Player::GetQuestStatus`, `Player::CanTakeQuest`, `Player::CanRewardQuest`, `Player::GetQuestObjectiveData` |
| objective credit | `Player::KilledMonsterCredit`, `Player::AreaExploredOrEventHappens`, `Player::TalkedToCreature`, `UpdateQuestObjectiveProgress` |
| quest definitions | `sObjectMgr->GetQuestTemplate`, `Quest::GetObjectives`, `quest_template_addon` |
| quest givers | `creature_queststarter` / `creature_questender` / `gameobject_quest*` tables |
| NPC/spawn lookup | `ObjectAccessor::GetCreature`, `sObjectMgr->GetCreatureData`, `Map::GetCreatureBySpawnId` |
| movement | `MotionMaster::MovePoint(id, pos, generatePath=true)`, `MoveChase`, `MoveFollow` |
| combat | `Player::Attack`, `Unit::GetVictim`, `PlayerAI`/`UnitAI` tick |
| coordinates | `sUiMapAssignmentStore`, `DB2Manager::Zone2MapCoordinates` |

### 3.5a Bot object visibility (core fix, patch 0009)

A socket-less `WorldSession` never sends `CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE`, so its
time-sync queue stays empty; `WorldSession::HandlePlayerLogin` used that queue to set
`PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME`, and `Player::CanNeverSee` returns `true`
for every object until it is set:

```cpp
return !HasPlayerLocalFlag(PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME)
    || WorldObject::CanNeverSee(obj, ignorePhaseShift);
```

A bot could path to a creature (`FindNearestCreature` does not check detection) but
`IsValidAttackTarget` -> `CanSeeOrDetect` was `false`, so auto-attack never swung; the fix
sets the flag for `IsBotSession()` at login.

### 3.6 Combat

Combat is the largest new subsystem. M1 is deliberately crude (auto-attack + one filler +
one spender, self-heal below 30 %, eat/drink when OOM) because leveling mobs die to
auto-attack; a class rotation table can later be ported in the style of `mod-playerbots`'
`*Strategy` files. Handle elite avoidance, corpse recovery, fleeing mobs, and joining the
leader's fight.

### 3.7 Route selection

`BotGuideMgr::SelectRoute` picks the route for a bot with no usable persisted cursor (the
frontier lives in `character_bot_route`), from `characters.bot_guide_map` by `priority DESC`:

* race/class/faction must match the bot;
* the **content** must be open: the `ContentTuning` band of the guide's quests and kill
  targets (`ResolveStepContentLevels` / `sDB2Manager.GetContentTuningData`) must be ≤ the
  bot's level (Zygor's label is wide: `Stormsong Valley (10-70)` is content 30..60);
* it must **not** be one the triage ledger records as *killing* bots of this race/class
  (`bot_problematic_quests`, reason `step_kills_bot`, unfixed rows only - see
  `CHAR_SEL_BOT_LETHAL_GUIDES`); such a guide is taken only as a last resort. Every
  live `step_kills_bot` quest is content 10..30 (`ContentTuning` 13/18/24) and Chromie Time
  redirects those to 10..81, so *recorded deaths* are the only per-zone signal; `GetNextRoute`
  likewise.

A persisted cursor wins: a bot already in a guide walks on (the content floor can resend it
to selection).

---

## 4. Milestones

| # | Milestone | Deliverable | Acceptance |
|---|---|---|---|
| **M0** | Guide compiler | `tools/guide-compiler/` + `bot_guide_step` schema + importer | ✅ 2026-09-24: `--coverage` = 97.8 % of 19 274 quests / 100 % of 20 629 NPC ids; `import-routes.sh` loads 303 771 step rows / 1 728 guides (idempotent) |
| **M1** | One hand-authored starter route | `BotGoal::Questing`, `BotQuestMgr`; Northshire route | ✅ patch 0009 (2026-09-24): level-1 warrior ran 28766 + 28774 to level 3; `restarts=0` |
| **M2** | Compiler-driven racial-start route | `BotGuideMgr` selects a route from `bot_guide_map` by race/class/level; `BotQuestMgr` executes accept/kill/turnin/objective | ✅ patch 0010 (2026-09-24): Zygor-only 645 guides / 152 325 steps; `Human Starter` through 28766/28774/28789/28797/28813/28823 (level 3→4). Level 10 needs M3 + M4 |
| **M3** | Generic objective engine | `quest_objectives` classification (monster/item/go/item-use/talk); fallback + grinding | 1–30 following a guide, documented % of steps auto-completed |
| **M4** | Travel & class combat | zone transitions/portals, taxi/`.hs`, vendor/repair/train, class rotations | levels unattended for a play session |
| **M5** | Group/multibox questing | coordinator: one leader, bots assist/accept shared quests | human + 2 bots clear a starter zone as a party |
| **M6** | Endgame + other goals | `Raiding`/`Dungeoning`/`PvPing` reuse movement/combat/objectives | at least scripted dungeon runs |

---

## 5. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Client-scripted quests (scenes, conversations, vehicles, phasing) | bot stuck | skip-if-done + timeout + fallback; per-quest "unsupported" denylist (`local_sql_fixes` scene fix) |
| Guide data licensing | cannot redistribute | output local / `.gitignore`d; never in patches or shipped SQL |
| Coordinate/frame drift after a client patch | bots walk to wrong places | native frame + runtime DB2 resolve; recompile after `update-client.sh`; check `creature`/`quest_poi` |
| TDB missing ~2 % Midnight quests / givers | steps impossible | coverage report marks them; runtime skips; local SQL fixes fill gaps |
| Combat/pathing load | server CPU with many bots | cap `Bot.Questing.MaxActive`; reuse mmaps; lower the tick rate; headless group only |
| Bot gets stuck (geometry, evade loop, dead NPC) | stalled progression | per-step watchdog: N s without progress → re-path, abandon step, advance cursor; log `Server.log` |
| Synthetic packets diverge from client expectations | subtle core bugs | drive the real handlers; debug-log every synthesized packet; unit-test on the worldserver console |

---

## 6. Alternatives considered

* **No guides — dynamic "quartermaster" AI**: take every quest at the nearest hub, complete
  it, turn in, repeat. Robust and licensing-free, but unoptimized and hard to level-curve.
  *The M3 fallback.*
* **Pure grinding**: kill mobs in level-appropriate zones. Trivial, poor XP, ignores the
  guide data. *Stuck-recovery only.*
* **Teleport/hack**: move the bot to coordinates and call objective funcs. Fast, but breaks
  scripts/phasing and "playing the game". *Debugging only.*

---

## 7. Immediate next steps (concrete)

1-5. ✅ **Done** (patches 0009/0010): compiler (`tools/guide-compiler/`, `--coverage`),
`BotGoal::Questing` + `Bot.Questing.Enabled` + `.bots goal ... questing`, and M2's
`bot_guide*` schema/importer/runtime
(`local_sql_fixes/characters/2026_09_24_01_characters_bot_guide_step.sql`,
`...02..._bot_guide_map.sql`, `import-routes.sh --compile`); §4, roadmap items 13/16
(`roadmap show 13`).
6. **Looting for item objectives (highest priority).** Open the corpse, auto-store quest
   items (`Player::SendLoot` + `Loot::AutoStore`, or `QUEST_OBJECTIVE_ITEM` credit);
   *Blackrock Invasion* (8× `Blackrock Orc Weapon`) stalls.
7. **Ground-effect avoidance.** Detect harmful dynamic objects / area auras (burning ground
   in *Extinguishing Hope* / the Blackrock camp) and move out.
8. **M3: generic objective engine** — `quest_objectives` classification (monster/item/go/
   item-use/talk) + skip-if-done/grinding.
9. **M4: class combat + travel** — auto-attack-only today; cannot solo the level-5+
   Blackrock Invaders (see SBA).

### Single Button Assistant (SBA) — investigation (2026-09-24)

TrinityCore `master` (`edabc454d0`) has **no server-side SBA logic**: no
`sAssistedCombatStore`, no `AssistedCombatEntry`/`LoadInfo` in `DB2Stores`/`DB2LoadInfo`
(`AssistedCombat` appears only in the generated `DB2Metadata.h` and the map extractor's file
list), no opcode/packet (`CMSG/SMSG_…ASSISTED…`), no spell/unit/`GCD` hook, no
`worldserver.conf` option. It is a client feature: the client reads
`data/dbc/enUS/AssistedCombat.db2` (754 B), `AssistedCombatRule.db2` (48 KB) and
`AssistedCombatStep.db2` (11 KB) and throttles its own suggestions (the "25 % slower action
speed"), so nothing server-side needs removing and bots must run the rotation themselves
(evidence in `tools/rotation-compiler/README.md`).

**M4 implemented (2026-09-25, patch 0013):** `tools/rotation-compiler/` compiles the SBA
spell priority lists into `characters.bot_rotation`, replayed by a server-side
`BotRotationMgr`; a hand-authored `bot_rotation_condition` layer (not the client rule
engine) gates on target, resource, target count and aura/HP thresholds. Warrior **Fury**
ships first (`bot_rotation_spec` default; `.bots rotation <bot> <spec>` override). See
the `wow-bot-config` skill and `docs/history/framework-log.md` (*Class ability rotations*).
