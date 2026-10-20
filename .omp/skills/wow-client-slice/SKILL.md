---
name: wow-client-slice
description: Headless game client in a slice stack - create it, drive it with ./client.sh, point it at a slice or the live stack; traps (portal must be an IP literal, docker exec -i, i386 loader, prefix/tool coupling). Read when a bug needs the client's own view: the LFG ready popup, UI/rendering/input, or a client-server desync.
---

# The client slice, from an agent's seat

A client slice runs a **whole game client in a container** (by default a container-local,
headless-only Wayland compositor with no window anywhere - X-free, agent-only; the opt-in `wayland`
mode instead puts the client on the human's own compositor; its own Wine/Proton prefix, a reflinked
126 GB tree, its own bnetserver/worldserver): describe a bug, then *observe* it.

**Reading the client's state? Use `.wth` first** (the `wow-client-rpc` skill, item 560): the console
asks the in-world client and Server.log gets one JSON line - no shot, OCR, typing or /reload. Keep
shots/records for pixels and motion, and keyinject for the glue screens.

## Create and drive

The op list is `client.sh`'s own usage block - `./client.sh <name> --help` is the contract; these are
its ops:

```bash
./stack.sh new <name> --bots 2 --with-client # worktree + DB clone + client (≈30 s, 0 new bytes; template snapshots itself once)
./client.sh <name> status      # container, compositor, seat, inputd state, geometry verdict, sockets, screen
./client.sh <name> display [sway|wayland] # print or switch the display mode (sway: agent-only default; wayland: on YOUR compositor, for a human)
./client.sh <name> launch      # portal + login.txt, launcher, waits for the world socket (≈20 s)
./client.sh <name> close       # stop the launcher/game in the container (launch replaces one anyway; a used world needs a container restart, which the next launch does itself - item 366)
./client.sh <name> up | down | restart # the client container alone (no other service is touched)
./client.sh <name> enter-world # key Return via keyinject; waits for characters.online (the DB)
./client.sh <name> shot --name lfg-open # -> stacks/active/<name>/client-evidence/*.png
./client.sh <name> record --seconds 20 # .mp4, for motion
./client.sh <name> logs --which general --grep 'screen|LFG'
./client.sh <name> addon install | dump # test addons -> AddOns; /wth dump + /reload, prints the JSON
./client.sh <name> launch --no-harness # launch with the WowTestHarness overlay parked (clean shots)
./client.sh <name> launch --mods Interface # Burralis custom files: _retail_/mappings/*.txt (fileId;path) + _retail_/files/<path> replace Blizzard interface files (item 560)
./client.sh <name> addon install --from stacks/active/<name>/addon-wip # install a slice-local working copy of the addons (a slice cannot write tools/**; item 560)
./client.sh <name> addon install --secure [--block FILE] # + the SECURE carrier (Blizzard_SharedXMLBase/Flags.lua at the client's build from wow-ui-source + tools/client-testing/secure/WthSecure.lua); loaded untainted only by launch --mods Interface, which refuses a stale carrier (tools/client-testing/secure/wth-carrier check) - slices only, never the human's live client (item 560)
./client.sh <name> read # decode the addon's encoded state bar (30x1 at 0,0) -> JSON (item 243)
./client.sh <name> read --wait-for lfg_role_drawn=3 # poll the bar until that field reads 3
./client.sh <obs> attach <target> [--dry-run] | detach # observer client plays on another slice's server; recipe, the realmlist.localAddress trap, and 'enter-world polls the TARGET db when attached': docs/dev-stacks.md -> Cross-slice observer
./client.sh <name> key Return | type hello # keyinject: real evdev keycodes through the held keyboard
./client.sh <name> click 640 650 | move 100 200 | button left press # absolute seat-cursor warp + fifo button
./client.sh <name> evidence <label> # shot + log digest + server hints
./client.sh <name> exec <command...> # one shell line inside the container (docker exec -i is baked in)
./stack.sh client <name> <op...> # same driver, via stack.sh
```

