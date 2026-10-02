---
name: wow-client-slice
description: Headless game client in a slice stack - create it, drive it with ./client.sh, point it at a slice or the live stack; traps (portal must be an IP literal, docker exec -i, i386 loader, prefix/tool coupling). Read when a bug needs the client's own view: the LFG ready popup, UI/rendering/input, or a client-server desync.
---

# The client slice, from an agent's seat

A client slice runs a **whole game client in a container** (X-free: a container-local, headless-only
Wayland compositor for the agent, or the host's compositor for a human; its own Wine/Proton prefix, a
reflinked 126 GB tree, its own bnetserver/worldserver): describe a bug, then *observe* it.

## Create and drive

```bash
./stack.sh new <name> --bots 2 --with-client # worktree + DB clone + client (≈30 s, 0 new bytes; template snapshots itself once)
./client.sh <name> status
./client.sh <name> launch # portal + login.txt, launcher, waits for the world socket (≈20 s)
./client.sh <name> up | down | restart # the client container alone (no other service is touched)
./client.sh <name> enter-world # clicks Enter World via the input fifo, else Return; waits for characters.online (the DB)
./client.sh <name> geometry # is the game window undecorated and exactly $CLIENT_RESOLUTION at 0,0?
./client.sh <name> shot --name lfg-open # -> stacks/active/<name>/client-evidence/*.png
./client.sh <name> logs --which general --grep 'screen|LFG'
./client.sh <name> addon install # tools/client-testing/addons -> AddOns
./client.sh <name> addon dump # /wth dump + /reload, prints the JSON dump
./client.sh <name> launch --no-harness # launch with the WowTestHarness overlay parked (clean screenshots)
./client.sh <name> read # decode the addon's encoded state bar (30x1 at 0,0) -> JSON (item 243)
./client.sh <name> read --wait-for lfg_role_drawn=3 # poll the bar until the ready popup's drawn role reads 3
./client.sh <name> queue-shot --role tank|healer|dps # queue + photograph the ready popup (item 321)
./client.sh <name> evidence <label> # shot + log digest + server hints
./client.sh <name> display sway|wayland # which compositor the client renders into (recreates it)
./client.sh <name> watch # inert live view: the container's wf-recorder -> the host's mpv (--stop ends it)
./client.sh <name> record --seconds 20 # .mp4, for motion
./client.sh <name> exec <command...> # one shell line inside the container (docker exec -i is baked in)
./stack.sh client <name> <op...> # same driver, via stack.sh
```

Screenshots/clips are images **you can read** while the slice lives
(`read stacks/active/<name>/client-evidence/<file>.png`) — but since 2026-10-01 the reap takes
`client-evidence/` (and `logs/`) with it, so copy the evidence out or commit it **before**
`./stack.sh rm`. Against the **live** stack: `./client.sh <name> launch --portal 192.168.1.120`.

Display modes (`./client.sh <name> display sway|wayland`; switching recreates the game containers):

| mode | what it is | use |
|---|---|---|
| `sway` (**the default**) | a **container-local, headless-only** sway compositor - no X server, no XWayland, `WLR_BACKENDS=headless` (so no libinput, no seatd, no `/dev/input`, no uinput); game through `winewayland.drv` | the agent's mode: `shot`=`grim`, `record`=`wf-recorder`, `watch`=wf-recorder+host mpv, `click`/`enter-world`=the input fifo, `key`/`type`=`keyinject` (compositor-scoped, real evdev keymap), `read`=the addon's bar. ~13 % of a core against Xvfb+X11's 110 %. See below |
| `wayland` | **native surface on the host compositor**, no X server; `winewayland.drv` presents to KWin | the human's mode (no XWayland hop - the human presses Enter World); the agent gets no pixels/input - `shot\|record\|watch\|key\|type\|click\|enter-world\|geometry\|queue-shot` all refuse (`require_observable_mode`) |

### The `sway` mode

`./stack.sh new <name> --bots 2 --with-client` picks it by default (user decision 2026-10-01; `./client.sh <name> display sway` switches an existing stack). Same verbs as before, different tools:

