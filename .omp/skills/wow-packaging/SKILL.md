---
name: wow-packaging
description: Packaging — the `bots` dev branch, the thin git bundle that distributes it (`bots.bundle`), and the repository layout. Read when publishing/rebasing the framework or locating files.
---

### Packaging: the `bots` dev branch + the shipped git bundle

The framework is a **git branch** (`bots`) developed in the nested upstream clone, and the release
authority is the clone's **committed `refs/heads/bots`** — an image is built from that committed
revision, never from the working tree. `trinitycore/` is a nested clone this repo ignores
(`.gitignore: /trinitycore/`) whose only remote is upstream, so a branch there cannot be pushed or
backed up; `framework/work.sh publish` therefore exports the branch as the thin git bundle
`framework/bots.bundle` (`origin/master..bots`), which carries it outside git: since item 721 the
file is `$RUNTIME_ROOT/framework/bots.bundle` and `framework/bots.bundle` is an ignored absolute symlink to
it (the item-318 pattern; publish writes through the link, nothing commits it). The bundle is **distribution and recovery only** — a bare build never reads it,
a lagging bundle is *reported* (`bundle_sync: behind`) rather than refused, and no `publish` is needed to
build an already-committed revision. **Thin** = it needs the `origin/master` commit it was exported
against, so any host holding an upstream clone can fetch it and nothing else is required.

- `framework/work.sh` (env: `SRC`, `BRANCH` = `bots`, `UPSTREAM` = `origin/master`,
  `BUNDLE`): `start [--force]` creates `bots` from the bundle (or attaches the branch), `status`
  prints the branch vs `origin/master`, local edits and bundle drift, `check [--ref REF]` is the
  **preflight** (below), `rebase [--continue|--abort|--skip]` fetches and rebases onto upstream,
  `publish [--dry-run]` re-exports `bots.bundle` from the branch, `integrate [branch...]` replays the
  slice branches (default every `slice/*`) onto `bots` in commit order then publishes, `promote
  [--check]` rebuilds the image and re-stands the live stack, `finish` returns to `master` (branch
  kept), `log` is the framework's `git log --oneline`, `help` prints the header above.
