# slice `sqlold` — EVIDENCE (docs/build-tooling.md, "Not implemented" item 0, DB half)

Branch `slice/sqlold`, commit **11779c0245** (`sql/old: drop the archived include rows and their
bookkeeping (docs/build-tooling.md item 0)`), 4 files, 100 insertions. Binary on the slice stack:
`TrinityCore rev. 35e787d8b5fb 2026-09-30 14:43:54 -0700 (bots branch)` — the migrations are pure SQL,
so the image's `worldserver` is the updater under test.

## Deliverable

```
sql/updates/auth/master/2026_09_30_01_auth_drop_sql_old_archives.sql           (id free, newest 2026_09_29_90_auth)
sql/updates/characters/master/2026_09_30_28_characters_drop_sql_old_archives.sql (newest 2026_09_30_27_characters_*)
sql/updates/hotfixes/master/2026_09_30_01_hotfixes_drop_sql_old_archives.sql    (newest 2026_09_26_00_hotfixes)
sql/updates/world/master/2026_09_30_08_world_drop_sql_old_archives.sql          (newest 2026_09_30_07_world_*)
```

Each is the same pair, with a header naming the counts it clears:

```sql
DELETE FROM `updates_include` WHERE `path` LIKE '$/sql/old/%';
DELETE FROM `updates` WHERE `state` = 'ARCHIVED';
```

Ids allocated with `tools/sql-migration/wow-sql-migration next --db <db> --stream tree --tree
stacks/active/sqlold/tree --stack sqlold --slug drop_sql_old_archives`.

## Slice defect that forced one-off containers

The stack's own worldserver binds the **root** tree over the container's sql dir
(`stacks/compose.slice.yml:75` → `/home/accoleon/wowmidnight/trinitycore/sql`, `read_only: true`), so
migrations in this worktree are invisible to it and `--sql` fails with
`mounted volume is marked read-only`. Every arm below therefore ran the image directly:

```
docker stop wow-sqlold-worldserver   # the arms own the clone's DB; two updaters must not race
mkdir -p stacks/active/sqlold/empty-sql-old     # 0 entries: hides sql/old
                                 # tree sql/old holds 20224 .sql files (the "files present" arm)

docker run --rm --name wow-sqlold-upd --network container:wow-sqlold-db --entrypoint worldserver \
  -v "$PWD/stacks/active/sqlold/configs:/configs:ro" \
  -v "$PWD/stacks/active/sqlold/tree/sql:/home/circleci/project/sql:ro" \
  -v "$PWD/stacks/active/sqlold/empty-sql-old:/home/circleci/project/sql/old:ro" \   # ARM D drops this line
  -v "$PWD/local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro" \
  -v "$PWD/local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro" \
  trinitycore/trinitycore:local \
  --update-databases-only -c /configs/worldserver.conf --config-dir /configs/bots.d > arm.out 2> arm.err
```

`> out 2> err` instead of `2>&1 | tee`: the two streams interleave mid-line (the first Arm A run with
`2>&1` printed `>> The filCleanup is disabled! …` and miscounted `is missing` as **11207** — one line
clobbered). `Cleanup is disabled!` goes to **stderr**, everything else to stdout.

## Row-count table (the slice's own DB, `./stack.sh db sqlold "…"`)

```
d	inc	arch            pristine (arm A: two boots, rows never cleaned)
world	7	9480            → unchanged after arm A (state query below)
characters	7	203
hotfixes	7	988
auth	7	537

after arm B (the migration applied):   world 0 0 · characters 0 0 · hotfixes 0 0 · auth 0 0
```

Arm A changed nothing: after the first negative-control boot, the second one repeated the *same* 28
include-dir warnings and the same `Containing 115 new and 9480 archived` line — so neither the 7
include rows nor the ARCHIVED rows had gone — and the state census after both boots still read
`world ARCHIVED 9480 / RELEASED 115`, `characters 203/50`, `hotfixes 988/2`, `auth 537/18`, with
`wow-sql-migration check` reporting `pending=0` (nothing was cleaned: all four runs logged
`Cleanup is disabled!`). The post-migration
`updates_include` is 2 rows per database, all `RELEASED` (`$/sql/updates/<db>`, `$/sql/custom/<db>`).

## Per-pattern counts (`grep -c` over out+err)

