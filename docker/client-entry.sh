#!/usr/bin/env bash
# Entrypoint of the headless game-client container: bring up Xvfb on $DISPLAY, then exec whatever
# the caller asked for (`sleep infinity` when the client is driven with `docker exec`).
#
# Two traps, both measured on this stack:
#   * never pipe into `head`/`grep -q` under `set -o pipefail` - the reader exits early, the writer
#     takes SIGPIPE and the pipeline reports 141, which kills this container (the same failure mode
#     stack.sh documents for its boot-line gate);
#   * a previous run leaves /tmp/.X99-lock in the container's writable layer, and Xvfb then refuses
#     to start with "Server is already active for display 99" - so a plain `docker restart` of a
#     client container would exit immediately. Clear the stale lock/socket first.
set -euo pipefail
: "${DISPLAY:=:99}"
export DISPLAY
W="${XVFB_W:-1280x720}"
D="${XVFB_D:-24}"
NUM="${DISPLAY#:}"; NUM="${NUM%%.*}"

# "wayland" display mode: no X server in this container at all - the client presents straight into the
# host compositor through /state/xdg/<WAYLAND_DISPLAY> (bound in by stacks/compose.client-wayland.yml).
if [ "${CLIENT_WAYLAND:-0}" = "1" ]; then
    sock="${XDG_RUNTIME_DIR:-/state/xdg}/${WAYLAND_DISPLAY:-wayland-0}"
    if [ -S "$sock" ]; then
        echo "[client-entry] wayland: $WAYLAND_DISPLAY (${XDG_RUNTIME_DIR:-/state/xdg}), no X server"
    else
        echo "[client-entry] ERROR: no Wayland socket at $sock" >&2
        echo "[client-entry]        (the host must be on a Wayland session and the socket bind-mounted)" >&2
        exit 1
    fi
    if [ "$#" -eq 0 ]; then exec sleep infinity; fi
    exec "$@"
fi

if ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    rm -f "/tmp/.X${NUM}-lock" "/tmp/.X11-unix/X${NUM}" 2>/dev/null || true
    mkdir -p /tmp/.X11-unix 2>/dev/null || true
    echo "[client-entry] starting Xvfb $DISPLAY ${W}x${D}"
    Xvfb "$DISPLAY" -screen 0 "${W}x${D}" -nolisten tcp -ac +extension GLX +render -noreset &
    for _ in $(seq 1 50); do
        xdpyinfo -display "$DISPLAY" >/dev/null 2>&1 && break
        sleep 0.2
    done
fi
if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    echo "[client-entry] display $DISPLAY ready (${W}x${D})"
else
    echo "[client-entry] ERROR: display $DISPLAY not reachable" >&2
    exit 1
fi

# "visible" display mode: expose the same display over VNC, so a human can watch and *drive* the
# client while the agent keeps screenshotting/scripting the identical screen. Binds inside the
# container; the slice publishes it to 127.0.0.1 only (see stacks/compose.client-vnc.yml).
if [ "${CLIENT_VNC:-0}" = "1" ]; then
    echo "[client-entry] x11vnc on $DISPLAY (rfbport ${CLIENT_VNC_PORT:-5900})"
    x11vnc -display "$DISPLAY" -rfbport "${CLIENT_VNC_PORT:-5900}" -forever -shared -nopw \
        -quiet -bg -o /tmp/x11vnc.log >/dev/null 2>&1 || \
        echo "[client-entry] warning: x11vnc did not start (see /tmp/x11vnc.log)" >&2
fi

if [ "$#" -eq 0 ]; then exec sleep infinity; fi
exec "$@"
