#!/usr/bin/env bash
# Entrypoint of the game-client container: bring up the display, then exec whatever the caller asked
# for (`sleep infinity` when the client is driven with `docker exec`).
#
# The default mode is the *container-local* one, and there is no X server / Xvfb anywhere in this
# image or container: a sway running the **headless backend only** (`WLR_BACKENDS=headless`).  The
# client is then invisible by design - there is no window anywhere and no host compositor is
# involved, and a `grim`/`wf-recorder` capture is how anything is seen.  Input arrives from
# `client-inputd` (one persistent virtual keyboard + one persistent virtual pointer, which is what
# *holds* the seat's keyboard/pointer capabilities for the session; it also serves /state/input.fifo
# for absolute pointer motion and buttons) and `keyinject` (the keys, a real evdev/pc105 keymap over
# zwp_virtual_keyboard_v1), so no /dev/input, no /run/udev, no uinput, no `input` group, no seatd and
# no XWayland is involved (measured in slices `virtseat`/`clickseat`; see
# docs/client-input-isolation.md).
#
# The opt-in second mode (`CLIENT_WAYLAND=1`, set by stacks/compose.client-wayland.yml from the
# slice's .env, written by `./client.sh <slice> display wayland`) starts **no compositor at all**:
# the game presents straight into the HOST's compositor through the socket that file binds into
# $XDG_RUNTIME_DIR.  That is the human's mode (best quality, no compositor hop); no client-inputd and
# no grim/wf-recorder are involved, and there is nothing here to capture.  The bound socket is
# required - this fails loudly rather than starting a client that cannot present.
#
# In the default (sway) mode it is one socket, one name: the compositor's own `wayland-1`, which is
# also the display the game, grim, wf-recorder, keyinject and client-inputd are told to use
# (`WAYLAND_DISPLAY` in stacks/compose.client-sway.yml and client.sh).  There is then no host socket
# and nothing to discover.
#
# One trap, measured on this stack and still true:
#   * never pipe into `head`/`grep -q` under `set -o pipefail` - the reader exits early, the writer
#     takes SIGPIPE and the pipeline reports 141, which kills this container (the same failure mode
#     stack.sh documents for its boot-line gate).  The readiness waits below use `grep -q` on a *file*
#     argument, never on a pipe.
set -euo pipefail

# "wayland" display mode (opt-in): no compositor in this container at all - the client presents
# straight into the HOST compositor through $XDG_RUNTIME_DIR/$WAYLAND_DISPLAY (bound in by
# stacks/compose.client-wayland.yml; client.sh writes WAYLAND_DISPLAY_NAME/CLIENT_WAYLAND_SOCKET into
# the slice's .env).  Fail loudly when the bound socket is absent, so a client that cannot present is
# never started.  This branch is skipped entirely in the default mode, whose path below is unchanged.
if [ "${CLIENT_WAYLAND:-0}" = "1" ]; then
    sock="${XDG_RUNTIME_DIR:-/state/xdg}/${WAYLAND_DISPLAY:-wayland-0}"
    if [ -S "$sock" ]; then
        echo "[client-entry] wayland: $WAYLAND_DISPLAY (${XDG_RUNTIME_DIR:-/state/xdg}), no X server, no container compositor"
    else
        echo "[client-entry] ERROR: no Wayland socket at $sock" >&2
        echo "[client-entry]        (the host must be on a Wayland session, and the socket bind-mounted" >&2
        echo "[client-entry]         by stacks/compose.client-wayland.yml - run ./client.sh <slice> display wayland)" >&2
        exit 1
    fi
    if [ "$#" -eq 0 ]; then exec sleep infinity; fi
    exec "$@"
fi

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/state/xdg}"
mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
GAME_DISPLAY=wayland-1

