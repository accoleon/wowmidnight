# Client input isolation: the slice's `dotoold` uinput device vs. the host's KWin

*Prepared 2026-09-29 for the "sway" client display mode (`docker/client-entry.sh`, `stacks/compose.client-sway.yml`).
Every load-bearing claim below carries a primary source or is marked `[INFERENCE]`; the measurements were taken on
this workstation's live KDE/Wayland session. **Nothing in this document was installed on the host** — the one host
udev rule that exists was already there when work started, left behind by a cancelled job (see §9).*

## 0. Status (2026-09-30): route A is implemented; B/C are not used

**Landed: Option A, "take uinput out of the key path".** The client image now builds `keyinject`
(`docker/keyinject.c` + the vendored `docker/virtual-keyboard-unstable-v1.xml`, compiled in a
`keyinject` build stage exactly like the tool it replaces) and no longer builds `dotool`. It uploads a
real `evdev`/`pc105` keymap over `zwp_virtual_keyboard_v1` and sends **true evdev keycodes** - the
number `winewayland.drv`'s `key2scan()` wants, which is what wtype got wrong (see §1) - and it sends
the protocol's `modifiers` request itself, because wlroots uses `update_state = false` for a virtual
keyboard and the compositor's xkb state therefore does not follow the keys.

With the key path moved, the capability itself was removed rather than hidden:
`docker/Dockerfile.wowclient` drops the `dotool` stage, `stacks/compose.client-sway.yml` drops
`devices: /dev/uinput` and the `c 10:223 rwm` cgroup rule, and `docker/client-entry.sh` no longer
starts `dotoold`. `client.sh key|type` (and `addon dump`, and `enter-world`'s Return fallback) use
`keyinject`; the `--host-input`/`CLIENT_ALLOW_HOST_INPUT` opt-ins are gone. `/dev/input` + `/run/udev`
+ `c 13:* rwm` are **kept** on purpose: the seat's devices are the host's, that is what makes
winewayland bind the seat's input at all, and without a device on the seat the virtual keyboard would
reach the compositor and stop there (§3 requirement 4, §5's mirror-image capability).

What is **not** done, and needs a human/root: the leftover host rule of §7.3/§9 is still installed
(`/etc/udev/rules.d/99-wowmidnight-dotool-test.rules`) - it is inert now (nothing creates a `dotool`
device any more), but it is a host file this design did not put there, so it should be removed with
the command in §7.1. §4's steps 3-5 (the interim B pair, the udev experiments) are **not needed** and
must not be installed: they exist here as the rejected alternative.

## 1. What is actually happening

**The device.** In the `sway` display mode the client container starts `dotoold`, which creates a persistent
**uinput** keyboard + pointer *inside the container* (`docker/client-entry.sh:61-69`). uinput is not namespaced:
Linux has no input namespace (`ls /proc/self/ns` on this host lists `cgroup ipc mnt net pid time user uts` — no
input), and `/dev/uinput` is only a device node plus a cgroup allowance, so the `input` device the container
creates is a **kernel-global** device that every reader of its `/dev/input/eventN` node sees. The container passes
`--device /dev/uinput` and `device_cgroup_rules: ["c 13:* rwm", "c 10:223 rwm"]` and bind-mounts
`/dev/input:/dev/input` (`stacks/compose.client-sway.yml:52-70`) precisely so *its own* compositor can open the
node the kernel creates — and the same node is in the host's `/dev/input`, so the host's compositor opens it too.

**Why the host's KWin takes it.** KWin creates its input devices from a libinput **udev** context and hands that
context its session's seat name: `Context::initialize()` → `libinput_udev_assign_seat(m_libinput,
m_session->seat().toUtf8())` (`kwin/src/backends/libinput/context.cpp:71-82`, read 2026-09-29). libinput's udev
backend then keeps only devices whose udev property `ID_SEAT` equals that seat, defaulting to `seat0` when the
property is absent:

```c
/* libinput src/udev-seat.c, device_added() */
device_seat = udev_device_get_property_value(udev_device, "ID_SEAT");
if (!device_seat)
        device_seat = default_seat;          /* static const char default_seat[] = "seat0"; */
if (!streq(device_seat, input->seat_id))
        return 0;
```

A uinput device has **no `ID_SEAT`**: `ID_SEAT` is only assigned by the systemd rules to devices reached through
a `seat`-tagged parent (`/usr/lib/udev/rules.d/73-seat-late.rules:12-13` require `ID_AUTOSEAT` or an inherited
parent value, and `71-seat.rules` only tags), and a uinput device's sysfs parent chain holds neither. Measured:
the host's own keyboard DB entry (`/run/udev/data/c13:67`, Keychron) contains `ID_INPUT`, `ID_BUS`, `ID_VENDOR_ID`
… and **no `ID_SEAT`**. So the container's device lands on `seat0`, and KWin — which is on `seat0`, the only seat
this host has (`loginctl list-seats`) — reads it. Its events then follow **focus**: whatever window the human has
focused gets the slice's keystrokes. That is the incident.

**Why only keys leak, and why wine is the reason a kernel device was used at all.** Pointer motion, clicks and
captures in this mode use compositor-scoped protocols (`wlrctl`'s virtual pointer, `grim`'s screencopy) that never
touch the kernel — measured to stay inside the slice. Keys went to uinput because `winewayland.drv` derives the
Windows scancode from the **raw keycode number** and ignores keysyms for key events:
`keyboard_handle_key()` does `UINT scan = key2scan(key)` and sends `KEYEVENTF_SCANCODE`
(`dlls/winewayland.drv/wayland_keyboard.c:862-886`), and `key2scan()` returns the number itself for every key
`<= KEY_KPDOT` and otherwise looks it up in a fixed table (`:191-275`). The compositor's *virtual-keyboard*
protocol is therefore viable for wine **only if the injected keycodes are the real evdev codes**; `wtype` 0.4 is
not, because it uploads a synthetic keymap that renumbers keys positionally — `<K1> = 9, <K2> = 10, …` — and then
sends those small numbers (`wtype main.c:452-495`, `:337-355`), so `wtype -k Up` sends key `1` = scancode 0x01 =
Escape. (wine's use of the keymap itself is limited to its character tables: `add_xkb_layout()` walks the received
keymap with `key2scan(keyc - 8)` at `wayland_keyboard.c:493-531`.)

**So "isolating the input" has exactly two shapes**, and they are not equal:

* **(A) take uinput out of the key path** — no kernel device exists, so there is nothing to hide, no host change,
  no host state, and nothing that can re-arm; or
* **(B/C) keep the device and hide it from the host's libinput** — containment. libinput reads the hiding mark only
  when it *adds* a device, and it reads it from the container-visible udev database, so the container needs a
  **divergent view** of that database or it loses its own device.

## 2. The two rules that decide everything

**Rule 1 — libinput reads device properties at device-add, from the udev database, and never again.**
`evdev_device_create()` consults `udev_device_should_be_ignored()` — `UREAD` of `LIBINPUT_IGNORE_DEVICE`, non-`"0"`
means ignore — *before* `open_restricted()`, so an ignored device is never even opened
(`libinput src/evdev.c:2301-2330`). The udev monitor path only acts on `add`/`remove`
(`src/udev-seat.c evdev_udev_handler`), so a later `udevadm trigger --action=change` cannot make an already-open
device ignored. The property is documented in libinput's own manual — *Ignoring specific devices*
(`doc/latest/ignoring-devices.html`: "with libinput's udev backend, an ignored device won't appear in libinput").
Properties themselves live in **files** under `/run/udev/data/<subsystem>:<devnum>` (`E:`/`G:`/`I:` lines;
systemd `src/libsystemd/sd-device/device-private.c:832-977`), read by libudev directly — **no udev daemon is
needed to read them**, only to write them.

**Rule 2 — hiding the device from the host also hides it from the container, unless the views diverge.**
The container mounts the host's `/run/udev` read-only, so its libinput (also assigned `seat0`: wlroots takes the
seat name from `libseat_seat_name()` into `session->seat` — `wlroots backend/session/session.c:96-101` — and
seatd's only seat is hard-coded `"seat0"`, `seatd/seatd.c` → `server.c:45`) reads the **same properties**. A bare
`LIBINPUT_IGNORE_DEVICE` rule therefore blinds the container's compositor too — this was measured before
(`stacks/compose.client-sway.yml:5` block) and is explained by Rule 1. The fix is a **private udev view**: a
tmpfs over `/run/udev`, populated from the host copy with the property removed for the slice's own devices. That
is already drafted in the working tree (see §7).

Both facts were re-verified end-to-end on this host today, with no device created and no keystroke sent:

```console
$ docker run --rm --device /dev/input -v /run/udev:/run/udev-host:ro --tmpfs /run/udev:mode=0755 \
    debian:trixie-slim bash -c 'apt-get -qq update && apt-get -qq install -y --no-install-recommends libinput-tools;
      mkdir -p /run/udev/data; cp -a /run/udev-host/. /run/udev/;
      echo "--- A, verbatim host copy"; libinput list-devices | grep -E "^(Device|Kernel)";
      echo "E:LIBINPUT_IGNORE_DEVICE=1" >> /run/udev/data/c13:67;
      echo "--- B, one DB file marked ignored"; libinput list-devices | grep -E "^(Device|Kernel)"'
--- A, verbatim host copy
Device:                  Keychron  Keychron Link        Kernel: /dev/input/event3   (+ 8 more devices)
--- B, one DB file marked ignored
(Keychron/event3 gone; the other 8 unchanged)
```

That is the whole mechanism: **one line in one file, read once, at add-time, by every libinput context that can
see that file** — and a private copy of the file is what lets one context see it while another does not.

## 3. The option tree

Each option lists: what it is · evidence · cost · risk to the user's session · effect on the container's own
input · effect on wine's key handling · a validation recipe that uses **only** these oracles: `fuser -v
/dev/input/eventN`, `/proc/<pid>/fd`, `/proc/bus/input/devices`, `libinput list-devices`, `udevadm info`,
`swaymsg -t get_inputs`. No recipe sends a keystroke: where behaviour can only be proven by typing, that step is
explicitly **the human's**, never the agent's.

---

### Option A — remove uinput from the key path *(recommended terminal state)*

**What it is.** Inject keys through the compositor's `zwp_virtual_keyboard_v1`, uploading the **standard evdev
keymap** and sending **true evdev keycodes**, so `key2scan(keycode - 8)` derives the right scancode. The protocol
cannot be blamed: wlroots passes the client's `key` value through untouched —
`virtual_keyboard_key()` builds `struct wlr_keyboard_key_event { .keycode = key }` and calls
`wlr_keyboard_notify_key()` (`wlroots types/wlr_virtual_keyboard_v1.c:88-112`); the keymap request is compiled and
installed with `wlr_keyboard_set_keymap()` (`:38-79`). Only the *tools* were wrong.

Implementation candidates, cheapest first:

* **A1 — `wayvnc` + a tiny RFB key sender.** `wayvnc` 0.9.1 is already in the client image (it is the mode's
  documented viewer) and does exactly the right thing: it builds a keymap with
  `xkb_keymap_new_from_names(ctx, rule_names)` (model `pc105`, rules/layout from its config), uploads it as
  `XKB_KEYMAP_FORMAT_TEXT_V1` via `zwp_virtual_keyboard_v1_keymap`, maps each incoming **keysym** to a keycode in
  that keymap, and sends `zwp_virtual_keyboard_v1_key(vk, 0, code - 8, …)`
  (`wayvnc src/keyboard.c:184-236, 279-320, 409-413`). Evidence that the keycodes are the real ones: they come
  from the same xkb keymap libxkbcommon builds for a `pc105` evdev layout, i.e. `keycode - 8` is the evdev code
  wine expects. Cost: a ~100-line Python-stdlib RFB client (handshake + `KeyEvent`), plus running `wayvnc` at boot;
  its virtual keyboard is created **per RFB client connection** (`wayvnc src/main.c:1925-1951`),
  so the sender must connect before the game binds the seat (or rely on the seat re-announcing `KEYBOARD`).
* **A2 — patch `wtype` with `-K <keymap>`.** ~40 lines: when `-K file` is given, upload that file's bytes instead
  of the synthetic keymap and resolve the requested keysym to a keycode *in that keymap*
  (`xkb_keymap_key_for_each` + `xkb_keymap_key_get_syms_by_level`, preferring the unshifted level), then send
  `keycode - 8`. The lookup table logic can be copied from wayvnc's `keyboard.c`; `wtype` already links
  libxkbcommon. Upstreamable, and testable in isolation.
* **A3 — a purpose-built injector** (~120 lines C with hand-written `wl_interface` descriptors, or ~150 lines of
  Python speaking the Wayland wire format). `xkbcli` is *not* in the image, but the keymap can be produced in
  process with `xkb_keymap_new_from_names(evdev/pc105/us)` — no new package.
* **A4 — `wvkbd`/`squeekboard`** (virtual keyboards that do exactly this) — rejected as heavy GUI daemons not in
  the image.

**Cost.** New or patched code in `trinitycore/wowclient:local`; the `client.sh` guard's premise changes (there is
no kernel device, so `key|type` become compositor-scoped like `enter-world`'s click).
**Risk to the user's session: none** — no kernel device is created, so nothing can reach the host's focus, in any
configuration, renamed or not.
**Container input.** Unchanged in effect: the seat gains a keyboard whose keymap is the real one; `wlrctl` keeps
handling the pointer.
**Wine.** Correct: the same numeric path dotool used (`key2scan`), with the keymap a real `pc105` layout.
**Validation (no keystrokes).**
1. `docker exec <slice>-client swaymsg -t get_inputs --raw` → **no** `dotool`-named device (compare with today's
   baseline, §9).
2. Host: `grep -c dotool /proc/bus/input/devices` → `0` while the slice runs; `fuser -v /dev/input/event*` → no
   new host or container holder; `ls -l /proc/$(pgrep -x kwin_wayland)/fd | grep -c event` unchanged.
3. Human-only: one keystroke in-game; then the existing `addon dump` path with `CLIENT_ALLOW_HOST_INPUT=1` is no
   longer needed *because the leak is gone*, and typing something harmless in the slice must not appear in any
   focused host window.

---

### Option B — keep uinput; hide it from the host's libinput *(containment; the working interim)*

**B1, `LIBINPUT_IGNORE_DEVICE`** (the rule already drafted in `etc/udev/rules.d/`):

```udev
ACTION=="add|change", SUBSYSTEM=="input", ATTRS{name}=="dotool *", ENV{LIBINPUT_IGNORE_DEVICE}="1"
```

**B2, `ID_SEAT` to a dead seat** (the "wolf/Steam Input" pattern named in `docs/dev-stacks.md`):

```udev
ACTION=="add|change", SUBSYSTEM=="input", ATTRS{name}=="dotool *", ENV{ID_SEAT}="wowmidnight-dotool"
```

**Evidence.** B1 is the documented libinput knob (see §2) and was measured here on a real device (the A/B above).
B2 works through the same `device_added()` comparison quoted in §1: a device whose `ID_SEAT` is not `seat0` is
skipped by any context assigned `seat0`, which is what KWin does. Neither property reaches KWin's own code —
**KWin needs no feature for this**, which is why the fix is a udev rule and not a KWin setting. `ID_INPUT` /
`ID_INPUT_KEYBOARD` are *not* usable here: libinput never reads them (no `ID_INPUT` occurrence in the libinput
1.31 sources read; they come from udev's `input_id` builtin and are consumed by Xorg/accessibility stacks).
KWin has no ignore list of its own beyond the per-device enable below.
**Cost.** A host udev rule (root; §7 for text and commands) **plus** the container-side private udev view
(§7) — the pair is indivisible: with only the rule the slice loses its own device (measured before, and explained
by Rule 2), and with only the container change the leak remains. Operational: a device that already exists is not
affected (Rule 1), so the device must be (re)created after the rule is in place — i.e. the client container is
recreated, never KWin restarted.
**Risk to the user's session.** The property is invisible to KWin (`fuser`/`/proc/<kwin>/fd` stop showing the
node), so nothing can be typed into the focused window by this device again. Residual: the host rule is
**name-matched** (`ATTRS{name}=="dotool *"`), and the name is chosen by the container (`DOTOOL_KEYBOARD_NAME`);
a renamed device, or any *other* uinput tool, is not covered (§5).
**Container input.** Preserved only because of the private view. That view must contain a DB entry for each of the
container's own `event*` nodes — libinput skips devices whose udev entry is missing (`udev_input_add_devices()`
checks `udev_device_get_is_initialized()`), which is why the entrypoint waits for the host database to describe
all of dotoold's devices before replicating (the "settle" gate). Wine: unaffected — same device, same keycodes.
**Validation (no keystrokes).**
1. Property landed: `udevadm info /dev/input/eventN | grep -E 'LIBINPUT_IGNORE_DEVICE|ID_SEAT'` on the device's
   node (find `N` from `grep -i -A3 dotool /proc/bus/input/devices`).
2. Host dropped it: `fuser -v /dev/input/eventN` and `ls -l /proc/$(pgrep -x kwin_wayland)/fd | grep eventN` show
   no KWin holder (KWin never opened it, per `evdev_device_create`).
3. Container kept it: `swaymsg -t get_inputs` inside the slice still lists it, and
   `docker exec <slice>-client sh -c 'grep -rl LIBINPUT_IGNORE_DEVICE /run/udev/data | wc -l'` is 0 for it.
4. The A/B in §2 can be repeated verbatim as a *label*-free check of the mechanism on any device.
5. Human-only: one keystroke in-game (the agent must not).

---

### Option C — disable the device inside KWin only (no udev, no container change)

**What it is.** KWin already exposes a per-device `Enabled` property and applies it with libinput's
`send_events` mode: `Device::setEnabled()` calls `libinput_device_config_send_events_set_mode(m_device,
…SEND_EVENTS_DISABLED)` and persists the choice (`kwin/src/backends/libinput/device.cpp:246, 763-778`). In
libinput that mode calls `evdev_device_suspend(evdev)` (`libinput src/evdev.c:643-658`) — **context-local state**,
so it affects only KWin's process. The setting is persisted per device in `kcminputrc` under
`[Libinput][<vendor>][<product>][<name>]` (measured on this host: `~/.config/kcminputrc` line 4 is
`[Libinput][1133][50504][Logitech USB Receiver Mouse]`). KWin even knows such devices are virtual
(`m_isVirtual` from the `/devices/virtual/` syspath, `device.cpp:449-456`) and still does not auto-ignore them.
**Cost/risk.** No root, no files, no container change; done once per device name (the KCM, or
`qdbus6 org.kde.KWin /org/kde/KWin/InputDevice/<sysname> org.kde.KWin.InputDevice.enabled false` while the device
exists). Nothing changes for the container — a *different* libinput process. Risk: it covers **KWin only**; the
node stays on the seat and stays open by KWin; a renamed device needs the toggle again; and it hides nothing from
any other host consumer.
**Wine / container input.** Unaffected (same device, same keycodes).
**Validation (no keystrokes).** Read-only: `qdbus6 … .enabled` and the `kcminputrc` stanza. Note that `fuser`
**still shows KWin holding the node** — for C the fd check is *not* the oracle; the oracle is KWin's own property
plus the absence of any reaction (human-observed).

---

### Option D — `EVIOCGRAB` (rejected)

An `EVIOCGRAB` makes the kernel deliver events **only to the grab holder**:
`evdev_events()` does `client = rcu_dereference(evdev->grab); if (client) evdev_pass_values(client, …); else
list_for_each_entry_rcu(client, &evdev->client_list, …)` (`linux drivers/input/evdev.c:305-311`, `evdev_grab()`
at `:337-351`). A host-side grabber would therefore starve the container's own compositor, and grabbing from
inside the container steals the events from the container itself. No host process would hold one for us anyway.
Rejected as a mechanism, not as a detail.

### Option E — device cgroup tricks, `privileged`, user namespaces (rejected)

`device_cgroup_rules` only *grants* access inside the container — it is why `dotoold` can create (10:223) and
open (13:*) the device at all; it cannot subtract a kernel device from the host. There is no input namespace to
put the device in (§1). Dropping `--device /dev/uinput` and the `13:*` rule removes the container's *ability* to
create the device (a real hardening, listed in the recommended sequence) but does not hide one that exists.
`--privileged` is strictly worse; user namespaces do not help.

### Option F — use the X11 (`Xvfb`) display modes for keys (zero-change fallback)

In `headless`/`visible`/`host` the container runs its own X server and `client.sh` injects with `xdotool`, whose
events enter **that X server** (XTEST), never the kernel — this is the fallback the guard's own message
recommends (`client.sh:585, 611, 737`). Cost: the client must run in an X11 mode (`wayland`/`sway` are the cheap,
X-free ones; `headless` measured ~114 % of a core against sway's 13 %). `[INFERENCE]`: the XTEST path itself was
not re-measured here. No host change, no leak.

### Option G — a nested compositor fed by a different mechanism

This is Option A seen from the other side: the container *already* runs a nested compositor (headless sway) and
the pointer already arrives over a compositor protocol (`wlrctl`). Nothing extra is needed beyond pointing the
key path at `zwp_virtual_keyboard_v1` with a real keymap.

## 4. Recommended sequence

1. **Read-only validation first (no client container, no host change).** Re-run the §2 A/B, which needs only
   docker + a `--rm` container; capture the baseline oracles from §9. This settles the *mechanism* without
   creating anything. *(Done for this document; the recipe is in §2.)*
2. **Preferred: land Option A in the container only.** Add the injector (A2, then optionally A1), stop starting
   `dotoold`, drop `devices: /dev/uinput`, the `13:*`/`10:223` cgroup rules and the `/dev/input` + `/run/udev`
   mounts — with no uinput device there is nothing to hide, and dropping `/dev/input` also removes the container's
   *read* access to the host's real keyboard (see §5). The `client.sh` guard becomes unnecessary rather than
   load-bearing. Verify with §3-A's recipe; the human does the one keystroke.
3. **If A cannot land yet and the leak must stop now: install Option B as a pair** — the host rule (exact text and
   commands in §7) *and* the container-side private view (already drafted in the working tree). Neither half alone
   is safe: the rule alone breaks the slice's own input; the container change alone leaves the leak.
4. **After either, consider the capability trim** from step 2 as a second line of defence (it is what bounds the
   damage if a future tool re-arms the leak).
5. **Never** try to make an *existing* device ignored with `udevadm trigger --action=change` (Rule 1), and never
   restart KWin (the user's session) to pick up a rule — recreate the container instead.

## 5. Residual capability: what is removed, what is only hidden

* **Option A removes the capability for this path**: no kernel device exists, so there is no focus-following
  keystroke, no name to evade, nothing to re-arm, and no host files to keep in sync. It also lets the container
  drop `/dev/uinput`, the `13:*` cgroup rule and the `/dev/input` bind — which removes a *second*, mirror-image
  capability described below.
* **Options B and C hide the device; the capability stays armed.** What re-arms it:
  * `DOTOOL_KEYBOARD_NAME` — the rule matches `ATTRS{name}=="dotool *"`, and the name is set by the container. A
    renamed device is not hidden (and note the container-side strip matches the same pattern, so the two halves
    must agree).
  * **Any other uinput tool.** `ydotoold` creates a device named `ydotoold virtual device` (`ydotool
    Daemon/ydotoold.c:152-158`) — the name-matched rule does not cover it, and the mechanism is identical.
    `evemu`, a rebuilt `dotool`, a future helper: same class. `--device /dev/uinput` remains granted.
  * A *broad* rule is possible if the user prefers capability-level containment: match the sysfs location that
    identifies a uinput-created device rather than its name, e.g.
    `ACTION=="add|change", SUBSYSTEM=="input", DEVPATH=="/devices/virtual/input/input*",
    ENV{LIBINPUT_IGNORE_DEVICE}="1"`. Measured today: this host currently has **no** other
    `/devices/virtual/input/*` device (`grep -c "Sysfs=/devices/virtual/input" /proc/bus/input/devices` → 0), so
    on this machine the broad rule would today only affect the slices' uinput devices. It would also hide a
    *legitimate* virtual device the user might add later (Steam Input's virtual pad via uinput, accessibility
    tools, `scrcpy`), so it is a policy choice, and the container-side strip must switch from the
    `dotool*|$KBD_NAME` pattern to the same `DEVPATH` predicate to stay in agreement.
  * KWin's own `Enabled` toggle (Option C) is per name too, and covers only KWin.
* **The mirror-image capability — already granted, worth trimming.** The container mounts `/dev/input` and runs
  `seatd`+`libinput` as root with `c 13:* rwm`; as a result (a) the slice's own sway **enables every one of the
  host's real input devices on its seat** — `swaymsg -t get_inputs` in the live slice lists Power Button,
  Video Bus, the host's Keychron and Logitech receiver with `send_events: enabled` — and (b) processes inside the
  container open those nodes: measured today, `fuser -v /dev/input/event*` shows two `winedevice.exe` (wine's
  bus/HID backend) holding `/dev/input/event5`, a **host** device. In other words the container can read the
  human's real keystrokes, and the human's typing reaches the slice's compositor. Option A's step 2 (dropping the
  `/dev/input` bind) removes both directions; Options B/C do not touch them.

## 6. What this document could not measure

1. **KWin actually dropping a *container-created* device under the rule.** The mechanism is fully sourced
   (KWin assigns its session's seat; libinput skips `ID_SEAT`-mismatched and `LIBINPUT_IGNORE_DEVICE`-marked
   devices at add-time; the rule's effect from a DB file alone is *measured*), but the end-to-end check needs a
   device that is created *after* the rule is installed, i.e. a client container start with `dotoold` — which
   re-arms exactly the capability that typed into the user's session. **Not run here, by instruction.** First
   experiment after approval: install the rule, recreate one slice, then `udevadm info /dev/input/eventN`,
   `fuser -v /dev/input/eventN`, `ls -l /proc/<kwin_wayland>/fd`, and `swaymsg -t get_inputs` (all read-only),
   with the human typing one key in-game.
2. **Whether the slice still needs `dotoold`'s device at all.** `docs/dev-stacks.md` requirement #4 says wine
   binds the seat's input "only if a device exists before the client starts", but the live slice's seat already
   carries the *host's* keyboards (`get_inputs`, §5), so the requirement may be stale for the current mounts.
   If it is, Option A becomes even smaller (nothing needs to replace `dotoold` as a seat device; only the key
   *path* changes). Test: after A, or in a throwaway slice with `dotoold` disabled, have the **human** press one
   key in-game and check the client reacts.
3. **The exact device-name list `dotoold` creates.** `git.sr.ht/~geb/dotool` is behind a bot challenge
   (fetched 2026-09-29), so the names are known from the repo's own code/comments
   (`DOTOOL_KEYBOARD_NAME`, default `dotool virtual keyboard`, `client-entry.sh:61`) plus the stale DB entries
   observed in a live container, which show one keyboard and two pointer devices all matching the `dotool*`
   pattern. `[INFERENCE]` for any name beyond that prefix.
4. **KWin's exact per-device config key for a dotool device** (its vendor/product values), because the device did
   not exist at inspection time. The group *format* is measured (§3-C); the values would come from
   `qdbus6 … .vendor/.product` while the device exists.

## 7. Exact artefacts

### 7.1 Host rule (B1) — template in the repo, installed by the human

File (already in the working tree, untracked): `etc/udev/rules.d/99-wowmidnight-dotool-input.rules`, whose body is

```udev
ACTION=="add|change", SUBSYSTEM=="input", ATTRS{name}=="dotool *", ENV{LIBINPUT_IGNORE_DEVICE}="1"
```

Install / remove (root, on the host — the repo never installs it):

```bash
sudo install -m 0644 etc/udev/rules.d/99-wowmidnight-dotool-input.rules /etc/udev/rules.d/
sudo udevadm control --reload                       # rules only; no device is touched yet
# then RECREATE the client container so dotoold's devices are born after the rule:
#   ./client.sh <slice> display sway
sudo rm /etc/udev/rules.d/99-wowmidnight-dotool-input.rules && sudo udevadm control --reload   # removal
```

`udevadm trigger --action=change` is deliberately absent: libinput ignores `change` events (Rule 1).
For B2 instead, the last line of the rule becomes `ENV{ID_SEAT}="wowmidnight-dotool"` **and** the container-side
strip below must drop `ID_SEAT` as well (`sed -i -e '/^E:LIBINPUT_IGNORE_DEVICE=/d' -e '/^E:ID_SEAT=/d'`).

### 7.2 Container side (required by either B variant) — the private udev view

Already drafted in the working tree (uncommitted, from the cancelled attempt; review the diff before committing):

* `stacks/compose.client-sway.yml`: the host database moves aside to `/run/udev-host:ro` and an empty
  `tmpfs: /run/udev:mode=0755` takes its place;
* `docker/client-entry.sh` (inside the `CLIENT_SWAY` block, after `dotoold` and before `seatd`/`sway`): waits
  (bounded) for the host database to describe **all** of dotoold's devices, copies it into the private tmpfs, and
  deletes the `E:LIBINPUT_IGNORE_DEVICE=` line from the entries of the slice's own devices.

Why the copy must be complete before sway starts: libinput skips an `event*` device whose udev entry is missing
(`udev_input_add_devices()` → `udev_device_get_is_initialized()`), and after the copy, the db is never re-read.

Known cosmetic wart, measured today: the private view is a *snapshot*, so it keeps entries for devices that
disappear later (live container: 693 entries against the host's 677, six of them carrying
`LIBINPUT_IGNORE_DEVICE=1`). Those stale entries are for non-`event*` nodes (`c13:34/35` = legacy `mouse*` nodes,
`+input:input117/124/125/126`), and libinput enumerates only `event*` sysnames, so they cannot blind the slice
today. If the private view is ever rebuilt (or the rule made broad), strip by *property* or reset the tmpfs
instead of by device identity, so a recycled devnum can never inherit a stale mark.

### 7.3 Removal of the leftover on this workstation (not part of the design)

See §9 — `99-wowmidnight-dotool-test.rules` is installed; it is the same rule under a different name and must be
removed with the command in §7.1 once the design is decided.

## 8. Sources (primary, read 2026-09-29)

| Claim | Source |
|---|---|
| libinput skips devices whose `ID_SEAT` ≠ the assigned seat, defaulting to `seat0` | libinput `src/udev-seat.c` `device_added()` |
| libinput reads `LIBINPUT_IGNORE_DEVICE` at add-time, before opening the device; non-`"0"` = ignore | libinput `src/evdev.c` `udev_device_should_be_ignored()`, `evdev_device_create()` |
| udev monitor acts on `add`/`remove` only; enumeration skips un-initialised devices | libinput `src/udev-seat.c` `evdev_udev_handler()`, `udev_input_add_devices()` |
| Ignored devices do not appear in libinput (documented behaviour) | libinput docs `ignoring-devices.html`; `seats.html` (physical/logical seats) |
| Properties live in `/run/udev/data/<id>` files and are read without a daemon | systemd `src/libsystemd/sd-device/device-private.c` `device_read_db_internal()`, `device_get_db_path()` |
| `ID_SEAT` is only set for autoseat/inherited devices; ordinary input devices have none | `/usr/lib/udev/rules.d/71-seat.rules`, `73-seat-late.rules` (read on this host); `udevadm info /dev/input/event3` and `/run/udev/data/c13:67` |
| KWin assigns its session's seat to libinput | KWin `src/backends/libinput/context.cpp` `Context::initialize()` |
| KWin's per-device disable goes through libinput `send_events` and is persisted | KWin `src/backends/libinput/device.cpp` (`ConfigKey::Enabled`, `setEnabled`, `writeEntry`); live `~/.config/kcminputrc` |
| `SEND_EVENTS_DISABLED` = suspend in that libinput context | libinput `src/evdev.c` `evdev_sendevents_set_mode()` |
| uinput device identity comes from userspace (`name`/`phys`); no kernel marker, no input namespace | Linux `drivers/input/misc/uinput.c` (`UI_DEV_SETUP`); `ls /proc/self/ns` |
| `EVIOCGRAB` delivers events only to the grab holder | Linux `drivers/input/evdev.c` `evdev_events()`, `evdev_grab()` |
| seatd hard-codes the seat `seat0`, classifies devices by path and does **not** consult `ID_SEAT` | seatd `seatd/server.c`, `seatd/seat.c` `seat_open_device()` |
| wlroots takes the seat name from libseat and hands it to libinput | wlroots `backend/session/session.c`, `backend/libinput/backend.c` |
| Virtual-keyboard `keymap`/`key` reach clients unmodified | wlroots `types/wlr_virtual_keyboard_v1.c`; `protocol/virtual-keyboard-unstable-v1.xml` |
| wine derives scancodes from the raw keycode (`key2scan`), keysyms only for char tables | wine `dlls/winewayland.drv/wayland_keyboard.c` |
| `wtype` renumbers keycodes positionally (why it was rejected) | wtype `main.c` (`upload_keymap`, `type_keycode`) |
| `wayvnc` uploads a real `pc105` keymap and sends `keycode - 8` | wayvnc `src/keyboard.c`, `src/main.c` |
| `ydotoold` names its device independently of dotool | ydotool `Daemon/ydotoold.c` |
| A DB-file property alone removes a device from libinput | **measured on this host** (§2, A/B with `libinput list-devices`) |
| Client container mounts/devices, guard, dotoold start order, private view draft | `stacks/compose.client-sway.yml`, `docker/client-entry.sh`, `client.sh`, `docs/dev-stacks.md` §Client slice |

## 9. Host state of this workstation, as measured

* **A host rule is installed that this design did not put there:**
  `/etc/udev/rules.d/99-wowmidnight-dotool-test.rules` (root, 1927 bytes, dated 2026-09-29 20:28) — the cancelled
  `DotoolIsolate` job's test copy of the same rule, still active. Its own header says it should be
  `99-wowmidnight-dotool-input.rules`; the repo template is that file. It was **not** created, modified or removed
  by this work (no root available to remove it). Remove with
  `sudo rm /etc/udev/rules.d/99-wowmidnight-dotool-test.rules && sudo udevadm control --reload`, and install the
  template only together with the container-side change.
  **Update 2026-10-02:** the rule was removed by the operator; no wowmidnight udev rule exists on this host
  any more.
* No `dotool` device exists on the host at the time of writing: `grep -c dotool /proc/bus/input/devices` → `0`
  (the live `wow-dotoolseal-client` slice's `dotoold` is a zombie, so its devices are gone).
* `fuser -v /dev/input/event*` shows only two `winedevice.exe` holders of `event5` (a container process holding a
  host node — §5); KWin holds no `event*` node (`ls -l /proc/3146/fd | grep -c event` → 0).
* `loginctl list-seats` → a single seat, `seat0`.
* Containers running (none created by this work; the `--rm` validation container is gone):
  `wow-dotoolseal-client`, `wow-addoniso-client`, the 252/221 slices' servers, `wowmidnight-*`, buildkit.
* Repo state: `git status --short` shows ` M docker/client-entry.sh`, ` M stacks/compose.client-sway.yml`,
  `?? etc/udev/` — i.e. exactly the files this document reports; `docs/client-input-isolation.md` is new.
  No host file was created, modified or removed by this work.
