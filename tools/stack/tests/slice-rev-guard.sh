#!/usr/bin/env bash
#
# slice-rev-guard.sh - `stack.sh rev` (and `up`, which runs the same check) refusing a stack whose
# RUNNING worldserver is not its tree's HEAD: trap `slice-stale-seeded-build`, docs/traps.md ->
# "Container, stack and agent lifecycle".
#
# `stack.sh new` seeds a slice's build/deploy dir from the HOST build on purpose - a slice starts in
# seconds instead of paying a ~40-minute build - so a slice whose tree is AHEAD boots other code and
# nothing looks wrong: the worldserver boots, the mounted SQL applies, characters work, and the
# feature the slice is about is simply absent. Item 357's phase 3 drove the pre-port binary
# `be69c5135cc6` for 19 minutes and blamed the empty hotfix tables for the missing archaeology block.
#
# No daemon, no containers, no network and no build: a fake `docker` answers the one call the guard
# makes (`exec <ctr> /usr/local/bin/worldserver --version`) from FAKE_REV, and the stack root is a
# scratch copy - stack.sh derives ROOT from its own path, so copying it into a temp root and
# symlinking the real `tools/` runs the *working-tree* stack.sh against a throwaway `stacks/active/`.
# The worktree is a real git repo (the point: `rev` compares the banner's rev with a real HEAD).
#
# Usage: tools/stack/tests/slice-rev-guard.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
cat > "$TMP/bin/docker" <<'FAKE'
#!/usr/bin/env bash
# exec <container> /usr/local/bin/worldserver --version
if [ "${1:-}" = exec ] && [ "${3:-}" = /usr/local/bin/worldserver ]; then
    # An empty FAKE_REV is the "container will not answer" shape (a down or still-loading server).
    [ -n "${FAKE_REV:-}" ] || exit 1
    printf 'TrinityCore rev. %s 2026-10-07 07:59:04 -0700 (slice/probe branch) (Linux, x86_64, Release, Static)\n' "$FAKE_REV"
    exit 0
fi
exit 0
FAKE
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"

mkdir -p "$TMP/repo/stacks/active"
cp "$REAL/stack.sh" "$TMP/repo/stack.sh"
ln -s "$REAL/tools" "$TMP/repo/tools"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

# A stack whose tree is a real git worktree at a known commit.
mkdir -p "$TMP/repo/stacks/active/p1/tree"
printf 'STACK_NAME=p1\n' > "$TMP/repo/stacks/active/p1/.env"
git -C "$TMP/repo/stacks/active/p1/tree" init -q -b probe
git -C "$TMP/repo/stacks/active/p1/tree" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
HEAD_REV="$(git -C "$TMP/repo/stacks/active/p1/tree" rev-parse HEAD | cut -c1-12)"
[ "${#HEAD_REV}" = 12 ] || fail "could not read a 12-char HEAD ($HEAD_REV)"

run() { # run <FAKE_REV> -> sets OUT and RC
    set +e; OUT="$(FAKE_REV="$1" "$TMP/repo/stack.sh" rev p1 2>&1)"; RC=$?; set -e
}

# 1. the running binary IS the tree's HEAD -> the guard passes and says so
run "$HEAD_REV"
[ "$RC" = 0 ] || fail "a matching rev exited $RC: $OUT"
printf '%s' "$OUT" | grep -q "rev ok: p1 runs $HEAD_REV" || fail "no verdict line: $OUT"
ok "a binary at the tree's HEAD passes"

# 2. the seeded HOST build (a different revision) -> refuses, and names both revs and the remedy
run be69c5135cc6
[ "$RC" != 0 ] || fail "a stale binary exited 0 (the whole point is to refuse it): $OUT"
printf '%s' "$OUT" | grep -q "runs be69c5135cc6 but its tree is $HEAD_REV" || fail "did not name both revs: $OUT"
printf '%s' "$OUT" | grep -q "dev-loop.sh --stack p1" || fail "did not name the remedy: $OUT"
printf '%s' "$OUT" | grep -q "seeded from the HOST build" || fail "did not name the cause: $OUT"
ok "the seeded host build is refused, with both revs and the remedy"

# 3. the FULL-length rev: cmake records 40 hex chars, the banner prints them - a naive equality of
#    "the tree's 12 chars" against a 40-char banner would refuse a correct stack.
run "$(git -C "$TMP/repo/stacks/active/p1/tree" rev-parse HEAD)"
[ "$RC" = 0 ] || fail "a 40-char banner rev exited $RC (truncation regression): $OUT"
ok "a full-length banner rev still matches the 12-char HEAD"

# 3b. a build from a dirty tree prints the rev with a `+`: a matching one passes and says so, with the
#     rev as reported; a mismatching one is refused.
run "${HEAD_REV}+"
[ "$RC" = 0 ] || fail "a matching dirty build exited $RC: $OUT"
printf '%s' "$OUT" | grep -q "rev ok: p1 runs ${HEAD_REV}+ (its tree HEAD, built from uncommitted changes)" || fail "no dirty verdict line: $OUT"
ok "a matching dirty-tree build passes and prints the rev with +"
run "be69c5135cc6+"
[ "$RC" != 0 ] || fail "a mismatching dirty build exited 0: $OUT"
printf '%s' "$OUT" | grep -q "runs be69c5135cc6+ but its tree is $HEAD_REV" || fail "did not name both revs: $OUT"
ok "a mismatching dirty-tree build is refused"

# 4. a worldserver that will not answer -> a distinct error, not a false PASS
run ""
[ "$RC" != 0 ] || fail "an unreadable rev exited 0: $OUT"
printf '%s' "$OUT" | grep -q "cannot read the running worldserver's revision" || fail "wrong error: $OUT"
ok "an unreadable running rev is an error, never a pass"

# 5. a stack with no worktree -> an error that names what it could not read
mkdir -p "$TMP/repo/stacks/active/p2"
printf 'STACK_NAME=p2\n' > "$TMP/repo/stacks/active/p2/.env"
set +e; OUT="$(FAKE_REV="$HEAD_REV" "$TMP/repo/stack.sh" rev p2 2>&1)"; RC=$?; set -e
[ "$RC" != 0 ] || fail "a stack with no tree exited 0: $OUT"
printf '%s' "$OUT" | grep -q "cannot read the tree revision" || fail "wrong error: $OUT"
ok "a stack with no worktree is an error, not a pass"

# 6. warn_slice_rev - the two entry points that cannot refuse (`new`, `client.sh launch`) - never
#    fails, in either verdict. It is the fail-open half of the same comparison, so a non-zero here
#    would abort a launch or a standup that is supposed to only print a warning.
for rev in "$HEAD_REV" be69c5135cc6; do
    set +e
    OUT="$(ROOT="$TMP/repo" STACKS="$TMP/repo/stacks" ACTIVE="$TMP/repo/stacks/active" \
           bash -c "source '$REAL/tools/stack/lib.sh'; FAKE_REV=$rev warn_slice_rev p1" 2>&1)"
    RC=$?; set -e
    [ "$RC" = 0 ] || fail "warn_slice_rev exited $RC on rev '$rev': $OUT"
    if [ "$rev" = "$HEAD_REV" ]; then
        [ -z "$OUT" ] || fail "warn_slice_rev spoke on a matching rev: $OUT"
    else
        printf '%s' "$OUT" | grep -q "runs be69c5135cc6 but its tree is $HEAD_REV" || fail "the warning did not name both revs: $OUT"
    fi
done
ok "warn_slice_rev warns on a mismatch, stays silent on a match, and never fails"

printf '\nslice-rev-guard: %d assertions passed\n' "$pass"
