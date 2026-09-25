#!/usr/bin/env bash
#
# Manage the out-of-tree C++ patch series for this stack.
#
# The patches in ./patches are the shipped form of the local TrinityCore
# changes (currently the player-bot framework). They are kept OUTSIDE the
# trinitycore/ git checkout so it can always be fast-forwarded to origin/master.
#
# Development happens on a local `bots` branch instead; see ./work.sh - it seeds
# that branch from this series, rebases it onto origin/master and (re-)exports
# the series with `publish`. Hand-editing patch files is not part of that loop.
#
# Docker builds apply the series inside the builder stage (see
# docker/Dockerfile.trinitycore), so by default the checkout on this machine is
# never modified. Use --apply/--revert for the quick iteration loop (edit in the
# working tree, build, revert) or to inspect a patch by hand.
#
# Usage:
#   ./apply-patches.sh --check              # verify the series applies to --ref
#   ./apply-patches.sh --apply              # apply the series to ./trinitycore (dev)
#   ./apply-patches.sh --revert             # reverse the series from ./trinitycore (dev)
#   ./apply-patches.sh --list               # list the series in application order
#
# Options:
#   -c, --check            Verify the series applies to a clean checkout of REF
#                          (uses a throwaway git worktree; never touches SRC).
#   -a, --apply            Apply the series to the SRC working tree.
#   -r, --revert           Reverse-apply the series from the SRC working tree.
#   -l, --list             List the patch files in application order.
#       --ref REF          Revision used by --check (default: HEAD).
#       --force            Allow --apply/--revert on a dirty working tree.
#   -q, --quiet            Only print on error (for --check).
#   -h, --help             Show this help.
#
# Environment:
#   SRC         TrinityCore checkout to operate on (default: <repo>/trinitycore).
#   PATCH_DIR   Patch directory (default: <this script>/patches).
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
SRC="${SRC:-$ROOT/trinitycore}"
PATCH_DIR="${PATCH_DIR:-$SCRIPT_DIR/patches}"

MODE=""
# The series applies to upstream master. HEAD is a trap when the checkout is on
# the local dev branch (the framework is committed there, so every patch reports
# "does not apply"), so the default is origin/master when it exists.
REF=""
FORCE=0
QUIET=0

usage() {
    cat <<'EOF'
Manage the out-of-tree C++ patch series for this stack.

Usage:
  apply-patches.sh --check [--ref REF]   verify the series applies to REF
  apply-patches.sh --apply               apply the series to SRC (dev)
  apply-patches.sh --revert              reverse the series from SRC (dev)
  apply-patches.sh --list                list the series in order

Options:
  -c, --check     Verify the series applies to a clean REF (temp worktree).
  -a, --apply     Apply the series to the SRC working tree.
  -r, --revert    Reverse-apply the series from the SRC working tree.
  -l, --list      List the patch files in application order.
      --ref REF   Revision used by --check (default: origin/master, else HEAD).
      --force     Allow --apply/--revert on a dirty working tree.
  -q, --quiet     Only print on error (for --check).
  -h, --help      Show this help.

Environment:
  SRC         TrinityCore checkout (default: <repo>/trinitycore).
  PATCH_DIR   Patch directory (default: <this script>/patches).
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        -c|--check)  MODE=check; shift ;;
        -a|--apply)  MODE=apply; shift ;;
        -r|--revert) MODE=revert; shift ;;
        -l|--list)   MODE=list; shift ;;
        --ref)       REF="$2"; shift 2 ;;
        --force)     FORCE=1; shift ;;
        -q|--quiet)  QUIET=1; shift ;;
        -h|--help)   usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

[ -n "$MODE" ] || { usage >&2; exit 2; }
[ -d "$SRC/.git" ] || { echo "No git checkout at $SRC" >&2; exit 1; }
[ -d "$PATCH_DIR" ] || { echo "No patch directory at $PATCH_DIR" >&2; exit 1; }

if [ -z "$REF" ]; then
    if git -C "$SRC" rev-parse --verify -q origin/master >/dev/null; then
        REF="origin/master"
    else
        REF="HEAD"
    fi
fi

