#!/usr/bin/env bash
#
# Workflow for the local TrinityCore C++ changes (the player-bot framework):
# work on a local `bots` branch, publish it as a thin git bundle.
#
#   * trinitycore/ stays the thing that is fast-forwarded: the `bots` branch is
#     rebased onto origin/master, never merged.
#   * local_sql_fixes/cpp/bots.bundle is the *shipped* artifact: a thin git
#     bundle of $UPSTREAM..bots - the real branch, not a patch series. The
#     project repo tracks it because trinitycore/ is gitignored and its only
#     remote is upstream, and docker/Dockerfile.trinitycore fetches it at build
#     time. Being a branch, squash/rebase/drop/rename are ordinary git
#     operations: there is no patch numbering to protect and no way for a
#     refactor to leave add-then-remove churn in the history.
#   * the branch is disposable working state; the bundle alone reproduces it.
#
# Usage:
#   ./work.sh start [--force]     create (seed from the bundle) or attach the branch
#   ./work.sh status              branch vs origin/master, local edits, bundle drift
#   ./work.sh check [--ref REF]   preflight: does the bundle's branch replay onto REF?
#                                 (default origin/master; run in a throwaway worktree)
#   ./work.sh rebase [args...]    fetch + rebase the branch onto origin/master
#                                 (--continue/--abort/--skip pass straight through)
#   ./work.sh publish [--dry-run] re-export bots.bundle from the branch
#   ./work.sh integrate [branch...]   replay slice branches (default: every
#                                 slice/*) onto `bots` in order, then publish -
#                                 parallel implementation, serial integration
#   ./work.sh promote [--check]   rebuild the local image and re-stand the LIVE
#                                 stack (the only one publishing ports) so the
#                                 game client runs the committed framework
#   ./work.sh finish              go back to master (branch kept)
#   ./work.sh log [args...]       git log --oneline of the framework commits
#   ./work.sh help
#
# Typical loop:
#   ./work.sh start
#   ... edit, git -C trinitycore add -A, git -C trinitycore commit ...
#   ./work.sh publish && ./build-trinitycore.sh
#
# Environment:
#   SRC        TrinityCore checkout (default: <repo>/trinitycore)
#   BRANCH     Working branch name (default: bots)
#   UPSTREAM   Upstream ref to rebase onto (default: origin/master)
#   BUNDLE     Published bundle (default: <this dir>/bots.bundle)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
SRC="${SRC:-$ROOT/trinitycore}"
BRANCH="${BRANCH:-bots}"
UPSTREAM="${UPSTREAM:-origin/master}"
BUNDLE="${BUNDLE:-$SCRIPT_DIR/bots.bundle}"

die() { printf 'error: %s\n' "$*" >&2; exit 1; }
log() { printf '\n=== %s ===\n' "$*"; }
info() { printf '  %s\n' "$*"; }

gitc() { git -C "$SRC" "$@"; }

require_repo() {
    [ -d "$SRC/.git" ] || die "no git clone at $SRC"
}

current_branch() { gitc symbolic-ref -q --short HEAD || true; }
is_dirty() { [ -n "$(gitc status --porcelain)" ]; }
has_branch() { gitc show-ref --verify --quiet "refs/heads/$BRANCH"; }

# The published artifact is a thin bundle of $UPSTREAM..$BRANCH. Its identity is
# the ref it carries, so "is the bundle current?" is one sha comparison - two
# `git bundle create` runs over the same commits are NOT byte-identical (object
# packing order differs), which is why this compares heads, not bytes.
bundle_head() {
    [ -f "$BUNDLE" ] || return 1
    gitc bundle list-heads "$BUNDLE" 2>/dev/null | awk '/refs\/heads\// { print $1; exit }'
}

bundle_in_sync() {
    local head; head="$(bundle_head || true)"
    [ -n "$head" ] && [ "$head" = "$(gitc rev-parse "$BRANCH" 2>/dev/null || true)" ]
}