**Input comes from the container itself, never from the host.** The seat's capabilities have to be
*held* for the session: winewayland binds `wl_keyboard`/`wl_pointer` from the capability bit and tears
the object down for good when it clears (`dlls/winewayland.drv/wayland.c`), so a per-invocation
injector cannot bring input back. `client-inputd` (started by the entrypoint) holds one persistent
`zwp_virtual_keyboard_v1` + one persistent `zwlr_virtual_pointer_v1`, and the seat then reports
capabilities **3**, with an empty `swaymsg -t get_inputs`, no `/dev/input` node held, no seatd and
capabilities 0 before it starts (measured 2026-10-01, slices `virtseat`/`clickseat`). A held pointer
button plus a motion rotates the camera (12.49 % of pixels changed against a 0.43-0.61 % ambient floor,
the libinput-present control 12.47 %; the same motion with no button held: 0.82 %).

**`inputd ready` is the precondition for every input verb.** `client.sh` refuses `click`/`enter-world`
(which write the fifo) and `key`/`type`/`addon dump` (keyinject) unless the daemon's log holds its one
`ready` line **and** the process is still alive (`pgrep -x client-inputd` in the container) - without
the holder a click sequence goes into a fifo nobody reads and a sent key vanishes, and the failure is
silent at the game end. The log alone is not enough: `/state` is a persistent bind mount, so the fifo
and the log outlive the container that made them, and a write into a fifo with no reader *blocks
forever* (the drivers now open it `O_RDWR`, which never blocks). The oracle is `inputd.log` in the
slice's state dir (`./client.sh <name> status` prints `inputd : ready` or `NOT READY - <last line>`); a
client whose seat is already dead must be recreated (`./client.sh <name> restart`), not sent more input.

**An absolute `click` cannot place the cursor on this path - settled 2026-10-02 (item 326). Do not spend
a slice re-deriving it.** The click *is* delivered: `WAYLAND_DEBUG=1` on the game's own wine process shows
`click 640 650` arriving as `wl_pointer#25.motion(40392984, 640.00000000, 650.00000000)` +
`.button(..., 272, 1)`/`(..., 272, 0)`, and the in-world (383,495) click the same. It never lands because
winewayland binds `zwp_relative_pointer_manager_v1` and creates a `zwp_relative_pointer_v1` on that
pointer (`confine_pointer`/`lock_pointer`: 0 hits), so wine feeds the app **relative deltas** - the app's
cursor integrates them, an absolute position is never applied, and repeating the *same* `move_abs` three
times moves nothing while a 1-px change jumps it. Wine's pointer acceleration is **not** the cause:
`MouseSpeed`/`MouseThreshold1`/`MouseThreshold2` = 0 plus flat `SmoothMouse*Curve` in the slice's prefix
left every `cursor oracle` reading byte-identical (slice `cursormode`, second arm). A closed-loop relative
placement (`move dx dy`, re-reading the oracle) can be walked into a control's rect, but the gain varies
0.1-6.6 UI px per injected px for equal steps and a press reported *inside* the rect sent no
`CMSG_DF_JOIN` - the hit-test is not the app's own reported cursor, a second open unknown.
So on a `sway` slice **use the keyboard**: `key`/`type`/`addon` work fully (`enter-world`'s `key Return`
fallback is what actually enters the world today), and the camera drag stays the cheap *pointer* oracle
(relative motion is the one pointer interaction this path has ever proven - 1.34% of pixels). Click-driven
oracles - the LFG family - cannot run here. Measured on slice `inputgate` (2026-10-01, both known defects
fixed): the injected sequence is consumed and the cursor *surface* is drawn at the commanded point
(`click 200 200` -> sprite ~(204,203), `click 1100 600` -> ~(1112,619)) while the addon's own
`cursor oracle` read `1180.0,719.0 screen` instead of the clicked point - and one earlier slice
(`keyparens`) recorded `click 640 650` entering the world twice, which has not reproduced since
(pristine client included), so treat that as unreproduced rather than as a rule. Full evidence, the
falsified early headline and the reproduce recipe: `docs/history/xfree-click-delivery-2026-10-02.md`.
A captured cursor sprite is **not** the app's cursor: a Wayland client supplies a cursor *surface*
(`wl_pointer.set_cursor`) and the compositor draws it at the compositor's own pointer position, so
`grim`'s sprite only restates where `client-inputd` put the pointer. The app-side oracle is the addon's
`/wth queue` **`cursor oracle`** line (`GetCursorPosition()` printed as a screen pair; the UI y is
bottom-up, which the line already converts). On a `sway` slice it will **not** read back a clicked point -
that is the relative-pointer finding above, not a broken probe.

