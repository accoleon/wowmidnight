#!/usr/bin/env bash
#
# Workflow for the local TrinityCore C++ changes (the player-bot framework):
# work on a local `bots` branch, publish it as a thin git bundle.
#
#   * trinitycore/ stays the thing that is fast-forwarded: the `bots` branch is
#     rebased onto origin/master, never merged.
#   * framework/bots.bundle is the *shipped* artifact: a thin git bundle of
#     $UPSTREAM..bots - the real branch, not a patch series. The project repo
#     tracks it because trinitycore/ is gitignored and its only remote is
#     upstream, and docker/Dockerfile.trinitycore fetches it at build time. Being
#     a branch, squash/rebase/drop/rename are ordinary git operations: there is
#     no patch numbering to protect and no way for a refactor to leave
#     add-then-remove churn in the history.
#   * the branch is disposable working state; the bundle alone reproduces it.
#   * every safeguard lives in ONE implementation, framework/lib/guards.mjs, which delegates the migration classes to `tools/sql-migration`,
#     shared with the `.omp` integration/promotion tools (which are thin adapters
#     over it). That module needs `bun` (2026-10-01; it was `node`); a missing bun
#     FAILS a check loudly rather than passing it silently.
#
# Usage (this script lives at framework/work.sh; run it from the repo root):
#   ./framework/work.sh start [--force]     create (seed from the bundle) or attach the branch
#   ./framework/work.sh status              branch vs origin/master, local edits, bundle drift
#   ./framework/work.sh hygiene             the slice-branch hygiene line (ready / stale-with-un-landed
#                                 work / held) - what tools/status/status.sh prints, so a session that is
#                                 about to end sees work nobody replayed. Read-only.
#   ./framework/work.sh check [--ref REF]   preflight: is the bundle usable AND based on REF?
#                                 (default origin/master; integrity + ancestry, no worktree.
#                                  --rebase adds the distinct rebase check for a moved upstream)
#   ./framework/work.sh rebase [args...]    fetch + rebase the branch onto origin/master
#                                 (--continue/--abort/--skip pass straight through)
#   ./framework/work.sh publish [--dry-run] [--no-commit]
#                                 re-export bots.bundle from the branch and commit the re-export
#                                 in THIS repo (the file alone; never another staged path).
#                                 --no-commit, or BUNDLE_COMMIT=0, exports without committing.
#   ./framework/work.sh integrate [branch...]   replay slice branches onto `bots` in order,
#                                 then publish (and commit the re-export) - parallel
#                                 implementation, serial integration.
#                                 Default: the READY branches only (never every slice/*); a named
#                                 branch that is in flight or already integrated is refused.
#   ./framework/work.sh promote [--check]   rebuild the local image and re-stand the LIVE
#                                 stack (the only one publishing ports) so the game client
#                                 runs the committed framework. Refuses on the conf-key,
#                                 migration id/name, sql-mount and live-surface hazards.
#                                 Once the re-stand succeeded: commit the re-export too.
#                                 Last step: prune the log directories (tools/log-retention).
#   ./framework/work.sh finish              go back to master (branch kept)
#   ./framework/work.sh log [args...]       git log --oneline of the framework commits
#   ./framework/work.sh help
#
# Typical loop:
#   ./framework/work.sh start
#   ... edit, git -C trinitycore add -A, git -C trinitycore commit ...
#   ./framework/work.sh publish && ./build-trinitycore.sh
#
# Environment:
#   SRC        TrinityCore checkout (default: <repo>/trinitycore)
#   BRANCH     Working branch name (default: bots)
#   UPSTREAM   Upstream ref to rebase onto (default: origin/master)
#   BUNDLE     Published bundle (default: <this dir>/bots.bundle)
#   BUNDLE_COMMIT=0  publish/integrate/promote export without committing the re-export
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC="${SRC:-$ROOT/trinitycore}"
BRANCH="${BRANCH:-bots}"
UPSTREAM="${UPSTREAM:-origin/master}"
BUNDLE="${BUNDLE:-$SCRIPT_DIR/bots.bundle}"
BUNDLE_COMMIT="${BUNDLE_COMMIT:-1}"
GUARDS="$SCRIPT_DIR/lib/guards.mjs"

die() { printf 'error: %s\n' "$*" >&2; exit 1; }
log() { printf '\n=== %s ===\n' "$*"; }
info() { printf '  %s\n' "$*"; }

