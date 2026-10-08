# The click on the X-free client: delivery is proven, the app's cursor never follows

2026-10-02. Item 326 (`ROADMAP.md`) was the last thing open from item 325's acceptance: a `click` on the
X-free `sway` client reached the compositor but no game-side reaction followed. This file records the run
that closed the *delivery* half of that question and moved the failure to the client side. Slice
`clicktrace` (`--bots 1 --with-client --launch`, sway mode, branch `slice/clicktrace` @ `969594d14f`); the
whole run is one instrument: `WAYLAND_DEBUG=1` on the **game's own wine process**, stderr to the
bind-mounted `/state/wayland-trace.log` (7.6 MB, kept).

## Delivery is proven, at exactly the commanded coordinate

```
[ 801716.739] {winewayland} wl_pointer#25.motion(40392984, 640.00000000, 650.00000000)
[ 801716.787] {winewayland} wl_pointer#25.button(22, 40392984, 272, 1)     <- evdev 272 = left press
[ 801776.855] {winewayland} wl_pointer#25.button(23, 40393044, 272, 0)     <- release, 60 ms later
```
and in world, at the addon-reported Find Group centre:
```
[1106030.000] {winewayland} wl_pointer#25.motion(40697297, 383.00000000, 495.00000000)
[1106030.038] {winewayland} wl_pointer#25.button(2713, 40697297, 272, 1)
[1106090.162] {winewayland} wl_pointer#25.button(2714, 40697357, 272, 0)
```

An unprefixed `{winewayland}` line is an **incoming** event (the compositor told the client), and
`wl_pointer#25` is the same object for the whole session - nothing in the seat-capability path drops it.
`enter-world`'s own click produced the same `motion(..., 640.0, 650.0)` + button pair, after which the
tool printed `the click did not enter the world - sending Return (keyinject, compositor-scoped)` and then
`in world: Amelia is online` - i.e. the world entry came from the `key Return` **fallback**, not the
click. So:

- the daemon's `move_abs` -> relative `move` arithmetic is **cleared**: the absolute target arrives exactly;
- "does the click reach wine on this path" is **answered: yes**;
- the seat-capability bind was never the suspect and stays cleared.

Controls: the relative form still rotates the camera (`magick compare -metric AE` = 11961.2/921600 =
**1.30 %** against a 0.43-0.61 % ambient floor), and the hand-written
`printf '...' > client-state/input.fifo` puts byte-identical content on the wire.

## What fails, and it is on the app side

| probe | result |
|---|---|
| the addon's `cursor oracle` (`GetCursorPosition()` as UI -> screen) | `1258.7,1.1 UI -> 1180.0,719.0 screen`, **identical before and after** the bare click; the UI y stays pinned at ~1.1 |
| a bare fifo `click 640 650` after `/camp`, no `enter-world` (so no `key Return` can occur) | the trace shows `.button(2147, ..., 272, 1)` / `(2148, ..., 272, 0)`, and `characters.online` = 0 at all 20 samples over 40 s |
| in world, a click at the addon-reported, shown/enabled `LFDQueueFrameFindGroupButton` (centre 383,495, `OnClick`-script true) | 0 `CMSG_DF_JOIN` |