# Does the published bundle sit on $1 (default $UPSTREAM) and replay onto it? This replaces the old
# `apply-patches.sh --check`, which verified that the patch series applied to a ref - with one addition
# the series did not need: a thin bundle carries the base it was exported against, so a `bots` that is
# *behind* a moved upstream still rebases onto it cleanly and a rebase-only check would report OK while
# the image was silently built from the old base (upstream's new commits missing). So the ref must be the
# branch's base, and the rebase (which catches a conflicting *content* move) runs on top of that gate.
#
# The rebase runs in a THROWAWAY worktree, detached: no branch is moved, no ref is written, and the
# checkout is left exactly as it was.
preflight_bundle() {
    local ref="${1:-$UPSTREAM}" sha wt rc=0 refsha behind
    [ -f "$BUNDLE" ] || { info "no bundle at $BUNDLE"; return 1; }
    if ! gitc bundle verify "$BUNDLE" >/dev/null 2>&1; then
        # The usual cause: the bundle is thin, and its prerequisite (the
        # $UPSTREAM commit it was exported against) is not in this clone.
        info "bundle unusable: $(gitc bundle verify "$BUNDLE" 2>&1 | tail -1)"
        return 1
    fi
    gitc fetch -q "$BUNDLE" "$BRANCH" >/dev/null 2>&1 || true
    sha="$(bundle_head)"
    gitc cat-file -e "$sha^{commit}" 2>/dev/null || { info "bundle tip $sha is not in $SRC"; return 1; }
    # Resolve the ref to a sha *here*, in $SRC. Inside the worktree `HEAD` is the worktree's own
    # detached HEAD - the bundle tip - so the `--ref HEAD` caller (build-trinitycore.sh) would rebase
    # the tip onto itself and the check would pass unconditionally.
    refsha="$(gitc rev-parse "$ref^{commit}" 2>/dev/null)" || { info "unknown ref '$ref'"; return 1; }
    behind="$(gitc rev-list --count "$sha..$refsha" 2>/dev/null || echo 0)"
    if [ "$behind" != 0 ]; then
        info "the bundle's branch is $behind commit(s) behind $ref - run: ./work.sh rebase && ./work.sh publish"
        return 1
    fi
    wt="$(mktemp -d)"; rmdir "$wt"
    if ! gitc worktree add -q --detach "$wt" "$sha" >/dev/null 2>&1; then
        info "could not create a throwaway worktree for the preflight"
        return 1
    fi
    if ! git -C "$wt" rebase "$refsha" >/dev/null 2>&1; then
        rc=1
        git -C "$wt" rebase --abort >/dev/null 2>&1 || true
    fi
    gitc worktree remove --force "$wt" >/dev/null 2>&1 || rm -rf "$wt"
    gitc worktree prune >/dev/null 2>&1 || true
    return $rc
}

require_clean() {
    is_dirty || return 0
    gitc status --short >&2
    die "trinitycore/ has local changes; commit them on $BRANCH, or drop them with: git -C $SRC checkout -- . && git -C $SRC clean -fd src/server/game/Bots sql/updates"
}

seed_branch() {
    [ -f "$BUNDLE" ] || die "no bundle at $BUNDLE"
    if ! gitc bundle verify "$BUNDLE" >/dev/null 2>&1; then
        gitc bundle verify "$BUNDLE" >&2 || true
        die "bundle $BUNDLE is unusable (a thin bundle needs its $UPSTREAM prerequisite commit in this clone)"
    fi
    gitc fetch -q "$BUNDLE" "$BRANCH" || die "could not fetch refs/heads/$BRANCH out of $BUNDLE"
    gitc checkout -q -b "$BRANCH" FETCH_HEAD || die "could not create '$BRANCH'"
}

cmd="${1:-help}"
if [ $# -gt 0 ]; then shift; fi

case "$cmd" in
help|-h|--help)
    # Print the header comment block only (shebang, then every leading '#' line).
    awk 'NR > 1 { if (substr($0, 1, 1) != "#") exit; sub(/^# ?/, ""); print }' "${BASH_SOURCE[0]}"
    ;;

start)
    require_repo
    force=0
    for arg in "$@"; do
        if [ "$arg" = "--force" ]; then force=1; fi
    done

    if [ "$(current_branch)" = "$BRANCH" ]; then
        log "Already on '$BRANCH'"
        info "framework commits: $(gitc rev-list --count "$UPSTREAM..$BRANCH" 2>/dev/null || echo '?')"
        exit 0
    fi

    if has_branch; then
        [ "$force" = 1 ] || require_clean
        gitc checkout "$BRANCH"
        log "Attached to existing '$BRANCH'"
    else
        [ "$force" = 1 ] || require_clean
        log "Creating '$BRANCH' from $(basename "$BUNDLE")"
        seed_branch
    fi

    info "framework commits: $(gitc rev-list --count "$UPSTREAM..$BRANCH" 2>/dev/null || echo '?')"
    info "work here, then: ./work.sh publish"
    ;;

