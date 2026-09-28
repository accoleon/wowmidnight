#!/usr/bin/env bash
#
# client.sh - drive the headless game client of a slice stack (roadmap item 58, the "client slice").
# See docs/dev-stacks.md -> "Client slice" for the whole picture, and `./stack.sh new <name>
# --with-client` to create a stack that has one.
#
#   ./client.sh <slice> status
#   ./client.sh <slice> up | down | restart
#   ./client.sh <slice> launch [--portal HOST] [--account EMAIL:PASS] [--wait SECS] [--no-wait]
#   ./client.sh <slice> shot  [--name LABEL]
#   ./client.sh <slice> record [--seconds N] [--fps N]
#   ./client.sh <slice> key <chord...>
#   ./client.sh <slice> type <text...>
#   ./client.sh <slice> click <x> <y> [--button N]
#   ./client.sh <slice> enter-world [--wait SECS]
#   ./client.sh <slice> logs [--which aurora|connection|general|client|launcher|all] [--grep RE] [--lines N]
#   ./client.sh <slice> addon install | dump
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
MODE="${CLIENT_DISPLAY_MODE:-headless}"          # headless | visible | host | wayland (stack.sh --client-display)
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

# Everything inside the container runs as this host user, and `docker exec` does not inherit the
# service's run-time environment - so HOME/XDG_RUNTIME_DIR/WINEPREFIX have to be passed every time.
cx() { docker exec -i -e HOME=/state/home -e DISPLAY=:99 -e XDG_RUNTIME_DIR=/state/xdg \
          -e WINEPREFIX=/prefix/pfx -e WINEDEBUG=-all "$CONTAINER" bash -lc "$*"; }

wtf_set() { # wtf_set <KEY> <VALUE> - exactly one line per key
    local f="$FILES/WTF/Config.wtf" k="$1" v="$2"
    /usr/bin/sed -i -E "/^SET ${k} /d" "$f"
    printf 'SET %s "%s"\n' "$k" "$v" >> "$f"
}

state() { docker inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null || echo missing; }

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
processes() { cx 'ps -e -o comm= | grep -iE "^(Wow|Burralis|wineserver|Xvfb)" | sort -u | tr "\n" " "'; }

