#!/usr/bin/env bash
#
# Update the TrinityCore master source clone and rebuild the local Docker image
# from that source, then optionally restart the stack so the worldserver
# auto-updater applies new SQL updates.
#
# Local C++ changes live on a `bots` branch (see framework/README.md); publishing
# exports that branch as framework/bots.bundle for other machines and for recovery.
# The image is built from the committed refs/heads/bots of this clone - not from a
# bundle, and not from this checkout's working tree - so trinitycore/ stays clean
# and this script can always fast-forward origin/master. The identity is resolved by
# tools/build/release-source.sh, the same resolver ./build-trinitycore.sh and
# `docker compose build` use.
#
# Usage:
#   ./update-trinitycore.sh              # pull source + rebuild image, report only
#   ./update-trinitycore.sh --restart    # ... then `docker compose up -d`
#   ./update-trinitycore.sh --skip-build # only fetch source, don't rebuild
#   ./update-trinitycore.sh --no-framework # build vanilla upstream instead of the framework branch
#   ./update-trinitycore.sh --rebase-bots # write a wow_slice brief to rebase the dev branch (never rebases here)
#   ./update-trinitycore.sh --help        # show this help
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
RESOLVER="$ROOT/tools/build/release-source.sh"
BUNDLE="$ROOT/framework/bots.bundle"
# log/info/die and the shared calls: tools/stack/lib.sh (one definition, shared with stack.sh).
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"
RESTART=0
SKIP_BUILD=0
APPLY_FRAMEWORK=1
REBASE_BOTS=0

for arg in "$@"; do
    case "$arg" in
        --restart)    RESTART=1 ;;
        --skip-build) SKIP_BUILD=1 ;;
        --no-framework) APPLY_FRAMEWORK=0 ;;
        --rebase-bots) REBASE_BOTS=1 ;;
        -h|--help)    usage_from 2 "${BASH_SOURCE[0]}"; exit 0 ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

[ -d "$SRC/.git" ] || die "No git clone at $SRC"
current_branch="$(git -C "$SRC" symbolic-ref -q --short HEAD || true)"
if [ "$current_branch" != "$BRANCH" ]; then
    echo "trinitycore/ is on '${current_branch:-detached HEAD}', expected '$BRANCH'." >&2
    echo "This script only fast-forwards master; the local C++ work lives on its own" >&2
    echo "branch (see framework/work.sh)." >&2
    echo "Switch back with: git -C $SRC checkout $BRANCH" >&2
    echo "or, if '${current_branch}' is the local dev branch: ./framework/work.sh finish" >&2
    exit 1
fi
if [ -n "$(git -C "$SRC" status --porcelain)" ]; then
    echo "trinitycore/ has local changes; commit/stash them first:" >&2
    git -C "$SRC" status -s >&2
    echo >&2
    echo "In-place edits of the framework belong on the '$BRANCH' branch there" >&2
    echo "(\"git -C $SRC checkout bots\") - see framework/README.md." >&2
    exit 1
fi

log "Fetching origin/$BRANCH"
git -C "$SRC" fetch --prune origin "$BRANCH"

local_rev="$(git -C "$SRC" rev-parse --short=12 HEAD)"
remote_rev="$(git -C "$SRC" rev-parse --short=12 "origin/$BRANCH")"
printf 'source local  : %s\nsource origin : %s\n' "$local_rev" "$remote_rev"

# The exported bundle is distribution state, not a build input: the drift between
# it and the branch is reported further down and the rebuild is never gated on it.
# `framework/work.sh check` stays the bundle preflight for publishing and promotion,
# which is where that invariant belongs (and it is the only step that needs node).

if [ "$local_rev" != "$remote_rev" ]; then
    log "Fast-forwarding $SRC"
    git -C "$SRC" merge --ff-only "origin/$BRANCH"
else
    log "Source already current"
fi

head_rev="$(git -C "$SRC" rev-parse --short=12 HEAD)"
printf 'source HEAD   : %s\n' "$head_rev"

