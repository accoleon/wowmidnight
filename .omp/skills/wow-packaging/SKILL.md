---
name: wow-packaging
description: Packaging — the `bots` dev branch, the out-of-tree C++ patch series, and the repository layout. Read when publishing/rebasing the series or locating files.
---

### Packaging: dev branch + out-of-tree C++ patch series

The framework is a **patch series** developed on a local `bots` branch and published into
`patches/`. The series is the shipped artifact: `trinitycore/` is a nested clone this repo ignores
(`.gitignore: /trinitycore/`) whose only remote is upstream, so a branch there cannot be pushed or
backed up, while the series lives in *this* repo's history and is what the Dockerfile applies.

- `local_sql_fixes/cpp/work.sh`: `start` seeds `bots` from the series (one commit per patch),
  `status` prints branch / tip / patch count, `rebase` for upstream, `publish` re-exports
  `patches/` (keeps each number's file name, ignores the cosmetic `From <sha>` mail line, so a no-op
  unless code changed and `patch 00NN` stays valid), `finish` returns to
  `master`. The branch is disposable: everything published is reproducible from the series alone.
- Series = source of truth (`local_sql_fixes/cpp/patches/`); the per-patch catalog is verbatim in
  `docs/history/framework-log.md` under *Moved out of AGENTS.md (2026-09-28)*.
- `docker/Dockerfile.trinitycore` copies the patches into the builder stage and `git apply`s each
  `*.patch` before cmake (host tree untouched, a killed build cannot dirty it). `APPLY_LOCAL_PATCHES=0`
  (or `--no-patches`) builds vanilla upstream; the application step is skipped when the copied tree
  already carries the framework (applied tree, or `bots` branch) — `./build-trinitycore.sh
  --print-plan` reports the mode. `worldserver --version`: `<upstream-sha>+ ... (master branch)`
  from the series (the `+` marks the dirty tree), `<branch-sha> ... (bots branch)` from the branch.
- Preflight: `./build-trinitycore.sh` runs `apply-patches.sh --check` before the compile;
  `update-trinitycore.sh` checks against `origin/master` **before** fast-forwarding, so a conflict
  aborts with a rebase hint and the current build survives; it reports `bots` drift
  (`--rebase-bots` rebases it).
- `apply-patches.sh`: `--apply` puts the series in `trinitycore/` for editing, `--revert` removes it,
  `--check` verifies in a throwaway `git worktree`, `--list` lists the series. `--apply` refuses when
  the framework sources are already present (committed branch or applied series), `--revert` refuses
  to reverse-apply a committed branch — no silent double-up. Adding a patch / rebasing a conflict /
  regenerating the series: `local_sql_fixes/cpp/README.md`.

## Repository layout

```
wowmidnight/
├── docker-compose.yml # db + worldserver + bnetserver (trinitycore/trinitycore:local)
├── docker/
│   └── Dockerfile.trinitycore # server image from ./trinitycore
├── .dockerignore # build context = ./trinitycore
├── build-trinitycore.sh # build the local image
├── dev-loop.sh # fast C++ loop (docs/build-tooling.md)
├── stack.sh # per-slice stacks (docs/dev-stacks.md)
├── stacks/ # per-slice state (gitignored except compose.slice.yml)
├── AGENTS.md
├── ROADMAP.md
├── ROADMAP-done.md
├── configs/ # bnetserver.conf, worldserver.conf
├── data/ # dbc, maps, vmaps, mmaps, cameras, gt
├── initdb/01-create-databases.sh # mysql first-boot init (DBs + trinity user)
├── mysql/ # MySQL data (persistent)
├── tdb/ # TDB_full_{world,hotfixes}_1210.26091_*.sql
├── local_sql_fixes/ # DB fixes (world/characters) + cpp/ series + work.sh
├── tools/ # guide-compiler + rotation-compiler + gear-compiler
├── dev-tools/wowdb2/ # DB2/WDC5 reader + CLI (item 51)
├── .omp/tools/wow_db2.ts # same reader for oh-my-pi
├── docs/ # designs + guides
│   ├── history/ # append-only (framework-log.md, roadmap-handoffs.md)
│   ├── reference/ # vendored upstream (gm-commands.md)
│   └── third-party-cores/ # the mines' findings (voidspark/roleplaycore; nokrebcore deleted 2026-09-29)
├── third-party-cores/ # read-only reference checkouts (gitignored; never built or shipped; the
│                     #  wow-update-third-party-cores tool fetches/updates all five)
│   ├── RoleplayCore/ # same upstream base
│   ├── Voidspark/ # Playerbot V2 port
│   ├── stefalwow/ # Chromie Time port source
│   └── azerothcore-wotlk/ # the mod-playerbots AzerothCore 3.3.5a fork (branch Playerbot)
│       └── modules/mod-playerbots/ # the playerbots module, checked out where the fork loads it
├── client/ # btrfs reflink of the 12.x client
├── logs/ # extraction + appender logs
├── extract-client-data.sh # 4-stage extraction
├── update-client.sh # reflink ./client to the live client
├── update-trinitycore.sh # pull master + rebuild image (self-update)
├── update-tdb.sh # fetch latest TDB + repoint compose
└── trinitycore/ # TrinityCore master clone
```

---
