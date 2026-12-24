# travel-compiler

Compiles Zygor LibRover's instant-travel data into the `characters` migration for `bot_travel_edge` + its gates'
`bot_condition` rows (owner `travel`; contract: `docs/librover-port.md` section 2, "Compiled tables"; the walk-graph
columns and side tables are below). Output is derived from licensed addon data: it goes to the git-ignored
`build/travel-edges/` and never into the TrinityCore tree (the `bots` branch); landing it as a
`local_sql_fixes/characters/` migration is the orchestrator's step.

    tools/tc-probe/tc-probe snapshot build                    # the world-DB snapshot (tools/tc-probe/README.md)
    tools/travel-compiler/compile_travel.py --out build/travel-edges    # world facts from the snapshot
    tools/travel-compiler/compile_travel.py --db "<mysql command prefix>" # another world DB (SELECT only)
    tools/travel-compiler/compile_travel.py --no-db          # report-only (counts, unparsed.tsv), no SQL

| file | role |
|---|---|
| `compile_travel.py` | CLI + pipeline: zone -> world coords (imports `tools/guide-compiler/compile_guides.py`), matcher, SQL/report |
| `travel_data.py` | parsers for `data_transit.lua`, `data_dungeons.lua`, `data_items.lua` |
| `travel_meta.py` | Zygor pin, overlay validation, `content_key`, gap-class table |
| `travel_db.py` | the matcher's world tables (through tc-probe's `Db`) + DB2 (`wowdb2`) -> `Facts` |
| `dungeon_entrances.py` | report: LibRover's dungeon/raid entrances vs the world DB's entrance triggers, `areatrigger_map_entrance`, Map.db2 corpse point and `access_requirement` -> `build/dungeon-entrances/` (`--help`) |
| `tests/selftest.sh` | offline tests (wired into `tools/tests/run-all.sh`) |

**Conditions.** A LibRover `{cond:}` / `cond=function()` is Lua that Zygor `loadstring`s into LibRover's
`cond_env` (`Libs/LibRover-1.0/LibRover-1.0.lua:745-765`, misses fall through to `_G`), exactly as a guide's `|only if` is
Lua in `ZGV.Parser.ConditionEnv`. So both go through ONE parser, `compile_guides.compile_condition`, whose spelling table
(`COND_CALLS`) names every function of either environment and of the WoW API they reach. Everything static is resolved
there before runtime: names -> ids, map-art phases -> PhaseIDs (UiMapXMapArt.db2), event names -> `game_event` ids
(`COND_EVENTS`, checked against `world.game_event`), named phases -> their quest tests, server-less features (covenant,
garrison, toys, Legion Remix) -> constants; a gate that folds to false drops its edge, a contradiction too. A gate is
written as `bot_condition` rows keyed by a content hash (`gate_id` = `cond_id`), the same rows and evaluator as a guide
step's. A name the table does not know stays one `unparsed` row (the gate is closed at runtime) and is listed with its
source line in `unparsed.tsv` and `report.md`; add it to `COND_CALLS` to type it.
Match radii (yards) are `--radius-*` options; each edge is dropped unless a world-DB fact backs it, and the reasons are
counted in `report.md` / `dropped.tsv`.

