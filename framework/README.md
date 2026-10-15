# Local C++ changes: dev branch + shipped bundle

Out-of-tree TrinityCore C++ changes for this stack (currently the **player bot
framework**), kept as **two artifacts that must never drift apart**:

|Artifact|Role|
|---|---|
|a committed, clean **`bots` revision** in `trinitycore/`|**The release authority.** A build always names one; nothing uncommitted is built or promoted.|
|`framework/bots.bundle`|**The tracked export of that revision** — a *thin* git bundle of `origin/master..bots`, version-controlled so the revision can be distributed, fetched and recovered by anyone with this repo. `./framework/work.sh publish` refreshes it *and commits the refreshed file to this repo* (path-scoped, so no other staged path rides along; `publish --no-commit` / `BUNDLE_COMMIT=0` opts out); it is not what a build reads.|

A bare build therefore does **not** require a publish first: it selects an explicit committed `bots`
revision. The bundle is the export/recovery artifact; `publish` re-exports it **and records the
re-export in this repo**, so the tracked copy cannot silently lag the branch. Before 2026-10-03 that
commit was a manual step (29 commits since 2026-09-24, 25 of them titled `framework: re-export
bots.bundle @ <sha>`), and it is now part of the verb that produces the file.

## Why the bundle is what ships

- **`trinitycore/` is not ours to store work in.** It is a plain nested clone,
  ignored by this repo (`.gitignore: /trinitycore/`) whose only remote is
  `https://github.com/TrinityCore/TrinityCore.git`. A local branch there cannot
  be pushed anywhere and dies with a re-clone; the bundle lives in *this* repo's
  history and is the only durable copy of that branch. There is no fork remote
  to push `bots` to either, so the bundle is the only form of this work that can
  be shared, reviewed or backed up.
- **A bundle needs none of what a patch series needs, because it is a real
  branch.** `rebase`, `squash`, `drop` and `rename` are ordinary git operations
  on it, and no change needs a stable identity. The retired 312-file series made
  each patch number an identity, which forbade squashing and left add-then-remove
  churn in the history: 79,320 inserted lines (38.5% of its 205,850 insertions)
  were each offset by a later deletion of the same lines, and excising them would
  have renumbered everything after them. The branch was rewritten on 2026-09-30
  to drop them — 312 → 308 commits, 205,850 → 126,530 insertions — and the tip
  tree is byte-identical (`git diff` between the old tip `ac52b2cd79ee` and the
  new tip `5fe36f9f6ae8` is empty), so no build changed.
- **The bundle is thin: it needs the `origin/master` commit it was exported
  against.** That commit is the bundle's prerequisite, and it sits on the
  `origin/master` line, so every host that can clone upstream already has it and
  nothing extra is shipped. If an old clone ever lacks it, `git bundle verify`
  fails and a `git -C trinitycore fetch origin` supplies it.
- **Any machine with this repo can reproduce the released revision**, because the
  bundle travels with the repo and the builder can check that revision out of it;
  `--no-framework` builds vanilla upstream for comparison. The bundle is the
  export and the recovery path — the authority is the committed revision.
- **Upstream conflicts are caught before anything moves.** `./framework/work.sh
  check [--ref REF]` (default `origin/master`) proves two things cheaply: the
  bundle is *integral* (`git bundle verify` + `list-heads`) and its branch is
  *based on* REF (`git merge-base --is-ancestor REF <bundle tip>` — when that
  holds, a rebase onto REF is a no-op by construction, so no throwaway worktree
  is built). When REF has genuinely moved, `check --rebase` runs the distinct,
  expensive question in a throwaway worktree. Who runs it: `publish`, `integrate`
  and `promote` (through their gates) and `wow_framework`'s `promotion` pre-pass. A bare build
  does **not** consult the bundle — what it compiles is its own authority — so
  `check` never gates a compile.

## Why the branch is where the work happens

