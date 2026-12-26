#!/usr/bin/env bash
#
# release-build.sh - compile and install a staged revision with a PERSISTENT
# build directory, and record what was built.
#
# The image build used to configure a fresh tree per build, which re-invokes the
# compiler for every translation unit. Here the objects live in a BuildKit cache
# mount and the sources come from tools/build/stage-source.sh, which refreshes
# only the files that differ and leaves every unchanged file's timestamp alone -
# so `make` recompiles the delta and no more.
#
# The cache never decides *what* is built; the guard does:
#
#   * revision or the source-file membership changed -> reconfigure. TrinityCore
#     populates its targets by globbing (cmake/macros/AutoCollect.cmake), so an
#     added/renamed/deleted source file is invisible until cmake runs again, and a
#     new revision may have both.
#   * the toolchain or configure identity changed (compiler, cmake, the configure
#     argv, the shared configure file) -> wipe the build directory, then
#     reconfigure: objects produced by another toolchain must never be reused.
#   * nothing relevant changed -> no configure; make's own dependency tracking
#     (.d files) plus ccache (content-keyed) decide, and usually do nothing.
#   * a changed *content* of an existing file is make's business, not the guard's.
#
# The install goes to a per-build directory (a normal layer path, never the cache
# mount), so the image packages exactly the artifacts of this build, and the
# identity file written there is what the image reports as its source.
#
# Usage:
#   release-build.sh --src DIR --build DIR --install DIR --src-index FILE
#                    --source-identity FILE --cmake-common FILE
#                    [--jobs N] [--cache-id ID] [--plan-only] [--print-inputs]
#
# --source-identity is what select-source.sh resolved (mode, branch, revision);
# this script asserts the staged tree still matches it, so the two can never
# disagree about what is being built.
#
# --plan-only prints the guard's decision and exits without touching anything
# (that is how tools/build/tests/selftest.sh exercises it).
# TRINITY_TOOLCHAIN_ID / TRINITY_CMAKE_ID override the two probed toolchain
# identities (the tests use that); the rest of the identity is never overridable.
#
set -euo pipefail

die() { local code="$1"; shift; printf 'release-build: %s\n' "$*" >&2; exit "$code"; }

SRC=""
BUILD=""
INSTALL=""
SRC_INDEX=""
IDENTITY=""
CMAKE_COMMON=""
MODE=""
JOBS=0
CACHE_ID="persistent"
PLAN_ONLY=0
PRINT_INPUTS=0

while [ $# -gt 0 ]; do
    case "$1" in
        --src)          SRC="${2:?}"; shift 2 ;;
        --build)        BUILD="${2:?}"; shift 2 ;;
        --install)      INSTALL="${2:?}"; shift 2 ;;
        --src-index)    SRC_INDEX="${2:?}"; shift 2 ;;
        --cmake-common) CMAKE_COMMON="${2:?}"; shift 2 ;;
        --source-identity) IDENTITY="${2:?}"; shift 2 ;;
        --jobs)         JOBS="${2:?}"; shift 2 ;;
        --cache-id)     CACHE_ID="${2:?}"; shift 2 ;;
        --plan-only)    PLAN_ONLY=1; shift ;;
        --print-inputs) PRINT_INPUTS=1; shift ;;
        -h|--help) sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
        *) die 1 "unknown option '$1' (try --help)" ;;
    esac
done

[ -n "$SRC" ] && [ -n "$BUILD" ] && [ -n "$INSTALL" ] && [ -n "$CMAKE_COMMON" ] && [ -n "$IDENTITY" ] \
    || die 1 "usage: release-build.sh --src DIR --build DIR --install DIR --source-identity FILE --cmake-common FILE ..."
[ -f "$CMAKE_COMMON" ] || die 1 "no configure file at $CMAKE_COMMON"
[ -f "$IDENTITY" ] || die 1 "no source identity at $IDENTITY (select-source.sh writes it)"
MODE="$(sed -n 's/^mode=//p' "$IDENTITY" | head -1)"
expected_branch="$(sed -n 's/^branch=//p' "$IDENTITY" | head -1)"
expected_revision="$(sed -n 's/^revision=//p' "$IDENTITY" | head -1)"
case "$MODE" in framework|vanilla) ;; *) die 1 "the source identity at $IDENTITY has mode='$MODE', expected framework or vanilla" ;; esac
[ "$expected_branch" = bots ] || [ "$expected_branch" = master ] \
    || die 1 "the source identity at $IDENTITY has branch='$expected_branch', expected bots or master"

