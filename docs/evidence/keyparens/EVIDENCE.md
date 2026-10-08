# keyinject `type` parens + `client.sh key k:` — live verification, and what the Enter World click needs

Slice `keyparens` (branch `slice/keyparens`, bots=2, `withClient=true`, display mode **sway**,
2026-10-01 22:03-22:35). Client image `trinitycore/wowclient:local` **as rebuilt with commit
`644be5a`** (no image rebuild in this slice). Character: Amelia (account 1).

Setup line, verbatim (`./stack.sh new keyparens --bots 2 --with-client --no-wait`):

```
display mode: sway - X-free and the agent's default: a container-local compositor
               running the headless backend only (winewayland, no X server at all,
               no /dev/input and no seatd - client-inputd holds the seat's devices).
```

`./client.sh keyparens launch --wait 300` -> character list held (sockets 1119 8181 8185);
`geometry` -> `verdict : exact`, all six checks ok; `inputd : ready`.

Every chat line below was read out of the named PNG (all PNGs here are full frames; the chat
frame is the bottom-left ~470x260). Frames are committed as `.jpg` copies of the slice's
`client-evidence/*.png`; `cs-baseline-drawn-button.png` is kept lossless because it is the
pixel measurement used below.

## 1. Fix 1 - the `type` path (parens) - **FIXED**

| command (exact) | line that appeared in the chat | frame | verdict |
|---|---|---|---|
| `./client.sh keyparens type 'aaa(bbb)ccc'` | `05:15 [Amelia] says: aaa(bbb)ccc` | `20261001-221524-t1-parens.jpg` | **fixed** (was `aaabbbccc`) |
| `./client.sh keyparens type '/run SetLFGRoles(2)'` | **no chat line at all** - see the note | `20261001-221526-t2-run-setlfgroles.jpg` | inconclusive alone (see below) |
| `./client.sh keyparens type '/run print("PAREN(OK) underscore=A_B quote=D\"E")'` | `PAREN(OK) underscore=A_B quote=D"E` | `20261001-221530-t2b-run-print.jpg` | **fixed** - `(`, `)`, `_`, `"` all survived |
| `./client.sh keyparens type 'A_B"C'` | `05:15 [Amelia] says: A_B"C` | `20261001-221532-t3-shift.jpg` | **fixed** (shift+`-` and shift+`'`) |

Note on `/run SetLFGRoles(2)`: a *valid* `/run` prints nothing, and the broken form the old
bug produced (`/run SetLFGRoles2`) is a bare global reference - also valid Lua, also silent.
So the chat line cannot discriminate; the read-back below was tried as an observable and is
**also inconclusive** (`/run SetLFGRoles(2)` does not change `GetLFGRoles()` for a character
with no party; A/B/C all read `true false false false` - `20261001-221838-roles-B-after-parens.jpg`).
The discriminating evidence for the `type` path is `t2b` above: the same code path typed a line
containing `(`, `)` and `"` and the client echoed it back character for character.

## 1b. The named-keysym path (`key parenleft`) - **works through keyinject, NOT through `client.sh key`**

| command (exact) | observable | frame | verdict |
|---|---|---|---|
| `./client.sh keyparens key parenleft` | `error: unknown key 'parenleft' - name a key (Return, alt+F4, a) or k:<evdev keycode>`, rc=1 | - | **still broken (tooling)**: `evdev_key` has no `parenleft` in its name table, so the name never reaches keyinject. This is *not* the fixed defect, but the assignment's step-2 form cannot reach the fix. |
| `./client.sh keyparens exec keyinject key parenleft` (chat open) | edit box `Say: (` then `05:17 [Amelia] says: (` | `20261001-221743-t4a-parenleft-typed.jpg`, `20261001-221744-t4b-parenleft-sent.jpg` | **fixed** |
| `./client.sh keyparens exec keyinject key underscore` (chat open) | `Say: _` then `05:17 [Amelia] says: _` | `20261001-221746-t4c-underscore-typed.jpg`, `20261001-221747-t4d-underscore-sent.jpg` | **fixed** (shift+`-` tapped at its level) |

## 2. Fix 2 - `client.sh <slice> key k:28` - **FIXED**

```
$ ./client.sh keyparens key k:28
injected
sent (evdev keycodes through keyinject): k:28      rc=0
```
`20261001-221740-t5a-k28-open.jpg` = the chat edit box open (`Say:`) right after the first
`k:28`; `20261001-221741-t5b-k28-close.jpg` = closed right after the second. (Before the fix
this died with `unknown key 'k:28'`.) `key k:42 k:10` is still two taps - the chord form stays
`key shift+9`.

## 3. The Enter World click - the drawn rectangle and the hit-test **do** agree; the failing state is the character-select screen itself

**Drawn rectangle of the Enter World button** (measured from `cs-baseline-drawn-button.png`,
1280x720): **x 525..760, y 622..672** (centre **(642,647)**). `./client.sh enter-world`'s
documented point **(640,650) is inside it**. The `◀ ▶` arrows below it are drawn at
(≈621,701) and (≈656,701); the character rows at x 920..1240 with row centres y≈190/290/390/480/570.

