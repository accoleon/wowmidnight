# Client slice — the display/input design, moved out of `docs/dev-stacks.md` (2026-10-03)

The container-local, headless, X-free compositor, the GPU/GBM requirement, the `client-inputd` seat
mechanism and why the compositor's virtual keyboard is the key path. Moved here verbatim so
[`docs/dev-stacks.md`](../dev-stacks.md) keeps the operational half (requirements, addressing, driving,
the input-path table, traps). The live mechanism doc is
[`docs/client-input-isolation.md`](../client-input-isolation.md); the driving commands are
`skill://wow-client-slice`.

---

#### Container-local, headless, X-free

Wine renders through `winewayland.drv` into that compositor; there is **no X server anywhere**.
Commands and the op→tool mapping are in `skill://wow-client-slice`; what it *had* to get right is
below.

The container runs as **root** here (the compositor's runtime dir and the prefix/state are
root-owned) and the game is dropped back to `CLIENT_UID` by `client.sh launch` via `setpriv`, because
the Wine prefix belongs to that uid.

##### The one requirement that survived (of the 2026-09-28 trio)

| # | requirement | the failure without it |
|---|---|---|
| 1 | **GPU-backed renderer.** Mesa's `libgbm` consults **only** `GBM_BACKENDS_PATH` (it *replaces* the compiled-in `$libdir/gbm`), and the NVIDIA runtime writes `gbm/nvidia-drm_gbm.so` next to the `libnvidia-allocator.so.<ver>` it mounted - `/usr/lib/gbm` on an Arch host, while Debian's `libgbm` looks in `/usr/lib/x86_64-linux-gnu/gbm`.  The entrypoint therefore sets `GBM_BACKENDS_PATH=/usr/lib/x86_64-linux-gnu/gbm:/usr/lib/gbm:/usr/lib64/gbm`; **no mount is needed** (`nvidia-ctk cdi generate` has no GBM directory option, and `MESA_LOADER_DRIVER_OVERRIDE`/`LIBGL_DRIVERS_PATH`/`__EGL_VENDOR_LIBRARY_FILENAMES` cannot redirect it) | with the pixman fallback the client cannot present at all: `vkd3d-proton … Surface is not supported for presentation` **493x** |

The other two entries of that trio are **gone with the X era**: a `seatd`/libseat session so wlroots
could build its libinput backend, and the host's own devices on the seat (`-v /dev/input:/dev/input`,
`-v /run/udev:/run/udev:ro`, `--device-cgroup-rule 'c 13:* rwm'`, `--group-add <input gid>`).  What
replaced them is one *container-local* virtual device - the persistent keyboard (next); the
measurements that retired the pair (the seatless compositor, and the capability that has to be held)
are in `docs/history/client-seatless-input-2026-10-01.md`.

##### The seat is held from inside the container: `client-inputd`

The seat's capabilities are asserted by the container itself.  What makes a *resident* daemon
load-bearing is wine's own binding rule: `winewayland.drv` binds `wl_keyboard` from the `wl_seat`
capability **bit** alone and destroys the object for good when the bit clears
(`dlls/winewayland.drv/wayland.c`, `wl_seat_handle_capabilities`), so a per-invocation injector cannot
bring input back - by the time its device exists, wine has already dropped its object.  `wlrctl`'s
create-and-destroy-per-request churn is exactly that shape, which is why it is gone.

`docker/client-inputd.c` (started by the entrypoint, which waits for its one `ready` line) holds one
persistent `zwp_virtual_keyboard_v1` for the whole session and uploads a real evdev/pc105 keymap - the
seat then reports the keyboard capability, which wine binds and keeps.  **There is no pointer
object**: an absolute click could never land (item 326 - winewayland binds
`zwp_relative_pointer_manager_v1` and feeds the app relative deltas), so the pointer half of the
protocol, the `click`/`queue-shot` ops and the `/state/input.fifo` they wrote into were deleted
rather than left broken.  `keyinject` stays per-invocation and only needs the capability the daemon
holds: keys enter the world (Return, then `characters.online = 1`).  Measured on a seatless compositor
(`swaymsg -t get_inputs` → `[]`, nothing holding an `/dev/input` node, no `seatd`): `get_seats`
capabilities **0** before the daemon and keyboard-only while it runs, wine's own `WAYLAND_DEBUG`
`wl_seat.capabilities(1)` and never a drop.  Run, mechanism and oracles:
`docs/client-input-isolation.md`.

##### "Undecorated" here means the client is *maximized*, not that sway draws no frame