So *relative* pointer input reaches the game (the camera turns) while the *absolute* position does not
(the client's own cursor never moves). That is the open question, and it is client-side.

## The reading the run's own summary got wrong

The slice's summary concluded that `wl_pointer.enter` never fires for the game's toplevel and that the
game's toplevel is `wl_surface#31`. The trace does not support that - and this was checked against the
raw file, not taken on trust:

```
-> xdg_wm_base#9.get_xdg_surface(new id xdg_surface#42, wl_surface#3)
-> xdg_toplevel#39.set_title("World of Warcraft")        set_app_id("steam_proton")
-> xdg_wm_base#9.get_xdg_surface(new id xdg_surface#47, wl_surface#3)
-> xdg_surface#47.set_window_geometry(0, 0, 1288, 732)
```

- exactly **two** `get_xdg_surface` calls exist, and **both bind `wl_surface#3`**; `wl_surface#31` has no
  `xdg_toplevel` at all (it carries a `wp_content_type_v1`, the video-content role);
- the single `wl_pointer.enter` is for that surface: `wl_pointer#25.enter(20, wl_surface#3, 100, 100)`
  (`left`/`leave` count 0) - the (100,100) is where the pointer was, not a window's position;
- the toplevel geometry is `1288x732` while the buffer is 1280x720
  (`wp_viewport#28.set_source(0,0,1280,732)` / `set_destination(1288,732)`), and the client's UI space is
  **1365.33x768** (x0.9375).

So "no pointer enter for the game" is **not** the mechanism. Whether the toplevel on `#3` is the game's
window or the launcher's is not settled by the trace alone, and nothing here establishes the app-side
cause.

## Next instrument

Ask the app which of the two it tracks: read the addon's `cursor oracle` after a **relative** injection
(`move dx dy`, which the drag proves the game consumes) versus after `move_abs x y`, and correlate with the
toplevel geometry above (`set_window_geometry` 1288x732 vs the 1280x720 buffer vs the UI's 1365.33x768).
If the cursor follows relative motion but never the absolute one, the defect is in the absolute-position
path (winewayland's surface-local -> window mapping), not in the click.

## Reproduce

```bash
./stack.sh new clicktrace --bots 1 --with-client --launch
./client.sh clicktrace watch                       # inert live view
# WAYLAND_DEBUG=1 on the game process only, stderr -> client-state/wayland-trace.log
./client.sh clicktrace click 640 650
grep -aE 'wl_pointer#[0-9]+\.(motion|button|enter|leave)' stacks/active/clicktrace/client-state/wayland-trace.log
```

The slice was left running (the user was watching the live view) and then reaped; its state dir and its raw
7.6 MB trace went with it. The excerpts survived on branch `slice/clicktrace` @ `e8bca047c2`, **which has
since been pruned too**: `MBI-326-EVIDENCE.txt` was raised out of the release tree's top level on
2026-10-08 (item 373) to `docs/evidence/mbai-h2h/`, which is why this file and ROADMAP row 326 now carry
the readings as well.

## The follow-up probe (slice `cursormode`): the app's cursor is delta-driven, not absolute

The question the trace above left open: does the client's own cursor follow a *relative* injection but not
an absolute one? Read in world through the addon's `GetCursorPosition()` oracle (branch `slice/cursormode`
@ `344ded8a0e`, pruned since; `MBI-326-CURSOR.txt`, now `docs/evidence/mbai-h2h/MBI-326-CURSOR.txt`):

| injection | `GetCursorPosition()` read-back |
|---|---|
| pristine, on entering the world | `1258.7,1.1 UI -> 1180.0,719.0 screen` (the corner) |
| baseline after a `/camp` round trip | `0.0,128.0 UI -> 0.0,600.0 screen` |
| **relative** `move 60 40` x3 | `469.3,1.1 UI -> 440.0,719.0 screen` - it **moves** (screen x 0 -> 440) |
| **absolute** `click 640 650` | `960.0,148.3 UI -> 900.0,581.0 screen` - **not** the clicked point |
| the same `move_abs 640 650` from a different history | `490.7,74.7 UI -> 460.0,650.0 screen` |
| drag (`button 273 1` + `move` x3 + `button 273 0`) | `938.7,74.7 UI -> 880.0,650.0 screen` |

**Decisive repeat**: from `490.7,74.7`, `move_abs 500 400` three times in a row read back the same
`382.0,608.0` every time (no change at all), while `move_abs 501 400` - a 1-px change - jumped it to
`535.3,534.7`. An absolute target the compositor is already at produces **no event**, and a changed one
produces a delta-driven jump. So the app integrates the pointer **deltas** wine delivers (its own estimate:
relative motion ~3x scaled) and never adopts the absolute surface coordinate. That is exactly why
`click X Y` cannot activate a control at (X,Y), and why `enter-world` only ever worked through its
`key Return` fallback.

The first candidate is in the slice's own prefix (`stacks/active/cursormode/client-prefix/pfx/user.reg`):
**wine's pointer acceleration is on** - `"MouseSpeed"="1"`, `"MouseThreshold1"="6"`,
`"MouseThreshold2"="10"`, `"MouseSensitivity"="10"`. It scales relative motion, which fits the ~3x, but it
is **not on its own a sufficient explanation**: the anomaly to explain is that the app *integrates deltas
at all*, and a plain acceleration curve would still let an absolute-positioned pointer land on the target.
**The block is inherited, not set by any run**: `stacks/client-template/prefix/pfx/user.reg` carries the
identical four values; `stack.sh:239-248` (re)builds that template by reflink from `CLIENT_PREFIX_SRC`
(default `$HOME/.local/share/Steam/steamapps/compatdata/3631701727` - the human's own Steam prefix, whose
`pfx/user.reg` carries the same block: a Proton default), and `stack.sh:652` reflinks the template into
every slice's `client-prefix/`. So a fix can only be *durable* in the launch path (`client.sh` / the client
entry doing the `wine reg add` before the game starts): a slice copy dies with the reap, a template-only
edit is regenerated from `CLIENT_PREFIX_SRC`, and the human's own prefix must be left alone.
So the test reports both arms - `MouseSpeed=0` with zeroed thresholds and flat `SmoothMouse*Curve`, then the
same oracle probe, plus the payoff check (a bare `click 640 650` at the character list). **Both arms were
then run: acceleration is *not* the cause, and the closed loop does not activate the control - see the
section at the end of this file.** A second arm answers the alternative: a closed-loop *relative* placement
(`move dx dy`, re-reading the oracle until it reports the control's centre, then a bare press) - if that
activates the control, the only defect is `click`'s absolute form and a closed-loop relative driver is the
working one.

## Acceleration ruled out; the mechanism is winewayland's relative pointer (`cursormode`, second arm)

`MouseSpeed`, `MouseThreshold1`, `MouseThreshold2` were set to 0 (REG_SZ) and flat
`SmoothMouseXCurve`/`SmoothMouseYCurve` added in the slice's `client-prefix/pfx/user.reg`, keeping only the
file edit (the run reports that a live `wine reg add` alone did not survive the client restart), and
confirmed with `wine reg query 'HKCU\Control Panel\Mouse'`. Result:

- the four oracle arms are **byte-identical** to the pre-fix run - baseline `1180.0,719.0 screen`;
  relative `move 60 40` x3 -> `880.0,719.0`; `click 640 650` -> `460.0,581.0`; `move_abs 500 400` three
  times -> `382.0,608.0` each, then a 1-px change -> `535.3,534.7`;
- the payoff failed: `click 640 650` at the character list with acceleration off, 30 samples over 30 s,
  `characters.online` 0 throughout.

So acceleration is **not** the cause. What the `WAYLAND_DEBUG` trace shows instead: winewayland binds
`zwp_relative_pointer_manager_v1` and creates a `zwp_relative_pointer_v1` on the game's `wl_pointer#25`:

```
-> wl_registry#2.bind(15, "zwp_relative_pointer_manager_v1", 1, new id [unknown]#10)
-> zwp_relative_pointer_manager_v1#10.get_relative_pointer(new id zwp_relative_pointer_v1#26, wl_pointer#25)
```

(`confine_pointer` / `lock_pointer`: zero hits.) The app is therefore fed **relative** motion, which is
exactly the delta-driven cursor measured above.

**Closed-loop relative placement** (`move dx dy`, no absolute form) toward the shown/enabled
`ScenarioQueueFrameFindGroupButton` (`screen=398,455-525,476 centre=462,465 factor=0.9375`): the oracle can
be walked into the rect, but the response gain varies **0.1-6.6 UI px per injected px** for equal steps - it
oscillates and saturates at the window edges - and a press made while the oracle reported the cursor
**inside** the rect sent **no** `CMSG_DF_JOIN` (an off-rect press likewise). So the hit-test is divorced
from the app's own reported cursor: a second, separate unknown.

Next instrument: `WINEDEBUG=+message` (or `+win`) on the game process across one click, to see whether wine
delivers `WM_MOUSEMOVE`/`WM_LBUTTONDOWN` (and `WM_INPUT`) to the game's window and with what client
coordinates - "never reached the window's message queue" and "arrived and the game ignored it" are
different findings with different fixes.

## Decision (2026-10-02, user): parked

Item 326 is **parked** on the user's call, recorded verbatim: *"Park the issue for now, I don't think I'll
use this mode (visible, passive window, agent-driven) as frequently. Note it."*

Nothing here is a regression or a broken mode: the X-free `sway` client is input-isolated and its keyboard
path, `enter-world`'s `key Return` fallback, screenshots, recording and the live view all work. What is
unavailable is injecting an **absolute** pointer position, so the click-driven oracles (the LFG family,
items 243/321/322) stay off this path. If it is ever resumed, the next instrument is `WINEDEBUG=+message`
on one click - wine's win32 message queue is the last unread layer.

## RESOLUTION (2026-10-04): the absolute warp works; the delta result belonged to the deleted fifo path

Item 328 reopened what item 326 parked, and the finding above turned out to be a property of the
**deleted fifo path**, not of the compositor. The `move_abs` form measured here was the old
`zwlr_virtual_pointer_v1_motion_absolute` written into `/state/input.fifo`, and winewayland collapsed
that into the relative-pointer deltas it had already bound. The restored path does not use it: motion
is an **absolute seat-cursor warp** through sway's own IPC (`swaymsg seat - cursor set X Y`), which the
compositor turns into a surface-local `wl_pointer.motion`, and wine adopts it to the pixel **even while
it holds a `zwp_relative_pointer_v1`** (relative mode). A press/release still goes over
`/state/input.fifo`; `client.sh` exposes the whole thing as `click`/`move`/`button`.

Measured on branch `slice/mouse-verify` (`docs/evidence/mouse-verify/EVIDENCE.md`):

* **7/7 warps adopted exactly** - the warp lands on the commanded pixel, with no delta integration;
* clicking **Enter World** enters the world (no `key Return` fallback);
* clicking the Dungeon Finder's **Find Group** emits **`CMSG_DF_JOIN`** - the control the closed-loop
  relative placement above could never activate;
* a **right-drag turns the camera** (11.7x-31.5x frame diff);
* **isolation probes unchanged**: no `/dev/input`, no `/run/udev`, no uinput, no host socket/device.

The `WINEDEBUG=+message` instrument parked at the end of the original narrative was not needed, and
neither was the `QueueProbe` addon a slice built while the pointer was still missing - it exposed a
UI-free queue route (`/wth qsettype` + `/wth qjoin2`), but joining a group is simply a click, so it
was **removed as a needless workaround** (user, 2026-10-04): `key i` opens the Group Finder, then
`./client.sh <slice> click <x> <y>` clicks the dungeon row and the Find Group button. An LD_PRELOAD
shim hiding
`zwp_relative_pointer_manager_v1` (`docker/no-relptr.c`) was tried and is **deleted as unnecessary**:
the warp is adopted under the relative pointer, so no shim is part of the supported path.
