#!/usr/bin/env bash
#
# client.sh - drive the headless game client of a slice stack (roadmap item 58, the "client slice").
# See docs/dev-stacks.md -> "Client slice" for the whole picture, and `./stack.sh new <name>
# --with-client` to create a stack that has one.
#
#   ./client.sh <slice> status
#   ./client.sh <slice> up | down | restart
#   ./client.sh <slice> launch [--portal HOST] [--account EMAIL:PASS] [--wait SECS] [--no-wait]
#   ./client.sh <slice> shot  [--name LABEL] [--force]
#   ./client.sh <slice> geometry            # is the game window undecorated and exactly $CLIENT_RESOLUTION at 0,0?
#   ./client.sh <slice> record [--seconds N] [--fps N]
#   ./client.sh <slice> key <chord...>
#   ./client.sh <slice> type <text...>
#   ./client.sh <slice> click <x> <y> [--button N]
#   ./client.sh <slice> enter-world [--wait SECS]
#   ./client.sh <slice> read [--raw] [--force]   # decode the addon's encoded state bar (item 243)
#   ./client.sh <slice> logs [--which aurora|connection|general|client|launcher|all] [--grep RE] [--lines N]
#   ./client.sh <slice> addon install | dump
#   ./client.sh <slice> display headless|visible|host|wayland|sway
#   ./client.sh <slice> vnc                 # the viewer command for the visible mode
#   ./client.sh <slice> evidence <label> [--grep RE]
#   ./client.sh <slice> exec <command...>
#
# The client is a container (wow-<slice>-client) that renders into a virtual X display (Xvfb) on the
# shared GPU, on the slice's own docker network. It never touches the live stack: its game tree and
# its Wine prefix are btrfs reflink copies (0 new bytes) and it publishes no port.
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
# The bnet client always talks to BattlenetPort 1119; the world port and the LoginREST URL come from
# the server's own answers (auth.realmlist / LoginREST.*), which stack.sh points at the same stack.
LIVE_PORTAL="${LIVE_PORTAL:-192.168.1.120}"

log()  { printf '\n=== %s ===\n' "$*"; }
info() { printf '  %s\n' "$*"; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() { /usr/bin/sed -n '3,/^set -euo/p' "${BASH_SOURCE[0]}" | /usr/bin/sed 's/^# \{0,1\}//' | /usr/bin/sed '$d'; }

slice="${1:-}"; shift || true
case "$slice" in ""|-h|--help|help) usage; exit 0;; esac
ENVF="$(printf '%s/%s/.env' "$STACKS" "$slice")"
[ -f "$ENVF" ] || die "no slice '$slice' (./stack.sh list)"
CONTAINER="wow-$slice-client"
docker inspect "$CONTAINER" >/dev/null 2>&1 || die "slice '$slice' has no client container (create it with ./stack.sh new $slice --with-client)"

# shellcheck disable=SC1090
set -a; . "$ENVF"; set +a
CDIR="$ROOT/${CLIENT_DIR#./}"                 # the slice's game tree, as the host sees it
SDIR="$ROOT/${CLIENT_STATE_DIR#./}"           # launcher log + wine state
EDIR="$STACKS/$slice/client-evidence"         # screenshots, clips, dumps
LOGS="$CDIR/_retail_/Logs"
RES="${CLIENT_RESOLUTION:-1280x720}"
PORTAL="${CLIENT_PORTAL:-127.0.0.1}"
MODE="${CLIENT_DISPLAY_MODE:-headless}"          # headless | visible | host | wayland | sway (stack.sh --client-display)
VNC_PORT="${CLIENT_VNC_PORT:-5900}"
WL_DISPLAY="${WAYLAND_DISPLAY_NAME:-wayland-0}"
FILES="$CDIR/_retail_"

# Which override files compose needs: the base slice file always, plus the display mode's file.
compose_files() {
    printf '%s\n' -f "$ROOT/docker-compose.yml" -f "$STACKS/compose.slice.yml"
    case "$MODE" in
        visible) printf '%s\n' -f "$STACKS/compose.client-vnc.yml" ;;
        host)    printf '%s\n' -f "$STACKS/compose.client-hostx.yml" ;;
        wayland) printf '%s\n' -f "$STACKS/compose.client-wayland.yml" ;;
        sway)    printf '%s\n' -f "$STACKS/compose.client-sway.yml" ;;
    esac
}

