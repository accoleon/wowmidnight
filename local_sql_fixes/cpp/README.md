# Local C++ changes: dev branch + shipped bundle

Out-of-tree TrinityCore C++ changes for this stack (currently the **player bot
framework**), kept as **two artifacts that must never drift apart**:

|Artifact|Role|
|---|---|
|`local_sql_fixes/cpp/bots.bundle`|**Shipped, version-controlled.** A *thin* git bundle (5.1 MB) of `origin/master..bots` — the real branch, tracked by this repo and fetched by `docker/Dockerfile.trinitycore` at build time. This is what a build consumes.|
|a local **`bots` branch** in `trinitycore/`|**Development + rebase state.** Committed work in progress; disposable. `./work.sh publish` re-exports the bundle from it.|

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
- **Any machine with this repo builds the same image**, because the Dockerfile
  fetches the bundle itself; `--no-framework` builds vanilla upstream for
  comparison. Nothing about the build depends on a local branch existing.
- **Upstream conflicts are caught before anything moves.** `./work.sh check
  [--ref REF]` (default `origin/master`) replays the bundle's branch onto REF in
  a throwaway worktree, writing no ref and touching no checkout.
  `./build-trinitycore.sh` and `./update-trinitycore.sh` both run it *before* a
  long compile or a fast-forward, so the checkout stays on the last buildable
  commit and the current image stays valid. It is what the retired series'
  preflight did, done on a branch.

## Why the branch is where the work happens

The bundle is not a second source of truth, it is the branch, exported:
`./work.sh start` re-creates the branch from the bundle (`git bundle verify`,
then `refs/heads/bots` out of the bundle) and `./work.sh publish` writes it back.
The direction is one-way — branch → bundle — so re-seeding a lost branch
reproduces it exactly, and the only thing a branch holds that the bundle does not
is the commits you have not published yet. `./work.sh status` prints the one
comparison that decides whether they have drifted: the sha of the ref the bundle
carries against the branch tip (and `DRIFT` when they disagree).

Working on a branch is therefore not an alternative to the shipped form, it is
the only way to produce it, and it is where normal git lives (`log -p`, `blame`,
`cherry-pick`, `revert`) along with one `git rebase` for upstream churn. A
`publish` of an unchanged branch is a no-op and says so.

## Layout

```
local_sql_fixes/cpp/
├── README.md          # this file
├── work.sh            # branch workflow: start / status / check / rebase / publish / finish
├── patch-map.tsv      # frozen map of the retired patch numbering (see below)
└── bots.bundle        # the shipped artifact: a thin bundle of origin/master..bots
```

`./work.sh help` prints the workflow and the verb list: `start`, `status`,
`check`, `rebase`, `publish`, `integrate`, `promote`, `finish`, `log`.
`integrate` replays finished `slice/*` branches onto `bots` in order (parallel
implementation, serial integration) and `promote` rebuilds the image and
re-stands the live stack; both publish on the way through. Environment
overrides: `SRC` (the checkout), `BRANCH` (`bots`), `UPSTREAM` (`origin/master`),
`BUNDLE` (`local_sql_fixes/cpp/bots.bundle`).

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
trim dropped it, and its removal patches no longer remove anything. Every other
row names the commit that replaced the patch, so both directions work:

```bash
# the number a doc cites -> what it was and which commit it is now
awk -F'\t' '$1=="0191" {print $1"\t"$3"\t"$4" -> "$5}' local_sql_fixes/cpp/patch-map.tsv
# a commit subject or file name back to its number (skip the header)
awk -F'\t' 'NR>1 && tolower($0) ~ /lfgmgr/ {print $1"\t"$3}' local_sql_fixes/cpp/patch-map.tsv
```

New work is cited by commit subject or sha — never by a new number.

## Daily loop

```bash
# once per checkout: attach the branch, or seed it from the bundle if missing
local_sql_fixes/cpp/work.sh start

# ... edit trinitycore/src/server/game/Bots/... and commit on the branch ...
git -C trinitycore add -A
git -C trinitycore commit -m "Bots: whatever changed"

# export to the bundle (clean tree required; verifies against origin/master)
local_sql_fixes/cpp/work.sh publish

# build and run
./build-trinitycore.sh
docker compose up -d --force-recreate worldserver bnetserver

# back to master when you want the checkout pristine (branch is kept)
local_sql_fixes/cpp/work.sh finish
```

`./work.sh status` answers the three questions that matter: which branch the
checkout is on, how far the branch is from `origin/master`, and whether the
bundle is in sync with the branch. **Check it before any `git` command**:
`git commit`/`git reset`/`git checkout` act on whatever is checked out, and
moving `master` is the one state that makes later builds unexplainable (`status`
and `build-trinitycore.sh` both warn about it, and
`git -C trinitycore branch -f master origin/master` repairs it).

The other verbs in the loop:

- `./work.sh check [--ref REF]` — preflight only: does the bundle replay onto
  REF (default `origin/master`)? Throwaway worktree, no ref moved, no checkout
  touched. Exit status is the answer.
- `./work.sh rebase [--continue|--abort|--skip]` — fetch and rebase the branch
  onto `origin/master`; the three flags pass straight through to `git rebase`.
- `./work.sh publish [--dry-run]` — re-export the bundle from the branch.
  `--dry-run` reports what would be written and stops.
- `./work.sh log [args...]` — `git log --oneline` of the framework commits.
- `./work.sh finish` — back to `master`, branch kept.

