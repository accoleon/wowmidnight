# Per-slice stacks (`stack.sh`) — parallel work without shared-resource queues

Roadmap item 58. Read this before running anything on a slice.

## Why this exists

On 2026-09-26 three **independent** slices (0075 LFG random pool, 0076 path-spline fix, 0077
item-sourced quests) had to be serialized by four shared resources: the single `trinitycore/`
working tree, the single dev-loop builder container, the single live `worldserver` (with its 20-bot
pool and its `characters` DB), and the single `framework/work.sh publish`. A slice stack removes all four.

## Layout (2026-10-01 — the current paths)

```
stacks/
  active/<name>/             # a live slice: tree/ (worktree), mysql/, logs/, configs/, client-evidence/
  db-template/               # the DB snapshot every slice clones   (./stack.sh template)
  client-template/           # the client + Wine prefix snapshot    (./stack.sh template --with-client)
  compose.slice.yml          # the portless compose file
  evidence-archive-20260930/ # 23 curated raw windows — NOT a stack, never reaped
```

Only `stacks/active/` is a stack inventory: `stack.sh list|rm` and the orphan sweeps are confined to
it, so the templates and the evidence archive are structurally unreachable rather than name-pattern
protected. A recipe written before 2026-09-30 that says `stacks/<name>/…` means
`stacks/active/<name>/…` for a live slice; if that path is absent the slice is gone.

**A reaped stack leaves no log archive** (user, 2026-10-01). `stack.sh rm` used to `mv` the slice's
`logs/` (and its `client-evidence/`) to `stacks/<slice>-logs-<stamp>/` and keep it forever; 232 such
directories reached **17 GB**, **87% of it capped `DBErrors.log` rotations** that `AGENTS.md` says never
to read — for a question the committed slice branch and the roadmap item's own evidence lines already
answer. They were deleted and no new one is created: **write the evidence you want to keep into the
slice's committed branch or the roadmap item, because the reap takes the logs.** A recipe citing
`stacks/<slice>-logs-<stamp>/` is therefore **pre-2026-10-01**: the measurement stands, its log source is
gone (noted at the citation, never falsified — the rule in
[`docs/history/README.md`](history/README.md)).

The one `stacks/evidence-archive-20260930/` set is kept: it is 23 files / 8 MB, and eight committed
files under `trinitycore/docs/evidence/*/RAW-WINDOWS.md` cite it by exact path and sha256, so deleting
it would break the release tree's own evidence manifests (`docs/traps.md` records that this directory
survives `rm --all` by a predicate, not by name).

## Topology

| | **live stack** (`docker-compose.yml`, project `wowmidnight`) | **slice stack** (`stacks/active/<name>/`) |
|---|---|---|
| purpose | the only stack a **game client** connects to; the human plays/verifies here | one per slice/agent: build, run, verify, throw away |
| ports | **published** (1119, 8181, 8185, 8086, 3307) | **none** (`ports: !reset []`) — any number coexist |
| updated by | `framework/work.sh promote` — on a commit to the project mainline (outer repo `main`): rebuild the image from the branch tip and re-stand it | `./dev-loop.sh --stack <name>` while the slice is in flight |
| code | `trinitycore/` on the `bots` branch | its own `git worktree` (`stacks/active/<name>/tree`) on branch `slice/<name>` |
| DB | `./mysql/` | `stacks/active/<name>/mysql/` — a **btrfs reflink clone** of `stacks/db-template/mysql` (instant, ~0 new bytes) |
| bots | the full pool (`Bot.AutoLogin.Min = 20`) | a few (`--bots 2`, default) |
| logs | `logs/worldserver/Server.log` | `stacks/active/<name>/logs/worldserver/Server.log` |
| shared read-only | — | `data/` (30 GB of mmaps/maps), `local_sql_fixes/`, `tdb/` |

Integration stays **serial** (the framework is a linear sequence of commits); only *implementation* is
parallel:

```
slice worktrees  ──framework/work.sh integrate──▶  bots  ──framework/work.sh publish──▶  bots.bundle  ──▶ commit to main
                                                                                       │
                                                                      framework/work.sh promote├─▶ rebuild image
                                                                                       └─▶ re-stand live stack
```

