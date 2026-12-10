#!/usr/bin/env bash
#
# Fast C++ iteration loop for the bot framework (and any other C++ change).
#
# The canonical path (./build-trinitycore.sh + `docker compose up
# --force-recreate`) rebuilds a *fresh* source tree in the builder stage, so make
# recompiles every translation unit (~1665 of them, ~36 s) and the image has to
# be re-exported and the containers recreated. That is the right thing for a
# release image, and too slow for "change one line and look at it".
#
# This script keeps a long-lived builder container with a persistent cmake build
# directory and ccache, so a changed file costs one translation unit plus the
# link, and deploys only the *artifacts* (worldserver is a single 47 MB binary,
# /usr/local/lib is 96 KB) into the running container before restarting it. The
# image, the 4.2 GB sql layer and the compose containers are left alone.
#
# Usage:
#   ./dev-loop.sh                 build the working tree, deploy, restart
#   ./dev-loop.sh --watch         ... and repeat whenever a source file changes
#   ./dev-loop.sh --stack <name>  build/deploy/restart a slice stack instead of
#                                 the live one (worktree + containers of
#                                 stacks/active/<name>, see docs/dev-stacks.md)
#   ./dev-loop.sh --configure     force a cmake (re)configure first (implies --force)
#   ./dev-loop.sh --force         rebuild even when no input looks newer (a cycle
#                                 that finds nothing to do is a no-op otherwise)
#   ./dev-loop.sh --sql           skip the compiler: restart so the auto-updater
#                                 applies the tree's sql/ (the container mounts
#                                 that tree read-only, nothing is copied; same
#                                 migration preflight as a C++ deploy)
#   ./dev-loop.sh --build-only    stop after the build (no deploy, no restart)
#   ./dev-loop.sh --no-restart    deploy but do not restart the container
#   ./dev-loop.sh --status        show the builder state
#   ./dev-loop.sh --reset         drop the builder container + build directory and
#                                 deploy dir; the SHARED ccache is kept (a slice's
#                                 first build depends on it). Add --reset-ccache to
#                                 drop that too, at the cost of a cold build.
#
# Environment:
#   JOBS=16               parallel compile jobs (default: 28 divided by the builds in
#                         flight, floor 8; see builder_jobs)
#   BUILDER_CPUSET=0-23   CPUs the builder container may use (default: all but the last
#                         8 hyperthreads, which are left to the live stack; empty disables
#                         the pin). Fixed at container-create time.
#   SRC=trinitycore       source tree to build (read-only mount)
#   BUILD_DIR=<path>      the cmake build directory (default build/dev-loop; a slice's own
#                         stacks/active/<name>/build). A host directory, not a docker
#                         volume - the mount is fixed at container-create time, and the
#                         directory leaves with the stack.
#
# Notes:
# * The source tree is mounted **read-only**, so this can never dirty
#   trinitycore/ (the canonical build owns that invariant). Because of that the
#   revision stamp in `worldserver --version` may lose its `+` dirty marker.
# * The configure flags are not written here: they come from
#   tools/build/cmake-common.sh, the same file docker/Dockerfile.trinitycore
#   COPYs into the image builder, so the two paths cannot drift apart. This is a
#   *development worktree* build - source = the working tree, its own build dir
#   and ccache - and never a release source; ./build-trinitycore.sh --print-plan
#   reports the release identity.
# * Binaries come from the build tree (no `cmake --install`), so the configure
#   adds `-DCMAKE_BUILD_RPATH=$ORIGIN/../lib`: the image resolves
#   libopenssl_ed25519.so out of /usr/local/lib through $ORIGIN/../lib, and a
#   binary without it exits 127 in a restart loop. Every deploy is checked with
#   `ldd` inside the container before the restart and rolled back if anything is
#   unresolvable, so a bad build cannot take the stack down.
# * The build directory is `/build` inside a HOST directory (`build/dev-loop`, or
#   `stacks/active/<name>/build` for a slice), so the first run pays a cmake
#   configure (~15 s) and a full build; every later run is incremental. A slice's
#   first build is cheap in practice because the shared ccache serves it (~7.6 s for
#   all 1,617 translation units, measured 2026-09-30) - a seeded build template was
#   tried and removed.
# * SQL/config changes do not need any of this: `.reload config` picks up
#   configs/worldserver.conf, and a `sql/updates` change needs only a restart
#   (`--sql`) - the container mounts *this* tree's sql/ read-only, so the updater
#   reads the file at startup and there is nothing to copy. That path runs the same
#   migration preflight as a C++ deploy (it restarts the worldserver too).
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="${SRC:-$ROOT/trinitycore}"
BUILDER="${BUILDER:-wowmidnight-builder}"
# The base builder image plus mold (docker/Dockerfile.builder; the upstream one carries bfd only, and
# linking is the second-largest step of a cycle after the boot gate). `detect_linker` still probes for
# the binary, so a stale image keeps working with bfd rather than failing on `-fuse-ld=mold`.
BUILDER_IMAGE="${BUILDER_IMAGE:-trinitycore/circle-ci:debian-13-builder-mold}"
# The cmake build directory is a HOST directory bind-mounted at /build, not a docker named volume:
# a volume lives under /var/lib/docker (a *different* btrfs filesystem on this host), so nothing on
# the repo side can reflink it, and a volume does not leave with the stack directory the way every
# other piece of slice state does. `stack.sh rm` therefore has no volume to remove.
BUILD_DIR="${BUILD_DIR:-$ROOT/build/dev-loop}"
CCACHE_VOLUME="${CCACHE_VOLUME:-wowmidnight-builder-ccache}"
BUILDER_USER="$(id -u):$(id -g)"
# Every builder container is created with a cpuset that leaves the last 8 hyperthreads to the live
# stack (user decision 2026-10-01). The builder runs at the default cgroup weight, so a `-j28` compile
# used to compete 1:1 with the worldserver's own threads and perturb whatever a live A/B arm was
# measuring. Fixed at container-create time (recreate the builder to change it); `BUILDER_CPUSET=`
# disables the pin.
cpuset_default() { local n; n=$(( $(nproc) - 8 )); [ "$n" -ge 1 ] || n=1; printf '0-%d' "$(( n - 1 ))"; }
BUILDER_CPUSET="${BUILDER_CPUSET-$(cpuset_default)}"
WORLD_CONTAINER="${WORLD_CONTAINER:-wowmidnight-worldserver}"
BNET_CONTAINER="${BNET_CONTAINER:-wowmidnight-bnetserver}"
DEPLOY_DIR="${DEPLOY_DIR:-$ROOT/build/deploy}"
# One budget per *running compile*, not one per host. Every slice gets its own builder
# (`wow-<slice>-builder`) and would ask for `nproc` threads by default, so N builds in flight
# oversubscribe the CPU and jitter whatever a *live run* is measuring; and since a cold build costs
# ~2,330 core-seconds, N of them cost N x that however the jobs are split. 28 of 32 threads, divided
# by the builds in flight, floor 8.
#
# The divisor counts builds, not containers. It used to count running `-builder` containers, and
# those were never stopped: an idle builder left by a slice that had finished (or by an agent the
# 50-minute cap killed) shrank every later build to 8 jobs on a 32-thread host - measured 2026-10-01,
# a build with 4 builders up got 8 jobs where one with none gets 28. So each build announces itself
# with a marker file in its own build directory (tools/build/build-marker.sh - the protocol, its
# format and the pid+start-time liveness test live there, shared with the image build), and the
# budget is what remains after the builds that have announced themselves - this one included, which
# is why there is no `+ 1`. The marker is written BEFORE this function is called: a budget computed
# from markers read before the announcement is a budget two same-second builds compute identically
# (both got -j28, 56 threads on a 32-thread host - the audit's finding).
# Computed at build time, not at parse time: the count costs a `find`, and `--help`, `--status`,
# `--reset` and the sql-only path never build. `JOBS=` still overrides it.
BUILD_MARKER=""
builder_jobs() {
    local busy=0 d m
    # This run's own build directory first (it may be anywhere - BUILD_DIR is an environment knob),
    # then the two canonical locations every other loop uses. Deduplicated, because the live loop's
    # default BUILD_DIR *is* $ROOT/build/dev-loop. A build under a *custom* BUILD_DIR is therefore
    # counted among the builds sharing that directory, not in the host-wide count of the canonical
    # ones - the count is only host-wide for stacks and the live loop, which is what it is for.
    local -a dirs=("$BUILD_DIR" "$ROOT/build/dev-loop" "$ROOT"/stacks/active/*/build)
    local -A seen=()
    for d in "${dirs[@]}"; do
        for m in "$d"/.dev-loop-building.*; do
            [ -f "$m" ] || continue
            [ -n "${seen[$m]:-}" ] && continue
            seen[$m]=1
            if marker_is_live "$m"; then
                busy=$(( busy + 1 ))
            else
                rm -f "$m" 2>/dev/null || true
            fi
        done
    done
    # Never zero: this build's own marker is in $BUILD_DIR and is written before this call, so a zero
    # here means the marker is missing (a build directory the user cleaned, or a `--reset` racing the
    # cycle). The floor keeps the arithmetic honest instead of dividing by zero - measured 2026-10-01
    # with BUILD_DIR=/tmp/... under the old single-glob shape, where the failure surfaced as
    # "28 / busy : division by 0" and an empty -j.
    [ "$busy" -ge 1 ] || busy=1
    python3 "$ROOT/tools/stack/parse.py" build-jobs --busy "$busy"
}
STAMP="$ROOT/build/.dev-loop-stamp"

WATCH=0
CONFIGURE=0
FORCE=0
DEPLOY=1
RESTART=1
SQL_ONLY=0

# log/info/die and dbq are ONE definition, shared with stack.sh and client.sh.
DEVLOOP_LIB="$ROOT/tools/stack/lib.sh"
[ -f "$DEVLOOP_LIB" ] || { printf 'error: missing %s (the shared shell vocabulary)\n' "$DEVLOOP_LIB" >&2; exit 1; }
# shellcheck source=tools/stack/lib.sh
source "$DEVLOOP_LIB"

# The configure flags live in exactly one place, shared with the image build.
CMAKE_COMMON="$ROOT/tools/build/cmake-common.sh"
[ -f "$CMAKE_COMMON" ] || die "missing $CMAKE_COMMON (the shared configure flags)"
# shellcheck source=tools/build/cmake-common.sh
source "$CMAKE_COMMON"

# The readiness gate (wait_for_marker / container_log_count) is one implementation too, shared with
# stack.sh and framework/work.sh - tools/stack/readiness.sh carries the two rules that used to live
# in three separate copies (`grep -c` not `grep -q`, and `--since` the container's own start) and
# owns the poll interval. Its selftest is tools/stack/tests/selftest.sh.
READINESS_GATE="$ROOT/tools/stack/readiness.sh"
[ -f "$READINESS_GATE" ] || die "missing $READINESS_GATE (the shared readiness gate)"
# shellcheck source=tools/stack/readiness.sh
source "$READINESS_GATE"

# The build-marker protocol (marker_is_live / build_marker_start / build_marker_stop), one
# implementation shared with build-trinitycore.sh: the image build announces itself with the same
# marker, because its compile runs at -j$(nproc) inside BuildKit and is otherwise invisible to
# `builder_jobs`.
BUILD_MARKER_LIB="$ROOT/tools/build/build-marker.sh"
[ -f "$BUILD_MARKER_LIB" ] || die "missing $BUILD_MARKER_LIB (the build-marker protocol)"
# shellcheck source=tools/build/build-marker.sh
source "$BUILD_MARKER_LIB"

# The build guard (the three rules behind a persistent object directory, plus the source-file
# membership hash), one implementation shared with tools/build/release-build.sh - the file the
# builder runs. It lives under tools/build/ because docker/Dockerfile.trinitycore copies that
# directory into the builder and tools/stack/ it does not.
BUILD_GUARD_LIB="$ROOT/tools/build/build-guard.sh"
[ -f "$BUILD_GUARD_LIB" ] || die "missing $BUILD_GUARD_LIB (the build guard)"
# shellcheck source=tools/build/build-guard.sh
source "$BUILD_GUARD_LIB"

# The knobs cmake-common.sh reads. The dev loop builds a Release tree with ccache
# and with a build-tree RUNPATH, because it deploys build-tree binaries (see the
# RUNPATH trap below). TRINITY_PCH_FLAGS needs the container's compiler, so it is
# set in configure_if_needed.
TRINITY_BUILD_TYPE="${BUILD_TYPE:-Release}"
TRINITY_BUILD_TESTING=0
TRINITY_USE_CCACHE=1
TRINITY_BUILD_RPATH=1
TRINITY_PCH_FLAGS=""

usage() { usage_from 2 "${BASH_SOURCE[0]}"; }

while [ $# -gt 0 ]; do
    case "$1" in
        --watch) WATCH=1 ;;
        --configure) CONFIGURE=1; FORCE=1 ;;
        --force) FORCE=1 ;;
        --build-only) DEPLOY=0; RESTART=0 ;;
        --no-restart) RESTART=0 ;;
        --sql) SQL_ONLY=1 ;;
        --status) STATUS=1 ;;
        --reset) RESET=1 ;;
        --reset-ccache) RESET_CCACHE=1 ;;   # only meaningful with --reset (see below)
        --stack) STACK="${2:?--stack needs a name (./stack.sh list)}"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) die "unknown option '$1' (try --help)" ;;
    esac
    shift
done

# A slice stack (roadmap item 58) is a worktree + its own containers: point the
# whole loop at it. The live stack is the default and the only one that
# publishes ports (see docs/dev-stacks.md).
if [ -n "${STACK:-}" ]; then
    # Active slice stacks live under stacks/active/; the other stacks/<name> dirs
    # are evidence archives, not build targets (docs/dev-stacks.md).
    ACTIVE="$ROOT/stacks/active"
    STACK_DIR="$ACTIVE/$STACK"
    [ -f "$STACK_DIR/.env" ] || die "no active slice stack '$STACK' (create it with: ./stack.sh new $STACK; list them with: ./stack.sh list)"
    SRC="$STACK_DIR/tree"
    BUILDER="wow-$STACK-builder"
    BUILD_DIR="$STACK_DIR/build"
    WORLD_CONTAINER="wow-$STACK-worldserver"
    BNET_CONTAINER="wow-$STACK-bnetserver"
    DEPLOY_DIR="$STACK_DIR/deploy"
    STAMP="$STACK_DIR/.dev-loop-stamp"
    # CCACHE_VOLUME stays shared on purpose: ccache 4.x is safe under concurrent
    # writers, so every slice's build shares the warm cache (~22 ms per cached TU).
fi

require_docker() {
    docker info >/dev/null 2>&1 || die "cannot talk to the Docker daemon"
}

# --- builder container ------------------------------------------------------

ensure_builder() {
    local common; common="$(git_extra_mount)"
    local -a mounts=(-v "$SRC":/src:ro)
    [ -n "$common" ] && mounts+=(-v "$common":"$common":ro)

    if container_exists "$BUILDER"; then
        # A builder is only reusable when it runs *this* run's base image and mounts *this* run's
        # source and build directory - and a worktree also needs its git dir, or the revision stamp
        # silently reads "unknown (Archived)". One inspect answers the question, and a mismatch
        # recreates it: the old shape checked the git dir only, so a container left over from the
        # named-volume era kept mounting the volume while the loop wrote to the host directory (the
        # mounts are fixed at create time), and a container left over from the lld image kept the lld
        # *binary* after `detect_linker` learned to prefer mold (the image is fixed at create time
        # too, so without this the live loop would silently link with lld while the release path
        # linked with mold).
        local mounted_build mounted_git mounted_image
        mounted_build="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/build"}}{{.Source}}{{end}}{{end}}' "$BUILDER" 2>/dev/null)"
        mounted_git="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/src"}}{{.Source}}{{end}}{{end}}' "$BUILDER" 2>/dev/null)"
        mounted_image="$(docker inspect -f '{{.Config.Image}}' "$BUILDER" 2>/dev/null)"
        if [ "$mounted_build" != "$BUILD_DIR" ] || [ "$mounted_git" != "$SRC" ]; then
            log "Recreating builder $BUILDER (it mounts /build=$mounted_build /src=$mounted_git; this run needs $BUILD_DIR and $SRC)"
            docker rm -f "$BUILDER" >/dev/null
        elif [ "$mounted_image" != "$BUILDER_IMAGE" ]; then
            log "Recreating builder $BUILDER (it runs $mounted_image; this run needs $BUILDER_IMAGE)"
            docker rm -f "$BUILDER" >/dev/null
        elif [ -n "$common" ] && ! docker inspect -f '{{range .Mounts}}{{.Source}} {{end}}' "$BUILDER" | grep -qF "$common"; then
            log "Recreating builder $BUILDER (created before the worktree git mount)"
            docker rm -f "$BUILDER" >/dev/null
        else
            [ "$(docker inspect -f '{{.State.Running}}' "$BUILDER")" = "true" ] || docker start "$BUILDER" >/dev/null
            return 0
        fi
    fi

    # The builder base image lives on no registry, so build it here when it is missing - the same
    # block ./build-trinitycore.sh runs (it resolves to the same tag). Before this, a fresh clone's
    # first cycle died with an instruction while the release path self-healed, which is the wrong
    # asymmetry: both paths need the same image.
    if ! image_exists "$BUILDER_IMAGE"; then
        log "Building the builder base image $BUILDER_IMAGE (docker/Dockerfile.builder)"
        docker build -f "$ROOT/docker/Dockerfile.builder" -t "$BUILDER_IMAGE" "$ROOT" \
            || die "could not build $BUILDER_IMAGE - build it by hand: docker build -f docker/Dockerfile.builder -t $BUILDER_IMAGE ."
    fi

    log "Creating builder container $BUILDER"
    printf 'source   : %s (read-only)\nbuild    : %s -> /build\nccache   : volume %s -> /ccache\n' \
        "$SRC" "$BUILD_DIR" "$CCACHE_VOLUME"
    printf 'cpus     : %s\n' "${BUILDER_CPUSET:-(unpinned)}"
    [ -n "$common" ] && printf 'git dir  : %s (worktree support, read-only)\n' "$common"
    mkdir -p "$BUILD_DIR"
    local -a cpuset=()
    [ -n "$BUILDER_CPUSET" ] && cpuset=(--cpuset-cpus "$BUILDER_CPUSET")
    docker run -d --name "$BUILDER" \
        --entrypoint sleep \
        ${cpuset[@]+"${cpuset[@]}"} \
        "${mounts[@]}" \
        -v "$BUILD_DIR":/build \
        -v "$CCACHE_VOLUME":/ccache \
        -e CCACHE_DIR=/ccache \
        -e CCACHE_SLOPPINESS="$TRINITY_CCACHE_SLOPPINESS" \
        -e CCACHE_MAXSIZE="$TRINITY_CCACHE_MAXSIZE" \
        -e GIT_OPTIONAL_LOCKS=0 \
        "$BUILDER_IMAGE" infinity >/dev/null
}

# A slice stack's source is a `git worktree`: its `.git` is a *file* pointing at
# <main-repo>/.git/worktrees/<name>, which lives outside the mounted tree. Without
# that directory mounted at the same absolute path, git inside the builder cannot
# resolve the repository and cmake's genrev silently stamps the binary
# "unknown 1970-01-01 (Archived)" - the identity guarantee the whole evidence
# discipline rests on. Empty output when $SRC is a plain clone (the live case).
# The mount is read-only, so the builder also needs GIT_OPTIONAL_LOCKS=0 (set on
# the container below): without it git tries to refresh the worktree index and the
# revision loses its "+" dirty marker.
git_extra_mount() {
    [ -f "$SRC/.git" ] || return 0
    local gitdir; gitdir="$(sed -n 's/^gitdir: //p' "$SRC/.git")"
    [ -n "$gitdir" ] || return 0
    (cd "$(dirname "$(dirname "$gitdir")")" 2>/dev/null && pwd)
}

# Exec as the host user (item 538 follow-up): every file the build writes under /build lands in a
# host directory (build/dev-loop, stacks/active/<slice>/build), and a root-owned tree there is one
# this user cannot delete or reflink. HOME=/tmp because the uid has no passwd entry in the image.
# The builders only ever touch /build and /ccache, never the (read-only) source mount, and since the
# source is owned by this same uid, git needs no safe.directory entry.
bexec() { docker exec -u "$BUILDER_USER" -e HOME=/tmp -w / "$BUILDER" "$@"; }

# "mold" when the builder image provides it, else "lld", else empty (the upstream base image has bfd
# only; docker/Dockerfile.builder adds mold). Probed rather than assumed, so an image built before
# that change keeps linking with lld or bfd instead of dying on `invalid linker name in argument
# '-fuse-ld=mold'`. `|| true`: the callers assign the result directly
# (`TRINITY_LINKER="$(detect_linker)"`), and a bare assignment whose command substitution exits
# non-zero aborts the script under `set -e` - the exact case this fallback exists for (an image with
# neither linker must keep linking with bfd, not kill the cycle).
detect_linker() {
    bexec sh -c 'command -v ld.mold >/dev/null 2>&1' && printf 'mold' && return 0
    bexec sh -c 'command -v ld.lld >/dev/null 2>&1' && printf 'lld'
    return 0
}

# The builder container's id: the identity the per-container caches in the build directory are keyed
# on (the /build+/ccache ownership hand-over and the compiler's PCH flags both belong to the container, so
# a recreated builder invalidates them). One `docker inspect`, on the configure path only.
builder_id() { docker inspect -f '{{.Id}}' "$BUILDER" 2>/dev/null; }

# `trinity_pch_flags` needs the container's compiler, but the compiler cannot change without the
# container being replaced - so the resolved flags are cached in the build directory against the
# container id, and asking costs one exec per builder instead of one per cycle. "none" is the cached
# spelling of "no flags" (empty would be indistinguishable from a missing cache entry).
cached_pch_flags() {
    local id="$1" file="$BUILD_DIR/.dev-loop-pch-flags" cached_id flags=""
    if [ -f "$file" ]; then
        read -r cached_id flags < "$file" || true
        if [ "$cached_id" = "$id" ] && [ -n "$flags" ]; then
            [ "$flags" = none ] || printf '%s' "$flags"
            return 0
        fi
    fi
    flags="$(trinity_pch_flags "$(bexec c++ --version 2>/dev/null | head -1)")"
    printf '%s %s\n' "$id" "${flags:-none}" > "$file" 2>/dev/null || true
    printf '%s' "$flags"
}

# Where cmake puts each binary in the build tree (RUNTIME_OUTPUT_DIRECTORY is
# <build>/bin/<config>/bin, so resolve the config directory instead of assuming
# Release). The dev loop intentionally does not run `cmake --install` (that would
# require every target to be built); the build-tree binaries are the same objects
# the install would copy, and their RPATH pointing into the build tree is
# harmless because the container resolves /usr/local/lib through ld.so's cache.
# Memoized: without it the `ls` is a docker exec per call, and a cycle calls this four times (hash
# and copy, for two binaries).
ARTIFACT_BIN_DIR=""
artifact_path() {
    if [ -z "$ARTIFACT_BIN_DIR" ]; then
        ARTIFACT_BIN_DIR="$(bexec sh -c 'ls -1d /build/bin/*/bin 2>/dev/null | head -1')"
        [ -n "$ARTIFACT_BIN_DIR" ] || die "no build output directory under /build/bin - run with --configure"
    fi
    printf '%s/%s' "$ARTIFACT_BIN_DIR" "$1"
}

configure_if_needed() {
    # The source tree is bind-mounted from the host (uid != container root), which
    # makes git refuse to read it ("detected dubious ownership"): without this the
    # revision stamp silently falls back to "unknown (Archived)". A worktree also
    # needs the main repository's .git registered, since that is where its
    # commondir lives.
    # Everything the guard below asks is answered on the HOST where it can be: the build directory is
    # a host directory, the source tree is a host tree mounted read-only at /src, and every path in
    # the fingerprint is relative to the source root - so the same `find` on the host produces the
    # container's bytes. This used to be 5-7 `docker exec` round trips on every cycle; what remains
    # is one `docker inspect` for the container id, plus the two things that genuinely live inside
    # the container (its git config and its compiler), each done once per container and cached in the
    # build directory against that id.
    local container_id; container_id="$(builder_id)"

    # Ownership hand-over, once per container: a build dir or ccache written by the old root builder
    # (or a fresh ccache volume, whose root is root-owned) is re-owned to the host user before the
    # first unprivileged exec - the only root exec left. A no-op `find` on an already-owned tree.
    if [ "$(cat "$BUILD_DIR/.dev-loop-owner" 2>/dev/null || true)" != "$container_id $BUILDER_USER" ]; then
        docker exec -u 0 "$BUILDER" find /build /ccache ! -user "${BUILDER_USER%%:*}" \
            -exec chown -h "$BUILDER_USER" {} + \
            || die "could not hand /build and /ccache in $BUILDER to $BUILDER_USER"
        printf '%s\n' "$container_id $BUILDER_USER" > "$BUILD_DIR/.dev-loop-owner"
    fi

    # The configure identity: the PCH flags come from the compiler *inside* the container, and both
    # they and the rest of the argv are part of what makes an object reusable - so they are resolved
    # before anything is compared against the build directory. Cached against the container id, since
    # the compiler cannot change without the container being replaced.
    TRINITY_PCH_FLAGS="$(cached_pch_flags "$container_id")"
    # The linker is part of the configure identity too: switching to the mold builder image changes
    # ARGV_SHA, and that is deliberate - it reconfigures (and wipes) once instead of silently
    # building a tree whose LINKER_FLAGS are not the ones recorded.
    TRINITY_LINKER="$(detect_linker)"
    ARGV_SHA="$(trinity_cmake_args_sha256)"

    # Configuring once is only safe as long as the *set* of source files is
    # unchanged: TrinityCore populates its targets by globbing
    # (cmake/macros/AutoCollect.cmake), so a translation unit added, renamed or
    # deleted after the configure is compiled by nobody - the link then fails
    # with `undefined reference` and the tail of a -k build still reads like a
    # success (hit 2026-09-28 with BotTalentMgr.cpp). A name-set fingerprint of
    # the globbed trees makes that automatic; a reconfigure costs ~1-3 s and only
    # happens when the set really changed. CMakeLists content changes are picked
    # up by cmake's own build-system check, the image build always configures a
    # fresh tree, and --configure still forces it.
    #
    # The same test is applied to the *configure identity* (`ARGV_SHA`, the sha256 of the argv):
    # make cannot see a flag change, so a build directory configured before one kept compiling with
    # the old flags forever - measured 2026-09-30: the live build directory's `CMAKE_CXX_FLAGS` was
    # still empty while the current argv sets the PCH reproducibility flag added 2026-09-29, i.e. the
    # live loop's own PCH was timestamp-varying and could not be shared through ccache at all. The
    # image path already wipes and reconfigures on an identity change (docs/build-tooling.md); this
    # is the same rule, and the objects go with it, because reusing objects built under other flags
    # is worse than rebuilding. The wipe is deliberately NOT behind the `--configure` guard: that
    # flag says "run cmake again", not "keep objects compiled by a different argv" (a mismatch it
    # would otherwise skip straight past).
    # The decision is tools/build/build-guard.sh's - the same three rules the image build applies:
    # a changed configure identity (the linker, the PCH flags, the argv) wipes the objects, a changed
    # source-file membership reconfigures without wiping, and a stamp that matches means no configure.
    # The membership hash is the guard's too, so both paths hash exactly the same bytes.
    local fingerprint decision action reason fresh=no force=no
    fingerprint="$(guard_membership "$SRC")"
    if [ ! -f "$BUILD_DIR/CMakeCache.txt" ]; then fresh=yes; fi
    if [ "$CONFIGURE" = 1 ]; then force=yes; fi
    decision="$(guard_decide "$fresh" "$force" \
        "$BUILD_DIR/.dev-loop-source-files" "$BUILD_DIR/.dev-loop-argv-sha" -- \
        source-files-sha256="$fingerprint" cmake-args-sha256="$ARGV_SHA")"
    action="${decision%% *}"; reason="${decision#* }"

    case "$action" in
        skip) return 0 ;;
        wipe)
            log "wipe  /build objects: the configure identity is not the one they were built with"
            bexec sh -c 'find /build -mindepth 1 -maxdepth 1 ! -name ".dev-loop-*" -exec rm -rf {} +'
            ;;
    esac

    log "cmake configure ($reason; ~3 s; --configure forces, --reset wipes)"

    # The argv below is tools/build/cmake-common.sh, the same file the image
    # builder configures with; the dev loop only adds the build-tree RUNPATH,
    # because it deploys build-tree binaries (see the RUNPATH trap above).
    local -a cmake_args=()
    mapfile -t cmake_args < <(trinity_cmake_args)
    bexec cmake -S /src -B /build "${cmake_args[@]}" >/dev/null
    # Written on the host: the build directory is this user's (bexec runs as the host user and
    # ensure_builder re-owns a pre-item-538 root-owned tree). Only the reads are on the per-cycle
    # path; these two writes happen on a configure. Each file is the guard's own key=value stamp
    # (tools/build/build-guard.sh), so the decision reads it exactly as release-build.sh reads its
    # .build-identity.
    printf '%s\n' "source-files-sha256=$fingerprint" > "$BUILD_DIR/.dev-loop-source-files"
    printf '%s\n' "cmake-args-sha256=$ARGV_SHA" > "$BUILD_DIR/.dev-loop-argv-sha"

    # A (re)configure means the build directory was just created, or its objects were wiped - either
    # way nothing in it can answer the "no source change since the last cycle" question any more.
    # Clear the cycle stamp, or the next plain run exits on that check and never builds the tree it
    # just emptied: the guard is a *source* mtime test, and a configure-identity change (the linker,
    # the PCH flags, the argv) moves no source file. Hit 2026-10-03 switching the linker to mold -
    # the wipe ran, the guard skipped the build, and /build/bin stayed empty with the loop reporting
    # "no source change".
    rm -f "$STAMP" "$STAMP.next"
}