# genrev and our own cleanliness check must look at the *staging* index, not the
# copied repository's.
if [ -n "$SRC_INDEX" ]; then
    export GIT_INDEX_FILE="$SRC_INDEX"
fi

# shellcheck source=tools/build/cmake-common.sh
source "$CMAKE_COMMON"

# The build-guard decision (the three rules behind a persistent object directory, plus the
# source-file membership hash), shared with dev-loop.sh: tools/build/build-guard.sh.
# shellcheck source=tools/build/build-guard.sh
source "$(dirname "${BASH_SOURCE[0]}")/build-guard.sh"

# The image exports it as ENV; a mismatch here would mean the two ccaches were
# configured differently, which is exactly the drift the shared file exists to
# prevent.
if [ -n "${CCACHE_SLOPPINESS:-}" ] && [ "$CCACHE_SLOPPINESS" != "$TRINITY_CCACHE_SLOPPINESS" ]; then
    die 4 "CCACHE_SLOPPINESS=$CCACHE_SLOPPINESS differs from TRINITY_CCACHE_SLOPPINESS=$TRINITY_CCACHE_SLOPPINESS in $CMAKE_COMMON"
fi

TRINITY_PCH_FLAGS="${TRINITY_PCH_FLAGS:-$(trinity_pch_flags "$(c++ --version 2>/dev/null | head -1)")}"
export TRINITY_BUILD_TYPE="${TRINITY_BUILD_TYPE:-Release}"
export TRINITY_BUILD_TESTING="${TRINITY_BUILD_TESTING:-0}"
export TRINITY_USE_CCACHE="${TRINITY_USE_CCACHE:-1}"
export TRINITY_PCH_FLAGS

# --- identity ---------------------------------------------------------------
revision="$(git -C "$SRC" rev-parse HEAD)"
branch="$(git -C "$SRC" symbolic-ref -q --short HEAD || echo detached)"
dirty="$(git -C "$SRC" status --porcelain --untracked-files=no)"
[ -z "$dirty" ] || die 5 "the staged tree at $SRC is dirty: $(printf '%s' "$dirty" | head -3 | tr '\n' ' ')"
[ "$revision" = "$expected_revision" ] || die 5 "the staged tree is at $revision but the source identity says $expected_revision"
[ "$branch" = "$expected_branch" ] || die 5 "the staged tree is on '$branch' but the source identity says '$expected_branch'"

membership="$(guard_membership "$SRC")"
args_sha="$(trinity_cmake_args_sha256)"
common_sha="$(sha256sum "$CMAKE_COMMON" | cut -d' ' -f1)"
toolchain="${TRINITY_TOOLCHAIN_ID:-$(c++ --version 2>/dev/null | head -1)}"
cmake_id="${TRINITY_CMAKE_ID:-$(cmake --version 2>/dev/null | head -1)}"

stamp="$BUILD/.build-identity"
# The decision itself is tools/build/build-guard.sh's, the same three rules dev-loop.sh applies.
# `fresh` is "the stamp records no revision yet" - a build directory this path has never configured;
# the identity keys and the source keys are the arguments, so the stamp stays a plain key=value file
# that is also the image's /etc/wowmidnight-build-identity.
fresh=no
if [ -z "$(guard_stamp_get "$stamp" revision)" ]; then fresh=yes; fi
decision="$(guard_decide "$fresh" no "$stamp" -- \
    revision="$revision" source-files-sha256="$membership" \
    compiler="$toolchain" cmake="$cmake_id" \
    cmake-args-sha256="$args_sha" cmake-common-sha256="$common_sha")"
action=incremental; reason="${decision#* }"; wipe=no
case "${decision%% *}" in
    wipe)        action=reconfigure; wipe=yes ;;
    reconfigure) action=reconfigure ;;
esac

if [ "$PRINT_INPUTS" = 1 ]; then
    cat <<EOF
revision=$revision
branch=$branch
source-files-sha256=$membership
cmake-args-sha256=$args_sha
cmake-common-sha256=$common_sha
compiler=$toolchain
cmake=$cmake_id
stamp=$stamp
EOF
fi

if [ "$PLAN_ONLY" = 1 ]; then
    printf 'configure=%s reason=%s wipe=%s revision=%s\n' \
        "$([ "$action" = reconfigure ] && echo yes || echo no)" "$reason" "$wipe" "${revision:0:12}"
    exit 0
fi

