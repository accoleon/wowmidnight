#!/usr/bin/env bash
#
# client.sh - drive the headless game client of a slice stack (roadmap item 58, the "client slice").
# See docs/dev-stacks.md -> "Client slice" for the whole picture, and `./stack.sh new <name>
# --with-client` to create a stack that has one.
#
# The ops are `CLIENT_OPS` below - ONE table on purpose.  `./client.sh --help` prints it, `./client.sh
# --ops` prints it as JSON (with the client-action DSL's vocabulary and its actions/tests/spots
# attached), and the `wow_client` tool device reads that JSON at load instead of keeping a second copy
# of the list - which it used to, and drifted.  `./client.sh <slice> client-actions <name> [args]` and
# `./client.sh <slice> run-test <name>` run the recorded action DSL (tools/client-testing/).
#
# The client is a container (wow-<slice>-client).  Its default display path is a *container-local,
# X-free* sway running the headless backend only - agent-only, with no window anywhere and no host
# compositor involved, so a capture is how anything is seen.  The agent drives the client's own
# surface on the slice's own docker network: grim/wf-recorder pixels, keyinject keys, and the pointer
# (item 328).  A click warps the seat cursor absolutely through sway's own IPC (`swaymsg seat - cursor
# set X Y`) and sends the button through the seat's held virtual pointer in client-inputd.  The client
# adopts the warp as an absolute `GetCursorPosition` even while wine is in relative mode (mouse-verify,
# 2026-10-04 - both buttons and camera drags land), so the compositor-side warp needs no wine-side
# workaround.  There is no X server anywhere.  The client never touches the live stack: its game tree
# and its Wine prefix are btrfs reflink copies (0 new bytes) and it publishes no port.
#
# The *opt-in* second mode (`./client.sh <slice> display wayland`, per-run: it is written into the
# slice's .env as CLIENT_DISPLAY_MODE=wayland) skips that compositor entirely - the game presents
# straight into the HOST's compositor through a socket bound into the slice's own runtime dir, so a
# human can play it directly at full quality.  Wayland gives a client no way to read another surface
# or inject input, so the pixel/input verbs refuse there (see `require_sway`); the agent keeps the
# state - `launch`/`enter-world` (sockets, characters.online), `status`, the servers' logs and DB, and
# the addon dump.  docs/dev-stacks.md -> Client slice has the costs, and the measured reason there is
# no nested-compositor or streaming path.
#
# Two hard rules this script encodes, both measured the hard way:
#   * every docker exec uses -i. Without it stdin is /dev/null and wine's spawned helpers segfault
#     in libc (exit 139, "could not load kernel32.dll" class of failure);
#   * the launcher needs the three Burralis consent values in the prefix's registry, which the
#     reflinked prefix already carries - do NOT point this at a fresh prefix, the launcher then
#     blocks on "Do you accept these license agreement?" and exits on a closed stdin.
#
# `launch` REPLACES a client that is already running in the container: it closes the launcher and the
# game first (SIGTERM, a brief wait, SIGKILL; `close` is that same reap without a launch behind it),
# because a re-launch during a test otherwise left the human with two clients - and two windows on
# their own desktop in `wayland`.  `launch --keep-existing` is the explicit opt-out.  And because a
# container's client world can only present ONCE (item 366 - see `world_used` below), a `launch` in a
# container whose world has already been used restarts the container before it starts the launcher.
#
# `attach <target>` / `detach` (item 460) make THIS slice's client - an "observer" slice - play on
# ANOTHER slice's worldserver, so one cheap observer client can watch any slice.  attach stops the
# observer's own worldserver/bnetserver (they own 1119/8181/8185 in the observer db's netns), joins the
# observer db container to the target's docker network, runs a relay sidecar (tools/client/
# observer-relay.py) that forwards those three ports to the target db, points the target's
# realmlist.localAddress at 127.0.0.1 (else bnetserver hands out the LAN address and the client sticks at
# the realm list - WOW51900319), makes sure a second bnet account exists there and moves one character
# onto it; then `launch --portal 127.0.0.1 --account obs@obs:obs`.  The undo data is the state file
# stacks/active/<slice>/observer-attach.env; while it exists `status` and `enter-world` read
# characters.online from the TARGET's db with the observer's account.  detach undoes it all in reverse
# (the bnet account stays).  A target worldserver restart drops both clients.  docs/dev-stacks.md.
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STACKS="$ROOT/stacks"
# Live slice stacks live under stacks/active/ (stack.sh's ACTIVE): every slice this script addresses is
# found through $ACTIVE, while the archives, the templates and the tracked compose files stay in $STACKS.
ACTIVE="$STACKS/active"
# The bnet client always talks to BattlenetPort 1119; the world port and the LoginREST URL come from
# the server's own answers (auth.realmlist / LoginREST.*), which stack.sh points at the same stack.

# log/info/die and dbq are ONE definition, shared with stack.sh and dev-loop.sh.
CLIENT_LIB="$ROOT/tools/stack/lib.sh"
[ -f "$CLIENT_LIB" ] || { printf 'error: missing %s (the shared shell vocabulary)\n' "$CLIENT_LIB" >&2; exit 1; }
# shellcheck source=tools/stack/lib.sh
source "$CLIENT_LIB"

# The op vocabulary: ONE table (`op|args|summary`), the source for --help, for --ops and for the tool
# device's parameter enum.  A new op needs an arm in the dispatch below as well - tool-load's
# selftest diffs the two, so a table entry with no arm (or an arm with no entry) fails a guard
# instead of going quietly undocumented.
CLIENT_OPS=(
    "status||container, compositor, portal, tree, geometry, seat, inputd, sockets, screen"
    "up||start the client container"
    "down||stop the client container"
    "restart||restart the client container"
    "display|[sway, wayland]|show or switch how the client is displayed (sway: container-local, agent-only; wayland: a window on your own compositor, opt-in per run)"
    "launch|[--portal HOST] [--account EMAIL:PASS] [--character NAME] [--enter] [--wait SECS] [--no-wait] [--hold] [--no-harness] [--keep-existing] [--mods Interface, Replace, Add, Full]|close any client already running in the container (replace; --keep-existing skips it) and restart the container when its client world has already been used (item 366), then start the launcher (auto-login) and wait until the client holds the world socket; --mods passes the Burralis custom-file mode (default: the launcher's own Disable) - _retail_/mappings/*.txt (fileId;path) + _retail_/files/ in the slice client tree (item 560); --character NAME selects NAME in the character list through the secure carrier (implies --mods Interface; addon install --secure first); --enter makes the carrier enter the world from the character list (again after every logout) and waits like enter-world, and it logs in again by itself after a worldserver restart (enter-world waits for that); --hold (with --enter) starts the game with the slice's bnetserver stopped, so the login waits while a stage runs - the next launch with the same options lets it in"
    "close|[--wait SECS]|stop the launcher and the game already running in the container (SIGTERM, then SIGKILL after --wait SECS, default 5) - a no-op with a message when none is running; the world stays used, so the next launch restarts the container (item 366); the server's session of the character that was in the world is kicked, so it is offline when close returns"
    "ui-seed|<character> [--view raid, party, close]|give the camera character the recording UI before it logs in (written under the game account the client logs in with, so it holds after the character moves to that account; the account is recorded next to the name): the damage meter on, a Damage Done and a Healing Done window down the left side under the raid frames, Edit Mode layout recording, no What's New panel (latestSplashScreen above every splash id), the camera view preset from tools/client-ui/recording/views.txt (default party) (tools/client-ui/seed); run it before launch or before enter-world"
    "enter-world|[--wait SECS]|press Return until the client starts to load, then wait until its loading screen is gone (the server's ServerClient.log; characters.online on a server without them); exit 1 at once when the client is gone, and when the character is not the launch --character name"
    "shot|[--name LABEL] [--force] [--tmp]|screenshot the client area; prints the PNG path (--tmp keeps it out of the evidence dir)"
    "record|[start [--codec h264, hevc, av1] [--fps N] [--bitrate B] [--encoder nvenc, software] [--no-audio] [--force], stop [--name LABEL], status, clip [--seconds N] [--fps N] [--no-audio] [--force]]|record the client display with the game audio (AAC from the container's PulseAudio sink): start/stop an open-ended nvenc recording (default 60 fps; 12M up to 1080p, 45M above; mkv kept beside the mp4), status of the running recorder, or a fixed-length clip (bare record --seconds N is a clip); record start clears the damage meter's sessions through the secure carrier (.wth do meterreset, refused without it unless --force); prints the paths"
    "read|[--raw] [--force] [--wait-for NAME=VALUE] [--timeout SECS]|decode the addon's encoded state bar (item 243) into one JSON line"
    "screen|[--wait-for STATE] [--timeout SECS] [--no-shot] [--force] [--json]|name the client's screen state from a frame (in-world, character-list, login-glue, loading, unknown)"
    "key|<chord...>|tap a key or chord through keyinject (key shift+i is a chord, key a b is two taps)"
    "type|[--raw] [--no-verify] <text...>|type text into the chat box and send it, so a GM or /wth command runs; in world with the harness loaded it reads the box over .wth first (closes a box left open, refuses when another edit box holds focus) and withholds the Return and exits 1 when the box does not hold the text; --raw types into the already-focused edit box with no Return"
    "click|<x> <y> [left, middle, right]|warp the seat pointer to a pixel and send the button"
    "move|<x> <y>|warp the seat pointer to a pixel"
    "button|<left, middle, right> <press, release>|send a bare button event at the current position"
    "client-actions|<name> [args...]|run one recorded client action (tools/client-testing/actions; --list shows them)"
    "run-test|<name-or-path> [args...]|run a .test file of client actions line by line (tools/client-testing/tests, or a path: a slice keeps its scenario in stacks/active/<slice>/tree/docs/evidence/<set>/<name>.test; verbs: client-actions.py --help/--ops)"
    "addon|[install [--from DIR] [--secure] [--block FILE], dump]|install the test addon into this slice's client tree (--from DIR: a working copy laid out like tools/client-testing/addons, e.g. a slice's stacks/active/<slice>/addon-wip; --secure: also the item 560 secure carrier - the Blizzard file at this client's build from wow-ui-source + tools/client-testing/secure/WthSecure.lua or --block FILE, loaded by launch --mods Interface), or print its SavedVariables dump"
    "logs|[--which aurora,connection,general,client,launcher,all] [--grep RE] [--lines N]|read the client's own logs"
    "evidence|<label> [--grep RE]|one file: screenshot + the matched log lines + where the server-side answers live"
    "attach|<target> [--character NAME] [--account EMAIL:PASS] [--dry-run]|make this (observer) slice's client play on slice <target>'s worldserver: stop the observer's own servers, join the target's network, relay 1119/8181/8185, set the target realmlist.localAddress to 127.0.0.1, put a character on a second bnet account (default obs@obs:obs; character: --character, else the first offline one of the target's own client account); then launch --portal 127.0.0.1 --account obs@obs:obs.  A target worldserver restart drops both clients"
    "detach|[--dry-run]|undo attach from observer-attach.env: remove the relay, leave the target's network, restore localAddress, move the character back, restore Config.wtf, restart the observer's own servers (the bnet account stays)"
    "exec|<command...>|run a command inside the client container"
)

usage() {
    printf "drive a slice stack's headless game client (docs/dev-stacks.md -> Client slice)\n\n"
    printf '  ./client.sh <slice> <op> [args...]\n\n'
    local rec op cargs summary
    for rec in "${CLIENT_OPS[@]}"; do
        IFS='|' read -r op cargs summary <<< "$rec"
        printf '  %-15s %-52s %s\n' "$op" "$cargs" "$summary"
    done
    printf '\n'
    usage_from 3 "${BASH_SOURCE[0]}"     # the prose in this file's header, below the table
}

# ops_json - the whole surface as JSON: this table, plus the client-action DSL's vocabulary, actions,
# tests and recorded spots (client-actions.py --schema).  A consumer (the wow_client tool device)
# reads THIS instead of re-listing the ops, so a new op or action is reachable without a second edit.
ops_json() {
    python3 "$ROOT/tools/client/ops_json.py" "$ROOT" "${CLIENT_OPS[@]}"
}

slice="${1:-}"; shift || true
case "$slice" in
    ""|-h|--help|help) usage; exit 0 ;;
    --ops|ops)         ops_json; exit 0 ;;
esac
ENVF="$(env_file "$slice")"
[ -f "$ENVF" ] || die "no slice '$slice' (./stack.sh list)"
CONTAINER="wow-$slice-client"
container_exists "$CONTAINER" || die "slice '$slice' has no client container (create it with ./stack.sh new $slice --with-client)"

set -a
# shellcheck disable=SC1090
. "$ENVF"; set +a
# shellcheck disable=SC2153  # CLIENT_DIR is assigned by the sourced env file above
CDIR="$ROOT/${CLIENT_DIR#./}"                 # the slice's game tree, as the host sees it
SDIR="$ROOT/${CLIENT_STATE_DIR#./}"           # launcher log + wine state
# The record of a USED client world (item 366): written by `start_launcher`, read by `launch`.  It
# lives in the bind-mounted state dir on purpose, so a container restart does not clear it.
WORLD_USED="$SDIR/client-world-used"
EDIR="$ACTIVE/$slice/client-evidence"         # screenshots, clips, dumps
LOGS="$CDIR/_retail_/Logs"
RES="${CLIENT_RESOLUTION:-1280x720}"
PORTAL="${CLIENT_PORTAL:-127.0.0.1}"
FILES="$CDIR/_retail_"
# The display mode, read from the slice's own .env: `sway` (default - container-local, X-free,
# agent-only) or `wayland` (opt-in - the client is a window on the HOST compositor, for a human).
# Only `./client.sh <slice> display wayland` writes the .env key; a slice without it is `sway`.
MODE="${CLIENT_DISPLAY_MODE:-sway}"
# The proton tool's own `bin/`: `wine` (what `launch` starts) and `wineserver` (which caches the
# prefix's registry in memory) live there and are NOT on the container's PATH - a bare
# `wineserver -k` executes nothing, exits 1, and reads as a successful kill under `|| true`.
PROTON_BIN="${PROTON_TOOL:-/usr/share/steam/compatibilitytools.d/proton-cachyos-slr}/files/bin"
# The launcher's machine identity (mounted at /etc/machine-id by compose): the client image ships no
# /etc/machine-id - there is no systemd in the container - and the Burralis launcher reads it as its
# machine identity and dies before it draws anything without one.  Shared by every stack on purpose
# (a machine identity belongs to the host, not to a slice), so old .env files fall back to the same
# path compose's default names.  The seeder itself is shared with stack.sh (tools/stack/lib.sh).
MACHINE_ID="$ROOT/${CLIENT_MACHINE_ID:-./stacks/client-template/machine-id}"
# The container runs as root (the compositor's runtime dir and the prefix/state are root-owned) while
# the game must own its Wine prefix, so `launch` and the wineserver it stops are dropped back to
# CLIENT_UID here.  ONE definition: `close`/`client_stop` needs the same uid, or wineserver answers
# "wineserver: <prefix> is not owned by you" and the prefix keeps its cached registry (measured -
# see the build-stamp retry in `launch`).
launch_as="setpriv --reuid=${CLIENT_UID:-1000} --regid=${CLIENT_GID:-1000} --clear-groups"

compose() { compose_slice "$slice" "$@"; }

# Everything inside the container runs as root (the compositor's runtime dir and the prefix/state are
# root-owned), and `docker exec` does not inherit the service's run-time environment - so
# HOME/XDG_RUNTIME_DIR/WINEPREFIX and the mode's own display have to be passed every time.  DISPLAY
# is set *empty* in BOTH modes: there is no X server at all, and with DISPLAY set wine would look for
# one and the client would die windowless (winewayland.drv is pinned by WINEDLLOVERRIDES).
cx() {
    local envs=(-e HOME=/state/home -e XDG_RUNTIME_DIR=/state/xdg \
                -e WINEPREFIX=/prefix/pfx -e WINEDEBUG=-all -e DISPLAY=)
    if [ "$MODE" = wayland ]; then
        # the host compositor's socket, bound in at /state/xdg/<WAYLAND_DISPLAY_NAME>
        envs+=(-e WAYLAND_DISPLAY="${WAYLAND_DISPLAY_NAME:-wayland-0}")
    else
        # the container-local compositor's socket (docker/client-entry.sh starts sway with this name)
        envs+=(-e WAYLAND_DISPLAY=wayland-1)
    fi
    docker exec -i "${envs[@]}" "$CONTAINER" bash -lc "$*"
}

# sway's IPC socket is per-process (sway-ipc.<uid>.<pid>), so it is discovered inside the container.
sway_cx() { cx "export SWAYSOCK=\$(ls -t /state/xdg/sway-ipc.* 2>/dev/null | head -1); $*"; }

# Wayland's security model: a client on the *host's* compositor can neither read another surface (no
# screenshot) nor inject synthetic input.  The agent's pixels and input exist only in `sway` mode, so
# the verbs that need them refuse with an explanation instead of failing obscurely - or, worse,
# letting grim/VNC reach the host's own desktop (docs/client-input-isolation.md).
# The audio half of a take: the game plays into the container's PulseAudio null sink `game`
# (docker/client-entry.sh), and wf-recorder captures its monitor as AAC beside the video.  A container
# whose server is not up (an image built before it had one) records video only and says so.
rec_audio_args() { # rec_audio_args <no_audio 0|1> - prints wf-recorder's audio options, or nothing
    [ "$1" = 1 ] && return 0
    if cx 'pactl info >/dev/null 2>&1 && pactl list short sources 2>/dev/null | grep -qw game.monitor'; then
        printf '%s' '--audio=game.monitor --audio-backend=pulse -C aac'
    else
        info "warning: no PulseAudio sink 'game' in the client container - this take has no audio (an image older than docker/Dockerfile.wowclient: docker build -f docker/Dockerfile.wowclient -t ${CLIENT_IMAGE:-trinitycore/wowclient:local} docker, then recreate the client)" >&2
    fi
}

