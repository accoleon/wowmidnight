# BalticCore-12.1.0.69587 — reference findings (a Windows repack; the SQL is a MySQL datadir)

**Requested:** 2026-10-03 — *"analyze BalticCore in third-party-cores, though it is a repack and doesn't
really contain source code. I'm interested in analyzing its SQL contents to see what SQL fixes it
contains that can be usable to our project (perhaps mount its sql data directories into a throwaway
mysql container for analysis?). Once findings are written up, git ignore it like the other
third-party-cores, unless i was mistaken."*
**Mine:** `third-party-cores/BalticCore-12.1.0.69587/` (~30 GB; `dbc/` 4.9 GB, `mmaps/` 17 GB, `maps/` 2.5 GB,
`UniServerZ/` 3.4 GB). It was **not** in `.gitignore` before this session — `git check-ignore` exit 1;
the rule is added by this change.
**Status:** analysed (read-only). Nothing copied into `trinitycore/`; nothing of ours edited except
`.gitignore` and this file. The mounted copy lives in `/var/tmp/baltic-datadir/` and the analysis
container `baltic-mysql` — both are torn down by §7.

**Evidence convention.** Every number below was read in this session: either from the repack's files
or from SQL run against a *copy* of its datadir mounted in `mysql:8.2`, compared against the **live**
`wowmidnight-db` (the `world` DB is `TDB 1210.26091`, server `3777a6cf`/`12.1.0.69933`). Anything that
is judgement rather than a read fact is marked `[INFERENCE]`.

---

## 1. What the repack ships — and what it does not

A turnkey Windows server: `worldserver.exe` (24.8 MB, `TrinityCore rev. unknown ... (Archived branch)`
— a fork with the revision string stripped), `bnetserver.exe`, the extractor/assembler tools, their
`.pdb`s, `dbc/`, `maps/`, `vmaps/`, `mmaps/` (~25 GB), a portable WAMP (`UniServerZ/`, MySQL 8.2.0),
SQLyog, and the BlizzCMS installer.

- **No source tree.** `worldserver.exe` is the only artifact of the fork's code.
- **No SQL update files.** `find … -iname '*.sql'` outside the WAMP's own tooling returns only
  phpMyAdmin's `create_tables.sql` and **`UniServerZ/www/install/SQL/fusion_final_full.sql`** (588 KB —
  the BlizzCMS/fusiongen schema, not game SQL).
- **The one real SQL payload is a MySQL datadir**: `UniServerZ/core/mysql/data/` (2.8 GB), created by
  **mysqld 8.2.0 on Windows** (`mysql.err`, first start 2026-02-27), last shut down cleanly.
- The fork's `worldserver.conf` sets **`Updates.EnableDatabases = 0`** and
  `Updates.AutoSetup = 0`: the repack ships a *prebuilt* DB and **the DB updater is switched off**.
  The `updates` tables below are therefore a *historical record*, not a manifest of what the author ran.
  Connection strings are `root;admin` (`WorldDatabaseInfo`/`HotfixDatabaseInfo`); `DBC.Locale = 2` (frFR).

So "its SQL contents" = the five game/CMS databases inside that datadir. Analysed by mounting it (§3).

## 2. The databases

| db | tables | size (dir) | what it is |
|---|---|---|---|
| `world` | 253 | 1.6 GB | TDB **RetailCore** snapshot |
| `hotfixes` | 482 | 714 MB | hotfix override tables |
| `characters` | 150 | 38 MB | repack defaults: 34 characters, 1 guild |
| `auth` | 48 | 5.5 MB | repack defaults: 2 accounts, 1 realm |
| `fusiongen` | 49 | 15 MB | BlizzCMS website schema |
| `phpmyadmin`, `mysql`, `sys`, `performance_schema` | — | — | tooling |

`world.version` = `TrinityCore rev. unknown … (Archived branch)` / `core_revision = unknown` /
**`db_version = TDB RetailCore`** / `cache_id = 22111`. Max `VerifiedBuild` in the world data is
**69497** (ours: 69933). Server.log confirms a clean run (0-byte `DBErrors.log`) on 2025-09-05.

## 3. Mounting the datadir (the recipe, with the four traps)

This is the reusable part — none of it is obvious, and three of the four failure modes are silent-ish.

```bash
src=third-party-cores/BalticCore-12.1.0.69587/UniServerZ/core/mysql/data
cp -a "$src" /var/tmp/baltic-datadir                 # btrfs reflink: instant, 2.8 GB apparent
docker run -d --name baltic-mysql \
  -v /var/tmp/baltic-datadir:/var/lib/mysql \
  -p 127.0.0.1:33123:3306 mysql:8.2 \
  --skip-log-bin --lower-case-table-names=1 \
  --innodb-buffer-pool-size=512M --skip-ssl --mysqlx=0 --skip-grant-tables
docker exec baltic-mysql mysql -uroot -Be "show databases"
```