Screenshots/clips are images **you can read** while the slice lives
(`read stacks/active/<name>/client-evidence/<file>.png`) — but since 2026-10-01 the reap takes
`client-evidence/` (and `logs/`) with it, so copy the evidence out or commit it **before**
`./stack.sh rm`. Against the **live** stack: `./client.sh <name> launch --portal 192.168.1.120` (the
portal must be an IP literal - a hostname sends SNI and the TLS handshake drops).

`launch` **replaces** a client that is already running: it closes the launcher and the game first,
prints the pids it closed and the command it starts, then launches (user, 2026-10-07 - before this, a
re-launch during a test left two clients, i.e. two windows on the human's own desktop in `wayland`).
`close [--wait SECS]` is the same reap without a launch behind it (SIGTERM, a polled wait, SIGKILL
after `--wait`, default 5, then the prefix's `wineserver`), and says so when nothing is running;
`launch --keep-existing` is the explicit opt-out.  The check is a **process-table** one inside the
container (`pgrep -f "Wow\.exe|Burralis Game Launcher\.exe"`, `ps`/`/proc` if `pgrep` is ever gone,
zombies skipped) - deliberately not sway and not a socket, so it reads the same in `sway` and
`wayland` and survives a crashed compositor.

And a container's client world **presents once** (item 366): `start_launcher` writes
`<state>/client-world-used`, and a `launch` that finds it - or that just reaped a client - restarts the
container before starting the launcher (`close` leaves the marker, so the next `launch` acts on it).
The reason is measured and there is no file to delete: after a client has rendered, the next Wow.exe
creates its D3D12 device and then exits before its first present, and only a container restart clears it.

### Two display modes: `sway` (default) and `wayland` (opt-in)

`docker/client-entry.sh` starts a **container-local sway with `WLR_BACKENDS=headless` only**: no X
server, no XWayland, no libinput backend, no seatd, no `/dev/input`, no uinput, and **no window
anywhere** (nothing binds a host Wayland socket). Wine renders through `winewayland.drv`; `grim`
(`shot`) and `wf-recorder` (`record`) are the only eyes. That is the agent's mode and the default.

The opt-in mode is for a **human**: `./client.sh <name> display wayland` writes
`CLIENT_DISPLAY_MODE=wayland` into the slice's `.env` and recreates the client so it presents
**straight into the HOST's compositor** through a socket bound into the slice's own runtime dir
(`stacks/compose.client-wayland.yml`; `CLIENT_WAYLAND=1` starts no compositor in the container).
Wayland gives a client no way to read another surface or inject input, so there `shot`, `record`,
`read`, `screen`, `key`, `type`, `click`, `move`, `button` and `evidence` **refuse with an
explanation**; the agent keeps `launch`/`enter-world` (`enter-world` waits for the human's own Enter
World), `status`, `logs`, `addon dump` (ask the human to type `/wth dump` + `/reload`, then wait for
the SavedVariables file) and the servers' logs/DB. `./client.sh <name> display` prints the current
mode; `display sway` switches back. The X11-era modes (`headless`, `visible`, `host`),
`--client-display` and the X-era `.env` keys are **deleted** (the opt-in `wayland` is not - it is the
human's mode).

**The human-driven loop** (why `wayland` exists): a client-side scenario is tested in a slice with no
integration or promotion gate - the human drives and reports, the agent reads the slice's server log
and DB, and only a proven scenario is promoted. Only the slice's own agent writes the slice tree and
runs `./dev-loop.sh --stack <name>` (which rebuilds and restarts the worldserver); the human is at the
keyboard of the `wayland` client. A worldserver restart drops the client, so the human re-logs in
(~15 s), but **SQL-only staging needs no restart** (currency/project rows are read live). On the
client side an addon change is a `/reload`.

**Input is keyboard and pointer.** `client-inputd` (started by the entrypoint) holds ONE persistent
`zwp_virtual_keyboard_v1` - which is what keeps wine's `wl_keyboard` bound - plus ONE persistent
`zwlr_virtual_pointer_v1` (item 328 restored the pointer: the seat reports a POINTER capability and
`/state/input.fifo` is back), uploads a real evdev/pc105 keymap, and prints one `ready` line;
`keyinject` sends keys on that capability. Pointer ops: `click <x> <y> [left|middle|right]`,
`move <x> <y>`, `button <left|middle|right> <press|release>` - motion is an **absolute seat-cursor
warp** through sway's own IPC (`swaymsg seat - cursor set X Y`), the press/release goes over the fifo.
Item 326's "an absolute click can never land" was a property of the *deleted* fifo `motion_absolute`
path, not of the compositor: wine adopts the warp to the pixel even while it holds a
`zwp_relative_pointer_v1` (relative mode) - 7/7 warps exact on slice `mouse-verify` (2026-10-04).
`enter-world` is still one `key Return`.

**Interacting with a world GameObject (item 364): aim at the object's own tooltip pixel, use the right
button, and judge by the server - not by an opcode name you guessed.** Find the pixel first: the
mailbox locator is a generic world-object finder - `type '/wth mail scan on'`, sweep with `move`,
`type '/wth mail where'`, `addon dump` - read `mailSamples[].tip`/`pixel` (last 64 samples) and use its
exact sample, not a grid step (item 357's 5x5 grid at a 30 px step left every point 18-23 px from a
`size 0.5` chest, and its recorded `(548,344)` was a *different* object, which is why 32 right-button
presses there sent nothing while `(640,380)` looted). Click with the **right** button (`click <x> <y>
right`, evdev 273; `272` is LEFT) - a left click at the *correct* pixel was never run, so treat it as
untested rather than harmless. Then judge by the server's own delta (`character_currency`,
`character_inventory`, `character_skills`, the loot's project row), never by an opcode name: the loot
session counted `CMSG_GAME_OBJ_REPORT_USE` (0x3E008A) x8 and `CMSG_GAME_OBJ_USE` (0x3E0089) x0, but
REPORT_USE is a correlation - `HandleGameobjectReportUse` never calls `obj->Use`, and an archaeology
find is a **locked** chest, so the interact is an open-lock **cast** (`Spell::EffectOpenLock` ->
`GameObject::Use`). Grep `GAME_OBJ` (both names) plus `CAST_SPELL`/`LOOT` if you want it on the wire:
`Appender.Opcode=2,1,0,/logs/Opcode.log,w` **and** `Logger.network.opcode=1,Opcode` in the slice's own
`configs/worldserver.conf` (logger *and* appender gate by level), proven with any chat line. One click
in 3-5 is silently swallowed (`spots.txt`), so retry >=5 times and re-hover before each press. A second
`launch` in the same client container can also die silently (Wow.exe exits after `D3d12 Device Create
successful`). Since item 366 that failure is named: `client.sh` records a used client world in the
slice's state dir and `launch` restarts the container itself when a client has already run in it, so a
replacement client starts in a fresh container (and `close` tells you the next launch will do that).
Only a container **restart** clears the state - a used world does not heal, and no file removal cures it.

**`inputd ready` is the precondition for every key.** Without the holder - the daemon's `ready` line
in `inputd.log` **and** its process alive (`pgrep -x client-inputd` in the container) - a sent key
vanishes, and the failure is silent at the game end; `client.sh` refuses `key`/`type`/`addon dump`
otherwise. The log alone is not enough: `/state` is a persistent bind mount, so `inputd.log` outlives
the container that wrote it. The oracle is `./client.sh <name> status` (`inputd : ready` or
`NOT READY - <last line>`); a client whose seat is already dead must be recreated
(`./client.sh <name> restart`), not sent more input.

**The compositor is the other precondition, and its socket files outlive it.** After sway segfaults,
`wayland-1` and `sway-ipc.<uid>.<pid>` are still on disk, so the container stays Up and nothing can
draw. `status` asks the compositor for an IPC round-trip and prints `compositor: alive - <n> globals,
ipc ok` (48 globals on a healthy client) or `compositor: DEAD ... cure: ./client.sh <name> restart`;
`launch` refuses a dead one in seconds instead of burning its whole wait to say `NOT logged in`
(item 349, measured 2026-10-06 - a launch spent its full 150 s on it).

**`shot`/`record`/`read` gate on the geometry probe, and it passes here.** The gate reads sway's own
evidence: `border: "none"` plus a content box (`window_rect`) that fills the container with an empty
`deco_rect` (its `get_tree` has no `decorations` key - `sway/ipc-json.c`), pinned by
`default_floating_border none` plus the per-window `border none` rules in `etc/sway/config`. **The
geometry is the proof, not `current_border_width`** (sway leaves that at its default 2 while drawing
nothing). The missing `GxWindowedResolution` - written only by a *windowed* client - is excused while
the surface *is* the output at 0,0. Verified end to end 2026-10-01 (slice `swaygate2`): the `status`
geometry verdict reads `exact` with all six checks true, and `shot` writes a 1280x720 PNG with no
`--force`. Still refused: a window the compositor *does* frame, one that is not the output's size at
0,0, and `border: "csd"` - the app's own frame is painted inside the surface, where the probe cannot
see it (a decorated or mis-sized window skews every capture, which is the whole reason the gate
exists). `--force` keeps that deliberately skewed evidence only; otherwise `shot`/`record`/`read` exit
non-zero.

| op | what runs | note |
|---|---|---|
| `shot` | `grim` (the whole output) | wlr-screencopy; the output *is* the client |
| `record` | `wf-recorder` | h264 mp4 (74 frames / 5 s), for motion |
| `read` | `grim -g "$(read-state.py --box)" -t ppm` | only the addon's 30x1 bar. Note `-o` and `-g` do **not** combine (grim 1.10.1 ignores `-g` with `-o` - measured 2026-09-30), so no `-o` here. PPM because it is raw RGB - the magic cells catch a channel swap |
| `key`, `type` | `keyinject` inside the container: the compositor's `zwp_virtual_keyboard_v1` with a real evdev/pc105 keymap | true evdev keycodes, plain key names (`key Return`, `key alt+F4`), **any xkb keysym name** (`key parenleft`, `key underscore` - resolved by keyinject and tapped at the level they need) or `k:<evdev>` (`key k:28`); `key a+b` is a chord, `key a b` is two taps; `type` opens the chat box. It needs the capability **client-inputd** holds, and creates no device, so nothing reaches the host |
| `enter-world` | `key Return` via `keyinject` | `characters.online` is the readiness signal; compositor-scoped |

* **`type` at the glue screen enters the world**: `type` opens the chat box with a Return, and at the
character list there is no chat box, so that Return hits the screen's default button (Enter World) - a
read-back taken with `type` there has already left the screen. Use `addon dump` (keyinject, no Return)
or take the oracle in world.

* **A dead character's `type` goes nowhere** (trap `client-dead-type-say`): the chat box opens in SAY,
and the client sends no SAY while dead or a ghost. Put a GM command on a joined channel instead -
`type '/1 .revive'` (General), or `/g`/`/p` - the server parses commands before any alive check.
A character that fell through unloaded terrain is still under the map: snap first (`type '/1 .go xyz X Y'`), then revive.
* **`wtype` does not work for the game**: `key2scan()` reads its renumbered keycodes - `wtype -k Up` sends key 1 = **Escape**. `keyinject` sends real evdev keycodes over the *same* protocol with the standard keymap instead (`docs/dev-stacks.md`).
* **The client must render neutrally**: WoW's `Contrast` is **50** (the base trees carry 60). At 60 the whole frame - UI included - is a contrast expansion about mid-grey (`out = 1.0345*in - 4.20`, measured 2026-10-02 on slice `bargamma`), so `1 -> 0` and `24 -> 20`: the state bar's version byte dies (`read` answers `unknown bar version 0`) and any colour reasoning over a capture is off. `client.sh launch` forces `Contrast 50` for you; if you ever edit `Config.wtf` yourself, keep it 50. Details: `docs/traps.md`.
* **Never inject through `/dev/uinput`** (the image used to carry `dotool` for it): a uinput device is **kernel-global**, so its keystrokes also reach the HOST's compositor and follow its **focus** - 2026-09-29 an agent's `type`/`addon dump` typed into the user's own terminal. The image no longer builds `dotool`, and `client-inputd`/`keyinject`/`grim`/`wf-recorder` are all compositor-scoped (`docs/client-input-isolation.md`).
* **The container is root here** (the compositor's runtime dir and the prefix/state); `client.sh launch` runs the game as `CLIENT_UID` via `setpriv` - agent files are root-owned.
* **`ss -tnp` names no process as root**: read `ss -tn state established`, not `grep Wow.exe`.
* **Cold launches can take minutes** (launcher patching); warm ≈25 s - `launch --wait 300`, or `--no-wait` + `status`.
* `etc/sway/config`: sway 1.10 needs `@60Hz`, not `mode 1280x720@60`; floating + borderless keeps the surface stable.
* Requirements + failure modes (the NVIDIA GBM backend via `GBM_BACKENDS_PATH`, `client-inputd`'s capability hold, `keyinject`'s real evdev keymap): `docs/dev-stacks.md` -> *Client slice*.

## Drive it by name: the recorded client-action DSL (item 347)

Hand-driving a login is a dozen ops, two of them raw pixels somebody found by trial.  The recorded
form lives in `tools/client-testing/` and is run through `client.sh`:

```bash
./client.sh <name> client-actions                 # --list the actions and tests, with their spots
./client.sh <name> client-actions character-pick-rayna      # one recorded action
./client.sh <name> run-test enters-world --dry-run # print the client.sh commands, no stack needed
./client.sh <name> run-test enters-world          # launch -> wait-screen character-list ->
                                                  # enter-world -> wait-bar 30 -> assert checksum_ok
                                                  # -> shot (no row click: see below)
./client.sh <name> run-test character-pick        # ... and the row click picks Rayna - verdict is
                                                  # the server's, `characters.online`, not a highlight
./client.sh <name> run-test mail-send             # that, plus a mailbox open and a real CMSG_SEND_MAIL
                                                  # (asserted in the slice's DB, not on screen)
```

Which login flow a client shows is a property of its **prefix**, not of the harness, and the two are
separate actions/tests on purpose: `enters-world` is the template client's (character list only) and
`first-login` is a *fresh* prefix's (licence picker -> realm dialog -> character list).  The picker's
`key Down` on a client that never draws it lands on the character list and **changes the character** -
measured, 347-mail, where `character-select Amelia` logged in as Andra.  Check with a `shot` if a
login behaves oddly; the numbers are in `spots.txt`/`licence-rows.txt`, each with its provenance.

`launch` returns when the client holds its world socket, and **the login screens are drawn after
that**: a click issued then lands on a blank Warband list and is silently lost (347-verify, 2026-10-06:
`run-test enters-world` exited **0** as "in world: Chana is online" - the client's last-played default -
instead of the Rayna row it had clicked).  So a click on a login screen is followed by a *bound* wait
and repeated (`actions/character-pick-rayna.txt`), and its verdict is the **server's**
(`assert-db "SELECT name FROM characters WHERE guid=8 AND online=1" == Rayna`): the harness cannot see a
highlight.  `enters-world` therefore claims only "be in the world", whoever the client had selected.

**`login-glue` names those login screens, and the flow gates on it (item 348).**  The licence picker
is a *popup over the client's `AccountLogin` screen* - its own `General.log` says
`Switching to screen="AccountLogin"`, i.e. the picker is not a screen of its own - and the realm
dialog is `Switching to screen="RealmListUI"`.  `screen-state.py` names either `login-glue` (the
account-login painting lights the frame's left margin; the Warband list's gold tab bar excludes the
list).  Two measured facts change the driving: **the picker draws when the client's battlenet account has more than one
licence** - the template's `TEST@TEST` has one, so every slice cloned from it logs straight past, and
adding a second `auth.account` row (`1#2`) made it draw with no `Config.wtf` edit and no bnetserver
restart; and **the realm dialog draws only while the realm is OFFLINE** (`realmlist.flag = 2`) - with
the worldserver up the client goes `login` -> `charselect` and never shows it.  Because the picker has
not opened the world socket, `launch` **cannot** succeed on such a client (measured: `launch --wait 45`
-> NOT logged in, picker up), so `tests/first-login.test` launches with `--no-wait` and
`actions/first-login.txt`'s first line is its gate: `wait-screen login-glue 60` - a measurement of the
frame, where the flow used to ride `launch`'s bound.

Two things a *fresh* client does to a flow (347-reverify, 2026-10-06, measured): it draws its **"What's
New" panel the moment the character enters the world**, and that panel covers the mailbox pixel - three
`run-test mail-send` runs never reached a game object (`GAMEOBJ_USE`: 0) until `click @news-close` went
in before it (the panel's Close button off the run's own shot; the click is harmless with no panel up,
so it is unconditional); and **`client.sh down` is not the end of the session** - the worldserver holds
the character a few seconds and then writes its own logout save *over* any setup SQL (one run logged in
30 yards away with `money` back at 0), so a test gates its setup with `wait-db "SELECT online FROM
characters WHERE guid=8" == 0 60` rather than sleeping.  `news-close` is in `spots.txt` - the panel has
its own row there with the shot it was read from.

* One line = one verb.  The first word is a verb - `launch`, `enter-world`, `key`, `type`,
  `list-pick`, `move`/`click`/`button`, `read`/`wait-bar`/`wait-for`/`assert`,
  `screen`/`wait-screen`/`assert-screen` (name the client's screen state), `db`/`assert-db`,
  `wait-db`, `server-log`/`assert-log`, `shot`/`record`, `addon`, `exec`, `sleep`, `spot` - or the name of an
  action/test, which is expanded inline.  `client-actions --list` prints all of them with their
  arguments; `--dry-run` checks an edit with no client at all.
* **The verdict verbs are the point** - they turn "it looked right" into an exit code, and each one
  fails the test with the line's number: `wait-bar [timeout]` (the item-243 bar answers at all ⇒ the
  client is in world *and* the addon is loaded), `wait-for <field>=<value>` (poll one decoded field,
  e.g. a frame's `ui_sel_enabled`), `assert <field> <op> <value>` (compare a field now),
  `screen`/`wait-screen <state> [timeout]`/`assert-screen <state>` (name the *frame's* state -
  in-world, character-list, login-glue, loading, unknown - via `screen-state.py`; this is the gate for a login
  screen the bar cannot see, and it is what the character pick now waits on instead of a sleep), and the
  **addon-free** pair `assert-db <sql> <op> <value>` / `assert-log <regex> <op> <n>` - a test can pin
  the *server* side too (`db <sql>` runs SQL in the slice's `characters` DB - say `USE world; ...` for
  another schema; `assert-db` reads it in batch form, `stack.sh db --batch`, because mysql prints its
  column header first and that header *is* "the first cell").  Prefer them to `sleep`, which only ever
  makes a run slower and never fails a broken one - and for a screen the pixel bar cannot see (a login
  screen) the wait is `wait-screen <state>`, which *names* the frame instead of guessing at a delay.
* **A click's effect reaches the server a moment later, so the verdict WAITS.**  `assert-db` straight
  after a click can read the pre-click state and fail on a send that did happen: the `mail` row commits
  ~0.23 s after `click @mail-send` while the assert's query ran at ~0.1 s (347-mail2, 2026-10-06, two
  consecutive runs).  `wait-db <sql> <op> <value> [timeout]` is the gate for the first consequence;
  once it holds, the other fields are stable facts and `assert-db` can pin them.
* `spot <name> <x> <y> [button]` records a pixel for the rest of the run (`/wth ui info` or
  `/wth mail where` is how you find it); adding the line to `spots.txt` makes it permanent.
* Tables are data and they are checked in: `spots.txt` (a named pixel + which button),
  `licence-rows.txt` (the licence picker's row index -> account name), `actions/*.txt`,
  `tests/*.test`.
* **Every number in them is a measurement, never a guess.**  A coordinate is a fact about a screen
  somebody looked at; if one is wrong, the fix is a fresh measurement on a live client (and a
  `y=0`/`?` row raises instead of clicking the top edge).  Each file's `# reads:` header records where
  its numbers came from - keep it true, and report "recorded X, measured Y" rather than editing a
  table mid-slice (`tools/**` is not a slice's to write).
* `./client.sh --ops` is the one op list (the omp `wow_client` device and this DSL's vocabulary both read it), so
  a table edit is enough for the model to see it; `./check.sh` runs
  `tools/client-testing/tests/selftest.sh` (the toolbox's own selftests, the tables', and the
  op-table-vs-dispatch-arm contract).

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

## Where a slice's evidence goes (item 373)

Client work produces exactly the artefacts the tree's evidence rule is about - PNGs, `*.log`s, dumps. A
slice's worktree root **is** the release tree, so a set goes in `docs/evidence/<set>/` *inside the
worktree* - never `trinitycore/docs/evidence/<set>/`, which lands a second `trinitycore/` directory
inside the tree (2026-10-03: item 334's `BATCH5.md` plus three PNGs, 3.7 MB, and the guard written for
that class did not see them). Raw windows do not go in the tree at all: archive them under
`stacks/evidence-archive-<date>/docs/evidence/<set>/` and leave the set a `RAW-WINDOWS.md` citing path +
md5. `work.sh integrate` refuses a landing that adds a raw window at any `docs/evidence/` depth or a
top-level tree entry (traps `evidence-raw-window-R`, `evidence-tree-top-R`); read
`trinitycore/docs/evidence/README.md` before committing a set.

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
3. In-game: `key i` opens the Dungeon Finder (or let a bot queue you); wait for the popup.
4. `addon dump` -> `GetLFGProposal()`'s roles per member beside the **drawn** fontstring text; `shot` shows the popup.
5. Compare queued role <-> packet byte <-> drawn string.

Queueing is a plain click flow now that the pointer works: `key i` opens the Group Finder, then
`./client.sh <name> click <x> <y>` on a dungeon row and on the Find Group button (which emits
`CMSG_DF_JOIN` - measured on slice `mouse-verify`, 2026-10-04). Locate the controls first with the
harness's own `/wth queue` locator, which prints their names and screen-space rects/centres to click.

`/wth overlay` (`Modules/Overlay.lua`) shows the proposal tuple, every member's role string and the drawn
label in one screenshot - the drawn text alone cannot tell `NONE` from `DAMAGER`. A throwaway server-side
override of the per-member `Roles`/flag bytes (one byte per seat) pinned the byte -> string map.
`tools/client-testing/addons/WowTestHarness/README.md` documents the dump's JSON schema.

## Aiming at a protected frame (item 347): read it, then click it

The seat pointer works (item 328), so "click the control" is a real option - what was missing was
knowing *where* the control is and whether a click can do anything.  Both are now one read (measured
end to end on slice `347-mail`, 2026-10-06 - the rect table, the bar-vs-fact-line agreement and the
mail send):

```bash
./client.sh <name> type '/wth ui select <frame name>'   # pin it (or /wth ui mouse: follow the cursor)
./client.sh <name> read                                 # -> ui_sel_x, ui_sel_y, ui_sel_w, ui_sel_h, ui_sel_enabled, ui_sel_hover
./client.sh <name> move <cx> <cy>                       # cx = x + w/2, cy = y + h/2
./client.sh <name> read --wait-for ui_sel_hover=1 --timeout 20   # the pointer is over it, now
./client.sh <name> click <cx> <cy>
```

* The rect is already in the pixels `move`/`click` take, through the ONE UI->screen conversion
  (`WTH.ScreenRect`), and it falls back to `Region:GetBoundsRect()` when `GetLeft`/`GetTop` are nil -
  which is every mail frame (they are anchored point-to-point).  `factor=?` or absent cells mean the
  conversion could not be read: **do not click then** (a 6.7%-out click lands on the neighbouring
  row - the bug `lfg-rect-selftest.lua` pins).
* `ui_sel_enabled=0` explains a click that "did nothing" with no server-side mystery: item 346's Send
  button was disabled because the compose frame had no recipient, and on 347-mail the same cell went
  `0 -> 1 -> 0` and *steered* the whole compose flow.
* **`ui_sel_hover` needs a focus API that answers, and 12.1's `GetMouseFocus()` does not** (measured
  347-mail: `focus=nil` in every sample, and `/wth ui clear` + `read` emitted no `ui_sel_*` field at
  all).  The module now asks the plural `GetMouseFoci()` first and keeps the singular as a fallback,
  and an unknown answer is written as an **absent** field rather than a `0` ("the cursor is
  elsewhere").  So: read `ui_sel_hover`; if the field is absent your build has neither call - the
  pinned rect and `ui_sel_enabled` still work, and verify a click by its *consequence* instead (a
  server-side `assert-db`, a screenshot, the client's own refusal text).
* **A click is a request, not an action.**  One click in three-to-five was silently swallowed on
  347-mail (the compositor-side warp and the press race; nothing is logged, and the same command
  worked again later from the identical state).  Verify then retry - never assume the frame opened or
  the packet left.
* Find the frame first: `/wth ui find mail`, `/wth ui walk MailFrame 3`, `/wth ui info`.  A pin does
  not survive `/reload`; with no pin the group describes whatever is under the cursor.  `/wth ui
  select <name>` on a name that is not in `_G` **clears** the pin (it used to keep the previous one,
  so a mistyped name read the previous frame's rect - a plausible number for the wrong frame).
* A mailbox opens only by interacting with the gameobject: right-click the pixel `/wth mail scan on`
  + a pointer sweep + `/wth mail where` reports (`mailbox=yes`).  `ShowUIPanel(MailFrame)` leaves the
  packet with no mailbox guid, and `MailHandler.cpp:72`'s `CanOpenMailBox` drops it silently.  Both
  buttons open it, and the pixel the tooltip poller names is inside the click box (347-mail:
  `@mail-mailbox` = 772,372); what varies is whether the click lands, per the bullet above.  A send
  from there really reaches the server: `CMSG_SEND_MAIL` produced a `mail` row (`receiver` = the
  typed name, the sender's copper minus the 30 c postage), and the client itself refuses when the
  sender has no money (`You don't have enough money.`) - which is also how you prove a click reached
  the button.  `tests/mail-send.test` is the recorded version.
* An addon-created macro is **tainted** - its first restricted call is blocked and the popup names the
  addon - even though `MACRO <n>` *is* a valid binding action a hardware key press executes
  (`SetBinding("F9","MACRO 121")` + `key F9` runs the body, measured on slice346-warbound).  The
  untried route is the client's own file, written while the client is stopped:
  `WTF/Account/<ACCT>/<realm>/<char>/macros-cache.txt` (`VER 3 <id> "<name>" "<icon>"`, body lines,
  `END`) plus `bind <KEY> MACRO <n>` in `bindings-cache.wtf`.  **347-mail made the file route
  unnecessary for a mail send**: the pointer route above produced `CMSG_SEND_MAIL` with no macro at
  all, so nothing about taint was needed - the file route stays untried, and is only worth the trip if
  a *restricted action* (not a click) has to be driven.
