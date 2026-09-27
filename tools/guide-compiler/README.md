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
  step's `##` is a *spell* id and is deliberately not mapped (roadmap item 8).

Step record fields:

```
source, guide, guide_group, guide_subgroup, display_name, next,
level_min, level_max, faction, file,
order, action, quest_id, objective_index, npc_id, npc_name, item_id, coords
```

**`click <gameobject>##<id>` lines are dropped (known limitation, 2026-09-27).** The
parser maps `talk|speak|clicknpc` to the `talk` action and everything else to
`objective` (`compile_guides.py:301`), then discards an `objective` record that carries
no quest, target or map (`compile_guides.py:364`, the "Drop pure-prose objective steps"
rule) - and a Zygor gameobject click names its object on its *own* line, with the quest
and the coordinate on the objective lines that follow it. So `click Kurzen Cage##4154` (quest 26736, roadmap
item 99) disappears from the route entirely, and the object is never in `npc_id`,
`item_id` or any other column. Measured over the 26 `ZygorLeveling*` guides: **3 702**
`click <gameobject>##<id>` lines are dropped, naming 1 364 quests, **703** of which have
a `QUEST_OBJECTIVE_MONSTER` objective and **660** of which have one whose creature entry
has no spawn anywhere and no `KillCredit1`/`KillCredit2` - i.e. exactly the quests whose
credit *is* the object click. 333 of the 2 073 distinct object ids those lines name no
longer exist in `gameobject_template`, so the id is not a reliable key either.

The runtime works around it without a route change: a spawn-less MONSTER objective whose
*objective step* names a point is credited by using the scripted gameobject standing on
that point (`BotQuestMgr::CreditGameObjectDeliveredObjective`), which is what the dropped
click line intended. A future compiler change would carry the object directly (`click` as
an action plus a gameobject id column), which needs a `bot_guide_step` column, a
`BotGuideAction`, and a full route re-import.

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
