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

### The runtime trees are symlinks out of the checkout (2026-10-01, item 318)

The ~285 GB of runtime data - `client/` (128 GB), `stacks/client-template/` (128 GB), `data/` (29 GB),
`mysql/`, `tdb/`, `logs/`, `stacks/{active,db-template}` - no longer *lives* in the checkout. It was
**renamed** to `../wowmidnight-runtime/` (the same filesystem, so no byte was copied) and each checkout
name is now an **absolute symlink** into it:

```
/home/accoleon/wowmidnight-runtime/{client,data,mysql,tdb,logs,stacks/...}  # the real trees
/home/accoleon/wowmidnight/{client,data,mysql,tdb,logs,stacks/active,...}  # 8 absolute symlinks
```

Why: every copy of the checkout paid for them - a `cp -a` of the root was 165 GB, and omp's own
`isolated: true` worker copies walk git-*ignored* trees (the recorded failure was
`FICLONE …/mysql/auto.cnf: Permission denied`). Moved behind symlinks, a copy carries links.
`stacks/*.yml`, `stacks/README.md`, `stacks/evidence-archive-*/` and `initdb/` deliberately stay in the
checkout.

`./tools/stack/runtime-relocate.sh --check|--apply|--undo` moves them and reverses it (it refuses to run
while a stack is up, and asserts that every move kept the moved tree's **own** inode). Three rules for
anything that touches these names:

* **Reading or writing *through* the checkout path is always right** - the shell, `docker`,
  `docker compose` and the root helper all follow the link. A *running* container keeps its bind mount
  across `--apply`/`--undo`, because a mount holds the inode and not the name; the next container create
  resolves the link, so **no restart is needed**.
* **Replacing a whole tree must target the real path** - `runtime_dir` in
  [`tools/stack/runtime-trees.sh`](../tools/stack/runtime-trees.sh) - never the checkout path:
  replacing that replaces the *link*, and the name then holds a fresh empty directory. `stack.sh` and
  `update-tdb.sh` do this; anything new must too.
* **A copy whose source is one of these names must dereference it** - `cp -RH --preserve=all
  --reflink=always`, never `cp -a`. This is not theoretical: the `-a` form fired during the move, made
  the slice's `mysql/` a second link to the **live** datadir and killed the live mysqld
  (`docs/traps.md`).

Evidence (2026-10-01): the live db container's `/var/lib/mysql` and the worldserver's `/trinity/data`
inodes equal the relocated directories'; a `stack.sh new` slice cloned an **independent** datadir
(different inode, same device, 30 MiB gained) and booted it with 227,633 `creature_template` rows; and
`git clean -xdn` fell from walking 285 GB to **0.027 s**.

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
| bots | the full pool (`Bot.AutoLogin.Min = 20`) | exactly what the slice asks for — `--bots N` (default 2) sets Min *and* Max, so N bots log in; the pool's own target is `min(Max, enabled roster entries)` and the clone's roster is the live one (2026-10-01: a flat `Max = 4` used to make every slice run 4 bots whatever `--bots` said) |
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
./stack.sh new slice-foo --bots 2 --no-wait            # …without waiting for the worldserver's
                                    # first boot: the next `dev-loop --stack` boot is the gate
                                    # (saves ~12 s; the DB gate and the guide checksum still run)
./stack.sh new slice-foo --with-client --launch        # …and drive its client to the character
                                    # list in the same call (one call instead of two; ~21-23 s
                                    # is what the second `client.sh launch` used to cost)
./stack.sh new slice-bar --from slice/slice-foo        # base the NEW branch slice/slice-bar on an
                                    # existing one (a WIP tip).  `--branch B` *names* the new
                                    # branch and refuses one that already exists - it is not
                                    # "base on B"; `wow_stack`'s `from=` is the base.
./dev-loop.sh --stack slice-foo     # build THAT tree, deploy into THAT container, restart it
./stack.sh status slice-foo         # worktree branch/rev, containers, binary, bots online
./stack.sh logs slice-foo           # tail stacks/active/slice-foo/logs/worldserver/Server.log
./stack.sh db slice-foo "SELECT ..." # mysql inside the stack
./stack.sh bots slice-foo           # online bots + their route cursors
./stack.sh rm slice-foo             # tear down: containers, datadir, worktree; branch kept
                                    # unless it is already an ancestor of bots
./stack.sh rm --stale 6             # every stack whose `new` stamp is older than 6 h - the leftovers
                                    # a 50-minute agent cap leaves; one with bots online is kept
```

`./stack.sh list` prints each stack's **age** (the `new` stamp in its README), flags the ones older than
`STALE_HOURS` (6 by default) and names any orphaned `wow-<slice>-builder`, so a leftover is visible
instead of silently holding a datadir, three containers and a builder - **32% of the slices created on
2026-09-29..10-01 were never reaped** (37 of 117, six of them by agents the 50-minute cap killed).

`new` closes with the two lines a caller actually needs (`stack '<name>' is up - containers: …` and
`next : edit <dir>/tree, …`) instead of a full `status` probe, and it checks the compiled guides before
the worldserver's first boot: the slice's five `bot_guide_*` tables are compared with the live DB's by
`CHECKSUM TABLE` (0.23 s, exact) and the 83 MB dump+import only runs when they differ.

`--no-wait` and `--launch` are the two trims the 2026-10-01 screenshot A/B's round asked for
([`docs/history/client-shot-speed-2026-10-01.md`](history/client-shot-speed-2026-10-01.md), roadmap item
322): of that run's 79 minutes, standup was 4.4 min per four arms - `new` ~17 s (12 s of it the boot
gate), `op=build` ~27 s (12 s of it another boot), `client.sh launch` ~21 s - so a slice that is about
to be rebuilt should not pay the first boot, and a slice that needs a client should not need a second
call for it. `--launch` is explicit and requires `--with-client`; it always launches, whatever the
display mode, so `wayland` (the human's mode) only gets it when asked.

Driving the pty console (the same idiom as the live stack, a different container) - as a bare shell line
this holds for the whole `timeout`:
`printf 'bots list\n' | timeout 20 script -qec "docker attach wow-slice-foo-worldserver" /dev/null`
The `wow_stack` tool's `console` op instead watches the pty and returns as soon as the output goes quiet
(measured 2026-10-01: the 662 recorded calls held **10.0 s** each, the answer usually being there in
under a second).

## Subagent workflow (stand up → verify → tear down)

1. **Stand up.** `./stack.sh new slice-<task> --bots 2`. You get a worktree on
   `slice/slice-<task>`, a reflinked DB cloned from the same template the live stack uses (same
   schemas, same applied updates, same roster/characters, and the compiled guides - `new` compares them
   with the live DB by checksum and imports only if they drifted), and a portless stack already running.
   `--no-wait` skips the worldserver's first boot when the slice is about to be built anyway, and
   `--with-client --launch` reaches the client's character list in the same call (see *Commands*).
   Seed the scenario you need — park/enable bots, write route cursors, insert quest rows — **freely**:
   nothing here is shared with the live stack or with any other slice.

   **An A/B is ONE slice, rebuilt between arms** (user decision 2026-10-01, roadmap item 322). The two
   arms of that day's LFG packet A/B differed by a single file and the client side was identical, yet
   each arm got its own slice: two `new` + two `launch` (~70 s each) plus a second client container, a
   second reflinked tree and a second reap - against ~30 s for the rebuild that would have swapped the
   arm. A client container, a reflinked client tree and 8 bots are all per *slice*, not per *arm*.
2. **Change code, build, deploy.** Edit in `stacks/active/slice-<task>/tree`, then
   `./dev-loop.sh --stack slice-<task>` (one-TU cycle 16.6 s measured 2026-09-30 — phases and the
   historical figures in `docs/build-tooling.md` *Three paths*: incremental build of the changed TU,
   artifact deploy, container restart). The worktree is a read-only mount for the builder, so the loop can never dirty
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

### Handing a slice to the `wow_slice` agent (one slice per agent)

The workflow above is what the project **`wow_slice` agent** (`.omp/agents/wow_slice.md`) encodes, so a
slice is a *handoff* instead of a checklist. Its tools (`wow_stack`, `wow_client`, `wow_db2`), the
`modelRoles.wow_slice` role and its prompt live in that agent definition — model+effort is
`deepseek/deepseek-flash:low` in `.omp/config.yml`, the tool `.omp/tools/wow_stack.ts` — and the
contract the slice works under is `AGENTS.md` itself (*Slice layout*, *Safety contract*, *Work routing*).

**Spawning it: leave `effort` unset.** The agent's own `thinkingLevel` is `low` and that is what an
omitted `effort` resolves to (measured 2026-10-01: from one `high` parent, three identical spawns with
`effort` omitted / `"lo"` / `"hi"` ran `low` / `low` / `high`). So `modelRoles.wow_slice` and that
frontmatter field already carry the cheap default, and the *caller* is the only lever — `effort: "hi"`
is a deliberate escalation for a debugging brief, not a habit. 76 of the 88 recorded spawns ran `high`
because the caller asked for it, and thinking is ~32% of the context re-sent on every one of a slice's
~155 model calls (`docs/history/slice-agent-audit-2026-10-01.md`); `task.maxEffort` stays `high` so a
debugging slice can still escalate.

**The two live-surface mutations are refused from a slice.** `wow_framework op=integration.integrate` and
`wow_framework op=promotion.promote` write `bots` and re-stand the **live** stack, so `wow_framework`
refuses those two ops when it detects it is running inside a subagent session (`.omp/tools/lib/subagent_guard.ts`,
which reads the session's own `session_init` record); `report`/`check` stay available to a slice. This
is an affordance guard, not a sandbox — a slice also holds `bash`, so its prompt still carries the
boundary — and it exists because an agent's `tools:` list cannot express it: project custom tools are
auto-enabled into every unrestricted session whatever that list says.

Three things the tool exists to prevent, all measured: `stack.sh logs`/`console` never return
(`tail -f` / `docker attach`), `stack.sh exec` is `-it` and dies on any non-tty caller, and
`./dev-loop.sh` **without** `--stack` deploys into the live stack. The agent therefore never runs
`framework/work.sh`, never `docker compose` against `docker-compose.yml`, and uses `template` only when the
task asks (it stops the live worldserver for ~20 s). A task's new `Bot.*` key goes into the slice's own
`configs/worldserver.conf` **and** the slice tree's `worldserver.conf.dist`, never the live pair — a key
the code reads and the conf lacks floods `Missing name …` (2026-09-29: a slice's `Bot.Dungeon.Wipe*`
keys were written into the live conf and swept into a records commit by a blind `git add -A`; they were
reverted).

Two facts from the 2026-10-01 audit of the **97 recorded slice agents** (2026-09-29 → 10-01) shape that
prompt, and both are worth re-checking before the next one — the full census, the tool/context tables
and the decisions are in [`docs/history/slice-agent-audit-2026-10-01.md`](history/slice-agent-audit-2026-10-01.md):

* **AGENTS.md is not delivered to a task subagent** - the harness drops any inherited context file named
  `agents.md` - so the four rules a slice can actually break are repeated in the agent's own `<contract>`
  block. Slice agents almost never read it otherwise (8 reads in 97 spawns).
* **Half of a slice's wall clock is model round trips**: 39.2 h of agent time over 97 spawns, 21.1 h in
  tools (4.6 h of that the live A/B arms' own waits) and 18.1 h in 155 model calls at 4.70 s each - and
  only 24% of turns carried more than one tool call. The loop section therefore requires independent
  calls to be **batched into one turn**, and `wow_stack logs grep=…` is a whole-file `grep -a` with
  `match=tail|head|count` rather than the bounded 20k-line window it used to scan (the slice
  `Server.log` has measured 63k-1.3M lines; 1,077 of the recorded `bash` calls were hand-rolled
  log greps, and 9% of `logs` calls came back empty).

## Client slice: a headless game client inside the stack

`./stack.sh new <name> --with-client` adds a **real game client** to a slice: a container that
renders the 12.1.0 client into a compositor of its own - a container-local, **X-free** Wayland
compositor for the agent, or the host's own compositor for a human - on the shared GPU, and joins the
slice's own docker network, so an agent (or a human) can drive the *client* side of a bug that could
only be described before (the LFG ready popup's role line, item 88).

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
`1119 CLOSED` and sat at its login form, which is CEF-rendered rather than the game's own UI).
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
containers) picks which compositor the client renders into, and there are exactly **two**:

| mode | what it is | who it is for |
|---|---|---|
| `sway` (**the default**) | a **container-local, X-free** Wayland compositor: wine renders through `winewayland.drv` and there is no X server, no XWayland hop and no host input device anywhere | the agent: `grim`/`wf-recorder` for pixels, `client-inputd`/`keyinject` for input |
| `wayland` | a **native surface on the host's own compositor** (the socket is bound inside the slice's `XDG_RUNTIME_DIR`), the D3D12 swapchain handed over as dma-buf | the human: full quality, low latency - and the agent gets no pixels and no input at all (Wayland forbids both; every pixel or input verb refuses by name) |

The five-mode era is over.  `headless`, `visible` and `host` - the Xvfb fallback, x11vnc, the
seatability probe - and the `vnc` op are **deleted**, not deprecated, and a caller that still names
one dies naming the replacement: `./client.sh <slice> display headless` answers `display must be
sway|wayland - the X modes are gone ('visible' became: ./client.sh <slice> watch)`, a slice `.env`
left over from the X era dies the same way in `compose_files`, and `stack.sh new --client-display
headless` dies with the two replacements (and `./client.sh <slice> watch` for the live view).
`client.sh display <mode>` also scrubs the X-era keys (`CLIENT_VNC_PORT`, `CLIENT_XAUTHORITY`,
`CLIENT_X11_SOCK`, `CLIENT_INPUT_GID`, …) out of the slice's `.env` while it is there.

**`--with-client` with no `--client-display` picks `sway` unconditionally** - user decision
2026-10-01, because it measured 13 % of a core against Xvfb's 110 % and gives the agent the same
pixels and input.  It asks *nothing* of the host's input path (no `/dev/input`, no `input` group, no
`seatd`, no uinput; see `docs/client-input-isolation.md`); the one mode with a host precondition is
`wayland`, which needs a live Wayland socket to bind.

#### `sway`: an X-free client (a headless compositor *inside* the container)

`--client-display sway` (the default) runs the client with **no X server anywhere**: wine renders
through `winewayland.drv` into a container-local Wayland compositor whose wlroots runs
`WLR_BACKENDS=headless` **only** - no libinput backend, no seat provider, no `/dev/input` - while
`grim`/`wf-recorder` capture it and `client-inputd` + `keyinject` inject the input.  Measured on the
character-select screen: `Wow.exe` at **13 % of one core against Xvfb + X11's 110 %** (134 jiffies/10 s
vs 550 jiffies/5 s). Commands and the op→tool mapping are in `skill://wow-client-slice`; what the mode
*had* to get right is below.

The container runs as **root** in this mode (the compositor's runtime dir and the prefix/state are
root-owned) and the game is dropped back to `CLIENT_UID` by `client.sh launch` via `setpriv`, because
the Wine prefix belongs to that uid.

##### The one requirement that survived (of the 2026-09-28 trio)

| # | requirement | the failure without it |
|---|---|---|
| 1 | **GPU-backed renderer.** Mesa's `libgbm` consults **only** `GBM_BACKENDS_PATH` (it *replaces* the compiled-in `$libdir/gbm`), and the NVIDIA runtime writes `gbm/nvidia-drm_gbm.so` next to the `libnvidia-allocator.so.<ver>` it mounted - `/usr/lib/gbm` on an Arch host, while Debian's `libgbm` looks in `/usr/lib/x86_64-linux-gnu/gbm`.  The entrypoint therefore sets `GBM_BACKENDS_PATH=/usr/lib/x86_64-linux-gnu/gbm:/usr/lib/gbm:/usr/lib64/gbm`; **no mount is needed** (`nvidia-ctk cdi generate` has no GBM directory option, and `MESA_LOADER_DRIVER_OVERRIDE`/`LIBGL_DRIVERS_PATH`/`__EGL_VENDOR_LIBRARY_FILENAMES` cannot redirect it) | with the pixman fallback the client cannot present at all: `vkd3d-proton … Surface is not supported for presentation` **493x** |

The other two entries of that trio are **gone with the X era**: a `seatd`/libseat session so wlroots
could build its libinput backend, and the host's own devices on the seat (`-v /dev/input:/dev/input`,
`-v /run/udev:/run/udev:ro`, `--device-cgroup-rule 'c 13:* rwm'`, `--group-add <input gid>`).  What
replaced them is two *container-local* virtual devices that hold the seat's capabilities (next); the
measurements that retired the pair - a compositor with no seat provider still renders, the capability
has to be held, and a held button from the *same* pointer rotates the camera **12.49 %** of pixels
against the libinput-present **12.47 %** - are in
`docs/history/client-seatless-input-2026-10-01.md`.