check)
    require_repo
    ref="$UPSTREAM"
    while [ "$#" -gt 0 ]; do
        case "$1" in
        --ref) ref="${2:?--ref needs a value}"; shift 2 ;;
        *) shift ;;
        esac
    done
    if preflight_bundle "$ref"; then
        printf 'OK: the bundle replays onto %s (%s, %s commit(s))\n' \
            "$ref" "$(gitc rev-parse --short=12 "$(bundle_head)")" \
            "$(gitc rev-list --count "$(bundle_head)" --not "$ref" 2>/dev/null || echo '?')"
        exit 0
    fi
    die "the bundle does not replay onto $ref - rebase the branch onto it and ./work.sh publish"
    ;;

status)
    require_repo
    log "trinitycore/ status"
    info "HEAD        : $(gitc rev-parse --short=12 HEAD) ($(current_branch || echo 'detached'))"
    info "upstream    : $UPSTREAM $(gitc rev-parse --short=12 "$UPSTREAM" 2>/dev/null || echo '<not fetched>')"
    if is_dirty; then
        info "working tree: DIRTY"
        gitc status --short | sed 's/^/    /'
    else
        info "working tree: clean"
    fi

    # master must stay the pristine upstream ref: framework work belongs on
    # $BRANCH. A local master that moved (e.g. a `git reset`/`commit` while the
    # checkout happened to be on it) is the one state that makes every later
    # build confusing, so call it out loudly.
    master_rev="$(gitc rev-parse --verify -q master || true)"
    origin_rev="$(gitc rev-parse --verify -q "origin/${UPSTREAM#origin/}" || true)"
    if [ -n "$master_rev" ] && [ -n "$origin_rev" ] && [ "$master_rev" != "$origin_rev" ]; then
        m_behind="$(gitc rev-list --count "master..$UPSTREAM" 2>/dev/null || echo '?')"
        m_ahead="$(gitc rev-list --count "$UPSTREAM..master" 2>/dev/null || echo '?')"
        echo
        info "WARNING: local master is not ${UPSTREAM}"
        info "  local master: $(gitc rev-parse --short=12 master)  ($m_ahead ahead, $m_behind behind)"
        if [ "$m_ahead" = 0 ]; then
            info "  upstream moved: ./update-trinitycore.sh will fast-forward it"
        else
            info "  master carries local commits, which it must not; restore it with:"
            info "    git -C $SRC branch -f master $UPSTREAM   (while on another branch)"
        fi
    fi

    if has_branch; then
        ahead="$(gitc rev-list --count "$UPSTREAM..$BRANCH" 2>/dev/null || echo 0)"
        behind="$(gitc rev-list --count "$BRANCH..$UPSTREAM" 2>/dev/null || echo 0)"
        info "framework       : $ahead commit(s) ahead of $UPSTREAM, $behind behind"
        if [ "$behind" != 0 ]; then
            info "  -> ./work.sh rebase   (upstream moved)"
        fi
        if [ -f "$BUNDLE" ]; then
            if bundle_in_sync; then
                info "bundle          : $(basename "$BUNDLE") up to date @ $(gitc rev-parse --short=12 "$(bundle_head)")"
            else
                info "bundle          : DRIFT ($(basename "$BUNDLE") @ $(gitc rev-parse --short=12 "$(bundle_head)") vs branch @ $(gitc rev-parse --short=12 "$BRANCH"))"
                info "  -> ./work.sh publish"
            fi
        else
            info "bundle          : missing -> ./work.sh publish"
        fi
    else
        info "branch '$BRANCH' : does not exist -> ./work.sh start"
    fi
    ;;

rebase)
    require_repo
    [ "$(current_branch)" = "$BRANCH" ] || die "not on '$BRANCH' (run: ./work.sh start)"

    case "${1:-}" in
    --continue|--abort|--skip)
        exec git -C "$SRC" rebase "$@"
        ;;
    esac

    log "Fetching origin"
    gitc fetch --prune origin master

    log "Rebasing '$BRANCH' onto $UPSTREAM"
    if ! gitc rebase "$UPSTREAM"; then
        cat >&2 <<EOF

error: the rebase stopped with conflicts.

Resolve each file, then:
  git -C $SRC add <files>
  ./work.sh rebase --continue

