#!/usr/bin/env bash
#
# client.sh - drive the headless game client of a slice stack (roadmap item 58, the "client slice").
# See docs/dev-stacks.md -> "Client slice" for the whole picture, and `./stack.sh new <name>
# --with-client` to create a stack that has one.
#
#   ./client.sh <slice> status
#   ./client.sh <slice> up | down | restart
#   ./client.sh <slice> launch [--portal HOST] [--account EMAIL:PASS] [--wait SECS] [--no-wait] [--no-harness]
#   ./client.sh <slice> shot  [--name LABEL] [--force]
#   ./client.sh <slice> geometry            # is the game window undecorated and exactly $CLIENT_RESOLUTION at 0,0?
#   ./client.sh <slice> record [--seconds N] [--fps N]
#   ./client.sh <slice> key <chord...>
#   ./client.sh <slice> type <text...>
#   ./client.sh <slice> click <x> <y> [left|middle|right]
#   ./client.sh <slice> enter-world [--wait SECS]
#   ./client.sh <slice> read [--raw] [--force] [--wait-for NAME=VALUE] [--timeout SECS]   # decode the addon's encoded state bar (item 243)
#   ./client.sh <slice> queue-shot --role tank|healer|dps [--out PATH] [--timeout S] [--leave expire|click] [--dry-run] [--type-xy X,Y] [--dungeon-xy X,Y] [--find-xy X,Y] [--leave-xy X,Y]
#   ./client.sh <slice> logs [--which aurora|connection|general|client|launcher|all] [--grep RE] [--lines N]
#   ./client.sh <slice> addon install | dump
#   ./client.sh <slice> display sway|wayland
#   ./client.sh <slice> watch [--stop]      # inert live view: the container's wf-recorder -> host mpv
#   ./client.sh <slice> evidence <label> [--grep RE]
#   ./client.sh <slice> exec <command...>
#
# The client is a container (wow-<slice>-client) that renders either into a *container-local, X-free*
# Wayland compositor (the `sway` mode - the agent's) or into the host's own compositor (the `wayland`
# mode - the human's), on the slice's own docker network.  There is no X server anywhere.  It never
# touches the live stack: its game tree and its Wine prefix are btrfs reflink copies (0 new bytes)
# and it publishes no port.
#
# Two hard rules this script encodes, both measured the hard way:
#   * every docker exec uses -i. Without it stdin is /dev/null and wine's spawned helpers segfault
#     in libc (exit 139, "could not load kernel32.dll" class of failure);
#   * the launcher needs the three Burralis consent values in the prefix's registry, which the
#     reflinked prefix already carries - do NOT point this at a fresh prefix, the launcher then
#     blocks on "Do you accept these license agreement?" and exits on a closed stdin.
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STACKS="$ROOT/stacks"
# Live slice stacks live under stacks/active/ (stack.sh's ACTIVE): every slice this script addresses is
# found through $ACTIVE, while the archives, the templates and the tracked compose files stay in $STACKS.
ACTIVE="$STACKS/active"
# The bnet client always talks to BattlenetPort 1119; the world port and the LoginREST URL come from
# the server's own answers (auth.realmlist / LoginREST.*), which stack.sh points at the same stack.

log()  { printf '\n=== %s ===\n' "$*"; }
info() { printf '  %s\n' "$*"; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() { /usr/bin/sed -n '3,/^set -euo/p' "${BASH_SOURCE[0]}" | /usr/bin/sed 's/^# \{0,1\}//' | /usr/bin/sed '$d'; }

slice="${1:-}"; shift || true
case "$slice" in ""|-h|--help|help) usage; exit 0;; esac
ENVF="$(printf '%s/%s/.env' "$ACTIVE" "$slice")"
[ -f "$ENVF" ] || die "no slice '$slice' (./stack.sh list)"
CONTAINER="wow-$slice-client"
docker inspect "$CONTAINER" >/dev/null 2>&1 || die "slice '$slice' has no client container (create it with ./stack.sh new $slice --with-client)"

# shellcheck disable=SC1090
set -a; . "$ENVF"; set +a
CDIR="$ROOT/${CLIENT_DIR#./}"                 # the slice's game tree, as the host sees it
SDIR="$ROOT/${CLIENT_STATE_DIR#./}"           # launcher log + wine state
EDIR="$ACTIVE/$slice/client-evidence"         # screenshots, clips, dumps
LOGS="$CDIR/_retail_/Logs"
RES="${CLIENT_RESOLUTION:-1280x720}"
PORTAL="${CLIENT_PORTAL:-127.0.0.1}"
MODE="${CLIENT_DISPLAY_MODE:-sway}"              # sway | wayland (stack.sh --client-display)
FILES="$CDIR/_retail_"

