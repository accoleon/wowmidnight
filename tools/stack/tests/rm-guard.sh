#!/usr/bin/env bash
#
# rm-guard.sh - `stack.sh rm` refusing to destroy uncommitted work (the "commit before you reap" trap in
# docs/traps.md, T10). `rm` deletes the worktree and, since 2026-10-01, keeps no log archive, so a dirty
# worktree is destroyed without a trace; the branch is kept, but that work never reached it.
#
# No daemon, no containers, no network: a fake `docker` (exit 0) stands in, and the whole stack root is
# a scratch copy - stack.sh derives ROOT from its own path, so copying it into a temp root and
# symlinking the real `tools/` runs the *working-tree* stack.sh against a throwaway `stacks/active/`.
# The git repos the guard inspects are real (that is the point: `git status --porcelain` decides).
#
# Usage: tools/stack/tests/rm-guard.sh
#
# shellcheck disable=SC2015,SC2329  # fail() exits, so `A && B || fail` cannot run it after a passing A && B; run_sections invokes the functions
set -euo pipefail
export COMPILER=true   # no compile service

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

# shellcheck source=tools/tests/sections.sh
source "$REAL/tools/tests/sections.sh"

section_begin() { # a scratch stack root of the section's own
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
cat > "$TMP/bin/docker" <<'FAKE'
#!/usr/bin/env bash
# Every docker call the teardown makes is a no-op: the guard under test is decided before any call.
exit 0
FAKE
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"

# The merge queue's rows come from a fake roadmap CLI (`queue status --all --json` prints $ROWS), and the landing lock
# is a scratch file: the sweep and `rm` never read the real queue or the real lock.
ROWS="$TMP/rows.json"; echo '[]' > "$ROWS"
cat > "$TMP/bin/roadmap-fake" <<'FAKE'
#!/usr/bin/env bash
if [ "${1:-}" = ids ]; then   # `ids --part all`: $LIFE holds the rows; a file saying FAIL is an unreadable roadmap
    [ -f "$LIFE" ] && ! grep -q '^FAIL' "$LIFE" || exit 1
    cat "$LIFE"; exit 0
fi
[ "${1:-}" = queue ] && [ "${2:-}" = status ] || exit 2
cat "$ROWS"
FAKE
chmod +x "$TMP/bin/roadmap-fake"
LIFE="$TMP/life.tsv"
export ROWS LIFE WOW_ROADMAP_CMD="$TMP/bin/roadmap-fake"
export WOW_LANDING_LOCK="$TMP/locks/landing.lock"
mkdir -p "$TMP/locks"
LOCKPID=""
lock_hold() { # a landing holds the lock until lock_free
    printf '4242\tqueue drain\t2026-01-01T00:00:00Z\n' > "$WOW_LANDING_LOCK.holder"
    flock "$WOW_LANDING_LOCK" sleep 120 >/dev/null 2>&1 & LOCKPID=$!
    sleep 0.3
}
lock_free() { [ -z "$LOCKPID" ] || { pkill -P "$LOCKPID" 2>/dev/null || true; kill "$LOCKPID" 2>/dev/null || true; wait "$LOCKPID" 2>/dev/null || true; LOCKPID=""; }; }
trap 'lock_free; rm -rf "$TMP"' EXIT

mkdir -p "$TMP/repo/stacks/active" "$TMP/repo/trinitycore"
cp "$REAL/stack.sh" "$TMP/repo/stack.sh"
ln -s "$REAL/tools" "$TMP/repo/tools"
git -C "$TMP/repo/trinitycore" init -q -b bots
git -C "$TMP/repo/trinitycore" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
}
section_end() { printf '%d assertions passed\n' "$pass"; }

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

mkprobe() { # mkprobe <name> <clean|dirty>
    local n="$1" mode="$2"
    mkdir -p "$TMP/repo/stacks/active/$n/tree"
    git -C "$TMP/repo/stacks/active/$n/tree" init -q -b "rmguard-$n"
    printf 'X=1\n' > "$TMP/repo/stacks/active/$n/.env"
    printf 'probe\n' > "$TMP/repo/stacks/active/$n/README.md"
    [ "$mode" = dirty ] && printf 'x\n' > "$TMP/repo/stacks/active/$n/tree/new-file"
    return 0
}

