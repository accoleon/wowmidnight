# Item 49 — instance routing beyond the guide's own points (2026-10-04)

## The residue, established from the record

Item 49 was `partial`: its row's remaining clause was *"no instance routing beyond the guide's own
points"*. The two neighbours it had already ceded are delivered elsewhere — the ending
half/completion handshake is item 205's, the wipe cascade is item 218's — and no other roadmap row
owns routing: item 196 owns the compiled guide-point route the run already walks, item 249 only
*bounds* a guide target for containment, 206/226/218 are density/wipe, 246 is path-budget.

Both the header and the shipped conf said the gap verbatim:

> `BotDungeonMgr.h:73-75` and `configs/bots.d/bots.conf`: *"no instance route or waypoint data -
> 'deeper into the instance' is exactly 'the nearest pack that is still alive', so a run stops where
> its search radius stops."*

Three measured stall shapes (scout, all `BotDungeonMgr.cpp`):

* **F1** `PickNextPack` returns nullptr → `holds the run: no fightable creature within 60 yd`; reached
  when the map has no compiled guide, or `AdvanceGuide` sets `GuideOrder = UINT32_MAX` (2352-2362), or
  every remaining row is skipped. The party freezes where the last pull/step ended.
* **F2** `WalkToGuideStep` re-issues a straight `MovePoint` (2629) with no pathfinding; no progress for
  `GuideWalkTimeoutSeconds` (60 s) gives the step up.
* **F3** a target-only `kill`'s named creature beyond `PullRange` (60) is never approached
  (`PickGuideTarget` 2540), and there is no point to walk to.

## The decision round (batched digest; answers verbatim)

| # | header | answer |
|---|---|---|
| 1 | 49 · routing substrate | **Hybrid: authored skeleton + spawn-anchor fill** |
| 2 | 49 · coverage | **Every instance map** |
| 3 | 49 · role of the route | **Fallback only, when the guide is exhausted** |
| 4 | 49 · destination objective | **Boss/encounter-directed, trash on the way** |
| 5 | 49 · first slice + acceptance | **F1 end-of-guide freeze first** |
| 6 | 49 · route data home | **New characters table bot_instance_route** |

The running ledger is `local://item49-decisions.md`; the answers are folded into `roadmap/items.jsonl`
key 49.

## What shipped

* **`characters.bot_instance_route`** — schema-only DDL, committed
  (`local_sql_fixes/characters/2026_10_04_01_characters_bot_instance_route.sql`): the *authored
  skeleton*, one ordered waypoint list per instance map (`instance_map`, `ordinal`, `world_x`,
  `world_y`, `arrive_radius`, `label`, `source`; z is sampled at runtime, as it is for guide points).
* **The compiler** (`tools/guide-compiler/compile_guides.py`) builds those rows from the guide's own
  positioned steps, each named boss's spawn on the map (`world.creature`) and the map's entrance
  (`world_safe_locs`), into its git-ignored `routes.sql`. Measured: **3812 rows over 198 instance
  maps** (source: 3032 compiled / 634 boss / 146 entrance; 0 duplicate PKs), map 34 (Stockade) 19
  waypoints, map 43 (Wailing Caverns) 29. `import-routes.sh` applies the DDL explicitly (its schema
  glob does not match the name) and imports the rows with the rest.
* **The runtime fallback** (branch `slice/route-f1 @ d2be99d4fe`, integrated as `bots @ 153c6c82b3`):
  `BotGuideMgr` loads the table all-maps; `BotDungeonMgr::AdvanceRoute` runs only where a run would
  otherwise hold — the compiled guide has no actionable order left AND `PickNextPack` found nothing in
  `PullRange` — walking the next unconsumed table row, else the map-wide nearest live attackable spawn
  (an unfinished `InstanceScript` encounter's boss first), with the same `MovePoint` / `Map::GetHeight`
  / progress-watchdog mechanics `WalkToGuideStep` uses and a `Bot.Dungeon.Route.Enabled` gate
  (default 1; 0 is the pre-item-49 control).
* **`stack.sh`** now carries six guide tables (`bot_instance_route` in `GUIDE_TABLES`, the boot guard
  and the slice import dump), so a slice clones the route layer like the rest of the compiled guides.

## Measured, live

* **Slice `route-f1` (F1, spawn-anchor fill; map 34 with the guide deleted; one binary, key flipped):**
  arm 0 (`Route.Enabled = 0`) — `holds the run: no fightable creature within 10 yd ...` count 2, route
  lines 0, `pulling '...'` 0, 2 kills (the frozen party). Arm 1 (`= 1`) — route lines naming live spawn
  anchors, **0 holds**, 17 pulls / 48 kills in the window, 4 deaths; flipping the key back resumed a
  frozen party immediately (route line + `pull 18`).
* **Slice `route-a2` (the authored half; rows loaded, guide deleted):** the boot line `Instance route
  layer loaded: 3812 waypoint(s) over 198 instance map(s) (bot_instance_route)`, and the run consumed
  the *table* rows in strictly increasing ordinal order with table labels/sources — `(entrance)` at
  ordinal 0, then `Randolph Moloch` / `Lord Overheat` / `Hogger` `(compiled)`, **zero `(spawn)`
  lines**, 0 holds, 0 give-ups; `instance run: 24 pull(s), 2 death(s) ... 75 creature(s) killed` with
  the run's own book declaring the map a full clear (3 of 3 bosses DONE).

## Two defects caught

1. **The destack `samePath` bug** (found live in `route-f1`): keying the re-issued point move on the
   motion *type* alone let the de-stack sweep's own point motions starve the route walk
   (`gives up the instance route anchor ... after 99 s: the party cannot get any closer` with 0 pulls).
   Fixed by keying on the anchor's own identity, exactly as `WalkToGuideStep` keys on the step's order.
2. **The comment-only conf key** (caught by `route-a2`): the first landing added the
   `Bot.Dungeon.Route.Enabled` comment block to `configs/bots.d/bots.conf` without the active
   `Bot.Dungeon.Route.Enabled = 1` line, so the key the code reads every tick was undeclared (8400
   `Missing name` lines in one boot). Fixed, and the promotion gate reports `conf 0 missing key(s)`.

Also aligned on review: `AdvanceRoute` now reports `PartyHoldDecision::Left` through an out-parameter
so `UpdatePuller` returns `true` (skipping `LogPartyCohesion`) exactly as the guided path does.

## Delivery

`bots @ 153c6c82b3`; bundle re-exported and committed (`c492603`); the promotion gate green. The live
stack's guide import and promotion were run on the user's explicit call (2026-10-04).