# Which override files compose needs: the base slice file always, plus the display mode's file.
compose_files() {
    printf '%s\n' -f "$ROOT/docker-compose.yml" -f "$STACKS/compose.slice.yml"
    case "$MODE" in
        wayland) printf '%s\n' -f "$STACKS/compose.client-wayland.yml" ;;
        sway)    printf '%s\n' -f "$STACKS/compose.client-sway.yml" ;;
        # Only printed for a slice whose .env survives from the X11 era ('headless'/'visible'/'host');
        # name the replacement, do not just refuse.
        *)       die "unknown display mode '$MODE' in $ENVF - the X11 display modes are gone:
  ./client.sh $slice display sway       container-local and X-free (the agent's mode: pixels + input)
  ./client.sh $slice display wayland    the host's compositor (for you; the agent gets nothing)
  ./client.sh $slice watch              the inert live view of a sway client" ;;
    esac
}

# Wayland's security model: a client on the *host's* compositor cannot read another surface (no
# screenshot) and cannot inject input.  The agent's pixels/input therefore only exist in the `sway`
# mode; say so instead of failing obscurely.
require_observable_mode() {
    [ "$MODE" = wayland ] || return 0
    die "'$1' is not available in the '$MODE' display mode: the client is on the host's compositor for
  the *human*, and a Wayland client can neither capture another surface nor inject input.  Read state
  instead (./client.sh <slice> status|logs|addon dump, ./stack.sh db|logs).
  For pixels use: ./client.sh <slice> display sway   (agent: screenshots + input, X-free)
                  ./client.sh <slice> watch          (the same, and a human can watch it live)"
}

compose() {
    local files=()
    while IFS= read -r x; do files+=("$x"); done < <(compose_files)
    docker compose -p "wow-$slice" --env-file "$ENVF" "${files[@]}" "$@"
}

# Everything inside the container runs as this host user (or as root in "sway" mode, where the
# compositor's runtime dir and the prefix/state are root-owned), and `docker exec` does not inherit
# the service's run-time environment - so HOME/XDG_RUNTIME_DIR/WINEPREFIX and the mode's own display
# variables have to be passed every time.  DISPLAY is set *empty*: there is no X server in either
# mode and wine must not go looking for one (winewayland.drv is pinned by WINEDLLOVERRIDES).
cx() {
    local envs=(-e HOME=/state/home -e XDG_RUNTIME_DIR=/state/xdg \
                -e WINEPREFIX=/prefix/pfx -e WINEDEBUG=-all -e DISPLAY=)
    if [ "$MODE" = sway ]; then
        # the container-local compositor's socket; every exec needs it (grim, wf-recorder, keyinject,
        # swaymsg, wayland-info)
        envs+=(-e WAYLAND_DISPLAY=wayland-1)
    else
        # the host compositor's socket, bound in as /state/xdg/<WAYLAND_DISPLAY_NAME>
        envs+=(-e WAYLAND_DISPLAY="${WAYLAND_DISPLAY_NAME:-wayland-0}")
    fi
    docker exec -i "${envs[@]}" "$CONTAINER" bash -lc "$*"
}

# sway's IPC socket is per-process (sway-ipc.<uid>.<pid>), so it is discovered inside the container.
sway_cx() { cx "export SWAYSOCK=\$(ls -t /state/xdg/sway-ipc.* 2>/dev/null | head -1); $*"; }

wtf_set() { # wtf_set <KEY> <VALUE> - exactly one line per key
    local f="$FILES/WTF/Config.wtf" k="$1" v="$2"
    /usr/bin/sed -i -E "/^SET ${k} /d" "$f"
    printf 'SET %s "%s"\n' "$k" "$v" >> "$f"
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
harness_warning() { # harness_warning <verb>
    local f="$SDIR/launch-mode"
    [ -f "$f" ] || return 0
    grep -q '^harness=on$' "$f" 2>/dev/null || return 0
    printf 'warning: this client was launched WITH the harness (launch-mode says harness=on): its overlay is a 1180x300 box anchored TOPLEFT at the TOOLTIP strata, over the LFG ready dialog - this %s may not be usable as evidence; relaunch with: ./client.sh %s launch --no-harness\n' "$1" "$slice" >&2 || true
}

# The state bar's capture half, shared by `read` and its `--wait-for` poll: the box comes from the
# decoder's own geometry (`read-state.py --box`), so the Lua encoder, the crop and the Python decoder
# share one definition instead of three.  `-o` and `-g` do NOT combine in grim 1.10.1 - with `-o`
# given, `-g` is ignored (measured 2026-09-30, slice bar243: `-o HEADLESS-1 -g '0,0 26x1'` captured
# the whole 1280x720 screen), so the box alone selects the region and the output follows it.  Returns
# 0 only when the capture reached <out.ppm>; the caller decides what a failure means (`read` dies, the
# poll below keeps trying).
bar_capture() { # bar_capture <decoder> <out.ppm>
    local decoder="$1" out="$2" box
    box="$(python3 "$decoder" --box)"
    cx "rm -f /tmp/bar.ppm && grim -g '$box' -t ppm /tmp/bar.ppm && echo captured" >/dev/null 2>&1 || return 1
    rm -f "$out"
    docker cp "$CONTAINER:/tmp/bar.ppm" "$out" >/dev/null 2>&1
}

# Numeric compare of one decoded field against the value `--wait-for NAME=VALUE` asked for: the
# decoder writes the JSON's own number type (4321, 37.0), the argument is always a string.  Exit 0 on
# a match, 1 when the field is absent or different, 2 when the input was not a decode at all (an
# empty or partial bar must leave the poll running rather than satisfy it).
bar_json_matches() { # bar_json_matches <name> <value> < <json>
    python3 -c '
import json, sys
try:
    fields = json.load(sys.stdin).get("fields", {})
except Exception:
    sys.exit(2)
v = fields.get(sys.argv[1])
if v is None:
    sys.exit(1)
try:
    sys.exit(0 if float(v) == float(sys.argv[2]) else 1)
except (TypeError, ValueError):
    sys.exit(0 if str(v) == sys.argv[2] else 1)
' "$1" "$2"
}

state() { docker inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null || echo missing; }

# Geometry gate (roadmap item 244).  Every capture and every click this script issues is expressed in
# *client-area* coordinates, so both are only trustworthy while the game window is undecorated and
# exactly $RES at 0,0.  The `sway` compositor can decorate a floating view, and did: winewayland asks
# for decorations and sway draws them according to `default_floating_border`, while the rule meant to
# suppress them matched the X11 `class` that a Wayland toplevel does not carry.  This probes the live
# window and is a gate, not a policy: a decorated window is still evidence, so --force proceeds and
# prints the skew.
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
    die "$verb refused: the client area is not $RES at 0,0 undecorated, so every coordinate would be off (see ./client.sh $slice geometry).  Fix the window, or pass --force to keep skewed evidence."
}

