# travel-compiler (item 521, compiler track)

Compiles Zygor LibRover's instant-travel data into the `characters` migration for `bot_travel_edge` +
`bot_travel_gate` (contract: `docs/librover-travel.md` section 6). Output is derived from licensed addon data:
it goes to the git-ignored `build/travel-edges/`, never into the tree; landing is the orchestrator's step.

    tools/travel-compiler/compile_travel.py --tdb tdb/TDB_full_world_*.sql --out build/travel-edges
    tools/travel-compiler/compile_travel.py --db "docker exec wowmidnight-db mysql -uroot -ptrinitycore world -N -e"
    tools/travel-compiler/compile_travel.py --no-db          # report-only (undeclared-predicate gate + counts), no SQL

| file | role |
|---|---|
| `compile_travel.py` | CLI + pipeline: zone -> world coords (imports `tools/guide-compiler/compile_guides.py`), matcher, SQL/report |
| `travel_vocab.py` | the declared vocabulary: evaluated predicates, **constants (+why)**, InPhase tables, event ids |
| `travel_cond.py` | Lua cond parser -> typed JSON gate, constant folding; an undeclared name raises `Undeclared` (exit 1) |
| `travel_data.py` | parsers for `data_transit.lua`, `data_dungeons.lua`, `data_items.lua` |
| `travel_meta.py` | Zygor pin, overlay validation, `content_key`, gap-class table |
| `travel_db.py` | world facts (mysql SELECT or a TDB dump) + DB2 (`wowdb2`) -> `Facts` |
| `tests/selftest.sh` | offline tests (wired into `tools/tests/run-all.sh`) |

A new `{cond:}` function is declared in `travel_vocab.py` (as an evaluated predicate the engine implements, or as a
constant with its reason); until then the compile exits 1 listing every offending cond with its `file:line`.
Match radii (yards) are `--radius-*` options; each edge is dropped unless a world-DB fact backs it, and the reasons are
counted in `report.md` / `dropped.tsv`.

## Item 685 additions

- **Taxi, kind 11** (`bot_travel_edge`): one directed row per `data.flightcost[<uimap>]` neighbour in LibTaxi `data.lua`.
  A positive node is placed from DB2 `TaxiNodes`, its flight master found in `data.taxipoints` by name + proximity
  (`Radii.taxi_match`, one per faction); a negative node (`taxioperator=`) is a taxipoints row placed through the UiMap
  resolver. `db_ref` = the flight master `npcid`, cross-checked against a world-DB `creature` spawn within
  `Radii.taxi_src`; `quest=`/`questKnown=` and a literal `cond_fun` become the gate. `taxi_src_node`/`taxi_dst_node`
  carry the node ids (signed). `src_line` is `LibTaxi/data.lua:<line of the [dst]=cost entry>`.
- **content_key** `CHAR(16)` = first 16 hex of `sha256(normalize(row text) + "|" + db_ref_type + ":" + db_ref_id)`
  (taxi: text = `flightcost <src> -> <dst>|<normalized taxipoints row>`). Written to `content_keys.tsv`
  (`src_line kind content_key db_ref_type db_ref_id`). Two *different* `src_line`s sharing a key are a collision: counted
  in `report.md`, exit 1. The faction variants of one row (`destA`/`destH`, same `src_line`) share one key by design and
  are listed separately. `characters_bot_travel_schema.sql` carries the `ALTER TABLE` for the new columns.
- **Zygor pin** `zygor-pin.json` (`toc_version`, `nodes_version`, sha256 of every input). Any mismatch exits 1 naming the
  file; `--repin` rewrites the pin (a deliberate refresh). `--no-pin` skips it (fixtures only).
- **Overlay** `overlay.jsonl`, rows per `docs/librover-port.md` section 7 plus `expect` = sha256 of the normalized original
  row text (required for `drop`/`replace`; compute with `travel_meta.text_hash`). `target` is `<D-file>:<line>` of a
  compiled row (`add` takes a new row string; its src_line is `overlay:<n>`). `replace`/`add` cover DSL files only. Exit 1 on a
  missing/malformed `ledger`, a duplicate `id`, a stale target (text hash differs / line absent), or - when
  `tools/librover-harness/ledger.jsonl` exists - a ledger ref that names no row in it. Applied rows are listed in `report.md`.
- **Gap classes**: `dropped.tsv` has a `gap_class` column (after `reason`); `report.md` has "World-DB gaps by class".
  The table is `travel_meta.GAP_CLASSES` (`mole-machine`, `mechagon`; everything else `unclassified`).
