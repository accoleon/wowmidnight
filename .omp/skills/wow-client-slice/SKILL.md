---
name: wow-client-slice
description: Headless game client in a slice stack - create it, drive it with ./client.sh, point it at a slice or the live stack; traps (portal must be an IP literal, docker exec -i, i386 loader, prefix/tool coupling). Read when a bug needs the client's own view: the LFG ready popup, UI/rendering/input, or a client-server desync.
---

# The client slice, from an agent's seat

A client slice runs a **whole game client in a container** (Xvfb 1280x720, its own Wine/Proton prefix, a
reflinked 126 GB tree, its own bnetserver/worldserver): describe a bug, then *observe* it.

## Create and drive

```bash
./stack.sh new <name> --bots 2 --with-client # worktree + DB clone + client (≈30 s, 0 new bytes; template snapshots itself once)
./client.sh <name> status
./client.sh <name> launch # portal + login.txt, launcher, waits for the world socket (≈20 s)
./client.sh <name> enter-world # Return, then waits for characters.online (the DB)
./client.sh <name> shot --name lfg-open # -> stacks/active/<name>/client-evidence/*.png
./client.sh <name> logs --which general --grep 'screen|LFG'
./client.sh <name> addon install # tools/client-testing/addons -> AddOns
./client.sh <name> addon dump # /wth dump + /reload, prints the JSON dump
./client.sh <name> launch --no-harness # launch with the WowTestHarness overlay parked (clean screenshots)
./client.sh <name> read # decode the addon's encoded state bar (30x1 at 0,0) -> JSON (item 243)
./client.sh <name> read --wait-for lfg_role_drawn=3 # poll the bar until the ready popup's drawn role reads 3
./client.sh <name> queue-shot --role tank|healer|dps # queue + photograph the ready popup (item 321)
./client.sh <name> evidence <label> # shot + log digest + server hints
./client.sh <name> display visible # human watches/drives over VNC
./client.sh <name> vnc # viewer command (127.0.0.1:5901+)
./client.sh <name> record --seconds 20 # .mp4, for motion
./stack.sh client <name> <op...> # same driver, via stack.sh
```

Screenshots/clips are images **you can read** while the slice lives
(`read stacks/active/<name>/client-evidence/<file>.png`) — but since 2026-10-01 the reap takes
`client-evidence/` (and `logs/`) with it, so copy the evidence out or commit it **before**
`./stack.sh rm`. Against the **live** stack: `./client.sh <name> launch --portal 192.168.1.120`.

Display modes (`./client.sh <name> display headless|visible|host|wayland|sway`; switching recreates the game containers):

| mode | what it is | use |
|---|---|---|
| `headless` | Xvfb only - the fallback when the host cannot seat `sway` | `shot`, `record`, `key/type/click`, `enter-world` |
| `visible` | Xvfb **+ x11vnc** on `127.0.0.1:5901+` | agent drives, human watches over VNC - not for playing |
| `host` | a window on the host's X display (`:0`) | human plays via XWayland; agent can screenshot/inject |
| `wayland` | **native surface on the host compositor**, no X server; `winewayland.drv` presents to KWin | the human's mode (no VNC, no XWayland hop - the human presses Enter World); the agent gets no pixels/input - `shot\|record\|key\|type\|click\|enter-world` refuse |
| `sway` (**the default for `--with-client`** when `/dev/input` and the `input` group exist) | headless sway compositor in the container (no X, no XWayland), game through `winewayland.drv` | the agent's cheap X-free mode: `shot`=`grim`, `record`=`wf-recorder`, `click`=`wlrctl`, `key`/`type`=`keyinject` (compositor-scoped, real evdev keymap), `read`=the addon's bar, `enter-world`=a `wlrctl` click. ~8x less CPU than Xvfb. See below |

### The `sway` mode

`./stack.sh new <name> --bots 2 --with-client` picks it by default (user decision 2026-10-01; pass `--client-display headless` for Xvfb, or `./client.sh <name> display sway` to switch a stack). Same verbs as the X11 modes, different tools:

