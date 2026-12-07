# Dragon Isles spawn pack vs Wowhead: per-entry surplus

Scope: `local_sql_fixes/world/2026_10_03_03_world_dragon_isles_spawn_pack.sql` (map 2444, guids
99000002..99037263; 37139 spawns over 5145 entries in the live world DB at audit time).

Method (`audit.py`, run with `uv run --script audit.py <dir>` beside `spawns.raw` and `tmpl.raw`, the
live map-2444 creature rows and their templates):

- Wowhead `g_mapperData` per entry from the shared page cache (`$RUNTIME_ROOT/cache/wowhead/npc`),
  parsed and converted through UiMapAssignment with `tools/dungeon-recon`'s `parse_mapper` / `to_world`.
- A floor's UiMap: the one Wowhead names (list form), else the map-2444 UiMap landing the most
  sightings within 5 yd of a same-id spawn (`fits.tsv`).
- Per pack spawn: 2D yd to the nearest same-id Wowhead point; `surplus` when > 15 yd. Bands
  15-60 / 60-200 / >200 yd. Wowhead stores coords in 0.2 % steps (about 8 yd on these UiMaps).
- `kind`: `critter` (creature type 8), `hostile` (FactionTemplate EnemyGroup has the player bit),
  else `not_hostile`. `zone` is `creature.zoneId`, else the AreaTable zone above `areaId`.
- `no_points`: the cached page has no map-2444 point; `uncached`: no page (Wowhead refused the fetch
  with CloudFront HTTP 403 after about 140 pages). Both are unverified, not surplus.

Files: `entries.tsv` (per entry and zone), `surplus-spawns.tsv` (every spawn > 15 yd),
`pack-spawns.tsv.gz` (every pack spawn with its distance and status), `fits.tsv`.
