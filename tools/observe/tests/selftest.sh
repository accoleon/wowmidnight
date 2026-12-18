#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
#
# selftest.sh - the `observe <live|SLICE> console` contract, offline (no docker, no network).
#
# `observe` derives its root from its own path, so the tool is copied into a scratch root and the
# only docker it can reach is a fake on PATH. The console path now runs the RA client through
# `docker exec`; the fake docker consumes the piped client script (so observe's stdin write cannot
# SIGPIPE) and prints the canned answer, standing in for the in-container client.
#
#   console        -> `docker exec -i -e WOW_RA_* wow-<slice>-worldserver bash -s` / live ->
#                     `wowmidnight-worldserver`, never `attach` (the item-431 hazard); the client
#                     script is piped on stdin; credentials come from WOW_RA_USER/WOW_RA_PASS
#   --max-lines    -> caps cleaned stdout, `observe: truncated (N lines omitted)` on stderr, exit 0
#   --max-bytes    -> same for bytes
#   --wait         -> a never-exiting docker exec is killed by the deadline (exit 124); no child survives
#   SIGTERM        -> observe's own signal kills the child and removes the temp file
#   --max-* bounds -> a bad value is a usage error (exit 2)
#   no credentials -> a clear error (exit 2) naming env vars and the credential file
#   exec           -> `docker exec -i wow-<slice>-worldserver ...`, no -t, stdin /dev/null; the
#                     command's exit status (124 on timeout) and the same cleaned byte/line caps
#   exec timeout   -> `timeout -k 2` bounds it, no fake docker survives, `--timeout` is 1..600 s
#   logs --grep    -> one host/container ERE contract: `foo|bar` / `(foo|bar)baz`, `--match count`
#                     (top-level vs grouped), zero matches exit 1, invalid regex/missing file/failing
#                     docker logs exit 2, `--window` sets the container tail and is disclosed on
#                     stderr, `--match head` of 100000 matches exits 0 (no 141 leak), `--window`
#                     bounds are usage errors
#   logs --since-boot / --cursor -> boot-scoped and byte-cursor reads (item 386): only lines after
#                     the last `<Ctrl-C> to stop.` marker; a cursor reads only appended bytes and
#                     resets to 0 with a note on a rotated/truncated log; no boot marker exits 1,
#                     a missing log exits 2
#   wait           -> (item 447) a log reaches --count ERE matches: exit 0, timeout 1, worldserver
#                     restart 3 (fake inspect state), --from now skips old lines, usage errors 2
#   snapshot       -> one verdict block (readiness/binary/bots/migrations, item 386): absent
#                     evidence is a `missing:<why>` field and the command still exits 0
#   health         -> (item 542) shells to `bun framework/lib/guards.mjs health --target <t>` and passes
#                     stdout + the exit code through (a fake bun); a bad slice name is exit 2
#   wait --for/--db/--online/--console, wth -> (item 548) a soak survives or exits 3 on a restart; a
#                     SELECT/online/console condition holds or times out with the last reading; one
#                     condition per wait; `.wth` request id -> its own reply, ok=0 1, refusal 2, none 124
#   check          -> (item 452) a file of db/log assertions in one call: parse (quoted SQL), each op,
#                     numeric vs string, ~= regex, json, non-SELECT refused, parse error exit 2
#   opcodes        -> (item 562) Opcode.log filtered by --account/--char/--dir exactly, --opcode ERE
#                     in the name; no match 1, bad regex / no trace 2; stack.sh opcode-trace on/off/
#                     status rewrites the slice conf idempotently, reloads a running slice, refuses live
#   stack.sh       -> a flag delegates to observe logs/console/exec; console with no line and no
#                     tty is exit 2 (a scratch root with a fake observe, no docker)
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"
SRC="$REAL/tools/observe/observe"
[ -f "$SRC" ] || { echo "missing $SRC" >&2; exit 2; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# The fake docker's PATH entry carries a unique marker so `pgrep -f` can see the process (the
# kernel writes the script path into the argv of the interpreter running it).
BIN="$TMP/bin-observe381-$$"
ROOT="$TMP/root"
TMPF="$TMP/tmpfiles"
mkdir -p "$BIN" "$ROOT/tools/observe" "$ROOT/tools/lib" "$ROOT/stacks/active/testslice" "$TMPF"
cp "$SRC" "$ROOT/tools/observe/observe"
# The RA client observe pipes into `docker exec ... bash -s` (item 431).
cp "$REAL/tools/observe/ra-client.sh" "$ROOT/tools/observe/ra-client.sh"
# observe imports the stdlib bounded-output port by path (roadmap 384).
cp "$REAL/tools/lib/bounded_out.py" "$ROOT/tools/lib/bounded_out.py"
export DOCKER_LOG="$TMP/docker-args.log"
export CLAUDE_SCRATCHPAD="$TMP/scratch"
# The fake RA credentials; a real run reads these from the environment or the credential file.
export WOW_RA_USER="1#1"
export WOW_RA_PASS="test"
MARKER="bin-observe381-$$"

# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"

obs() { PATH="$BIN:$PATH" TMPDIR="$TMPF" "$ROOT/tools/observe/observe" "$@"; }
# A real executable wrapper so `timeout` (which cannot run a shell function) can bound the
# never-exiting case.
OBS="$BIN/obs"
cat >"$OBS" <<EOF
#!/usr/bin/env bash
PATH="$BIN:\$PATH" TMPDIR="$TMPF" exec "$ROOT/tools/observe/observe" "\$@"
EOF
chmod +x "$OBS"

run_split() { # args... -> $OUT stdout, $ERR stderr, $RC
    OUT="$(obs "$@" 2>"$TMP/err")" && RC=0 || RC=$?
    ERR="$(cat "$TMP/err")"
}

fake_docker() { # read the fake docker script from stdin
    cat >"$BIN/docker"
    chmod +x "$BIN/docker"
}

# ------------------------------------------------------------------ argument mapping
# The one-shot console runs the RA client through `docker exec ... bash -s` (item 431). The fake
# docker records the argv, saves the piped client script, and prints the canned answer.
export DOCKER_STDIN="$TMP/docker-stdin"
: >"$DOCKER_LOG"
: >"$DOCKER_STDIN"
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
cat >"$DOCKER_STDIN" 2>/dev/null || true
printf 'ANSWER: pong\n'
FAKE
RA_ARGS="ARGS:exec -i"
run obs live console --wait 3 'hello'
exit_is "live console exits 0" 0 "$RC"
contains "live console answers" "ANSWER: pong" "$OUT"
contains "live maps to wowmidnight-worldserver" "$RA_ARGS wowmidnight-worldserver bash -s" "$(cat "$DOCKER_LOG")"
absent "live console never attaches" "attach" "$(cat "$DOCKER_LOG")"
contains "the RA client script is piped on stdin" '/dev/tcp' "$(cat "$DOCKER_STDIN")"
contains "the RA user is piped on stdin" "WOW_RA_USER='1#1'" "$(cat "$DOCKER_STDIN")"
contains "the RA command line is piped on stdin" "WOW_RA_LINE=hello" "$(cat "$DOCKER_STDIN")"
contains "the RA client sends quit" 'quit' "$(cat "$DOCKER_STDIN")"

: >"$DOCKER_LOG"
run obs testslice console --wait 3 'hello'
exit_is "slice console exits 0" 0 "$RC"
contains "slice maps to wow-testslice-worldserver" "$RA_ARGS wow-testslice-worldserver bash -s" "$(cat "$DOCKER_LOG")"

# ------------------------------------------------------------------ missing credentials
run env -u WOW_RA_USER -u WOW_RA_PASS WOW_RA_CREDENTIALS="$TMP/no-such-credentials" \
    PATH="$BIN:$PATH" "$ROOT/tools/observe/observe" live console 'hello'
exit_is "console without credentials exits 2" 2 "$RC"
contains "missing credentials name the env vars" "WOW_RA_USER" "$OUT"
contains "missing credentials name the file" "ra-credentials" "$OUT"

# ------------------------------------------------------------------ credentials from the file
CREDHOME="$TMP/credhome"
mkdir -p "$CREDHOME/wowmidnight"
printf 'WOW_RA_USER=1#1\nWOW_RA_PASS=filesecret\n' >"$CREDHOME/wowmidnight/ra-credentials"
run env -u WOW_RA_USER -u WOW_RA_PASS XDG_CONFIG_HOME="$CREDHOME" PATH="$BIN:$PATH" \
    "$ROOT/tools/observe/observe" live console 'hello'
exit_is "console reads credentials from the git-ignored file" 0 "$RC"
contains "the file-credential run still answers" "ANSWER: pong" "$OUT"

# ------------------------------------------------------------------ RA client: a large reply
# A fake RA listener on 127.0.0.1 speaks RASession's protocol and answers the command with LINES
# lines (about 175 bytes each, a `.bots stage check` answer's shape); with SPLIT set it sends the
# closing prompt as "TC", waits SPLIT seconds, then ">", so a read times out inside the prompt.
cat >"$TMP/fake_ra.py" <<'PY'
import os, socket, sys, time
lines, portfile = int(sys.argv[1]), sys.argv[2]
split = float(os.environ.get("SPLIT", "0"))
s = socket.socket()
s.bind(("127.0.0.1", 0))
s.listen(1)
with open(portfile + ".tmp", "w") as f:
    f.write(str(s.getsockname()[1]))
os.rename(portfile + ".tmp", portfile)
s.settimeout(30)
c, _ = s.accept()
f = c.makefile("rb")
c.sendall(b"Authentication Required\r\nUsername: "); f.readline()
c.sendall(b"Password: "); f.readline()
c.sendall(b"motd\r\nTC>")
cmd = f.readline().strip()
c.sendall(b"".join(b"stage check %05d: Bot<%d> ok - " % (i, i) + b"x" * 140 + b"\r\n"
                   for i in range(lines)) + b"END " + cmd + b"\r\n")
if split:
    c.sendall(b"TC"); time.sleep(split); c.sendall(b">")
else:
    c.sendall(b"TC>")
try:
    if f.readline().strip() == b"quit":
        c.sendall(b"Bye\r\n")
except OSError:
    pass
c.close()
PY
start_fake_ra() { # lines -> $RA_PORT, $RA_PID
    rm -f "$TMP/ra.port"
    python3 "$TMP/fake_ra.py" "$1" "$TMP/ra.port" &
    RA_PID=$!
    for _ in $(seq 50); do [ -s "$TMP/ra.port" ] && break; sleep 0.1; done
    RA_PORT="$(cat "$TMP/ra.port")"
}
start_fake_ra 3233
T0=$SECONDS
WOW_RA_PORT="$RA_PORT" WOW_RA_LINE='.bots stage check' timeout 15 \
    bash "$REAL/tools/observe/ra-client.sh" >"$TMP/ra.out" 2>"$TMP/ra.err"
RC=$?
wait "$RA_PID" 2>/dev/null
exit_is "ra-client: a 3233-line reply exits 0" 0 "$RC"
check "ra-client: a 3233-line reply is complete" 3233 "$(grep -c '^stage check [0-9]' "$TMP/ra.out")"
contains "ra-client: the reply ends at the closing prompt" "END .bots stage check" "$(tail -c 100 "$TMP/ra.out")"
absent "ra-client: the closing prompt is not in the answer" "TC>" "$(tail -c 100 "$TMP/ra.out")"
check "ra-client: a 3233-line reply takes under 5 s" 1 "$(( SECONDS - T0 < 5 ))"

SPLIT=2 start_fake_ra 3
WOW_RA_PORT="$RA_PORT" WOW_RA_LINE='x' WOW_RA_TIMEOUT=1 timeout 15 \
    bash "$REAL/tools/observe/ra-client.sh" >"$TMP/ra.out" 2>"$TMP/ra.err"
RC=$?
wait "$RA_PID" 2>/dev/null
exit_is "ra-client: a prompt split by a read timeout still ends the reply" 0 "$RC"
check "ra-client: the split-prompt reply is complete" 3 "$(grep -c '^stage check [0-9]' "$TMP/ra.out")"

# The whole `observe console` path at its default --wait: the fake docker runs the piped client
# locally against the fake listener.
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
exec bash -s
FAKE
start_fake_ra 3233
T0=$SECONDS
OUT="$(WOW_RA_PORT="$RA_PORT" obs testslice console --max-lines 5000 --max-bytes 1048576 \
    '.bots stage check' 2>"$TMP/err")" && RC=0 || RC=$?
wait "$RA_PID" 2>/dev/null
exit_is "console: a 3233-line reply exits 0 at the default --wait" 0 "$RC"
check "console: a 3233-line reply is complete" 3233 "$(printf '%s\n' "$OUT" | grep -c '^stage check [0-9]')"
check "console: a 3233-line reply takes under 15 s" 1 "$(( SECONDS - T0 < 15 ))"

# ------------------------------------------------------------------ ra-credentials helper
CRED2="$TMP/cred2"
XDG_CONFIG_HOME="$CRED2" WOW_RA_USER='1#1' WOW_RA_PASS='s3cret' \
    "$REAL/tools/observe/ra-credentials" set >"$TMP/cred.out" 2>&1
check "ra-credentials set exits 0" 0 "$?"
check "ra-credentials writes mode 600" "600" "$(stat -c '%a' "$CRED2/wowmidnight/ra-credentials")"
contains "ra-credentials show names the file" "wowmidnight/ra-credentials" \
    "$(XDG_CONFIG_HOME="$CRED2" "$REAL/tools/observe/ra-credentials" show)"
absent "ra-credentials show never prints the password" "s3cret" \
    "$(XDG_CONFIG_HOME="$CRED2" "$REAL/tools/observe/ra-credentials" show)"

# ------------------------------------------------------------------ --max-lines
fake_docker <<'FAKE'
#!/usr/bin/env bash
cat >/dev/null 2>/dev/null || true
i=0
while [ "$i" -lt 20 ]; do printf 'LINE%02d\n' "$i"; i=$((i + 1)); done
FAKE
run_split live console --max-lines 5 --wait 3 'hello'
exit_is "truncated console still exits 0" 0 "$RC"
contains "line cap keeps the head" "LINE04" "$OUT"
absent "line cap drops the tail" "LINE05" "$OUT"
check "line cap emits exactly 5 lines" 5 "$(printf '%s\n' "$OUT" | grep -c '^LINE')"
contains "line cap notices on stderr" "observe: truncated (15 lines omitted)" "$ERR"
absent "line cap notice is not on stdout" "truncated" "$OUT"
contains "line cap names the full-output file" "full output:" "$ERR"
console_full="$(printf '%s\n' "$ERR" | sed -n 's/^full output: \([^ ]*\) .*/\1/p')"
if [ -n "$console_full" ] && [ -r "$console_full" ]; then
    check "the console full-output file is readable" 0 0
else
    check "the console full-output file is readable" 0 1
fi
contains "the console full-output file keeps the whole output" "LINE19" "$(cat "$console_full" 2>/dev/null)"

# ------------------------------------------------------------------ --max-bytes
fake_docker <<'FAKE'
#!/usr/bin/env bash
cat >/dev/null 2>/dev/null || true
printf 'ABCDE\n'
printf 'FGHIJ\n'
printf 'KLMNO\n'
FAKE
run_split live console --max-bytes 13 --wait 3 'hello'
exit_is "byte-truncated console still exits 0" 0 "$RC"
contains "byte cap keeps the head" "ABCDE" "$OUT"
contains "byte cap keeps the second line" "FGHIJ" "$OUT"
absent "byte cap drops the tail" "KLMNO" "$OUT"
contains "byte cap notices on stderr" "observe: truncated (6 bytes omitted)" "$ERR"

# ------------------------------------------------------------------ --wait kills the pipeline
fake_docker <<'FAKE'
#!/usr/bin/env bash
cat >/dev/null 2>/dev/null || true
trap '' HUP TERM INT
while true; do printf 'NOISE\n'; sleep 0.05; done
FAKE
start=$(date +%s)
run timeout 20 "$OBS" live console --wait 2 'hello'
elapsed=$(( $(date +%s) - start ))
exit_is "a never-exiting console is killed by --wait, exiting 124" 124 "$RC"
contains "console timeout is reported on stderr" "observe: console timed out after 2s" "$OUT"
if [ "$elapsed" -le 5 ]; then
    printf 'PASS  --wait deadline returns within wait+3s (%ss)\n' "$elapsed"
else
    printf 'FAIL  --wait deadline took %ss (want <= 5s)\n' "$elapsed" >&2
    FAILED=1
fi
sleep 0.5
if pgrep -f "$MARKER" >/dev/null 2>&1; then
    printf 'FAIL  no fake docker child survives the --wait kill\n' >&2
    pgrep -af "$MARKER" >&2 || true
    FAILED=1
else
    printf 'PASS  no fake docker child survives the --wait kill\n'
fi

# ------------------------------------------------------------------ SIGTERM cleans up
"$OBS" live console --wait 60 'hello' >"$TMP/sig.out" 2>"$TMP/sig.err" &
obspid=$!
sleep 1
kill -TERM "$obspid" 2>/dev/null || true
wait "$obspid" 2>/dev/null && sigrc=0 || sigrc=$?
check "SIGTERM to observe exits 130" 130 "$sigrc"
sleep 0.5
if pgrep -f "$MARKER" >/dev/null 2>&1; then
    printf 'FAIL  SIGTERM leaves no fake docker child\n' >&2
    pgrep -af "$MARKER" >&2 || true
    FAILED=1
else
    printf 'PASS  SIGTERM leaves no fake docker child\n'
fi
# uv leaves one fixed-name uv-<hash>.lock per script in $TMPDIR (not per run, not ours to delete).
check "SIGTERM removes the temp file" "" "$(find "$TMPF" -mindepth 1 ! -name 'uv-*.lock')"

# ------------------------------------------------------------------ --max-* bounds
run obs live console --max-bytes 0 'hello'
exit_is "--max-bytes 0 is a usage error" 2 "$RC"
run obs live console --max-bytes abc 'hello'
exit_is "a non-numeric --max-bytes is a usage error" 2 "$RC"
run obs live console --max-bytes 1048577 'hello'
exit_is "an over-large --max-bytes is a usage error" 2 "$RC"
run obs live console --max-lines 0 'hello'
exit_is "--max-lines 0 is a usage error" 2 "$RC"
run obs live console --max-lines abc 'hello'
exit_is "a non-numeric --max-lines is a usage error" 2 "$RC"

# ------------------------------------------------------------------ exec argument mapping
: >"$DOCKER_LOG"
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
if read -r x; then printf 'STDIN:%s\n' "$x"; else printf 'NOSTDIN\n'; fi
printf 'ANSWER: pong\n'
exit 0
FAKE
run_split live exec -- echo hello
exit_is "live exec exits 0" 0 "$RC"
contains "live exec maps to docker exec -i" "ARGS:exec -i wowmidnight-worldserver echo hello" "$(cat "$DOCKER_LOG")"
absent "live exec has no tty" " -t " "$(cat "$DOCKER_LOG")"
absent "live exec does not use -it" "-it" "$(cat "$DOCKER_LOG")"
contains "live exec passes stdout" "ANSWER: pong" "$OUT"
contains "live exec reads stdin from /dev/null" "NOSTDIN" "$OUT"

: >"$DOCKER_LOG"
run_split testslice exec -- uptime
exit_is "slice exec exits 0" 0 "$RC"
contains "slice exec maps to wow-testslice-worldserver" "ARGS:exec -i wow-testslice-worldserver uptime" "$(cat "$DOCKER_LOG")"

# ------------------------------------------------------------------ exec exit-status passthrough
fake_docker <<'FAKE'
#!/usr/bin/env bash
exit 7
FAKE
run_split live exec -- false
exit_is "exec passes the command's exit status through" 7 "$RC"

# ------------------------------------------------------------------ exec timeout kills the tree
fake_docker <<'FAKE'
#!/usr/bin/env bash
trap 'kill "$sp" 2>/dev/null; exit 0' TERM
sleep 999 & sp=$!
wait "$sp"
FAKE
start=$(date +%s)
run_split live exec --timeout 1 -- sleep 999
elapsed=$(( $(date +%s) - start ))
exit_is "a hung exec is killed by --timeout, exiting 124" 124 "$RC"
contains "exec timeout is reported on stderr" "observe: exec timed out after 1s" "$ERR"
if [ "$elapsed" -le 6 ]; then
    printf 'PASS  exec timeout deadline returns within 6s (%ss)\n' "$elapsed"
else
    printf 'FAIL  exec timeout took %ss (want <= 6s)\n' "$elapsed" >&2
    FAILED=1
fi
sleep 0.5
if pgrep -f "$MARKER" >/dev/null 2>&1; then
    printf 'FAIL  no fake docker survives the exec timeout\n' >&2
    pgrep -af "$MARKER" >&2 || true
    FAILED=1
else
    printf 'PASS  no fake docker survives the exec timeout\n'
fi

# ------------------------------------------------------------------ exec SIGTERM cleans up
fake_docker <<'FAKE'
#!/usr/bin/env bash
trap 'kill "$sp" 2>/dev/null; exit 0' TERM
sleep 999 & sp=$!
wait "$sp"
FAKE
"$OBS" live exec --timeout 60 -- sleep 999 >"$TMP/sigexec.out" 2>"$TMP/sigexec.err" &
obspid=$!
sleep 1
kill -TERM "$obspid" 2>/dev/null || true
wait "$obspid" 2>/dev/null && sigrc=0 || sigrc=$?
check "SIGTERM to observe exec exits 130" 130 "$sigrc"
sleep 0.5
if pgrep -f "$MARKER" >/dev/null 2>&1; then
    printf 'FAIL  SIGTERM leaves no exec child\n' >&2
    pgrep -af "$MARKER" >&2 || true
    FAILED=1
else
    printf 'PASS  SIGTERM leaves no exec child\n'
fi

# ------------------------------------------------------------------ exec output caps
fake_docker <<'FAKE'
#!/usr/bin/env bash
i=0
while [ "$i" -lt 20 ]; do printf 'XLINE%02d\n' "$i"; i=$((i + 1)); done
FAKE
run_split live exec --max-lines 5 -- echo
exit_is "exec with a line cap still exits 0" 0 "$RC"
check "exec line cap keeps 5 lines" 5 "$(printf '%s\n' "$OUT" | grep -c '^XLINE')"
contains "exec line cap notices on stderr" "observe: truncated (15 lines omitted)" "$ERR"
absent "exec line cap drops the tail" "XLINE05" "$OUT"
contains "exec line cap names the full-output file" "full output:" "$ERR"

fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ABCDE\n'
printf 'FGHIJ\n'
printf 'KLMNO\n'
FAKE
run_split live exec --max-bytes 13 -- echo
exit_is "exec with a byte cap still exits 0" 0 "$RC"
contains "exec byte cap keeps the head" "ABCDE" "$OUT"
contains "exec byte cap keeps the second line" "FGHIJ" "$OUT"
absent "exec byte cap drops the tail" "KLMNO" "$OUT"
contains "exec byte cap notices on stderr" "observe: truncated (6 bytes omitted)" "$ERR"

# ------------------------------------------------------------------ exec usage bounds
run obs live exec --timeout 0 -- true
exit_is "--timeout 0 is a usage error" 2 "$RC"
run obs live exec --timeout 601 -- true
exit_is "--timeout 601 is a usage error" 2 "$RC"
run obs live exec --timeout abc -- true
exit_is "a non-numeric --timeout is a usage error" 2 "$RC"
run obs live exec --timeout 1 --
exit_is "exec with no command is a usage error" 2 "$RC"

# ------------------------------------------------------------------ logs --grep contract
# Fixtures: a small file with top-level (`foo|bar`) and grouped (`(foo|bar)baz`) alternatives, a
# 100000-line all-matching file for the head/SIGPIPE case, and a late-match file that only a
# whole-file host read can still see under `--lines 1`.
mkdir -p "$ROOT/logs/worldserver"
cat >"$TMP/fixture.log" <<'LOG'
foobaz
barbaz
baz
plain
LOG
awk 'BEGIN { for (i = 0; i < 100000; i++) print "MATCH filler " i }' >"$TMP/many.log"
{ printf 'MATCH early\n'; i=0; while [ "$i" -lt 5000 ]; do printf 'filler %d\n' "$i"; i=$((i + 1)); done; } >"$TMP/late.log"
cp "$TMP/fixture.log" "$ROOT/logs/worldserver/Server.log"

# A fake docker that records its args, answers `logs` with $DFIXTURE, and can fail with $DFAIL.
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
[ -z "${DFAIL:-}" ] || exit "$DFAIL"
if [ "${1:-}" = logs ]; then
  [ -n "${DFIXTURE:-}" ] && cat "$DFIXTURE"
  exit 0
fi
exit 0
FAKE

# Host: ERE alternation and grouped alternation (filter, then count).
run_split live logs --grep 'foo|bar' --match tail --lines 10
exit_is "host --grep alternation exits 0" 0 "$RC"
check "host alternation keeps two matches" 2 "$(printf '%s\n' "$OUT" | grep -c .)"
contains "host alternation keeps foobaz" "foobaz" "$OUT"
contains "host alternation keeps barbaz" "barbaz" "$OUT"
absent "host alternation drops plain" "plain" "$OUT"

run_split live logs --grep '(foo|bar)baz' --match tail --lines 10
exit_is "host --grep grouped alternation exits 0" 0 "$RC"
check "host grouped alternation keeps two matches" 2 "$(printf '%s\n' "$OUT" | grep -c .)"

run_split live logs --grep 'foo|bar' --match count
exit_is "host count exits 0" 0 "$RC"
contains "host count prints foo" "$(printf '1\tfoo')" "$OUT"
contains "host count prints bar" "$(printf '1\tbar')" "$OUT"
check "top-level alternation is two count lines" 2 "$(printf '%s\n' "$OUT" | grep -c .)"

run_split live logs --grep '(foo|bar)baz' --match count
exit_is "host grouped count exits 0" 0 "$RC"
contains "grouped count is one value" "$(printf '2\t(foo|bar)baz')" "$OUT"
check "grouped alternation is one count line" 1 "$(printf '%s\n' "$OUT" | grep -c .)"

# Host: error paths and the zero-match exit.
run_split live logs --grep '('
exit_is "an invalid regex exits 2" 2 "$RC"
contains "an invalid regex is reported" "observe: invalid regex" "$ERR"

run_split testslice logs --grep foo
exit_is "a missing host log exits 2" 2 "$RC"
contains "a missing host log is reported" "observe: no log at" "$ERR"

run_split live logs --grep 'zzz_no_such_match'
exit_is "host zero matches exits 1" 1 "$RC"
check "host zero matches has empty stdout" "" "$OUT"

# Host: the whole file is filtered before the keep step (a match 5000 lines up survives --lines 1).
cp "$TMP/late.log" "$ROOT/logs/worldserver/Server.log"
run_split live logs --grep 'MATCH' --match tail --lines 1
exit_is "host filters the whole file before the tail keep" 0 "$RC"
contains "a match far above --lines survives" "MATCH early" "$OUT"

# Host: --match head closes the pipe early on 100000 matches; the upstream 141 must not leak.
cp "$TMP/many.log" "$ROOT/logs/worldserver/Server.log"
run_split live logs --grep 'MATCH' --match head --lines 1
exit_is "host head of 100000 matches exits 0 (no 141 leak)" 0 "$RC"
check "host head keeps one line" 1 "$(printf '%s\n' "$OUT" | grep -c .)"
contains "host head output is a match" "MATCH filler" "$OUT"

# Container: count reads the spooled window, default --tail 100000, disclosure on stderr.
: >"$DOCKER_LOG"
export DFIXTURE="$TMP/fixture.log"
run_split live logs --what db --grep 'foo|bar' --match count
exit_is "container count exits 0" 0 "$RC"
contains "container count prints foo" "$(printf '1\tfoo')" "$OUT"
contains "container count prints bar" "$(printf '1\tbar')" "$OUT"
contains "container default window is 100000" "observe: container window = last 100000 lines" "$ERR"
contains "container default --tail 100000" "ARGS:logs --tail 100000 wowmidnight-db" "$(cat "$DOCKER_LOG")"

# Container: --window N moves the tail and the disclosure, and the grouped count is one line.
: >"$DOCKER_LOG"
run_split live logs --what db --grep 'foo|bar' --match count --window 7
exit_is "container --window count exits 0" 0 "$RC"
contains "container --window disclosure" "observe: container window = last 7 lines" "$ERR"
contains "container --window uses --tail 7" "ARGS:logs --tail 7 wowmidnight-db" "$(cat "$DOCKER_LOG")"

run_split live logs --what db --grep '(foo|bar)baz' --match count
exit_is "container grouped count exits 0" 0 "$RC"
contains "container grouped count is one value" "$(printf '2\t(foo|bar)baz')" "$OUT"
check "container grouped alternation is one line" 1 "$(printf '%s\n' "$OUT" | grep -c .)"

# Container: filtered read, zero match, and source failure.
run_split live logs --what db --grep 'foo|bar' --match tail --lines 1
exit_is "container filtered tail exits 0" 0 "$RC"
contains "container tail keeps the last match" "barbaz" "$OUT"
absent "container tail drops the earlier match" "foobaz" "$OUT"

run_split live logs --what db --grep 'zzz_no_such_match'
exit_is "container zero matches exits 1" 1 "$RC"
check "container zero matches has empty stdout" "" "$OUT"
contains "container zero matches still discloses the window" "observe: container window" "$ERR"

export DFAIL=3
run_split live logs --what db --grep foo
exit_is "a failing docker logs exits 2" 2 "$RC"
contains "a failing docker logs is reported" "observe: docker logs" "$ERR"
contains "a failing docker logs reports its rc" "rc=3" "$ERR"
unset DFAIL

# Container: --match head on 100000 matches (the source is spooled, so no SIGPIPE escapes).
export DFIXTURE="$TMP/many.log"
run_split live logs --what db --grep 'MATCH' --match head --lines 1
exit_is "container head of 100000 matches exits 0" 0 "$RC"
check "container head keeps one line" 1 "$(printf '%s\n' "$OUT" | grep -c .)"

# Container: without --grep there is no window and --lines is the tail.
: >"$DOCKER_LOG"
unset DFIXTURE
run_split live logs --what db --lines 7
exit_is "container without --grep exits 0" 0 "$RC"
contains "container without --grep uses --lines as the tail" "ARGS:logs --tail 7 wowmidnight-db" "$(cat "$DOCKER_LOG")"
absent "container without --grep has no window disclosure" "container window" "$ERR"

# --window bounds are usage errors.
run_split live logs --what db --grep foo --window 0
exit_is "--window 0 is a usage error" 2 "$RC"
run_split live logs --what db --grep foo --window 1000001
exit_is "--window 1000001 is a usage error" 2 "$RC"
run_split live logs --what db --grep foo --window abc
exit_is "a non-numeric --window is a usage error" 2 "$RC"

# ----------------------------------------------------- logs --since-boot / --cursor (roadmap 386)
mkdir -p "$ROOT/logs/worldserver"
cat >"$ROOT/logs/worldserver/Server.log" <<'LOG'
TrinityCore rev. aaaa (worldserver-daemon)
<Ctrl-C> to stop.
old-boot line
TrinityCore rev. bbbb (worldserver-daemon)
<Ctrl-C> to stop.
new-boot line one
new-boot line two
LOG
run_split live logs --since-boot
exit_is "--since-boot exits 0" 0 "$RC"
contains "--since-boot keeps lines after the last marker" "new-boot line one" "$OUT"
contains "--since-boot keeps the last line" "new-boot line two" "$OUT"
absent "--since-boot drops the previous boot" "old-boot line" "$OUT"
absent "--since-boot drops the marker itself" "<Ctrl-C> to stop." "$OUT"
run_split live logs --since-boot --match count
exit_is "--since-boot --match count (no grep) exits 0" 0 "$RC"
contains "bare --match count prints the count of ^" "	^" "$OUT"
absent "bare --match count is not a log dump" "new-boot line one" "$OUT"

run_split live logs --since-boot --grep 'one'
exit_is "--since-boot --grep exits 0" 0 "$RC"
contains "--since-boot --grep keeps the match" "new-boot line one" "$OUT"
absent "--since-boot --grep drops the non-match" "new-boot line two" "$OUT"

# No restart boundary: exit 1, distinct from a missing log's exit 2.
printf 'no marker here\njust a line\n' >"$ROOT/logs/worldserver/Server.log"
run_split live logs --since-boot
exit_is "no boot marker exits 1" 1 "$RC"
contains "no boot marker is reported" "observe: no boot marker" "$ERR"

rm -f "$ROOT/logs/worldserver/Server.log"
run_split live logs --since-boot
exit_is "a missing log exits 2 (distinct from no boot marker)" 2 "$RC"
contains "a missing log is reported" "observe: no log at" "$ERR"

# --cursor: first read prints the whole file and saves the size...
printf 'alpha\nbeta\n' >"$ROOT/logs/worldserver/Server.log"
CURSOR="$TMP/cursor386"
run_split live logs --cursor "$CURSOR"
exit_is "--cursor first read exits 0" 0 "$RC"
contains "--cursor first read prints the file" "alpha" "$OUT"
check "--cursor saves the log size" "$(wc -c <"$ROOT/logs/worldserver/Server.log")" "$(cat "$CURSOR")"

# ...then only what was appended...
printf 'gamma\n' >>"$ROOT/logs/worldserver/Server.log"
run_split live logs --cursor "$CURSOR"
exit_is "--cursor second read exits 0" 0 "$RC"
contains "--cursor second read prints only the new line" "gamma" "$OUT"
absent "--cursor second read drops the old lines" "alpha" "$OUT"
check "--cursor advances to the new size" "$(wc -c <"$ROOT/logs/worldserver/Server.log")" "$(cat "$CURSOR")"

# ...and a rotated/truncated log resets to 0 and says so.
printf 'rotated line\n' >"$ROOT/logs/worldserver/Server.log"
run_split live logs --cursor "$CURSOR"
exit_is "a truncated log exits 0" 0 "$RC"
contains "a truncated log prints the new content" "rotated line" "$OUT"
contains "a truncated log says it reset" "reset to 0" "$ERR"
check "a truncated log resets the cursor to the new size" "$(wc -c <"$ROOT/logs/worldserver/Server.log")" "$(cat "$CURSOR")"

# The flags are the worldserver log's.
run_split live logs --what db --since-boot
exit_is "--since-boot on a container is exit 2" 2 "$RC"
contains "--since-boot on a container is explained" "worldserver log only" "$ERR"

# ------------------------------------------- --log Bots.log --since-boot across rotations (item 665)
# The boot is Server.log's birth; a rotated copy belongs to this run iff it was last written at or
# after it. The previous run's copies (incl. a gzipped one) carry an older mtime and are left out.
LD="$ROOT/logs/worldserver"
rm -f "$LD"/*
printf 'prev-run rest ended: a\n' >"$LD/Bots.log.2026-10-17_00-00-00"
printf 'prev-run rest ended: gz\n' | gzip >"$LD/Bots.log.2026-10-16_00-00-00.gz"
touch -d '-1 hour' "$LD/Bots.log.2026-10-17_00-00-00" "$LD/Bots.log.2026-10-16_00-00-00.gz"
printf 'TrinityCore rev. x\n<Ctrl-C> to stop.\n' >"$LD/Server.log"
printf 'run rest ended: rot1\n' >"$LD/Bots.log.2026-10-18_00-00-01"
printf 'run rest ended: rot2\n' | gzip >"$LD/Bots.log.2026-10-18_00-00-02.gz"
printf 'run rest ended: cur\nrun other line\n' >"$LD/Bots.log"
touch -d '+1 second' "$LD/Bots.log.2026-10-18_00-00-02.gz"
touch -d '+2 seconds' "$LD/Bots.log"
if [ "$(stat -c %W "$LD/Server.log")" != 0 ]; then
  run_split live logs --log Bots.log --since-boot --match count --grep 'rest ended:'
  exit_is "--log Bots.log --since-boot exits 0" 0 "$RC"
  contains "--since-boot counts the current file + this run's rotated copies (gz too)" "3	rest ended:" "$OUT"
  contains "--since-boot names the files it spanned" "3 files (2 rotated)" "$ERR"
  run_split live logs --log Bots.log --since-boot --grep 'rest ended:' --lines 10
  contains "--since-boot reads a gzipped copy" "run rest ended: rot2" "$OUT"
  absent "--since-boot drops the previous run's copy" "prev-run" "$OUT"
  run_split live logs --log Bots.log --match count --grep 'rest ended:'
  contains "--log without --since-boot reads the current file only" "1	rest ended:" "$OUT"
  printf 'log Bots.log "rest ended:" == 3\nlog Bots.log "prev-run" == 0\nlog "rest ended:" == 0\n' >"$TMP/b665.check"
  run_split live check --since-boot "$TMP/b665.check"
  exit_is "check --since-boot: rotated counts pass" 0 "$RC"
  contains "check --since-boot: the tally" "check: 3 passed, 0 failed" "$OUT"
  run_split live check "$TMP/b665.check"
  exit_is "check without --since-boot reads the current file only (fails == 3)" 1 "$RC"
  run_split live wait --log Bots.log --from boot --grep 'rest ended:' --count 3 --timeout 3 --interval 0.2 --no-watch
  exit_is "wait --log Bots.log --from boot counts the rotated copies" 0 "$RC"
  contains "wait --from boot: verdict" "x3" "$OUT"
  # A size rotation mid-wait: the old inode's unread tail still counts, then the new file from 0.
  ( sleep 0.6; printf 'run rest ended: tail\n' >>"$LD/Bots.log"; mv "$LD/Bots.log" "$LD/Bots.log.2026-10-18_00-00-03"
    printf 'run rest ended: new\n' >"$LD/Bots.log" ) &
  run_split live wait --log Bots.log --grep 'rest ended:' --from now --count 2 --timeout 5 --interval 0.4 --no-watch
  wait
  exit_is "wait: a rotation mid-wait keeps the old file's tail" 0 "$RC"
  contains "wait: the tail line counted" "run rest ended: tail" "$OUT"
  contains "wait: the rotation is reported" "rotated; reading the new file from 0" "$ERR"
else
  printf 'SKIP  rotated-log tests: no birth time on %s\n' "$LD"
fi
run_split live logs --log Bots.log --since-boot --cursor "$TMP/c665"
exit_is "--since-boot + --cursor on a rotated log is a usage error" 2 "$RC"
run_split live logs --log ../x
exit_is "--log is a bare file name" 2 "$RC"
rm -f "$LD/Server.log"
run_split live logs --log Bots.log --since-boot
exit_is "no Server.log = no boot anchor, exit 1" 1 "$RC"
contains "no boot anchor is reported" "no boot anchor for Bots.log" "$ERR"
rm -f "$LD"/*

# --------------------------------------------------------------- snapshot (roadmap 386)
# A fake docker: a version banner, one bots count and a migration row per db.
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
case "$*" in
  *"--version"*) printf 'TrinityCore rev. deadbeef 2026-10-09 (bots branch) (worldserver-daemon)\n' ;;
  *"bots online"*) printf '7 bots online\n' ;;
  *"FROM updates"*) printf '2026_10_09_00_world_x.sql\n' ;;
  *) exit 0 ;;
esac
FAKE
printf '<Ctrl-C> to stop.\nWorld initialized in 0 minutes 9 seconds\n' >"$ROOT/logs/worldserver/Server.log"
run_split live snapshot
exit_is "snapshot exits 0" 0 "$RC"
contains "snapshot verdict names the target" "ok observe snapshot live" "$OUT"
contains "snapshot reports readiness" "readiness: ready (World initialized)" "$OUT"
contains "snapshot reports the binary" "TrinityCore rev. deadbeef" "$OUT"
contains "snapshot reports the bot count" "7 bots online" "$OUT"
contains "snapshot counts only the bots' Battle.net account" "UPPER(b.email) = UPPER('bot@bot')" "$(cat "$DOCKER_LOG")"
contains "snapshot reports the world migration" "world=2026_10_09_00_world_x.sql" "$OUT"

# The pool lines: Min/Max from the target's bots.conf, the slots from the roster rows (the first
# min(Max, enabled auto) by guid), a stopped bot holding its slot, a staged bot outside the cap.
mkdir -p "$ROOT/configs/bots.d"
printf 'Bot.AutoLogin.Min = 3\nBot.AutoLogin.Max = 3\n' >"$ROOT/configs/bots.d/bots.conf"
fake_docker <<'FAKE'
#!/usr/bin/env bash
case "$*" in
  *"bots online"*) printf '1 bots online\n' ;;
  *"character_bot_roster"*)
    printf '1\t1\tauto\tAnna\t1\t\t\t\t0\t0\t\t0\n'
    printf '2\t1\tauto\tBert\t0\troute\thop_failed\tLeveling Guides\\\\Westfall (5-70)\t114\t26290\tabc123\t1793992260\n'
    printf '3\t1\tauto\tCara\t0\t\t\t\t0\t0\t\t0\n'
    printf '4\t1\tauto\tDana\t0\t\t\t\t0\t0\t\t0\n'
    printf '5\t1\tstaged\tEmil\t0\tquest\tturnin_ender_away\tDK\t37\t12657\tabc123\t1793992260\n' ;;
  *) exit 0 ;;
esac
FAKE
run_split live pool
exit_is "pool exits 0" 0 "$RC"
contains "pool counts the online slots" "pool: 1 of 3 slot(s) online (Bot.AutoLogin.Min 3, Max 3; 4 enabled auto" "$OUT"
contains "pool names the slots stopped bots hold" "pool: 1 slot(s) held by stopped bots (1 route hop_failed)" "$OUT"
contains "pool reports a slot neither online nor stopped" "pool: 1 slot(s) neither online nor stopped" "$OUT"
contains "pool lists the bots outside the slots" "Dana (beyond Max; offline), Emil (staged, outside the cap; offline, stopped turnin_ender_away)" "$OUT"
contains "pool lists a stopped bot with its guide step, in local time" "stopped: Bert route hop_failed - Westfall (5-70) step 114 quest 26290, at 2026-11-06 11:11 PST (build abc123)" "$OUT"
run_split live snapshot
contains "snapshot carries the pool lines under the bot count" "  pool: 1 of 3 slot(s) online" "$OUT"
rm -f "$ROOT/configs/bots.d/bots.conf"
run_split live pool
contains "pool without a bots.conf is a missing field" "pool: missing:" "$OUT"

# A boot in progress: the marker exists but readiness has not been reached.
printf '<Ctrl-C> to stop.\nloading...\n' >"$ROOT/logs/worldserver/Server.log"
run_split live snapshot
exit_is "a not-ready snapshot exits 0" 0 "$RC"
contains "a boot in progress is reported as not-ready" "readiness: not-ready" "$OUT"

# Absent evidence: each field says missing:<why>, and the command still exits 0.
rm -f "$ROOT/logs/worldserver/Server.log"
fake_docker <<'FAKE'
#!/usr/bin/env bash
exit 1
FAKE
run_split live snapshot
exit_is "a snapshot with missing evidence exits 0" 0 "$RC"
contains "a missing log is a missing readiness field" "readiness: missing:" "$OUT"
contains "a failed version is a missing binary field" "binary: missing:" "$OUT"
contains "a failed db query is a missing bots field" "bots: missing:" "$OUT"
contains "a failed migration query is a missing field" "world=missing:" "$OUT"

# Restore a recording fake for the parser-level tests below (the missing-evidence one exits 1).
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
exit 0
FAKE

# ------------------------------------------------------------------ wait (roadmap 447)
# The fake docker's `inspect` prints the container state from a file, so a test can "restart" it.
export WAIT_STATE="$TMP/wait-state"
printf 'running 2026-10-11T00:00:00Z\n' >"$WAIT_STATE"
fake_docker <<'FAKE'
#!/usr/bin/env bash
[ "$1" = inspect ] || exit 1
[ -s "$WAIT_STATE" ] || exit 1
cat "$WAIT_STATE"
FAKE
WLOG="$ROOT/stacks/active/testslice/logs/worldserver"
mkdir -p "$WLOG"
printf 'Bot a: step\nBot a: survey #1\nBot b: step\n' >"$WLOG/Bots.log"
run_split testslice wait --log Bots.log --grep 'survey #1|find looted' --timeout 5 --interval 0.2
exit_is "wait: an existing match exits 0" 0 "$RC"
contains "wait: verdict line" "matched /survey #1|find looted/ x1" "$OUT"
contains "wait: prints the matching line" "Bot a: survey #1" "$OUT"
( sleep 0.6; printf 'Bot a: find looted\n' >>"$WLOG/Bots.log" ) &
run_split testslice wait --log Bots.log --grep 'survey|looted' --count 2 --timeout 5 --interval 0.2
wait
exit_is "wait --count: an appended line completes the count" 0 "$RC"
contains "wait --count: counted both" "x2" "$OUT"
run_split testslice wait --log Bots.log --grep 'survey' --from now --timeout 1 --interval 0.2
exit_is "wait --from now: an old line does not count (timeout = 1)" 1 "$RC"
contains "wait timeout: verdict names the tally" "matched 0/1" "$OUT"
( sleep 0.6; printf 'running 2026-10-11T00:05:00Z\n' >"$WAIT_STATE" ) &
run_split testslice wait --log Bots.log --grep 'never' --timeout 5 --interval 0.2
wait
exit_is "wait: a worldserver restart exits 3" 3 "$RC"
contains "wait: restart verdict" "worldserver changed" "$OUT"
: >"$WAIT_STATE"
run_split testslice wait --log Bots.log --grep 'survey' --timeout 2
exit_is "wait: no container is a usage error" 2 "$RC"
run_split testslice wait --log Bots.log --grep 'survey' --timeout 2 --no-watch
exit_is "wait --no-watch: needs no container" 0 "$RC"
run_split testslice wait --log ../x --grep 'a' --no-watch
exit_is "wait: --log is a bare file name" 2 "$RC"
run_split testslice wait --log Bots.log --grep '(' --no-watch
exit_is "wait: an invalid ERE is a usage error" 2 "$RC"
run_split testslice wait --log Bots.log --grep 'a' --from boot --no-watch
exit_is "wait --from boot on Bots.log needs a Server.log boot anchor" 2 "$RC"
: >"$DOCKER_LOG"
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
exit 0
FAKE

# help documents the new options (roadmap 386).
run_split --help
contains "top-level help lists snapshot" "snapshot" "$OUT"
run_split live logs --help
contains "logs --help documents --since-boot" "--since-boot" "$OUT"
contains "logs --help documents --cursor" "--cursor" "$OUT"

# ------------------------------------------------------------------ opcodes (item 562)
# The Opcode.log line contract shared with the framework's network.opcode.trace ServerScript.
OLOG="$ROOT/stacks/active/testslice/logs/worldserver/Opcode.log"
mkdir -p "$(dirname "$OLOG")"
cat >"$OLOG" <<'TRACE'
2026-10-21T05:00:00.001Z C->S [CMSG_AUTH_SESSION 0x370000 (3604480)] size=300 account=3 char=-
2026-10-21T05:00:05.500Z C->S [CMSG_CHAT_ADDON_MESSAGE 0x2D0025 (2949157)] size=57 account=3 char=Testone
2026-10-21T05:00:05.600Z S->C [SMSG_CHAT 0x2D0030 (2949168)] size=99 account=4 char=Other
2026-10-21T05:00:06.000Z C->S [CMSG_QUEST_GIVER_ACCEPT_QUEST 0x2D0040 (2949184)] size=12 account=3 char=testone
not a trace line
TRACE
run_split testslice opcodes
exit_is "opcodes exits 0" 0 "$RC"
check "opcodes drops non-trace lines" 4 "$(printf '%s\n' "$OUT" | grep -c .)"
run_split testslice opcodes --account 3 --dir c2s
check "opcodes --account --dir filters exactly" 3 "$(printf '%s\n' "$OUT" | grep -c 'C->S.*account=3')"
run_split testslice opcodes --char TESTONE --opcode 'ADDON|QUEST'
check "opcodes --char is case-insensitive and --opcode an ERE" 2 "$(printf '%s\n' "$OUT" | grep -c .)"
run_split testslice opcodes --opcode CHAT --match count
check "opcodes --match count counts the filtered lines" 2 "$(printf '%s\n' "$OUT" | cut -f1)"
run_split testslice opcodes --opcode NOPE
exit_is "opcodes with no match exits 1" 1 "$RC"
run_split testslice opcodes --opcode '('
exit_is "opcodes invalid --opcode exits 2" 2 "$RC"
mv "$OLOG" "$OLOG.away"
run_split testslice opcodes
exit_is "opcodes without a trace exits 2" 2 "$RC"
contains "opcodes without a trace names the switch" "stack.sh opcode-trace testslice on" "$ERR"
mv "$OLOG.away" "$OLOG"

# ------------------------------------------------------------------ stack.sh delegation
# stack.sh is a script, not a sourceable library: run it from a scratch root that carries copies of
# the three files it sources plus a fake observe it will exec. No docker, no real stack.
SROOT="$TMP/stackroot"
mkdir -p "$SROOT/tools/stack" "$SROOT/tools/observe" "$SROOT/stacks/active/testslice"
cp "$REAL/stack.sh" "$SROOT/stack.sh"
cp "$REAL/tools/stack/lib.sh" "$REAL/tools/stack/runtime-trees.sh" "$REAL/tools/stack/readiness.sh" "$SROOT/tools/stack/"
printf 'COMPOSE_PROFILES=\n' >"$SROOT/stacks/active/testslice/.env"
cat >"$SROOT/tools/observe/observe" <<'FAKE'
#!/usr/bin/env bash
printf 'OBSERVE:%s\n' "$*"
exit 0
FAKE
chmod +x "$SROOT/tools/observe/observe"
# shellcheck disable=SC2329  # invoked indirectly as `run stack ...`
stack() { ( PATH="$BIN:$PATH" bash "$SROOT/stack.sh" "$@" ); }

run stack logs testslice --lines 5
exit_is "stack.sh logs --lines delegates" 0 "$RC"
contains "stack.sh logs forwards --what worldserver" "OBSERVE:testslice logs --what worldserver --lines 5" "$OUT"

run stack logs testslice --window 7 --grep foo
exit_is "stack.sh logs forwards --window" 0 "$RC"
contains "stack.sh logs forwards --window to observe" "OBSERVE:testslice logs --what worldserver --window 7 --grep foo" "$OUT"

run stack logs testslice db --no-follow
exit_is "stack.sh logs db --no-follow delegates" 0 "$RC"
contains "stack.sh logs forwards --what db" "OBSERVE:testslice logs --what db" "$OUT"
absent "stack.sh logs drops --no-follow" "--no-follow" "$OUT"

run stack console testslice 'hello world'
exit_is "stack.sh console with a line delegates" 0 "$RC"
contains "stack.sh console forwards the line" "OBSERVE:testslice console hello world" "$OUT"

run stack exec testslice echo hi
exit_is "stack.sh exec without a tty delegates" 0 "$RC"
contains "stack.sh exec forwards -- and the command" "OBSERVE:testslice exec -- echo hi" "$OUT"

OUT="$(bash "$SROOT/stack.sh" console testslice </dev/null 2>&1)" && RC=0 || RC=$?
exit_is "stack.sh console with no line and no tty is exit 2" 2 "$RC"
contains "stack.sh console hints at the observe tool" "tools/observe/observe" "$OUT"

# opcode-trace (item 562): on/off rewrite the slice's own conf idempotently and reload a running
# slice through observe console; status reads the conf; live is refused.
mkdir -p "$SROOT/stacks/active/testslice/configs"
SCONF="$SROOT/stacks/active/testslice/configs/worldserver.conf"
printf 'WorldServerPort = 0\nLogger.root=5,Console Server\n' >"$SCONF"
OTBIN="$TMP/bin-otrace"; mkdir -p "$OTBIN"
# shellcheck disable=SC2016  # the fake docker expands FAKE_RUNNING itself
printf '#!/usr/bin/env bash\necho "${FAKE_RUNNING:-true}"\n' >"$OTBIN/docker"; chmod +x "$OTBIN/docker"
otrace() { ( PATH="$OTBIN:$PATH" bash "$SROOT/stack.sh" opcode-trace "$@" ); }
OUT="$(otrace testslice on 2>&1)" && RC=0 || RC=$?
exit_is "opcode-trace on exits 0" 0 "$RC"
contains "opcode-trace on reloads a running slice" "opcode trace on (reloaded)" "$OUT"
otrace testslice on >/dev/null 2>&1
check "opcode-trace on twice keeps one logger line" 1 "$(grep -c '^Logger.network.opcode.trace=1,Opcode$' "$SCONF")"
check "opcode-trace on writes the appender" 1 "$(grep -c '^Appender.Opcode=2,1,0,/logs/Opcode.log,a,' "$SCONF")"
contains "opcode-trace status reads on" "opcode trace: on" "$(otrace testslice status)"
OUT="$(FAKE_RUNNING=false otrace testslice off 2>&1)" && RC=0 || RC=$?
exit_is "opcode-trace off exits 0" 0 "$RC"
contains "opcode-trace off on a stopped slice does not reload" "applies at the next start" "$OUT"
check "opcode-trace off restores the conf" "$(printf 'WorldServerPort = 0\nLogger.root=5,Console Server')" "$(cat "$SCONF")"
contains "opcode-trace status reads off" "opcode trace: off" "$(otrace testslice status)"
OUT="$(otrace live on 2>&1)" && RC=0 || RC=$?
check "opcode-trace live is refused" 1 "$([ "$RC" -ne 0 ] && echo 1 || echo 0)"
contains "opcode-trace live names the reason" "slice-only" "$OUT"

# ------------------------------------------------------------------ Python port: usage + parser
# These lock the contract the Python rewrite added to (or tightened from) the bash: the header is
# the usage text, and a value flag with no value is a clean usage error instead of a set -u crash.
run_split --help
exit_is "observe --help exits 0" 0 "$RC"
contains "observe --help prints the observe header" "observe - look at a running stack" "$OUT"

run_split -h
exit_is "observe -h exits 0" 0 "$RC"

run_split
exit_is "observe with no args is a usage error" 2 "$RC"
contains "observe with no args prints the usage" "Usage: observe" "$ERR"

run_split live console --wait
exit_is "a value flag with no value is a usage error" 2 "$RC"
contains "a value flag with no value is reported" "requires an argument" "$ERR"

run_split live logs --grep
exit_is "a trailing value flag is a usage error" 2 "$RC"
contains "a trailing value flag is reported" "requires an argument" "$ERR"

# `--` ends flag parsing: everything after it is a positional arg, mapped through to exec intact.
: >"$DOCKER_LOG"
run_split live exec -- --max-lines 5
exit_is "exec after -- exits 0" 0 "$RC"
contains "exec after -- keeps --max-lines as a command arg" \
    "ARGS:exec -i wowmidnight-worldserver --max-lines 5" "$(cat "$DOCKER_LOG")"

# ------------------------------------------------------------------ check (item 452)
# A fake docker answers every mysql call with a header + the row in $DB_ROW; the log fixture is
# the live Server.log under the scratch root. Parsing happens before anything runs.
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'cell\tother\n%s\n' "$DB_ROW"
FAKE
mkdir -p "$ROOT/logs/worldserver"
printf 'alpha one\nalpha two\nbeta\n' >"$ROOT/logs/worldserver/Server.log"
printf 'bots a\n' >"$ROOT/logs/worldserver/Bots.log"
export DB_ROW=$'10\tzz'
CHK="$TMP/c.check"
chk() { printf '%s\n' "$@" >"$CHK"; run_split live check "$CHK"; }

: >"$CHK"
run_split live check "$CHK"
exit_is "empty check file exits 0" 0 "$RC"
contains "empty check file verdict" "check: 0 passed, 0 failed" "$OUT"

chk '# comment' '' 'db "select 1" == 10' 'db world "SELECT 1" > 9' 'db "show tables" ~= ^1' \
    'log "alpha" == 2' 'log Bots.log "bots" >= 1' 'log "^beta$" != 0' 'db "select 1" == 10.0'
exit_is "all-pass check exits 0" 0 "$RC"
contains "all-pass verdict" "check: 7 passed, 0 failed" "$OUT"
contains "numeric compare: 10 > 9 passes (string compare would not)" "PASS  4  db  10 > 9" "$OUT"
contains "10 == 10.0 numerically" "PASS  9  db  10 == 10.0" "$OUT"

chk 'db "select 1" == 11' 'log "alpha" < 2' 'log "nomatch" == 0' 'db "select 1" ~= ^2' 'db "select 1" <= 9' 'log Nope.log "x" == 0'
exit_is "any failure exits 1" 1 "$RC"
contains "failure verdict" "check: 1 passed, 5 failed" "$OUT"
contains "FAIL row shows got op want" "FAIL  1  db  10 == 11" "$OUT"
contains "missing log is a FAIL" "FAIL  6  log  missing == 0" "$OUT"

DB_ROW=abc chk 'db "select 1" < abd' 'db "select 1" > abd'
contains "string compare when not numeric" "PASS  1  db  abc < abd" "$OUT"
contains "string compare fails the other way" "FAIL  2  db  abc > abd" "$OUT"

chk 'db "select 1" == 10' 'log "alpha" == 2'
run_split live check --json "$CHK"
contains "json row" '"line": 1, "kind": "db", "ok": true, "got": "10", "op": "==", "want": "10"' "$OUT"

: >"$DOCKER_LOG"
chk 'db "select 1" == 10' 'db "DROP TABLE x" == 1'
exit_is "non-SELECT db line is a parse error" 2 "$RC"
contains "refusal names the line" "line 2" "$ERR"
[ ! -s "$DOCKER_LOG" ] && printf 'PASS  parse error runs nothing\n' || { printf 'FAIL  parse error ran docker\n' >&2; FAILS=$((${FAILS:-0}+1)); }
chk 'db "update t set a=1" == 1'
exit_is "UPDATE refused" 2 "$RC"
chk 'db "select 1; delete from t" == 1'
exit_is "a second statement after a SELECT refused" 2 "$RC"
chk 'db "select 1;" == 10'
exit_is "a trailing semicolon is fine" 0 "$RC"
chk 'db "select 1" ?? 1'
exit_is "unknown op is a parse error" 2 "$RC"
chk 'bogus "x" == 1'
exit_is "unknown kind is a parse error" 2 "$RC"
chk 'db "select 1 == 1'
exit_is "unbalanced quote is a parse error" 2 "$RC"
chk 'log "(" == 1'
exit_is "invalid log regex is exit 2" 2 "$RC"
chk 'log "alpha" == many'
exit_is "log count must be numeric" 2 "$RC"

# ------------------------------------------------------------------ wait conditions + wth (item 548)
# One fake docker for the live target: `inspect` is the container state, `exec ... mysql` answers
# the row in $W_DB (a file, so a test can change it mid-wait), `exec -i ... bash -s` (the console)
# answers the text in $W_CON.
export W_DB="$TMP/w-db" W_CON="$TMP/w-con"
printf 'running 2026-10-11T00:00:00Z\n' >"$WAIT_STATE"
fake_docker <<'FAKE'
#!/usr/bin/env bash
case "$1" in
  inspect) [ -s "$WAIT_STATE" ] && cat "$WAIT_STATE" || exit 1 ;;
  exec)
    case " $* " in
      *" mysql "*) printf 'online\n'; cat "$W_DB" ;;
      *) cat >/dev/null 2>&1 || true; cat "$W_CON" ;;
    esac ;;
  *) exit 1 ;;
esac
FAKE
SLOG="$ROOT/logs/worldserver/Server.log"
start=$(date +%s)
run_split live wait --for 1 --interval 0.2
exit_is "wait --for: the soak ends 0" 0 "$RC"
contains "wait --for: verdict" "soaked 1s; worldserver up throughout" "$OUT"
( sleep 0.5; printf 'running 2026-10-11T00:09:00Z\n' >"$WAIT_STATE" ) &
run_split live wait --for 5 --interval 0.2
wait
exit_is "wait --for: a restart mid-soak exits 3" 3 "$RC"
printf 'running 2026-10-11T00:00:00Z\n' >"$WAIT_STATE"
run_split live wait --for 1 --grep x
exit_is "wait: --for with --grep is a usage error" 2 "$RC"
run_split live wait --for 1 --db 'select 1'
exit_is "wait: two conditions are a usage error" 2 "$RC"
run_split live wait
exit_is "wait: no condition is a usage error" 2 "$RC"
printf '0\n' >"$W_DB"
( sleep 0.6; printf '1\n' >"$W_DB" ) &
run_split live wait --online Andra,Bob --timeout 5 --interval 0.2
wait
exit_is "wait --online: holds once the count query turns 1" 0 "$RC"
contains "wait --online: verdict" "held: db [SELECT COUNT(*) = 2 AS online FROM characters WHERE online = 1 AND name IN ('Andra','Bob')] = 1" "$OUT"
printf 'NULL\n' >"$W_DB"
run_split live wait --db 'SELECT max(level) FROM characters' --timeout 1 --interval 0.2
exit_is "wait --db: NULL is not truthy (timeout 1)" 1 "$RC"
contains "wait --db timeout: prints the last reading" "last reading:" "$OUT"
run_split live wait --db 'UPDATE characters SET level=1' --timeout 1
exit_is "wait --db: a write is refused" 2 "$RC"
printf 'Bot Andra at map 0\n' >"$W_CON"
( sleep 0.6; printf 'Bot Andra at map 654\n' >"$W_CON" ) &
run_split live wait --console 'bots position Andra' --grep 'map 654' --timeout 5 --interval 0.2
wait
exit_is "wait --console: holds once the answer matches" 0 "$RC"
contains "wait --console: prints the matching line" "Bot Andra at map 654" "$OUT"
run_split live wait --console 'bots list' --timeout 1
exit_is "wait --console needs --grep" 2 "$RC"
# wth: the console answers the request id; the reply lands in Server.log after the send.
printf 'boot\n' >"$SLOG"
printf 'wth req=17 -> Andra (target)\n' >"$W_CON"
( sleep 0.5; printf 'INFO WTH reply req=1 player=Andra ok=1 json={"no":1}\nINFO WTH reply req=17 player=Andra ok=1 json={"name":"Dummy"}\n' >>"$SLOG" ) &
run_split live wth get Andra target --timeout 5
wait
exit_is "wth: a reply ok=1 exits 0" 0 "$RC"
contains "wth: prints the reply's JSON" '{"name":"Dummy"}' "$OUT"
absent "wth: another request id is not taken" '{"no":1}' "$OUT"
( sleep 0.5; printf 'INFO WTH reply req=17 player=Andra ok=0 json={"err":"boom"}\n' >>"$SLOG" ) &
run_split live wth eval Andra 'return 1+nil' --timeout 5
wait
exit_is "wth: ok=0 exits 1" 1 "$RC"
contains "wth: prints the error JSON" '"err":"boom"' "$OUT"
printf "player 'Andra' is not online\n" >"$W_CON"
run_split live wth get Andra target --timeout 2
exit_is "wth: a console refusal exits 2" 2 "$RC"
contains "wth: the refusal verbatim" "refused: player 'Andra' is not online" "$OUT"
printf 'wth req=18 -> Andra (ping)\n' >"$W_CON"
run_split live wth get Andra ping --timeout 1 --interval 0.2
exit_is "wth: no reply in --timeout exits 124" 124 "$RC"
: >"$WAIT_STATE"

# ------------------------------------------------------------------ health (item 542)
cat >"$BIN/bun" <<'FAKE'
#!/usr/bin/env bash
printf 'BUN:%s\n' "$*" >>"$DOCKER_LOG"
echo "health fake: FAILED (crash 1)"
exit "${FAKE_BUN_RC:-1}"
FAKE
chmod +x "$BIN/bun"
: >"$DOCKER_LOG"
run_split live health --since 2026-10-15T00:00:00Z
exit_is "health passes the guards exit code through" 1 "$RC"
contains "health passes stdout through" "health fake: FAILED (crash 1)" "$OUT"
contains "health calls guards.mjs health for live" "framework/lib/guards.mjs health --root $ROOT --target live --since 2026-10-15T00:00:00Z" "$(cat "$DOCKER_LOG")"
FAKE_BUN_RC=0 run_split live health --json
exit_is "health exit 0 passes through" 0 "$RC"
contains "health --json is forwarded" "--target live --json" "$(cat "$DOCKER_LOG")"
run_split bad/slice health
exit_is "health on a bad slice name is exit 2" 2 "$RC"

# ------------------------------------------------------------------ stage-save / stage-saves (item 1633)
cp "$REAL/tools/lib/landing_lock.py" "$ROOT/tools/lib/landing_lock.py"
export RUNTIME_ROOT="$TMP/runtime"
SAVED="$ROOT/stacks/active/testslice/logs/worldserver/stage/saved"
mkdir -p "$SAVED"
printf '# stack testslice\n# Andra guid 12 bot_stopped=stuck\nbot Andra\n' >"$SAVED/stuck.stage"
export SS_REPLY="$TMP/ss-reply"
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
cat >"$DOCKER_STDIN" 2>/dev/null || true
cat "$SS_REPLY"
if [ -n "${SS_BOTSLOG_LINE:-}" ]; then
    printf '%s\n' "$SS_BOTSLOG_LINE" >>"$SS_BOTSLOG"
fi
if [ -n "${SS_ROLL:-}" ]; then
    mv "$SS_BOTSLOG" "$SS_BOTSLOG.20260101"
    printf 'new file line\n' >"$SS_BOTSLOG"
fi
FAKE
export SS_BOTSLOG="$ROOT/stacks/active/testslice/logs/worldserver/Bots.log"
printf 'old line\n' >"$SS_BOTSLOG"
export SS_BOTSLOG_LINE="Stage save 'stuck.stage': 1 characters, 3 lines -> /logs/stage/saved/stuck.stage"
: >"$DOCKER_LOG"
printf "Stage save 'stuck.stage' started: 1 characters\n" >"$SS_REPLY"
run_split testslice stage-save stuck Andra --as Bob
exit_is "stage-save: a clean save exits 0" 0 "$RC"
contains "stage-save: the started reply is printed" "Stage save 'stuck.stage' started: 1 characters" "$OUT"
contains "stage-save: the written line is printed" "Stage save 'stuck.stage': 1 characters, 3 lines" "$OUT"
contains "stage-save: .stage is added and the line sent" "WOW_RA_LINE='bots stage save stuck.stage Andra as Bob'" "$(cat "$DOCKER_STDIN")"
SAVEDIR="$RUNTIME_ROOT/stage-saves/testslice"
COPY="$(find "$SAVEDIR" -name "2*-stuck.stage" | head -1)"
check "stage-save: a stamped UTC copy is written" "yes" "$(basename "${COPY:-none}" | grep -qE '^[0-9]{8}T[0-9]{6}Z-stuck\.stage$' && echo yes || echo no)"
check "stage-save: the copy matches the written file" "yes" "$(cmp -s "$COPY" "$SAVED/stuck.stage" && echo yes || echo no)"
contains "stage-save: prints the next command" "next: ./stack.sh stage testslice $COPY" "$OUT"
printf '# stack testslice\n# Andra guid 12\nbot Andra v2\n' >"$SAVED/stuck.stage"
run_split testslice stage-save stuck Andra
exit_is "stage-save: a second save exits 0" 0 "$RC"
contains "stage-save: latest- is refreshed" "v2" "$(cat "$SAVEDIR/latest-stuck.stage")"
run_split testslice stage-save ../evil Andra
exit_is "stage-save: a path name is refused" 2 "$RC"
run_split testslice stage-save .hidden Andra
exit_is "stage-save: a leading dot is refused" 2 "$RC"
run_split testslice stage-save 'a b' Andra
exit_is "stage-save: a name with a space is refused" 2 "$RC"
: >"$DOCKER_LOG"
run_split testslice stage-save ../evil Andra
absent "stage-save: a refused name never reaches the console" "ARGS:" "$(cat "$DOCKER_LOG")"
printf 'No such character: Zed\n' >"$SS_REPLY"
rm -f "$SAVEDIR"/*
run_split testslice stage-save stuck Zed
exit_is "stage-save: a reply without the started line exits 1" 1 "$RC"
contains "stage-save: the reply is printed on failure" "No such character: Zed" "$OUT"
check "stage-save: no copy without started" "0" "$(find "$SAVEDIR" -type f | wc -l)"
printf "Stage save 'stuck.stage' started: 1 characters\n" >"$SS_REPLY"
SS_BOTSLOG_LINE="Stage save 'stuck.stage' failed: character 'Zed' not found" run_split testslice stage-save stuck Zed --timeout 3
exit_is "stage-save: a failed line exits 1" 1 "$RC"
contains "stage-save: the failure reason is printed" "character 'Zed' not found" "$OUT$ERR"
check "stage-save: no copy after failed" "0" "$(find "$SAVEDIR" -type f | wc -l)"
SS_BOTSLOG_LINE="" run_split testslice stage-save stuck Andra --timeout 1
exit_is "stage-save: no written line within --timeout exits 1" 1 "$RC"
check "stage-save: no copy without the written line" "0" "$(find "$SAVEDIR" -type f | wc -l)"
SS_ROLL=1 run_split testslice stage-save stuck Andra --timeout 3
exit_is "stage-save: a Bots.log roll between send and written still finds the line" 0 "$RC"
contains "stage-save: written line read from the rotated file" "Stage save 'stuck.stage': 1 characters, 3 lines" "$OUT"
check "stage-save: copy made after the roll" "1" "$(find "$SAVEDIR" -name 'latest-stuck.stage' | wc -l)"
run_split testslice stage-saves
exit_is "stage-saves: lists" 0 "$RC"
contains "stage-saves: the file is listed" "-stuck.stage" "$OUT"
contains "stage-saves: the header characters are shown" "Andra guid 12" "$OUT"
absent "stage-saves: latest- is not listed" "latest-" "$OUT"
run_split live stage-saves
contains "stage-saves: an empty target says so" "no stage saves for live" "$OUT"

# ------------------------------------------------------------------ mark / wait --cursor (item 1633)
BL="$ROOT/stacks/active/testslice/logs/worldserver/Bots.log"
CUR="$TMP/mark.cursor"
rm -f "$BL".2*
printf 'before the mark ZZ\n' >"$BL"
run_split testslice mark --log Bots.log "$CUR"
exit_is "mark: exits 0" 0 "$RC"
check "mark: writes the byte size" "$(wc -c <"$BL")" "$(cat "$CUR")"
run_split testslice wait --log Bots.log --grep 'ZZ' --cursor "$CUR" --timeout 1 --interval 0.2 --no-watch
exit_is "wait --cursor: a line before the mark does not match" 1 "$RC"
printf 'after the mark ZZ\n' >>"$BL"
run_split testslice wait --log Bots.log --grep 'ZZ' --cursor "$CUR" --timeout 3 --interval 0.2 --no-watch
exit_is "wait --cursor: a line written between mark and wait matches" 0 "$RC"
contains "wait --cursor: it is the later line" "after the mark ZZ" "$OUT"
absent "wait --cursor: not the earlier line" "before the mark" "$OUT"
printf 'x\n' >>"$BL"
run_split testslice mark --log Bots.log "$CUR"
printf 'in the old file ZZ\n' >>"$BL"
mv "$BL" "$BL.20260102"
printf 'in the new file ZZ\n' >"$BL"
run_split testslice wait --log Bots.log --grep 'ZZ' --count 2 --cursor "$CUR" --timeout 3 --interval 0.2 --no-watch
exit_is "wait --cursor: a roll between mark and line matches both files" 0 "$RC"
contains "wait --cursor: the rotated copy's line" "in the old file ZZ" "$OUT"
contains "wait --cursor: the new file's line" "in the new file ZZ" "$OUT"
run_split testslice wait --grep 'ZZ' --cursor "$CUR" --from now
exit_is "wait: --cursor with --from is a usage error" 2 "$RC"
rm -f "$BL".2*
printf "old line\n" >"$BL"

finish "observe selftest"