**In the world the UI space is not the surface space** (and in-world clicks are dead on this path - item
326). The client's UI is **1365.33×768** against a 1280×720 surface (ratio **0.9375**), and in-world
`GetCursorPosition()` is *relative* and does not track `move_abs`. That conversion is already
implemented and self-reporting: the addon's `queue` probe prints every candidate frame as
`screen=x1,y1-x2,y2 centre=..,.. factor=..` in the space `client.sh click` takes, plus the `cursor
oracle` read-back and an entry-point probe of whether a callable `JoinLFG`/`OnClick` exists
(`tools/client-testing/addons/WowTestHarness/Modules/LFG.lua`: the frame lines at `:670-673`, the
entry points at `:706-726`, the cursor line at `:776-781`) - read its numbers instead of recomputing the
factor by hand (slice `queuepath` measured the naive UI-unit reading 6.7% off: its `IsMouseOver()` sweep
was true at (383,495) where the conversion named Find Group "at (409,528)", exactly ×0.9375). The last
in-world attempt proved nothing: `queue-shot` on the sway path
(Find Group (383,496)) ran with the fifo unwritable in its first phase (12 attempts died with EACCES)
and with `type` dropping `(`/`)` throughout, which turns the driver's own panel-opening
`lua '/run ... ToggleLFDParentFrame()'` into invalid Lua - so the panel was never opened unless a later
phase happened to. It was then retried on a pristine client with the addon's reported centres (item 326,
slice `cursormode`): the oracle can be walked into the Find Group rect, but the press still sent no
`CMSG_DF_JOIN` - in-world clicks are dead on this path for the same relative-pointer reason, so do not
spend a slice re-running them. Note too that item
321's `CMSG_DF_JOIN` - the only join in this repo - came from that slice's **X11** arm
(`docs/history/client-shot-speed-2026-10-01.md`: "X11 click/screenshot probing 253 s"), so it is not
evidence about this path. Frames parented to `UIParent` cannot be shown on the glue screen at all.

**`shot`/`record`/`click` gate on the geometry probe, and it passes here.** The gate (item 244) reads
sway's own evidence: `border: "none"` plus a
content box (`window_rect`) that fills the container with an empty `deco_rect` (its `get_tree` has no
`decorations` key at all - `sway/ipc-json.c`), which is what `default_floating_border none` plus the
per-window `border none` rules in `etc/sway/config` pin. **The geometry is the proof, not
`current_border_width`**: sway leaves that at its default 2 while drawing nothing (measured 2026-10-01,
slice `swaygate`). The missing `GxWindowedResolution` - written only by a *windowed* client - is excused
while the surface *is* the output at 0,0. Before 2026-10-01 the two checks
had no sway answer (`swaydef`: `width/size/origin/screen` true, `undecorated_measured` and
`client_reports_expected` false) and every `shot`/`click` needed `--force`. **Verified end to end
2026-10-01 (slice `swaygate2`)**: `geometry` reads `exact` with all six checks true and exits 0, and
`shot` wrote a 1280x720 PNG - no `--force` anywhere. Still refused: a window the
compositor *does* frame, one that is not the output's size at 0,0, and `border: "csd"` - the app's own
frame is painted inside the surface, where the probe cannot see it. `--force` remains only for
deliberately keeping skewed evidence.