# --- readiness ---------------------------------------------------------------------------------
# The client's own Logs/*.log are NOT usable for this: it flushes most of them only at exit (only
# gx.log/Hotfix.log/cpu.log are written while it runs). Measured 2026-09-28: a client sitting at the
# slice's character select - holding live sockets to 1119/8181/8185 - had 0-byte
# Aurora.log/General.log/Client.log, which is exactly what made the first version of this script
# report "did not reach character select" for a client that had. Readiness therefore comes from the
# sockets the client holds, from the servers' logs, and from the DB - all of which do flush.
sockets() {
    cx 'ss -tnp 2>/dev/null | grep Wow.exe | grep -oE ":(1119|8181|8185)" | sort -u | tr -d ":" | tr "\n" " "'
}
world_socket() { cx 'ss -tnp 2>/dev/null | grep Wow.exe | grep -c ":8185" 2>/dev/null || true'; }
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
    shot|record|key|type|click|enter-world) require_observable_mode "$1" ;;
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
            headless) info "agent-only: screenshots and input come from ./client.sh; to play it yourself: ./client.sh $slice display wayland" ;;
        esac
        exit 0
    fi
    new="$1"; shift || true
    case "$new" in headless|visible|host|wayland) ;; *) die "display must be headless|visible|host|wayland" ;; esac
    if [ "$new" = host ] && [ ! -r "${CLIENT_XAUTHORITY:-/nonexistent}" ]; then
        info "warning: X cookie ${CLIENT_XAUTHORITY:-unset} is not readable - host mode needs it (set XAUTHORITY and retry)"
    fi
    if [ "$new" = wayland ] && [ ! -S "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0}" ]; then
        die "no Wayland socket at ${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0} - is this shell in the Wayland session?"
    fi
    log "Switching display mode: $MODE -> $new (this recreates the stack's game containers)"
    for k in CLIENT_DISPLAY_MODE CLIENT_VNC_PORT CLIENT_DISPLAY_TARGET CLIENT_XAUTHORITY \
             WAYLAND_DISPLAY_NAME CLIENT_WAYLAND_SOCKET; do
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
    wtf_set portal "$portal"
    printf '%s\n%s\n' "$CLIENT_ACCOUNT_NAME" "$CLIENT_ACCOUNT_PASS" > "$FILES/login.txt"
    mkdir -p "$EDIR"
    rm -f "$LOGS"/*.log "$LOGS"/*.log.old           # a stale log must not satisfy the readiness wait
    cx "cd /game/_retail_ && nohup /usr/share/steam/compatibilitytools.d/proton-cachyos-slr/files/bin/wine \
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
    label=client; while [ $# -gt 0 ]; do case "$1" in --name) label="${2:?}"; shift ;; *) die "unknown option for shot: $1" ;; esac; shift; done
    mkdir -p "$EDIR"
    # In "host" display mode the X display is the human's own desktop, so capture the game window
    # rather than the whole screen; in headless/VNC mode the display *is* the client.
    cx 'if [ -n "$(xdotool search --name "World of Warcraft" 2>/dev/null | head -1)" ]; then \
            xdotool search --name "World of Warcraft" | tail -1 | xargs -r -I{} import -window {} /tmp/shot.png; \
        else import -window root /tmp/shot.png; fi'
    out="$EDIR/$(date +%Y%m%d-%H%M%S)-$label.png"
    docker cp "$CONTAINER:/tmp/shot.png" "$out" >/dev/null
    printf '%s  (%s)\n' "$out" "$(identify -format '%wx%h %b' "$out" 2>/dev/null || echo 'size unknown')"
    ;;

record)
    shift || true
    secs=20; fps=15
    while [ $# -gt 0 ]; do case "$1" in --seconds) secs="${2:?}"; shift ;; --fps) fps="${2:?}"; shift ;; *) die "unknown option for record: $1" ;; esac; shift; done
    mkdir -p "$EDIR"
    log "Recording ${secs}s of the client display at ${fps} fps"
    cx "ffmpeg -hide_banner -loglevel error -y -f x11grab -video_size $RES -framerate $fps -i :99 -t $secs \
        -c:v libx264 -preset veryfast -crf 28 -pix_fmt yuv420p /tmp/rec.mp4 && echo recorded"
    out="$EDIR/$(date +%Y%m%d-%H%M%S)-recording.mp4"
    docker cp "$CONTAINER:/tmp/rec.mp4" "$out" >/dev/null
    printf '%s  (%s)\n' "$out" "$(du -h "$out" | cut -f1)"
    ;;

key)
    shift || true
    [ $# -gt 0 ] || die "usage: client.sh <slice> key <chord...>  (e.g. Return, 'alt+F4', space)"
    cx "DISPLAY=:99 xdotool key --delay 200 $(printf '%q ' "$@") && echo sent: $*"
    ;;

type)
    shift || true
    [ $# -gt 0 ] || die "usage: client.sh <slice> type <text...>"
    text="$*"
    # typing into the game needs the chat box open: Enter, type, Enter
    cx "DISPLAY=:99 xdotool key --delay 200 Return; sleep 0.3; DISPLAY=:99 xdotool type --delay 25 $(printf '%q' "$text"); sleep 0.2; DISPLAY=:99 xdotool key Return; echo typed"
    ;;

click)
    shift || true
    [ $# -ge 2 ] || die "usage: client.sh <slice> click <x> <y> [--button N]"
    x="$1"; y="$2"; shift 2; button=1
    while [ $# -gt 0 ]; do case "$1" in --button) button="${2:?}"; shift ;; *) die "unknown option for click: $1" ;; esac; shift; done
    cx "DISPLAY=:99 xdotool mousemove $x $y click $button && echo clicked $x,$y button $button"
    ;;

enter-world)
    shift || true
    wait_s=90; while [ $# -gt 0 ]; do case "$1" in --wait) wait_s="${2:?}"; shift ;; *) die "unknown option for enter-world: $1" ;; esac; shift; done
    log "Enter World"
    cx 'DISPLAY=:99 xdotool key --delay 300 Return; echo sent Return'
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
