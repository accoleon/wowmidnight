#!/usr/bin/env bash
# vanilla-image.sh - the vanilla (unmodified upstream) extractor image for a client build.
#
# The extractors (mapextractor, vmap4extractor, vmap4assembler, mmaps_generator) must come from the
# core that matches the client, and the framework image (`:local`) is the OLD core right after a core
# update. So extraction uses trinitycore/trinitycore:upstream-<build>, built with
# `./build-trinitycore.sh --no-framework` from origin/master.
#
# Usage:
#   tools/selfupdate/vanilla-image.sh [--build N] [--check|--print-tag]
#     (no flag)   build the image unless it is already current; prints one `ok|skip|do` line
#     --check     report `skip` (current) or `do` (would build); builds nothing
#     --print-tag print the tag only
#     --build N   client build (default: ./client/.build.info)
#
# Current = the tag exists AND its id equals the id of trinitycore/trinitycore:<origin/master short
# sha> (build-trinitycore.sh tags every image with the revision it built; no container is run).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"

BUILD="" MODE=build
while [ $# -gt 0 ]; do
    case "$1" in
        --build) BUILD="${2:?--build needs a number}"; shift ;;
        --check) MODE=check ;;
        --print-tag) MODE=tag ;;
        -h|--help) usage_from 2 "${BASH_SOURCE[0]}"; exit 0 ;;
        *) die "unknown argument: $1 (try --help)" ;;
    esac; shift
done

[ -n "$BUILD" ] || BUILD="$(client_build "$(tree_path "$ROOT" client)")"
case "$BUILD" in ''|'?') die "no client build (./client/.build.info missing)";; esac
TAG="trinitycore/trinitycore:upstream-$BUILD"
[ "$MODE" = tag ] && { echo "$TAG"; exit 0; }

TC="$(tree_path "$ROOT" trinitycore)"
full="$(git -C "$TC" rev-parse --verify --quiet origin/master 2>/dev/null || true)"
[ -n "$full" ] || die "no origin/master in $TC (git fetch there first)"
short="${full:0:12}"
repo="${TAG%%:*}"

current=0 why="no image $TAG"
if image_exists "$TAG"; then
    id="$(docker image inspect -f '{{.Id}}' "$TAG")"
    rid="$(docker image inspect -f '{{.Id}}' "$repo:$short" 2>/dev/null || true)"
    if [ "$id" = "$rid" ]; then current=1; why="$TAG is origin/master $short"
    else why="$TAG is not origin/master $short"; fi
fi

if [ "$current" = 1 ]; then echo "skip: vanilla image $why"; exit 0; fi
if [ "$MODE" = check ]; then echo "do: vanilla image ($why) -> ./build-trinitycore.sh --no-framework --tag $TAG"; exit 0; fi
echo "do: vanilla image ($why)"
"$ROOT/build-trinitycore.sh" --no-framework --tag "$TAG"
echo "ok: vanilla image $TAG built"