**tc-probe checks** (`probe_edges`, every compile with a world DB). An emitted edge whose creature/gameobject `db_ref`
is event-only (every spawn in a positive `game_event_<kind>` event, tc-probe's `event_only`) gets the `game_event` gate
(an OR of its events) ANDed into its gate. An all-phased `db_ref` that no `phase_area` row reaches is a report-only
finding. Findings go to `defects.tsv`, the "Defects" section of `report.md`, and `characters_bot_guide_step_defect.sql`
(owner `travel`, dead targets only).

## Pin, overlay and drop report

- **Taxi, kind 11** (`bot_travel_edge`): one directed row per `data.flightcost[<uimap>]` neighbour in LibTaxi `data.lua`.
  A positive node is placed from DB2 `TaxiNodes`, its flight master found in `data.taxipoints` by name + proximity
  (`Radii.taxi_match`, one per faction); a negative node (`taxioperator=`) is a taxipoints row placed through the UiMap
  resolver. `db_ref` = the flight master `npcid`, cross-checked against a world-DB `creature` spawn within
  `Radii.taxi_src`. An `npcid` with no spawn, or a taxipoints row with no `npcid` (Argus' `taxioperator="argusportal"`
  beacons), is served by a spawned flight master (`npcflag` FLIGHTMASTER) within `Radii.taxi_sub` (10 yd) of the node: `db_ref` names that entry and `report.md` lists it under "Taxi
  flight-master substitutes". `quest=`/`questKnown=` and a literal `cond_fun` become the gate. `taxi_src_node`/`taxi_dst_node`
  carry the node ids (signed). `src_line` is `LibTaxi/data.lua:<line of the [dst]=cost entry>`.
- **content_key** `CHAR(16)` = first 16 hex of `sha256(normalize(row text) + "|" + db_ref_type + ":" + db_ref_id)`
  (taxi: text = `flightcost <src> -> <dst>|<normalized taxipoints row>`). Written to `content_keys.tsv`
  (`src_line kind content_key db_ref_type db_ref_id`). Two *different* `src_line`s sharing a key are a collision: counted
  in `report.md`, exit 1. The faction variants of one row (`destA`/`destH`, same `src_line`) share one key by design and
  are listed separately. `characters_bot_travel_schema.sql` carries the `ALTER TABLE` for the new columns.
- **Zygor pin** `zygor-pin.json` (`toc_version`, `nodes_version`, sha256 of every input). Any mismatch exits 1 naming the
  file; `--repin` rewrites the pin (a deliberate refresh). `--no-pin` skips it (fixtures only).
- **Overlay** `overlay.jsonl`, rows per `docs/librover-port.md` section 5 plus `expect` = sha256 of the normalized original
  row text (required for `drop`/`replace`; compute with `travel_meta.text_hash`). `target` is `<D-file>:<line>` of a
  compiled row (`add` takes a new row string; its src_line is `overlay:<n>`). `replace`/`add` cover DSL files only; an optional numeric `src_z` / `dst_z` on them sets the emitted row's z (a
  same-map portal between two floors of one UiMap: without z the executor compares in 2D and cannot tell the floors apart). Exit 1 on a
  missing `reason`, a duplicate `id` or a stale target (text hash differs / line absent). Applied rows are listed in
  `report.md`.
- **Gap classes**: `dropped.tsv` has a `gap_class` column (after `reason`); `report.md` has "World-DB gaps by class".
  The table is `travel_meta.GAP_CLASSES` (`mole-machine`, `mechagon`; everything else `unclassified`). A taxi drop
  "flight master has no spawn" or "flight master row has no npcid" the table leaves `unclassified` is `zone-unspawned`
  (the map has fewer than `MIN_MAP_SPAWNS` creature spawns), `npc-unknown` (no npcid, nothing spawned at the node),
  `template-not-flightmaster` (the npc's `creature_template.npcflag` lacks
  FLIGHTMASTER, or there is no template) or `spawn-missing` (only the creature row is missing: a spawn fix).

## Walk graph

The LibRover **walk graph** (what BotRouter needs to link walk legs like `Node:CanWalkTo` / `AddNode`). Run it as above;
the tables are in the same `characters_bot_travel_edges.sql` (data) and `characters_bot_travel_schema.sql` (DDL).
The data file is committed as `local_sql_fixes/characters/bots_2_data_bot_travel_edges.sql`. Its DELETEs cover the compiled ids only
(`EDGE_IDS`, `GREENBORDER_IDS`, `GATE_IDS` in `compile_travel.py`), so rows written by hand with ids outside them stay: the portals, zone
borders and gates of `sql/updates/characters/bots/bots_2_data_travel_midnight.sql` in the framework tree. `REF_GATES` gives a compiled
portal such a gate.

