#!/usr/bin/env bash
#
# Build the TrinityCore Docker image locally from an explicit, committed source
# revision instead of pulling trinitycore/trinitycore:master from Docker Hub.
#
#   framework mode (default)
#     Source = the committed ref refs/heads/bots of ./trinitycore (an explicit,
#     clean revision you committed). Publishing it (./framework/work.sh publish)
#     exports it to framework/bots.bundle for other machines and for recovery; a
#     bundle that lags behind the branch does NOT block or change a build.
#
#   vanilla mode (--no-framework)
#     Source = the upstream revision (origin/master), checked out in the builder
#     whatever this checkout is on.
#
# The image is produced by docker/Dockerfile.trinitycore, which enforces the same
# identity rules and resolves the same commit (tools/build/release-source.sh on
# the host). The compile runs in a container like a slice's builder and shares the
# slices' ccache (tools/build/release-container.sh); the Dockerfile packages its
# result. With --in-image the Dockerfile's own compile stage runs instead, as in
# `docker compose build` (select-source.sh + stage-source.sh + release-build.sh in
# the builder, its objects and ccache in BuildKit cache mounts). Both are
# incremental and reconfigure when the revision, the source-file membership or the
# toolchain/configure identity changes (docs/build-tooling.md).
#
# Usage:
#   ./build-trinitycore.sh [options]
#
# Options:
#   -t, --tag NAME       Image tag to build (default: trinitycore/trinitycore:local)
#   -j, --jobs N         Parallel compile jobs (default: all cores)
#   -b, --build-type T   CMake build type: Release|RelWithDebInfo|Debug (default: Release)
#   -r, --rev SHA        Build exactly this revision (default: the selected branch tip)
#       --testing        Also build the unit test suite (slower)
#       --no-framework   Build vanilla upstream instead of the framework branch
#       --print-plan     Report the resolved source identity and build arguments
#                        (writes nothing, builds nothing) and exit
#       --json           Print the identity as one JSON object (implies --print-plan),
#                        for tools that would otherwise parse the text
#       --in-image       Compile in the Dockerfile's own stage, with a ccache of its own
#                        (--no-cache and --force-run imply it)
#       --no-cache       Do not use Docker's layer cache. On this daemon BuildKit
#                        also serves the builder RUN's cache mounts empty, so this
#                        is always a cold full build; use --force-run to re-run
#                        that step against the existing /cache and ccache instead
#       --force-run      Re-execute the builder RUN with the cache mounts intact
#                        (a fresh RUN cache key; not Docker's --no-cache*): re-runs
#                        the step against the existing /cache and ccache, so it
#                        shows what a warm rebuild actually recompiles (normally
#                        nothing)
#       --no-ccache      Disable ccache inside the build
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
RESOLVER="$ROOT/tools/build/release-source.sh"
# log/info/die and the shared calls: tools/stack/lib.sh (one definition, shared with stack.sh).
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"
# The build-marker protocol, shared with dev-loop.sh: this build announces itself with the same marker
# so the dev loops divide the host's compile budget by it too.
MARKER_LIB="$ROOT/tools/build/build-marker.sh"
[ -f "$MARKER_LIB" ] || die "missing $MARKER_LIB (the build-marker protocol)"
# shellcheck source=tools/build/build-marker.sh
source "$MARKER_LIB"
# The bounded output contract (roadmap item 384): the docker build's verbose log stays small (verdict,
# first error, tail) and its full log is one Read away on the host, instead of the model seeing a wall
# of BuildKit output (or, on failure, only the first 4000 chars).
BOUNDED_OUT_LIB="$ROOT/tools/lib/bounded-out.sh"
[ -f "$BOUNDED_OUT_LIB" ] || die "missing $BOUNDED_OUT_LIB (the bounded output contract)"
# shellcheck source=tools/lib/bounded-out.sh
source "$BOUNDED_OUT_LIB"
BUNDLE="$ROOT/framework/bots.bundle"
IMAGE="${IMAGE:-trinitycore/trinitycore:local}"
CACHE_ID="wowmidnight-trinity-images"
# The release build's base image: the upstream builder image *plus mold*, produced by
# docker/Dockerfile.builder and on no registry. Built below when absent.
BUILDER_BASE_IMAGE="${BUILDER_BASE_IMAGE:-trinitycore/circle-ci:debian-13-builder-mold}"
JOBS=0
BUILD_TYPE="Release"
APPLY_FRAMEWORK=1
BUILD_TESTING=0
NO_CACHE=0
FORCE_RUN=0
IN_IMAGE=0
USE_CCACHE=1
PROGRESS="auto"
PRINT_PLAN=0
AS_JSON=0
REQUESTED_REV=""