## Commands

`./stack.sh --help` is the enumeration (`template`, `new`, `list`, `live`, `status`, `client`,
`logs`, `console`, `exec`, `db`, `bots`, `up`/`down`, `rm`); the common loop:

```bash
./stack.sh new slice-foo --bots 2   # worktree + branch slice/slice-foo + reflinked DB + stack up
./dev-loop.sh --stack slice-foo     # build THAT tree, deploy into THAT container, restart it
./stack.sh status slice-foo         # worktree branch/rev, containers, binary, bots online
./stack.sh logs slice-foo           # tail stacks/active/slice-foo/logs/worldserver/Server.log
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
2. **Change code, build, deploy.** Edit in `stacks/active/slice-<task>/tree`, then
   `./dev-loop.sh --stack slice-<task>` (~24 s: incremental build of the changed TU, artifact deploy,
   container restart). The worktree is a read-only mount for the builder, so the loop can never dirty
   your tree. `docker compose` is not involved and the image is never rebuilt.
3. **Monitor behaviour.** `./stack.sh logs slice-<task>` (or
   `grep -h '<pattern>' stacks/active/slice-<task>/logs/worldserver/Server.log`), `./stack.sh bots`, and
   `./stack.sh db` for `characters.*`. Each stack's `worldserver --version` banner identifies the
   binary it is running — check it when evidence must map to a commit.
4. **Verify, then record the evidence** in the roadmap item the way the live-stack work does
   (verbatim log lines + the exact command).
5. **Commit in the worktree** (`git -C stacks/active/slice-<task>/tree add -A && git -C ... commit`) so the
   slice exists as a branch, then **tear down**: `./stack.sh rm slice-<task>`. The branch survives
   (it is not yet an ancestor of `bots`) and the datadir/worktree/containers are gone.
6. **Integration is serial** and belongs to one owner: `framework/work.sh integrate` replays every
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
   `framework/work.sh publish` (the commit is already on `bots`) and treat the slice as integrated.

   `slice/*` branch onto `bots` in commit order and publishes the bundle. Then
   `framework/work.sh promote` rebuilds the image and re-stands the **live** stack (the only port-publishing
   one) so the game client runs the committed branch.

### Handing a slice to the `wow-slice` agent (one slice per agent)

The workflow above is what the project **`wow-slice` agent** (`.omp/agents/wow-slice.md`) encodes, so a
slice is a *handoff* instead of a checklist. Its tools (`wow_stack`, `wow_client`, `wow_db2`), the
`modelRoles.wow-slice` role and its prompt are in that agent definition and in `AGENTS.md` *Slice work*.

Three things the tool exists to prevent, all measured: `stack.sh logs`/`console` never return
(`tail -f` / `docker attach`), `stack.sh exec` is `-it` and dies on any non-tty caller, and
`./dev-loop.sh` **without** `--stack` deploys into the live stack. The agent therefore never runs
`framework/work.sh`, never `docker compose` against `docker-compose.yml`, and uses `template` only when the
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
Screenshots and clips land in `client-evidence/`, which goes with the stack on `stack.sh rm` (2026-10-01:
nothing is archived — copy out or commit what you must keep, see *Layout*); the 126 GB reflinked tree and
the prefix are deleted. The addon's on-screen readout (`/wth overlay`,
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
| DB per stack | **1.5 GB of reflinked extents** (0 new bytes until a page is written) — `btrfs filesystem du stacks/active/<name>/mysql` shows it |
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
  against it. `./stack.sh live` and `framework/work.sh promote --check` print that drift explicitly; `promote`
  fixes it.

---

## The `wow-slice` agent contract (verbatim from `AGENTS.md`, 2026-09-30)

Extracted from the pre-compaction [`AGENTS.md`](../AGENTS.md) so the compact contract can link here
instead of carrying it (lines 293-446 of
[`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md), which holds the
exact bytes). The only edits are the two same-day path moves: an active slice stack is
`stacks/active/<slice>/` (archives and templates unchanged) and the publishing paths are `framework/…`.

### Slice work: the `wow-slice` agent (one slice per subagent)

A slice (`stacks/active/<name>`, this file) is a private worktree +
reflinked DB + portless containers. Hand the whole loop to the `wow-slice` agent instead of driving the
scripts by hand:

```jsonc
{ "context": "<background>",
  "tasks": [ { "agent": "wow-slice", "name": "SliceFoo", "task": "<what to reproduce/prove>" } ] }
```

It owns `stacks/active/<slice>/tree` (never `trinitycore/`), builds with `./dev-loop.sh --stack` through the
`wow_stack` tool (`new|status|build|logs|console|db|bots|exec|up|down|rm|live|template`), drives the
client with `wow_client`, verifies from live logs/console/client pixels, commits in the worktree and
tears down (the branch survives; since 2026-10-01 the logs do not — commit the evidence). **One slice per item owns its acceptance** (user, 2026-09-30): the live acceptance run ships *inside* the same slice that writes the code - never as a separate verification pass - and a fixture that fails once is recorded as unverified and parked rather than chased. The rule exists because the alternative cost 3-4 slice passes per item, with the fixture (not the code) the usual blocker. Model+effort: `modelRoles.wow-slice` in
`.omp/config.yml` = `deepseek/deepseek-flash:low`. It never runs `framework/work.sh`, never the live
`docker-compose.yml`, and uses `stack.sh template` only when asked (it stops the live worldserver
~20 s). Definition `.omp/agents/wow-slice.md`, tool `.omp/tools/wow_stack.ts`.

**A slice agent's runtime cap is 50 minutes** (`task.maxRuntimeMs = 3000000`) and it is a hard kill: the
agent stops mid-sentence and its transcript is all that survives — so commit early and often in the slice
worktree, keep the evidence in a file inside the slice (the worldserver log rotates), and when a brief needs
a full dungeon run, timebox it: start the run early, do not re-derive what a previous agent already recorded,
and hand the remaining half over as a named follow-up rather than re-reading the specification. 2026-09-29:
`DungeonEnd` was killed this way after implementing and committing 205/210 but before a run reached a
completion; a continuation slice resumed it on the *running* stack (`wow_stack op=status`, never `op=new`)
with its findings carried in the brief instead of re-read from the roadmap.

**Slice work is a handoff, not an inline job.** Every task that belongs in a slice goes to the
`wow-slice` agent (`task` with `agent: "wow-slice"`), which owns `stacks/active/<slice>/`: the stack, the
worktree, the build, the run, the commit and the teardown. The main session may *inspect* a slice
(`./stack.sh logs`, `wow_stack op=logs|console|db`, `stacks/evidence-archive-20260930/`) but must not stand one up,
build it or tear it down itself. Why this needs saying: `wow_stack`/`wow_client`/`wow_db2` are custom
tools with `loadMode: "discoverable"` (the default), and `tools.xdev: true` mounts those as `xd://`
devices for **every** session — so the main session can reach them through `read`/`write xd://…` even
though only the `wow-slice` agent's tool list carries their schemas (2026-09-29: the main session drove
`wow_stack` for read-only log/console inspection, which is the allowed half). The mount is for
inspection; the mutating ops (`new|build|up|down|rm|template`) are the agent's.

**Reap the slice when the task is over — and `./stack.sh list` for anyone else's leftovers.** The
workflow above tears a slice down at the end of a task (`./stack.sh rm <name>`: containers, datadir,
logs and worktree go, the branch stays — and since 2026-10-01 no log archive is kept either), but a
session that is interrupted, or that
keeps a stack for a later follow-up, leaves it *running* with nothing owning it — 2026-09-29 found
four of them up for 3-16 h (`crashloop`, `dungeonend`, `dungeonguide`, `wlprobe`) and `stacks/` at
303 GB. `stack.sh list` is the whole inventory (a slice dir without `.env` is not a stack), `rm`
reaps one and `rm --all` every registered one, and the live stack, `wowmidnight-builder` and any
slice in flight are the only things that should show up in `docker ps` besides BuildKit. `rm` also
**reaps the slice's stray processes** — reader-shaped commands (`tail`/`grep`/`watch`/`docker logs`/…)
whose working directory is inside the slice, which otherwise survive the teardown holding a handle on a
live log (2026-09-29: two from `slice-dungeonend`, PPID 1, cwd a deleted directory, still up hours
later). It leaves anything that is not a reader alone, so a shell parked in the directory is safe.

**Integrate and promote with the tools.** `wow-integration` (`.omp/tools/wow-integration.ts`) wraps
`framework/work.sh integrate`; `wow-promotion` (`.omp/tools/wow-promotion.ts`) wraps `framework/work.sh promote`. Both
report by default (`report`, and `check` for a verdict), touch nothing without the explicit op, and
refuse *before* doing anything when a check fails, naming the file/row/key and the fix. What they
encode, and the failure each check prevents:

- `wow-integration report` classifies every `slice/*` branch — ready (commits ahead of `bots`, no
  worktree, no running stack), in flight (a worktree under `stacks/active/<slice>/tree` and/or a running
  stack), or already in `bots` (`git cherry -v bots <branch>`) — prints the exact commits an
  `integrate` would replay (never "every `slice/*`", which is `framework/work.sh`'s own trap of a default), the
  outer repo's `git status --porcelain` and the framework state (`bots` vs `origin/master`, the
  branch tip and the bundle sha, whether the bundle is in sync with the branch, and the `framework/work.sh check`
  line that answers whether the bundle replays onto `origin/master`). `integrate` replays the ready
  branches (or the named ones), then verifies **the new commits git itself reports**
  (`git log --oneline <tip-before>..<tip-after>`; there is no patch index to reconcile against any
  more) and that the bundle `publish` re-exports at the end still replays onto `origin/master`
  (`framework/work.sh check`, run inside `publish`); a conflict mid-replay is reported with `framework/work.sh`'s own
  `cherry-pick --continue` instructions verbatim, while a dirty slice worktree, a running stack or a
  live-surface stray write stop it first.
- `wow-promotion report` prints the drift triple (branch tip / the image's `worldserver --version`
  banner / the live stack's), the bundle sha + in-sync state + `check` verdict, the live ports, the bot
  count and `RestartCount`, the running slice stacks, the outer-repo strays (classified), the `sql/` mount, and
  two scans: (1) every config key the code reads that `configs/worldserver.conf` does not set. The
  vocabulary is the branch's *own* `worldserver.conf.dist` - a dotted literal is a config key when the
  dist documents it, or when it is in our `Bot.*` namespace - which is what keeps logger names, DB2
  filenames and DLLs out without a caller allow-list. `Death.DungeonReviveAtEntrance` (patch 0214) is
  the case that matters: a core `Death.*` key a `Bot.*`-scoped sweep could not see. The branch's own diff
  against `origin/master` is scanned as *provenance* (which of our keys came from the framework), and a
  key that diff touches but the dist does not document is warned about, never refused. Defaults resolve
  against that same dist, and a key whose default is a C++ symbol is reported as unresolved rather than
  as a value to paste. **Known blind spot, measured 2026-09-30:** the two passes both pattern-match a
  *call* carrying a quoted literal, so a key read from a **config table** (`.Name = "…"sv` in an array
  like `World.cpp:620-621`'s) is invisible to both - `ExtendedAccountNameLengthLimit` is the example (it
  is upstream's, documented at `worldserver.conf.dist:634-638`, and its per-read WARN shows up in a boot
  the scan calls `missing: none`). It is set explicitly in `configs/worldserver.conf` now; widening the
  scan to the table style is the durable fix, and until then a boot WARN is the only oracle for that
  class. Report-only, never edited silently; (2) per database, the migration check implemented by
  `tools/sql-migration` — the tree's + `sql/custom` names against the newest applied `updates` row
  (an id that is *not newer* is skipped silently and can crash-loop the worldserver on an unknown
  column), plus duplicate file names, changed applied files and orphaned rows. `promote` refuses on
  any of those, then runs `framework/work.sh promote`
  and verifies image == live banner, bots online, `RestartCount` unchanged and the ports, before/after
  on one screen.
- **Stray writes are classified, because only one class can reach the live stack.** Both tools refuse
  on a *live-surface* stray — `configs/*.conf` (bind-mounted into the live worldserver),
  `docker-compose.yml`, or an uncommitted change in the `trinitycore/` tree — and only *warn* about
  everything else (a new tool file, a doc edit, an untracked scratch file, the `bots.bundle` `publish`
  just rewrote), listing the paths. A working session always has the second kind, and a refusal on a
  routinely-true condition is a refusal that gets worked around; the warning is what keeps those files
  visible before a `git add -A` records commit.

**Prune the record with the tool, not by hand.** `wow-prune-slices`
(`.omp/tools/wow-prune-slices.ts`) classifies every `slice/*` branch and reports the stacks that are
down. A branch is prunable when every commit `git cherry -v bots slice/<name>` marks `+` (not yet in
`bots` by patch-id) has its **subject in `bots`'s own log** — the integration replays commits, so a
slice's sha never becomes an ancestor and patch-id equality is not the signal; branches checked out
in a worktree, or owned by a running stack, are never touched, and `bots`/`master` are out of scope.
`op=report` (the default) classifies, `op=prune` deletes: on 2026-09-29 that was 89 of 90 branches
(84 patch-id-identical, 6 with their subject present) once the stacks were reaped. It used to say the
archived `stacks/*-logs-*` directories were the durable record; **those were deleted on 2026-10-01** and
no new one is created, so the durable record of a pruned branch is `bots`'s own log (which is exactly
what the prunability test reads) — prune only what is already integrated.

**A stray write outside a slice is a bug, and a blind `git add -A` will commit it.** A slice agent owns
`stacks/active/<slice>/` — the live `configs/`, the live `trinitycore/` tree and every tracked file in this repo
are out of its reach. When a slice task needs a new `Bot.*` key it goes in the slice's own
`configs/worldserver.conf` **and** in `worldserver.conf.dist` inside the slice's tree, never in the live
pair; a key the code reads must be in the slice's conf in the same commit, or the worldserver floods
`Missing name …`. The main agent therefore reads `git status --short` (untracked files included) before
every record commit while subagents run, and commits by explicit path when in doubt. 2026-09-29: a slice
agent wrote its new `Bot.Dungeon.Wipe*` keys into the live `configs/worldserver.conf` and a `git add -A`
records commit swept them in; they were reverted. `wow-integration` and `wow-promotion` encode exactly
this rule: a **live-surface** stray (`configs/*.conf`, `docker-compose.yml`, a dirty `trinitycore/`)
refuses, and every other stray is printed with its path and warned about.

**An explicit path is not enough when a subagent is editing that file.** 2026-09-29: the
stray-classification bullets landed in *this* file between the `git add AGENTS.md` and the commit, so a
rename commit carried them under a message that did not mention them — the right content, the wrong
record. Read the *staged diff* (`git diff --cached --stat`, or the file itself) before committing a file
a live subagent may hold, and when it is mid-write, wait for its report instead of staging around it.

**A fresh slice's cloned `characters` DB has an empty `bot_dungeon_guide`** (the template is stale
there), so a slice that must run the *compiled* dungeon guides has to import them first — **as of
2026-09-29 `stack.sh new` does this itself** (roadmap item 238): it dumps `bot_dungeon_guide`,
`bot_guide_map`, `bot_guide_next` and `bot_guide_step` from the live `wowmidnight-db` into the slice,
and restarts the
slice's worldserver once so `BotGuideMgr` reads them. **It runs *after* the slice's
first boot, and that ordering is the whole trick:** the four guide tables do not exist in the DB
template at all (`stacks/db-template/mysql/characters/` carries none of them) — the worldserver's own
DBUpdater creates them — so an import placed before the boot fails with `ERROR 1146 Table
'characters.bot_dungeon_guide' doesn't exist` and leaves a slice that silently uses the proximity pack
finder (measured 2026-09-29: slice `entrance242` got exactly that failure, and the hand run only worked
after the boot). A failure now prints a `WARNING:` line naming the repair instead of scrolling past.
Confirm on the slice's first boot with `Bot guide manager loaded … 198 dungeon guide(s)` and
`Bot rotation manager loaded 2 strategy(ies), 53 spec ladder(s), 605 step(s), 13 class default(s); 53 DSL ladder(s) of 606 rule(s) and 0 refused; default strategy 'native'`; if
either is short, the recipe below still repairs it by hand:
`docker exec wowmidnight-db mysqldump -uroot -ptrinitycore --no-create-info --insert-ignore
--single-transaction characters bot_dungeon_guide bot_guide_map bot_guide_next bot_guide_step |
docker exec -i <slice-db> mysql -uroot -ptrinitycore characters` — then restart the worldserver so
`BotGuideMgr::Load` reads them (`Bot guide manager loaded … 198 dungeon guide(s) keyed by instance map`). The
guides are what the *live* DB — not the framework branch — carries: a fresh slice
booted `549 step(s)` and `0 dungeon guide(s)` until `tools/guide-compiler/import-routes.sh` (172 510 `bot_guide_step` rows, 289 `bot_dungeon_guide` rows over 198 maps)
were run against the *slice's* DB (2026-09-29). Without it
the run silently uses the proximity pack finder and is not the live stack's behaviour.

## The workflow backend: `framework/work.sh` + `framework/lib/guards.mjs` (2026-09-30)

`framework/work.sh` is the direct CLI — `start`, `status`, `check`, `rebase`, `log`, `integrate`,
`publish`, `promote` (the full story is [`framework/README.md`](../framework/README.md)).

Every gate in front of `integrate` / `publish` / `promote`, and the whole `check` op, live in **one
implementation**: `framework/lib/guards.mjs` — *the ONE implementation of the workflow safeguards*:
bundle integrity + ancestry (`check`), the integration gates (`integration`) and the promotion gates
(`promotion`). `framework/work.sh` runs it as a subprocess for its own gates, and the `.omp`
integration/promotion tools are thin adapters over it, so the direct CLI and the tools refuse exactly
the same things: an in-flight or already-integrated slice branch, a dirty live surface
(`configs/*.conf`, `docker-compose.yml`, `trinitycore/`, `local_sql_fixes/{world,characters}/`), a
dirty tree, a bundle not based on `origin/master`, an unset live conf key, the migration check
(stale ids, duplicate names, changed applied files) implemented by `tools/sql-migration`, and a
missing `./trinitycore/sql` mount. CLI:
`bun framework/lib/guards.mjs <check|integration|promotion> [--check|--targets] [--json]
[--diagnostics]` (`--diagnostics` prints the full scan; reports are concise by default).

Consequences worth knowing:

* **One implementation, no drift.** A check cannot exist in one entry point and be missing from another.
  **`bun` is a hard requirement of `framework/work.sh`** (2026-10-01 — it was `node`) — a missing bun
  fails the check loudly instead of silently passing it. `work.sh` resolves bun through `PATH` and then
  through bun's own install directory (`$BUN_INSTALL/bin`, default `~/.bun/bin`), so a non-interactive
  shell — cron, a hook, `bash -c` — works on a host where bun is installed but no rc file was sourced.
  (The host's node lives inside nvm and is never activated, which is why the node requirement failed
  every gated command until this change.)
* **The module never mutates.** It reads, decides and reports; the mutating commands stay in
  `framework/work.sh`, which re-runs the *mutable half* of the gates immediately before it writes — a
  tree, a slice or the live surface can change between a report and an act (the mutable-condition rule).
* **It imports nothing outside the Node standard library** (and nothing from omp), so it runs anywhere
  the host `bun` does — bun implements the same `node:child_process`/`node:fs`/`node:url` builtins this
  module uses, and the whole fixture suite (169 assertions across the three harnesses) passes under it.
* **The `.omp` adapters**: `wow-integration` (`report|check|integrate`) and `wow-promotion`
  (`report|check|promote`) keep their names and ops and gain one optional `diagnostics: boolean`
  parameter (concise by default, full scan when set); the mutation still goes through
  `framework/work.sh`. `wow_stack`, `wow_client` and `wow-prune-slices` are unchanged in surface and
  address active slices under `stacks/active/<name>/`.