- **Kinds 12 `border` and 13 `floorcrossing`** in `bot_travel_edge`: every `A -x- B` row of `data_borders.lua` / `data_advanced.lua`
  (kind 12) and `data_floorcrossings.lua` / `data_indoors.lua` (kind 13; indoorzones is empty today, parsed anyway) is ONE
  `two_way=1` row (`-to-` rows are `two_way=0`). No world-DB fact backs them: `db_ref_type 0`, `db_ref_id 0`; they drop only on a
  parse/zone-resolve failure or a constant-false gate, counted in `dropped.tsv` with a `gap_class` (`walk-zone`, `walk-gate`,
  `walk-alias`). `{fac:}`/`{cond:}` use the existing faction/gate path. Block comments (`--[[ .. ]]`) are honoured (Lua does not load them).
  Their `content_key` text is `walk<kind> <row text>` (the same string in borders and floor crossings is two rows; an
  alias row also carries its resolved ends).
- **`bot_travel_edge` columns** (all nullable): `src_uimap src_floor dst_uimap dst_floor` (every kind 1-13; floor =
  LibRover `FloorByID`; a DB-placed endpoint gets the smallest LibRover-floor UiMap whose world rectangle holds the point,
  `Resolver.uimap_at`), `src_z dst_z` (taxi, positive nodes: DB2 `TaxiNodes` PosZ; `taxioperator=` nodes keep NULL),
  `title_btoa` (`{title_btoa}`; NULL = the same title both ways), `src_radius dst_radius` (`<radius:N>` per endpoint),
  `src_indoors dst_indoors src_regionradius dst_regionradius` (inputs only; no source row carries them today), `walk_mode`
  (`{mode:FLY|PORTAL|..}`: borders hold some non-walk rows), `region_tag` (`<region:name>`), `walk_extra` (JSON of every other option).
- **Side tables** (DDL in the schema file; each row has `content_key CHAR(16)` and `src_line`; ids are 1.. in emit order):
  `bot_travel_region` (active `{"REGION",..}` rows of `data_advanced.lua` + `data_dungeons.lua`: name, centre uimap/floor/map/x/y,
  radius, minimapzone, mapzone_uimap, zonematch, polygon JSON, nofly/dark/in_flight/indoors, greenborders JSON uimap list,
  `extra` JSON for every other key), `bot_travel_greenborder` (`uimap_a -> uimap_b` always, `b -> a` when `two_way`; N-way
  rows expand to all pairs; `gate_id`), `bot_travel_wall` (one polyline per row: `points` JSON `[[zone% x, y, world x, y]..]`,
  `is_loop`, `gate_id` - the wall blocks while the gate passes), `bot_travel_zone_meta` (`scope` `zone`|`all_micros` (uimap 0),
  dark/flyable/hostile, `ms` JSON, run/flyspeed, `raw`), `bot_travel_floor` (`uimap name floor is_default`),
  `bot_travel_inn` (uimap, floor, map, world x/y, faction, npcid, name, `spawn_found` = an innkeeper spawn within `--radius-src`;
  emitted regardless). Runtime-derived regions (auto-indoor, `selfregion_*`) are not materialised.
- A ZoneMeta `Name/floor` key LibRover cannot place exits 1 listing it (the Lua `error`s); a plain-name key (LibRover never
  converts those) that is not a map is counted as dropped.
- **Vocabulary**: `GetPlayerAuraBySpellID` (`C_UnitAuras.` prefix) -> evaluated `has_aura` (player has aura `<spell>`); the K'aresh
  walls / green border gates use it.
- **`content_keys.tsv`** gains a last column `table` (`bot_travel_edge` or the side table; side rows have kind `0`). Two different
  `src_line`s with one key are a collision (exit 1).
- **`report.md`** has `## Walk graph`: parsed / emitted / dropped for border, floorcrossing, indoorzones, region, greenborder
  (parsed = source rows, emitted = uimap pairs), wall, zone_meta, floor, inn; endpoints with NULL uimap; taxi rows with `src_z`;
  inns without a spawn. The by-kind table covers kinds 1..13.
- **`--check-routes DIR`**: reads every `*.json` harness route in DIR; every walk/fly hop endpoint except the case's own start
  (first hop src) and end (last hop dst) must be within 25 yd of an emitted node on the same map (edge endpoints of kinds 1-13 and
  inns; region centres excluded). Prints `check-routes: N/M walk endpoints within 25 yd` and one
  `UNRESOLVED <case_id> hop<i> <src|dst> map x y nearest=<d>yd` per miss; exit 1 on any miss. A miss at a portal's source is
  usually that portal edge having been dropped for want of a world-DB fact (see `dropped.tsv`). A miss within 25 yd of a dropped
  edge's source whose `gap_class` is not `unclassified` prints `KNOWN-GAP <case_id> hop<i> <side> map x y <class> <src_line>`
  instead, is counted as `, K at a classified world-DB gap`, and does not fail the run.