processes() { cx 'ps -e -o comm= | grep -iE "^(Wow|Burralis|wineserver|sway|client-inputd)" | sort -u | tr "\n" " "'; }

# The seat's capabilities are held by the resident client-inputd, not by a per-invocation injector:
# winewayland binds wl_keyboard/wl_pointer from the capability bit and never re-binds once it clears
# (dlls/winewayland.drv/wayland.c), so an injection issued while the daemon is down silently vanishes.
# The daemon prints one `ready` line and then serves /state/input.fifo; both the log and the fifo sit
# in the slice's client-state dir, which compose binds at /state, so the host reads and writes them
# directly.
# The log's `ready` line is a *fact about the start*, not about now: /state is a persistent bind mount,
# so a fifo (and that log) outlives the container it came from and a daemon that died leaves both
# looking healthy.  Confirm the process too - a write nobody reads is not just lost, it blocks.
inputd_ready() { grep -q '^ready' "$SDIR/inputd.log" 2>/dev/null && cx 'pgrep -x client-inputd' >/dev/null 2>&1; }
inputd_state() { tail -1 "$SDIR/inputd.log" 2>/dev/null || printf 'no inputd log'; }

# The pointer sequence goes straight into that fifo, from the host - no `docker exec` needed, because
# /state is the slice's bind-mounted client-state dir.  client-inputd holds the seat's pointer
# capability, so the button press actually reaches wine; the old wlrctl path created and destroyed a
# device per click, which is exactly the capability churn wine does not survive.  Button codes are
# evdev's (272 left, 273 right, 274 middle).
input_click() { # input_click <x> <y> <left|middle|right>
    local x="$1" y="$2" name="$3" btn
    case "$name" in
        left)   btn=272 ;;
        middle) btn=274 ;;
        right)  btn=273 ;;
        *) die "click button must be left|middle|right (got '$name')" ;;
    esac
    inputd_ready || die "client-inputd is not up ($(inputd_state)) - in the 'sway' mode it holds the
  seat's pointer capability, so a click cannot reach the game without it.  Recreate the client
  container: ./client.sh $slice restart"
    # O_RDWR (`<>`), not `>`: opening a fifo for *write* blocks until a reader arrives, so if the
    # daemon is gone (or the fifo is a leftover from an earlier container) the `>` form hangs here
    # forever and the slice dies of its own cap.  This open always succeeds; the sequence is dropped
    # instead, which `inputd_ready` above has already reported.
    exec 9<>"$SDIR/input.fifo" || die "cannot open $SDIR/input.fifo"
    printf 'move_abs %s %s\nframe\nbutton %s 1\nframe\nsleep 60\nbutton %s 0\nframe\n' \
        "$x" "$y" "$btn" "$btn" >&9
    exec 9>&-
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
    cx "keyinject $(printf '%q ' "$@") && echo injected"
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
# `ss -tnp` attributes sockets to processes only for the *caller's own* processes: in "sway" mode the
# container runs as root (the compositor's runtime dir and the prefix/state are root-owned) and `-p`
# prints no users at all (measured).  So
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
in_world() { # a character on the client's own game account is *in the world* (characters.online)
    [ "${CLIENT_ACCOUNT_ID:-0}" != "0" ] || return 1
    local n
    n="$(docker exec "wow-$slice-db" mysql -uroot -ptrinitycore -N -B characters \
        -e "SELECT COUNT(*) FROM characters WHERE account=${CLIENT_ACCOUNT_ID} AND online=1" 2>/dev/null | tr -dc 0-9)"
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
screen_now() { [ -f "$LOGS/General.log" ] && grep -oE 'Switching to screen="[^"]+"' "$LOGS/General.log" | tail -1 || true; }

# Ops that need pixels or synthetic input: only the `sway` mode has them (see require_observable_mode).
case "${1:-status}" in
    shot|record|watch|key|type|click|enter-world|geometry|queue-shot) require_observable_mode "$1" ;;
