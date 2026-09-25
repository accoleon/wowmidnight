#!/usr/bin/env bash
#
# Update the TrinityCore master source clone and rebuild the local Docker image
# from that source, then optionally restart the stack so the worldserver
# auto-updater applies new SQL updates.
#
# Local C++ changes live as an out-of-tree patch series in
# local_sql_fixes/cpp/patches (see local_sql_fixes/cpp/README.md). They are
# applied by docker/Dockerfile.trinitycore at build time, so trinitycore/ stays
# clean and this script can always fast-forward origin/master. If the series no
# longer applies after an upstream update, the script aborts *before* building
# and tells you to rebase it.
#
# Usage:
#   ./update-trinitycore.sh              # pull source + rebuild image, report only
#   ./update-trinitycore.sh --restart    # ... then `docker compose up -d`
#   ./update-trinitycore.sh --skip-build # only fetch source, don't rebuild
#   ./update-trinitycore.sh --no-patches # ignore the local patch series
#   ./update-trinitycore.sh --rebase-bots # also rebase the local dev branch
#
# Env overrides:
#   IMAGE=trinitycore/trinitycore:local
#   BRANCH=master
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$ROOT/trinitycore"
IMAGE="${IMAGE:-trinitycore/trinitycore:local}"
BRANCH="${BRANCH:-master}"
PATCH_HELPER="$ROOT/local_sql_fixes/cpp/apply-patches.sh"
RESTART=0
SKIP_BUILD=0
APPLY_PATCHES=1
REBASE_BOTS=0