##### The seat is held from inside the container: `client-inputd`

The seat's capabilities are asserted by the container itself now.  What makes a *resident* daemon
load-bearing is wine's own binding rule: `winewayland.drv` binds `wl_keyboard`/`wl_pointer` from the
`wl_seat` capability **bit** alone and destroys the object for good when the bit clears
(`dlls/winewayland.drv/wayland.c`, `wl_seat_handle_capabilities`), so a per-invocation injector cannot
bring input back - by the time its device exists, wine has already dropped its object.  `wlrctl`'s
create-and-destroy-per-request churn is exactly that shape, which is why it is gone.

`docker/client-inputd.c` (started by the entrypoint, which waits for its one `ready` line) holds one
persistent `zwp_virtual_keyboard_v1` and one persistent `zwlr_virtual_pointer_v1` for the whole session
and serves `move_abs|move|button|frame|sleep|sync|key|quit` on `/state/input.fifo` - the slice's
bind-mounted client-state dir, so the host writes the click sequence there directly, with no `docker
exec`.  Measured on a seatless compositor (`swaymsg -t get_inputs` → `[]`, nothing holding an
`/dev/input` node, no `seatd`): `get_seats` capabilities **0** before the daemon and **3** with it,
wine's own `WAYLAND_DEBUG` `wl_seat.capabilities(1)` → `capabilities(3)` and never a drop, and a held
right button plus a motion from the *same* pointer rotates the camera **12.49 %** of pixels against a
**0.43-0.61 %** ambient floor (**0.82 %** for the same motion with no button held).  Keys enter the
world through the held keyboard: Return, then `characters.online = 1`.