# Collect the patch series in lexical (application) order. Bash nullglob so an
# empty directory yields an empty array instead of the literal glob.
shopt -s nullglob
PATCHES=("$PATCH_DIR"/*.patch)
shopt -u nullglob

if [ "$MODE" = list ]; then
    if [ "${#PATCHES[@]}" -eq 0 ]; then
        echo "(no patches in $PATCH_DIR)"
        exit 0
    fi
    printf '%s\n' "${PATCHES[@]##*/}"
    exit 0
fi

if [ "${#PATCHES[@]}" -eq 0 ]; then
    [ "$QUIET" = 1 ] || echo "No patches to $MODE in $PATCH_DIR"
    exit 0
fi

# Apply a series with `git apply`, running the given command in a target work
# tree. `direction` is either "" (forward) or "-R" (reverse).
run_series() {
    local tree="$1" direction="$2" reverse_list="$3"
    local -a list=("${PATCHES[@]}")
    if [ "$reverse_list" = 1 ]; then
        local -a rev=()
        local i
        for ((i = ${#list[@]} - 1; i >= 0; i--)); do rev+=("${list[i]}"); done
        list=("${rev[@]}")
    fi
    local p
    for p in "${list[@]}"; do
        echo "  ${direction:+reverse }applying $(basename "$p")"
        git -C "$tree" apply --whitespace=nowarn ${direction:+"$direction"} "$p"
    done
}

case "$MODE" in
    check)
        # A ref that already carries the framework (the local dev branch) would
        # make every patch fail to apply; say why instead of printing 35 git
        # errors that look like a broken series.
        if git -C "$SRC" cat-file -e "$REF:src/server/game/Bots/BotMgr.cpp" 2>/dev/null; then
            echo "Refusing to check against '$REF': it already contains the local framework sources." >&2
            echo "That is what the dev branch is; check against the upstream base instead:" >&2
            echo "  $0 --check --ref origin/master" >&2
            echo "or publish/sync the branch first: ./work.sh publish" >&2
            exit 1
        fi

        tmp="$(mktemp -d "${TMPDIR:-/tmp}/tc-patch-check.XXXXXX")"
        cleanup() { git -C "$SRC" worktree remove --force "$tmp" >/dev/null 2>&1 || rm -rf "$tmp"; }
        trap cleanup EXIT
        git -C "$SRC" worktree add --detach --quiet "$tmp" "$REF"
        # `git apply` on a fresh worktree prints its own diagnostics; keep them
        # unless --quiet, but always report the summary line.
        if [ "$QUIET" = 1 ]; then
            # Keep stderr (git apply's diagnostics) visible; drop the progress.
            run_series "$tmp" "" 0 >/dev/null
        else
            echo "Checking ${#PATCHES[@]} patch(es) against $REF:"
            run_series "$tmp" "" 0
            echo "OK: series applies cleanly to $REF"
        fi
        ;;

    apply|revert)
        if [ "$MODE" = apply ] && [ "$FORCE" = 0 ] && [ -n "$(git -C "$SRC" status --porcelain)" ]; then
            echo "Refusing to apply: $SRC has local changes." >&2
            echo "Run '$0 --revert' first (if the series is applied), or commit/stash them." >&2
            echo "Pass --force to override." >&2
            git -C "$SRC" status -s >&2
            exit 1
        fi
        if [ "$MODE" = apply ] && [ "$FORCE" = 0 ] && [ -f "$SRC/src/server/game/Bots/BotMgr.cpp" ]; then
            echo "Refusing to apply: the local C++ changes are already in $SRC." >&2
            echo "  * committed: you are on the local dev branch (see work.sh status);" >&2
            echo "  * or the series is applied to the working tree already." >&2
            echo "Pass --force to apply on top anyway." >&2
            exit 1
        fi
        if [ "$MODE" = apply ]; then
            run_series "$SRC" "" 0
            echo "Applied ${#PATCHES[@]} patch(es) to $SRC (uncommitted)."
        elif [ "$FORCE" = 0 ] && [ -z "$(git -C "$SRC" status --porcelain)" ] && [ -f "$SRC/src/server/game/Bots/BotMgr.cpp" ]; then
            echo "Refusing to revert: $SRC is clean but already contains the framework sources," >&2
            echo "so the series is committed here (a work.sh dev branch), not applied as a stack." >&2
            echo "Use './work.sh finish' to return to master. Pass --force to reverse-apply anyway." >&2
            exit 1
        else
            run_series "$SRC" "-R" 1
            echo "Reverted ${#PATCHES[@]} patch(es) from $SRC."
        fi
        ;;
esac
