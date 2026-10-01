#!/usr/bin/env bash
#
# selftest.sh - the source-identity and persistent-build behaviour that
# docs/build-tooling.md promises, exercised in disposable git repositories (git
# only: no docker, no cmake, no network).
#
# Host resolver (tools/build/release-source.sh)
#   1. framework, bundle in sync        -> the committed bots tip, BUNDLE_SYNC=in-sync
#   2. framework, bundle lagging behind -> STILL the committed bots tip (publishing is
#      distribution, not a precondition: the rejected "publish first" rule must not
#      come back), BUNDLE_SYNC=behind
#   3. no bundle at all                 -> fine, BUNDLE_SYNC=absent
#  4.  a bundle that cannot be verified -> reported, never fatal
#  5.  dirty clone                      -> reported (DIRTY=yes); the scripts refuse
#  5b. no clone                         -> exit 5
#  5c. linked worktree                  -> exit 6 (slice work builds with ./dev-loop.sh)
#  5d. framework without refs/heads/bots-> exit 2 (./framework/work.sh start)
#  6.  vanilla while HEAD is on bots    -> the upstream revision
#  7.  vanilla without upstream refs    -> exit 4
#  8.  resolution is read-only and two simultaneous runs agree
#
# Builder selection + staging (tools/build/select-source.sh, stage-source.sh)
#  9a. dirty copied tree                -> exit 3 (same policy as the host)
#  9b. clean copied tree                -> the committed bots revision is staged on
#      branch bots; an unrelated untracked file in the copy is not staged
#  9c. no refs/heads/bots in the copy    -> exit 2
# 10.  explicit BOTS_REV: on the branch -> that commit is staged; not on the branch
#      -> exit 6
# 11.  vanilla: UPSTREAM_REV is staged as master, whatever the copy was on
# 12.  vanilla without any upstream     -> exit 4
# 14.  staging refreshes only what differs: an unchanged file keeps its timestamp,
#      a changed/added/removed file is materialized, and restaging changes nothing
#
# Persistent build guard (tools/build/release-build.sh --plan-only)
# 15.  first build                       -> reconfigure (first-build)
# 16.  nothing relevant changed          -> incremental, no configure
# 17.  source-file membership changed    -> reconfigure (source-changed)
# 18.  revision changed                  -> reconfigure (source-changed)
# 19.  toolchain changed                 -> reconfigure + wipe the objects
# 20.  configure argv changed            -> reconfigure + wipe the objects
#
# Usage: tools/build/tests/selftest.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESOLVER="$HERE/../release-source.sh"
SELECT="$HERE/../select-source.sh"
STAGE="$HERE/../stage-source.sh"
BUILD="$HERE/../release-build.sh"
CMAKE_COMMON="$HERE/../cmake-common.sh"
for f in "$RESOLVER" "$SELECT" "$STAGE" "$BUILD" "$CMAKE_COMMON"; do
    [ -f "$f" ] || { echo "missing $f" >&2; exit 2; }
done

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

FAILED=0
check() { # name expected actual
    if [ "$2" = "$3" ]; then
        printf 'PASS  %s\n' "$1"
    else
        printf 'FAIL  %s\n      expected: %s\n      actual  : %s\n' "$1" "$2" "$3" >&2
        FAILED=1
    fi
}
field() { printf '%s\n' "$1" | sed -n "s/^$2=//p"; }
gitc() { git -c user.email=t@t -c user.name=t "$@"; }

resolve() { # mode repo bundle -> $OUT $RC $ERR
    set +e
    OUT="$("$RESOLVER" --mode "$1" --repo "$2" --bundle "$3" 2>"$TMP/stderr")"
    RC=$?
    set -e
    ERR="$(cat "$TMP/stderr")"
}

# =============================================================================
# Fixture: an upstream repository, a clone with a committed bots branch, and the
# bundle that publishing would export from it.
# =============================================================================
git init -q -b master "$TMP/upstream"
mkdir -p "$TMP/upstream/src" "$TMP/upstream/cmake"
printf 'upstream\n' > "$TMP/upstream/base.txt"
printf 'int a();\n' > "$TMP/upstream/src/a.cpp"
printf 'set(X 1)\n' > "$TMP/upstream/cmake/x.cmake"
printf 'project(x)\n' > "$TMP/upstream/CMakeLists.txt"
git -C "$TMP/upstream" add -A
gitc -C "$TMP/upstream" commit -q -m base
MASTER_REV="$(git -C "$TMP/upstream" rev-parse master)"

