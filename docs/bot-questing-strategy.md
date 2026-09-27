# Bot Questing Strategy

**Status:** proposal / roadmap — M1 + M2 implemented 2026-09-24 (patches 0009/0010)
**Scope:** how the server-side player-bot framework (`src/server/game/Bots/`) should
implement a real `leveling`/`questing` goal using the **RestedXP (`RXPGuides`)** and
**Zygor (`ZygorGuidesViewer`)** route data that already ships inside the game client.

> **M1 is done.** `BotGoal::Questing` + the `BotQuestMgr` controller exist (patch 0009),
> with a hard-coded human-warrior Northshire route. Verified live: a level-1 warrior
> accepted "Beating Them Back!", killed 6 Blackrock Worgs, ran back to Marshal McBride,
> turned it in (dinging level 2), accepted "Lions for Lambs", killed 8 Blackrock Spies,
> turned that in too (level 3), with `restarts=0`.
>
> **Important core discovery:** socket-less bot sessions never receive the client
> `CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE`, so `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME`
> was never set and `Player::CanNeverSee` returned true for *everything* — a bot could
> not see or attack any world object. `WorldSession::HandlePlayerLogin` now sets the flag
> for `IsBotSession()`. Any future bot target/interaction work depends on this fix.
> See §3.5a below.
>
> **M2 is done (2026-09-24, patch 0010).** `BotGuideMgr` loads the compiled
> **Zygor** guide data and selects a route per race/class/level band from
> `characters.bot_guide_map`; `BotQuestMgr` executes accept/kill/turnin/talk/
> objective steps, skips the guide's conditional variants the bot cannot take
> and times out unsupported steps. Verified live: Botwarrior ran the Zygor
> `Human Starter` route through six rewarded quests (level 3 -> 4), including an
> interaction objective, before being stopped (it needs M3/M4 to survive
> higher-level mobs and to loot/item-objective its way to level 10).
> `tools/guide-compiler/import-routes.sh [--compile]` recompiles + imports the
> routes. RestedXP is no longer used. See §3.1, §3.3 and §7.

This document is the design companion to the working prototype in
[`tools/guide-compiler/`](../tools/guide-compiler/). It is intentionally a *strategy*:
it records what the addons provide, what the server already has, the recommended
architecture, and a milestone plan.

---

## 1. What the two addons actually provide

Both addons are **client-side, step-by-step leveling route players**. They do not
contain engine logic; they contain an ordered list of `(go here) → (accept this quest) →
(kill/collect this) → (turn in)` steps, hand-optimized for speed. That is exactly the
"what to do next" layer our bots lack.

Install locations (in the extraction client):

```
client/_retail_/Interface/AddOns/RXPGuides/Guides/Retail/...      (77 MB)
client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/ (145 MB)
```

### 1.1 RestedXP (RXPGuides)

RXP guides are plain-text blocks passed to `RXPGuides.RegisterGuide([[...]])`. A header
carries `#group`, `#subgroup` (which encodes the level band, e.g. `(1-90)`), `#name`,
`#displayname`, `#next`, `#requires`, `#optional`. Steps are separated by a line that is
exactly `step`. Inside a step, a line starting with `.` is a structured command and a
line starting with `>>` is display text.

The core command vocabulary (counts across all RestedXP retail leveling + Remix Legion +
Midnight guide files in this client):

| Command | Count | Server meaning |
|---|---:|---|
| `.goto <uiMapId>,<x>,<y>[,<o>]` | 50 901 | move a bot to a point |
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

Also important: `.complete` is frequently preceded by `#completewith <label>`,
`#requires <label>`, `#loop` and coordinate loops — i.e. RXP encodes a small control-flow
graph (do objectives while already at a hub, skip if a prerequisite is done).

### 1.2 Zygor

Zygor guides are Lua calls:
`ZygorGuidesViewer:RegisterGuide("<Path\\Name>", { description=..., condition_suggested=function() ... end, next=... }, [[ ...steps... ]])`.
The guide **path name encodes zone + level band** (e.g.
`Leveling Guides\Classic (1-70)\Eastern Kingdoms\Elwynn Forest (1-70)`), and
`condition_suggested` gives the level/faction/prerequisite predicate.