### Quick iteration without committing

```bash
git -C trinitycore checkout bots   # the framework, in the tree
# ... edit, then ...
./build-trinitycore.sh             # builds the tree as-is
```

The build **detects** that the tree already carries the framework — the marker
is `src/server/game/Bots/BotMgr.cpp` — and passes `APPLY_LOCAL_FRAMEWORK=0`, so
the Dockerfile never fetches the bundle on top of itself (this used to be a
trap: the old instructions said to build a dirty tree, and the Dockerfile then
failed trying to apply the series on top of itself). `./build-trinitycore.sh
--print-plan` prints which mode a build would take. To promote those edits:
`git -C trinitycore add -A && git -C trinitycore commit`, then
`./work.sh publish`.

### Which tree does a build use?

|Checkout|`APPLY_LOCAL_FRAMEWORK`|`worldserver --version`|
|---|---|---|
|`master`, clean|`1` — the Dockerfile fetches the bundle and checks out `bots`|`<branch-sha>` + `(bots branch)`: the tree *is* the bundle's commit, and a checked-out commit is not dirty, so there is no `+`|
|`bots` branch|`0` — the tree already has the framework|`<branch-sha>` + `(bots branch)`|
|`master`/`bots` + uncommitted framework edits|`0` — the marker was detected|`<sha>+` (dirty tree) + `(<that branch> branch)`|

The first row is the consequence to remember: a build from a clean `master`
checkout now reports the **branch** sha and `(bots branch)`, where the old series
build reported `<master-sha>+ (master branch)` — so nothing there marks the
local work with a `+` any more, the branch name does. `update-trinitycore.sh`'s
image verification compares the image against the branch tip in exactly that
case (anything without `(bots branch)` in its version line is compared against
`master`).

## Upstream updates

```bash
./update-trinitycore.sh               # fetch + preflight + rebuild (ff-only on master)
./update-trinitycore.sh --rebase-bots # also rebase the local dev branch
```

`update-trinitycore.sh` keeps `trinitycore/` on `master` and **only
fast-forwards**, so it requires the checkout to be clean and on `master`
(`./work.sh finish` first). It preflights with
`./work.sh check --ref origin/master` *before* moving anything: if the bundle no
longer replays onto the new upstream head it aborts there, leaves the source at
the last buildable commit and rebuilds nothing. It then reports how far `bots`
is behind the new `master`. The rebase itself is:

```bash
local_sql_fixes/cpp/work.sh rebase             # fetch + rebase onto origin/master
# conflict? git leaves its standard markers in the files it names, e.g.
#   CONFLICT (content): Merge conflict in src/server/game/Bots/BotRotation.cpp
# resolve them, then:
git -C trinitycore add <files>
local_sql_fixes/cpp/work.sh rebase --continue  # or --skip, or --abort
local_sql_fixes/cpp/work.sh publish            # re-export against the new base
./build-trinitycore.sh
```

`--abort` puts the branch back on the last good state; `--skip` drops the commit
it stopped on. A conflict is always inside `bots` and stops nothing else — the
checkout can stay on `master`, and a failed preflight means only that the bundle
has to be rebased and re-published before a build will accept it.

## How the build consumes the bundle

`docker/Dockerfile.trinitycore` copies the bundle into the builder and, when
`APPLY_LOCAL_FRAMEWORK=1` (the default), fetches it and checks its branch out
inside the copied tree:

```dockerfile
COPY --chown=circleci:circleci local_sql_fixes/cpp/bots.bundle /tmp/bots.bundle
RUN git fetch --no-tags --update-head-ok /tmp/bots.bundle \
        "+refs/heads/bots:refs/heads/bots" \
 && git checkout -f -B bots refs/heads/bots
```

`.dockerignore` ships only the bundle out of `local_sql_fixes/cpp/`, and
`trinitycore/` is copied *with* its `.git`, so `cmake/genrev.cmake` stamps the
commit the tree is really on: `<branch-sha> (bots branch)`, with no `+`, because
the tree was checked out rather than patched. `APPLY_LOCAL_FRAMEWORK=0` — or
`./build-trinitycore.sh --no-framework`, or `./update-trinitycore.sh
--no-framework` — skips the fetch and builds vanilla upstream. That ARG is the
only switch: there is no patch application step left.

## Conventions

- **Never hand-edit the bundle.** Edit the branch and publish; `publish` builds
  the file with `git bundle create "$UPSTREAM..$BRANCH"` into a temp path,
  verifies it, preflights it and only then moves it into place.
- **The branch stays based on `origin/master` — rebase, never merge.**
  `trinitycore/` is the clone that gets fast-forwarded, and a merge commit in
  `bots` would make the bundle's `origin/master..bots` no longer a linear replay
  of upstream churn, which is what `check` and the Dockerfile both assume.
- **The bundle's identity is the ref it carries, not its bytes.** Two
  `git bundle create` runs over the same commits are not byte-identical (object
  packing order differs), so `publish` reads the bundle's ref sha
  (`git bundle list-heads`) and compares it against the branch tip to decide
  "already up to date"; `status` prints `DRIFT` from the same comparison. Git
  diffing the bundle file would report a change every export.
- **A build only ever sees the bundle or the tree, never both.** If the
  framework sources are already there (branch checkout, or in-place edits), the
  bundle is not fetched, so the two can never be applied on top of each other.