# The local C++ work also lives on a `bots` branch (see framework/README.md and
# work.sh). master just moved, so that branch is now behind it: report it here,
# and --rebase-bots writes the wow_slice brief that rebases it (never here). The published bundle is unaffected
# either way; this only keeps the development branch current.
BOTS_BRANCH="${BOTS_BRANCH:-bots}"
if git -C "$SRC" show-ref --verify --quiet "refs/heads/$BOTS_BRANCH"; then
    behind="$(git -C "$SRC" rev-list --count "$BOTS_BRANCH..origin/$BRANCH")"
    ahead="$(git -C "$SRC" rev-list --count "origin/$BRANCH..$BOTS_BRANCH")"
    printf 'branch %-6s: %s commit(s) ahead, %s behind origin/%s\n' "$BOTS_BRANCH" "$ahead" "$behind" "$BRANCH"
    if [ "$behind" != 0 ]; then
        if [ "$REBASE_BOTS" = 1 ]; then
            # Never rebase in the main checkout (item 534 gap 4): a 600-700 commit rebase, its build and
            # its boot are a slice's job (rebase459 and rebase533 did exactly this). Emit the brief.
            up_full="$(git -C "$SRC" rev-parse "origin/$BRANCH")"
            up10="${up_full:0:10}"
            bots_tip="$(git -C "$SRC" rev-parse --short=12 "$BOTS_BRANCH")"
            up_subject="$(git -C "$SRC" log -1 --format=%s "origin/$BRANCH")"
            brief_dir="${REBASE_BRIEF_DIR:-${TMPDIR:-/tmp}}"
            brief="$brief_dir/rebase-brief-$up10.md"
            mkdir -p "$brief_dir"
            cat > "$brief" <<BRIEF
# wow_slice brief: rebase $BOTS_BRANCH onto upstream $up10

Upstream: origin/$BRANCH = $up_full ("$up_subject").
Branch $BOTS_BRANCH (tip $bots_tip) is $ahead commit(s) ahead and $behind behind origin/$BRANCH.
Slice name: rebase$up10 (stack.sh needs a lowercase name). Reference runs: trinitycore/docs/evidence/rebase459/NOTES.md and
rebase533/NOTES.md (what conflicted, what the build and boot looked like).

Goal: $BOTS_BRANCH rebased onto $up_full in the slice branch, built, booted and checked. Do NOT rebase in the
main checkout, touch live configs/trinitycore/, or promote. Commit before teardown, then hold the stack
(./stack.sh hold rebase$up10 "item N: bots rebased on $up10" + ./stack.sh down rebase$up10).

Steps
1. Client data: the new core expects the client build its newest sql/updates/auth build_info row names.
   ./stack.sh new refuses a data/BUILD mismatch (--allow-build-mismatch opts out). Create the slice with
   ./stack.sh new rebase$up10 --no-start so a stale data/ cannot crash-loop a boot you wait for.
2. In the slice tree (stacks/active/rebase$up10/tree, branch slice/rebase$up10, from $BOTS_BRANCH):
   git fetch origin $BRANCH && git rebase origin/$BRANCH. On a conflict keep upstream's change and re-apply the
   framework's addition (459: WorldSession.h, MailHandler.cpp), git rebase --continue; never skip or empty a
   commit. Record every stop (file, framework commit, resolution) in NOTES.md.
3. Verify the rebase: git rev-list --count origin/$BRANCH..HEAD (expect $ahead), git merge-base --is-ancestor
   origin/$BRANCH HEAD = 0, and git diff <old base> HEAD --stat equal to the old base..$bots_tip stat.
4. Migration ids: a fork file whose id is not newer than upstream's newest in that stream is re-homed (upstream's
   id wins): tools/sql-migration/wow-sql-migration check --stack rebase$up10, then next for a free id. The
   fork's file gets a NEW id; never edit an applied one (safety contract 2).
5. If the client build moved, the main session re-extracts (./extract-client-data.sh stages in data.new and
   swaps atomically; a slice does not run it). If DB2Metadata.h changed, regenerate the wowdb2 tables
   (python3 dev-tools/wowdb2/gen_tables.py is a root-repo tools write: report it, do not write it from the slice).
