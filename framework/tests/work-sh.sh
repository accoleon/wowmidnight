#!/usr/bin/env bash
#
# framework/tests/work-sh.sh - the parity suite for framework/work.sh (roadmap item 391, phase 1).
#
# work.sh is the workflow gate (start/status/hygiene/check/rebase/publish/integrate/promote/finish/
# log). Phase 2 re-implements it in Python and MUST pass this suite UNCHANGED, so every assertion is
# about BEHAVIOUR - exit codes, verbatim key lines, refs, commits, call order - never about bash
# internals. The suite runs the REAL work.sh, but only ever as a COPY inside a disposable fixture
# root, with SRC/BUNDLE/UPSTREAM/BRANCH pointing into the fixture and a stub docker on PATH. It never
# runs work.sh (or any git command) against this checkout or the real trinitycore/ clone, never
# touches docker or the network, and ends with a tripwire that FAILS if the real repos moved.
#
# Fixture shape (see framework/tests/lib-fixture.sh): a bare origin, an outer repo holding a nested
# trinitycore clone + the thin bundle + a stub build/prune/docker, and slice/hold branches the
# scenarios build. Everything lives under $BASE and is removed on exit.
set -uo pipefail

HERE="$(cd "$(dirname "$(readlink -f -- "$0")")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
# shellcheck source=framework/tests/lib-fixture.sh
source "$HERE/lib-fixture.sh"

# The fixture's git repos must not inherit a hook's or an agent's git environment (run-all.sh already
# scrubs these, but this suite is also run standalone). GIT_CONFIG_GLOBAL/SYSTEM = /dev/null makes
# every fixture repo read ONLY its own explicit config.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES \
      GIT_COMMON_DIR GIT_PREFIX
export GIT_CONFIG_GLOBAL=/dev/null
export GIT_CONFIG_SYSTEM=/dev/null
export GIT_CONFIG_NOSYSTEM=1

BASE="${TMPDIR:-/tmp}/work-sh-fixture"
mkdir -p "$BASE" || exit 1
# An empty $FIX is not cosmetic: a fixture `cd` would fall through to $BASE (or the cwd), and
# `set -uo pipefail` (no -e) would let the following git calls run somewhere real. Fail closed.
FIX="$(mktemp -d "$BASE/run.XXXXXX")" || exit 1
[ -n "$FIX" ] || exit 1
BIN="$FIX/bin"
mkdir -p "$BIN"
cleanup() { rm -rf "$FIX"; }
trap cleanup EXIT

pass=0; fail=0
ok()   { pass=$((pass+1)); printf 'PASS  %s\n' "$1"; }
bad()  { fail=$((fail+1)); printf 'FAIL  %s\n' "$1"; }
check(){ if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 (want '$3', got '$2')"; fi; }
# Message assertions normalize the disposable path and any short/long sha before comparing, so a test
# never pins an object id or a tmpdir name. Side-effect checks use `check` and compare raw refs.
norm() { sed -e "s#${FIX}#<FIX>#g" -e 's/[0-9a-f]\{7,40\}/<SHA>/g'; }
has()  { local n; n="$(printf '%s' "$3" | norm)"; case "$(printf '%s' "$2" | norm)" in *"$n"*) ok "$1";; *) bad "$1 (no '$3' in: $(printf '%s' "$2" | norm | head -3 | tr '\n' ' '))";; esac; }
hasnt(){ local n; n="$(printf '%s' "$3" | norm)"; case "$(printf '%s' "$2" | norm)" in *"$n"*) bad "$1 (unexpected '$3')";; *) ok "$1";; esac; }

# run <cmd...>: stdout in $OUT, stderr in $ERR, status in $RC - never aborts the suite.
OUT=""; ERR=""; RC=0
run() { "$@" >"$FIX/last.out" 2>"$FIX/last.err"; RC=$?; OUT="$(<"$FIX/last.out")"; ERR="$(<"$FIX/last.err")"; }

# wsh <root> <work.sh args...>: run the fixture's work.sh copy from its repo root, with the fixture
# env. WSH_ENV carries extra env (e.g. BUNDLE=...) for one call.
WSH_ENV=()
wsh() {
    local r="$1"; shift
    ( cd "$r" && exec env "${WSH_ENV[@]}" \
        SRC="$r/trinitycore" BUNDLE="$r/framework/bots.bundle" \
        UPSTREAM=origin/master BRANCH=bots \
        PATH="$BIN:$PATH" CALLS_LOG="$FIX/calls.log" \
        timeout 60 ./framework/work.sh "$@" )
}
# wsh_upstream <root> <upstream> <work.sh args...>: like wsh, but with UPSTREAM overridden - the
# item 397 case (a non-origin remote-tracking ref), which the old origin/${UPSTREAM#origin/} missed.
wsh_upstream() {
    local r="$1" up="$2"; shift 2
    ( cd "$r" && exec env \
        SRC="$r/trinitycore" BUNDLE="$r/framework/bots.bundle" \
        UPSTREAM="$up" BRANCH=bots \
        PATH="$BIN:$PATH" CALLS_LOG="$FIX/calls.log" \
        timeout 60 ./framework/work.sh "$@" )
}
# snap_repo <dir>: every ref, HEAD and the porcelain status - the tripwire's unit.
snap_repo() {
    { git -C "$1" for-each-ref --format='%(refname) %(objectname)' 2>&1
      git -C "$1" rev-parse HEAD 2>&1
      git -C "$1" status --porcelain 2>&1
    }
}