The bundle is not a second source of truth, it is the branch, exported:
`./framework/work.sh start` re-creates the branch from the bundle (`git bundle
verify`, then `refs/heads/bots` out of the bundle) and `./framework/work.sh
publish` writes it back *and commits it to this repo*. The direction is one-way —
branch → bundle → commit — so
re-seeding a lost branch reproduces it exactly, and the only thing a branch holds
that the bundle does not is the commits you have not published yet.
`./framework/work.sh status` prints the one comparison that decides whether they
have drifted: the sha of the ref the bundle carries against the branch tip (and
`DRIFT` when they disagree).

Working on a branch is therefore not an alternative to the shipped form, it is
the only way to produce it, and it is where normal git lives (`log -p`, `blame`,
`cherry-pick`, `revert`) along with one `git rebase` for upstream churn. A
`publish` of an unchanged branch is a no-op and says so — and it still commits the file if the copy
this repo tracks lags behind.

## Layout

```
framework/
├── README.md          # this file
├── work.sh            # branch workflow: start / status / check / rebase / publish / integrate / promote / finish / log
├── lib/guards.mjs     # the ONE implementation of the workflow safeguards (bun, no omp imports)
├── tests/             # the fixture harnesses over guards.mjs + work.sh (see "The fixtures")
├── patch-map.tsv      # frozen map of the retired patch numbering (see below)
└── bots.bundle        # the shipped artifact: a thin bundle of origin/master..bots
```

`./framework/work.sh help` prints the workflow and the verb list: `start`,
`status`, `check`, `rebase`, `publish`, `integrate`, `promote`, `finish`, `log`.
Environment overrides: `SRC` (the checkout), `BRANCH` (`bots`), `UPSTREAM`
(`origin/master`), `BUNDLE` (`framework/bots.bundle`), `BUNDLE_COMMIT` (`1`; set it to `0` to
export without committing the re-export).

### The guards, and why there is only one of them

`framework/lib/guards.mjs` is the single implementation of every safeguard, and
three consumers run *it* rather than a copy:

- the direct CLI (`./framework/work.sh check|integrate|publish|promote`),
- the `.omp` agent tool `wow_framework` (the `integration` / `promotion` / `prune` ops are thin
  adapters that run it as a subprocess and render its verdict),
- a human or agent typing `bun framework/lib/guards.mjs <check|integration|promotion>`. The migration classes are delegated the same way: ids not newer than the newest applied row, duplicate filenames, edited applied files and orphaned rows are implemented once in `tools/sql-migration/wow-sql-migration`, and the promotion gate runs its `check --json` instead of re-scanning.

The wowdb2 `tables.py` is checked the same way (`wowdb2DriftCheck`): the three DataStores headers of `bots` (`git show bots:src/server/game/DataStores/…`) are extracted to a temp dir and `dev-tools/wowdb2/gen_tables.py --check` runs against them. Drift is a **promotion blocker** and an **integration warning**; the fix is `python3 dev-tools/wowdb2/gen_tables.py`, then commit `dev-tools/wowdb2/wowdb2/tables.py`. With no tree, no headers on the branch or no `data/dbc/enUS` (a worktree, a fixture) the check is *skipped* with a warning line, never a failure.

It imports nothing from omp and never mutates anything: it reads, decides and
reports, and `work.sh` re-runs the mutable half of the gates immediately before
it writes. What it refuses, on both entry points:

|Gate|Refuses when|
|---|---|
|framework (all verbs)|the bundle is unusable, or its branch is not based on `origin/master` (behind or diverged)|
|export in sync (`promotion` only)|the bundle is missing, or names a different commit than `bots` — promotion hands the framework to the live stack, so the shipped state must be recoverable from the repository alone. A bare *build* may compile a committed `bots` revision without publishing; this is the hand-off's invariant, and `publish` is the fix|
|tree|`trinitycore/` has uncommitted changes (the build and the merge read it)|
|live surface|`configs/*.conf`, `docker-compose.yml`, `trinitycore/` or `local_sql_fixes/{world,characters}/` are dirty — every other stray is warned, not refused|
|slice (integration)|a target branch is in flight (a worktree, a dirty worktree, or a running stack), already integrated (`git cherry` shows nothing ahead), stale (some commits already in `bots` by patch-id — cut before a rebase of `bots`, so a replay of `git rev-list bots..<branch>` would re-apply the old lineage; a blocker when named, a warning otherwise), or unknown|
|conf|a config key the code reads is unset in the live conf the worldserver mounts (`configs/worldserver.conf` or `configs/bots.d/bots.conf`; the `Missing name …` per-read WARN) — the scan prints the lines, never edits the file|
|migrations|a `sql/updates/<db>/master` (or `sql/custom/<db>`) id is not newer than the newest applied row — the updater skips it *silently* and it can crash-loop the worldserver|
|roadmap|`roadmap/items.sqlite` has a finding (or the check cannot run) — a release that cites an inconsistent index is a record defect|
|mount|`docker-compose.yml` does not mount `./trinitycore/sql` at `/home/circleci/project/sql`|

