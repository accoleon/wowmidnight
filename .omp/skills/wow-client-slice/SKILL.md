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
./client.sh <name> shot --name lfg-open # -> stacks/<name>/client-evidence/*.png
./client.sh <name> logs --which general --grep 'screen|LFG'
./client.sh <name> addon install # tools/client-testing/addons -> AddOns
./client.sh <name> addon dump # /wth dump + /reload, prints the JSON dump
./client.sh <name> read # decode the addon's encoded state bar (26x1 at 0,0) -> JSON (item 243)
./client.sh <name> evidence <label> # shot + log digest + server hints
./client.sh <name> display visible # human watches/drives over VNC
./client.sh <name> vnc # viewer command (127.0.0.1:5901+)
./client.sh <name> record --seconds 20 # .mp4, for motion
./stack.sh client <name> <op...> # same driver, via stack.sh
```

Screenshots/clips are images **you can read** (`read stacks/<name>/client-evidence/<file>.png`);
evidence survives `./stack.sh rm`. Against the **live** stack: `./client.sh <name> launch --portal 192.168.1.120`.

Display modes (`./client.sh <name> display headless|visible|host|wayland|sway`; switching recreates the game containers):

| mode | what it is | use |
|---|---|---|
| `headless` (default) | Xvfb only | `shot`, `record`, `key/type/click`, `enter-world` |
| `visible` | Xvfb **+ x11vnc** on `127.0.0.1:5901+` | agent drives, human watches over VNC - not for playing |
| `host` | a window on the host's X display (`:0`) | human plays via XWayland; agent can screenshot/inject |
| `wayland` | **native surface on the host compositor**, no X server; `winewayland.drv` presents to KWin | the human's mode (no VNC, no XWayland hop - the human presses Enter World); the agent gets no pixels/input - `shot\|record\|key\|type\|click\|enter-world` refuse |
| `sway` | headless sway compositor in the container (no X, no XWayland), game through `winewayland.drv` | the agent's cheap X-free mode: `shot`=`grim`, `record`=`wf-recorder`, `click`=`wlrctl`, `read`=the addon's bar, `enter-world`=a `wlrctl` click. **Keys/`type` are refused here** (dotool's uinput is kernel-global and follows the host's focus - 2026-09-30 incident); use the X11 mode for anything that needs them. ~8x less CPU than Xvfb. See below |

### The `sway` mode

`./stack.sh new <name> --bots 2 --with-client --client-display sway` (or `./client.sh <name> display sway`). Same verbs as the X11 modes, different tools:

| op | what runs | note |
|---|---|---|
| `shot` | `grim -o HEADLESS-1` | wlr-screencopy (`import -window root`) |
| `read` | `grim -g "$(read-state.py --box)" -t ppm` | only the addon's 26x1 bar. Note `-o` and `-g` do **not** combine (grim 1.10.1 ignores `-g` with `-o` - measured 2026-09-30), so no `-o` here; the X11 modes crop the same box with `import -crop "$(read-state.py --box im)"`. PPM because it is raw RGB - the magic cells catch a channel swap |
| `record` | `wf-recorder -o HEADLESS-1` | h264 mp4 (74 frames / 5 s) |
| `click x y` | `wlrctl pointer move -10000 -10000; move x y; click left\|middle\|right` | rootless relative pointer: homes to 0,0 first |
| `key`, `type` | `dotoolc` -> the FIFO `dotoold` reads -> `dotool` -> uinput | real evdev keycodes (`key k:103`), xdotool-style names; `type` opens the chat box |
| `enter-world` | a `wlrctl` click on Enter World (640,650), else `key Return` with `--host-input` | `characters.online` is the readiness signal; the click is compositor-scoped, the key is not |

* **`wtype`/`wlrctl keyboard type` do not work**: `key2scan()` reads their renumbered keycodes - `wtype -k Up` sends key 1 = **Escape**. Use `dotool` (uinput); its keys leak to the host desktop, `wlrctl`/`grim`/`wayvnc` stay compositor-scoped (`docs/dev-stacks.md`). **`dotool` key input is FORBIDDEN in this project (2026-09-30 incident):** its uinput device is a *kernel* device, so the keystrokes follow the host's **focus** - an agent's `type`/`addon dump` typed into the user's own terminal. `client.sh key|type` and `addon dump` **refuse in sway mode, with no override**; `enter-world` clicks the button through `wlrctl` (compositor-scoped, safe). Key-driven client work therefore belongs in the **X11/headless** display mode, whose `xdotool` path never leaves the container; the durable fix (a compositor-scoped injector with the standard evdev keymap, no uinput at all) and the interim host rule are specified in `docs/client-input-isolation.md`. The host here is KWin on `seat0`; the device is `DOTOOL_KEYBOARD_NAME` = `dotool virtual keyboard` (`docker/client-entry.sh`).
* **The container is root here** (`/dev/uinput`, the seat, the input nodes); `client.sh launch` runs the game as `CLIENT_UID` via `setpriv` - agent files are root-owned.
* **`ss -tnp` names no process as root**: read `ss -tn state established`, not `grep Wow.exe`.
* **Cold launches can take minutes** (launcher patching); warm ≈25 s - `launch --wait 300`, or `--no-wait` + `status`.
* `etc/sway/config.headless`: sway 1.10 needs `@60Hz`, not `mode 1280x720@60`; cursor theme matters (invisible pointer); floating + borderless keeps clicks stable.
* Requirements + failure modes (`GBM_BACKENDS_PATH`, `seatd` + `SEATD_VTBOUND=0`, device cgroup, uinput on the seat first): `docs/dev-stacks.md` -> *Client slice*.

## Readiness: do NOT trust the client's Logs

Most `Logs/*.log` stay **0 bytes** while the client runs - only `gx.log`, `Hotfix.log`, `cpu.log` are
written as it goes; `Aurora.log`, `General.log`, `Client.log`, `Connection.log` flush at exit. Measured
2026-09-28: all four empty on a client with live sockets to 1119/8181/8185, which an earlier
`client.sh` misread as "did not reach character select". Trust what flushes:

* **logged in / character list**: `docker exec -i wow-<slice>-client ss -tnp | grep Wow.exe | grep :8185` (what `launch` waits for; ~20 s);
* **in world**: `characters.online = 1` on the client's game account (`CLIENT_ACCOUNT_ID` in the slice's `.env`) - what `enter-world` waits for;
* the servers' logs (`docker logs wow-<slice>-bnetserver`, `stacks/<slice>/logs/worldserver/Server.log`, which flush), e.g. `[Player: <name> Player-1-..., Account: <id>]`;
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
| client `SET portal` | `127.0.0.1` | `stacks/<name>/client/_retail_/WTF/Config.wtf` |
| `LoginREST.ExternalAddress` / `LocalAddress` | `127.0.0.1` | `stacks/<name>/configs/bnetserver.conf` |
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
