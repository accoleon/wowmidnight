# Client slice input oracles on the X-free path - what works, what does not (slice `xfreeinput`, 2026-10-01)

Slice `xfreeinput` (`slice/xfreeinput` @ `012e8296ec`, `bots=8`, `withClient=true`, display mode
**sway**), 2026-10-01 21:47-22:05. Every number below is from this run; the frames cited by name are
copied into this directory as `.jpg` (the originals live in the slice's `client-evidence/` while the
slice lives).

Setup line, verbatim (`./stack.sh logs xfreeinput --grep 'display mode'`):

```
display mode: sway - X-free and the agent's default: a container-local compositor
                running the headless backend only (winewayland, no X server at all,
                no /dev/input and no seatd - client-inputd holds the seat's devices).
```

`./client.sh xfreeinput launch --wait 300` -> **37.0 s** to the character list (`sockets: 1119 8181
8185`); `geometry` -> `verdict : exact` (all six checks `ok`, rc=0); seat `capabilities 3` with
`wlr_virtual_pointer_v1` + `wlr_virtual_keyboard_v1` (no libinput device, no `/dev/input`).

## Fact 1 - the fifo permission fix, end to end: **CONFIRMED**

| observable | value |
|---|---|
| `ls -l stacks/active/xfreeinput/client-state/input.fifo` | `prw------- 1 accoleon accoleon 0` |
| inside the container | `prw------- 1 1000 1000` |
| `inputd.log` | `ready` |
| `./client.sh xfreeinput enter-world` | `clicked 640,650 button left`, rc=**0** |
| `characters.online` for account 1 | 1 (`Amelia is online`) |

No EACCES anywhere; every host-side write below landed. **The click itself, however, did not enter
the world** - `enter-world` printed `the click did not enter the world - sending Return (keyinject,
compositor-scoped)` and the `key Return` fallback is what put the character in the world. That is
arm (A), not a permission problem.

## (A) Pointer placement - both variants land the cursor, neither activates a UI element

Frame to compare: whole-frame `AE` = pixels differing (ImageMagick `compare -metric AE`); the
"cursor-free" sub-rect excludes the client's own cursor sprite, which is drawn where we command it.

**The client draws its own software cursor at the commanded point.** `grim` does not request the
overlay cursor, so the gauntlet in the captures is the *client's* cursor: it sits exactly on the
Enter World button after `move_abs 640 650` (`cursor-zoom.jpg`) and exactly on Find Group after the
relative placement (`btn-b.jpg`). So position *is* delivered; the hit-test is what does not react.

### Character select (client relaunched; `amazing` button rect measured from the pixels: ~(527,618)-(755,672); tool point (640,650) is inside)

| arm | exact bytes written to `/state/input.fifo` | observable | verdict |
|---|---|---|---|
| ambient control | none | whole `AE 13265` (1.44 %, animated 3D background), button sub-rects **0 px** | button art is static -> a 0 there is a real "no highlight" |
| **a** | `move_abs 640 650 / frame / button 272 1 / frame / sleep 60 / button 272 0 / frame` | cursor-free left of the button **0 px**; the 188 px that did change are a gauntlet-shaped sprite; `online=0` | **no activation** |
| **b** | `move -100000 -100000 / frame / move 640 650 / frame / button 272 1 / frame / sleep 60 / button 272 0 / frame` | button rect 0.8 px, cursor-free **0 px**; `online=0` | **no activation** - the relative clamp does reach (640,650) |

Minimum sequence that worked: **neither**; no extra `frame`/`sleep` helps (the shipped `click` already
carries `frame` around both the press and the release).

### In-world (Dungeon Finder opened with `key i`; Find Group verified at (383,495))

| arm | bytes | observable | verdict |
|---|---|---|---|
| **a** | `move_abs 383 496 / frame / button 272 1 / frame / sleep 60 / button 272 0 / frame` | whole `AE 2064` (0.22 %) vs ambient `1149` (0.125 %); cursor-free button interior **0 px**; `CMSG_DF_JOIN` 0 -> 0 | **no activation** |
| **b** | `move -100000 -100000 / frame / sleep 100 / move 383 496 / frame / sleep 100 / button ...` | same; `CMSG_DF_JOIN` 0 -> 0 | **no activation** |
| hover-away / hover-back | `move_abs 900 300` then `move_abs 383 496` | cursor-free button interior **0 px** | **no hover highlight** |
| action-bar hover | `move_abs 370 568`, 1.5 s | tooltip region **0 px** | **no UI hit-test at all** |
| control right-drag | `move_abs 640 360 / frame / button 273 1 / frame / 2x move 90 0 / frame / button 273 0` | whole `AE 12367` (1.34 %) ~10x the ambient floor | the button *does* reach the 3D handler |

### What `WAYLAND_DEBUG=1` shows wine receives (the decisive measurement)

The log was truncated immediately before the injection, then:

```
[1753412.137] {winewayland} wl_pointer#25.motion(6984940, 600.00000000, 400.00000000)
[1753412.145] {winewayland} wl_pointer#25.frame()
[1753930.343] {winewayland} wl_pointer#25.motion(6985459, 620.00000000, 420.00000000)
[1754449.002] {winewayland} wl_pointer#25.button(30, 6985978, 272, 1)
[1754478.209] {winewayland}  -> zwp_pointer_constraints_v1#11.confine_pointer(new id zwp_confined_pointer_v1#76, wl_surface#3, wl_pointer#25, wl_region#75, 2)
[1754509.141] {winewayland} wl_pointer#25.button(31, 6986038, 272, 0)
```

