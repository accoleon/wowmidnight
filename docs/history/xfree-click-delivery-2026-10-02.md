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

The slice was left running (the user was watching the live view); its raw artifacts live under
`stacks/active/clicktrace/`. **Both the state dir and the branch die with a reap** - which is why this file
and ROADMAP row 326 carry the readings.
