# Per-slice stacks (`stack.sh`) — parallel work without shared-resource queues

Roadmap item 58. Read this before running anything on a slice.

## Why this exists

On 2026-09-26 three **independent** slices (0075 LFG random pool, 0076 path-spline fix, 0077
item-sourced quests) had to be done **one at a time**, even though nothing depended on anything. The
serialization was never about the work: it was four shared resources — the single `trinitycore/`
working tree, the single dev-loop builder container, the single live `worldserver` (with its 20-bot
pool and its `characters` DB), and the single `work.sh publish`. A slice stack removes all four.

## Topology

| | **live stack** (`docker-compose.yml`, project `wowmidnight`) | **slice stack** (`stacks/<name>/`) |
|---|---|---|
| purpose | the only stack a **game client** connects to; the human plays/verifies here | one per slice/agent: build, run, verify, throw away |
| ports | **published** (1119, 8181, 8185, 8086, 3307) | **none** (`ports: !reset []`) — any number coexist |
| updated by | `./work.sh promote` — on a commit to the project mainline (outer repo `main`): rebuild the image from the series tip and re-stand it | `./dev-loop.sh --stack <name>` while the slice is in flight |
| code | `trinitycore/` on the `bots` branch | its own `git worktree` (`stacks/<name>/tree`) on branch `slice/<name>` |
| DB | `./mysql/` | `stacks/<name>/mysql/` — a **btrfs reflink clone** of `stacks/db-template/mysql` (instant, ~0 new bytes) |
| bots | the full pool (`Bot.AutoLogin.Min = 20`) | a few (`--bots 2`, default) |
| logs | `logs/worldserver/Server.log` | `stacks/<name>/logs/worldserver/Server.log` |
| shared read-only | — | `data/` (30 GB of mmaps/maps), `local_sql_fixes/`, `tdb/` |

Integration stays **serial** (the patch series is a linear sequence); only *implementation* is
parallel:

```
slice worktrees  ──./work.sh integrate──▶  bots  ──./work.sh publish──▶  patches/  ──▶ commit to main
                                                                                     │
                                                                    ./work.sh promote├─▶ rebuild image
                                                                                     └─▶ re-stand live stack
```

## Commands

```bash
# one-time / occasional: snapshot the live DB datadir (must be quiesced; ~20 s outage)
./stack.sh template                 # stops the live worldserver (and the db with --with-db-stop),
                                    # reflink-clones ./mysql to stacks/db-template/mysql, restarts
./stack.sh list                     # every slice stack, branch, container state, bots online
./stack.sh live                     # the live stack: ports, binary, drift vs the image

# per slice
./stack.sh new slice-foo --bots 2   # worktree + branch slice/slice-foo + reflinked DB + stack up
./dev-loop.sh --stack slice-foo     # build THAT tree, deploy into THAT container, restart it
./stack.sh status slice-foo         # worktree branch/rev, containers, binary, bots online
./stack.sh console slice-foo        # attach the pty console (see below for driving it)
./stack.sh logs slice-foo           # tail stacks/slice-foo/logs/worldserver/Server.log
./stack.sh db slice-foo "SELECT ..." # mysql inside the stack
./stack.sh bots slice-foo           # online bots + their route cursors
./stack.sh exec slice-foo bash      # a shell in the worldserver container
./stack.sh down slice-foo           # stop (keeps everything)
./stack.sh up slice-foo             # start again
./stack.sh rm slice-foo             # tear down: containers, datadir, worktree; branch kept
                                    # unless it is already an ancestor of bots
./stack.sh rm --all
```

Driving the pty console (the same idiom as the live stack, just a different container):

```bash
printf 'bots list\n' | timeout 20 script -qec "docker attach wow-slice-foo-worldserver" /dev/null
```

## Subagent workflow (stand up → verify → tear down)

1. **Stand up.** `./stack.sh new slice-<task> --bots 2`. You get a worktree on
   `slice/slice-<task>`, a reflinked DB cloned from the same template the live stack uses (same
   schemas, same applied updates, same roster/characters), and a portless stack already running.
   Seed the scenario you need — park/enable bots, write route cursors, insert quest rows — **freely**:
   nothing here is shared with the live stack or with any other slice.