usage() { usage_from 2 "${BASH_SOURCE[0]}"; }

while [ $# -gt 0 ]; do
    case "$1" in
        -t|--tag)        IMAGE="$2"; shift 2 ;;
        -j|--jobs)       JOBS="$2"; shift 2 ;;
        -b|--build-type) BUILD_TYPE="$2"; shift 2 ;;
        -r|--rev)        REQUESTED_REV="$2"; shift 2 ;;
        --testing)       BUILD_TESTING=1; shift ;;
        --no-framework)  APPLY_FRAMEWORK=0; shift ;;
        --print-plan)    PRINT_PLAN=1; shift ;;
        --json)          AS_JSON=1; PRINT_PLAN=1; shift ;;
        --in-image)      IN_IMAGE=1; shift ;;
        --no-cache)      NO_CACHE=1; IN_IMAGE=1; shift ;;
        --force-run)     FORCE_RUN=1; IN_IMAGE=1; shift ;;
        --no-ccache)     USE_CCACHE=0; shift ;;
        --plain)         PROGRESS="plain"; shift ;;
        -h|--help)       usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

[ -d "$SRC/.git" ] || die "No source clone at $SRC (run ./update-trinitycore.sh)"
[ -f "$DOCKERFILE" ] || die "Missing $DOCKERFILE"
[ -x "$RESOLVER" ] || die "Missing $RESOLVER"

MODE=framework
[ "$APPLY_FRAMEWORK" = 1 ] || MODE=vanilla

# Resolve the source identity once. release-source.sh refuses (never guesses):
# exit 2 no refs/heads/bots (framework), 4 no upstream revision (vanilla),
# 5 no clone, 6 a linked worktree (slice work builds with ./dev-loop.sh).
SOURCE_PLAN="$("$RESOLVER" --mode "$MODE" --repo "$SRC" --bundle "$BUNDLE")"
rs() { printf '%s\n' "$SOURCE_PLAN" | sed -n "s/^$1=//p"; }

SRC_PATH="$(rs SRC)"
SOURCE_REV="$(rs SOURCE_REV)"
BOTS_TIP="$(rs BOTS_TIP)"
UPSTREAM_REV="$(rs UPSTREAM_REV)"
DIRTY="$(rs DIRTY)"
BUNDLE_SHA256="$(rs BUNDLE_SHA256)"
BUNDLE_SYNC="$(rs BUNDLE_SYNC)"

if [ -n "$REQUESTED_REV" ]; then
    if ! git -C "$SRC" cat-file -e "${REQUESTED_REV}^{commit}" 2>/dev/null; then
        die "--rev $REQUESTED_REV is not a commit in $SRC"
    fi
    # An explicit revision must still be the selected one, not an unrelated commit:
    # a framework image is the bots branch, a vanilla image is upstream.
    if [ "$MODE" = "framework" ]; then
        if ! git -C "$SRC" merge-base --is-ancestor "$REQUESTED_REV" "$BOTS_TIP" 2>/dev/null; then
            die "--rev $REQUESTED_REV is not on refs/heads/bots ($BOTS_TIP).
       A framework image is built from that branch; commit and pick a revision on it."
        fi
    else
        UPSTREAM_REV="$(git -C "$SRC" rev-parse "${REQUESTED_REV}^{commit}")"
    fi
    SOURCE_REV="$(git -C "$SRC" rev-parse "${REQUESTED_REV}^{commit}")"
fi

SOURCE_SHORT="${SOURCE_REV:0:12}"

