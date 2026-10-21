# local_sql_fixes

World/characters/hotfixes fixes that are **not** in TDB and do not travel with the `bots` branch,
applied by the worldserver's own DB updater. This directory is **live surface** (AGENTS.md safety
contract #3). How to add, prove and re-apply a fix is the `wow-sql-fixes` skill; ids come from
`tools/sql-migration/wow-sql-migration next --stream local`, and `... check` runs before a commit.

## Mechanism

Each database's `updates_include` lists `$/sql/custom/<db> RELEASED`, where `$` is `SourceDirectory`
(`/home/circleci/project`). `docker-compose.yml` bind-mounts the matching subdirectories read-only:

```yaml
- ./local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro
- ./local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro
- ./local_sql_fixes/hotfixes:/home/circleci/project/sql/custom/hotfixes:ro
```

On every start the updater scans `sql/custom/<db>/*.sql` recursively, compares each file name and
content hash against that database's `updates` table, and applies what is new. Files are idempotent.
A change ships as a new id: editing an applied file re-applies it (AGENTS.md safety contract #2).
Each file's header states what it fixes.

## Two things this directory is not

1. **Not a second home for a migration the branch carries.** That migration belongs in the tree at
   `trinitycore/sql/updates/<db>/master/`. Both directories feed the same updater, and
   `UpdateFetcher::FillFileListRecursively` **throws on a duplicated file name** regardless of DB state
   (`Duplicate filename "…" occurred … every name needs to be unique!`), so the worldserver
   restart-loops. A name must exist in neither directory before it is added.
2. **Not a free id space.** An id is free *and* newer than the newest applied row in that database, in
   exactly the `YYYY_MM_DD_NN` format (a three-digit suffix is refused by `dev-loop.sh`'s preflight). A
   non-newer id is skipped silently; if the new binary reads a column it adds, the worldserver
   crash-loops on `Unknown column`. `wow-sql-migration next` allocates a valid one.

An uncommitted change here is a live-surface stray: `tools/framework/framework integration` and
`promotion` refuse on it. C++ changes ship on the `bots` branch (`framework/README.md`).