gitc() { git -C "$SRC" "$@"; }

# The readiness gate (wait_for_marker / container_log_count / readiness_poll_interval) is one
# implementation shared with stack.sh and dev-loop.sh - this file used to carry its own copy, and when
# that copy was extracted into tools/stack/readiness.sh on 2026-09-30 the `source` here was forgotten.
# A promotion therefore died at its last step with `wait_for_marker: command not found` and reported
# `live worldserver not ready after 240 s` **29.98 s** into the run (measured 2026-10-01): the image
# rebuild and the live re-stand had both succeeded, and a false failure was the only output. The gate's
# own contract (`grep -c`, never `grep -q`; `--since` the container's own start) is in that file's
# header, and its selftest is tools/stack/tests/selftest.sh.
READINESS_GATE="$ROOT/tools/stack/readiness.sh"
[ -f "$READINESS_GATE" ] || die "missing $READINESS_GATE (the shared readiness gate)"
# shellcheck source=tools/stack/readiness.sh
source "$READINESS_GATE"

# The runtime for the guards module: bun (2026-10-01 - it was node, which this host only had inside nvm
# and never activated, so every gated command died with "node is required"). Resolved in two steps on
# purpose: PATH first (the normal case), then bun's own default install directory. A NON-INTERACTIVE
# shell - cron, a git hook, `bash -c`, an agent's exec - sources no rc file at all, and the bun installer
# writes its export into ~/.zshrc only, so on a host where bun IS installed PATH alone still reports it
# missing. That is the exact failure this fallback removes.
BUN="$(command -v bun 2>/dev/null || true)"
if [ -z "$BUN" ]; then
    for _cand in "${BUN_INSTALL:-$HOME/.bun}/bin/bun" /usr/local/bin/bun /usr/bin/bun; do
        if [ -x "$_cand" ]; then BUN="$_cand"; break; fi
    done
    unset _cand
fi

# The shared guards module is the single implementation of every safeguard (also used by the `.omp`
# integration/promotion tools). bun is therefore required, and its absence is a hard failure - a check
# that cannot run must never look like a check that passed.
guards() {
    [ -f "$GUARDS" ] || die "the shared guards module is missing at $GUARDS"
    [ -n "$BUN" ] || die "bun is required for the framework guards ($GUARDS); install it with: curl -fsSL https://bun.sh/install | bash"
    "$BUN" "$GUARDS" "$@"
}

# Fail closed: the module announces EVERY run on stderr (`guards: <op> verdict=… blockers=…`). A missing
# line means the gate never ran - the module path could not be loaded, `bun` was shadowed by something
# that exits 0, or the CLI entry check did not fire and main() never executed - and a gate that cannot run
# must never look like one that passed. `guards` above dies for the first two; this covers the silent one.
guards_ran() { # guards_ran <op> <captured output>
    printf '%s\n' "$2" | grep -q "^guards: $1 verdict="
}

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

# The bundle is the shipped artifact, but THIS repo is not the tree it is exported from: the re-export
# used to be committed by hand (29 commits since 2026-09-24, 25 of them titled `framework: re-export
# bots.bundle @ <sha>`), which is a step a publish can forget - leaving the tracked export stale. This
# is the one implementation of that commit: only framework/bots.bundle is ever staged, the commit is
# PATH-SCOPED (`git commit -m MSG -- framework/bots.bundle`) so a concurrently staged edit to any other
# path can never ride along, and a file that already matches HEAD is a printed no-op. The message names
# the revision the bundle itself carries (12 hex chars, as the hand-made ones did), not $BRANCH: the
# file is what is committed, and this runs even where the checkout is not the clone that exported it.
commit_bundle() { # commit_bundle [root-repo-dir]
    local root="${1:-$ROOT}" sha
    case "${BUNDLE_COMMIT:-1}" in
    0|false|no|off) info "not committing the re-export (BUNDLE_COMMIT=$BUNDLE_COMMIT)"; return 0 ;;
    esac
    git -C "$root" rev-parse --git-dir >/dev/null 2>&1 \
        || { info "no git repo at $root; the re-export is not committed"; return 0; }
    git -C "$root" add -- framework/bots.bundle
    if git -C "$root" diff --cached --quiet -- framework/bots.bundle; then
        info "$(basename "$root"): framework/bots.bundle already matches HEAD; nothing to commit"
        return 0
    fi
    sha="$(bundle_head)" || die "the bundle at $BUNDLE carries no refs/heads/ line to name the commit with"
    sha="${sha:0:12}"
    # `--no-verify`: this is an automated, path-scoped re-export of a generated artifact, and the root
    # repo's pre-commit hook runs the guard suite (`./check.sh --fast`). A suite edit in flight (or a
    # host where a suite's hardcoded path is absent) must never wedge `publish`/`integrate`/`promote`
    # - the hook's job is to gate hand-made commits, not this one.
    git -C "$root" commit -q --no-verify -m "framework: re-export bots.bundle @ $sha" -- framework/bots.bundle
    info "$(basename "$root"): committed framework/bots.bundle @ $sha"
}