- **The two workflows have tools now — use them instead of calling `framework/work.sh integrate|promote` by
  hand.** `tools/framework/framework integration` (the concern module `.omp/tools/lib/framework/wow_integration.ts`): `report` classifies every `slice/*`
  branch (ready / stale / in flight / already in `bots` - `stale` was cut before a rebase of `bots`, so a
  replay would re-apply the old lineage; rebase it onto `bots` first), prints the commits an `integrate` would replay, the
  outer repo's stray writes (classified), and the branch tip + the bundle sha + whether the bundle is
  in sync with the branch + the `framework/work.sh check` line; `check` adds a verdict; `integrate`
  replays the *ready* branches (never every branch, which is `framework/work.sh`'s own default) and verifies
  the new branch commit count, that the bundle is in sync again and that it replays onto upstream.
  `tools/framework/framework promotion`
  (`.omp/tools/lib/framework/wow_promotion.ts`): `report`/`check` print the drift triple (branch tip vs the image's
  and the live stack's `worldserver --version`), the live ports/bots/`RestartCount`, the `sql/` mount,
  the `Missing name …` scan (a `Bot.*` key the tree reads that `configs/worldserver.conf` does not
  set, with its default, read site and the lines to add) and the migration check implemented by
  `tools/sql-migration` (stale ids, duplicate names, changed applied files; an id not newer than the
  newest applied row is skipped silently and can crash-loop the worldserver); its
  config-key provenance scan reads `git diff origin/master..bots`; `promote` refuses on any failed
  check and only then runs `framework/work.sh promote`, verifying the before/after on one screen. **Only
  *live-surface* stray writes refuse** - `configs/*.conf` (bound into the live worldserver),
  `docker-compose.yml`, a dirty `trinitycore/` tree; a new tool file, a doc edit or a scratch file is
  warned and listed, never a refusal.
- **Landing normally goes through the merge queue (item 720)**, and the tools above are its manual fallback:
  `roadmap queue add N` approves a head, the queue daemon `tools/queue/drain serve` (started by that `add`) replays every
  queued slice head, builds once (bisecting a failed build), runs `work promote --no-build` + `promotion watch`,
  and on a failed watch retags `trinitycore:local` from `:prev` and resets `bots` (applied migrations stay
  applied). Tooling heads merge into `main` + `isolate remove`. `work integrate|promote`, `isolate remove` and
  the drainer share ONE flock (`$RUNTIME_ROOT/locks/landing.lock`): a manual landing during a drain prints
  `waiting for the landing lock (held by pid P: …)` and blocks; `--no-wait` exits 3; `promote --check` takes no
  lock. `tools/queue/drain status` names the holder; `roadmap queue status|log N|wait N|drop N` show, wait on, or withdraw heads.
- **`patch NNNN` is a frozen vocabulary, not a live file layout.** Citations in docs and skills
  identify the *retired* numbering; `framework/patch-map.tsv` is the frozen map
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
- `docker/Dockerfile.trinitycore` builds the clone's **committed `bots` branch** — the working tree is
  never the source. The build gate: the selected revision must be a commit on `refs/heads/bots` (so a
  slice branch can never be packaged), the tree must be clean in framework mode (modified tracked files
  refuse on the host **and** in the builder, so `docker compose build` behaves exactly like the script),
  a linked worktree is refused (slice work uses `./dev-loop.sh`), and `--rev <sha>` must be on the
  branch. Vanilla mode (`--no-framework`, or the upstream revision through `--rev`) takes `origin/master`
  whatever the checkout is on.
- The image build is **persistent and incremental**, not a fresh tree per build: staged sources, objects
  and the CMake cache survive between builds in BuildKit cache mounts, and packaging stays per build. The
  cache ids, the invalidation rules and the smoke recipes have **one home**:
  `docs/build-tooling.md`.
- The image records what it was built from at `/etc/wowmidnight-build-identity`, and
  `worldserver --version` prints `<sha> … (bots branch)` with **no `+`** — the tree is clean by
  construction.
- **Flags:** `./build-trinitycore.sh` gains `-r`/`--rev <sha>` (must be on the branch) and `--json`;
  `--print-plan` prints the identity and the build arguments and writes nothing.
- **Prerequisites for a release/vanilla build:** `trinitycore/` **with its git objects** (the committed
  branch is the source and `cmake/genrev.cmake` stamps the revision from `.git`) — `.dockerignore` is an
  allowlist of **two** trees, `trinitycore/**` (sources *and* `.git`, ~1.2 GB; the context totals ~5.4 GB
  because `trinitycore/sql` is ~4.2 GB of it and is never compiled) and `tools/build/**`.
  `bun` (2026-10-01 — it was `node`) is needed only by the **gated** `framework/work.sh` commands
  (`check`/`publish`/`integrate`/`promote`), never by a bare build. `work.sh` resolves it through `PATH`
  and then through bun's own install dir, so a non-interactive shell works too.
- **`framework/work.sh check [--ref REF]` is the export preflight**, and its **default answers two cheap
  questions with no worktree**: bundle *integrity* (`git bundle verify` + `list-heads`) and *ancestry*
  (`git merge-base --is-ancestor REF <bundle tip>`, `REF` defaulting to `origin/master`). `--rebase` adds
  the expensive check — replay the bundle's branch onto `REF` in a throwaway worktree to say whether the
  rebase would be clean — and is only worth its cost once ancestry has failed. `publish` runs the check;
  `integrate`/`promote` and both `.omp` workflow tools drive the same guard module. It is **not** part of
  a plain image build: `./update-trinitycore.sh` is no longer bundle-gated (it reports `bots` drift;
  `--rebase-bots` rebases it).
- Editing (the in-place loop the retired applier script used to provide): `framework/work.sh start`, then edit
  and `git -C trinitycore add -A && git -C trinitycore commit` on `bots`, then `framework/work.sh publish &&
  ./build-trinitycore.sh`. Because the framework is a branch, squash/rebase/drop/rename are ordinary
  git operations — there is no patch numbering to protect and no way for a refactor to leave
  add-then-remove churn in the history. Adding a commit / resolving a rebase conflict / publishing:
  `framework/README.md`.
* **A branch an item deliberately leaves un-integrated is renamed `hold/<name>`** - never left in `slice/*`,
  never deleted. The classifier lists it but keeps it out of the ready set (an unqualified `integrate` would
  otherwise re-land it), `prune` never touches it, and only `--branches hold/<name>` replays it. A `slice/*`
  branch that can neither be replayed nor pruned is the leak `work.sh hygiene` surfaces.
* **Upstream PR branches** (`pr/*` on accoleon/TrinityCore, opened against TrinityCore/TrinityCore; user
  2026-10-16, item 566: "my contributions and attribution are separate. The previous PRs did not have that"):
  the commit is minimal - no added code comments, an upstream-style title (plus at most one line), and **no
  `Co-Authored-By` trailer**; fork-internal commits (`bots`, the root repo) keep it. Push only on the user's word,
  and only with the user's key - the default key authenticates as another GitHub account (user 2026-10-14, item
  535: "I told you previously that the key to use is id_ed25519"):
  `GIT_SSH_COMMAND='ssh -i ~/.ssh/id_ed25519 -o IdentitiesOnly=yes' git -C trinitycore push git@github.com:accoleon/TrinityCore.git <branch>`.

## Repository layout

```
wowmidnight/
├── docker-compose.yml # db + worldserver + bnetserver (trinitycore/trinitycore:local)
├── docker/
│   └── Dockerfile.trinitycore # server image: ./trinitycore (committed bots branch) + tools/build
├── .dockerignore # build context: ./trinitycore (with .git) + tools/build, nothing else
├── build-trinitycore.sh # build the local image
├── dev-loop.sh # fast C++ loop (docs/build-tooling.md)
├── stack.sh # per-slice stacks (docs/dev-stacks.md)
├── stacks/ # per-slice state: active/<name> (gitignored except compose.slice.yml); templates + evidence-archive-20260930 stay here
├── AGENTS.md
├── roadmap/ # ignored: on main a symlink to $RUNTIME_ROOT/roadmap/items.sqlite, the master (tool-only, item 721)
├── configs/ # bnetserver.conf, worldserver.conf
├── data/ # dbc, maps, vmaps, mmaps, cameras, gt
├── initdb/01-create-databases.sh # mysql first-boot init (DBs + trinity user)
├── mysql/ # MySQL data (persistent)
├── tdb/ # TDB_full_{world,hotfixes}_1210.26091_*.sql
├── framework/ # work.sh, bots.bundle (ignored link into $RUNTIME_ROOT/framework/), patch-map.tsv, README.md
├── local_sql_fixes/ # DB fixes (world/characters) - the framework no longer lives here
├── tools/ # 15 dirs - build, client-testing, gear-compiler, guide-compiler, log-retention, roadmap,
│          #   rotation-compiler, rotation-dsl, sql-migration, stack, talent-compiler, tdb-port,
│          #   tests, traps, voidspark-compiler; index: tools/README.md
├── dev-tools/wowdb2/ # DB2/WDC5 reader + CLI (item 51)
├── .omp/tools/wow_db2.ts # same reader for oh-my-pi
├── docs/ # designs + guides
│   ├── history/ # append-only (framework-log.md, roadmap-handoffs.md, third-party-cores-*.md,
│   │            #   gm-commands-vendored-upstream.md)
│   └── reference/ # audit notes (azure-vault-audit.md, follower-dungeons.md)
├── third-party-cores/ # read-only reference checkouts (gitignored; never built or shipped; the
│                     #  tools/framework/framework cores pull fetches/updates them; cores mine lists fork-only commits)
│   ├── RoleplayCore/ # same upstream base
│   ├── Voidspark/ # Playerbot V2 port
│   ├── stefalwow/ # Chromie Time port source
│   ├── Trinity-Bots/ # trickerer NPCBots patch repo for TC 3.3.5 (a patch, not a core tree)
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
