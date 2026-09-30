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

# "sway" display mode: no X server, no Xwayland - a *container-local* headless compositor.  The
# client renders through wine's winewayland.drv into it; the agent captures with `grim` and injects
# with `wlrctl` (virtual pointer) / `wtype` (virtual keyboard) or `dotool`.  Three things have to
# start in this order, and each of them is the reason a whole class of "the client ignores input"
# symptoms exists (docs/dev-stacks.md -> Client slice, with the measurements):
#   1. dotoold - its *persistent* uinput keyboard+pointer is what puts a device on the seat before the
#      client starts; winewayland binds the seat's input only if something is there.  dotoold is just
#      `dotool` reading a FIFO, and dotoolc writes actions into it (DOTOOL_PIPE, below).
#   2. seatd with SEATD_VTBOUND=0 - the seat provider libseat needs.  Without a session wlroots never
#      creates its libinput backend at all (logind is absent in a container, and plain seatd wants a
#      VT the container has not got: "Could not open tty0 to update VT").  libseat looks for the
#      socket at $XDG_RUNTIME_DIR/seatd.sock first, Debian's seatd serves /run/seatd.sock.
#   3. sway - GPU-backed (GBM_BACKEND=nvidia-drm + the GBM backend mounted on Mesa's search path),
#      headless + libinput.  umask 000 so the game's uid can connect to the compositor's socket.
if [ "${CLIENT_SWAY:-0}" = "1" ]; then
    export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/state/xdg}"
    export DOTOOL_PIPE="${DOTOOL_PIPE:-$XDG_RUNTIME_DIR/dotool-pipe}"
    export LIBSEAT_BACKEND=seatd SEATD_SOCK=/run/seatd.sock
    mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
    rm -f "$XDG_RUNTIME_DIR"/wayland-1* "$XDG_RUNTIME_DIR"/sway-ipc.* "$DOTOOL_PIPE" 2>/dev/null || true
    : > /state/dotoold.log

    echo "[client-entry] dotoold (persistent uinput device for the seat, FIFO $DOTOOL_PIPE)"
    DOTOOL_KEYBOARD_NAME="${DOTOOL_KEYBOARD_NAME:-dotool virtual keyboard}" \
        dotoold >> /state/dotoold.log 2>&1 &
    for _ in $(seq 1 50); do [ -p "$DOTOOL_PIPE" ] && break; sleep 0.2; done
    if [ -p "$DOTOOL_PIPE" ]; then
        chmod 0666 "$DOTOOL_PIPE" 2>/dev/null || true   # dotoolc may run as another uid
    else
        echo "[client-entry] warning: no dotoold pipe (see /state/dotoold.log)" >&2
    fi

    echo "[client-entry] seatd (SEATD_VTBOUND=0: no VT in a container)"
    SEATD_VTBOUND=0 seatd -u root -g root > /state/seatd.log 2>&1 &
    for _ in $(seq 1 50); do [ -S /run/seatd.sock ] && break; sleep 0.2; done

    echo "[client-entry] sway (headless + libinput, GPU-backed, no X server)"
    CFG=/etc/sway/config.headless
    [ -f "$CFG" ] || CFG=/dev/null
    # The output mode and the game window's pinned size follow CLIENT_RESOLUTION - the same value the
    # client's Config.wtf carries as gxResolution and the size the agent's absolute clicks assume.  The
    # mounted config is read-only, so the two lines that carry it are rewritten into a copy; a rendered
    # config that sway rejects falls back to the mounted one with a warning rather than leaving the
    # container with no compositor at all.
    RES="${CLIENT_RESOLUTION:-1280x720}"
    if [ -f "$CFG" ]; then
        RENDERED=/state/sway.conf
        sed -E -e "s|^set \$res .*|set \$res ${RES}|" \
               -e "s|^output HEADLESS-1 .*|output HEADLESS-1 mode ${RES}@60Hz position 0 0|" \
               "$CFG" > "$RENDERED"
        # A deterministic two-line rewrite, so check that it *landed* rather than validating the whole
        # config: `sway -C` needs a backend here and, worse, a fallback would silently restore the
        # mounted config and leave the pinning inert - looking installed while doing nothing, which is
        # the class of failure this change exists to remove.  Fail loudly instead: a container whose
        # output size disagrees with CLIENT_RESOLUTION must not run a client that lies about
        # coordinates.
        if grep -qx "set \$res ${RES}" "$RENDERED" \
           && grep -qx "output HEADLESS-1 mode ${RES}@60Hz position 0 0" "$RENDERED"; then
            CFG="$RENDERED"
            echo "[client-entry] sway output and the game window pinned to ${RES} (borderless)"
        else
            echo "[client-entry] ERROR: could not render ${RES} into the sway config from ${CFG}" >&2
            echo "[client-entry] ERROR: refusing to start with an output size that is not CLIENT_RESOLUTION" >&2
            exit 1
        fi
    fi
    # The GPU renderer needs Mesa's libgbm to find the NVIDIA GBM backend.  Mesa consults only
    # GBM_BACKENDS_PATH (it *replaces* the compiled-in $libdir/gbm), and the container runtime installs
    # nvidia-drm_gbm.so relative to the directory it mounted libnvidia-allocator from - the *host's*
    # library directory (/usr/lib/gbm on Arch), which is not where Debian's libgbm looks
    # (/usr/lib/x86_64-linux-gnu/gbm).  Listing both fixes it without a single mount, so nothing has to
    # be bound over Mesa's own read-only mount point (measured: without this the compositor falls back
    # to pixman, and a software renderer cannot present the client at all - see docs/dev-stacks.md).
    GBM_PATH="/usr/lib/x86_64-linux-gnu/gbm:/usr/lib/gbm:/usr/lib64/gbm"
    if ! find /usr/lib/x86_64-linux-gnu/gbm /usr/lib/gbm /usr/lib64/gbm -name 'nvidia-drm_gbm.so' \
            -print -quit 2>/dev/null | grep -q .; then
        echo "[client-entry] warning: no nvidia-drm_gbm.so in $GBM_PATH - wlroots will fall back to a\
 software renderer and the client will not be able to present (is the container runtime passing the\
 driver through? NVIDIA_DRIVER_CAPABILITIES=all)" >&2
    fi
    ( umask 000
      GBM_BACKENDS_PATH="$GBM_PATH" GBM_BACKEND=nvidia-drm WLR_DRM_NO_MODIFIERS=1 \
      WLR_BACKENDS=headless,libinput WLR_HEADLESS_OUTPUTS=1 \
      WLR_RENDERER=vulkan WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128 \
      sway --unsupported-gpu -c "$CFG" > /state/sway.log 2>&1 ) &
    for _ in $(seq 1 100); do ls "$XDG_RUNTIME_DIR"/sway-ipc.* >/dev/null 2>&1 && break; sleep 0.2; done
    if ls "$XDG_RUNTIME_DIR"/sway-ipc.* >/dev/null 2>&1; then
        echo "[client-entry] sway up (wayland-1, $(wc -l < /state/sway.log) log lines)"
    else
        echo "[client-entry] ERROR: sway did not start - see /state/sway.log" >&2
        tail -5 /state/sway.log >&2 || true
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
