# Per-slice stacks (`stack.sh`) — parallel work without shared-resource queues

Read this before running anything on a slice.

## Layout

```
stacks/
  active/<name>/             # a live slice: tree/ (worktree), mysql/, logs/, configs/, client-evidence/
  db-template/               # the DB snapshot every slice clones   (./stack.sh template)
  client-template/           # the client + Wine prefix snapshot    (./stack.sh template --with-client)
  compose.slice.yml          # the portless compose file
```

Only `stacks/active/` is a stack inventory: `stack.sh list|rm` and the orphan sweeps are confined to
it, so the templates are structurally unreachable rather than name-pattern protected.

### The runtime trees are symlinks out of the checkout

The runtime data - `client/`, `stacks/client-template/`, `data/`, `mysql/`, `tdb/`, `logs/`,
`stacks/{active,db-template}` - lives in `../wowmidnight-runtime/` (the same filesystem), and each
checkout name is an **absolute symlink** into it, so a copy of the checkout carries links instead of
the trees:

```
$RUNTIME_ROOT/{client,data,mysql,tdb,logs,stacks/...}  # the real trees
<checkout>/{client,data,mysql,tdb,logs,stacks/active,...}  # absolute symlinks
```

`stacks/*.yml`, `stacks/README.md` and `initdb/` stay in the checkout; everything generated, large or third-party lives under `$RUNTIME_ROOT`.

