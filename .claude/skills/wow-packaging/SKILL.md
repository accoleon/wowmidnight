---
name: wow-packaging
description: Packaging — the `bots` dev branch, the thin git bundle that distributes it (`bots.bundle`), the build gate and the repository layout. Read when publishing/rebasing the framework or locating files.
---

### Packaging: the `bots` dev branch + the shipped git bundle

The framework is a **git branch** (`bots`) developed in the nested upstream clone, and the release
authority is the clone's **committed `refs/heads/bots`** — an image is built from that committed
revision, never from the working tree. `trinitycore/` is a nested clone this repo ignores
(`.gitignore: /trinitycore/`) whose only remote is upstream, so a branch there cannot be pushed or
backed up; `framework/work.sh publish` therefore exports the branch as the thin git bundle
`framework/bots.bundle` (`origin/master..bots`), which carries it outside git: the file is
`$RUNTIME_ROOT/framework/bots.bundle` and `framework/bots.bundle` is an ignored absolute symlink to it
(publish writes through the link, nothing commits it). The bundle is **distribution and recovery only** —
a bare build never reads it, a lagging bundle is *reported* (`bundle_sync: behind`) rather than refused,
and no `publish` is needed to build an already-committed revision. **Thin** = it needs the `origin/master`
commit it was exported against, so any host holding an upstream clone can fetch it and nothing else is
required.

- `framework/work.sh` verbs, environment and the `check` export preflight: `framework/README.md`
  (`framework/work.sh help` prints the verb list).
- **Integration and promotion go through the tools, not `framework/work.sh integrate|promote` by hand.**
  `tools/framework/framework integration` (`tools/framework/lib/wow_integration.ts`): `report`
  classifies every `slice/*` branch (ready / stale / in flight / already in `bots` - `stale` was cut
  before a rebase of `bots`, so a replay would re-apply the old lineage; rebase it onto `bots` first),
  prints the commits an `integrate` would replay, the outer repo's stray writes (classified), the branch
  tip, the bundle sha and whether the bundle is in sync; `check` adds a verdict; `integrate` replays the
  *ready* branches (never every `slice/*`) and verifies the new
  branch commit count, that the bundle is in sync again and that it replays onto upstream.
  `tools/framework/framework promotion` (`tools/framework/lib/wow_promotion.ts`): `report`/`check`
  print the drift triple (branch tip vs the image's and the live stack's `worldserver --version`), the live
  ports/bots/`RestartCount`, the `sql/` mount, the `Missing name …` scan (a `Bot.*` key the tree reads that
  `configs/bots.d/bots.conf` does not set) and the SQL file check implemented by `tools/sql-migration`
  (duplicate names, a row two files write, a file that is not safe to run again, a fork file that has to run
  again over a newer one: `restamp`); `promote` refuses on any failed check and only
  then runs `framework/work.sh promote`, verifying the before/after on one screen. **Only *live-surface*
  stray writes refuse** - `configs/*.conf` (bound into the live worldserver), `docker-compose.yml`, a
  dirty `trinitycore/` tree; a new tool file, a doc edit or a scratch file is warned and listed, never a
  refusal.
- **`patch NNNN` is a frozen vocabulary, not a live file layout.** Citations in docs and skills
  identify the retired numbering; `framework/patch-map.tsv` is the frozen map
  (`number`, `old_file`, `subject`, `old_sha`, `new_sha`, `note`) that resolves them, with the
  refactored-away rows tombstoned `new_sha = -`. Never renumber, merge or rewrite one, and never mint a
  new one: new work is cited by commit subject or sha. Answering "which change touched X?" for old work goes through
  `patch-map.tsv` (its `subject` and `old_sha` columns, never `new_sha`) or `git -C trinitycore log --oneline bots`.
- **Landing normally goes through the merge queue**, and the tools above are its manual fallback:
  `roadmap queue add N` approves a head, the queue daemon `tools/queue/drain serve` (started by that `add`)
  replays every queued slice head, builds once (bisecting a failed build), runs `work promote --no-build` +
  `promotion watch`, and on a failed watch retags `trinitycore:local` from `:prev` and resets `bots`
  (applied migrations stay applied). Tooling heads merge into `main` + `isolate remove`. `work
  integrate|promote`, `isolate remove` and the drainer share ONE flock (`$RUNTIME_ROOT/locks/landing.lock`):
  a manual landing during a drain prints `waiting for the landing lock (held by pid P: …)` and blocks;
  `--no-wait` exits 3; `promote --check` takes no lock. `tools/queue/drain status` names the holder;
  `roadmap queue status|log N|wait N|drop N` show, wait on, or withdraw heads.