# Does the published bundle sit on $1 (default $UPSTREAM) and replay onto it? The gate is the shared
# module's `check`: bundle INTEGRITY (`git bundle verify` + `list-heads`) plus ANCESTRY (is the ref
# already contained in the bundle's branch?). This replaces the old `apply-patches.sh --check`, which
# verified that the patch series applied to a ref - with one addition the series did not need: a thin
# bundle carries the base it was exported against, so a `bots` that is *behind* a moved upstream still
# rebases onto it cleanly and a rebase-only check would report OK while the image was silently built from
# the old base (upstream's new commits missing). So the ref must be the branch's base.
#
# The old form of that gate ran a rebase in a THROWAWAY worktree unconditionally. Ancestry already implies
# a rebase onto that ref is a no-op (the ref is an ancestor of the tip), so the worktree was provably
# wasted in exactly the case it ran; the distinct, expensive question - "upstream genuinely moved, will the
# rebase conflict?" - is `guards check --rebase`, run when ancestry fails or asked for explicitly.
preflight_bundle() {
    local ref="${1:-$UPSTREAM}"; shift || true
    local out rc=0
    out="$(guards check --ref "$ref" "$@" 2>&1)" || rc=$?
    printf '%s\n' "$out"
    [ "$rc" = 0 ] || return 1
    guards_ran check "$out" || {
        printf 'error: the guards module produced no verdict for check --ref %s - the gate did not run\n' "$ref" >&2
        return 1
    }
    return 0
}

# The promotion gate, same fail-closed rule. `--quiet` suppresses the report on success, never the
# liveness line, so the recheck immediately before the rebuild can prove it ran.
promote_gate() {
    local out rc=0
    out="$(guards promotion --check "$@" 2>&1)" || rc=$?
    printf '%s\n' "$out"
    [ "$rc" = 0 ] || return 1
    guards_ran promotion "$out" || {
        printf 'error: the promotion gate did not run (no guards liveness line)\n' >&2
        return 1
    }
    return 0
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
    rebase_flag=""
    while [ "$#" -gt 0 ]; do
        case "$1" in
        --ref) ref="${2:?--ref needs a value}"; shift 2 ;;
        # the distinct, expensive check: replay the bundle's branch onto the ref in a throwaway worktree
        --rebase) rebase_flag="--rebase"; shift ;;
        # NOT `*) shift ;;`: a mistyped gate flag (--rebasee, --reff) used to be swallowed, so the
        # cheap integrity+ancestry check ran and reported OK - the exact "a check that cannot run
        # must never look like a check that passed" failure this file's own header warns about.
        -*) die "check: unknown option '$1' (known: --ref <rev>, --rebase)" ;;
        *) shift ;;
        esac
    done
    # The gate is the shared module's, so this script and the agent tools cannot disagree about it: cheap
    # integrity + ancestry (no worktree) by default, the "upstream genuinely moved" rebase check with
    # --rebase. Its verdict is the exit code this command has always had.
    # shellcheck disable=SC2086
    preflight_bundle "$ref" $rebase_flag \
        || die "the bundle does not replay onto $ref - rebase the branch onto it and ./framework/work.sh publish"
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

hygiene)
    # The one-line slice-hygiene answer `tools/status/status.sh` prints, from the SAME guards module the
    # integration report runs - one implementation, so the counts cannot disagree. It is the surfacing
    # half of the 2026-10-08 fix: thirteen un-replayable `slice/*` branches had accumulated (work whose
    # only copy they were) and no status output said so. Read-only; `hold/*` branches are listed but are
    # never targets, and never pruned.
    require_repo
    guards integration --root "$ROOT" 2>/dev/null |
        grep -E '^(slices|attention)[[:space:]]*:|^[[:space:]]+held:' || true
    ;;

