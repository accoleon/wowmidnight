#!/usr/bin/env bash
# tools/stack/lib.sh - the shell vocabulary every stack script shares.
#
# Sourced (never executed) by stack.sh, client.sh and dev-loop.sh, and it has no side effects:
# it is sourced after the caller has set ROOT but before it parses its own arguments. One
# definition each means an `info` line and a `docker exec … mysql` call read the same in every
# script, and a fix lands once. Keep ROOT-dependent paths out of here.

log()  { printf '\n=== %s ===\n' "$*"; }
info() { printf '  %s\n' "$*"; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

# dbq [-i] <db-container> [mysql args...] - the one MySQL invocation.
# The credentials and the `docker exec` shape were repeated at 16 sites across the stack scripts;
# every one ran exactly this command. `-i` is for a call that pipes SQL on stdin.
dbq() {
    local docker_args=()
    case "${1:-}" in -i) docker_args+=(-i); shift ;; esac
    docker exec "${docker_args[@]}" "$1" mysql -uroot -ptrinitycore "${@:2}"
}
