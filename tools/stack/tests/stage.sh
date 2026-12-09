#!/usr/bin/env bash
#
# stage.sh - `stack.sh stage` and the stage mount's env: the stage dir and STAGE_DIR appear for a slice
# created before the mount existed, the file is copied, `bots stage <file>` goes through observe console,
# the done line is waited for with one `observe wait`, the summary and the non-ok .out lines are printed,
# and the exit code follows failed/refused/timed out (0 clean, 1 otherwise, 2 usage).
# Fake `docker` and a fake `observe` in a scratch root; nothing touches a stack.
#
# Usage: tools/stack/tests/stage.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
printf '#!/usr/bin/env bash\nexit 0\n' > "$TMP/bin/docker"
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"

R="$TMP/repo"
mkdir -p "$R/stacks/active" "$R/tools/observe" "$R/tools/stack" "$R/trinitycore"
cp "$REAL/stack.sh" "$R/stack.sh"
for e in "$REAL"/tools/*; do
    b="$(basename "$e")"
    case "$b" in stack|observe) ;; *) ln -s "$e" "$R/tools/$b" ;; esac
done
for e in "$REAL"/tools/stack/*; do ln -s "$e" "$R/tools/stack/$(basename "$e")"; done
# The fake observe: `console "bots stage F"` appends the done line (and a .out) to the slice's Bots.log
# per $FAKE_RESULT (clean|fail|none); `wait` honours --count against the done lines in that log.
cat > "$R/tools/observe/observe" <<'EOF'
#!/usr/bin/env bash
slice="$1"; op="$2"; shift 2
ld="$(dirname "$0")/../../stacks/active/$slice/logs/worldserver"
case "$op" in
console)
    echo "$*" >> "$ld/../../console.sent"
    f="${*#bots stage }"
    [ "${FAKE_RESULT:-clean}" = none ] && exit 0
    mkdir -p "$ld/stage"
    if [ "${FAKE_RESULT:-clean}" = fail ]; then
        printf 'L1 ok 3 .bots login A | ok\nL2 fail 5 .bots set A x | no\nL3 exists 1 .bots login B | there\nLlibrary/a.stage:4 ok 1 x | ok\nLlibrary/a.stage:5 fail 1 y | no\n' > "$ld/stage/$f.out"
        echo "Stage '$f' done: 3 lines, 1 ok, 1 failed, 0 refused, 0 timed out, 9 ms" >> "$ld/Bots.log"
    else
        printf 'L1 ok 3 .bots login A | ok\n' > "$ld/stage/$f.out"
        echo "Stage '$f' done: 1 lines, 1 ok, 0 failed, 0 refused, 0 timed out, 3 ms" >> "$ld/Bots.log"
    fi ;;
wait)
    while [ $# -gt 0 ]; do case "$1" in --grep) g="$2"; shift ;; --count) c="$2"; shift ;; esac; shift; done
    echo "wait: $g count=$c" >> "$ld/../../wait.args"
    n="$(grep -acE "$g" "$ld/Bots.log" 2>/dev/null || true)"
    [ "${n:-0}" -ge "$c" ] || { echo "timeout"; exit 1; }
    echo "matched"; grep -aE "$g" "$ld/Bots.log" | tail -1 ;;
esac
EOF
chmod +x "$R/tools/observe/observe"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

D="$R/stacks/active/s1"
mkdir -p "$D/logs/worldserver"
printf 'STACK_NAME=s1\n' > "$D/.env"
printf '# c\n.bots login A\n' > "$TMP/set1.stage"
S="$R/stack.sh"

# 1. clean run: copied, sent, summary printed, exit 0; the old .env gains STAGE_DIR and the dir exists
"$S" stage s1 "$TMP/set1.stage" > "$TMP/o1" 2>&1 || fail "clean run exited nonzero: $(cat "$TMP/o1")"
[ -f "$D/stage/set1.stage" ] || fail "file not copied"
grep -q "^bots stage set1.stage$" "$D/console.sent" || fail "console line: $(cat "$D/console.sent")"
grep -q "Stage 'set1.stage' done: 1 lines" "$TMP/o1" || fail "no summary: $(cat "$TMP/o1")"
grep -q 'L1 ok' "$TMP/o1" && fail "an ok line was printed"
grep -q '^STAGE_DIR=./stacks/active/s1/stage$' "$D/.env" || fail "STAGE_DIR missing from .env"
ok "clean run: copied, sent, summary, exit 0, env repaired"

# 2. a second run waits for the SECOND done line (count 2), not the first run's
"$S" stage s1 "$TMP/set1.stage" > "$TMP/o2" 2>&1 || fail "second run: $(cat "$TMP/o2")"
tail -1 "$D/wait.args" | grep -q 'count=2' || fail "wait args: $(cat "$D/wait.args")"
[ "$(grep -c '^STAGE_DIR=' "$D/.env")" = 1 ] || fail "STAGE_DIR duplicated"
ok "a repeat run counts the done lines already there"

# 3. failed line: exit 1, non-ok .out lines printed, exists/ok not
FAKE_RESULT=fail "$S" stage s1 "$TMP/set1.stage" > "$TMP/o3" 2>&1 && fail "failed run exited 0"
grep -q 'L2 fail' "$TMP/o3" || fail "fail line not printed: $(cat "$TMP/o3")"
grep -q 'L3 exists' "$TMP/o3" && fail "exists line printed"
grep -q 'Llibrary/a.stage:5 fail' "$TMP/o3" || fail "included-file fail line not printed: $(cat "$TMP/o3")"
grep -q 'Llibrary/a.stage:4 ok' "$TMP/o3" && fail "included-file ok line printed"
ok "failed line: exit 1 and listed (L<file>:<n> ids included)"

# 4. no done line: exit 1 (observe wait timed out)
FAKE_RESULT=none "$S" stage s1 "$TMP/set1.stage" --timeout 5 > "$TMP/o4" 2>&1 && fail "no done line exited 0"
ok "no done line: exit 1"

# 5. usage errors: exit 2
rc=0; "$S" stage s1 > /dev/null 2>&1 || rc=$?; [ "$rc" = 2 ] || fail "missing file arg rc=$rc"
rc=0; "$S" stage s1 "$TMP/nope" > /dev/null 2>&1 || rc=$?; [ "$rc" = 2 ] || fail "missing file rc=$rc"
rc=0; "$S" stage s1 "$TMP/set1.stage" --timeout x > /dev/null 2>&1 || rc=$?; [ "$rc" = 2 ] || fail "bad timeout rc=$rc"
rc=0; "$S" stage s1 "$TMP/set1.stage" --bogus > /dev/null 2>&1 || rc=$?; [ "$rc" = 2 ] || fail "bad flag rc=$rc"
ok "usage errors exit 2"

# 5b. stage-library: absent -> no library dir; present -> a current copy, stale files gone
[ ! -e "$D/stage/library" ] || fail "library dir made without a stage-library/"
mkdir -p "$R/stage-library/z/h"
echo a > "$R/stage-library/z/h/a.stage"
"$S" stage s1 "$TMP/set1.stage" > /dev/null 2>&1 || fail "run with library"
[ -f "$D/stage/library/z/h/a.stage" ] || fail "library not copied"
echo stale > "$D/stage/library/z/h/old.stage"
rm "$R/stage-library/z/h/a.stage"; echo b > "$R/stage-library/z/h/b.stage"
"$S" stage s1 "$TMP/set1.stage" > /dev/null 2>&1 || fail "second run with library"
[ -f "$D/stage/library/z/h/b.stage" ] && [ ! -e "$D/stage/library/z/h/a.stage" ] && [ ! -e "$D/stage/library/z/h/old.stage" ] || fail "library not a current copy"
ok "stage-library synced before the run, nothing stale"

# 6. the help text lists it
"$S" help | grep -q 'stack.sh stage <name> <file>' || fail "help lacks stage"
ok "help lists stage"

printf 'stage.sh: %d checks passed\n' "$pass"