- **A branch an item deliberately leaves un-integrated is renamed `hold/<name>`** (`framework hold <slice>
  --item N`) - never left in `slice/*`. The classifier lists it but keeps it out of the ready set, `prune`
  deletes it once its item is `verified` or `closed`, and
  only `--branches hold/<name>` replays it. `work.sh hygiene` prunes first;
  a `slice/*` branch it still lists needs a decision: land it or `framework hold` it.
- `docker/Dockerfile.trinitycore` builds the clone's **committed `bots` branch** — the working tree is
  never the source. The build gate: the selected revision must be a commit on `refs/heads/bots` (so a
  slice branch can never be packaged), the tree must be clean in framework mode (modified tracked files
  refuse on the host **and** in the builder, so a compose build behaves exactly like the script), a
  linked worktree is refused (slice work uses `./dev-loop.sh`), and `--rev <sha>` must be on the branch.
  Vanilla mode (`--no-framework`, or the upstream revision through `--rev`) takes `origin/master`
  whatever the checkout is on.
- The image build is **persistent and incremental**: the host's one compile service (`tools/build/compiler`, the
  container `wowmidnight-compiler`) compiles the revision with the slices' ccache, ahead of their work, and the
  Dockerfile packages the result. The service starts with the first slice or build and ends when it is idle. How it
  works, the invalidation rules and the smoke recipes have **one home**: `docs/build-tooling.md`.
- The image records what it was built from at `/etc/wowmidnight-build-identity`, and
  `worldserver --version` prints `<sha> … (bots branch)` with **no `+`** — the tree is clean by
  construction.
- **Flags:** `./build-trinitycore.sh` takes `-r`/`--rev <sha>` (must be on the branch) and `--json`;
  `--print-plan` prints the identity and the build arguments and writes nothing.
- **Prerequisites for a release/vanilla build:** `trinitycore/` **with its git objects** (the committed
  branch is the source and `cmake/genrev.cmake` stamps the revision from `.git`) — `.dockerignore` is an
  allowlist of **two** trees, `trinitycore/**` (sources *and* `.git`; `trinitycore/sql` is the bulk of the
  context and is never compiled) and `tools/build/**`. `bun` is needed only by the **gated**
  `framework/work.sh` verbs (`framework/README.md`), never by a bare build.
- A plain image build does not run the `check` preflight, and `./update-trinitycore.sh` reports `bots`
  drift (`--rebase-bots` rebases it).
- **Editing:** `framework/work.sh start`, then edit and `git -C trinitycore add -A && git -C trinitycore
  commit` on `bots`, then `framework/work.sh publish && ./build-trinitycore.sh`. Because the framework is
  a branch, squash/rebase/drop/rename are ordinary git operations. Adding a commit / resolving a rebase
  conflict / publishing: `framework/README.md`.
- **Pushing a branch to the fork** (the extractor-ref rebase output of `wow-self-updating`, or an upstream
  PR branch): only on the user's word, and only with the user's key - the default key authenticates as
  another GitHub account, so use `id_ed25519`: `GIT_SSH_COMMAND='ssh -i ~/.ssh/id_ed25519 -o
  IdentitiesOnly=yes' git -C trinitycore push git@github.com:accoleon/TrinityCore.git <branch>`.
- **Upstream PR branches** (`pr/*` on accoleon/TrinityCore, opened against TrinityCore/TrinityCore): the commit is minimal - no added code comments, an
  upstream-style title (plus at most one line), and **no `Co-Authored-By` trailer**; fork-internal commits
  (`bots`, the root repo) keep it.

## Repository layout

Top-level entries; each directory's own README or `--help` is the detail, and `tools/README.md` is the
index of `tools/`.

```
wowmidnight/
├── docker-compose.yml, docker/, .dockerignore   # live stack, server image recipe, build context allowlist
├── build-trinitycore.sh, dev-loop.sh, stack.sh  # image build, a slice's C++ loop (docs/build-tooling.md), per-slice stacks (docs/dev-stacks.md)
├── update-*.sh, extract-client-data.sh          # self-update scripts (wow-self-updating)
├── stacks/          # per-slice state (active/<name> is ignored except compose.slice.yml)
├── configs/         # bnetserver.conf, worldserver.conf, bots.d/bots.conf
├── data/, client/, tdb/, mysql/, initdb/, logs/  # extracted client data, client copy, TDB dumps, DB data + first-boot init, logs
├── framework/       # work.sh + work, lib/, patch-map.tsv, README.md, bots.bundle (ignored link into $RUNTIME_ROOT/framework/)
├── local_sql_fixes/ # DB fixes (wow-sql-fixes)
├── tools/, dev-tools/wowdb2/, .claude/          # CLIs and compilers, DB2 reader, skills/agents/hooks
├── docs/            # designs and guides (reference/ holds audit notes)
├── third-party-cores/  # read-only reference checkouts (ignored; `tools/framework/framework cores pull|mine`)
└── trinitycore/     # TrinityCore master clone (ignored; the bots branch lives here)
```