`keyinject` stays per-invocation and only needs the capability the daemon holds.  Run, mechanism and
oracles: `docs/history/client-seatless-input-2026-10-01.md` and `docs/client-input-isolation.md`.

##### "Undecorated" here means the client is *maximized*, not that sway draws no frame

Item 244's A/B (`trinitycore/doc/client-slice/borderless-window-ab.md`, plus
`config-wtf-gxmaximize.md`) settled what "undecorated" can mean in this mode, and the answer is not the
obvious one: **sway draws no frame at all** - every arm's tree dump shows `border none`, `deco_rect 0x0`
and no `decorations` key whatsoever - while a **windowed** client still shows a 30-row caption with
minimize/maximize/close buttons *inside its own toplevel*, because that caption is Wine's nonclient area
painted inside the surface, not a compositor decoration (the same widget appears under X11 as Wine's own
X11 child window, 23 rows tall). A windowed client therefore renders 1220x686 of game inside a 1280x720
output, and **no compositor-side field can see it**.

The lever is the client's own maximized-window mode: `GxMaximize "1"` (`stack.sh:658` writes it for every
`--with-client` slice; `stacks/client-template`'s `Config.wtf` carries it too). Maximized, the client
makes its client area the whole surface, the caption hangs off the screen edges, and - the part the
geometry gate leans on - the client **stops persisting `GxWindowedResolution`**, which it writes only
while windowed. `tools/client-testing/window-probe.py` uses both halves in sway mode: the tree's own geometry -
`border: "none"` with a `window_rect` that fills the container and an empty `deco_rect` - stands in for
the `decorations` key sway does not emit (`current_border_width` is deliberately *not* part of that
proof: sway leaves it at the default 2 while drawing nothing), and
the missing `GxWindowedResolution` is excused **only** while the surface *is* the output at 0,0. A client
that goes back to windowed writes the oracle again (1220x686 vs 1280x720) and the gate refuses - so the
allowance is tied to the measurement that produced it rather than to an assumption.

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
key table is key *names* → evdev keycodes (`evdev_key`: `key Return`, `key alt+F4`), the numbers wine's
`key2scan` wants.

