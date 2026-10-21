---
name: wow-client-slice
description: Headless game client in a slice stack - create it, drive it with ./client.sh, point it at a slice or the live stack; the recorded client-action DSL, readiness, the addressing rule and the container traps (docker exec -i, i386 loader, prefix/tool coupling). Read when a bug needs the client's own view: the LFG ready popup, UI/rendering/input, or a client-server desync.
---

# The client slice, from an agent's seat

A client slice runs a **whole game client in a container** (by default a container-local, headless-only
Wayland compositor with no window anywhere - agent-only; the opt-in `wayland` mode puts the client on the
human's own compositor; its own Wine/Proton prefix, a reflinked 126 GB tree, its own
bnetserver/worldserver): describe a bug, then *observe* it.

**Reading the client's state? Use `.wth` first** (the `wow-client-rpc` skill, which also owns the secure
carrier and `.wth do`): the console asks the in-world client and Server.log gets one JSON line - no shot,
OCR, typing or /reload. Keep shots/records for pixels and motion, and keyinject for the glue screens.

## Create and drive

The op list is `./client.sh --ops` (JSON; the omp `wow_client` device and the DSL read it) and
`./client.sh <name> --help`; `./client.sh <op> --help` is the contract for one op. The core:

```bash
./stack.sh new <name> --bots 2 --with-client   # worktree + DB clone + client
./client.sh <name> status       # container, compositor, seat, inputd state, geometry verdict, sockets, screen
./client.sh <name> launch       # portal + login.txt, launcher; waits for the world socket
./client.sh <name> enter-world  # key Return via keyinject; waits for characters.online (the DB)
./client.sh <name> shot --name lfg-open   # -> stacks/active/<name>/client-evidence/*.png
./client.sh <name> evidence <label>       # shot + log digest + server hints
./client.sh <name> exec <command...>      # one shell line inside the container (docker exec -i is baked in)
```

`./stack.sh client <name> <op...>` is the same driver. Screenshots and clips are images you can read
while the slice lives; the slice's reap takes `client-evidence/` (and `logs/`) with it, so copy the
evidence out or commit it **before** `./stack.sh rm`. Against the **live** stack:
`./client.sh <name> launch --portal 192.168.1.120`.

