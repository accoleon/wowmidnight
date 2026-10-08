# The client, ruthlessly simplified: one headless agent-only path (item 328, 2026-10-02)

Runtime evidence is slice `simpcli` — its stack is reaped, so the numbers below are the record. The
artifacts travelled on branch `slice/simpcli` @ `ef6b1dbf0f` under `verify-evidence/`; that branch has
since been pruned, and 2026-10-08 (item 373) raised what the release tree's top level still carried into
this repo: the prose is now `docs/evidence/simpcli-verify/EVIDENCE.md`, and `6-addon-dump.json` is
archived at `stacks/evidence-archive-20261008-treedocs/docs/evidence/simpcli-verify/6-addon-dump.json`
(`76adcec722397556f7fb832c9fdc4789`). `1-character-list.png`, `5-in-world.png` and `7-recording.mp4` were
never committed anywhere and are gone.

## The call

The tool had grown three display paths and a pointer that never worked. The steering (2026-10-02): keep
**one** — the headless, agent-driven client — because *"the other two are almost never used"* and
*"Simplify ruthlessly"*. The pointer was not a fourth mode to weigh: item 326 (same day) settled that an
absolute click can never land on this compositor, because `winewayland.drv` binds
`zwp_relative_pointer_manager_v1` and feeds the app relative deltas. So the pointer path was **deleted
rather than left broken**.

## What changed

Net **−1,198 lines** (20 files, +546/−1,744): −1,088 in code/tools, −170 in docs/skills/agents.

| gone | survives |
|---|---|
| the `sway`/`wayland` display modes, `CLIENT_DISPLAY_MODE`, `stack.sh --client-display`, `client.sh display`, `require_observable_mode()` | one container-local **`sway` on `WLR_BACKENDS=headless`** (`WLR_HEADLESS_OUTPUTS=1`), the game on the compositor's own `wayland-1` |
| the X-era `headless`/`visible`/`host` modes, Xvfb, `x11vnc`, `vnc` (all already dead after item 325) | `grim` (`shot`), `wf-recorder` (`record`), `wayland-info`/`swaymsg` for state |
| the whole pointer path: `client.sh click`, `input_click`, `/state/input.fifo`, `move_abs\|move\|button\|frame\|sync\|quit`, `docker/wlr-virtual-pointer-unstable-v1.xml`, the pointer capability in `client-inputd` | `client-inputd` = **one persistent `zwp_virtual_keyboard_v1`** (the seat's keyboard capability, held for the session); `keyinject` = the keys |
| `queue-shot` + `tools/client-testing/lfg-queue-shot.sh` (302 lines) | `read` (the item-243 pixel bar) |
| `watch` (the wf-recorder→fifo→mpv host relay) | `-o HEADLESS-1` on grim/wf-recorder (the proven form) |
| `geometry` as an op | `geometry` as `status`'s own verdict (`shot`/`record`/`read` still gate on it, `--force` overrides) |
| `stacks/compose.client-wayland.yml`; the host Wayland socket mount + `CLIENT_HOST_WAYLAND_DISPLAY`; `stack.sh`'s "needs a Wayland session" check | one client override, `stacks/compose.client-sway.yml`; `--with-client` now needs **nothing from the host** |
| `weston`, `wtype` in the client image (1.09 GB → **1.01 GB**) | |

`.omp/tools/wow_client.ts` is a **pass-through** now (`op` an open string, `args` an array); `client.sh
--help` is the contract. `.omp/agents/wow_slice.md`, `AGENTS.md`'s safety contract (item 5: "one virtual
keyboard", not "keyboard + pointer"), `docs/dev-stacks.md`, `docs/traps.md`,
`docs/client-input-isolation.md` and `.omp/skills/wow-client-slice/SKILL.md` were brought in line; the
surviving mentions of Xvfb/`dotool`/`wtype`/the fifo are the *why-it-is-gone* traps, deliberately kept.

## Verified live (slice `simpcli`, 7 of 8 acceptance items)

`./stack.sh new simpcli --with-client --launch` — **37.4 s, nothing needed from the host** (no Wayland
socket, no device, no ambient capability), and `--launch` reached the character list.

1. `status` — `container: running`; `compositor: 48 globals, ipc ok - headless, socket wayland-1`;
   `inputd: ready`; `geometry: exact - undecorated and exactly 1280x720 at 0,0`.
2. **The seat is keyboard-only**: `swaymsg -t get_seats` → `"capabilities": 2` (`wl_seat`: POINTER=1,
   KEYBOARD=2 — the old value was 3), `devices` = `0:0:wlr_virtual_keyboard_v1` only; `get_inputs` → one
   device; `ls /dev/input` → *No such file or directory*.
3. **Nothing from the host is bound**: exactly five mounts (`/game`, `/prefix`, `/state`,
   `etc/sway/config:ro`, the proton tool `:ro`) and no `/run/user/*/wayland-*`; `Config.Env` has
   `WAYLAND_DISPLAY=wayland-1` and no `CLIENT_HOST_*`; `HostConfig.Devices` = `null`;
   `DeviceCgroupRules` = `null`; no bind or rule names `/dev/input` or `/run/udev`.
4. **Pixels**: `shot` → `1280x720 8-bit sRGB` PNG of the client's own screen (the Warband character list,
   the rendered character, Enter World); no decoration band, not black.
