#!/usr/bin/env bash
#
# observe-console-eof.sh - the item-431 guard: `observe <target> console "<cmd>"` must never touch
# the worldserver's stdin.
#
# The worldserver's CLI halts the whole process on `else if (feof(stdin)) World::StopNow(...)`
# (trinitycore .../CommandLine/CliRunnable.cpp:174-176). The old one-shot path used `docker attach`
# (whose stdin IS the server's stdin) and only papered over it by detaching with docker's keys -
# which a slice run proved unreliable (a 0x1d reached the server as readline's character-search,
# item 355). The fix (item 431) routes one-shot lines through the worldserver's Remote Access
# listener: `docker exec -i <container> bash -s` runs tools/observe/ra-client.sh in its OWN process,
# so nothing observe does can reach the server's stdin, and `attach` no longer appears at all.
#
# This suite runs the whole path offline: a fake docker on PATH execs the piped client script, and a
# loopback fake RA server records the wire. It proves:
#
#   * the argv is `exec -i ... bash -s`, never `attach` (live -> wowmidnight-worldserver, slice ->
#     wow-testslice-worldserver);
#   * the piped client is tools/observe/ra-client.sh;
#   * the wire carries the login (Username/Password), the command line and `quit`;
#   * the server's answer reaches observe's stdout.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../.." && pwd)"
SRC="$REAL/tools/observe/observe"
CLIENT="$REAL/tools/observe/ra-client.sh"
[ -f "$SRC" ] || { echo "missing $SRC" >&2; exit 2; }
[ -f "$CLIENT" ] || { echo "missing $CLIENT" >&2; exit 2; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

BIN="$TMP/bin-observe431-$$"
ROOT="$TMP/root"
TMPF="$TMP/tmpfiles"
mkdir -p "$BIN" "$ROOT/tools/observe" "$ROOT/tools/lib" "$ROOT/stacks/active/testslice" "$TMPF"
cp "$SRC" "$ROOT/tools/observe/observe"
cp "$CLIENT" "$ROOT/tools/observe/ra-client.sh"
cp "$REAL/tools/lib/bounded_out.py" "$ROOT/tools/lib/bounded_out.py"

export DOCKER_LOG="$TMP/docker-args.log"
export DOCKER_STDIN="$TMP/docker-stdin.ra"
export RA_LOG="$TMP/ra-wire.log"

# The fake RA server: two logins (live then slice). It records the account, the command line and the
# quit, and answers each command with the same "ANSWER: pong" the fake docker used to print.
python3 - "$TMP/port" "$RA_LOG" <<'PY' &
import socket
import sys

portfile, logfile = sys.argv[1], sys.argv[2]
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", 0))
srv.listen(2)
with open(portfile, "w") as f:
    f.write(str(srv.getsockname()[1]))


def recvline(conn):
    buf = b""
    while not buf.endswith(b"\r\n"):
        ch = conn.recv(1)
        if not ch:
            return None
        buf += ch
    return buf[:-2]


with open(logfile, "w") as log:
    for _ in range(2):
        conn, _ = srv.accept()
        conn.sendall(b"Authentication Required\r\nUsername: ")
        user = recvline(conn)
        conn.sendall(b"Password: ")
        password = recvline(conn)
        conn.sendall(b"Welcome to the server\r\n\r\nTC>")
        command = recvline(conn)
        conn.sendall(b"ANSWER: pong\r\nTC>")
        quit_ = recvline(conn)
        conn.sendall(b"Bye\r\n")
        conn.close()
        log.write("user=%r pass=%r line=%r quit=%r\n"
                  % (user, password, command, quit_))
        log.flush()
srv.close()
PY
SRV=$!
for _ in $(seq 1 100); do [ -f "$TMP/port" ] && break; sleep 0.05; done
PORT="$(cat "$TMP/port" 2>/dev/null || true)"
[ -n "$PORT" ] || { echo "FAIL  the fake RA server never bound a port" >&2; kill "$SRV" 2>/dev/null; exit 2; }

# The fake docker records its argv, saves the piped client script, and runs it (its OWN process; the
# worldserver's stdin is nowhere in sight).
cat >"$BIN/docker" <<'FAKE'
#!/usr/bin/env bash
printf 'ARGS:%s\n' "$*" >>"$DOCKER_LOG"
cat >"$DOCKER_STDIN"
exec bash "$DOCKER_STDIN"
FAKE
chmod +x "$BIN/docker"

# shellcheck source-path=SCRIPTDIR source=./harness.sh
source "$HERE/harness.sh"

export WOW_RA_USER="1#1"
export WOW_RA_PASS="secret"
export WOW_RA_PORT="$PORT"
# shellcheck disable=SC2329  # invoked indirectly through run_case
obs() { PATH="$BIN:$PATH" TMPDIR="$TMPF" "$ROOT/tools/observe/observe" "$@"; }

run_case() { # target expected-container line
    local target="$1" container="$2" line="$3"
    : >"$DOCKER_LOG"
    : >"$DOCKER_STDIN"
    run obs "$target" console --wait 6 "$line"
    exit_is "$target console exits 0" 0 "$RC"
    contains "$target answer is printed" "ANSWER: pong" "$OUT"
    contains "$target maps to $container" "exec -i $container bash -s" "$(cat "$DOCKER_LOG")"
    absent "$target never uses docker attach" "attach" "$(cat "$DOCKER_LOG")"
    contains "$target pipes the RA client on stdin" "/dev/tcp" "$(cat "$DOCKER_STDIN" 2>/dev/null)"
    contains "$target pipes the login on stdin" "WOW_RA_USER='1#1'" "$(cat "$DOCKER_STDIN" 2>/dev/null)"
    contains "$target pipes the password on stdin, not argv" "WOW_RA_PASS=secret" "$(cat "$DOCKER_STDIN" 2>/dev/null)"
    absent "$target keeps the password out of docker argv" "secret" "$(cat "$DOCKER_LOG")"
    contains "$target client ends with quit" "quit" "$(cat "$DOCKER_STDIN" 2>/dev/null)"
}

run_case live wowmidnight-worldserver ".server info"
run_case testslice wow-testslice-worldserver ".bots list"

wait "$SRV" 2>/dev/null || true
WIRE="$(cat "$RA_LOG" 2>/dev/null || true)"
check "the RA wire has two sessions" 2 "$(printf '%s\n' "$WIRE" | grep -c '^user=')"
contains "the wire carries the account" "user=b'1#1' pass=b'secret'" "$WIRE"
contains "the wire carries the live line" "line=b'.server info'" "$WIRE"
contains "the wire carries the slice line" "line=b'.bots list'" "$WIRE"
contains "the wire carries quit" "quit=b'quit'" "$WIRE"

finish observe-console-eof
