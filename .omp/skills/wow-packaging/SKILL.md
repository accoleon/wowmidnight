---
name: wow-packaging
description: The dev-branch packaging workflow (bots branch plus out-of-tree C++ patch series) and the repository layout. Read when publishing/rebasing the patch series or locating files.
---

### Packaging: dev branch + out-of-tree C++ patch series (2026-09-24)

The framework is carried by a **patch series** that is *developed on a local
`bots` branch* and *published* into `patches/`. The shipped artifact is still the
series, because `trinitycore/` is a nested clone this repo ignores
(`.gitignore: /trinitycore/`) whose only remote is upstream — a branch there
cannot be pushed or backed up, while the series lives in *this* repo's history
and is what the Dockerfile applies.

- The **patch catalog** that used to be listed here (one `00NN-*.patch` line per patch, with what each
  one changed) is verbatim in
  [`docs/history/framework-log.md`](docs/history/framework-log.md) under *Moved out of AGENTS.md
  (2026-09-28)*. The series itself is the source of truth — `local_sql_fixes/cpp/patches/` — and
  `local_sql_fixes/cpp/work.sh status` prints the branch, the tip and the patch count.
- **Development happens on a local `bots` branch** in `trinitycore/`, managed by
  `local_sql_fixes/cpp/work.sh` (`start` seeds the branch from the series with one commit
  per patch, `status`, `rebase` for upstream, `publish` to re-export `patches/`, `finish`
  to return to `master`). `publish` preserves each number's file name and ignores the
  cosmetic `From <sha>` mail line, so a publish is a no-op unless code changed and the
  `patch 00NN` numbering used throughout these notes stays valid. The branch is disposable:
  everything published is reproducible from the series alone. Full workflow in
  `local_sql_fixes/cpp/README.md`.
- `docker/Dockerfile.trinitycore` copies the patch directory into the builder stage and
  `git apply`s each `*.patch` before cmake runs, so the host tree is never modified and a
  killed build cannot dirty it. `APPLY_LOCAL_PATCHES=0` (or `--no-patches`) builds vanilla
  upstream for comparison, and the Dockerfile's own application step is skipped
  automatically when the copied tree already carries the framework (the applied working
  tree, or the `bots` branch): `./build-trinitycore.sh --print-plan` reports which mode a
  build takes. The resulting `worldserver --version` is `<upstream-sha>+ ... (master
  branch)` from the series (the `+` marks the dirty tree) or `<branch-sha> ... (bots
  branch)` from the branch.
- `./build-trinitycore.sh` preflights the series (`apply-patches.sh --check`) before the
  long compile; `update-trinitycore.sh` does the same against `origin/master` **before**
  fast-forwarding, so an upstream conflict aborts with a rebase hint and leaves the current
  build intact. `update-trinitycore.sh` also reports how far the local `bots` branch is
  behind (`--rebase-bots` rebases it).
- For hands-on work: `apply-patches.sh --apply` puts the series in `trinitycore/` for
  editing, `--revert` removes it, `--check` verifies in a throwaway `git worktree`.
  `--apply` refuses when the framework sources are already present (committed branch or
  applied series) and `--revert` refuses to reverse-apply a committed branch, so the two
  workflows cannot silently double up. Adding a patch, rebasing a conflict and
  regenerating the series are documented in
  `local_sql_fixes/cpp/README.md`.

## Repository layout

```
wowmidnight/
├── docker-compose.yml           # db + worldserver + bnetserver (image: trinitycore/trinitycore:local)
├── docker/
│   └── Dockerfile.trinitycore   # builds the server image from ./trinitycore (CircleCI-equivalent)
├── .dockerignore               # keeps the build context to ./trinitycore
├── build-trinitycore.sh         # compile ./trinitycore into the local Docker image
├── dev-loop.sh                  # fast C++ loop: incremental build + artifact deploy (docs/build-tooling.md)
├── stack.sh                     # per-slice stacks: worktree + reflinked DB + portless compose (docs/dev-stacks.md)
├── stacks/                      # per-slice state (gitignored except compose.slice.yml): trees, DB clones, logs
├── AGENTS.md                    # this file: auto-loaded project context (current state, architecture, config, commands)
├── ROADMAP.md                   # open work only: status, what it needs, the calls waiting on you
├── ROADMAP-done.md              # delivered items only: one line + the artifact per item number
├── configs/                     # bnetserver.conf, worldserver.conf
├── data/                        # extracted dbc, maps, vmaps, cameras, gt, mmaps
├── initdb/01-create-databases.sh# mysql first-boot init (DBs + trinity user)
├── mysql/                       # MySQL data directory (persistent)
├── tdb/                         # TDB_full_{world,hotfixes}_1210.26091_*.sql
├── local_sql_fixes/             # local DB fixes (world/characters) + cpp/ (patch series + work.sh branch workflow)
├── tools/                       # guide-compiler + rotation-compiler + gear-compiler (local data import)
├── dev-tools/wowdb2/            # one maintained DB2/WDC5 reader + CLI (client-data queries; roadmap item 51)
├── .omp/tools/wow_db2.ts        # the same reader exposed to oh-my-pi as a custom tool
├── docs/                        # designs + guides (bot-questing-strategy, bot-autogearing, build-tooling, dev-stacks)
│   ├── history/                 # the moved append-only narrative (framework-log.md, roadmap-handoffs.md)
│   └── reference/               # vendored upstream reference material (gm-commands.md)
├── nokrebcore-findings.md       # reference mine: the NokrebCore Windows repack (portability verdicts)
├── voidspark-findings.md        # reference mine: Voidspark / Playerbot V2 (LFG + dungeon design, GPLv2)
├── roleplaycore-findings.md     # reference mine: RoleplayCore (retail systems + portable stock fixes)
├── stefalwow/                   # gitignored reference fork (source of the Chromie Time port)
├── Voidspark/                   # gitignored reference tree (a Playerbot V2 port)
├── RoleplayCore/                # gitignored reference fork (same upstream base; see roleplaycore-findings.md)
├── client/                      # btrfs reflink (CoW) copy of the 12.x client
├── logs/                        # extraction logs + worldserver/, bnetserver/ appender logs
├── extract-client-data.sh       # 4-stage extraction pipeline
├── update-client.sh             # reflink ./client to the live (patched) game client
├── update-trinitycore.sh        # pull master source + rebuild local Docker image (self-update)
├── update-tdb.sh                # fetch latest TDB release + repoint compose
└── trinitycore/                 # TrinityCore master git clone
```

---