**What used to be here, and why it is gone: `dotool` over `/dev/uinput`.** The image used to inject
keys through a `dotoold` uinput device; uinput is **kernel-global** (Linux has no input namespace), so
its events also reached the host's compositor and followed the host's focus - the 2026-09-29 incident,
where an agent's keystrokes were typed into the user's own terminal.  `keyinject` creates no device at
all.  The incident, the mechanism, the rejected option tree (a host udev rule + a private `/run/udev`,
KWin's per-device `Enabled`, `EVIOCGRAB`, the portal, a VM) and the keystroke-free validation recipes
are in `docs/client-input-isolation.md`.

##### Input, and the one caveat that is not a bug

| path | scope | verdict |
|---|---|---|
| `client-inputd` (one held `zwp_virtual_keyboard_v1` + one held `zwlr_virtual_pointer_v1`, `/state/input.fifo`) | the slice's compositor | the seat's two capabilities; the pointer sequence `client.sh click`/`enter-world` write from the host; **no kernel device, nothing reaches the host** |
| `keyinject` (per-invocation virtual keyboard, real evdev/pc105 keymap) | the slice's compositor | correct keys for wine (`key`/`type`, `addon dump`, `enter-world`'s Return fallback); needs the capability `client-inputd` holds |
| `wtype` | the slice's compositor | reaches the compositor, wrong keys for wine (above) - do not use for the game |
| `wlrctl` | - | **retired**: a device per request cannot hold the capability wine binds against |