2. **Change code, build, deploy.** Edit in `stacks/slice-<task>/tree`, then
   `./dev-loop.sh --stack slice-<task>` (~24 s: incremental build of the changed TU, artifact deploy,
   container restart). The worktree is a read-only mount for the builder, so the loop can never dirty
   your tree. `docker compose` is not involved and the image is never rebuilt.
3. **Monitor behaviour.** `./stack.sh logs slice-<task>` (or
   `grep -h '<pattern>' stacks/slice-<task>/logs/worldserver/Server.log`), `./stack.sh bots`, and
   `./stack.sh db` for `characters.*`. Each stack's `worldserver --version` banner identifies the
   binary it is running — check it when evidence must map to a commit.
4. **Verify, then record the evidence** in the roadmap item the way the live-stack work does
   (verbatim log lines + the exact command).
5. **Commit in the worktree** (`git -C stacks/slice-<task>/tree add -A && git -C ... commit`) so the
   slice exists as a branch, then **tear down**: `./stack.sh rm slice-<task>`. The branch survives
   (it is not yet an ancestor of `bots`) and the datadir/worktree/containers are gone.
6. **Integration is serial** and belongs to one owner: `./work.sh integrate` replays every
   **Re-integrating a slice whose commit was already replayed cannot succeed, and looped
   forever if you keep retrying.** `integrate` replays every commit of the branch that is not an
   *ancestor* of `bots`, and a replay produces a new sha - so the branch commit never becomes an
   ancestor of `bots`. A second `integrate slice/x` therefore starts by replaying the first
   commit again, which conflicts with its own already-integrated content (`AA` on the files the
   slice added: `all conflicts fixed: run git cherry-pick --continue`, and `--continue` answers
   *nothing to commit*). Skipping it (`git cherry-pick --skip`) lands on the next commit, which
   is already applied - so re-running `integrate` cannot terminate by itself. The signal that a
   second run is pointless is content equality: `git -C trinitycore diff --stat bots slice/x --
   <the files the slice touches>` shows only the *later* work the branch predates. Then just
   `./work.sh publish` (the commit is already on `bots`) and treat the slice as integrated.

   `slice/*` branch onto `bots` in commit order and publishes the series. Then
   `./work.sh promote` rebuilds the image and re-stands the **live** stack (the only port-publishing
   one) so the game client runs the committed series.

## Client slice: a headless game client inside the stack

`./stack.sh new <name> --with-client` adds a **real game client** to a slice: a container that
renders the 12.1.0 client into a virtual X display (Xvfb, `1280x720`) on the shared GPU and joins
the slice's own docker network, so an agent (or a human) can drive the *client* side of a bug that
until now could only be described, not observed — the LFG ready popup's role line (item 88) is the
motivating case: the server's byte is visible in `Server.log`, but what the client *draws* from it
needs a client.

Nothing about the live stack changes: the client is profile-gated (`client`), publishes no port, and
works on reflink copies of the game tree (126 GB, **0 new bytes**) and of the Wine prefix (390 MB,
0 new bytes), so several slices can each have one.

### Requirements

| thing | why | default |
|---|---|---|
| db template | the slice clones its databases from it as usual | `stacks/db-template` (`./stack.sh template`) |
| client tree | the game files; a reflink copy is taken per slice | `./client` (`CLIENT_SRC=`) |
| Wine prefix | the *stack's own* prefix — it carries the three Burralis consent keys and the working vkd3d-proton/DXVK DLLs | `~/.local/share/Steam/steamapps/compatdata/3631701727` (`CLIENT_PREFIX_SRC=`) |
| the Wine tool | the prefix's `system32` holds ~600 symlinks **into this directory**, so it must be mounted at the same path | `/usr/share/steam/compatibilitytools.d/proton-cachyos-slr` (`PROTON_TOOL=`) |
| GPU | D3D12 through vkd3d-proton on the real device | `devices: ["nvidia.com/gpu=all"]` (CDI; needs the nvidia container runtime) |
| image | `trinitycore/wowclient:local`, built on demand by `stack.sh` | `docker build -f docker/Dockerfile.wowclient docker/` |

