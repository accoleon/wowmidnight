---
name: wow-packaging
description: Packaging — the `bots` dev branch, the thin git bundle that ships it (`bots.bundle`), and the repository layout. Read when publishing/rebasing the framework or locating files.
---

### Packaging: the `bots` dev branch + the shipped git bundle

The framework is a **git branch** (`bots`) developed in the nested upstream clone and published as a
thin git bundle, `local_sql_fixes/cpp/bots.bundle` (`origin/master..bots`, 5.1 MB, 308 commits at
`5fe36f9f6ae8`). The bundle is the shipped artifact: `trinitycore/` is a nested clone this repo
ignores (`.gitignore: /trinitycore/`) whose only remote is upstream, so a branch there cannot be
pushed or backed up — the bundle carries the branch in *this* repo's history, and
`docker/Dockerfile.trinitycore` fetches it at build time. **Thin** = it needs the `origin/master`
commit it was exported against, so any host holding an upstream clone can fetch it and nothing else is
required. The branch stays disposable working state; the bundle alone reproduces it.

- `local_sql_fixes/cpp/work.sh` (env: `SRC`, `BRANCH` = `bots`, `UPSTREAM` = `origin/master`,
  `BUNDLE`): `start [--force]` creates `bots` from the bundle (or attaches the branch), `status`
  prints the branch vs `origin/master`, local edits and bundle drift, `check [--ref REF]` is the
  **preflight** (below), `rebase [--continue|--abort|--skip]` fetches and rebases onto upstream,
  `publish [--dry-run]` re-exports `bots.bundle` from the branch, `integrate [branch...]` replays the
  slice branches (default every `slice/*`) onto `bots` in commit order then publishes, `promote
  [--check]` rebuilds the image and re-stands the live stack, `finish` returns to `master` (branch
  kept), `log` is the framework's `git log --oneline`, `help` prints the header above.
- **The two workflows have tools now — use them instead of calling `work.sh integrate|promote` by
  hand.** `wow-integration` (`.omp/tools/wow-integration.ts`): `report` classifies every `slice/*`
  branch (ready / in flight / already in `bots`), prints the commits an `integrate` would replay, the
  outer repo's stray writes (classified), and the branch tip + the bundle sha + whether the bundle is
  in sync with the branch + the `work.sh check` line; `check` adds a verdict; `integrate`
  replays the *ready* branches (never every branch, which is `work.sh`'s own default) and verifies
  the new branch commit count, that the bundle is in sync again and that it replays onto upstream.
  `wow-promotion`
  (`.omp/tools/wow-promotion.ts`): `report`/`check` print the drift triple (branch tip vs the image's
  and the live stack's `worldserver --version`), the live ports/bots/`RestartCount`, the `sql/` mount,
  the `Missing name …` scan (a `Bot.*` key the tree reads that `configs/worldserver.conf` does not
  set, with its default, read site and the lines to add) and the `sql/updates` id scan (an id not
  newer than the newest applied row is skipped silently and can crash-loop the worldserver); its
  config-key provenance scan reads `git diff origin/master..bots`; `promote` refuses on any failed
  check and only then runs `work.sh promote`, verifying the before/after on one screen. **Only
  *live-surface* stray writes refuse** - `configs/*.conf` (bound into the live worldserver),
  `docker-compose.yml`, a dirty `trinitycore/` tree; a new tool file, a doc edit or a scratch file is
  warned and listed, never a refusal.
- **`patch NNNN` is a frozen vocabulary, not a live file layout.** Citations in docs and skills
  identify the *retired* numbering; `local_sql_fixes/cpp/patch-map.tsv` is the frozen map
  (`number`, `old_file`, `subject`, `old_sha`, `new_sha`, `note`; 312 rows) that resolves them, with
  the four refactored-away rows — `0069`, `0100`, `0191`, `0198` — tombstoned `new_sha = -`. Never
  renumber, merge or rewrite one, and never mint a new one: new work is cited by commit subject or
  sha. The per-patch catalog stays verbatim in `docs/history/framework-log.md` under *Moved out of
  AGENTS.md (2026-09-28)*.
- The 2026-09-30 repackaging deleted that numbering's export tree, its generated index and the
  applier script, and rewrote `bots` from 312 to **308** commits (the four tombstones, net-zero:
  79 320 lines a later commit had removed are no longer in the history at all) with the **tree
  byte-identical** to the old tip (`ac52b2cd79ee` → `5fe36f9f6ae8`). Only the *numbering* is a mapping
  problem now — there is no code difference to reconcile. Answering "which change touched X?" for old
  work goes through `patch-map.tsv` (`old_file` or `subject`) or `git -C trinitycore log --oneline bots`.
- `docker/Dockerfile.trinitycore` `COPY`s the bundle into the builder (outside `trinitycore/`, so the
  host tree stays clean and fast-forwardable and a killed build cannot dirty it) and, unless the
  framework is disabled, runs `git fetch --no-tags --update-head-ok /tmp/bots.bundle
  "+refs/heads/bots:refs/heads/bots"` then `git checkout -f -B bots refs/heads/bots` before cmake.
  `APPLY_LOCAL_FRAMEWORK=0` (or `./build-trinitycore.sh --no-framework`; `update-trinitycore.sh` takes
  the same flag) builds vanilla upstream; `./build-trinitycore.sh --print-plan` reports the mode.
  `worldserver --version` now reads `<branch-sha> ... (bots branch)` — **no `+`** — for any bundle
  build, *including one started from a clean master checkout* (it used to read `<master-sha>+ ...
  (master branch)`), which is why `update-trinitycore.sh` compares the image against the branch tip.
- **Preflight everywhere is `./work.sh check [--ref REF]`**: it replays the bundle's branch onto `REF`
  (default `origin/master`) in a throwaway `git worktree` and moves no ref, so a conflict is found
  before a compile. `./build-trinitycore.sh` runs it before the compile (`--ref HEAD`);
  `update-trinitycore.sh` runs it against `origin/master` **before** fast-forwarding, so a conflict aborts with a rebase hint and
  the current build survives (it reports `bots` drift; `--rebase-bots` rebases it); `work.sh promote`
  and both `.omp` workflow tools use the same check.
- Editing (the in-place loop the retired applier script used to provide): `./work.sh start`, then edit
  and `git -C trinitycore add -A && git -C trinitycore commit` on `bots`, then `./work.sh publish &&
  ./build-trinitycore.sh`. Because the framework is a branch, squash/rebase/drop/rename are ordinary
  git operations — there is no patch numbering to protect and no way for a refactor to leave
  add-then-remove churn in the history. Adding a commit / resolving a rebase conflict / publishing:
  `local_sql_fixes/cpp/README.md`.

## Repository layout

```
wowmidnight/
├── docker-compose.yml # db + worldserver + bnetserver (trinitycore/trinitycore:local)
├── docker/
│   └── Dockerfile.trinitycore # server image: ./trinitycore + the bundle
├── .dockerignore # build context = ./trinitycore + the framework bundle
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
├── local_sql_fixes/ # DB fixes (world/characters) + cpp/ (work.sh, bots.bundle, patch-map.tsv)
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
