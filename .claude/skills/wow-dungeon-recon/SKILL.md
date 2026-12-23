---
name: wow-dungeon-recon
description: Dungeon spawn reconstruction when there is no sniff - creature positions from Wowhead's map coordinates (converted exactly through UiMapAssignment), packs and counts from the Mythic Dungeon Tools addon, z from the navmesh, reviewed before a slice adopts the SQL draft. Read before placing missing creature spawns in a dungeon.
---

# dungeon-recon: map coordinates + addon packs in, spawn drafts out

`tools/dungeon-recon/dungeon-recon` (uv script; `--help` per command). Two sources, each for what it does well:
- Wowhead NPC pages (`g_mapperData`): per AreaTable zone and floor, the creature's sighting points as map
  percentages to 0.1. Loaded once per creature (the `wow-spawn-recon` skill, Loading pages), rate-limited, cached
  outside git; `--offline` reads only the cache. Objects and many NPCs have none.
- Mythic Dungeon Tools (`client/_retail_/Interface/AddOns/MythicDungeonTools/<expansion>/<Dungeon>.lua`, GPL-2):
  every enemy's creature id, clone count and pack (g). Its x/y are custom-texture units with 7-19 yd error and are
  never used as positions.

It answers which creatures stand where, in which pack - not paths, patrols, phases, orientation or dialogue
(the `wow-video-recon` skill). Abilities and their timing are the `wow-spawn-recon` skill; this one places spawns.
A retail Mythic+ run with a log and a video (pack kills, enemy forces, pull times) is the `wow-mplus-ref` skill.

## Conversion

A floor's points convert through the UiMap's UiMapAssignment Region bounds: `world_x = R2X - y%/100*(R2X-R1X)`,
`world_y = R2Y - x%/100*(R2Y-R1Y)`. Which UiMap a Wowhead floor is comes from the fit against the dungeon's spawned
creatures (`floors`). A wanderer has more sightings than spawns: points are clustered to the addon's clone count,
and each cluster's centre is the spawn.

## Pipeline

```bash
T=tools/dungeon-recon/dungeon-recon
$T list                                   # addon dungeons
$T enemies <dungeon> --map N              # ids, clones, packs, spawned or not
$T fetch <dungeon>                        # Wowhead points per id, cached
$T floors <dungeon> --map N               # floor -> UiMap, error per floor
$T place <dungeon> --map N [--missing]    # world x,y,z per spawn
$T validate <dungeon> --map N             # spawned ids re-placed vs sniff
$T drafts <dungeon> --map N --out build/dungeon-recon/<name>
```

World spawns are read through `tools/observe/observe <target> db` (read-only); z is the navmesh layer
(`data/mmaps`) nearest the floor's spawned z.

## Reading the output

Every placed spawn carries its source points, cluster spread in yards, floor/UiMap and z source (mesh layer or
`no_mesh`). `validate` on the dungeon's own spawned ids is the measure; a floor whose validate median exceeds
`--max-error` (default 3 yd) places nothing.

## Drafts and slice adoption

`drafts` writes `creature.sql` (`@CGUID` placeholders, zero on purpose; a comment per row with its Wowhead points,
pack and spread) and `skipped.sql` (no points, over `--max-error`, no z). A slice adopts it in its own tree: the
path from `wow-sql-migration subject <dungeon>_spawns`, the guid range filled, orientation/wander/formations set
from video or guide, each pack checked in game. The reviewed result is recorded in `docs/reference/<dungeon>-spawns.md` (sources, addon
version, fetch date of the cache, the validate table).

## Limits

Only creatures Wowhead has points for; no objects; no orientation, patrol paths, phases or encounter conditions; a
pack becomes a formation only when the slice writes one; Wowhead's terms may restrict automated fetching - keep the
rate limit and the cache.
