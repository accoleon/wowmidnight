# Bot Questing Strategy

**Scope:** how the server-side player-bot framework (`src/server/game/Bots/`) runs the
`questing` goal from the **Zygor (`ZygorGuidesViewer`)** route data shipped inside the game client.
`BotGoal::Questing` is run by `BotQuestMgr`; `BotGuideMgr` selects a route per race/class/level from
`bot_guide_map`. `tools/guide-compiler/import-routes.sh [--compile]` recompiles and imports the routes.

Install location (in the extraction client): `client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/`.

---

## 1. What Zygor provides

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

Every directive and how the compiler treats it: [`docs/zygor-directives.md`](zygor-directives.md); the
compile/import pipeline: the `wow-bot-goals-questing` skill and `tools/guide-compiler/README.md`.

### 1.1 Coverage against *this* server's world DB

`compile_guides.py --coverage` reports how many of the guides' quest and NPC ids this world DB holds.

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
   Zygor is commercial; the compiler is in-repo and its output
   (`build/guide-routes/`) is local-only, `.gitignore`d. `local_sql_fixes/` may not embed
   raw guide text.

4. **Hybrid, not literal, execution.** The runtime walks the guide order as a
   *priority-ordered quest set*: if the next step cannot be done (unsupported script,
   missing phase, dead NPC), it falls back to an available objective in the same hub, or
   grinds nearby mobs, then resumes — the client guide assumes client features TC does not
   model (scenes, conversations, vehicles, some phasing).

5. **Questing is its own goal.** `BotGoal::Leveling` is "stay with the group leader";
   `BotGoal::Questing` is the route runner.

---

## 3. Architecture

```
        client AddOn (Zygor)          [licensed, local only]
                    |
                    v
   +-------------------------------+
   | tools/guide-compiler (Python) |  offline, run by hand (import-routes.sh --compile)
   |  - parse the guide format     |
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
   | BotQuestMgr (singleton)                                   |
   |  - route table (SQL-driven, bot_guide_step)               |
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

Compiles two guide sources to one record and one closed verb set (`accept`, `turnin`, `kill`, `collect`, `talk`,
`use`, `cast`, `click`, `fpath`, `home`, `buy`, `objective`, `ding`): **Zygor** (`--source zygor`, the default;
explicit NPC/quest/objective ids) and **RestedXP** (`--source rxp`, `all` for both). The RestedXP front end reads the
`RXPReloaded  Retail` guides the way the addon's own loader does (its `<<` tags, `#include` expansion, one function
per `.verb`) and lowers each step to the text the Zygor leveling parser reads, so the binding, conditions,
location and the SQL writer are shared; RestedXP names creatures and gives no entry, so the world pass takes each
`.mob` / `.target` row's `npc_id` from the quest's objective and the creature name. The rows' `source` column
tells the two apart; the runtime loads the `zygor` source. It:

* walks `ZygorGuidesViewer/Guides-Retail/Leveling` and the `RXPGuides.RegisterGuide` blocks of
  `RXPReloaded  Retail/Retail/Retail.lua`;
* parses each guide into a header (source, group, level band, faction, `next`) + ordered
  steps;
* emits per step: `source, guide, faction, level_min, level_max, order, action, quest_id,
  objective_index, npc_id, npc_name, item_id, coords`;
* cross-checks ids against the live `world` DB (`--coverage`) and emits an importable
  `routes.sql` (`--sql`) for `bot_guide_step`.

`./update-client.sh` does not run it: after a client update changes the guides, recompile and import by
hand with `tools/guide-compiler/import-routes.sh --compile` (it applies the guide schemas, runs the compiler
with `--kind routes --coverage --sql`, and loads `build/guide-routes/routes.sql` into the `characters` DB of
`DB_CONTAINER`, default `wowmidnight-db`; `routes.sql` starts with `TRUNCATE`, so a re-import is clean).
Options and outputs: `tools/guide-compiler/README.md`. The raw SQL (licensed guide text) is never committed.

### 3.2 Coordinate resolution

Coordinates resolve **server-side** from DB2 data the server already loads:

* `|goto <Zone>/<n> <x>,<y>`: resolve the zone name to an `AreaTable` id and call
  `DB2Manager::Zone2MapCoordinates(areaId, x, y)`; `/n` is a map/floor hint for multi-map
  zones.

The compiler resolves the frame to a world position and stores `map_id`/`area_id`/`loc_source`
(`tools/guide-compiler/README.md`); with no coordinate, derive one from the target NPC's spawn (`creature` /
`gameobject`) or `creature_queststarter` + `quest_poi_points`.

### 3.3 Route / step data model

`characters` tables (local, applied by the `local_sql_fixes` updater):

* `bot_guide_step`: one denormalized row per step (source, guide, faction, level band, action,
  quest/objective/NPC/item/gameobject, coordinate, `no_walk`, `in_vehicle`), schema in
  `local_sql_fixes/characters/2026_09_24_01_characters_bot_guide_step.sql` and its later
  `bot_guide_step_*` migrations, imported by `tools/guide-compiler/import-routes.sh`;
* `bot_guide_map`: the route per race/class/level band (`2026_09_24_02_characters_bot_guide_map.sql`);
* `character_bot_route`: the per-bot cursor, so a bot resumes after a restart; the quest log is
  persisted by the core.

### 3.4 Runtime state machine (`BotQuestMgr`)

A bot pursues one of a few states, re-evaluated every tick (the `BotAI` pattern):

```
IDLE -- goal==Questing --> SELECT_STEP
SELECT_STEP:  skip steps already satisfied (quest turned in / objective complete /
              level moved past the guide); abort guide when its level band is exceeded;
              pick the next executable step; else FALLBACK
MOVE:         the travel path (`BotTravelMgr`, `BotRouter`) to the step's world position;
              arrival on distance <= interact range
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

### 3.5a Bot object visibility (core fix)

`Player::CanNeverSee` returns `true` for every object until
`PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` is set, and the core sets it from the time-sync queue that
`CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE` fills - which a socket-less session never sends. Without the flag a bot
paths to a creature (`FindNearestCreature` does not check detection) but `IsValidAttackTarget` ->
`CanSeeOrDetect` is `false` and auto-attack never swings, so the framework sets the flag for
`IsBotSession()` at login.

### 3.6 Combat

Class rotations come from the rotation DSL (`contrib/bots/rotations/` compiled to
`characters.bot_rotation_strategies`, run by `BotRotationMgr`; the `wow-rotation-dsl` skill), not from the
client's Single Button Assistant. Looting is `BotLootMgr`.

### 3.7 Route selection

`BotGuideMgr::SelectRoute` picks the route for a bot with no usable persisted cursor (the
frontier lives in `character_bot_route`), from `characters.bot_guide_map` by `priority DESC`:

* race/class/faction must match the bot;
* the **content** must be open: the `ContentTuning` band of the guide's quests and kill
  targets (`ResolveStepContentLevels` / `sDB2Manager.GetContentTuningData`) must be ≤ the
  bot's level (Zygor's label is wide: `Stormsong Valley (10-70)` is content 30..60);
* it must **not** be one the triage ledger records as *killing* bots of this race/class
  (`bot_problematic_quests`, reason `step_kills_bot`, unfixed rows only - see
  `CHAR_SEL_BOT_LETHAL_GUIDES`); such a guide is taken only as a last resort (also in
  `GetNextRoute`).

A persisted cursor wins: a bot already in a guide walks on (the content floor can resend it
to selection).