git clone -q "$TMP/upstream" "$TMP/repo"
REPO="$TMP/repo"
git -C "$REPO" checkout -q -b bots
printf 'int framework();\n' > "$REPO/src/fw.cpp"
git -C "$REPO" add -A
gitc -C "$REPO" commit -q -m "framework commit"
BOTS_TIP="$(git -C "$REPO" rev-parse bots)"
BUNDLE="$TMP/bots.bundle"
git -C "$REPO" bundle create -q "$BUNDLE" origin/master..bots

# --- 1. framework, bundle in sync --------------------------------------------
resolve framework "$REPO" "$BUNDLE"
check "1 exit 0" 0 "$RC"
check "1 source rev is the committed bots tip" "$BOTS_TIP" "$(field "$OUT" SOURCE_REV)"
check "1 bots tip" "$BOTS_TIP" "$(field "$OUT" BOTS_TIP)"
check "1 bundle in sync" in-sync "$(field "$OUT" BUNDLE_SYNC)"
check "1 mode" framework "$(field "$OUT" SOURCE_MODE)"

# --- 2. the rejected rule must be gone: a lagging bundle is not a gate --------
printf 'int more();\n' > "$REPO/src/more.cpp"
git -C "$REPO" add -A
gitc -C "$REPO" commit -q -m "after publish"
BOTS_TIP2="$(git -C "$REPO" rev-parse bots)"
resolve framework "$REPO" "$BUNDLE"
check "2 exit 0 (a lagging bundle does not block a build)" 0 "$RC"
check "2 source rev is the branch tip, not the bundle" "$BOTS_TIP2" "$(field "$OUT" SOURCE_REV)"
check "2 bundle reported as behind" behind "$(field "$OUT" BUNDLE_SYNC)"

# --- 3. no bundle at all ------------------------------------------------------
resolve framework "$REPO" "$TMP/absent.bundle"
check "3 exit 0 without a bundle" 0 "$RC"
check "3 source rev unchanged" "$BOTS_TIP2" "$(field "$OUT" SOURCE_REV)"
check "3 bundle absent" absent "$(field "$OUT" BUNDLE_SYNC)"

# --- 4. a bundle that cannot be verified is reported, never fatal -------------
printf 'this is not a git bundle\n' > "$TMP/not-a-bundle"
resolve framework "$REPO" "$TMP/not-a-bundle"
check "4 exit 0 with an unverifiable bundle" 0 "$RC"
check "4 source rev unchanged" "$BOTS_TIP2" "$(field "$OUT" SOURCE_REV)"
check "4 bundle unverifiable" unverifiable "$(field "$OUT" BUNDLE_SYNC)"

# --- 5. dirty clone is reported (the scripts refuse) --------------------------
printf 'dirty\n' >> "$REPO/src/a.cpp"
resolve framework "$REPO" "$BUNDLE"
check "5 exit 0 (the resolver reports)" 0 "$RC"
check "5 dirty reported" yes "$(field "$OUT" DIRTY)"
check "5 source is still the committed revision" "$BOTS_TIP2" "$(field "$OUT" SOURCE_REV)"
git -C "$REPO" checkout -q -- src/a.cpp

# --- 8. read-only and concurrency-safe ---------------------------------------
REFS_BEFORE="$(git -C "$REPO" show-ref; git -C "$REPO" rev-parse HEAD)"
STATUS_BEFORE="$(git -C "$REPO" --no-optional-locks status --porcelain)"
"$RESOLVER" --mode framework --repo "$REPO" --bundle "$BUNDLE" >"$TMP/par-a" 2>/dev/null &
PA=$!
"$RESOLVER" --mode framework --repo "$REPO" --bundle "$BUNDLE" >"$TMP/par-b" 2>/dev/null &
PB=$!
wait "$PA" || true; wait "$PB" || true
check "8 no ref/HEAD change" "$REFS_BEFORE" "$(git -C "$REPO" show-ref; git -C "$REPO" rev-parse HEAD)"
check "8 no worktree change" "$STATUS_BEFORE" "$(git -C "$REPO" --no-optional-locks status --porcelain)"
check "8 two simultaneous runs agree" "$(cat "$TMP/par-a")" "$(cat "$TMP/par-b")"

# --- 5b/5c/5d/6/7. the refusals and the vanilla path -------------------------
resolve framework "$TMP/not-a-repo" "$BUNDLE"
check "5b no clone -> exit 5" 5 "$RC"

git clone -q "$TMP/upstream" "$TMP/plain"
resolve framework "$TMP/plain" "$BUNDLE"
check "5d no refs/heads/bots -> exit 2" 2 "$RC"
case "$ERR" in *work.sh*) ;; *) printf 'FAIL  5d no remedy in stderr (%s)\n' "$ERR" >&2; FAILED=1 ;; esac

