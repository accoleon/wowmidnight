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

The client's **default** display path is a **container-local, headless** compositor
(`WLR_BACKENDS=headless` only, **no libinput backend**, no `seatd`, no `/dev/input`, no `/run/udev`, no
device-cgroup rule, no `input` group) with **no window anywhere**. Its seat gets its capability from a
device **inside the container**, created by `client-inputd` (`docker/client-inputd.c`):

(The opt-in `wayland` display mode - `./client.sh <slice> display wayland`, `CLIENT_WAYLAND=1` - is
the one deliberate exception to "no window anywhere": the client binds the **host compositor's
socket** into the slice's own runtime dir and presents there for a human.  It still adds **no input
device** and none of the grants above: the human's own keyboard reaches the game through the host's
compositor, never through this container, and the agent gets no pixels or input in that mode.
`sway` remains the agent's mode.)

* one persistent `zwp_virtual_keyboard_v1` - asserts the seat's **KEYBOARD** capability, uploads a real
  `evdev`/`pc105`/`us` keymap so wine's key handling is configured from the start, and is held for the
  whole session;
* one persistent `zwlr_virtual_pointer_v1` (protocol `docker/wlr-virtual-pointer-unstable-v1.xml`, deleted by
  item 328 and restored as item 343) - asserts the seat's **POINTER** capability and keeps it for the session, and
  serves `/state/input.fifo` for button events (the same `move`/`move_abs`/`button`/`frame` vocabulary
  the pre-326 daemon spoke).

Pointer motion is an **absolute seat-cursor warp** through the compositor's own IPC
(`swaymsg seat - cursor set X Y`); a click is that warp followed by a press/release pair written into
the daemon's fifo. `client.sh` exposes it as `click <x> <y> [left|middle|right]`, `move <x> <y>` and
`button <left|middle|right> <press|release>`.

**Mechanism correction (2026-10-04).** Item 326's "an absolute click can never land" was a property of
the *deleted* fifo path - `zwlr_virtual_pointer_v1_motion_absolute` events reached wine as deltas - and
**not** of the compositor. The sway warp is an absolute cursor set the compositor turns into a
surface-local `wl_pointer.motion`, and wine adopts it to the pixel even while it holds a
`zwp_relative_pointer_v1` (relative mode): 7/7 warps landed exactly on slice `mouse-verify`
(2026-10-04), and clicking Enter World and the Dungeon Finder's Find Group both took effect. Evidence:
`docs/evidence/mouse-verify/EVIDENCE.md` on branch `slice/mouse-verify`.

Keys stay on `keyinject` (`docker/keyinject.c`), which is per-invocation by design: it re-uploads the
same real keymap over `zwp_virtual_keyboard_v1` and sends **true evdev keycodes** (`key2scan(keycode -
8)`, the numeric path `winewayland.drv` actually reads - not `wtype`'s positionally renumbered keymap,
which sends the wrong numbers).

## Why the capability has to be *held*, and why a transient injector cannot work

`winewayland.drv` binds and tears down its `wl_keyboard` from the `wl_seat` **capability bit alone**
(`dlls/winewayland.drv/wayland.c`, `wl_seat_handle_capabilities` →
`process_seat_capabilities`), and once a capability disappears the object is **destroyed for good - it
is never re-bound**. So:

* a *transient* device (one process, one device, then exit - what `wlrctl` does, and what `keyinject`
  does per invocation) cannot hold the capability by itself: by the time its device exists, wine has
  already dropped its object, and the client acts on nothing;
* the capability holder must outlive the game. Hence the daemon, and hence `client.sh` waiting for its
  `ready` line before treating the seat as usable.

Measured on slice `clickseat` (2026-10-01, seatless: `swaymsg -t get_inputs` → `[]`, `get_seats`
capabilities `0`, `fuser -v /dev/input/event*` empty, `seatd` killed): with the keyboard device alive
the seat reports the keyboard capability, wine's own `WAYLAND_DEBUG` shows `wl_seat#21.capabilities(1)`
and never a drop, and keys enter the world (`characters.online = 1`) through the persistent keyboard +
`keyinject`.

**Measured correction (2026-10-03, slice `hub-probe`).** The absolute half of the above is wrong for
this image: with the holder **SIGKILLed** (`swaymsg -t get_seats` → capabilities `0`,
`swaymsg -t get_inputs` → `[]`) a *per-invocation* `keyinject` still delivered - the typed line landed
in chat and the client answered it.  So the capability loss was **not** permanent here; whether wine
re-binds for every new device, or the drop simply never happened, is unresolved, and what *is* settled
is that the daemon is not required to gate each injection.  Two hazards are what the oracles below must
actually cover: (a) `client.sh`'s readiness check was plain `pgrep -x client-inputd`, which matches a
SIGKILLed **zombie** - it kept reporting "ready" while injection had silently stopped (fixed
2026-10-03: liveness is a pid whose `/proc` state is not `Z`); (b) **UI focus**, oracle 4/5.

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
#     asks the compositor for an IPC round-trip instead of reading the file; item 349)
# 4. did a typed command do nothing?  Two measured traps, most likely first:
#    (a) THE MAP-LOAD SCREEN after a teleport swallows the next `type`.  This is what silently killed a
#        whole column of the first probe walk (2026-10-03, slice `hubwalk` re-measured it): the command
#        sent during the post-`.go xyz` load is lost, with no error.  After every teleport, confirm the
#        world is drawn - `./client.sh <slice> shot --name state`, then READ the png - before typing.
#        `key` chords land even during that window; a typed string does not.
#    (b) A fall can KILL the character (a z=100 probe: `FloorZ` is fine, but the fall damage is not):
#        the Release Spirit dialog then blocks every typed command until it is dismissed.
#    The ESC Game Menu is NOT a blocker - measured in the same 5-arm experiment: a say line landed with
#    the menu visibly open (`docs/evidence/332-hub-spawns/probe-b/arm2-type-lands-with-menu-open.jpg`),
#    and `keyinject`'s defaults (press 20 ms, inter-key 12 ms) mean pacing was never at fault either.
#    Escape does TOGGLE that menu, though, so never send an odd count expecting it closed.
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
  or `/run/udev` mount, or a `seatd` session back to a client service - each one re-opens the 2026-09-29
  hole. `etc/udev/rules.d/99-wowmidnight-dotool-input.rules` (the `LIBINPUT_IGNORE_DEVICE`/`ID_SEAT`
  template that was going to contain uinput) is deleted with this change: there is no uinput device to
  contain any more.
* A host rule installed on 2026-09-29 at `/etc/udev/rules.d/99-wowmidnight-dotool-test.rules` was
  **outside the repository** and matched a device that no longer exists. It was **removed on 2026-10-02**
  (`sudo rm … && sudo udevadm control --reload`), so `/etc/udev/rules.d/` holds no wowmidnight rule and
  the isolation described here is complete on the host as well as in the containers.
* `wtype` is not a substitute for `keyinject`: it uploads a synthetic, positionally renumbered keymap,
  so wine's `key2scan` reads the wrong numbers.
* A client that never gets a frame is a *renderer* problem (`GBM_BACKENDS_PATH`), not input - the
  requirement and its failure mode are in
  [`docs/history/client-slice-design-2026-10-03.md`](history/client-slice-design-2026-10-03.md) (moved
  out of `dev-stacks.md` on 2026-10-03); the driving commands are the `wow-client-slice` skill.
