# Local C++ changes: dev branch + shipped patch series

Out-of-tree TrinityCore C++ changes for this stack (currently the **player bot
framework**), kept as **two artifacts that must never drift apart**:

|Artifact|Role|
|---|---|
|`local_sql_fixes/cpp/patches/*.patch`|**Shipped, version-controlled.** Tracked by this repo, applied by `docker/Dockerfile.trinitycore` at build time. This is what a build consumes.|
|a local **`bots` branch** in `trinitycore/`|**Development + rebase state.** Committed work in progress; disposable. `./work.sh publish` turns it into the series.|

## Why the series is what ships

- **`trinitycore/` is not ours to store work in.** It is a plain nested clone,
  ignored by this repo (`.gitignore: /trinitycore/`) whose only remote is
  `https://github.com/TrinityCore/TrinityCore.git`. A local branch there cannot
  be pushed anywhere and dies with a re-clone; the series lives in *this* repo's
  history (one commit per milestone).
- **Any machine with this repo builds the same image**, because the Dockerfile
  applies the series itself; `--no-patches` builds vanilla upstream for
  comparison. Nothing about the build depends on a local branch existing.
- **Upstream conflicts are caught before anything moves.** `./update-trinitycore.sh`
  preflights the series against `origin/master` in a throwaway worktree and
  aborts *before* fast-forwarding, so the checkout stays on the last buildable
  commit and the current image stays valid.

## Why work on a branch anyway

The series alone makes every change an export exercise and every upstream
integration a `git am` over N patch files (which stops inside each conflicting
patch). A branch gives normal git (`log -p`, `blame`, `cherry-pick`, `revert`)
and one `git rebase` for upstream churn — while `publish` keeps the series in
step, so the shipped artifact (and its `NNNN` numbering, which ~120 notes in
`AGENTS.md` and in source comments refer to) never changes meaning.

## Layout

```
local_sql_fixes/cpp/
├── README.md          # this file
├── work.sh            # branch workflow: start / status / rebase / publish / finish
├── apply-patches.sh   # check / apply / revert / list (build + quick iteration)
└── patches/           # 0001-… through 0034-…, one logical change each
```

Patches apply in lexical order; the `NNNN` prefix **is** the identity.
`ls local_sql_fixes/cpp/patches/` lists them, and the per-patch catalog is
`docs/history/framework-log.md` (*The patch series catalog*).

## Daily loop

```bash
# once per checkout: create the branch from master, seeded with the series
local_sql_fixes/cpp/work.sh start

# ... edit trinitycore/src/server/game/Bots/... and commit on the branch ...
git -C trinitycore add -A
git -C trinitycore commit -m "Bots: whatever changed"

# export to the series (keeps names + numbers, verifies against master)
local_sql_fixes/cpp/work.sh publish

# build and run
./build-trinitycore.sh
docker compose up -d --force-recreate worldserver bnetserver

# back to master when you want the checkout pristine (branch is kept)
local_sql_fixes/cpp/work.sh finish
```

`./work.sh status` answers the two questions that matter: which branch the
checkout is on, and how far the branch / the series are from `origin/master`.
**Check it before any `git` command**: `git commit`/`git reset`/`git checkout`
act on whatever is checked out, and moving `master` is the one state that makes
later builds unexplainable (`status` and `build-trinitycore.sh` both warn about
it, and `git -C trinitycore branch -f master origin/master` repairs it).

### Quick iteration without committing

```bash
local_sql_fixes/cpp/apply-patches.sh --apply    # put the series in the tree
# ... edit, then ...
./build-trinitycore.sh                          # builds the tree as-is
local_sql_fixes/cpp/apply-patches.sh --revert   # done poking
```

The build **detects** that the tree already carries the framework and passes
`APPLY_LOCAL_PATCHES=0`, so it never applies the series on top of itself (this
used to be a trap: the old instructions said to build a dirty tree, and the
Dockerfile then failed at `git apply`). Use `./build-trinitycore.sh --print-plan`
to see which mode a build would take. To promote those edits to the branch:
`git -C trinitycore checkout bots` carries the uncommitted changes over (the
files are the same modulo your edits), then commit and publish.

### Which tree does a build use?

|Checkout|`APPLY_LOCAL_PATCHES`|`worldserver --version`|
|---|---|---|
|`master`, clean|`1` (Dockerfile applies the series)|`<upstream-sha>+` — the `+` marks the local series|
|`bots` branch|`0` (tree already has the framework)|`<branch-sha>` + `(bots branch)`|
|`master` + series applied via `--apply`|`0`|`<upstream-sha>+` (dirty tree)|

## Upstream updates

```bash
./update-trinitycore.sh              # fetch + preflight + rebuild (ff-only on master)
./update-trinitycore.sh --rebase-bots # also rebase the local dev branch
```

`update-trinitycore.sh` keeps `trinitycore/` on `master` and **only
fast-forwards**, so it requires the checkout to be clean and on `master`
(`./work.sh finish` first). It then reports how far `bots` is behind. The rebase
itself is:

```bash
local_sql_fixes/cpp/work.sh rebase            # fetch + git rebase origin/master
# conflicts? resolve, git -C trinitycore add <files>, ./work.sh rebase --continue
#             or ./work.sh rebase --abort to stay on the last good state
local_sql_fixes/cpp/work.sh publish           # re-export against the new base
./build-trinitycore.sh
```

If the *series* no longer applies, `update-trinitycore.sh` aborts before
touching anything and points here; the same rebase+publish fixes it.

## How the build consumes the series

`docker/Dockerfile.trinitycore` copies `patches/` into the builder, `git apply`s
each `*.patch` (lexically ordered) and compiles that tree. `./build-trinitycore.sh`
preflights with `apply-patches.sh --check` (a throwaway worktree, never the
checkout). `APPLY_LOCAL_PATCHES=0` / `--no-patches` builds vanilla upstream.

## Conventions

- **Numbers are identity.** One logical change per patch, numbered in
  application order; docs and source comments cite `patch 00NN`. `publish`
  re-derives 1:1 from the branch commit order.
- **File names are hand-tuned where they matter** (`0018-Bots-retry-incomplete-turn-in-after-10s.patch`)
  and `publish` preserves the published name for a given number, because
  `git format-patch` can only slugify the commit subject.
- **Two cosmetic lines are tolerated, not rewritten.** The `From <sha>` mail
  line names the commit that produced the file; re-seeding the branch
  (`work.sh start` after a lost branch) re-creates those commits with new shas.
  Legacy `--` / version trailers from older exports are dropped. `publish`
  compares everything *after* that line, so those bytes never churn and a real
  code change always shows up in `git diff`.
- **Never hand-edit a patch file.** Edit the branch and publish; `apply-patches.sh`
  refuses to apply on top of an already-patched tree (and refuses to revert a
  committed branch) for exactly this reason.