# --- build ------------------------------------------------------------------

# A slice's tree carries the generated bot_boss_event_cast SQL, which records each boss script's file:line,
# so a boss-script edit makes it stale; the merge queue refuses a stale file. After a slice build this runs the
# same check (compile_boss_events.py --check, as tools/boss-event-compiler/check_ref.py does) on the tree and
# prints the regenerate command when it is stale. It never fails the build.
boss_event_note() {
    [ -n "${STACK:-}" ] || return 0
    local compiler="${BOSS_EVENT_COMPILER:-$ROOT/tools/boss-event-compiler/compile_boss_events.py}"
    local -a files=()
    local rc=0 sql_dir="sql/updates/characters/master" name
    [ -x "$compiler" ] || return 0
    command -v uv >/dev/null 2>&1 || return 0
    [ -d "$SRC/src/server/scripts" ] || return 0
    mapfile -t files < <(find "$SRC/$sql_dir" -maxdepth 1 -name '*_characters_bot_boss_event_cast.sql' 2>/dev/null)
    [ "${#files[@]}" -eq 1 ] || return 0
    name="$(basename "${files[0]}")"
    "$compiler" --scripts "$SRC/src/server/scripts" --check "${files[0]}" >/dev/null 2>&1 || rc=$?
    if [ "$rc" -eq 1 ]; then
        printf 'warning: %s is stale against this tree'"'"'s boss scripts (the merge queue refuses it). Regenerate and commit it:\n  cd %s && %s --scripts src/server/scripts --sql %s/%s\n' \
            "$name" "$SRC" "$compiler" "$sql_dir" "$name" >&2
    fi
    return 0
}