The first `--with-client` slice snapshots the client + prefix once into `stacks/client-template`
(≈3 s, 0 new bytes) and every later slice reflinks from that; refresh it deliberately with
`./stack.sh template --with-client` after `./update-client.sh` changes the tree.

### Addressing: how the client finds *its* stack

The client, the bnetserver and the worldserver share **one network namespace**, owned by **`db`**
(`network_mode: service:db` in `stacks/compose.slice.yml`). The owner is the db on purpose: the dev
loop rebuilds and restarts the *worldserver* all day, and a container restart recreates its
namespace - with the worldserver as owner, every joiner was stranded in the old one after each
`./dev-loop.sh --stack` run (measured: the bnetserver alive and listening, yet the client saw
`1119 CLOSED` and sat at its login form, which is CEF-rendered and so not clickable by xdotool).
Everything therefore reads like the live stack: `127.0.0.1` is the whole slice from inside any of
them.

| knob | value | who reads it |
|---|---|---|
| client `SET portal` in `_retail_/WTF/Config.wtf` | `127.0.0.1` (bnet port is always 1119) | the battle.net client |
| `LoginREST.ExternalAddress` / `LocalAddress` in the slice's `bnetserver.conf` | `127.0.0.1` | the URL the bnetserver hands the client (`http://127.0.0.1:8181/bnetserver/login/`) |
| `auth.realmlist.address` / `port` in the slice's own auth DB | `127.0.0.1` / `8185` | the world session (`SMSG_CONNECT_TO`) |

**Why the *literal* 127.0.0.1 and not a container name:** the battle.net port is TLS with the
dev-wildcard certificate, and a hostname portal makes the client send SNI and drop the handshake -
measured: `Fatal error while logging in result="1016"` in `Logs/Aurora.log`, and
`SSL Handshake failed stream truncated` in the bnetserver's log, while both servers present the
*identical* certificate (same sha256, TLS 1.3 completes for a stock client). The live stack's own
`Config.wtf` says `SET portal "127.0.0.1"` for the same reason.

A `--with-client` slice therefore also runs its **bnetserver** (`COMPOSE_PROFILES=bnetserver,client`),
and `stack.sh` writes all three values at creation (and after `--with-bnetserver` it re-reads the
realm row into a restarted bnetserver).

To drive a slice's client against the **live** stack instead (20 bots, real players):
`./client.sh <slice> launch --portal 192.168.1.120` — the client container reaches the live stack's
published ports over the docker bridge.

### Display modes: headless, visible (VNC), host, wayland

`--client-display` (or `./client.sh <slice> display <mode>`, which recreates the stack's game
containers) chooses how the client is shown. **The human's mode is `wayland`** - native surface, no
VNC, no XWayland hop. The other three are the agent's.

| mode | what it is | who it is for |
|---|---|---|
| `headless` (default) | Xvfb only | the agent: screenshots, input, recordings |
| `visible` | Xvfb **plus x11vnc** on `127.0.0.1:<CLIENT_VNC_PORT>` (5901+) | the agent drives, and a human *watches* (`vncviewer 127.0.0.1:5901`) - fine for watching, **not for playing** |
| `host` | a real window on the host's X display (`:0`, X socket + cookie mounted) | a human plays through **XWayland**; the agent can still capture that window and inject input |
| `wayland` | a **native surface on the host compositor**: no X server in the container at all, wine's `winewayland.drv` presents straight to KWin | the human plays at full quality with no encode/decode anywhere: `./client.sh <slice> display wayland` |

#### `sway`: an X-free client (a headless compositor *inside* the container)

