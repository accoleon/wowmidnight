# tdb-port — porting the BalticCore/LoreWalker TDB's spawn layer into our DB

`tools/tdb-port/tdb-port` turns one map of a third-party "TDB RetailCore" dump into a migration this
core can apply: `creature` + `creature_addon` rows, renumbered into our custom guid space and
normalised to exactly what `ObjectMgr::LoadCreatures` writes when it repairs such a row, so the
worldserver boots it with **zero new `DBErrors` lines**.

Source: `coreretail6/TrinityCore` release **`RetailCoreTDP1207`**, asset **`LoreWalkerTDB.rar`**
(206 MB → `world.sql`, a mysqldump of "TDB RetailCore", `cache_id` 22111).  The fork's `master` is
byte-identical to upstream TrinityCore, so the DB is the whole product; the analysis, the pilot and
the numbers are in [`docs/history/third-party-cores-coreretail6-trinitycore-findings.md`](../../docs/history/third-party-cores-coreretail6-trinitycore-findings.md).

## What a port is — and is not

* **Scoped by guid.**  Every row the dump imports above `guid >= 100000000` is collision-free with our
  low-guid TDB set, so a port can be carved by map and dropped into an exact, self-deleting guid block
  (`local_sql_fixes/world/`'s usual stream, one file, `tools/sql-migration next` for the id).
* **Never entry-level.**  `smart_scripts`, `creature_loot_template`, `npc_vendor`,
  `creature_queststarter` are keyed by creature *entry*, so importing "a zone's" rows would also change
  every existing spawn of every entry we already have (~96 % of a zone's entries).  Item 335 keeps that
  question open; this tool deliberately does not touch those tables.
* **Nothing existing changes behaviour.**  The only writes are inserts into a fresh guid block plus the
  file's own exact-range `DELETE`, which is also the rollback.

## The pipeline (proven against the shipped pilot)

| step | rule |
|---|---|
| base | the mine's `creature` rows on the map with `guid >= 100000000` |
| − | rows whose entry has no `creature_template` row in **our** DB (the engine skips them, and logs every boot) |
| − | rows at the map origin (round to 0.1; `abs(x) < 2 and abs(y) < 2`) — an unset placeholder |
| − | rows whose entry+position our DB already spawns on that map (positions compared at 0.1) |
| − | intra-set duplicates at the same entry+position (lowest guid wins) |
| − | entries above `0x7FFFFF` (a creature guid packs the entry into 23 bits — a longer one truncates silently) |
| renumber | `new = base - 1 + row_number() over (order by guid)`, base = highest custom guid in our DB + 1 |
| copy | `creature` + `creature_addon` rows of the surviving guids, by an explicit (old → new) mapping |
| normalise | the engine's own autofix (below) |
| assert | every predicate is 0 and the block is free, else `emit` refuses |
| dump | `mysqldump --complete-insert --net-buffer-length=65536` → 3-line statements → header + exact-range DELETEs |

### Normalisation = the engine's own autofix

Each rule is what `ObjectMgr::LoadCreatures` writes *while logging a line* — mirroring it changes no
behaviour and keeps `DBErrors` (a tracked metric) clean:

| rows | value written |
|---|---|
| any `spawnDifficulties <> '0'` | `'0'` (the fork's difficulty names are not in our store) |
| any `PhaseId`/`PhaseGroup` | `0` (their phase ids are absent from ours) |
| `MovementType = 1 and wander_distance = 0` | `MovementType = 0` |
| `MovementType = 0 and wander_distance <> 0` | `wander_distance = 0` |
| `terrainSwapMap <> -1` | `-1` |
| `modelid` absent from `creature_model_info ∪ creature_template_model` | `0` |
| `(entry, equipment_id)` absent from `creature_equip_template` | `0` |
| `curHealthPct` set where our template sets `RegenHealth` | `NULL` (`100` does **not** silence the branch) |
| `unit_flags` / `unit_flags2` with bits outside `UNIT_FLAG_ALLOWED` / `UNIT_FLAG2_ALLOWED` | masked |
| `UNIT_FLAG2_FEIGN_DEATH` without `IMMUNE_TO_PC\|IMMUNE_TO_NPC` on the row **or our template** | flag cleared |

## Usage

```bash
# one-time: the mine (a mysql:8.2 container over a copied datadir of the dump)
tools/tdb-port/tdb-port mine import-world --volume tdb-port-mine --dump /var/tmp/lorewalker/LoreWalkerTDB/world.sql
tools/tdb-port/tdb-port mine up

# inspect a zone before writing anything
tools/tdb-port/tdb-port plan --map 2601 --json

# write the migration (it refuses on any assertion failure)
tools/tdb-port/tdb-port emit --map 2601 --out /tmp/2601.sql --label "Khaz Algar"

# a port from another dump stamps its own identity into the header; --source / --source-ref default
# to the coreretail6/LoreWalker pair above, and both refuse a blank value
tools/tdb-port/tdb-port emit --map 2601 --out /tmp/2601.sql --label "Khaz Algar" \
  --source other/fork --source-ref SomeTag

# install: a free, newer id from the one implementation of the id rules, then the file
tools/sql-migration/wow-sql-migration next
cp /tmp/2601.sql local_sql_fixes/world/<id>_world_khaz_algar_spawn_pack.sql
```

`mine up` re-attaches an existing volume — the 2026-10-03 mine lives in
`893c5643…` (see the findings doc §4) and is picked automatically when `tdb-port-mine` is absent, so
the 957 MB import is done once.

**Acceptance is a slice's job, never this tool's** (`wow_slice`, no `effort`): apply the file through
the real updater on a fresh stack and check, on two boots — `>> Loaded N creatures` matching
`before + rows`, the nine predicate groups at 0, no `DBErrors` line naming a guid in the block, and a
second boot that re-applies nothing.  Then reap the stack.

## Verification of the tool itself

* `tools/tdb-port/tests/selftest.sh` — the pure half (dump reshaping, quoting, the block arithmetic in
  the generated header).
* `tools/tdb-port/tdb-port verify --map 2444` — rebuilds the plan and diffs it against the pilot's own
  frozen tables (`_newc`/`_newa`, still in the mine) column by column.  Expected: `diff_vs_pilot: {}`,
  i.e. all 28 `creature` columns × 37 262 rows and all 15 `creature_addon` columns × 4 341 rows
  identical, and the same derivation counts (115/139/408/324 → 37 262).  Also expects that
  `emit`'s output loads to the same rows as the shipped
  `local_sql_fixes/world/2026_10_03_03_world_dragon_isles_spawn_pack.sql`.

## Traps this encodes (each cost a run)

1. **`unit_flags` NULL means "no immunity".**  `ObjectMgr.cpp:2407` is
   `!data.unit_flags.has_value() || !(*data.unit_flags & IMMUNE)`, so SQL must spell out
   `unit_flags IS NULL OR (unit_flags & 0x300) = 0` — a plain `(unit_flags & 0x300) = 0` is NULL, never
   true, and silently leaves every row un-normalised.
2. **Never re-rank inside a joined subset.**  `row_number() over (order by …)` in a `INSERT … SELECT … JOIN`
   numbers the *result* rows: doing it while copying `creature_addon` renumbers the 4 341 addons inside
   their own subset and attaches mounts/auras/emotes to the wrong creatures.  Build one explicit
   `(old_guid, new_guid)` map from the spawn set and join through it.
3. **The block's first guid is `base`, so the window starts at `base - 1`.**  The generated header's
   `DELETE … BETWEEN base AND base+n-1` is asserted against the plan, not typed twice.
4. **`modelid`'s store is a union.**  `GetCreatureModelInfo` reads `creature_model_info`, but
   `LoadCreatureTemplateModel` (ObjectMgr.cpp:697) *synthesises* store entries for every display id
   `creature_template_model` references — so the engine's effective store, and the tool's membership
   test, is the union of both.
5. **The mine needs `--lower-case-table-names=1`** (its datadir was built on Windows) and quoted
   mixed-case columns (`PathId`, `StandState`, …) or the queries fail or silently miss.