if [ "$AS_JSON" = 0 ]; then
    log "Release source identity"
    printf 'mode        : %s\n' "$MODE"
    printf 'source rev  : %s\n' "$SOURCE_REV"
    if [ "$MODE" = "framework" ]; then
        printf 'local bots  : %s (refs/heads/bots)\n' "$BOTS_TIP"
        printf 'bots rev    : %s\n' "$SOURCE_REV"
    else
        printf 'upstream rev: %s\n' "$UPSTREAM_REV"
    fi
    printf 'bundle      : framework/bots.bundle %s (distribution only; not a build input)\n' "$BUNDLE_SYNC"
    printf 'bundle sha  : %s\n' "$BUNDLE_SHA256"
    printf 'checkout    : %s (%s)\n' "$SRC_PATH" \
        "$([ "$DIRTY" = yes ] && echo "modified tracked files - NOT part of the build" || echo "clean")"
    printf 'image       : %s\n' "$IMAGE"
    printf 'build cache : persistent (id=%s; reconfigured when the revision, the source-file set or the toolchain changes)\n' "$CACHE_ID"
    printf 'preflight   : none (a build does not require the bundle to be publishable)\n'
fi

# A release image is the committed revision or nothing. The working tree is not a
# source here, so modified tracked files are a refusal rather than a warning: the
# caller is editing code and would otherwise get an image without those edits.
# A plan (--print-plan / --json) resolves and writes nothing, so it emits first
# and never consults the working tree; the refusal is the build path's.
if [ "$PRINT_PLAN" = 0 ] && [ "$DIRTY" = yes ]; then
    if [ "$MODE" = "framework" ]; then
        cat >&2 <<EOF

ERROR: $SRC has modified tracked files, but a release image is built from the
       committed revisions on refs/heads/bots, never from the working tree.
       Commit them (or stash), then build again:

         git -C $SRC add -A && git -C $SRC commit
         ./build-trinitycore.sh

       (./framework/work.sh publish afterwards is distribution, not a
       precondition; --no-framework builds upstream instead.)
EOF
        git -C "$SRC" status -s >&2
        exit 1
    fi
    printf '\nnote: %s has modified tracked files; a vanilla build uses %s and\n' "$SRC" "$UPSTREAM_REV"
    printf '      ignores the working tree entirely.\n'
fi

image_repo="${IMAGE%%:*}"
image_tag="${IMAGE#*:}"
[ "$image_tag" = "$IMAGE" ] && image_tag="latest"

build_args=(
    --file "$DOCKERFILE"
    --tag "$IMAGE"
    --tag "$image_repo:$SOURCE_SHORT"
    --build-arg "BUILD_TYPE=$BUILD_TYPE"
    --build-arg "BUILD_JOBS=$JOBS"
    --build-arg "BUILD_TESTING=$BUILD_TESTING"
    --build-arg "USE_CCACHE=$USE_CCACHE"
    --build-arg "APPLY_LOCAL_FRAMEWORK=$APPLY_FRAMEWORK"
)
if [ "$MODE" = "framework" ]; then
    build_args+=(--build-arg "BOTS_REV=$SOURCE_REV")
else
    build_args+=(--build-arg "UPSTREAM_REV=$UPSTREAM_REV")
fi
[ "$NO_CACHE" = 1 ] && build_args+=(--no-cache)
# --force-run bumps the builder RUN's cache key (a fresh ARG value) so the step
# re-executes with the /cache and ccache mounts intact. --no-cache-filter=builder
# does NOT do this on this daemon: it serves the RUN's cache mounts empty, so it
# is a cold full build, not an observation of incremental work.
[ "$FORCE_RUN" = 1 ] && build_args+=(--build-arg "FORCE_RUN=$(date +%s)")