build() {
    local started ended jobs
    # The builder is left running between cycles (2026-10-01: parking it cost 1.13 s per cycle -
    # `docker stop -t 1` pays the full grace because `sleep infinity` ignores SIGTERM - and bought
    # nothing, since `builder_jobs` divides the compile budget by *build markers*, not by running
    # containers; an idle `sleep infinity` costs no CPU). `ensure_builder` is a no-op when it is
    # already up, and a no-op for a container whose mounts are this run's.
    ensure_builder
    # Announce this build *before* asking for a budget (tools/build/build-marker.sh): builder_jobs
    # divides the CPU budget by the builds in flight, and this marker - in the build directory the
    # host can see - is what "in flight" means. Written first, so a build asking at the same moment
    # counts it; removed right after the compile; a marker whose pid is gone (or was recycled into
    # another process) is stale and cleaned up by builder_jobs. The EXIT trap is the net for a signal
    # bash can still catch.
    BUILD_MARKER="$(build_marker_start "$BUILD_DIR")"
    trap 'build_marker_stop "$BUILD_MARKER"' EXIT
    jobs="${JOBS:-$(builder_jobs)}"
    started=$(date +%s)

    log "Building (incremental, -j$jobs)"
    if ! bexec cmake --build /build --target worldserver bnetserver -j"$jobs" -- -k; then
        build_marker_stop "$BUILD_MARKER"
        BUILD_MARKER=""
        die "build failed - nothing deployed"
    fi
    build_marker_stop "$BUILD_MARKER"
    BUILD_MARKER=""

    ended=$(date +%s)
    printf 'build: %ss\n' "$((ended - started))"
    boss_event_note
}