require_sway() { # require_sway <op>
    [ "$MODE" = wayland ] || return 0
    die "'$1' needs the 'sway' display mode: in 'wayland' the client is a window on the HOST's own
  compositor for a human, and a Wayland client can neither capture another surface nor inject input.
  Read the state instead: ./client.sh $slice status|logs, ./client.sh $slice addon dump, ./stack.sh logs $slice.
  For pixels and input: ./client.sh $slice display sway"
}

# --- compositor liveness (item 349) --------------------------------------------------------------
# The compositor's socket files live in the bind-mounted runtime dir, so they OUTLIVE it: after sway
# segfaults, /state/xdg/wayland-1 and sway-ipc.<uid>.<pid> are still on disk.  "Does the file exist"
# therefore answered `ipc ok` for a container that could draw nothing, and `launch` then burnt its
# whole wait to report only "NOT logged in" - measured 2026-10-06 during item 348's acceptance (slice
# slice-screencap), where a launch spent its full 150 s on a sway that had already crashed.  Liveness
# is what only a RUNNING compositor answers: an IPC round-trip over its own socket (`swaymsg -t
# get_version`; on a stale socket it prints "Unable to connect to ..." and exits non-zero) and the
# Wayland registry it advertises (`wayland-info`'s globals - 48 on a healthy client, 0 on a dead one,
# the same count `status` prints).
compositor_globals() { sway_cx 'wayland-info 2>/dev/null | grep -c "^interface:" || true'; }
compositor_alive()   { sway_cx 'swaymsg -t get_version >/dev/null 2>&1'; }
compositor_cure()    { printf './client.sh %s restart  (re-runs the entrypoint: new sway + client-inputd)' "$slice"; }
wait_compositor() { # wait_compositor <seconds> - 0 once a running compositor answers
    local i
    for i in $(seq 1 "$1"); do compositor_alive && return 0; sleep 1; done
    return 1
}

# The harness client runs a DEFAULT UI (user, 2026-09-30): every third-party addon in the slice's
# own tree is parked in Interface/AddOns.disabled, leaving WowTestHarness (and Blizzard's own
# addons, which ship inside the client rather than here) as the only thing loaded - so a test's
# behaviour is the game's, not some other addon's. Idempotent, reversible (move a directory back),
# and it touches only the slice's reflinked copy, never the client the human plays.
#
# `harness=off` (launch --no-harness) parks WowTestHarness too: its overlay is a 1180x300 black box
# at 75% alpha anchored TOPLEFT at the TOOLTIP strata, i.e. over the Dungeon Finder's "Dungeon is
# ready" dialog, and the 2026-10-01 LFG A/B (session 01a0f898) had to re-shoot all four arms because
# round 1's two popup frames shipped with the overlay in them.  The restore belongs to the same call:
# a later default launch must put the harness back, or the switch would only ever work once - and
# `launch` records which state it left the tree in for `shot`/`record` to warn from.
addons_isolate() { # addons_isolate <harness:on|off> - "off" parks WowTestHarness with the rest
    local harness="${1:-on}"
    local ao="$FILES/Interface/AddOns" parked="$FILES/Interface/AddOns.disabled" d n moved=0
    [ -d "$ao" ] || return 0
    mkdir -p "$parked"
    if [ "$harness" = on ] && [ -d "$parked/WowTestHarness" ] && [ ! -e "$ao/WowTestHarness" ]; then
        mv "$parked/WowTestHarness" "$ao/WowTestHarness" 2>/dev/null \
            || die "could not restore WowTestHarness from Interface/AddOns.disabled"
    fi
    for d in "$ao"/*; do
        [ -e "$d" ] || continue
        n="$(basename "$d")"
        case "$n" in Blizzard_*) continue ;; esac
        if [ "$n" = WowTestHarness ] && [ "$harness" = on ]; then continue; fi
        # A copy parked by an earlier launch is older than the one `addon install` just put back: mv would nest the
        # new one inside it, and fail the launch after that.
        [ ! -e "$parked/$n" ] || rm -rf "${parked:?}/$n"
        if mv "$d" "$parked/$n" 2>/dev/null; then moved=$((moved + 1)); fi
    done
    if [ "$harness" = off ] && [ -e "$ao/WowTestHarness" ]; then
        die "could not park WowTestHarness for launch --no-harness"
    fi
    # The per-account enabled-state list would otherwise decide what loads (and could list the
    # harness as disabled); removing it makes the client fall back to "a new addon is on".
    find "$FILES/WTF/Account" -maxdepth 2 -name 'AddOns.txt' -delete 2>/dev/null || true
    if [ "$moved" -gt 0 ]; then
        log "addons: parked $moved addon(s) -> Interface/AddOns.disabled (harness=$harness)"
    fi
    return 0
}

# A frame from a client launched WITH the harness is still the client's own pixels, so this is a
# warning only - never a refusal, never a change of exit code.  The overlay (1180x300, black at 75%
# alpha, anchored TOPLEFT at the TOOLTIP strata) draws over the LFG "Dungeon is ready" dialog, which
# is exactly why session 01a0f898 re-shot four arms on 2026-10-01.
CARRIER_FILE="Interface/AddOns/Blizzard_SharedXMLBase/Flags.lua"
carrier_pick() { # carrier_pick <name|""> <enter:0|1> - what the installed carrier does in the character list
    local f="$FILES/$CARRIER_FILE" enter=false
    [ "$2" = 0 ] || enter=true
    if [ ! -f "$f" ]; then
        [ -z "$1" ] && [ "$2" = 0 ] || die "launch --character/--enter: no secure carrier in this client - run ./client.sh $slice addon install --secure"
        return 0
    fi
    grep -q '^local WTH_PICK_NAME = ' "$f" \
        || die "the installed secure carrier has no character pick - run ./client.sh $slice addon install --secure"
    /usr/bin/sed -i "s/^local WTH_PICK_NAME = .*/local WTH_PICK_NAME = \"$1\"/" "$f"
    if ! grep -q '^local WTH_ENTER = ' "$f"; then
        [ "$2" = 0 ] || die "the installed secure carrier cannot enter the world - run ./client.sh $slice addon install --secure"
        return 0
    fi
    /usr/bin/sed -i "s/^local WTH_ENTER = .*/local WTH_ENTER = $enter/" "$f"
    /usr/bin/sed -i "s/^local WTH_ACCOUNT, WTH_PASSWORD = .*/local WTH_ACCOUNT, WTH_PASSWORD = \"$CLIENT_ACCOUNT_NAME\", \"$CLIENT_ACCOUNT_PASS\"/" "$f"
}
meter_reset() { # meter_reset <force:0|1> - clear the damage meter's sessions through the secure carrier
    local force="$1" pdb pacct who out cons sessions
    case "$(launch_field mods)" in Interface|Full) ;; *)
        [ "$force" = 1 ] && { info "warning: the client was launched without the secure carrier - the meter's sessions are not cleared (--force)"; return 0; }
        die "record start: the client was launched without the secure carrier, which clears the meter's sessions - launch --character <name>, or --force" ;; esac
    read -r pdb pacct <<<"$(world_probe)"
    who="$(online_names "$pdb" "$pacct" 2>/dev/null | tr -d '\r' | cut -d, -f1)"
    [ -n "$who" ] || die "record start: no character is online on the client's account $pacct"
    cons="${pdb#wow-}"; cons="${cons%-db}"
    out="$("$ROOT/tools/observe/observe" "$cons" wth "do" "$who" meterreset 2>&1)" || {
        [ "$force" = 1 ] && { info "warning: meterreset did not answer (--force): $out"; return 0; }
        die "record start: .wth do $who meterreset failed: $out"; }
    sessions="$(printf '%s\n' "$out" | grep -o '"sessions":[0-9]*' | head -1 | cut -d: -f2)"
    if [ "${sessions:-x}" != 0 ]; then
        [ "$force" = 1 ] && { info "warning: the meter still holds ${sessions:-?} session(s) (--force)"; return 0; }
        die "record start: the meter still holds ${sessions:-?} session(s) after meterreset: $out"
    fi
    info "meter: sessions cleared for $who (.wth do meterreset: sessions 0)"
}
launch_field() { # launch_field <key> - a key=value of the last launch (launch-mode), or nothing
    /usr/bin/sed -n "s/^$1=//p" "$SDIR/launch-mode" 2>/dev/null | head -1
}

harness_warning() { # harness_warning <verb>
    local f="$SDIR/launch-mode"
    [ -f "$f" ] || return 0
    grep -q '^harness=on$' "$f" 2>/dev/null || return 0
    printf 'warning: this client was launched WITH the harness (launch-mode says harness=on): its overlay is a 1180x300 box anchored TOPLEFT at the TOOLTIP strata, over the LFG ready dialog - this %s may not be usable as evidence; relaunch with: ./client.sh %s launch --no-harness\n' "$1" "$slice" >&2 || true
}

# The state bar's capture half, shared by `read` and its `--wait-for` poll: the box comes from the
# decoder's own geometry (`read-state.py --box`), so the Lua encoder, the crop and the Python decoder
# share one definition instead of three.  `-o` and `-g` do NOT combine in grim 1.10.1 - with `-o`
# given, `-g` is ignored (measured 2026-09-30, slice bar243: `-o <output> -g '0,0 26x1'` captured the
# whole 1280x720 screen), so the box alone selects the region and the output follows it.  Returns 0
# only when the capture reached <out.ppm>; the caller decides what a failure means (`read` dies, the
# poll below keeps trying).
bar_capture() { # bar_capture <decoder> <out.ppm>
    local decoder="$1" out="$2" box
    box="$(python3 "$decoder" --box)"
    cx "rm -f /tmp/bar.ppm && grim -g '$box' -t ppm /tmp/bar.ppm && echo captured" >/dev/null 2>&1 || return 1
    rm -f "$out"
    docker cp "$CONTAINER:/tmp/bar.ppm" "$out" >/dev/null 2>&1
}

# The game draws its own mouse cursor into its surface, and grim captures without the compositor
# cursor, so a pointer parked over the bar (0,0 right after `launch`) blacks out its cells.  When the
# capture's magic cells are not intact, the seat pointer is warped to the client-area centre - far
# from the bar at the top-left - at most once per `read` invocation (BAR_POINTER_MOVED), the bar is
# re-captured for up to ~1 s while the game repaints, and one info line names the move.  A pointer a
# test placed elsewhere is never touched while the magic cells decode; a failed warp (no sway seat)
# leaves the original capture and its decode error.
BAR_POINTER_MOVED=0
bar_clear_pointer() { # bar_clear_pointer <decoder> <out.ppm> - 0 when the magic cells are intact afterwards
    local decoder="$1" out="$2" px py n
    python3 "$decoder" --from "$out" --check-magic >/dev/null 2>&1 && return 0
    [ "$BAR_POINTER_MOVED" = 0 ] || return 1
    BAR_POINTER_MOVED=1
    px=$(( ${RES%x*} / 2 )); py=$(( ${RES#*x} / 2 ))
    sway_cx "swaymsg seat - cursor set $px $py" >/dev/null 2>&1 || return 1
    info "moved the pointer to $px,$py because the bar's magic cells were covered (a cursor parked on the bar)"
    for n in 1 2 3 4 5; do
        sleep 0.2
        bar_capture "$decoder" "$out" || return 1
        python3 "$decoder" --from "$out" --check-magic >/dev/null 2>&1 && return 0
    done
    return 1
}

# Numeric compare of one decoded value against the value `--wait-for NAME=VALUE` asked for: the
# decoder writes the JSON's own number type (4321, 37.0), the argument is always a string.  Exit 0 on
# a match, 1 when the name is absent or different, 2 when the input was not a decode at all (an empty
# or partial bar, or a decode error, must leave the poll running rather than satisfy it).
#
# NAME is looked up among the decoded `fields` first and then among the decode's own scalars
# (`version`, `sequence`, `checksum_ok`, `field_count`): `--wait-for field_count=24` - the obvious way
# to say "wait until the bar declares 24 fields" - used to time out silently, because only `fields`
# was searched (found 2026-10-02 while accepting item 330).
bar_json_matches() { # bar_json_matches <name> <value> < <json>
    python3 "$ROOT/tools/client/bar_json_matches.py" "$1" "$2"
}

state() { docker inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null || echo missing; }

# Geometry gate (roadmap item 244).  Every capture this script issues is expressed in *client-area*
# coordinates, so it is only trustworthy while the game window is undecorated and exactly $RES at 0,0.
# The compositor can decorate a floating view, and did: winewayland asks for decorations and sway
# draws them according to `default_floating_border`, while the rule meant to suppress them matched the
# X11 `class` that a Wayland toplevel does not carry.  This probes the live window and is a gate, not
# a policy: a decorated window is still evidence, so --force proceeds and prints the skew.  `status`
# prints the same verdict without gating anything.
#
# The probe is asked for the proof the compositor actually has
# (tools/client-testing/window-probe.py): the node's own geometry - `border: "none"` with the content
# box filling the container and no decoration box, since sway's `get_tree` has no `decorations` key -
# and a *missing* `GxWindowedResolution` is excused while the surface is the output at 0,0, because
# the maximized sway client writes none.  `border: "csd"` still refuses, since the app's own frame is
# painted inside the surface.
GEOM_JSON=""
geometry_probe() { # 0 exact · 1 not exact (GEOM_JSON has the detail) · 2 no window
    [ "$(state)" = running ] || return 2
    docker cp "$ROOT/tools/client-testing/window-probe.py" "$CONTAINER:/tmp/window-probe.py" >/dev/null 2>&1 || return 2
    GEOM_JSON="$(cx "python3 /tmp/window-probe.py --mode sway --expected $RES 2>/dev/null" 2>/dev/null || true)"
    [ -n "$GEOM_JSON" ] || return 2
    case "$GEOM_JSON" in *'"exact": true'*) return 0 ;; *) return 1 ;; esac
}

geometry_gate() { # geometry_gate <verb> <force:0|1>
    local verb="$1" force="$2" rc=0
    geometry_probe || rc=$?
    if [ "$rc" = 0 ]; then
        info "geometry : undecorated and exactly $RES at 0,0 - coordinates are exact"
        return 0
    fi
    if [ "$rc" = 2 ]; then
        info "geometry : no game window yet (is the client at the character list?) - $GEOM_JSON"
    else
        info "geometry : NOT exact - $GEOM_JSON"
    fi
    if [ "$force" = 1 ]; then
        info "           continuing (--force): this $verb carries the skew above"
        return 0
    fi
    die "$verb refused: the client area is not $RES at 0,0 undecorated, so every coordinate would be off (see ./client.sh $slice status).  Fix the window, or pass --force to keep skewed evidence."
}

# The verdict `status` prints (item 244 folded into it): the same probe and the same three states as
# the gate above, mode-independent, without refusing anything.
geometry_verdict() {
    local rc=0
    geometry_probe || rc=$?
    case "$rc" in
        0) printf 'exact - undecorated and exactly %s at 0,0, so captures are trustworthy' "$RES" ;;
        2) printf 'no game window yet - the client is not up or not at the character list (%s)' "${GEOM_JSON:-no probe output}" ;;
        *) printf 'NOT exact - %s' "${GEOM_JSON:-no probe output}" ;;
    esac
}

processes() { cx 'ps -e -o comm= | grep -iE "^(Wow|Burralis|wineserver|sway|client-inputd)" | sort -u | tr "\n" " "'; }

