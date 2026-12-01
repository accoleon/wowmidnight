# tdb-port — porting the BalticCore/LoreWalker TDB's spawn layer into our DB

`tools/tdb-port/tdb-port` turns one map of a third-party "TDB RetailCore" dump into a migration this
core can apply.  It has two halves:

* **spawn** (`plan`/`emit`/`check`/`verify`) — `creature` + `creature_addon` rows, renumbered into our
  custom guid space and normalised to exactly what `ObjectMgr::LoadCreatures` writes when it repairs
  such a row;
* **entry-level** (`entries plan` / `entries emit`) — the tables that are keyed by creature *entry*
  (`creature_loot_template`, `npc_vendor`, `creature_queststarter`, `creature_text`, `smart_scripts`)
  for the entries a spawn port actually placed, restricted to the keys our DB lacks and filtered to
  the rows our core will load.

Both are built so the worldserver boots them with **zero new `DBErrors` lines**.

Source: `coreretail6/TrinityCore` release **`RetailCoreTDP1207`**, asset **`LoreWalkerTDB.rar`**
(206 MB → `world.sql`, a mysqldump of "TDB RetailCore", `cache_id` 22111).  The fork's `master` is
byte-identical to upstream TrinityCore, so the DB is the whole product.

## What a port is — and is not