| op | what runs | note |
|---|---|---|
| `shot` | `grim -o HEADLESS-1` | wlr-screencopy; the whole output *is* the client |
| `read` | `grim -g "$(read-state.py --box)" -t ppm` | only the addon's 30x1 bar. Note `-o` and `-g` do **not** combine (grim 1.10.1 ignores `-g` with `-o` - measured 2026-09-30), so no `-o` here. PPM because it is raw RGB - the magic cells catch a channel swap |
| `record` | `wf-recorder -o HEADLESS-1` | h264 mp4 (74 frames / 5 s) |
| `watch` | the container's `wf-recorder -y --muxer=matroska -o HEADLESS-1 -f /state/watch.fifo` writes into a FIFO in the bind-mounted state dir, and the host's `mpv --no-config --vo=wlshm --profile=low-latency --input-terminal=no --input-default-bindings=no <fifo>` reads it | the live view, **inert by construction**: the container has no host input device and mpv handles no input. `watch --stop` kills both ends. Not `-f -`: that is *not* stdout (avio_open gets `-`, and libavformat has no `-`->stdout mapping), it creates a file named `-`; `-f pipe:1` does reach stdout but wf-recorder `printf`s `selected region ...` into it first, and the matroska demuxer rejects the stream. Through the FIFO ffprobe reads `matroska,webm`, h264 1280x720 (measured 2026-10-02) |
| `click x y [left\|middle\|right]` | writes `move_abs x y` / `frame` / `button 272\|273\|274 1` / `frame` / `sleep 60` / `button … 0` / `frame` into the bind-mounted `/state/input.fifo`, straight from the host | no `docker exec`; client-inputd holds the pointer capability. Evdev codes: 272 left, 273 right, 274 middle |
| `key`, `type` | `keyinject` inside the container: the compositor's `zwp_virtual_keyboard_v1` with a real evdev/pc105 keymap | true evdev keycodes, plain key names (`key Return`, `key alt+F4`), **any xkb keysym name** (`key parenleft`, `key underscore` - resolved by keyinject and tapped at the level they need) or `k:<evdev>` (`key k:28`); `key a+b` is a chord, `key a b` is two taps; `type` opens the chat box. It needs the capability **client-inputd** holds, and creates no device, so nothing reaches the host |
| `enter-world` | the same fifo click on Enter World (640,650), else `key Return` via `keyinject` | `characters.online` is the readiness signal; both paths are compositor-scoped |

* **`type` at the glue screen enters the world**: `type` opens the chat box with a Return, and at the
character list there is no chat box, so that Return hits the screen's default button (Enter World) - a
read-back taken with `type` there has already left the screen. Use `addon dump` (keyinject, no Return)
or take the oracle in world.
* **`wtype` does not work for the game**: `key2scan()` reads its renumbered keycodes - `wtype -k Up` sends key 1 = **Escape**. `keyinject` sends real evdev keycodes over the *same* protocol with the standard keymap instead (`docs/dev-stacks.md`).
* **Never inject through `/dev/uinput`** (the image used to carry `dotool` for it): a uinput device is **kernel-global**, so its keystrokes also reach the HOST's compositor and follow its **focus** - 2026-09-29 an agent's `type`/`addon dump` typed into the user's own terminal. The image no longer builds `dotool`, and `client-inputd`/`keyinject`/`grim`/`wf-recorder` are all compositor-scoped (`docs/client-input-isolation.md`).
* **The container is root here** (the compositor's runtime dir and the prefix/state); `client.sh launch` runs the game as `CLIENT_UID` via `setpriv` - agent files are root-owned.
* **`ss -tnp` names no process as root**: read `ss -tn state established`, not `grep Wow.exe`.
* **Cold launches can take minutes** (launcher patching); warm ≈25 s - `launch --wait 300`, or `--no-wait` + `status`.
* `etc/sway/config`: sway 1.10 needs `@60Hz`, not `mode 1280x720@60`; cursor theme matters (invisible pointer); floating + borderless keeps clicks stable.
* Requirements + failure modes (the NVIDIA GBM backend via `GBM_BACKENDS_PATH`, `client-inputd`'s capability hold, `keyinject`'s real evdev keymap): `docs/dev-stacks.md` -> *Client slice*.

## Readiness: do NOT trust the client's Logs

Most `Logs/*.log` stay **0 bytes** while the client runs - only `gx.log`, `Hotfix.log`, `cpu.log` are
written as it goes; `Aurora.log`, `General.log`, `Client.log`, `Connection.log` flush at exit. Measured
2026-09-28: all four empty on a client with live sockets to 1119/8181/8185, which an earlier
`client.sh` misread as "did not reach character select". Trust what flushes:

* **logged in / character list**: `docker exec -i wow-<slice>-client ss -tnp | grep Wow.exe | grep :8185` (what `launch` waits for; ~20 s);
* **in world**: `characters.online = 1` on the client's game account (`CLIENT_ACCOUNT_ID` in the slice's `.env`) - what `enter-world` waits for;
* the servers' logs (`docker logs wow-<slice>-bnetserver`, `stacks/active/<slice>/logs/worldserver/Server.log`, which flush), e.g. `[Player: <name> Player-1-..., Account: <id>]`;
* a screenshot (`./client.sh <name> shot`) - ground truth for "on screen".