# --- the client already running, and how to stop it -----------------------------------------------
# `launch` REPLACES a client, it does not add one (user, 2026-10-07: a re-launch during a test left
# the human with two clients, i.e. two windows on their own desktop in `wayland`).  Nothing keeps a
# pidfile - and the launcher is not even long-lived (it exits ~3 s after spawning `Wow.exe`) - so the
# container's process table is the record of "a client is up".
#
# Detection is deliberately compositor-free (`pgrep -f`, `ps`/`/proc` when the image has no pgrep) and
# socket-free: a check that asked sway would answer *wrong* right after a compositor segfault (its
# socket file outlives it, item 349) and would not exist at all in `wayland`, where the client is a
# window on the HOST's compositor.  `launch` and `close` must behave identically in both modes.
# The pattern names the two processes that ARE the client: `Burralis Game Launcher.exe` and `Wow.exe`.
# `wineserver` is the prefix's shared session server (it also serves winedevice.exe) and not a client,
# so it is not part of the detection - `client_stop` takes it down last, once its client is gone.
# ZOMBIES are dropped: a signal to one both "succeeds" and never reaps it, so counting it would make
# "nothing is running" unreachable (pid 1 is the entrypoint script, not a reaper, so they do appear -
# the same trap `inputd_ready` documents).
# shellcheck disable=SC2016  # a script run inside the container; it expands there
CLIENT_PROCS_SH='
{
    if command -v pgrep >/dev/null 2>&1; then
        pgrep -f "Wow\.exe|Burralis Game Launcher\.exe" 2>/dev/null || true
    else
        ps -eo pid=,comm=,args= 2>/dev/null | grep -E "Wow\.exe|Burralis Game Launcher\.exe" \
            | grep -vE "^ *[0-9]+ +(ps|grep|awk|bash|sh)( |$)" | awk "{print \$1}" || true
    fi
} | while read -r p; do
    [ -n "$p" ] || continue
    st="$(awk "{print \$3}" "/proc/$p/stat" 2>/dev/null)" || continue
    [ "$st" = Z ] && continue
    # the kernel pads the argv area with NULs - `tr` turns each into a space, so trailing spaces are
    # the padding, not the command line: strip them, then bound the line
    args="$(tr "\0" " " < "/proc/$p/cmdline" 2>/dev/null)"
    args="${args%"${args##*[! ]}"}"
    printf "%s %s\n" "$p" "${args:0:160}"
done
exit 0
'
client_procs() { cx "$CLIENT_PROCS_SH"; }                 # "<pid> <argv>" per live launcher/game
proc_pids()   { printf '%s\n' "$1" | awk 'NF { print $1 }' | tr '\n' ' '; }

# --- a container's client world is used ONCE (item 366) -------------------------------------------
# Measured 2026-10-07 on slice launch366 (the by-product of item 364, which lost launches to it): once
# a client has RENDERED in a container, that container's client world is dead - the next Wow.exe
# creates its D3D12 device and then exits ~13 s in, before its first present (vkd3d-proton logs
# `dxgi_vk_swap_chain_init: Creating swapchain` and never the `Got 3 swapchain images` every healthy
# launch logs), and there is nothing to point at: no crash dump, no `err:` line, no wine process left,
# an EMPTY /dev/shm, nothing in the compositor's log, and `oom_kill` 0 with no cgroup limit.  It does
# not heal - the next launch in the same container, with no reap at all, dies the same way minutes
# later - and a container restart cured it every time.  So `launch` starts a client only in a
# container whose world has never been used: `start_launcher` writes the marker (the ONE place a
# client starts, so the build-stamp retry writes it too), it deliberately survives a container restart
# because it is in the bind-mounted state dir, and `launch` removes it only once the container IS
# fresh.  `close` leaves it set and the next `launch` restarts the container, so the reap and the
# launch cannot disagree about who resets the container.
world_used() { [ -e "$WORLD_USED" ]; }

# The signature of a launch that died in its GPU/present init (item 366): the swapchain was created and
# no image ever came back.  A login that failed AFTER a successful present logged `Got N swapchain
# images`, so a login problem cannot be reported as a used client world.
client_never_presented() {
    grep -q 'dxgi_vk_swap_chain_init: Creating swapchain' "$SDIR/launcher.log" 2>/dev/null &&
        ! grep -q 'Got [0-9]* swapchain images' "$SDIR/launcher.log" 2>/dev/null
}

# --- a held login ---------------------------------------------------------------------------------
# `launch --hold` stops the slice's bnetserver before it starts the game: the carrier's login fails and is tried
# again every few seconds, so the game loads up to its login screen while the caller prepares the server.  The
# record is `held=1` in launch-mode; `launch` with the same options, and `close`, start the bnetserver again.
login_release() { # login_release - start the bnetserver a held launch stopped; 1 when no login is held
    [ "$(launch_field held)" = 1 ] || return 1
    docker start "wow-$slice-bnetserver" >/dev/null || die "could not start wow-$slice-bnetserver (the held login needs it)"
    /usr/bin/sed -i '/^held=/d' "$SDIR/launch-mode"
}

# Stop what `client_procs` found: SIGTERM the launcher and the game, wait up to <secs> (polled at 0.2 s
# so a fast exit costs 0.2 s, not <secs>), SIGKILL whatever is left, then take the prefix's wineserver
# down (`-k`, then `-w` to wait for it) so no wine session survives - a live one would write its
# cached registry back over the prefix and the next launch would meet two sessions in one prefix.
# Called by `launch` before anything is started, and by the `close` op.  Prints every pid it acted on;
# returns 0 once the container has no client left, 1 when something outlived SIGKILL.
client_stop() { # client_stop <secs>
    local secs="${1:-5}" pids left i
    login_release || true
    case "$secs" in ''|*[!0-9]*) die "--wait must be a non-negative integer (got '$secs')" ;; esac
    if [ "$(state)" != running ]; then
        log "no client to close: container $CONTAINER is $(state)"
        return 0
    fi
    pids="$(client_procs)"
    if [ -z "$pids" ]; then
        log "no client running in $CONTAINER (nothing to close)"
        return 0
    fi
    log "closing the client already running in $CONTAINER:"
    printf '%s\n' "$pids" | sed 's/^/    pid /' >&2
    cx "kill -TERM $(proc_pids "$pids")" >/dev/null 2>&1 || true
    left="$pids"
    for i in $(seq 1 $((secs * 5))); do
        left="$(client_procs)"
        [ -n "$left" ] || break
        sleep 0.2
    done
    if [ -n "$left" ]; then
        log "  still up after ${secs}s - SIGKILL:"
        printf '%s\n' "$left" | sed 's/^/    pid /' >&2
        cx "kill -KILL $(proc_pids "$left")" >/dev/null 2>&1 || true
        sleep 1
        left="$(client_procs)"
    fi
    # `wineserver` is not on the container's PATH and only the prefix's own uid may kill it, so it is
    # called by absolute path as `launch_as` (the same two traps the build-stamp retry documents).
    if cx "test -x '$PROTON_BIN/wineserver'" >/dev/null 2>&1; then
        cx "$launch_as '$PROTON_BIN/wineserver' -k >/dev/null 2>&1; $launch_as timeout 15 '$PROTON_BIN/wineserver' -w" >/dev/null 2>&1 || true
    fi
    if [ -n "$left" ]; then
        log "  WARNING: still running after SIGKILL: $(proc_pids "$left")"
        return 1
    fi
    log "client closed"
    return 0
}

# The seat's keyboard capability is meant to be held by the resident client-inputd: winewayland binds
# wl_keyboard from the capability *bit* and never re-binds once it clears
# (dlls/winewayland.drv/wayland.c).  Measured 2026-10-03 on a fresh client, though: with the holder
# SIGKILLed (seat capabilities 0, `swaymsg -t get_inputs` empty, no device) a *per-invocation*
# keyinject still delivered - the typed line landed in chat and the client answered - so "an injection
# issued while the daemon is down simply vanishes" is not what this image does, and the holder's jobs
# are the documented seat shape and surviving the session, not gating each injection.  Readiness is
# therefore liveness - but a SIGKILLed daemon stays a **zombie** and `pgrep -x` still matches it, which
# is exactly how this guard failed to fire: it reported ready while injection had silently stopped.
# Liveness = a pid whose /proc state is not Z, the same rule build-marker.sh applies.  (`/state/inputd.log`
# carries its one `ready` line, but /state is a persistent bind mount, so that line outlives the
# container it came from.)
inputd_ready() { cx 'ps -e -o comm=,state= | grep -qE "^client-inputd[[:space:]]+[^Z]"' >/dev/null 2>&1; }
inputd_state() { tail -1 "$SDIR/inputd.log" 2>/dev/null || printf 'no inputd log'; }

# --- pointer --------------------------------------------------------------------------------------
# The seat's pointer capability is held by the same resident client-inputd (item 328 restored the
# pointer path item 326's work removed).  Motion is an *absolute* warp of the seat cursor through
# sway's own IPC - the compositor moves the cursor and turns that into a wl_pointer.motion wine can
# read - and buttons go through client-inputd's /state/input.fifo, which the host writes directly
# (/state is the bind-mounted client-state dir, so no `docker exec` is needed).  The fifo is the same
# one the deleted daemon served, with the same vocabulary (move / move_abs / button / frame); the
# virtual pointer's own absolute motion stays available for callers that want it.
pointer_warp() { # pointer_warp <x> <y> - absolute seat-cursor warp through sway's IPC
    sway_cx "swaymsg seat - cursor set $1 $2" >/dev/null 2>&1 \
        || die "sway refused the seat-cursor warp to $1,$2 - is client-inputd holding the seat's pointer capability? (./client.sh $slice status)"
}

pointer_seq() { # pointer_seq <line>... - write each line into client-inputd's fifo
    inputd_ready || die "client-inputd is not up ($(inputd_state)) - in the 'sway' mode it holds the
  seat's pointer capability, so a button cannot reach the game without it.  Recreate the client
  container: ./client.sh $slice restart"
    # O_RDWR (`<>`), not `>`: opening a fifo for *write* blocks until a reader arrives, so if the
    # daemon is gone (or the fifo is a leftover from an earlier container) the `>` form hangs here
    # forever.  This open always succeeds; a sequence with no reader is dropped instead, which
    # `inputd_ready` above has already reported.
    exec 9<>"$SDIR/input.fifo" || die "cannot open $SDIR/input.fifo"
    printf '%s\n' "$@" >&9
    exec 9>&-
}

pointer_button_code() { # pointer_button_code <left|middle|right>
    case "$1" in
        left)   printf '272' ;;
        middle) printf '274' ;;
        right)  printf '273' ;;
        *) die "pointer button must be left|middle|right (got '$1')" ;;
    esac
}

input_click() { # input_click <x> <y> [left|middle|right]
    local x="$1" y="$2" name="${3:-left}" btn
    btn="$(pointer_button_code "$name")"
    pointer_warp "$x" "$y"
    pointer_seq "frame" "button $btn 1" "frame" "sleep 60" "button $btn 0" "frame"
    printf 'clicked %s,%s button %s\n' "$x" "$y" "$name"
}

# --- keyboard -------------------------------------------------------------------------------------
# Keys go through **keyinject**, the image's own tool: it drives the compositor's
# zwp_virtual_keyboard_v1 with a real evdev/pc105 keymap uploaded, so the keycodes wine receives are
# the true evdev ones.  It stays per-invocation, which is fine: it re-uploads the keymap each run and
# only needs the *capability*, which the resident `client-inputd` holds (a per-invocation device
# cannot keep it - winewayland tears the keyboard object down for good once the capability bit
# clears).  The alternatives and why they are not used:
#   * `wtype` uploads a synthetic, positionally renumbered keymap, so its numbers arrive at wine as
#     the wrong keys (`wtype -k Up` sends key 1 = scancode 0x01 = Escape) - and winewayland.drv ignores
#     keysyms for key events anyway: it derives the Windows scancode from the keycode number
#     (`key2scan()` in winewayland.drv/wayland_keyboard.c);
#   * `dotool` names evdev keycodes exactly, but writes them into a *kernel* uinput device. uinput is
#     not namespaced, so its events also reached the HOST's compositor, followed the host's focus and
#     typed into the user's own windows (2026-09-29 incident: an agent's keystrokes appeared in the
#     terminal running this session).  docs/client-input-isolation.md has the mechanism and the
#     measurements; keyinject creates no device at all - its events exist only inside this container.
keyinject_do() { # keyinject_do <action>... e.g. keyinject_do key k:28 sleep 300 type "/wth dump" key k:28
    inputd_ready || die "client-inputd is not up ($(inputd_state)) - it holds the seat's keyboard
  capability, so keyinject's keys would vanish.  Recreate the client: ./client.sh $slice restart"
    # Serialize: two concurrent invocations create two virtual keyboards whose events interleave, and
    # the text is silently garbled rather than queued (measured 2026-10-03: two overlapping `type`
    # calls produced "--the demon" for "-- ... das demon", and a third pair produced no chat line at
    # all).  flock's fd is released when this process exits, so a killed caller leaves no stale lock.
    local lock="/tmp/keyinject-${slice:-client}.lock"
    exec {KEYINJECT_LOCK}>"$lock" || die "cannot open $lock"
    flock -w 120 "$KEYINJECT_LOCK" || die "another keyinject has held $lock for 120s"
    cx "keyinject $(printf '%q ' "$@") && echo injected" || {
        local rc=$?
        flock -u "$KEYINJECT_LOCK" 2>/dev/null || true
        return $rc
    }
    flock -u "$KEYINJECT_LOCK" 2>/dev/null || true
}
# Linux evdev keycodes, which is what wine and keyinject's k: prefix both speak

evdev_key() { # evdev_key <key name> -> keycode, or nothing when unknown
    local k="${1,,}"
    # the `k:<evdev keycode>` form the error message advertises: keyinject speaks it verbatim, so take
    # it here too (a slice was told to use `key k:28` and got "unknown key 'k:28'" back).
    case "$k" in
        k:*) k="${k#k:}" ;;
    esac
    case "$k" in
        escape|esc) echo 1 ;; return|enter) echo 28 ;; space) echo 57 ;; tab) echo 15 ;;
        backspace) echo 14 ;; delete|del) echo 111 ;; insert) echo 110 ;;
        up) echo 103 ;; down) echo 108 ;; left) echo 105 ;; right) echo 106 ;;
        home) echo 102 ;; end) echo 107 ;; pageup|prior) echo 104 ;; pagedown|next) echo 109 ;;
        shift) echo 42 ;; ctrl|control) echo 29 ;; alt) echo 56 ;; super|meta|win) echo 125 ;;
        f1) echo 59 ;; f2) echo 60 ;; f3) echo 61 ;; f4) echo 62 ;; f5) echo 63 ;; f6) echo 64 ;;
        f7) echo 65 ;; f8) echo 66 ;; f9) echo 67 ;; f10) echo 68 ;; f11) echo 87 ;; f12) echo 88 ;;
        f13) echo 183 ;;
        0) echo 11 ;; 1) echo 2 ;; 2) echo 3 ;; 3) echo 4 ;; 4) echo 5 ;; 5) echo 6 ;; 6) echo 7 ;;
        7) echo 8 ;; 8) echo 9 ;; 9) echo 10 ;;
        a) echo 30 ;; b) echo 48 ;; c) echo 46 ;; d) echo 32 ;; e) echo 18 ;; f) echo 33 ;; g) echo 34 ;;
        h) echo 35 ;; i) echo 23 ;; j) echo 36 ;; k) echo 37 ;; l) echo 38 ;; m) echo 50 ;; n) echo 49 ;;
        o) echo 24 ;; p) echo 25 ;; q) echo 16 ;; r) echo 19 ;; s) echo 31 ;; t) echo 20 ;; u) echo 22 ;;
        v) echo 47 ;; w) echo 17 ;; x) echo 45 ;; y) echo 21 ;; z) echo 44 ;;
        # a bare number is taken as a raw keycode, so anything not named above stays reachable
        *[!0-9]*) return 1 ;;
        *) echo "$k" ;;
    esac
}
# keyinject resolves any xkb keysym name itself (`parenleft`, `underscore`, `KP_Enter`), so a name the
# table above does not carry is not an error - it is handed to keyinject rather than dying on a
# vocabulary this file would otherwise have to duplicate.  A leading digit means a raw keycode, and
# anything with a character an xkb name cannot hold (space, `+`, `/`) is a typo.
keysym_name() { # keysym_name <arg> -> the lowercased name when keyinject should resolve it
    case "${1,,}" in
        ''|k:*|[0-9]*) return 1 ;;
        *[!a-z0-9_]*) return 1 ;;
    esac
    printf '%s' "${1,,}"
}
inject_key() { # inject_key Return | Down | parenleft | k:103
    local kc spec
    if kc="$(evdev_key "$1")" && [ -n "$kc" ]; then
        keyinject_do key "k:$kc"
        return
    fi
    spec="$(keysym_name "$1")" || die "unknown key '$1' - name a key (Return, alt+F4, a), an xkb keysym (parenleft, underscore) or k:<evdev keycode>"
    keyinject_do key "$spec"
}
inject_chord() { # inject_chord alt+F4 -> one keyinject chord of evdev keycodes
    local chord="$1" part kc key_part spec=""
    local IFS='+'; local -a parts=()
    read -r -a parts <<<"$chord"
    for part in "${parts[@]}"; do
        if kc="$(evdev_key "$part")" && [ -n "$kc" ]; then
            spec="${spec:+$spec+}k:$kc"
        else
            key_part="$(keysym_name "$part")" \
                || die "unknown key in chord '$chord': '$part'"
            spec="${spec:+$spec+}$key_part"
        fi
    done
    [ "${#parts[@]}" -ge 2 ] || die "chord '$chord' needs at least two components"
    keyinject_do key "$spec"
}