**An absolute `click` cannot activate UI on this seat — settled 2026-10-02 (item 326, parked).** The
click *is* delivered (the game's `WAYLAND_DEBUG` trace shows the motion and both button events), but
winewayland binds `zwp_relative_pointer_manager_v1` and feeds the client **relative deltas**, so the
cursor never follows the commanded point and no control activates; wine's pointer acceleration was ruled
out by a byte-identical oracle A/B. The earlier readings stand as readings, not as a rule: a click at the
drawn Enter World centre was seen entering the world on slice `keyparens`, and a fresh character list's
clicks sit at the ambient frame delta, but neither reproduced on a pristine client. So drive a `sway`
client by **keyboard** (`enter-world`'s `key Return` fallback is what actually enters the world) and keep
**camera rotation** as the cheap *pointer* oracle — relative motion is the one pointer interaction this
path has proven. The one `CMSG_DF_JOIN` this
repo has came from the **X11** arm of item 321's slice (`docs/history/client-shot-speed-2026-10-01.md`:
"X11 click/screenshot probing 253 s"), so it is not evidence about this path. Runs:
`docs/history/client-seatless-input-2026-10-01.md`,
`docs/history/xfree-client-acceptance-2026-10-01.md`,
`docs/history/xfree-click-delivery-2026-10-02.md`.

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

The `visible`/`host`/`wayland` end-to-end checks of 2026-09-28 are the historical record in
`docs/history/framework-log.md`, under *Moved out of docs/dev-stacks.md (2026-09-28)*.

What the modes cost (same slice, same scene - the character list - 30 fps cap, settled; `docker
stats` CPU, `%` is one core).  The first two rows are the live modes; the `headless` and `visible` rows
are **retired** - their Xvfb/x11vnc stack is deleted - and are kept because they are the measurement
that retired it:

| mode | container CPU | wire | notes |
|---|---|---|---|
| `sway` (**the default**) | **13 %** | none | headless compositor in the container; 134 jiffies/10 s |
| `wayland` | 35 / 55 / 50 % | none | dma-buf handoff to KWin; settled RSS 5.6 GiB |
| `headless` (Xvfb, no viewer) - **retired** | 114 / 117 / 114 % | none | Xvfb itself is ~0 (38 ms over a whole session) - the cost is wine's X11 presentation path, not the X blit |
| `visible` + 1 ZRLE viewer - **retired** | ~109 % (container) **plus x11vnc at 42 % of a core** | **15.6 MiB/s (131 Mbit/s), 21.6 updates/s** | every changed frame is re-encoded and sent, and the viewer decodes it a frame late |

The `visible` row is the measurement behind "VNC is for watching, not playing": on a *smooth 3D
scene* the diff-based encoders have little to work with (15.6 MiB/s is only ~5x better than raw), and
the human pays a decode plus a frame of latency on top of the server's 42 % of a core.  `wayland`
sends nothing and costs roughly half the CPU of the X11 path - that is what the mode is for.  `sway` at
13 % is why it is the default, and why the X path was deleted rather than kept as a fallback.

### Driving it: `./client.sh`

The verbs (`status`, `up|down|restart`, `launch [--no-harness]`, `enter-world`, `shot`, `geometry`,
`record`, `read [--wait-for NAME=VALUE]`, `queue-shot`, `key|type|click`, `logs`, `addon install|dump`,
`display sway|wayland`, `watch [--stop]`, `evidence`, `exec`) are in `skill://wow-client-slice`.
Screenshots and clips land in `client-evidence/`, which goes with the stack on `stack.sh rm` (2026-10-01:
nothing is archived — copy out or commit what you must keep, see *Layout*); the 126 GB reflinked tree and
the prefix are deleted. The addon's on-screen readout (`/wth overlay`,
`Modules/Overlay.lua`) - how item 88 was settled - is in the same skill and in
`tools/client-testing/addons/WowTestHarness/README.md`.