`launch` **replaces** a running client: it closes the launcher and the game first, prints the pids it
closed and the command it starts (`--keep-existing` opts out). `close [--wait SECS]` is the same reap
without a launch (SIGTERM, a polled wait, SIGKILL, then the prefix's `wineserver`). The check is a
process-table one inside the container, so it reads the same in `sway` and `wayland` and survives a
crashed compositor.

A container's client world **presents once**: after a client has rendered, the next `Wow.exe` creates its
D3D12 device and exits before its first present, and only a container restart clears it. `start_launcher`
writes `<state>/client-world-used`; a `launch` that finds it (or that just reaped a client) restarts the
container first, and `close` leaves the marker so the next `launch` acts on it.

Other ops worth knowing: `launch --no-harness` (parks the WowTestHarness overlay for clean shots),
`launch --mods Interface` (Burralis custom files: `_retail_/mappings/*.txt` + `_retail_/files/<path>`
replace Blizzard interface files), `addon install [--from <dir>] [--secure]`, `addon dump` (`/wth dump` +
`/reload`, prints the JSON), `read [--wait-for field=value]` (decodes the addon's 30x1 state bar),
`attach <target>` / `detach` (an observer client on another slice's server: `docs/dev-stacks.md` ->
Cross-slice observer).

### Two display modes: `sway` (default) and `wayland` (opt-in)

`docker/client-entry.sh` starts a **container-local sway with `WLR_BACKENDS=headless` only**: no X server,
no XWayland, no libinput, no seatd, no `/dev/input`, no uinput, and **no window anywhere**. Wine renders
through `winewayland.drv`; `grim` (`shot`) and `wf-recorder` (`record`) are the only eyes. That is the
agent's mode.

`./client.sh <name> display wayland` is for a **human**: it writes `CLIENT_DISPLAY_MODE=wayland` into the
slice's `.env` and recreates the client so it presents **straight into the HOST's compositor**
(`stacks/compose.client-wayland.yml`). Wayland gives a client no way to read another surface or inject
input, so there `shot`, `record`, `read`, `screen`, `key`, `type`, `click`, `move`, `button` and
`evidence` **refuse with an explanation**; the agent keeps `launch`/`enter-world` (which waits for the
human's own Enter World), `status`, `logs`, `addon dump` (ask the human to type `/wth dump` + `/reload`)
and the servers' logs/DB. `display` prints the mode; `display sway` switches back.

**The human-driven loop:** a client-side scenario is tested in a slice with no integration or promotion
gate - the human drives and reports, the agent reads the slice's server log and DB, and only a proven
scenario is promoted. Only the slice's own agent writes the slice tree and runs `./dev-loop.sh --stack
<name>` (which rebuilds and restarts the worldserver). A worldserver restart drops the client, so the human
re-logs in; **SQL-only staging needs no restart**; an addon change is a `/reload`.

### Input

`client-inputd` (started by the entrypoint) holds ONE persistent `zwp_virtual_keyboard_v1` - which keeps
wine's `wl_keyboard` bound - plus ONE persistent `zwlr_virtual_pointer_v1`, uploads a real evdev/pc105
keymap, and prints one `ready` line; `keyinject` sends keys on that capability. Pointer ops: `click <x> <y>
[left|middle|right]`, `move <x> <y>`, `button <left|middle|right> <press|release>` - motion is an
**absolute seat-cursor warp** through sway's IPC (`swaymsg seat - cursor set X Y`), the press/release goes
over the fifo. Wine adopts the warp to the pixel even while it holds a relative pointer.

* **`inputd ready` is the precondition for every key.** Without the holder - the daemon's `ready` line in
  `inputd.log` **and** its process alive (`pgrep -x client-inputd`) - a sent key vanishes silently;
  `client.sh` refuses `key`/`type`/`addon dump` otherwise. The oracle is `./client.sh <name> status`
  (`inputd : ready` or `NOT READY - <last line>`); a client whose seat is dead is recreated
  (`./client.sh <name> restart`), not sent more input.
* **The compositor is the other precondition, and its socket files outlive it.** After a sway crash the
  container stays Up and nothing can draw. `status` prints `compositor: alive - <n> globals, ipc ok` or
  `compositor: DEAD ... cure: ./client.sh <name> restart`; `launch` refuses a dead one.
* **`key` / `type`:** true evdev keycodes, plain key names (`key Return`, `key alt+F4`), any xkb keysym name
  (`key parenleft`) or `k:<evdev>`; `key a+b` is a chord, `key a b` is two taps. `type` opens the chat box
  with a Return, so **`type` at the glue screen enters the world** (the Return hits Enter World): use
  `addon dump` there, or take the oracle in world.
* **Never inject through `/dev/uinput`**: a uinput device is kernel-global, so its keystrokes reach the
  HOST's compositor and follow its focus. `client-inputd`/`keyinject`/`grim`/`wf-recorder` are all
  compositor-scoped (`docs/client-input-isolation.md`). `wtype` does not work for the game: it sends
  renumbered keycodes (`wtype -k Up` is **Escape**).
* **A click is a request, not an action.** One click in three to five is silently swallowed (the
  compositor-side warp and the press race; nothing is logged). Verify the consequence, then retry; never
  assume the frame opened or the packet left.
* **Interacting with a world GameObject:** aim at the object's own tooltip pixel and click with the
  **right** button (`click <x> <y> right`). Find the pixel with the harness's world-object finder: `type
  '/wth mail scan on'`, sweep with `move`, `type '/wth mail where'`, `addon dump`, then read
  `mailSamples[].tip`/`pixel` and use an exact sample, not a grid step. Judge by the server's delta
  (`character_currency`, `character_inventory`, `character_skills`, the loot's project row), never by an
  opcode name: `CMSG_GAME_OBJ_REPORT_USE` is a correlation that never calls `obj->Use`, and a locked chest
  opens through an open-lock **cast** (`Spell::EffectOpenLock` -> `GameObject::Use`). To see it on the
  wire, set `Appender.Opcode=2,1,0,/logs/Opcode.log,w` **and** `Logger.network.opcode=1,Opcode` in the
  slice's own `configs/worldserver.conf` (logger *and* appender gate by level) and grep `GAME_OBJ`,
  `CAST_SPELL`, `LOOT`.

### Capture gates

`shot`/`record`/`read` gate on the geometry probe, which reads sway's own evidence: `border: "none"` plus a
content box (`window_rect`) that fills the container with an empty `deco_rect`. **The geometry is the
proof, not `current_border_width`.** `status` prints the verdict (`exact` with all six checks true).
Refused: a window the compositor frames, one that is not the output's size at 0,0, and `border: "csd"`
(the app's own frame is painted inside the surface, where the probe cannot see it). `--force` keeps that
deliberately skewed evidence only.

| op | what runs | note |
|---|---|---|
| `shot` | `grim` (the whole output) | wlr-screencopy; the output *is* the client |
| `record` | `wf-recorder` | h264 mp4, for motion |
| `read` | `grim -g "$(read-state.py --box)" -t ppm` | only the addon's 30x1 bar; `-o` and `-g` do not combine in grim, so no `-o`; PPM is raw RGB so the magic cells catch a channel swap |
| `key`, `type` | `keyinject` inside the container | needs the capability `client-inputd` holds; creates no device |
| `enter-world` | `key Return` via `keyinject` | `characters.online` is the readiness signal |

* **The client must render neutrally**: WoW's `Contrast` is **50** (the base trees carry 60). At 60 the whole
  frame, UI included, is a contrast expansion about mid-grey: the state bar's version byte dies (`read`
  answers `unknown bar version 0`) and any colour reasoning over a capture is off. `client.sh launch` forces
  `Contrast 50`; keep it 50 if you edit `Config.wtf`. Details: `docs/traps.md`.
* **A dead character's `type` goes nowhere**: the chat box opens in SAY, and the client sends no SAY while
  dead or a ghost. Put a GM command on a joined channel instead - `type '/1 .revive'` (General), or
  `/g`/`/p` - the server parses commands before any alive check. A character that fell through unloaded
  terrain is still under the map: snap first (`type '/1 .go xyz X Y'`), then revive.
* **The container is root** (compositor runtime dir, prefix, state); `client.sh launch` runs the game as
  `CLIENT_UID` via `setpriv`, so agent files are root-owned.
* **Cold launches take minutes** (launcher patching), warm ones about 25 s: `launch --wait 300`, or
  `--no-wait` + `status`.
* `etc/sway/config`: sway 1.10 needs `@60Hz`, not `mode 1280x720@60`; floating + borderless keeps the
  surface stable.
* Requirements + failure modes (the NVIDIA GBM backend via `GBM_BACKENDS_PATH`, `client-inputd`'s
  capability hold, `keyinject`'s keymap): `docs/dev-stacks.md` -> *Client slice*.

## Drive it by name: the recorded client-action DSL

The recorded form of a login or scenario lives in `tools/client-testing/` and runs through `client.sh`:

```bash
./client.sh <name> client-actions                 # --list the actions and tests, with their spots
./client.sh <name> client-actions character-pick-rayna      # one recorded action
./client.sh <name> run-test enters-world --dry-run # print the client.sh commands, no stack needed
./client.sh <name> run-test enters-world          # launch -> wait-screen character-list -> enter-world -> wait-bar -> assert checksum_ok -> shot
./client.sh <name> run-test character-pick        # the row click picks Rayna; the verdict is `characters.online`
./client.sh <name> run-test mail-send             # a mailbox open and a real CMSG_SEND_MAIL (asserted in the slice's DB)
```

Which login flow a client shows is a property of its **prefix**: `enters-world` is the template client's
(character list only) and `first-login` is a *fresh* prefix's (licence picker -> realm dialog -> character
list). The picker's `key Down` on a client that never draws it lands on the character list and **changes
the character**. Check with a `shot` if a login behaves oddly; the numbers are in
`spots.txt`/`licence-rows.txt`, each with its provenance.

* `launch` returns when the client holds its world socket, and **the login screens are drawn after that**:
  a click issued then lands on a blank Warband list and is silently lost. So a click on a login screen is
  followed by a *bound* wait and repeated (`actions/character-pick-rayna.txt`), and its verdict is the
  **server's** (`assert-db "SELECT name FROM characters WHERE guid=8 AND online=1" == Rayna`): the
  harness cannot see a highlight. `enters-world` claims only "be in the world".
* **`login-glue` names the login screens.** The licence picker is a popup over the `AccountLogin` screen
  and the realm dialog is `Switching to screen="RealmListUI"`; `screen-state.py` names either
  `login-glue`. The picker draws only when the client's battlenet account has more than one licence (the
  template's `TEST@TEST` has one, so slices cloned from it log straight past), and the realm dialog draws
  only while the realm is OFFLINE (`realmlist.flag = 2`). A client stuck at the picker has not opened the
  world socket, so `launch` cannot succeed on it: `tests/first-login.test` launches with `--no-wait` and
  `actions/first-login.txt` gates on `wait-screen login-glue 60`.
* A *fresh* client draws a **"What's New" panel** when the character enters the world, covering the
  mailbox pixel; `click @news-close` goes in first (harmless with no panel up). **`client.sh down` is not
  the end of the session**: the worldserver holds the character a few seconds and then writes its logout
  save *over* any setup SQL, so a test gates its setup with `wait-db "SELECT online FROM characters WHERE
  guid=8" == 0 60`, never a sleep.
* One line = one verb. The verbs: `launch`, `enter-world`, `key`, `type`, `list-pick`,
  `move`/`click`/`button`, `read`/`wait-bar`/`wait-for`/`assert`, `screen`/`wait-screen`/`assert-screen`,
  `db`/`assert-db`/`wait-db`, `server-log`/`assert-log`, `shot`/`record`, `addon`, `exec`, `sleep`, `spot`,
  or the name of an action/test, expanded inline. `client-actions --list` prints them with their arguments;
  `--dry-run` checks an edit with no client at all.
* **The verdict verbs turn "it looked right" into an exit code**, each failing the test with the line's
  number: `wait-bar` (the state bar answers, so the client is in world *and* the addon is loaded),
  `wait-for <field>=<value>`, `assert <field> <op> <value>`, `wait-screen <state> [timeout]` /
  `assert-screen <state>` (the frame's state: in-world, character-list, login-glue, loading, unknown), and
  the addon-free `assert-db <sql> <op> <value>` / `assert-log <regex> <op> <n>` (`db <sql>` runs in the
  slice's `characters` DB - say `USE world; ...` for another; `assert-db` reads in batch form because
  mysql prints its column header first). Prefer them to `sleep`.
* **A click's effect reaches the server a moment later, so the verdict WAITS**: `wait-db <sql> <op> <value>
  [timeout]` gates the first consequence; once it holds, `assert-db` pins the other fields.
* `spot <name> <x> <y> [button]` records a pixel for the run (`/wth ui info` or `/wth mail where` finds
  it); a line in `spots.txt` makes it permanent.
* Tables are data and are checked in: `spots.txt`, `licence-rows.txt`, `actions/*.txt`, `tests/*.test`.
  **Every number in them is a measurement, never a guess**; a wrong coordinate is fixed by a fresh
  measurement on a live client (a `y=0`/`?` row raises instead of clicking the top edge). Each file's
  `# reads:` header records where its numbers came from. A slice reports "recorded X, measured Y" rather
  than editing a table (`tools/**` is not a slice's to write).
* `./check.sh` runs `tools/client-testing/tests/selftest.sh` (the toolbox's selftests, the tables', and the
  op-table-vs-dispatch-arm contract).

## Readiness: do NOT trust the client's Logs

Most `Logs/*.log` stay **0 bytes** while the client runs - only `gx.log`, `Hotfix.log`, `cpu.log` are
written as it goes; `Aurora.log`, `General.log`, `Client.log`, `Connection.log` flush at exit. Trust what
flushes:

* **logged in / character list**: the world socket, `docker exec -i wow-<slice>-client ss -tn state
  established '( dport = :8185 )'` (what `launch` waits for). `ss -tnp` names no process as root, so do not
  grep for `Wow.exe`;
* **in world**: `characters.online = 1` on the client's game account (`CLIENT_ACCOUNT_ID` in the slice's
  `.env`) - what `enter-world` waits for;
* the servers' logs (`docker logs wow-<slice>-bnetserver`, `stacks/active/<slice>/logs/worldserver/Server.log`),
  e.g. `[Player: <name> Player-1-..., Account: <id>]`;
* a screenshot (`./client.sh <name> shot`) - ground truth for "on screen".

## The addressing rule

The bnet port (1119) is **TLS with the dev-wildcard certificate**, and the handshake only completes for an
**IP literal** portal: a hostname sends SNI and the handshake drops (`Aurora.log`: `Fatal error while
logging in result="1016"`; bnetserver: `SSL Handshake failed stream truncated`). So the client container
shares **the db container's network namespace** (`network_mode: service:db` in `stacks/compose.slice.yml`;
`db`, not the worldserver, because a worldserver restart recreates its namespace and strands the joiner),
and everything it talks to is loopback:

| knob | value | where |
|---|---|---|
| client `SET portal` | `127.0.0.1` | `stacks/active/<name>/client/_retail_/WTF/Config.wtf` |
| `LoginREST.ExternalAddress` / `LocalAddress` | `127.0.0.1` | `stacks/active/<name>/configs/bnetserver.conf` |
| `auth.realmlist.address` / `port` | `127.0.0.1` / `8185` | the slice's own auth DB (world session is plain TCP) |

## Where a slice's evidence goes

A slice's worktree root **is** the release tree, so an evidence set goes in `docs/evidence/<set>/` *inside
the worktree*, never `trinitycore/docs/evidence/<set>/`. Raw windows do not go in the tree at all. The
rules and their guards: `trinitycore/docs/evidence/README.md` (read it before committing a set).

## Container and prefix traps

* **`docker exec` needs `-i`**: else stdin is `/dev/null` and wine's helpers segfault (`exit 139`).
* **The prefix is not relocatable**: `system32` has ~600 symlinks into the Wine tool directory (incl.
  `kernel32.dll`), so the tool must stay at `/usr/share/steam/compatibilitytools.d/proton-cachyos-slr`.
* **glibc >= 2.38** is required by that tool (trixie base; bookworm: `ntdll.so` -> `GLIBC_2.38 not found`).
* **i386 libs required** (`libc6:i386`), else wine's 32-bit helpers fail with `/lib/ld-linux.so.2: could not open`.
* **`WINEDLLOVERRIDES=d3d12,d3d12core,dxgi,d3d11,d3d9=n,b` + `DXVK_ENABLE_NVAPI=1`** make the prefix's native
  vkd3d-proton/DXVK DLLs win.
* **The launcher's consent keys** (`HKCU\Software\Burralis\Launcher`, three values) are in the reflinked
  prefix; a *fresh* one blocks on a prompt and exits on closed stdin.
* **Character select never auto-enters**: `enter-world` (one Return) is required.
* **The launcher exits ~3 s after spawning `Wow.exe`** = "patches applied", not readiness; readiness is the
  world socket (what `launch` waits for).

## Reading the LFG popup role on the client

The popup line is `GetLFGProposal()`'s role, filled from the `Me` seat of `SMSG_LFG_PROPOSAL_UPDATE`; the
field is the client's `PLAYER_ROLE_*` **mask** (leader 0x01, tank 0x02, healer 0x04, damage 0x08), not a
role id.

1. `.bots dungeon plan` / `status` -> the finder's role and the byte sent (`lfg` logger:
   `SMSG_LFG_PROPOSAL_UPDATE[...] roles: finder 0x.., sent 0x..`).
2. `./client.sh <name> launch && ./client.sh <name> enter-world`.
3. `key i` opens the Group Finder; `./client.sh <name> click <x> <y>` on a dungeon row and on Find Group
   (emits `CMSG_DF_JOIN`), or let a bot queue you. Locate the controls with the harness's `/wth queue`
   locator (names and screen-space rects/centres).
4. `addon dump` -> `GetLFGProposal()`'s roles per member beside the **drawn** fontstring text; `shot` shows
   the popup. `/wth overlay` (`Modules/Overlay.lua`) shows the proposal tuple, every member's role string
   and the drawn label in one screenshot.
5. Compare queued role <-> packet byte <-> drawn string.

`tools/client-testing/addons/WowTestHarness/README.md` documents the dump's JSON schema.

## Aiming at a protected frame: read it, then click it

```bash
./client.sh <name> type '/wth ui select <frame name>'   # pin it (or /wth ui mouse: follow the cursor)
./client.sh <name> read                                 # -> ui_sel_x, ui_sel_y, ui_sel_w, ui_sel_h, ui_sel_enabled, ui_sel_hover
./client.sh <name> move <cx> <cy>                       # cx = x + w/2, cy = y + h/2
./client.sh <name> read --wait-for ui_sel_hover=1 --timeout 20   # the pointer is over it, now
./client.sh <name> click <cx> <cy>
```

* The rect is already in the pixels `move`/`click` take, through the ONE UI->screen conversion
  (`WTH.ScreenRect`), and falls back to `Region:GetBoundsRect()` when `GetLeft`/`GetTop` are nil (every
  mail frame). `factor=?` or absent cells mean the conversion could not be read: **do not click then**.
* `ui_sel_enabled=0` explains a click that "did nothing" with no server-side mystery (a Send button is
  disabled while the compose frame has no recipient).
* **`ui_sel_hover` needs a focus API that answers**: 12.1's `GetMouseFocus()` does not, so the module asks
  `GetMouseFoci()` first and writes an unknown answer as an **absent** field, not a `0`. If the field is
  absent, the pinned rect and `ui_sel_enabled` still work; verify a click by its *consequence* (a
  server-side `assert-db`, a screenshot, the client's own refusal text).
* Find the frame first: `/wth ui find mail`, `/wth ui walk MailFrame 3`, `/wth ui info`. A pin does not
  survive `/reload`; with no pin the group describes whatever is under the cursor. `/wth ui select <name>`
  on a name that is not in `_G` **clears** the pin.
* A mailbox opens only by interacting with the gameobject (right-click the pixel `/wth mail scan on` + a
  pointer sweep + `/wth mail where` reports, `mailbox=yes`). `ShowUIPanel(MailFrame)` leaves the packet with
  no mailbox guid, and `CanOpenMailBox` (`MailHandler.cpp`) drops it silently. A send from there reaches
  the server (`CMSG_SEND_MAIL` -> a `mail` row; the client itself refuses with `You don't have enough
  money.`, which also proves a click reached the button). `tests/mail-send.test` is the recorded version.
* An addon-created macro is **tainted**: its first restricted call is blocked and the popup names the
  addon, even though `MACRO <n>` is a valid binding a hardware key press executes.