`--client-display sway` gives the slice a way to run the client with **no X server anywhere**: wine
renders through `winewayland.drv` into a headless sway compositor *in the container*, the agent
captures with `grim` (wlr-screencopy) and records with `wf-recorder`, input goes in through the
compositor's own virtual pointer (`wlrctl`) and through `dotool` (uinput) for keys, and the human's
mode stays `wayland` (host compositor).  Measured on the character-select screen: `Wow.exe` at **13 %
of one core against Xvfb + X11's 110 %** (134 jiffies/10 s vs 550 jiffies/5 s).

```bash
./stack.sh new slice-x --bots 2 --with-client --client-display sway
./client.sh slice-x launch && ./client.sh slice-x enter-world
./client.sh slice-x shot --name look     # grim, the whole output
./client.sh slice-x key Down             # evdev keycode through dotool
./client.sh slice-x type '/run print("hi")'
./client.sh slice-x click 640 650        # wlrctl: homes to 0,0 then moves absolutely
./client.sh slice-x record --seconds 10  # wf-recorder -> mp4
```

The container runs as **root** in this mode (`dotoold`/`seatd`/`sway` all need things only root has
here) and the game is dropped back to `CLIENT_UID` by `client.sh launch` via `setpriv`, because the
Wine prefix belongs to that uid.

##### The four things that have to be right (each cost a round)

| # | requirement | the failure without it |
|---|---|---|
| 1 | **GPU-backed renderer.** wlroots must render on the GPU.  Mesa's `libgbm` consults **only** `GBM_BACKENDS_PATH` (it *replaces* the compiled-in `$libdir/gbm`), and the NVIDIA container runtime creates `gbm/nvidia-drm_gbm.so` **next to the directory it mounted `libnvidia-allocator.so.<ver>` from** - on an Arch host that is `/usr/lib/gbm`, while Debian's `libgbm` looks in `/usr/lib/x86_64-linux-gnu/gbm`.  The entrypoint therefore sets `GBM_BACKENDS_PATH=/usr/lib/x86_64-linux-gnu/gbm:/usr/lib/gbm:/usr/lib64/gbm`; **no mount is needed** (the earlier bind-mount workaround is gone, and it could not have been a symlink: that directory is a CDI mount point).  `nvidia-ctk cdi generate` has no option for the GBM directory, and `MESA_LOADER_DRIVER_OVERRIDE`/`LIBGL_DRIVERS_PATH`/`__EGL_VENDOR_LIBRARY_FILENAMES` cannot redirect it | with the pixman fallback the client cannot present at all: `vkd3d-proton … Surface is not supported for presentation` **493x**, against **0** under Xvfb |
| 2 | **A libseat session for libinput.** `seatd` is started with `SEATD_VTBOUND=0` and `SEATD_SOCK=/run/seatd.sock` (libseat looks in `$XDG_RUNTIME_DIR/seatd.sock` first; Debian's seatd serves `/run`), and sway runs with `WLR_BACKENDS=headless,libinput` | `WLR_BACKENDS=headless` excludes libinput *by design* (wlroots builds exactly the listed backends).  With it added, libseat tries logind (**absent**: `Could not get primary session for user`) and then seatd, which needs a **VT** the container has not got (`Could not open tty0 to update VT`) - the session never activates, wlroots logs `failed to add backend 'libinput'` and sway exits |
| 3 | **Device cgroup for the created nodes.** `--device /dev/uinput --device-cgroup-rule 'c 13:* rwm'`, plus `-v /dev/input:/dev/input`, `-v /run/udev:/run/udev:ro` and `--group-add $(getent group input \| cut -d: -f3)` | `/dev/uinput` alone lets `dotoold` create its device, but the kernel's `/dev/input/eventN` is denied (`dd: Operation not permitted`, even as root) and the device stays invisible to the container's libinput |
| 4 | **A device on the seat *before* the client starts.** `dotoold` puts a persistent uinput keyboard+pointer on it | with a device-less seat, winewayland never binds the seat's input, so *every* injection path looks broken (the compositor receives the events - `swaymsg -t get_inputs` is non-empty, a `bindsym` fires - and the client acts on nothing) |

sway's own config is [`etc/sway/config.headless`](../etc/sway/config.headless) (mounted read-only):
the headless output's mode (**sway 1.10 rejects `mode 1280x720@60`, it needs `@60Hz`** - or
`resolution 1280x720`), a cursor theme (without one the virtual pointer is invisible), and
`floating enable, border none` for the game window so absolute pointer coordinates stay stable.

