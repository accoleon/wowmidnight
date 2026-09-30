# Per-slice stacks (`stack.sh`) — parallel work without shared-resource queues

Roadmap item 58. Read this before running anything on a slice.

## Why this exists

On 2026-09-26 three **independent** slices (0075 LFG random pool, 0076 path-spline fix, 0077
item-sourced quests) had to be serialized by four shared resources: the single `trinitycore/`
working tree, the single dev-loop builder container, the single live `worldserver` (with its 20-bot
pool and its `characters` DB), and the single `work.sh publish`. A slice stack removes all four.

## Topology

| | **live stack** (`docker-compose.yml`, project `wowmidnight`) | **slice stack** (`stacks/<name>/`) |
|---|---|---|
| purpose | the only stack a **game client** connects to; the human plays/verifies here | one per slice/agent: build, run, verify, throw away |
| ports | **published** (1119, 8181, 8185, 8086, 3307) | **none** (`ports: !reset []`) — any number coexist |
| updated by | `./work.sh promote` — on a commit to the project mainline (outer repo `main`): rebuild the image from the branch tip and re-stand it | `./dev-loop.sh --stack <name>` while the slice is in flight |
| code | `trinitycore/` on the `bots` branch | its own `git worktree` (`stacks/<name>/tree`) on branch `slice/<name>` |
| DB | `./mysql/` | `stacks/<name>/mysql/` — a **btrfs reflink clone** of `stacks/db-template/mysql` (instant, ~0 new bytes) |
| bots | the full pool (`Bot.AutoLogin.Min = 20`) | a few (`--bots 2`, default) |
| logs | `logs/worldserver/Server.log` | `stacks/<name>/logs/worldserver/Server.log` |
| shared read-only | — | `data/` (30 GB of mmaps/maps), `local_sql_fixes/`, `tdb/` |

Integration stays **serial** (the framework is a linear sequence of commits); only *implementation* is
parallel:

```
slice worktrees  ──./work.sh integrate──▶  bots  ──./work.sh publish──▶  bots.bundle  ──▶ commit to main
                                                                                       │
                                                                      ./work.sh promote├─▶ rebuild image
                                                                                       └─▶ re-stand live stack
```

## Commands

`./stack.sh --help` is the enumeration (`template`, `new`, `list`, `live`, `status`, `client`,
`logs`, `console`, `exec`, `db`, `bots`, `up`/`down`, `rm`); the common loop:

```bash
./stack.sh new slice-foo --bots 2   # worktree + branch slice/slice-foo + reflinked DB + stack up
./dev-loop.sh --stack slice-foo     # build THAT tree, deploy into THAT container, restart it
./stack.sh status slice-foo         # worktree branch/rev, containers, binary, bots online
./stack.sh logs slice-foo           # tail stacks/slice-foo/logs/worldserver/Server.log
./stack.sh db slice-foo "SELECT ..." # mysql inside the stack
./stack.sh bots slice-foo           # online bots + their route cursors
./stack.sh rm slice-foo             # tear down: containers, datadir, worktree; branch kept
                                    # unless it is already an ancestor of bots
```

Driving the pty console (the same idiom as the live stack, a different container):
`printf 'bots list\n' | timeout 20 script -qec "docker attach wow-slice-foo-worldserver" /dev/null`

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

   `slice/*` branch onto `bots` in commit order and publishes the bundle. Then
   `./work.sh promote` rebuilds the image and re-stands the **live** stack (the only port-publishing
   one) so the game client runs the committed branch.

### Handing a slice to the `wow-slice` agent (one slice per agent)

The workflow above is what the project **`wow-slice` agent** (`.omp/agents/wow-slice.md`) encodes, so a
slice is a *handoff* instead of a checklist. Its tools (`wow_stack`, `wow_client`, `wow_db2`), the
`modelRoles.wow-slice` role and its prompt are in that agent definition and in `AGENTS.md` *Slice work*.

Three things the tool exists to prevent, all measured: `stack.sh logs`/`console` never return
(`tail -f` / `docker attach`), `stack.sh exec` is `-it` and dies on any non-tty caller, and
`./dev-loop.sh` **without** `--stack` deploys into the live stack. The agent therefore never runs
`./work.sh`, never `docker compose` against `docker-compose.yml`, and uses `template` only when the
task asks (it stops the live worldserver for ~20 s).

## Client slice: a headless game client inside the stack