# --- readiness ---------------------------------------------------------------------------------
# The client's own Logs/*.log are NOT usable for this: it flushes most of them only at exit (only
# gx.log/Hotfix.log/cpu.log are written while it runs). Measured 2026-09-28: a client sitting at the
# slice's character select - holding live sockets to 1119/8181/8185 - had 0-byte
# Aurora.log/General.log/Client.log, which is exactly what made the first version of this script
# report "did not reach character select" for a client that had. Readiness therefore comes from the
# sockets the client holds, from the servers' logs, and from the DB - all of which do flush.
# `ss -tnp` attributes sockets to processes only for the *caller's own* processes: the container runs
# as root (the compositor's runtime dir and the prefix/state are root-owned) and `-p` prints no users
# at all (measured).  So
# the predicates read the *connection state* instead, which is uid-independent: an ESTABLISHED socket
# to 8185 is the client's world session (a LISTEN on 8185 is the server's).
sockets() {
    cx 'ss -tnH state established 2>/dev/null | grep -oE ":(1119|8181|8185)" | sort -u | tr -d ":" | tr "\n" " "'
}
world_socket() {
    # `-H` matters: with `state established` ss *omits* the state column, so there is no "ESTAB" to
    # grep for - counting rows is the only stable reading (and the header would inflate it).
    cx "ss -tnH state established '( sport = :8185 or dport = :8185 )' 2>/dev/null | grep -c . || true"
}
logged_in() { [ "$(world_socket | tr -dc 0-9)" -gt 0 ] 2>/dev/null; }
in_world() { # a character on the observer/client account is *in the world* (characters.online); world_probe says whose db
    local db acct n
    read -r db acct <<<"$(world_probe)"
    [ "${acct:-0}" != "0" ] || return 1
    n="$(online_bots "$db" "$acct" 2>/dev/null | tr -dc 0-9)"
    [ "${n:-0}" -gt 0 ] 2>/dev/null
}
wait_until() { # wait_until <seconds> <shell-command> - poll a predicate
    local t="$1" cmd="$2" i
    for i in $(seq 1 "$t"); do eval "$cmd" >/dev/null 2>&1 && return 0; sleep 1; done
    return 1
}
client_failure_lines() { # the launcher's own words when the login did not happen
    grep -hE 'Fatal error|failed|error|ERROR|Exception' "$SDIR/launcher.log" 2>/dev/null | tail -4 || true
}
launcher_refused() { # the launcher exited over the prefix's Windows build identity
    grep -qhF 'Unsupported (End of Service) Windows version' "$SDIR/launcher.log" 2>/dev/null
}
wait_login() { # wait_login <seconds> - the character list (0), the launcher's refusal (2), a lost compositor (3), or timeout (1)
    local end=$((SECONDS + $1)) probe=$((SECONDS + 5))
    while [ "$SECONDS" -lt "$end" ]; do
        logged_in && return 0
        launcher_refused && return 2
        # A compositor that dies during the wait can never finish the login.  Probed every 5 s, and a
        # single miss is confirmed 2 s later, so a transient hiccup cannot abort a healthy wait.  Only
        # `sway` has a container compositor to probe; in `wayland` the compositor is the host's own.
        if [ "$MODE" = sway ] && [ "$SECONDS" -ge "$probe" ]; then
            probe=$((SECONDS + 5))
            if ! compositor_alive; then
                sleep 2
                compositor_alive || return 3
            fi
        fi
        sleep 0.2
    done
    return 1
}

# --- the client's state, as its server receives it -----------------------------------------------
# The worldserver writes one line in ServerClient.log for each packet that reports the client's login
# state (src/server/game/Bots/BotOpcodeTrace.cpp; Logger.server.client in worldserver.conf).  The client sends a loading-screen notice the moment
# it accepts Enter World, and another when the loading screen is gone.  Only the lines of the current
# launch count: `launch` records its start as `since`, `close` moves it forward.
client_state_line() { # client_state_line <line> - one line of ServerClient.log into CS_STATE and CS_CHAR
    local acct char at event showing
    read -r _ acct char at event showing _ <<<"$1"
    [ "$acct" = "account=$CS_ACCT" ] && [[ ! "${at#at=}" < "$CS_SINCE" ]] || return 0
    case "$event $showing" in
        character-list*)            CS_STATE=character-list; CS_CHAR="" ;;
        player-login*|*showing=1)   CS_STATE=entering ;;
        *showing=0)
            if [ "$char" = "char=-" ]; then CS_STATE=character-list
            else CS_STATE=in-world; CS_CHAR="${char#char=}"; fi ;;
    esac
}
client_state() { # client_state - sets CS_STATE (character-list, entering, in-world, or empty without lines), CS_CHAR, CS_LINES
    local db target line
    read -r db CS_ACCT <<<"$(world_probe)"
    target="${db#wow-}"; target="${target%-db}"
    CS_LOG="$ACTIVE/$target/logs/worldserver/ServerClient.log"
    CS_SINCE="$(launch_field since)"; CS_STATE=""; CS_CHAR=""; CS_LINES=0
    [ -f "$CS_LOG" ] || return 0
    while IFS= read -r line; do
        CS_LINES=$((CS_LINES + 1))
        client_state_line "$line"
    done < "$CS_LOG"
}
client_state_reset() { # the lines so far belong to a client that is gone
    [ -f "$SDIR/launch-mode" ] || return 0
    /usr/bin/sed -i '/^since=/d' "$SDIR/launch-mode"
    printf 'since=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)" >> "$SDIR/launch-mode"
}

# Return is repeated because the character list drops a key that arrives before it is ready, and shows
# no sign of it.  The client reports an accepted Return within milliseconds, so none follows that one.
# A carrier launched with --enter enters by itself: no Return then.  A --character pick gets 2 s at the
# list before the first Return.  A server without these lines is judged by characters.online.
enter_wait() { # enter_wait <seconds> - 0 in world (EW_CHAR), 1 timeout, 2 the game is not running, 3 no world socket
    local end=$((SECONDS + $1)) tick=0 hold=0 offline=0 offline_max=20 keys=1 line lines db acct
    EW_CHAR=""
    [ "$MODE" != wayland ] && [ "$(launch_field enter)" != 1 ] || keys=0
    # A carrier launched with --enter logs in again after its server restarted: wait for it.
    [ "$(launch_field enter)" != 1 ] || offline_max=$(($1 * 2 + 2))
    [ -z "$(launch_field pick)" ] || hold=4
    client_state
    # The server's new lines, as it writes them.  `read` returns with a line at once, or after half a
    # second without one: that is the pace of the Returns and of the socket checks.
    exec {lines}< <(exec tail -n "+$((CS_LINES + 1))" -F --pid=$$ "$CS_LOG" 2>/dev/null)
    while [ "$SECONDS" -lt "$end" ]; do
        if logged_in; then
            offline=0
            case "$CS_STATE" in
                in-world) EW_CHAR="$CS_CHAR"; return 0 ;;
                entering) ;;
                character-list) [ "$keys" = 0 ] || [ "$tick" -lt "$hold" ] || inject_key Return >/dev/null ;;
                *)  if in_world; then
                        read -r db acct <<<"$(world_probe)"
                        EW_CHAR="$(online_names "$db" "$acct" 2>/dev/null)"
                        return 0
                    fi
                    [ "$keys" = 0 ] || [ $((tick % 30)) != 0 ] || inject_key Return >/dev/null ;;
            esac
            tick=$((tick + 1))
        else
            [ -n "$(client_procs)" ] || return 2
            offline=$((offline + 1))
            [ "$offline" -lt "$offline_max" ] || return 3
        fi
        while IFS= read -r -t 0.5 -u "$lines" line; do
            client_state_line "$line"
            [ "$CS_STATE" != in-world ] || { EW_CHAR="$CS_CHAR"; return 0; }
        done
    done
    return 1
}
enter_report() { # enter_report <enter_wait's code> <seconds> - say what happened; 0 only in world as the asked character
    local want_pick seeded_name="" seed_why
    case "$1" in
        0) ;;
        2) info "NOT in world: the game is not running in $CONTAINER - ./client.sh $slice launch"; return 1 ;;
        3) info "NOT in world: the client holds no world socket (disconnected, or still at the login screens) - ./client.sh $slice shot shows which"; return 1 ;;
        *) info "world entry not confirmed in ${2}s; the server's last word on the client: ${CS_STATE:-none}"
           info "sockets: $(sockets)   (a live :8185 means the character list is up; ./client.sh $slice shot shows the screen)"
           return 1 ;;
    esac
    info "in world: $EW_CHAR is online"
    want_pick="$(launch_field pick)"
    if [ -n "$want_pick" ] && ! printf '%s\n' "$EW_CHAR" | grep -qw "$want_pick"; then
        info "the client entered the world as '$EW_CHAR', not $want_pick (launch --character $want_pick)"
        return 1
    fi
    [ ! -s "$SDIR/ui-seed" ] || read -r seeded_name _ < "$SDIR/ui-seed" || true
    if [ -n "$seeded_name" ] && ! printf '%s\n' "$EW_CHAR" | grep -qw "$seeded_name"; then
        info "WARNING: the recording UI was seeded for $seeded_name, not this character - log out, ui-seed it, and enter again"
    fi
    seed_why="$(seed_mismatch)"
    [ -z "$seed_why" ] || info "WARNING: $seed_why - ui-seed it again (it writes under the client's account), log out and enter again"
    info "screenshot: ./client.sh $slice shot --name in-world"
}
# The server keeps the session of a client that went away for a minute, with its character online.
session_end() { # session_end - kick the character the closed client had in the world
    local db acct target i
    client_state
    client_state_reset
    [ "$CS_STATE" = in-world ] || return 0
    read -r db acct <<<"$(world_probe)"
    in_world || return 0
    target="${db#wow-}"; target="${target%-db}"
    "$ROOT/tools/observe/observe" "$target" console "kick $CS_CHAR" >/dev/null 2>&1 || true
    for i in $(seq 1 50); do in_world || { info "$CS_CHAR is offline"; return 0; }; sleep 0.2; done
    info "$CS_CHAR is still online on $target; the server ends its session within a minute"
}
win_build_reg() { # the prefix's registry file, as the host sees it
    printf '%s\n' "$ROOT/${CLIENT_PREFIX_DIR#./}/pfx/system.reg"
}
# The Burralis launcher reads the Windows build identity out of the prefix, and a fresh slice's
# reflinked prefix gets wine's own win11 default stamped into it by its *first* wine start (Windows
# build 22000): the launcher then refuses with "Unsupported (End of Service) Windows version: Microsoft
# Windows 11, 22000", closes in 10 s and draws nothing - which reads like a broken build, not a Wine
# version trap (trap `client-prefix-win-build`; every fresh client slice has paid minutes for it).
# The four keys live in the prefix's system.reg, in the two `Microsoft\Windows NT\CurrentVersion`
# stanzas (the 64-bit one and its `Wow6432Node` twin) - `Wine Mono` and the Installer's UserData
# stanzas carry `ProductName`/`DisplayVersion` as well, so the rewrite is scoped to those two headers.
# This proton tool ships no `wineboot`, so the stamp cannot be applied *before* that first start
# (wine's prefix update would overwrite it) - `launch` applies it after the refusal instead, which is
# the order the manual recipe proved: kill the prefix's wineserver (a live one writes its own registry
# back over the file), stamp, start the launcher again.
# The launcher asks burralis.io for the client's versions, a server that knows no private build, and waits over a
# second for the refusal.  A refused connection gives the same fallback at once.  Blizzard's own hosts stay
# reachable: the client streams an asset its tree lacks from them.
launcher_offline() {
    cx "grep -q ngdp.burralis.io /etc/hosts || printf '127.0.0.1 ngdp.burralis.io burralis.io\n' >> /etc/hosts" \
        || info "warning: could not refuse burralis.io in the container - the launcher starts about a second later"
}
start_launcher() { # start the Burralis launcher; a stale launcher log must not satisfy wait_login
    rm -f "$SDIR/launcher.log"
    # The world is now used (item 366, `world_used` above): record it here, because this is the ONE
    # place a client is started - the build-stamp retry calls this a second time in a launch, and the
    # marker must already be set by then.
    mkdir -p "$SDIR"; : > "$WORLD_USED"
    launcher_offline
    cx "cd /game/_retail_ && nohup ${launch_as} $PROTON_BIN/wine \
        'Burralis Game Launcher.exe' --portal $portal ${mods:+--mods $mods} </dev/null >/state/launcher.log 2>&1 & echo started"
}
screen_now() { [ -f "$LOGS/General.log" ] && grep -oE 'Switching to screen="[^"]+"' "$LOGS/General.log" | tail -1 || true; }

# --- cross-slice observer (item 460): attach / detach ---------------------------------------------
# The undo data of an attach, in the observer's own stack dir.  KEY=%q lines, sourced back by
# attach_load.  It is written step by step, so a half-done attach can still be detached.
ATTACH_STATE="$ACTIVE/$slice/observer-attach.env"
ATT_DRY=0
attach_load() { # attach_load - ATT_* from the state file (all empty without one)
    ATT_TARGET=""; ATT_TARGET_IP=""; ATT_ACCOUNT_ID=""; ATT_EMAIL=""; ATT_STOPPED=""; ATT_NET=0; ATT_FWD=0
    ATT_LOCALADDR=""; ATT_GUID=""; ATT_ORIG_ACCT=""; ATT_WTF_NAME=""; ATT_WTF_LIST=""
    # shellcheck disable=SC1090
    [ ! -f "$ATTACH_STATE" ] || . "$ATTACH_STATE"
}
attach_put() { # attach_put KEY VALUE - record one undo fact (a no-op in --dry-run)
    [ "$ATT_DRY" = 0 ] || return 0
    [ -f "$ATTACH_STATE" ] && sed -i "/^$1=/d" "$ATTACH_STATE"
    printf '%s=%q\n' "$1" "$2" >> "$ATTACH_STATE"
}
arun() { # arun <command...> - run it, or in --dry-run only print it
    if [ "$ATT_DRY" = 1 ]; then printf '  [dry-run] '; printf '%q ' "$@"; printf '\n'; else "$@"; fi
}
asql() { # asql <db-container> <schema|-> <sql> - a write (printed, not run, in --dry-run)
    if [ "$ATT_DRY" = 1 ]; then info "[dry-run] SQL on $1${2:+ ($2)}: $3"; return 0; fi
    if [ "$2" = - ]; then dbq "$1" -e "$3"; else dbq "$1" "$2" -e "$3"; fi
}
aread() { # aread <db-container> <schema> <sql> - a read-only SELECT, tab-separated, one trimmed row
    dbq "$1" -N -B "$2" -e "$3" 2>/dev/null | head -1 | tr -d '\r'
}
attach_numchars() { # attach_numchars <db> <acct> - realmcharacters.numchars recomputed from characters
    asql "$1" - "INSERT INTO auth.realmcharacters (realmid,acctid,numchars) SELECT r.id,$2,(SELECT COUNT(*) FROM characters.characters WHERE account=$2) FROM auth.realmlist r ON DUPLICATE KEY UPDATE numchars=VALUES(numchars)"
}

# world_probe - "<db container> <game account id>" the in-world checks poll: the TARGET's db with the
# observer's account while attached, else this slice's own db with its own CLIENT_ACCOUNT_ID.  ONE
# helper for in_world, status and enter-world.
world_probe() {
    attach_load
    if [ -n "$ATT_TARGET" ] && [ -n "$ATT_ACCOUNT_ID" ]; then
        printf 'wow-%s-db %s\n' "$ATT_TARGET" "$ATT_ACCOUNT_ID"
    else
        printf 'wow-%s-db %s\n' "$slice" "${CLIENT_ACCOUNT_ID:-0}"
    fi
}

# The camera seed record, "<character> <game account id>" in $SDIR/ui-seed: written by `ui-seed`, read by
# `enter-world` and `record start`.  A file with the name only (no account) skips the account checks.
seed_mismatch() { # seed_mismatch - the reason the seed is not in effect for the client's account, or nothing
    local sname="" sacct="" pdb pacct
    [ -s "$SDIR/ui-seed" ] || return 0
    read -r sname sacct < "$SDIR/ui-seed" || true
    read -r pdb pacct <<<"$(world_probe)"
    if [ -n "$sacct" ] && [ "${pacct:-0}" != "0" ] && [ "$sacct" != "$pacct" ]; then
        printf 'the recording UI was seeded for %s under game account %s, but the client logs in on account %s (the client reads that account'"'"'s WTF tree)' "$sname" "$sacct" "$pacct"
    fi
    return 0
}

