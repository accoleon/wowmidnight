#!/usr/bin/env bash
# tools/stack/lib.sh - the shell vocabulary every stack script shares.
#
# Sourced (never executed) by stack.sh, client.sh, dev-loop.sh and every host script that needs
# `log`/`info`/`die`/`dbq` (build-trinitycore.sh, update-client.sh, update-tdb.sh,
# update-trinitycore.sh, extract-client-data.sh, the tools/*-compiler importers), and it has no side
# effects: it is sourced after the caller has set ROOT but before it parses its own arguments. One
# definition each means an `info` line and a `docker exec … mysql` call read the same in every
# script, and a fix lands once. Keep ROOT-dependent paths out of here: a function takes what it
# needs as an argument (a slice name, a container name), and nothing here derives a path at source
# time. The slice vocabulary at the bottom reads the caller's $ACTIVE/$STACKS/$ROOT - set by
# stack.sh and client.sh before sourcing; a caller that never calls those functions need not set them.

log()  { printf '\n=== %s ===\n' "$*"; }
info() { printf '  %s\n' "$*"; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

# dbq [-i] <db-container> [mysql args...] - the one MySQL invocation.
# The credentials and the `docker exec` shape were repeated at 16 sites across the stack scripts;
# every one ran exactly this command. `-i` is for a call that pipes SQL on stdin.
dbq() {
    local docker_args=()
    case "${1:-}" in -i) docker_args+=(-i); shift ;; esac
    docker exec "${docker_args[@]}" "$1" mysql \
        -u"${DB_USER:-root}" -p"${DB_PASS:-trinitycore}" "${@:2}"
}

# usage_from <start-line> <file> - the script's own header comment, from <start-line> to its
# `set -euo` line, with the comment marks stripped. The file is an argument on purpose: this
# function is *defined* here, so ${BASH_SOURCE[0]} inside it names this file, not the caller's.
usage_from() { sed -n "$1,/^set -euo/p" "$2" | sed 's/^# \{0,1\}//' | sed '$d'; }

# image_exists <tag> / container_exists <name> - the existence probes `docker inspect` answers.
# (For a named container `docker container inspect` is the same lookup the bare `docker inspect`
# made; it just says which namespace is meant.)
image_exists()     { docker image inspect "$1" >/dev/null 2>&1; }
container_exists() { docker container inspect "$1" >/dev/null 2>&1; }

# online_bots <db-container> [account-id] - how many characters are online: all of them, or one
# account's. online_names <db-container> [account-id] [sql-expr] - their names, comma-separated
# (the expression defaults to `name`; a caller that wants a different projection passes it).
# Seven call sites carried this query copy-pasted, in three shapes.
online_bots() {
    local acct=""
    [ $# -ge 2 ] && acct=" AND account=$2"
    dbq "$1" -N -B characters -e "SELECT COUNT(*) FROM characters WHERE online=1${acct}"
}
online_names() {
    local acct="" expr="${3:-name}"
    [ $# -ge 2 ] && [ -n "$2" ] && acct=" AND account=$2"
    dbq "$1" -N -B characters -e "SELECT GROUP_CONCAT($expr) FROM characters WHERE online=1${acct}"
}

# The reflink vocabulary: a copy-on-write copy that falls back to a byte copy where the filesystem
# cannot reflink, because `--reflink=always` fails outright there and the caller wanted a copy, not
# an error. `-RH --preserve=all` dereferences the source *named on the command line* and keeps the
# links found inside it (a source here is one of the relocated runtime trees, i.e. a symlink).
# reflink_dir/reflink_file replace the destination through a sibling temporary, so a copy that dies
# halfway never leaves a half-tree where the destination was.
reflink_copy() { # reflink_copy <src> <dst>
    cp -RH --preserve=all --reflink=always "$1" "$2" 2>/dev/null \
        || cp -RH --preserve=all --reflink=auto "$1" "$2"
}
reflink_dir() { # reflink_dir <src> <dst>
    local src="$1" dst="$2" tmp
    mkdir -p -- "$(dirname "$dst")"
    tmp="$(dirname "$dst")/.$(basename "$dst").cow.$$"
    rm -rf -- "$tmp"
    reflink_copy "$src" "$tmp"
    rm -rf -- "$dst"
    mv -T -- "$tmp" "$dst"
}
reflink_file() { # reflink_file <src> <dst>
    local src="$1" dst="$2" tmp
    [ -f "$src" ] || die "missing source file: $src"
    mkdir -p -- "$(dirname "$dst")"
    tmp="$dst.cow.$$"
    reflink_copy "$src" "$tmp"
    mv -fT -- "$tmp" "$dst"
}

# --- slice vocabulary --------------------------------------------------------------------------
# stack.sh's reference copy of the words every slice command shares; client.sh calls the same
# functions. They read the caller's $ACTIVE/$STACKS/$ROOT, which both scripts set before sourcing.

stack_dir() { printf '%s/%s' "$ACTIVE" "$1"; }
env_file()  { printf '%s/.env' "$(stack_dir "$1")"; }

# The client's own config: exactly one `SET portal` line (the launcher refuses duplicates) and a
# modest window, so the container renders 1280x720 at a capped frame rate on the shared GPU.
wtf_set() { # wtf_set <Config.wtf> <KEY> <VALUE>
    local f="$1" k="$2" v="$3"
    [ -f "$f" ] || die "no $f (is the client tree complete?)"
    sed -i -E "/^SET ${k} /d" "$f"
    printf 'SET %s "%s"\n' "$k" "$v" >> "$f"
}

# The compose override files a slice runs with, in order. The client override is always carried (it
# is the single display path, and it only defines the profile-gated client service); a slice's .env
# keys from the removed display modes are simply never read again.
compose_files() {
    printf '%s\n' -f "$ROOT/docker-compose.yml" -f "$STACKS/compose.slice.yml" -f "$STACKS/compose.client-sway.yml"
}

# compose_slice <name> <compose args...> - docker compose for a slice, addressed through its .env.
# It deliberately does NOT repair a stale .env: normalize_client_env stays with stack.sh, the tool
# that knows the sway paths.
compose_slice() {
    local name="$1"; shift
    local -a files=(); local x
    while IFS= read -r x; do files+=("$x"); done < <(compose_files)
    docker compose -p "wow-$name" --env-file "$(env_file "$name")" "${files[@]}" "$@"
}