# --- deploy -----------------------------------------------------------------

# The container each artifact belongs to (both are the same image, but each
# runs one process, so a binary is only useful in its own container).
target_container() {
    case "$1" in
        worldserver) printf '%s' "$WORLD_CONTAINER" ;;
        bnetserver)  printf '%s' "$BNET_CONTAINER" ;;
        *) die "unknown artifact '$1'" ;;
    esac
}

deployed_hash() {
    docker exec "$(target_container "$1")" md5sum "/usr/local/bin/$1" 2>/dev/null | awk '{ print $1 }'
}

# The revision the build tree stamped into its binaries: TRINITY_GIT_COMMIT_HASH in the build's own
# genrev header (`revision_data.h` at the build root, older trees keep it under `src/genrev/`), which the host reads directly (a `--version` run in the target would need the new
# binary already in place and the container up). A trailing `+` marks a build from a dirty tree.
built_rev() {
    local header
    for header in "$BUILD_DIR/revision_data.h" "$BUILD_DIR/src/genrev/revision_data.h"; do
        [ -f "$header" ] || continue
        sed -n 's/^#define TRINITY_GIT_COMMIT_HASH "\([0-9a-f]*+\{0,1\}\)".*/\1/p' "$header" 2>/dev/null | head -1 || true
        return 0
    done
}