attach_op() {
    local target="" want_char="" acct="obs@obs:obs" email pass wtf="$FILES/WTF/Config.wtf"
    ATT_DRY=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --character) want_char="${2:?}"; shift ;;
            --account)   acct="${2:?}"; shift ;;
            --dry-run)   ATT_DRY=1 ;;
            -*)          die "unknown option for attach: $1" ;;
            *)           [ -z "$target" ] || die "attach takes one target slice (got '$target' and '$1')"; target="$1" ;;
        esac; shift
    done
    [ -n "$target" ] || die "usage: client.sh <slice> attach <target> [--character NAME] [--account EMAIL:PASS] [--dry-run]"
    IFS=: read -r email pass <<<"$acct"
    [[ "$email" =~ ^[A-Za-z0-9@._+-]+$ && "$pass" =~ ^[A-Za-z0-9._+-]+$ ]] || die "--account wants EMAIL:PASS of plain characters (got '$acct')"
    [ -z "$want_char" ] || [[ "$want_char" =~ ^[A-Za-z]+$ ]] || die "--character wants a character name (letters only)"
    local tdb="wow-$target-db" tws="wow-$target-worldserver" tnet="wow-${target}_trinitycore"
    local odb="wow-$slice-db" fwd="wow-$slice-fwd"
    attach_load
    [ -z "$ATT_TARGET" ] && [ ! -f "$ATTACH_STATE" ] || die "slice '$slice' is already attached to '${ATT_TARGET:-?}' ($ATTACH_STATE) - ./client.sh $slice detach first"
    [ "$target" != "$slice" ] || die "a slice cannot observe itself (target '$target')"
    [ -f "$(env_file "$target")" ] || die "no target slice '$target' (./stack.sh list)"
    container_exists "$tdb" || die "target '$target' has no db container $tdb (is the stack created?)"
    [ "$(docker inspect -f '{{.State.Running}}' "$tws" 2>/dev/null)" = true ] || die "target '$target' worldserver ($tws) is not running (./stack.sh up $target)"
    container_exists "$odb" || die "observer '$slice' has no db container $odb"
    container_exists "$fwd" && die "relay container $fwd already exists (a manual attach?) - docker rm -f $fwd, then retry"
    docker network inspect "$tnet" >/dev/null 2>&1 || die "target network $tnet not found"
    [ -f "$wtf" ] || die "no $wtf (is the client tree complete?)"
    [ "$ATT_DRY" = 0 ] || log "attach $slice -> $target (dry-run: nothing below is executed)"

    local tip tacct oacct orig_lad row guid cname orig_acct image
    tip="$(docker inspect -f "{{(index .NetworkSettings.Networks \"$tnet\").IPAddress}}" "$tdb")"
    [ -n "$tip" ] || die "no address for $tdb on $tnet"
    image="$(docker inspect -f '{{.Config.Image}}' "$CONTAINER")"
    tacct="$(sed -n 's/^CLIENT_ACCOUNT_ID=//p' "$(env_file "$target")" | tail -1)"

    # --- the observer's bnet account on the target (idempotent: reused when it exists) ---
    local acctsql="SELECT a.id FROM account a JOIN battlenet_accounts b ON a.battlenet_account=b.id WHERE LOWER(b.email)=LOWER('$email') ORDER BY a.id LIMIT 1"
    oacct="$(aread "$tdb" auth "$acctsql")"
    if [ -z "$oacct" ]; then
        info "creating bnet account $email on $target (console: bnetaccount create)"
        arun "$ROOT/tools/observe/observe" "$target" console "bnetaccount create $email $pass"
        if [ "$ATT_DRY" = 1 ]; then oacct="<new game account id>"
        else oacct="$(aread "$tdb" auth "$acctsql")"; [ -n "$oacct" ] || die "bnetaccount create $email left no game account on $target (observe $target console)"; fi
    else
        info "bnet account $email already on $target (game account $oacct) - reused"
    fi

    # --- the character: --character by name, else the first offline one of the target's own client account ---
    local where="online=0"
    if [ -n "$want_char" ]; then where="$where AND name='$want_char'"
    else
        [ -n "$tacct" ] && [ "$tacct" != 0 ] || die "target '$target' has no CLIENT_ACCOUNT_ID in its .env - pass --character NAME"
        where="$where AND account=$tacct"
    fi
    row="$(aread "$tdb" characters "SELECT guid,name,account FROM characters WHERE $where ORDER BY guid LIMIT 1")"
    [ -n "$row" ] || die "no offline character on '$target' matching: $where"
    IFS=$'\t' read -r guid cname orig_acct <<<"$row"
    orig_lad="$(aread "$tdb" auth "SELECT localAddress FROM realmlist ORDER BY id LIMIT 1")"
    info "target $target db $tdb at $tip; character $cname (guid $guid, account $orig_acct) -> account $oacct"

    attach_put ATT_TARGET "$target"; attach_put ATT_TARGET_IP "$tip"; attach_put ATT_EMAIL "$email"
    attach_put ATT_ACCOUNT_ID "$oacct"

    # --- 1. free 1119/8181/8185 in the observer db's netns (every slice service shares its db's netns) ---
    local s stopped=""
    for s in worldserver bnetserver; do
        if [ "$(docker inspect -f '{{.State.Running}}' "wow-$slice-$s" 2>/dev/null)" = true ]; then
            arun docker stop "wow-$slice-$s"; stopped="$stopped $s"; attach_put ATT_STOPPED "${stopped# }"
        fi
    done
    # --- 2. the observer db's netns joins the target's network ---
    if docker inspect -f '{{json .NetworkSettings.Networks}}' "$odb" | grep -q "\"$tnet\""; then
        info "$odb is already on $tnet"
    else
        arun docker network connect "$tnet" "$odb"
    fi
    attach_put ATT_NET 1
    # --- 3. the relay sidecar, in the observer's netns (one inside the client container dies on each launch) ---
    arun docker run -d --name "$fwd" --network "container:$odb" --entrypoint python3 \
        -v "$ROOT/tools/client/observer-relay.py:/relay.py:ro" "$image" -u /relay.py "$tip"
    attach_put ATT_FWD 1
    # --- 4. the one real blocker: bnetserver treats the relayed (observer) address as LAN and hands out localAddress ---
    attach_put ATT_LOCALADDR "$orig_lad"
    asql "$tdb" auth "UPDATE realmlist SET localAddress='127.0.0.1'"
    # --- 5. the character moves onto the observer's account (realm list count + last-played row follow) ---
    attach_put ATT_GUID "$guid"; attach_put ATT_ORIG_ACCT "$orig_acct"
    asql "$tdb" characters "UPDATE characters SET account=$oacct WHERE guid=$guid AND online=0"
    attach_numchars "$tdb" "$orig_acct"; attach_numchars "$tdb" "$oacct"
    asql "$tdb" - "REPLACE INTO auth.account_last_played_character (accountId,region,battlegroup,realmId,characterName,characterGUID,lastPlayedTime) SELECT $oacct,r.Region,r.Battlegroup,r.id,'$cname',$guid,UNIX_TIMESTAMP() FROM auth.realmlist r ORDER BY r.id LIMIT 1"
    # --- 6. the observer's Config.wtf: log in as the observer account, no remembered account list ---
    attach_put ATT_WTF_NAME "$(grep -E '^SET accountName ' "$wtf" || true)"
    attach_put ATT_WTF_LIST "$(grep -E '^SET accountList ' "$wtf" || true)"
    if [ "$ATT_DRY" = 1 ]; then info "[dry-run] $wtf: SET accountName \"$email\"; drop SET accountList"
    else wtf_set "$wtf" accountName "$email"; sed -i -E '/^SET accountList /d' "$wtf"; fi

    log "$([ "$ATT_DRY" = 1 ] && echo "would attach" || echo attached) $slice -> $target"
    info "state: $ATTACH_STATE (read by status / enter-world: they poll $tdb with game account $oacct)"
    info "next : ./client.sh $slice launch --portal 127.0.0.1 --account $email:$pass   then   ./client.sh $slice enter-world"
    info "undo : ./client.sh $slice detach     (a target worldserver restart drops both clients)"
}

detach_op() {
    ATT_DRY=0
    while [ $# -gt 0 ]; do case "$1" in --dry-run) ATT_DRY=1 ;; *) die "unknown option for detach: $1" ;; esac; shift; done
    [ -f "$ATTACH_STATE" ] || die "slice '$slice' is not attached ($ATTACH_STATE does not exist)"
    attach_load
    local target="$ATT_TARGET" tdb tnet odb="wow-$slice-db" fwd="wow-$slice-fwd" wtf="$FILES/WTF/Config.wtf" s tdb_up=0
    [ -n "$target" ] || die "$ATTACH_STATE has no ATT_TARGET - remove the file by hand if nothing was changed"
    tdb="wow-$target-db"; tnet="wow-${target}_trinitycore"
    [ "$ATT_DRY" = 0 ] || log "detach $slice from $target @ ${ATT_TARGET_IP:-?} (dry-run: nothing below is executed)"
    if [ "$(docker inspect -f '{{.State.Running}}' "$tdb" 2>/dev/null)" = true ]; then tdb_up=1; fi
    # a closed client's character stays online on the target until its session times out (measured
    # ~60 s after `close`, item 460 acceptance), so wait for the logout before refusing
    if [ "$tdb_up" = 1 ] && [ -n "$ATT_GUID" ] \
       && [ "$(aread "$tdb" characters "SELECT online FROM characters WHERE guid=$ATT_GUID")" = 1 ]; then
        [ "$ATT_DRY" = 0 ] && info "character $ATT_GUID still online on $target - waiting up to 90 s for the logout"
        if [ "$ATT_DRY" != 0 ] \
           || ! wait_until 90 "[ \"\$(aread $tdb characters 'SELECT online FROM characters WHERE guid=$ATT_GUID')\" = 0 ]"; then
            die "character $ATT_GUID is online on $target - ./client.sh $slice close (log the observer out) first"
        fi
    fi
    # reverse of attach: relay, network, target db, Config.wtf, own servers
    if [ "$ATT_FWD" = 1 ] || container_exists "$fwd"; then container_exists "$fwd" && arun docker rm -f "$fwd"; fi
    if [ "$ATT_NET" = 1 ] && docker inspect -f '{{json .NetworkSettings.Networks}}' "$odb" 2>/dev/null | grep -q "\"$tnet\""; then
        arun docker network disconnect "$tnet" "$odb"
    fi
    if [ "$tdb_up" = 1 ]; then
        [ -z "$ATT_LOCALADDR" ] || asql "$tdb" auth "UPDATE realmlist SET localAddress='$ATT_LOCALADDR'"
        if [ -n "$ATT_GUID" ] && [ -n "$ATT_ORIG_ACCT" ]; then
            asql "$tdb" characters "UPDATE characters SET account=$ATT_ORIG_ACCT WHERE guid=$ATT_GUID AND online=0"
            attach_numchars "$tdb" "$ATT_ORIG_ACCT"; [ -z "$ATT_ACCOUNT_ID" ] || attach_numchars "$tdb" "$ATT_ACCOUNT_ID"
        fi
        [ -z "$ATT_ACCOUNT_ID" ] || asql "$tdb" auth "DELETE FROM account_last_played_character WHERE accountId=$ATT_ACCOUNT_ID"
    else
        info "warning: $tdb is not running - the target's realmlist.localAddress ('${ATT_LOCALADDR}') and character $ATT_GUID (account ${ATT_ORIG_ACCT}) were NOT restored; fix them by hand"
    fi
    if [ "$ATT_DRY" = 1 ]; then info "[dry-run] $wtf: restore SET accountName/accountList as before attach"
    elif [ -f "$wtf" ]; then
        sed -i -E '/^SET (accountName|accountList) /d' "$wtf"
        { [ -z "$ATT_WTF_NAME" ] || printf '%s\n' "$ATT_WTF_NAME"; [ -z "$ATT_WTF_LIST" ] || printf '%s\n' "$ATT_WTF_LIST"; } >> "$wtf"
    fi
    for s in $ATT_STOPPED; do arun docker start "wow-$slice-$s"; done
    arun rm -f "$ATTACH_STATE"
    log "$([ "$ATT_DRY" = 1 ] && echo "would detach" || echo detached) $slice from $target"
    info "the bnet account ${ATT_EMAIL:-obs@obs} stays on $target (harmless); the observer's own servers are back: ${ATT_STOPPED:-none were stopped}"
}

# Ops that need the container-local compositor's pixels or synthetic input: only `sway` has them
# (require_sway above).  Checked once here, before the dispatch, so each such op refuses identically
# rather than failing obscurely (or reaching for the host's own compositor).
case "${1:-}" in
    shot|record|read|screen|key|type|click|move|button|evidence) require_sway "$1" ;;
esac

case "${1:-status}" in
status)
    shift || true
    log "client '$slice'"
    info "container: $(state)   portal: $PORTAL   display: $MODE"
    info "tree     : $CDIR"
    info "prefix   : $ROOT/${CLIENT_PREFIX_DIR#./}"
    info "evidence : $EDIR"
    if [ "$(state)" = "running" ] && [ "$MODE" = wayland ]; then
        # No container-local compositor in this mode: the window is owned by the host's own
        # compositor, which the agent can neither capture nor probe (geometry is not readable from
        # here).  Report the state the agent *can* read - the client's sockets.
        info "display  : wayland - a window on the HOST compositor (${WAYLAND_DISPLAY_NAME:-wayland-0}); the agent has no pixels or input here (./client.sh $slice display sway)"
        info "processes: $(processes)"
        info "sockets  : $(sockets)  (1119 bnet, 8181 LoginREST, 8185 world - a live 8185 means the character list)"
    elif [ "$(state)" = "running" ]; then
        # Item 349: the socket files outlive the compositor, so "the file exists" is not liveness -
        # ask the compositor itself, and say so in the same breath as the cure.
        if compositor_alive; then
            info "compositor: alive - $(compositor_globals) globals, ipc ok - headless, socket wayland-1"
        else
            info "compositor: DEAD - $(compositor_globals) globals, no sway IPC round-trip - headless, socket wayland-1"
            info "            the socket file outlives a segfaulted sway, so it says nothing; cure: $(compositor_cure)"
        fi
        info "seat     : $(sway_cx "swaymsg -t get_seats 2>/dev/null | tr -d ' \n' | cut -c1-120")"
        info "inputs   : $(sway_cx "swaymsg -t get_inputs 2>/dev/null | grep -c '\"identifier\"' || true") device(s) - no /dev/input; client-inputd holds the keyboard+pointer capabilities"
        info "inputd   : $(inputd_ready && echo ready || echo "NOT READY - $(inputd_state)")  ${RES} (pointer fifo: $SDIR/input.fifo)"
        info "geometry : $(geometry_verdict)"
        info "processes: $(processes)"
        info "sockets  : $(sockets)  (1119 bnet, 8181 LoginREST, 8185 world - a live 8185 means the character list)"
    fi
    read -r pdb pacct <<<"$(world_probe)"
    if [ "${pacct:-0}" != "0" ]; then
        online="$(online_names "$pdb" "$pacct" "CONCAT(name,'/',level)" 2>/dev/null)"
        info "in world : ${online:-none of account ${pacct} is online}$([ "$pdb" = "wow-$slice-db" ] || printf '  (observer on %s)' "$pdb")"
    fi
    client_state
    info "client   : ${CS_STATE:-no line of this launch}${CS_CHAR:+ as $CS_CHAR}  (ServerClient.log)"
    info "screen   : $(screen_now)   launcher log: $SDIR/launcher.log"
    ;;

up|down|restart)
    op="$1"; shift || true
    case "$op" in
        up)      ensure_machine_id "$MACHINE_ID"; compose up -d client >/dev/null ;;
        down)    compose stop client >/dev/null ;;
        restart) ensure_machine_id "$MACHINE_ID"; compose restart client >/dev/null ;;
    esac
    sleep 2
    log "client $op: $(state)"
    # `restart` is the cure for a dead compositor (item 349), so say whether the entrypoint brought a
    # live one back.  Docker reports the container running *before* the entrypoint has finished
    # bringing sway up, so this waits for a round-trip instead of reading a file.  The opt-in
    # `wayland` mode has no container compositor; there the client presents on the host's.
    if [ "$MODE" = sway ]; then
        case "$op" in
            up|restart)
                if wait_compositor 20; then
                    info "compositor: alive - $(compositor_globals) globals, ipc ok - headless, socket wayland-1"
                else
                    info "compositor: DEAD - $(compositor_globals) globals, no sway IPC round-trip (see /state/sway.log in the container)"
                fi
                ;;
        esac
    else
        case "$op" in
            up|restart) info "display  : wayland - the client presents on the HOST compositor (${WAYLAND_DISPLAY_NAME:-wayland-0})" ;;
        esac
    fi
    ;;

display)
    # Show or switch how the client is displayed: `sway` (default; container-local, X-free, agent-only)
    # or `wayland` (opt-in; a window on the HOST compositor, for a human).  Switching rewrites the
    # slice's .env - the ONE record of the mode, which compose_files reads - and recreates the client
    # container, because the mode decides both the client's environment and the override files.  Only
    # the client is recreated: the stack's shared network namespace is owned by `db`, not by it.
    shift || true
    if [ $# -eq 0 ]; then
        log "display mode: $MODE"
        case "$MODE" in
            sway)    info "container-local, X-free sway (headless backend) - agent-only: grim/wf-recorder pixels, keyinject keys, click the pointer; the game never sees a host socket" ;;
            wayland) info "a window on YOUR compositor (${WAYLAND_DISPLAY_NAME:-wayland-0}) - best quality, no compositor hop; the agent has no pixels or input here and reads state via status/logs/db" ;;
            *)       info "unknown mode '$MODE' in the slice's .env" ;;
        esac
        exit 0
    fi
    new="$1"; shift || true
    case "$new" in sway|wayland) ;; *) die "display must be sway|wayland (got '$new')" ;; esac
    if [ "$new" = wayland ]; then
        [ -n "${WAYLAND_DISPLAY:-}" ] || die "WAYLAND_DISPLAY is unset - run this from the host's Wayland session, or use 'display sway'"
        [ -n "${XDG_RUNTIME_DIR:-}" ] || die "XDG_RUNTIME_DIR is unset - run this from the host's Wayland session"
        [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ] \
            || die "no Wayland socket at $XDG_RUNTIME_DIR/$WAYLAND_DISPLAY - is this shell in the Wayland session?"
    fi
    # Rewrite the mode keys in place, preserving the rest of the .env (the whole compose interpolation
    # for this stack).  grep's exit 1 ("nothing filtered", the first-time case) is tolerated; a failing
    # grep is not, or an empty temp file would silently replace the .env.  In `sway` mode the wayland
    # keys are stripped, so a stale socket path cannot linger.
    rc=0
    grep -vE '^(CLIENT_DISPLAY_MODE|WAYLAND_DISPLAY_NAME|CLIENT_WAYLAND_SOCKET)=' "$ENVF" > "$ENVF.tmp" 2>/dev/null || rc=$?
    [ "$rc" -le 1 ] || { rm -f "$ENVF.tmp"; die "refusing to rewrite $ENVF: filtering the display keys failed (grep exit $rc)"; }
    {
        printf 'CLIENT_DISPLAY_MODE=%s\n' "$new"
        if [ "$new" = wayland ]; then
            printf 'WAYLAND_DISPLAY_NAME=%s\n' "$WAYLAND_DISPLAY"
            printf 'CLIENT_WAYLAND_SOCKET=%s\n' "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY"
        fi
    } >> "$ENVF.tmp"
    mv "$ENVF.tmp" "$ENVF"
    ensure_machine_id "$MACHINE_ID"
    log "Switching display mode: $MODE -> $new (recreates the client container)"
    # compose_files reads the .env just written, so this call already carries the new override set -
    # no second pass is needed.
    compose up -d --force-recreate client >/dev/null
    info "display mode: $new (client container recreated)"
    ;;