or throw the rebase away and stay on the last good state:
  ./work.sh rebase --abort
  (the published bundle in $(dirname "$BUNDLE") is untouched either way)

EOF
        exit 1
    fi

    log "Rebase clean"
    info "commits: $(gitc rev-list --count "$UPSTREAM..$BRANCH")"
    info "next: ./work.sh publish   (then ./build-trinitycore.sh)"
    ;;

publish)
    require_repo
    dry=0
    for arg in "$@"; do
        if [ "$arg" = "--dry-run" ]; then dry=1; fi
    done

    has_branch || die "no '$BRANCH' branch to publish (run: ./work.sh start)"
    branch_head="$(gitc rev-parse "$BRANCH")"
    require_clean

    count="$(gitc rev-list --count "$UPSTREAM..$BRANCH")"
    [ "$count" -gt 0 ] || die "the branch has no commits ahead of $UPSTREAM; nothing to publish"

    if bundle_in_sync; then
        log "Bundle already up to date ($count commit(s), tip $(gitc rev-parse --short=12 "$branch_head"))"
        exit 0
    fi

    if [ "$dry" = 1 ]; then
        log "Dry run: would write $(basename "$BUNDLE") for $count commit(s) (tip $(gitc rev-parse --short=12 "$branch_head"))"
        exit 0
    fi

    log "Exporting $UPSTREAM..$BRANCH ($count commit(s)) to $(basename "$BUNDLE")"
    tmpdir="$(mktemp -d)"
    trap 'rm -rf "$tmpdir"' EXIT
    gitc bundle create "$tmpdir/bots.bundle" "$UPSTREAM..$BRANCH" >/dev/null \
        || die "git bundle create failed"
    # A bundle that does not verify is one whose prerequisite $UPSTREAM commit
    # this clone lacks, i.e. a bundle no other host could fetch either.
    gitc bundle verify "$tmpdir/bots.bundle" >/dev/null 2>&1 \
        || { gitc bundle verify "$tmpdir/bots.bundle" >&2 || true; die "the new bundle failed its own verify"; }
    mv "$tmpdir/bots.bundle" "$BUNDLE"

    log "Verifying the published bundle replays onto $UPSTREAM"
    preflight_bundle "$UPSTREAM" || die "the new bundle does not replay onto $UPSTREAM"

    info "published $(basename "$BUNDLE"): $(du -h "$BUNDLE" | cut -f1), tip $(gitc rev-parse --short=12 "$branch_head")"
    info "base        : $UPSTREAM $(gitc rev-parse --short=12 "$UPSTREAM")"
    info "next: ./build-trinitycore.sh"
    ;;

integrate)
    require_repo
    require_clean
    gitc checkout -q "$BRANCH" 2>/dev/null || die "cannot check out '$BRANCH'"

    order=()
    if [ "$#" -gt 0 ]; then
        order=("$@")
    else
        mapfile -t order < <(gitc for-each-ref --sort=creatordate --format='%(refname:short)' 'refs/heads/slice/*')
    fi
    [ "${#order[@]}" -gt 0 ] || die "no slice/* branches to integrate (or pass branch names)"

    before="$(gitc rev-parse --short HEAD)"
    for br in "${order[@]}"; do
        gitc rev-parse --verify -q "refs/heads/$br" >/dev/null || die "no branch '$br'"
        commits=()
        mapfile -t commits < <(gitc rev-list --reverse "$BRANCH..$br")
        if [ "${#commits[@]}" -eq 0 ]; then
            info "$br: nothing to integrate (already contained in $BRANCH)"
            continue
        fi
        info "$br: replaying ${#commits[@]} commit(s) onto $BRANCH"
        if ! gitc cherry-pick "${commits[@]}" >/dev/null; then
            printf '\nconflict while integrating %s - resolve it in %s, then:\n' "$br" "$SRC" >&2
            printf '  git -C %s cherry-pick --continue && %s integrate\n' "$SRC" "$0" >&2
            exit 1
        fi
    done
    info "$BRANCH: $before -> $(gitc rev-parse --short HEAD)"

    log "Publishing the bundle"
    "$0" publish
    info "next: ./work.sh promote   (rebuild the image + re-stand the live stack;"
    info "      slice stacks keep running their own binaries and are unaffected)"
    ;;

