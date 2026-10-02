# Does the client container still need the host's input devices? The seatless arm, measured (2026-10-01)

The measurements behind the 2026-10-01 decision to delete every Xvfb/X11/VNC path from the client
slice and to hold the seat's input capabilities in the container instead of borrowing the host's
devices. Companion to [`client-shot-speed-2026-10-01.md`](client-shot-speed-2026-10-01.md) (what a
client screenshot costs) and [`slice-dev-speed-2026-10-01.md`](slice-dev-speed-2026-10-01.md) (the
slice's own start-up budget). Nothing here is current guidance - for that read
[`AGENTS.md`](../../AGENTS.md), [`docs/dev-stacks.md`](../dev-stacks.md),
[`docs/client-input-isolation.md`](../client-input-isolation.md) and `skill://wow-client-slice`.

The task's own words (user, 2026-10-01): *"resume the wip, then start a task to investigate if the
project's tools still use or reference xvfb, because it shouldn't - we should be using wayland in the
client containers now."*

## 1. The audit: the default was already Wayland, the alternatives were still live X11

A read-only scout classified every `xvfb`/`Xvfb`/`x11vnc`/`xdotool`/`DISPLAY=:99` reference in the
repository. Verdict, verbatim:

> The client container's *default* path today is Wayland (container-local headless **sway** +
> winewayland.drv); Xvfb is still LIVE as a supported mode (headless/visible) and as the automatic
> fallback when the host cannot seat sway. The user's belief is correct for the default, not for the
> whole client path.

Five display modes were reachable (`headless` | `visible` | `host` | `wayland` | `sway`), selected by
`CLIENT_DISPLAY_MODE` from the slice `.env`, and **the container's entrypoint branched on env rather
than on the mode name** - one file held the Wayland early-exit, the sway block and the Xvfb
fallthrough within 120 lines. 39 live sites in all: `docker/client-entry.sh` (Xvfb start, `xdpyinfo`
readiness, `x11vnc`), `docker/Dockerfile.wowclient` (both package sets in one image),
`docker-compose.yml` (`XVFB_W`), `client.sh` (eleven two-branch sites: `cx`, `shot`, `record`, `key`,
`type`, `click`, `enter-world`, `addon dump`, the bar capture, the geometry probe, `compose_files`),
`stack.sh` (the seatability probe and the mode default), `tools/client-testing/*`
(`lfg-queue-shot.sh`, `window-probe.py`'s x11 backend, `read-state.py`'s `BOX_IM`) and the
`wow-client-slice` skill's mode table.

Three residues it named that no code *reader* would have found:

| residue | detail |
|---|---|
| **a dead knob** | `XVFB_D` is read by the entrypoint and written by nobody - the only occurrence in the repository is that read |
| **an orphan driver** | `tools/client-testing/lfg-role-probe.sh` is X11-only (`export DISPLAY=:99`, `xdotool`, `import -window root`), has no sway branch and **no in-repo caller** - `client.sh queue-shot` calls `lfg-queue-shot.sh` |
| **stale docs** | `docs/client-input-isolation.md` described a `dotoold` step the entrypoint had already dropped, and cited `client.sh:585,611,737` for a guard that had moved to `:87-91` |

## 2. The question the modes had hidden: what is the host's `/dev/input` still *for*?

Only one of the three 2026-09-28 sway requirements was about the GPU. The other two existed to put
**the host's real keyboards and pointers** on the container compositor's seat:

* `-v /dev/input:/dev/input` + `-v /run/udev:/run/udev:ro` + `--device-cgroup-rule 'c 13:* rwm'` +
  `--group-add $(getent group input | cut -d: -f3)`;
* `seatd` with `SEATD_VTBOUND=0`, because wlroots only builds its libinput backend inside a
  libseat session.

The reason was a wine binding rule, and it is in wine's own source: `dlls/winewayland.drv/wayland.c`
`wl_seat_handle_capabilities` binds `wl_keyboard`/`wl_pointer` from the **capability bit** alone and
**destroys them for good** when the bit goes away. A device-less seat therefore looks exactly like
"the client ignores input" for every injection mechanism, and a *transient* injector (one process,
one device, then exit) can never bring input back - by the time its device exists, wine has already
dropped its object.

If the capability is all wine reads, then the host's devices are only needed to *assert* it - and
the compositor's own virtual-device protocols can assert it too. Two experiments tested that, both
on a client slice with the tooling unmodified (no build, no source edit, no commit, slice reaped).

## 3. Experiment 1 (`virtseat`): rendering and keys yes, buttons no - one arm left open

Seatless precondition, verbatim: seatd killed, sway restarted with `WLR_BACKENDS=headless` (the
`,libinput` element dropped, every other entrypoint variable identical), `swaymsg -t get_inputs` ->
`[]`, `swaymsg -t get_seats` -> `{"name":"seat0","capabilities":0,"focus":5,"devices":[]}`,
`fuser -v /dev/input/event*` -> exit 1 with no output, and a `/proc/*/fd` sweep over `/dev/input/*`
-> `NONE`.

* **Rendering**: unaffected. `./client.sh virtseat shot` -> *"geometry : undecorated and exactly
  1280x720 at 0,0 - coordinates are exact"*, and the PNG shows the character list with **Enter
  World**.
* **Keys**: work, but only with the virtual keyboard **already on the seat**. Same-flush
  create+key -> `13119 px` (1.4 %, the ambient floor); `keyinject sleep 1500 key k:50` -> `86291 px`
  (9.4 %) with the world map and quest log visibly open; a persistent keyboard holder
  (`keyinject sleep 180000`) plus `./client.sh virtseat key Return` -> `characters.online = 1` for
  the client's account.