launch)
    shift || true
    portal="$PORTAL"; wait_s=150; harness=on; replace=1; mods=""; pick=""; enter=0; hold=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --portal)  portal="${2:?}"; shift ;;
            --character) pick="${2:?}"; shift ;;
            --enter)   enter=1 ;;
            --account) IFS=: read -r CLIENT_ACCOUNT_NAME CLIENT_ACCOUNT_PASS <<<"${2:?}"; shift ;;
            --wait)    wait_s="${2:?}"; shift ;;
            --no-wait) wait_s=0 ;;
            --hold)    hold=1; wait_s=0 ;;
            --no-harness) harness=off ;;
            --keep-existing) replace=0 ;;
            --mods)
                # The Burralis custom-file mode (Commandline Usage.txt); Disable is its default, so
                # omitting the flag is the normal launch.  Interface replaces Blizzard's own interface
                # files listed in _retail_/mappings/*.txt with _retail_/files/<path> (item 560).
                mods="${2:?}"; shift
                case "$mods" in Disable|Replace|Add|Basic|Interface|Full) ;;
                    *) die "--mods takes Disable|Replace|Add|Basic|Interface|Full, not '$mods'" ;; esac ;;
            *) die "unknown option for launch: $1" ;;
        esac; shift
    done
    # --character: the secure carrier selects the named character in the character list (its glue
    # block, WthSecure.lua), so the launch loads it (--mods Interface) and the installed copy carries the name.
    if [ -n "$pick" ]; then
        [[ "$pick" =~ ^[A-Za-z]+$ ]] || die "launch --character takes a character name (letters only, got '$pick')"
        [ -z "$mods" ] && mods=Interface
        [ "$mods" = Interface ] || [ "$mods" = Full ] || die "launch --character needs the secure carrier, which --mods $mods does not load"
    fi
    if [ "$enter" = 1 ]; then
        [ -z "$mods" ] && mods=Interface
        [ "$mods" = Interface ] || [ "$mods" = Full ] || die "launch --enter needs the secure carrier, which --mods $mods does not load"
    fi
    [ "$hold" = 0 ] || [ "$enter" = 1 ] || die "launch --hold needs --enter: the carrier is what logs in once the login is let through"
    # A login held for these options: let it through instead of starting the game again.
    if [ "$hold" = 0 ] && [ "$(launch_field held)" = 1 ] && [ -n "$(client_procs)" ] \
        && [ "$(launch_field harness)/$(launch_field mods)/$(launch_field pick)/$(launch_field enter)/$(launch_field portal)" = "$harness/${mods:-Disable}/$pick/$enter/$portal" ]; then
        log "Letting the held login through"
        login_release
        if enter_wait "$wait_s"; then rc=0; else rc=$?; fi
        enter_report "$rc" "$wait_s" || exit 1
        exit 0
    fi
    # The item 560 secure carrier shadows a real Blizzard file: never launch a copy built for another
    # client build into the mode that loads it.
    if [ "$mods" = Interface ] || [ "$mods" = Full ]; then
        rc=0; "$ROOT/tools/client-testing/secure/wth-carrier" check "$FILES" >/dev/null || rc=$?
        [ "$rc" = 1 ] && die "$("$ROOT/tools/client-testing/secure/wth-carrier" check "$FILES" || true)"
    fi
    fresh=0
    # A slice whose deploy dir is still the HOST build (seeded by `new`, never rebuilt) would be
    # watched running other code than its tree holds - the launch is when that matters most, so say so
    # before the container starts (trap slice-stale-seeded-build). A warning, not a refusal: `new
    # --with-client --launch` legitimately reaches the character list on a seeded binary.
    warn_slice_rev "$slice"
    # REPLACE, do not add (user, 2026-10-07): close whatever client is already up BEFORE anything is
    # started, so a re-launch during a test cannot leave the human with two clients.  `--keep-existing`
    # is the explicit opt-out.  Same helper as the `close` op.
    #
    # And a used world cannot present again (item 366, `world_used` above): when this container's
    # client world has already been used - the marker from any earlier launch here, or a client this
    # call just reaped - the container is restarted first.  A reap that could not finish (it printed
    # "still running after SIGKILL") is the same verdict, not a refusal: the restart takes the whole
    # PID namespace, so nothing survives it, and the container comes back fresh for this launch.
    if [ "$replace" = 1 ]; then
        if [ -n "$(client_procs)" ]; then used=1; else used=0; fi
        client_stop 5 || used=1
        if [ "$used" = 1 ] || world_used; then
            log "restarting $CONTAINER: its client world has been used (item 366 - only a fresh container presents again)"
            ensure_machine_id "$MACHINE_ID"
            compose restart client >/dev/null
            fresh=1
        fi
        rm -f "$WORLD_USED"          # the container is fresh from here; start_launcher writes it again
    else
        info "launch --keep-existing: leaving any client already running in $CONTAINER alone"
    fi
    if [ "$(state)" != "running" ]; then
        ensure_machine_id "$MACHINE_ID"; compose up -d client >/dev/null; sleep 3; fresh=1
    fi
    # Item 349: the container can be Up with a DEAD compositor - sway's sockets live in the
    # bind-mounted runtime dir and outlive a segfault, so nothing else here would notice and the wait
    # below would burn its whole window only to report "NOT logged in" (measured 2026-10-06: a full
    # 150 s).  Ask the compositor itself and name the cure.  A container this launch had to start gets
    # the entrypoint's own startup budget; one that was already running gets a short grace, so a dead
    # compositor is refused in seconds.
    # Only `sway` has a container-local compositor to await; in `wayland` the client presents on the
    # host's compositor, which this container cannot read (and must not).  The launch itself and the
    # login wait (sockets, characters.online) are the same in both modes.
    if [ "$MODE" = sway ]; then
        grace=3; [ "$fresh" = 0 ] || grace=20
        if ! wait_compositor "$grace"; then
            info "compositor: DEAD - $(compositor_globals) globals, no sway IPC round-trip - the container is $([ "$fresh" = 0 ] && echo up || echo starting) but it can draw nothing"
            die "refusing to launch into a dead compositor: the launcher cannot log in.  Cure: $(compositor_cure)"
        fi
    fi
    log "Launching the game client -> $portal"
    info "starting: wine 'Burralis Game Launcher.exe' --portal $portal${mods:+ --mods $mods}   (uid CLIENT_UID, display: $MODE, harness: $harness)"
    wtf_set "$FILES/WTF/Config.wtf" portal "$portal"
    # The window must be *maximized*: with `gxWindow 1` and maximize off, WoW asks Wine for a captioned
    # window and Wine paints its own nonclient caption **inside** the toplevel (measured 2026-09-29: a
    # 1228x720 surface holding a 1220x686 client area, 30 caption rows and a 52 px black band), which
    # skews every capture - and which no compositor setting can remove, since sway draws nothing
    # (`deco_rect 0x0`) and `winewayland.so` has no `Decorated` knob at all.
    # `GxMaximize "1"` gives a 1280x720 window at 0,0 with game content from row 0 and a matching vkd3d
    # swapchain (slice `borderless`, arm G - the same value the human's own live client carries).  Set
    # here as well as in `stack.sh new`, so a slice created before this landed is repaired by its next
    # launch.
    wtf_set "$FILES/WTF/Config.wtf" GxMaximize 1
    # The client must also render *neutrally*.  WoW's `Contrast` is a contrast expansion about mid-grey,
    # and the base trees carry the non-neutral 60: measured 2026-10-02 (slice `bargamma`) a 17-point grey
    # ramp is `out = 1.0345*in - 4.20` at 60 (so 1 -> 0 and 24 -> 20) and the exact identity at 50.  That
    # silently corrupts every *pixel* oracle - item 243's encoded state bar cannot decode at all, because
    # its version byte 1 arrives as 0 - so it is forced here for every launch, exactly as `GxMaximize` is,
    # which also repairs a slice whose client tree predates this.
    wtf_set "$FILES/WTF/Config.wtf" Contrast 50
    addons_isolate "$harness"
    # Which UI this launch left behind, for the pixel verbs to warn from: `shot`/`record` read this
    # file (never the addon tree) to say when a frame carries the harness overlay.
    mkdir -p "$SDIR"
    carrier_pick "$pick" "$enter"
    printf 'harness=%s\nmods=%s\npick=%s\nenter=%s\nportal=%s\nsince=%s\n' "$harness" "${mods:-Disable}" "$pick" "$enter" "$portal" "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)" > "$SDIR/launch-mode"
    printf '%s\n%s\n' "$CLIENT_ACCOUNT_NAME" "$CLIENT_ACCOUNT_PASS" > "$FILES/login.txt"
    mkdir -p "$EDIR"
    rm -f "$LOGS"/*.log "$LOGS"/*.log.old           # a stale log must not satisfy the readiness wait
    wr=0
    if [ "$hold" = 1 ]; then
        docker stop -t 5 "wow-$slice-bnetserver" >/dev/null || die "launch --hold: could not stop wow-$slice-bnetserver"
        printf 'held=1\n' >> "$SDIR/launch-mode"
    fi
    start_launcher
    if [ "$hold" = 1 ]; then info "login held (bnetserver stopped) - the same launch without --hold lets it through"; exit 0; fi
    if [ "$wait_s" = 0 ]; then info "not waiting (--no-wait); watch with: ./client.sh $slice logs --which general"; exit 0; fi
    log "Waiting up to ${wait_s}s for the character screen"
    if wait_login "$wait_s"; then wr=0; else wr=$?; fi
    if [ "$wr" = 2 ]; then
        # A fresh slice's prefix carries the template's Windows build until wine's own prefix update
        # runs on the first start, which stamps win11/build 22000 over it - and the Burralis launcher
        # then refuses before it draws anything (`stamp_win_build` above, trap client-prefix-win-build).
        # Kill the prefix's wineserver first: a live one writes its own registry back over the stamp.
        info "the launcher refused the prefix's Windows build - stamping $(win_build_reg)"
        # The kill needs two things, each of which cost a slice before it was right: the absolute path
        # (`wineserver` is not on the container's PATH, so a bare call runs nothing) and the prefix
        # OWNER's uid (`docker exec` is root, and wineserver answers "wineserver: <prefix> is not owned
        # by you" and exits 1 for anyone else).  Either way `|| true` read it as a successful kill while
        # server kept the old build cached and wrote it back over the stamp as it exited, so the retry
        # refused again on a stamp that was correct on disk.  Run both as the game's own uid (the same
        # `launch_as` the launcher uses), wait for the server to be gone, and print what it said
        # instead of discarding it.
        ws_msg="$(cx "${launch_as} $PROTON_BIN/wineserver -k; ${launch_as} timeout 15 $PROTON_BIN/wineserver -w" 2>&1)" \
            || info "the prefix's wineserver would not stop - the stamp may not stick"
        [ -z "$ws_msg" ] || info "$ws_msg"   # its own message already starts with "wineserver:"
        stamp_win_build "$(win_build_reg)" || info "could not stamp the prefix registry - the launcher may refuse again"
        rm -f "$LOGS"/*.log "$LOGS"/*.log.old
        start_launcher
        log "Waiting up to ${wait_s}s for the character screen (after the build stamp)"
        if wait_login "$wait_s"; then wr=0; else wr=$?; fi
    fi
    if [ "$wr" = 0 ]; then
        info "logged in - the client holds a world socket (:8185), i.e. it is at the character list"
        if [ "$enter" = 1 ]; then
            if enter_wait 90; then wr=0; else wr=$?; fi
            enter_report "$wr" 90 || exit 1
            exit 0
        fi
        info "sockets: $(sockets)"
        info "next: ./client.sh $slice enter-world   (or shot / addon dump)"
    else
        if [ "$wr" = 3 ]; then
            info "compositor: DEAD - sway stopped answering during the wait, so no login was possible ($(compositor_globals) globals, no IPC round-trip)"
            info "cure: $(compositor_cure)"
        fi
        info "NOT logged in after ${wait_s}s; the client's sockets: $(sockets)"
        if client_never_presented; then
            info "the game created its D3D12 device but never presented a frame (vkd3d-proton created the"
            info "swapchain and no image came back) - a used client world (item 366).  Cure: $(compositor_cure)"
        fi
        info "launcher said:"
        client_failure_lines | /usr/bin/sed 's/^/    /'
        info "full launcher log: $SDIR/launcher.log   (screenshot: ./client.sh $slice shot)"
        exit 1
    fi
    ;;

close)
    # Stop the client running in the container - the reap `launch` does before it starts, on its own.
    # Mode-independent on purpose (the process table, never sway), so it also works in `wayland`,
    # where the client is a window on the human's own compositor.  It does NOT reset the container: the
    # world stays used (item 366), the next `launch` restarts the container, and the note below says so.
    shift || true
    wait_s=5
    while [ $# -gt 0 ]; do
        case "$1" in
            --wait) wait_s="${2:?}"; shift ;;
            *) die "unknown option for close: $1" ;;
        esac; shift
    done
    rc=0
    client_stop "$wait_s" || rc=$?
    [ "$rc" != 0 ] || session_end
    if [ "$rc" = 0 ] && world_used && [ "$(state)" = running ]; then
        info "note: this container's client world is used - the next launch restarts the container (item 366)"
    fi
    exit "$rc"
    ;;

shot)
    shift || true
    label=client; force=0; tmp=0
    while [ $# -gt 0 ]; do case "$1" in --name) label="${2:?}"; shift ;; --force) force=1 ;; --tmp) tmp=1 ;; *) die "unknown option for shot: $1" ;; esac; shift; done
    geometry_gate shot "$force"
    harness_warning shot
    # --tmp keeps a *polled* frame out of the evidence dir: `screen --wait-for` shoots once a second,
    # and a 60 s wait is 60 x ~1.2 MB of the same screen.  The reader takes the same route
    # (`read` captures the bar to ${TMPDIR:-/tmp}) for the same reason.
    if [ "$tmp" = 1 ]; then
        out="${TMPDIR:-/tmp}/wth-shot-$$-$label.png"
    else
        mkdir -p "$EDIR"
        out="$EDIR/$(date +%Y%m%d-%H%M%S)-$label.png"
    fi
    # grim speaks wlr-screencopy, and the whole output *is* the client (the game window is its only
    # toplevel), so the output grab and the client-area grab are the same rectangle.
    cx 'grim -o HEADLESS-1 /tmp/shot.png'
    docker cp "$CONTAINER:/tmp/shot.png" "$out" >/dev/null
    printf '%s  (%s)\n' "$out" "$(identify -format '%wx%h %b' "$out" 2>/dev/null || echo 'size unknown')"
    ;;

record)
    shift || true
    # `record start|stop|status` is the open-ended recorder; `record clip [--seconds N]` (also bare
    # `record --seconds N`, which the DSL's `record` verb sends) is the fixed-length clip.
    sub=clip
    case "${1:-}" in
        start|stop|status|clip) sub="$1"; shift ;;
        -h|--help) printf 'usage: client.sh <slice> record start [--codec h264|hevc|av1] [--fps N] [--bitrate B] [--encoder nvenc|software] [--no-audio] [--force]\n       client.sh <slice> record stop [--name LABEL]\n       client.sh <slice> record status\n       client.sh <slice> record clip [--seconds N] [--fps N] [--no-audio] [--force]\n'; exit 0 ;;
    esac
    case "$sub" in
    start)
        codec=h264; fps=60; bitrate=""; encoder=nvenc; force=0; no_audio=0
        while [ $# -gt 0 ]; do case "$1" in
            --codec) codec="${2:?}"; shift ;; --fps) fps="${2:?}"; shift ;; --bitrate) bitrate="${2:?}"; shift ;;
            --encoder) encoder="${2:?}"; shift ;; --force) force=1 ;; --no-audio) no_audio=1 ;;
            *) die "unknown option for record start: $1" ;; esac; shift; done
        case "$codec" in h264|hevc|av1) ;; *) die "record start: --codec is h264, hevc or av1 (got '$codec')" ;; esac
        case "$encoder" in nvenc|software) ;; *) die "record start: --encoder is nvenc or software (got '$encoder')" ;; esac
        [[ "$fps" =~ ^[0-9]+$ ]] || die "record start: --fps is a whole number (got '$fps')"
        if [ -z "$bitrate" ]; then
            if [ "${RES#*x}" -le 1080 ] 2>/dev/null; then bitrate=12M; else bitrate=45M; fi
        fi
        [[ "$bitrate" =~ ^[0-9]+[kKmM]?$ ]] || die "record start: --bitrate is a number with an optional k or m (got '$bitrate')"
        bits="$bitrate"
        case "$bitrate" in *[kK]) bits=$(( ${bitrate%?} * 1000 )) ;; *[mM]) bits=$(( ${bitrate%?} * 1000000 )) ;; esac
        seed_why="$(seed_mismatch)"
        if [ -n "$seed_why" ]; then
            [ "$force" = 1 ] || die "record start: $seed_why - run ./client.sh $slice ui-seed <character>, log out and enter again (or --force)"
            info "warning: $seed_why (--force)"
        fi
        meter_reset "$force"
        geometry_gate record "$force"
        harness_warning record
        # A take is made with the recording UI (meters, layout, no What's New popup): `ui-seed` writes it
        # for the camera character before it logs in, and leaves its name here.
        if [ ! -s "$SDIR/ui-seed" ] && [ "$force" = 0 ]; then
            die "record start: no camera character has the recording UI - run ./client.sh $slice ui-seed <character> before the character logs in (or --force)"
        fi
        case "$codec" in h264) sw=libx264 ;; hevc) sw=libx265 ;; av1) sw=libsvtav1 ;; esac
        enc="${codec}_nvenc"
        if [ "$encoder" = nvenc ] && ! cx "ffmpeg -hide_banner -encoders 2>/dev/null | grep -qw $enc"; then
            info "warning: the container has no $enc encoder - falling back to $sw (software; far below real time at high resolution)"
            enc="$sw"
        elif [ "$encoder" = software ]; then
            enc="$sw"
        fi
        # A stale recorder is cleared by exact process name (never `pkill -f`, which matches this
        # command line); the capture is a mkv because it stays playable after a SIGKILL, unlike an mp4.
        cx "pkill -KILL -x wf-recorder || true; rm -f /tmp/rec.mkv /tmp/rec.mp4"
        audio="$(rec_audio_args "$no_audio")"
        cx "setsid nohup wf-recorder -o HEADLESS-1 -f /tmp/rec.mkv -c $enc -r $fps -p b=$bits $audio >/tmp/wf-recorder.log 2>&1 </dev/null &"
        sleep 2
        cx 'pgrep -x wf-recorder >/dev/null' \
            || die "wf-recorder did not stay up - read /tmp/wf-recorder.log (./client.sh $slice exec cat /tmp/wf-recorder.log)"
        cx 'date +%s > /tmp/rec.start'
        log "Recording started $(date '+%Y-%m-%d %H:%M:%S %Z'): $enc, $fps fps, $bitrate, ${RES}, audio: $([ -n "$audio" ] && echo 'game.monitor aac' || echo none) (record stop finalizes it)"
        ;;
    stop)
        label=recording
        while [ $# -gt 0 ]; do case "$1" in --name) label="${2:?}"; shift ;; *) die "unknown option for record stop: $1" ;; esac; shift; done
        cx 'pgrep -x wf-recorder >/dev/null' || die "no recorder is running (./client.sh $slice record start)"
        cx "pkill -INT -x wf-recorder || true"
        # After the INT the recorder writes the frames it still holds: the wait lasts while the file grows. A recorder that
        # writes nothing for 30 s, or is not done after 10 min, is killed; the mkv is playable either way.
        # shellcheck disable=SC2016  # the script runs inside the container
        cx 'last=0; still=0
            for i in $(seq 1 600); do
                pgrep -x wf-recorder >/dev/null || exit 0
                size=$(stat -c %s /tmp/rec.mkv 2>/dev/null || echo 0)
                if [ "$size" = "$last" ]; then still=$((still + 1)); else still=0; last=$size; fi
                [ "$still" -lt 30 ] || break
                sleep 1
            done
            pkill -KILL -x wf-recorder; sleep 1; exit 0'
        rsize="$(cx 'stat -c %s /tmp/rec.mkv 2>/dev/null || echo 0' | tr -dc 0-9)"
        [ "${rsize:-0}" -ge 1024 ] || die "the take is missing or under 1 KB (${rsize:-0} bytes) - read /tmp/wf-recorder.log (./client.sh $slice exec cat /tmp/wf-recorder.log); a take needs screen damage"
        mkdir -p "$EDIR"
        stamp="$(date +%Y%m%d-%H%M%S)"
        out="$EDIR/$stamp-$label.mp4"; outmkv="$EDIR/$stamp-$label.mkv"
        docker cp "$CONTAINER:/tmp/rec.mkv" "$outmkv" >/dev/null
        if cx 'ffmpeg -v error -y -i /tmp/rec.mkv -c copy /tmp/rec.mp4'; then
            docker cp "$CONTAINER:/tmp/rec.mp4" "$out" >/dev/null
            show="$out"
        else
            info "warning: the mp4 remux failed - the mkv is kept: $outmkv"
            out=""; show="$outmkv"
        fi
        [ -z "$out" ] || printf '%s  (%s)\n' "$out" "$(du -h "$out" | cut -f1)"
        printf '%s  (%s)\n' "$outmkv" "$(du -h "$outmkv" | cut -f1)"
        if command -v ffprobe >/dev/null 2>&1; then
            printf 'ffprobe: %s\n' "$(ffprobe -v error -count_packets -select_streams v:0 -show_entries stream=nb_read_packets:format=duration -of csv=p=0 "$show" 2>&1 | tr '\n' ' ')"
            printf 'audio: %s\n' "$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name,sample_rate,channels -of csv=p=0 "$show" 2>&1 | tr '\n' ' ' | sed 's/^ *$/none/')"
        else
            printf 'ffprobe: %s\n' "$(cx 'ffprobe -v error -count_packets -select_streams v:0 -show_entries stream=nb_read_packets:format=duration -of csv=p=0 /tmp/rec.mkv' 2>&1 | tr '\n' ' ')"
        fi
        ;;
    status)
        if cx 'pgrep -x wf-recorder >/dev/null'; then
            # shellcheck disable=SC2016  # the script runs inside the container
            cx 'now=$(date +%s); st=$(cat /tmp/rec.start 2>/dev/null || echo "$now"); printf "recording: running %ss, /tmp/rec.mkv %s bytes\n" "$((now - st))" "$(stat -c %s /tmp/rec.mkv 2>/dev/null || echo 0)"'
        else
            echo "recording: no recorder running"
        fi
        ;;
    clip)
    secs=20; fps=15; force=0; no_audio=0
    while [ $# -gt 0 ]; do case "$1" in --seconds) secs="${2:?}"; shift ;; --fps) fps="${2:?}"; shift ;; --force) force=1 ;; --no-audio) no_audio=1 ;; *) die "unknown option for record: $1" ;; esac; shift; done
    geometry_gate record "$force"
    harness_warning record
    mkdir -p "$EDIR"
    log "Recording ${secs}s of the client display at ${fps} fps"
    # wf-recorder is grim's recording sibling (wlr-screencopy + libav); it finalizes on SIGINT, which
    # is what `timeout -s INT` sends.  -k 5 KILLs it after a grace: a recorder that ignored the INT
    # used to hang this op forever.  A stale recorder (or clip) from an earlier take is cleared first -
    # by exact process name inside the container (never `pkill -f`, which would match this command line).
    cx "pkill -KILL -x wf-recorder || true; rm -f /tmp/rec.mp4"
    audio="$(rec_audio_args "${no_audio:-0}")"
    cx "timeout -k 5 -s INT $secs wf-recorder -o HEADLESS-1 -f /tmp/rec.mp4 -c libx264 -r $fps $audio >/tmp/wf-recorder.log 2>&1; echo recorded"
    rsize="$(cx 'stat -c %s /tmp/rec.mp4 2>/dev/null || echo 0' | tr -dc 0-9)"
    [ "${rsize:-0}" -ge 1024 ] || die "the take is missing or under 1 KB (${rsize:-0} bytes) - read /tmp/wf-recorder.log (./client.sh $slice exec cat /tmp/wf-recorder.log); a take needs screen damage (a static scene records 0 frames)"
    out="$EDIR/$(date +%Y%m%d-%H%M%S)-recording.mp4"
    docker cp "$CONTAINER:/tmp/rec.mp4" "$out" >/dev/null
    printf '%s  (%s)\n' "$out" "$(du -h "$out" | cut -f1)"
        ;;
    esac
    ;;

key)
    shift || true
    [ $# -gt 0 ] || die "usage: client.sh <slice> key <chord...>  (e.g. Return, 'alt+F4', space)"
    # compositor-scoped: keyinject uploads a real evdev keymap over zwp_virtual_keyboard_v1 (over the
    # capability client-inputd holds) and creates no kernel device, so nothing here can reach the host
    # (see the block above).
    for chord in "$@"; do
        case "$chord" in
            *+*) inject_chord "$chord" ;;
            *)   inject_key "$chord" ;;
        esac
    done
    echo "sent (evdev keycodes through keyinject): $*"
    ;;

type)
    shift || true
    raw=0; verify=1
    while [ $# -gt 0 ]; do
        case "$1" in --raw) raw=1 ;; --no-verify) verify=0 ;; *) break ;; esac
        shift
    done
    [ $# -gt 0 ] || die "usage: client.sh <slice> type [--raw] [--no-verify] <text...>"
    text="$*"
    if [ "$raw" = 1 ]; then
        # --raw: into the control that already has focus (an edit box the caller clicked), no Return
        # around it - the chat wrapper below sends its first Return to that box instead
        keyinject_do type "$text"
        echo typed raw
        exit 0
    fi
    # The check reads the chat box over .wth, which answers only from an in-world client with the harness
    # loaded; at the glue screens `type` is the Return that enters the world, so it goes unchecked there.
    if [ "$verify" = 1 ] && ! grep -qx 'harness=on' "$SDIR/launch-mode" 2>/dev/null; then
        verify=0; info "type: unchecked (the client was launched without the harness, so .wth cannot read the chat box)"
    elif [ "$verify" = 1 ] && ! in_world; then
        verify=0; info "type: unchecked (no character in world, so .wth cannot read the chat box)"
    fi
    if [ "$verify" = 0 ]; then
        # the settle before the text is deliberate - an unpaced command loses its command word
        keyinject_do key k:28 sleep 600 type "$text" sleep 250 key k:28
        echo "typed (unchecked)"
        exit 0
    fi
    read -r pdb pacct <<<"$(world_probe)"
    cons="${pdb#wow-}"; cons="${cons%-db}"
    tchar="$(online_names "$pdb" "$pacct" 2>/dev/null | tr -d '\r' | cut -d, -f1)"
    [ -n "$tchar" ] || die "type: no online character on game account $pacct in $pdb - nothing typed"
    # one JSON object: t = the active chat box's text, hf = it holds keyboard focus, kf = the focused frame
    type_state() {
        local out
        out="$("$ROOT/tools/observe/observe" "$cons" wth --timeout 10 eval "$tchar" \
            'local e=ChatEdit_GetActiveWindow() local f=GetCurrentKeyBoardFocus() return {t=e and e:GetText(),hf=e and e:HasFocus() or false,kf=f and f:GetName()}')" || return 1
        printf '%s\n' "$out" | tail -1
    }
    jget() { # jget <json> <key> - results[0][key]; booleans as true/false, absent as empty
        python3 -Ic 'import json,sys
r=json.loads(sys.argv[1])["results"][0]
v=r.get(sys.argv[2]) if isinstance(r,dict) else None
print("" if v is None else (str(v).lower() if isinstance(v,bool) else v))' "$1" "$2"
    }
    st="$(type_state)" || die "type: no .wth answer from $tchar on $cons - nothing typed"
    # A chat box left open turns the opening Return into a send or close, and the text then reaches the
    # world as key bindings; Escape closes it (the focused box takes the key, so no Game Menu opens).
    if [ "$(jget "$st" hf)" = true ]; then
        keyinject_do key k:1 >/dev/null
        st="$(type_state)" || die "type: no .wth answer from $tchar after closing the open chat box - nothing typed"
    fi
    kf="$(jget "$st" kf)"
    [ -z "$kf" ] || die "type: keyboard focus is held by '$kf', not the world - nothing typed"
    keyinject_do key k:28 sleep 600 type "$text" >/dev/null
    # the next `type` closes a box this leaves open, so the box is left as it is
    st="$(type_state)" || die "type: no .wth answer from $tchar after typing - Return withheld"
    got="$(jget "$st" t)"
    if [ "$(jget "$st" hf)" != true ]; then
        die "type: the chat box did not take focus (focus '$(jget "$st" kf)'), so the text went elsewhere - Return withheld"
    fi
    if [ "$got" != "$text" ]; then
        keyinject_do key k:1 >/dev/null
        die "type: the chat box holds '$got', not '$text' - Escape sent, Return withheld"
    fi
    keyinject_do key k:28 >/dev/null
    echo typed
    ;;

ui-seed)
    shift || true
    seed_view=()
    if [ "${1:-}" = --view ]; then seed_view=(--view "${2:?--view needs a view name (tools/client-ui/recording/views.txt)}"); shift 2; fi
    [ $# -eq 1 ] || die "ui-seed takes one character name"
    # The seed is written under the game account the client logs in with (world_probe's), not the account
    # the character is on right now: the client reads that account's WTF tree and its account data rows.
    read -r sdb sacct <<<"$(world_probe)"
    [ "${sacct:-0}" != "0" ] || sacct=""
    "$ROOT/tools/client-ui/seed" ${seed_view[@]+"${seed_view[@]}"} "$FILES/WTF" "${sdb:-wow-$slice-db}" "$1" ${sacct:+"$sacct"}
    mkdir -p "$SDIR"
    printf '%s%s\n' "$1" "${sacct:+ $sacct}" > "$SDIR/ui-seed"      # record start and enter-world check the camera against it
    ;;

enter-world)
    shift || true
    wait_s=90; while [ $# -gt 0 ]; do case "$1" in --wait) wait_s="${2:?}"; shift ;; *) die "unknown option for enter-world: $1" ;; esac; shift; done
    log "Enter World"
    # No synthetic input reaches the host's compositor, so there the human presses Enter World.
    [ "$MODE" != wayland ] || info "wayland mode: press Enter World in the client window - waiting for the client to be in the world"
    if enter_wait "$wait_s"; then rc=0; else rc=$?; fi
    enter_report "$rc" "$wait_s" || exit 1
    ;;

logs)
    shift || true
    which=general; re=''; n=25
    while [ $# -gt 0 ]; do
        case "$1" in
            --which) which="${2:?}"; shift ;;
            --grep)  re="${2:?}"; shift ;;
            --lines) n="${2:?}"; shift ;;
            *) die "unknown option for logs: $1" ;;
        esac; shift
    done
    case "$which" in
        launcher) f="$SDIR/launcher.log" ;;
        all)     f="" ;;
        *)       f="$LOGS/$which.log" ;;
    esac
    if [ "$which" = all ] || [ -z "$f" ]; then
        [ -n "$re" ] || re='.'
        for x in "$LOGS"/*.log; do
            [ -f "$x" ] || continue
            c=$(grep -cE "$re" "$x" 2>/dev/null || true)
            [ "${c:-0}" -gt 0 ] && printf '%s: %s match(es)\n' "$(basename "$x")" "$c"
        done
        printf -- '--- last %s matching line(s) across the client logs ---\n' "$n"
        grep -hE "$re" "$LOGS"/*.log 2>/dev/null | tail -"$n" || true
    else
        [ -f "$f" ] || die "no log at $f (has the client logged in yet?)"
        if [ -n "$re" ]; then
            printf '%s: %s match(es) of %s\n' "$(basename "$f")" "$(grep -cE "$re" "$f" || true)" "$re"
            grep -E "$re" "$f" | tail -"$n"
        else
            tail -"$n" "$f"
        fi
    fi
    ;;

addon)
    shift || true
    case "${1:-}" in
        install)
            # --from DIR (item 560): a slice cannot write root tools/**, so it iterates on a working
            # copy in its own stack dir; the orchestrator copies the reviewed copy back into tools/.
            src="$ROOT/tools/client-testing/addons"; secure=0; block=""
            shift
            while [ $# -gt 0 ]; do
                case "$1" in
                    --from)   src="${2:?addon install --from DIR}"; src="${src%/}"; shift ;;
                    # --secure (item 560): the Blizzard carrier file at this client's build + the
                    # secure block, loaded untainted only by `launch --mods Interface`.
                    --secure) secure=1 ;;
                    --block)  block="${2:?addon install --block FILE}"; secure=1; shift ;;
                    *) die "unknown option for addon install: $1" ;;
                esac; shift
            done
            [ -d "$src/WowTestHarness" ] || die "no WowTestHarness/ under $src"
            cp -a "$src/." "$FILES/Interface/AddOns/" || die "could not copy $src into the client AddOns"
            log "AddOns installed into $FILES/Interface/AddOns (from $src)"
            if [ "$secure" = 1 ]; then
                "$ROOT/tools/client-testing/secure/wth-carrier" build "$FILES" ${block:+--block "$block"} \
                    || die "could not build the secure carrier"
                log "secure carrier installed: launch with --mods Interface to load it"
            fi
            find "$FILES/Interface/AddOns" -mindepth 1 -maxdepth 1 -printf '%f\n' | grep -iE 'WowTestHarness|test' | /usr/bin/sed 's/^/  /' || true
            ;;
        dump)
            # SavedVariables are only written on logout/reload, and the addon can only *populate*
            # them - so: ask the addon for a dump, then reload the UI to flush it to disk.
            #
            # The file's *own path* is a trap this carried until 2026-09-30: the client names its
            # account directory `<game account id>#<sub>`, not the bnet email, so deriving it from
            # CLIENT_ACCOUNT_NAME ("test@test" -> "test#1") pointed at a directory that does not
            # exist - `before` became 0 and the oldest-stale-file fallback below then reported
            # success on a dump nobody had refreshed (measured in slice `keyinj`: 4 of 4 such runs
            # "succeeded" while the game had in fact received only part of the typed command).
            # So: resolve the candidate, record its mtime, and require the file to be written
            # *after* we asked (mtime >= asked_at) - a file that merely exists proves nothing.
            svdir="$FILES/WTF/Account"
            sv=""
            [ "${CLIENT_ACCOUNT_ID:-0}" != "0" ] && sv="$svdir/${CLIENT_ACCOUNT_ID}#1/SavedVariables/WowTestHarness.lua"
            if [ ! -f "$sv" ]; then
                # shellcheck disable=SC2012  # ls -t: newest by mtime; the glob is a fixed, space-free path pattern
                sv="$(ls -t "$svdir"/*/SavedVariables/WowTestHarness.lua 2>/dev/null | head -1 || true)"
            fi
            if [ "$MODE" = sway ]; then
                log "Asking the addon for a dump (/wth dump) and reloading the UI (through keyinject)"
                # the settles are longer than the once-used 300/200 ms: the chat box has to be up
                # before the text arrives, or the game loses the command word (same measurement)
                keyinject_do key k:28 sleep 600 type "/wth dump" sleep 250 key k:28 >/dev/null 2>&1 || true
                sleep 0.5
                keyinject_do key k:28 sleep 600 type "/reload" sleep 250 key k:28 >/dev/null 2>&1 || true
                asked_at="$(date +%s)"
            else
                # wayland: no synthetic input on the host's compositor, so the human drives the UI -
                # ask them and wait for the SavedVariables file ("you observe while I drive",
                # docs/dev-stacks.md -> Client slice).
                asked_at="$(date +%s)"
                log "wayland mode: ask the human to type '/wth dump' then '/reload' in the client window"
                info "waiting up to 120s for the SavedVariables file to be refreshed"
            fi
            for i in $(seq 1 120); do
                if [ -f "$sv" ] && [ "$(stat -c %Y "$sv")" -ge "$asked_at" ]; then break; fi
                # shellcheck disable=SC2012  # ls -t: newest by mtime; the glob is a fixed, space-free path pattern
                cand="$(ls -t "$svdir"/*/SavedVariables/WowTestHarness.lua 2>/dev/null | head -1 || true)"
                if [ -n "$cand" ] && [ "$(stat -c %Y "$cand")" -ge "$asked_at" ]; then sv="$cand"; break; fi
                sleep 1
            done
            if [ ! -f "$sv" ] || [ "$(stat -c %Y "$sv")" -lt "$asked_at" ]; then
                if [ "$MODE" = sway ]; then
                    die "the dump was not refreshed (newest WowTestHarness.lua under $svdir is $( [ -f "$sv" ] && stat -c %Y "$sv" || echo 'absent' ), asked at $asked_at) - the typed command did not reach the game, or /reload did not fire; check './client.sh $slice type ...' by hand and the chat box contents in a shot"
                else
                    die "the dump was not refreshed (newest WowTestHarness.lua under $svdir is $( [ -f "$sv" ] && stat -c %Y "$sv" || echo 'absent' ), asked at $asked_at) - in 'wayland' mode the human has to type '/wth dump' then '/reload' in the client window; confirm they did"
                fi
            fi
            mkdir -p "$EDIR"
            out="$EDIR/$(date +%Y%m%d-%H%M%S)-addon-dump.json"
            # Prefer a real Lua interpreter over regex surgery: SavedVariables tables are written
            # with a trailing comma before the closing brace (`["json"] = "…",`), which naive
            # patterns miss (found by the addon's author against the 657 .lua files this client
            # already ships).
            if command -v lua5.1 >/dev/null 2>&1 || command -v lua >/dev/null 2>&1; then
                LUA="$(command -v lua5.1 || command -v lua)"
                "$LUA" -e 'local f=assert(loadfile(arg[1])); local ok,t=pcall(f); if not ok then io.stderr:write(tostring(t).."\n"); os.exit(2) end; io.write(tostring(WowTestHarnessDB and WowTestHarnessDB.json or ""))' "$sv" \
                    > "$out.raw" 2>/dev/null || true
                if [ -s "$out.raw" ]; then
                    if jperr="$(python3 "$ROOT/tools/client/json_pretty.py" "$out.raw" "$out" 2>&1)"; then
                        rm -f "$out.raw"
                        printf '%s\n' "$jperr"
                        info "full dump: $out"
                        exit 0
                    fi
                    info "lua produced a dump but it did not parse as JSON ($(printf '%s' "$jperr" | tail -1)); falling back to extraction"
                fi
                rm -f "$out.raw"
            fi
            python3 "$ROOT/tools/client/savedvars_extract.py" "$sv" "$out"
            info "full dump: $out"
            ;;
        *) die "usage: client.sh <slice> addon install [--from DIR] [--secure] [--block FILE]|dump" ;;
    esac
    ;;

