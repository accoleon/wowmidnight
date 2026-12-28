#!/usr/bin/env bash
#
# release-container.sh - compile a committed revision for the release image in a container like a slice's builder.
#
# ccache finds an object again only when the compile is the same to the byte, paths included. A slice compiles /src into
# /build with the ccache volume wowmidnight-builder-ccache; so does this, with the same image and configure flags, so
# what a slice compiled is not compiled again for the image that lands it, nor the other way round.
#
# The source is a clone of its own ($RUNTIME_ROOT/release-build/src) that borrows the objects of trinitycore/
# (`git clone --shared`): the checkout moves its own branch, never one of trinitycore/, and rewrites only the files that
# differ, so make keeps the objects of the rest. release-build.sh decides what a changed revision, flag or compiler
# makes stale, as in the image build.
#
# Prints the directory to hand to `docker buildx build --build-context builder=DIR`: it stands for the compile stage of
# docker/Dockerfile.trinitycore and holds home/circleci/project/install.
#
# Usage: release-container.sh --repo DIR --rev SHA --mode framework|vanilla [--jobs N] [--result FILE]
#   RELEASE_BUILD_DIR   the persistent directory (default $RUNTIME_ROOT/release-build)
#   BUILDER_IMAGE, CCACHE_VOLUME   as in dev-loop.sh
# The build's log goes to stderr, the directory to stdout, and to FILE with --result.
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
# shellcheck source=tools/build/cmake-common.sh
source "$HERE/cmake-common.sh"
die() { printf 'release-container: %s\n' "$*" >&2; exit 1; }

REPO="" REV="" MODE=framework JOBS=0 RESULT=""
while [ $# -gt 0 ]; do
    case "$1" in
        --repo) REPO="${2:?}"; shift 2 ;;
        --rev)  REV="${2:?}"; shift 2 ;;
        --mode) MODE="${2:?}"; shift 2 ;;
        --jobs) JOBS="${2:?}"; shift 2 ;;
        --result) RESULT="${2:?}"; shift 2 ;;
        *) die "unknown option '$1'" ;;
    esac
done
[ -n "$REPO" ] && [ -n "$REV" ] || die "usage: release-container.sh --repo DIR --rev SHA --mode framework|vanilla [--jobs N]"
case "$MODE" in framework) branch=bots ;; vanilla) branch=master ;; *) die "--mode must be framework or vanilla" ;; esac

IMAGE="${BUILDER_IMAGE:-trinitycore/circle-ci:debian-13-builder-mold}"
VOLUME="${CCACHE_VOLUME:-wowmidnight-builder-ccache}"
if [ -z "${RELEASE_BUILD_DIR:-}" ]; then
    RELEASE_BUILD_DIR="${RUNTIME_ROOT:-$(python3 -c "import sys; sys.path.insert(0, '$ROOT/tools/lib'); import landing_lock; print(landing_lock.runtime_root())")}/release-build"
fi
D="$RELEASE_BUILD_DIR"
gitdir="$(git -C "$REPO" rev-parse --path-format=absolute --git-common-dir)"
mkdir -p "$D/build"

exec 9>"$D/.lock"
flock 9   # one release build at a time: they share the clone and the objects

borrow() { rm -rf "$D/src"; git clone -q --shared --no-checkout "$gitdir" "$D/src" >&2; }
[ "$(cat "$D/src/.git/objects/info/alternates" 2>/dev/null || true)" = "$gitdir/objects" ] || borrow
# The borrowed objects of the last revision can be gone (a rebase, then a gc): the clone is made anew.
git -C "$D/src" checkout -q -f -B "$branch" "$REV" >&2 || { borrow; git -C "$D/src" checkout -q -f -B "$branch" "$REV" >&2; }
[ "$(git -C "$D/src" rev-parse HEAD)" = "$(git -C "$REPO" rev-parse "$REV^{commit}")" ] || die "the clone is not at $REV"
printf 'mode=%s\nbranch=%s\nrevision=%s\n' "$MODE" "$branch" "$(git -C "$D/src" rev-parse HEAD)" > "$D/build/.source-identity"

# The configure's default prefix is relative, so the *.conf.dist files install under /bin/check_install, outside the
# prefix of the image: a tmpfs takes them.
rm -rf "$D/out"
mkdir -p "$D/out/home/circleci/project/install"
docker run --rm --name "wow-release-builder" --cpu-shares 128 -u "$(id -u):$(id -g)" -w / \
    -v "$D/src":/src:ro -v "$gitdir":"$gitdir":ro -v "$D/build":/build -v "$VOLUME":/ccache \
    --tmpfs /usr/bin/check_install:mode=1777 -v "$D/out/home/circleci/project/install":/install -v "$HERE":/tools-build:ro \
    -e HOME=/tmp -e CCACHE_DIR=/ccache -e CCACHE_MOUNT_DIR=/ccache -e CCACHE_SLOPPINESS="$TRINITY_CCACHE_SLOPPINESS" \
    -e GIT_OPTIONAL_LOCKS=0 -e TRINITY_LINKER=mold \
    -e TRINITY_BUILD_TYPE="${TRINITY_BUILD_TYPE:-Release}" -e TRINITY_BUILD_TESTING="${TRINITY_BUILD_TESTING:-0}" \
    -e TRINITY_USE_CCACHE="${TRINITY_USE_CCACHE:-1}" --entrypoint bash "$IMAGE" -c '
        set -euo pipefail
        export CCACHE_STATSLOG=/tmp/ccache-statslog
        bash /tools-build/release-build.sh --src /src --build /build --install /install \
            --source-identity /build/.source-identity --cmake-common /tools-build/cmake-common.sh \
            --jobs "$1" --cache-id release-build
        cp -a /src/contrib/Docker/. /install/
        cp -a /src/sql /install/sql
        rm -rf /install/sql/old
        if [ -s "$CCACHE_STATSLOG" ]; then echo "ccache, this build:"; ccache --show-log-stats; fi
    ' _ "$JOBS" >&2
[ -z "$RESULT" ] || printf '%s\n' "$D/out" > "$RESULT"
printf '%s\n' "$D/out"
