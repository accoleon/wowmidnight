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

#### An X-free client: a headless compositor *inside* the container (2026-09-28, roadmap item 192) - **verified**

`--client-display` has a fourth option on paper - `sway` - whose whole point is that the client
renders natively (wine's `winewayland.drv`) into a compositor *inside the container*, with no X server
anywhere: the agent captures with `grim` (wlr-screencopy), records with `wf-recorder`, injects input
over the compositor's virtual pointer/keyboard (`wlrctl`, `wtype`) or over `ydotool`, and a human
watches *and drives* the same screen with `wayvnc`. Measured on the char-select screen: `Wow.exe` at
**110 % of one core under Xvfb + X11 against 13 %** in this mode (550 jiffies/5 s vs 134 jiffies/10 s)
- the direction item 192 recorded on the host compositor.

It was probed end to end in slice `wlprobe` and it works, including input: an injected click on
"Enter World" put a character in world (`characters.online = 1`), `ydotool`'s arrow keys moved the
character selection, and `wlrctl`'s virtual pointer produced the game's own hover tooltip. Four
things have to be right, and each cost a round:

| # | requirement | the failure without it |
|---|---|---|
| 1 | **GPU-backed renderer**: bind the host's GBM backend over Mesa's search path, `GBM_BACKEND=nvidia-drm WLR_DRM_NO_MODIFIERS=1 WLR_RENDERER=vulkan WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128` | with pixman (the fallback) the client cannot present at all: `vkd3d-proton … Surface is not supported for presentation` **493x**, against **0** under Xvfb. The NVIDIA container runtime installs `/usr/lib/gbm/nvidia-drm_gbm.so` (the host's Arch path) while Mesa's `libgbm` searches `/usr/lib/x86_64-linux-gnu/gbm/`, and that directory is a CDI mount point (read-only), so only a mount works: `-v /usr/lib/gbm/nvidia-drm_gbm.so:/usr/lib/x86_64-linux-gnu/gbm/nvidia-drm_gbm.so:ro` |
| 2 | **libinput needs a libseat session**: run `seatd` with `SEATD_VTBOUND=0`, and point libseat at its socket (`SEATD_SOCK=/run/seatd.sock` - libseat looks in `$XDG_RUNTIME_DIR/seatd.sock` first, Debian's seatd serves `/run`) | `WLR_BACKENDS=headless` alone leaves the seat empty *by design* (wlroots builds only the listed backends); with `headless,libinput` libseat tries logind (**absent**, `Could not get primary session for user`), then seatd, which needs a **VT**: `Could not open tty0 to update VT: No such file or directory`, a container has no `/dev/tty*` - the session never activates (`Timeout waiting session to become active`), `failed to add backend 'libinput'` and sway dies. `SEATD_VTBOUND=0` is what makes a container work: seatd then reports `Added client 0 to seat0` / `Opened client 0 on seat0` |
| 3 | **device cgroup for the created nodes**: `--device /dev/uinput --device-cgroup-rule 'c 13:* rwm'` (+ `-v /dev/input:/dev/input`, `-v /run/udev:/run/udev:ro`, `--group-add <host's input gid, 994 here>`) | `/dev/uinput` alone lets `ydotoold` create the device, but reading the kernel's `/dev/input/eventN` is denied: `dd: Operation not permitted`, even as root, and the device stays invisible to the container |
| 4 | **a device on the seat before the client starts**: `ydotoold` (not packaged in trixie; built from source - `git cmake g++ pkg-config libevdev-dev scdoc`) creates a *persistent* uinput keyboard+pointer | a device-less seat is what made every earlier round look like "wine ignores input": `wtype`/`wlrctl` reach the compositor (a `bindsym F13 exec grim …` fires, `get_inputs`/`get_seats` are non-empty) but the wine client acts on nothing. With the device present at startup wine binds the seat's keyboard and pointer, and *then* the protocol paths work too |

Also: `mode 1280x720@60` is rejected by sway 1.10 ("Invalid mode refresh rate" - it needs `@60Hz`, or
`resolution 1280x720`); the config that was used is [`etc/sway/config.headless`](../etc/sway/config.headless)
(output mode, cursor theme, and `floating enable, border none` for the game window so the absolute
pointer coordinates stay stable).

**Input, measured** (all four paths, against the running client):

| path | scope | result |
|---|---|---|
| `ydotoold` + `ydotool key 103:1 103:0` | kernel-global (uinput) | works - the character selection moved two rows |
| `ydotoold` + `ydotool mousemove --absolute …` / `click` | kernel-global (uinput) | works (same event path); **the only leaky one** |
| `wtype -k …` | the container's compositor only | reaches the client (the game opened its menu on `wtype -k Up`) but the **keysyms arrive shifted** (Up was read as Escape) - a keymap nuance to fix before it replaces `ydotool`'s keycodes |
| `wlrctl pointer move/click` | the container's compositor only | works - hover tooltip on the character row, and a click on "Enter World" entered the world |

**The one caveat that is not a bug:** `ydotool` writes to a *kernel* input device, so its events are
global - the host's desktop (KWin) sees the same keys and clicks, unlike Xvfb's XTEST, which is scoped
to the virtual display. `wlrctl`/`wtype`/`wayvnc` are scoped to the slice's compositor (no leak), so
an adopted mode would drive input with `wlrctl` and use `ydotoold` only for the *existence* of a
device on the seat. Adopting the mode is plumbing, not research: `sway grim wtype wlrctl wayvnc
wf-recorder udev seatd` + a from-source `ydotool` in `docker/Dockerfile.wowclient`, a
`stacks/compose.client-sway.yml` with the devices/cgroup/mounts/env above, `ydotoold` → `seatd` →
`sway` in `docker/client-entry.sh`, and `grim`/`wf-recorder`/`wlrctl` behind the existing
`shot|record|key|type|click` ops.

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