read)
    # The pixel bridge's reader (roadmap item 243): capture ONLY the addon's state bar - one row of
    # one-pixel cells at the client window's top-left - and decode it into JSON, through the shared
    # `bar_capture` above.  The same geometry gate `shot` uses applies, because a decorated window
    # shifts the bar down by the caption's height.  A pointer parked over the bar (0,0 after `launch`)
    # covers its magic cells; `read` then moves the pointer to the client-area centre once and re-captures.
    #
    # `--wait-for NAME=VALUE` re-captures until that field decodes to the value (numeric compare, so
    # the JSON's own number type is fine) and prints the final decode - the driver's replacement for a
    # hard-coded `/reload` + sleep - exiting 1 with the last decode after `--timeout SECS` (default
    # 20).  `--raw` prints the capture's path for the single-shot form only.
    shift || true
    force=0; raw=0; want=''; timeout=20
    while [ $# -gt 0 ]; do
        case "$1" in
            --force)    force=1 ;;
            --raw)      raw=1 ;;
            --wait-for) want="${2:?}"; shift ;;
            --timeout)  timeout="${2:?}"; shift ;;
            *) die "unknown option for read: $1" ;;
        esac; shift
    done
    case "$timeout" in ''|*[!0-9]*) die "--timeout must be a non-negative integer (got '$timeout')" ;; esac
    geometry_gate read "$force"
    decoder="$ROOT/tools/client-testing/read-state.py"
    [ -f "$decoder" ] || die "no decoder at $decoder"
    out="${TMPDIR:-/tmp}/wth-bar-$$.ppm"
    if [ -z "$want" ]; then
        bar_capture "$decoder" "$out" \
            || die "no /tmp/bar.ppm in the container - the capture failed (is the client in world?)"
        bar_clear_pointer "$decoder" "$out" || true
        if [ "$raw" = 1 ]; then
            printf '%s\n' "$out"
        else
            python3 "$decoder" --from "$out" || true
        fi
    else
        name="${want%%=*}"; val="${want#*=}"
        [ "$name" != "$want" ] || die "--wait-for needs NAME=VALUE (got '$want')"
        i=0; last=''
        while :; do
            # a failed capture is a decode-less tick, not an error: the client may be mid-`/reload`
            bar_capture "$decoder" "$out" && { bar_clear_pointer "$decoder" "$out" || true; }
            last="$(python3 "$decoder" --from "$out" 2>/dev/null || true)"
            if printf '%s' "$last" | bar_json_matches "$name" "$val"; then
                printf '%s\n' "$last"
                break
            fi
            if [ "$i" -ge "$timeout" ]; then
                [ -n "$last" ] && printf '%s\n' "$last"
                printf 'read --wait-for %s=%s timed out after %ss\n' "$name" "$val" "$timeout" >&2
                exit 1
            fi
            i=$((i + 1))
            sleep 1
        done
    fi
    ;;

