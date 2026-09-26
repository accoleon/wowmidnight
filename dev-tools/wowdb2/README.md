# wowdb2 — the project's client-data (DB2/WDC5) reader

**Owner: this repository.** One maintained reader for the client's DB2 files, so a
new client-data question *extends* this tool instead of adding another minimal
reader. Roadmap item 51 (2026-09-26) is the reason it exists: "which item starts
quest 26353" could not be answered from client data, and had to come from a
comment in `local_sql_fixes/world/2026_09_26_01_world_quest_relations.sql`.

If you need a table this package does not know yet, add it to `gen_tables.py`'s
`TABLES` list and regenerate — do not hand-write a reader or a layout.

## Using it

```sh
dev-tools/wowdb2/bin/wowdb2 tables                  # supported tables + row counts
dev-tools/wowdb2/bin/wowdb2 fields ItemEffect       # fields, types, storage, source
dev-tools/wowdb2/bin/wowdb2 get ItemEffect --id 25501
dev-tools/wowdb2/bin/wowdb2 find SpellEffect --where Effect=150 --where EffectMiscValue1=26353 --json
dev-tools/wowdb2/bin/wowdb2 item 1357               # name/quality/class + effect spells
dev-tools/wowdb2/bin/wowdb2 quest 26353             # which client data starts a quest
dev-tools/wowdb2/bin/wowdb2 check                   # validate every layout against its file
```

`python3 -m wowdb2 <command>` works too (`PYTHONPATH=dev-tools/wowdb2`).
Data path: `data/dbc/enUS`, overridable with `--dbc DIR` or `$WOWDB2_DATA_DIR`.

From Python:

```python
import wowdb2

effects = wowdb2.open_table("ItemEffect")
row = effects.by_id[25501]
row["SpellID"], row["TriggerType"], row.id

spells = wowdb2.open_table("SpellEffect")
[record.parent_id for record in spells.find(Effect=150, EffectMiscValue1=26353)]
```

## What it knows

| module | contents |
|---|---|
| `wowdb2/wdc5.py` | the format: header/sections, all five compressions (none, immediate, signed-immediate, common-data, pallet, pallet-array), the packed-data area, the string table, the id table, the record-copy table, the parent lookup, and both physical layouts (regular fixed-size records and the **sparse** catalog layout used by `ItemSparse.db2` / `Spell.db2`) |
| `wowdb2/tables.py` | per-table layouts, **generated** (see below) — never edit by hand |
| `wowdb2/db2.py` | rows: named fields, `.id`, `.parent_id`, `by_id`, `find()`, record copies |
| `wowdb2/cli.py` | the `wowdb2` command line |

**374 tables**, discovered from the core rather than listed here: `gen_tables.py`
reads every `DB2Storage<...>("<File>.db2", &<LoadInfo>::Instance)` declaration in
`DB2Stores.cpp` and ships a layout for each table whose file is extracted. That
mapping is the only place where a file name is tied to its metadata, and the two
do not always share a spelling — `LFGDungeons.db2` is `LfgDungeonsLoadInfo` /
`LfgDungeonsMeta`, `Achievement_Category.db2` is `AchievementCategoryMeta` — so
inferring the metadata name from the file name silently dropped every such table
(this is how `LFGDungeons` was missed until item 49 needed it). Files the core
does not load through a store go in `EXTRA_FILES`: `Spell` (metadata but no
`DB2LoadInfo`, so its columns are positional `FieldN`), `AssistedCombat` and
`AssistedCombatStep` (read by the rotation compiler, not by the core).

## Where the layouts come from (the anti-drift mechanism)

`gen_tables.py` transcribes them from the core's own metadata, which stays the
single source of truth:

* `trinitycore/src/server/game/DataStores/DB2Metadata.h` — field types, array
  sizes, signedness, `IndexField`, `ParentIndexField`, `FileFieldCount`,
  `LayoutHash`, `FileDataId`;
* `trinitycore/src/server/game/DataStores/DB2LoadInfo.h` — the field names.

The result is committed as `wowdb2/tables.py`, so there is no build step and no
TrinityCore checkout needed at runtime. Two guards keep it honest:

* **runtime**: opening a file validates it against the layout exactly the way
  `DB2FileLoader::LoadHeaders` does — `TotalFieldCount + (1 when the parent id is
  not in the file) == FieldCount`, the layout hash, and the file's own field
  count. A mismatch raises `DB2LayoutError` telling you to regenerate.
  `wowdb2 check` runs it for every table; `tests/test_layouts_drift.py` proves the
  check fails on a wrong layout.
* **source**: `gen_tables.py --check` fails when `tables.py` is stale.

Regenerate after a client update or a TrinityCore update:

```sh
python3 dev-tools/wowdb2/gen_tables.py && python3 dev-tools/wowdb2/gen_tables.py --check
```

## Consumers

* `tools/rotation-compiler/compile_rotations.py` (the SBA rotation data),
* `tools/gear-compiler/compile_gear.py` (the Zygor stat weights' item coverage),
* `tools/rotation-compiler/compile_classcodex.py` (consumes the compiled
  rotations; it never decoded DB2 itself),
* the oh-my-pi custom tool `.omp/tools/wow_db2.ts`.

`compile_rotations.py` and `compile_gear.py` used to carry their own minimal WDC5
reader; both now import this package, and their output was verified byte-identical
across the change (roadmap item 51's evidence).

## Tests

```sh
python3 -m unittest discover -s dev-tools/wowdb2/tests -v
```

(`pytest dev-tools/wowdb2/tests` works as well.)

* `test_answer_item_quest_starter.py` — the question that started the tool: item
  1357 → quest 26353 through `ItemSparse.StartQuestID`, plus the
  `ItemEffect` → `SpellID` → `SpellEffect(Effect=150)` chain on real rows, plus a
  pin that item 1357 has no item effect in this build.
* `test_answer_item_lookup.py` — item name/quality/class/subclass/inventory for
  ids cross-checked against `.lookup item id` on the running server and the
  server's own `hotfixes.*` mirror.
* `test_layouts_drift.py` — the drift check for every table, the negative case,
  and `gen_tables.py --check`.
* `test_answer_lfg_random_pool.py` — roadmap item 49's fact through the CLI:
  `find LFGDungeons --where TypeID=6` is 67 rows, every one `MapID=-1` (and the
  TypeID histogram), so the LFG work can measure itself.
* `test_compilers.py` — the client-data values the compilers read, and the three
  compilers running end to end.

`test_layouts_drift.py` also pins the store discovery itself: every
`DB2Stores.cpp` declaration whose file exists must have a layout.

## What the reader deliberately mirrors

Fidelity to `DB2FileLoader.cpp` is the point, including its quirks:

* rows inside an encrypted (`TACT`) section are **absent** (the server cannot
  read them either); `wowdb2 tables` / `check` report how many;
* the record-copy table is keyed by **id** (not record index) and bounded by
  `MaxId + 1`, the index-table size `DB2Store` passes in;
* compressed values are narrowed to the declared type (`short` keeps 2 bytes,
  `byte` keeps 1) — that is what `RecordGetVarInt<T>`'s `memcpy` does, and it is
  what makes a pallet-compressed `Charges` read `-1` instead of `0xFFFF0000`;
* a table without an in-file id column takes its row id from the id table, and
  broken id tables get the same `MinId + offset` repair the loader applies;
* string fields are a distance from the field (regular layout) or an inline
  NUL-terminated string (sparse layout).