promote)
    check=0
    [ "${1:-}" = "--check" ] && check=1
    require_repo

    log "Promotion state (the live stack is the only one that publishes ports)"
    info "branch       : $(current_branch || echo detached) @ $(gitc rev-parse --short HEAD)"
    if [ -f "$BUNDLE" ] && bundle_in_sync; then
        info "bundle       : $(basename "$BUNDLE"), $(gitc rev-list --count "$UPSTREAM..$BRANCH") commit(s), tip $(gitc rev-parse --short=12 "$(bundle_head)")"
    else
        info "bundle       : DRIFT - the bundle does not match $BRANCH (run ./work.sh publish)"
    fi
    if preflight_bundle "$UPSTREAM"; then
        info "preflight    : the bundle replays onto $UPSTREAM"
    else
        info "preflight    : FAILED - the bundle does not replay onto $UPSTREAM (rebase, publish)"
    fi
    img_bin=""; live_bin=""; ports=""; pool=""
    img_bin="$(docker run --rm --entrypoint worldserver trinitycore/trinitycore:local --version 2>/dev/null | head -1 || echo 'image not built')"
    live_bin="$(docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version 2>/dev/null | head -1 || echo 'live stack not running')"
    info "image binary : $img_bin"
    info "live binary  : $live_bin"
    [ "$img_bin" = "$live_bin" ] || info "drift        : the live stack is NOT running the image's binary (a dev-loop artifact) - promote replaces it"
    ports="$(docker port wowmidnight-worldserver 2>/dev/null | tr '\n' ' ')$(docker port wowmidnight-bnetserver 2>/dev/null | tr '\n' ' ')"
    info "live ports   : ${ports:-none published}"
    pool="$(docker exec wowmidnight-db mysql -uroot -ptrinitycore -N -B characters -e 'SELECT COUNT(*) FROM characters WHERE online=1' 2>/dev/null || echo '?')"
    info "live bots    : $pool online"
    [ "$check" = 1 ] && { info "--check: nothing rebuilt"; exit 0; }

    log "Rebuilding the local image from the current tree"
    "$ROOT/build-trinitycore.sh"

    log "Re-standing the live stack"
    docker compose -f "$ROOT/docker-compose.yml" up -d --force-recreate worldserver bnetserver
    printf '  waiting for the live worldserver'
    started=$(date +%s)
    # `grep -c`, never `grep -q`, and scope the read with `--since` the container's own start (the
    # same idiom as stack.sh's init_boot_lines/wait_world_ready): `-q` returns at the first match,
    # which SIGPIPEs `docker logs`, and the `pipefail` above turns that pipeline into 141 - so a
    # container that has printed more than one pipe buffer (64 KiB) reports "not ready" with the
    # boot line sitting in its log. A count reads the whole stream, so nothing dies early, and
    # `--since` keeps a previous run's line from satisfying this boot (a restarted container keeps
    # its stdout).
    since=$(docker inspect -f '{{.State.StartedAt}}' wowmidnight-worldserver 2>/dev/null || true)
    since=$(date -u -d "$since" +%s 2>/dev/null || true); since=${since:-0}
    since=$(( since > 2 ? since - 2 : 0 ))   # tolerate daemon/container clock skew
    until [ "$(docker logs --since "$since" wowmidnight-worldserver 2>&1 | grep -c 'World initialized' || true)" -gt 0 ]; do
        [ $(( $(date +%s) - started )) -gt 240 ] && { echo; die "live worldserver not ready after 240 s"; }
        printf '.'; sleep 2
    done
    echo " ok"
    info "binary now   : $(docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version 2>/dev/null | head -1)"
    info "ports now    : $(docker port wowmidnight-worldserver 2>/dev/null | tr '\n' ' ')$(docker port wowmidnight-bnetserver 2>/dev/null | tr '\n' ' ')"
    info "live bots    : $(docker exec wowmidnight-db mysql -uroot -ptrinitycore -N -B characters -e 'SELECT COUNT(*) FROM characters WHERE online=1' 2>/dev/null) online"
    ;;

finish)
    require_repo
    if [ "$(current_branch)" = "$BRANCH" ]; then
        require_clean
        gitc checkout master
        log "Back on master (branch '$BRANCH' kept)"
    else
        log "Already on $(current_branch || echo 'detached HEAD')"
    fi
    ;;

log)
    require_repo
    gitc log --oneline "$@" "$UPSTREAM..$BRANCH"
    ;;

*)
    die "unknown command '$cmd' (try: ./work.sh help)"
    ;;
esac