# Wayland's security model: a client cannot read another window (no screenshot) and cannot inject
# synthetic input without a virtual-keyboard protocol, so the pixel/input ops only exist in the X11
# modes.  Say so instead of failing obscurely.
require_observable_mode() {
    [ "$MODE" = wayland ] || return 0
    die "'$1' is not available in the '$MODE' display mode: a Wayland client can neither capture
  another surface nor inject input.  The client is on the host compositor for the *human* - the agent
  reads state instead (./client.sh <slice> status|logs|addon dump, ./stack.sh db|logs).
  For pixels use: ./client.sh <slice> display headless   (agent: screenshots + input)
                  ./client.sh <slice> display visible    (agent: same, human watches over VNC)"
}

compose() {
    local files=()
    while IFS= read -r x; do files+=("$x"); done < <(compose_files)
    docker compose -p "wow-$slice" --env-file "$ENVF" "${files[@]}" "$@"
}

# Everything inside the container runs as this host user (or as root in "sway" mode, where dotoold,
# seatd and the compositor need /dev/uinput, the seat and the input nodes), and `docker exec` does not
# inherit the service's run-time environment - so HOME/XDG_RUNTIME_DIR/WINEPREFIX and the mode's own
# display variables have to be passed every time.
cx() {
    local envs=(-e HOME=/state/home -e XDG_RUNTIME_DIR=/state/xdg \
                -e WINEPREFIX=/prefix/pfx -e WINEDEBUG=-all)
    if [ "$MODE" = sway ]; then
        # no X server anywhere: DISPLAY must be empty or wine looks for one, and the compositor's own
        # variables have to be set for every exec (grim, wlrctl, dotoolc, swaymsg)
        envs+=(-e DISPLAY= -e WAYLAND_DISPLAY=wayland-1 -e DOTOOL_PIPE=/state/xdg/dotool-pipe)
    else
        envs+=(-e DISPLAY=:99)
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
addons_isolate() {
    local ao="$FILES/Interface/AddOns" parked="$FILES/Interface/AddOns.disabled" d n moved=0
    [ -d "$ao" ] || return 0
    mkdir -p "$parked"
    for d in "$ao"/*; do
        [ -e "$d" ] || continue
        n="$(basename "$d")"
        case "$n" in WowTestHarness|Blizzard_*) continue ;; esac
        if mv "$d" "$parked/$n" 2>/dev/null; then moved=$((moved + 1)); fi
    done
    # The per-account enabled-state list would otherwise decide what loads (and could list the
    # harness as disabled); removing it makes the client fall back to "a new addon is on".
    find "$FILES/WTF/Account" -maxdepth 2 -name 'AddOns.txt' -delete 2>/dev/null || true
    if [ "$moved" -gt 0 ]; then
        log "addons: parked $moved third-party addon(s) -> Interface/AddOns.disabled (the harness client runs a default UI)"
    fi
    return 0
}

state() { docker inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null || echo missing; }

# Geometry gate (roadmap item 244).  Every capture and every click this script issues is expressed in
# *client-area* coordinates, so both are only trustworthy while the game window is undecorated and
# exactly $RES at 0,0.  The X11 modes cannot decorate (Xvfb has no window manager); the sway mode can,
# and did: winewayland asks the compositor for decorations and sway draws them for a floating view
# according to `default_floating_border`, while the rule meant to suppress them matched the X11 `class`
# that a Wayland toplevel does not carry.  This probes the live window and is a gate, not a policy: a
# decorated window is still evidence, so --force proceeds and prints the skew.
GEOM_JSON=""
geometry_probe() { # 0 exact · 1 not exact (GEOM_JSON has the detail) · 2 no window
    [ "$(state)" = running ] || return 2
    docker cp "$ROOT/tools/client-testing/window-probe.py" "$CONTAINER:/tmp/window-probe.py" >/dev/null 2>&1 || return 2
    local mode="x11"; [ "$MODE" = sway ] && mode="sway"
    GEOM_JSON="$(cx "python3 /tmp/window-probe.py --mode $mode --expected $RES 2>/dev/null" 2>/dev/null || true)"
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

# The VNC port for "visible" mode: the first free listener port on the host (kept in sync with
# stack.sh's next_vnc_port - read the listeners into a variable rather than piping into an
# early-exiting `grep -q`, which under `set -o pipefail` reports 141).
free_vnc_port() {
    local used p
    used="$(ss -ltnH 2>/dev/null | awk '{print $4}' | sed -E 's/.*[:.]//' | sort -un | tr '\n' ' ')"
    for p in $(seq 5901 5999); do
        case " $used " in *" $p "*) continue ;; esac
        printf '%s' "$p"; return 0
    done
    die "no free VNC port in 5901..5999"
}
processes() { cx 'ps -e -o comm= | grep -iE "^(Wow|Burralis|wineserver|Xvfb|sway|dotoold|dotool|seatd)" | sort -u | tr "\n" " "'; }

# --- keyboard and pointer for the X-free mode ------------------------------------------------------
# The X11 modes inject with xdotool (keysyms); there is no X server in the "sway" mode, and the
# compositor's virtual keyboard is *wrong for wine*: winewayland.drv ignores keysyms and derives the
# Windows scancode from the raw evdev keycode (`key2scan()` in winewayland.drv/wayland_keyboard.c),
# while wtype's synthetic keymap renumbers keys positionally and sends those numbers - `wtype -k Up`
# sends key 1, which wine maps to scancode 0x01 = Escape (that is the "shifted keysyms" this mode first
# showed; wtype has no option to send a real keycode, and no layout setting changes it).
# So keys go in through **dotool**, whose actions name Linux keycodes exactly (`key k:103`), over the
# FIFO dotoold keeps open - one uinput device for the whole session.  dotool writes to a *kernel*
# device, so its events reach the host desktop as well (there is no input namespace on Linux; the
# pointer below avoids that by using the compositor's own protocol instead).
dotool_do() { # dotool_do <actions...>  (one action per line, e.g. 'key k:103' / 'type hi')
    # THE choke point for sway-mode injection: inject_key, inject_chord and the addon-dump text path
    # all arrive here (and anything added later will). dotool writes to a kernel uinput device, so
    # these events reach every consumer - including the host's compositor, i.e. whatever window the
    # user has focused (measured 2026-09-30; this box is KWin on seat0). The compositor-scoped
    # alternatives cannot stand in for keys (wine derives the scancode from the raw evdev keycode and
    # wtype's default keymap renumbers them), so the leak is *opt-in* here rather than implicit:
    # CLIENT_ALLOW_HOST_INPUT=1, or a verb that parsed --host-input and set CLIENT_HOST_INPUT_OK.
    [ "${CLIENT_HOST_INPUT_OK:-0}" = 1 ] || [ "${CLIENT_ALLOW_HOST_INPUT:-0}" = 1 ] \
        || die "refused: dotool's uinput device is kernel-global, so this would also type into the HOST desktop (the user's focused window). Pass --host-input (key/type) or set CLIENT_ALLOW_HOST_INPUT=1 when that is intended - or use 'click' (wlrctl, compositor-scoped) / a client in the X11 display mode, whose xdotool path stays in the container."
    local actions
    actions="$(printf '%s\n' "$@")"
    cx "printf '%s\n' $(printf '%q' "$actions") | dotoolc && echo injected"
}
# Linux evdev keycodes, which is what dotool's k: prefix and wine both speak

evdev_key() { # evdev_key <xdotool-style name> -> keycode, or nothing when unknown
    local k="${1,,}"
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
inject_key() { # inject_key Return | Down | k:103
    local kc
    kc="$(evdev_key "$1")" || die "unknown key '$1' - name an xdotool-style key or k:<evdev keycode>"
    [ -n "$kc" ] || die "unknown key '$1' - name an xdotool-style key or k:<evdev keycode>"
    dotool_do "key k:$kc"
}
inject_chord() { # inject_chord alt+F4 -> dotool's own chord syntax (modifiers by name, key by keycode)
    local chord="$1" mods=() keys=() part kc
    local IFS='+'; local -a parts=()
    read -r -a parts <<<"$chord"
    for part in "${parts[@]}"; do
        case "${part,,}" in
            shift|ctrl|control|alt|altgr|super|meta|win) mods+=("$(evdev_key "$part")") ;;
            *) keys+=("$(evdev_key "$part")") ;;
        esac
    done
    for kc in "${mods[@]}" "${keys[@]}"; do
        [ -n "$kc" ] || die "unknown key in chord '$chord' - name xdotool-style keys or k:<keycode>"
    done
    [ "${#keys[@]}" -gt 0 ] || die "chord '$chord' has no non-modifier key"
    local mods_chord="" key_chords=()
    for kc in "${mods[@]}"; do
        case "$kc" in 42) mods_chord+="shift+" ;; 29) mods_chord+="ctrl+" ;; 56) mods_chord+="alt+" ;; 125) mods_chord+="super+" ;; esac
    done
    for kc in "${keys[@]}"; do key_chords+=("${mods_chord}k:$kc"); done
    dotool_do "key ${key_chords[*]}"
}

# --- readiness ---------------------------------------------------------------------------------
# The client's own Logs/*.log are NOT usable for this: it flushes most of them only at exit (only
# gx.log/Hotfix.log/cpu.log are written while it runs). Measured 2026-09-28: a client sitting at the
# slice's character select - holding live sockets to 1119/8181/8185 - had 0-byte
# Aurora.log/General.log/Client.log, which is exactly what made the first version of this script
# report "did not reach character select" for a client that had. Readiness therefore comes from the
# sockets the client holds, from the servers' logs, and from the DB - all of which do flush.
# `ss -tnp` attributes sockets to processes only for the *caller's own* processes: in the X11 modes
# every exec runs as CLIENT_UID, which is also the game's uid, so `grep Wow.exe` worked - in "sway" mode
# the container is root (dotoold/seatd/sway need it) and `-p` prints no users at all (measured).  So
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

# Ops that need pixels or synthetic input: only the X11 modes have them (see require_observable_mode).
case "${1:-status}" in
    shot|record|key|type|click|enter-world|geometry) require_observable_mode "$1" ;;
esac

case "${1:-status}" in
status)
    shift || true
    log "client '$slice'"
    info "container: $(state)   portal: $PORTAL   display: $MODE$([ "$MODE" = visible ] && printf " (vnc 127.0.0.1:%s)" "$VNC_PORT")"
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
            info "inputs   : $(sway_cx "swaymsg -t get_inputs 2>/dev/null | grep -c '\"identifier\"' || true") device(s)  $RES"
        else
            info "display  : $(cx 'xdpyinfo | /usr/bin/sed -n "1p"')  $RES"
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
      f"  floating={w.get('floating')!r}  decorations={w.get('decorations')}")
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
    # Show or switch how the client is displayed (headless | visible | host) - see docs/dev-stacks.md.
    # Switching recreates the stack's game containers, because the display mode decides both the
    # client's environment and (for VNC) which service publishes the port: the namespace owner is the
    # worldserver, so all three are recreated together.
    shift || true
    if [ $# -eq 0 ]; then
        log "display mode: $MODE$([ "$MODE" = visible ] && printf " (VNC on 127.0.0.1:%s)" "$VNC_PORT")"
        case "$MODE" in
            wayland)  info "the client is a native window on your own compositor (${WAYLAND_DISPLAY_NAME:-wayland-0}) - best quality, no VNC, no XWayland hop"
                      info "the agent has no pixels or input here (Wayland forbids it); it reads state via status/logs/addon dump" ;;
            visible)  info "agent-driven on Xvfb; watch over VNC: vncviewer 127.0.0.1:$VNC_PORT (fine for watching, poor for playing - prefer 'wayland' to play)" ;;
            host)     info "the client draws into a window on ${CLIENT_DISPLAY_TARGET:-:0} through XWayland; the agent can screenshot that window" ;;
            sway)     info "X-free: the client renders through winewayland into a headless sway inside the container; the agent uses grim/wf-recorder/wlrctl (+dotool keys) and there is no X server at all" ;;
            headless) info "agent-only: screenshots and input come from ./client.sh; to play it yourself: ./client.sh $slice display wayland" ;;
        esac
        exit 0
    fi
    new="$1"; shift || true
    case "$new" in headless|visible|host|wayland|sway) ;; *) die "display must be headless|visible|host|wayland|sway" ;; esac
    if [ "$new" = host ] && [ ! -r "${CLIENT_XAUTHORITY:-/nonexistent}" ]; then
        info "warning: X cookie ${CLIENT_XAUTHORITY:-unset} is not readable - host mode needs it (set XAUTHORITY and retry)"
    fi
    if [ "$new" = wayland ] && [ ! -S "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0}" ]; then
        die "no Wayland socket at ${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0} - is this shell in the Wayland session?"
    fi
    if [ "$new" = sway ]; then
        # The host prerequisites, resolved on the switch as well (a slice created in another mode has
        # no values yet) - the same ones stack.sh new resolves for --client-display sway, and
        # stacks/compose.client-sway.yml explains what each is for.  The GBM backend needs no value:
        # the entrypoint finds it with GBM_BACKENDS_PATH.
        [ -e /dev/uinput ] || die "the 'sway' mode needs /dev/uinput on the host (dotoold puts a device on the seat)"
        CLIENT_INPUT_GID="$(getent group input 2>/dev/null | cut -d: -f3 || true)"
        info "sway prerequisites: /dev/uinput ok, input group ${CLIENT_INPUT_GID:-unknown}"
    fi
    log "Switching display mode: $MODE -> $new (this recreates the stack's game containers)"
    for k in CLIENT_DISPLAY_MODE CLIENT_VNC_PORT CLIENT_DISPLAY_TARGET CLIENT_XAUTHORITY \
             WAYLAND_DISPLAY_NAME CLIENT_WAYLAND_SOCKET CLIENT_SWAY_CONFIG \
             CLIENT_INPUT_GID; do
        grep -vE "^${k}=" "$ENVF" > "$ENVF.tmp" 2>/dev/null || true
        mv "$ENVF.tmp" "$ENVF"
    done
    {
        printf 'CLIENT_DISPLAY_MODE=%s\n'   "$new"
        printf 'CLIENT_VNC_PORT=%s\n'       "$([ "$new" = visible ] && free_vnc_port || printf '%s' "${VNC_PORT:-5900}")"
        printf 'CLIENT_DISPLAY_TARGET=%s\n' "${DISPLAY:-:0}"
        printf 'CLIENT_XAUTHORITY=%s\n'     "${XAUTHORITY:-$HOME/.Xauthority}"
        printf 'WAYLAND_DISPLAY_NAME=%s\n'  "${WAYLAND_DISPLAY:-wayland-0}"
        printf 'CLIENT_WAYLAND_SOCKET=%s\n' "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0}"
        printf 'CLIENT_SWAY_CONFIG=%s\n'   "./etc/sway/config.headless"
        printf 'CLIENT_INPUT_GID=%s\n'     "${CLIENT_INPUT_GID:-}"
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

vnc)
    shift || true
    if [ "$MODE" = sway ]; then
        die "the 'sway' display mode publishes no VNC port.  The compositor the client renders into is
  inside the slice, so a viewer would have to be 'wayvnc' started in the container plus a published
  port - see docs/dev-stacks.md -> Client slice (the recipe lists wayvnc; it speaks the same
  virtual-input protocols, so a human can watch *and* drive).  For a human at the keyboard use
  ./client.sh $slice display wayland, which is better quality anyway."
    fi
    [ "$MODE" = visible ] || die "this slice is in '$MODE' display mode (./client.sh $slice display visible)"
    if docker exec -i "$CONTAINER" bash -lc 'pgrep -x x11vnc >/dev/null'; then
        info "x11vnc is running inside the container"
    else
        info "warning: x11vnc is not running - recreate with ./client.sh $slice display visible"
    fi
    printf 'vncviewer 127.0.0.1:%s\n' "$VNC_PORT"
    printf 'krdc vnc://127.0.0.1:%s\n' "$VNC_PORT"
    ;;

launch)
    shift || true
    portal="$PORTAL"; wait_s=150
    while [ $# -gt 0 ]; do
        case "$1" in
            --portal)  portal="${2:?}"; shift ;;
            --account) IFS=: read -r CLIENT_ACCOUNT_NAME CLIENT_ACCOUNT_PASS <<<"${2:?}"; shift ;;
            --wait)    wait_s="${2:?}"; shift ;;
            --no-wait) wait_s=0 ;;
            *) die "unknown option for launch: $1" ;;
        esac; shift
    done
    [ "$(state)" = "running" ] || { compose up -d client >/dev/null; sleep 3; }
    log "Launching the game client -> $portal"
    # In "sway" mode the container runs as root (dotoold/seatd/sway need /dev/uinput, the seat and the
    # input nodes) while the game must own its Wine prefix, so it is dropped back to CLIENT_UID here.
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
    addons_isolate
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
    mkdir -p "$EDIR"
    if [ "$MODE" = sway ]; then
        # grim speaks wlr-screencopy: the Wayland counterpart of `import -window root`, and the whole
        # output *is* the client (the game window is the only toplevel)
        cx 'grim -o HEADLESS-1 /tmp/shot.png'
    else
        # In "host" display mode the X display is the human's own desktop, so capture the game window
        # rather than the whole screen; in headless/VNC mode the display *is* the client.
        cx 'if [ -n "$(xdotool search --name "World of Warcraft" 2>/dev/null | head -1)" ]; then \
                xdotool search --name "World of Warcraft" | tail -1 | xargs -r -I{} import -window {} /tmp/shot.png; \
            else import -window root /tmp/shot.png; fi'
    fi
    out="$EDIR/$(date +%Y%m%d-%H%M%S)-$label.png"
    docker cp "$CONTAINER:/tmp/shot.png" "$out" >/dev/null
    printf '%s  (%s)\n' "$out" "$(identify -format '%wx%h %b' "$out" 2>/dev/null || echo 'size unknown')"
    ;;

record)
    shift || true
    secs=20; fps=15; force=0
    while [ $# -gt 0 ]; do case "$1" in --seconds) secs="${2:?}"; shift ;; --fps) fps="${2:?}"; shift ;; --force) force=1 ;; *) die "unknown option for record: $1" ;; esac; shift; done
    geometry_gate record "$force"
    mkdir -p "$EDIR"
    log "Recording ${secs}s of the client display at ${fps} fps"
    if [ "$MODE" = sway ]; then
        # wf-recorder is grim's recording sibling (wlr-screencopy + ffmpeg); it finalizes on SIGINT,
        # which is what `timeout -s INT` sends
        cx "timeout -s INT $secs wf-recorder -o HEADLESS-1 -f /tmp/rec.mp4 -c libx264 -r $fps >/tmp/wf-recorder.log 2>&1; echo recorded"
    else
        cx "ffmpeg -hide_banner -loglevel error -y -f x11grab -video_size $RES -framerate $fps -i :99 -t $secs \
            -c:v libx264 -preset veryfast -crf 28 -pix_fmt yuv420p /tmp/rec.mp4 && echo recorded"
    fi
    out="$EDIR/$(date +%Y%m%d-%H%M%S)-recording.mp4"
    docker cp "$CONTAINER:/tmp/rec.mp4" "$out" >/dev/null
    printf '%s  (%s)\n' "$out" "$(du -h "$out" | cut -f1)"
    ;;

key)
    shift || true
    host_input=0; kept=()
    for a in "$@"; do case "$a" in --host-input) host_input=1 ;; *) kept+=("$a") ;; esac; done
    set -- ${kept[@]+"${kept[@]}"}
    [ $# -gt 0 ] || die "usage: client.sh <slice> key [--host-input] <chord...>  (e.g. Return, 'alt+F4', space)"
    if [ "$MODE" = sway ]; then
        # dotool writes to a *kernel* uinput device, so its events reach every consumer of that
        # device - including the host's compositor, i.e. whatever window the user has focused
        # (measured 2026-09-30; the host here is KWin on seat0). The compositor-scoped alternatives
        # cannot stand in for keys: wine derives the scancode from the raw evdev keycode and wtype's
        # synthetic keymap renumbers them (skill://wow-client-slice). So the leak is *opt-in* rather
        # than implicit: --host-input, or CLIENT_ALLOW_HOST_INPUT=1 for automation. Prefer `click`
        # (wlrctl - compositor-scoped, no leak) and the X11 display mode for input-driven work.
        [ "$host_input" = 1 ] || [ "${CLIENT_ALLOW_HOST_INPUT:-0}" = 1 ] \
            || die "key refused in sway mode: dotool's uinput device is kernel-global, so these keystrokes also type into the HOST desktop (the user's focused window). Pass --host-input (or set CLIENT_ALLOW_HOST_INPUT=1) when that is intended - or use 'click' (wlrctl) / a client in the X11 display mode, whose xdotool path stays inside the container."
        [ "$host_input" = 1 ] && CLIENT_HOST_INPUT_OK=1
        for chord in "$@"; do
            case "$chord" in
                *+*) inject_chord "$chord" ;;
                *)   inject_key "$chord" ;;
            esac
        done
        echo "sent (sway, evdev keycodes through dotool -- HOST INPUT TOO): $*"
    else
        cx "DISPLAY=:99 xdotool key --delay 200 $(printf '%q ' "$@") && echo sent: $*"
    fi
    ;;

type)
    shift || true
    host_input=0; kept=()
    for a in "$@"; do case "$a" in --host-input) host_input=1 ;; *) kept+=("$a") ;; esac; done
    set -- ${kept[@]+"${kept[@]}"}
    [ $# -gt 0 ] || die "usage: client.sh <slice> type [--host-input] <text...>"
    text="$*"
    if [ "$MODE" = sway ]; then
        # same shape as the X11 path (open the chat box, type, send) but through dotool: wine ignores
        # the compositor's virtual keyboard (it renumbers keycodes, so wtype's keys arrive as the wrong
        # keys), and dotool types real evdev keycodes - through the *kernel* device, so the text also
        # reaches the host desktop while it runs. Opt-in for that reason (see `key`).
        [ "$host_input" = 1 ] || [ "${CLIENT_ALLOW_HOST_INPUT:-0}" = 1 ] \
            || die "type refused in sway mode: dotool's uinput device is kernel-global, so this text is also typed into the HOST desktop (the user's focused window). Pass --host-input (or set CLIENT_ALLOW_HOST_INPUT=1) when that is intended - or run the input-driven step on a client in the X11 display mode, whose xdotool path stays inside the container."
        [ "$host_input" = 1 ] && CLIENT_HOST_INPUT_OK=1
        dotool_do "key k:28"       # open the chat box (Return)
        sleep 0.3
        dotool_do "type $text"
        sleep 0.2
        dotool_do "key k:28"       # send
        echo typed
    else
        # typing into the game needs the chat box open: Enter, type, Enter
        cx "DISPLAY=:99 xdotool key --delay 200 Return; sleep 0.3; DISPLAY=:99 xdotool type --delay 25 $(printf '%q' "$text"); sleep 0.2; DISPLAY=:99 xdotool key Return; echo typed"
    fi
    ;;

click)
    shift || true
    [ $# -ge 2 ] || die "usage: client.sh <slice> click <x> <y> [--button N]"
    x="$1"; y="$2"; shift 2; button=1; force=0
    while [ $# -gt 0 ]; do case "$1" in --button) button="${2:?}"; shift ;; --force) force=1 ;; *) die "unknown option for click: $1" ;; esac; shift; done
    geometry_gate click "$force"
    if [ "$MODE" = sway ]; then
        # wlrctl's virtual pointer is *relative* and rootless, so the click homes to the top-left corner
        # first (`move -10000 -10000` clamps to 0,0) and then moves by the requested absolute
        # coordinates.  It is scoped to this compositor - unlike `dotool mouseto`/`click`, which write
        # to a kernel input device and whose events therefore reach the host's desktop too.
        case "$button" in 1) b=left ;; 2) b=middle ;; 3) b=right ;; *) die "sway click takes --button 1|2|3" ;; esac
        cx "wlrctl pointer move -10000 -10000; wlrctl pointer move $x $y; wlrctl pointer click $b && echo clicked $x,$y button $button"
    else
        cx "DISPLAY=:99 xdotool mousemove $x $y click $button && echo clicked $x,$y button $button"
    fi
    ;;

enter-world)
    shift || true
    wait_s=90; while [ $# -gt 0 ]; do case "$1" in --wait) wait_s="${2:?}"; shift ;; *) die "unknown option for enter-world: $1" ;; esac; shift; done
    log "Enter World"
    if [ "$MODE" = sway ]; then
        # Click first: `wlrctl` injects through the compositor's virtual pointer, so it stays inside
        # the container - the Return path goes through dotool's kernel device and types into the
        # HOST desktop as well, so it is the fallback and needs the opt-in.
        info "clicking the Enter World button (640,650) - wlrctl, compositor-scoped, no host input"
        cx "wlrctl pointer move -10000 -10000; wlrctl pointer move 640 650; wlrctl pointer click left"
        if ! wait_until 20 in_world; then
            if [ "${CLIENT_ALLOW_HOST_INPUT:-0}" = 1 ]; then
                info "the click did not enter the world - sending Return (CLIENT_ALLOW_HOST_INPUT=1: this also reaches the host desktop)"
                inject_key Return
            else
                info "the click did not enter the world. The key fallback would type into the HOST desktop, so it is refused;"
                info "either click in the window yourself, or re-run with CLIENT_ALLOW_HOST_INPUT=1 / './client.sh $slice key --host-input Return'."
            fi
        fi
    else
        cx 'DISPLAY=:99 xdotool key --delay 300 Return; echo sent Return'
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
            sv="$FILES/WTF/Account/${CLIENT_ACCOUNT_NAME%%@*}#1/SavedVariables/WowTestHarness.lua"
            svdir="$FILES/WTF/Account"
            before=0; [ -f "$sv" ] && before="$(stat -c %Y "$sv")"
            if [ "$MODE" = wayland ]; then
                log "World of Warcraft is on your screen: type  /wth dump  then  /reload  in the game"
                info "waiting up to 120 s for the SavedVariables file to change ..."
            elif [ "$MODE" = sway ]; then
                [ "${CLIENT_ALLOW_HOST_INPUT:-0}" = 1 ] \
                    || die "addon dump needs to type /wth dump and /reload; in sway mode that goes through dotool's kernel device and would type into the HOST desktop too. Re-run with CLIENT_ALLOW_HOST_INPUT=1, or use a client in the X11 display mode (its xdotool path stays in the container)."
                log "Asking the addon for a dump (/wth dump) and reloading the UI (through dotool - HOST INPUT TOO)"
                dotool_do "key k:28" "type /wth dump" "key k:28" >/dev/null 2>&1 || true
                sleep 0.5
                dotool_do "type /reload" "key k:28" >/dev/null 2>&1 || true
            else
                log "Asking the addon for a dump (/wth dump) and reloading the UI"
                cx 'DISPLAY=:99 xdotool key --delay 200 Return; sleep 0.4; DISPLAY=:99 xdotool type --delay 25 "/wth dump"; sleep 0.2; DISPLAY=:99 xdotool key Return; sleep 0.5; DISPLAY=:99 xdotool type --delay 25 "/reload"; sleep 0.2; DISPLAY=:99 xdotool key Return; echo asked' >/dev/null 2>&1 || true
            fi
            for i in $(seq 1 120); do
                [ -f "$sv" ] && [ "$(stat -c %Y "$sv")" != "$before" ] && break
                sv="$(ls -t "$svdir"/*/SavedVariables/WowTestHarness.lua 2>/dev/null | head -1 || true)"
                [ -n "$sv" ] && [ -f "$sv" ] && [ "$(stat -c %Y "$sv")" != "$before" ] && break
                sleep 1
            done
            [ -f "$sv" ] || die "no WowTestHarness.lua under $svdir (is the addon enabled and the client in world?)"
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
    # 26 one-pixel cells at the client window's top-left - and decode it into JSON.  The box comes
    # from the decoder's own geometry (`read-state.py --box`), so the Lua encoder, the crop and the
    # Python decoder share one definition instead of three; the same geometry gate `shot` uses
    # applies, because a decorated window shifts the bar down by the caption's height.
    shift || true
    force=0; raw=0
    while [ $# -gt 0 ]; do case "$1" in --force) force=1 ;; --raw) raw=1 ;; *) die "unknown option for read: $1" ;; esac; shift; done
    geometry_gate read "$force"
    decoder="$ROOT/tools/client-testing/read-state.py"
    [ -f "$decoder" ] || die "no decoder at $decoder"
    out="${TMPDIR:-/tmp}/wth-bar-$$.ppm"
    if [ "$MODE" = sway ]; then
        box="$(python3 "$decoder" --box)"
        # `-o` and `-g` do NOT combine: grim 1.10.1 ignores `-g` when `-o` is given, so the
        # `-o HEADLESS-1 -g '0,0 26x1'` form this verb shipped with captured the whole 1280x720
        # screen (measured 2026-09-30, slice bar243). The box alone selects the region; the output
        # follows the region.
        cx "grim -g '$box' -t ppm /tmp/bar.ppm && echo captured"
    else
        box="$(python3 "$decoder" --box im)"
        cx "import -window root -crop '$box' +repage ppm:/tmp/bar.ppm && echo captured"
    fi
    docker cp "$CONTAINER:/tmp/bar.ppm" "$out" >/dev/null 2>&1 \
        || die "no /tmp/bar.ppm in the container - the capture failed (is the client in world?)"
    if [ "$raw" = 1 ]; then
        printf '%s\n' "$out"
    else
        python3 "$decoder" --from "$out" || true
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
        printf '## server side\n\n- server log:   ./stack.sh logs %s  (or stacks/%s/logs/worldserver/Server.log)\n' "$slice" "$slice"
        printf -- '- bot/finder state: ./stack.sh db %s "SELECT * FROM lfg_data"\n' "$slice"
        printf -- '- the byte the server sent: grep "SMSG_LFG_PROPOSAL_UPDATE" stacks/%s/logs/worldserver/Server.log\n' "$slice"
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
