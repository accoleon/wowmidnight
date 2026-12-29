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
#   * the server's answer reaches observe's stdout;
#   * the client ends the server's negotiation wait with IAC NOP, and the 0xFF 0xF0 answer to it
#     never reaches stdout;
#   * a server that prompted before those bytes arrived gets a second connection without them;
#   * several lines run in one session, and UTF-8 passes through both ways.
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

# The fake RA server, one connection per argument. It models RASession::Start: `neg` waits up to 1 s
# for bytes, takes them in ONE read and answers 0xFF 0xF0 before it prompts; `late` is a server that
# prompted before the client's bytes arrived, so they stay in the input as the start of the user name.
python3 - "$TMP/port" "$RA_LOG" neg neg late neg neg neg <<'PY' &
import select
import socket
import sys

portfile, logfile, modes = sys.argv[1], sys.argv[2], sys.argv[3:]
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", 0))
srv.listen(4)
srv.settimeout(30)
with open(portfile, "w") as f:
    f.write(str(srv.getsockname()[1]))

PROMPT = b"Authentication Required\r\nUsername: "


def recvline(conn, buf):
    while b"\r\n" not in buf:
        data = conn.recv(1024)
        if not data:
            return None
        buf += data
    line, _, rest = bytes(buf).partition(b"\r\n")
    buf[:] = rest
    return line


with open(logfile, "w") as log:
    for mode in modes:
        conn, _ = srv.accept()
        conn.settimeout(30)
        buf = bytearray()
        sequence = b""
        if mode == "late":
            buf += conn.recv(2, socket.MSG_WAITALL)
            conn.sendall(PROMPT)
            held = bytes(buf)
            try:
                user = recvline(conn, buf)
            except ConnectionResetError:
                user = None
            conn.close()
            log.write("late held=%r user=%r\n" % (held, user))
            log.flush()
            continue
        if select.select([conn], [], [], 1.0)[0]:
            sequence = conn.recv(1024)
            conn.sendall(b"\xff\xf0")
        conn.sendall(PROMPT)
        user = recvline(conn, buf)
        conn.sendall(b"Password: ")
        password = recvline(conn, buf)
        conn.sendall(b"Welcome to the server\r\n\r\nTC>")
        lines = []
        while True:
            command = recvline(conn, buf)
            if command is None or command == b"quit":
                break
            lines.append(command)
            if command.startswith(b".utf8"):
                answer = "ANSWER: Zoë 龍 — ÿð\r\n".encode()
            elif command.startswith(b".second"):
                answer = b"ANSWER: second\r\n"
            else:
                answer = b"ANSWER: pong\r\n"
            conn.sendall(answer + b"TC>")
        conn.sendall(b"Bye\r\n")
        conn.close()
        log.write("sequence=%r user=%r pass=%r lines=%r quit=%r\n"
                  % (sequence, user, password, lines, command))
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

# The server prompts without 0xFF 0xF0: the client reconnects and sends nothing before the prompt.
run_case live wowmidnight-worldserver ".server info"

# Exact stdout bytes, from a UTF-8 locale: several lines in one session, then a UTF-8 line and answer.
LC_ALL=C.UTF-8 obs live console --wait 6 $'.first\n.second' >"$TMP/several.out" 2>"$TMP/several.err"
exit_is "several lines exit 0" 0 "$?"
printf 'ANSWER: pong\nANSWER: second\n' >"$TMP/several.want"
check "several lines answer in order and nothing else is printed" "" \
    "$(cmp "$TMP/several.want" "$TMP/several.out" 2>&1)"
LC_ALL=C.UTF-8 obs live console --wait 6 ".utf8 Zoë 龍" >"$TMP/utf8.out" 2>"$TMP/utf8.err"
exit_is "a UTF-8 line exits 0" 0 "$?"
printf 'ANSWER: Zoë 龍 — ÿð\n' >"$TMP/utf8.want"
check "a UTF-8 answer passes through unchanged" "" "$(cmp "$TMP/utf8.want" "$TMP/utf8.out" 2>&1)"

wait "$SRV" 2>/dev/null || true
WIRE="$(cat "$RA_LOG" 2>/dev/null || true)"
check "the RA wire has five logins" 5 "$(printf '%s\n' "$WIRE" | grep -c '^sequence=')"
check "a negotiated login sends IAC NOP in one read and no second connection" \
    "sequence=b'\\xff\\xf1' user=b'1#1' pass=b'secret' lines=[b'.server info'] quit=b'quit'" \
    "$(printf '%s\n' "$WIRE" | sed -n 1p)"
contains "the wire carries the slice line" "lines=[b'.bots list']" "$WIRE"
check "the early prompt leaves the sequence as input and gets no user name" \
    "late held=b'\\xff\\xf1' user=None" "$(printf '%s\n' "$WIRE" | sed -n 3p)"
check "the second connection sends nothing before the prompt and logs in cleanly" \
    "sequence=b'' user=b'1#1' pass=b'secret' lines=[b'.server info'] quit=b'quit'" \
    "$(printf '%s\n' "$WIRE" | sed -n 4p)"
contains "several lines go in one session" "lines=[b'.first', b'.second']" "$WIRE"
contains "the UTF-8 line reaches the server unchanged" \
    "lines=[b'.utf8 Zo\\xc3\\xab \\xe9\\xbe\\x8d']" "$WIRE"

finish observe-console-eof
