#!/usr/bin/env bash
#
# Build the TrinityCore Docker image locally from the ./trinitycore source tree
# instead of pulling trinitycore/trinitycore:master from Docker Hub.
#
# The image is produced by docker/Dockerfile.trinitycore, which mirrors the
# CircleCI pch job and the contrib/Docker packaging step used upstream.
#
# Usage:
#   ./build-trinitycore.sh [options]
#
# Options:
#   -t, --tag NAME       Image tag to build (default: trinitycore/trinitycore:local)
#   -j, --jobs N         Parallel compile jobs (default: all cores)
#   -b, --build-type T   CMake build type: Release|RelWithDebInfo|Debug (default: Release)
#       --testing        Also build the unit test suite (slower)
#       --no-framework   Do not fetch the framework bundle (vanilla build)
#       --print-plan     Report what would be built (patches applied or not) and exit
#       --no-cache       Do not use Docker's build cache
#       --no-ccache      Disable the persistent ccache build cache
#       --plain          Disable fancy BuildKit progress output
#   -h, --help           Show this help
#
# Environment overrides:
#   IMAGE=trinitycore/trinitycore:local
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$ROOT/trinitycore"
DOCKERFILE="$ROOT/docker/Dockerfile.trinitycore"
IMAGE="${IMAGE:-trinitycore/trinitycore:local}"
JOBS=0
BUILD_TYPE="Release"
BUILD_TESTING=0
NO_CACHE=0
USE_CCACHE=1
APPLY_FRAMEWORK=1
PROGRESS="auto"
PRINT_PLAN=0

log() { printf '\n=== %s ===\n' "$*"; }

usage() {
    cat <<'EOF'
Build the TrinityCore Docker image locally from ./trinitycore.

Usage: ./build-trinitycore.sh [options]

Options:
  -t, --tag NAME       Image tag to build (default: trinitycore/trinitycore:local)
  -j, --jobs N         Parallel compile jobs (default: all cores)
  -b, --build-type T   CMake build type: Release|RelWithDebInfo|Debug (default: Release)
      --testing        Also build the unit test suite (slower)
      --no-framework   Do not fetch the framework bundle (vanilla build)
      --print-plan     Report what would be built (framework fetched or not) and exit
      --no-cache       Do not use Docker's build cache
      --no-ccache      Disable the persistent ccache build cache
      --plain          Disable fancy BuildKit progress output
  -h, --help           Show this help

Environment overrides:
  IMAGE=trinitycore/trinitycore:local
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        -t|--tag)        IMAGE="$2"; shift 2 ;;
        -j|--jobs)       JOBS="$2"; shift 2 ;;
        -b|--build-type) BUILD_TYPE="$2"; shift 2 ;;
        --testing)       BUILD_TESTING=1; shift ;;
        --no-framework)  APPLY_FRAMEWORK=0; shift ;;
        --print-plan)    PRINT_PLAN=1; shift ;;
        --no-cache)      NO_CACHE=1; shift ;;
        --no-ccache)     USE_CCACHE=0; shift ;;
        --plain)         PROGRESS="plain"; shift ;;
        -h|--help)       usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

[ -d "$SRC/.git" ] || { echo "No source clone at $SRC" >&2; exit 1; }
[ -f "$DOCKERFILE" ] || { echo "Missing $DOCKERFILE" >&2; exit 1; }

HEAD_REV="$(git -C "$SRC" rev-parse --short=12 HEAD)"
BRANCH="$(git -C "$SRC" symbolic-ref -q --short HEAD || echo detached)"

log "Source"
printf 'path   : %s\nbranch : %s\ncommit : %s\n' "$SRC" "$BRANCH" "$HEAD_REV"

# The framework belongs on a local branch or in the patch series, never on a
# moved `master`; a local master is the state nobody can reason about later.
if [ "$BRANCH" = "master" ] && git -C "$SRC" rev-parse --verify -q origin/master >/dev/null; then
    if [ "$(git -C "$SRC" rev-parse master)" != "$(git -C "$SRC" rev-parse origin/master)" ]; then
        printf '\nWARNING: local master is not origin/master (%s commit(s) ahead/behind).\n' \
            "$(git -C "$SRC" rev-list --count origin/master..master)"
        printf '         restore it with: git -C %s branch -f master origin/master\n' "$SRC"
    fi
fi

if [ -n "$(git -C "$SRC" status --porcelain)" ]; then
    printf '\nWARNING: trinitycore/ has uncommitted changes; the image revision will be marked dirty.\n'
    git -C "$SRC" status -s
