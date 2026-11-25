# dungeon-recon

Creature spawn drafts for a dungeon with no sniff. Positions come from Wowhead's NPC map points, converted
exactly through UiMapAssignment. The Mythic Dungeon Tools addon gives the creature ids, clone counts and packs;
its x/y are never used as positions. z comes from the navmesh. The tool reads the addon, Wowhead (paced,
cached page loads: a plain fetch, else headless Firefox), the world spawns (a dump or `tools/observe/observe T
db`, SELECT only), the client DB2 and `data/mmaps`. It writes only the page cache, the Firefox profile and the
two draft files.

```sh
T=tools/dungeon-recon/dungeon-recon
$T list
$T enemies  DenOfNalorakk --map 2825 --target live
$T fetch    DenOfNalorakk [--map 2825 --target live]   # also the map's spawned ids (floor fitting)
$T fetch    DenOfNalorakk --id 241805 --refresh         # one id again
$T floors   DenOfNalorakk --map 2825 --target live
$T validate DenOfNalorakk --map 2825 --target live
$T place    DenOfNalorakk --map 2825 --target live --missing
$T drafts   DenOfNalorakk --map 2825 --target live --missing --out build/dungeon-recon/DenOfNalorakk
```

`<dungeon>` is the file stem (`DenOfNalorakk`), the englishName or the addon index; case, spaces and
punctuation are ignored. `--map` is the world map id.

