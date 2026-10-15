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
#     --check      report `skip` (current) or `do` (would build) + the base status; builds/rebases nothing
#     --print-tag  print the tag only;  --print-rev  print `<ref> <full sha> base: <status>` only
#     --build N    client build (default: ./client/.build.info)
#     --ref REF    source ref in the trinitycore clone (default: $EXTRACT_REF, else exp/mmapsfast535)
#     --vanilla    the old origin/master `upstream-<build>` image instead (ignores --ref)
#
# Base rule (item 534 gap 11): the fast-tool commits must sit on the CURRENT origin/master, because a
# client-patch core update ("Core: Update to 12.x") changes map_extractor (DBFilesClientList.h) and the
# DB2 structures, and an unrebased image would extract with stale definitions. So in extract mode, when
# `git merge-base <ref> origin/master` != origin/master:
#   - build mode: the ref's own commits (old-base..ref) are rebased onto origin/master in a SCRATCH
#     worktree ($REBASE_SCRATCH, default <runtime>/mmapbench/rebase-<ref sha>-<upstream sha>; the
#     trinitycore/ working tree, HEAD and refs/heads/bots are never touched). Success: the result is
#     stored as the NEW branch <ref>-on-<upstream short> (the original ref stays untouched; a re-run
#     reuses that branch while it was made from the same ref sha, so the image stays idempotent), the image
#     is built from it, and the fork push command is printed (never run). A conflict: the rebase is
#     aborted, the scratch worktree removed, the conflicting paths are listed and the script exits 1 -
#     rebase the ref by hand / in a slice.
#   - --check / --print-rev never rebase: they report the base status only:
#     `current`, `needs rebase onto <sha>` or `rebased -> <sha>` (the branch already exists).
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
BASE_STATUS="current"
if [ "$KIND" = extract ]; then
    full="$(git -C "$TC" rev-parse --verify --quiet "$REF^{commit}" 2>/dev/null || true)"
    [ -n "$full" ] || die "extract ref '$REF' is not a commit in $TC (pass --ref, or git fetch there)"
    origfull="$full"
    desc="$REF ${full:0:12}"
    if [ -n "$upstream" ]; then
        oldbase="$(git -C "$TC" merge-base "$full" "$upstream" 2>/dev/null || true)"
        [ -n "$oldbase" ] || die "extract ref '$REF' shares no history with origin/master; refusing to build an unrelated tree"
        if [ "$oldbase" != "$upstream" ]; then
            ubr="${REF#refs/heads/}-on-${upstream:0:10}"
            BASE_STATUS="needs rebase onto ${upstream:0:12}"
            have="$(git -C "$TC" rev-parse --verify --quiet "refs/heads/$ubr^{commit}" 2>/dev/null || true)"
            if [ -n "$have" ] && [ "$(git -C "$TC" config --get "branch.$ubr.rebasedfrom" 2>/dev/null || true)" = "$full" ] \
               && [ "$(git -C "$TC" merge-base "$have" "$upstream" 2>/dev/null || true)" = "$upstream" ]; then
                BASE_STATUS="rebased -> ${have:0:12}"
                full="$have"; desc="$ubr ${have:0:12} (rebased $REF onto ${upstream:0:12})"
            elif [ "$MODE" = build ]; then
                scratch="${REBASE_SCRATCH:-$(dirname "$(realpath "$(tree_path "$ROOT" data)")")/mmapbench}/rebase-${full:0:12}-${upstream:0:10}"
                log "rebasing $REF (${oldbase:0:12}..${full:0:12}) onto origin/master ${upstream:0:12} in $scratch"
                rm -rf "$scratch"; git -C "$TC" worktree prune
                mkdir -p "$(dirname "$scratch")"
                git -C "$TC" worktree add --detach -q "$scratch" "$full" || die "cannot create scratch worktree $scratch"
                if ! git -C "$scratch" rebase --onto "$upstream" "$oldbase" >/dev/null 2>&1; then
                    conflicts="$(git -C "$scratch" diff --name-only --diff-filter=U 2>/dev/null | sed 's/^/    /')"
                    git -C "$scratch" rebase --abort >/dev/null 2>&1 || true
                    git -C "$TC" worktree remove --force "$scratch" >/dev/null 2>&1 || rm -rf "$scratch"
                    git -C "$TC" worktree prune
                    die "rebasing $REF onto origin/master ${upstream:0:12} conflicts in:
${conflicts:-    (unknown paths)}
  refusing to build with stale tool definitions: rebase $REF by hand (or in a slice) onto origin/master, then re-run"
                fi
                have="$(git -C "$scratch" rev-parse HEAD)"
                git -C "$TC" branch -f "$ubr" "$have" >/dev/null
                git -C "$TC" config "branch.$ubr.rebasedfrom" "$full"
                git -C "$TC" worktree remove --force "$scratch" >/dev/null 2>&1 || rm -rf "$scratch"
                git -C "$TC" worktree prune
                BASE_STATUS="rebased -> ${have:0:12}"
                info "rebased onto origin/master: branch $ubr = ${have:0:12} (original $REF untouched)"
                info "to publish: GIT_SSH_COMMAND='ssh -i ~/.ssh/id_ed25519 -o IdentitiesOnly=yes' git -C $TC push git@github.com:accoleon/TrinityCore.git $ubr   (not run)"
                full="$have"; desc="$ubr ${have:0:12} (rebased $REF onto ${upstream:0:12})"
            fi
        fi
    fi
    [ "$MODE" != rev ] || { echo "$REF $origfull base: $BASE_STATUS"; exit 0; }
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

case "$BASE_STATUS" in needs*) current=0; why="extract ref is not on origin/master ($BASE_STATUS)" ;; esac
build_cmd=("$ROOT/build-trinitycore.sh" --no-framework --rev "$full" --tag "$TAG")
if [ "$current" = 1 ]; then echo "skip: extractor image $why (base: $BASE_STATUS)"; exit 0; fi
if [ "$MODE" = check ]; then echo "do: extractor image ($why; base: $BASE_STATUS) -> ${build_cmd[*]#"$ROOT"/}"; exit 0; fi
echo "do: extractor image ($why)"
"${build_cmd[@]}"
echo "ok: extractor image $TAG built from $desc"