##### Why the compositor's "virtual keyboard" cannot be used, and uinput can

`wtype` (and `wlrctl keyboard type`) write to `zwp_virtual_keyboard_v1`, which is *wrong for wine* by
construction, and this is the one finding of the mode's investigation that is a dead end rather than a
missing knob: `winewayland.drv` **ignores keysyms for key events** - it derives the Windows scancode
from the raw keycode number (`key2scan()` in
[`dlls/winewayland.drv/wayland_keyboard.c`](https://gitlab.winehq.org/wine/wine/-/raw/master/dlls/winewayland.drv/wayland_keyboard.c):
`UINT scan = key2scan(key)`, with a `key2scan(keyc - 8)` path that proves wl_keyboard key values are
evdev codes, which wlroots' `wlr_keyboard_notify_key` (`keycode = event->keycode + 8`) confirms) -
while **wtype uploads a synthetic keymap that renumbers keys positionally** (`<K1> = 9, <K2> = 10, …`)
and then sends those small numbers: `wtype -k Up` sends key **1**, which `key2scan()` maps to scancode
0x01 = **Escape**.  That is exactly the "shifted keysyms" this mode first showed, it is why no
`xkb`/layout setting helped, and it also affects any keycode-based client (the same symptom is
reported for `xfreerdp`).  Wine parses the keymap only for its `KBDTABLES` (VK→char), never for the
keycode→scancode mapping.

So keys go in through **uinput**: `dotool` (`dotoold` runs `dotool` reading a FIFO, `dotoolc` writes
actions into it - one device alive for the whole session, no daemon socket), whose actions name real
Linux keycodes (`key k:103`) and whose `type` types text.  `client.sh` keeps an
xdotool-name → evdev-keycode table so `key Return`/`key alt+F4` still read the same as in the X11
modes.  (The mode was first built with `ydotool`, which is the same uinput mechanism; dotool's raw
keycode syntax and FIFO model replaced it.)

##### Input, and the one caveat that is not a bug

| path | scope | verdict |
|---|---|---|
| `dotool` (uinput, `key k:<evdev code>`) | **kernel-global** | correct keys - the only path wine accepts; its events also reach the **host's** desktop |
| `wlrctl` (virtual pointer) | the slice's compositor | correct pointer (hover tooltip verified; a click entered the world) and **no leak** |
| `wtype` / `wlrctl keyboard type` | the slice's compositor | reaches the compositor, wrong keys for wine (above) |
| `wayvnc` (a human, same protocols) | the slice's compositor | the documented viewer for this compositor; not wired into the mode yet |

**The leak is inherent, not a bug in this setup**: Linux has no input namespace (see
`namespaces(7)` and the OCI runtime spec - devices are nodes plus a cgroup allowlist), so a
uinput device is global and every reader gets its events.  Compositors do **not** `EVIOCGRAB` their
devices (libinput's maintainer removed grab-by-default; libinput's own `--grab` is an opt-in debug
tool), so the host's KWin reads `dotoold`'s device too, and an external grab would starve the
container's own compositor as well.  What does work, if the leak ever matters, is
*hiding the device from the host's consumers* - a host udev rule
setting libinput's `LIBINPUT_IGNORE_DEVICE=1` (documented for libinput; matches our device by name,
`DOTOOL_KEYBOARD_NAME`), or `ID_SEAT` set to a dead seat plus stripping the `uaccess` ACL (the pattern
Steam Input/wolf use) - but note a shared `/run/udev` means the slice's own libinput sees those
properties too, so *hiding* it breaks the mode's own input; disabling just KWin's view of the device
over D-Bus (`org.kde.KWin.InputDevice.enabled=false`) is host-only and per-device-instance.  The only
mechanisms that *scope* injection instead of hiding it are the compositor's virtual-input protocols
(which is why the pointer uses `wlrctl`) and `libei`/`xdg-desktop-portal` RemoteDesktop (KWin
implements it; wine would have to consume it - it does not).  A VM is the isolation of last resort.

##### Traps this mode added

* **`ss -tnp` attributes sockets to processes only for the caller's own processes.**  The X11 modes
  exec as `CLIENT_UID`, which is the game's uid, so `… | grep Wow.exe` worked; in this mode the execs
  are root and `-p` prints no users at all (measured), so the readiness predicates read *connection
  state* (`ss -tn state established`) instead - uid-independent.
* the container is root here (`user: "0:0"` in `stacks/compose.client-sway.yml`), so files the agent
  creates in the container (addon installs, logs) are root-owned in the slice's own tree.
* `sway`'s IPC socket is per-process (`sway-ipc.<uid>.<pid>`): `client.sh` discovers it inside the
  container rather than passing a path.

What `wayland` needs, and what it costs:

* the host must be on a Wayland session, and its socket is bound *inside the slice's own*
  `XDG_RUNTIME_DIR` (`${XDG_RUNTIME_DIR}/${WAYLAND_DISPLAY}` → `/state/xdg/wayland-0`) so nothing of
  wine's runtime state lands in the host's `/run/user/<uid>`;
* wine's driver is pinned (`WINEDLLOVERRIDES=winex11.drv=d`, `DISPLAY=` empty) - with no X server and
  no override, wine would look for one and the client would die without a window;
* the image must carry **`libxkbregistry0`**: `winewayland.so` links it, and without it the Wayland
  driver cannot load (measured: the launcher ran, spawned the client, and the process vanished);
* the game's D3D12 swapchain goes to the compositor over **dma-buf** - KWin offers
  `zwp_linux_dmabuf_v1 v5` with NVIDIA block-linear modifiers, plus `zwp_pointer_constraints_v1` /
  `zwp_relative_pointer_manager_v1` (mouse-look) and `wp_tearing_control_manager_v1`;
* **the agent loses pixels and input**: Wayland gives a client no way to read another surface or to
  inject synthetic events, so `shot`, `record`, `key`, `type`, `click` and `enter-world` refuse with
  an explanation in this mode. The agent still reads *state*: `status` (the sockets it holds),
  `logs`, `addon dump`, and the server's DB/logs. Use `headless`/`visible` when pixels are needed.

Verified 2026-09-28: in `visible` mode x11vnc runs inside the container on the same `:99` the agent
captures, the port is published on `127.0.0.1` only, and a VNC handshake completes (`RFB 003.008`,
security type None). In `host` mode the container sees the host's `:0` and enumerates its windows. In
`wayland` mode the client holds established sockets to `/run/user/1000/wayland-0`, `vkcube --wsi
wayland` renders on the 3090 inside the container, and the game logs in and creates a vkd3d-proton
swapchain (2560x1440, 3 buffers) with no X server present at all. The VNC port is published by the
**worldserver** because a container that joins another's namespace cannot publish ports of its own.

What the modes cost (same slice, same scene - the character list - 30 fps cap, settled; `docker
stats` CPU, `%` is one core):

| mode | container CPU | wire | notes |
|---|---|---|---|
| `wayland` | 35 / 55 / 50 % | none | dma-buf handoff to KWin; settled RSS 5.6 GiB |
| `headless` (Xvfb, no viewer) | 114 / 117 / 114 % | none | Xvfb itself is ~0 (38 ms over a whole session) - the cost is wine's X11 presentation path, not the X blit |
| `visible` + 1 ZRLE viewer | ~109 % (container) **plus x11vnc at 42 % of a core** | **15.6 MiB/s (131 Mbit/s), 21.6 updates/s** | every changed frame is re-encoded and sent, and the viewer decodes it a frame late |

The `visible` row is the measurement behind "VNC is for watching, not playing": on a *smooth 3D
scene* the diff-based encoders have little to work with (15.6 MiB/s is only ~5x better than raw), and
the human pays a decode plus a frame of latency on top of the server's 42 % of a core.  `wayland`
sends nothing and costs roughly half the CPU of the X11 path - that is what the mode is for.

### Driving it: `./client.sh`

```
./client.sh <slice> status                          # container, portal, display mode, sockets, who is in world
./client.sh <slice> display [headless|visible|host] # show or switch the display mode
./client.sh <slice> vnc                             # the viewer command for "visible"
./client.sh <slice> launch [--portal H] [--wait S]  # writes portal + login.txt, starts the launcher,
                                                    # waits until the client holds the world socket
./client.sh <slice> shot [--name L]                 # -> stacks/<slice>/client-evidence/<stamp>-L.png
./client.sh <slice> record [--seconds N]            # ffmpeg x11grab -> .mp4 (animation)
./client.sh <slice> enter-world                     # Return, then waits for characters.online (the DB)
./client.sh <slice> key|type|click ...              # xdotool input (type opens/ closes the chat box itself)
./client.sh <slice> logs --which general --grep RE  # counts + last matching lines, never a raw firehose
./client.sh <slice> addon install | dump            # the test addons; dump = /wth dump + /reload + JSON
./client.sh <slice> type '/wth overlay'             # the addon's on-screen readout (see below)
./client.sh <slice> evidence <label>                # screenshot + client-log digest + where the server side is
./client.sh <slice> exec '<cmd>'                    # escape hatch
```

Screenshots and clips land in `client-evidence/` and are **kept** by `stack.sh rm` (with the logs);
the 126 GB reflinked tree and the prefix are deleted.

**Read the screen the client's own text cannot express.** The test addon (`WowTestHarness`, installed
by `addon install`) can draw a large-font readout of its live state - `/wth overlay` toggles it, and
it refreshes on every LFG event: `GetLFGProposal()`'s whole tuple, `GetLFGProposalMember(i)` for
every member, the ready popup's drawn role label, `GetLFGRoles()`, `GetLFGInfoServer` and
`GetLFGMode`. That is how item 88 was settled (`Modules/Overlay.lua`): the popup's role line can only
ever read Tank/Healer/Damage, and the client rewrites a missing proposal role (`NONE`) into
"DAMAGER", so a screenshot of the popup alone cannot tell "the server sent nothing" from "the server
sent dps" - the overlay's raw tuple can.