`./tools/stack/runtime-relocate.sh --check|--apply|--undo` moves them and reverses it (it refuses to run
while a stack is up, and asserts that every move kept the moved tree's **own** inode). Three rules for
anything that touches these names:

* **Reading or writing *through* the checkout path is always right** - the shell, `docker`,
  `docker compose` and a helper container all follow the link. A *running* container keeps its bind mount
  across `--apply`/`--undo`, because a mount holds the inode and not the name; the next container create
  resolves the link, so **no restart is needed**.
* **Replacing a whole tree must target the real path** - `runtime_dir` in
  [`tools/stack/runtime-trees.sh`](../tools/stack/runtime-trees.sh) - never the checkout path:
  replacing that replaces the *link*, and the name then holds a fresh empty directory. `stack.sh` and
  `update-tdb.sh` do this; anything new must too.
* **A copy whose source is one of these names must dereference it** - `cp -RH --preserve=all
  --reflink=always`, never `cp -a` (trap `symlink-copy-H`).

**A reaped stack leaves no log archive**: `stack.sh rm` takes the slice's `logs/` and
`client-evidence/` with it, so **write the evidence you want to keep into the slice's committed branch
or the run's report before the reap.**

### What lives where

| kind | home |
|---|---|
| code, configs, instructions, curated references (`docs/reference/*.md`), committed evidence sets (`docs/evidence/<set>/`, no file over 1 MiB) | the checkout (git) |
| raw evidence windows: logs, telemetry databases, frames, videos, core dumps | `$RUNTIME_ROOT/evidence/<set>/`, cited by the set's `RAW-WINDOWS.md` (path + md5) |
| saved web pages, retail videos, third-party source trees | `$RUNTIME_ROOT/reference/{pages,media,cores}/` |
| research runs, tool caches | `$RUNTIME_ROOT/research/`, `$RUNTIME_ROOT/cache/` |
| benchmarks and probes | `$RUNTIME_ROOT/bench/<name>/` |

Evidence sets and raw windows: the tree's rule is
[`trinitycore/docs/evidence/README.md`](../trinitycore/docs/evidence/README.md); the root repo's exception is
[`docs/evidence/README.md`](evidence/README.md). `tools/evidence/evidence prune` removes a set's raw windows once its item is verified or
closed and the retention window has passed. A telemetry database is archived once, as the run's final copy, compressed
(`<name>.sqlite.zst`); `telemetry` reads it directly. A recorded video is kept until `tools/youtube-upload` records its upload.
An old `stacks/evidence-archive-…` citation resolves with `tools/evidence/evidence resolve`.

## Topology

| | **live stack** (`docker-compose.yml`, project `wowmidnight`) | **slice stack** (`stacks/active/<name>/`) |
|---|---|---|
| purpose | the only stack the **human's own game client** connects to; the human plays/verifies here | one per slice/agent: build, run, verify, throw away |
| ports | **published** (1119, 8181, 8185, 8086, 3307) | **none** (`ports: !reset []`) — any number coexist |
| updated by | the merge queue's promote (`tools/roadmap/roadmap queue add N`): rebuild the image from the branch tip and re-stand it | `./dev-loop.sh --stack <name>` while the slice is in flight |
| code | `trinitycore/` on the `bots` branch | its own `git worktree` (`stacks/active/<name>/tree`) on branch `slice/<name>` |
| DB | `./mysql/` | `stacks/active/<name>/mysql/` — a **btrfs reflink clone** of `stacks/db-template/mysql` (instant, ~0 new bytes) |
| bots | the full pool (`tools/bot-config/wow-bot-config show Bot.AutoLogin.Min`) | a count, not a choice — `--bots N` (default 2) sets Min *and* Max; the pool keeps the first `min(Max, enabled roster entries)` enabled bots online **in guid order**, and the clone's roster is the live one, so *which* bots come up is the roster's lowest guids. Named bots: `./stack.sh party` |
| logs | `logs/worldserver/Server.log` | `stacks/active/<name>/logs/worldserver/Server.log` |
| shared read-only | — | `data/` (30 GB of mmaps/maps), `local_sql_fixes/`, `tdb/` |

Integration stays **serial** (the framework is a linear sequence of commits); only *implementation* is
parallel. Landing belongs to the merge queue (`tools/roadmap/roadmap queue add N`, run by the reviewing
session after the user's approval — [`operations.md`](operations.md), *Landing through the queue*): it
replays the approved slice branch onto `bots` and promotes the batch.

```
slice worktrees  ──queue: integrate──▶  bots  ──queue: one build + promote──▶  rebuilt image, re-stood live stack
```

## Commands

`./stack.sh --help` is the enumeration; the common loop:

```bash
./stack.sh new slice-foo --bots 2   # worktree + branch slice/slice-foo + reflinked DB + stack up
./stack.sh new slice-foo --bots 2 --no-wait            # …without waiting for the worldserver's
                                    # first boot: the next `dev-loop --stack` boot is the gate
                                    # (saves ~12 s; the DB gate and the guide checksum still run)
./stack.sh new slice-foo --with-client --launch        # …and drive its client to the character
                                    # list in the same call (one call instead of two)
./stack.sh new slice-bar --from slice/slice-foo        # base the NEW branch slice/slice-bar on an
                                    # existing one (a WIP tip).  `--branch B` *names* the branch and
                                    # is not "base on B"; `--from` is the base. An
                                    # existing branch of that name with work not yet in `bots` is
                                    # REUSED (the leftover a reaped slice leaves) - `--fresh` to
                                    # refuse instead; a branch already in `bots` is recreated fresh
                                    # (except while a landing holds the landing lock: then `new` stops
                                    # and names the holder). Without `--from`, a new branch starts from
                                    # `refs/promoted/bots`, the last promoted revision of `bots` (the
                                    # `bots` tip while none is recorded).
./dev-loop.sh --stack slice-foo     # build THAT tree, deploy into THAT container, restart it
./stack.sh status slice-foo         # worktree branch/rev, containers, binary, bots online
./stack.sh logs slice-foo           # tail stacks/active/slice-foo/logs/worldserver/Server.log
./stack.sh db slice-foo "SELECT ..." # mysql inside the stack
./stack.sh bots slice-foo           # online bots + their route cursors
./stack.sh party slice-foo Tankname,Healname,Dpsa,Dpsb,Dpsc
                                    # stage exactly those bots online: roster rows disabled, exactly
                                    # those enabled (unknown names refused), each bot's predicted
                                    # Dungeon Finder seat printed, then it waits until `.bots list`
                                    # shows exactly that set twice 40 s apart. Recipe and the rules
                                    # behind it: the wow-bot-commands skill, "Stage named bots"
./stack.sh stage slice-foo raid.stage   # stage the bots a stage file describes (docs/bot-stage-files.md):
                                    # copied to stacks/active/slice-foo/stage, run, summary printed;
                                    # `./stack.sh new slice-foo --stage raid.stage` stages at first boot
./stack.sh hold slice-foo "item N: <one line>"   # hand back: mark 'awaiting review' (stops the
                                    # session sweeps reaping it; ./stack.sh release slice-foo drops it)
./stack.sh down slice-foo           # remove the containers and the stack's network, keep the stack (datadir, configs, logs,
                                    # deploy dir); `up` recreates them
./stack.sh prune-networks           # list wow-* networks with no stack directory and no running container
                                    # (--remove deletes them)
./stack.sh rm slice-foo             # tear down: containers, datadir, worktree; branch kept
                                    # unless it is already an ancestor of bots (or `--drop-branch`).
                                    # The orchestrator's reap; a slice runs it only on "reap when done"
./stack.sh rm --stale 6             # every stack older than 6 h (the newest of its new/release/
                                    # worldserver-start stamps) - the leftovers of killed runs; one
                                    # whose run is alive, with bots online, or held is kept
```

`new` also **sweeps before it creates**: stacks older than `STACK_STALE_HOURS` (3) are reaped first
(same live-run, bots-online and hold guards; `--no-sweep` opts out), so a stack leaked *inside* a session - the
case the session-start reaper cannot see - is gone before the next slice needs the host.

`./stack.sh list` prints each stack's **age** (the `new` stamp in its README), a **HOLD** column, flags
the ones older than `STALE_HOURS` (6 by default) and names any orphaned `wow-<slice>-builder`, so a
leftover is visible instead of silently holding a datadir, three containers and a builder. A **held** stack (`.hold` marker, written by `./stack.sh hold`) is listed as
`held (awaiting review)` with its reason: the sweeps skip it until its work has landed (the branch is in `refs/promoted/bots`; or the queue's latest row for the branch is `landed` and its commits are in `bots`; or its hold reason names `item N`, that item is `verified`, and the branch has at least one commit and all of its commits are in the promoted revision); while a landing holds the landing lock the sweeps skip every stack, and `rm` keeps a branch that is in `bots` unless given `--drop-branch` (once landed, the next
sweep reaps it, whatever its age); the merge queue, `framework squash` and `framework hold` reap the stack they are done with; otherwise only the orchestrator's `./stack.sh rm <name>` reaps it - `./stack.sh release <name>`
drops the hold without reaping.

**Auto-hold.** An agent that is killed at the cap or ends without a report still leaves its
stack held: `tools/stack/autohold --item N --transcript FILE` holds (`item N: auto-held at agent exit`) and
stops every stack the transcript's Bash calls created (`stack.sh new <name>`) that still exists and is not
already held. The SubagentStop hook `tools/hooks/subagent-autohold.sh` runs it for a `wow_slice` subagent. Test: `tools/stack/tests/autohold.sh`.

`new` closes with the two lines a caller actually needs (`stack '<name>' is up - containers: …` and
`next : edit <dir>/tree, …`) instead of a full `status` probe, and it checks the compiled guides before
the worldserver's first boot: the slice's guide tables (every table `tools/guide-compiler/import-routes.sh` loads, among them `bot_guide_step`,
`bot_guide_step_point`, `bot_guide_step_path`, `bot_guide_map`, `bot_guide_next`, `bot_guide_class`,
`bot_dungeon_guide`, `bot_instance_route` and `bot_condition`; `GUIDE_TABLES` in `stack.sh`) are compared with
the live DB's by `CHECKSUM TABLE` and the dump+import only runs when they differ. The import
**replaces** the slice's rows (DELETE + insert in one transaction), so a corrected map_id/area_id
reaches the slice.

`--no-wait` and `--launch` are the two trims for slice standup cost: a slice that is about to be
rebuilt should not pay the first boot, and a slice that needs a client should not need a second call
for it. `--launch` is explicit and requires `--with-client`; it always launches the slice's client in
that same call.

Driving the console (a slice or the live stack): `tools/observe/observe <slice> console '<line>'`; the
channel, its credentials and the stdin hazard are in [`operations.md`](operations.md), *GM / console*.
`./stack.sh console <slice>` with no line is the interactive attach.

## Subagent workflow (stand up → verify → tear down)

1. **Stand up.** `./stack.sh new slice-<task> --bots 2`. You get a worktree on
   `slice/slice-<task>`, a reflinked DB cloned from the same template the live stack uses (same
   schemas, same applied updates, same roster/characters, and the compiled guides - `new` compares them
   with the live DB by checksum and imports only if they drifted), and a portless stack already running.
   `--no-wait` skips the worldserver's first boot when the slice is about to be built anyway, and
   `--with-client --launch` reaches the client's character list in the same call (see *Commands*).
   The slice is isolated (nothing is shared with the live stack or any other slice), so staging a scenario
   is free - but stage it **through the server**: a stage file for the bots (`./stack.sh stage`, the `wow-bot-staging`
   skill), the GM commands the task lists, the client. The
   worldserver holds online characters in memory and is not synchronous with the DB, so a `characters`-DB
   write under a running worldserver never reaches the in-game character (and the next save overwrites it).
   The bot roster (`character_bot_roster.enabled`) is the exception: the pool re-reads it every 30 s, which
   is what `./stack.sh party` relies on.
2. **Change code, build, deploy.** Edit in `stacks/active/slice-<task>/tree`, then
   `./dev-loop.sh --stack slice-<task>` (incremental build of the changed TU, artifact deploy,
   container restart; `docs/build-tooling.md`). The worktree is a read-only mount for the builder, so
   the loop can never dirty your tree. `docker compose` is not involved and the image is never rebuilt.
3. **Monitor behaviour.** `./stack.sh logs slice-<task>` (or
   `tools/observe/observe slice-<task> logs --grep '<pattern>'`; bot lines: `--log Bots.log --since-boot`,
   which spans its size-rotated copies), the client's packets with `./stack.sh opcode-trace
   slice-<task> on` + `observe slice-<task> opcodes` (docs/operations.md), `./stack.sh bots`, and
   `./stack.sh db` for `characters.*`. Each stack's `worldserver --version` banner identifies the
   binary it is running — check it when evidence must map to a commit.
4. **Verify, then put the evidence in the report** (verbatim log lines + the exact command).
5. **Commit in the worktree** (`git -C stacks/active/slice-<task>/tree add -A && git -C ... commit`) so the
   slice exists as a branch, then **hand the stack back**: `./stack.sh hold slice-<task> "item N: <one line>"`
   and `./stack.sh down slice-<task>`. The hold marks it `awaiting review` and stops the session sweeps
   reaping it; the orchestrator reviews and puts it to the user; on their approval the merge queue replays the
   branch with the stack still held (the guard accepts a named branch whose stack is held, stopped and
   clean), and the queue reaps the landed slice's stack when it is stopped and its tree is clean at the landed commit. Run `rm` yourself
   **only when the task says "reap when done"**. The branch survives (it is not yet an ancestor of
   `bots`) and the datadir/worktree/containers are gone on the reap.
6. **Landing is the merge queue's** (`tools/roadmap/roadmap queue add N`, [`operations.md`](operations.md)):
   it replays the branch onto `bots` and promotes the batch, so the **live** stack (the only
   port-publishing one) runs the committed branch. A slice never integrates or promotes itself.

### Handing a slice to the `wow_slice` agent

The project `wow_slice` agent (`.claude/agents/wow_slice.md`) encodes this workflow.

### A branch that must not be integrated goes to `hold/*`

An integration with no named branch replays **every ready `slice/*` branch**, so a branch whose work an
item deliberately left OUT of `bots` is **renamed out of `slice/*` into `hold/<name>`** with
`tools/framework/framework hold <slice> --item N`.  The
classifier still lists it (it is work someone chose not to ship), but it is never in the ready set, `prune`
deletes it only once the item its name carries is `verified` or `closed` (a stale or un-landed `slice/*` branch of
such an item is released the same way; a branch checked out in a worktree, owned by a running stack, waiting in the
merge queue, written within the last hour, or whose item cannot be read is kept), and only an explicit `--branches hold/<name>` replays it - which warns, because the
item's own record says the patch was declined.

**A slice whose commit was already replayed cannot be re-integrated**: a replay produces a new sha, so
the branch commit never becomes an ancestor of `bots`, and a second replay conflicts with its own
content (`AA`, then *nothing to commit*). The oracle is content equality — `git -C trinitycore diff
--stat bots slice/x -- <the files the slice touches>` shows only later work — and the slice is then
integrated.

`framework/work.sh hygiene` (the `slice-hygiene` block of `tools/status/status`) prunes first, except
during a landing, and prints what is left:

    slices   : 5 (1 ready, 1 stale, 1 in flight, 1 integrated, 1 held (1 for open items, 0 for finished items))
    attention: 1 ready branch(es) not integrated; 1 stale branch(es) hold un-landed commits - the branch is
               the only copy (slice/stale-unlanded) - decide each: land it or `framework hold` it

A **stale** branch is one cut before a rebase of `bots` onto upstream: `git cherry -v bots <branch>` marks
some of its commits `+` and some `-`, so a replay of `git rev-list bots..<branch>` would re-apply the whole
old lineage.
`prune` reclaims the ones whose own commits are already in `bots` by subject; the ones it *keeps* are work
whose only copy is that branch, which is why the `attention:` line names them. `prune` moves a branch the merge queue landed, one that was squashed or merged into another
branch, or one idle for 24 h, to `refs/archive/<date>/`, and deletes the archive after 30 days.  Fix one **from a
throwaway worktree** (never in `trinitycore/`, which is the live surface): `git rebase --onto bots <parent of the
branch's own first commit> <branch>`, or cherry-pick the `+` commits onto a branch off `bots`.

## Client slice: a headless game client inside the stack

`./stack.sh new <name> --with-client` adds a **real game client** to a slice: a container that
renders the 12.1.0 client into a compositor of its own - a container-local, **X-free**, headless
Wayland compositor (no window anywhere; the agent's eyes are `grim`/`wf-recorder`) - on the shared
GPU, and joins the slice's own docker network, so an agent can drive the *client* side of a bug.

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
namespace - with the worldserver as owner, every joiner would be stranded in the old one after each
`./dev-loop.sh --stack` run (the client sees `1119 CLOSED` and sits at its login form).
Everything therefore reads like the live stack: `127.0.0.1` is the whole slice from inside any of
them.

| knob | value | who reads it |
|---|---|---|
| client `SET portal` in `_retail_/WTF/Config.wtf` | `127.0.0.1` (bnet port is always 1119) | the battle.net client |
| `LoginREST.ExternalAddress` / `LocalAddress` in the slice's `bnetserver.conf` | `127.0.0.1` | the URL the bnetserver hands the client (`http://127.0.0.1:8181/bnetserver/login/`) |
| `auth.realmlist.address` / `port` in the slice's own auth DB | `127.0.0.1` / `8185` | the world session (`SMSG_CONNECT_TO`) |

**Why the *literal* 127.0.0.1 and not a container name:** the battle.net port is TLS with the
dev-wildcard certificate, and a hostname portal makes the client send SNI and drop the handshake
(`Fatal error while logging in result="1016"` in `Logs/Aurora.log`, `SSL Handshake failed stream
truncated` in the bnetserver's log). The live stack's own `Config.wtf` says `SET portal "127.0.0.1"`
for the same reason.

A `--with-client` slice therefore also runs its **bnetserver** (`COMPOSE_PROFILES=bnetserver,client`),
and `stack.sh` writes all three values at creation (and after `--with-bnetserver` it re-reads the
realm row into a restarted bnetserver). To point the client at the **live** stack instead,
`./client.sh <slice> launch --portal 192.168.1.120`: the host's LAN address, an IP literal like every portal,
through which the container reaches the live stack's published ports over the docker bridge.

### Two display modes: `sway` (default) and `wayland` (opt-in)

The client has two display paths, and the slice's `.env` records which one it is on
(`CLIENT_DISPLAY_MODE`); `./client.sh <slice> display [sway|wayland]` prints or switches it.

* **`sway` (default; agent-only)** - `docker/client-entry.sh` starts a **container-local sway with
  `WLR_BACKENDS=headless` only**: no X server, no XWayland, no libinput backend, no seatd, no
  `/dev/input`, no uinput, and **no window anywhere** (no host Wayland socket is bound).  Wine
  renders through `winewayland.drv` into it; `grim`/`wf-recorder` capture it and `client-inputd` +
  `keyinject` inject the input, so the agent can both see and drive the client.  The game never sees a
  host socket, and it asks *nothing* of the host's input path (see `docs/client-input-isolation.md`).
* **`wayland` (opt-in per run; for a human)** - the client presents **straight into the host's own
  compositor** through that compositor's socket, bound into the slice's own runtime dir
  (`stacks/compose.client-wayland.yml`, `${CLIENT_WAYLAND_SOCKET}:/state/xdg/${WAYLAND_DISPLAY_NAME}`)
  with `CLIENT_WAYLAND=1`, so the entrypoint starts **no compositor at all**.  Wine's driver is pinned
  hard (`PROTON_ENABLE_WAYLAND=1`, `WINEDLLOVERRIDES=winex11.drv=d;…`, and `DISPLAY` never reaching
  wine - with `DISPLAY` set wine looks for an X server and the client dies windowless).  The win is
  latency and quality: the game's Vulkan swapchain (vkd3d-proton) becomes a real surface, with no
  compositor hop and nothing on the wire.

`wayland` is the human's mode, `sway` is the agent's.

**What `wayland` costs the agent.**  Wayland's security model gives a client no way to read another
surface or inject synthetic input, so `shot`/`record`/`read`/`screen`/`key`/`type`/`click`/`move`/
`button`/`evidence` **refuse with an explanation** (there is no container-local compositor to capture,
and the host's compositor would refuse a foreign client anyway).  The agent keeps the *state*: `launch` and `enter-world` (the client's sockets and
`characters.online`; `enter-world` waits for the human's own Enter World instead of pressing Return),
`status` (sockets), the servers' logs and DB, and the addon dump.  For the addon dump the agent asks
the human to type `/wth dump` then `/reload` in the client window, then waits for the SavedVariables
file - the "you observe while I drive" contract.  To get pixels back, `./client.sh <slice> display
sway`.

`CLIENT_DISPLAY_MODE` is the ONE record of the mode: `tools/stack/lib.sh:compose_files` reads it, so
every compose call for that slice (`./client.sh ... display`, `stack.sh up`/`down`/`restart`) carries
the same override files and a plain `stack.sh up` cannot silently recreate the client back into
`sway`.  (`dev-loop.sh --stack` restarts the worldserver with `docker restart`, not compose, so it
never touches the client container.)  `stack.sh --with-client` needs nothing from the host and takes
no display flag.

### The human-driven loop (what `wayland` is for)

`wayland` exists so a **client-side scenario can be tested inside a slice with no integration or
promotion gate**: the human drives and reports, the agent reads the slice's server log and DB, and
only a *proven* scenario is promoted - the case for a UI action a headless client cannot perform.

The division of labour is strict:

* **only the slice's own agent** writes the slice tree and runs its build/restart
  (`./dev-loop.sh --stack <slice>` rebuilds and restarts the worldserver) - no other worktree touches
  it;
* **the human is at the keyboard of the `wayland`-mode client**, driving the UI and reporting what
  they see.

A worldserver restart drops the client's connection, so after a code deploy the human re-logs in
(~15 s).  **Staging through the server needs no restart at all** (GM commands, `.bots`; a `characters`-DB
write does not reach an online character, see *Subagent workflow*), which is the fast iteration path for
these scenarios.  On the client side an addon change
is a `/reload`, and UI evidence while the human drives comes from them typing `/wth dump` while the
agent waits for the SavedVariables file (the human-in-the-loop dump above).

`sway` stays the mode for **agent-driven pixel work** (`shot`/`record`); `wayland` is for the human's
eyes.

`record start` / `record stop` / `record status` capture the client display with `wf-recorder` on the
GPU's nvenc encoder (`--codec h264|hevc|av1`, 60 fps by default, 12M up to 1080p and 45M above;
`--encoder software` or a container without nvenc uses libx264, far below real time at 1080p and
above).  The capture is a mkv while it runs - a mkv stays playable if the recorder is killed - and
`stop` remuxes it to an mp4 and keeps both in the evidence directory; `record clip --seconds N` is
the fixed-length libx264 clip.  The client renders at the config's `maxFPS`: `CLIENT_MAXFPS`
(default 30, set beside `CLIENT_RESOLUTION` when the stack is created) writes `maxFPS` and `maxFPSBk`,
so a 60 fps recording needs `CLIENT_MAXFPS=60`.  A recording of a run or a boss is a take:
`tools/take/take run <take file>` (the `wow-client-recording` skill), which drives these verbs.

#### Container-local, headless, X-free

Wine renders through `winewayland.drv` into that compositor; there is **no X server anywhere**. The
container runs as **root** (the compositor's runtime dir and the prefix/state are root-owned) and the
game is dropped back to `CLIENT_UID` by `client.sh launch` via `setpriv`, because the Wine prefix
belongs to that uid. The mechanism — the GPU/GBM requirement, the `client-inputd` seat, and why the
compositor's virtual keyboard is the key path — is [`docs/client-input-isolation.md`](client-input-isolation.md); the
commands are in the `wow-client-slice` skill.

##### Input

| path | scope | verdict |
|---|---|---|
| `client-inputd` (one held `zwp_virtual_keyboard_v1` + one held `zwlr_virtual_pointer_v1`, real evdev/pc105 keymap) | the slice's compositor | holds the seat's keyboard **and pointer** capabilities - wine binds `wl_keyboard` to it and keeps it; **no kernel device, nothing reaches the host** |
| `keyinject` (per-invocation virtual keyboard) | the slice's compositor | correct keys for wine (`key`/`type`, `addon dump`, `enter-world`'s Return); needs the capability `client-inputd` holds |
| seat-cursor warp (`swaymsg seat - cursor set X Y`) + `client-inputd`'s `/state/input.fifo` | the slice's compositor | `click`/`move`/`button`: an absolute warp through sway's own IPC, the button over the fifo; wine adopts the warp even while it holds a `zwp_relative_pointer_v1` |
| `wtype` | the slice's compositor | reaches the compositor, wrong keys for wine (above) - do not use for the game |
| `wlrctl` | - | **not used**: a device per request cannot hold the capability wine binds against |

The pointer ops are `click <x> <y> [left|middle|right]`, `move <x> <y>` and
`button <left|middle|right> <press|release>` (trap `client-input-isolation`).

##### Traps

* `sway`'s IPC socket is per-process (`sway-ipc.<uid>.<pid>`): `client.sh` discovers it inside the
  container rather than passing a path.
* The compositor's socket files **outlive it**, so liveness is an IPC round-trip: `status` prints
  `compositor: alive|DEAD` with the cure, `launch` refuses a dead one, and `./client.sh <slice>
  restart` re-runs the entrypoint (trap `client-compositor-liveness`).

### Driving it: `./client.sh`

The ops are **the script's own table** - `./client.sh --help` prints it and
the `wow-client-slice` skill says how to use them - because a list copied into prose rots, falling
behind the dispatch arms with nothing failing. `CLIENT_OPS` is the one source: `--help` prints it, `--ops` prints it as JSON with the
client-action DSL's inventory attached.
`tools/client-testing/tests/selftest.sh` checks that table against the dispatch arms in both
directions; it runs in `./check.sh`.

**A `launch` replaces a client that is already running.** `launch` closes the launcher and the game
first, then starts its own, so a re-launch never leaves two clients (two windows on the human's
desktop in `wayland`).  It prints what it
closed (pids + argv) and what it is starting; `launch --keep-existing` is the explicit opt-out.
`close [--wait SECS]` is that same reap on its own (SIGTERM, a polled wait, SIGKILL after `--wait`,
default `5`; then the prefix's `wineserver`), and is a no-op with a message when nothing is running.
The detection is a **process-table** one - `pgrep -f "Wow\.exe|Burralis Game Launcher\.exe"` inside
the container, `ps`/`/proc` if the image ever loses `pgrep`, zombies skipped - so it is the same in
both display modes and never asks sway (whose socket file outlives a crashed compositor)
or the host's compositor.

**A container's client world presents only once**, so `launch` restarts the container when the
`client-world-used` marker is set or when it just reaped a client; `close` leaves the marker set
(trap `client-second-launch-dies`).

**The recorded client-action DSL** turns a hand-driven flow into a named, re-runnable
thing: `tools/client-testing/actions/*.txt` and `tests/*.test` hold one verb per line
(`launch`, `click`/`move`/`button`, `key`, `type`, `list-pick`, `read`/`wait-bar`/`wait-for`/`assert`,
`screen`/`wait-screen`/`assert-screen` (the captured frame's state: in-world / character-list /
login-glue / loading / unknown), `db`/`assert-db`/`wait-db`,
`server-log`/`assert-log`, `shot`/`record`, `spot`, `exec`, `sleep`, and
`action`/`test` composition - `client-actions --list` prints them all with their arguments),
`spots.txt`/`licence-rows.txt` the measured pixels and row indices, and `./client.sh <slice>
client-actions <name>` (one action) or `run-test <name>` (a whole flow; `--dry-run` prints the
commands with no stack) run them.  The numbers in those tables are **measurements with their
provenance in a `# reads:` header**, not guesses: a wrong one is fixed by re-measuring on a live
client, and an unrecorded coordinate raises rather than resolving to the screen's top edge.

Rules the recorded flows encode:

* Which login flow a client shows is a property of its **prefix**, so `enters-world` (the template's:
  character list only) and `first-login` (a fresh prefix's: licence picker + realm dialog) are
  separate tests; `screen-state.py` names both login screens (`login-glue`) from the frame (trap
  `client-glue-no-world-socket`).
* **A click is a request, not an action** — one in three-to-five is silently swallowed, so a test
  verifies the consequence (`assert-db`, a shot) instead of assuming it.
* **The login screens are drawn after `launch` returns**, so the row click lives in
  `character-pick-rayna` (a bound `sleep`, then the click twice) and its verdict is the server's
  (trap `client-launch-precedes-ui`).
* `db`/`assert-db` run in `characters` (a query that needs another schema says `USE world;`) and
  capture through `stack.sh db --batch` (trap `stack-db-no-schema-no-machine-output`).
* A character that was not seeded (`ui-seed`) draws its **"What's New" panel** on entering the world, over the mailbox pixel, so
  flows click `@news-close` first (harmless when no panel is drawn).
* **`client.sh down` is not the end of the session**: the worldserver writes its own logout save a few
  seconds later, *over* any setup SQL, so gate setup on `wait-db "SELECT online FROM characters WHERE
  guid=8" == 0 60`.
* **A click's consequence commits ~0.2 s later**, so gate on `wait-db ... > 0 30` before asserting
  the row.
Screenshots and clips land in `client-evidence/`, which goes with the stack on `stack.sh rm` (nothing is archived — copy out or commit what you must keep, see *Layout*); the 126 GB reflinked tree and
the prefix are deleted. The addon's on-screen readout (`/wth overlay`,
`Modules/Overlay.lua`) is in the same skill and in
`tools/client-testing/addons/WowTestHarness/README.md`.

### Cross-slice observer (attach/detach)

One cheap observer slice's client can play on **another** slice's worldserver:
`./client.sh <obs> attach <target> [--character NAME] [--account EMAIL:PASS] [--dry-run]`, then
`./client.sh <obs> launch --portal 127.0.0.1 --account obs@obs:obs` and `enter-world`; `detach` undoes it.
The recipe, automated in order: stop the
observer's own worldserver/bnetserver (they own 1119/8181/8185 in the observer db's netns, which every
slice service shares); join `wow-<obs>-db` to `wow-<target>_trinitycore`; run the `wow-<obs>-fwd` relay
sidecar (`tools/client/observer-relay.py`, 1119/8181/8185 to the target db's address); set the target's
`realmlist.localAddress='127.0.0.1'`; create the bnet account (`bnetaccount create`, reused when it
exists), move one character onto it (default: the first offline one of the target's own
`CLIENT_ACCOUNT_ID`) and fix `numchars`/`account_last_played_character`; point the observer's
`Config.wtf` `accountName` at it and drop `accountList`.
**The localAddress trap:** without that UPDATE bnetserver treats the relayed observer as a LAN peer and
hands out the realm's LAN address, so the client sticks at the realm list (WOW51900319).
The undo data is `stacks/active/<obs>/observer-attach.env`; **while it exists `status` and `enter-world`
poll the TARGET's db with the observer's game account**, not the observer's own. `detach` restores all of
it in reverse and restarts the observer's servers; the bnet account stays on the target. A target
worldserver restart drops both clients. `--dry-run` prints every docker command and SQL statement.

### Reading state out of the client: the encoded pixel bar

`./client.sh <slice> read` answers "what does the *client* think right now?" from pixels instead of
logs. `Modules/Screen.lua` paints a **static, one-row bar of 41 one-pixel textures at the window's
top-left corner**, each cell a `(R,G,B)` triple: three magic cells, version + field count, a rolling
sequence, a checksum, then one cell per field packed as `(value_hi, value_lo, field_id)`. The reader
crops only that box and decodes it:

    ./client.sh <slice> read                  # JSON: sequence, checksum_ok, and the 35 fields
    ./client.sh <slice> read --raw            # keep the PPM instead
    grim -g "$(python3 tools/client-testing/read-state.py --box)" -t ppm - \
        | python3 tools/client-testing/read-state.py     # the same loop by hand

The game draws its own mouse cursor into its surface and `grim` captures without the compositor cursor, so
a pointer parked over the bar (at 0,0 right after `launch`) covers the magic cells. When they are not
intact, `read` warps the seat pointer once to the client-area centre, re-captures and prints one info
line; a pointer that leaves the magic cells intact is never moved.

Why a bar and not a screenshot: `grim` copies 41x1 pixels (a region capture - no PNG encoder, no
`docker cp` of a frame), PPM is a header plus raw RGB so there is **no channel-order ambiguity**, and
the magic cells make the read *self-checking* - a channel swap, a scaled bar or a torn paint is
reported as a bad capture rather than decoded into plausible numbers. The affine convention
(`value = raw * scale + offset`; `x`/`y` biased by +17067 yd, `z` by +2000 at 0.1 yd) lives in
`read-state.py`'s `FIELDS`, which is the spec the Lua encoder mirrors; a field this client cannot
supply is written as **field id 0** and skipped, so the bar's geometry never depends on the client's
API surface. The crop has exactly one definition - `read-state.py`'s `BAR_BOX`, which `client.sh`
imports for its `grim -g` - so the Lua encoder, the capture box and the decoder cannot drift apart.
The bar also carries the **aiming** group (ids 25-30): the screen rect, `IsEnabled` and
mouse focus of the frame `/wth ui` selected, which is how a driver aims a click at a protected
control and knows in advance whether the click can do anything (the `wow-client-slice` skill).

Two properties the two halves must keep:
* **one cell = one screen pixel whatever the UI scale is** - the bar sets `ignoreParentScale` and a
  scale of 1; a scaled frame blends neighbouring cells, and the checksum is what catches the blend;
* the crop is a **constant**, and it is only the client area while the window is undecorated and
  exactly `$RES` at 0,0 - which is why `read` runs the same geometry gate `shot` does (the client side of that
  is `GxMaximize 1`).

The two halves are checked against **each other**, not just against themselves:
`python3 tools/client-testing/read-state.py --selftest` decodes the Python reference encoder's bars
*and* runs `encoder-selftest.lua` - the addon's own `Screen.lua` under a stubbed client API - so the
two `FIELDS` tables drifting apart fails the test instead of silently mis-decoding a capture (no
`lua5.1` on `PATH` is a printed notice, not a failure).

### The harness flags

Queueing through the client's own UI is a click flow: `key i` opens the Group Finder, then `./client.sh <slice> click
<x> <y>` clicks a dungeon row and the Find Group button (which emits `CMSG_DF_JOIN`); a queue that is not the UI under
test is one console line, `.bots lfg join <character> <dungeonId> [role]`. Locate the controls
first with the harness's `/wth queue` locator, which prints their names and screen-space rects/centres.
Two flags are useful: `launch
--no-harness` parks the `WowTestHarness` overlay (a 1180x300 black box at TOOLTIP strata that would
otherwise sit over the Dungeon Ready dialog), and `shot`/`record` warn when the frame came from a
harness-loaded client.  `read --wait-for NAME=VALUE [--timeout S]` polls the pixel bar until a field
reaches a value (e.g. the proposal's drawn role: the client draws "Damage" while the server sent
tank/healer, so during a proposal `lfg_role_drawn` reads 3 while the server log shows `roles:
2`/`roles: 4`).

### Reading the LFG popup role on the client

The popup line is `GetLFGProposal()`'s role, filled from the `Me` seat of `SMSG_LFG_PROPOSAL_UPDATE`; the
field is the client's `PLAYER_ROLE_*` **mask** (leader 0x01, tank 0x02, healer 0x04, damage 0x08), not a
role id.

1. `.bots dungeon plan` / `status` -> the finder's role and the byte sent (`lfg` logger:
   `SMSG_LFG_PROPOSAL_UPDATE[...] roles: finder 0x.., sent 0x..`).
2. `./client.sh <slice> launch && ./client.sh <slice> enter-world`.
3. Queue with the click flow above, or let a bot queue you.
4. `addon dump` -> `GetLFGProposal()`'s roles per member beside the **drawn** fontstring text; `shot` shows
   the popup. `/wth overlay` (`Modules/Overlay.lua`) shows the proposal tuple, every member's role string
   and the drawn label in one screenshot.
5. Compare queued role <-> packet byte <-> drawn string.

`tools/client-testing/addons/WowTestHarness/README.md` documents the dump's JSON schema.

### Traps

The client-side traps that the skill owns - empty `Logs/*.log` as readiness evidence, `docker exec`
needing `-i`, the i386 loader, the non-relocatable prefix, the glibc floor, the launcher's consent
prompt, `enter-world`, the `WINEDLLOVERRIDES`/`DXVK_ENABLE_NVAPI` pinning - are in
the `wow-client-slice` skill; the rest are in `tools/traps/traps list --anchor 'Client slice'`. One is
this container's own:

* **Never pipe into `head`/`grep -q` under `pipefail`** in this container's own scripts: SIGPIPE
  turns the pipeline into 141 and kills the entrypoint.

## Resource notes

| | cost |
|---|---|
| client image | ~1 GB |
| client per slice | 0 new bytes for the tree + prefix (reflinked), a few MB of new state |
| running client | ≈0.7 CPU, ~5 GB RAM, D3D12 swapchain on the GPU; frame rate pinned to the config's `maxFPS` (`CLIENT_MAXFPS`, default 30) |
| DB per stack | **1.5 GB of reflinked extents** (0 new bytes until a page is written) — `btrfs filesystem du stacks/active/<name>/mysql` shows it |
| `data/` | shared read-only (30 GB; nothing writes it at runtime) — `--clone-data` reflinks a private copy if a test needs one |
| memory | DB pool is `512M` per stack (the live one uses 4G) and the pool is 2–4 bots; four stacks ≈ one live stack's worth |
| builder | one per stack, **stopped between cycles** (so ~0 CPU/RAM while idle) and counted in `JOBS` only while a build is running: `28 / builds in flight`, floor 8 |
| ccache | shared across slices on purpose (ccache 4.x tolerates concurrent writers), so a new slice's first build starts warm |
| db binlog | **off** (`--skip-log-bin`) and absent from the template: MySQL 8 enables `log_bin` + `sync_binlog=1` by default, which cost 698 µs per commit against 46 µs without it and materialized ~1.17× its write payload as new extents; `stack.sh template` prunes the live datadir's ~2.9 GB of them from every snapshot |
| ports | none published — a slice stack is unreachable from outside the host; use `docker exec`/the console |

## Caveats

* **`stack.sh template` quiesces the live stack** (~20 s): it stops the live worldserver (and, with
  `--with-db-stop`, the live db) while reflink-cloning `./mysql`. Refresh the template whenever the
  slice needs a *newer* starting state (new roster, new applied updates); old templates still work,
  they are just older snapshots.
* **A slice stack does not need `bnetserver`**: bots log in server-side through `BotMgr` (no network
  handshake), and nothing else is reachable. `--with-bnetserver` exists for a test that needs the auth
  endpoint; without `--with-client` its `realmlist` row keeps the live stack's address (only
  `--with-client` repoints it to `127.0.0.1:8185`), which is fine because the ports are unpublished.
* **The reflinked DB starts as a copy of the live state, then diverges** — that is the point. If a
  slice's conclusion depends on the live DB, re-clone the template and re-run.
* **A slice's worldserver reads the *slice's* `tree/sql/`**, so `--sql` / `sqlOnly=true` is just a
  restart (trap `slice-own-tree-sql`).
* **Each slice gets its own builder container** (`wow-<name>-builder`) with the worktree's git dir
  mounted read-only, so the binary it deploys is stamped with the slice's branch and dirty state.
  Its cmake build directory is the stack's own `build/` (a host directory, so it leaves with the
  stack); `./stack.sh rm` removes the container with the stack directory, and the shared ccache
  survives. **The builder is stopped between cycles** (its normal state, and what the
  `--status` line claims) - `ensure_builder` starts it again in ~0.5 s. A builder left running would
  pin `JOBS` (`28 / divisor`, floor 8) low on a 32-thread host, so the divisor counts **builds in flight** (the build marker:
  [`build-tooling.md`](build-tooling.md)).
* **Chaining costs wall-clock and budget**: a slice chained behind another's build waits for it to
  land before it can edit. Use a slice stack whenever two or more slices can genuinely run in
  parallel, and keep the chain only for *integration*, which is serial by construction.
* **Integration requires the main worktree to be clean** and on `bots`; it cherry-picks slice
  commits in order, so a conflict stops it with instructions rather than half-integrating.
* **The live stack's binary can drift from the image** if someone ran `./dev-loop.sh` (no `--stack`)
  against it. `./stack.sh live` and `tools/framework/framework promotion check` print that drift explicitly;
  a promote fixes it.

## Slice details worth knowing

* **`rm` reaps the slice's stray reader processes** (`tail`/`grep`/`watch`/`docker logs` whose cwd is
  inside the slice), so a teardown does not leave a handle on a live log. `list` counts a dir without
  `.env` as *unregistered*, `rm --all` walks every registered one, and the reap is not optional
  (a leaked orphan holds a datadir and three containers indefinitely).
* **The promotion conf-key scan's vocabulary** is the branch's *own* `worldserver.conf.dist` (a dotted
  literal is a key when the dist documents it, or when it is in our `Bot.*` namespace). **Known blind
  spot:** a key read from a *config table* (`.Name = "…"sv` in an array) is invisible to both passes, so
  a boot `WARN` is the only oracle for that class.
* **No automatic stop of a run**: an Agent run ends when it reports or its session stops it. `stack.sh new`
  records the pid and start time of the Claude Code session it runs under in `<stack>/.run` (a background
  daemon or pty host above the session is skipped, never recorded), and the stale sweeps keep a stack while
  that session lives, except a held stack whose work has landed (its branch, or the item named in its hold reason through another branch), which is reaped regardless.
* **A fresh slice's cloned `characters` DB carries the compiled guides**, and `stack.sh new` refreshes
  them *before* the first boot (checksum-compared against the live DB), so the slice boots once.

## The workflow backend (`framework/work.sh` + `framework/lib/guards.mjs`)

The named surface is `tools/framework/framework integration|promotion` (`--item N` moves the landed items
through the roadmap's transit; `framework/work.sh integrate|promote` does not). Every gate in front of
`integrate` / `publish` / `promote`, and the whole `check` op, live in **one implementation**,
`framework/lib/guards.mjs`; `framework/work.sh` is the guard backend that runs it, and
`tools/framework/framework` drives `work.sh`, so both refuse exactly the same things. `work.sh`'s own
commands are in [`framework/README.md`](../framework/README.md).

## Stack networks

A stack's compose project network (`wow-<name>_trinitycore`) exists while the stack is up. `down` runs `compose
down`, which removes the containers and the network; `up` recreates them; `rm` also removes the network by name. A
stack gets its own /24 from `STACK_SUBNET_POOL` (default `10.200.0.0/14`, 1024 stacks) instead of a /16 from the
daemon's default pool, which holds about 31 networks: `new` records it as `STACK_SUBNET` in the stack's `.env` and
`stacks/compose.slice-net.yml` applies it. A stack with no `STACK_SUBNET` gets one at its next `up` while its
network does not exist; an existing network is never reconfigured. `prune-networks` lists the `wow-*` networks that
no stack directory owns and no running container uses; `--remove` deletes them.