if [ "$AS_JSON" = 1 ]; then
    json_str() { printf '"%s"' "$(printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g')"; }
    printf '{"mode":%s,"source_rev":%s,"bots_rev":%s,"upstream_rev":%s,' \
        "$(json_str "$MODE")" "$(json_str "$SOURCE_REV")" \
        "$(json_str "$BOTS_TIP")" "$(json_str "$UPSTREAM_REV")"
    printf '"bundle":%s,"bundle_sha256":%s,"bundle_sync":%s,' \
        "$(json_str "framework/bots.bundle")" "$(json_str "$BUNDLE_SHA256")" "$(json_str "$BUNDLE_SYNC")"
    printf '"dirty":%s,"checkout":%s,"image":%s,' \
        "$([ "$DIRTY" = yes ] && echo true || echo false)" "$(json_str "$SRC_PATH")" "$(json_str "$IMAGE")"
    printf '"tags":[%s,%s],"build_cache":%s,"preflight":%s,' \
        "$(json_str "$IMAGE")" "$(json_str "$image_repo:$SOURCE_SHORT")" \
        "$(json_str "id=$CACHE_ID")" "$(json_str "none")"
    printf '"build_type":%s,"build_jobs":%s,"build_testing":%s,"use_ccache":%s,"apply_local_framework":%s,"force_run":%s}\n' \
        "$(json_str "$BUILD_TYPE")" "$(json_str "$JOBS")" "$(json_str "$BUILD_TESTING")" \
        "$(json_str "$USE_CCACHE")" "$(json_str "$APPLY_FRAMEWORK")" \
        "$([ "$FORCE_RUN" = 1 ] && echo true || echo false)"
    exit 0
fi

if [ "$PRINT_PLAN" = 1 ]; then
    printf 'tags        : %s %s\n' "$IMAGE" "$image_repo:$SOURCE_SHORT"
    printf 'build args  : %s\n' "${build_args[*]}"
    printf 'context     : %s\n' "$ROOT"
    printf 'frontend    : %s\n' "$(docker buildx version >/dev/null 2>&1 && echo buildx || echo docker)"
    printf 'note        : --print-plan resolved and wrote nothing; no image was built\n'
    exit 0
fi

# docker/Dockerfile.trinitycore FROMs the derived base image, which is not on any registry: on a fresh
# host, or after `docker image prune`, the build would die at its FROM line ("not found"). Build it here
# (a three-second layer) so the documented one-command path keeps working.
if ! image_exists "$BUILDER_BASE_IMAGE"; then
    log "Building the builder base image $BUILDER_BASE_IMAGE (docker/Dockerfile.builder)"
    bounded_run "build-trinitycore-base" -- docker build -f "$ROOT/docker/Dockerfile.builder" -t "$BUILDER_BASE_IMAGE" "$ROOT"
fi

# Announce this build to every dev loop (tools/build/build-marker.sh, the same protocol a cycle uses):
# the image's own compile runs at -j$(nproc) inside BuildKit, which `builder_jobs` cannot see, so a
# dev-loop build starting beside it took the full -j28 on top of it (2026-10-01 audit). The marker
# lives in the live loop's build directory, which is one of the two directories builder_jobs scans.
IMAGE_BUILD_MARKER="$(build_marker_start "$ROOT/build/dev-loop")"
trap 'build_marker_stop "$IMAGE_BUILD_MARKER"' EXIT

log "Building image $IMAGE from $MODE source ${SOURCE_SHORT} (build-type=$BUILD_TYPE, jobs=$JOBS, ccache=$USE_CCACHE)"
if docker buildx version >/dev/null 2>&1; then
    if [ "$IN_IMAGE" = 0 ]; then
        compiled="$(mktemp)"
        trap 'build_marker_stop "$IMAGE_BUILD_MARKER"; rm -f "$compiled"' EXIT
        bounded_run "build-trinitycore-compile" -- env TRINITY_BUILD_TYPE="$BUILD_TYPE" \
            TRINITY_BUILD_TESTING="$BUILD_TESTING" TRINITY_USE_CCACHE="$USE_CCACHE" BUILDER_IMAGE="$BUILDER_BASE_IMAGE" \
            "$ROOT/tools/build/release-container.sh" --repo "$SRC_PATH" --rev "$SOURCE_REV" --mode "$MODE" \
            --jobs "$JOBS" --result "$compiled"
        # The compiled tree stands for the Dockerfile's compile stage, which then does not run.
        build_args+=(--build-context "builder=$(cat "$compiled")")
    fi
    bounded_run "build-trinitycore" -- env DOCKER_BUILDKIT=1 docker buildx build \
        --load \
        --progress "$PROGRESS" \
        "${build_args[@]}" \
        "$ROOT"