### Reading state out of the client: the encoded pixel bar (item 243)

`./client.sh <slice> read` answers "what does the *client* think right now?" from pixels instead of
logs. `Modules/Screen.lua` paints a **static, one-row bar of 30 one-pixel textures at the window's
top-left corner**, each cell a `(R,G,B)` triple: three magic cells, version + field count, a rolling
sequence, a checksum, then one cell per field packed as `(value_hi, value_lo, field_id)`. The reader
crops only that box and decodes it:

    ./client.sh <slice> read                  # JSON: sequence, checksum_ok, and the 24 fields
    ./client.sh <slice> read --raw            # keep the PPM instead
    grim -g "$(python3 tools/client-testing/read-state.py --box)" -t ppm - \
        | python3 tools/client-testing/read-state.py     # the same loop by hand

Why a bar and not a screenshot: `grim` copies 30x1 pixels (a region capture - no PNG encoder, no
`docker cp` of a frame), PPM is a header plus raw RGB so there is **no channel-order ambiguity**, and
the magic cells make the read *self-checking* - a channel swap, a scaled bar or a torn paint is
reported as a bad capture rather than decoded into plausible numbers. The affine convention
(`value = raw * scale + offset`; `x`/`y` biased by +17067 yd, `z` by +2000 at 0.1 yd) lives in
`read-state.py`'s `FIELDS`, which is the spec the Lua encoder mirrors; a field this client cannot
supply is written as **field id 0** and skipped, so the bar's geometry never depends on the client's
API surface. The crop has exactly one definition - `read-state.py`'s `BAR_BOX`, which `client.sh`
imports for its `grim -g` - so the Lua encoder, the capture box and the decoder cannot drift apart.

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

### The ready-popup driver (item 321)

`./client.sh <slice> queue-shot --role tank|healer|dps` is the reusable form of the throwaway
click/screenshot scripts the 2026-10-01 four-arm A/B needed: it queues the client's character in one
LFG role, waits for the server-side join and the `SMSG_LFG_PROPOSAL_UPDATE` line, then bursts three
frames 0.5 s apart starting 1.5 s after the proposal (keeping the last) and leaves the queue by
letting it expire (~40 s) or by clicking Leave Queue. The measured 1280x720 click coordinates are the
defaults, each overridable (`--type-xy`, `--dungeon-xy`, `--find-xy`, `--leave-xy`); the driver
re-selects the dungeon row before every join because a `/reload` sends an empty dungeon list even
though the dropdown still shows the old choice. `BotLfgMgr` fills the queue from the bot pool, so a
`bots=8` slice resolves the human's queue with no bot-side setup.