esac

case "${1:-status}" in
status)
    shift || true
    log "client '$slice'"
    info "container: $(state)   portal: $PORTAL   display: $MODE"
    info "tree     : $CDIR"
    info "prefix   : $ROOT/${CLIENT_PREFIX_DIR#./}"
    info "evidence : $EDIR"
    if [ "$(state)" = "running" ]; then
        if [ "$MODE" = wayland ]; then
            info "wayland  : ${WAYLAND_DISPLAY_NAME:-wayland-0} via $(cx 'printf %s "$XDG_RUNTIME_DIR"')$([ "$(cx '[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ] && echo yes' 2>/dev/null)" = yes ] && printf ' (socket ok)' || printf ' (SOCKET MISSING)')"
            info "globals  : $(cx 'wayland-info 2>/dev/null | grep -c "^interface:" || true') interface(s) from the host compositor"
        elif [ "$MODE" = sway ]; then
            info "compositor: $(sway_cx 'wayland-info 2>/dev/null | grep -c "^interface:" || true') globals, $(sway_cx '[ -n "$SWAYSOCK" ] && echo "ipc ok" || echo "IPC MISSING"')"
            info "seat     : $(sway_cx "swaymsg -t get_seats 2>/dev/null | tr -d ' \n' | cut -c1-120")"
            info "inputs   : $(sway_cx "swaymsg -t get_inputs 2>/dev/null | grep -c '\"identifier\"' || true") device(s) - no /dev/input; client-inputd holds the seat"
            info "inputd   : $(inputd_ready && echo ready || echo "NOT READY - $(inputd_state)")  $RES"
        fi
        info "processes: $(processes)"
        info "sockets  : $(sockets)  (1119 bnet, 8181 LoginREST, 8185 world - a live 8185 means the character list)"
    fi
    if [ "${CLIENT_ACCOUNT_ID:-0}" != "0" ]; then
        online="$(docker exec "wow-$slice-db" mysql -uroot -ptrinitycore -N -B characters \
            -e "SELECT GROUP_CONCAT(CONCAT(name,'/',level)) FROM characters WHERE account=${CLIENT_ACCOUNT_ID} AND online=1" 2>/dev/null)"
        info "in world : ${online:-none of account ${CLIENT_ACCOUNT_ID} is online}"
    fi
    info "screen   : $(screen_now)   launcher log: $SDIR/launcher.log"
    ;;

geometry)
    shift || true
    force=0
    while [ $# -gt 0 ]; do case "$1" in --force) force=1 ;; *) die "unknown option for geometry: $1" ;; esac; shift; done
    log "client window geometry (display mode $MODE, expected client area $RES)"
    rc=0; geometry_probe || rc=$?
    if [ "$rc" = 2 ]; then
        info "no game window found - is the client up and at the character list?"
        info "raw probe: ${GEOM_JSON:-<none>}"
        exit 2
    fi
    python3 - "$GEOM_JSON" <<'PY'
import json, sys
d = json.loads(sys.argv[1])
w, s = d.get("window", {}), d.get("screen", {})
print(f"  window   : {w.get('width')}x{w.get('height')} at {w.get('x')},{w.get('y')}"
      f"  floating={w.get('floating')!r}  decorations={w.get('decorations')}"
      f"  border={w.get('border')!r}/{w.get('current_border_width', '-')}")
print(f"  screen   : {s.get('width')}x{s.get('height')} (compositor output / X screen)")
print(f"  expected : {d.get('expected')}")
for k, v in (d.get("checks") or {}).items():
    print(f"  {'ok  ' if v else 'FAIL'} {k}")
print(f"  skew     : {d.get('decoration_skew')} (add to a client-area coordinate to get the screen coordinate)")
PY
    if [ "$rc" = 0 ]; then
        info "verdict  : exact - captures and absolute clicks are trustworthy"
        exit 0
    fi
    info "verdict  : NOT exact (the window is decorated, mis-sized, or off 0,0)"
    [ "$force" = 1 ] && exit 0
    exit 1
    ;;

up|down|restart)
    op="$1"; shift || true
    case "$op" in
        up)      compose up -d client >/dev/null ;;
        down)    compose stop client >/dev/null ;;
        restart) compose restart client >/dev/null ;;
    esac
    sleep 2
    log "client $op: $(state)"
    ;;