`./stack.sh new <name> --with-client` adds a **real game client** to a slice: a container that
renders the 12.1.0 client into a virtual X display (Xvfb, `1280x720`) on the shared GPU and joins
the slice's own docker network, so an agent (or a human) can drive the *client* side of a bug that
could only be described before (the LFG ready popup's role line, item 88).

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
realm row into a restarted bnetserver). To point the client at the **live** stack instead,
`./client.sh <slice> launch --portal 192.168.1.120` (the container reaches the host's published
ports over the docker bridge; detail in `skill://wow-client-slice`).

### Display modes

`--client-display` (or `./client.sh <slice> display <mode>`, which recreates the stack's game
containers) chooses how the client is shown: **`wayland`** is the human's mode (native surface, no
VNC, no XWayland hop), **`headless`** the agent's (`visible` publishes x11vnc on `127.0.0.1:<CLIENT_VNC_PORT>`, 5901+); the mode table is in `skill://wow-client-slice`.

#### `sway`: an X-free client (a headless compositor *inside* the container)

`--client-display sway` runs the client with **no X server anywhere**: wine renders through
`winewayland.drv` into a headless sway compositor *in the container*, `grim`/`wf-recorder` capture it,
`wlrctl` injects the pointer and the image's `keyinject` injects keys, and the human's mode stays
`wayland`.  Measured on the character-select screen: `Wow.exe` at **13 % of one core against Xvfb +
X11's 110 %** (134 jiffies/10 s vs 550 jiffies/5 s). Commands and the op→tool mapping are in
`skill://wow-client-slice`; what the mode *had* to get right is below.

The container runs as **root** in this mode (`seatd`/`sway` need the seat and the input nodes here) and
the game is dropped back to `CLIENT_UID` by `client.sh launch` via `setpriv`, because the Wine prefix
belongs to that uid.

##### The three requirements (each cost a round)