mkheld() { # mkheld <name> <landed|unlanded> - a just-created held stack on slice/<name>
    local n="$1" t="$TMP/repo/stacks/active/$1/tree"
    mkprobe "$n" clean
    git -C "$t" checkout -q -b bots
    git -C "$t" -c user.email=t@t -c user.name=t commit -q --allow-empty -m base
    git -C "$t" checkout -q -b "slice/$n"
    if [ "$2" = landed ]; then
        printf 'a\n' > "$t/f"; git -C "$t" add f
        git -C "$t" -c user.email=t@t -c user.name=t commit -q -m work
        git -C "$t" checkout -q bots; git -C "$t" -c user.email=t@t -c user.name=t cherry-pick "slice/$n" >/dev/null; git -C "$t" checkout -q "slice/$n"
    else
        printf 'b\n' > "$t/g"; git -C "$t" add g
        git -C "$t" -c user.email=t@t -c user.name=t commit -q -m unlanded
    fi
    printf 'created at %s.\n' "$(date -Is)" > "$TMP/repo/stacks/active/$n/README.md"
    printf '%s\nitem 0: probe\n' "$(date -Is)" > "$TMP/repo/stacks/active/$n/.hold"
}
held_item() { # held_item <name> <landed|unlanded> <reason> - mkheld, then the reason and a promoted revision holding the commit
    local n="$1" t="$TMP/repo/stacks/active/$1/tree"
    mkheld "$n" "$2"
    # replay the commit onto bots with another committer date: a different commit with the same patch-id, so the
    # branch is not an ancestor of the promoted revision
    git -C "$t" checkout -q bots; git -C "$t" reset -q --hard bots~1
    GIT_COMMITTER_DATE="2000-01-01T00:00:00" git -C "$t" -c user.email=t@t -c user.name=t cherry-pick "slice/$n" >/dev/null
    git -C "$t" checkout -q "slice/$n"
    printf '%s\n%s\n' "$(date -Is)" "$3" > "$TMP/repo/stacks/active/$n/.hold"
    git -C "$t" update-ref refs/promoted/bots "$(git -C "$t" rev-parse bots)"
}
sweep_other() { out="$("$TMP/repo/stack.sh" rm --stale 2 2>&1)" || true; }

