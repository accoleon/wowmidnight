# Client input isolation: the container owns its own seat

The mechanism behind [`AGENTS.md`](../AGENTS.md)'s client-input rule.

## The rule

**No path may exist from the human's own input devices to the game the agent is driving.** Never mount
`/dev/uinput`, `/dev/input` or `/run/udev`, add `--device-cgroup-rule 'c 13:* rwm'` or the `input` group,
or run a `seatd` session in a client service:

* uinput is *kernel-global* - Linux has no input namespace (`ls /proc/self/ns` lists `cgroup ipc mnt net pid
  time user uts`, no `input`) - so a device the container creates is read by the host's compositor too, and
  its injected keys follow the *host's* focus.
* The host's real keyboards and pointers on the container's seat let anyone at the keyboard drive the
  agent's character.

## What the client container runs

The client's **default** display path is a **container-local, headless** compositor
(`WLR_BACKENDS=headless` only, **no libinput backend**, no `seatd`, no `/dev/input`, no `/run/udev`, no
device-cgroup rule, no `input` group) with **no window anywhere**. Its seat gets its capability from a
device **inside the container**, created by `client-inputd` (`docker/client-inputd.c`):

(The opt-in `wayland` display mode - `./client.sh <slice> display wayland`, `CLIENT_WAYLAND=1` - is
the one deliberate exception to "no window anywhere": the client binds the **host compositor's
socket** into the slice's own runtime dir and presents there for a human. It adds **no input
device** and none of the grants above: the human's own keyboard reaches the game through the host's
compositor, never through this container, and the agent gets no pixels or input in that mode.
`sway` is the agent's mode.)

* one persistent `zwp_virtual_keyboard_v1` - asserts the seat's **KEYBOARD** capability, uploads a real
  `evdev`/`pc105`/`us` keymap so wine's key handling is configured from the start, and is held for the
  whole session;
* one persistent `zwlr_virtual_pointer_v1` (protocol `docker/wlr-virtual-pointer-unstable-v1.xml`) - asserts
  the seat's **POINTER** capability and keeps it for the session, and serves `/state/input.fifo` for button
  events (`move`/`move_abs`/`button`/`frame`).

Pointer motion is an **absolute seat-cursor warp** through the compositor's own IPC
(`swaymsg seat - cursor set X Y`); a click is that warp followed by a press/release pair written into
the daemon's fifo. The compositor turns the warp into a surface-local `wl_pointer.motion`, and wine adopts
it to the pixel even while it holds a `zwp_relative_pointer_v1` (relative mode). `client.sh` exposes it as
`click <x> <y> [left|middle|right]`, `move <x> <y>` and `button <left|middle|right> <press|release>`.
Evidence: `trinitycore/docs/evidence/mouse-verify/EVIDENCE.md`.

Keys go through `keyinject` (`docker/keyinject.c`), which is per-invocation by design: it re-uploads the
same real keymap over `zwp_virtual_keyboard_v1` and sends **true evdev keycodes** (`key2scan(keycode -
8)`, the numeric path `winewayland.drv` actually reads - not `wtype`'s positionally renumbered keymap,
which sends the wrong numbers).

## The capability holder

`winewayland.drv` binds and tears down its `wl_keyboard` from the `wl_seat` **capability bit alone**
(`dlls/winewayland.drv/wayland.c`, `wl_seat_handle_capabilities` -> `process_seat_capabilities`). The
capability holder is the persistent daemon, so it outlives the game, and `client.sh` waits for its `ready`
line before treating the seat as usable. With the keyboard device alive the seat reports the keyboard
capability (`wl_seat#21.capabilities(1)` in wine's `WAYLAND_DEBUG`, never a drop) and keys enter the world
(`characters.online = 1`). A per-invocation `keyinject` still delivers with the holder killed, so the daemon
is not required to gate each injection; `client.sh` checks liveness as a pid whose `/proc` state is not `Z`
(a SIGKILLed zombie matches a plain `pgrep -x client-inputd`). The two hazards the oracles below cover are
that zombie and **UI focus** (oracles 4 and 5).

## Oracles: what to check when "the client ignores input"

Run in this order; the first one that disagrees is the answer.

```bash
# 1. is the holder alive and are the capabilities held? (inside the client container)
docker exec <slice>-client swaymsg -t get_seats        # expect keyboard + pointer, devices wlr_virtual_keyboard_v1 + wlr_virtual_pointer_v1
docker exec <slice>-client swaymsg -t get_inputs       # expect ONLY those two - never a host device
# 2. is the container touching any input node?  (expect no output, exit 1)
docker exec <slice>-client sh -c 'fuser -v /dev/input/event* 2>&1 || true'
# 3. is the slice's own view of the seat ready?
./client.sh <slice> status                              # shows client-inputd and its ready line
#    (and `compositor: alive|DEAD` - a segfaulted sway leaves its socket file behind, so `status`
#     asks the compositor for an IPC round-trip instead of reading the file)
# 4. did a typed command do nothing?  Two measured traps, most likely first:
#    (a) THE MAP-LOAD SCREEN after a teleport swallows the next `type`.  The command sent during the
#        post-`.go xyz` load is lost, with no error.  After every teleport, confirm the
#        world is drawn - `./client.sh <slice> shot --name state`, then READ the png - before typing.
#        `key` chords land even during that window; a typed string does not.
#    (b) A fall can KILL the character (a z=100 probe: `FloorZ` is fine, but the fall damage is not):
#        the Release Spirit dialog then blocks every typed command until it is dismissed.
#    The ESC Game Menu is NOT a blocker: a say line lands with the menu open, and `keyinject`'s defaults
#    (press 20 ms, inter-key 12 ms) are not a pacing problem. Escape TOGGLES that menu, so never send an
#    odd count expecting it closed.
#    Never run two `type` calls at once (they interleave and garble; client.sh serializes them with flock).
#    Text oracle that costs nothing: open the chat with `key Return` + the slash key + `c h a t l o g`
#    (named keys always land), then verify each typed line in `Logs/WoWChatLog.txt` - it APPENDS across
#    sessions in a snapshotted prefix, so take a line count at session start and read only new lines.
# 5. the position oracle is the `.gps` CHAT LINE - `.gps`, not `/gps` (not a verb in 12.1), and not
#    `client.sh read` (the state bar cannot carry x/y/z: 12.x drops secret values).  In a probe recipe
#    pair it with `.go xyz <x> <y> <z> <mapId>` - the map id is REQUIRED from inside an instance:
#    without it cs_go.cpp bounds-checks against the player's current map and the command silently does
#    nothing (this is what a first reading recorded as "z omitted is a no-op").
```

* **No capability while `client-inputd` should be running** means wine has already destroyed its
  object (the holder died, or the game started before it). **Restart the client** - sending more keys
  cannot recover it.
* `/dev/input/event*` non-empty inside the container means the compose override was not the headless
  one.
* A key that does nothing while the capability reads held is a *game* problem (focus, the chat box, a
  loading screen), not an injection problem.

## Traps

* **Never** add `/dev/uinput`, `dotool`, `ydotool`, `--device-cgroup-rule 'c 13:* rwm'`, a `/dev/input`
  or `/run/udev` mount, or a `seatd` session to a client service.
* `wtype` is not a substitute for `keyinject`: it uploads a synthetic, positionally renumbered keymap,
  so wine's `key2scan` reads the wrong numbers.
* A client that never gets a frame is a *renderer* problem (`GBM_BACKENDS_PATH`), not input; the driving commands are the `wow-client-slice` skill.
