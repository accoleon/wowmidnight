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
| `travel_db.py` | world facts (mysql SELECT or a TDB dump) + DB2 (`wowdb2`) -> `Facts` |
| `tests/selftest.sh` | offline tests (wired into `tools/tests/run-all.sh`) |

A new `{cond:}` function is declared in `travel_vocab.py` (as an evaluated predicate the engine implements, or as a
constant with its reason); until then the compile exits 1 listing every offending cond with its `file:line`.
Match radii (yards) are `--radius-*` options; each edge is dropped unless a world-DB fact backs it, and the reasons are
counted in `report.md` / `dropped.tsv`.