git -C "$REPO" worktree add -q --detach "$TMP/wt" bots
resolve framework "$TMP/wt" "$BUNDLE"
check "5c linked worktree -> exit 6" 6 "$RC"

resolve vanilla "$REPO" "$BUNDLE"
check "6 vanilla on a bots checkout -> exit 0" 0 "$RC"
check "6 vanilla source is upstream" "$MASTER_REV" "$(field "$OUT" SOURCE_REV)"
check "6 vanilla mode" vanilla "$(field "$OUT" SOURCE_MODE)"

git init -q -b bots "$TMP/no-upstream"
resolve vanilla "$TMP/no-upstream" "$TMP/absent.bundle"
check "7 vanilla without upstream -> exit 4" 4 "$RC"

# =============================================================================
# Builder side: select-source.sh + stage-source.sh.
# =============================================================================
STAGED="$TMP/staged"
STAGE_INDEX="$TMP/state/stage-index"
IDENTITY="$TMP/state/source-identity"

# Staging moves the repository copy's HEAD and branch (that is what makes the
# revision stamp read "(bots branch)"), so every builder case starts from a
# clean, known copy.
reset_copy() { git -C "$COPY" checkout -q bots; git -C "$COPY" reset -q --hard bots; }

run_select() { # repo [env assignments...]
    local repo="$1"
    shift
    set +e
    SEL_OUT="$(env "$@" bash "$SELECT" --repo "$repo" --stage "$STAGED" \
        --src-index "$STAGE_INDEX" --identity "$IDENTITY" 2>&1)"
    SEL_RC=$?
    set -e
}

# Upstream moves on: this commit is in the copies but is NOT an ancestor of the
# bots branch, which is what an explicit BOTS_REV off the branch looks like.
printf 'upstream moved on\n' > "$TMP/upstream/UPSTREAM.txt"
git -C "$TMP/upstream" add -A
gitc -C "$TMP/upstream" commit -q -m "upstream moves on"
NEW_MASTER="$(git -C "$TMP/upstream" rev-parse master)"

# The copied tree a build would see: the clone plus the committed bots branch (the
# normal state of a working clone; ./framework/work.sh start reconstructs the same
# branch from the bundle on a fresh machine).
git clone -q "$TMP/upstream" "$TMP/copy"
git -C "$TMP/copy" fetch -q "$REPO" '+refs/heads/bots:refs/heads/bots'
COPY="$TMP/copy"
git -C "$COPY" checkout -q bots
reset_copy
check "9b precondition: the copy has the branch" "$BOTS_TIP2" "$(git -C "$COPY" rev-parse refs/heads/bots)"

# --- 9a. the same dirty policy as the host -----------------------------------
printf 'dirty\n' >> "$COPY/src/a.cpp"
run_select "$COPY"
check "9a dirty copied tree -> exit 3" 3 "$SEL_RC"
case "$SEL_OUT" in *"committed revision"*) ;; *) printf 'FAIL  9a no explanation (%s)\n' "$SEL_OUT" >&2; FAILED=1 ;; esac
reset_copy

# --- 9d. vanilla ignores the copied tree's working state (the host does too) --
printf 'dirty\n' >> "$COPY/src/a.cpp"
run_select "$COPY" APPLY_LOCAL_FRAMEWORK=0
check "9d vanilla tolerates a dirty copied tree -> exit 0" 0 "$SEL_RC"
check "9d staged on master" master "$(git -C "$STAGED" rev-parse --abbrev-ref HEAD)"
reset_copy

# --- 9b. clean copy: the committed bots revision is staged -------------------
printf 'untracked and irrelevant\n' > "$COPY/scratch.txt"
run_select "$COPY"
check "9b clean copy -> exit 0" 0 "$SEL_RC"
check "9b staged on bots" bots "$(git -C "$STAGED" rev-parse --abbrev-ref HEAD)"
check "9b staged at the committed bots tip" "$BOTS_TIP2" "$(git -C "$STAGED" rev-parse HEAD)"
check "9b staged tree clean" "" "$(git -C "$STAGED" status --porcelain --untracked-files=no)"
check "9b untracked files are not staged" "" "$([ -e "$STAGED/scratch.txt" ] && cat "$STAGED/scratch.txt" || echo)"
check "9b identity records the revision" "$BOTS_TIP2" "$(sed -n 's/^revision=//p' "$IDENTITY")"

# --- 9c. no refs/heads/bots in the copy -------------------------------------
run_select "$TMP/plain"
check "9c no refs/heads/bots -> exit 2" 2 "$SEL_RC"