# Warn when the built revision is not the source tree's HEAD (a stale build directory, or a commit
# made after the last build).
warn_built_rev() {
    local built="$1" head
    head="$(git -C "$SRC" rev-parse HEAD 2>/dev/null | cut -c1-12 || true)"
    [ -n "$head" ] || return 0
    if [ "${built%+}" != "$head" ]; then
        printf 'warning: the deployed binary carries revision %s but the tree HEAD is %s - the build does not hold the tree'"'"'s latest commit\n' \
            "${built:-<unreadable>}" "$head" >&2
    fi
}

built_hash() {
    bexec md5sum "$(artifact_path "$1")" | awk '{ print $1 }'
}

# What this script last put into the container. A dev build never matches the
# image's binary byte-for-byte (different build directory, RUNPATH and revision
# stamp), so comparing against the container alone would redeploy - and restart -
# bnetserver on every single cycle even when none of its inputs changed.
last_deployed_hash() {
    local file="$DEPLOY_DIR/.last-$1.md5"
    [ -f "$file" ] && cat "$file" || true
}

record_deployed_hash() {
    mkdir -p "$DEPLOY_DIR"
    printf '%s\n' "$2" > "$DEPLOY_DIR/.last-$1.md5"
}

# verify_binary (the ldd check run before a restart) lives in tools/stack/lib.sh: `stack.sh up`
# runs the same check on a binary it restores.

# Startup marker per container: worldserver logs "World initialized ..." once the
# maps are up, bnetserver's is its realm banner.
container_marker() {
    case "$1" in
        *bnetserver*) printf 'Added realm' ;;
        *) printf 'World initialized' ;;
    esac
}

# Wait until the container has logged a *new* startup marker, so the previous
# run's log lines cannot make the wait return immediately: the mechanism is
# tools/stack/readiness.sh, shared with stack.sh and framework/work.sh (it owns the
# `grep -c`-not-`-q` and `--since` rules that this function used to carry alone -
# its own copy was the third of three, and the only one whose poll interval was 1 s).
restart_container() {
    local container="$1" started marker
    marker="$(container_marker "$container")"
    started=$(date +%s)

    log "Restarting $container"
    docker restart "$container" >/dev/null
    # a requested live restart: the status line's restart flag must not read it as a crash (item 491)
    [ "$container" = wowmidnight-worldserver ] && "$ROOT/tools/hooks/statusline-refresh.sh" --ack >/dev/null 2>&1

    if wait_for_marker "$container" "$marker" 180; then
        printf '%s ready again after %ss\n' "$container" "$(( $(date +%s) - started ))"
        return 0
    fi

    printf 'warning: %s did not report a new startup within 180s (check docker logs)\n' "$container" >&2
}

# --- migration preflight ----------------------------------------------------
# A branch migration can be lost in two ways, and both crash-loop the server when
# the new binary prepares a statement that needs the column it adds (roadmap item
# 123, found 2026-09-27: the worldserver restarted 13 times on
# "Unknown column 'proof' in 'field list'"):
#
#   1. the container cannot see the *tree's* sql/ - it falls back to the copy
#      baked into the image, so the updater reports "database is up-to-date" and
#      silently skips every migration the image predates;
#   2. the file's id is not newer than the newest applied row, so the updater
#      treats it as archived and skips it (e.g. a second file reusing a day's
#      number: ..._01_a.sql and ..._01_b.sql).
#
# Refuse to deploy on either. A blocked deploy costs seconds; a crash loop costs
# a fleet.
#
# Called from both deploy paths: deploy() (C++) and deploy_sql() (--sql, and a
# cycle whose only changed files are sql/) - the --sql path restarts the
# worldserver too, so a lost migration crashes it exactly the same way.

