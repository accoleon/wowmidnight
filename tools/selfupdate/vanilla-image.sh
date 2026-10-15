#!/usr/bin/env bash
# vanilla-image.sh - the extractor image for a client build (items 534, 535).
#
# The extractors (mapextractor, vmap4extractor, vmap4assembler, mmaps_generator) must come from the
# core that matches the client, and the framework image (`:local`) is the OLD core right after a core
# update. So extraction uses a vanilla (no framework) image built with `./build-trinitycore.sh
# --no-framework --rev <sha>`:
#   extract mode (default)  trinitycore/trinitycore:extract-<build>, built from the source ref
#                           (default exp/mmapsfast535: upstream + the fast tools mapextractor_fast,
#                           mmaps_generator_fast; later "upstream master + merged PRs"). Item 535.
#   --vanilla               trinitycore/trinitycore:upstream-<build> from origin/master (item 534)
#
# Identity rule: build-trinitycore.sh --no-framework --rev already accepts ANY commit of the clone
# (the image stamp says "(master branch)"). This helper adds the narrow guard: the ref must resolve
# in the clone, share history with origin/master, and is recorded (ref + rev) in the output.
#
# Usage:
#   tools/selfupdate/vanilla-image.sh [--build N] [--ref REF] [--vanilla] [--check|--print-tag|--print-rev]
#     (no flag)    build the image unless it is already current; prints one `ok|skip|do` line
#     --check      report `skip` (current) or `do` (would build); builds nothing
#     --print-tag  print the tag only;  --print-rev  print `<ref> <full sha>` only
#     --build N    client build (default: ./client/.build.info)
#     --ref REF    source ref in the trinitycore clone (default: $EXTRACT_REF, else exp/mmapsfast535)
#     --vanilla    the old origin/master `upstream-<build>` image instead (ignores --ref)
#
# Current = the tag exists AND its id equals the id of trinitycore/trinitycore:<rev short sha>
# (build-trinitycore.sh tags every image with the revision it built; no container is run).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"

BUILD="" MODE=build KIND=extract REF="${EXTRACT_REF:-exp/mmapsfast535}"
while [ $# -gt 0 ]; do
    case "$1" in
        --build) BUILD="${2:?--build needs a number}"; shift ;;
        --check) MODE=check ;;
        --print-tag) MODE=tag ;;
        --print-rev) MODE=rev ;;
        --ref) REF="${2:?--ref needs a ref}"; shift ;;
        --vanilla) KIND=vanilla ;;
        -h|--help) usage_from 2 "${BASH_SOURCE[0]}"; exit 0 ;;
        *) die "unknown argument: $1 (try --help)" ;;
    esac; shift
done

[ -n "$BUILD" ] || BUILD="$(client_build "$(tree_path "$ROOT" client)")"
case "$BUILD" in ''|'?') die "no client build (./client/.build.info missing)";; esac
if [ "$KIND" = extract ]; then TAG="trinitycore/trinitycore:extract-$BUILD"; else TAG="trinitycore/trinitycore:upstream-$BUILD"; fi
[ "$MODE" = tag ] && { echo "$TAG"; exit 0; }

TC="$(tree_path "$ROOT" trinitycore)"
upstream="$(git -C "$TC" rev-parse --verify --quiet origin/master 2>/dev/null || true)"
if [ "$KIND" = extract ]; then
    full="$(git -C "$TC" rev-parse --verify --quiet "$REF^{commit}" 2>/dev/null || true)"
    [ -n "$full" ] || die "extract ref '$REF' is not a commit in $TC (pass --ref, or git fetch there)"
    [ "$MODE" != rev ] || { echo "$REF $full"; exit 0; }
    if [ -n "$upstream" ] && [ -z "$(git -C "$TC" merge-base "$full" "$upstream" 2>/dev/null || true)" ]; then
        die "extract ref '$REF' shares no history with origin/master; refusing to build an unrelated tree"
    fi
    desc="$REF ${full:0:12}"
else
    [ "$MODE" != rev ] || { echo "origin/master ${upstream}"; exit 0; }
    full="$upstream"
    [ -n "$full" ] || die "no origin/master in $TC (git fetch there first)"
    desc="origin/master ${full:0:12}"
fi
short="${full:0:12}"
repo="${TAG%%:*}"

current=0 why="no image $TAG"
if image_exists "$TAG"; then
    id="$(docker image inspect -f '{{.Id}}' "$TAG")"
    rid="$(docker image inspect -f '{{.Id}}' "$repo:$short" 2>/dev/null || true)"
    if [ "$id" = "$rid" ]; then current=1; why="$TAG is $desc"
    else why="$TAG is not $desc"; fi
fi

build_cmd=("$ROOT/build-trinitycore.sh" --no-framework --rev "$full" --tag "$TAG")
if [ "$current" = 1 ]; then echo "skip: extractor image $why"; exit 0; fi
if [ "$MODE" = check ]; then echo "do: extractor image ($why) -> ${build_cmd[*]#"$ROOT"/}"; exit 0; fi
echo "do: extractor image ($why)"
"${build_cmd[@]}"
echo "ok: extractor image $TAG built from $desc"
