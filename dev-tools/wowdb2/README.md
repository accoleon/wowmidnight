# wowdb2 — the project's client-data (DB2/WDC5) reader

**Owner: this repository.** One maintained reader for the client's DB2 files, so a new
client-data question *extends* it instead of adding another minimal reader (e.g. "which item starts quest 26353").

An unknown table goes in `gen_tables.py`'s `TABLES` list — never a hand-written reader/layout.

## Using it

```sh
dev-tools/wowdb2/bin/wowdb2 <command> # or: python3 -m wowdb2 with PYTHONPATH=dev-tools/wowdb2
tables # tables + counts
fields ItemEffect # fields/types/storage/source
get ItemEffect --id 25501
find SpellEffect --where Effect=150 --where EffectMiscValue1=26353 --json
item id 1357 # name/quality/class + effect spells
spell 1292034 1288554 # text, cast, cooldown, duration, range, effects, area triggers
spell --encounter 2888 # the spells of a journal encounter's sections
quest 26353 # what starts a quest
check # validate all layouts against its file
```

Data: `data/dbc/enUS` (override: `--dbc DIR`, `$WOWDB2_DATA_DIR`). From Python:

```python
import wowdb2

row = wowdb2.open_table("ItemEffect").by_id[25501]
row["SpellID"], row["TriggerType"], row.id

spells = wowdb2.open_table("SpellEffect")
[record.parent_id for record in spells.find(Effect=150, EffectMiscValue1=26353)]
```

### ConversationLine.NextConversationLineID is 16 bits

The file stores `NextConversationLineID` as a `SHORT` (TrinityCore's `DB2Structure.h` declares it
`uint16`), so the library row (`open_table(...)`) holds `19868` for line 85403, the low 16 bits of
the real next line 85404. The CLI's `get` and `find` (text and `--json`) print the rebuilt id in
`NextConversationLineID` (85404) and the raw 16-bit value in `NextConversationLineIDStored` (19868);
12924 of the 71228 rows print a different `NextConversationLineID` than the file holds. Follow a chain
over library rows with `wowdb2.conversation_line_next_id(row)`, which returns
`(ID & ~0xFFFF) | stored` (0 for the last line); applied to an already rebuilt id it returns that id
unchanged, so a consumer of the CLI's JSON may apply it again. Over the enUS file, 12373 of the 12924 rows above id 65535 that have a next line reach an
existing row with the rule (9661 with the raw value), and all 35 such rows in TDB's
`conversation_line_template` reach another template line (none with the raw value).
`tools/video-recon` keeps a copy of the rule for its JSON input; `tools/tests/video-recon.py`
pins both to the same results.

## What it knows

|module|contents|
|---|---|
|`wowdb2/wdc5.py`|the format: header/sections; the five compressions (none, immediate, signed-immediate, common-data, pallet, pallet-array); packed-data area; string, id and record-copy tables; parent lookup; both physical layouts (fixed-size records and the **sparse** catalog layout of `ItemSparse.db2` / `Spell.db2`)|
|`wowdb2/tables.py`|per-table layouts, **generated** (see below) — never edit by hand|
|`wowdb2/db2.py`|rows: named fields, `.id`, `.parent_id`, `by_id`, `find()`, record copies|
|`wowdb2/cli.py`|the `wowdb2` CLI|

**374 tables**, discovered from the core: `gen_tables.py` reads every
`DB2Storage<...>("<File>.db2", &<LoadInfo>::Instance)` declaration in `DB2Stores.cpp` and ships
a layout for each table whose file is extracted. Metadata names differ —
`LFGDungeons.db2` is `LfgDungeonsLoadInfo` / `LfgDungeonsMeta`, `Achievement_Category.db2` is
`AchievementCategoryMeta` — never infer one from the other. Files the core does not load through
a store go in `EXTRA_FILES`: `Spell` (metadata, no `DB2LoadInfo`, columns positional `FieldN`),
`AssistedCombat`, `AssistedCombatStep` (the rotation compiler's input, not the core's). `JournalSectionXDifficulty` (a section's difficulty rows,
columns positional: `Field2` is the DifficultyID, the parent id is the section) is read by tools/spawn-recon.

## Where layouts come from

`gen_tables.py` transcribes them from the core's metadata:
`trinitycore/src/server/game/DataStores/DB2Metadata.h` (field types, array sizes, signedness,
`IndexField`, `ParentIndexField`, `FileFieldCount`, `LayoutHash`, `FileDataId`) and
`DB2LoadInfo.h` (field names); committed as `wowdb2/tables.py` — no build step, no TrinityCore
checkout at runtime. Two guards:

* **runtime**: opening a file validates it like `DB2FileLoader::LoadHeaders`:
  `TotalFieldCount + (1 when the parent id is not in the file) == FieldCount`, the layout hash,
  the file's field count; a mismatch raises `DB2LayoutError` (regenerate). `wowdb2 check` runs it
  per table; `tests/test_layouts_drift.py` pins it.
* **source**: `gen_tables.py --check` fails when `tables.py` is stale.

Regenerate after a client/core update:

```sh
python3 dev-tools/wowdb2/gen_tables.py && python3 dev-tools/wowdb2/gen_tables.py --check
```

## Consumers

Every compiler under `tools/` that resolves client data (guide, gear, talent, travel, voidspark,
video-recon, `rotation-dsl/dslview.py`) imports it; `rg -l wowdb2 tools` is the list.

## Tests

```sh
python3 -m unittest discover -s dev-tools/wowdb2/tests -v
```

* `test_answer_item_quest_starter.py` — item id 1357 → quest 26353 via
  `ItemSparse.StartQuestID`; the `ItemEffect` → `SpellID` → `SpellEffect(Effect=150)` chain on
  real rows.
* `test_answer_item_lookup.py` — item name/quality/class/subclass/inventory, cross-checked
  against `.lookup item id` and `hotfixes.*`.
* `test_spell_command.py` — `spell` on spells 1292034 and 1288554 and `--encounter 2888`, text and `--json`.
* `test_layouts_drift.py` — the drift check for every table, the negative case,
  `gen_tables.py --check`.
* `test_answer_lfg_random_pool.py` — `find LFGDungeons --where TypeID=6` is 67 rows, every one
  `MapID=-1`.
* `test_compilers.py` — the client-data values the compilers read, and both compilers end
  to end.

## What the reader mirrors

Fidelity to `DB2FileLoader.cpp`, quirks included:

* rows in an encrypted (`TACT`) section are **absent** (the server cannot read them); `wowdb2
  tables` / `check` report how many;
* the record-copy table is keyed by **id** (not record index), bounded by `MaxId + 1`, the
  index-table size `DB2Store` passes in;
* compressed values are narrowed to the declared type (`short` 2 bytes, `byte` 1) —
  `RecordGetVarInt<T>`'s `memcpy` — so a pallet-compressed `Charges` reads `-1`, not
  `0xFFFF0000`;
* a table without an in-file id column takes its row id from the id table; broken id tables get
  the loader's `MinId + offset` repair;
* string fields are a distance from the field (regular layout) or an inline NUL-terminated
  string (sparse layout).
