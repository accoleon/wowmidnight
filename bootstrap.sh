#!/usr/bin/env bash
#
# First-run setup of a fresh clone: get the TrinityCore source with the player-bot framework and
# create the directories the stack mounts. Idempotent; a second run changes nothing.
#
# `trinitycore/` is git-ignored and is its own clone: upstream TrinityCore as `origin` (the vanilla
# build and the bundle tooling read origin/master) plus the framework's `bots` branch from the fork
# as refs/heads/bots (the build identity, docs/build-tooling.md). This script clones upstream, adds
# the fork as the remote `fork`, fetches its `bots` branch and checks it out. It never changes an
# existing trinitycore/ beyond adding a missing `fork` remote or a missing local `bots` branch, and
# it refuses one whose `origin` is a different repository, a linked worktree, or a non-git directory.
#
# Then it creates the runtime trees as plain directories in the checkout (client/, data/, mysql/,
# tdb/, logs/) - an existing path or symlink is left alone - and the RUNTIME_ROOT directories
# (default <checkout>/../wowmidnight-runtime; tools/stack/runtime-trees.sh). Moving the trees into
# RUNTIME_ROOT behind symlinks is optional: tools/stack/runtime-relocate.sh --apply.
#
# Usage:
#   ./bootstrap.sh              # clone + framework branch + directories
#   ./bootstrap.sh --dry-run    # print what would be done, change nothing
#   ./bootstrap.sh --help       # show this help
#
# Env overrides:
#   UPSTREAM_URL=https://github.com/TrinityCore/TrinityCore.git   # origin
#   FRAMEWORK_URL=https://github.com/accoleon/TrinityCore.git     # remote `fork`, carries `bots`
#   FRAMEWORK_BRANCH=bots
#   RUNTIME_ROOT=/path                                            # the runtime root
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$ROOT/trinitycore"
UPSTREAM_URL="${UPSTREAM_URL:-https://github.com/TrinityCore/TrinityCore.git}"
FRAMEWORK_URL="${FRAMEWORK_URL:-https://github.com/accoleon/TrinityCore.git}"
FRAMEWORK_BRANCH="${FRAMEWORK_BRANCH:-bots}"
FORK_REMOTE=fork
# log/info/die and usage_from: tools/stack/lib.sh; runtime_root: tools/stack/runtime-trees.sh.
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"
# shellcheck source=tools/stack/runtime-trees.sh
source "$ROOT/tools/stack/runtime-trees.sh"
DRY=0

for arg in "$@"; do
    case "$arg" in
        --dry-run|-n) DRY=1 ;;
        -h|--help)    usage_from 2 "${BASH_SOURCE[0]}"; exit 0 ;;
        *) die "unknown option: $arg (try --help)" ;;
    esac
done

# run <cmd...> - execute, or print under --dry-run.
run() {
    if [ "$DRY" = 1 ]; then info "[dry-run] $*"; else "$@"; fi
}
# same_url <a> <b> - equal after dropping a trailing slash and `.git`.
same_url() {
    local a="${1%/}" b="${2%/}"
    [ "${a%.git}" = "${b%.git}" ]
}

command -v git >/dev/null 2>&1 || die "git is required"

# --- trinitycore/ ----------------------------------------------------------------------------
log "Source clone: $SRC"
if [ -e "$SRC" ] || [ -L "$SRC" ]; then
    if [ -d "$SRC" ] && [ -z "$(ls -A "$SRC")" ]; then
        info "empty directory: cloning into it"
        run rmdir "$SRC"
    else
        [ -d "$SRC/.git" ] || die "$SRC exists but is not a git clone (a linked worktree's .git is a file; move it away or fix it by hand)"
        origin_url="$(git -C "$SRC" remote get-url origin 2>/dev/null || true)"
        [ -n "$origin_url" ] || die "$SRC has no remote 'origin' (expected $UPSTREAM_URL)"
        same_url "$origin_url" "$UPSTREAM_URL" \
            || die "$SRC has origin $origin_url, expected $UPSTREAM_URL (set UPSTREAM_URL if that is intended)"
        fork_url="$(git -C "$SRC" remote get-url "$FORK_REMOTE" 2>/dev/null || true)"
        if [ -z "$fork_url" ]; then
            info "adding remote $FORK_REMOTE -> $FRAMEWORK_URL"
            run git -C "$SRC" remote add "$FORK_REMOTE" "$FRAMEWORK_URL"
        else
            same_url "$fork_url" "$FRAMEWORK_URL" \
                || die "$SRC remote $FORK_REMOTE is $fork_url, expected $FRAMEWORK_URL (set FRAMEWORK_URL if that is intended)"
        fi
        if git -C "$SRC" show-ref --verify --quiet "refs/heads/$FRAMEWORK_BRANCH"; then
            info "branch $FRAMEWORK_BRANCH present ($(git -C "$SRC" rev-parse --short=12 "refs/heads/$FRAMEWORK_BRANCH")): nothing to fetch"
        else
            info "fetching $FORK_REMOTE/$FRAMEWORK_BRANCH into refs/heads/$FRAMEWORK_BRANCH"
            run git -C "$SRC" fetch "$FORK_REMOTE" "$FRAMEWORK_BRANCH:refs/heads/$FRAMEWORK_BRANCH"
        fi
        SRC_DONE=1
    fi
fi
if [ -z "${SRC_DONE:-}" ]; then
    # Clone beside the target and rename, so an interrupted clone leaves no half-made trinitycore/.
    part="$SRC.partial.$$"
    info "cloning $UPSTREAM_URL (a full history; this takes a while)"
    run git clone --quiet --no-checkout --origin origin "$UPSTREAM_URL" "$part"
    run git -C "$part" remote add "$FORK_REMOTE" "$FRAMEWORK_URL"
    run git -C "$part" fetch --quiet "$FORK_REMOTE" "$FRAMEWORK_BRANCH:refs/heads/$FRAMEWORK_BRANCH"
    run git -C "$part" checkout --quiet "$FRAMEWORK_BRANCH"
    run mv -T "$part" "$SRC"
fi
if [ "$DRY" = 0 ]; then
    printf 'branch %-6s: %s\n' "$FRAMEWORK_BRANCH" "$(git -C "$SRC" rev-parse --short=12 "refs/heads/$FRAMEWORK_BRANCH")"
    printf 'HEAD          : %s\n' "$(git -C "$SRC" symbolic-ref -q --short HEAD || echo detached)"
fi

# --- runtime trees ---------------------------------------------------------------------------
log "Runtime trees in the checkout"
for d in client data mysql tdb logs/worldserver logs/bnetserver stacks/active; do
    p="$ROOT/$d"
    if [ -e "$p" ] || [ -L "$p" ]; then
        info "$d: present"
    else
        info "$d: created"
        run mkdir -p "$p"
    fi
done

RR="$(runtime_root "$ROOT")"
log "Runtime root: $RR"
for d in framework roadmap locks reference/media reference/pages reference/cores; do
    if [ -d "$RR/$d" ]; then
        info "$d: present"
    else
        info "$d: created"
        run mkdir -p "$RR/$d"
    fi
done

[ -x "$RR/bin/roadmap" ] || info "bin/roadmap: missing - build the roadmap tool with tools/roadmap/build.sh"

echo
echo "Next (README.md): ./update-client.sh <retail client dir>, ./build-trinitycore.sh,"
echo "./extract-client-data.sh, ./update-tdb.sh, then start the stack."