**`bun` (2026-10-01 — it was `node`) — and `python3` for `promote`, whose gate spawns `tools/sql-migration/wow-sql-migration` — is therefore a hard prerequisite** of the *gated* verbs —
`check`, `integrate`, `publish`, `promote`. `work.sh` resolves it through `PATH` and then through bun's
own install directory (`$BUN_INSTALL/bin`, default `~/.bun/bin`), because a non-interactive shell sources
no rc file. It is not needed by `start`, `status`,
`log`, `rebase`, `finish`, by `./build-trinitycore.sh`, by
`./update-trinitycore.sh` or by `docker compose build` (none of those invoke
`work.sh`'s gates). A missing `bun` fails a gate loudly — a check that cannot run
must never look like a check that passed.

Reports are concise by default; `--diagnostics` (CLI) / `diagnostics: true`
(tools) prints the full scan: every stray line, every missing key with its
default and read site, every migration finding (stale ids, duplicate names, changed applied files, orphaned rows, archived-changed counts), and the commands run.

### The fixtures

`framework/tests/` holds the harnesses that exercise `lib/guards.mjs` (and, through it, `work.sh`'s gate
wiring and `client.sh`'s routing) against disposable roots built under
`${TMPDIR:-/tmp}/guards-fixture` — real git repos, a real bundle, stub `docker`/`python3` where a fixture
needs them, no live service. Each derives the repo root from its own location, prints `PASS`/`FAIL` per
assertion and exits non-zero on any failure:

- `bash framework/tests/guards-fixture.sh` — the guard decisions: `check`, `integration`, the
  `--targets` gate, the pure predicates, the mutable recheck.
- `bash framework/tests/guards-fixes.sh` — the end-to-end regressions: fail-closed liveness, no
  mutation before a refusal, `client.sh`'s `stacks/active/<slice>` routing, invocation robustness,
  the migration delegation.
- `bash framework/tests/guards-drift.sh` — the distribution invariant: an unpublished `bots` commit
  or a missing bundle refuses promotion, and `publish` clears it.

### Reading the retired numbering

`patch NNNN` is a **frozen historical vocabulary**: docs, skills and the
framework's own source comments inside `trinitycore/` cite numbers of the
retired series, and `patch-map.tsv` is the only reason such a citation still
resolves. It is not generated by anything and not touched by `publish`; it is
the record of the trim — 312 rows in the retired application order, columns
`number`, `old_file`, `subject`, `old_sha`, `new_sha`, `note`.

Four numbers are **tombstoned** — `new_sha` is `-` and the note begins
"refactored away": **0069, 0100, 0191, 0198**. Each one added lines that a later
patch removed again in full, so the commit had nothing left to contribute; the
trim dropped it, and its removal patches no longer remove anything.

Every other row names, in `old_sha`/`subject`, the commit that replaced the patch under the retired
lineage. **`new_sha` is historical only** (2026-10-03): the post-trim rebase rewrote every commit
sha, so the `new_sha` column points at commits no longer reachable from `bots` — resolve a
`patch NNNN` citation through `old_sha`/`subject`, never `new_sha`:

```bash
# the number a doc cites -> what it was (subject) and its pre-trim sha
awk -F'\t' '$1=="0191" {print $1"\t"$3"\t"$4}' framework/patch-map.tsv
# a commit subject or file name back to its number (skip the header)
awk -F'\t' 'NR>1 && tolower($0) ~ /lfgmgr/ {print $1"\t"$3}' framework/patch-map.tsv
```

New work is cited by commit subject or sha — never by a new number.

## Daily loop

```bash
# once per checkout: attach the branch, or seed it from the bundle if missing
./framework/work.sh start

# ... edit trinitycore/src/server/game/Bots/... and commit on the branch ...
git -C trinitycore add -A
git -C trinitycore commit -m "Bots: whatever changed"

# export to the bundle and commit it here (clean tree required; verifies against origin/master)
./framework/work.sh publish

# build and run
./build-trinitycore.sh
docker compose up -d --force-recreate worldserver bnetserver

# back to master when you want the checkout pristine (branch is kept)
./framework/work.sh finish
```

`./framework/work.sh status` answers the three questions that matter: which
branch the checkout is on, how far the branch is from `origin/master`, and
whether the bundle is in sync with the branch. **Check it before any `git`
command**: `git commit`/`git reset`/`git checkout` act on whatever is checked
out, and moving `master` is the one state that makes later builds unexplainable
(`status` warns about it, and `git -C trinitycore branch -f master origin/master` repairs it).

The other verbs in the loop:

- `./framework/work.sh check [--ref REF] [--rebase]` — preflight only: is the
  bundle integral *and* based on REF (default `origin/master`)? No ref is moved
  and no checkout is touched; the exit status is the answer. `--rebase` adds the
  throwaway-worktree replay for when REF has genuinely moved.
- `./framework/work.sh rebase [--continue|--abort|--skip]` — fetch and rebase the
  branch onto `origin/master`; the three flags pass straight through to `git rebase`.
- `./framework/work.sh publish [--dry-run] [--no-commit]` — re-export the bundle from the branch
  and commit the re-export in this repo: it stages only `framework/bots.bundle` and commits it (with
  the message `framework: re-export bots.bundle @ <sha of the exported ref>`) when the file differs
  from `HEAD`, and prints a no-op line when it already matches. The commit is path-scoped, never
  `git add -A`, so nothing else staged in the root repo is swept in. `--no-commit` (or
  `BUNDLE_COMMIT=0`) exports without committing; `--dry-run` reports what would be written and
  stops, and never commits. Before it replaces the file it re-checks that the branch still contains
  `origin/master`, so a bundle built on a stale base cannot be written at all.
- `./framework/work.sh integrate [branch...]` — replay slice branches onto `bots`
  and publish (which commits the re-export; `integrate` calls the commit again afterwards to cover
  a publish that exited early). With no names it replays the **ready** branches only (never every
  `slice/*`); a named branch that is in flight, already integrated or stale is
  refused, because re-applying an integrated branch stops on the first empty pick
  and leaves the tree mid-`cherry-pick` — and a stale branch replays the whole
  pre-rebase lineage instead of its own work (rebase it onto `bots` first; the
  refusal prints the exact `git rebase --onto`).
- `./framework/work.sh promote [--check]` — rebuild the image and re-stand the
  live stack, after the promotion gates above pass (and re-checked immediately
  before the rebuild). Once the re-stand succeeded it commits the re-export too (normally a no-op:
  the promotion gate already refuses a bundle that is out of sync with `bots`).
- `./framework/work.sh log [args...]` — `git log --oneline` of the framework commits.
- `./framework/work.sh finish` — back to `master`, branch kept.

### Iterating

```bash
git -C trinitycore checkout bots   # the framework, in the tree
# ... edit, then ...
git -C trinitycore add -A && git -C trinitycore commit
./build-trinitycore.sh             # builds that committed revision
./framework/work.sh publish        # refresh the export when it should be handed on / promoted

# for "change one line and look at it": dev-loop.sh builds the working tree into a persistent
# build directory and deploys artifacts - no image, no publish
./dev-loop.sh --stack <name>
```

Nothing uncommitted is built or promoted: a release image is a **committed `bots`
revision**, never the working tree (the tree gates and the builder's own reset
enforce it), and `./build-trinitycore.sh` refuses while `trinitycore/` has
modified tracked files (exit 1, remedy printed). A bare build does not require the
bundle to be in sync — that requirement belongs to distribution and promotion, not
to compiling a revision.

`./build-trinitycore.sh --print-plan` resolves the identity it would build and
prints the exact build arguments, writing nothing. **The invocation table, the
flags and the exact `--print-plan` fields are owned by
[`docs/build-tooling.md`](../docs/build-tooling.md)** — read them there rather than
here, where only the bundle half of the story lives.

## Upstream updates

```bash
./update-trinitycore.sh               # fetch + preflight + rebuild (ff-only on master)
./update-trinitycore.sh --rebase-bots # also rebase the local dev branch
```

`update-trinitycore.sh` keeps `trinitycore/` on `master` and **only
fast-forwards**, so it requires the checkout to be clean and on `master`
(`./framework/work.sh finish` first). It then reports how far `bots` is behind the
new `master` (with `--rebase-bots` to catch it up). Whether the *export* is still
compatible with the new head is a separate question, asked by
`./framework/work.sh check` — it gates publishing and promotion, not the compiles.
The rebase itself is:

```bash
./framework/work.sh rebase             # fetch + rebase onto origin/master
# conflict? git leaves its standard markers in the files it names, e.g.
#   CONFLICT (content): Merge conflict in src/server/game/Bots/BotRotation.cpp
# resolve them, then:
git -C trinitycore add <files>
./framework/work.sh rebase --continue  # or --skip, or --abort
./framework/work.sh publish            # re-export against the new base
./build-trinitycore.sh
```

`--abort` puts the branch back on the last good state; `--skip` drops the commit
it stopped on. A conflict is always inside `bots` and stops nothing else — the
checkout can stay on `master`, and a failing `check` means only that the *export*
has to be rebased and re-published before the framework can be handed on
(publishing and promotion wait on it; compiling the committed revision does not).

## What a build actually consumes

Not this directory. A build compiles a **committed `bots` revision** resolved by
`tools/build/select-source.sh` (the builder-side single implementation, with its
own `tools/build/tests/selftest.sh`): the selected revision must be a commit on
`refs/heads/bots`, the source tree must be clean, and a pinned `--rev` must be a
commit on that branch. `framework/bots.bundle` is **not a build input** — it is
the tracked export of that revision, which is why `.dockerignore` does not ship
`framework/` in the build context at all, and why no build ever refuses because
the export is behind.

The mechanics — the flags, the release/vanilla selection, the incremental build
cache identity, and `--print-plan` (`--print-plan --json` is the stable,
side-effect-free contract, and the object `framework/lib/guards.mjs` reads for its
promotion report) — live in [`docs/build-tooling.md`](../docs/build-tooling.md).

## Conventions

- **Never hand-edit the bundle.** Edit the branch and publish; `publish` builds
  the file with `git bundle create "$UPSTREAM..$BRANCH"` into a temp path,
  verifies it, gates it (`check --of branch`) and only then moves it into place.
- **The branch stays based on `origin/master` — rebase, never merge.**
  `trinitycore/` is the clone that gets fast-forwarded, and a merge commit in
  `bots` would make the bundle's `origin/master..bots` no longer a linear replay
  of upstream churn, which is what the export gates assume (`check`, `publish`,
  promotion, and the drift refusal). A build does not: it compiles a committed
  `bots` revision and ignores the export entirely.
- **The bundle's identity is the ref it carries, not its bytes.** Two
  `git bundle create` runs over the same commits are not byte-identical (object
  packing order differs), so `publish` reads the bundle's ref sha
  (`git bundle list-heads`) and compares it against the branch tip to decide
  "already up to date"; `status` prints `DRIFT` from the same comparison. Git
  diffing the bundle file would report a change every export. (The `bundle_sha256`
  in `--print-plan` is computed on the host by `tools/build/release-source.sh` as
  provenance for the *export*; an image carries the source commit, a source-file-set
  fingerprint and the configure/toolchain/cache identity instead.)
- **The release authority is a committed revision.** Nothing in this workflow
  builds or promotes uncommitted work (the tree gates above are what enforce it),
  and `publish` is an export step, never a prerequisite of compiling.