### Traps (each cost a cycle to find)

* **The client's `Logs/*.log` are not usable as readiness evidence**: while the client runs, most of
  them are still 0 bytes (only `gx.log`/`Hotfix.log`/`cpu.log` are written as it goes; the rest are
  flushed at exit). Measured: a client sitting at the slice's character list, holding live sockets to
  1119/8181/8185, had empty `Aurora.log`/`General.log`/`Client.log`. Read readiness from the sockets
  it holds (`ss -tnp | grep Wow.exe`) and from the servers/DB (`characters.online` is set when the
  player *enters the world*) - that is what `client.sh launch`/`enter-world` do.
* **`docker exec` needs `-i`.** Without it stdin is `/dev/null` and wine's spawned helpers segfault
  in libc (`exit 139`); `client.sh` always passes it.
* **The i386 loader is required** (`libc6:i386`) even for a 64-bit game: wine starts 32-bit helpers
  (the Steam stub in the prefix) and otherwise dies with `/lib/ld-linux.so.2: could not open`.
* **The prefix is not relocatable**: its `system32` symlinks point into the Wine tool directory, and
  `winevulkan.dll`/`kernel32.dll` are among them - mount the tool at its original path.
* **The tool needs glibc ≥ 2.38** (Arch build) - hence the trixie base image; bookworm fails on
  `ntdll.so`.