6. Build and boot: ./dev-loop.sh --stack rebase$up10 --force (--build-only first if data/ is not ready).
   Startcheck: the worldserver reports ready; ./stack.sh rev rebase$up10 ok; Server.log counts of
   "Incorrect layout hash", "Unknown column", "Missing name", SIGSEGV/Assertion are 0
   (tools/observe/observe rebase$up10 logs --match count); wow-sql-migration check verdict ok, pending 0;
   ./stack.sh bots rebase$up10 shows a bot online.
7. Evidence: docs/evidence/rebase$up10/NOTES.md (tree-relative) in the 459/533 shape: Result (commit count,
   ancestor check), Conflicts, Hazards reviewed (DB2 layouts, opcode renumbering, SQL ids), Build/boot,
   State. Commit it with the rebase. Runtime cap 50 minutes: commit early.
BRIEF
            log "Rebase brief for a wow_slice (nothing was rebased here): $brief"
            cat "$brief"
            echo "-> hand it to the wow_slice agent as is (CLAUDE.md Cost routing picks Claude vs delegate)."
        else
            echo "  -> the development branch is behind: ./framework/work.sh rebase (or --rebase-bots for a wow_slice brief)"
        fi
    fi
fi

if [ "$SKIP_BUILD" = 0 ]; then
    log "Rebuilding local Docker image $IMAGE"
    if [ "$APPLY_FRAMEWORK" = 1 ]; then
        (cd "$ROOT" && ./build-trinitycore.sh --tag "$IMAGE")
    else
        (cd "$ROOT" && ./build-trinitycore.sh --tag "$IMAGE" --no-framework)
    fi
fi

log "Verifying image"
if image_exists "$IMAGE"; then
    mode=framework
    [ "$APPLY_FRAMEWORK" = 1 ] || mode=vanilla
    expected_branch=bots
    [ "$mode" = "framework" ] || expected_branch=master

    # The source the image *should* be: the committed bots revision (framework) or
    # the upstream revision (vanilla). Resolved by the same resolver the build uses,
    # so this cannot disagree with build-trinitycore.sh.
    source_plan="$("$RESOLVER" --mode "$mode" --repo "$SRC" --bundle "$BUNDLE" 2>/dev/null || true)"
    expected_rev="$(printf '%s\n' "$source_plan" | sed -n 's/^SOURCE_REV=//p')"
    printf 'source        : %s (%s)\n' "${expected_rev:-unknown}" "$mode"

    img_line="$(docker run --rm --entrypoint worldserver "$IMAGE" --version 2>/dev/null | head -1 || true)"
    img_rev="$(printf '%s' "$img_line" | awk '{print $3}')"
    img_base="${img_rev%+}"
    printf 'image commit  : %s\n' "${img_rev:-unknown}"
    printf 'image stamp   : %s\n' \
        "$(docker run --rm --entrypoint cat "$IMAGE" /etc/wowmidnight-build-identity 2>/dev/null \
            | sed -n 's/^revision=//p' || true)"

    if [ -z "$expected_rev" ]; then
        echo "WARNING: could not resolve the expected source revision (run ./build-trinitycore.sh --print-plan)."
    elif [ -z "$img_base" ]; then
        echo "WARNING: worldserver --version reported no revision; cannot compare against the $mode source ($expected_rev)."
    elif [ "$img_base" != "${expected_rev:0:${#img_base}}" ]; then
        echo "WARNING: image commit ($img_base) does not match the $mode source ($expected_rev)."
        echo "         Re-run without --skip-build to rebuild."
    else
        echo "image is $mode source ${expected_rev:0:12} - as expected."
    fi
    case "$img_line" in
    *"($expected_branch branch)"*) ;;
    *) echo "WARNING: the image does not report '($expected_branch branch)': ${img_line:-<none>}" ;;
    esac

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
    "$ROOT/tools/hooks/statusline-refresh.sh" >/dev/null 2>&1 || true # item 539
    echo "Watch: docker logs -f wowmidnight-worldserver"
else
    echo
    echo "Source + image updated. Apply with:"
    echo "  ./update-trinitycore.sh --restart   # recreate servers, apply new SQL"
    echo "  (or manually: docker compose up -d --force-recreate worldserver bnetserver)"
fi
