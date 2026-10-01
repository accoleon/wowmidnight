# Task for `@wow-slice` — slice `sqlold`

**Deliverable:** four tree-stream migrations that make the four databases independent of `sql/old`, plus
the live acceptance that proves the cleanup is safe.

---

## Why (the item)

`docs/build-tooling.md`'s "Not implemented" item 0. The runtime image used to ship the per-expansion
archive directory `sql/old` (20,224 files, 4.2 GB) as a **4.42 GB layer of a 6.48 GB image**, and the
live databases carry bookkeeping for it: 7 `$/sql/old/<expansion>/<db>` rows per database in
`updates_include` and **11,208** `state='ARCHIVED'` rows in `updates`.

The image half is **already done by the main session** in the outer repo
(`docker/Dockerfile.trinitycore` now drops `install/sql/old`; measured `install/sql` layer
4.42 GB → 2.03 MB, image 6.48 GB → 1.13 GB, tag `trinitycore/trinitycore:sqlold-noarchives`).
**Do not edit anything in the outer repo** (`docker/**`, `tools/**`, `docs/**`, `local_sql_fixes/**`) —
your half is the DB side, authored in your own worktree.

## The facts (measured — verify the counts, do not re-derive the rest)

* `updates_include` has 9 rows per database: 7 `$/sql/old/<expansion>/<db>` `ARCHIVED`, plus
  `$/sql/custom/<db>` and `$/sql/updates/<db>` (both `RELEASED`).
* `updates` rows with `state='ARCHIVED'`: **world 9,480 · characters 203 · hotfixes 988 · auth 537**
  (11,208 total).
* Files disappearing while those rows stay is **not** clean, and `UpdateFetcher.cpp` is the reason:
  * `:114` — an include directory that does not exist → `DBUpdater: Given update include directory "<path>" does not exist, skipped!` (WARN), once per missing include dir (7 per database = **28**);
  * `:319-340` — every applied row with no file → `>> The file '<name>' was applied to the database, but is missing in your update directory now!` (WARN), and cleanup runs only while the count is `<= Updates.CleanDeadRefMaxCount` (3, `configs/worldserver.conf`), so 11,208 orphans instead log `ERROR Cleanup is disabled! There were <N> dirty files applied to your database, but they are now missing in your source directory!` once per database.
* `tools/sql-migration/wow-sql-migration check --json` → verdict `ok`, and there are **0 basename
  collisions** between the ARCHIVED rows and every RELEASED stream file in all four databases — so
  `DELETE FROM updates WHERE state='ARCHIVED'` is exactly the `sql/old` bookkeeping and nothing else.
* The updater logs, at INFO: `>> <db> database is up-to-date! Containing <new> new and <archived>
  archived updates.` `<archived>` is the ARCHIVED row count read at the **start** of the pass
  (`countArchivedUpdates`), so **9,480 → 0** (world) is the steady-state oracle.
* **The transition boot is still noisy**: the fetcher enumerates the include directories *before* it
  applies any file, so in the very pass in which the migration runs, `old/` is already absent while the
  rows are still present in memory → the same storm, *then* the rows are deleted. Only the **next** boot
  is clean. Capture both; that ordering is part of the finding.
* `worldserver --update-databases-only` (`-u`; `Main.cpp:298`) runs `StartDB()` — the whole updater —
  and returns before any map/session work. Use it for every arm: seconds per boot, no map load, no
  client, and its stdout carries the `sql.updates` lines.

## CRITICAL — your stack cannot see your own tree's sql

`stacks/compose.slice.yml:75` binds the **root** tree read-only over the container's sql directory
(`docker compose -f docker-compose.yml -f stacks/compose.slice.yml config` resolves it to
`/home/accoleon/wowmidnight/trinitycore/sql`, `read_only: true`). Therefore:

* migrations in `stacks/active/sqlold/tree/sql/updates/**` are **invisible to the slice's own
  worldserver**;
* `./dev-loop.sh --stack sqlold --sql` / `wow_stack op=build sqlOnly=true` **fails** with
  `Error response from daemon: mounted volume is marked read-only` (tested: `docker cp` cannot write
  into a read-only bind mount). This is a known, separately recorded defect — do **not** try to fix it,
  and do **not** edit `stacks/compose.slice.yml` or the root compose file.

The acceptance therefore runs **one-off containers** (`docker run` — never `docker compose`) from
`trinitycore/trinitycore:local`, with **your own worktree's sql** mounted. That is the only way to test
what you authored, and it is what makes the "files absent" arm possible.

## Steps

### 0. Stand up

```
./stack.sh new sqlold --bots 2
```

Then stop the stack's own worldserver for the duration of the arms, so two updaters never race on the
clone's database (the db container stays up — the one-off containers join its network namespace):

```
docker stop wow-sqlold-worldserver
```

### 1. Verify the pristine state in the slice's own database

```
./stack.sh db sqlold "SELECT 'world' d, (SELECT COUNT(*) FROM world.updates_include WHERE path LIKE '\$/sql/old/%') inc, (SELECT COUNT(*) FROM world.updates WHERE state='ARCHIVED') arch
UNION ALL SELECT 'characters', (SELECT COUNT(*) FROM characters.updates_include WHERE path LIKE '\$/sql/old/%'), (SELECT COUNT(*) FROM characters.updates WHERE state='ARCHIVED')
UNION ALL SELECT 'hotfixes', (SELECT COUNT(*) FROM hotfixes.updates_include WHERE path LIKE '\$/sql/old/%'), (SELECT COUNT(*) FROM hotfixes.updates WHERE state='ARCHIVED')
UNION ALL SELECT 'auth', (SELECT COUNT(*) FROM auth.updates_include WHERE path LIKE '\$/sql/old/%'), (SELECT COUNT(*) FROM auth.updates WHERE state='ARCHIVED');"
```