Steps are separated by `step`. Every interesting line contains an **explicit numeric id**
after `##` or a coordinate after `|goto`, which makes Zygor *easier* to parse than RXP for
NPCs:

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

There are also `condition`, `next`, `stickystart`/`stickyend`, `|usable`, `|gossip`,
`|complete`, etc. — control flow and cosmetics.

### 1.3 Coverage against *this* server's world DB

This is the key feasibility result. Extracting every quest/NPC id the guides mention and
comparing against the live TrinityCore/TDB databases:

| Source | Distinct quest ids | Present in `world.quest_template` | Distinct NPC ids | Present in `creature_template` |
|---|---:|---:|---:|---:|
| Zygor leveling | 17 951 | **17 950 (100.0 %)** | 10 203 kill NPCs | **10 200 (100.0 %)** |
| RestedXP retail | 6 995 | 6 859 (98.1 %) | — | — |
| **Union** | **18 791** | **18 654 (99.3 %)** | — | — |

Aggregate from the prototype compiler over *all* leveling files of both addons
(1 728 guides / 303 771 steps): 19 274 distinct quests, **97.8 %** present in
`world.quest_template`, **78.3 %** with `quest_objectives` rows, **44.1 %** with a
`creature_queststarter`, **60.2 %** with a `creature_questender`, **100 %** of the
20 629 NPC ids present in `creature_template`.

The ~2 % gap is recent Midnight-era quest ids not yet in TDB; the missing
starter/ender rows are mostly **auto-accept / scripted / scenario** quests (Exile's
Reach, campaign intros) which do not use a classic quest giver at all.

> **Conclusion:** the guide routes are directly usable against this server. The data
> problem is largely solved; the remaining work is runtime quest execution (movement,
> interaction, combat).

---

## 2. Design decisions

1. **Guides give the route; the server DB gives the mechanics.**
   Do not try to execute every guide tag literally. Compile only the structured,
   server-meaningful fields (quest, action, NPC, objective, coordinate, level band,
   prereq order) and let the runtime use `quest_template` / `quest_objectives` /
   `creature_queststarter` as the source of truth for what an objective actually is.

2. **Prefer the normal core paths over shortcuts.**
   Accept/turn-in should go through the quest-giver handlers (synthetic packets, like the
   existing party-invite code) so phasing, conditions, reward selection, scripts and
   objective updates behave exactly as for a human. Direct `AddQuest`/`RewardQuest`
   remains the fallback for auto-accept quests.

3. **Compiled route data is derived from licensed content and must stay out of version
   control.** Zygor is commercial, RestedXP is paid/freemium. The compiler lives in the
   repo; its output (`build/guide-routes/`) is local-only and `.gitignore`d. Nothing in
   `local_sql_fixes/` may embed the raw guide text.

4. **Hybrid, not literal, execution.** The runtime walks the guide order but treats it as
   a *priority-ordered quest set*: if the next guide step cannot be done (unsupported
   script, missing phase, dead NPC), it falls back to any available objective in the same
   hub, or grinds nearby mobs, then resumes the route. This is essential because the
   client guide assumes client features TC does not model (scenes, conversations,
   vehicles, some phasing).

5. **One new goal, not a repurposed one.** Keep `BotGoal::Leveling` = "stay with the
   group leader" as shipped; add `BotGoal::Questing` for the route runner. (`Raiding`,
   `Dungeoning`, `PvPing` reuse the same movement/combat primitives later.)

---

## 3. Architecture