# The preflight's inputs, as one hash: the tree's `sql/updates` content (a new or renamed file, a
# reused id) and the worldserver container's identity, start time and mount sources (the *applied*
# set can only change when the container restarts - the updater runs at startup - and the mount
# sources are fixed at create time). `%T@` so a rewritten file counts even at the same size.
preflight_fingerprint() {
    local ws="$1"
    { find "$SRC/sql/updates" -type f -printf '%p %s %T@\n' 2>/dev/null | LC_ALL=C sort
      docker inspect -f '{{.Id}} {{.State.StartedAt}} {{range .Mounts}}{{.Destination}}={{.Source}} {{end}}' "$ws" 2>/dev/null
    } | sha256sum | cut -d' ' -f1
}

migration_preflight() {
    local ws dbc db newest newest_id f id dups bad=0 applied
    ws="$(target_container worldserver)"
    container_exists "$ws" || return 0
    dbc="${DB_CONTAINER:-wowmidnight-db}"
    [ -n "${STACK:-}" ] && dbc="wow-$STACK-db"
    container_exists "$dbc" || return 0

    # Memoized against those inputs: when nothing has changed since the last *successful* preflight in
    # this tree, the same report would be produced again, and producing it costs two `docker inspect`
    # plus up to four mysql client startups on every deploying cycle (2026-10-01 audit). A refusal
    # never writes the stamp, so a failure is re-derived on the next cycle; a new file, a restart, a
    # recreated container or an edited migration all change the hash and re-open the gate.
    local stamp="$DEPLOY_DIR/.migration-preflight" now
    now="$(preflight_fingerprint "$ws")"
    if [ -f "$stamp" ] && [ "$(cat "$stamp" 2>/dev/null || true)" = "$now" ]; then
        return 0
    fi

    # (1) does the container read *this loop's own tree's* sql/? A mount at the right
    #     *destination* is not enough - until 2026-10-01 a slice stack mounted the live
    #     tree's sql/ there, so this check passed while every migration the slice authored
    #     was invisible (docs/traps.md). Compare the mount's *source* instead.
    #     A stack created before that fix keeps the old source (bind sources are fixed at
    #     container-create time) and is refused here rather than deployed into.
    local ws_sql_src want_sql_src
    ws_sql_src="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/home/circleci/project/sql"}}{{.Source}}{{end}}{{end}}' "$ws" 2>/dev/null || true)"
    want_sql_src="$(readlink -f "$SRC/sql" 2>/dev/null || printf '%s' "$SRC/sql")"
    if [ -z "$ws_sql_src" ]; then
        # shellcheck disable=SC2016  # the backticks are literal quoting in the message
        printf 'error: %s has no mount at /home/circleci/project/sql, so its auto-updater reads the IMAGE'"'"'s sql/ and skips branch migrations (roadmap item 123). Add `%s:/home/circleci/project/sql:ro` to that service.\n' "$ws" "$want_sql_src" >&2
        bad=1
    elif [ "$(readlink -f "$ws_sql_src" 2>/dev/null || printf '%s' "$ws_sql_src")" != "$want_sql_src" ]; then
        printf 'error: %s mounts %s at /home/circleci/project/sql, not this loop'"'"'s tree (%s) - its updater would read that other tree and skip every migration this one authors (docs/traps.md). Recreate the stack (./stack.sh rm %s ) so it mounts the right tree.\n' \
            "$ws" "$ws_sql_src" "$want_sql_src" "${STACK:-<the live stack cannot be in this state>}" >&2
        bad=1
    fi

    for db in auth characters world hotfixes; do
        [ -d "$SRC/sql/updates/$db/master" ] || continue

        # ONE query per database, not one per file. The old shape asked "is this file already
        # applied?" with its own `docker exec mysql` per file - measured 95 files (world 51,
        # characters 24, auth 18, hotfixes 2), i.e. 95 container+client startups (~26-29 ms each,
        # ~2.8 s) on every deploying cycle, and it paid for them even when nothing changed.
        #
        # Equivalence: the ordering is still the DATABASE's (`ORDER BY name DESC`, same collation),
        # so `head -1` is exactly the old `ORDER BY name DESC LIMIT 1` - re-sorting in bash was
        # rejected because a locale collation can order `_` differently from utf8mb4_unicode_ci.
        # The membership test becomes an exact, case-sensitive string match (`grep -Fqx`), which is
        # what `WHERE name = '<f>'` was. A failed query now skips the database explicitly via
        # `|| continue` instead of silently answering "not applied" and raising a false refusal.
        applied="$(dbq "$dbc" "$db" -N \
                   -e 'SELECT name FROM updates ORDER BY name DESC' 2>/dev/null)" || continue
        [ -n "$applied" ] || continue
        newest="${applied%%$'\n'*}"  # no `| head -1`: it SIGPIPEs printf under pipefail (rc 141)
        newest_id="${newest:0:13}"

        for f in "$SRC/sql/updates/$db/master/"*; do
            [ -e "$f" ] || continue
            f="${f##*/}"
            id="${f:0:13}"
            grep -Fqx "$f" <<<"$applied" && continue  # here-string: `printf | grep -q` SIGPIPEs under pipefail
            # Not applied is normal (the updater applies it at startup) *unless*
            # the updater will treat it as archived and never look at it.
            if [ ! "$id" \> "$newest_id" ]; then
                printf 'error: sql/updates/%s/master/%s is unapplied and its id (%s) is not newer than the newest applied row (%s), so the updater will skip it. Give it a free, newer id.\n' "$db" "$f" "$id" "$newest" >&2
                bad=1
            fi
        done

        dups="$(find "$SRC/sql/updates/$db/master/" -mindepth 1 -maxdepth 1 -name '[!.]*' -printf '%f\n' | sed -E 's/^([0-9]{4}_[0-9]{2}_[0-9]{2}_[0-9]{2})_.*/\1/' | sort | uniq -d | tr '\n' ' ')"
        [ -n "$dups" ] && printf 'warning: sql/updates/%s/master/ reuses the id(s): %s\n' "$db" "$dups" >&2
    done

    [ "$bad" = 0 ] || die "the migration preflight failed (roadmap item 123) - fix the sql/updates id or the sql/ mount, then re-run"

    # Record the inputs the passing verdict was derived from, so the next cycle can skip re-deriving
    # it (see the memoization above). Only a *passing* run writes it.
    mkdir -p "$DEPLOY_DIR"
    printf '%s\n' "$now" > "$stamp" 2>/dev/null || true
}

