#!/usr/bin/env bash
#
# Hybrid workflow for the local TrinityCore C++ changes (the player-bot
# framework): work on a local `bots` branch, publish to the out-of-tree patch
# series.
#
#   * trinitycore/ stays the thing that is fast-forwarded: the `bots` branch is
#     rebased onto origin/master, never merged.
#   * local_sql_fixes/cpp/patches/ stays the *shipped* artifact: it is what the
#     project repo tracks (trinitycore/ is gitignored and its only remote is
#     upstream) and what docker/Dockerfile.trinitycore applies at build time.
#   * the branch is disposable working state; every published state is
#     reproducible from the series alone.
#
# Usage:
#   ./work.sh start [--force]     create (seed from the series) or attach the branch
#   ./work.sh status              branch vs origin/master, local edits, series drift
#   ./work.sh rebase [args...]    fetch + rebase the branch onto origin/master
#                                 (--continue/--abort/--skip pass straight through)
#   ./work.sh publish [--dry-run] re-export patches/ from the branch (leaves the
#                                 checkout where it is), refresh patch-index.tsv,
#                                 verify against origin/master
#   ./work.sh integrate [branch...]   replay slice branches (default: every
#                                 slice/*) onto `bots` in order, then publish -
#                                 parallel implementation, serial integration
#   ./work.sh promote [--check]   rebuild the local image and re-stand the LIVE
#                                 stack (the only one publishing ports) so the
#                                 game client runs the committed series
#   ./work.sh finish              go back to master (branch kept)
#   ./work.sh log [args...]       git log --oneline of the framework commits
#   ./work.sh help
#
# Typical loop:
#   ./work.sh start
#   ... edit, git -C trinitycore add -A, git -C trinitycore commit ...
#   ./work.sh publish && ./build-trinitycore.sh
#
# Quick iteration without committing is also supported: `apply-patches.sh
# --apply`, edit, and just run ./build-trinitycore.sh - it detects the working
# tree already carries the changes and builds it as-is.
#
# Environment:
#   SRC        TrinityCore checkout (default: <repo>/trinitycore)
#   BRANCH     Working branch name (default: bots)
#   UPSTREAM   Upstream ref to rebase onto (default: origin/master)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
SRC="${SRC:-$ROOT/trinitycore}"
BRANCH="${BRANCH:-bots}"
UPSTREAM="${UPSTREAM:-origin/master}"
PATCH_DIR="${PATCH_DIR:-$SCRIPT_DIR/patches}"
PATCH_HELPER="$SCRIPT_DIR/apply-patches.sh"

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

# The patch index is generated from patches/*.patch, so it goes stale the moment
# publish moves the series: refresh it here or every "which patch touched X?"
# answer points at the previous export (patch-index.tsv is committed, so a stale
# file is worse than none). Skipped under --dry-run, which must not write.
refresh_patch_index() {
    if [ "${1:-0}" = 1 ]; then
        info "dry run: patch-index.tsv left as-is"
        return 0
    fi
    PATCH_DIR="$PATCH_DIR" "$SCRIPT_DIR/patch-index.sh" gen
}

require_clean() {
    is_dirty || return 0
    gitc status --short >&2
    die "trinitycore/ has local changes; commit them on $BRANCH, or drop them with: git -C $SRC checkout -- . && git -C $SRC clean -fd src/server/game/Bots sql/updates"
}

