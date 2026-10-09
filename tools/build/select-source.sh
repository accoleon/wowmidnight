#!/usr/bin/env bash
#
# select-source.sh - pick the committed revision a release image is built from,
# and stage it (builder-side counterpart of tools/build/release-source.sh).
#
# The authority is the copied repository's own committed ref:
#
#   framework mode (APPLY_LOCAL_FRAMEWORK=1, default)
#     refs/heads/bots, or - when the caller pins one (BOTS_REV, e.g.
#     `./build-trinitycore.sh --rev <sha>`) - that commit, which must be a commit
#     on that branch. Nothing about the exported bundle is consulted: publishing is
#     distribution, not a precondition for building.
#
#   vanilla mode (APPLY_LOCAL_FRAMEWORK=0)
#     UPSTREAM_REV when given (asserted to exist), else the copied repository's
#     origin/master, else master - never the checkout's own branch.
#
# The tree is policed the same way as on the host, so `./build-trinitycore.sh`
# and `docker compose build` cannot disagree: in framework mode modified tracked
# files refuse the build (uncommitted bytes are never compiled, and the operator
# is told), while vanilla mode builds an upstream commit and - like the host -
# ignores the copied tree's working state. Untracked files are always irrelevant:
# the staged tree is the commit. A cached copy of
# the revision is materialized by tools/build/stage-source.sh, which rewrites only
# the files that differ.
#
# Usage: select-source.sh --repo DIR --stage DIR --src-index FILE --identity FILE [--mode M]
#         (--identity records the resolution: mode, branch and revision, which the
#          build step reads instead of deriving it a second way)
# Environment: APPLY_LOCAL_FRAMEWORK, BOTS_REV, UPSTREAM_REV (from build args)
# Exit: 1 usage/not a plain repository; 2 framework mode without refs/heads/bots;
#       3 framework mode with modified tracked files in the copied tree; 4 vanilla
#       without an upstream revision; 6 the requested revision disagrees with the
#       repository.
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
die() { local code="$1"; shift; printf 'select-source: %s\n' "$*" >&2; exit "$code"; }

REPO=""
STAGE=""
SRC_INDEX=""
IDENTITY=""
MODE=""

while [ $# -gt 0 ]; do
    case "$1" in
        --repo)      REPO="${2:?--repo needs a directory}"; shift 2 ;;
        --stage)     STAGE="${2:?--stage needs a directory}"; shift 2 ;;
        --src-index) SRC_INDEX="${2:?--src-index needs a file}"; shift 2 ;;
        --identity)  IDENTITY="${2:?--identity needs a file}"; shift 2 ;;
        --mode)      MODE="${2:?--mode needs framework|vanilla}"; shift 2 ;;
        -h|--help) sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
        *) die 1 "unknown option '$1' (try --help)" ;;
    esac
done

[ -n "$REPO" ] && [ -n "$STAGE" ] && [ -n "$SRC_INDEX" ] && [ -n "$IDENTITY" ] \
    || die 1 "usage: select-source.sh --repo DIR --stage DIR --src-index FILE --identity FILE [--mode M]"
[ -n "$MODE" ] || { MODE=framework; [ "${APPLY_LOCAL_FRAMEWORK:-1}" = "1" ] || MODE=vanilla; }
case "$MODE" in framework|vanilla) ;; *) die 1 "--mode must be framework or vanilla, not '$MODE'" ;; esac

REPO="$(cd "$REPO" 2>/dev/null && pwd)" || die 1 "no such directory: $REPO"
[ -d "$REPO/.git" ] || die 1 "$REPO is not a plain repository (no .git directory: a linked worktree or an empty copy). Release images are built from the main clone; slices build with ./dev-loop.sh."

gitq() { git -C "$REPO" "$@"; }

# Same policy as ./build-trinitycore.sh: in framework mode a release image is a
# committed revision or nothing, so modified tracked files in the copied tree
# refuse the build. Vanilla mode builds an upstream commit and ignores the tree
# (the host reports DIRTY and only warns in that mode too).
if [ "$MODE" = "framework" ] && [ -n "$(gitq status --porcelain --untracked-files=no)" ]; then
    printf 'select-source: %s has modified tracked files but a release image is built from a committed revision, never from the working tree.\n' "$REPO" >&2
    printf 'check: commit them and rebuild (git -C trinitycore add -A && git -C trinitycore commit), or build upstream instead (./build-trinitycore.sh --no-framework)\n' >&2
    gitq status -s >&2
    exit 3
fi

if [ "$MODE" = "framework" ]; then
    branch=bots
    tip="$(gitq rev-parse --verify --quiet 'refs/heads/bots^{commit}' || true)"
    [ -n "$tip" ] || die 2 "$REPO has no refs/heads/bots: reconstruct it with ./framework/work.sh start, then rebuild"
    revision="$tip"
    if [ -n "${BOTS_REV:-}" ]; then
        revision="$(gitq rev-parse --verify --quiet "${BOTS_REV}^{commit}" || true)"
        [ -n "$revision" ] || die 6 "BOTS_REV=$BOTS_REV is not a commit in $REPO"
        gitq merge-base --is-ancestor "$revision" "$tip" \
            || die 6 "BOTS_REV=$BOTS_REV is not on refs/heads/bots ($tip); a framework image is built from that branch"
    fi
else
    branch=master
    if [ -n "${UPSTREAM_REV:-}" ]; then
        revision="$(gitq rev-parse --verify --quiet "${UPSTREAM_REV}^{commit}" || true)"
        [ -n "$revision" ] \
            || die 4 "UPSTREAM_REV=$UPSTREAM_REV is not a commit in $REPO (fetch it first: git -C trinitycore fetch origin master)"
    else
        revision=""
        for ref in refs/remotes/origin/master refs/heads/master; do
            revision="$(gitq rev-parse --verify --quiet "${ref}^{commit}" || true)"
            [ -n "$revision" ] && break
        done
        [ -n "$revision" ] || die 4 "$REPO has no upstream revision (need origin/master or master): git -C trinitycore fetch origin master"
    fi
fi

"$HERE/stage-source.sh" --repo "$REPO" --stage "$STAGE" --index "$SRC_INDEX" --rev "$revision" --branch "$branch"

mkdir -p "$(dirname "$IDENTITY")"
printf 'mode=%s\nbranch=%s\nrevision=%s\n' "$MODE" "$branch" "$revision" > "$IDENTITY"
printf 'source-mode=%s\nsource-rev=%s\nbranch=%s\nidentity=%s\n' "$MODE" "$revision" "$branch" "$IDENTITY"