deploy() {
    local changed=() bin target hash_built hash_deployed hash_local built_rev_now preflighted=0
    mkdir -p "$DEPLOY_DIR"

    for bin in worldserver bnetserver; do
        target="$(target_container "$bin")"
        if ! container_exists "$target"; then
            printf '%s: no container %s (skipped)\n' "$bin" "$target"
            continue
        fi
        hash_built="$(built_hash "$bin")"
        # The container's current binary is asked for once: both the "unchanged" test and the rollback
        # copy below want it, and each `deployed_hash` is a `docker exec`.
        # `|| true` on both: a stopped target container answers neither `docker exec` nor (under
        # `pipefail`) a failing `md5sum`, and a bare assignment whose substitution fails would abort
        # the deploy under `set -e` - where the old inline comparison simply saw an empty string and
        # went on to deploy into the stopped container (which `docker cp` supports).
        hash_deployed="$(deployed_hash "$bin" || true)"
        hash_local=""
        if [ -f "$DEPLOY_DIR/$bin" ]; then hash_local="$(md5sum "$DEPLOY_DIR/$bin" | awk '{ print $1 }' || true)"; fi

        if [ "$hash_built" = "$(last_deployed_hash "$bin")" ] && [ "$hash_built" = "$hash_deployed" ]; then
            printf '%s: unchanged\n' "$bin"
            continue
        fi

        # Lazy, not unconditional: the preflight is the rule-2 gate and it costs one round trip per
        # database, but it only *means* anything when a binary is actually about to be deployed - so
        # run it once, on the first real change, instead of on every invocation (a no-op cycle, which
        # is what --watch produces most of the time, used to pay for it for nothing). It still runs
        # strictly before the first `docker cp`, so the gate cannot be bypassed.
        if [ "$preflighted" = 0 ]; then
            migration_preflight
            preflighted=1
        fi

        # Keep the current binary next to the new one, so a bad deploy can be
        # rolled back without rebuilding or touching the image. When the local file *is* the binary
        # the container is running (its md5 matches the container's) a host `cp` says the same thing
        # without streaming 47 MB out of the daemon; the `docker cp` stays for the case where it is
        # not - a container recreated from the image, or a binary replaced by hand.
        if [ -n "$hash_local" ] && [ "$hash_local" = "$hash_deployed" ]; then
            cp -f "$DEPLOY_DIR/$bin" "$DEPLOY_DIR/$bin.prev"
        else
            docker cp "$target:/usr/local/bin/$bin" "$DEPLOY_DIR/$bin.prev" >/dev/null 2>&1 || true
        fi
        docker cp "$BUILDER:$(artifact_path "$bin")" "$DEPLOY_DIR/$bin" >/dev/null
        docker cp "$DEPLOY_DIR/$bin" "$target:/usr/local/bin/$bin"

        if ! verify_binary "$target" "$bin"; then
            printf '%s: the container cannot resolve its libraries; rolling back\n' "$bin" >&2
            if [ -f "$DEPLOY_DIR/$bin.prev" ]; then
                docker cp "$DEPLOY_DIR/$bin.prev" "$target:/usr/local/bin/$bin" >/dev/null
                die "$bin rolled back; a cmake flag probably changed - re-run with --configure (see the RUNPATH with: docker exec $target ldd /usr/local/bin/$bin)"
            fi
            die "$bin is broken and there is no previous binary to restore; fix the RUNPATH and rebuild"
        fi

        changed+=("$bin")
        record_deployed_hash "$bin" "$hash_built"
        built_rev_now="$(built_rev)"
        printf '%s: deployed to %s (%s, revision %s)\n' "$bin" "$target" \
            "$(numfmt --to=iec "$(stat -c%s "$DEPLOY_DIR/$bin")")" "${built_rev_now:-unknown}"
        warn_built_rev "$built_rev_now"
    done

    if [ "${#changed[@]}" -eq 0 ]; then
        printf 'nothing to deploy\n'
        verify_running_rev
        return 0
    fi

    # Refresh the runtime libraries too when the build tree has them (96 KB, two files). Guarded by
    # "something was actually deployed" - the copy used to run on every cycle including the no-op ones
    # - and deliberately *not* by a content hash: hashing the build tree costs a `docker exec` and
    # reading the deployed side costs another, i.e. about what the 96 KB copy costs, so the gate would
    # be the expensive half.
    if bexec test -d /build/bin/check_install/lib; then
        docker cp "$BUILDER:/build/bin/check_install/lib/." "$WORLD_CONTAINER:/usr/local/lib/" >/dev/null 2>&1 || true
    fi

    if [ "$RESTART" != 1 ]; then
        printf 'restart skipped (--no-restart); the new binaries are in place\n'
        printf 'running revision not checked: the old process keeps running until the next restart\n'
        return 0
    fi

    for bin in "${changed[@]}"; do
        restart_container "$(target_container "$bin")"
    done
    verify_running_rev
}

# A slice's running worldserver must report its tree's HEAD (a trailing `+` marks a dirty tree and
# still matches): the image's own binary, or a binary from an older build, left running after a
# "deployed"/"unchanged" report is the stale slice this refuses. Only a slice has a tree HEAD to
# compare; the live stack is judged by `worldserver --version` against the release identity.
verify_running_rev() {
    [ -n "${STACK:-}" ] || return 0
    if [ "$DEPLOY" != 1 ] || [ "$RESTART" != 1 ]; then
        printf 'running revision not checked: the old process keeps running (--no-restart / --build-only)\n'
        return 0
    fi
    local want got
    want="$(slice_tree_rev "$STACK")"
    got="$(slice_running_rev "$STACK")"
    [ -n "$want" ] || die "cannot read the tree revision of stack '$STACK' ($SRC)"
    [ -n "$got" ] || die "cannot read the running worldserver's revision on stack '$STACK' (is $WORLD_CONTAINER up?)"
    if [ "${got%+}" != "$want" ]; then
        die "stack $STACK runs worldserver revision $got but its tree HEAD is $want - the deployed binary is not this tree's build (re-run ./dev-loop.sh --stack $STACK --force)"
    fi
    printf 'running revision ok: %s runs %s (its tree HEAD)\n' "$STACK" "$got"
}

# The plain run's no-op exit: nothing newer than the last cycle's stamp, and (for a slice) the
# running worldserver is already its tree's HEAD.
no_cycle_needed() {
    [ "$FORCE" != 1 ] && [ -f "$STAMP" ] && ! changed_since_stamp && ! slice_rev_stale
}

# True when a slice's running worldserver reports a revision other than its tree HEAD. An unreadable
# revision (container down) is not stale: there is nothing running to compare.
slice_rev_stale() {
    [ -n "${STACK:-}" ] || return 1
    local want got
    want="$(slice_tree_rev "$STACK")"
    got="$(slice_running_rev "$STACK")"
    [ -n "$want" ] && [ -n "$got" ] && [ "${got%+}" != "$want" ]
}

deploy_sql() {
    log "Deploying sql/ changes into $WORLD_CONTAINER"
    local sql_root="$SRC/sql"
    [ -d "$sql_root" ] || die "no sql tree at $sql_root"
    # Nothing to copy. The container mounts *this* tree's sql/ read-only (`docker-compose.yml`
    # for the live stack, `${STACK_DIR}/tree/sql` for a slice), so the file this tree holds is
    # already the file the updater reads, and the updater runs at startup. Until 2026-10-01 this
    # function `docker cp`'d the tree's `sql/updates` into that mount, which the daemon refuses
    # (`mounted volume is marked read-only`) and which could never have copied anything a slice
    # needed: the destination *was* a read-only mount of another tree.
    # The `--sql` path restarts the worldserver just like a C++ deploy, so it needs the same
    # preflight: a skipped migration crash-loops the server on the columns the new binary
    # prepares (roadmap item 123). Refuse before the restart.
    migration_preflight
    if [ "$RESTART" != 1 ]; then
        printf 'restart skipped (--no-restart); the auto-updater applies this tree'"'"'s sql/ on the next start\n'
        return 0
    fi
    printf 'sql/ is this container'"'"'s sql/ (a read-only mount of %s); restarting so the updater applies it\n' "$sql_root"
    restart_container "$WORLD_CONTAINER"
}

# --- watch ------------------------------------------------------------------

# Every path whose mtime can change the build. `cmake/` and the top-level `CMakeLists.txt` belong
# here: TrinityCore populates its targets by globbing (cmake/macros/AutoCollect.cmake) and the
# configure is driven from CMakeLists.txt, so editing either one changes the build - and this gate
# used to exit with "no source change since the last cycle" before `cmake --build` ever ran, so the
# edit silently never built (found 2026-10-01; `configure_if_needed`'s fingerprint already covered
# both paths, but it only runs from `build`). The set is exactly the fingerprint's (`src cmake
# CMakeLists.txt`) plus the tree's `sql/`, which the `--sql` fast path classifies.
WATCH_PATHS=("$SRC/src" "$SRC/sql" "$SRC/cmake" "$SRC/CMakeLists.txt")

changed_since_stamp() {
    [ -f "$STAMP" ] || return 0
    [ -n "$(find "${WATCH_PATHS[@]}" -newer "$STAMP" -print -quit 2>/dev/null)" ]
}

