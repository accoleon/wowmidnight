# spawn-scout (item 482)

Finds guide quests whose ender (`turnin` steps) or starter (`accept` steps) has **no spawned creature
or gameobject anywhere**, pairs the guide step's point with wowhead's spawn coords, classifies each
quest and writes candidate spawn SQL for review. **It never writes a DB.**

```
tools/spawn-scout/spawn-scout scan  [--set enders|starters|both] [--limit N] [--zone UIMAPID] [--quest Q]... [--offline] [--json]
tools/spawn-scout/spawn-scout sql   --out FILE [same filters]
tools/spawn-scout/spawn-scout fetch [--set ...] [--limit N] [--quest Q]... [--npc ID]...
uv run --quiet --with pytest pytest tools/spawn-scout/tests
```

`--limit N` takes the first N quests (enders first, then starters, by quest id); `scan --limit N` and
`fetch --limit N` pick the same quests. `scan --json` prints one row per line, the last line is
`{"summary": {set: {class: n, total, creature_quests, gameobject_quests}}}`. A set's `total` includes
quests whose only spawnless relation is a gameobject (`gameobject_questender`/`starter`).

## Classes (first match wins)
1. `auto_complete` - ender: `quest_template.Flags & 0x10000`; starter: `Flags & 0x80000` or
   `quest_template_addon.SpecialFlags & 4` (QuestDef.h has no named QuestType autocomplete value).
2. `summoned_scripted` - `smart_scripts` action 12, `creature_summon_groups`, SpellEffect Effect=28
   (misc value 1), or the entry as a whole word under `trinitycore/src/server/scripts` (one `rg`). The
   sources are listed. Creatures only.
3. `no_wowhead_spawn` - cached page without `g_mapperData`.
4. `phased` - the wowhead point resolves, and every spawn within 50 yd of it has a nonzero
   `PhaseId`/`PhaseGroup`; the SQL row carries the nearest one's phase.
5. `disagree` - guide point and nearest wowhead point >40 yd apart or on different maps; both points
   reported, no SQL.
6. `missing` - guide and wowhead agree; SQL at the **wowhead** point (nearest to the guide's).
- `uncached` - only with `--offline`, an id not yet in the cache.
A quest without a resolved guide point carries the flag `no-guide` and is `missing`.

## z, SQL
z comes from the nearest creature/gameobject spawn on the same map; the row comment names it
(`z from creature guid G at D yd`) and adds `far-z` when it is >50 yd away, `no-z` (z=0) when the map
has none. `sql` emits `missing` + `phased` only, one `INSERT` per row, `guid` as `@GUID+n` under a
header `SET @GUID := ?;`, and only columns that exist in the live `creature`/`gameobject`
(`SHOW COLUMNS`). Item 483 and later pick rows from the file.

## Cache and wowhead
`/home/accoleon/wowmidnight-runtime/cache/wowhead/{npc,object}/<id>.html.gz` (a plain `.html` is read
too). Live fetches are paced >= 2.0 s apart; a 403/429 or Cloudflare challenge stops the run with
`spawn-scout: wowhead refused (<code>)`, exit 2, keeping the cache. 404/410 cache an empty page.
Zone % -> world uses `UiMapAssignment` through `dev-tools/wowdb2` (inverse of
`DB2Manager::GetUiMapPosition`, copied from `tools/guide-compiler/compile_guides.py`).

## Decisions (user 2026-10-16)
Enders + starters; cache + 1 request / 2 s; z from the nearest spawn (flag >50 yd); report + SQL file
only (no guid allocation, no migration id, no DB writes).
