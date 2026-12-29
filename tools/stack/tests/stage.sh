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
export COMPILER=true   # no compile service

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
# The fake observe. `console "bots stage F"` (after a short delay, so a wait started first is armed)
# answers per $FAKE_RESULT: clean|fail (started + .out + done line), hold (started + done line, .out
# untouched), roll (started, Bots.log rolled, done line in the new file), none (started, no done line),
# refuse (the one-run-at-a-time reply). `wait` honours --from now|file, --count and --timeout against
# Bots.log, following a roll (a smaller file restarts at 0).
cat > "$R/tools/observe/observe" <<'EOF'
#!/usr/bin/env bash
slice="$1"; op="$2"; shift 2
sd="$(dirname "$0")/../../stacks/active/$slice"
ld="$sd/logs/worldserver"
case "$op" in
console)
    echo "$*" >> "$sd/console.sent"
    f="${*#bots stage }"
    sleep 0.3
    r="${FAKE_RESULT:-clean}"
    [ "$r" = refuse ] && { echo "Stage '$f' is running (1 of 3 lines); one run at a time."; exit 0; }
    mkdir -p "$ld/stage"
    done1="Stage '$f' done: 1 lines, 1 ok, 0 failed, 0 refused, 0 timed out, 3 ms"
    case "$r" in
    none) ;;
    hold) echo "$done1" >> "$ld/Bots.log" ;;
    roll) mv "$ld/Bots.log" "$ld/Bots.log.1"; echo "$done1" > "$ld/Bots.log"
          printf 'L1 ok 3 .bots login A | ok\n' > "$ld/stage/$f.out" ;;
    fail) printf 'L1 ok 3 .bots login A | ok\nL2 fail 5 .bots set A x | no\nL3 exists 1 .bots login B | there\nLlibrary/a.stage:4 ok 1 x | ok\nLlibrary/a.stage:5 fail 1 y | no\n' > "$ld/stage/$f.out"
          echo "Stage '$f' done: 3 lines, 1 ok, 1 failed, 0 refused, 0 timed out, 9 ms" >> "$ld/Bots.log" ;;
    *)    printf 'L1 ok 3 .bots login A | ok\n' > "$ld/stage/$f.out"; echo "$done1" >> "$ld/Bots.log" ;;
    esac
    echo "Stage '$f' started: 1 lines" ;;
mark)
    while [ $# -gt 0 ]; do case "$1" in --log) shift ;; *) cur="$1" ;; esac; shift; done
    if [ -f "$ld/Bots.log" ]; then stat -c %s "$ld/Bots.log" > "$cur"; else echo 0 > "$cur"; fi ;;
wait)
    from=file; c=1; t=30; cur=""
    while [ $# -gt 0 ]; do case "$1" in --grep) g="$2"; shift ;; --count) c="$2"; shift ;; --from) from="$2"; shift ;; --cursor) cur="$2"; shift ;; --timeout) t="$2"; shift ;; esac; shift; done
    echo "wait: from=$from cursor=${cur:+yes} count=$c" >> "$sd/wait.args"
    off=0
    [ -z "$cur" ] || off="$(cat "$cur")"
    for _ in $(seq $(( t * 10 ))); do
        if [ -f "$ld/Bots.log" ]; then
            sz="$(stat -c %s "$ld/Bots.log")"; [ "$sz" -ge "$off" ] || off=0
            n="$(tail -c +$(( off + 1 )) "$ld/Bots.log" | grep -acE "$g" || true)"
            if [ "${n:-0}" -ge "$c" ]; then echo matched; tail -c +$(( off + 1 )) "$ld/Bots.log" | grep -aE "$g" | tail -1; exit 0; fi
        fi
        sleep 0.1
    done
    echo "timeout"; exit 1 ;;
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

# 2. a second run waits only for a done line written after its send (the first run's line is in the log)
"$S" stage s1 "$TMP/set1.stage" > "$TMP/o2" 2>&1 || fail "second run: $(cat "$TMP/o2")"
tail -1 "$D/wait.args" | grep -q 'cursor=yes' || fail "wait args: $(cat "$D/wait.args")"
[ "$(grep -c '^STAGE_DIR=' "$D/.env")" = 1 ] || fail "STAGE_DIR duplicated"
ok "a repeat run waits from its cursor, not on the earlier done line"

# 2b. a refused start (one run at a time, ...) exits 1 at once with the reply, without waiting
start="$(date +%s)"
FAKE_RESULT=refuse "$S" stage s1 "$TMP/set1.stage" --timeout 60 > "$TMP/o2b" 2>&1 && fail "refused start exited 0"
[ $(( $(date +%s) - start )) -lt 15 ] || fail "refused start waited"
grep -q 'one run at a time' "$TMP/o2b" || fail "reply not printed: $(cat "$TMP/o2b")"
ok "a refused start exits 1 at once and prints the reply"

# 2c. a running run's .out is not unlinked: a stale non-ok line is still reported
mkdir -p "$D/logs/worldserver/stage"
printf 'L9 fail 1 .bots x | kept\n' > "$D/logs/worldserver/stage/set1.stage.out"
FAKE_RESULT=hold "$S" stage s1 "$TMP/set1.stage" > "$TMP/o2c" 2>&1 || fail "hold run: $(cat "$TMP/o2c")"
grep -q 'L9 fail' "$TMP/o2c" || fail ".out was removed or ignored: $(cat "$TMP/o2c")"
ok "the .out is left for the worldserver to truncate"

# 2e. an instant run: the done line is in the log before the wait starts (the fake console writes it
# before it replies), and it still matches - the cursor was taken before the send
FAKE_RESULT=clean "$S" stage s1 "$TMP/set1.stage" --timeout 20 > "$TMP/o2e" 2>&1 || fail "instant run: $(cat "$TMP/o2e")"
grep -q "Stage 'set1.stage' done" "$TMP/o2e" || fail "instant run: no summary"
ok "a run finished before the wait starts is matched"

# 2d. Bots.log rolls between the send and the done line: still matched
FAKE_RESULT=roll "$S" stage s1 "$TMP/set1.stage" --timeout 20 > "$TMP/o2d" 2>&1 || fail "roll run: $(cat "$TMP/o2d")"
grep -q "Stage 'set1.stage' done" "$TMP/o2d" || fail "roll: no summary: $(cat "$TMP/o2d")"
ok "a Bots.log roll after the send still matches"

# 3. failed line: exit 1, non-ok .out lines printed, exists/ok not
FAKE_RESULT=fail "$S" stage s1 "$TMP/set1.stage" > "$TMP/o3" 2>&1 && fail "failed run exited 0"
grep -q 'L2 fail' "$TMP/o3" || fail "fail line not printed: $(cat "$TMP/o3")"
grep -q 'L3 exists' "$TMP/o3" && fail "exists line printed"
grep -q 'Llibrary/a.stage:5 fail' "$TMP/o3" || fail "included-file fail line not printed: $(cat "$TMP/o3")"
grep -q 'Llibrary/a.stage:4 ok' "$TMP/o3" && fail "included-file ok line printed"
ok "failed line: exit 1 and listed (L<file>:<n> ids included)"

# 4. no done line: exit 1 (observe wait timed out)
FAKE_RESULT=none "$S" stage s1 "$TMP/set1.stage" --timeout 1 > "$TMP/o4" 2>&1 && fail "no done line exited 0"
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