Item 244's A/B (`trinitycore/doc/client-slice/borderless-window-ab.md`, plus
`config-wtf-gxmaximize.md`) settled what "undecorated" can mean here, and the answer is not the
obvious one: **sway draws no frame at all** - every arm's tree dump shows `border none`, `deco_rect 0x0`
and no `decorations` key whatsoever - while a **windowed** client still shows a 30-row caption with
minimize/maximize/close buttons *inside its own toplevel*, because that caption is Wine's nonclient area
painted inside the surface, not a compositor decoration (the same widget appears under X11 as Wine's own
X11 child window, 23 rows tall). A windowed client therefore renders 1220x686 of game inside a 1280x720
output, and **no compositor-side field can see it**.

The lever is the client's own maximized-window mode: `GxMaximize "1"` (`stack.sh:658` writes it for every
`--with-client` slice; `stacks/client-template`'s `Config.wtf` carries it too). Maximized, the client
makes its client area the whole surface, the caption hangs off the screen edges, and - the part the
geometry gate leans on - the client **stops persisting `GxWindowedResolution`**, which it writes only
while windowed. `tools/client-testing/window-probe.py` uses both halves here: the tree's own geometry -
`border: "none"` with a `window_rect` that fills the container and an empty `deco_rect` - stands in for
the `decorations` key sway does not emit (`current_border_width` is deliberately *not* part of that
proof: sway leaves it at the default 2 while drawing nothing), and
the missing `GxWindowedResolution` is excused **only** while the surface *is* the output at 0,0. A client
that goes back to windowed writes the oracle again (1220x686 vs 1280x720) and the gate refuses - so the
allowance is tied to the measurement that produced it rather than to an assumption.

##### Why the compositor's virtual keyboard *is* the key path now (and what was wrong before)

`winewayland.drv` **ignores keysyms for key events** - it derives the Windows scancode from the raw
keycode number (`UINT scan = key2scan(key)` in
[`dlls/winewayland.drv/wayland_keyboard.c`](https://gitlab.winehq.org/wine/wine/-/raw/master/dlls/winewayland.drv/wayland_keyboard.c)) -
so what matters is the *number*, not the keymap's symbols.  That is what made `wtype` look like a dead
end: it uploads a **synthetic keymap that renumbers keys positionally** (`<K1> = 9, <K2> = 10, …`) and
then sends those small numbers, so `wtype -k Up` sends key **1**, which `key2scan()` maps to scancode
0x01 = **Escape** (the "shifted keysyms" the first X-free arm showed; no layout setting changes it, and the
same symptom is reported for `xfreerdp`).

The dead end was **wtype, not the protocol**.  The number on the wire is the **evdev keycode**: wlroots
passes the virtual keyboard's `key` through unchanged into the seat's event
(`types/wlr_virtual_keyboard_v1.c`), and its libinput backend likewise passes
`libinput_event_keyboard_get_key()` through (`backend/libinput/keyboard.c`) - the `+ 8` in
`wlr_keyboard_notify_key` is applied **only** to the compositor's internal xkb state
(`types/wlr_keyboard.c`), never to the event clients receive.  `key2scan`'s own fallback paths confirm
it (`key2scan(keyc - 8)`, where `keyc` comes from iterating the xkb keymap, whose codes are evdev+8).

So `keyinject` (`docker/keyinject.c`, built into the client image) uploads a real `evdev`/`pc105`
keymap over `zwp_virtual_keyboard_v1` and sends **true evdev keycodes**, which is exactly the number
wine wants.  It also has to send the protocol's `modifiers` request itself: wlroots sets
`update_state = false` for a virtual keyboard, so the compositor's xkb state does not follow the keys
by itself (the tool serializes the mask out of its own `xkb_state`).  Real keycodes mean `client.sh`'s
key table is key *names* → evdev keycodes (`evdev_key`: `key Return`, `key alt+F4`), the numbers wine's
`key2scan` wants.

**What used to be here, and why it is gone: `dotool` over `/dev/uinput`.** The image used to inject
keys through a `dotoold` uinput device; uinput is **kernel-global** (Linux has no input namespace), so
its events also reached the host's compositor and followed the host's focus - the 2026-09-29 incident,
where an agent's keystrokes were typed into the user's own terminal.  `keyinject` creates no device at
all.  The incident, the mechanism, the rejected option tree (a host udev rule + a private `/run/udev`,
KWin's per-device `Enabled`, `EVIOCGRAB`, the portal, a VM) and the keystroke-free validation recipes
are in `docs/client-input-isolation.md`.