* **Pointer motion**: works. After `wlrctl pointer move -10000 -10000; wlrctl pointer move 1059 125`
  the game's **own gauntlet cursor** is rendered at the commanded position (~(1052,118) in a
  `200x140+980+60` crop) - so winewayland binds the seat's `wl_pointer` and consumes motion.
* **Pointer buttons**: **no reaction** in five attempts, all at the 1.4-2.0 % ambient floor (backpack
  1253/1255,650/652 1.6 %; LFG eye 1059,125 with the cursor visibly on target 1.4 %; right-click
  minimap 1160,125 0.99 %; right-click own unit frame 280,435 1.6 %) - even though the persistent
  pointer holder was verified on the seat (`swaymsg -t get_inputs` -> `0:0:wlr_virtual_pointer_v1
  type pointer`; `get_seats` capabilities 3) before every attempt.

The run named its own gap, and it is the whole reason the verdict was wrong:

> `wlrctl` cannot chain, so no click ever came from the device that moved the cursor:
> `wlrctl pointer move 10 10 click left` -> `"Extra argument: 'click'"` / exit=1 ... This is the one
> hypothesis left open for the click path.

`client.sh`'s then-current `click` was three separate `wlrctl` invocations, i.e. **three transient
devices** - motion from one, press and release from others. Nothing had yet asked a *single*
persistent device for motion and button together.

## 4. Experiment 2 (`clickseat`): one persistent device, and the button lands

Same seatless precondition, plus a purpose-built holder: a container-local python3 Wayland client
(binds `wl_seat` + `zwlr_virtual_pointer_manager_v1` + `zwp_virtual_keyboard_manager_v1`, creates
**one** persistent virtual pointer and **one** persistent virtual keyboard, uploads a real
evdev/pc105/us keymap, and serves `move_abs`/`move`/`press`/`release`/`frame`/`sync` on a fifo).

The seat, mid-press: capabilities **3**, devices `[wlr_virtual_keyboard_v1 (keyboard),
wlr_virtual_pointer_v1 (pointer)]`, no libinput device at any point. What wine saw, from its own
`WAYLAND_DEBUG`: `wl_seat#21.capabilities(1)` then `wl_seat#21.capabilities(3)`, and it **stays** at
3 - so winewayland keeps its `wl_pointer#70` for the whole session:

```
[2579613.608] {winewayland} wl_pointer#70.motion(3516175, 640.00000000, 400.00000000)
[2580201.268] {winewayland} wl_pointer#70.button(22, 3516763, 273, 1)     <- right press (drag start)
[2580264.328] {winewayland} wl_pointer#70.motion(3516826, 730.00000000, 400.00000000)
[2580588.408] {winewayland} wl_pointer#70.button(23, 3517150, 273, 0)     <- right release (drag end)
```

And the game acts on it (changed pixels, threshold 16/255, of 921600; the run's own ambient floor is
the first row):

| arm | changed pixels | libinput-present control |
|---|---|---|
| in-world ambient floor (frame to frame) | 0.43 % / 0.61 % | 0.32 / 0.31 / 0.27 % |
| **RIGHT-button drag** (`press 273` + 2×`move 90 0` + `release`) | **12.49 %** | **12.47 %** |
| the same motion with **no** button held | 0.82 % | - |
| press+release with no motion | 1.00 % | - |
| keyboard Return via the persistent virtual keyboard | `characters.online = 1` | also 1 |

12.49 % against 12.47 % is the whole result: the seatless state is **behaviourally identical** to
the libinput-present one. The rotation is the button, not the motion, and it needs motion and button
to come from **one device**.

Honest limits the run stated itself:

* **UI-element activation was not achieved in either state.** Enter World (640,642), the minimap
  (1150,110) and the backpack (1254,651) produced no UI change, seatless *and* with libinput
  present, with the persistent pointer *and* with `wlrctl` - so the failure is not a property of the
  seat. The absolute position the WoW UI hit-tests (as opposed to the relative motion the camera
  uses) was not isolated, and the character-select hover highlight turned out not to be a usable
  oracle (2023 of 12084 pixels changed inside the candidate button rect - the cursor sprite). The
  in-game click path that *is* measured working under sway is item 321's Dungeon Finder flow
  (`queue-shot --role tank` -> `CMSG_DF_JOIN ... roles: 2`), which is the oracle the acceptance run
  should use.
* No `WINEDEBUG=+win` trace: "the game acts on the button" rests on the camera rotation.
* Axis/scroll, keys other than Return, and two pointers at once were not tested.

## 5. What this settles

1. **The host's input devices can go.** No `/dev/input`, no `/run/udev`, no `c 13:* rwm`, no `input`
   group, no `seatd`, no uinput, no host udev rule. The seat's capabilities are asserted by two
   container-local virtual devices that simply **stay alive**: `docker/client-inputd.c` (one virtual
   keyboard to hold KEYBOARD, one virtual pointer for the pointer commands, served on
   `/state/input.fifo`), with `keyinject` unchanged for keys.
2. **The input path is now one the host cannot see at all** - which makes the human's live view inert
   by construction rather than by policy. The view (`./client.sh <slice> watch`) is
   `wf-recorder` in the container piped into the host's `mpv --vo=wlshm` with input handling off; the
   human watches, and nothing they press can reach the seat because no host device is on it.
3. **The X11 modes have nothing left to offer.** `headless`/`visible`/`host` are deleted with the
   Xvfb stack, the `vnc` op and the seatability fallback; the two surviving modes are `sway` (the
   agent's, now the unconditional default) and `wayland` (the human's, unchanged).