* **A stale `/tmp/.X99-lock` kills the container on restart** ("Server is already active for display
  99"), so the entrypoint clears it.
* **Never pipe into `head`/`grep -q` under `pipefail`** in this container's own scripts: SIGPIPE
  turns the pipeline into 141 and that killed the entrypoint once.
* **The launcher's consent prompt** (`HKCU\Software\Burralis\Launcher`, three values) is only absent
  in a *fresh* prefix; the reflinked one has it, and a prompt on a closed stdin exits the launcher.
* **Character select → world needs one input** (`enter-world`); nothing auto-enters.
* **`d3d12,d3d12core,dxgi,d3d11,d3d9=n,b` + `DXVK_ENABLE_NVAPI=1`** are what make the prefix's native
  vkd3d-proton/DXVK DLLs win over wine's builtins (the Proton setup script that normally installs
  them is not in this path).
* **Rebuilding the client image is not automatic**: `stack.sh` builds it only when it is *missing*,
  so after editing `docker/Dockerfile.wowclient`/`client-entry.sh` run
  `docker build -f docker/Dockerfile.wowclient -t trinitycore/wowclient:local docker/` yourself
  (found when a slice ran an image without the x11vnc support).

### Resource notes

| | cost |
|---|---|
| image | 1.07 GB |
| per slice | 0 new bytes for the tree + prefix (reflinked), ~2 MB of new state |
| running client | ≈0.7 CPU (one core is 100%… see below), 5.3 GB RAM, D3D12 swapchain on the 3090 |
| measured | `docker stats`: cpu 73%, mem 5.3 GiB; frame rate pinned to the config's `maxFPS 30` |