**`shot`/`record`/`click` gate on the geometry probe, and it passes here.** The gate (item 244) reads
each backend's own evidence instead of one oracle: sway reports its frame as `border: "none"` plus a
content box (`window_rect`) that fills the container with an empty `deco_rect` (its `get_tree` has no
`decorations` key at all - `sway/ipc-json.c`), which is what `default_floating_border none` plus the
per-window `border none` rules in `etc/sway/config.headless` pin. **The geometry is the proof, not
`current_border_width`**: sway leaves that at its default 2 while drawing nothing (measured 2026-10-01,
slice `swaygate`). The missing `GxWindowedResolution` - written only by a *windowed* client - is excused
while the surface *is* the output at 0,0, the shape X11-without-a-WM already had. Before 2026-10-01 the two checks
had no sway answer (`swaydef`: `width/size/origin/screen` true, `undecorated_measured` and
`client_reports_expected` false) and every `shot`/`click` needed `--force`. **Verified end to end
2026-10-01 (slice `swaygate2`)**: `geometry` reads `exact` with all six checks true and exits 0, and
`shot` wrote a 1280x720 PNG - no `--force` anywhere. Still refused: a window the
compositor *does* frame, one that is not the output's size at 0,0, and `border: "csd"` - the app's own
frame is painted inside the surface, where the probe cannot see it. `--force` remains only for
deliberately keeping skewed evidence.

| op | what runs | note |
|---|---|---|
| `shot` | `grim -o HEADLESS-1` | wlr-screencopy (`import -window root`) |
| `read` | `grim -g "$(read-state.py --box)" -t ppm` | only the addon's 30x1 bar. Note `-o` and `-g` do **not** combine (grim 1.10.1 ignores `-g` with `-o` - measured 2026-09-30), so no `-o` here; the X11 modes crop the same box with `import -crop "$(read-state.py --box im)"`. PPM because it is raw RGB - the magic cells catch a channel swap |
| `record` | `wf-recorder -o HEADLESS-1` | h264 mp4 (74 frames / 5 s) |
| `click x y` | `wlrctl pointer move -10000 -10000; move x y; click left\|middle\|right` | rootless relative pointer: homes to 0,0 first |
| `key`, `type` | `keyinject` inside the container: the compositor's `zwp_virtual_keyboard_v1` with a real evdev/pc105 keymap | true evdev keycodes, xdotool-style names (`key Return`, `key alt+F4`); `type` opens the chat box. Creates no device, so nothing reaches the host |
| `enter-world` | a `wlrctl` click on Enter World (640,650), else `key Return` via `keyinject` | `characters.online` is the readiness signal; both paths are compositor-scoped |

* **`wtype`/`wlrctl keyboard type` do not work for the game**: `key2scan()` reads their renumbered keycodes - `wtype -k Up` sends key 1 = **Escape**. `keyinject` sends real evdev keycodes over the *same* protocol with the standard keymap instead (`docs/dev-stacks.md`).
* **Never inject through `/dev/uinput`** (the image used to carry `dotool` for it): a uinput device is **kernel-global**, so its keystrokes also reach the HOST's compositor and follow its **focus** - 2026-09-29 an agent's `type`/`addon dump` typed into the user's own terminal. The image no longer builds `dotool`, the compose override no longer passes `/dev/uinput`, and `keyinject`/`wlrctl`/`grim`/`wayvnc` are all compositor-scoped (`docs/client-input-isolation.md`).
* **The container is root here** (the seat, the input nodes); `client.sh launch` runs the game as `CLIENT_UID` via `setpriv` - agent files are root-owned.
* **`ss -tnp` names no process as root**: read `ss -tn state established`, not `grep Wow.exe`.
* **Cold launches can take minutes** (launcher patching); warm ≈25 s - `launch --wait 300`, or `--no-wait` + `status`.
* `etc/sway/config.headless`: sway 1.10 needs `@60Hz`, not `mode 1280x720@60`; cursor theme matters (invisible pointer); floating + borderless keeps clicks stable.
* Requirements + failure modes (`GBM_BACKENDS_PATH`, `seatd` + `SEATD_VTBOUND=0`, the host's devices on the seat, `keyinject`/`wlrctl`): `docs/dev-stacks.md` -> *Client slice*.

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