# CLIENT_RESOLUTION is the client area the whole toolchain agrees on: the game's Config.wtf
# gxResolution, the headless output's mode, the pinned window size, and what the geometry gate on the
# host expects.  An unusable value stops at the render check below rather than producing a client
# whose coordinates lie.
RES="${CLIENT_RESOLUTION:-1280x720}"
# The extent client-inputd measures absolute pointer positions against - the same output size the
# config's two $res lines are rewritten to below.
EXT_X="${RES%x*}"; EXT_Y="${RES#*x}"

echo "[client-entry] headless sway (WLR_BACKENDS=headless): no libinput, no seat provider, no X server, no window"
CFG=/etc/sway/config
[ -f "$CFG" ] || { echo "[client-entry] ERROR: no sway config at $CFG (etc/sway/config, mounted by" >&2
                   echo "[client-entry]        stacks/compose.client-sway.yml)" >&2
                   exit 1; }

# The output mode and the game window's pinned size follow CLIENT_RESOLUTION - the same value the
# client's Config.wtf carries as gxResolution, and the size the geometry gate checks.  The mounted
# config is read-only, so the two lines that carry it are rewritten into a copy.
RENDERED=/state/sway.conf
sed -E -e "s|^set [$]res .*|set \$res ${RES}|" \
       -e "s|^output HEADLESS-1 .*|output HEADLESS-1 mode ${RES}@60Hz position 0 0|" \
       "$CFG" > "$RENDERED"
# A deterministic two-line rewrite, so check that it *landed* rather than validating the whole
# config: `sway -C` needs a backend here and, worse, a fallback would silently restore the mounted
# config and leave the pinning inert - looking installed while doing nothing, which is the class of
# failure this change exists to remove.  Fail loudly instead: a container whose output size disagrees
# with CLIENT_RESOLUTION must not run a client that lies about coordinates.
if grep -qx "set \$res ${RES}" "$RENDERED" \
   && grep -qx "output HEADLESS-1 mode ${RES}@60Hz position 0 0" "$RENDERED"; then
    CFG="$RENDERED"
    echo "[client-entry] sway output and the game window pinned to ${RES} (borderless)"
else
    echo "[client-entry] ERROR: could not render ${RES} into the sway config from ${CFG}" >&2
    echo "[client-entry] ERROR: refusing to start with an output size that is not CLIENT_RESOLUTION" >&2
    exit 1
fi

# The GPU renderer is the one host capability this mode needs: with wlroots' pixman fallback the
# client cannot present at all.  Mesa's libgbm honours only GBM_BACKENDS_PATH (it *replaces* the
# compiled-in $libdir/gbm), and the container runtime installs nvidia-drm_gbm.so relative to the
# directory it mounted libnvidia-allocator from - the *host's* library directory (/usr/lib/gbm on
# Arch), which is not where Debian's libgbm looks (/usr/lib/x86_64-linux-gnu/gbm).  Listing both
# fixes it without a single mount, so nothing has to be bound over Mesa's own read-only mount point
# (measured: without this the compositor falls back to pixman and a software renderer cannot present
# the client at all - see docs/dev-stacks.md).
GBM_PATH="/usr/lib/x86_64-linux-gnu/gbm:/usr/lib/gbm:/usr/lib64/gbm"
if ! find /usr/lib/x86_64-linux-gnu/gbm /usr/lib/gbm /usr/lib64/gbm -name 'nvidia-drm_gbm.so' \
        -print -quit 2>/dev/null | grep -q .; then
    echo "[client-entry] warning: no nvidia-drm_gbm.so in $GBM_PATH - wlroots will fall back to a\
 software renderer and the client will not be able to present (is the container runtime passing the\
 driver through? NVIDIA_DRIVER_CAPABILITIES=all)" >&2
fi

# Stale sockets and sway IPC files from an earlier container survive in the bind-mounted runtime dir;
# clear them, so the compositor takes its own name (wayland-1) deterministically.
rm -f "$XDG_RUNTIME_DIR/$GAME_DISPLAY"* "$XDG_RUNTIME_DIR"/sway-ipc.* 2>/dev/null || true