fi

# The Dockerfile fetches the framework bundle into the copied tree, which only
# makes sense when that tree does *not* already contain the framework. Two
# supported ways of having it there already:
#   * HEAD is the local dev branch that has the framework committed (work.sh
#     start), or
#   * the working tree carries it uncommitted (editing in place).
# Detecting it from the tree instead of from the branch means a stale bundle
# cannot quietly produce an image of the wrong thing: if the framework sources
# are present, the bundle is not fetched at all.
FRAMEWORK_MARKER="$SRC/src/server/game/Bots/BotMgr.cpp"
FRAMEWORK_PRESENT=0
[ -f "$FRAMEWORK_MARKER" ] && FRAMEWORK_PRESENT=1

if [ "$APPLY_FRAMEWORK" = 1 ] && [ "$FRAMEWORK_PRESENT" = 1 ]; then
    log "Local C++ changes already present in the working tree"
    printf 'branch : %s\n' "$BRANCH"
    printf 'marker : src/server/game/Bots/BotMgr.cpp\n'
    printf 'action : not fetching the framework bundle on top (APPLY_LOCAL_FRAMEWORK=0)\n'
    APPLY_FRAMEWORK=0
elif [ "$APPLY_FRAMEWORK" = 1 ]; then
    # Preflight the framework bundle before starting a (potentially long)
    # compile. Docker fetches it later; this only checks that the bundle's branch
    # replays onto the current HEAD, in a throwaway worktree, leaving the
    # checkout untouched.
    WORK_SH="$ROOT/local_sql_fixes/cpp/work.sh"
    if [ -x "$WORK_SH" ]; then
        log "Verifying the framework bundle against $HEAD_REV"
        if ! "$WORK_SH" check --ref HEAD; then
            echo "ERROR: the framework bundle does not replay onto $HEAD_REV." >&2
            echo "       Rebase the branch and ./work.sh publish first, or pass --no-framework." >&2
            exit 1
        fi
    else
        echo "WARNING: $WORK_SH not found; skipping the framework preflight" >&2
    fi
else
    log "Local C++ framework disabled (--no-framework)"
fi

if [ "$PRINT_PLAN" = 1 ]; then
    printf 'plan   : APPLY_LOCAL_FRAMEWORK=%s BUILD_TYPE=%s JOBS=%s IMAGE=%s\n' \
        "$APPLY_FRAMEWORK" "$BUILD_TYPE" "$JOBS" "$IMAGE"
    exit 0
fi

image_repo="${IMAGE%%:*}"
image_tag="${IMAGE#*:}"
[ "$image_tag" = "$IMAGE" ] && image_tag="latest"

log "Building image $IMAGE (build-type=$BUILD_TYPE, jobs=$JOBS, ccache=$USE_CCACHE)"
build_args=(
    --file "$DOCKERFILE"
    --tag "$IMAGE"
    --tag "$image_repo:$HEAD_REV"
    --build-arg "BUILD_TYPE=$BUILD_TYPE"
    --build-arg "BUILD_JOBS=$JOBS"
    --build-arg "BUILD_TESTING=$BUILD_TESTING"
    --build-arg "USE_CCACHE=$USE_CCACHE"
    --build-arg "APPLY_LOCAL_FRAMEWORK=$APPLY_FRAMEWORK"
)
[ "$NO_CACHE" = 1 ] && build_args+=(--no-cache)

if docker buildx version >/dev/null 2>&1; then
    DOCKER_BUILDKIT=1 docker buildx build \
        --load \
        --progress "$PROGRESS" \
        "${build_args[@]}" \
        "$ROOT"
else
    echo "docker buildx not available; falling back to plain docker build" >&2
    DOCKER_BUILDKIT=0 docker build "${build_args[@]}" "$ROOT"
fi

log "Built image"
docker image inspect "$IMAGE" \
    --format 'id       : {{.Id}}
created  : {{.Created}}
size     : {{.Size}}'
size="$(docker image inspect "$IMAGE" --format '{{.Size}}' 2>/dev/null || echo 0)"
[ "$size" -gt 0 ] && printf 'size     : %s\n' "$(numfmt --to=iec "$size")"

log "Sanity check (worldserver --version)"
docker run --rm --entrypoint worldserver "$IMAGE" --version 2>/dev/null | head -3 || true

printf '\nLocal image ready: %s\n' "$IMAGE"
printf 'Restart the stack with: docker compose up -d --force-recreate worldserver bnetserver\n'
