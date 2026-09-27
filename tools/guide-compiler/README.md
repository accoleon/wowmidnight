# Guide compiler

Offline prototype that turns the **RestedXP (`RXPGuides`)** and **Zygor
(`ZygorGuidesViewer`)** leveling guides bundled with the game client into a
normalized quest route that the server-side bot engine can walk.

See [`../../docs/bot-questing-strategy.md`](../../docs/bot-questing-strategy.md)
for the full design.

## Licensing — read this first

Zygor Guides are commercial software and RestedXP is paid/freemium. The guide
data lives on your own client, for personal use on your own server. **Do not
commit the compiler's output** (`build/guide-routes/`) or any derived guide text
to the repository. Only this script — our own code — belongs in version control.
`build/` is `.gitignore`d for that reason.

## Usage

```bash
# from the repo root
tools/guide-compiler/compile_guides.py \
    --client client/_retail_ \
    --out build/guide-routes \
    --coverage --sql
```

Only **Zygor** guides are compiled by default (`--source zygor`). RestedXP
(`--source rxp` / `all`) is a speed-runner route set and is no longer used by
the bots; Zygor gives explicit NPC/quest/objective ids that the runtime needs.

| Option | Meaning |
|---|---|
| `--client DIR` | `_retail_` dir containing `Interface/AddOns` (default `client/_retail_`) |
| `--out DIR` | output dir (default `build/guide-routes`) |
| `--kind leveling\|all` | `leveling` parses only leveling routes (default); `all` parses every guide file |
| `--coverage` | cross-check extracted quest/NPC ids against the live `world` DB |
| `--db CMD` | mysql command prefix used by `--coverage` |
| `--sql` | also emit an importable `routes.sql` (`bot_guide_step`) |
| `--limit N` | stop after N guides (debug) |

Outputs:

* `routes.jsonl` — one normalized record per step.
* `summary.json` — guide/step counts by source and action.
* `coverage.txt` — (with `--coverage`) how much of the route exists in this DB.
* `routes.sql` — (with `--sql`) import for the `bot_guide_step` schema. It starts
  with `TRUNCATE TABLE bot_guide_step;` so it is safe to re-import. A `use` step's
  `##<id>` (Zygor: `use the Milly's Fire Extinguisher##58362`) is emitted as
  `item_id`, which the runtime prefers over scanning the bot's bags; a `cast`
  step's `##` is a *spell* id and is deliberately not mapped (roadmap item 8). A
  `click` step's `##<id>` (`click Kurzen Cage##4154`) is emitted as
  `gameobject_id` — see below.

Step record fields:

```
source, guide, guide_group, guide_subgroup, display_name, next,
level_min, level_max, faction, file,
order, action, quest_id, objective_index, npc_id, npc_name, item_id,
gameobject_id, coords
```

**`click <gameobject>##<id>` is carried as its own step (roadmap item 103).** The
parser maps `click` to the `click` action (with `talk|speak|clicknpc` staying the
creature form) and emits `gameobject_id`, the `bot_guide_step` column the runtime
reads (`BotGuideStep::GameObjectId` → `BotQuestMgr::DoClick`). Two things make the
step usable rather than a bare coordinate:

* **the block context.** A Zygor block is one objective: `click Kurzen Cage##4154` /
  `|tip Upstairs inside the building.` / `Rescue Berrin Burnquill |q 26736/1 |goto
  Northern Stranglethorn/0 56.5,20.3`. The click line carries neither the quest nor
  the point, so the step takes the block's first `|q <quest>/<n>` and its first
  `|goto` — without which the compiled click would be a target with nowhere to go.