5. **Keyboard reaches the game** (the load-bearing positive control): `enter-world` → `in world: Amelia
   is online`, `status` → `in world : Amelia/17`; the follow-up PNG is the in-world game.
6. `read` **FAILS** — see below. `addon dump` works (the addon's JSON, the client on build 69933).
7. `record --seconds 5` → h264 1280x720, 74 frames, 4.87 s.
8. The `wow_client` tool works end to end (`op=status`, `op=shot`) — the pass-through holds.

Two cosmetic notes (not defects): `status`'s `screen:` line prints the *game-screen name* (`screen_now`
greps `Switching to screen="…"` out of `_retail_/Logs/General.log`), which is empty while the client
runs because that log is 0 bytes until exit — the resolution is on the `inputd` line and in `geometry`.
`swaymsg` from a bare `docker exec` needs `SWAYSOCK` exported (`client.sh` does it).

## The one failure: `read`/the pixel bridge does not decode (item 330)

```
./client.sh simpcli read
{"ok": false, "error": "unknown bar version 0 (this decoder speaks 1)"}
```

Deterministic over 10+ captures. **Not a regression from this change**: the working-tree diff leaves
`bar_capture()` byte-identical (`grim -g <box> -t ppm`), and item 243's own record already owed a live
re-verify because slice `lfgroleacc` saw a version-0 bar at runtime. The slice's diagnosis pins it:
the bar's three magic cells are captured **pixel-exact** (`(255,0,255)`, `(0,255,255)`, `(255,255,0)`),
and setting the addon's `VERSION = 123` in the slice-local `Screen.lua` + `/reload` made `read` answer
`unknown bar version 123` — so the client runs the file on disk. But a cell painted `{1,24,0}` is
*captured* as `(0,20,0)` (and a painted `#FIELDS = 24` reads 20): the headless capture is not
8-bit-faithful for **dark** values, so the version byte 1 lands as 0. Compositor geometry is exact
(`window_rect` 1280x720 at 0,0, scale 1, `border: none`), so it is the capture/transfer chain, not the
window. Item 330 carries the next instrument (grim's PPM bit depth vs the surface's color transform; a
painted ramp; grim vs a wf-recorder frame) and the two exits (encode the bar on values that survive, or
delete the bridge).

## An incident the guard suite caused (item 329)

Running `bash framework/tests/guards-fixes.sh` with a clean `/tmp` made the **real root repo** receive a
commit: `guards-fixes.sh` does `FIX="$(mktemp -d "$BASE/fixes.XXXXXX")"` without creating `$BASE` (line
numbers below are as they were *before* the fix, which added ten lines: the mktemp is now `:35` with the
`mkdir -p "$BASE"` at `:31` and the fail-closed non-empty check at `:36`),
so on a clean `/tmp` `mktemp` fails, `$FIX` is empty, the fixture's `cd`s fail — and `set -uo pipefail`
(no `-e`) lets the following `git` calls run in the *real* repo. Result: `537c55f "bots: conflicting r1"`
adding `r1.txt` (the text of the `bots: conflicting r1` step, `:160` then - `:170` now), committed on top of `36204d2`. It was found by
`git log` (a commit is invisible to `git status`), undone with `git reset --mixed HEAD~1` + `rm r1.txt`
(the 20 uncommitted client edits were untouched, and the hazard was wider than one stray commit: the step
that escaped into the real repo is the one that names its file — `guards-fixes.sh:170`'s `git add r1.txt`
— while the fixture's `git add -A && git commit` steps sit inside `( cd "$root" || exit 1` subshells whose
`$root` is built from `$FIX` (`$FIX/A/root`, `$FIX/B/root`, …), so an empty `$FIX` would have had them
`mkdir -p` and commit under `/A`, `/B`, `/D`, `/E`, `/F`, as root. The fail-closed `$FIX` closes both, not
any care taken by the steps), and the repo is back at `36204d2`. With `$BASE` created the same suite runs
**108 passed / 18 failed**, and every failure
is the fixture root lacking `tools/stack/readiness.sh` (the guard's shared readiness gate) — so sections
B/E of that suite are pre-existing broken; section C (`client.sh`'s `stacks/active/<slice>` routing, the
part this change touches) is 15/15 green. Item 329 carries both fixture defects.