else
    [ "$FORCE_RUN" = 1 ] && die "--force-run needs BuildKit (docker buildx is not available)"
    echo "docker buildx not available; falling back to plain docker build" >&2
    bounded_run "build-trinitycore" -- env DOCKER_BUILDKIT=0 docker build "${build_args[@]}" "$ROOT"
fi
# The compile is over; identity verification below is cheap and must not hold a slot in every dev
# loop's budget (the EXIT trap still covers a failure before this line).
build_marker_stop "$IMAGE_BUILD_MARKER"
IMAGE_BUILD_MARKER=""

log "Built image"
docker image inspect "$IMAGE" \
    --format 'id       : {{.Id}}
created  : {{.Created}}
size     : {{.Size}}'
size="$(docker image inspect "$IMAGE" --format '{{.Size}}' 2>/dev/null || echo 0)"
[ "$size" -gt 0 ] && printf 'size     : %s\n' "$(numfmt --to=iec "$size")"
printf 'tags     : %s %s\n' "$IMAGE" "$image_repo:$SOURCE_SHORT"

# Two oracles, checked rather than printed: the identity file says what the build
# recorded, worldserver --version says what the binary really thinks it is. A
# mismatch means the image and its stamp disagree, which is exactly the failure
# this whole path exists to make impossible.
log "Verifying image identity"
identity="$(docker run --rm --entrypoint cat "$IMAGE" /etc/wowmidnight-build-identity 2>/dev/null || true)"
version="$(docker run --rm --entrypoint worldserver "$IMAGE" --version 2>/dev/null | head -1 || true)"

fail=0
ident_errors=""
ident_mode="$(printf '%s\n' "$identity" | sed -n 's/^source-mode=//p')"
ident_rev="$(printf '%s\n' "$identity" | sed -n 's/^revision=//p')"
[ "$ident_mode" = "$MODE" ] || { ident_errors+="ERROR: image identity says source-mode=${ident_mode:-?}, expected $MODE"$'\n'; fail=1; }
[ "$ident_rev" = "$SOURCE_REV" ] || { ident_errors+="ERROR: image identity says revision=${ident_rev:-?}, expected $SOURCE_REV"$'\n'; fail=1; }

img_rev="$(printf '%s\n' "$version" | awk '{ print $3 }')"
img_rev="${img_rev%+}"
if [ -z "$img_rev" ]; then
    ident_errors+="ERROR: worldserver --version did not report a revision"$'\n'
    fail=1
elif [ "${#img_rev}" -lt 7 ] || { [ "${img_rev:0:${#SOURCE_SHORT}}" != "$SOURCE_SHORT" ] && [ "${SOURCE_SHORT:0:${#img_rev}}" != "$img_rev" ]; }; then
    ident_errors+="ERROR: worldserver --version reports $img_rev, the source revision is $SOURCE_SHORT"$'\n'
    fail=1
fi
expected_branch=bots
[ "$MODE" = "framework" ] || expected_branch=master
case "$version" in
    *"($expected_branch branch)"*) ;;
    *) ident_errors+="ERROR: worldserver --version does not report '($expected_branch branch)': $version"$'\n'; fail=1 ;;
esac

# The identity stamp can be long (a verbose build records many lines): the whole block goes through
# the bounded contract so it stays small and its full text is one Read away. The ERROR lines and the
# `verdict  :` line are inside the bounded view, so rc=$fail keeps the first ERROR and the tail keeps
# the verdict; the printed identity + version text is what was previously dumped unbounded.
{
    printf '%s\n' "${identity:-<no /etc/wowmidnight-build-identity>}"
    printf 'version  : %s\n' "${version:-<worldserver --version produced nothing>}"
    printf '%s' "$ident_errors"
    if [ "$fail" = 0 ]; then
        printf 'verdict  : image %s is %s source %s\n' "$IMAGE" "$MODE" "$SOURCE_SHORT"
    fi
} | bounded_out_render "build-trinitycore-identity" "$fail"

if [ "$fail" != 0 ]; then
    echo "ERROR: the built image does not match the source identity it was built from." >&2
    echo "       The image stays tagged (${IMAGE}); do not deploy it." >&2
    exit 1
fi

printf '\nLocal image ready: %s\n' "$IMAGE"
printf 'Restart the stack with: docker compose up -d --force-recreate worldserver bnetserver\n'