| # | requirement | the failure without it |
|---|---|---|
| 1 | **GPU-backed renderer.** Mesa's `libgbm` consults **only** `GBM_BACKENDS_PATH` (it *replaces* the compiled-in `$libdir/gbm`), and the NVIDIA runtime writes `gbm/nvidia-drm_gbm.so` next to the `libnvidia-allocator.so.<ver>` it mounted - `/usr/lib/gbm` on an Arch host, while Debian's `libgbm` looks in `/usr/lib/x86_64-linux-gnu/gbm`.  The entrypoint therefore sets `GBM_BACKENDS_PATH=/usr/lib/x86_64-linux-gnu/gbm:/usr/lib/gbm:/usr/lib64/gbm`; **no mount is needed** (`nvidia-ctk cdi generate` has no GBM directory option, and `MESA_LOADER_DRIVER_OVERRIDE`/`LIBGL_DRIVERS_PATH`/`__EGL_VENDOR_LIBRARY_FILENAMES` cannot redirect it) | with the pixman fallback the client cannot present at all: `vkd3d-proton … Surface is not supported for presentation` **493x**, a…
| 2 | **A libseat session for libinput.** `seatd` is started with `SEATD_VTBOUND=0` and `SEATD_SOCK=/run/seatd.sock` (libseat looks in `$XDG_RUNTIME_DIR/seatd.sock` first; Debian's seatd serves `/run`), and sway runs with `WLR_BACKENDS=headless,libinput` | `WLR_BACKENDS=headless` excludes libinput *by design* (wlroots builds exactly the listed backends).  With it added, libseat tries logind (**absent**: `Could not get primary session for user`) and then seatd, which needs a **VT** the container has not got (`Could not open tty0 to update VT`) - the session never activates, wlroots logs `failed to add backend 'libinput'` and sway exits |
| 3 | **Devices on the seat.** The seat's keyboards/pointers are the **host's**, seen through `-v /dev/input:/dev/input`, `-v /run/udev:/run/udev:ro`, `--device-cgroup-rule 'c 13:* rwm'` and `--group-add $(getent group input \| cut -d: -f3)`.  Keys and clicks then arrive over the compositor's own virtual-device protocols (`keyinject`, `wlrctl`) | with a **device-less** seat, winewayland never binds the seat's input, so *every* injection path looks broken (the compositor receives the events - `swaymsg -t get_inputs` is non-empty, a `bindsym` fires - and the client acts on nothing).  Because the devices are the host's, `/dev/input` must stay mounted: the image's former uinput device was the alternative and is gone (below) |

##### Why the compositor's virtual keyboard *is* the key path now (and what was wrong before)

`winewayland.drv` **ignores keysyms for key events** - it derives the Windows scancode from the raw
keycode number (`UINT scan = key2scan(key)` in
[`dlls/winewayland.drv/wayland_keyboard.c`](https://gitlab.winehq.org/wine/wine/-/raw/master/dlls/winewayland.drv/wayland_keyboard.c)) -
so what matters is the *number*, not the keymap's symbols.  That is what made `wtype` look like a dead
end: it uploads a **synthetic keymap that renumbers keys positionally** (`<K1> = 9, <K2> = 10, …`) and
then sends those small numbers, so `wtype -k Up` sends key **1**, which `key2scan()` maps to scancode
0x01 = **Escape** (the "shifted keysyms" this mode first showed; no layout setting changes it, and the
same symptom is reported for `xfreerdp`).

The dead end was **wtype, not the protocol**.  The number on the wire is the **evdev keycode**: wlroots
passes the virtual keyboard's `key` through unchanged into the seat's event
(`types/wlr_virtual_keyboard_v1.c`), and its libinput backend likewise passes
`libinput_event_keyboard_get_key()` through (`backend/libinput/keyboard.c`) - the `+ 8` in
`wlr_keyboard_notify_key` is applied **only** to the compositor's internal xkb state
(`types/wlr_keyboard.c`), never to the event clients receive.  `key2scan`'s own fallback paths confirm
it (`key2scan(keyc - 8)`, where `keyc` comes from iterating the xkb keymap, whose codes are evdev+8).

So `keyinject` (`docker/keyinject.c`, built into the client image) uploads a real `evdev`/`pc105`
keymap over `zwp_virtual_keyboard_v1` and sends **true evdev keycodes**, which is exactly the number
wine wants.  It also has to send the protocol's `modifiers` request itself: wlroots sets
`update_state = false` for a virtual keyboard, so the compositor's xkb state does not follow the keys
by itself (the tool serializes the mask out of its own `xkb_state`).  Real keycodes mean `client.sh`'s
existing xdotool-name → evdev-keycode table (`key Return`, `key alt+F4`) still reads the same as in the
X11 modes.

**What used to be here, and why it is gone: `dotool` over `/dev/uinput`.** uinput is **kernel-global**
(Linux has no input namespace: `ls /proc/self/ns` has no `input`, and `/dev/uinput` is a node plus a
cgroup allowlist), so the device `dotoold` put on the slice's seat was also read by the **host's**
compositor - KWin creates its input devices from a libinput udev context on `seat0` and a uinput
device has no `ID_SEAT` - and the slice's keystrokes then followed the host's focus and typed into the
user's own windows (2026-09-29 incident).  The image no longer builds `dotool`, the compose override no
longer passes `/dev/uinput` or its `c 10:223 rwm` cgroup rule, and the entrypoint no longer starts
`dotoold`; `keyinject` creates no device at all, so there is nothing to hide and nothing to re-arm.
The full mechanism, the rejected option tree (host udev rule + private `/run/udev`, KWin's per-device
`Enabled`, `EVIOCGRAB`, `libei`/portal RemoteDesktop, a VM) and the keystroke-free validation recipes
are in `docs/client-input-isolation.md`.

##### Input, and the one caveat that is not a bug

| path | scope | verdict |
|---|---|---|
| `keyinject` (virtual keyboard, real evdev keymap) | the slice's compositor | correct keys for wine; **no kernel device, nothing reaches the host** |
| `wlrctl` (virtual pointer) | the slice's compositor | correct pointer (hover tooltip verified; a click entered the world) and **no leak** |
| `wtype` / `wlrctl keyboard type` | the slice's compositor | reaches the compositor, wrong keys for wine (above) - do not use for the game |
| `wayvnc` (a human, same protocols) | the slice's compositor | the documented viewer for this compositor; not wired into the mode yet |

**The mirror-image capability is still there, and is a separate (smaller) issue**: the container mounts
`/dev/input` and runs as root with `c 13:* rwm`, so (a) the slice's sway **enables every host input
device on its seat** - `swaymsg -t get_inputs` lists the host's real keyboard - and (b) processes
inside the container can open those nodes (measured: two `winedevice.exe` holding a host `event*`
node), i.e. the container can *read* the human's keystrokes.  That is what keeps the seat non-empty
(requirement 3) and therefore what makes the virtual keyboard reachable, so removing it needs a
different seat device (which would be uinput again).  Deliberately kept; recorded in
`docs/client-input-isolation.md`.

##### Traps this mode added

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
  `zwp_relative_pointer_manager_v1` (mouse-look) and `wp_tearing_control_manager_v1`.

The VNC port is published by the **worldserver**: a container that joins another's namespace cannot
publish ports of its own. The `visible`/`host`/`wayland` end-to-end checks of 2026-09-28 are in
`docs/history/framework-log.md`, under *Moved out of docs/dev-stacks.md (2026-09-28)*.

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

The verbs (`status`, `launch`, `enter-world`, `shot`, `record`, `read`, `key|type|click`, `logs`,
`addon install|dump`, `evidence`, `exec`, `vnc`, `display`) are in `skill://wow-client-slice`.
Screenshots and clips land in `client-evidence/` and are **kept** by `stack.sh rm` (with the logs);
the 126 GB reflinked tree and the prefix are deleted. The addon's on-screen readout (`/wth overlay`,
`Modules/Overlay.lua`) - how item 88 was settled - is in the same skill and in
`tools/client-testing/addons/WowTestHarness/README.md`.

### Reading state out of the client: the encoded pixel bar (item 243)

`./client.sh <slice> read` answers "what does the *client* think right now?" from pixels instead of
logs. `Modules/Screen.lua` paints a **static, one-row bar of 26 one-pixel textures at the window's
top-left corner**, each cell a `(R,G,B)` triple: three magic cells, version + field count, a rolling
sequence, a checksum, then one cell per field packed as `(value_hi, value_lo, field_id)`. The reader
crops only that box and decodes it:

    ./client.sh <slice> read                  # JSON: sequence, checksum_ok, and the 20 fields
    ./client.sh <slice> read --raw            # keep the PPM instead
    grim -g "$(python3 tools/client-testing/read-state.py --box)" -t ppm - \
        | python3 tools/client-testing/read-state.py     # the same loop by hand

Why a bar and not a screenshot: `grim` copies 26x1 pixels (a region capture - no PNG encoder, no
`docker cp` of a frame), PPM is a header plus raw RGB so there is **no channel-order ambiguity**, and
the magic cells make the read *self-checking* - a channel swap, a scaled bar or a torn paint is
reported as a bad capture rather than decoded into plausible numbers. The affine convention
(`value = raw * scale + offset`; `x`/`y` biased by +17067 yd, `z` by +2000 at 0.1 yd) lives in
`read-state.py`'s `FIELDS`, which is the spec the Lua encoder mirrors; a field this client cannot
supply is written as **field id 0** and skipped, so the bar's geometry never depends on the client's
API surface. X11 modes crop with `import` (`--box im` prints that syntax) because there is no grim
there.

Two properties the two halves must keep, both learned by a check failing:
* **one cell = one screen pixel whatever the UI scale is** - the bar sets `ignoreParentScale` and a
  scale of 1; a scaled frame blends neighbouring cells, and the checksum is what catches the blend;
* the crop is a **constant**, and it is only the client area while the window is undecorated and
  exactly `$RES` at 0,0 - which is why `read` runs the same geometry gate `shot` does (item 244
  fixed the client side of that: `GxMaximize 1`).

The two halves are checked against **each other**, not just against themselves:
`python3 tools/client-testing/read-state.py --selftest` decodes the Python reference encoder's bars
*and* runs `encoder-selftest.lua` - the addon's own `Screen.lua` under a stubbed client API - so the
two `FIELDS` tables drifting apart fails the test instead of silently mis-decoding a capture (no
`lua5.1` on `PATH` is a printed notice, not a failure).

### Traps (each cost a cycle to find)

The client-side traps that the skill owns - empty `Logs/*.log` as readiness evidence, `docker exec`
needing `-i`, the i386 loader, the non-relocatable prefix, the glibc floor, the launcher's consent
prompt, `enter-world`, the `WINEDLLOVERRIDES`/`DXVK_ENABLE_NVAPI` pinning - are in
`skill://wow-client-slice`. Three are not:

* **A stale `/tmp/.X99-lock` kills the container on restart** ("Server is already active for display
  99"), so the entrypoint clears it.
* **Never pipe into `head`/`grep -q` under `pipefail`** in this container's own scripts: SIGPIPE
  turns the pipeline into 141 and that killed the entrypoint once.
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
  mounted read-only, so the binary it deploys is stamped with the slice's branch and dirty state.
  `./stack.sh rm` removes the container and its build volume (the shared ccache survives).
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
