# dungeon-recon

Turns the Mythic Dungeon Tools addon's enemy data into reviewed world spawn drafts. Read-only: it reads the
addon's Lua files, a spawn dump or `tools/observe/observe T db` (SELECT), and `data/mmaps`; it writes only
the two draft files under `--out`.

```sh
tools/dungeon-recon/dungeon-recon list
tools/dungeon-recon/dungeon-recon enemies   DenOfNalorakk --map 2825 --spawns-tsv spawns.tsv
tools/dungeon-recon/dungeon-recon calibrate DenOfNalorakk --map 2825 --target live [--anchor 246404:5016,-4846,-23.4 ...]
tools/dungeon-recon/dungeon-recon place     DenOfNalorakk --map 2825 --target live --missing
tools/dungeon-recon/dungeon-recon validate  KingsRest --map 1762 --target live
tools/dungeon-recon/dungeon-recon drafts    DenOfNalorakk --map 2825 --target live --out build/dungeon-recon/DenOfNalorakk
```

`<dungeon>` is the file stem (`DenOfNalorakk`), the englishName or the addon index; case, spaces and
punctuation are ignored. `--map` is the world map id (the addon's `mapID` is a UiMap id, not this).

| option | meaning |
|---|---|
| `--addon-dir DIR` | the addon (default the client's `Interface/AddOns/MythicDungeonTools`); `Midnight/<Dungeon>.lua` are read |
| `--spawns-tsv FILE` | world spawns, a header line then `guid id map position_x position_y position_z name` (tab-separated); rows of other maps are ignored |
| `--target T` | instead of a file: `SELECT` the map's `creature` rows through `tools/observe/observe T db --database world` |
| `--anchor ID:X,Y[,Z]` | a known world point of a creature id (repeatable); it is matched before any spawn, up to 3 x the wing gate away |
| `--max-error YD` | a region whose leave-one-out median exceeds this places nothing (default 5) |
| `--mmaps DIR` | `place`/`drafts`: the mmap directory for z (default `data/mmaps`) |
| `--missing` | `place`/`drafts`: only the ids with no world spawn |
| `--out DIR` | `drafts`: output directory (default `build/dungeon-recon/<dungeon>`) |

## The addon data

Per dungeon file the tool runs a small Lua reader (tokenizer + statement parser + evaluator for the subset
these files use: locals, `MDT.<field>[dungeonIndex] = {...}` assignments, method calls, table
constructors, `L["key"]` lookups as the key, `..`). It keeps `mapInfo` (englishName), `dungeonSubLevels`,
`mapPOIs` and `dungeonEnemies`: per enemy `name`, `id` (creature entry), `isBoss` and `clones`
(`x`, `y`, `g` = pack group, `sublevel`). `x` is about 0..840 and `y` about 0..-555, texture units of the
addon's own image of each sublevel; the addon has no world conversion.

## Calibration: wings, then regions

The images are drawn, not projected. Measured on the dungeons whose spawns are complete, one affine per
dungeon leaves 10-25 yd: a wing is moved, rotated or squeezed against its neighbour on the image (Den of
Nalorakk draws Nalorakk's ramp as a short column far to the right of where the world puts it), and packs
are drawn spread out so their portraits do not overlap. So the fit has three layers.

1. **Wings (sequential RANSAC).** Candidate correspondences are same-id (clone, world point) pairs of ids
   with at most 8 free clones and points (rare ids and bosses carry the signal) plus every `--anchor`.
   Two pairs define a similarity (with and without a mirror); it scores the clones that then sit within
   12 yd of a same-id point. The 12 best distinct hypotheses are grown: match every free clone under the
   transform (one point per clone, globally nearest first), keep the largest set connected by texture
   steps of at most 60 units, refit (a similarity under 6 anchors, an affine from 6), and repeat with the
   clones within 60 units of the set until it is stable. The largest grown wing with at least 5 clones is
   kept, its clones and points are removed, and the search repeats (at most 12 wings). A grown wing is
   refused when its anchors are nearly a line (spread under 6 texture units across their main axis), its
   affine is skewed (axis scales differ more than 3x), most of its clones lie within 30 units of an
   earlier wing (a second transform over an already explained floor is a coincidence of leftovers), or its
   scale (yd per texture unit) is more than 1.6x off the first wing's (one image is drawn at about one
   scale).
2. **Membership.** A matched clone is in its wing. Another clone takes the wing most of its pack's (`g`)
   matched clones are in, else the wing of the nearest matched clone within 30 texture units, else it has
   no region (`no_region`). Each wing then matches its other member clones once more against the world
   points no wing took.
3. **Regions (k-d tree per wing).** Before the affine, a clone's texture point is pulled toward its pack's
   centroid, `t' = c_g + s (t - c_g)`, with the wing's `s` from 1.0 down to 0.3 chosen by the lowest
   leave-one-out median (the `shrink` column). The wing's affine is then split at the axis-aligned cut
   (texture x or y, at the anchors' 30-70 % quantiles, at least 6 anchors per side) that lowers the pooled
   leave-one-out median the most, while it gains at least 15 %, recursively. Each leaf is a region R1..Rn.

A region places nothing when it has fewer than 4 anchors, its anchors are a line or its affine is skewed,
or its leave-one-out median exceeds `--max-error`. Leave-one-out uses the hat matrix of the affine fit
(`r_i / (1 - h_ii)`), the exact refit-without-that-anchor residual.

## z

`place` and `drafts` take z from the navmesh through `dev-tools/nav-links`' reader (`navlinks.mesh.MapMesh`,
the repo's one Detour reader): the polygon layer under the placed x,y whose height is nearest the median z
of the region's three anchors nearest that point. No layer at that x,y is `no_mesh`.

## Output

- `calibrate`: per region the wing, shrink, anchors, member clones, leave-one-out median/max (yd), texture
  box and whether it places.
- `place`: per clone its world x,y,z, region, the region's error and a status (`ok`, `over_error`,
  `no_mesh`, `no_region`), then a per-id summary.
- `validate`: for each addon id with world spawns, that id is removed from every anchor source, the
  dungeon is recalibrated, its clones are placed and paired one-to-one (nearest first, 50 yd at most) with
  its real spawns. Per id and for the dungeon: the median/p90 over clones placed in a region within
  `--max-error`, and over every paired clone whatever its region. This is the measure of the method; the
  leave-one-out column is not (a small wing's leave-one-out can be low while the hidden-id error is not).
- `drafts`: `creature.sql` (`SET @CGUID := 0;` on purpose, one row per `ok` clone, a comment naming the
  addon enemy/clone index, pack and region error, and the existing spawn guid when the clone was an
  anchor) and `skipped.sql` (every other clone, commented out, with its reason). zoneId/areaId 0,
  orientation 0 and spawnDifficulties `1,2,8,23,205` are placeholders for review.

## Measured (`validate`, addon 6.3.34, default options)

| dungeon (map) | ids | placed within 5 yd regions: n, median, p90 | every paired clone: n, median, p90 | one affine for the whole image (same measure; not a tool mode) |
|---|---|---|---|---|
| Pit of Saron (658) | 0 | - | - (the addon's ids are the remake's 252xxx; the map's spawns are the old 36xxx) | - |
| Seat of the Triumvirate (1753) | 12 | 0 | 3, 7.0, 9.7 | 25, 25.3, 42.2 |
| Kings' Rest (1762) | 25 | 9, 19.8, 35.6 | 13, 17.8, 42.0 | 55, 24.5, 41.8 |
| Algeth'ar Academy (2526) | 14 | 1, 23.7, 23.7 | 26, 18.9, 28.9 | 32, 25.5, 44.5 |
| Maisara Caverns (2874) | 14 | 2, 14.2, 15.6 | 171, 11.5, 26.5 | 193, 12.6, 31.0 |
| Den of Nalorakk (2825) | 17 | 7, 9.3, 16.4 | 56, 10.2, 20.5 | 67, 10.5, 20.3 |

No design reaches 5 yd on these dungeons. Even a clone within 10 texture units of an anchor misses its
real spawn by about 9 yd (median): the drawn position itself is that far off, and some dungeons' world
spawns are an older layout than the addon's. A region's leave-one-out median is not predictive of the
hidden-id error (the 0-4 yd regions measured worst); `validate` is the number to quote, and a draft is a
starting point for an in-game check, not a placement.

## Tests

`python3 tools/tests/dungeon-recon.py`: the Lua reader, the loaders, the fit and leave-one-out, wing
finding and placement on a synthetic two-wing dungeon, validate and the drafts; standard library + numpy,
no addon, DB or mmaps.