display)
    # Show or switch how the client is displayed (sway | wayland) - see docs/dev-stacks.md.
    # Switching recreates the stack's game containers, because the display mode decides the client's
    # environment *and* which override file the compose calls carry: the namespace owner is the
    # worldserver, so all three are recreated together.
    shift || true
    if [ $# -eq 0 ]; then
        log "display mode: $MODE"
        case "$MODE" in
            wayland) info "the client is a native window on your own compositor (${WAYLAND_DISPLAY_NAME:-wayland-0}) - best quality, no XWayland hop"
                     info "the agent has no pixels or input here (Wayland forbids it); it reads state via status/logs/addon dump"
                     info "to watch or drive: ./client.sh $slice display sway" ;;
            sway)    info "X-free: the client renders through winewayland into a container-local, headless-only sway; the agent uses grim/wf-recorder (pixels), click (the input fifo) and keyinject (keys) - no X server at all" ;;
        esac
        exit 0
    fi
    new="$1"; shift || true
    case "$new" in sway|wayland) ;; *) die "display must be sway|wayland - the X modes are gone ('visible' became: ./client.sh $slice watch)" ;; esac
    if [ "$new" = wayland ] && [ ! -S "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0}" ]; then
        die "no Wayland socket at ${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0} - is this shell in the Wayland session?"
    fi
    log "Switching display mode: $MODE -> $new (this recreates the stack's game containers)"
    # the keys after the first are X-mode leftovers: a slice created before those modes were removed
    # still carries them, and switching scrubs them here
    for k in CLIENT_DISPLAY_MODE CLIENT_VNC_PORT CLIENT_DISPLAY_TARGET CLIENT_XAUTHORITY CLIENT_X11_SOCK \
             WAYLAND_DISPLAY_NAME CLIENT_WAYLAND_SOCKET CLIENT_SWAY_CONFIG \
             CLIENT_INPUT_GID; do
        # grep's exit 1 ("no line selected") is the normal case and must be tolerated; a *failing*
        # grep (exit > 1) must not be. With the old bare `> "$ENVF.tmp" || true` any failure left an
        # empty temp file and `mv` installed it over the slice's .env - and .env holds the whole
        # compose interpolation for this stack, so the fail-open direction silently broke the stack.
        rc=0
        grep -vE "^${k}=" "$ENVF" > "$ENVF.tmp" 2>/dev/null || rc=$?
        [ "$rc" -le 1 ] || die "refusing to rewrite $ENVF: filtering '${k}' failed (grep exit $rc)"
        mv "$ENVF.tmp" "$ENVF"
    done
    {
        printf 'CLIENT_DISPLAY_MODE=%s\n'   "$new"
        printf 'WAYLAND_DISPLAY_NAME=%s\n'  "${WAYLAND_DISPLAY:-wayland-0}"
        printf 'CLIENT_WAYLAND_SOCKET=%s\n' "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0}"
        printf 'CLIENT_SWAY_CONFIG=%s\n'   "./etc/sway/config"
    } >> "$ENVF"
    # Two passes on purpose: this process read the mode from the .env before the rewrite, so the
    # recreate must happen in a process that *starts* with the new value (compose picks the extra
    # override file from $MODE). The second pass sees MODE == new and does the recreate.
    if [ "$new" != "$MODE" ]; then
        exec "$0" "$slice" display "$new"
    fi
    compose up -d --force-recreate worldserver bnetserver client >/dev/null
    info "recreated for display mode: $new"
    ;;

