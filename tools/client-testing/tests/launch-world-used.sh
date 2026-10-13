#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
#
# launch-world-used.sh - the guard for item 366: a container's client world can only present ONCE.
#
# The trap this pins (measured 2026-10-07 on slice launch366, item 364's by-product): once a client has
# rendered in a client container, the NEXT Wow.exe there creates its D3D12 device and then exits ~13 s
# in, before its first present - no crash dump, no `err:` line, no wine process left, an empty
# /dev/shm, and nothing in the compositor's log; it does not heal (the following launch dies the same
# way) and only a fresh container clears it.  The fix is a record of the used world - the state-dir
# marker `client-world-used`, written by `start_launcher` (the one place a client starts) and read by
# `launch` - so a `launch` in a used container restarts it first, no matter how the previous client
# ended (reaped by `launch`, `close`d, or dead on its own).
#
# Fully offline: a stub `docker` earlier in PATH means no container is touched.  It runs the REAL
# `client.sh launch` (copied with the shared lib into an isolated root) against a stub that answers the
# compositor probe and records every `docker compose` call, so what the assertions read is the restart
# decision and the failure text - and nothing else.  The fixture carries a minimal client tree (one
# Config.wtf and a Logs dir), because `launch` only reaches the decision after its file prerequisites.
set -uo pipefail

REPO="$(cd "$(dirname "$(readlink -f -- "$0")")/../../.." && pwd)"
# CLIENT_SH tests another revision of the script, which is how this suite's failing direction is
# proved: `git show <rev>:client.sh > /tmp/old.sh; CLIENT_SH=/tmp/old.sh <this suite>` fails on the
# pre-fix script (its used-world arms never restart the container, and its failure names no cause).
CLIENT_SH="${CLIENT_SH:-$REPO/client.sh}"
BASE="${TMPDIR:-/tmp}/launch-world-used"
mkdir -p "$BASE" || exit 1
FIX="$(mktemp -d "$BASE/case.XXXXXX")" || exit 1
ROOT="$FIX/root"; BIN="$FIX/bin"; SDIR="$ROOT/stacks/active/fakeclient/state"
mkdir -p "$ROOT/tools/stack" "$SDIR" "$BIN" \
         "$ROOT/stacks/active/fakeclient/client/_retail_/WTF" "$ROOT/stacks/active/fakeclient/client/_retail_/Logs"
cp "$CLIENT_SH" "$ROOT/client.sh"
cp "$REPO/tools/stack/lib.sh" "$ROOT/tools/stack/lib.sh"
chmod +x "$ROOT/client.sh"

# The slice's own .env, the same keys stack.sh writes (the account pinned to 0 so no arm asks the
# database), and a client tree with just the two files `launch` writes before it starts the launcher.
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
printf 'SET portal "127.0.0.1"\n' > "$ROOT/stacks/active/fakeclient/client/_retail_/WTF/Config.wtf"
printf '' > "$ROOT/stacks/active/fakeclient/client/_retail_/Logs/General.log"

# The stub docker.  Three jobs: answer `state`/`container_exists` so the container reads as running,
# answer the compositor probe alive (so `launch` gets past its gate), and RECORD every `docker compose`
# call into $STUB_CALLS.  The launcher's own `wine` line is what writes the launcher log the failure arm
# reads - the real one is inside the container, so the stub writes the host-side path by hand.
cat > "$BIN/docker" <<'STUB'
#!/usr/bin/env bash
# docker <subcommand ...> - the fixture's only stand-in, moved to the front of PATH.
case "${1:-}" in
    inspect)
        if [ "${2:-}" = "-f" ]; then printf 'running\n'; else printf 'running\n'; fi
        exit 0 ;;
    container) exit 0 ;;                                    # container_exists
    compose)
        printf '%s\n' "$*" >> "$STUB_CALLS"
        exit 0 ;;
    cp) exit 0 ;;
    exec)
        last="${@: -1}"
        case "$last" in
            *"wayland-info"*)          printf '48\n'; exit 0 ;;   # compositor global count
            *"get_version"*)           exit 0 ;;                  # the IPC round-trip
            *"ss -tnH"*)               printf '0\n'; exit 0 ;;    # no established sockets (not logged in)
            *"ps -e -o comm=,state="*) exit 1 ;;                  # client-inputd not ready
            *"Burralis Game Launcher.exe"*)
                # what the container's /state/launcher.log would hold (the host sees it through the
                # bind mount).  Absent => nothing was configured, printed or refused.
                [ -n "${STUB_LAUNCHER_LOG:-}" ] && printf '%s\n' "$STUB_LAUNCHER_LOG" > "$STUB_SDIR/launcher.log"
                exit 0 ;;
            *) exit 0 ;;                                          # client_procs: nothing running
        esac ;;