Two flags round it out, both from the same round's answers: `launch --no-harness` parks the
`WowTestHarness` overlay (a 1180x300 black box at TOOLTIP strata that otherwise sits over the Dungeon
Ready dialog - the reason round 1's shots were unusable), and `shot`/`record` warn when the frame came
from a harness-loaded client. `read --wait-for NAME=VALUE [--timeout S]` polls the pixel bar until a
field reaches a value (the ready popup's drawn role is the assertion: the client draws "Damage" while
the server sent tank/healer, so during a proposal `lfg_role_drawn` reads 3 while the server log shows
`roles: 2`/`roles: 4`).

### Traps (each cost a cycle to find)

The client-side traps that the skill owns - empty `Logs/*.log` as readiness evidence, `docker exec`
needing `-i`, the i386 loader, the non-relocatable prefix, the glibc floor, the launcher's consent
prompt, `enter-world`, the `WINEDLLOVERRIDES`/`DXVK_ENABLE_NVAPI` pinning - are in
`skill://wow-client-slice`. Two are not:

* **Never pipe into `head`/`grep -q` under `pipefail`** in this container's own scripts: SIGPIPE
  turns the pipeline into 141 and that killed the entrypoint once.
* **Rebuilding the client image is not automatic**: `stack.sh` builds it only when it is *missing*
  (`require_client_image`), so after editing `docker/Dockerfile.wowclient`/`client-entry.sh` run
  `docker build -f docker/Dockerfile.wowclient -t trinitycore/wowclient:local docker/` yourself
  (found when a slice ran a pre-`client-inputd` image and its `click` died on the missing
  `/state/input.fifo`).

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
| builder | one per stack, **stopped between cycles** (so ~0 CPU/RAM while idle) and counted in `JOBS` only while a build is running: `28 / builds in flight`, floor 8 |
| ccache | shared across slices on purpose (ccache 4.x tolerates concurrent writers), so a new slice's first build starts warm |
| db binlog | **off** (`--skip-log-bin`, 2026-10-01) and absent from the template: MySQL 8 enables `log_bin` + `sync_binlog=1` by default, which cost a slice 698 µs per commit against 46 µs without it and materialized ~1.17× its write payload as new extents; `stack.sh template` prunes the live datadir's ~2.9 GB of them from every snapshot (`docs/history/slice-dev-speed-2026-10-01.md`) |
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
* **A slice's worldserver reads the *slice's* `tree/sql/`** (`${STACK_DIR}/tree/sql` mounted at
  `/home/circleci/project/sql:ro`), so the auto-updater applies the migrations the slice authors and
  `--sql` / `sqlOnly=true` is just a restart — nothing is copied (2026-10-01; before that the line
  named the *live* tree, `sqlOnly` always died on `mounted volume is marked read-only`, and a slice
  had to hand-apply its migration). `dev-loop.sh`'s preflight compares the mount's source with the
  loop's own tree, so a stack created before the change is refused rather than deployed into.
* **Each slice gets its own builder container** (`wow-<name>-builder`) with the worktree's git dir
  mounted read-only, so the binary it deploys is stamped with the slice's branch and dirty state.
  Its cmake build directory is the stack's own `build/` (a host directory, so it leaves with the
  stack); `./stack.sh rm` removes the container with the stack directory, and the shared ccache
  survives. **The builder is stopped between cycles** (2026-10-01; its normal state, and what the
  `--status` line has always claimed) - `ensure_builder` starts it again in ~0.5 s. Before that it
  stayed up forever, and since `JOBS` was `28 / (running builders)` with a floor of 8, four idle
  leftovers (or one per concurrent slice) pinned every other build to 8 jobs on a 32-thread host.
  The divisor now counts **builds in flight**: `build` writes `$BUILD/.dev-loop-building` (epoch + pid)
  while `cmake --build` runs, and a marker whose pid is gone is ignored.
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

## The `wow_slice` agent contract lives in `AGENTS.md`

The contract is [`AGENTS.md`](../AGENTS.md) — *Slice layout*, *Safety contract* (items 3 and 6), *Work
routing* — and the pre-compaction bytes it replaced are kept verbatim in
[`docs/history/agents-verbatim-2026-09-30.md`](history/agents-verbatim-2026-09-30.md) (lines 293-446,
plus the two same-day path moves). This file carried a third, 165-line copy (extracted here 2026-09-30);
it was removed so each rule has one owner — `AGENTS.md` for the contract, `docs/history/` for its
verbatim early wording, `.omp/tools/*` for each tool's own report. Four details that existed only in
that copy are kept here (two more — the `modelRoles`/tool pointer and the slice `Bot.*` key rule — sit
in *Handing a slice to the `wow_slice` agent* above):

* **`rm` also reaps the slice's stray processes** — reader-shaped commands (`tail`/`grep`/`watch`/`docker logs`/…)
  whose working directory is inside the slice, which otherwise survive the teardown holding a handle on a
  live log (2026-09-29: two from `slice-dungeonend`, PPID 1, cwd a deleted directory, still up hours
  later). It leaves anything that is not a reader alone, so a shell parked in the directory is safe.
  `list` counts a slice dir without `.env` as *unregistered* rather than as inventory, `rm --all` walks
  every registered one, and the live stack, `wowmidnight-builder` and any slice in flight are the only
  things `docker ps` should show besides BuildKit. The reap is not optional: 2026-09-29 found four
  orphaned slices up for 3-16 h with `stacks/` at 303 GB.
