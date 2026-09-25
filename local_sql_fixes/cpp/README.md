# Local C++ patch series

Out-of-tree TrinityCore C++ changes for this stack (currently the **player bot
framework**). The patch series is the single source of truth; the
`trinitycore/` checkout itself always tracks vanilla `origin/master` and stays
clean so `./update-trinitycore.sh` can keep fast-forwarding it.

## Why out-of-tree?

`trinitycore/` used to carry the bot framework on a long-lived `bots` branch.
That branch diverged from `master`, so every upstream update turned into a
manual merge. Keeping the changes as a patch series applied *at build time*
means:

- `trinitycore/` is always fast-forwardable (`git merge --ff-only origin/master`).
- Upstream churn shows up as a rebaseable patch conflict, never as a broken
  branch merge.
- `docker compose build` and `./build-trinitycore.sh` produce the same image
  because the Dockerfile applies the series itself.
- The host working tree is never modified, so a crashed/killed build cannot
  leave the checkout dirty.

## Layout

```
local_sql_fixes/cpp/
├── README.md                 # this file
├── apply-patches.sh          # check / apply / revert / list helper
└── patches/
    ├── 0001-Bots-...patch    # bot framework (login milestone)
    ├── 0002-Scripts-Commands-...patch  # .bots login/logout GM commands + RBAC
    ├── 0003-Bots-...patch    # logout session cleanup
    ├── 0004-Bots-...patch    # party/raid invites + .bots invite (Bot.AcceptInvites)
    ├── 0005-Bots-...patch    # per-bot game accounts + .bots create/list
    ├── 0006-Bots-...patch    # per-bot AI loop (BotAI: follow group leader)
    ├── 0007-Bots-...patch    # bot goals (leveling) + `state goal` group chat reply
    ├── 0008-Bots-...patch    # persist bot goals in `character_bot_goal` + `.bots goal`
    ├── 0009-Bots-...patch    # questing controller (M1 route) + bot object visibility fix
    ├── 0010-Bots-...patch    # DB-driven Zygor quest routes (M2) + BotGuideMgr
    ├── 0011-Bots-...patch    # corpse looting + simulated auto-sell (BotLootMgr)
    ├── 0012-Bots-...patch    # harmful ground-effect avoidance (BotQuestMgr::AvoidHazards)
    ├── 0013-Bots-...patch    # class ability rotations (M4, Fury first) + `.bots rotation`
    ├── 0014-Bots-...patch    # pre-specialization class baseline rotation (levels 1-9)
    ├── 0015-Bots-...patch    # use quest items on objectives + retry unfinished turn-ins
    ├── 0016-Bots-...patch    # random NameGen.db2 names for `.bots create`
    ├── 0017-Bots-...patch    # resolve kill-step quest from its Order group + objective timeout
    ├── 0018-Bots-...patch    # retry an incomplete turn-in after 10s
    ├── 0019-Bots-...patch    # make quest step timeouts configurable (Bot.Questing.*)
    ├── 0020-Bots-...patch    # finish multi-target quest-item objectives in one pass
    ├── 0021-Bots-...patch    # follow the Zygor `next` guide chain
    ├── 0022-Bots-...patch    # default gates for rotation steps without a condition row
    ├── 0023-Bots-...patch    # explain why a quest step cannot proceed (Bot.Questing.Debug)
    ├── 0024-Bots-...patch    # let a distant accept travel to its quest giver
    ├── 0025-Bots-...patch    # keep the step diagnostic throttle key stable
    └── 0026-Bots-...patch    # log the guide step cursor (Bot.Questing.Debug)
```

Patches are applied in lexical order.

## How the build applies the series

`docker/Dockerfile.trinitycore` copies `patches/` into the builder stage and runs
`git apply --whitespace=nowarn` for each `*.patch` (lexically ordered) right
after `COPY trinitycore/`. The applied tree is therefore what gets compiled.
Because the changes are uncommitted in that internal checkout, the resulting
`worldserver --version` carries a `+` dirty marker, e.g.:

```
TrinityCore rev. 6155a12ae8f4+ 2026-09-24 ... (master branch) (Release, Static)
```

The `+` means "upstream `6155a12ae8f4` plus the local patch series". Use
`-DAPPLY_LOCAL_PATCHES=0` (or `./build-trinitycore.sh --no-patches`) to build a
vanilla upstream image for comparison.

## Normal update flow

`./update-trinitycore.sh`:

1. fetches `origin/master`;
2. verifies the patch series still applies to `origin/master` **before**
   touching anything (throwaway `git worktree`, via `apply-patches.sh --check`);
3. aborts with a rebase hint if a patch no longer applies;
4. otherwise fast-forwards `trinitycore/` and rebuilds the image, with the
   Dockerfile applying the series.

If step 2 fails, upstream changed something the patch touches. Rebase the
series (see below) and re-run. The checkout is left on the last good commit
until the rebase succeeds.

## Working on the patches

The patch files are the source of truth. Typical loop:

```bash
cd /home/accoleon/wowmidnight

# apply the series to the checkout so you can edit/compile directly
local_sql_fixes/cpp/apply-patches.sh --apply

# ... edit, build, test ...
./build-trinitycore.sh          # warns about the dirty tree, builds it

# regenerate 0001 from the working tree (see below), then revert
local_sql_fixes/cpp/apply-patches.sh --revert
```

`--apply`/`--revert` refuse to run on a dirty tree unless `--force` is given, so
you cannot accidentally mix a series with unrelated edits. `--revert`
reverse-applies in reverse order and removes files the series created.

### Adding a new change on top of the series

```bash
local_sql_fixes/cpp/apply-patches.sh --apply
# edit as needed
git -C trinitycore add -A
git -C trinitycore diff --cached > /tmp/new.patch   # or format-patch a temp commit
local_sql_fixes/cpp/apply-patches.sh --revert        # reverse old series first
mv /tmp/new.patch local_sql_fixes/cpp/patches/0002-my-change.patch
```

Prefer one logical change per patch file, numbered so lexical order is the
application order. The easiest way to produce a well-formed, git-am-able patch
(keeping authorship/date) is:

```bash
cd trinitycore
git checkout -b tmp-local-patches
# ... make one commit per change ...
git format-patch --no-signature -o ../local_sql_fixes/cpp/patches origin/master
git checkout master && git branch -D tmp-local-patches
```

### Rebasing after an upstream conflict

```bash
# create a scratch branch with the commits recreated from the series
cd trinitycore
git checkout -b tmp-rebase master
git am ../local_sql_fixes/cpp/patches/*.patch
# ... resolve conflicts with `git am --continue` ...
git format-patch --no-signature --start-number 1 -o ../local_sql_fixes/cpp/patches master..tmp-rebase
git checkout master && git branch -D tmp-rebase
# clean up stale patch files that were replaced/renamed
```

Then verify and rebuild:

```bash
local_sql_fixes/cpp/apply-patches.sh --check
./update-trinitycore.sh --restart
```

## Historical note

The original framework commit (`ef310a144b`, "Bots: server-side player bot
framework (initial login milestone)") was converted to
`patches/0001-Bots-server-side-player-bot-framework-initial-login-.patch`; the
in-repo `bots` branch is no longer used. The patch is byte-for-byte the diff of
that commit against `master` (`6155a12ae8f4`).
