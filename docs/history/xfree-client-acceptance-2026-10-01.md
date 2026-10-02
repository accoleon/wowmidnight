# The X-free client slice: what was measured, and the two defects it exposed

2026-10-01. Item 325 (`ROADMAP.md`) asked whether the project's tools still use Xvfb; the answer was "one
live fallback mode, one dead knob, one orphaned X11-only script" - and the client slice was then made
**X-free and input-isolated** in the same landing. This file is the acceptance record for that change:
what the run proved, what it broke, and what it left open. `docs/client-input-isolation.md` is the
mechanism; `.omp/skills/wow-client-slice/SKILL.md` is the operating recipe; this is the evidence.

## The change under test

Two display modes, and only two:

| mode | compositor | who it is for |
|---|---|---|
| `sway` (default) | container-local sway, `WLR_BACKENDS=headless` only | the agent: pixels via `grim`/`wf-recorder`, input via `client-inputd` (the seat's held capabilities) and `keyinject` |
| `wayland` | a native surface on the host's own compositor | the human, at full quality, with no pixels or input for the agent |

`headless`/`visible`/`host`, `xvfb-run`, `x11vnc`, `dotool` and `wlrctl` are gone; `vnc` became `watch`
(a container-side `wf-recorder` piped into a host-side `mpv`: a human can watch, nobody can act). The
container mounts **no host input device at all** - no `/dev/input`, no `/run/udev`, no device cgroup
rule, no `input` group, no `seatd`, no uinput - and `AGENTS.md` rule 5 now says so.

## Acceptance (slice `xfree`, no `--client-display` flag: the default path)

**Isolation: PASS.** `CLIENT_DISPLAY_MODE=sway`; `docker inspect` shows `DeviceCgroupRules=null`,
`Devices=null`, `GroupAdd=null`; the seat reports `capabilities: 3` from exactly the two
`wlr_virtual_*` devices, both owned by `client-inputd`; `/dev/input` does not exist in the container
(`fuser -v /dev/input/event*` -> "does not exist"); no `input` group; no `seatd`; no X process;
`DISPLAY` empty. On the host, `fuser -v /dev/input/event*` found **no holder** while the slice ran.
`geometry` -> `verdict: exact` (1280x720 at 0,0, `border none`, no decorations); a screenshot was
readable; `watch` opened the inert live view - verified as a *stream* (ffprobe over the FIFO:
matroska/webm, h264 1280x720) and as two processes that start and stop together, not as the host
player's decoded output, which was not separately observed; `display headless` died with the
replacement named.

**Input: delivery proven, and two defects found.** Motion and buttons reach wine - a `WAYLAND_DEBUG=1`
trace shows `wl_pointer.motion` with the commanded coordinates and `wl_pointer.button`, and the client
answers a press+motion with `zwp_pointer_constraints_v1.confine_pointer` - the compositor's virtual
keyboard types, `key Return` enters the world, and a right-button drag rotates the camera (1.34% of
pixels against a 0.125% ambient floor). Two things did **not** work, both now fixed:

1. **`/state/input.fifo` was unwritable from the host.** `client-inputd` runs as root inside a
   `user: "0:0"` container and created the node with `mkfifo(fifo, 0600)`, so the host saw
   `prw------- root root` on the bind mount and every write died with `Permission denied`:
   `enter-world` returned rc=1 without entering the world, and `queue-shot` failed 12 times with no
   `CMSG_DF_JOIN`. Fixed by chowning the node to the owner of the directory it sits in (the host user
   who runs `client.sh`), keeping 0600 - the daemon holds the read end as root, so the mode only
   decides who may write. Verified live: `prw------- accoleon accoleon`, every write lands, and
   `enter-world` returns rc=0 with the character online.

2. **`keyinject type` silently dropped every `(` and `)`.** `key_for_keysym` preferred the *lowest
   level* over the lowest keycode, and the evdev/pc105 keymap gives the **keypad's** paren keys
   (`<KPRN>`/`<KPPR>`, evdev 179/180 - a key no real keyboard has) `parenleft`/`parenright` at level 0,
   while the main row carries those same keysyms at level 1 of `9`/`0`. `(` therefore resolved to evdev
   179, wine has no scancode for it, and the character vanished with no error: `type 'aaa(bbb)ccc'`
   arrived as `aaabbbccc`, and `type '/run SetLFGRoles(2)'` as `/run SetLFGRoles2` - so the LFG driver's
   whole `/run ...` line was a no-op. Controls: `type 'aaa9bbb0ccc'` arrived intact, `type 'hello'`
   fine, and an explicit held chord (`key shift+9`) *did* produce `(`. The rule is now the first
   keycode ascending (main keyboard before keypad), a keysym spec taps at the level it needs
   (`tap_hit`), and `press_mods_for` will not press a modifier a chord already holds. Verified without a
   compositor by running the mapping logic over a real `evdev/pc105/us` keymap: `(` -> evdev 10, level
   1, `need=Shift`, and pressing Shift yields `parenleft` (before: evdev 179, level 0).

Also fixed in the same pass: `client.sh <slice> key k:28` - the form its own error message advertises -
was rejected by `evdev_key`'s digit-only fallback. `k:` is now accepted.

## What is still open (item 326)

**Superseded 2026-10-02:** the question this section opens was settled by slices `clicktrace` +
`cursormode` — the click is delivered, and winewayland feeds the client *relative* pointer motion
(`zwp_relative_pointer_v1`), so an absolute `click X Y` cannot place the cursor and no control activates.
Item 326 is parked; see `xfree-click-delivery-2026-10-02.md`.

The documented click coordinates do not activate their controls. At character select the drawn Enter
World rectangle measures ~(527,618)-(755,672) from the pixels, and a click inside it does nothing -
while a click at (680,380), *outside* it, changed the selected character (19.7% of the frame), and
another at (1100,432) changed it again; in-world, Find Group at (383,496) sent no `CMSG_DF_JOIN` and a
1.5 s action-bar hover produced a 0 px tooltip region. Both pointer *placements* were tried: the shipped
`move_abs` and a relative-motion emulation (`move -100000 -100000` to clamp into the corner, then
`move <x> <y>`); with either, the compositor draws the client's cursor *surface* at the commanded point
(which says nothing about the app's own cursor - see the trap below). So the open question looked like
the coordinate space - the drawn rectangle and the hit-test disagree (a CEF-rendered overlay with its own
origin or scale), or the driver's documented 1280x720 defaults are stale for this client's UI scale.
Until it is settled, the LFG family's click oracles (items 243/321/322) cannot be re-run on the X-free
path. `./client.sh <slice> enter-world` is unaffected in practice: it falls back to `key Return`, which
works.

*This reading was **superseded within the hour** by the verification section below: the click does
activate the drawn button, and what failed was the screen's state. The measurements above stand; the
conclusion drawn from them does not.*

*And the in-world negative in the paragraph above - Find Group at (383,496), no `CMSG_DF_JOIN` - carries
no information either. Its first phase could not write the fifo at all (the 12 `queue-shot` attempts
died with `Permission denied` against the `root:root 0600` node, before the chown fix), and in **every**
phase `type` dropped every `(`/`)`, so the driver's own first action,
`lua '/run if not PVEFrame:IsShown() then ToggleLFDParentFrame() end'`
(`tools/client-testing/lfg-queue-shot.sh:169`), arrived as invalid Lua and the panel it opens was never
opened - a click then lands in the world whichever phase it was in. Item 326 owns the retry, with the
addon's own `/wth queue` report as the coordinate oracle (its frame lines carry `screen=`/`centre=` and
the `factor=`, and its `cursor oracle` line reads the client's pointer back) rather than this file's
hand-measured defaults. Nor is item 321's `CMSG_DF_JOIN` a counter-oracle for this path: that slice's
LFG arm is booked as X11 probing (`docs/history/client-shot-speed-2026-10-01.md:21`, "X11
click/screenshot probing 253 s").*

Two traps worth knowing:

* A captured cursor sprite is **not** the app's cursor. A Wayland client supplies a cursor *surface*
  (`wl_pointer.set_cursor`) and the compositor draws it wherever the compositor's pointer is, so the
  sprite only restates where the injection put the pointer; the app-side oracle is the addon's
  (`GetCursorPosition()`, `IsMouseOver()`).
* `client.sh <slice> key k:42 k:10` is **two taps**, not a chord: each argument is one key. The chord
  form is `key shift+9` (inside one `keyinject` invocation that is `k:42+k:10`).

## Verification, and the correction it forced (slice `keyparens`)

Both fixes were then verified against a live client (the client image rebuilt from the fix commit):

* `type 'aaa(bbb)ccc'` -> the chat reads **`aaa(bbb)ccc`** (it read `aaabbbccc` before);
  `type 'A_B"C'` -> `A_B"C`; and a read-back that discriminates all four characters at once -
  `type '/run print("PAREN(OK) underscore=A_B quote=D\"E")'` -> the chat reads
  `PAREN(OK) underscore=A_B quote=D"E`. (A bare `/run SetLFGRoles(2)` is *silent* when valid, and the
  broken form `/run SetLFGRoles2` is valid-and-silent too - a bare global - so a chat line cannot
  discriminate that one; the `print` line above is what does.)
* The keysym path taps at its level: `exec keyinject key parenleft` produced `(` and `key underscore`
  produced `_`. `client.sh <slice> key parenleft` *still* died in `evdev_key`'s own name table, which
  carries no xkb keysym names - so `inject_key`/`inject_chord` now hand an unknown plain name to
  keyinject (which resolves any keysym itself) instead of dying on a vocabulary duplicated in shell.
  `key k:28` is accepted (rc=0, the chat opened and closed).

**The premise of item 326 was wrong, and the run that fixed the keys found it.** The drawn Enter World
rectangle measures (525,622)-(760,672) on the glue screen - the tool's documented (640,650) is inside
it - and a click at its centre **enters the world with no `key Return` fallback** (see the section at the
end of this file: slice `inputgate` could not reproduce that with every defect fixed). What had looked like
a coordinate-vs-hit-test disagreement is a *state*: right after the client has put a character list up,
every click (the button, list rows, arrows) sits at the no-input ambient frame delta, while the client's
own cursor sprite is still drawn exactly at the commanded point (`58x52+300+300` for `move_abs 300 300`,
reproduced three times including a fresh client restart, and `key a`/`Escape` first does not change it).
After **any world round trip** - log in via the `key Return` fallback, `/camp` out - the same clicks
work: `click 640 650` put `characters.online` to 1 twice, and `enter-world` then entered with no
fallback. So a dead click is not evidence of a wrong coordinate; the screen's state has to be checked
first.

The same run also measured the coordinate spaces, which is what the in-world case was really missing:
the client's UI is **1365.33x768** against a **1280x720** surface (ratio **0.9375**), and in-world
`GetCursorPosition()` is *relative* and does not track `move_abs`. That conversion already exists in
the addon: `LFG.lua`'s `queue` probe prints each candidate frame as `screen=x1,y1-x2,y2 centre=..,.. 
factor=..` in the space `client.sh click` takes, plus a **`cursor oracle`** line - `GetCursorPosition()`
in UI units converted to screen with the y flipped, so after a `click X Y` the line must read back
(X,Y) (`:776-781`) - and an entry-point probe of whether a callable `JoinLFG`/`OnClick` exists
(`:706-726`). The comment at `:600` records the slice `queuepath` measurement that made the conversion
a *measured* fact: the naive UI-unit reading named Find Group "at (409,528)" where that slice's
`IsMouseOver()` sweep was true at (383,495), exactly x0.9375. So the in-world arm should read those
numbers, not a hand-computed factor. Addon frames parented to `UIParent` cannot be shown on the glue
screen at all. Item 326 is therefore narrowed to the in-world UI (the LFG panel), which has never been
driven on this path with both defects fixed; the glue-screen click is proven, `enter-world`'s fallback
is unaffected, and the camera drag remains the cheap pointer oracle.

## Item 323's residual live observations (item 327)

A second arm on the same day (slice `kiteobs`, the fix commit `f18060acb2` built and run against its
parent `6a1f5f7705` on one slice) obtained neither of the two observations the fix needs, and each is
blocked one step *upstream* of the code: the frost ladder's bolt step is refused at the core gate
(`SPELL_FAILED_LINE_OF_SIGHT (71)` pre-fix, `unmapped result (172)` = `SPELL_FAILED_PREVENTED_BY_MECHANIC`
post-fix) and the only offensive step the core accepts (205021 Ray of Frost) is Speed 0, so no
`Speed > 0` cast ever reaches `QueueCastVerification`; and the caster retreat fires only with the mob at
0.0-1.1 yd, where the two angle formulas are origin-degenerate and `.bots position` cannot read the mob's
orientation. The fix itself was reviewed against the core before running (`MissileTravelMs` mirrors
`Spell::AddUnitTarget`'s own `TimeDelay` term - `hitDelay = m_spellInfo->LaunchDelay + max(max(dist,5)/
Speed, MinDuration)`, `Spell.cpp:2489` - and the retreat's relative bearing matches
`ChaseMovementGenerator.cpp:191`). The recipe for closing both live observations is item 327.

## The input path on a clean slice, and the click result that did not reproduce (slice `inputgate`)

A second slice, run the same day with **both** of the defects above fixed, was asked for four things: the
client is up and its seat is live; a click still reaches the game through the rewritten writer; a click with
the client *down* fails fast; and the LFG driver's own writer does the same. Standup was `./stack.sh new
inputgate --bots 1 --with-client --launch` (36 s, the client reached the character list by itself),
`inputd : ready` and `geometry verdict: exact` on both probes.

**The two hazards are closed, as measured.** With the client container stopped and the *stale* state left in
place (`client-state/input.fifo` still present, `inputd.log` still holding its `ready` line):
`timeout 60 ./client.sh inputgate click 640 650 --force` -> **rc=1 in 0.047 s**, the message reading
`client-inputd is not up (ready) - in the 'sway' mode it holds the seat's pointer capability ...` (the
`(ready)` in it *is* the stale log line - the log-only gate would have passed and then hung, which is the
point of the process check), and no rc=124. The same run reproduced the primitive independently: with no
reader, `exec 8>"$fifo"` was killed at 5.001 s (rc=124) while `exec 9<>"$fifo"` returned in 0.015 s
(rc=0). The LFG driver with the client down also died fast (rc=1, **0.081 s**) - but at its *first* writer
call (`lua ... -> client.sh type`, refused by the same process check), not at `click_at`'s own gate: with
the client down that gate is unreachable, so its fix is defence in depth and was verified only at the
primitive level.

**The click result did not reproduce, and the failure is on the game side.** Four ways, all on that clean
slice:

| attempt | result |
|---|---|
| `click 640 650` at the character list (the point the earlier run recorded as entering the world) | `characters.online` stayed 0; the addon's `cursor oracle` read `GetCursorPosition()=1258.7,1.1 UI -> 1180.0,719.0 screen`, i.e. **not** the clicked point (the same oracle read `X(900,600) -> UI(960,128)` when it was recorded working) |
| `click 1180 190` on a character row | the drawn selected-name label stayed `Amelia` |
| `click 1060 630` twice and `click 1100 600` on Create Character | no character-creation screen |
| `lfg-queue-shot.sh --role tank` with the client live | 3 join attempts at its own addon-reported centre (383,495), 0 `CMSG_DF_JOIN`, 93 s |

A pristine repeat (`client.sh restart` + `launch`, no in-world click before `/camp`) read the same, so the
fresh-screen *state* does not explain it either. What *is* proven is delivery **to the compositor**: the
client's cursor surface is drawn at the commanded point (`click 200 200` -> sprite ~(204,203);
`click 1100 600` -> ~(1112,619)), so `client-inputd` consumed the `move_abs` line - and the `O_RDWR` writer
change cannot differentiate lines, both forms put identical bytes on the fifo. So the earlier reading stands
retracted (the coordinate is not the suspect) and the open question is now *both* halves of the UI: what the
game does with a pointer position it has been given, and why the same sequence produced
`characters.online = 1` twice in the `keyparens` run.

**Next instrument, from this evidence**: `WAYLAND_DEBUG=1` on the client across one `click` to see which of
`wl_pointer.motion`/`button` wine actually receives, the same `cursor oracle` read-back after the daemon's
*relative* `move dx dy` form (relative motion is the one pointer interaction this path has ever proven - the
camera drag in item 325's acceptance moved 1.34 % of pixels), and the identical sequence hand-written with
`printf > fifo` to pin the writer change out. Item 326 owns it; the slice was reaped (`./stack.sh rm
inputgate`, `./stack.sh list` back to the template alone), so the record is the quoted commands
above - the slice's own screenshots went with it, as every reaped slice's do.