## Resource notes

| | cost |
|---|---|
| DB per stack | **1.5 GB of reflinked extents** (0 new bytes until a page is written) — `btrfs filesystem du stacks/<name>/mysql` shows it |
| `data/` | shared read-only (30 GB; nothing writes it at runtime) — `--clone-data` reflinks a private copy if a test needs one |
| memory | DB pool is `512M` per stack (the live one uses 4G) and the pool is 2–4 bots; four stacks ≈ one live stack's worth |
| ccache | shared across slices on purpose (ccache 4.x tolerates concurrent writers), so a new slice's first build starts warm |
| ports | none published — a slice stack is unreachable from outside the host; use `docker exec`/the console |

## Caveats

* **`stack.sh template` quiesces the live stack** (~20 s): it stops the live worldserver (and, with
  `--with-db-stop`, the live db) while reflink-cloning `./mysql`. Refresh the template whenever the
  slice needs a *newer* starting state (new roster, new applied updates); old templates still work,
  they are just older snapshots.
* **A slice stack does not need `bnetserver`**: bots log in server-side through `BotMgr` (no network
  handshake), and nothing else is reachable. `--with-bnetserver` exists for a test that needs the auth
  endpoint; its `realmlist` row still points at the live stack's address, which is fine because the
  ports are unpublished.
* **The reflinked DB starts as a copy of the live state, then diverges** — that is the point. If a
  slice's conclusion depends on the live DB, re-clone the template and re-run.
* **Each slice gets its own builder container** (`wow-<name>-builder`) with the worktree's git dir
  mounted read-only, so the binary it deploys is stamped with the slice's branch and dirty state; the
  ccache volume is shared on purpose, so a new slice's first build starts warm. `./stack.sh rm` removes
  the container and its build volume (the shared ccache survives).
* **Chaining costs wall-clock and budget.** A slice chained behind another agent's build waited ~40 min
  for its predecessor's patch to publish before it could edit (2026-09-26: slices 2 and 3 behind slice
  1). It is safe but slow, and an agent's budget is finite; use a slice stack whenever two or more
  slices can genuinely run in parallel, and keep the chain only for *integration*, which is serial by
  construction anyway.
* **`integrate` requires the main worktree to be clean** and to be on `bots`; it cherry-picks slice
  commits in order, so a conflict stops it with instructions rather than half-integrating.
* **The live stack's binary can drift from the image** if someone ran `./dev-loop.sh` (no `--stack`)
  against it. `./stack.sh live` and `./work.sh promote --check` print that drift explicitly; `promote`
  fixes it.
