#!/usr/bin/env bash
#
# observe-console-eof.sh - the item-431 guard: `observe <target> console "<cmd>"` must NEVER deliver
# an EOF to the worldserver's stdin.
#
# The worldserver's CLI halts the whole process on `else if (feof(stdin)) World::StopNow(...)`
# (trinitycore .../CommandLine/CliRunnable.cpp:174-176), and `script -qec` turns a *closed* stdin
# into a ^D (0x04) on the pty, which `docker attach` carries to the container's stdin. The old
# op_console wrote the line and closed its pipe -> every call stopped the server. This suite runs
# op_console against a FAKE docker (no docker, no network) that records its argv and the raw bytes
# it reads on stdin, and proves:
#
#   * the attach is told to leave via docker's own detach-keys sequence (`--detach-keys=ctrl-]`),
#   * the command line is written first, then the 0x1d detach byte,
#   * the stream never carries 0x04 and the fake docker never sees EOF before the detach,
#   * live -> wowmidnight-worldserver, slice -> wow-testslice-worldserver.
#
# The fake docker puts its pty in raw mode like the real attach does, so the line discipline cannot
# eat the 0x1d before the client sees it (the same reason the pty passes ctrl-] through).
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../.." && pwd)"
SRC="$REAL/tools/observe/observe"
[ -f "$SRC" ] || { echo "missing $SRC" >&2; exit 2; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

BIN="$TMP/bin-observe431-$$"
ROOT="$TMP/root"
TMPF="$TMP/tmpfiles"
mkdir -p "$BIN" "$ROOT/tools/observe" "$ROOT/tools/lib" "$ROOT/stacks/active/testslice" "$TMPF"
cp "$SRC" "$ROOT/tools/observe/observe"
# observe imports the stdlib bounded-output port by path (roadmap 384).
cp "$REAL/tools/lib/bounded_out.py" "$ROOT/tools/lib/bounded_out.py"

export DOCKER_LOG="$TMP/docker-args.log"
export DOCKER_STDIN="$TMP/docker-stdin.bin"

# A fake docker: log argv, answer, then read stdin byte-by-byte until it sees the 0x1d detach byte
# (docker's detach-keys exit). If it hits EOF first, record that - an early close is the bug.
cat >"$BIN/docker" <<'FAKE'
#!/usr/bin/env python3
import os
import sys
import termios
import tty

with open(os.environ["DOCKER_LOG"], "a") as f:
    f.write("ARGS:" + " ".join(sys.argv[1:]) + "\n")
sys.stdout.buffer.write(b"ANSWER: pong\n")
sys.stdout.buffer.flush()

try:
    # Emulate the real attach: deliver bytes raw, not through canonical buffering. TCSANOW, never
    # TCSAFLUSH, so the command line already queued behind a newline is not discarded.
    tty.setraw(0, termios.TCSANOW)
except Exception:
    pass

with open(os.environ["DOCKER_STDIN"], "wb") as f:
    while True:
        ch = os.read(0, 1)
        if not ch:
            f.write(b"<EOF>")
            f.flush()
            break
        f.write(ch)
        f.flush()  # one byte at a time, so a kill still leaves what was delivered
        if ch == b"\x1d":
            break
FAKE
chmod +x "$BIN/docker"

# shellcheck source-path=SCRIPTDIR source=./harness.sh
source "$HERE/harness.sh"

obs() { PATH="$BIN:$PATH" TMPDIR="$TMPF" "$ROOT/tools/observe/observe" "$@"; }

# byte_present <file> <hex-byte> - one whitespace-separated token per byte, matched exactly (so
# "1d" never matches a longer hex run where it only appears as a substring).
byte_present() {
    od -An -tx1 "$1" | tr -s ' \n' '\n' | grep -qx "$2"
}

run_case() { # target expected-container line
    local target="$1" container="$2" line="$3"
    : >"$DOCKER_LOG"
    : >"$DOCKER_STDIN"
    run obs "$target" console --wait 6 "$line"
    exit_is "$target console exits 0" 0 "$RC"
    contains "$target answer is printed" "ANSWER: pong" "$OUT"
    contains "$target maps to $container" "ARGS:attach --sig-proxy=false --detach-keys=ctrl-] $container" "$(cat "$DOCKER_LOG")"
    contains "$target wrote the command line" "$line" "$(cat "$DOCKER_STDIN" 2>/dev/null)"
    if byte_present "$DOCKER_STDIN" 1d; then
        printf 'PASS  %s detached with docker detach keys (0x1d)\n' "$target"
    else
        printf 'FAIL  %s never sent the detach byte 0x1d (stdin closed instead?)\n' "$target" >&2
        od -An -tx1 "$DOCKER_STDIN" >&2
        FAILED=1
    fi
    if byte_present "$DOCKER_STDIN" 04; then
        printf 'FAIL  %s sent ^D (0x04) to the worldserver stdin\n' "$target" >&2
        FAILED=1
    else
        printf 'PASS  %s never sent 0x04 to the worldserver stdin\n' "$target"
    fi
    absent "$target never saw EOF before detaching" "<EOF>" "$(cat "$DOCKER_STDIN" 2>/dev/null)"
}

run_case live wowmidnight-worldserver "hello"
run_case testslice wow-testslice-worldserver "hello"

finish observe-console-eof