## The addressing rule

The bnet port (1119) is **TLS with the dev-wildcard certificate**, and the handshake only completes for an
**IP literal** portal: a hostname sends SNI and the handshake drops (`Aurora.log`: `Fatal error
while logging in result="1016"`; bnetserver: `SSL Handshake failed stream truncated`). So the client
container shares **the db container's network namespace** (`network_mode: service:db` in
`stacks/compose.slice.yml` - `db`, not the worldserver: the dev loop restarts the worldserver all
day and a restart recreates its namespace, which stranded every joiner in the old one), and
everything it talks to is loopback:

| knob | value | where |
|---|---|---|
| client `SET portal` | `127.0.0.1` | `stacks/active/<name>/client/_retail_/WTF/Config.wtf` |
| `LoginREST.ExternalAddress` / `LocalAddress` | `127.0.0.1` | `stacks/active/<name>/configs/bnetserver.conf` |
| `auth.realmlist.address` / `port` | `127.0.0.1` / `8185` | the slice's own auth DB (world session is plain TCP) |

## Other traps

* **`docker exec` needs `-i`**: else stdin is `/dev/null` and wine's helpers segfault (`exit 139`).
* **The prefix is not relocatable**: `system32` has ~600 symlinks into the Wine tool directory (incl. `kernel32.dll`), so the tool must stay at `/usr/share/steam/compatibilitytools.d/proton-cachyos-slr`.
* **glibc ≥ 2.38** required by that tool (trixie base; bookworm: `ntdll.so` -> `GLIBC_2.38 not found`).
* **i386 libs required** (`libc6:i386`), else wine's 32-bit helpers fail with `/lib/ld-linux.so.2: could not open`.
* **`WINEDLLOVERRIDES=d3d12,d3d12core,dxgi,d3d11,d3d9=n,b` + `DXVK_ENABLE_NVAPI=1`** make the prefix's native vkd3d-proton/DXVK DLLs win (the Proton setup script is not on this path).
* **The launcher's consent keys** (`HKCU\Software\Burralis\Launcher`, three values) are in the reflinked prefix; a *fresh* one blocks on a prompt and exits on closed stdin.
* **Character select never auto-enters**: `enter-world` (one Return) is required.
* **The launcher exits ~3 s after spawning `Wow.exe`** = "patches applied", not readiness; readiness is `Logs/General.log` reaching `Switching to screen="CharacterSelect"`.

## Item 88: the popup role (patch 0189)

The popup line is `GetLFGProposal()`'s role, filled from the `Me` seat of `SMSG_LFG_PROPOSAL_UPDATE`.
**That packet's three header bits belong *after* the member records**: with them before (TC's 7.x-era
layout) the member array is read one byte early, every `Players[].Roles` is the previous seat's flag byte,
and the role is always `NONE` (the fallback draws "Damage"). Moved, the field is the client's
`PLAYER_ROLE_*` **mask** (leader 0x01, tank 0x02, healer 0x04, damage 0x08), *not* a role id. A/B + byte
table: `docs/history/framework-log.md`.

To read it on the client:

1. `.bots dungeon plan` / `status` -> the finder's role and the byte sent (`lfg` logger: `SMSG_LFG_PROPOSAL_UPDATE[...] roles: finder 0x.., sent 0x..`).
2. `./client.sh <name> launch && ./client.sh <name> enter-world`.
3. In-game: open the Dungeon Finder (or let a bot queue you); wait for the popup.
4. `addon dump` -> `GetLFGProposal()`'s roles per member beside the **drawn** fontstring text; `shot` shows the popup.
5. Compare queued role <-> packet byte <-> drawn string.

`/wth overlay` (`Modules/Overlay.lua`) shows the proposal tuple, every member's role string and the drawn
label in one screenshot - the drawn text alone cannot tell `NONE` from `DAMAGER`. A throwaway server-side
override of the per-member `Roles`/flag bytes (one byte per seat) pinned the byte -> string map.
`tools/client-testing/addons/WowTestHarness/README.md` documents the dump's JSON schema.