t_rm() {
# 1. a dirty worktree: rm refuses, and nothing is torn down
mkprobe p1 dirty
set +e; out="$("$TMP/repo/stack.sh" rm p1 2>&1)"; rc=$?; set -e
[ "$rc" != 0 ] || fail "dirty rm exited 0 (should refuse)"
printf '%s' "$out" | grep -q "uncommitted work" || fail "dirty rm did not explain why: $out"
[ -d "$TMP/repo/stacks/active/p1/tree" ] || fail "dirty rm deleted the worktree anyway"
ok "rm refuses a dirty worktree and keeps it"

# 2. --force reaps it anyway
set +e; out="$("$TMP/repo/stack.sh" rm --force p1 2>&1)"; rc=$?; set -e
[ "$rc" = 0 ] || fail "--force rm exited $rc: $out"
[ -d "$TMP/repo/stacks/active/p1" ] && fail "--force left the stack"
ok "--force reaps a dirty worktree"

# 3. a clean worktree reaps as before (no over-refusal)
mkprobe p2 clean
git -C "$TMP/repo/stacks/active/p2/tree" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
set +e; out="$("$TMP/repo/stack.sh" rm p2 2>&1)"; rc=$?; set -e
[ "$rc" = 0 ] || fail "clean rm exited $rc: $out"
[ -d "$TMP/repo/stacks/active/p2" ] && fail "clean rm left the stack"
ok "rm reaps a clean worktree"

# 4. the stale sweep keeps a dirty stack instead of destroying it
mkprobe p3 dirty
printf 'created at 2020-01-01T00:00:00+00:00.\n' > "$TMP/repo/stacks/active/p3/README.md"
set +e; out="$("$TMP/repo/stack.sh" rm --stale 1 2>&1)"; rc=$?; set -e
printf '%s' "$out" | grep -q "keeping 'p3'" || fail "stale sweep did not keep dirty p3: $out"
[ -d "$TMP/repo/stacks/active/p3" ] || fail "stale sweep reaped dirty p3"
ok "stale sweep keeps a stack with uncommitted work"

# 5. ... and still reaps a clean stale stack (the sweep's purpose is intact)
mkprobe p4 clean
printf 'created at 2020-01-01T00:00:00+00:00.\n' > "$TMP/repo/stacks/active/p4/README.md"
set +e; out="$("$TMP/repo/stack.sh" rm --stale 1 2>&1)"; rc=$?; set -e
[ -d "$TMP/repo/stacks/active/p4" ] && fail "stale sweep left the clean stale stack"
ok "stale sweep reaps a clean stale stack"

# 5b. a stale stack released within the window is kept (item 571: release + the session sweep reaped it)
mkprobe p7 clean
printf 'created at 2020-01-01T00:00:00+00:00.\n' > "$TMP/repo/stacks/active/p7/README.md"
printf 'item 571\n' > "$TMP/repo/stacks/active/p7/.hold"
"$TMP/repo/stack.sh" release p7 > /dev/null 2>&1 || fail "release p7 failed"
set +e; out="$("$TMP/repo/stack.sh" rm --stale 1 2>&1)"; rc=$?; set -e
[ -d "$TMP/repo/stacks/active/p7" ] || fail "stale sweep reaped a just-released stack: $out"
printf '%s' "$out" | grep -q "released [0-9]*m ago" || fail "sweep did not say why it kept p7: $out"
printf '2020-01-01T00:00:00+00:00\n' > "$TMP/repo/stacks/active/p7/.released"
set +e; out="$("$TMP/repo/stack.sh" rm --stale 1 2>&1)"; rc=$?; set -e
[ -d "$TMP/repo/stacks/active/p7" ] && fail "stale sweep kept a stack released long ago"
ok "stale sweep keeps a just-released stack, reaps an old release"
}

t_held() {
# 5c. a young held stack is reaped once its branch is in `bots` (landed), and kept while it is not
mkheld p8 landed
mkheld p9 unlanded
printf '[{"id":1,"num":8,"branch":"slice/p8","state":"landed"}]\n' > "$ROWS"
set +e; out="$("$TMP/repo/stack.sh" rm --stale 2 2>&1)"; rc=$?; set -e
[ -d "$TMP/repo/stacks/active/p8" ] && fail "sweep left a young held stack whose branch landed: $out"
[ -d "$TMP/repo/stacks/active/p9" ] || fail "sweep reaped a young held stack whose branch has not landed: $out"
rm -rf "$TMP/repo/stacks/active/p9"
ok "sweep reaps a landed held stack at any age, keeps an un-landed young one"

# 5d. item 1146: a held stack whose commits are in `bots` is kept while a landing holds the lock, while the
# queue's latest row is not `landed`, and reaped when the row says landed (or the branch is in the promoted ref)
mkheld p10 landed
T10="$TMP/repo/stacks/active/p10/tree"
git -C "$T10" update-ref refs/promoted/bots "$(git -C "$T10" rev-parse bots~1)"
printf '[{"id":1,"num":10,"branch":"slice/p10","state":"landed"}]\n' > "$ROWS"
lock_hold
set +e; out="$("$TMP/repo/stack.sh" rm --stale 2 2>&1)"; rc=$?; set -e
lock_free
[ -d "$TMP/repo/stacks/active/p10" ] || fail "sweep reaped a held stack while the landing lock was held: $out"
printf '%s' "$out" | grep -q "sweep skipped: a landing is in progress (held by pid 4242: queue drain" || fail "sweep did not name the holder: $out"
printf '[{"id":1,"num":10,"branch":"slice/p10","state":"landed"},{"id":2,"num":10,"branch":"slice/p10","state":"failed"}]\n' > "$ROWS"
out="$("$TMP/repo/stack.sh" rm --stale 2 2>&1)" || true
[ -d "$TMP/repo/stacks/active/p10" ] || fail "sweep reaped a held stack whose latest queue row is failed"
printf 'not json' > "$ROWS"
out="$("$TMP/repo/stack.sh" rm --stale 2 2>&1)" || true
[ -d "$TMP/repo/stacks/active/p10" ] || fail "sweep reaped a held stack when the queue rows were unreadable"
printf '[{"id":1,"num":10,"branch":"slice/p10","state":"landed"},{"id":2,"num":10,"branch":"slice/p10","state":"failed"},{"id":3,"num":10,"branch":"slice/p10","state":"landed"}]\n' > "$ROWS"
out="$("$TMP/repo/stack.sh" rm --stale 2 2>&1)" || true
[ -d "$TMP/repo/stacks/active/p10" ] && fail "sweep kept a held stack whose latest queue row is landed: $out"
mkheld p11 unlanded
git -C "$TMP/repo/stacks/active/p11/tree" update-ref refs/promoted/bots "slice/p11"
echo '[]' > "$ROWS"
out="$("$TMP/repo/stack.sh" rm --stale 2 2>&1)" || true
[ -d "$TMP/repo/stacks/active/p11" ] && fail "sweep kept a held stack whose branch is an ancestor of the promoted revision"
ok "held-stack sweep: kept while the lock is held and unless the queue row is landed; promoted ancestry reaps"
}

