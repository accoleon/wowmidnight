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
#   tried and removed; see docs/history/slice-speed-2026-09-30.md.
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
# The base builder image plus lld (docker/Dockerfile.builder; the upstream one carries bfd only, and
# linking is the second-largest step of a cycle after the boot gate). `detect_linker` still probes for
# the binary, so a stale image keeps working with bfd rather than failing on `-fuse-ld=lld`.
BUILDER_IMAGE="${BUILDER_IMAGE:-trinitycore/circle-ci:debian-13-builder-lld}"
# The cmake build directory is a HOST directory bind-mounted at /build, not a docker named volume:
# a volume lives under /var/lib/docker (a *different* btrfs filesystem on this host), so nothing on
# the repo side can reflink it, and a volume does not leave with the stack directory the way every
# other piece of slice state does. `stack.sh rm` therefore has no volume to remove.
BUILD_DIR="${BUILD_DIR:-$ROOT/build/dev-loop}"
CCACHE_VOLUME="${CCACHE_VOLUME:-wowmidnight-builder-ccache}"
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
# a build with 4 builders up got 8 jobs where one with none gets 28. `build` therefore writes a
# marker into the build directory (its epoch and pid) while `cmake --build` runs and removes it
# after; the marker's host path is the same directory `build` is using, so a stale marker (a build
# that was killed) is recognised by its dead pid and ignored. A build with no marker at all still
# counts as this one build, which is why the floor is 1 and not 0.
# Computed at build time, not at parse time: the count costs a `find`, and `--help`, `--status`,
# `--reset` and the sql-only path never build. `JOBS=` still overrides it.
BUILD_MARKER=""
builder_jobs() {
    local busy=0 m pid
    local -a markers=("$ROOT"/build/dev-loop/.dev-loop-building "$ROOT"/stacks/active/*/build/.dev-loop-building)
    for m in "${markers[@]}"; do
        [ -f "$m" ] || continue
        pid="$(cut -d' ' -f2 "$m" 2>/dev/null)"
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            busy=$(( busy + 1 ))
        else
            rm -f "$m" 2>/dev/null || true
        fi
    done
    # This build is one of the builds in flight, and its own marker is written after this call (it
    # cannot be written before, or a build that never starts would still count). Verified 2026-10-01
    # on slice `stackverify`: without the +1, two other live markers produced `-j14` while three
    # compiles were running, i.e. 42 threads on a 32-thread host.
    busy=$(( busy + 1 ))
    local jobs=$(( 28 / busy ))
    if [ "$jobs" -lt 8 ]; then jobs=8; fi
    printf '%s' "$jobs"
}
STAMP="$ROOT/build/.dev-loop-stamp"

WATCH=0
CONFIGURE=0
FORCE=0
DEPLOY=1
RESTART=1
SQL_ONLY=0

log() { printf '\n=== %s ===\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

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

# The knobs cmake-common.sh reads. The dev loop builds a Release tree with ccache
# and with a build-tree RUNPATH, because it deploys build-tree binaries (see the
# RUNPATH trap below). TRINITY_PCH_FLAGS needs the container's compiler, so it is
# set in configure_if_needed.
TRINITY_BUILD_TYPE="${BUILD_TYPE:-Release}"
TRINITY_BUILD_TESTING=0
TRINITY_USE_CCACHE=1
TRINITY_BUILD_RPATH=1
TRINITY_PCH_FLAGS=""

usage() { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; }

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
    STACK_DIR="$ROOT/stacks/active/$STACK"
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

    if docker inspect "$BUILDER" >/dev/null 2>&1; then
        # A builder is only reusable when it mounts *this* run's source and build directory - and a
        # worktree also needs its git dir, or the revision stamp silently reads "unknown (Archived)".
        # One inspect answers the question, and a mismatch recreates it: the old shape checked the
        # git dir only, so a container left over from the named-volume era kept mounting the volume
        # while the loop wrote to the host directory (the mounts are fixed at create time).
        local mounted_build mounted_git
        mounted_build="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/build"}}{{.Source}}{{end}}{{end}}' "$BUILDER" 2>/dev/null)"
        mounted_git="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/src"}}{{.Source}}{{end}}{{end}}' "$BUILDER" 2>/dev/null)"
        if [ "$mounted_build" != "$BUILD_DIR" ] || [ "$mounted_git" != "$SRC" ]; then
            log "Recreating builder $BUILDER (it mounts /build=$mounted_build /src=$mounted_git; this run needs $BUILD_DIR and $SRC)"
            docker rm -f "$BUILDER" >/dev/null
        elif [ -n "$common" ] && ! docker inspect -f '{{range .Mounts}}{{.Source}} {{end}}' "$BUILDER" | grep -qF "$common"; then
            log "Recreating builder $BUILDER (created before the worktree git mount)"
            docker rm -f "$BUILDER" >/dev/null
        else
            [ "$(docker inspect -f '{{.State.Running}}' "$BUILDER")" = "true" ] || docker start "$BUILDER" >/dev/null
            return 0
        fi
    fi

    docker image inspect "$BUILDER_IMAGE" >/dev/null 2>&1 \
        || die "builder image $BUILDER_IMAGE is missing (run ./build-trinitycore.sh once)"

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

# The build/ccache volumes are root-owned, so exec as root: the builders only
# ever touch /build and /ccache, never the (read-only) source mount.
bexec() { docker exec -u 0 -w / "$BUILDER" "$@"; }

# "lld" when the builder image provides it, empty otherwise (the upstream base image has bfd only;
# docker/Dockerfile.builder adds lld). Probed rather than assumed, so an image built before that
# change keeps linking with bfd instead of dying on `invalid linker name in argument '-fuse-ld=lld'`.
detect_linker() { bexec sh -c 'command -v ld.lld >/dev/null 2>&1' && printf 'lld'; }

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
    local d; for d in /src $(git_extra_mount); do
        [ -n "$d" ] || continue
        bexec git config --global --get-all safe.directory 2>/dev/null | grep -qx "$d" \
            || bexec git config --global --add safe.directory "$d"
    done

    # The configure identity: the PCH flags come from the compiler *inside* the container, and both
    # they and the rest of the argv are part of what makes an object reusable - so they are resolved
    # before anything is compared against the build directory.
    TRINITY_PCH_FLAGS="$(trinity_pch_flags "$(bexec c++ --version 2>/dev/null | head -1)")"
    # The linker is part of the configure identity too: switching to the lld builder image changes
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
    local sources fingerprint recorded recorded_argv have_cache=0
    fingerprint="$(bexec sh -c 'cd /src && find src cmake CMakeLists.txt -type f -printf "%p\n" 2>/dev/null | sort | sha256sum | cut -d" " -f1')"
    recorded="$(bexec cat /build/.dev-loop-source-files 2>/dev/null || true)"
    recorded_argv="$(bexec cat /build/.dev-loop-argv-sha 2>/dev/null || true)"
    if bexec test -f /build/CMakeCache.txt; then have_cache=1; fi

    if [ "$have_cache" = 1 ] && [ "$ARGV_SHA" != "$recorded_argv" ]; then
        sources="configure identity changed (objects wiped)"
        log "wipe  /build objects: the configure argv is not the one they were built with"
        bexec sh -c 'find /build -mindepth 1 -maxdepth 1 ! -name ".dev-loop-*" -exec rm -rf {} +'
    elif [ "$have_cache" != 1 ]; then
        sources=first
    elif [ "$CONFIGURE" = 1 ]; then
        sources="forced (--configure)"
    elif [ "$fingerprint" != "$recorded" ]; then
        sources=changed
    else
        return 0
    fi

    log "cmake configure ($sources; ~3 s; --configure forces, --reset wipes)"

    # The argv below is tools/build/cmake-common.sh, the same file the image
    # builder configures with; the dev loop only adds the build-tree RUNPATH,
    # because it deploys build-tree binaries (see the RUNPATH trap above).
    local -a cmake_args=()
    mapfile -t cmake_args < <(trinity_cmake_args)
    bexec cmake -S /src -B /build "${cmake_args[@]}" >/dev/null
    bexec sh -c "printf '%s\n' '$fingerprint' > /build/.dev-loop-source-files"
    bexec sh -c "printf '%s\n' '$ARGV_SHA' > /build/.dev-loop-argv-sha"
}

# --- build ------------------------------------------------------------------

build() {
    local started ended jobs
    # The builder is left running between cycles (2026-10-01: parking it cost 1.13 s per cycle -
    # `docker stop -t 1` pays the full grace because `sleep infinity` ignores SIGTERM - and bought
    # nothing, since `builder_jobs` divides the compile budget by *build markers*, not by running
    # containers; an idle `sleep infinity` costs no CPU). `ensure_builder` is a no-op when it is
    # already up, and a no-op for a container whose mounts are this run's.
    ensure_builder
    jobs="${JOBS:-$(builder_jobs)}"
    started=$(date +%s)

    log "Building (incremental, -j$jobs)"
    # Announce this build to every other dev-loop on the host: builder_jobs divides the CPU budget by
    # the builds in flight, and this marker (epoch + pid, in the build directory the host can see) is
    # what "in flight" means. Removed right after the compile; a marker whose pid is gone - a build
    # that was killed - is ignored and cleaned up by builder_jobs.
    BUILD_MARKER="$BUILD_DIR/.dev-loop-building"
    mkdir -p "$BUILD_DIR"
    printf '%s %s\n' "$(date +%s)" "$$" > "$BUILD_MARKER"
    if ! bexec cmake --build /build --target worldserver bnetserver -j"$jobs" -- -k; then
        rm -f "$BUILD_MARKER"
        return 1
    fi
    rm -f "$BUILD_MARKER"

    ended=$(date +%s)
    printf 'build: %ss\n' "$((ended - started))"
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

# A build-tree binary carries a build-tree RUNPATH; if that (or anything else)
# leaves a library unresolvable in the runtime image the process dies with
# status 127 in a restart loop, which is exactly what must never happen
# unnoticed. Check it before the container is restarted.
verify_binary() {
    local container="$1" bin="$2" out
    if ! out=$(docker exec "$container" ldd "/usr/local/bin/$bin" 2>&1); then
        printf 'warning: could not run ldd on %s; skipping the check\n' "$bin" >&2
        return 0
    fi

    if printf '%s\n' "$out" | grep -q 'not found'; then
        printf '%s\n' "$out" | grep 'not found' >&2
        return 1
    fi

    return 0
}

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
migration_preflight() {
    local ws dbc db newest newest_id f id dups bad=0 applied
    ws="$(target_container worldserver)"
    docker inspect "$ws" >/dev/null 2>&1 || return 0
    dbc="${DB_CONTAINER:-wowmidnight-db}"
    [ -n "${STACK:-}" ] && dbc="wow-$STACK-db"
    docker inspect "$dbc" >/dev/null 2>&1 || return 0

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
        applied="$(docker exec "$dbc" mysql -uroot -ptrinitycore "$db" -N \
                   -e 'SELECT name FROM updates ORDER BY name DESC' 2>/dev/null)" || continue
        [ -n "$applied" ] || continue
        newest="$(printf '%s\n' "$applied" | head -1)"
        newest_id="${newest:0:13}"

        for f in $(ls "$SRC/sql/updates/$db/master/"); do
            id="${f:0:13}"
            printf '%s\n' "$applied" | grep -Fqx "$f" && continue
            # Not applied is normal (the updater applies it at startup) *unless*
            # the updater will treat it as archived and never look at it.
            if [ ! "$id" \> "$newest_id" ]; then
                printf 'error: sql/updates/%s/master/%s is unapplied and its id (%s) is not newer than the newest applied row (%s), so the updater will skip it. Give it a free, newer id.\n' "$db" "$f" "$id" "$newest" >&2
                bad=1
            fi
        done

        dups="$(ls "$SRC/sql/updates/$db/master/" | sed -E 's/^([0-9]{4}_[0-9]{2}_[0-9]{2}_[0-9]{2})_.*/\1/' | sort | uniq -d | tr '\n' ' ')"
        [ -n "$dups" ] && printf 'warning: sql/updates/%s/master/ reuses the id(s): %s\n' "$db" "$dups" >&2
    done

    [ "$bad" = 0 ] || die "the migration preflight failed (roadmap item 123) - fix the sql/updates id or the sql/ mount, then re-run"
}

deploy() {
    local changed=() bin target hash_built preflighted=0
    mkdir -p "$DEPLOY_DIR"

    for bin in worldserver bnetserver; do
        target="$(target_container "$bin")"
        if ! docker inspect "$target" >/dev/null 2>&1; then
            printf '%s: no container %s (skipped)\n' "$bin" "$target"
            continue
        fi
        hash_built="$(built_hash "$bin")"

        if [ "$hash_built" = "$(last_deployed_hash "$bin")" ] && [ "$hash_built" = "$(deployed_hash "$bin")" ]; then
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
        # rolled back without rebuilding or touching the image.
        docker cp "$target:/usr/local/bin/$bin" "$DEPLOY_DIR/$bin.prev" >/dev/null 2>&1 || true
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
        printf '%s: deployed to %s (%s)\n' "$bin" "$target" "$(numfmt --to=iec "$(stat -c%s "$DEPLOY_DIR/$bin")")"
    done

    # Refresh the runtime libraries too when the build tree has them (96 KB).
    if bexec test -d /build/bin/check_install/lib; then
        docker cp "$BUILDER:/build/bin/check_install/lib/." "$WORLD_CONTAINER:/usr/local/lib/" >/dev/null 2>&1 || true
    fi

    [ "${#changed[@]}" -gt 0 ] || { printf 'nothing to deploy\n'; return 0; }

    if [ "$RESTART" != 1 ]; then
        printf 'restart skipped (--no-restart); the new binaries are in place\n'
        return 0
    fi

    for bin in "${changed[@]}"; do
        restart_container "$(target_container "$bin")"
    done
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

touch_stamp() { mkdir -p "$(dirname "$STAMP")"; touch "$STAMP"; }

cycle() {
    local -a changed=()
    local entry only_sql=0

    if [ -f "$STAMP" ]; then
        mapfile -t changed < <(find "${WATCH_PATHS[@]}" -newer "$STAMP" 2>/dev/null)
    fi

    # A cycle that only touched sql/updates can skip the compiler entirely: the
    # file is copied into the container and applied by the auto-updater. No
    # changed file at all (or an explicit --force) means "build".
    if [ "$FORCE" != 1 ] && [ "${#changed[@]}" -gt 0 ]; then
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
        build
        [ "$DEPLOY" = 1 ] && deploy
    fi

    touch_stamp
}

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
        printf 'linker   : %s\n' "${STATUS_LINKER:-bfd (the builder image has no ld.lld)}"
        printf 'config   : %s\n' "$(TRINITY_PCH_FLAGS="$(trinity_pch_flags "$(bexec c++ --version 2>/dev/null | head -1)")" TRINITY_LINKER="$STATUS_LINKER" trinity_cmake_args_sha256)"
        bexec sh -c 'BIN=$(ls -1d /build/bin/*/bin 2>/dev/null | head -1); test -n "$BIN" && test -f "$BIN/worldserver" && { printf "artifact : %s/worldserver (%s)\n" "$BIN" "$(stat -c%s "$BIN/worldserver")"; stat -c "built    : %y" "$BIN/worldserver"; } || echo "artifact : none"'
    elif docker inspect "$BUILDER" >/dev/null 2>&1; then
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
    # The build directory is the dev loop's own state and goes with --reset. It is root-owned (the
    # builder execs as root), so it is emptied through a throwaway container rather than as this user.
    # The ccache is NOT removed: this script's own comments say it "stays shared on purpose" so a
    # slice's first build is warm, and it is measured at 6.8 GB / 326k cached calls. Dropping it costs
    # every slice a cold first build, so it needs an explicit second flag rather than riding along on
    # a routine reset.
    if [ -d "$BUILD_DIR" ]; then
        docker run --rm -v "$BUILD_DIR":/build --entrypoint sh "$BUILDER_IMAGE" \
            -c 'find /build -mindepth 1 -delete' >/dev/null 2>&1 || true
        rmdir "$BUILD_DIR" >/dev/null 2>&1 || true
    fi
    if [ "${RESET_CCACHE:-0}" = 1 ]; then
        docker volume rm "$CCACHE_VOLUME" >/dev/null 2>&1 || true
        printf 'builder container, build directory, deploy dir and the SHARED ccache removed\n'
    else
        printf 'builder container, build directory and deploy dir removed\n'
        printf 'shared ccache kept (%s); drop it too with --reset --reset-ccache\n' "$CCACHE_VOLUME"
    fi
    rm -rf "$DEPLOY_DIR" "$STAMP"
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

if [ "$FORCE" != 1 ] && [ -f "$STAMP" ] && ! changed_since_stamp; then
    printf 'no source change since the last cycle (use --watch to wait for one, --force to rebuild anyway)\n'
    exit 0
fi

cycle