launch)
    shift || true
    portal="$PORTAL"; wait_s=150; harness=on
    while [ $# -gt 0 ]; do
        case "$1" in
            --portal)  portal="${2:?}"; shift ;;
            --account) IFS=: read -r CLIENT_ACCOUNT_NAME CLIENT_ACCOUNT_PASS <<<"${2:?}"; shift ;;
            --wait)    wait_s="${2:?}"; shift ;;
            --no-wait) wait_s=0 ;;
            --no-harness) harness=off ;;
            *) die "unknown option for launch: $1" ;;
        esac; shift
    done
    [ "$(state)" = "running" ] || { compose up -d client >/dev/null; sleep 3; }
    log "Launching the game client -> $portal"
    # In "sway" mode the container runs as root (the compositor's runtime dir and the prefix/state are
    # root-owned) while the game must own its Wine prefix, so it is dropped back to CLIENT_UID here.
    launch_as=""
    if [ "$MODE" = sway ]; then
        launch_as="setpriv --reuid=${CLIENT_UID:-1000} --regid=${CLIENT_GID:-1000} --clear-groups"
    fi
    wtf_set portal "$portal"
    # The window must be *maximized*: with `gxWindow 1` and maximize off, WoW asks Wine for a captioned
    # window and Wine paints its own nonclient caption **inside** the toplevel (measured 2026-09-29: a
    # 1228x720 surface holding a 1220x686 client area, 30 caption rows and a 52 px black band), which
    # skews every capture and every absolute click - and which no compositor setting can remove, since
    # sway draws nothing (`deco_rect 0x0`) and `winewayland.so` has no `Decorated` knob at all.
    # `GxMaximize "1"` gives a 1280x720 window at 0,0 with game content from row 0 and a matching vkd3d
    # swapchain, on the sway and the X11 modes alike (slice `borderless`, arm G - the same value the
    # human's own live client carries).  Set here as well as in `stack.sh new`, so a slice created
    # before this landed is repaired by its next launch.
    wtf_set GxMaximize 1
    addons_isolate "$harness"
    # Which UI this launch left behind, for the pixel verbs to warn from: `shot`/`record` read this
    # file (never the addon tree) to say when a frame carries the harness overlay.
    mkdir -p "$SDIR"
    printf 'harness=%s\n' "$harness" > "$SDIR/launch-mode"
    printf '%s\n%s\n' "$CLIENT_ACCOUNT_NAME" "$CLIENT_ACCOUNT_PASS" > "$FILES/login.txt"
    mkdir -p "$EDIR"
    rm -f "$LOGS"/*.log "$LOGS"/*.log.old           # a stale log must not satisfy the readiness wait
    cx "cd /game/_retail_ && nohup ${launch_as} /usr/share/steam/compatibilitytools.d/proton-cachyos-slr/files/bin/wine \
        'Burralis Game Launcher.exe' --portal $portal </dev/null >/state/launcher.log 2>&1 & echo started"
    if [ "$wait_s" = 0 ]; then info "not waiting (--no-wait); watch with: ./client.sh $slice logs --which general"; exit 0; fi
    log "Waiting up to ${wait_s}s for the character screen"
    if wait_until "$wait_s" logged_in; then
        info "logged in - the client holds a world socket (:8185), i.e. it is at the character list"
        info "sockets: $(sockets)"
        info "next: ./client.sh $slice enter-world   (or shot / addon dump)"
    else
        info "NOT logged in after ${wait_s}s; the client's sockets: $(sockets)"
        info "launcher said:"
        client_failure_lines | /usr/bin/sed 's/^/    /'
        info "full launcher log: $SDIR/launcher.log   (screenshot: ./client.sh $slice shot)"
        exit 1
    fi
    ;;

shot)
    shift || true
    label=client; force=0
    while [ $# -gt 0 ]; do case "$1" in --name) label="${2:?}"; shift ;; --force) force=1 ;; *) die "unknown option for shot: $1" ;; esac; shift; done
    geometry_gate shot "$force"
    harness_warning shot
    mkdir -p "$EDIR"
    # grim speaks wlr-screencopy, and the whole output *is* the client (the game window is its only
    # toplevel), so the output grab and the client-area grab are the same rectangle
    cx 'grim -o HEADLESS-1 /tmp/shot.png'
    out="$EDIR/$(date +%Y%m%d-%H%M%S)-$label.png"
    docker cp "$CONTAINER:/tmp/shot.png" "$out" >/dev/null
    printf '%s  (%s)\n' "$out" "$(identify -format '%wx%h %b' "$out" 2>/dev/null || echo 'size unknown')"
    ;;

record)
    shift || true
    secs=20; fps=15; force=0
    while [ $# -gt 0 ]; do case "$1" in --seconds) secs="${2:?}"; shift ;; --fps) fps="${2:?}"; shift ;; --force) force=1 ;; *) die "unknown option for record: $1" ;; esac; shift; done
    geometry_gate record "$force"
    harness_warning record
    mkdir -p "$EDIR"
    log "Recording ${secs}s of the client display at ${fps} fps"
    # wf-recorder is grim's recording sibling (wlr-screencopy + libav); it finalizes on SIGINT, which
    # is what `timeout -s INT` sends
    cx "timeout -s INT $secs wf-recorder -o HEADLESS-1 -f /tmp/rec.mp4 -c libx264 -r $fps >/tmp/wf-recorder.log 2>&1; echo recorded"
    out="$EDIR/$(date +%Y%m%d-%H%M%S)-recording.mp4"
    docker cp "$CONTAINER:/tmp/rec.mp4" "$out" >/dev/null
    printf '%s  (%s)\n' "$out" "$(du -h "$out" | cut -f1)"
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
    [ $# -gt 0 ] || die "usage: client.sh <slice> type <text...>"
    text="$*"
    # the chat box has to be opened around the text, through keyinject; the settle before the text is
    # deliberate - an unpaced command loses its command word
    keyinject_do key k:28 sleep 600 type "$text" sleep 250 key k:28
    echo typed
    ;;

click)
    shift || true
    [ $# -ge 2 ] || die "usage: client.sh <slice> click <x> <y> [left|middle|right]"
    x="$1"; y="$2"; shift 2; button=left; force=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --force) force=1 ;;
            left|middle|right) button="$1" ;;
            *) die "unknown option for click: $1 (buttons are left|middle|right)" ;;
        esac; shift
    done
    case "$x$y" in *[!0-9]*) die "click coordinates must be non-negative integers (got '$x' '$y')" ;; esac
    geometry_gate click "$force"
    input_click "$x" "$y" "$button"
    ;;

enter-world)
    shift || true
    wait_s=90; while [ $# -gt 0 ]; do case "$1" in --wait) wait_s="${2:?}"; shift ;; *) die "unknown option for enter-world: $1" ;; esac; shift; done
    log "Enter World"
    # Click first, through client-inputd's held pointer capability; the Return fallback is keyinject,
    # over the keyboard capability the same daemon holds.
    info "clicking the Enter World button (640,650) - client-inputd, via /state/input.fifo"
    input_click 640 650 left
    if ! wait_until 20 in_world; then
        info "the click did not enter the world - sending Return (keyinject, compositor-scoped)"
        inject_key Return
    fi
    # The client's Client.log would say "Active Player Created", but it only flushes at exit - so the
    # signal is authoritative server state instead: a character on the client's own game account is
    # online (characters.online is set when the player *enters the world*, not at the character list).
    if wait_until "$wait_s" in_world; then
        info "in world: $(docker exec "wow-$slice-db" mysql -uroot -ptrinitycore -N -B characters \
            -e "SELECT GROUP_CONCAT(name) FROM characters WHERE account=${CLIENT_ACCOUNT_ID} AND online=1" 2>/dev/null) is online"
        info "screenshot: ./client.sh $slice shot --name in-world"
    else
        info "world entry not confirmed in ${wait_s}s - characters.online is still 0 for the client's account"
        info "sockets: $(sockets)   (a live :8185 means the character list is up; press with ./client.sh $slice key Return)"
        exit 1
    fi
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
            cp -a "$ROOT/tools/client-testing/addons/." "$FILES/Interface/AddOns/" \
                || die "no test addons at tools/client-testing/addons"
            log "AddOns installed into $FILES/Interface/AddOns"
            ls "$FILES/Interface/AddOns" | grep -iE 'WowTestHarness|test' | /usr/bin/sed 's/^/  /' || true
            ;;
        dump)
            # SavedVariables are only written on logout/reload, and the addon can only *populate*
            # them - so: ask the addon for a dump, then reload the UI to flush it to disk.
            # In "wayland" mode the agent has no input, so the human performs the two commands and
            # the agent watches the file appear (the item-191 shape, in its smallest form).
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
                sv="$(ls -t "$svdir"/*/SavedVariables/WowTestHarness.lua 2>/dev/null | head -1 || true)"
            fi
            if [ "$MODE" = wayland ]; then
                log "World of Warcraft is on your screen: type  /wth dump  then  /reload  in the game"
                info "waiting up to 120 s for the SavedVariables file to change ..."
            else
                log "Asking the addon for a dump (/wth dump) and reloading the UI (through keyinject)"
                # the settles are longer than the once-used 300/200 ms: the chat box has to be up
                # before the text arrives, or the game loses the command word (same measurement)
                keyinject_do key k:28 sleep 600 type "/wth dump" sleep 250 key k:28 >/dev/null 2>&1 || true
                sleep 0.5
                keyinject_do key k:28 sleep 600 type "/reload" sleep 250 key k:28 >/dev/null 2>&1 || true
            fi
            asked_at="$(date +%s)"
            for i in $(seq 1 120); do
                if [ -f "$sv" ] && [ "$(stat -c %Y "$sv")" -ge "$asked_at" ]; then break; fi
                cand="$(ls -t "$svdir"/*/SavedVariables/WowTestHarness.lua 2>/dev/null | head -1 || true)"
                if [ -n "$cand" ] && [ "$(stat -c %Y "$cand")" -ge "$asked_at" ]; then sv="$cand"; break; fi
                sleep 1
            done
            if [ ! -f "$sv" ] || [ "$(stat -c %Y "$sv")" -lt "$asked_at" ]; then
                die "the dump was not refreshed (newest WowTestHarness.lua under $svdir is $( [ -f "$sv" ] && stat -c %Y "$sv" || echo 'absent' ), asked at $asked_at) - the typed command did not reach the game, or /reload did not fire; check './client.sh $slice type ...' by hand and the chat box contents in a shot"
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
                    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); json.dump(d, open(sys.argv[2],"w"), indent=2); print(json.dumps(d, indent=2)[:4000])' "$out.raw" "$out" \
                        && rm -f "$out.raw" && info "full dump: $out" && exit 0
                    info "lua produced a dump but it did not parse as JSON; falling back to extraction"
                fi
                rm -f "$out.raw"
            fi
            python3 - "$sv" "$out" <<'PY'