- **Areatrigger chain**: a trigger near the source that lands on a non-continent map (Map.db2 `MapType != 1`, e.g.
  the Deeprun Tram's 369) backs the edge when another trigger of that map is the destination (its target near Dst, or Dst on
  that map near the trigger itself); the ref is the source trigger, basis `areatrigger chain`. A continent is never crossed,
  so the tram's reverse is demoted to one-way.
- The Zygor pin also hashes `data_borders.lua`, `data_floorcrossings.lua`, `data_indoors.lua`, `data_inns.lua`, `data_advanced.lua`.

## UiMap continents

**`bot_travel_uimap`**: every UiMap's continent as `ZGV.GetMapContinent` (MapCoords.lua:189) computes it - LibRover's
`node.c`, which `Node.lua:151-156` links walk nodes by (different continents never link, except 13 <-> 2537). The walk
goes up `ParentUiMapID` (UiMap.db2) to the first Dungeon/Orphan/Continent map, after Zygor's corrections in
`ZygorGuidesViewer/MapCoords.lua`: `force_maptype` (:38), `force_parent` (:112, the Midnight zones onto Eastern Kingdoms)
and `InstanceMapsRev` (data.lua's `instance=` rows become a Dungeon whose parent is `c=`); no ancestor = the map itself.
`fix` names the corrections applied, `src_line` their line. A live `phasedmappairs` row (handlephases :132, a
phase-dependent parent) exits 1: a compiled table cannot hold it (all rows are commented out). The output is
its own re-runnable file, `characters_bot_travel_uimap.sql` (DDL + data), landed as
`local_sql_fixes/characters/bots_2_data_bot_travel_uimap.sql`; `MapCoords.lua` is in the pin.

## Portal, click and gossip candidates

- **No teleport, no route**: a gameobject (spellcaster `Data0`, goober `Data10`) or spellclick creature is a candidate only when
  its spell lands within the destination radius: the spell's own `spell_target_position` row, or that of a spell it casts by
  `TRIGGER_SPELL`/`FORCE_CAST` (SpellEffect 64/140). No spell, or a spell with no target, drops the line
  (`object/click near source has no teleport ...`).
- **An action title names its object**: a title starting with an action verb (`Click`, `Talk`, `Use`, `Walk`, ...) must share a
  word with the chosen object's or NPC's name (`no object/NPC near source whose name matches the title`). An untitled line or a
  title that is no action relies on the teleport check alone.
- **C++ teleports** (a spell in `spell_script_names` with no target, a gossip NPC with a `ScriptName`) cannot be checked against
  the destination; they count only when an action title names the object or NPC.
- **Kind 4 gossip edges carry their option**: `bot_travel_edge.gossip_menu_id`, `gossip_option_id` (both `INT UNSIGNED NULL`, after
  `walk_extra`; NULL on every other kind; DDL in `characters_bot_travel_schema.sql`). Resolved at compile time from the world DB:
  `creature_template_gossip` -> `gossip_menu_option` (root menus only). The option is the one equal to / containing / contained by
  the quoted phrase of the edge title (colour codes and a `(Quest)` prefix stripped, case/punctuation/`the` normalised; last tier:
  all content words of one side in the other); with no quote the single option, else the best word overlap with the title.
  Accepted only with a SmartAI `event_type 62` row for `(creature, menu, option)` whose action is 62/11/85/134, or a creature
  `ScriptName`. Drops (counted in `dropped.tsv`; the candidate falls through to the next kind first):
  `creature has no gossip menu`, `no matching gossip option`, `ambiguous gossip option`, `gossip option in sub-menu`,
  `gossip option has no teleport/cast action`.
- `report.md` groups the transit lines dropped for no spawn near the source by `data_transit.lua`'s expansion section.