seed_branch() {
    local failed=0
    for patch in "$PATCH_DIR"/*.patch; do
        [ -f "$patch" ] || continue
        if ! gitc am --keep-cr --quiet "$patch"; then
            failed=1
            break
        fi
    done

    if [ "$failed" = 1 ]; then
        gitc am --abort >/dev/null 2>&1 || true
        gitc checkout master >/dev/null 2>&1 || true
        gitc branch -D "$BRANCH" >/dev/null 2>&1 || true
        die "could not replay $PATCH_DIR/*.patch onto $BRANCH; the series is left untouched and the branch was removed"
    fi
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
        # Seed from the upstream ref, not local master: the branch should be
        # based on what update-trinitycore.sh will fast-forward to.
        log "Creating '$BRANCH' from $UPSTREAM, seeded from $PATCH_DIR"
        gitc checkout -b "$BRANCH" "$UPSTREAM"
        seed_branch
    fi

    info "framework commits: $(gitc rev-list --count "$UPSTREAM..$BRANCH" 2>/dev/null || echo '?')"
    info "work here, then: ./work.sh publish"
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
        info "branch '$BRANCH' : $ahead commit(s) ahead, $behind behind $UPSTREAM"
        if [ "$behind" != 0 ]; then
            info "  -> ./work.sh rebase   (upstream moved)"
        fi
        info "published patches: $(ls -1 "$PATCH_DIR"/*.patch 2>/dev/null | wc -l)"
        if [ "$ahead" = "$(ls -1 "$PATCH_DIR"/*.patch 2>/dev/null | wc -l)" ]; then
            info "series matches the branch commit count (publish to be sure)"
        else
            info "series and branch differ ($ahead vs $(ls -1 "$PATCH_DIR"/*.patch 2>/dev/null | wc -l)) -> ./work.sh publish"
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
  (the published series in $PATCH_DIR is untouched either way)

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
    on_branch=0
    if [ "$(current_branch)" = "$BRANCH" ]; then on_branch=1; fi
    if [ "$on_branch" = 0 ]; then
        # Publishing from another branch is fine as long as nothing is staged in
        # the working tree; format-patch reads commits, not the checkout.
        require_clean
    else
        require_clean
    fi

    tmp="$(mktemp -d)"
    trap 'rm -rf "$tmp"' EXIT

    log "Exporting $UPSTREAM..$BRANCH"
    # --start-number 1 keeps the NNNN-<slug>.patch numbering stable: the branch
    # was seeded from the series in application order, so commit order == patch
    # order and every existing "patch 00NN" reference in the docs stays valid.
    # --no-numbered keeps the subject line as "[PATCH] <subject>" (the upstream
    # style of this series) instead of "[PATCH n/m] <subject>".
    if ! gitc format-patch --no-signature --no-numbered --start-number 1 -o "$tmp" "$UPSTREAM..$BRANCH" >"$tmp/.list"; then
        die "git format-patch failed"
    fi
    count="$(ls -1 "$tmp"/*.patch 2>/dev/null | wc -l)"
    [ "$count" -gt 0 ] || die "the branch has no commits ahead of $UPSTREAM; nothing to publish"

    # Keep the file names that are already published: they are hand-tuned
    # ("0018-Bots-retry-incomplete-turn-in-after-10s.patch") where format-patch
    # can only slugify the commit subject. The number is the identity, so map
    # each generated patch onto the published file with the same number.
    #
    # The first line of a format-patch file ("From <sha> Mon Sep 17 ...") names
    # the commit that produced it, and re-seeding the branch (`work.sh start`)
    # re-creates those commits, so the sha changes even though nothing else
    # does. That line is informational - `git apply` ignores it and `git am`
    # takes authorship from the From:/Date: headers below it - so a published
    # patch whose only difference is that line is kept byte-for-byte. Real code
    # changes still replace it.
    staged="$tmp/staged"
    mkdir -p "$staged"
    for patch in "$tmp"/*.patch; do
        prefix="$(basename "$patch" | cut -c1-4)"
        published="$(ls -1 "$PATCH_DIR/$prefix-"*.patch 2>/dev/null | head -1 || true)"
        name="$(basename "${published:-$patch}")"
        if [ -n "$published" ] && cmp -s <(tail -n +2 "$patch") <(tail -n +2 "$published"); then
            cp "$published" "$staged/$name"
        else
            cp "$patch" "$staged/$name"
        fi
    done

    # Compare patch against patch only: the directory also holds placeholders
    # (.gitkeep) that are none of this script's business.
    current="$tmp/current"
    mkdir -p "$current"
    for patch in "$PATCH_DIR"/*.patch; do
        if [ -f "$patch" ]; then cp "$patch" "$current/"; fi
    done

    if diff -rq "$staged" "$current" >/dev/null 2>&1; then
        log "Series already up to date ($count patch(es))"
        # Nothing moved, but a fresh clone/checkout can be missing a generated
        # index, so this is where a stale or absent patch-index.tsv self-heals.
        refresh_patch_index "$dry"
        exit 0
    fi

    log "Differences"
    diff -rq "$staged" "$current" 2>&1 | sed 's/^/  /' || true

    if [ "$dry" = 1 ]; then
        log "Dry run: $PATCH_DIR left untouched"
        exit 0
    fi

    log "Replacing $PATCH_DIR ($count patch(es))"
    rm -f "$PATCH_DIR"/*.patch
    cp "$staged"/*.patch "$PATCH_DIR"/

    log "Verifying the published series applies to $UPSTREAM"
    # Against the *upstream* ref, not local master: the branch is rebased onto
    # origin/master, and that is the base update-trinitycore.sh will fast-forward
    # to, so this is the base the series must apply to.
    "$PATCH_HELPER" --check --ref "$UPSTREAM"

    info "published $(ls -1 "$PATCH_DIR"/*.patch | wc -l) patch(es) from $branch_head"
    # After the export, so the index describes exactly what was just published.
    refresh_patch_index "$dry"
    if [ "$on_branch" = 1 ]; then
        info "checkout left on '$BRANCH'; './work.sh finish' returns to master (the build"
        info "handles either, see build-trinitycore.sh --print-plan)"
    fi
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

    log "Publishing the series"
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
    if "$PATCH_HELPER" --check --ref "$UPSTREAM" >/dev/null 2>&1; then
        info "patch series : $(ls -1 "$PATCH_DIR"/*.patch 2>/dev/null | wc -l) patch(es), applies cleanly to $UPSTREAM"
    else
        info "patch series : DRIFT - apply-patches.sh --check failed (fix before promoting)"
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