* **resolving Zygor's own id.** It is not a reliable key: 333 of the 2 073 distinct ids
  the levelling guides name exist in no `gameobject_template` row (672 of the click
  *lines*), and `click Kurzen Cage##4154` means gameobject 204828 (4154 is a *creature*
  template in this data). So the id is used when the world has it, and when it does not
  the line's own *name* is used **if exactly one gameobject carries it** (a name several
  entries share, like `Legion Portal`, stays unresolved). A stale id with no unique
  name keeps the meaning the line had before — an `objective` step walking to its own
  point. Click lines with *no* `##<id>` at all (`click Soulwell`, 7 548 of them) are
  unchanged: they are Zygor's looser form, and turning them into steps is a wider
  change than this one — 1 935 of those 7 548 name a gameobject uniquely and would
  become click steps under a broader rule (measured by compiling with the no-id case
  allowed, then reverted).

Numbers, leveling set (31 `ZygorLeveling*` files, 841 guides), against the live
world DB:

| | before | after |
|---|---|---|
| steps emitted | 147 862 | 152 325 |
| `click` steps | — (no such action) | 4 547 — 4 449 by id, 98 by name |
| `objective` steps | 30 450 | 30 366 (84 click lines that used to compile as `objective`) |
| click lines naming a stale id | 672 kept as `objective`/dropped | 672 same |
| click lines with no id | 7 548 | 7 548 same |

The 4 547 steps carry 2 439 distinct gameobjects: **1 101 of them are spawned**
somewhere in `world.gameobject` (1101 → the runtime can reach them) and 1 338 are
template-only (the controller walks to the guide point, finds no instance and says
so instead of holding the step). 81 of the 2 439 have a `SmartGameObjectAI` or a
`ScriptId`; **647 quests** behind these steps have a MONSTER objective no creature
spawns, and 111 distinct spawned objects serve them — 18 scripted (credited by the
object's own `Use`, item 99's shape) and 93 not (credited by the controller's
by-entry fallback). 524 of those quests name only objects the world never spawns:
they stay uncreditable until the *world data* grows a spawn or a script.

Compile with `--db` set to a reachable `world` DB to get the id resolution and
these counts (`gameobject index: N entries` in the output); without it the ids are
carried as Zygor wrote them and the runtime's own `GetGameObjectTemplate` check is
the only one (a stale id is then skipped there, with a reason).

Run the compiler again after every client patch (`./update-client.sh`), because
the guides ship and update with the client.

## Importing into the server

The compiled route is loaded into the live `characters` database, where the
runtime `BotQuestMgr` (M2) will read it. The schema is committed
(`local_sql_fixes/characters/2026_09_24_01_characters_bot_guide_step.sql`, also
applied by the worldserver auto-updater); the **data is not**.

```bash
# recompile + apply schema + import (one shot)
tools/guide-compiler/import-routes.sh --compile

# import an existing build, or just report the row count
tools/guide-compiler/import-routes.sh
tools/guide-compiler/import-routes.sh --check
```

## Recompile workflow

```bash
./update-client.sh --check      # see if the client/guides moved
./update-client.sh              # reflink the new client
tools/guide-compiler/import-routes.sh --compile \
    # == compile_guides.py --coverage --sql + schema + import
```

## Status

* M0 (compiler + `bot_guide_step`/`bot_guide_map` schema + importer): **done.**
  Against the 12.1.0.69933 client, Zygor-only parsing emits 841 guides /
  147 862 steps, and the import loads all rows into
  `characters.bot_guide_step` in ~10 s (idempotent). Coverage: 100 % of the
  17 951 distinct quests exist in `world.quest_template`; 100 % of the 20 629
  NPC ids in `creature_template`.
* **M2 (runtime): done (patch 0010).** `BotGuideMgr` selects a route from
  `bot_guide_map` by race/class/level band, resolves the Zygor zone coordinates
  and drives `BotQuestMgr` through accept/kill/turnin/talk/objective steps,
  skipping the guide's conditional variants the bot cannot take and timing out
  unsupported steps. Verified live: Botwarrior ran the `Human Starter` route
  through six rewarded quests (level 3 -> 4), including an interaction
  objective, before being stopped.
* **Next:** M3 - the generic objective engine (item/loot and use/gameobject
  objectives) plus a grinding fallback; M4 - class combat and travel, which
  the current auto-attack-only bot needs to survive higher-level mobs.
