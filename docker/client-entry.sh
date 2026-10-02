#!/usr/bin/env bash
# Entrypoint of the game-client container: bring up the display the chosen mode needs, then exec
# whatever the caller asked for (`sleep infinity` when the client is driven with `docker exec`).
#
# There is no X server and no Xvfb anywhere in this image or container.  The two display modes are:
#   * `wayland` (CLIENT_WAYLAND=1) - the client presents into the *host's* compositor through the
#     socket stacks/compose.client-wayland.yml binds in; the human plays it directly;
#   * `sway` (CLIENT_SWAY=1) - a *container-local*, X-free compositor running the headless backend
#     only; this is the agent's mode (grim/wf-recorder pixels, client-inputd/keyinject input).
#
# One trap, measured on this stack and still true:
#   * never pipe into `head`/`grep -q` under `set -o pipefail` - the reader exits early, the writer
#     takes SIGPIPE and the pipeline reports 141, which kills this container (the same failure mode
#     stack.sh documents for its boot-line gate).  The readiness waits below use `grep -q` on a *file*
#     argument, never on a pipe.
set -euo pipefail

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

# "sway" display mode: no X server, no Xwayland, no Xvfb - a *container-local* compositor running the
# headless backend ONLY.  The client renders through wine's winewayland.drv into it; the agent
# captures with `grim`/`wf-recorder` and injects with `client-inputd` (one persistent virtual keyboard
# + one persistent virtual pointer, which is what *holds* the seat's capabilities) and `keyinject`
# (keys, a real evdev/pc105 keymap over zwp_virtual_keyboard_v1).  Nothing of the host's input path is
# involved, and this is measured, not assumed (2026-09-28/10-01, slices `virtseat`/`clickseat`; see
# docs/client-input-isolation.md for the runs and docs/dev-stacks.md -> Client slice):
#
#   * WLR_BACKENDS=headless only - no libinput backend.  There is then no seat provider at all (no
#     seatd, no logind, no VT), nothing holds an /dev/input node, `swaymsg -t get_inputs` is [],
#     `fuser -v /dev/input/event*` is empty and `get_seats` reports capabilities 0 - and the client
#     still renders.  So the container needs no /dev/input, no /run/udev, no device cgroup rule, no
#     `input` group, no seatd and no uinput device.
#   * the seat's input is winewayland's own switch: `wl_seat_handle_capabilities`
#     (dlls/winewayland.drv/wayland.c) binds wl_keyboard/wl_pointer from the capability *bit* alone
#     and, when the bit disappears, tears the object down for good.  A per-invocation injector
#     (wlrctl, wtype) therefore cannot bring input back - by the time its device exists wine has
#     already dropped its object and never re-binds.  `client-inputd` holds one persistent
#     zwp_virtual_keyboard_v1 and one persistent zwlr_virtual_pointer_v1 for the whole session, so
#     the seat reports capabilities 3 and injection reaches the game: Return entered the world, and a
#     held button plus a motion from the same pointer rotates the camera (12.49%/15.40% of pixels
#     changed against a 0.43-0.61% ambient floor; the same motion with no button held changes 0.82%),
#     behaviourally identical to the old libinput-present state (12.47%).  `keyinject` stays
#     per-invocation by design and only needs the capability client-inputd holds.
#   * the GPU renderer is the one host capability this mode does need: with wlroots' pixman fallback
#     the client cannot present at all.  See the GBM_BACKENDS_PATH note below.
if [ "${CLIENT_SWAY:-0}" = "1" ]; then
    export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/state/xdg}"
    mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
    rm -f "$XDG_RUNTIME_DIR"/wayland-1* "$XDG_RUNTIME_DIR"/sway-ipc.* 2>/dev/null || true

    echo "[client-entry] sway (headless backend only: no libinput, no seat provider, no X server)"
    CFG=/etc/sway/config
    [ -f "$CFG" ] || { echo "[client-entry] ERROR: no sway config at $CFG (etc/sway/config, mounted by" >&2
                       echo "[client-entry]        stacks/compose.client-sway.yml)" >&2
                       exit 1; }
    # The output mode and the game window's pinned size follow CLIENT_RESOLUTION - the same value the
    # client's Config.wtf carries as gxResolution, the size the agent's absolute clicks assume, and
    # (below) the extent client-inputd measures its absolute pointer positions against.  The mounted
    # config is read-only, so the two lines that carry it are rewritten into a copy.
    RES="${CLIENT_RESOLUTION:-1280x720}"
    EXT_X="${RES%x*}"; EXT_Y="${RES#*x}"
    {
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
    }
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
      WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=1 \
      WLR_RENDERER=vulkan WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128 \
      sway --unsupported-gpu -c "$CFG" > /state/sway.log 2>&1 ) &
    for _ in $(seq 1 100); do ls "$XDG_RUNTIME_DIR"/sway-ipc.* >/dev/null 2>&1 && break; sleep 0.2; done
    if ls "$XDG_RUNTIME_DIR"/sway-ipc.* >/dev/null 2>&1; then
        echo "[client-entry] sway up (wayland-1, $(wc -l < /state/sway.log) log lines)"
    else
        echo "[client-entry] ERROR: sway did not start - see /state/sway.log" >&2
        tail -5 /state/sway.log >&2 || true
        exit 1
    fi

    # The seat's capabilities have to be *held* for the whole session (winewayland never re-binds the
    # input objects), so this daemon runs as long as the container does.  It creates /state/input.fifo
    # (bind-mounted back to the slice's client-state dir, so the host can write click sequences into it
    # without a `docker exec`) and prints one `ready` line once both devices exist; the extents are the
    # output size, which absolute pointer positions are measured against.
    echo "[client-entry] client-inputd (holds the seat's keyboard+pointer capabilities for the session)"
    rm -f /state/input.fifo
    client-inputd /state/input.fifo "$EXT_X" "$EXT_Y" > /state/inputd.log 2>&1 &
    for _ in $(seq 1 100); do grep -q '^ready' /state/inputd.log 2>/dev/null && break; sleep 0.1; done
    if grep -q '^ready' /state/inputd.log 2>/dev/null; then
        echo "[client-entry] input up: client-inputd ready on ${EXT_X}x${EXT_Y} (/state/input.fifo)"
    else
        echo "[client-entry] ERROR: client-inputd did not report ready - see /state/inputd.log" >&2
        tail -5 /state/inputd.log >&2 || true
        exit 1
    fi
    if [ "$#" -eq 0 ]; then exec sleep infinity; fi
    exec "$@"
fi

# Neither display mode was asked for: this image has no third path (the Xvfb one is gone), so fail
# loudly instead of exec'ing a client with no compositor at all.
echo "[client-entry] ERROR: set CLIENT_WAYLAND=1 (the host's compositor) or CLIENT_SWAY=1 (container-local," >&2
echo "[client-entry]        X-free).  These are set by stacks/compose.client-wayland.yml / -sway.yml." >&2
exit 1
