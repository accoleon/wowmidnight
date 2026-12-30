#!/usr/bin/env bash
#
# The C++ loop of a slice: build its tree, put the server into the slice's folder, restart it.
#
# Nothing here compiles. One container for the whole host (tools/build/compiler, docs/build-tooling.md) watches every
# slice's tree and compiles a changed file soon after it is written, so a cycle finds its objects done and links.
#
#   stacks/active/<name>/tree     the sources (a git worktree)
#   stacks/active/<name>/server   bin/ and lib/ the slice runs; its compose services mount these files
#   $RUNTIME_ROOT/compile/<name>  objects, the last build's output and its executables
#
# A running server keeps the file it was started from, and `docker restart` mounts the file that is there then: the
# binary a container answers `--version` with is the one it runs.
#
# Usage: ./dev-loop.sh --stack <name> [option]
#   (none)         build, deploy what differs, restart what was deployed or whose sql/ changed
#   --force        restart also when nothing changed
#   --sql          no build: restart, so the auto-updater applies the tree's sql/ (mounted from the tree)
#   --build-only   stop after the build
#   --no-restart   deploy, leave the running server as it is
#   --watch        repeat whenever a source file changes
#   --status       the compiler's jobs and last builds, and what the slice runs
#   --reset        delete the tree's objects (the shared ccache stays)
#
# The live stack is not a target: it changes through the merge queue (tools/roadmap/roadmap queue add).
#
# Exit codes: 0 ok, 1 the build, the deploy or the restart failed, 3 no room for the slice's worldserver.
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPILER="${COMPILER:-$ROOT/tools/build/compiler}"

# log/info/die, the slice paths and the server room: shared with stack.sh and client.sh.
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"
# runtime_root: shared with stack.sh.
# shellcheck source=tools/stack/runtime-trees.sh
source "$ROOT/tools/stack/runtime-trees.sh"
# wait_for_marker: shared with stack.sh and framework/work.sh.
# shellcheck source=tools/stack/readiness.sh
source "$ROOT/tools/stack/readiness.sh"

usage() { usage_from 2 "${BASH_SOURCE[0]}"; }

MODE=cycle FORCE=0 DEPLOY=1 RESTART=1 STACK=""
while [ $# -gt 0 ]; do
    case "$1" in
        --stack) STACK="${2:?--stack needs a name (./stack.sh list)}"; shift ;;
        --force) FORCE=1 ;;
        --sql|--watch|--status|--reset) MODE="${1#--}" ;;
        --build-only) DEPLOY=0; RESTART=0 ;;
        --no-restart) RESTART=0 ;;
        -h|--help) usage; exit 0 ;;
        *) die "unknown option '$1' (try --help)" ;;
    esac
    shift
done
[ -n "$STACK" ] || die "--stack <name> is needed (./stack.sh list); the live stack changes through the merge queue"

STACKS="$ROOT/stacks"
ACTIVE="$STACKS/active"   # stack_dir and what builds on it (tools/stack/lib.sh)
STACK_DIR="$ACTIVE/$STACK"
SRC="$STACK_DIR/tree"
SERVER="$STACK_DIR/server"
OUT="${COMPILE_ROOT:-$(runtime_root "$ROOT")/compile}/$STACK/out"
WORLD_CONTAINER="wow-$STACK-worldserver"
BNET_CONTAINER="wow-$STACK-bnetserver"
STAMP="$STACK_DIR/.dev-loop-stamp"
WATCH_PATHS=("$SRC/src" "$SRC/sql" "$SRC/cmake" "$SRC/CMakeLists.txt")

# --- build ------------------------------------------------------------------