# sway names its own socket after WAYLAND_DISPLAY, so the compositor and every client agree on
# `wayland-1` without any discovery: no libinput backend, no seat provider, no X server.
( umask 000
  WAYLAND_DISPLAY="$GAME_DISPLAY" \
  GBM_BACKENDS_PATH="$GBM_PATH" GBM_BACKEND=nvidia-drm WLR_DRM_NO_MODIFIERS=1 \
  WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=1 \
  WLR_RENDERER=vulkan WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128 \
  sway --unsupported-gpu -c "$CFG" > /state/sway.log 2>&1 ) &

# sway is up once its own socket and its IPC socket exist: every capture, keyinject run and swaymsg
# goes through them (client.sh's sway_cx).
for _ in $(seq 1 100); do ls "$XDG_RUNTIME_DIR"/sway-ipc.* >/dev/null 2>&1 && break; sleep 0.2; done
if [ ! -S "$XDG_RUNTIME_DIR/$GAME_DISPLAY" ] || ! ls "$XDG_RUNTIME_DIR"/sway-ipc.* >/dev/null 2>&1; then
    echo "[client-entry] ERROR: sway did not start (no $GAME_DISPLAY socket / sway IPC) - see /state/sway.log" >&2
    tail -5 /state/sway.log >&2 || true
    exit 1
fi
echo "[client-entry] sway up ($GAME_DISPLAY, $(wc -l < /state/sway.log) log lines)"

# The game's audio device: a PulseAudio server whose only sink is a null sink named `game`, on a
# fixed socket (/tmp/pulse/native, the image's PULSE_SERVER).  Wine's winepulse plays into it
# as CLIENT_UID (anonymous auth, a world-writable socket), and `client.sh record` captures
# `game.monitor` beside the video.  There is no sound card in the container; without this server the
# game has no output device and a take is silent.  A server that does not come up costs the takes
# their audio only, so it warns instead of stopping the container.
# The server runs as root with its own runtime dir: PulseAudio refuses one owned by another uid, and
# /state/xdg belongs to CLIENT_UID.
mkdir -p /tmp/pulse /tmp/pulse-home /tmp/pulse-rt; chmod 755 /tmp/pulse; chmod 700 /tmp/pulse-rt
rm -f /tmp/pulse/native
XDG_RUNTIME_DIR=/tmp/pulse-rt HOME=/tmp/pulse-home pulseaudio --daemonize=yes --exit-idle-time=-1 --use-pid-file=no -n \
    --load="module-null-sink sink_name=game rate=48000 channels=2 sink_properties=device.description=game" \
    --load="module-native-protocol-unix auth-anonymous=1 socket=/tmp/pulse/native" \
    --log-target=file:/state/pulseaudio.log > /dev/null 2>&1 || true
for _ in $(seq 1 50); do [ -S /tmp/pulse/native ] && break; sleep 0.1; done
if [ -S /tmp/pulse/native ]; then
    chmod 777 /tmp/pulse/native
    echo "[client-entry] audio up: PulseAudio null sink 'game' (unix:/tmp/pulse/native)"
else
    echo "[client-entry] warning: PulseAudio did not start - recordings carry no audio (see /state/pulseaudio.log)" >&2
fi

# The seat's keyboard and pointer capabilities have to be *held* for the whole session: winewayland
# binds wl_keyboard/wl_pointer from the seat capability *bit* and tears the object down for good once
# it clears (dlls/winewayland.drv/wayland.c), so a per-invocation injector cannot bring input back.
# This daemon creates one persistent virtual keyboard (uploads the real evdev/pc105 keymap) and one
# persistent virtual pointer, serves /state/input.fifo (absolute pointer motion / buttons; the host
# writes it directly - /state is the bind-mounted client-state dir) and prints one `ready` line;
# `keyinject` sends the keys over the capability it holds, one process per invocation.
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