t_held_other_branch() {
# 5f. a held stack whose item landed through another branch: the hold reason names `item N`, the roadmap lists N
# as verified, and every commit of the branch is in the promoted revision
# by patch-id (at least one commit of its own). Kept otherwise.
echo '[{"id":1,"num":77,"branch":"slice/other","state":"landed"},{"id":2,"num":77,"branch":"slice/q1","state":"blocked"}]' > "$ROWS"
printf '77\tverified\tP1\n' > "$LIFE"
held_item q1 landed "item 77: held for review"
sweep_other
[ -d "$TMP/repo/stacks/active/q1" ] && fail "sweep kept a held stack whose item is verified and commits are promoted: $out"
printf '%s' "$out" | grep -q "item 77 is verified and its commits are in the promoted revision" || fail "reap message names no proof: $out"
echo '[]' > "$ROWS"
printf '77\tverified\tP1\n' > "$LIFE"
held_item q2 landed "item 77: held for review"
sweep_other
[ -d "$TMP/repo/stacks/active/q2" ] && fail "sweep kept a held stack with no queue row of its own: $out"
held_item q3 landed "item 77: held for review"
t3="$TMP/repo/stacks/active/q3/tree"
printf 'x\n' > "$t3/extra"; git -C "$t3" add extra; git -C "$t3" -c user.email=t@t -c user.name=t commit -q -m extra
sweep_other
[ -d "$TMP/repo/stacks/active/q3" ] || fail "sweep reaped a held stack with an un-landed extra commit: $out"
rm -rf "$TMP/repo/stacks/active/q3"
for lc in open in-progress delivered; do
    printf '77\t%s\tP1\n' "$lc" > "$LIFE"
    held_item q4 landed "item 77: held for review"
    sweep_other
    [ -d "$TMP/repo/stacks/active/q4" ] && fail "sweep kept a held stack with promoted commits whose item is $lc: $out"
done
printf '77\tauto-verify-failed\tP1\n' > "$LIFE"
held_item q4 landed "item 77: held for review"
sweep_other
[ -d "$TMP/repo/stacks/active/q4" ] || fail "sweep reaped a held stack whose item failed its verification: $out"
rm -rf "$TMP/repo/stacks/active/q4"
printf '77\tverified\tP1\n' > "$LIFE"
held_item q5 landed "held for review"
sweep_other
[ -d "$TMP/repo/stacks/active/q5" ] || fail "sweep reaped a held stack with no item in the hold reason: $out"
printf 'FAIL\n' > "$LIFE"
held_item q6 landed "item 77: held for review"
sweep_other
[ -d "$TMP/repo/stacks/active/q6" ] || fail "sweep reaped a held stack when the roadmap was unreadable: $out"
rm -rf "$TMP/repo/stacks/active/q4" "$TMP/repo/stacks/active/q5" "$TMP/repo/stacks/active/q6"
# a held branch with no commit of its own (at the bots tip, no promoted revision) stays held
printf '77\tverified\tP1\n' > "$LIFE"
mkheld q7 landed
t7="$TMP/repo/stacks/active/q7/tree"
git -C "$t7" checkout -q -B "slice/q7" bots
printf '%s\nitem 77: diagnostic\n' "$(date -Is)" > "$TMP/repo/stacks/active/q7/.hold"
sweep_other
[ -d "$TMP/repo/stacks/active/q7" ] || fail "sweep reaped a held branch with no commit of its own: $out"
rm -rf "$TMP/repo/stacks/active/q7"
ok "held-stack sweep: an item landed through another branch reaps, open or finished; extra commit, auto-verify-failed, no item, unreadable roadmap, empty branch keep"
}