| option | meaning |
|---|---|
| `--addon-dir DIR` | the addon (default the client's `Interface/AddOns/MythicDungeonTools`); `Midnight/<Dungeon>.lua` are read |
| `--spawns-tsv FILE` / `--target T` | world spawns: a TSV with a header `guid id map position_x position_y position_z name`, or a `SELECT` through `tools/observe/observe T db --database world` |
| `--cache DIR` | the Wowhead page cache, `npc/<id>.html.gz` (default `$RUNTIME_ROOT/cache/wowhead`, shared with `tools/spawn-scout`; outside git) |
| `--offline` | read only the cache; an uncached id is reported, never fetched |
| `--refresh` | `fetch`: fetch again ids already cached |
| `--id ID` | `fetch`: only this creature id (repeatable) |
| `--headed` | `fetch`, `floors`, `validate`, `place`, `drafts`: a visible Firefox, to pass a bot challenge by hand (see Wowhead points) |
| `--browser` | the same commands, debug: skip the plain fetch and load every page in Firefox |
| `--max-error YD` | a floor whose validate median exceeds this places nothing, and a cluster whose spread exceeds it is skipped (default 3) |
| `--dbc DIR` | DB2 directory for UiMapAssignment (default `data/dbc/enUS`) |
| `--mmaps DIR` | `place`/`drafts`: the mmap directory for z (default `data/mmaps`) |
| `--missing` | `place`/`drafts`: only the addon ids with no world spawn |
| `--out DIR` | `drafts`: output directory (default `build/dungeon-recon/<dungeon>`) |

## Wowhead points

`fetch` loads `https://www.wowhead.com/npc=<id>` and stores the page gzipped (the fetched HTML, or Firefox's
DOM); a 404 is cached as empty. `--offline` reads only the cache.
Pages load through the shared loader `tools/lib/pageload.py`. A plain HTTP fetch comes first
(`User-Agent: Mozilla/5.0`, nothing else sent, redirects followed). A page the fetch cannot read - a refusal or a
bot challenge, such as Cloudflare on Icy Veins - loads in headless Firefox (`/usr/bin/firefox` over its built-in
WebDriver BiDi, on a free local port; `websockets` from the script header) with its own profile under
`$RUNTIME_ROOT/cache/firefox-profile`, never the user's; one run uses it at a time. A challenge page's own script
(Wowhead's AWS WAF check) gets 20 s to clear itself. `--headed` shows the same Firefox, for a challenge the
headless browser cannot pass: the user passes it by hand and the profile keeps the clearance. Nothing hides the
browser (no stealth, no faked fingerprint, Firefox's own user agent). A page neither path reads fails with the
reason and what to try (`--headed`), and is never
cached. Loads (fetch or browser) are at least 1.5 s apart. `--browser` (a debug flag) skips the fetch and loads every
page in Firefox.

A page embeds `g_mapperData`: per AreaTable zone, per floor, `{"count", "coords": [[x%, y%], ...]}` (object pages
can carry a list form whose entries name their `uiMapId`). A page with none is "no Wowhead points"; `fetch`
lists the addon ids whose cached page has none under `addon ids with no Wowhead points` and the addon ids with
no cache entry (outside `--id`, or not loaded) under `addon ids not fetched`.
`place`, `floors`, `validate` and `drafts` fetch the addon's uncached ids unless `--offline`; the map's other
spawned ids are fetched only by `fetch --map`.

## Floors

A floor is a zone/floor key of `g_mapperData` (`16368/1`). Its points convert through a UiMap's
UiMapAssignment row (the first row of that UiMap on this map whose Ui rectangle holds the point; with the
full rectangle `world_x = R2X - y%/100*(R2X-R1X)`, `world_y = R2Y - x%/100*(R2Y-R1Y)`). A list-form floor
names its UiMap. A dict-form floor takes the UiMap of this map under which the most sightings of the
spawned ids land within 5 yd of a same-id spawn (the median breaks ties; a median alone drowns in a moving
creature's samples). `floors` prints, per floor, the UiMap, the spawned ids and sightings it was fitted
on, how many landed within 5 yd, the median/max distance, the next candidates, and the number of spawns a
sighting landed on: the floor's z references. A floor with no spawned id's sighting, or no candidate that
lands one within 5 yd, has no UiMap and places nothing.

## Clustering

An id's sightings on fitted floors are clustered to the addon's clone count: k is split over the floors in
proportion to their distinct places (sightings merged within 3 yd), and each floor runs a deterministic
k-means (first centre the point with the most neighbours within 10 yd, then farthest-point, then Lloyd).
A centre is a spawn; its spread is the RMS distance of its sightings from it. Fewer distinct places than
clones give fewer spawns (the summary shows the shortfall). An id the addon does not list (in `validate`)
gets one spawn per distinct place.

Two kinds of id show up. A **points** id has about one sighting per spawn: the sightings are the spawn
points. A **sampled** id has more than 2 distinct places per spawn: a moving creature sampled over time
(roaming, patrolling, pulled), and its cluster centres are an average of its movement, not its spawn.

## validate, and what places

For every spawned id with sightings on a fitted floor, its placed spawns are paired one-to-one (nearest
first, at most 50 yd) with its world spawns. The table gives per id its kind, sightings, placed spawns,
world spawns, pairs and the median/p90/max error; per floor the median/p90 over **points** ids; and the
dungeon's median/p90 for each kind. A floor places when its points-id median is within `--max-error`
(the floor's conversion is judged on spawn points, not on movement samples).

`place` gives per spawn: floor, UiMap, sightings, kind, spread, world x,y,z, z source and pack, and a status:
`ok`; `over_error` (its floor does not place); `spread` (its cluster spread exceeds `--max-error`: a sampled
id); `no_mesh`. z is the navmesh layer at x,y (`navlinks.mesh.MapMesh`, the repo's one Detour reader) nearest
the median z of the floor's three z references nearest that point. The pack is the addon pack (g) whose ids
overlap most a group of placed spawns linked within 10 yd, written `g57 (3 of 5)` (3 of the pack's 5
clones are in the group); `-` when none overlaps.

## Drafts

`creature.sql`: `SET @CGUID := 0;` on purpose, one row per `ok` spawn, a comment naming its Wowhead
sighting count, floor/UiMap, spread and pack. `skipped.sql`: every other placed spawn commented out with
its reason, and every id with no placed spawn (`no Wowhead points`, `not fetched`, points only on floors
with no UiMap fit). zoneId/areaId 0, orientation 0 and spawnDifficulties `1,2,8,23,205` are placeholders.
The header names the addon version and the cache's page dates.

## Tests

`python3 tools/tests/dungeon-recon.py`: the Lua reader, the loaders, `g_mapperData` (a saved Den of
Nalorakk fragment and the list form), the cache, `fetch` against a fake page loader (a 404 cached empty, a
refusal never cached), the conversion, the floor fit, k-means, validate, placement and the drafts on a
synthetic dungeon; standard library + numpy, no network, browser, addon, DB, DB2 or mmaps.