# Apply the ccache size the identity below records, then state the EFFECTIVE ccache
# settings (not the requested ones) and refuse a ccache whose cache directory is not
# the one the image mounted: ccache honours HOME/CCACHE_DIR, so a RUN that resolved
# a different home would silently compile outside the mount and lose every object.
# CCACHE_MOUNT_DIR is handed down by the Dockerfile (ARG - one definition of the
# path, not a second copy here). One authority for the size: cmake-common.sh.
if [ "$TRINITY_USE_CCACHE" = 1 ]; then
    export CCACHE_MAXSIZE="$TRINITY_CCACHE_MAXSIZE"
    ccache --max-size="$TRINITY_CCACHE_MAXSIZE" >/dev/null
    ccache_cfg="$(ccache --show-config)"
    cfg_field() { printf '%s\n' "$ccache_cfg" | sed -n "s/^([^)]*) $1 = //p" | head -1; }
    ccache_dir="$(cfg_field cache_dir)"
    [ -n "$ccache_dir" ] || die 7 "cannot read cache_dir from 'ccache --show-config'"
    printf 'release-build: ccache effective: dir=%s max_size=%s sloppiness=%s\n' \
        "$ccache_dir" "$(cfg_field max_size)" "$(cfg_field sloppiness)"
    if [ -n "${CCACHE_MOUNT_DIR:-}" ]; then
        real_dir="$(realpath "$ccache_dir" 2>/dev/null || printf '%s' "$ccache_dir")"
        real_mount="$(realpath "$CCACHE_MOUNT_DIR" 2>/dev/null || printf '%s' "$CCACHE_MOUNT_DIR")"
        [ "$real_dir" = "$real_mount" ] \
            || die 7 "ccache uses '$real_dir' but the image mounts '$real_mount': the persistent ccache would be silently unused"
    fi
fi

if [ "$wipe" = yes ]; then
    printf 'release-build: wiping %s (%s)\n' "$BUILD" "$reason"
    find "$BUILD" -mindepth 1 -maxdepth 1 ! -name '.stage-index' -exec rm -rf {} +
fi

if [ "$action" = reconfigure ]; then
    printf 'release-build: cmake configure (%s)\n' "$reason"
    trinity_cmake_configure "$SRC" "$BUILD"
else
    printf 'release-build: no configure (up to date: %s %s)\n' "$branch" "${revision:0:12}"
fi

# The compile keeps to the CPUs compiles may use; `nproc` counts those then.
cpus="$(bash "$(dirname "${BASH_SOURCE[0]}")/compile-cpus.sh")"
[ -z "$cpus" ] || taskset -pc "$cpus" $$ >/dev/null || printf 'release-build: warning: the compile is not confined to CPUs %s\n' "$cpus" >&2
jobs="$JOBS"
case "$jobs" in ''|0) jobs="$(nproc)" ;; esac
# At the lowest priority: it compiles on every hyperthread while game servers run on the same host.
nice -n "${RELEASE_BUILD_NICE:-19}" cmake --build "$BUILD" -- -j"$jobs" -k
mkdir -p "$INSTALL"
cmake --install "$BUILD" --prefix "$INSTALL"

# What this image was built from. One line per fact, greppable and diffable;
# `docker run --rm --entrypoint cat <tag> /etc/wowmidnight-build-identity` is the
# identity oracle (worldserver --version is the revision oracle).
{
    echo "source-mode=$MODE"
    echo "branch=$branch"
    echo "revision=$revision"
    echo "source-files-sha256=$membership"
    echo "cmake-common-sha256=$common_sha"
    echo "cmake-args-sha256=$args_sha"
    echo "build-type=$TRINITY_BUILD_TYPE"
    echo "build-testing=$TRINITY_BUILD_TESTING"
    echo "ccache-enabled=$TRINITY_USE_CCACHE"
    echo "ccache-maxsize=$TRINITY_CCACHE_MAXSIZE"
    echo "ccache-dir=${ccache_dir:-unspecified}"
    echo "ccache-sloppiness=${CCACHE_SLOPPINESS:-$TRINITY_CCACHE_SLOPPINESS}"
    echo "compiler=$toolchain"
    echo "cmake=$cmake_id"
    echo "ccache-version=$(ccache --version 2>/dev/null | head -1)"
    echo "build-cache=$CACHE_ID"
    echo "build-action=$action"
    echo "build-reason=$reason"
} > "$stamp"
cp "$stamp" "$INSTALL/BUILD-IDENTITY"
printf 'release-build: %s %s (%s, %s)\n' "$branch" "${revision:0:12}" "$action" "$reason"