t_squashed() {
# 5g. a held stack whose tip a promoted commit names in a Squashed-Slice trailer is reaped; one that moved on is kept
echo '[]' > "$ROWS"
for n in s1 s2; do
    mkheld "$n" unlanded
    ts="$TMP/repo/stacks/active/$n/tree"
    git -C "$ts" checkout -q bots
    git -C "$ts" -c user.email=t@t -c user.name=t commit -q --allow-empty -m squash -m "Squashed-Slice: slice/$n $(git -C "$ts" rev-parse "slice/$n")"
    git -C "$ts" update-ref refs/promoted/bots bots
    git -C "$ts" checkout -q "slice/$n"
    [ "$n" = s1 ] || git -C "$ts" -c user.email=t@t -c user.name=t commit -q --allow-empty -m later
done
sweep_other
[ -d "$TMP/repo/stacks/active/s1" ] && fail "sweep kept a held stack whose tip was squashed into the promoted revision: $out"
[ -d "$TMP/repo/stacks/active/s2" ] || fail "sweep reaped a held stack with work after its squash: $out"
rm -rf "$TMP/repo/stacks/active/s2"
ok "held-stack sweep: a squashed and promoted tip reaps, later work keeps"

# 5h. a directory with nothing but an old `build` is removed; a young one, and one with other files, stay
for n in b1 b2 b3; do mkdir -p "$TMP/repo/stacks/active/$n/build/x"; done
touch "$TMP/repo/stacks/active/b3/notes"
find "$TMP/repo/stacks/active/b1" "$TMP/repo/stacks/active/b3" -exec touch -d '5 hours ago' {} +
sweep_other
[ -d "$TMP/repo/stacks/active/b1" ] && fail "sweep kept an old build leftover: $out"
{ [ -d "$TMP/repo/stacks/active/b2" ] && [ -d "$TMP/repo/stacks/active/b3" ]; } || fail "sweep removed a young or non-build directory: $out"
rm -rf "$TMP/repo/stacks/active/b2" "$TMP/repo/stacks/active/b3"
ok "stale sweep removes an old build leftover only"
}