screen)
    # The screen-state classifier (tools/client-testing/screen-state.py): the client-side readiness
    # signal `read` cannot give - the addon's bar exists only in world, and the login screens have no
    # bar at all, which is why the recorded flows waited on sleeps.  One frame in, one state name out,
    # taken by this op's own `shot` (or the newest frame with --no-shot).  `--wait-for STATE`
    # re-shoots until the classifier names that state - the same polling shape `read --wait-for` has,
    # so a DSL verb is a composition and never a second implementation (see `wait-screen`).
    shift || true
    force=0; take=1; json=0; want=''; timeout=20
    while [ $# -gt 0 ]; do
        case "$1" in
            --force)    force=1 ;;
            --no-shot)  take=0 ;;
            --json)     json=1 ;;
            --wait-for) want="${2:?}"; shift ;;
            --timeout)  timeout="${2:?}"; shift ;;
            *) die "unknown option for screen: $1" ;;
        esac; shift
    done
    case "$timeout" in ''|*[!0-9]*) die "--timeout must be a non-negative integer (got '$timeout')" ;; esac
    [ -z "$want" ] || [ "$take" = 1 ] || die "--no-shot cannot be combined with --wait-for (it would re-read one still frame)"
    classifier="$ROOT/tools/client-testing/screen-state.py"
    [ -f "$classifier" ] || die "no screen classifier at $classifier"
    # One frame: a fresh shot, or the newest PNG already in EDIR.
    #
    # `shot` prints the geometry gate's `info` line BEFORE the path, so the path is the LAST line -
    # cutting `${line%% *}` into the whole multi-line output found that info line's first space and
    # returned nothing (slice-screencap, 2026-10-06).  A polled frame goes to ${TMPDIR} (`shot --tmp`):
    # a 60-second wait is otherwise 60 x ~1.2 MB of the same screen in the evidence dir.
    #
    # Both branches are pure bash on purpose.  This script sets `pipefail`, and the obvious
    # `ls -t ... | head -1` dies with SIGPIPE (141) the moment `head` closes the pipe: the assignment
    # reads as a failure, so the caller exits 1 with no message at all (measured 9 of 10 iterations).
    screen_frame() {
        local line f newest=''
        if [ "$take" = 1 ]; then
            shot_args=(--tmp --name screen)
            if [ "$force" = 1 ]; then shot_args+=(--force); fi
            line="$("$0" "$slice" shot "${shot_args[@]}")" || return 1
            line="${line##*$'\n'}"                 # the path line is the LAST line `shot` prints ...
            line="${line%% *}"                     # ... and the path is its first field
            case "$line" in *.png) printf '%s\n' "$line" ;; *) return 1 ;; esac
        else
            for f in "$EDIR"/*.png; do
                [ -e "$f" ] || return 1            # no match: the glob stayed literal
                if [ -z "$newest" ] || [ "$f" -nt "$newest" ]; then newest="$f"; fi
            done
            printf '%s\n' "$newest"
        fi
    }
    if [ -z "$want" ]; then
        frame="$(screen_frame)" || die "screen: no frame (the shot's own error is above)"
        [ -n "$frame" ] || die "screen --no-shot: no frame in $EDIR yet"
        if [ "$json" = 1 ]; then python3 "$classifier" --json "$frame"; else python3 "$classifier" "$frame"; fi
        rc=$?
        # This op answers a question; `shot` is the evidence producer.  Drop the frame it took, so a
        # session of `screen` calls leaves TMPDIR no fuller than it leaves the evidence dir.  An
        # existing frame (`--no-shot`) is the caller's and is never removed.
        [ "$take" = 0 ] || rm -f "$frame"
        exit "$rc"
    elif [ "$want" = character-list ] || [ "$want" = in-world ]; then
        # These two states are read from the client's connection, not its pixels: the character list is
        # the world socket (8185) held with none of the account's characters online, in-world is one of
        # them online (characters.online). Neither depends on the resolution, the UI scale or what is
        # drawn over the screen.
        i=0
        while :; do
            if logged_in; then
                if in_world; then now=in-world; else now=character-list; fi
            else
                now=not-logged-in
            fi
            if [ "$now" = "$want" ]; then
                # The list fades in a moment after the server lets the character go: give the frame up to
                # 10 s to show it, so the next click lands on a drawn list. The connection stays the answer.
                if [ "$want" = character-list ]; then
                    for _ in 1 2 3 4 5 6 7 8 9 10; do
                        frame="$(screen_frame 2>/dev/null || true)"
                        drawn="$([ -n "$frame" ] && python3 "$classifier" "$frame" 2>/dev/null || true)"
                        [ -z "$frame" ] || rm -f "$frame"
                        [ "$drawn" = character-list ] && break
                        sleep 1
                    done
                fi
                printf '%s\n' "$now"; break
            fi
            if [ "$i" -ge "$timeout" ]; then
                printf '%s\n' "$now"
                printf 'screen --wait-for %s timed out after %ss\n' "$want" "$timeout" >&2
                exit 1
            fi
            i=$((i + 1))
            sleep 1
        done
    else
        i=0; last=''; prev=''
        while :; do
            # a failed capture is a tick, not an error: the client may be mid-transition
            frame="$(screen_frame 2>/dev/null || true)"
            if [ -n "$frame" ] && [ "$frame" != "$prev" ]; then
                [ -z "$prev" ] || rm -f "$prev"     # keep this tick's frame, never the trail
                prev="$frame"
                last="$(python3 "$classifier" "$frame" 2>/dev/null || true)"
            fi
            if [ "$last" = "$want" ]; then
                printf '%s\n' "$last"
                [ -z "$prev" ] || rm -f "$prev"
                break
            fi
            if [ "$i" -ge "$timeout" ]; then
                [ -n "$last" ] && printf '%s\n' "$last"
                [ -z "$prev" ] || rm -f "$prev"
                printf 'screen --wait-for %s timed out after %ss\n' "$want" "$timeout" >&2
                exit 1
            fi
            i=$((i + 1))
            sleep 1
        done
    fi
    ;;

evidence)
    shift || true
    label="${1:-evidence}"; shift || true
    re='LFG|role|Role|proposal|Proposal|Dungeon'
    while [ $# -gt 0 ]; do case "$1" in --grep) re="${2:?}"; shift ;; *) die "unknown option for evidence: $1" ;; esac; shift; done
    mkdir -p "$EDIR"
    out="$EDIR/$(date +%Y%m%d-%H%M%S)-$label.md"
    {
        printf '# client evidence: %s (%s)\n\n' "$label" "$(date -Iseconds)"
        printf 'slice: %s   portal: %s   resolution: %s\n\n' "$slice" "$PORTAL" "$RES"
        printf '## screenshot\n\n'
    } > "$out"
    "$0" "$slice" shot --name "$label" >> "$out"
    {
        printf '\n## client logs (grep %s)\n\n' "$re"
        for x in "$LOGS"/*.log; do
            [ -f "$x" ] || continue
            c=$(grep -cE "$re" "$x" 2>/dev/null || true)
            printf -- '### %s: %s match(es)\n\n```\n' "$(basename "$x")" "${c:-0}"
            grep -E "$re" "$x" 2>/dev/null | tail -20 || true
            printf '\n```\n\n'
        done
        printf '## server side\n\n- server log:   ./stack.sh logs %s  (or stacks/active/%s/logs/worldserver/Server.log)\n' "$slice" "$slice"
        printf -- '- bot/finder state: ./stack.sh db %s "SELECT * FROM lfg_data"\n' "$slice"
        printf -- '- the byte the server sent: grep "SMSG_LFG_PROPOSAL_UPDATE" stacks/active/%s/logs/worldserver/Server.log\n' "$slice"
    } >> "$out"
    printf '%s\n' "$out"
    ;;

click)
    shift || true
    [ $# -ge 2 ] || die "usage: client.sh <slice> click <x> <y> [left|middle|right]"
    geometry_gate click 0
    input_click "$1" "$2" "${3:-left}"
    ;;

move)
    shift || true
    [ $# -ge 2 ] || die "usage: client.sh <slice> move <x> <y>"
    geometry_gate move 0
    pointer_warp "$1" "$2"
    printf 'moved to %s,%s\n' "$1" "$2"
    ;;

button)
    shift || true
    [ $# -ge 2 ] || die "usage: client.sh <slice> button <left|middle|right> <press|release>"
    pname="$1"; paction="$2"
    pbtn="$(pointer_button_code "$pname")"
    case "$paction" in
        press|down|1) pstate=1 ;;
        release|up|0) pstate=0 ;;
        *) die "button state must be press|release (got '$paction')" ;;
    esac
    pointer_seq "frame" "button $pbtn $pstate" "frame"
    printf 'button %s %s\n' "$pname" "$paction"
    ;;

client-actions)
    # One recorded action (tools/client-testing/actions/<name>.txt).  The DSL's own runner does the
    # arithmetic a recording should not: `--list` shows the actions, the verbs and the recorded spots,
    # and `--dry-run` prints the client.sh commands a file would issue without touching the stack.
    shift || true
    [ $# -gt 0 ] || die "usage: client.sh <slice> client-actions <name> [args...]   (--list shows them)"
    exec python3 "$ROOT/tools/client-testing/client-actions.py" --slice "$slice" action "$@"
    ;;

run-test)
    # One .test file (tools/client-testing/tests/<name>.test), line by line: each line is a client
    # action or an assertion, and the first failure stops it with a non-zero exit.
    # <name> may be a path (cwd-relative or absolute): a slice keeps its scenario in its own tree, e.g.
    # stacks/active/<slice>/tree/docs/evidence/<set>/<name>.test, and runs
    # `./client.sh <slice> run-test <path>`.  The verbs (wait-log, console, assert-log, ...) are listed
    # by `python3 tools/client-testing/client-actions.py --list` / `./client.sh --ops`.
    shift || true
    [ $# -gt 0 ] || die "usage: client.sh <slice> run-test <name-or-path> [args...] [--dry-run]"
    exec python3 "$ROOT/tools/client-testing/client-actions.py" --slice "$slice" test "$@"
    ;;

attach)
    shift || true
    attach_op "$@"
    ;;

detach)
    shift || true
    detach_op "$@"
    ;;

exec)
    shift || true
    [ $# -gt 0 ] || die "usage: client.sh <slice> exec <command...>"
    cx "$*"
    ;;

*) die "unknown op '$1' (./client.sh --help)" ;;
esac
