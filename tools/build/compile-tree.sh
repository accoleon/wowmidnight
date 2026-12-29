#!/usr/bin/env bash
#
# compile-tree.sh - one build of one tree, inside the compile container (compile-service.py starts it as root).
#
# ccache finds an object again only when the compile is the same to the byte, paths included. So every tree is compiled
# as /src into /build: this script enters a mount namespace of its own, puts the tree and its objects there, drops to the
# host user and builds. Trees build side by side and share every object that is equal.
#
# Usage: compile-tree.sh SRC BUILD OUT UID:GID       (environment: MODE=slice|release, JOBS, TRINITY_*)
#   slice    ninja worldserver bnetserver; with PUBLISH=1 the executables go to OUT/bin and OUT/lib
#   release  tools/build/release-build.sh into OUT/home/circleci/project/install, for docker/Dockerfile.trinitycore
#
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "${1:-}" != --inside ]; then
    mkdir -p /src /build /usr/bin/check_install
    # shellcheck disable=SC2016  # the inner shell expands it
    exec unshare --mount --propagation private bash -c '
        set -euo pipefail
        mount --bind "$2" /src
        mount -o remount,bind,ro /src
        mount --bind "$3" /build
        # The default prefix of the configure is relative, so the *.conf.dist files install under /bin/check_install,
        # outside the prefix of the image: a tmpfs takes them.
        [ "$MODE" != release ] || mount -t tmpfs -o mode=1777 tmpfs /usr/bin/check_install
        cd /
        exec setpriv --reuid "${5%:*}" --regid "${5#*:}" --clear-groups bash "$1" --inside "$4"
    ' _ "$HERE/compile-tree.sh" "$1" "$2" "$3" "$4"
fi
OUT="$2"
export HOME=/tmp TRINITY_LINKER=mold

if [ "$MODE" = release ]; then
    install="$OUT/home/circleci/project/install"
    rm -rf "$OUT"
    mkdir -p "$install"
    bash "$HERE/release-build.sh" --src /src --build /build --install "$install" \
        --source-identity /build/.source-identity --cmake-common "$HERE/cmake-common.sh" --jobs "$JOBS" --cache-id release
    cp -a /src/contrib/Docker/. "$install/"
    cp -a /src/sql "$install/sql"
    rm -rf "$install/sql/old"
    exit 0
fi

# shellcheck source=tools/build/cmake-common.sh
source "$HERE/cmake-common.sh"
# shellcheck source=tools/build/build-guard.sh
source "$HERE/build-guard.sh"
compiler="$(c++ --version | head -1)"
TRINITY_PCH_FLAGS="$(trinity_pch_flags "$compiler")"
export TRINITY_PCH_FLAGS TRINITY_BUILD_RPATH=1

# What decides between keeping the objects, a new configure and a wipe: tools/build/build-guard.sh, as for the image.
stamp=/build/.build-identity
keys=("source-files-sha256=$(guard_membership /src)" "compiler=$compiler" "cmake=$(cmake --version | head -1)"
    "cmake-args-sha256=$(trinity_cmake_args_sha256)")
fresh=no
[ -f /build/build.ninja ] || fresh=yes
decision="$(guard_decide "$fresh" no "$stamp" -- "${keys[@]}")"
if [ "${decision%% *}" = wipe ]; then find /build -mindepth 1 -delete; fi
if [ "${decision%% *}" != skip ]; then
    echo "configure: ${decision#* }"
    trinity_cmake_configure /src /build > /build/.configure.log 2>&1 || { cat /build/.configure.log; exit 1; }
    printf '%s\n' "${keys[@]}" > "$stamp"
fi

# Its own run: ninja looks at the header before the step that may rewrite it, and would compile the new revision into the
# binary one build late.
cmake --build /build --target revision_data.h -- --quiet
cmake --build /build --target worldserver bnetserver -- --quiet -j "$JOBS" -k 0

# The server a slice runs is a copy, so a compile that runs ahead never changes a file somebody is deploying.
if [ "${PUBLISH:-0}" = 1 ]; then
    built="$(ls -1d /build/bin/*/bin)"
    rm -rf "$OUT.new"
    mkdir -p "$OUT.new/bin" "$OUT.new/lib"
    # A plain copy: a reflink of a file just linked first waits for it to reach the disk.
    cp --reflink=never "$built/worldserver" "$built/bnetserver" "$OUT.new/bin/"
    cp --reflink=never "$built"/../lib/*.so "$OUT.new/lib/"
    rm -rf "$OUT"
    mv -T "$OUT.new" "$OUT"
fi