import json, re, sys
src, dst = sys.argv[1], sys.argv[2]
text = open(src, encoding='utf-8', errors='replace').read()
# The client's serializer writes `["json"] = "…",` (trailing comma) and may escape as \[...\].
m = re.search(r'\["json"\]\s*=\s*"(.*?)",?\r?\n\}', text, re.S) or \
    re.search(r'json\s*=\s*"(.*?)",?\r?\n\}', text, re.S)
if not m:
    sys.exit('the SavedVariables file has no json string (addon version?): ' + src)
raw = m.group(1)
raw = raw.replace('\\n', '\n').replace('\\r', '\r').replace('\\t', '\t').replace('\\"', '"').replace('\\\\', '\\')
data = json.loads(raw)
open(dst, 'w', encoding='utf-8').write(json.dumps(data, indent=2, sort_keys=False))
print(json.dumps(data, indent=2)[:4000])
PY
            info "full dump: $out"
            ;;
        *) die "usage: client.sh <slice> addon install|dump" ;;
    esac
    ;;

read)
    # The pixel bridge's reader (roadmap item 243): capture ONLY the addon's state bar - one row of
    # one-pixel cells at the client window's top-left - and decode it into JSON, through the shared
    # `bar_capture` above.  The same geometry gate `shot` uses applies, because a decorated window
    # shifts the bar down by the caption's height.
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
            bar_capture "$decoder" "$out" || true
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