Expect `inc=7` for all four, and `arch = 9480 / 203 / 988 / 537`. If they are not there, **stop and
report** — the arms below assume the pristine clone.

### 2. Arm A — negative control, BEFORE any migration exists (files absent, rows present)

Create the empty directory that hides the archives (slice-owned):

```
mkdir -p stacks/active/sqlold/empty-sql-old
```

Run the updater against the slice's own tree with `old/` hidden:

```
docker run --rm --name wow-sqlold-upd \
  --network container:wow-sqlold-db \
  --entrypoint worldserver \
  -v "$PWD/stacks/active/sqlold/configs:/configs:ro" \
  -v "$PWD/stacks/active/sqlold/tree/sql:/home/circleci/project/sql:ro" \
  -v "$PWD/stacks/active/sqlold/empty-sql-old:/home/circleci/project/sql/old:ro" \
  -v "$PWD/local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro" \
  -v "$PWD/local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro" \
  trinitycore/trinitycore:local \
  --update-databases-only -c /configs/worldserver.conf --config-dir /configs/bots.d 2>&1 | tee /tmp/sqlold-arm-a.log
```

(`--update-databases-only`, never the short `-u` next to `-c`: boost parses `-cd` as `-c d`.)
Capture, with counts (`grep -c`), plus a raw excerpt of each pattern:

* `does not exist, skipped` → expect **28**;
* `is missing in your update directory now` → expect **11,208**;
* `Cleanup is disabled!` → expect **4** (one per database, with its own count);
* the per-database `Containing ... archived updates` line (`grep "Containing"`).

Confirm afterwards that the row counts are **unchanged** (nothing was cleaned: `Cleanup is disabled`).

### 3. Author the four migrations in your worktree

Allocate each id with the repo's one implementation (it reads your worktree and your slice's ledger):

```
tools/sql-migration/wow-sql-migration next --db world      --stream tree --tree stacks/active/sqlold/tree --stack sqlold --slug drop_sql_old_archives
```

…same for `characters`, `hotfixes`, `auth`. The target it prints is inside your worktree
(`stacks/active/sqlold/tree/sql/updates/<db>/master/`). Each file is exactly this, with a header comment
that says what it is for and why the two statements belong together:

```sql
DELETE FROM `updates_include` WHERE `path` LIKE '$/sql/old/%';
DELETE FROM `updates` WHERE `state` = 'ARCHIVED';
```

Both are idempotent. Validate before committing:

```
tools/sql-migration/wow-sql-migration check --tree stacks/active/sqlold/tree --stack sqlold
```

### 4. Arm B — the migration's own boot (files absent, rows still in memory)

Re-run the **exact** Arm A command (same hidden `old/`, same mounts). Expect:

* the same storm **plus** four `Applying update ...` lines naming your four files — this is the
  transition boot described above; and
* afterwards the row counts are `inc=2`, `arch=0` for all four databases (the two DELETEs took effect).

Verify the counts with the step-1 query.

### 5. Arm C — steady state (files absent, rows gone)

Re-run the **exact** Arm A command a third time. Expect, per database, the INFO line
`>> <db> database is up-to-date! Containing 0 new and 0 archived updates.` and **zero** occurrences of
all three patterns from Arm A (`does not exist, skipped` = 0, `is missing in your update directory now`
= 0, `Cleanup is disabled!` = 0). That is the proof the cleanup is safe: the archives are absent and the
updater neither warns nor orphans anything.

### 6. Arm D — normal operation unchanged (files present, rows gone)

One boot with the **full** tree (drop only the `empty-sql-old` mount, keep everything else): expect no
`sql.updates` WARN/ERROR and `Containing 0 new and 0 archived updates` per database — the configuration
the compose stack actually runs.

### 7. Commit, record, tear down

* Commit **inside the worktree** — the four migration files are the deliverable:
  `git -C stacks/active/sqlold/tree add -A && git -C stacks/active/sqlold/tree commit -m "sql/old: drop the archived include rows and their bookkeeping (docs/build-tooling.md item 0)"`
  Do **not** add an evidence file to the worktree (it would land in the release tree) — the evidence
  belongs in your report and in `stacks/active/sqlold/EVIDENCE.md`.
* Write `stacks/active/sqlold/EVIDENCE.md` with the verbatim commands and the raw log excerpts.
* `wow_stack op=rm slice=sqlold` (commit first — the reap keeps no log archive).
* Report with `yield`: the branch and commit sha, the four migration paths, the row-count table
  (pristine → after), the per-pattern line counts for arms A/B/C/D, and the raw `Containing ...` lines.
  Every claim in `evidence` must be a verbatim line you actually saw.

## Do not

* `framework/work.sh integrate|publish|promote` (integration belongs to the main session).
* `docker compose` against `docker-compose.yml`, or any edit to your stack's compose files.
* Write anything in the root tree (`trinitycore/`), the outer repo, `local_sql_fixes/`, or the live
  stack (`wowmidnight-*` containers, the live ports 1119/3307/8185).
* Run `./build-trinitycore.sh` or `./dev-loop.sh` without `--stack`.