# A slice's tree carries the generated bot_boss_event_cast SQL, which records each boss script's file:line,
# so a boss-script edit makes it stale; the merge queue refuses a stale file. After a slice build this runs the
# same check (compile_boss_events.py --check, as tools/boss-event-compiler/check_ref.py does) on the tree and
# prints the regenerate command when it is stale. It never fails the build.
boss_event_note() {
    [ -n "${STACK:-}" ] || return 0
    local compiler="${BOSS_EVENT_COMPILER:-$ROOT/tools/boss-event-compiler/compile_boss_events.py}"
    local -a files=()
    local rc=0 name
    [ -x "$compiler" ] || return 0
    command -v uv >/dev/null 2>&1 || return 0
    [ -d "$SRC/src/server/scripts" ] || return 0
    mapfile -t files < <(cd "$SRC" && find sql/updates/characters -name '*_bot_boss_event_cast.sql' 2>/dev/null)
    [ "${#files[@]}" -eq 1 ] || return 0
    name="${files[0]}"
    "$compiler" --scripts "$SRC/src/server/scripts" --check "$SRC/$name" >/dev/null 2>&1 || rc=$?
    if [ "$rc" -eq 1 ]; then
        printf 'warning: %s is stale against this tree'"'"'s boss scripts (the merge queue refuses it). Regenerate and commit it:\n  cd %s && %s --scripts src/server/scripts --sql %s\n' \
            "$(basename "$name")" "$SRC" "$compiler" "$name" >&2
    fi
    return 0
}

build() {
    log "Building"
    "$COMPILER" build "$STACK" || die "build failed - nothing deployed (whole output: tools/build/compiler log $STACK)"
    boss_event_note
}

# --- deploy -----------------------------------------------------------------

target_container() {
    case "$1" in
        worldserver) printf '%s' "$WORLD_CONTAINER" ;;
        bnetserver)  printf '%s' "$BNET_CONTAINER" ;;
    esac
}

# Puts the built files that differ into the slice's folder, each by a rename, so a running server keeps its own. A
# binary that cannot find a library in the server image never gets there. `.restart` names what waits for a restart.
deploy() {
    local file
    local -a changed=()
    for file in bin/worldserver bin/bnetserver lib/libopenssl_ed25519.so; do
        cmp -s "$OUT/$file" "$SERVER/$file" || changed+=("$file")
    done
    if [ "${#changed[@]}" = 0 ]; then
        printf 'nothing to deploy\n'
        return 0
    fi
    check_server_libs "$OUT" || die "the built server cannot find its libraries in the server image; nothing deployed"
    mkdir -p "$SERVER/bin" "$SERVER/lib"
    for file in "${changed[@]}"; do
        place_server_file "$OUT/$file" "$SERVER/$file"
        case "$file" in
            bin/*) echo "${file#bin/}" >> "$SERVER/.restart" ;;
            *)     printf 'worldserver\nbnetserver\n' >> "$SERVER/.restart" ;;
        esac
        printf '%s: deployed (%s)\n' "${file#*/}" "$(numfmt --to=iec "$(stat -c%s "$SERVER/$file")")"
    done
}

# The updater of the slice's server must read the slice's own sql/: with another tree's it skips every migration this
# branch authors, and the new binary stops at the first statement that needs a column they add.
migration_preflight() {
    local have want
    container_exists "$WORLD_CONTAINER" || return 0
    have="$(mount_source "$WORLD_CONTAINER" /home/circleci/project/sql)"
    want="$(readlink -f "$SRC/sql")"
    [ "$(readlink -f "${have:-/nonexistent}" || true)" = "$want" ] \
        || die "$WORLD_CONTAINER mounts '${have:-nothing}' at /home/circleci/project/sql, not $want: its updater would skip this branch's migrations (docs/traps.md). Recreate it: ./stack.sh down $STACK && ./stack.sh up $STACK"
}

# Restarts one server and waits for the startup line of the new run. A container that does not mount the slice's server
# yet is recreated from the compose file.
restart_server() { # restart_server <worldserver|bnetserver>
    local bin="$1" container marker started
    container="$(target_container "$bin")"
    marker='World initialized'
    [ "$bin" = worldserver ] || marker='Added realm'
    started=$(date +%s)
    if [ -n "$(mount_source "$container" "/usr/local/bin/$bin")" ]; then
        log "Restarting $container"
        docker restart "$container" >/dev/null
    else
        log "Recreating $container (it mounts the slice's server from now on)"
        ensure_slice_server "$STACK"
        compose_slice "$STACK" up -d "$bin" >/dev/null
    fi
    if wait_for_marker "$container" "$marker" 180; then
        printf '%s ready again after %ss\n' "$container" "$(( $(date +%s) - started ))"
        # A client started with launch --enter logs in again by itself: a new launch would only cost its start.
        if [ "$bin" = worldserver ] && grep -qx 'enter=1' "$STACK_DIR/client-state/launch-mode" 2>/dev/null \
            && docker exec "wow-$STACK-client" pgrep -f 'Wow.exe -config' >/dev/null 2>&1; then
            printf 'client: it logs in again by itself - ./client.sh %s enter-world waits for it (no launch needed)\n' "$STACK"
        fi
    else
        printf 'warning: %s did not report a new startup within 180s (check docker logs)\n' "$container" >&2
    fi
}