| pattern | arm A (rows present, files absent) | arm B (migration's own boot) | arm C (steady state) | arm D (files present) |
|---|---|---|---|---|
| `does not exist, skipped` | **28** | **28** | **0** | **0** |
| `is missing in your update directory now` | **11208** | **11208** | **0** | **0** |
| `Cleanup is disabled!` | **4** | **4** | **0** | **0** |
| `Applying update` | 0 | **4** | 0 | 0 |
| `WARN` / `ERROR` (whole boot) | — | — | 0 / 0 | 0 / 0 |

Whole-boot size: arm A `11262` stdout + `4` stderr; arm C and arm D are `26` lines (8 of them the
`Updating …` / `Containing …` pair).

## The `Containing … archived updates` oracle (verbatim)

Arm A/B (`<archived>` read at the **start** of the pass, `countArchivedUpdates`; `new` =
`countRecentUpdates` = applied **RELEASED** rows — the brief's "0 new" is not what this field means):

```
>> Auth database is up-to-date! Containing 18 new and 537 archived updates.
>> Character database is up-to-date! Containing 50 new and 203 archived updates.
>> World database is up-to-date! Containing 115 new and 9480 archived updates.
>> Hotfixes database is up-to-date! Containing 2 new and 988 archived updates.
```

Arm B, where the rows are still in memory while the files are gone (transition boot) — the four files
applied, each stating its own `1 query`, and the counts are the pre-migration ones:

```
>> Applying update "2026_09_30_01_auth_drop_sql_old_archives.sql" 'F3EC4B8'...
>> Applying update "2026_09_30_28_characters_drop_sql_old_archives.sql" '89F7A11'...
>> Applying update "2026_09_30_08_world_drop_sql_old_archives.sql" 'D3576D8'...
>> Applying update "2026_09_30_01_hotfixes_drop_sql_old_archives.sql" 'B1E1546'...
>> Applied 1 query. Containing 18 new and 537 archived updates.
>> Applied 1 query. Containing 50 new and 203 archived updates.
>> Applied 1 query. Containing 115 new and 9480 archived updates.
>> Applied 1 query. Containing 2 new and 988 archived updates.
```

Arm C and arm D (`archived` 9480/203/988/537 → **0**; `new` = 115/50/18/2 + the one new file each):

```
Updating Auth database...
>> Auth database is up-to-date! Containing 19 new and 0 archived updates.
Updating Character database...
>> Character database is up-to-date! Containing 51 new and 0 archived updates.
Updating World database...
>> World database is up-to-date! Containing 116 new and 0 archived updates.
Updating Hotfixes database...
>> Hotfixes database is up-to-date! Containing 3 new and 0 archived updates.
Using World DB: TDB 1210.26091
```

## The archive bookkeeping is 1:1 with the files (measured)

```
$ for db in world characters hotfixes auth; do … find trinitycore/sql/old/$e -path "*/$db/*.sql" …; done
world archive files under the 7 include dirs: 9480
characters archive files under the 7 include dirs: 203
hotfixes archive files under the 7 include dirs: 988
auth archive files under the 7 include dirs: 537
```

— the same numbers as the `state='ARCHIVED'` rows in each database, so `DELETE FROM updates WHERE
state='ARCHIVED'` removes exactly the record of `sql/old`'s files and nothing else.

## Raw excerpts

Arm A, first include warning + the count that follows each database:

```
Updating Auth database...
DBUpdater: Given update include directory "/home/circleci/project/sql/old/10.x/auth" does not exist, skipped!
… 7 per database, 28 total …
>> The file '2022_04_14_00_auth.sql' was applied to the database, but is missing in your update directory now!
…
>> Auth database is up-to-date! Containing 18 new and 537 archived updates.
```

```
Cleanup is disabled! There were 537 dirty files applied to your database, but they are now missing in your source directory!
Cleanup is disabled! There were 203 dirty files applied to your database, but they are now missing in your source directory!
Cleanup is disabled! There were 9480 dirty files applied to your database, but they are now missing in your source directory!
Cleanup is disabled! There were 988 dirty files applied to your database, but they are now missing in your source directory!
```

Arm C stderr is **empty** (`wc -l arm.err` → 0); its whole stdout is 26 lines and contains no
`sql.updates` warning at all.

## Why the two statements must ship together

`UpdateFetcher::ReceiveIncludedDirectories` (`:95`) builds the scan set from `updates_include` and
`GetFileList` (`:50`) then recurses into every listed directory with its `state`; `FillFileListRecursively`
(`:63`) inserts every `*.sql` it finds as an available file. Arm D measures the consequence directly:
with the include rows gone, the 20224 `.sql` files still sitting in the mounted tree's `sql/old`
produce **zero** scan activity — no warnings, no applications. Conversely (code-derived, not run: it
would re-apply 11208 old expansion files), had only the `updates` rows been deleted, the 11208 files
counted above — exactly one per deleted row, arm D's tree — would all be "available and not applied"
and get **applied at the next boot**. Deleting only the include rows instead would leave those 11208
orphans visible to the fetcher and still warned about, forever. Hence the pair.

## Guard

```
$ tools/sql-migration/wow-sql-migration check --tree stacks/active/sqlold/tree --stack sqlold
world files=9596 applied=116 pending=0 newest=2026_09_30_08_world_drop_sql_old_archives.sql
characters files=254 applied=51 pending=0 newest=2026_09_30_28_characters_drop_sql_old_archives.sql
auth files=556 applied=19 pending=0 newest=2026_09_30_01_auth_drop_sql_old_archives.sql
hotfixes files=991 applied=3 pending=0 newest=2026_09_30_01_hotfixes_drop_sql_old_archives.sql
verdict: ok        (exit 0; --json: pending/stale/duplicates/drift/orphans all [])
```

## Not done here (the main session's half)

`docker/Dockerfile.trinitycore` dropping `install/sql/old` (image 6.48 GB → 1.13 GB) was already
landed in the outer repo; this slice touched nothing outside its own worktree.
