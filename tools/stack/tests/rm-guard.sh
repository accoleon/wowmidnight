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
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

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

mkdir -p "$TMP/repo/stacks/active" "$TMP/repo/trinitycore"
cp "$REAL/stack.sh" "$TMP/repo/stack.sh"
ln -s "$REAL/tools" "$TMP/repo/tools"
git -C "$TMP/repo/trinitycore" init -q -b bots
git -C "$TMP/repo/trinitycore" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init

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

# 6. `rm --all` skips a dirty stack and still reaps the clean ones
mkprobe p5 dirty
mkprobe p6 clean
set +e; out="$("$TMP/repo/stack.sh" rm --all 2>&1)"; rc=$?; set -e
[ "$rc" = 0 ] || fail "rm --all exited $rc: $out"
[ -d "$TMP/repo/stacks/active/p5" ] || fail "rm --all reaped the dirty stack"
[ -d "$TMP/repo/stacks/active/p6" ] && fail "rm --all left the clean stack"
ok "rm --all keeps a dirty stack and reaps the clean one"

printf '\n%d assertions passed\n' "$pass"
