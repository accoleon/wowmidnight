# Client input isolation: the container owns its own seat (2026-10-01)

The mechanism behind [`AGENTS.md`](../AGENTS.md)'s rule 5. The 2026-09-29 design round that produced it
(seven options, the uinput incident, the host rule template) is archived verbatim in
[`history/client-input-isolation-design-2026-09-29.md`](history/client-input-isolation-design-2026-09-29.md),
and the measurements that closed it in [`history/client-seatless-input-2026-10-01.md`](history/client-seatless-input-2026-10-01.md).

## The rule

**No path may exist from the human's own input devices to the game the agent is driving.** Two shapes
break it, and both are gone:

* **`/dev/uinput`** (the old `dotool`). uinput is *kernel-global* - Linux has no input namespace
  (`ls /proc/self/ns` lists `cgroup ipc mnt net pid time user uts`, no `input`) - so a device the
  container creates is read by the host's compositor too, and its keystrokes follow the *host's* focus.
  The 2026-09-29 incident is exactly that: keys meant for the slice were typed into the user's desktop.
* **The host's `/dev/input`** (the 2026-09-28 `sway` mode). The container's compositor was given the
  host's real keyboards and pointers through `-v /dev/input:/dev/input` + `-v /run/udev:/run/udev:ro` +
  `--device-cgroup-rule 'c 13:* rwm'` + `--group-add <input gid>` + a `seatd` session. It looked safe
  because *injection* never went through those nodes - but the human's own devices were on the seat,
  so anyone at the keyboard could drive the agent's character.

## What the client container runs now

| mode | seat | who can drive it |
|---|---|---|
| `sway` (**default**) | container-local: `WLR_BACKENDS=headless` only, **no libinput backend**, no `seatd`, no `/dev/input`, no `/run/udev`, no device-cgroup rule, no `input` group | only the agent, through the compositor's own virtual-device protocols |
| `wayland` | the host compositor, through the mounted host socket | the human (their own devices); the agent has no pixels and no input there |

`sway`'s seat gets its capabilities from two devices **inside the container**, both created by
`client-inputd` (`docker/client-inputd.c`) and both **held for the whole session**:

* one persistent `zwp_virtual_keyboard_v1` - asserts the seat's **KEYBOARD** capability, and uploads a
  real `evdev`/`pc105`/`us` keymap so wine's key handling is configured from the start;
* one persistent `zwlr_virtual_pointer_v1` - asserts **POINTER**, and serves the pointer commands
  (`move_abs`, `move`, `button`, `frame`, `sleep`, `sync`) that `./client.sh click` writes into
  `/state/input.fifo` from the host.

Keys stay on `keyinject` (`docker/keyinject.c`), which is per-invocation by design: it re-uploads the
same real keymap over `zwp_virtual_keyboard_v1` and sends **true evdev keycodes** (`key2scan(keycode -
8)`, the numeric path `winewayland.drv` actually reads - not `wtype`'s positionally renumbered keymap,
which sends the wrong numbers).

## Why the capability has to be *held*, and why a transient injector cannot work

`winewayland.drv` binds and tears down its `wl_keyboard`/`wl_pointer` from the `wl_seat`
**capability bit alone** (`dlls/winewayland.drv/wayland.c`, `wl_seat_handle_capabilities` →
`process_seat_capabilities`), and once a capability disappears the object is **destroyed for good - it
is never re-bound**. So:

* a *transient* device (one process, one device, then exit - what `wlrctl` does, and what `keyinject`
  does for keys) cannot bring input back by itself: by the time its device exists, wine has already
  dropped its object, and the client acts on nothing;
* the capability holder must outlive the game. Hence the daemon, and hence `client.sh` waiting for its
  `ready` line before treating the seat as usable.

Measured on slice `clickseat` (2026-10-01, seatless: `swaymsg -t get_inputs` → `[]`, `get_seats` →
capabilities `0`, `fuser -v /dev/input/event*` empty, `seatd` killed): with both devices alive the seat
reports **capabilities 3**, wine's own `WAYLAND_DEBUG` shows `wl_seat#21.capabilities(1)` then
`capabilities(3)` and never a drop, and the game acts on a button - a held right button plus a motion
from the **same** pointer rotates the camera (**12.49 %** of pixels changed against a **0.43-0.61 %**
ambient floor; the identical motion with no button held changes **0.82 %**), against **12.47 %** in the
libinput-present state. Keys enter the world (`characters.online = 1`) through the persistent
keyboard + `keyinject`.

## The human's live view is inert by construction

`./client.sh <slice> watch` pipes `wf-recorder` from the container into the host's
`mpv --vo=wlshm` with `--input-terminal=no --input-default-bindings=no`. It is inert twice over: no
host input device is on the seat at all, and the player handles no input. (The retired `visible` mode
was the opposite - Xvfb + `x11vnc` published the *same* display the agent screenshotted, so the viewer
could drive the run.)

## Oracles: what to check when "the client ignores input"

Run in this order; the first one that disagrees is the answer.

```bash
# 1. is the holder alive and are the capabilities held? (inside the client container)
docker exec <slice>-client swaymsg -t get_seats        # expect capabilities 3, devices [wlr_virtual_keyboard_v1, wlr_virtual_pointer_v1]
docker exec <slice>-client swaymsg -t get_inputs       # expect ONLY wlr_virtual_* - never a host device
# 2. is the container touching any input node?  (expect no output, exit 1)
docker exec <slice>-client sh -c 'fuser -v /dev/input/event* 2>&1 || true'
# 3. is the slice's own view of the seat ready?
./client.sh <slice> status                              # shows client-inputd and the holder's ready line
```

* **Capabilities 0 while `client-inputd` should be running** means wine has already destroyed its
  objects (the holder died, or the game started before it). **Restart the client** - sending more keys
  cannot recover it.
* `/dev/input/event*` non-empty inside the container means the compose override was not the `sway` one.
* A key that does nothing while the capabilities read 3 is a *game* problem (focus, the chat box, a
  loading screen), not an injection problem.

## Traps

* **Never** add `/dev/uinput`, `dotool`, `ydotool`, `--device-cgroup-rule 'c 13:* rwm'`, a `/dev/input`
  or `/run/udev` mount, or a `seatd` session back to a client service - each one re-opens the 2026-09-29
  hole. `etc/udev/rules.d/99-wowmidnight-dotool-input.rules` (the `LIBINPUT_IGNORE_DEVICE`/`ID_SEAT`
  template that was going to contain uinput) is deleted with this change: there is no uinput device to
  contain any more.
* A host rule installed on 2026-09-29 at `/etc/udev/rules.d/99-wowmidnight-dotool-test.rules` is
  **outside the repository** and matches a device that no longer exists; removing it is an operator
  action (`sudo rm … && sudo udevadm control --reload`).
* `wtype` is not a substitute for `keyinject`: it uploads a synthetic, positionally renumbered keymap,
  so wine's `key2scan` reads the wrong numbers.
* A windowed client that never gets a frame is a *renderer* problem (`GBM_BACKENDS_PATH`), not input -
  see [`dev-stacks.md`](dev-stacks.md) → *Client slice*.