rebase)
    require_repo

    case "${1:-}" in
    --continue|--abort|--skip)
        # A stopped rebase leaves HEAD detached, so the on-branch check cannot
        # hold for these: they drive the rebase state itself. `require_repo`
        # still ran, and git refuses a --continue/--abort/--skip with no rebase
        # in progress on its own.
        exec git -C "$SRC" rebase "$@"
        ;;
    esac

    [ "$(current_branch)" = "$BRANCH" ] || die "not on '$BRANCH' (run: ./work.sh start)"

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
    do_commit=1
    for arg in "$@"; do
        case "$arg" in
        --dry-run) dry=1 ;;
        --no-commit) do_commit=0 ;;
        esac
    done
    # A dry run must not write anything at all, so it never reaches the commit either.
    [ "$dry" = 1 ] && do_commit=0

    has_branch || die "no '$BRANCH' branch to publish (run: ./work.sh start)"
    branch_head="$(gitc rev-parse "$BRANCH")"
    require_clean

    count="$(gitc rev-list --count "$UPSTREAM..$BRANCH")"
    [ "$count" -gt 0 ] || die "the branch has no commits ahead of $UPSTREAM; nothing to publish"

    if bundle_in_sync; then
        log "Bundle already up to date ($count commit(s), tip $(gitc rev-parse --short=12 "$branch_head"))"
        # The ref already matches, but the FILE this repo tracks may still be behind HEAD (an earlier
        # export that was never committed, or a byte-different repack of the same commits).
        if [ "$do_commit" = 1 ]; then commit_bundle; fi
        exit 0
    fi

    if [ "$dry" = 1 ]; then
        log "Dry run: would write $(basename "$BUNDLE") for $count commit(s) (tip $(gitc rev-parse --short=12 "$branch_head"))"
        exit 0
    fi

    # Pre-write gate, immediately before the file is replaced (a mutable condition - upstream can move
    # between the plan and this line): the export is "$UPSTREAM..$BRANCH", so UPSTREAM must be contained
    # in the branch, or the published bundle is built on a base upstream has already moved past.
    preflight_bundle "$UPSTREAM" --of branch \
        || die "the branch does not contain $UPSTREAM - run ./framework/work.sh rebase, then publish"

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
    if [ "$do_commit" = 1 ]; then commit_bundle; fi
    info "next: ./build-trinitycore.sh"
    ;;

integrate)
    require_repo
    require_clean

    # The target set and every gate come from the shared module (the same implementation the agent tools
    # run): the READY branches by default - never every slice/*, whose blind replay of an in-flight slice
    # is how this repo's own failures happened - or the named ones, each refused when it is in flight,
    # already integrated or unknown. It also refuses a live-surface stray write and a framework bundle
    # that does not replay onto upstream. The targets go through a file so the exit code survives: a
    # process substitution would hide it and this command would proceed on a refusal.
    names=""
    if [ "$#" -gt 0 ]; then
        names="$(printf '%s,' "$@")"
        names="${names%,}"
    fi
    targets_file="$(mktemp)"
    targets_err="$(mktemp)"
    rc=0
    if [ -n "$names" ]; then
        guards integration --targets --branches "$names" > "$targets_file" 2> "$targets_err" || rc=$?
    else
        guards integration --targets > "$targets_file" 2> "$targets_err" || rc=$?
    fi
    cat "$targets_err" >&2
    # Fail closed before anything is read from the list: without the liveness line the gate never ran, and
    # an empty target file would otherwise be read as "nothing to integrate".
    if ! guards_ran integration "$(cat "$targets_err")"; then
        rm -f "$targets_file" "$targets_err"
        die "the guards module produced no target list (integration --targets did not run)"
    fi
    if [ "$rc" != 0 ]; then
        rm -f "$targets_file" "$targets_err"
        die "refusing to integrate (the reasons are above)"
    fi
    rm -f "$targets_err"
    order=()
    mapfile -t order < "$targets_file"
    rm -f "$targets_file"
    [ "${#order[@]}" -gt 0 ] || {
        log "Nothing to integrate"
        info "no ready slice/* branch: every branch is stale, in flight or already contained in $BRANCH"
        info "(a stale base is the warning above - rebase it onto $BRANCH before integrating)"
        info "name one explicitly to force it (./framework/work.sh integrate slice/<name>)"
        exit 0
    }

    # Only now, with every gate passed, is anything moved: a refusal leaves the checkout exactly as it
    # was (the gates above run before this checkout, not after it).
    gitc checkout -q "$BRANCH" 2>/dev/null || die "cannot check out '$BRANCH'"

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
    # publish commits the re-export already; this covers the paths where it exits early (an
    # already-in-sync bundle) and reports the state plainly when there is nothing to commit.
    commit_bundle
    info "next: ./work.sh promote   (rebuild the image + re-stand the live stack;"
    info "      slice stacks keep running their own binaries and are unaffected)"
    ;;