queue-shot)
    # The LFG ready-dialog driver (roadmap item 321): queue a role, prove the join reached the
    # server, catch the proposal, take the frame burst and leave the queue - the throwaway scripts of
    # the 2026-10-01 A/B with their measurements baked in
    # (docs/history/client-shot-speed-2026-10-01.md).  It lives in tools/client-testing/ because a
    # session drives it across slices; this op only forwards, so `wow_client op=queue-shot args=[…]`
    # reaches it too.
    shift || true
    exec bash "$ROOT/tools/client-testing/lfg-queue-shot.sh" "$slice" "$@"
    ;;

watch)
    # The live view (the old VNC op's replacement): a *passive* window into the slice's compositor.
    # The container's `wf-recorder` writes matroska into a FIFO in the (bind-mounted) slice state dir,
    # and the host's `mpv` reads that FIFO - no `docker exec` byte pipe at all.
    #
    # Why a FIFO and not `-f -`: measured in this image 2026-10-02, `wf-recorder -f -` does **not**
    # mean stdout (the value goes straight to avio_open(), and libavformat's file protocol has no "-"
    # -> stdout mapping - only the ffmpeg CLI does), so it creates a *file* named `-` and stdout stays
    # empty; `-f pipe:1` does reach stdout but prefixes the stream with wf-recorder's own `printf`
    # ("selected region ..."), which the matroska demuxer then rejects.  Through the FIFO the stream is
    # byte-exact: ffprobe reads `format_name=matroska,webm`, h264 1280x720 (same day).
    #
    # It is inert **by construction**, not by policy: the container has no host input device at all
    # (the seat's devices are client-inputd's virtual ones and nothing routes the host's input into the
    # slice), and mpv is started with `--input-terminal=no --input-default-bindings=no`, so it consumes
    # no keyboard or pointer.  A human can therefore watch without being able to act on the game.
    shift || true
    stop=0
    while [ $# -gt 0 ]; do case "$1" in --stop) stop=1 ;; *) die "unknown option for watch: $1" ;; esac; shift; done
    [ "$MODE" = sway ] || die "'watch' needs the 'sway' display mode - in '$MODE' the client is on your
  own compositor already, so there is no container-local surface to record.  Switch with:
  ./client.sh $slice display sway"
    mkdir -p "$EDIR"
    pidf="$EDIR/watch.pid"; logf="$EDIR/watch.log"
    fifo="$SDIR/watch.fifo"
    if [ "$stop" = 1 ]; then
        [ -f "$pidf" ] && { kill "$(cat "$pidf")" 2>/dev/null || true; rm -f "$pidf"; }
        # the far end: this side's `docker exec`, and wf-recorder inside the container (killing the exec
        # does not reliably kill the process it started, so sweep both)
        pkill -f "docker exec -i $CONTAINER wf-recorder" 2>/dev/null || true
        if [ "$(state)" = "running" ]; then
            # SIGINT first (that is what finalizes an ffmpeg muxer - the same signal `record` uses),
            # then a hard sweep: a wf-recorder blocked in write() on a fifo whose reader just left
            # ignores the graceful signal (measured 2026-10-02).
            cx "pkill -INT -x wf-recorder 2>/dev/null; sleep 0.5; pkill -9 -x wf-recorder 2>/dev/null; true" >/dev/null 2>&1 || true
        fi
        rm -f "$fifo"
        info "stopped the live view for '$slice'"
        exit 0
    fi
    if [ -f "$pidf" ] && kill -0 "$(cat "$pidf")" 2>/dev/null; then
        die "already watching (pid $(cat "$pidf")); stop it with ./client.sh $slice watch --stop"
    fi
    [ "$(state)" = "running" ] || die "the client container is not running (./client.sh $slice up)"
    command -v mpv >/dev/null 2>&1 || die "the live view needs the host's mpv"
    command -v mkfifo >/dev/null 2>&1 || die "the live view needs mkfifo"
    inputd_ready || info "warning: client-inputd is not ready ($(inputd_state)) - the picture will work, input will not"
    : > "$logf"
    # The FIFO is made here, by this (host) user, so mpv can open it: a FIFO the container's root made
    # would be mode 600 root and unreadable here.  Both ends block in open() until the other arrives,
    # so the order below does not matter.
    rm -f "$fifo"; mkfifo -m 600 "$fifo"
    cx "exec wf-recorder -y --muxer=matroska -o HEADLESS-1 -f /state/watch.fifo" >>"$logf" 2>&1 &
    recpid=$!
    mpv --no-config --vo=wlshm --profile=low-latency --input-terminal=no \
        --input-default-bindings=no --title="$slice (inert live view)" "$fifo" >>"$logf" 2>&1 &
    echo $! > "$pidf"
    info "container end: docker exec pid $recpid (wf-recorder -> $fifo)"
    info "live view started (mpv pid $(cat "$pidf")): a window titled '$slice (inert live view)'"
    info "input-inert by construction: no host input device is in the container, and mpv handles no input"
    info "log: $logf    stop: ./client.sh $slice watch --stop"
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

exec)
    shift || true
    [ $# -gt 0 ] || die "usage: client.sh <slice> exec <command...>"
    cx "$*"
    ;;

*) die "unknown op '$1' (./client.sh --help)" ;;
esac