esac
exit 0
STUB
chmod +x "$BIN/docker"

export STUB_CALLS="$FIX/compose-calls"
: > "$STUB_CALLS"
export STUB_SDIR="$SDIR"

pass=0; fail=0
ok()  { pass=$((pass+1)); printf 'PASS  %s\n' "$1"; }
bad() { fail=$((fail+1)); printf 'FAIL  %s\n' "$1"; }
contains() { case "$2" in *"$1"*) ok "$3" ;; *) bad "$3 (missing: $1)"; printf '      in: %s\n' "$2" ;; esac; }
absent()   { case "$2" in *"$1"*) bad "$3 (unexpected: $1)"; printf '      in: %s\n' "$2" ;; *) ok "$3" ;; esac; }

run_client() { # run_client <args...> -> $OUT (both streams), $RC
    OUT="$(cd "$ROOT" && PATH="$BIN:$PATH" ./client.sh "$@" 2>&1)" && RC=0 || RC=$?
}
MARK="$SDIR/client-world-used"

echo "--- 1. a container whose world has never been used launches without restarting it ---"
rm -f "$MARK"; : > "$STUB_CALLS"
STUB_LAUNCHER_LOG='' run_client fakeclient launch --no-wait
[ "$RC" = 0 ] && ok "launch exits 0" || bad "launch exit ($RC)"
[ -e "$MARK" ] && ok "the used-world marker is written by the launch" || bad "no marker after a launch"
absent "restart" "$(cat "$STUB_CALLS")" "no container restart on the first launch"
absent "restarting" "$OUT" "and it does not claim to restart"

echo "--- 2. a used world restarts the container before the launcher starts ---"
# arm 1 left the marker (a client has run here); a fresh call must therefore reset the container.
: > "$STUB_CALLS"
STUB_LAUNCHER_LOG='' run_client fakeclient launch --no-wait
[ "$RC" = 0 ] && ok "launch still exits 0" || bad "launch exit ($RC)"
contains "restart client" "$(cat "$STUB_CALLS")" "docker compose restarts the client container"
contains "restarting" "$OUT" "and the output says so"
contains "item 366" "$OUT" "naming the trap"
[ -e "$MARK" ] && ok "and the marker is set again for THIS launch" || bad "marker missing after the relaunch"

echo "--- 3. a launch that never presents names the used world, not a login problem ---"
STUB_LAUNCHER_LOG='16881.479:0184:0188:info:vkd3d-proton:dxgi_vk_swap_chain_init: Creating swapchain (1280 x 720), BufferCount = 3.' \
    run_client fakeclient launch --wait 2
[ "$RC" != 0 ] && ok "launch exits non-zero" || bad "launch exit ($RC)"
contains "never presented a frame" "$OUT" "the failure names the swapchain it never got"
contains "item 366" "$OUT" "and points at the trap"
contains "restart" "$OUT" "and names the cure"

echo
echo "=== $pass passed, $fail failed (fixture $FIX) ==="
[ "$fail" = 0 ] || exit 1