promote)
    check=0
    [ "${1:-}" = "--check" ] && check=1
    require_repo

    # Every promotion gate lives in the shared module (the same implementation the agent tools run): the
    # framework bundle vs upstream, a dirty trinitycore/ tree, a live-surface stray write, the missing
    # conf-key scan, the migration id/name check (`tools/sql-migration`, ids not newer, duplicate names, edited applied files) and the ./trinitycore/sql mount. It also prints the drift
    # triple (branch tip / image banner / live banner), the live ports, the bots online and the
    # RestartCount of the live containers. It refuses rather than reporting: a promotion is a build plus
    # a live re-stand, and the checks exist because each one is a failure this repo has already paid for.
    log "Promotion guards (the live stack is the only one that publishes ports)"
    promote_gate \
        || die "the promotion checks failed - fix what the report above names, then retry"
    [ "$check" = 1 ] && { info "--check: nothing rebuilt"; exit 0; }

    # Mutable-condition recheck, immediately before the write operations: the tree, the live surface, the
    # applied-migration rows and the live stack can all change between the report above and this line.
    promote_gate --quiet \
        || die "the promotion checks changed since the report above - fix what it names, then retry"

    log "Rebuilding the local image from the current tree"
    "$ROOT/build-trinitycore.sh"

    log "Re-standing the live stack"
    docker compose -f "$ROOT/docker-compose.yml" up -d --force-recreate worldserver bnetserver
    printf '  waiting for the live worldserver'
    # One gate for all three callers (tools/stack/readiness.sh): it owns the `grep -c`-not-`grep -q`
    # rule (`-q` returns at the first match, which SIGPIPEs `docker logs`, and `pipefail` turns that
    # into 141 - a container past one 64 KiB pipe buffer reports "not ready" with its boot line in
    # its own log) and the `--since` scoping (a restarted container keeps its previous run's stdout).
    started=$(date +%s)
    if wait_for_marker wowmidnight-worldserver 'World initialized' 240; then
        echo " ok ($WAIT_MARKER_REASON, $(( $(date +%s) - started ))s)"
    else
        echo
        die "live worldserver not ready after 240 s"
    fi
    info "binary now   : $(docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version 2>/dev/null | head -1)"
    info "ports now    : $(docker port wowmidnight-worldserver 2>/dev/null | tr '\n' ' ')$(docker port wowmidnight-bnetserver 2>/dev/null | tr '\n' ' ')"
    info "live bots    : $(docker exec wowmidnight-db mysql -uroot -ptrinitycore -N -B characters -e 'SELECT COUNT(*) FROM characters WHERE online=1' 2>/dev/null) online"

    # The revision is now live: the export this repo tracks names it too (the promotion gate refuses an
    # export that is not in sync, so this is a commit only when the file differs from HEAD's copy).
    commit_bundle

    # Bound the log directories at the one moment the live stack is already being rebuilt (user
    # decision 2026-10-01): `Appender.DBErrors` rotates every 10 MiB and never prunes, and nothing
    # else here prunes either - measured 2026-10-01: 603 rotations, 6.0 GB, over 12 days, only 5 of
    # them distinct. Content-based (identical rotations collapse, then the newest 20 per base file
    # survive), so a log that really is different is never lost. A failure here must not fail a
    # promotion that already re-stood the live stack.
    log "Pruning the log directories"
    "$ROOT/tools/log-retention/prune-logs.sh" || info "prune-logs failed (not fatal; run it by hand to see why)"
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
