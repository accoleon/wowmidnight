#!/usr/bin/env bash
#
# release-container.sh - compile a committed revision for the release image in the host's one compile container.
#
# The revision is checked out in a clone of its own, the tree `release` of the compile service (compile-service.py),
# which borrows the objects of trinitycore/ and rewrites only the files that differ. release-build.sh decides what a
# changed revision, flag or compiler makes stale, as in the image build. The service gives this build the first free
# jobs, and every slice's compiles are in the same ccache.
#
# Prints the directory to hand to `docker buildx build --build-context builder=DIR`: it stands for the compile stage of
# docker/Dockerfile.trinitycore and holds home/circleci/project/install.
#
# Usage: release-container.sh --repo DIR --rev SHA --mode framework|vanilla [--result FILE]
#   COMPILE_ROOT, COMPILER_NAME, BUILDER_IMAGE, CCACHE_VOLUME   as in tools/build/compiler
# The build's log goes to stderr, the directory to stdout, and to FILE with --result.
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
die() { printf 'release-container: %s\n' "$*" >&2; exit 1; }

REPO="" REV="" MODE=framework RESULT=""
while [ $# -gt 0 ]; do
    case "$1" in
        --repo) REPO="${2:?}"; shift 2 ;;
        --rev)  REV="${2:?}"; shift 2 ;;
        --mode) MODE="${2:?}"; shift 2 ;;
        --result) RESULT="${2:?}"; shift 2 ;;
        *) die "unknown option '$1'" ;;
    esac
done
[ -n "$REPO" ] && [ -n "$REV" ] || die "usage: release-container.sh --repo DIR --rev SHA --mode framework|vanilla"
case "$MODE" in framework) branch=bots ;; vanilla) branch=master ;; *) die "--mode must be framework or vanilla" ;; esac

if [ -z "${COMPILE_ROOT:-}" ]; then
    COMPILE_ROOT="$(python3 -c "import sys; sys.path.insert(0, '$ROOT/tools/lib'); import landing_lock; print(landing_lock.runtime_root())")/compile"
fi
D="$COMPILE_ROOT/release"
gitdir="$(git -C "$REPO" rev-parse --path-format=absolute --git-common-dir)"
REV="$(git -C "$REPO" rev-parse --verify "$REV^{commit}")"
mkdir -p "$D/build"

exec 9>"$D/.lock"
flock 9   # one release build at a time: they share the clone and the objects
"$HERE/compile-clone.sh" "$gitdir" "$D/src" "$branch" "$REV" >&2 || die "the clone is not at $REV"
printf 'mode=%s\nbranch=%s\nrevision=%s\n' "$MODE" "$branch" "$REV" > "$D/build/.source-identity"

"$HERE/compiler" build release >&2 9>&-
[ -z "$RESULT" ] || printf '%s\n' "$D/out" > "$RESULT"
printf '%s\n' "$D/out"
