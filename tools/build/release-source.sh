#!/usr/bin/env bash
#
# release-source.sh - resolve the source identity of a release image.
#
# A release image is built from an explicit, clean, committed revision, never from
# whatever files happen to be lying in a checkout:
#
#   framework mode (default)
#     The authority is the clone's own committed ref refs/heads/bots. Publishing
#     (framework/work.sh publish) is *distribution*: it exports the branch into
#     framework/bots.bundle for other machines and for recovery, and a build does
#     not require it. A bundle that lags behind the branch is reported
#     (BUNDLE_SYNC=behind) and changes nothing about what gets built.
#
#   vanilla mode (--mode vanilla)
#     The authority is the upstream revision: origin/master, else master - in the
#     clone, independent of HEAD, so a checkout sitting on `bots` still yields
#     upstream.
#
# The tree must be clean (no modified tracked files) and must not be a linked
# worktree (slice work builds with ./dev-loop.sh, never into an image), and this
# script only reads: no ref is moved, no branch switched, no index refreshed
# (git runs with --no-optional-locks), so simultaneous slices resolve the same
# identity without racing each other.
#
# Usage:
#   tools/build/release-source.sh [--mode framework|vanilla] [--repo DIR] [--bundle FILE]
#
# Output: KEY=value lines, one per line:
#   SOURCE_MODE, SRC, SOURCE_REV, BOTS_TIP, UPSTREAM_REV, DIRTY, WORKTREE,
#   BUNDLE, BUNDLE_SHA256, BUNDLE_TIP, BUNDLE_SYNC
# `-` means "not applicable / not present". Exit codes:
#   0 identity resolved
#   1 usage error
#   2 framework mode: the clone has no refs/heads/bots (run ./framework/work.sh start)
#   4 vanilla mode: the clone has no upstream revision to build
#   5 no clone at --repo
#   6 --repo is a linked worktree: slice work goes through ./dev-loop.sh
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MODE="framework"
SRC="$ROOT/trinitycore"
BUNDLE="$ROOT/framework/bots.bundle"

die() { local code="$1"; shift; printf 'release-source: %s\n' "$*" >&2; exit "$code"; }

while [ $# -gt 0 ]; do
    case "$1" in
        --mode)   MODE="${2:?--mode needs framework|vanilla}"; shift 2 ;;
        --repo)   SRC="${2:?--repo needs a directory}"; shift 2 ;;
        --bundle) BUNDLE="${2:?--bundle needs a file}"; shift 2 ;;
        -h|--help) sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
        *) die 1 "unknown option '$1' (try --help)" ;;
    esac
done

case "$MODE" in framework|vanilla) ;; *) die 1 "--mode must be framework or vanilla, not '$MODE'" ;; esac

gitq() { git --no-optional-locks -C "$SRC" "$@"; }
is_ancestor() { gitq merge-base --is-ancestor "$1" "$2" 2>/dev/null; }

[ -d "$SRC/.git" ] || [ -f "$SRC/.git" ] \
    || die 5 "no source clone at $SRC (clone TrinityCore there, or run ./update-trinitycore.sh)"
[ -f "$SRC/.git" ] \
    && die 6 "$SRC is a linked git worktree; release images are built from the main clone (slice work builds with ./dev-loop.sh)"

DIRTY=no
[ -n "$(gitq status --porcelain --untracked-files=no)" ] && DIRTY=yes

BOTS_TIP="$(gitq rev-parse --verify --quiet 'refs/heads/bots^{commit}' || true)"
[ -n "$BOTS_TIP" ] || BOTS_TIP="-"          # '|| true' keeps set -e happy

UPSTREAM_REV="-"
for ref in origin/master master; do
    if UPSTREAM_REV="$(gitq rev-parse --verify --quiet "$ref^{commit}")"; then break; fi
    UPSTREAM_REV="-"
done

# The bundle is distribution, so its state is reported, never enforced.
BUNDLE_SHA256="-"
BUNDLE_TIP="-"
BUNDLE_SYNC=absent
if [ -f "$BUNDLE" ]; then
    BUNDLE_SHA256="$(sha256sum "$BUNDLE" | awk '{ print $1 }')"
    BUNDLE_SYNC=unverifiable
    if gitq bundle verify "$BUNDLE" >/dev/null 2>&1; then
        BUNDLE_TIP="$(gitq bundle list-heads "$BUNDLE" | awk '$2 == "refs/heads/bots" { print $1 }')"
        if [ -z "$BUNDLE_TIP" ]; then
            BUNDLE_SYNC=no-branch
        elif [ "$BOTS_TIP" = "-" ]; then
            BUNDLE_SYNC=no-branch
        elif [ "$BUNDLE_TIP" = "$BOTS_TIP" ]; then
            BUNDLE_SYNC=in-sync
        elif is_ancestor "$BUNDLE_TIP" "$BOTS_TIP"; then
            BUNDLE_SYNC=behind          # the bundle is an ancestor: publish to catch up
        elif is_ancestor "$BOTS_TIP" "$BUNDLE_TIP"; then
            BUNDLE_SYNC=ahead
        else
            BUNDLE_SYNC=diverged
        fi
    fi
fi

if [ "$MODE" = "framework" ]; then
    [ "$BOTS_TIP" != "-" ] \
        || die 2 "$SRC has no refs/heads/bots: run ./framework/work.sh start (it reconstructs the branch from framework/bots.bundle)"
    SOURCE_REV="$BOTS_TIP"
else
    [ "$UPSTREAM_REV" != "-" ] \
        || die 4 "$SRC has no upstream revision (need origin/master or master): git -C $SRC fetch origin master"
    SOURCE_REV="$UPSTREAM_REV"
fi

cat <<EOF
SOURCE_MODE=$MODE
SRC=$SRC
SOURCE_REV=$SOURCE_REV
BOTS_TIP=$BOTS_TIP
UPSTREAM_REV=$UPSTREAM_REV
DIRTY=$DIRTY
WORKTREE=no
BUNDLE=$BUNDLE
BUNDLE_SHA256=$BUNDLE_SHA256
BUNDLE_TIP=$BUNDLE_TIP
BUNDLE_SYNC=$BUNDLE_SYNC
EOF