# The stamp is the START time of the last successful cycle, not its end: a cycle takes minutes
# (build, deploy, restart), and a source edit made while it runs must stay newer than the stamp so
# the next run sees it. `begin_stamp` takes the time before the build into `$STAMP.next`;
# `commit_stamp` moves it over `$STAMP` once the cycle has succeeded. A failed cycle never reaches
# `commit_stamp`, so the previous stamp stays.
begin_stamp() { mkdir -p "$(dirname "$STAMP")"; touch "$STAMP.next"; }
commit_stamp() { mv -f "$STAMP.next" "$STAMP"; }

cycle() {
    local -a changed=()
    local entry only_sql=0

    begin_stamp
    if [ -f "$STAMP" ]; then
        mapfile -t changed < <(find "${WATCH_PATHS[@]}" -newer "$STAMP" 2>/dev/null)
    fi

    # A cycle that only touched sql/updates can skip the compiler entirely: the
    # file is copied into the container and applied by the auto-updater. No
    # changed file at all (or an explicit --force) means "build".
    if [ "$FORCE" != 1 ] && [ "${#changed[@]}" -gt 0 ] && ! slice_rev_stale; then
        only_sql=1
        for entry in "${changed[@]}"; do
            case "$entry" in
                "$SRC/sql/"*) ;;
                *) only_sql=0; break ;;
            esac
        done
    fi

    if [ "$only_sql" = 1 ]; then
        deploy_sql
    else
        # A plain call, never `build || ...`: a function run as the left side of `||` runs with
        # `set -e` off for its whole body. `build` dies itself when the compile fails.
        build
        if [ "$DEPLOY" = 1 ]; then deploy; fi
    fi

    commit_stamp
}

# Sourced (the tests drive the functions above), not executed: stop before the entry-point flow.
if [ "${BASH_SOURCE[0]}" != "$0" ]; then return 0; fi

# --- status -----------------------------------------------------------------

if [ "${STATUS:-0}" = 1 ]; then
    # `-e`, not `-d`: a slice's source is a `git worktree`, whose `.git` is a *file* pointing at
    # <main-repo>/.git/worktrees/<name>. `-d` therefore rejected every slice and `--status` died with
    # "no source tree" before printing anything (found 2026-09-30).
    [ -e "$SRC/.git" ] || die "no source tree at $SRC"
    printf 'source   : %s (%s)\n' "$SRC" "$(git -C "$SRC" rev-parse --short=12 HEAD)"
    printf 'mode     : development worktree build - not a release image\n'
    printf '           (release identity: ./build-trinitycore.sh --print-plan)\n'
    printf 'build    : %s (%s)\n' "$BUILD_DIR" \
        "$(if [ -f "$BUILD_DIR/CMakeCache.txt" ]; then du -sh "$BUILD_DIR" 2>/dev/null | cut -f1; else echo 'not built yet'; fi)"
    if [ "$(docker inspect -f '{{.State.Status}}' "$BUILDER" 2>/dev/null || true)" = running ]; then
        printf 'builder  : %s (running)\n' "$BUILDER"
        printf 'cmake    : %s\n' "$(bexec sh -c 'test -f /build/CMakeCache.txt && echo configured || echo "not configured"')"
        STATUS_LINKER="$(detect_linker)"
        printf 'linker   : %s\n' "${STATUS_LINKER:-bfd (the builder image has neither ld.mold nor ld.lld)}"
        printf 'config   : %s\n' "$(TRINITY_PCH_FLAGS="$(trinity_pch_flags "$(bexec c++ --version 2>/dev/null | head -1)")" TRINITY_LINKER="$STATUS_LINKER" trinity_cmake_args_sha256)"
        # shellcheck disable=SC2016  # the sh -c script expands inside the builder container
        bexec sh -c 'BIN=$(ls -1d /build/bin/*/bin 2>/dev/null | head -1); test -n "$BIN" && test -f "$BIN/worldserver" && { printf "artifact : %s/worldserver (%s)\n" "$BIN" "$(stat -c%s "$BIN/worldserver")"; stat -c "built    : %y" "$BIN/worldserver"; } || echo "artifact : none"'
    elif container_exists "$BUILDER"; then
        # The builder exists but is stopped: not its normal state since 2026-10-01 (a cycle no longer
        # parks it - `ensure_builder` starts it and leaves it up), but a container stopped by hand or
        # left over from the park era still answers here. Probe it with `docker exec` and every line
        # below leaks a raw "Error response from daemon: container ... is not running", so say what is
        # true instead.
        printf 'builder  : %s (exited - ./dev-loop.sh starts it)\n' "$BUILDER"
    else
        printf 'builder  : not created yet\n'
    fi
    exit 0
fi

if [ "${RESET_CCACHE:-0}" = 1 ] && [ "${RESET:-0}" != 1 ]; then
    die "--reset-ccache only means something together with --reset (it decides whether the shared ccache goes too)"
fi

if [ "${RESET:-0}" = 1 ]; then
    log "Resetting the dev loop"
    docker rm -f "$BUILDER" >/dev/null 2>&1 || true
    # The build directory is the dev loop's own state and goes with --reset. Since item 538's follow-up
    # `bexec` writes it as this user, but a build dir from before then is root-owned and --reset runs
    # before ensure_builder's one-time re-own, so it is emptied through a throwaway container.
    # The ccache is NOT removed: this script's own comments say it "stays shared on purpose" so a
    # slice's first build is warm, and it is measured at 6.8 GB / 326k cached calls. Dropping it costs
    # every slice a cold first build, so it needs an explicit second flag rather than riding along on
    # a routine reset.
    if [ -d "$BUILD_DIR" ]; then
        # `--user 0`: a build dir from before item 538's follow-up was written by a root `bexec`, so a
        # throwaway container running as the image's default user (circleci, uid 1001) cannot delete
        # one of them. Measured 2026-10-01 (A/B on a build dir with root-owned contents): without it
        # the `find -delete` and the `rmdir` both failed, both were swallowed, and `--reset` reported
        # success with the whole directory still in place.
        docker run --rm --user 0 -v "$BUILD_DIR":/build --entrypoint sh "$BUILDER_IMAGE" \
            -c 'find /build -mindepth 1 -delete' >/dev/null 2>&1 || true
        # The directory itself is the user's in every normal case (`ensure_builder` makes it with
        # `mkdir -p`), so this rmdir succeeds. It cannot when Docker created the path as root - a
        # *custom* BUILD_DIR that did not exist before the bind mount - under a sticky parent (/tmp):
        # there only root may unlink it. Say so rather than reporting a clean reset that did not happen.
        rmdir "$BUILD_DIR" 2>/dev/null \
            || printf 'note: %s survived --reset (root-created directory?); remove it with: sudo rm -rf %s\n' "$BUILD_DIR" "$BUILD_DIR" >&2
    fi
    if [ "${RESET_CCACHE:-0}" = 1 ]; then
        docker volume rm "$CCACHE_VOLUME" >/dev/null 2>&1 || true
        printf 'builder container, build directory, deploy dir and the SHARED ccache removed\n'
    else
        printf 'builder container, build directory and deploy dir removed\n'
        printf 'shared ccache kept (%s); drop it too with --reset --reset-ccache\n' "$CCACHE_VOLUME"
    fi
    rm -rf "$DEPLOY_DIR" "$STAMP" "$STAMP.next"
    exit 0
fi

require_docker
[ -d "$SRC/src" ] || die "no source tree at $SRC"

if [ "$SQL_ONLY" = 1 ]; then
    deploy_sql
    exit 0
fi

ensure_builder
configure_if_needed

if [ "$WATCH" = 1 ]; then
    log "Watching $SRC (Ctrl-C to stop; the first cycle runs now)"
    cycle
    while true; do
        if changed_since_stamp; then
            cycle
        else
            sleep 1
        fi
    done
fi

if no_cycle_needed; then
    printf 'no source change since the last cycle (use --watch to wait for one, --force to rebuild anyway)\n'
    exit 0
fi

cycle