# Restarts what waits for it: a deployed binary, or the worldserver for changed sql/ or --force.
restart() {
    local bin
    if [ "$RESTART" != 1 ]; then
        printf 'restart skipped (--no-restart): the old process keeps running until the next restart\n'
        return 0
    fi
    if [ "$FORCE" = 1 ] || [ ! -f "$STAMP" ] || [ -n "$(find "$SRC/sql" -newer "$STAMP" -print -quit)" ]; then
        echo worldserver >> "$SERVER/.restart"
    fi
    if [ ! -s "$SERVER/.restart" ]; then
        printf 'no restart needed\n'
        return 0
    fi
    migration_preflight
    for bin in worldserver bnetserver; do
        grep -qx "$bin" "$SERVER/.restart" || continue
        if container_exists "$(target_container "$bin")"; then restart_server "$bin"; fi
    done
    rm -f "$SERVER/.restart"
}

verify_running_rev() {
    if [ "$DEPLOY" != 1 ] || [ "$RESTART" != 1 ]; then
        printf 'running revision not checked: the old process keeps running (--no-restart / --build-only)\n'
        return 0
    fi
    local want got
    want="$(slice_tree_rev "$STACK")"
    got="$(slice_running_rev "$STACK")"
    [ -n "$want" ] || die "cannot read the tree revision of stack '$STACK' ($SRC)"
    [ -n "$got" ] || die "cannot read the running worldserver's revision on stack '$STACK' (is $WORLD_CONTAINER up?)"
    if [ "${got%+}" != "$want" ]; then
        die "stack $STACK runs worldserver revision $got but its tree HEAD is $want - the deployed binary is not this tree's build (re-run ./dev-loop.sh --stack $STACK --force)"
    fi
    printf 'running revision ok: %s runs %s (its tree HEAD)\n' "$STACK" "$got"
}

# The stamp is the time the last whole cycle started: what is edited while a cycle runs is newer than it.
changed_since_stamp() {
    [ ! -f "$STAMP" ] || [ -n "$(find "${WATCH_PATHS[@]}" -newer "$STAMP" -print -quit 2>/dev/null)" ]
}

cycle() {
    touch "$STAMP.next"
    build
    [ "$DEPLOY" = 1 ] || return 0
    deploy
    restart
    verify_running_rev
    # Without a restart the changed sql/ still waits for one.
    [ "$RESTART" != 1 ] || mv -f "$STAMP.next" "$STAMP"
}

# Sourced (the tests drive the functions above), not executed: stop before the entry-point flow.
if [ "${BASH_SOURCE[0]}" != "$0" ]; then return 0; fi

[ -f "$STACK_DIR/.env" ] || die "no active slice stack '$STACK' (create it with: ./stack.sh new $STACK; list them with: ./stack.sh list)"

case "$MODE" in
    status)
        "$COMPILER" status
        printf 'tree     : %s\nrunning  : %s\n' "$(slice_tree_rev "$STACK")" "$(slice_running_rev "$STACK" || true)"
        exit 0 ;;
    reset)
        "$COMPILER" reset "$STACK"
        exit 0 ;;
esac

[ -d "$SRC/src" ] || die "no source tree at $SRC"
# The restart that ends a cycle starts a slice's stopped worldserver: without room for it, stop before the compile.
if [ "$DEPLOY$RESTART" = 11 ] && container_exists "$WORLD_CONTAINER"; then
    require_server_room "$STACK"
fi

case "$MODE" in
    sql)
        migration_preflight
        [ "$RESTART" = 1 ] || die "--sql is a restart; it does nothing with --no-restart"
        touch "$STAMP.next"
        restart_server worldserver
        [ ! -f "$STAMP" ] || mv -f "$STAMP.next" "$STAMP" ;;
    watch)
        log "Watching $SRC (Ctrl-C to stop; the first cycle runs now)"
        cycle
        while true; do
            if changed_since_stamp; then cycle; else sleep 1; fi
        done ;;
    *) cycle ;;
esac