**State A - a character list the client has just put up: pointer input is inert.**
*Reproduced a third time on a completely fresh client* (22:24: `click 640 650` twice -> `online=0`;
then `click 1080 480` and `click 1080 290` -> frame deltas 3646 / 3958 px against a 4 s no-input
control of 4319 px, i.e. the **whole glue screen** is pointer-inert then, list rows included, not
only the button). A harmless keystroke (`key a`) or `Escape` before the click does not change it.
`input_click`/fresh `move_abs + press/release` written straight into
`client-state/input.fifo`:

* `move_abs 642 647` + 60 ms press (the drawn centre) -> no world entry, frame delta 9355 px
  (`20261001-220950-cs-after-click-drawn` = 1.0 %, the animated-background floor is 1.3-1.8 %).
* 40-point probe of the button neighbourhood (x 420..820, y 535..570) -> `online=0` at every point.
* after a container restart, `client.sh click 1080 480` / `1080 290` (list rows that *did* work
  earlier) and `click 640 650` -> deltas 9158..13316 px against a 3 s no-input control of
  13025 px, i.e. **no UI reaction anywhere**; double-click and 600 ms hold at the drawn centre:
  no change until - see state B.
* the *only* thing that reaches the game is the pointer *position*: diffing two frames that
  differ only by a move shows the client's own cursor sprite exactly at the commanded point
  (`58x52+300+300` for `move_abs 300 300`, `56x50+1001+101` for `move_abs 1000 100`).

**State B - the character list reached by logging out of the world (`/camp`): the click works.**
The same commands, same coordinates, same verb:

```
$ ./client.sh keyparens click 640 650          # shipped verb, 60 ms press, 1 ms frame around it
... -> characters.online = 1   (20261001-222304-ab-shipped-60ms.jpg)
$ move_abs 642 647 + press held 600 ms -> characters.online = 1
$ ./client.sh keyparens enter-world
  clicking the Enter World button (640,650) - client-inputd, via /state/input.fifo
clicked 640,650 button left
  in world: Amelia is online
  screenshot: ./client.sh keyparens shot --name in-world      <- NO "sending Return" fallback line
```

**The rectangle pair, in pixels:** drawn **(525,622)-(760,672)**; hit = **the same rectangle**
in state B (the click at its centre enters the world). In state A the hit set is **empty** - no
coordinate in the tested set (the drawn centre, ±120 px around it, the two arrows at their drawn
positions, and the list rows at the coordinates that had worked 12 minutes earlier) activated
anything. The one early positive (session 1, 22:10:28-33: clicks at (1080,290)/(1080,390)/(1080,480)
each swapped the selected character, frame deltas 161336/158582/178803 px = 17-19 %) showed the
list hit-space sitting ~95 px *below* the drawn space; extrapolating that shift to the button
gives (525,522)-(760,572), which the 40-point probe found dead, so that shift does not hold for
the button - it was a property of the list's own scroll layout, not of the pointer pipeline.

**Consequence for the tooling:** `enter-world`'s `key Return` fallback is what enters the world
on a *fresh* character list (reproduced there twice: 22:13 and 22:09), and the click alone enters
it after any world round trip (reproduced twice). A warm-up click (or a retry) before the real
Enter World press would make the click path reliable; the coordinate (640,650) is correct as drawn.

## Traps found (tooling)

* `client.sh key parenleft` is unreachable: `evdev_key`'s name table has no xkb keysym names, so
  keyinject's fixed keysym path can only be driven as `exec keyinject key <keysym>` or `key k:<evdev>`.
* The **client's UI coordinate space is 1365.33x768 while the surface is 1280x720**
  (`GetScreenWidth()/GetScreenHeight()` vs `GetPhysicalScreenSize()`, ratio 16/15). Anything that
  converts between them must use 0.9375, not 1.
* `GetCursorPosition()` in-world does **not** track `move_abs` (it reported `170.667,768.0` for
  `move_abs 400 300` and `1364.267,1.067` for `move_abs 1000 100`): in the world the client takes
  the pointer relatively. The absolute delivery is only observable at the character select.
* An addon frame parented to `UIParent` cannot be shown on the glue (character-select) screen -
  `UIParent` is hidden there and no visible Lua parent was found by a full `_G` scan. The probe
  module (`probe-module.lua`) therefore only ever rendered in -world; its one useful reading was
  the UI screen size above.
* Whole-frame ImageMagick `AE` needs a *no-input control at the same screen*: on the character
  select the animated background alone gives 13025 px in 3 s and 17946 px in 5 s, and after a
  character/model swap it is 158000-207000 px.

## Files

`cs-baseline-drawn-button.png` (the drawn-rect measurement), `20261001-2215*-t*.jpg` (fix 1),
`20261001-2217*-t4*/t5*.jpg` (named keysym + `k:28`), `20261001-2210*-cs-row-*.jpg` (the list-click
mapping), `20261001-2222*-ab-*.jpg` (state B: the click entering the world), `probe-module.lua`
(the throwaway glue-screen probe), `*.sh` (the throwaway measurement scripts used above).

## Landing note (2026-10-08, item 373)

Raised byte-identical from the release tree's top level (`trinitycore/evidence-keyparens/`; its slice
branch `slice/keyparens` has since been pruned), with its 16 recipe scripts (`ab.sh` … `variants.sh`) and
`probe-module.lua` beside it. **The `.jpg` frames this file cites are not here and are not archived**:
the slice's own `client-evidence/` was reaped with the stack, and the copies the paragraph above says
were committed beside it never reached the tree - every chat line below stands on this file's own
transcription of them.