* **The promotion conf-key scan's vocabulary** is the branch's *own* `worldserver.conf.dist` — a dotted
  literal is a config key when the dist documents it, or when it is in our `Bot.*` namespace — which is
  what keeps logger names, DB2 filenames and DLLs out without a caller allow-list, and what lets a core
  key a `Bot.*`-scoped sweep could not see through (`Death.DungeonReviveAtEntrance`, patch 0214; its
  default resolves against the same dist, and a default that is a C++ symbol is reported as unresolved
  rather than as a value to paste). **Known blind spot, measured 2026-09-30:** both passes pattern-match
  a *call* carrying a quoted literal, so a key read from a **config table** (`.Name = "…"sv` in an array,
  as in `World.cpp:620-621`) is invisible to both — `ExtendedAccountNameLengthLimit` is the example
  (upstream's, documented at `worldserver.conf.dist:634-638`, its per-read WARN showing up in a boot the
  scan calls `missing: none`). Widening the scan to the table style is the durable fix; until then a boot
  WARN is the only oracle for that class.
* **The runtime cap is a config value, not a convention** — `task.maxRuntimeMs` = 3000000 in
  `.omp/config.yml` (the 50-minute hard kill of `AGENTS.md` *Safety contract* 6): the agent stops
  mid-sentence, so commit early and often. A brief that needs a full dungeon run is timeboxed and its
  unfinished half handed over as a named follow-up (2026-09-29: `DungeonEnd` was killed after
  committing 205/210 but before a run completed; a continuation resumed it on the *running* stack —
  `wow_stack op=status`, never `op=new` — with its findings carried in the brief).
* **A fresh slice's cloned `characters` DB carries the compiled guides, and `stack.sh new` refreshes
  them *before* the slice's first boot** (roadmap item 238; the ordering changed 2026-09-30). It dumps
  `bot_dungeon_guide`, `bot_guide_map`, `bot_guide_next` and `bot_guide_step` from the live
  `wowmidnight-db` into the slice as soon as the DB is healthy, so `BotGuideMgr` reads them in the
  single boot that follows. It used to run *after* the first boot plus a restart, because the guide
  tables "do not exist in the DB template at all" and an import before the boot failed with
  `ERROR 1146 Table 'characters.bot_dungeon_guide' doesn't exist` (measured 2026-09-29, slice
  `entrance242`, where only a hand run after the boot worked). That premise is now false: the template
  is a reflink snapshot of the live datadir, it carries all five `bot_guide_*` tables, and their `.ibd`
  files are **byte-identical to the live DB's** (verified 2026-09-30: `bot_guide_step` 83,886,080 B
  md5 `f85a6096cc09`, `bot_dungeon_guide` `d1f337b08b89`, `bot_guide_map` `6b8b6549b292`,
  `bot_guide_next` `1717534edfbe`, `bot_guide_class` `84a7c6dc1818`) — so the import is a refresh of
  rows that already exist, not a schema-creating migration, and the slice boots once (measured:
  `./stack.sh new` **31.8 s → 19.0 s**). `import_slice_data` still prints its `WARNING:` line (and the
  run then uses the proximity pack finder) when the template really has no `bot_guide_*` table, which is
  what it did before, minus the second boot.
  Confirm on the slice's first boot with `Bot guide content levels: 808 guide(s) resolved from 32262
  step row(s)` (2026-09-30, slice `slice-gatecheck`); if the import failed, the recipe that repairs it by
  hand is `docker exec wowmidnight-db mysqldump -uroot -ptrinitycore --no-create-info --insert-ignore
  --single-transaction characters bot_dungeon_guide bot_guide_map bot_guide_next bot_guide_step |
  docker exec -i <slice-db> mysql -uroot -ptrinitycore characters`, then a worldserver restart so
  `BotGuideMgr::Load` reads them. The guides are what the *live* DB — not the framework branch — carries:
  before the import existed, a fresh slice booted `549 step(s)` and `0 dungeon guide(s)` until
  `tools/guide-compiler/import-routes.sh` (172,510 `bot_guide_step` rows, 289 `bot_dungeon_guide` rows
  over 198 maps) was run against the *slice's* DB (2026-09-29). Without them a run silently uses the
  proximity pack finder and is not the live stack's behaviour.
  `./stack.sh template` is what refreshes the snapshot; the guides move with the rest of the DB.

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
* **The `.omp` adapters**: `wow_framework`'s `integration` (`report|check|integrate`) and `promotion`
  (`report|check|promote`) ops keep their ops and gain one optional `diagnostics: boolean`
  parameter (concise by default, full scan when set); the mutation still goes through
  `framework/work.sh`. `wow_stack`, `wow_client` and `wow_framework`'s `prune` op are unchanged in surface and
  address active slices under `stacks/active/<name>/`.