1. **Use `mysql:8.2`** (the datadir's own version, per `mysql.err`). `mysql:8.0` is our live image,
   and MySQL does not support downgrading a data dictionary — `[INFERENCE]` 8.0 would refuse this
   datadir; the 8.2 image removes the question.
2. **Pass `--lower-case-table-names=1`.** The datadir was created on Windows with LCTN=1, and MySQL
   requires the server's LCTN to match the one the dictionary was built with. `[INFERENCE]` omitting
   it aborts startup; this run never tested the mismatch.
3. **Run the container as root and let the entrypoint chown.** The copied files are owned by **uid 999
   (mysql)**, not by the host user, and the host user cannot `chown` them. Running with
   `--user $(id -u)` fails with `InnoDB: The innodb_system data file 'ibdata1' must be writable`.
4. **`root` has a password** (`admin`, per their conf) — but `--skip-grant-tables` is simpler for a
   read-only dig and avoids touching the repack's credentials.

## 4. Findings vs our live DB

### 4.1 `world` — a TDB **RetailCore** snapshot with the updater off, plus machine-merged extras

**The ledger is historical.** `world.updates` holds **6 821** rows (ours: 137); every name matches
`YYYY_MM_DD_NN_world*.sql` and the newest is **`2022_12_19_03_world.sql`**. The `timestamp` column is
**not** the repack's build date — it spans `2015-03-21 … 2022-12-19`, i.e. the *original TDB build
history* carried in the dump. `world.updates_include` has 6 rows: `$/sql/custom/world` (RELEASED),
`$/sql/updates/world` (RELEASED) **plus the archived `$/sql/old/{6.x,7,8.x,9.x}/world`** (ours: 2 rows).
No update name or timestamp is newer than Dec 2022 → **the ledger records nothing the author changed**,
consistent with `Updates.EnableDatabases = 0`.

**Schema: theirs is the older side, with two fork extras.** Of 255 world tables, exactly **13 differ**
in column definition and 9 in indexes:

| table | delta |
|---|---|
| `creature_loot_template` | they have a legacy **`Reference`** column; we don't |
| `areatrigger_create_properties` | **we have 7 columns they lack** (`PositionalSoundKitId`, `Roll`, `Pitch`, `Yaw`, `TargetRoll`, `TargetPitch`, `TargetYaw`) |
| `playerchoice` | they have **`ForceDontShowChoicesAsList`** (not in our tree's `sql/`) |
| `scene_template` | they have **`RTComment`** (not in our tree's `sql/`) |
| `creature_text.Language` | `tinyint` vs our `tinyint unsigned` |
| `creature_quest{starter,ender}`, `gameobject_quest{starter,ender}` | index-only differences |
| `smart_scripts`, `vw_smart_scripts_with_labels`, `_retpos`, `instance_event_summoned`, `player_factionchange_items`, `spell_scripts`, `ui_map_quests`, `ui_map_quest_lines` | tables only one side has (below) |

Tables **only they** have: `player_factionchange_items` (3 550 rows), `spell_scripts` (68),
`ui_map_quests` (3), `ui_map_quest_lines` (1 074) — all **legacy/fork leftovers**: none of the four
names appears anywhere in our `trinitycore/src/` *or* `trinitycore/sql/`, so our binary has no reader
for them. `ui_map_quests`/`ui_map_quest_lines` (plural) sit *beside* the singular
`ui_map_quest`/`ui_map_quest_line` that our core actually loads. Tables **only we** have:
`_retpos` and `instance_event_summoned` (both ours). **Verdict: not portable** — no reader, and the
fork columns (`ForceDontShowChoicesAsList`, `RTComment`) are C++ features, not data.

> **Correction, 2026-10-03 (later the same day; `coreretail6-trinitycore-findings.md`).** Two evidence
> lines above are wrong, the verdict is not. (1) The repack's *core* is stock upstream TrinityCore
> master — `coreretail6/TrinityCore`'s `master` is byte-identical to upstream, so
> `ForceDontShowChoicesAsList` / `RTComment` are **not** C++ features of a fork; they are payload of the
> shipped TDB dump (both appear as `CREATE TABLE` lines inside the release's `world.sql`). (2)
> `ForceDontShowChoicesAsList` and `player_factionchange_items` **do** exist upstream, in `sql/old/…`
> (archived, never applied by the updater) — our `bots` branch prunes `sql/old`, which is why the
> working-tree grep missed them. "Not portable" still holds: nothing the updater applies creates those
> columns/tables, and our core has no reader for them.
> (3) The map labels in §4.1 are heuristic guesses; four are wrong, per the client's `Map.db2`:
> **2444 = Dragon Isles** (Dragonflight, `ExpansionID 9`), not Isle of Dorn; **2222 = The Shadowlands**
> (SL), not Argus; **1643 = Kul Tiras** (BfA), not Tiragarde Sound; **1220 = Broken Isles** (Legion), not
> Suramar. 1116 = Draenor, 870 = Pandaria, 2601 = Khaz Algar, 2552 = Khaz Algar (Surface), 1642 = Zandalar
> are right. The deltas themselves stand.

**Content: the same current-build template rows, plus a much larger spawn layer.**
The template tables carry our schema (no column diff) and comparable counts — `creature_template`
231 125 vs our 227 633, `gameobject_template` 89 960 vs 83 006 — and `creature_template` is dominated
by the same build: 222 552 rows at `VerifiedBuild 69497` (ours 222 576); their extra 3 492 templates
are old-build leftovers (15 595: 3 559, 42 488: 231, …). `quest_template` likewise: 34 913 at 69497
(ours 35 012).

What *is* genuinely larger is the **spawn** table and the tables fed from it:

| table | baltic | ours | note |
|---|---:|---:|---|
| `creature` | 694 399 | 262 654 | **284 921 rows have `guid ≥ 100 000 000`; ours has 0** |
| `creature_loot_template` | 3 084 290 | 311 417 | |
| `smart_scripts` | 802 049 | 55 319 | |
| `npc_vendor` | 170 098 | 49 887 | 138 064 of theirs are `VerifiedBuild = 0` legacy rows (ours 30 460) |
| `gameobject_loot_template` | 124 437 | 18 793 | |
| `quest_template_addon` | 104 806 | 15 616 | theirs has more addon rows than it has quests → legacy fan-out |
| `conditions` | 30 058 | 17 417 | |
| `gossip_menu_option` | 14 270 | 9 792 | |
| `creature_queststarter` | 27 785 | 12 815 | |

The spawn surplus is not spread evenly — it is a **second spawn set merged in with a high guid
space**, on top of a base that matches ours on the classic continents:

| map (identified by its top creatures) | theirs low-guid (`<1e8`) | theirs high-guid (`≥1e8`) | ours |
|---|---:|---:|---:|
| 0 Eastern Kingdoms | 53 192 | 21 699 | 54 553 |
| 1 Kalimdor | 54 926 | 6 942 | 55 273 |
| 530 Outland | 30 433 | 372 | 30 969 |
| 571 Northrend | 35 154 | 218 | 35 766 |
| 1116 Draenor / Shadowmoon (WoD) | 38 495 | 8 131 | **1 361** |
| 2222 Argus (Legion) | 37 727 | 7 458 | **893** |
| 2444 Isle of Dorn (TWW) | 386 | 38 248 | **2 837** |
| 1643 Tiragarde Sound (BfA) | 4 020 | 31 816 | **2 595** |
| 1642 Zandalar (BfA) | 2 259 | 31 340 | **3** |
| 2601 Khaz Algar (TWW) | 14 | 12 132 | **43** |
| 1220 Suramar (Legion) | 24 948 | 8 241 | 868 |
| 870 Pandaria | 34 084 | 2 758 | 552 |

`[INFERENCE]` Our own `creature` set is not obviously pristine either: its largest guid is exactly
**99 000 001** and no row reaches 1e8, so part of this gap may be the shape our own import/trim step
leaves rather than content only the mine has. Before attributing the shortfall to the mine, count the
TDB 1210 base itself (`tdb/TDB_full_world_1210.26091_2026_09_09.sql`) in a scratch MySQL — this run
did not (every text-level counter tried against the 591 MB dump disagreed with the loaded DB).

By era, `creature` rows: vanilla/TBC/WotLK 202 936 vs 176 561; Pandaria/WoD 47 903 vs 3 095;
WoD/Legion 94 792 vs 5 993; BfA 80 250 vs 3 721; TWW 82 670 vs 7 628. `[INFERENCE]` The high-guid
set is a machine-imported spawn pack (the huge `guid` numbers are not TDB's `1…99 000 000` range and
41 % of all spawns sit in it); *where* it came from is not recorded anywhere in the repack. Validate
against the target build before trusting positions.

**Locale.** Their DB is a full multilingual load for `DBC.Locale = 2` (frFR): Server.log
"Loaded 203 611 creature locale strings / 89 634 gameobject_template_locale / 48 459 Quest Template
locale" and `gossip_menu_option_locale` has frFR 14 180, ruRU 14 178, deDE 9 430. Our live DB is
enUS and carries only singletons in those tables. **Portable data if we ever want localization**, of
no use to an enUS server.

### 4.2 `hotfixes` — richer counts, but *only* because it accumulated 16 client builds

Every "they have far more" hotfix table resolves to **stale rows from older builds, not newer
content**. Filtered to the build both DBs share (69497) the counts are **identical**:

| table | baltic total | baltic @69497 | ours total (=@69497) |
|---|---:|---:|---:|
| `item_sparse` | 7 985 | **563** | 563 |
| `lfg_dungeons` | 1 899 | **38** | 38 |
| `phase` | 7 139 | **7** | 7 |
| `content_tuning` | 70 | **3** | 3 |
| `spell_item_enchantment` | 1 241 | **38** | 38 |
| `item_bonus_tree_node` | 498 | **7** | 7 |

`item_sparse` by `VerifiedBuild`: theirs holds generations 54673, 56647, 57534, 58238, 59000, 59888,
60822, 61609, 62493, 63906, 65299, 65727, 65893, 67186, 68974 **and** 69497 — a DB carried across
client builds without pruning. `hotfix_data` 152 845 vs our 21 985 and `hotfix_blob` 114 009 vs our
81 063 are the same story. Both DBs carry all 11 locales. **Verdict: nothing to port** — an import of
their extra rows would *add* dead rows for a client we do not run.

### 4.3 `characters`, `auth`, `fusiongen` — not a mine

Repack defaults only: 34 characters, 1 guild, 2 accounts (no GM accounts of interest — the "Account
Creation" note tells the *user* to create their own), 1 realm. `fusiongen` is the BlizzCMS website
schema (`www/install/SQL/fusion_final_full.sql`), unrelated to the game DB.

## 5. Verdicts

| candidate | rows | verdict |
|---|---|---|
| Stale hotfix rows (54673…68974) | ~7 k+ per table | **not usable** — dead rows for old client builds; current-build counts already match ours |
| Legacy/fork tables (`player_factionchange_items`, `spell_scripts`, `ui_map_quests`, `ui_map_quest_lines`) | 4 695 | **not portable** — no reader in our binary or `trinitycore/sql/` |
| Fork columns (`playerchoice.ForceDontShowChoicesAsList`, `scene_template.RTComment`) | 2 columns | **not portable** — needs C++ that does not exist in our tree; useful only as a pointer that this fork ships them |
| Locale strings (frFR/deDE/ruRU …) | ~200 k | **portable data**, but only if we localize; enUS server → no value |
| High-guid imported spawn set | 284 921 `creature` rows | **needs validation** — identical `creature`/`creature_template` schema, unknown provenance, positions must be checked against build 69933 |
| Low-guid spawn sets for WoD/Legion/BfA/TWW maps ours barely has (1116, 2222, 2440s, 1642/1643, 2601) | ~120 k | **needs validation** — same shape, but ours is the *newer* branch (69497 → 69933); diffs may be deliberate TDB trims |
| Loot/vendor/smart_script surpluses | ~3 M rows | **needs validation** — `npc_vendor` is largely `VerifiedBuild = 0` legacy data; our newer branch may have dropped it on purpose |

**Bottom line:** BalticCore is **not a source of ready SQL fixes.** It is a private-server DB carried
across 16 client builds, with a machine-merged spawn/loot import and the DB updater switched off, on a
schema that is one generation behind ours. The only concrete, low-risk value is *bulk content* for
maps our TDB 1210 is thin on (WoD/Legion/BfA/TWW outdoor spawns, loot, vendors) — which has to be
diffed row-by-row against our build, not applied wholesale.

## 6. Extraction recipes (if the content is ever mined)

Scope checks first (`table_schema`-qualified, run against the mounted copy):

```sql
-- how much of the import is on a map we actually care about
select map, sum(guid < 100000000) base_rows, sum(guid >= 100000000) imported_rows
from world.creature where map = <map> group by map;

-- is a hotfix table just multi-build accumulation? filter to the build you run
select VerifiedBuild, count(*) from hotfixes.<table> group by 1 order by 2 desc;
```

`mysqldump --no-create-info --skip-extended-insert --where='guid >= 100000000'
baltic-mysql world creature > /tmp/imported-spawns.sql` gets the merged set; every row then has to be
checked against our `creature_template`/map data before an update file is authored in the normal
`local_sql_fixes/world/` stream (`tools/sql-migration next`).

## 7. Teardown / re-mine

```bash
docker rm -f baltic-mysql
# mysqld ran as root, so it left root-owned files the host user cannot unlink - delete from a
# container as well (a plain `rm -rf` fails with "Permission denied" on every .ibd):
docker run --rm -v /var/tmp:/v alpine rm -rf /v/baltic-datadir
```

Both were removed after this analysis. To re-mine, repeat §3 — the repack's own datadir is untouched
(copies only), and `stack.sh rm`/`git clean` have no bearing on it beyond the `.gitignore` rule.