# The real checkout a fixture bug must never reach: the MAIN repo of whichever worktree this runs in.
gcd="$(git -C "$REPO" rev-parse --git-common-dir 2>/dev/null || true)"
case "$gcd" in
    /*) : ;;
    *) gcd="$REPO/$gcd" ;;
esac
REAL_ROOT="$(cd "$gcd/.." 2>/dev/null && pwd)" || REAL_ROOT="$REPO"
REAL_BEFORE="$(snap_repo "$REAL_ROOT")"
TC_BEFORE="$(snap_repo "$REAL_ROOT/trinitycore")"

echo "================ fixture self-checks ================"
R="$FIX/help/root"; make_root "$REPO" "$R" "$BIN"
check "fixture: the outer repo is clean" "$(git -C "$R" status --porcelain)" ""
check "fixture: trinitycore is on bots" "$(git -C "$R/trinitycore" symbolic-ref --short HEAD)" "bots"
check "fixture: the bundle verifies against the clone" "$(git -C "$R/trinitycore" bundle verify "$R/framework/bots.bundle" >/dev/null 2>&1 && echo ok || echo no)" "ok"
check "fixture: origin/master is a real remote-tracking ref" "$(git -C "$R/trinitycore" rev-parse --verify -q origin/master >/dev/null && echo yes || echo no)" "yes"

echo "================ help ================"
run wsh "$R" help
check "help -> exit 0" "$RC" "0"
has   "help prints the usage" "$OUT" "Usage:"
has   "help lists start" "$OUT" "start"
has   "help lists promote" "$OUT" "promote"
has   "help lists the environment" "$OUT" "BUNDLE (this dir; a symlink"
hasnt "help names no bundle commit (item 721)" "$OUT" "BUNDLE_COM""MIT"
hasnt "help runs no command" "$OUT" "=== trinitycore/ status ==="
run wsh "$R" -h
check "-h -> exit 0" "$RC" "0"
has   "-h prints the header" "$OUT" "Usage:"
run wsh "$R" --help
check "--help -> exit 0" "$RC" "0"
has   "--help prints the header" "$OUT" "Usage:"
run wsh "$R"
check "no args -> exit 0 (the default is help)" "$RC" "0"
has   "no args prints the header" "$OUT" "Usage:"
run wsh "$R" bogus
check "an unknown command -> exit 1" "$RC" "1"
has   "an unknown command names it" "$ERR" "unknown command 'bogus' (try: ./work.sh help)"

echo "================ start ================"
ST="$FIX/start/root"; make_root "$REPO" "$ST" "$BIN"
git -C "$ST/trinitycore" checkout -q master
run wsh "$ST" start
check "start <branch exists> -> exit 0" "$RC" "0"
has   "start attaches the existing branch" "$OUT" "Attached to existing 'bots'"
check "start checked out the branch" "$(git -C "$ST/trinitycore" symbolic-ref --short HEAD)" "bots"
run wsh "$ST" start
check "start <already on branch> -> exit 0" "$RC" "0"
has   "start says it is already on the branch" "$OUT" "Already on 'bots'"
has   "start reports the framework commit count" "$OUT" "framework commits: 1"
# A fresh clone: no bots branch, so start seeds it out of the bundle.
git -C "$ST/trinitycore" checkout -q master
git -C "$ST/trinitycore" branch -D bots >/dev/null
run wsh "$ST" start
check "start <fresh clone> -> exit 0" "$RC" "0"
has   "start seeds from the bundle" "$OUT" "Creating 'bots' from bots.bundle"
check "start created the branch" "$(git -C "$ST/trinitycore" rev-parse --verify -q refs/heads/bots >/dev/null && echo yes || echo no)" "yes"
check "start checked out the seeded branch" "$(git -C "$ST/trinitycore" symbolic-ref --short HEAD)" "bots"
# A dirty clone with no branch: require_clean must refuse before anything is seeded.
git -C "$ST/trinitycore" checkout -q master
git -C "$ST/trinitycore" branch -D bots >/dev/null
printf 'wip\n' >> "$ST/trinitycore/README.md"
ST_BEFORE="$(snap_repo "$ST/trinitycore")"
run wsh "$ST" start
check "start <dirty clone> -> exit 1" "$RC" "1"
has   "start refuses a dirty clone" "$ERR" "trinitycore/ has local changes"
has   "start says where the work belongs" "$ERR" "commit them on bots"
check "start seeded nothing" "$(git -C "$ST/trinitycore" rev-parse --verify -q refs/heads/bots >/dev/null && echo yes || echo no)" "no"
check "start mutated nothing on the refusal" "$(snap_repo "$ST/trinitycore")" "$ST_BEFORE"
# --force overrides the cleanliness gate.
run wsh "$ST" start --force
check "start --force <dirty clone> -> exit 0" "$RC" "0"
check "start --force seeded the branch" "$(git -C "$ST/trinitycore" symbolic-ref --short HEAD)" "bots"
git -C "$ST/trinitycore" checkout -q -- README.md
git -C "$ST/trinitycore" checkout -q master
git -C "$ST/trinitycore" branch -D bots >/dev/null
# No branch and no bundle: seed_branch's first check.
rm -f "$ST/framework/bots.bundle"
run wsh "$ST" start
check "start <no bundle> -> exit 1" "$RC" "1"
has   "start names the missing bundle" "$ERR" "no bundle at"

echo "================ status ================"
SS="$FIX/status/root"; make_root "$REPO" "$SS" "$BIN"
run wsh "$SS" status
check "status <clean> -> exit 0" "$RC" "0"
has   "status prints its header" "$OUT" "=== trinitycore/ status ==="
has   "status prints HEAD and the branch" "$OUT" "HEAD        : <SHA> (bots)"
has   "status prints the upstream" "$OUT" "upstream    : origin/master <SHA>"
has   "status prints a clean tree" "$OUT" "working tree: clean"
has   "status prints the ahead/behind count" "$OUT" "framework       : 1 commit(s) ahead of origin/master, 0 behind"
has   "status prints the in-sync bundle" "$OUT" "bundle          : bots.bundle up to date @ <SHA>"
hasnt "a clean status has no publish hint" "$OUT" "-> ./work.sh publish"
printf 'wip\n' >> "$SS/trinitycore/README.md"
run wsh "$SS" status
check "status <dirty> -> exit 0" "$RC" "0"
has   "status reports a dirty tree" "$OUT" "working tree: DIRTY"
has   "status lists the dirty file" "$OUT" "README.md"
git -C "$SS/trinitycore" checkout -q -- README.md
printf 'p\n' > "$SS/trinitycore/docs/status.txt"
git -C "$SS/trinitycore" add -A
git -C "$SS/trinitycore" commit -qm "bots: status move"
run wsh "$SS" status
check "status <bundle behind> -> exit 0" "$RC" "0"
has   "status reports bundle drift" "$OUT" "bundle          : DRIFT"
has   "status points at publish" "$OUT" "-> ./work.sh publish"
rm -f "$SS/framework/bots.bundle"
run wsh "$SS" status
check "status <missing bundle> -> exit 0" "$RC" "0"
has   "status reports a missing bundle" "$OUT" "bundle          : missing -> ./work.sh publish"
git -C "$SS/trinitycore" checkout -q master
git -C "$SS/trinitycore" branch -D bots >/dev/null
run wsh "$SS" status
check "status <no branch> -> exit 0" "$RC" "0"
has   "status reports the missing branch" "$OUT" "branch 'bots' : does not exist -> ./work.sh start"

# item 397: the moved-local-master check must resolve $UPSTREAM itself, not origin/${UPSTREAM#origin/},
# or a non-origin remote-tracking ref never resolves and the warning never fires.
S397="$FIX/status397/root"; make_root "$REPO" "$S397" "$BIN"
git -C "$S397/trinitycore" remote add fork "$S397-upstream.git"
git -C "$S397/trinitycore" fetch -q fork master
git -C "$S397/trinitycore" checkout -q master
printf 'local master\n' >> "$S397/trinitycore/README.md"
git -C "$S397/trinitycore" add -A
git -C "$S397/trinitycore" commit -qm "local: moved master"
git -C "$S397/trinitycore" checkout -q bots
run wsh_upstream "$S397" fork/master status
check "status <non-origin UPSTREAM, master moved> -> exit 0" "$RC" "0"
has   "397: a non-origin UPSTREAM resolves and warns" "$OUT" "WARNING: local master is not fork/master"
has   "397: the warning names the local commits" "$OUT" "master carries local commits, which it must not"
S397B="$FIX/status397b/root"; make_root "$REPO" "$S397B" "$BIN"
git -C "$S397B/trinitycore" remote add fork "$S397B-upstream.git"
git -C "$S397B/trinitycore" fetch -q fork master
run wsh_upstream "$S397B" fork/master status
check "status <non-origin UPSTREAM, master in sync> -> exit 0" "$RC" "0"
hasnt "397: no warning when local master matches the non-origin UPSTREAM" "$OUT" "WARNING: local master is not"

echo "================ check ================"
CK="$FIX/check/root"; make_root "$REPO" "$CK" "$BIN"
run wsh "$CK" check
check "check <ok bundle> -> exit 0" "$RC" "0"
has   "check reports the bundle current" "$OUT" "verdict  : current - the bundle's branch contains origin/master"
has   "check prints the ancestry line" "$OUT" "ancestry : origin/master <SHA> is contained in the bundle's branch"
run wsh "$CK" check --ref bots
check "check --ref <branch> -> exit 0" "$RC" "0"
has   "check --ref bots names bots" "$OUT" "verdict  : current - the bundle's branch contains bots"
run wsh "$CK" check --rebase
check "check --rebase <clean> -> exit 0" "$RC" "0"
has   "check --rebase proves the replay" "$OUT" "rebase   : clean (checked in a throwaway worktree against origin/master)"
run wsh "$CK" check --rebasee
check "check <unknown option> -> exit 1" "$RC" "1"
has   "check names the unknown option" "$ERR" "check: unknown option '--rebasee' (known: --ref <rev>, --rebase)"
upstream_commit "$CK-upstream.git" README.md "moved" "upstream: moved"
git -C "$CK/trinitycore" fetch -q origin master
run wsh "$CK" check
check "check <moved upstream> -> exit 1" "$RC" "1"
has   "check reports the failed verdict" "$OUT" "verdict  : FAILED"
has   "check reports the branch not contained" "$OUT" "ancestry : origin/master <SHA> NOT contained"
has   "check names the remedy" "$ERR" "the bundle does not replay onto origin/master - rebase the branch onto it and ./framework/work.sh publish"

echo "================ rebase ================"
RB="$FIX/rebase/root"; make_root "$REPO" "$RB" "$BIN"
upstream_commit "$RB-upstream.git" README.md "upstream moved" "upstream: moved"
run wsh "$RB" rebase
check "rebase <clean> -> exit 0" "$RC" "0"
has   "rebase fetches origin" "$OUT" "Fetching origin"
has   "rebase names the target" "$OUT" "Rebasing 'bots' onto origin/master"
has   "rebase reports clean" "$OUT" "Rebase clean"
has   "rebase reports the commit count" "$OUT" "commits: 1"
has   "rebase points at publish" "$OUT" "next: ./work.sh publish"
check "rebase stayed on bots" "$(git -C "$RB/trinitycore" symbolic-ref --short HEAD)" "bots"
check "rebase put origin/master under bots" "$(git -C "$RB/trinitycore" merge-base --is-ancestor origin/master bots && echo yes || echo no)" "yes"

RC2="$FIX/rebase2/root"; make_root "$REPO" "$RC2" "$BIN"
upstream_commit "$RC2-upstream.git" docs/fw.txt "UPSTREAM" "upstream: fw"
PRE_BOTS="$(git -C "$RC2/trinitycore" rev-parse bots)"
run wsh "$RC2" rebase
check "rebase <conflict> -> exit 1" "$RC" "1"
has   "rebase reports the conflict" "$ERR" "the rebase stopped with conflicts."
has   "rebase prints the resolve recipe" "$ERR" "git -C $RC2/trinitycore add <files>"
has   "rebase prints the abort recipe" "$ERR" "./work.sh rebase --abort"
has   "rebase says the bundle is untouched" "$ERR" "the published bundle in"
run wsh "$RC2" rebase --abort
check "rebase --abort -> exit 0" "$RC" "0"
check "rebase --abort restored the branch" "$(git -C "$RC2/trinitycore" symbolic-ref --short HEAD)" "bots"
check "rebase --abort restored the tip" "$(git -C "$RC2/trinitycore" rev-parse bots)" "$PRE_BOTS"
check "rebase --abort left a clean tree" "$(git -C "$RC2/trinitycore" status --porcelain)" ""

echo "================ publish ================"
PB="$FIX/publish/root"; make_root "$REPO" "$PB" "$BIN"
run wsh "$PB" publish
check "publish <no change> -> exit 0" "$RC" "0"
has   "publish reports an up-to-date bundle" "$OUT" "Bundle already up to date (1 commit(s), tip <SHA>)"
printf 'd\n' > "$PB/trinitycore/docs/dry.txt"
git -C "$PB/trinitycore" add -A
git -C "$PB/trinitycore" commit -qm "bots: dry"
BUNDLE_MD5="$(md5sum "$PB/framework/bots.bundle" | awk '{print $1}')"
HEAD_BEFORE="$(git -C "$PB" rev-parse HEAD)"
run wsh "$PB" publish --dry-run
check "publish --dry-run -> exit 0" "$RC" "0"
has   "publish --dry-run plans the export" "$OUT" "Dry run: would write bots.bundle for"
check "publish --dry-run did not touch the bundle" "$(md5sum "$PB/framework/bots.bundle" | awk '{print $1}')" "$BUNDLE_MD5"
check "publish --dry-run made no commit" "$(git -C "$PB" rev-parse HEAD)" "$HEAD_BEFORE"
printf 'e\n' > "$PB/trinitycore/docs/pub.txt"
git -C "$PB/trinitycore" add -A
git -C "$PB/trinitycore" commit -qm "bots: pub"
printf 'staged\n' > "$PB/added.txt"
git -C "$PB" add added.txt
HEAD_BEFORE="$(git -C "$PB" rev-parse HEAD)"
run wsh "$PB" publish
check "publish <export> -> exit 0" "$RC" "0"
has   "publish announces the export" "$OUT" "Exporting origin/master..bots"
has   "publish reports the published file" "$OUT" "published bots.bundle:"
hasnt "publish commits nothing (item 721: a runtime artifact)" "$OUT" "committed framework/bots.bundle"
check "publish leaves the root repo HEAD alone" "$(git -C "$PB" rev-parse HEAD)" "$HEAD_BEFORE"
check "an unrelated staged file stays staged" "$(git -C "$PB" diff --cached --name-only)" "added.txt"
check "the bundle names the new branch tip" "$(git -C "$PB/trinitycore" bundle list-heads "$PB/framework/bots.bundle" | awk '/refs\/heads\/bots/ {print $1}')" "$(git -C "$PB/trinitycore" rev-parse bots)"
run wsh "$PB" publish
check "a second publish -> exit 0" "$RC" "0"
has   "a second publish is a no-op" "$OUT" "Bundle already up to date"
# item 721: BUNDLE is an absolute symlink into the runtime dir; publish writes THROUGH it (the link stays a link)
mkdir -p "$FIX/publish/runtime/framework"
mv "$PB/framework/bots.bundle" "$FIX/publish/runtime/framework/bots.bundle"
ln -s "$FIX/publish/runtime/framework/bots.bundle" "$PB/framework/bots.bundle"
printf 'z\n' > "$PB/trinitycore/docs/bc.txt"
git -C "$PB/trinitycore" add -A
git -C "$PB/trinitycore" commit -qm "bots: bc"
run wsh "$PB" publish
check "publish through a symlinked BUNDLE -> exit 0" "$RC" "0"
check "the bundle path is still a symlink" "$([ -L "$PB/framework/bots.bundle" ] && echo link || echo file)" "link"
check "the link still names the runtime file" "$(readlink "$PB/framework/bots.bundle")" "$FIX/publish/runtime/framework/bots.bundle"
check "the runtime file names the new branch tip" "$(git -C "$PB/trinitycore" bundle list-heads "$FIX/publish/runtime/framework/bots.bundle" | awk '/refs\/heads\/bots/ {print $1}')" "$(git -C "$PB/trinitycore" rev-parse bots)"
check "publish leaves no temp file beside the runtime file" "$(find "$FIX/publish/runtime/framework" -mindepth 1 -name '.bots.bundle.*' | wc -l | tr -d ' ')" "0"

echo "================ integrate ================"
IN="$FIX/integrate/root"; make_root "$REPO" "$IN" "$BIN"
(
    cd "$IN/trinitycore" || exit 1
    # A STALE branch: cut from the bots tip, THEN rewrite that tip (same tree, new sha) - the old
    # lineage commit becomes patch-id-equivalent, which is what guards' `-` rows detect. Without the
    # rewrite git omits the equivalent row and the branch reads as plain `ready`.
    git checkout -q -b slice/stale bots
    printf 's\n' > docs/stale.txt; git add -A; git commit -qm "slice: stale1"
    git checkout -q bots
    git commit -q --amend -m "bots: framework (rewritten)"
    git checkout -q -b slice/ready bots
    printf 'r\n' > docs/r1.txt; git add -A; git commit -qm "slice: ready1"
    git checkout -q bots
    git worktree add -q "$IN/wt/inflight" -b slice/inflight bots
    git checkout -q bots
)
run wsh "$IN" integrate
check "integrate <default> -> exit 0" "$RC" "0"
has   "integrate replays the ready branch" "$OUT" "slice/ready: replaying 1 commit(s) onto bots"
has   "integrate reports the tip move" "$OUT" "bots: <SHA> -> <SHA>"
has   "integrate publishes the bundle" "$OUT" "Publishing the bundle"
has   "integrate prunes the integrated slice branches" "$OUT" "Pruning the integrated slice branches"
check "integrate landed the ready commit" "$(git -C "$IN/trinitycore" log --format=%s bots | grep -c '^slice: ready1$')" "1"
check "integrate skipped the stale branch" "$(git -C "$IN/trinitycore" log --format=%s bots | grep -c '^slice: stale1$' || true)" "0"
check "integrate skipped the in-flight branch" "$(git -C "$IN/trinitycore" log --format=%s bots | grep -c '^slice: inflight' || true)" "0"
(   cd "$IN/trinitycore" && git checkout -q -b slice/ready2 bots \
    && printf 'r2\n' > docs/r2.txt && git add -A && git commit -qm "slice: ready2" && git checkout -q bots )
WSH_ENV=(WOW_PRUNE=0)
run wsh "$IN" integrate slice/ready2
WSH_ENV=()
check "integrate under WOW_PRUNE=0 -> exit 0" "$RC" "0"
has   "integrate under WOW_PRUNE=0 still replays" "$OUT" "slice/ready2: replaying 1 commit(s) onto bots"
hasnt "integrate under WOW_PRUNE=0 does not prune" "$OUT" "Pruning the integrated slice branches"
has   "integrate under WOW_PRUNE=0 leaves the prune to the drainer" "$OUT" "left to the queue drainer"
run wsh "$IN" integrate
check "a second integrate -> exit 0" "$RC" "0"
has   "a second integrate reports nothing to do" "$OUT" "Nothing to integrate"
run wsh "$IN" integrate nope
check "integrate <unknown branch> -> exit 1" "$RC" "1"
has   "integrate names the unknown branch" "$ERR" "no such branch"
has   "integrate refuses" "$ERR" "refusing to integrate"

IN2="$FIX/integrate2/root"; make_root "$REPO" "$IN2" "$BIN"
(
    cd "$IN2/trinitycore" || exit 1
    git checkout -q -b slice/named bots
    printf 'n\n' > docs/named.txt; git add -A; git commit -qm "slice: named1"
    # The main worktree must NOT sit on the named branch: guards calls a checked-out branch in flight.
    git checkout -q bots
)
run wsh "$IN2" integrate slice/named
check "integrate <named ready branch> -> exit 0" "$RC" "0"
has   "integrate replays the named branch" "$OUT" "slice/named: replaying 1 commit(s) onto bots"
check "the named branch landed in bots" "$(git -C "$IN2/trinitycore" log --format=%s bots | grep -c '^slice: named1$')" "1"

echo "================ hygiene ================"
HY="$FIX/hygiene/root"; make_root "$REPO" "$HY" "$BIN"
(
    cd "$HY/trinitycore" || exit 1
    git checkout -q -b slice/stale bots
    printf 's\n' > docs/stale.txt; git add -A; git commit -qm "slice: stale1"
    git checkout -q bots
    git commit -q --amend -m "bots: framework (rewritten)"
    git checkout -q -b slice/ready bots
    printf 'r\n' > docs/r1.txt; git add -A; git commit -qm "slice: ready1"
    git checkout -q bots
    git checkout -q -b hold/held bots
    printf 'h\n' > docs/h.txt; git add -A; git commit -qm "hold: held"
    git checkout -q bots
)
: > "$FIX/calls.log"
run wsh "$HY" hygiene
check "hygiene -> exit 0" "$RC" "0"
check "hygiene runs the prune before it reports" "$(grep -c '^framework prune prune$' "$FIX/calls.log" || true)" "1"
has   "hygiene counts every branch class" "$OUT" "slices   : 3 (1 ready, 1 stale, 0 in flight, 0 integrated, 1 held (0 for open items, 0 for finished items, 1 owner unknown))"
has   "hygiene flags the ready and un-landed work" "$OUT" "attention: 1 ready branch(es) not integrated; 1 stale branch(es) hold un-landed commits - the branch is the only copy (slice/stale)"
has   "hygiene lists the held branch" "$OUT" "held: hold/held"
has   "hygiene says a hold branch is deliberate" "$OUT" "deliberately not in bots"
hasnt "hygiene surfaces no raw stale section (only slices/attention/held)" "$OUT" "stale: slice/stale"
hasnt "hygiene never calls a hold branch ready" "$OUT" "1 ready branch(es) not integrated; 0 stale"
# A landing holds the lock: the report still runs, the prune does not.
mkdir -p "$HY/tools/lib"; cp "$REPO/tools/lib/landing_lock.py" "$HY/tools/lib/"
: > "$FIX/calls.log"
exec 8>"$FIX/landing.lock"; flock 8
WOW_LANDING_LOCK="$FIX/landing.lock" run wsh "$HY" hygiene
exec 8>&-
check "hygiene during a landing -> exit 0" "$RC" "0"
check "hygiene during a landing does not prune" "$(grep -c '^framework prune prune$' "$FIX/calls.log" || true)" "0"
has   "hygiene during a landing still reports" "$OUT" "slices   : 3 ("
WOW_LANDING_LOCK="$FIX/landing.lock" run wsh "$HY" hygiene
check "hygiene with the lock free prunes" "$(grep -c '^framework prune prune$' "$FIX/calls.log" || true)" "1"
# item 398: a guards run that fails (or yields no `slices :` line) must fail CLOSED, naming the gate
# and its rc, instead of printing nothing and exiting 0 (which every consumer read as "no slices").
cat > "$HY/framework/lib/guards.mjs" <<'GUARDS_BROKEN'
console.error("integration exploded");
process.exit(3);
GUARDS_BROKEN
run wsh "$HY" hygiene
check "hygiene <guards failure> -> exit 1" "$RC" "1"
has   "hygiene names the failed gate and its rc" "$OUT" "slices   : unknown (guards integration failed: rc=3: integration exploded)"
cat > "$HY/framework/lib/guards.mjs" <<'GUARDS_NOSLICES'
console.log("nothing to report");
GUARDS_NOSLICES
run wsh "$HY" hygiene
check "hygiene <guards with no slices line> -> exit 1" "$RC" "1"
has   "hygiene names the missing slices line" "$OUT" "slices   : unknown (guards integration failed: no slices line in the report)"

echo "================ promote ================"
PR="$FIX/promote/root"; make_root "$REPO" "$PR" "$BIN"
: > "$FIX/calls.log"
run wsh "$PR" promote --check
check "promote --check <clean> -> exit 0" "$RC" "0"
has   "promote --check runs the promotion guards" "$OUT" "=== Promotion guards (the live stack is the only one that publishes ports) ==="
has   "promote --check reports nothing rebuilt" "$OUT" "--check: nothing rebuilt"
check "promote --check called no real build" "$(grep -c 'build-trinitycore.sh $' "$FIX/calls.log" || true)" "0"
check "promote --check called no compose" "$(grep -c 'up -d --force-recreate' "$FIX/calls.log" || true)" "0"
printf 'wip\n' >> "$PR/trinitycore/src/keep.cpp"
run wsh "$PR" promote --check
check "promote --check <dirty tree> -> exit 78 (refused before any live change)" "$RC" "78"
has   "promote --check names the failed gate" "$ERR" "the promotion checks failed"
has   "promote --check reports the dirty tree" "$OUT" "uncommitted change"
git -C "$PR/trinitycore" checkout -q -- src/keep.cpp
# A bundle in sync (item 721: published, never committed - promote commits nothing either).
printf 'p\n' > "$PR/trinitycore/docs/promote.txt"
git -C "$PR/trinitycore" add -A
git -C "$PR/trinitycore" commit -qm "bots: promote"
run wsh "$PR" publish
check "the pre-promote publish -> exit 0" "$RC" "0"
HEAD_BEFORE="$(git -C "$PR" rev-parse HEAD)"
: > "$FIX/calls.log"
run wsh "$PR" promote
check "promote <full> -> exit 0" "$RC" "0"
has   "promote rebuilds the image" "$OUT" "Rebuilding the local image from the current tree"
has   "promote re-stands the live worldserver" "$OUT" "Re-standing the live worldserver"
has   "promote re-stands the live bnetserver" "$OUT" "Re-standing the live bnetserver"
has   "promote waits for the boot marker" "$OUT" "ok (boot line"
has   "promote reports the live binary" "$OUT" "binary now   :"
hasnt "promote commits no re-export" "$OUT" "committed framework/bots.bundle"
has   "promote prunes the logs" "$OUT" "Pruning the log directories"
BUILD_IDX="$(grep -n 'build-trinitycore.sh $' "$FIX/calls.log" | head -1 | cut -d: -f1)"
COMPOSE_IDX="$(grep -n 'up -d --force-recreate worldserver$' "$FIX/calls.log" | head -1 | cut -d: -f1)"
BNET_IDX="$(grep -n 'up -d --force-recreate --no-deps bnetserver$' "$FIX/calls.log" | head -1 | cut -d: -f1)"
READ_IDX="$(grep -n 'docker logs --since' "$FIX/calls.log" | head -1 | cut -d: -f1)"
check "promote rebuilt before re-standing" "$([ -n "$BUILD_IDX" ] && [ -n "$COMPOSE_IDX" ] && [ "$BUILD_IDX" -lt "$COMPOSE_IDX" ] && echo yes || echo no)" "yes"
check "promote re-stood before the readiness read" "$([ -n "$COMPOSE_IDX" ] && [ -n "$READ_IDX" ] && [ "$COMPOSE_IDX" -lt "$READ_IDX" ] && echo yes || echo no)" "yes"
check "promote called the exact worldserver compose command" "$(grep -c "docker compose -f $PR/docker-compose.yml up -d --force-recreate worldserver$" "$FIX/calls.log" || true)" "1"
check "promote recreated bnetserver alone, without dependencies" "$(grep -c "docker compose -f $PR/docker-compose.yml up -d --force-recreate --no-deps bnetserver$" "$FIX/calls.log" || true)" "1"
check "promote recreated bnetserver after the worldserver's readiness read" "$([ -n "$BNET_IDX" ] && [ -n "$READ_IDX" ] && [ "$READ_IDX" -lt "$BNET_IDX" ] && echo yes || echo no)" "yes"
check "no compose call names both services" "$(grep -c 'force-recreate worldserver bnetserver' "$FIX/calls.log" || true)" "0"
check "promote called prune-logs" "$(grep -c 'prune-logs.sh' "$FIX/calls.log" || true)" "1"
check "promote prunes the slice branches before the logs" "$(tail -2 "$FIX/calls.log" | head -1)" "framework prune prune"
check "prune-logs is the LAST recorded call" "$(tail -1 "$FIX/calls.log" | grep -c 'prune-logs.sh' || true)" "1"
check "promote leaves the root repo HEAD alone" "$(git -C "$PR" rev-parse HEAD)" "$HEAD_BEFORE"
check "promote records the promoted revision" "$(git -C "$PR/trinitycore" rev-parse refs/promoted/bots)" "$(git -C "$PR/trinitycore" rev-parse bots)"
git -C "$PR/trinitycore" update-ref -d refs/promoted/bots
: > "$FIX/calls.log"
run wsh "$PR" promote --no-build
check "promote --no-build -> exit 0" "$RC" "0"
check "promote --no-build leaves the promoted revision to the queue" "$(git -C "$PR/trinitycore" rev-parse --verify -q refs/promoted/bots || echo unset)" "unset"
check "promote --no-build skips the slice-branch prune" "$(grep -c 'framework prune prune' "$FIX/calls.log" || true)" "0"
touch "$PR/build-fail"
: > "$FIX/calls.log"
run wsh "$PR" promote
check "promote <failing build> -> nonzero" "$([ "$RC" != 0 ] && echo nonzero || echo zero)" "nonzero"
check "a failing build never composes" "$(grep -c 'up -d --force-recreate' "$FIX/calls.log" || true)" "0"
rm -f "$PR/build-fail"

echo "================ finish / log ================"
FL="$FIX/finish/root"; make_root "$REPO" "$FL" "$BIN"
run wsh "$FL" finish
check "finish <on bots> -> exit 0" "$RC" "0"
has   "finish returns to master" "$OUT" "Back on master (branch 'bots' kept)"
check "finish checked out master" "$(git -C "$FL/trinitycore" symbolic-ref --short HEAD)" "master"
check "finish kept the branch" "$(git -C "$FL/trinitycore" rev-parse --verify -q refs/heads/bots >/dev/null && echo yes || echo no)" "yes"
run wsh "$FL" finish
check "finish <already on master> -> exit 0" "$RC" "0"
has   "finish says it is already on master" "$OUT" "Already on master"
run wsh "$FL" log
check "log -> exit 0" "$RC" "0"
has   "log lists the framework commit" "$OUT" "bots: framework"
hasnt "log does not list upstream commits" "$OUT" "upstream: base"

echo "================ detached HEAD (item 399) ================"
DET="$FIX/detached/root"; make_root "$REPO" "$DET" "$BIN"
git -C "$DET/trinitycore" checkout -q --detach
run wsh "$DET" status
check "status <detached HEAD> -> exit 0" "$RC" "0"
has   "399: status names a detached HEAD" "$OUT" "HEAD        : <SHA> (detached)"
hasnt "399: status never prints an empty branch" "$OUT" "HEAD        : <SHA> ()"
run wsh "$DET" finish
check "finish <detached HEAD> -> exit 0" "$RC" "0"
has   "399: finish says it is on a detached HEAD" "$OUT" "Already on detached HEAD"
check "399: finish leaves the detached HEAD in place" "$(git -C "$DET/trinitycore" symbolic-ref -q --short HEAD >/dev/null 2>&1 && echo branch || echo detached)" "detached"
run wsh "$DET" start
check "start <detached HEAD> -> exit 0" "$RC" "0"
has   "399: start attaches the existing branch from a detached HEAD" "$OUT" "Attached to existing 'bots'"
check "399: start put HEAD back on bots" "$(git -C "$DET/trinitycore" symbolic-ref --short HEAD)" "bots"

echo "================ tripwire: the real repos were never touched ================"
check "the real repo's refs/HEAD/status are unchanged" "$(snap_repo "$REAL_ROOT")" "$REAL_BEFORE"
check "the real trinitycore clone is unchanged" "$(snap_repo "$REAL_ROOT/trinitycore")" "$TC_BEFORE"

echo
echo "=== $pass passed, $fail failed ==="
[ "$fail" = 0 ] || exit 1
