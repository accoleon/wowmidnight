#!/usr/bin/env bash
#
# ra-client.sh - one Remote Access console line, run INSIDE the worldserver container.
#
# observe pipes this file into `docker exec -i <container> bash -s` (roadmap item 431); it is never
# installed in the image, so it uses only what the runtime image already carries: bash and its
# /dev/tcp redirection (the image is `trinitycore/circle-ci:debian-13-runner`, Debian's bash). No
# nc/socat/python is assumed.
#
# Variables (observe prepends them as shell assignments to this script on the exec's stdin pipe, so
# the password is in neither the docker argv nor the container environment):
#   WOW_RA_HOST   host to reach (default 127.0.0.1; the container-local RA listener)
#   WOW_RA_PORT   the worldserver's Ra.Port
#   WOW_RA_USER   an account with SecurityLevel >= Ra.MinLevel and RealmID -1
#   WOW_RA_PASS   its password
#   WOW_RA_LINE   the console line to run (may be empty for a prompt round-trip); several, one per text line
#   WOW_RA_TIMEOUT  per-read timeout in seconds (default 30)
#
# Protocol (trinitycore/src/server/worldserver/RemoteAccess/RASession.cpp):
#   * the server waits up to 1 s for a telnet negotiation before it prompts. Bytes that arrive in
#     that wait end it: the server takes them in ONE read, drops them and answers 0xFF 0xF0. So we
#     send IAC NOP (0xFF 0xF1) in a single write right after the connect;
#   * a reply that does not start with 0xFF 0xF0 means the server prompted before our two bytes
#     arrived, and holds them as the start of the user name: we reconnect once, send nothing before
#     the prompt, and let the server's wait run out;
#   * "Authentication Required\r\n" then "Username: ", we send "<user>\r\n";
#   * "Password: ", we send "<pass>\r\n";
#   * on success the motd follows, then "TC>" (no newline); on failure "Authentication failed" and
#     the socket closes;
#   * after each line the next "TC>" is the prompt;
#   * "quit" answers "Bye" and ends the session.
#
# stdout carries ONLY the command's answer; every diagnostic goes to stderr.
set -uo pipefail
# Bytes, not characters: 0xFF 0xF0 is not valid UTF-8, and everything else passes through unchanged.
LC_ALL=C

host="${WOW_RA_HOST:-127.0.0.1}"
port="${WOW_RA_PORT:?ra-client: WOW_RA_PORT is not set}"
user="${WOW_RA_USER:?ra-client: WOW_RA_USER is not set}"
pass="${WOW_RA_PASS:?ra-client: WOW_RA_PASS is not set}"
line="${WOW_RA_LINE-}"
read_timeout="${WOW_RA_TIMEOUT:-30}"

# A pipe, not a tty: the RA session is a plain TCP socket.
connect() {
    exec 3<>"/dev/tcp/${host}/${port}" || {
        printf 'ra-client: cannot connect to %s:%s\n' "$host" "$port" >&2
        exit 3
    }
}

connect
# No newline in the format: bash writes both bytes in one write.
printf '\xff\xf1' >&3
negotiated=""
IFS= read -r -N 2 -t "$read_timeout" -u 3 negotiated
if [ "$negotiated" != $'\xff\xf0' ]; then
    exec 3>&-
    connect
fi

RA_BUF=""
# drain_until <marker>: read into RA_BUF until it ends with <marker>. Returns 1 on EOF.
# Each read stops at the marker's last character (`read -d`), so a prompt with no newline after it
# ("Username: ", "TC>") ends a read instead of waiting out the timeout. No marker holds its last
# character anywhere else, so a whole marker always ends one chunk: only that chunk's tail is
# compared, and the chunks are joined once at the end, which keeps a large reply linear in its size.
drain_until() {
    local marker="$1" chunk="" held="" delim="${1: -1}" n=${#1}
    local -a parts=()
    RA_BUF=""
    while :; do
        if IFS= read -r -d "$delim" -t "$read_timeout" -u 3 chunk; then
            chunk="$held$chunk$delim"
            held=""
            parts+=("$chunk")
            if [ "${chunk: -n}" = "$marker" ]; then
                printf -v RA_BUF '%s' "${parts[@]}"
                return 0
            fi
        elif [ -n "$chunk" ]; then
            held+="$chunk"            # a timeout with partial input: keep it and keep reading
        else
            parts+=("$held")
            printf -v RA_BUF '%s' "${parts[@]}"
            return 1
        fi
    done
}

drain_until "Username: " || { printf 'ra-client: no Username prompt: %s\n' "$RA_BUF" >&2; exit 4; }
printf '%s\r\n' "$user" >&3
drain_until "Password: " || { printf 'ra-client: no Password prompt: %s\n' "$RA_BUF" >&2; exit 4; }
printf '%s\r\n' "$pass" >&3
drain_until "TC>" || { printf 'ra-client: authentication failed or the server closed: %s\n' "$RA_BUF" >&2; exit 4; }

# Several lines run one after the other in this one session; the answers follow each other.
while IFS= read -r one || [ -n "$one" ]; do
    printf '%s\r\n' "$one" >&3
    drain_until "TC>" || { printf 'ra-client: no prompt after the command: %s\n' "$RA_BUF" >&2; exit 4; }
    # Everything the server sent before the closing prompt is the answer.
    printf '%s' "${RA_BUF%TC>}"
done <<<"$line"

# End the session politely; a failure here does not change the command's result.
printf 'quit\r\n' >&3
drain_until "Bye" >/dev/null 2>&1 || true
exec 3<&- 2>/dev/null || true
exec 3>&- 2>/dev/null || true
exit 0
