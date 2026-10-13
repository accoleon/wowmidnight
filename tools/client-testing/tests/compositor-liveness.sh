#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
#
# compositor-liveness.sh - the guard for item 349: a DEAD compositor must not read as a healthy one,
# and `launch` must refuse it in seconds instead of burning its whole wait.
#
# The trap this pins (measured 2026-10-06, item 348's acceptance on slice slice-screencap): sway
# segfaulted, the container stayed Up, and `./client.sh <slice> status` still printed
# `compositor: 0 globals, ipc ok` - because "ipc ok" only asked whether sway's socket *file* exists,
# and the file lives in the bind-mounted runtime dir, so it outlives the process that made it.  A
# `launch` then spent its full 150 s and reported only "NOT logged in".
#
# Fully offline: a stub `docker` earlier in PATH means no container is touched.  It runs the REAL
# `client.sh status` and `client.sh launch` (copied with the shared lib into an isolated root) against
# a compositor the stub can be told to answer or to refuse - which is the one thing no other suite can
# reach, since a live compositor needs a GPU and a slice.
#
# The fixture deliberately carries no client tree: `launch`'s compositor gate sits *before* the
# launcher's own prerequisites, so the arm fails on the verdict's content, never on a missing
# Config.wtf the gate should have saved it from touching.
set -uo pipefail

REPO="$(cd "$(dirname "$(readlink -f -- "$0")")/../../.." && pwd)"
# CLIENT_SH tests another revision of the script, which is how this suite's failing direction is
# proved: `git show <rev>:client.sh > /tmp/old.sh; CLIENT_SH=/tmp/old.sh <this suite>` fails on the
# pre-fix script (it printed `ipc ok` for the dead compositor and waited the whole window).
CLIENT_SH="${CLIENT_SH:-$REPO/client.sh}"
BASE="${TMPDIR:-/tmp}/compositor-liveness"
mkdir -p "$BASE" || exit 1
FIX="$(mktemp -d "$BASE/case.XXXXXX")" || exit 1
ROOT="$FIX/root"; BIN="$FIX/bin"
mkdir -p "$ROOT/tools/stack" "$ROOT/stacks/active/fakeclient/client" "$ROOT/stacks/active/fakeclient/state" "$BIN"
cp "$CLIENT_SH" "$ROOT/client.sh"
cp "$REPO/tools/stack/lib.sh" "$ROOT/tools/stack/lib.sh"
chmod +x "$ROOT/client.sh"

# The slice's own .env, the same keys stack.sh writes (bar the account, pinned to 0 so the status
# path never asks the database) - no client tree, because no arm here gets as far as the game.
cat > "$ROOT/stacks/active/fakeclient/.env" <<'EOF'
CLIENT_UID=1000
CLIENT_GID=1000
CLIENT_RESOLUTION=1280x720
CLIENT_DIR=./stacks/active/fakeclient/client
CLIENT_PREFIX_DIR=./stacks/active/fakeclient/client-prefix
CLIENT_STATE_DIR=./stacks/active/fakeclient/state
CLIENT_ACCOUNT_ID=0
CLIENT_MACHINE_ID=./stacks/client-template/machine-id
CLIENT_ACCOUNT_NAME=test@test
CLIENT_ACCOUNT_PASS=test
CLIENT_PORTAL=127.0.0.1
CLIENT_SWAY_CONFIG=./etc/sway/config
EOF

# The stub docker.  `get_version` is the liveness round-trip and `wayland-info` the registry the
# verdict quotes; both read $STUB_MODE, which the test flips between arms.  Every other probe the two
# ops make answers a benign empty success, so what the assertions see is the verdict and nothing else.
cat > "$BIN/docker" <<'STUB'
#!/usr/bin/env bash
# docker <subcommand ...> - the fixture's only stand-in, moved to the front of PATH.
mode="$(cat "$STUB_MODE" 2>/dev/null || echo alive)"
case "${1:-}" in
    inspect)          printf 'running\n'; exit 0 ;;                 # `state`
    container)        exit 0 ;;                                     # container_exists
    cp)               exit 0 ;;                                     # window-probe.py
    exec)
        # `docker exec -i -e ... <container> bash -lc "<command>"` - match on the command text.
        last="${@: -1}"
        # The stub stands in for the whole `bash -lc` line, so its output is what the command would
        # have printed: the registry *count* (48 live, 0 dead), and no output where the real probe
        # prints none.
        case "$last" in
            *"wayland-info"*)      if [ "$mode" = alive ]; then printf '48\n'; else printf '0\n'; fi; exit 0 ;;
            *"get_version"*)       [ "$mode" = alive ] && exit 0 || exit 1 ;;
            *"ps -e -o comm=,state="*) exit 1 ;;                    # client-inputd liveness
            *)                     exit 0 ;;
        esac
        ;;
esac
exit 0
STUB
chmod +x "$BIN/docker"
export STUB_MODE="$FIX/mode"

pass=0; fail=0
ok()  { pass=$((pass+1)); printf 'PASS  %s\n' "$1"; }
bad() { fail=$((fail+1)); printf 'FAIL  %s\n' "$1"; }
contains() { case "$2" in *"$1"*) ok "$3" ;; *) bad "$3 (missing: $1)"; printf '      in: %s\n' "$2" ;; esac; }
absent()   { case "$2" in *"$1"*) bad "$3 (unexpected: $1)"; printf '      in: %s\n' "$2" ;; *) ok "$3" ;; esac; }

run_client() { # run_client <args...> -> $OUT (both streams), $RC
    OUT="$(cd "$ROOT" && PATH="$BIN:$PATH" ./client.sh "$@" 2>&1)" && RC=0 || RC=$?
}

echo "--- 1. a dead compositor reads DEAD, never 'ipc ok' ---"
echo dead > "$FIX/mode"
run_client fakeclient status
[ "$RC" = 0 ] && ok "status still exits 0" || bad "status exit ($RC)"
contains "compositor: DEAD" "$OUT" "the compositor line reads DEAD"
absent "ipc ok" "$OUT" "and no longer claims 'ipc ok'"
contains "restart" "$OUT" "and names the cure"

echo "--- 2. a live compositor still reads alive, with the registry count ---"
echo alive > "$FIX/mode"
run_client fakeclient status
contains "compositor: alive - 48 globals, ipc ok" "$OUT" "the compositor line reads alive with 48 globals"

echo "--- 3. launch refuses a dead compositor in seconds, naming the cure ---"
echo dead > "$FIX/mode"
SECONDS=0
run_client fakeclient launch
elapsed=$SECONDS
[ "$RC" != 0 ] && ok "launch exits non-zero" || bad "launch exit ($RC)"
contains "dead compositor" "$OUT" "the refusal names the dead compositor"
contains "restart" "$OUT" "and names the cure"
[ "$elapsed" -lt 30 ] && ok "and it refused in ${elapsed}s, not in the whole 150 s wait" \
                      || bad "it took ${elapsed}s - the wait was not cut short"

echo
echo "=== $pass passed, $fail failed (fixture $FIX) ==="
[ "$fail" = 0 ] || exit 1
