#!/usr/bin/env bash
#
# selftest.sh - the `observe <live|SLICE> console` contract, offline (no docker, no network).
#
# `observe` derives its root from its own path, so the tool is copied into a scratch root and the
# only docker it can reach is a fake on PATH. A real `script`/`setsid` runs, which is deliberate:
# the point of the cancellation cases is that the pty child (script runs the attach in its OWN
# session) dies too.
#
#   console        -> `docker attach wow-<slice>-worldserver` / live -> `wowmidnight-worldserver`
#   --max-lines    -> caps cleaned stdout, `observe: truncated (N lines omitted)` on stderr, exit 0
#   --max-bytes    -> same for bytes
#   --wait         -> a never-exiting attach is killed by the deadline; no child survives
#   SIGTERM        -> observe's own signal kills the child and removes the temp file
#   --max-* bounds -> a bad value is a usage error (exit 2)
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
mkdir -p "$BIN" "$ROOT/tools/observe" "$ROOT/stacks/active/testslice" "$TMPF"
cp "$SRC" "$ROOT/tools/observe/observe"
export DOCKER_LOG="$TMP/docker-args.log"
MARKER="bin-observe381-$$"

# shellcheck source=tools/tests/harness.sh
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
: >"$DOCKER_LOG"
fake_docker <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
printf 'ANSWER: pong\n'
FAKE
run obs live console --wait 3 'hello'
exit_is "live console exits 0" 0 "$RC"
contains "live console answers" "ANSWER: pong" "$OUT"
absent "live console drops the echoed line" "hello" "$OUT"
contains "live maps to wowmidnight-worldserver" "ARGS:attach wowmidnight-worldserver" "$(cat "$DOCKER_LOG")"

: >"$DOCKER_LOG"
run obs testslice console --wait 3 'hello'
exit_is "slice console exits 0" 0 "$RC"
contains "slice maps to wow-testslice-worldserver" "ARGS:attach wow-testslice-worldserver" "$(cat "$DOCKER_LOG")"

# ------------------------------------------------------------------ --max-lines
fake_docker <<'FAKE'
#!/usr/bin/env bash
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

# ------------------------------------------------------------------ --max-bytes
fake_docker <<'FAKE'
#!/usr/bin/env bash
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
trap '' HUP TERM INT
while true; do printf 'NOISE\n'; sleep 0.05; done
FAKE
start=$(date +%s)
run timeout 20 "$OBS" live console --wait 2 'hello'
elapsed=$(( $(date +%s) - start ))
exit_is "a never-exiting attach is killed by --wait, exiting 0" 0 "$RC"
if [ "$elapsed" -le 5 ]; then
    printf 'PASS  --wait deadline returns within wait+3s (%ss)\n' "$elapsed"
else
    printf 'FAIL  --wait deadline took %ss (want <= 5s)\n' "$elapsed" >&2
    FAILED=1
fi
sleep 0.5
if pgrep -f "$MARKER" >/dev/null 2>&1 || pgrep -f 'docker attach wowmidnight-worldserver' >/dev/null 2>&1; then
    printf 'FAIL  no script/docker child survives the --wait kill\n' >&2
    pgrep -af "$MARKER" >&2 || true
    pgrep -af 'docker attach wowmidnight-worldserver' >&2 || true
    FAILED=1
else
    printf 'PASS  no script/docker child survives the --wait kill\n'
fi

# ------------------------------------------------------------------ SIGTERM cleans up
"$OBS" live console --wait 60 'hello' >"$TMP/sig.out" 2>"$TMP/sig.err" &
obspid=$!
sleep 1
kill -TERM "$obspid" 2>/dev/null || true
wait "$obspid" 2>/dev/null && sigrc=0 || sigrc=$?
check "SIGTERM to observe exits 130" 130 "$sigrc"
sleep 0.5
if pgrep -f "$MARKER" >/dev/null 2>&1 || pgrep -f 'docker attach wowmidnight-worldserver' >/dev/null 2>&1; then
    printf 'FAIL  SIGTERM leaves no script/docker child\n' >&2
    pgrep -af "$MARKER" >&2 || true
    pgrep -af 'docker attach wowmidnight-worldserver' >&2 || true
    FAILED=1
else
    printf 'PASS  SIGTERM leaves no script/docker child\n'
fi
check "SIGTERM removes the temp file" "" "$(ls -A "$TMPF")"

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

finish "observe selftest"