t_squash_steps_and_unheld() {
# 5i. an earlier step of a squashed slice is landed: directly, and through a slice that was itself squashed. A branch
# with one more commit is not.
g() { git -C "$ts" -c user.email=t@t -c user.name=t "$@"; }
echo '[]' > "$ROWS"
for n in e1 e2 e3; do
    mkheld "$n" unlanded
    ts="$TMP/repo/stacks/active/$n/tree"
    g checkout -q -b later; g commit -q --allow-empty -m next
    if [ "$n" = e2 ]; then   # `later` goes into `outer` as a squash, and only `outer` is named by the promoted revision
        g checkout -q -b outer bots
        g commit -q --allow-empty -m inner -m "Squashed-Slice: slice/later $(g rev-parse later)"
    fi
    last="$(g rev-parse HEAD)"
    g checkout -q bots; g commit -q --allow-empty -m squash -m "Squashed-Slice: slice/last $last"
    g update-ref refs/promoted/bots bots
    g checkout -q "slice/$n"
    [ "$n" != e3 ] || g commit -q --allow-empty -m own
done
sweep_other
[ -d "$TMP/repo/stacks/active/e1" ] && fail "sweep kept an earlier step of a squashed slice: $out"
[ -d "$TMP/repo/stacks/active/e2" ] && fail "sweep kept an earlier step of a slice squashed twice over: $out"
[ -d "$TMP/repo/stacks/active/e3" ] || fail "sweep reaped a held stack with a commit no squash took: $out"
rm -rf "$TMP/repo/stacks/active/e3"
ok "held-stack sweep: an earlier step of a squashed slice reaps, a commit of its own keeps"

# 5j. a young stack nobody holds: reaped when the queue landed its exact tip, kept when the tip moved on, the row is
# not `landed`, the worktree is dirty, the worldserver runs, or the branch has no commit of its own
rows=""
for n in u1 u2 u3 u4 u5 u6; do
    mkheld "$n" landed; rm "$TMP/repo/stacks/active/$n/.hold"
    ts="$TMP/repo/stacks/active/$n/tree"
    g commit -q --amend -m "work $n"   # the replayed copy on bots has another sha
    [ "$n" != u6 ] || g reset -q --hard bots
    g update-ref refs/promoted/bots bots
    st=landed; [ "$n" != u3 ] || st=failed
    rows+="${rows:+,}{\"id\":1,\"num\":1,\"branch\":\"slice/$n\",\"sha\":\"$(g rev-parse HEAD)\",\"state\":\"$st\"}"
    [ "$n" != u2 ] || g commit -q --allow-empty -m later
    [ "$n" != u4 ] || touch "$ts/uncommitted"
done
echo "[$rows]" > "$ROWS"
cat > "$TMP/bin/docker" <<'FAKE'
#!/usr/bin/env bash
case "$*" in "inspect -f {{.State.Running}} wow-u5-worldserver") echo true ;; esac
exit 0
FAKE
sweep_other
[ -d "$TMP/repo/stacks/active/u1" ] && fail "sweep kept an unheld stack whose tip the queue landed: $out"
for n in u2 u3 u4 u5 u6; do [ -d "$TMP/repo/stacks/active/$n" ] || fail "sweep reaped the unheld stack $n: $out"; done
ok "unheld-stack sweep: the queue's landed tip reaps; moved, failed, dirty, running, empty keep"

# 5k. a comparison that cannot be read proves nothing
mkheld k1 landed
printf '[{"id":1,"num":1,"branch":"slice/k1","state":"landed"}]\n' > "$ROWS"
printf '#!/usr/bin/env bash\nexit 1\n' > "$TMP/bin/bun"; chmod +x "$TMP/bin/bun"
sweep_other
rm "$TMP/bin/bun"
[ -d "$TMP/repo/stacks/active/k1" ] || fail "sweep reaped a held stack whose commits could not be compared: $out"
ok "held-stack sweep: an unreadable comparison keeps"
}