shopt -s nullglob
LOCAL_PATCHES=("$ROOT"/local_sql_fixes/cpp/patches/*.patch)
shopt -u nullglob
for arg in "$@"; do
    case "$arg" in
        --restart)    RESTART=1 ;;
        --skip-build) SKIP_BUILD=1 ;;
        --no-patches) APPLY_PATCHES=0 ;;
        --rebase-bots) REBASE_BOTS=1 ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

log() { printf '\n=== %s ===\n' "$*"; }

[ -d "$SRC/.git" ] || { echo "No git clone at $SRC"; exit 1; }
current_branch="$(git -C "$SRC" symbolic-ref -q --short HEAD || true)"
if [ "$current_branch" != "$BRANCH" ]; then
    echo "trinitycore/ is on '${current_branch:-detached HEAD}', expected '$BRANCH'." >&2
    echo "This script only fast-forwards master; the local C++ work lives on its own" >&2
    echo "branch (see local_sql_fixes/cpp/work.sh)." >&2
    echo "Switch back with: git -C $SRC checkout $BRANCH" >&2
    echo "or, if '${current_branch}' is the local dev branch: ./work.sh finish" >&2
    exit 1
fi
if [ -n "$(git -C "$SRC" status --porcelain)" ]; then
    echo "trinitycore/ has local changes; commit/stash them first:" >&2
    git -C "$SRC" status -s >&2
    echo >&2
    echo "If they are the local patch series, revert it with:" >&2
    echo "  $PATCH_HELPER --revert" >&2
    exit 1
fi

log "Fetching origin/$BRANCH"
git -C "$SRC" fetch --prune origin "$BRANCH"

local_rev="$(git -C "$SRC" rev-parse --short=12 HEAD)"
remote_rev="$(git -C "$SRC" rev-parse --short=12 "origin/$BRANCH")"
printf 'source local  : %s\nsource origin : %s\n' "$local_rev" "$remote_rev"

# Verify the out-of-tree patch series still applies to the *new* upstream head
# before changing anything. On failure the source is left at local_rev (still
# buildable) and no image is rebuilt.
if [ "$APPLY_PATCHES" = 1 ] && [ "$SKIP_BUILD" = 0 ]; then
    if [ -x "$PATCH_HELPER" ]; then
        log "Verifying local C++ patch series against origin/$BRANCH"
        if ! "$PATCH_HELPER" --check --ref "origin/$BRANCH"; then
            echo >&2
            echo "ERROR: local patch series no longer applies to origin/$BRANCH ($remote_rev)." >&2
            echo "       Rebase local_sql_fixes/cpp/patches/ first:" >&2
            echo "         see local_sql_fixes/cpp/README.md (\"Rebasing after an upstream conflict\")" >&2
            echo "       Source left at $local_rev; nothing was built." >&2
            exit 1
        fi
    else
        echo "WARNING: $PATCH_HELPER not found; skipping patch preflight" >&2
    fi
fi

if [ "$local_rev" != "$remote_rev" ]; then
    log "Fast-forwarding $SRC"
    git -C "$SRC" merge --ff-only "origin/$BRANCH"
else
    log "Source already current"
fi

head_rev="$(git -C "$SRC" rev-parse --short=12 HEAD)"
printf 'source HEAD   : %s\n' "$head_rev"

# The local C++ work also lives on a `bots` branch (see local_sql_fixes/cpp/README.md
# and work.sh). master just moved, so that branch is now behind it: report it here,
# and optionally rebase it with --rebase-bots. The published patch series is
# unaffected either way; this only keeps the development branch current.
BOTS_BRANCH="${BOTS_BRANCH:-bots}"
if git -C "$SRC" show-ref --verify --quiet "refs/heads/$BOTS_BRANCH"; then
    behind="$(git -C "$SRC" rev-list --count "$BOTS_BRANCH..origin/$BRANCH")"
    ahead="$(git -C "$SRC" rev-list --count "origin/$BRANCH..$BOTS_BRANCH")"
    printf 'branch %-6s: %s commit(s) ahead, %s behind origin/%s\n' "$BOTS_BRANCH" "$ahead" "$behind" "$BRANCH"
    if [ "$behind" != 0 ]; then
        if [ "$REBASE_BOTS" = 1 ]; then
            log "Rebasing $BOTS_BRANCH onto origin/$BRANCH"
            current="$(git -C "$SRC" symbolic-ref -q --short HEAD || true)"
            if [ "$current" = "$BOTS_BRANCH" ]; then
                echo "(the checkout is the branch being rebased; do it from a clean tree instead: ./work.sh rebase)" >&2
            else
                git -C "$SRC" rebase --autostash "$BOTS_BRANCH" >/dev/null 2>&1 \
                    && echo "rebased; run ./work.sh status (and ./work.sh publish if the series should follow)" \
                    || echo "rebase of '$BOTS_BRANCH' needs attention: ./work.sh rebase"
            fi
        else
            echo "  -> the development branch is behind: ./work.sh rebase (or --rebase-bots)"
        fi
    fi
fi

if [ "$SKIP_BUILD" = 0 ]; then
    log "Rebuilding local Docker image $IMAGE"
    if [ "$APPLY_PATCHES" = 1 ]; then
        (cd "$ROOT" && ./build-trinitycore.sh --tag "$IMAGE")
    else
        (cd "$ROOT" && ./build-trinitycore.sh --tag "$IMAGE" --no-patches)
    fi
fi

log "Verifying image"
if docker image inspect "$IMAGE" >/dev/null 2>&1; then
    img_rev="$(docker run --rm --entrypoint worldserver "$IMAGE" --version 2>/dev/null | head -1 | awk '{print $3}' || true)"
    img_base="${img_rev%+}"
    printf 'source HEAD   : %s\nimage commit  : %s\n' "$head_rev" "${img_rev:-unknown}"
    if [ -n "$img_base" ] && [ "$img_base" != "$head_rev" ]; then
        echo "WARNING: image commit ($img_base) does not match source HEAD ($head_rev)."
        echo "         Re-run without --skip-build to rebuild."
    fi
    if [ "$img_rev" != "$img_base" ]; then
        echo "image includes the local C++ patch series (revision '$img_rev')."
    elif [ "$APPLY_PATCHES" = 1 ] && [ "${#LOCAL_PATCHES[@]}" -gt 0 ]; then
        echo "WARNING: local patches exist but image revision is not marked as patched."
    fi

    log "TDB base files expected by the image"
    img_tdb="$(docker run --rm --entrypoint sh "$IMAGE" -c 'grep -aoE "TDB_[A-Za-z0-9._-]+\.sql" /usr/local/bin/worldserver | sort -u' || true)"
    printf '%s\n' "${img_tdb:-<none>}"
    missing=0
    for f in $img_tdb; do
        if [ ! -f "$ROOT/tdb/$f" ]; then
            echo "  MISSING ./tdb/$f (only used to auto-populate an empty DB)"
            missing=1
        fi
    done
    [ "$missing" = 1 ] && echo "  -> run ./update-tdb.sh to fetch the matching TDB release"
else
    echo "Image $IMAGE not found (use ./build-trinitycore.sh)" >&2
fi

if [ "$RESTART" = 1 ]; then
    log "Restarting stack (auto-updater applies new SQL)"
    # Docker Compose only tracks the image *tag*, so a rebuilt image is not picked
    # up by a plain `up`; force-recreate the two server containers.
    (cd "$ROOT" && docker compose up -d --force-recreate worldserver bnetserver)
    echo "Watch: docker logs -f wowmidnight-worldserver"
else
    echo
    echo "Source + image updated. Apply with:"
    echo "  ./update-trinitycore.sh --restart   # recreate servers, apply new SQL"
    echo "  (or manually: docker compose up -d --force-recreate worldserver bnetserver)"
fi