```
        client AddOns (Zygor, RestedXP)          [licensed, local only]
                    │
                    ▼
   ┌───────────────────────────────┐
   │ tools/guide-compiler (Python) │  offline, run by hand / update-client.sh
   │  - parse both formats         │
   │  - normalise steps            │
   │  - resolve faction/level band │
   └───────────────┬───────────────┘
                   │ routes.jsonl / routes.sql / coverage.txt
                   ▼
   ┌───────────────────────────────┐
   │ bot_guide / bot_guide_step    │  characters DB (local, not redistributed)
   └───────────────┬───────────────┘
                   ▼
   ┌───────────────────────────────────────────────────────────┐
   │ BotQuestMgr (singleton, new in patch series)              │
   │  - route table (M1 hard-coded; SQL-driven from M2)        │
   │  - per-bot State (route id, step cursor, attack target)   │
   │  - UpdateBot(): SELECT → MOVE → INTERACT → FIGHT → LOOT   │
   │                 → TURNIN → next step / fallback           │
   │  ticked from BotAI::UpdateAI() inside Player::Update()    │
   └───────────────┬───────────────────────────────────────────┘
                   ▼
   TrinityCore core: MotionMaster, Player quest methods,
   DB2Manager coordinate mapping, ObjectAccessor, spell/combat
```

### 3.1 Offline compiler (`tools/guide-compiler/compile_guides.py`)

Already prototyped. The engine parses only **Zygor** guides: they carry explicit NPC/quest/
objective ids, whereas RestedXP is a speed-runner route set with much weaker
id coverage and is no longer used by the bots. It:

* walks `ZygorGuidesViewer/Guides-Retail/Leveling`;
* parses each guide into a header (source, group, level band, faction, `next`) plus
  ordered steps;
* emits one JSON record per step with: `source, guide, faction, level_min, level_max,
  order, action, quest_id, objective_index, npc_id, npc_name, item_id, coords`;
* can cross-check the extracted ids against the live `world` DB (`--coverage`) and emit an
  importable `routes.sql` for a `bot_guide_step` table (`--sql`).

Run it after every `./update-client.sh` (guides update with the client), then import:

```bash
tools/guide-compiler/import-routes.sh --compile
```

`import-routes.sh` is a thin wrapper: it applies the committed
`bot_guide_step` schema, runs the compiler with `--coverage --sql`, and pipes
`build/guide-routes/routes.sql` into the live `characters` DB. `routes.sql`
starts with `TRUNCATE TABLE bot_guide_step;`, so importing is idempotent. The
raw SQL is never committed (it embeds licensed guide text).

### 3.2 Coordinate resolution

The two addons use different coordinate frames; both are resolvable **server-side** from
DB2 data the server already loads:

* **RXP** `.goto <uiMapId>,<x>,<y>` uses `UiMap` ids and 0–100 percentages.
  TrinityCore has `sUiMapAssignmentStore` (`UiMapAssignmentEntry`: `UiMapID`, `UiMin`,
  `UiMax`, `Region[2]`, `MapID`, `AreaID`). World position is a linear map from the
  `UiMin..UiMax` box onto `Region[0]..Region[1]`; `Region[].Z` supplies the height.
  `DB2Manager::GetUiMapPosition(...)` is the inverse and can be used to sanity-check.
* **Zygor** `|goto <Zone>/<n> <x>,<y>` uses zone percentages. Resolve the zone name to an
  `AreaTable` id and call `DB2Manager::Zone2MapCoordinates(areaId, x, y)`, which fills in
  world x/y. The `/n` suffix is a map/floor hint to disambiguate multi-map zones.

Store the **native** frame in the DB and resolve at runtime (or resolve once at import);
runtime resolution stays correct across client/DB2 updates. When a guide step has no
coordinate, derive one from the target NPC's spawn data (`creature` / `gameobject`) or
from `creature_queststarter` + `quest_poi_points`.

### 3.3 Route / step data model

Minimal `characters` tables (local, applied by the existing `local_sql_fixes` updater):

> **Implemented as `bot_guide_step` (2026-09-24).** The committed schema is
> `local_sql_fixes/characters/2026_09_24_01_characters_bot_guide_step.sql`; the
> compiler currently emits one denormalized row per step (source, guide, faction,
> level band, action, quest/objective/NPC, coordinate). It is imported by
> `tools/guide-compiler/import-routes.sh`. Per-bot progress
> (`character_bot_quest_progress`) is still to come. The richer `bot_guide`
> header table below remains the target once route selection lands.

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
step_order, updated_at)` so a bot resumes its route after a restart; the quest log itself
is already persisted by the core.

### 3.4 Runtime state machine (`BotQuestMgr`)

A bot pursues one of a few states, re-evaluated every tick (the `BotAI` pattern):

```
IDLE ── goal==Questing ─▶ SELECT_STEP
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
              (UpdateQuestObjectiveProgress(QUEST_OBJECTIVE_GAMEOBJECT,…))