* **Scoped by guid, in one of two scopes.**  `--guid-scope hi` (default) takes only the dump's `guid >= 100000000` rows, which are collision-free with our low-guid TDB
  set.  `--guid-scope hi+low` also takes its low-guid rows, minus the ones that are the very row we
  already have (same guid + entry on that map) — that is ~3x the spawns
  (225 268 vs 87 228 on the six maps of the pilot) and every guid the two DBs share on those maps
  is the identical row, but the low-guid half is the mine's own TDB *snapshot*, older than ours.
  Either way a port is carved by map and dropped into an exact, self-deleting guid block
  (`local_sql_fixes/world/`'s usual stream, one file, `tools/sql-migration next` for the id).
* **Never entry-level in the spawn half.**  `smart_scripts`, `creature_loot_template`, `npc_vendor`,
  `creature_queststarter` are keyed by creature *entry*, so importing "a zone's" rows would also change
  every existing spawn of every entry we already have (~96 % of a zone's entries).  Those tables are
  the *entry-level* half (`entries`), which is restricted as described below.
* **Nothing existing changes behaviour.**  The only writes are inserts into a fresh guid block plus the
  file's own exact-range `DELETE`, which is also the rollback.

## The pipeline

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
tools/tdb-port/tdb-port --volume tdb-port-mine mine import-world --dump /var/tmp/lorewalker/LoreWalkerTDB/world.sql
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

# the entry-level half, for the entries a spawn port placed (live-stack reads are fine)
tools/tdb-port/tdb-port entries plan --maps 2444,2601
tools/tdb-port/tdb-port entries emit --maps 2444,2601 --out /tmp/2444_2601_entries.sql \
  --label "Dragon Isles + Khaz Algar"
```

`mine up` re-attaches an existing mine volume when `tdb-port-mine` is absent, so the dump import is done
once.

**Acceptance is a slice's job, never this tool's** (`wow_slice`): apply the file through
the real updater on a fresh stack and check, on two boots — `>> Loaded N creatures` matching
`before + rows`, the nine predicate groups at 0, no `DBErrors` line naming a guid in the block, and a
second boot that re-applies nothing.  Then reap the stack.

## The entry-level half (`entries`)

The spawn half inserts creatures; without this half they stand there mute — no loot, no vendor list, no
quest offer, no script.  The trap is that those five tables are keyed by *entry*, and 96 % of the
entries in a zone's rows are entries we already spawn elsewhere: appending their rows would silently
change the behaviour of the whole world.  `entries` therefore:

1. takes the **placed set** — the entries our `creature` table has on those maps *inside the ported
   guid block* (so a map portered twice, or an entry spawned outside the block, is never touched);
2. reads the live world DB for **what we have**: every existing row of the five tables for those
   entries, plus the reference sets those rows point at (`item_template`, `creature_template`,
   `quest_template`, `gameobject_template`, `scene_template`, `conditions`, `creature_template_model`);
3. writes **only the keys we lack** (the tables' primary keys, read from
   `information_schema.STATISTICS`), de-duplicated onto our own PK when the mine has two rows for one
   key (highest `VerifiedBuild` wins);
4. **drops every row our core would reject at load**, counted by reason in the emitted header:
   `SmartScriptMgr::IsEventValid` (`action_creature` with no creature, `action_scene` with no scene,
   `action_spell` with a spell the core does not have, `action_text` with no `creature_text`,
   `target_creature_guid` with no guid, `target_invoker` outside an event) and
   `SmartAIMgr::IsSpellValid`; missing `item_template`, `quest_template`, `conditions`,
   `creature_template_difficulty.ExtendedCost` / `PlayerConditionID` for vendors;
5. **repairs `creature_text`**: no statement may leave all four broadcast columns at 0
   (`ObjectMgr::LoadCreatureText` fails the row), so 0/0/0/0 becomes 0/0/0/1;
6. **flags the templates** the new content needs to load without an ERROR line:
   `creature_template.AIName = 'SmartAI'` for scripted entries, `npcflag |= 2` (QUESTGIVER) for
   queststarters, `npcflag |= 128` (VENDOR) for vendors, and
   `creature_template_difficulty.LootID = Entry` for looted entries (a loot row keyed by an entry whose
   difficulty row has `LootID = 0` is dead weight);
7. **ports the templates** the placed entries lack, before everything else (next section);
8. **reconciles the loot rows held at Chance 100** (ItemType 0 or 2, GroupId 0, QuestRequired 0) against
   `tools/tdb-port/loot_chance_reconciled.tsv` (Wowhead's per-creature drop rates, written by
   `loot-reconcile`, below), keyed by (Entry, ItemType, Item): `drop` drops the row
   (`loot_chance_100_wowhead_absent`); a chance below 100 keeps it with that Chance (applied to the staged
   rows before the dump, counted as `loot_chance_reconciled`); 100 keeps it; a row absent from the table is
   dropped (`loot_chance_100_unverified`), so an empty table drops every such item row (a currency row is kept
   until the table holds one).  Rows with a lower chance,
   a group, a quest flag or another ItemType are untouched.  `--loot-chance-tsv FILE` names another table.
   The emitted header states the rule and the count.

### The loot reconciliation (`loot-reconcile`)

The LoreWalker rows at Chance 100 are mostly wrong (a vendor-trash belt on every creature of a continent).
`tools/tdb-port/loot-reconcile` (`uv run` script) decides each (Entry, Item) from Wowhead, offline once the
cache is filled (`$RUNTIME_ROOT/cache/wowhead/{npc,item}/<id>.html.gz`, the spawn-scout layout):

```
loot-reconcile rows --sql A.sql --sql B.sql                  # the candidate rows (TSV)
loot-reconcile fetch --sql A.sql --sql B.sql [--pace 8]      # missing npc= pages, then the item= pages rule (c) needs
loot-reconcile reconcile --sql A.sql --sql B.sql --greens G.sql --out-tsv T --out-sql S [--id ENTRY] [--names]
```

Per row, from the creature's NPC page (`drops` listview, `count`/`outof`, `modes['0']` preferred):
(a) listed at >= 90% of kills keeps 100; (b) listed below 90% gets `100*count/outof` to 4 significant figures
(floor 0.0001); (c) an empty (404) NPC page, or one without a `drops` listview, falls back to the item page's
`dropped-by` listview for that creature, then (a)/(b), and drops the row when the creature or the page is
missing; (d) an NPC page with a `drops` listview that does not list the item (skinning-only included) drops it; (e) an item the NPC page lists with no kill count (`outof` 0, a personal-loot boss) gets an equal
share, `100 / the number of unsampled items listed there`.
`fetch` paces requests, follows redirects, caches an empty page for 404/410, backs off 600 s on 403 (6 tries),
refuses on a Cloudflare challenge (exit 2) and never overwrites a cached page.  `reconcile` exits 2 naming the
uncached ids when a page is missing.  `--greens` adds the disenchant-greens migration's rows to the table
(`wowhead-item-pooled` where the chance is the item's pooled rate, else the creature's own); they emit no
statement.  The SQL migration holds an `UPDATE ... SET Chance` per (Item, Chance) group and chunked
`DELETE ... (Entry, Item) IN (...)` statements, both guarded by `Chance >= 100` and idempotent.  The table
columns are `Entry ItemType Item Chance|drop source count outof`; `source` is `wowhead-npc`, `wowhead-item`,
`wowhead-npc-unsampled`, `wowhead-npc-absent`, `wowhead-item-absent` or `wowhead-item-pooled`.  The tests are
`tests/loot-reconcile.sh` (fixture pages, a fake fetcher; run by `tests/selftest.sh`).

Currency rows (ItemType 2, Item = CurrencyID) are reconciled with `--item-type 2` on `rows`, `fetch` and
`reconcile` (npc pages only; Wowhead's currency pages have no dropped-by listview).  From the NPC page's
`drop-currency` listview: listed at >= 90% of kills keeps 100 (`wowhead-npc`); listed below 90% gets
`100*count/outof` (4 significant figures, floor 0.0001, `wowhead-npc`); listed with count 0 (Wowhead's
unconfirmedDrop, whatever its `outof`) drops (`wowhead-npc-unconfirmed`); listed with a count but `outof` 0 keeps 100
(`wowhead-npc-unsampled`, counted apart in the summary for review); a page with a `drops` or `drop-currency`
listview not listing the currency drops (`wowhead-npc-absent`); an empty or listview-less page drops
(`wowhead-npc-nodata`).  `--merge-tsv` writes the verdicts into the existing `--out-tsv` without touching its
other rows (an equal key is replaced), so the currency verdicts join the ItemType 0 table:

```
loot-reconcile fetch --item-type 2 --sql A.sql --sql B.sql [--pace 8]
loot-reconcile reconcile --item-type 2 --merge-tsv --sql A.sql --sql B.sql \
    --out-tsv tools/tdb-port/loot_chance_reconciled.tsv \
    --out-sql local_sql_fixes/world/<id>_world_lorewalker_port_currency_loot_chance_100.sql [--names]
```

`entries` looks currency rows up in the same table; while the table holds no ItemType 2 row, a currency row
absent from it is kept, so the filter stays inert until the verdicts are merged.

Every statement is idempotent: each `INSERT` is preceded by an exact-key `DELETE` of exactly the rows
it inserts, and each `UPDATE … JOIN` is a no-op on a second apply.  `entries plan` prints the counts and
the drop reasons *without writing anything*; `entries emit` refuses to write under
`local_sql_fixes/` unless every assertion holds (block membership, no key both dropped and inserted,
every inserted row counted, no `DELETE` outside the inserted key set).

### Creature templates for entries we have no template for (`--template-spawns`)

A spawn whose entry has no `creature_template` row is skipped by the engine (and by the spawn port), so
`entries` also ports the **templates** themselves.  Run first in the emitted file (before the flag
`UPDATE`s and the content tables, so every `AIName`/`npcflag`/`LootID` step and every `smart_scripts`
`action_creature` check sees them).

* **Which entries.** `--template-spawns placed` (default): entries our `creature` table already spawns in the
  ported block and that have no `creature_template`.  `--template-spawns mine`: also every entry the *mine*
  spawns on the maps - the rows the spawn port dropped for want of a template.  `entries plan` prints the
  counts, including `entry_too_large` (above `0x7FFFFF`: a creature guid packs the entry into 23 bits, so
  those spawns can never load) and `no_template_in_mine`.  A `mine`-mode file is only useful applied **before** the spawn port is re-run.
  An existing template row is never touched.
* **Tables.** `creature_template` and its per-entry children, parents first: `_difficulty` (every
  DifficultyID the mine has), `_model`, `_addon`, `creature_equip_template`, `_movement`, `_resistance`,
  `_spell`, `_sparring`, `_gossip`, `_locale`.  Columns are the intersection of the two schemas
  (`information_schema.COLUMNS`); a column only we have is omitted from the `INSERT` (it takes our
  `DEFAULT`), a mine-only column is dropped, and `entries plan` lists both per table.  The key is our
  primary key (`information_schema.STATISTICS`; the mine's must agree), highest `VerifiedBuild` wins.
* **Drops (the whole entry, all its template rows; its spawns stay template-less)**, counted by reason:
  `faction_invalid` (`FactionTemplate` DB2 + hotfixes, `CheckCreatureTemplate`), `no_model` (no
  `creature_template_model` row left after its `CreatureDisplayInfo` check, `LoadCreatureTemplateModels`),
  `no_template_in_mine`, `entry_too_large`.  A placed entry that loses its template also loses its content
  rows (`kept_entries_without_template`).
* **Re-homing the large entries (`--remap-large-entries MIN_SPAWNS`; opt-in).** The mine's private
  copies of retail NPCs sit at 9,000,xxx / 9,100,xxx.  With the flag, an over-limit entry that has **>= MIN_SPAWNS**
  mine spawns on the selected maps is remapped instead of dropped: `9000000..9099999 -> 8200000..` and
  `9100000..9188607 -> 8300000..` (`new = old - 9000000 + 8200000`, `new = old - 9100000 + 8300000`; every result is
  <= `0x7FFFFF`; any other over-limit entry, e.g. 9,500,000 or 19,554,000, is not remappable and stays
  `entry_too_large`).  Entries below MIN_SPAWNS keep the `entry_too_large` drop.  The `creature_template` row and
  every child row above are emitted under the new entry, and `KillCredit1/2` naming a remapped sibling follow it
  (cleared if that sibling is not ported).  The same value must be passed to the delta spawn port
  (`plan|check|emit --only-entries-from-template-sql FILE --remap-large-entries N`), which rewrites the spawns'
  `id`.  Both migration headers state the rule, MIN_SPAWNS and the old->new pairs; `entries plan` and the delta
  `plan` print `entries_remapped` and the pairs.  **Collision guard:** the run refuses (naming the ids) if any
  target is already a `creature_template` entry in the mine or in our world db.  Without the flag, over-limit entries are dropped.
  Not handled: a `smart_scripts` row of a placed entry that names a remapped entry (those entries carry no content
  rows here).
* **Only the remapped entries (`--content-entries remapped`; opt-in, default `all` = every placed entry).**
  Needs `--remap-large-entries` and `--skip-smart-scripts` (a usage error otherwise; the smart_scripts of a remapped
  entry are not ported).  The file then carries only the remap set: templates are created for the remapped entries
  alone (no template for any other template-less entry) and no live (already ported) entry gets any content row.
  **The remapped entries do get content rows**: `creature_loot_template`, `npc_vendor`, `creature_queststarter`
  and `creature_text` are fetched from the mine by the old id, keyed by the new fork id (staged copies are
  re-keyed like the templates), and pass the same per-table drop checks as `all`; the template flag UPDATEs
  (`npcflag`, `LootID`) follow them.  The header states `--content-entries remapped`.
* **Row drops**: `model_display_missing`, `gossip_menu_missing` (our `gossip_menu`), `spell_missing` /
  `spell_index_invalid`, `resistance_school_invalid`, `sparring_invalid`, `movement_invalid`,
  `equip_id_zero` / `equip_item_missing` / `equip_appearance_unverified` (the loader also checks item
  appearances and inventory types, which this tool cannot see - a row it cannot verify is dropped, and the
  spawn port then falls back to equipment 0).
* **Repairs instead of drops**: what `CheckCreatureTemplate`/`LoadCreatureTemplateAddons`/`...Difficulty` would
  fix in memory *and log* is written pre-fixed (`unit_class`, `dmgschool`, `speed_walk`/`speed_run`, `type`,
  `family`, `VehicleId`, `MovementType`, `RequiredExpansion`, `VignetteID`, the `flags_extra`/`unit_flags*`
  masks, `KillCredit1/2` naming no ported or existing creature, `HealthScalingExpansion`, `GoldMax`, addon
  mount/state/anim/emote/animkit/aura fields).  Counted as `repaired` in the plan.
  Also repaired (counted as `spellclick_flag`, `PickPocketLootID`, `SkinLootID`, `LootID`; template-new rows
  only, never an existing template): `UNIT_NPC_FLAG_SPELLCLICK` (`0x1000000`, `creature_template.npcflag`) with no
  `npc_spellclick_spells` row of ours (`ObjectMgr::LoadNPCSpellClickSpells` clears it and logs) is cleared;
  a `creature_template_difficulty` `PickPocketLootID` / `SkinLootID` naming no row of our
  `pickpocketing_loot_template` / `skinning_loot_template` (`LoadLootTemplates_Pickpocketing/_Skinning`
  `ReportNonExistingId`) and a `LootID` naming neither a `creature_loot_template` row of ours nor one this file
  ports (`LoadLootTemplates_Creature`) is written as 0 (the step-6 `LootID = Entry` UPDATE still fills the last
  for an entry whose loot is ported).  This file ports no spellclick / skinning / pickpocketing rows.
* **Flags.** A template-new entry ships `AIName = ''` and `ScriptName = ''` when no compiled
  script of ours uses the name; the existing step-6 `UPDATE`s (which come after the template `INSERT`s) then set
  `AIName = 'SmartAI'`, `npcflag |= 2/128` and `LootID` for the entries whose content is ported, exactly as for
  an existing template.  An `AIName` that is not ported-with-scripts is never left behind.
* **Not ported** (named so nobody assumes): `creature_onkill_reputation`, `creature_questender`,
  `creature_summoned_data`; aura *durations* of `creature_template_addon.auras` (the loader drops timed auras
  and logs; only unknown / duplicate spell ids are filtered here).
* **Idempotence** is asserted before writing, as for the other tables: `check()` requires each staged
  `_ent_t_*` table to hold exactly the planned key set (the `DELETE` is written from that same set, so the
  `INSERT` re-inserts exactly the rows deleted), no child without a ported parent, every repair present in
  the staged row, and no content for a dropped template.

## The delta pack (`--only-entries-from-template-sql`)

The applied spawn packs dropped every mine row whose entry had no `creature_template` in our DB.  Once
`entries emit --template-spawns mine` ships templates for the portable entries, those spawns must land too,
**without touching the applied packs or their guids**.  `plan` / `check` / `emit` take
`--only-entries-from-template-sql FILE` (the template migration) and `--maps A,B,...`:

* the file is executed into a scratch database (`tdbport_delta`, dropped after) of the mine, cloned from the
  mine's own schema; its `creature_template` entries are the **only** entries considered, and they count as
  templated for the template filter and for every normalisation that reads a template (`curHealthPct`,
  feign death, `equipment_id`, `modelid`).  Every other filter is unchanged (origin rows, entry+position
  already spawned by us - including the applied packs - intra-set duplicates, entry above 0x7FFFFF).
* **one file for all maps**: consecutive per-map blocks inside one range, `DELETE`s that name exactly that range
  (`creature`, and `creature_addon` when there are addon rows), `creature_addon` rows included.
* **fresh block**: base = 1 + max(live `creature` guid >= 99 000 000, every `creature` block any
  `local_sql_fixes/world/*.sql` declares).  `--base` overrides it; the run refuses a block that overlaps a declared
  block or any live row.  Plan the delta **before** applying it (a later plan sees its own spawns as "already spawned").
* **guid scope per map**: `hi+low` for the six packs that used it (1642 1643 1220 1116 2222 870), `hi` for the pilot
  maps (2444 2601); `--low-maps` overrides.  A delta must use its map's pack scope.
* `check` runs the same 23 assertions per map plus the block checks; `emit` also asserts on the written text that
  every `DELETE` is exactly the block and only `creature`/`creature_addon` are written.
* the header records the template file, the entry list, per-map counts and excluded reasons (already templated, entry
  above 0x7FFFFF, no template in the mine, origin, already spawned, dupes), the normalisation counts and the block.

The full recipe (templates first, then the delta; **template migration id < delta migration id**):

```bash
M=1642,1643,1220,1116,2222,870,2444,2601
tools/tdb-port/tdb-port entries emit --maps $M --template-spawns mine --out /tmp/templates.sql --label "Delta templates"
tools/tdb-port/tdb-port plan --maps $M --only-entries-from-template-sql /tmp/templates.sql      # counts per map
tools/tdb-port/tdb-port emit --maps $M --only-entries-from-template-sql /tmp/templates.sql \
    --out /tmp/delta_spawns.sql --label "Delta"
# install: sql-migration `next` twice -> templates.sql gets the lower id, delta_spawns.sql the higher one
```

### `smart_scripts`: the core's load-time validator, ported (`--skip-smart-scripts` opts out)

The mine's `smart_scripts` rows are written for a different validator, so the tool applies the core's own
rules:

* **the item store is not `item_template`.** `ObjectMgr::LoadItemTemplates` (ObjectMgr.cpp:3358) builds
  `GetItemTemplate`'s store from the client's `ItemSparse` DB2 **and drops every id `Item` does not
  also have** (an id in `Item.db2` but absent from `ItemSparse.db2` logs `Table 'creature_loot_template'
  Entry N Item M: item does not exist - skipped`). The filter is `Item ∩ ItemSparse` (plus the `hotfixes`
  merge).
* **a `link` must name a `SMART_EVENT_LINK` row.** `SmartAIMgr::LoadSmartAIFromDB`
  (SmartScriptMgr.cpp:435-449) logs `Link Event N not found or invalid` for every row whose `link`
  does not name a row of its own `(entryorguid, source_type)` group with `event_type = 61`
  (`FindLinkedEvent`), and `Link Source Event not found` for a LINK row with no source. The port prunes
  both directions to a fixed point (counters `link_dangling`, `link_orphan`); those rows are dead anyway,
  because `SmartScript::ProcessAction` logs and skips an unresolvable link at runtime.

The core's other load-time rules are ported too.  `entries` emits
`smart_scripts` **by default** (`--skip-smart-scripts` is the opt-in to leave them out); each row goes through
`EntryPort._sai_ok`, a transcription of `SmartAIMgr::LoadSmartAIFromDB` / `IsTargetValid` / `IsEventValid` /
`IsActionValid` (SmartScriptMgr.cpp:105-450, :556, :1219, :1630-2600), and the drops are named counters in the
plan report:

* **event/script gates** (`IsEventValid` :1219-1250): `event_type_mask` (`SmartAIEventMask[type] &
  SmartAITypeMask[source_type]`, both tables copied from SmartScriptMgr.h:1506-1612 *by position* - the core
  indexes by position and its rows 49/50 are swapped against the enum; timed actionlists, type 9, are exempt),
  `event_type_invalid`, `action_type_invalid`, `event_phase_mask`, `event_flags_invalid`,
  `deprecated_event_flags` (`SMART_EVENT_FLAGS_DEPRECATED`), `link_self`, `event_unused`,
  `event_actionlist_waits`, `minmax_invalid` (`IsMinMaxValid`, max < min, per event's param pairs),
  `event_spell`, `killedmonster_position_target` (:1951), `cast_wait_for_hit` (`SMARTCAST_WAIT_FOR_HIT` without
  `ACTIONLIST_WAITS`, :1789/:1818/:1846), `action_emote`, `action_sound`, plus the earlier reference checks
  (`action_spell`, `action_creature`, `action_text`, ...).
* **helper-store nags** (`LoadHelperStores` :2650, the same `SpellEffect.db2` + `hotfixes.spell_effect` merge as
  the spell set): `summon_spell_exists` (:1910), `summon_go_spell_exists` (:1985), `create_item_spell_exists`
  (:2006) - the core logs these and still runs the row, so they are dropped.
* **missing repeat** (:371-410) is *fixed*, not dropped: the core ORs `SMART_EVENT_FLAG_NOT_REPEATABLE` into the
  row in memory and logs an ERROR, so the emitted row carries the flag (`repeat_flag_added`).
* **kill credit**: a `SMART_ACTION_CALL_KILLEDMONSTER` (:1941, the nag at :1946)
  whose creature has a `SPELL_EFFECT_KILL_CREDIT`/`KILL_CREDIT2` spell is **converted** to `SMART_ACTION_CAST`
  (spell = the lowest id whose kill-credit effect has `ImplicitTarget[0]` != `TARGET_UNIT_CASTER` and no
  caster-target kill-credit effect, `castFlags` = `SMARTCAST_TRIGGERED`, other params 0, event and target
  untouched; `killcredit_converted`); with no such spell the row is **kept unchanged** (`killcredit_kept_nag`:
  the core still runs it and gives the credit), so each logs one accepted `Kill Credit: There is a killcredit
  spell` ERROR - the acceptance's 0 excludes exactly these.  A
  `SMART_ACTION_CAST` whose spell has a kill-credit effect with TargetA == `TARGET_UNIT_CASTER` is dropped
  (`killcredit_caster_target`, :1773 - only CAST has that check; SELF_CAST/INVOKER_CAST/CROSS_CAST do not),
  applied after the conversion so converted rows are checked too.
* **link graph** (`link_dangling` / `link_orphan`, above).
* The "unused param" checks (`CheckUnused*Params`) only `WARN`, so they are not ported.

Row rewrites (target guid remap, repeat flag, kill-credit -> cast) are one per-key column map
(`EntryPort.sai_rewrite`, columns `SAI_REWRITE_COLS`); staging applies it and `check()` asserts every rewritten
column reached `_ent_sai` and that no `CALL_KILLEDMONSTER`-with-killcredit or caster-target `CAST` survived.

**Convergence loop** for rules not ported (or a core newer than this table): boot, then
`tdb-port entries drop-keys-from-log LOG` (greps `SmartAIMgr ... Entry N SourceType S ... Event E` lines of a
worldserver DBErrors/Server log, looks the event id up in the mine and prints every matching
`entryorguid source_type id link`), feed the file back with `entries emit --drop-keys FILE` (dropped as
`drop_keys`, before link pruning), repeat until the log has no `SmartAIMgr` ERROR line (2-3 boots).

## Verification of the tool itself

* `tools/tdb-port/tests/selftest.sh` — the pure half (dump reshaping, quoting, the block arithmetic in
  the generated header, the smart_scripts validator, and the template step against a fake mine/live).
  Run it with `tools/tdb-port/tests/selftest.sh`; it ends `selftest: OK`.
* `tools/tdb-port/tdb-port verify --map 2444` — rebuilds the plan and diffs it against the pilot's own
  frozen tables (`_newc`/`_newa`, still in the mine) column by column.  **This is only a check because
  the plan's "already spawned by us" exclusion counts our *pre-existing* rows** (`guid <
  PORT_GUID_MIN`), not the custom-guid blocks a previous port added: the pilot is live, so a filter that counted block guids would drop all 37 262 rows and report a vacuous
  `diff_vs_pilot: {}` over 0 rows.  Expected: `diff_vs_pilot: {}`,
  i.e. all 28 `creature` columns × 37 262 rows and all 15 `creature_addon` columns × 4 341 rows
  identical, and the same derivation counts (115/139/408/324 → 37 262).  Also expects that
  `emit`'s output loads to the same rows as the shipped
  `local_sql_fixes/world/2026_10_03_03_world_dragon_isles_spawn_pack.sql`.

## Traps this encodes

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
6. **A reference set must be the store the engine actually reads.**  The item store is
   `ItemSparse ∩ Item` (both DB2), *not* `item_template`; a spawn's `modelid` and a `creature_addon.mount`
   are DB2 display stores; a vendor's `ExtendedCost`/`PlayerConditionID` are DB2 + `hotfixes`.  Using a
   broader SQL source leaves rows the server then skips with an ERROR (an item present in `Item.db2`
   alone).
7. **`Db.rows` returns strings.**  Intersecting one of its columns with a set of `int` is *silently*
   empty, and an empty reference store zeroes every row checked against it.  Convert at the boundary, and prefer an assertion that the loaded
   set is non-empty when the input set is.
8. **The mine's dump writes `(NULL)` as text.**  `npc_vendor.BonusListIDs` is a `mediumtext` holding
   either SQL `NULL`, the empty string, or the literal six-character string `(NULL)`; a
   `IS NULL OR = ''` test therefore reads ordinary rows as "has a bonus list".  Match on *content* (`REGEXP '[0-9]'`), and validate the ids against
   the core's own oracle (`ItemBonusMgr::GetItemBonuses` = the `ParentItemBonusListID` set of
   `ItemBonus.db2`), because the core ignores a vendor row only when one of its bonus lists resolves
   empty (`ObjectMgr.cpp:9936-9942`) - it does not refuse a row for having one.
9. **`creature_text` carries raw enum sentinels the engine silently resets.**  `CreatureTextMgr`
   (`:90-129`) resets `SoundPlayType >= SoundKitPlayType::Max` (2), `TextRange > TEXT_RANGE_PERSONAL` (5),
   `Type >= MAX_CHAT_MSG_TYPE` (0x45) and a `Language` the `Languages` store does not have, and *keeps*
   the row - so a port that copies the raw TDB values produces an ERROR line per row.  Write the engine's own reset
   value, and read those columns in the row projection, or the rewrite silently never runs.
10. **A loot group's explicit chances must total <= 101 %.**  `LootMgr.cpp:576-586` logs per group, and
   the grouping condition is `groupid > 0 && type != Reference` (`LootTemplate::AddEntry`,
   `LootMgr.cpp:623`): grouping every row by `(Entry, GroupId)` instead flags groups the boot does not
   complain about.
11. **Mirror *every* in-memory repair the loaders do, not only the ones a map has hit.**  `ObjectMgr.cpp:2431` masks
   `unit_flags3` with `UNIT_FLAG3_ALLOWED` (0x014DE0B6) and `LoadCreatureAddons` zeroes
   `standState >= 10`, `animTier >= 5` and `sheathState >= 3` - each an ERROR line per row.