# --- 10. an explicit revision must be a commit on the branch -----------------
reset_copy
run_select "$COPY" "BOTS_REV=$NEW_MASTER"
check "10 BOTS_REV off the branch -> exit 6" 6 "$SEL_RC"
run_select "$COPY" "BOTS_REV=$BOTS_TIP"
check "10 BOTS_REV on the branch -> exit 0" 0 "$SEL_RC"
check "10 the requested commit is what got staged" "$BOTS_TIP" "$(git -C "$STAGED" rev-parse HEAD)"

# --- 11. vanilla stages UPSTREAM_REV, whatever the copy is on ----------------
reset_copy
run_select "$COPY" APPLY_LOCAL_FRAMEWORK=0 "UPSTREAM_REV=$MASTER_REV"
check "11 vanilla -> exit 0" 0 "$SEL_RC"
check "11 staged on master" master "$(git -C "$STAGED" rev-parse --abbrev-ref HEAD)"
check "11 staged at the upstream revision" "$MASTER_REV" "$(git -C "$STAGED" rev-parse HEAD)"
check "11 identity mode" vanilla "$(sed -n 's/^mode=//p' "$IDENTITY")"

# --- 12. vanilla with no upstream anywhere -----------------------------------
run_select "$TMP/no-upstream" APPLY_LOCAL_FRAMEWORK=0
check "12 vanilla without upstream -> exit 4" 4 "$SEL_RC"

# --- 14. staging refreshes only what differs ---------------------------------
run_stage() { # rev
    "$STAGE" --repo "$REPO" --stage "$STAGED" --index "$STAGE_INDEX" --rev "$1" --branch bots >/dev/null
}
run_stage "$BOTS_TIP2"
before_x="$(stat -c %Y "$STAGED/cmake/x.cmake")"
before_a="$(stat -c %Y "$STAGED/src/a.cpp")"
git -C "$REPO" checkout -q -b probe "$BOTS_TIP2"
printf 'int a() { return 2; }\n' > "$REPO/src/a.cpp"
printf 'int b();\n' > "$REPO/src/b.cpp"
git -C "$REPO" add -A
gitc -C "$REPO" commit -q -m "touch a, add b"
REV_B="$(git -C "$REPO" rev-parse HEAD)"
sleep 1
run_stage "$REV_B"
check "14 added file is staged" "int b();" "$(cat "$STAGED/src/b.cpp")"
check "14 changed file carries the new content" "int a() { return 2; }" "$(cat "$STAGED/src/a.cpp")"
check "14 unchanged file keeps its timestamp" "$before_x" "$(stat -c %Y "$STAGED/cmake/x.cmake")"
[ "$(stat -c %Y "$STAGED/src/a.cpp")" != "$before_a" ] \
    && echo "PASS  14 changed file gets a new timestamp" \
    || { echo "FAIL  14 changed file kept a stale timestamp" >&2; FAILED=1; }

# a removal is materialized too, and restaging the same revision changes nothing
git -C "$REPO" checkout -q probe          # staging moved the branch: come back to the probe
git -C "$REPO" rm -q base.txt
gitc -C "$REPO" commit -q -m "drop base.txt"
REV_C="$(git -C "$REPO" rev-parse HEAD)"
run_stage "$REV_C"
check "14 removed file is gone from the stage" "" "$([ -e "$STAGED/base.txt" ] && echo present)"
after_x="$(stat -c %Y "$STAGED/cmake/x.cmake")"
sleep 1
run_stage "$REV_C"
check "14 restaging the same revision is a no-op" "$after_x" "$(stat -c %Y "$STAGED/cmake/x.cmake")"
git -C "$REPO" checkout -q bots
printf 'mode=framework\nbranch=bots\nrevision=%s\n' "$REV_C" > "$IDENTITY"

# =============================================================================
# Persistent build guard: the decisions that make a reused object directory safe.
# =============================================================================
GUARD_BUILD="$TMP/guard/build"
GUARD_INSTALL="$TMP/guard/install"
mkdir -p "$GUARD_BUILD"
run_build() { # flags -> $GUARD_OUT $GUARD_RC
    set +e
    GUARD_OUT="$(bash "$BUILD" --src "$STAGED" --build "$GUARD_BUILD" --install "$GUARD_INSTALL" \
        --src-index "$STAGE_INDEX" --source-identity "$IDENTITY" --cmake-common "$CMAKE_COMMON" \
        --plan-only "$@" 2>&1)"
    GUARD_RC=$?
    set -e
}
stamp() { # write a stamp identical to the current inputs, with $1=old $2=new substitutions
    printf '%s\n' "$INPUTS" | sed "s|^$1=.*|$2|" > "$GUARD_BUILD/.build-identity"
}