TURNIN:       travel to the ender, choose reward, RewardQuest via handler
ADVANCE:      step_order += 1; persist; back to SELECT_STEP
FALLBACK:     no step executable → turn in every complete quest, take any available quest
              at the current hub, else grind nearby quest mobs, else idle
```

Key rules:

* **Skip-if-done** is what makes literal guide order safe: before doing an `accept`, check
  `GetQuestStatus(quest) == NONE`; before a `kill`/`complete`, check
  `GetQuestObjectiveData(quest, objective)`; before a `turnin`, check `CanRewardQuest`.
* **Group-aware:** when grouped with a human leader, follow them (the existing
  `BotAI` behaviour) and let them drive; when solo, run the route.
* **Interruptible:** combat or a teleport inserted by the group leader pre-empts a step
  without losing the cursor.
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

A socket-less `WorldSession` never sends `CMSG_MOVE_INIT_ACTIVE_MOVER_COMPLETE`, so the
client time-sync queue stays empty. `WorldSession::HandlePlayerLogin` used that queue to
set `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME`, and `Player::CanNeverSee` returns
`true` for every object while the flag is unset:

```cpp
return !HasPlayerLocalFlag(PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME)
    || WorldObject::CanNeverSee(obj, ignorePhaseShift);
```

Result: a bot could path to a creature (`FindNearestCreature` does not check detection)
but `IsValidAttackTarget` → `CanSeeOrDetect` returned `false`, so auto-attack never swung.
The fix sets the flag for `IsBotSession()` at login. **Every future bot target/interaction
feature depends on this.**

### 3.6 Combat

Combat is the largest new subsystem. Milestone 1 can be deliberately crude
(auto-attack + one filler + one spender, self-heal below 30 %, eat/drink when OOM) because
leveling mobs die to auto-attack. A class rotation table can later be ported in the style
of `mod-playerbots`' `*Strategy` files. The bot must also handle: elite avoidance,
corpse recovery, fleeing mobs, and joining the leader's fight.

### 3.7 Route selection

`BotGuideMgr::SelectRoute` picks the route for a bot that has no usable persisted cursor
(the frontier itself lives in `character_bot_route`), from `characters.bot_guide_map` in
its `priority DESC` order. Three rules apply to a candidate:

* its race/class/faction must match the bot;
* its **content** must be open to the bot: the client's `ContentTuning` band of the
  guide's quests and kill targets (`ResolveStepContentLevels`, i.e.
  `sDB2Manager.GetContentTuningData`) must start at or below the bot's level, because
  Zygor's own label is per guide and wide (`Stormsong Valley (10-70)` is content 30..60);
* it must **not** be a guide the triage ledger already records as *killing* bots of this
  bot's race/class (`bot_problematic_quests`, reason `step_kills_bot`, unfixed rows only -
  see `CHAR_SEL_BOT_LETHAL_GUIDES`); such a guide is taken only when nothing else fits. The
  bands alone cannot separate zones the bots die in from zones they do not: every
  `step_kills_bot` quest in the live ledger is content 10..30 (`ContentTuning` 13/18/24),
  and for a Chromie Time bot those tunings redirect to a 10..81 band, so the *recorded
  deaths* are the only per-zone level signal. `GetNextRoute`'s chain hand-off applies the
  same rule to the successor.

A persisted cursor wins over all of it: a bot already in a guide walks on (the content
floor and the guide's next steps' content can still send it back to selection), so the
death record never yanks a bot mid-route.

---

## 4. Milestones

| # | Milestone | Deliverable | Acceptance |
|---|---|---|---|
| **M0** | Guide compiler | `tools/guide-compiler/` + `bot_guide_step` schema + importer | ✅ **Done 2026-09-24:** `--coverage` reports 97.8 % of the 19 274 distinct quests present in `world.quest_template` and 100 % of the 20 629 NPC ids in `creature_template`; `import-routes.sh` loads 303 771 step rows / 1 728 guides into `characters.bot_guide_step` (idempotent) |
| **M1** | One hand-authored starter route | `BotGoal::Questing`, `BotQuestMgr`; a hard-coded Northshire route | ✅ **Done 2026-09-24 (patch 0009):** level-1 human warrior accepted 28766, killed 6 Blackrock Worgs, turned in (level 2), killed 8 Blackrock Spies for 28774, turned in (level 3); no crash, `restarts=0` |
| **M2** | Compiler-driven racial-start route | `BotGuideMgr` selects a route from `bot_guide_map` by race/class/level; `BotQuestMgr` executes accept/kill/turnin/objective | ✅ **Done 2026-09-24 (patch 0010):** Zygor-only data imported (841 guides / 147 862 steps); Botwarrior ran `Human Starter` through 28766/28774/28789/28797/28813/28823 (level 3→4), interaction objective and watchdog skip included. Level 10 needs M3 (item/loot) + M4 (combat) |
| **M3** | Generic objective engine | classify `quest_objectives` (monster/item/go/item-use/talk); fallback + grinding | Bot progresses 1–30 following a guide, with documented % of steps auto-completed |
| **M4** | Travel & class combat | zone transitions/portals, taxi/`.hs`, vendor/repair/train, class rotations | Bot survives and levels unattended for a play session |
| **M5** | Group/multibox questing | route coordinator: one leader, bots assist/accept shared quests | Human + 2 bots clear a starter zone as a party |
| **M6** | Endgame + other goals | `Raiding`/`Dungeoning`/`PvPing` reuse movement/combat/objectives | at least scripted dungeon runs |

Recommended immediate focus: **M0 (harden the compiler) → M1 (prove the loop with a tiny
route) → M2 (feed real routes)**, then **looting → ground-effect avoidance → class
abilities** (see §7). Everything else is incremental.

---

## 5. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Client-scripted quests (scenes, conversations, vehicles, phasing) TC cannot finish | bot gets stuck on a step | skip-if-done + step timeout + fallback; maintain a per-quest "unsupported" denylist (same idea as `local_sql_fixes` scene fix) |
| Guide data licensing | cannot redistribute | compiler output stays local / `.gitignore`d; never embed in patches or SQL shipped in the repo |
| Coordinate/frame drift after a client patch | bots walk to wrong places | store native frame + resolve at runtime from DB2; recompile after `update-client.sh`; verify against `creature`/`quest_poi` |
| TDB missing ~2 % (recent Midnight) quests / givers | steps impossible | coverage report marks them; runtime skips; local SQL fixes can fill gaps |
| Combat/pathing load | server CPU with many bots | cap `Bot.Questing.MaxActive`; reuse mmaps; tick bots at lower frequency; headless group only |
| Bot gets stuck (geometry, evade loop, dead NPC) | stalled progression | per-step watchdog: N seconds without progress → re-path, then abandon step and advance cursor; log to `Server.log` |
| Synthetic packets diverge from real client expectations | subtle core bugs | drive the real handlers; add a debug switch to log every synthesized packet; unit-test on the worldserver console |

---

## 6. Alternatives considered

* **No guides — fully dynamic "quartermaster" AI**: pick up every available quest at the
  nearest hub, complete objectives, turn in, repeat. Simple and robust, no licensing
  issue, but unoptimized (lots of backtracking) and hard to keep on a level curve. *Use as
  the M3 fallback layer, not the primary driver.*
* **Pure grinding (no quests)**: kill mobs in level-appropriate zones. Trivial to
  implement, poor XP in modern expansions, and ignores the guide data the user asked us to
  use. *Keep only as a stuck-recovery fallback.*
* **Teleport/hack execution**: move the bot directly to coordinates and call objective
  funcs. Faster to prototype but not "playing the game", breaks scripts/phasing, and makes
  later combat/instance work harder. *Avoid except for debugging.*

---

## 7. Immediate next steps (concrete)

1. ✅ **Compiler tool** (`tools/guide-compiler/`) with the `--coverage` report and a
   short README that documents the licensing rule and the recompile-after-client-update
   workflow. *(done)*
2. ✅ **`BotGoal::Questing`** + `Bot.Questing.Enabled` + `.bots goal ... questing` and the
   `BotQuestMgr` M1 state machine with the hard-coded Northshire route; verified live
   (patch 0009, level 1→3, `restarts=0`). *(done)*
3. ✅ **Bot object visibility fix** — bot sessions now set
   `PLAYER_LOCAL_FLAG_OVERRIDE_TRANSPORT_SERVER_TIME` at login. *(done, patch 0009)*
4. ✅ **M2: `bot_guide*` schema + importer + runtime** (2026-09-24). Schema:
   `local_sql_fixes/characters/2026_09_24_01_characters_bot_guide_step.sql` and
   `...02..._bot_guide_map.sql` (committed, applied by the updater); data imported
   locally by `tools/guide-compiler/import-routes.sh --compile` (Zygor-only:
   841 guides / 147 862 steps). Runtime: patch 0010 (`BotGuideMgr` + rewritten
   `BotQuestMgr`), verified live as above.
5. ✅ **M2 runtime** (patch 0010) — done and verified; see §4.
6. **Looting for item objectives (highest priority).** After a kill, open the corpse
   loot window and auto-store quest items (`Player::SendLoot` + `Loot::AutoStore`, or a
   direct `QUEST_OBJECTIVE_ITEM` credit). The Zygor route needs this: e.g. *Blackrock
   Invasion* requires 8× `Blackrock Orc Weapon` and currently stalls forever because the
   bot never loots.
7. **Ground-effect avoidance.** Detect harmful dynamic objects / area auras (the burning
   ground in *Extinguishing Hope* / the Blackrock camp) and move out of / around them.
   The bot currently stands in fire and dies repeatedly.
8. **M3: generic objective engine** — classify `quest_objectives` (monster/item/go/
   item-use/talk) and add the skip-if-done + grinding fallback so the full guide route
   runs end-to-end.
9. **M4: class combat + travel** — the bot is auto-attack-only today, which is why it
   cannot solo the level-5+ Blackrock Invaders. See the SBA note below for a data-driven
   way to choose abilities.

### Single Button Assistant (SBA) — investigation (2026-09-24)

TrinityCore `master` (`6155a12`) has **no server-side Single Button Assistant logic**.
`AssistedCombat` appears only in the auto-generated `DB2Metadata.h` (and the map
Extractor's file list):

* no `sAssistedCombatStore`, no `AssistedCombatEntry`/`LoadInfo` in
  `DB2Stores`/`DB2LoadInfo`;
* no opcode, packet or handler (`CMSG/SMSG_…ASSISTED…`);
* no spell / unit / GCD hook and no `worldserver.conf` option.

The feature is **client-side**: the client reads the three `AssistedCombat*` DB2 files
and throttles its own cast suggestions (the "25 % slower action speed" is a client
behaviour). There is therefore **nothing server-side to remove**.

Because bots have no client, we must execute the rotation ourselves. The DB2 data is
already extracted (`data/dbc/enUS/AssistedCombat.db2` 754 B,
`AssistedCombatRule.db2` 48 KB, `AssistedCombatStep.db2` 11 KB) and describes the
per-spec rotations.

**M4 implemented (2026-09-25, patch 0013):** the SBA **spell priority lists** are
compiled locally by [`tools/rotation-compiler/`](../tools/rotation-compiler/) into
`characters.bot_rotation` (same local-data pattern as the Zygor guide tables), and a
server-side `BotRotationMgr` replays them with TrinityCore's own spell APIs. The
client's condition/rule engine is **not** ported; instead a small hand-authored
`bot_rotation_condition` layer expresses the gates (target, resource, target count,
aura/HP thresholds) using core APIs. Warrior **Fury** is the first spec; the class
default in `bot_rotation_spec` maps a warrior to Fury, and `.bots rotation <bot>
<spec>` overrides it per bot. Because bots bypass the client entirely, no SBA
throttle applies. See `AGENTS.md` (*Class ability rotations*) for the verified
result.