t_landing_lock_and_reset_db() {
# 5e. `rm` keeps an in-bots branch while the landing lock is held; --drop-branch still drops; a free lock deletes
mkslicetree() { # mkslicetree <name> - a worktree of the real TrinityCore repo on slice/<name>, its commit cherry-picked into bots
    local n="$1" t="$TMP/repo/stacks/active/$1/tree"
    mkdir -p "$TMP/repo/stacks/active/$n"
    printf 'X=1\n' > "$TMP/repo/stacks/active/$n/.env"; printf 'probe\n' > "$TMP/repo/stacks/active/$n/README.md"
    git -C "$TMP/repo/trinitycore" worktree add -q "$t" -b "slice/$n" bots
    printf '%s\n' "$n" > "$t/$n.txt"; git -C "$t" add "$n.txt"
    git -C "$t" -c user.email=t@t -c user.name=t commit -q -m "work $n"
    git -C "$TMP/repo/trinitycore" -c user.email=t@t -c user.name=t cherry-pick "slice/$n" >/dev/null
}
mkslicetree r1; mkslicetree r2; mkslicetree r3
lock_hold
out="$("$TMP/repo/stack.sh" rm r1 2>&1)" || fail "rm r1 during a landing failed: $out"
git -C "$TMP/repo/trinitycore" show-ref --verify --quiet refs/heads/slice/r1 || fail "rm deleted an in-bots branch while the landing lock was held"
printf '%s' "$out" | grep -q "kept (in bots, but a landing is in progress" || fail "rm did not say why it kept the branch: $out"
"$TMP/repo/stack.sh" rm --drop-branch r2 > /dev/null 2>&1 || fail "rm --drop-branch r2 failed"
git -C "$TMP/repo/trinitycore" show-ref --verify --quiet refs/heads/slice/r2 && fail "--drop-branch kept the branch during a landing"
lock_free
"$TMP/repo/stack.sh" rm r3 > /dev/null 2>&1 || fail "rm r3 failed"
git -C "$TMP/repo/trinitycore" show-ref --verify --quiet refs/heads/slice/r3 && fail "rm kept an in-bots branch with a free lock"
ok "rm keeps an in-bots branch while the landing lock is held, --drop-branch drops, a free lock deletes it"

# 6. `rm --all` skips a dirty stack and still reaps the clean ones
mkprobe p5 dirty
mkprobe p6 clean
set +e; out="$("$TMP/repo/stack.sh" rm --all 2>&1)"; rc=$?; set -e
[ "$rc" = 0 ] || fail "rm --all exited $rc: $out"
[ -d "$TMP/repo/stacks/active/p5" ] || fail "rm --all reaped the dirty stack"
[ -d "$TMP/repo/stacks/active/p6" ] && fail "rm --all left the clean stack"
ok "rm --all keeps a dirty stack and reaps the clean one"

# reset-db: the datadir is replaced by the template's and the event archive goes; the build directory stays.
# It refuses the live stack and a slice that `mplus-run play` or `dev-loop.sh` is working on.
mkdir -p "$TMP/repo/stacks/db-template/mysql"
echo template > "$TMP/repo/stacks/db-template/mysql/data"
mkprobe r1 clean
R1="$TMP/repo/stacks/active/r1"
printf 'STACK_NAME=r1\nCLIENT_ACCOUNT_ID=7\n' > "$R1/.env"
mkdir -p "$R1/build" "$R1/mysql" "$R1/logs/worldserver"
echo object > "$R1/build/obj"
echo played > "$R1/mysql/data"; echo stale > "$R1/mysql/extra"
touch "$R1/logs/worldserver/bots-events.sqlite"{,-wal,-shm}
for tool in 'dev-loop.sh --stack r1' 'mplus-run play r1'; do
    read -ra argv <<<"$tool"
    printf 'sleep 60\n' > "$TMP/bin/${argv[0]}"
    bash "$TMP/bin/${argv[0]}" "${argv[@]:1}" >/dev/null 2>&1 & busy=$!
    sleep 0.2
    set +e; out="$("$TMP/repo/stack.sh" reset-db r1 2>&1)"; rc=$?; set -e
    pkill -P "$busy" 2>/dev/null || true; kill "$busy" 2>/dev/null || true; wait "$busy" 2>/dev/null || true
    [ "$rc" != 0 ] && [ "$(cat "$R1/mysql/data")" = played ] || fail "reset-db ran beside '$tool': $out"
    printf '%s' "$out" | grep -q "in use" || fail "reset-db did not say why it refused '$tool': $out"
done
ok "reset-db refuses a slice in use"
set +e; out="$("$TMP/repo/stack.sh" reset-db wowmidnight 2>&1)"; rc=$?; set -e
[ "$rc" != 0 ] && printf '%s' "$out" | grep -q "never on the live stack" || fail "reset-db took the live stack: $out"
ok "reset-db refuses the live stack"
set +e; out="$("$TMP/repo/stack.sh" reset-db r1 2>&1)"; rc=$?; set -e
[ "$rc" = 0 ] || fail "reset-db exited $rc: $out"
[ "$(cat "$R1/build/obj")" = object ] && [ -d "$R1/tree/.git" ] || fail "reset-db touched the build directory or the tree"
[ "$(cat "$R1/mysql/data")" = template ] && [ ! -e "$R1/mysql/extra" ] && [ ! -e "$R1/mysql.new" ] || fail "reset-db did not replace the datadir: $out"
compgen -G "$R1/logs/worldserver/bots-events.sqlite*" >/dev/null && fail "reset-db kept the event archive"
[ -e "$R1/.fresh-db" ] && ! grep -q CLIENT_ACCOUNT_ID "$R1/.env" || fail "reset-db left no work for up"
ok "reset-db replaces the datadir and the event archive, keeps the build directory"
}

run_sections t_rm t_held t_held_other_branch t_squashed t_squash_steps_and_unheld t_landing_lock_and_reset_db