# A stamp written from the tool's own inputs must be recognised as up to date.
run_build --print-inputs
check "15 first build -> exit 0" 0 "$GUARD_RC"
plan() { printf '%s\n' "$GUARD_OUT" | grep '^configure=' | awk '{ print $1, $2, $3 }'; }
check "15 first build reconfigures" "configure=yes reason=first-build wipe=no" "$(plan)"
INPUTS="$(printf '%s\n' "$GUARD_OUT" | sed -n '/^revision=/,/^stamp=/p' | grep -v '^stamp=')"
CUR_REVISION="$(printf '%s\n' "$INPUTS" | sed -n 's/^revision=//p')"

printf '%s\n' "$INPUTS" > "$GUARD_BUILD/.build-identity"
run_build
check "16 unchanged inputs -> no configure" "configure=no reason=up-to-date wipe=no" "$(plan)"

stamp source-files-sha256 "source-files-sha256=changed-set"
run_build
check "17 membership change -> reconfigure" "configure=yes reason=source-changed wipe=no" "$(plan)"

stamp revision "revision=$MASTER_REV"
run_build
check "18 revision change -> reconfigure" "configure=yes reason=source-changed wipe=no" "$(plan)"

stamp compiler "compiler=some-other-compiler 1.0"
run_build
check "19 toolchain change -> reconfigure + wipe" "configure=yes reason=toolchain-or-config-changed wipe=yes" "$(plan)"

stamp cmake-args-sha256 "cmake-args-sha256=different-argv"
run_build
check "20 configure argv change -> reconfigure + wipe" "configure=yes reason=toolchain-or-config-changed wipe=yes" "$(plan)"

# --- 21-23: the context-exclude list and its derived .dockerignore forms -----------------------
# tools/build/context-excludes.txt is authored once and consumed twice: `.dockerignore` excludes
# those paths from the build context, and docker/Dockerfile.trinitycore marks them skip-worktree so
# the copied tree stays "clean" (without that step select-source.sh refuses the build with exit 3).
# If the two ever drift apart the build fails, so assert the derivation here - offline, no docker.
# An EMPTY list is legitimate (2026-09-30: its one entry, `sql/old`, was deleted from the revision
# instead of excluded from the transport), so case 21 checks that the file parses, and 22/23b are
# vacuous for zero entries rather than failures.
ROOT_REPO="$(cd "$HERE/../../.." && pwd)"
EXCLUDES_FILE="$ROOT_REPO/tools/build/context-excludes.txt"
DOCKERIGNORE="$ROOT_REPO/.dockerignore"
DOCKERFILE="$ROOT_REPO/docker/Dockerfile.trinitycore"

mapfile -t EXCLUDES < <(grep -vE '^[[:space:]]*(#|$)' "$EXCLUDES_FILE")
check "21 context-excludes.txt exists and parses" "yes" \
    "$([ -f "$EXCLUDES_FILE" ] && echo yes || echo no)"

missing=""
for p in "${EXCLUDES[@]}"; do
    grep -qxF "trinitycore/$p"    "$DOCKERIGNORE" || missing="$missing trinitycore/$p"
    grep -qxF "trinitycore/$p/**" "$DOCKERIGNORE" || missing="$missing trinitycore/$p/**"
done
check "22 every excluded path has both .dockerignore forms" "" "$missing"

# The Dockerfile must consume that same file rather than carry its own copy of the list, and each
# listed path must be something the revision actually tracks (an empty or stale entry would make the
# Dockerfile's own guard fail the build).
grep -qF 'context-excludes.txt' "$DOCKERFILE" \
    && check "23 Dockerfile reads context-excludes.txt" "yes" "yes" \
    || check "23 Dockerfile reads context-excludes.txt" "yes" "no"

untracked=""
for p in "${EXCLUDES[@]}"; do
    # `grep -c`, not `grep -q`: a count reads the whole stream, so `git ls-files` is never killed by
    # SIGPIPE - under `set -o pipefail` the early-exiting `grep -q` turned this into exit 141 and a
    # false failure. That is the same 64 KiB pipe-buffer trap stack.sh documents for `docker logs`.
    n="$(git -C "$ROOT_REPO/trinitycore" ls-files -- "$p" 2>/dev/null | grep -c . || true)"
    [ "${n:-0}" -gt 0 ] || untracked="$untracked $p"
done
check "23b every excluded path is tracked in trinitycore" "" "$untracked"

if [ "$FAILED" != 0 ]; then
    echo
    echo "FAILED"
    exit 1
fi
echo
echo "all source-identity, staging and build-guard cases pass"