* Motion arrives with **exactly the commanded coordinates**; the press arrives with the correct
  evdev code. So the client-side hypothesis "an absolute placement is dropped in-world" is
  **refuted**: `wl_pointer.motion` is delivered, and the client's own cursor is drawn from it.
* Isolation (each 1.2 s window, log truncated before each): idle -> `pointer=0 confine=0`;
  **motion only** -> `pointer=2 confine=0`; **press+release with no motion** -> `pointer=4 confine=0`.
  The `confine_pointer` request appears only for press **+** motion, i.e. it is the client's *drag*
  reaction, not a per-click one.
* Wine binds `zwp_relative_pointer_manager_v1` for the pointer, and puts the client area in a
  **subsurface**: `wl_subsurface#50.set_position(0, 0)`, `place_above(wl_surface#3)`,
  `wp_viewport#33.set_destination(1280, 720)`, with `wp_fractional_scale_v1#49.preferred_scale(120)`.

### A UI click *does* activate a UI element - the coordinate hit-test is the open problem

At character select, `move_abs 680 380` + press/release **changed the selected character**
(Amelia -> Chana, `AE 181664` = 19.7 % of the frame, `cs3-neutral`/`cs3-clickrow`), and a second
click at `move_abs 1100 432` changed it again (to Kath - the character `enter-world`'s Return then
took into the world). **So button delivery to the UI works; the exact tool coordinates are what
miss.** A 4-point hover sweep (`x=1100`, `y` = 150/250/380/500) could not pin the mapping because
the list re-scrolls the selected row into view between shots - the mapping is left open, with the
measurement above as the only calibration.

## (B) Shifted characters: `type` drops the whole character; a held chord works

Chat transcript read from `20261001-220330-type-all.png` and `20261001-2204*` shots:

| command | line that appeared | verdict |
|---|---|---|
| `./client.sh xfreeinput type 'hello'` | `05:03 [Kath] says: hello` | plain text fine |
| `./client.sh xfreeinput type 'aaa(bbb)ccc'` | `05:03 [Kath] says: aaabbbccc` | **the parens are gone entirely** - this is a *missing character*, **not** an unshifted `9`/`0` |
| `./client.sh xfreeinput type 'aaa9bbb0ccc'` (control) | `05:03 [Kath] says: aaa9bbb0ccc` | digits fine, so the plumbing is sound |
| `key Return` / `key shift+9` / `key shift+0` / `key Return` | `05:04 [Kath] says: ()` | **the held chord works** |

Mechanism (read from `docker/keyinject.c`): `type_codepoint()` presses the modifier via
`press_mods_for()` and then taps the base key in a **separate** `send_key()`, so the base key is sent
with the modifier held *in the same millisecond* as the modifier's own event (`now_ms()` is
millisecond resolution); the character is then lost entirely rather than mis-shifted. The explicit
chord works because the virtual keyboard holds the modifier across the base key (`key shift+9` ->
`keyinject key k:42+k:10`).

### Two traps found in the tooling's own argument handling

* `client.sh key k:28` **fails**: `error: unknown key 'k:28' - name a key (Return, alt+F4, a) or
  k:<evdev keycode>`. The error message advertises the `k:<evdev keycode>` form that `evdev_key()`
  rejects (`*[!0-9]*) return 1`). `client.sh key` takes key *names* (`Return`, `shift`) or a bare
  evdev number; `k:` is `keyinject`'s own syntax.
* `client.sh key k:42 k:10` is **two separate taps** (`inject_key` per argument, each a full
  press+release), so Shift is released before `9` and no chord is produced. The chord form is
  `key shift+9` (or `alt+F4`).

## Not obtained (plainly)

* No `CMSG_DF_JOIN` line exists in this run's worldserver log at all - step 5 (`queue-shot --role
  tank`) was **not run**, because (A) never produced a working Find Group sequence and its
  pre-flight itself types `/run ...` through the broken `type` path.
* The character-select coordinate mapping is not pinned (see above).
* `WINEDEBUG=+waylanddrv` was tried first and its synchronous TRACE volume is what killed that
  client attempt; every measurement above is from `WAYLAND_DEBUG=1` (libwayland) only.
* Wine's internal handler (`pointer_handle_button`) could not be traced, so whether wine drops a
  button with no `focused_hwnd` is untested here; what *is* measured is that the events reach wine
  and that a click does change UI state.

## Also measured: an important negative control

Between `cs2-baseline` and the *a*/*b* arms, the whole-frame `AE` of two shots 1.5 s apart with **no
input at all** is 13265 (1.44 %) on the character-select screen (animated background) and 1149
(0.125 %) in-world. Whole-frame numbers must be read against those floors; the button sub-rect is
static (0 px ambient), which is why it is the region quoted above.

## Landing note (2026-10-08, item 373)

Raised byte-identical from the release tree's top level (`trinitycore/evidence-xfreeinput/`; its slice
branch `slice/xfreeinput` has since been pruned). **The `.jpg` frames it cites are not here and are not
archived** - the slice's `client-evidence/` was reaped with the stack and no copy reached git, so the
`AE` numbers and quoted lines below are the surviving record of them.
