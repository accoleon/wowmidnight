# Per-slice stacks (`stack.sh`) — parallel work without shared-resource queues

Roadmap item 58. Read this before running anything on a slice. (Why a slice stack exists, the
`wow_slice` handoff narrative, the workflow-backend notes and the runtime-tree relocation rationale moved
2026-10-03 to
[`docs/history/dev-stacks-narrative-2026-10-03.md`](history/dev-stacks-narrative-2026-10-03.md).)

## Layout (2026-10-01 — the current paths)

```
stacks/
  active/<name>/             # a live slice: tree/ (worktree), mysql/, logs/, configs/, client-evidence/
  db-template/               # the DB snapshot every slice clones   (./stack.sh template)
  client-template/           # the client + Wine prefix snapshot    (./stack.sh template --with-client)
  compose.slice.yml          # the portless compose file
  evidence-archive-20260930/ # 23 curated raw windows — NOT a stack, never reaped
  evidence-archive-20261008/ # 117 raw windows moved out of the tree (item 302's rule) — NOT a stack
  evidence-archive-20261008-treedocs/ # the tree's own 226 windows (item 371) + item 373's strays — NOT a stack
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

Moved behind symlinks a copy of the checkout carries links instead of the trees; why that was forced
(the 165 GB `cp -a` and omp's `isolated: true` walk) is in
[`docs/history/dev-stacks-narrative-2026-10-03.md`](history/dev-stacks-narrative-2026-10-03.md).
`stacks/*.yml`, `stacks/README.md`, `stacks/evidence-archive-*/` and `initdb/` deliberately stay in the
checkout.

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
  --reflink=always`, never `cp -a`. This is not theoretical: the `-a` form fired during the move, made
  the slice's `mysql/` a second link to the **live** datadir and killed the live mysqld
  (`docs/traps.md`).

**A reaped stack leaves no log archive** (user, 2026-10-01). `stack.sh rm` used to `mv` the slice's
`logs/` (and its `client-evidence/`) to `stacks/<slice>-logs-<stamp>/` and keep it forever; that archive
is gone (the 232 directories, 17 GB and 87% of it capped `DBErrors.log` rotations are in
[`docs/history/dev-stacks-narrative-2026-10-03.md`](history/dev-stacks-narrative-2026-10-03.md)) and no
new one is created: **write the evidence you want to keep into the slice's committed branch or the
roadmap item, because the reap takes the logs.** A recipe citing `stacks/<slice>-logs-<stamp>/` is
therefore **pre-2026-10-01**: the measurement stands, its log source is gone (noted at the citation,
never falsified — the rule in [`docs/history/README.md`](history/README.md)).

Where in the commit matters, and it is the one place a slice can get it wrong (item 373, 2026-10-08): a
slice's worktree root **is** the release tree, so an evidence set is `docs/evidence/<set>/` *inside the
worktree* — never `trinitycore/docs/evidence/<set>/`, which lands a second `trinitycore/` directory
inside the tree. Raw `*.log`s and `*.png`s do not go in the tree at all: archive them under
`stacks/evidence-archive-<date>/docs/evidence/<set>/` and leave the set a `RAW-WINDOWS.md` citing path +
md5 ([`trinitycore/docs/evidence/README.md`](../trinitycore/docs/evidence/README.md) is the rule;
`work.sh integrate` refuses a landing that adds a window at any depth or a top-level tree entry — traps
`evidence-raw-window-R`, `evidence-tree-top-R`).

The one `stacks/evidence-archive-20260930/` set is kept: it is 23 files / 8 MB, and eight committed
files under `trinitycore/docs/evidence/*/RAW-WINDOWS.md` cite it by exact path and sha256, so deleting
it would break the release tree's own evidence manifests (`docs/traps.md` records that this directory
survives `rm --all` by a predicate, not by name).

`stacks/evidence-archive-20261008/` is the second such set (117 files / 93 MB, the same predicate shape -
a bare `docs/` at its top level, so `rm --all` skips it).  It holds the raw windows that **thirteen
un-replayable slice branches** had kept as their only copy, harvested 2026-10-08: the six
`deadmines*` / `mouse-verify` branches (their conclusions integrated as `bots` `12cacb930347`, with the
`trinitycore/docs/evidence/*/RAW-WINDOWS.md` manifests committed alongside them) and the seven `347-*` /
`glue-cap` / `slice-screencap` ones (conclusions in this repo's `docs/evidence/`, same manifest
convention).  Those branch refs are deleted, so the archive is the only home of the raw windows - the
reason its top level must keep the no-`.env`/`configs`/`mysql` shape.

`stacks/evidence-archive-20261008-treedocs/` is the third (same bare-`docs/` predicate shape). It was
opened by item 371 for the 226 windows / 183 MB the TREE's own `docs/evidence/` still carried, and item
373 added three more files on 2026-10-08: the two `*.log` of the MBI probe's artefacts and item 328's
367 KB addon dump, each cited from a `RAW-WINDOWS.md` in the set that owns it (the root repo's
`docs/evidence/mbai-h2h/` and `docs/evidence/simpcli-verify/`).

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
slice worktrees  ──framework/work.sh integrate──▶  bots  ──framework/work.sh publish──▶  bots.bundle  (runtime dir, item 721)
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
                                    # existing one (a WIP tip).  `--branch B` *names* the branch and
                                    # is not "base on B"; `--from` is the base. An
                                    # existing branch of that name with work not yet in `bots` is
                                    # REUSED (the leftover a reaped slice leaves) - `--fresh` to
                                    # refuse instead; a branch already in `bots` is recreated fresh.
./dev-loop.sh --stack slice-foo     # build THAT tree, deploy into THAT container, restart it
./stack.sh status slice-foo         # worktree branch/rev, containers, binary, bots online
./stack.sh logs slice-foo           # tail stacks/active/slice-foo/logs/worldserver/Server.log
./stack.sh db slice-foo "SELECT ..." # mysql inside the stack
./stack.sh bots slice-foo           # online bots + their route cursors
./stack.sh hold slice-foo "item N: <one line>"   # hand back: mark 'awaiting review' (stops the
                                    # session sweeps reaping it; ./stack.sh release slice-foo drops it)
./stack.sh down slice-foo           # stop the containers without destroying the stack
./stack.sh rm slice-foo             # tear down: containers, datadir, worktree; branch kept
                                    # unless it is already an ancestor of bots (or `--drop-branch`).
                                    # The orchestrator's reap; a slice runs it only on "reap when done"
./stack.sh rm --stale 6             # every stack whose `new` stamp is older than 6 h - the leftovers
                                    # of killed runs; one whose run is alive, with bots online, or held is kept
```

`new` also **sweeps before it creates**: stacks older than `STACK_STALE_HOURS` (3) are reaped first
(same live-run, bots-online and hold guards; `--no-sweep` opts out), so a stack leaked *inside* a session - the
case the session-start reaper cannot see - is gone before the next slice needs the host.

`./stack.sh list` prints each stack's **age** (the `new` stamp in its README), a **HOLD** column, flags
the ones older than `STALE_HOURS` (6 by default) and names any orphaned `wow-<slice>-builder`, so a
leftover is visible instead of silently holding a datadir, three containers and a builder - **32% of the
slices created on 2026-09-29..10-01 were never reaped** (37 of 117, six of them by agents the
then 50-minute cap killed). A **held** stack (`.hold` marker, written by `./stack.sh hold`) is listed as
`held (awaiting review)` with its reason: the sweeps skip it, and only the orchestrator's
`./stack.sh rm <name>` reaps it - `./stack.sh release <name>` drops the hold without reaping.

**Auto-hold (item 432).** An agent that is killed at the cap or ends without a hand-back still leaves its
stack held: `tools/stack/autohold --item N --transcript FILE` holds (`item N: auto-held at agent exit`) and
stops every stack the transcript's Bash calls created (`stack.sh new <name>`) that still exists and is not
already held. `tools/delegate/delegate --item N` runs it after the pi child ends; the SubagentStop hook
`tools/hooks/subagent-autohold.sh` runs it for a `wow_slice` Claude subagent. Test: `tools/stack/tests/autohold.sh`.

`new` closes with the two lines a caller actually needs (`stack '<name>' is up - containers: …` and
`next : edit <dir>/tree, …`) instead of a full `status` probe, and it checks the compiled guides before
the worldserver's first boot: the slice's seven guide tables (the six `bot_guide_*` / `bot_dungeon_guide`
tables, `bot_guide_step_condition` included, and roadmap item 49's `bot_instance_route`) are compared with
the live DB's by `CHECKSUM TABLE` (0.23 s, exact) and the dump+import only runs when they differ. The
import **replaces** the slice's rows (DELETE + insert in one transaction): the `--insert-ignore` merge it
used to do kept the template's stale rows, so item 505's map_id/area_id never reached a slice (item 527).

`--no-wait` and `--launch` are the two trims the 2026-10-01 screenshot A/B's round asked for
([`docs/history/client-shot-speed-2026-10-01.md`](history/client-shot-speed-2026-10-01.md), roadmap item
322): of that run's 79 minutes, standup was 4.4 min per four arms - `new` ~17 s (12 s of it the boot
gate), `op=build` ~27 s (12 s of it another boot), `client.sh launch` ~21 s - so a slice that is about
to be rebuilt should not pay the first boot, and a slice that needs a client should not need a second
call for it. `--launch` is explicit and requires `--with-client`; it always launches the slice's
client in that same call.

Driving the console (a slice or the live stack, a different container): `tools/observe/observe <slice>
console '<line>'` sends one line through the worldserver's Remote Access listener (`docker exec -i`,
a separate process, so the server's stdin is never touched) and returns when the prompt comes back
(item 431). The credentials are `WOW_RA_USER`/`WOW_RA_PASS` or the git-ignored file
`tools/observe/ra-credentials` writes; the old `printf 'bots list\n' | timeout 20 script -qec
"docker attach wow-slice-foo-worldserver" /dev/null` idiom is gone - a closed pipe sent a ^D and
halted the server. `./stack.sh console <slice>` with no line is the interactive attach.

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
   `tools/observe/observe slice-<task> logs --grep '<pattern>'`; bot lines: `--log Bots.log --since-boot`,
   which spans its size-rotated copies, item 665), `./stack.sh bots`, and
   `./stack.sh db` for `characters.*`. Each stack's `worldserver --version` banner identifies the
   binary it is running — check it when evidence must map to a commit.
4. **Verify, then record the evidence** in the roadmap item the way the live-stack work does
   (verbatim log lines + the exact command).
5. **Commit in the worktree** (`git -C stacks/active/slice-<task>/tree add -A && git -C ... commit`) so the
   slice exists as a branch, then **hand the stack back**: `./stack.sh hold slice-<task> "item N: <one line>"`
   and `./stack.sh down slice-<task>`. The hold marks it `awaiting review` and stops the session sweeps
   reaping it; the orchestrator reviews and puts it to the user; on their approval the merge queue replays the
   branch with the stack still held (item 664: the guard accepts a named branch whose stack is held, stopped and
   clean), and the stale sweep reaps a held stack once its branch is in `bots` (or `./stack.sh rm slice-<task>`). Run `rm` yourself
   **only when the brief says "reap when done"**. The branch survives (it is not yet an ancestor of
   `bots`) and the datadir/worktree/containers are gone on the reap.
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

### Handing a slice to the `wow_slice` agent

The project `wow_slice` agent (`.omp/agents/wow_slice.md`) encodes this workflow. The handoff details —
the `effort` default, the two live-surface refusals, and the 2026-10-01 audit that shaped the prompt —
are in [`docs/history/dev-stacks-narrative-2026-10-03.md`](history/dev-stacks-narrative-2026-10-03.md).

### A branch that must not be integrated goes to `hold/*`

`framework/work.sh integrate` with no argument replays **every ready `slice/*` branch**, so a branch whose
work an item deliberately left OUT of `bots` must be **renamed out of `slice/*` into `hold/<name>`**.  The
classifier still lists it (it is work someone chose not to ship), but it is never in the ready set, `prune`
never deletes it, and only an explicit `--branches hold/<name>` replays it - which warns, because the
item's own record says the patch was declined.  The rule exists because item 236's closed LFG patch sat in
`slice/lfgpending236`, indistinguishable from ready work, where an unqualified `integrate` would have
re-landed it.

`framework/work.sh hygiene` (the `slice-hygiene` block of `tools/status/status`) prints the one line
that keeps this honest - item 370:

    slices   : 5 (1 ready, 1 stale, 1 in flight, 1 integrated, 1 held)
    attention: 1 ready branch(es) not integrated; 1 stale branch(es) hold un-landed commits - the branch is
               the only copy (slice/stale-unlanded) - land or prune them before the session ends

A **stale** branch is one cut before a rebase of `bots` onto upstream: `git cherry -v bots <branch>` marks
some of its commits `+` and some `-`, so a replay of `git rev-list bots..<branch>` would re-apply the whole
old lineage.  Measured 2026-10-08: **31 such branches** (340-410 already-present commits each) because
`work.sh rebase` ran three times inside four days (2026-10-03 09:59, 2026-10-04 11:15, 2026-10-06 01:03).
`prune` reclaims the ones whose own commits are already in `bots` by subject; the ones it *keeps* are work
whose only copy is that branch, which is why the `attention:` line names them.  Fix one with
`git -C trinitycore rebase --onto bots $(git -C trinitycore merge-base bots <branch>) <branch>` **from a
throwaway worktree** (never in `trinitycore/`, which is the live surface) - with the caveat that the
`--onto <merge-base>` form replays the whole range, so use the parent of the branch's own first commit as
the base instead, or cherry-pick the `+` commits onto a branch off `bots`.

## Client slice: a headless game client inside the stack

`./stack.sh new <name> --with-client` adds a **real game client** to a slice: a container that
renders the 12.1.0 client into a compositor of its own - a container-local, **X-free**, headless
Wayland compositor (no window anywhere; the agent's eyes are `grim`/`wf-recorder`) - on the shared
GPU, and joins the slice's own docker network, so an agent can drive the *client* side of a bug that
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
ports over the docker bridge; detail in the `wow-client-slice` skill).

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

**Why there is no nested compositor and no streaming path** (measured 2026-09-28, commit `1239f50`,
item 190/192): on one slice, one scene, one 30 fps cap, direct-to-host `wayland` used **35 / 55 /
50 %** of a core and nothing on the wire; a headless Xvfb path used **114 / 117 / 114 %**; Xvfb plus
one ZRLE viewer was ~**109 %** *plus* `x11vnc` at **42 % of a core** and **15.6 MiB/s (131 Mbit/s)**
on the wire.  A nested compositor (a wayland-backend sway inside the container) adds a compositor hop
and destroys exactly the property that makes this the human's mode.  Hence: `wayland` is the human's
mode, `sway` is the agent's.

**What `wayland` costs the agent.**  Wayland's security model gives a client no way to read another
surface or inject synthetic input, so `shot`/`record`/`read`/`screen`/`key`/`type`/`click`/`move`/
`button`/`evidence` **refuse with an explanation** (there is no container-local compositor to capture,
and the host's compositor would refuse a foreign client anyway - streaming is not a workaround, see
above).  The agent keeps the *state*: `launch` and `enter-world` (the client's sockets and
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

The X-era modes are still **deleted, not deprecated**: the X-era `headless`/`visible`/`host` modes
(Xvfb, x11vnc, the seatability probe), the `vnc` op, the `watch` live view and the X-era `.env` keys
(`CLIENT_VNC_PORT`, `CLIENT_XAUTHORITY`, `CLIENT_X11_SOCK`, `CLIENT_INPUT_GID`, …) are all gone.

### The human-driven loop (what `wayland` is for)

`wayland` exists so a **client-side scenario can be tested inside a slice with no integration or
promotion gate**: the human drives and reports, the agent reads the slice's server log and DB, and
only a *proven* scenario is promoted.  Item 361's archaeology frame is the shape of it - the Solve
button is the only thing that sends `ExtraCurrencyCosts`/`CraftingReagents`, and a headless client
cannot press it.

The division of labour is strict:

* **only the slice's own agent** writes the slice tree and runs its build/restart
  (`./dev-loop.sh --stack <slice>` rebuilds and restarts the worldserver) - no other worktree touches
  it;
* **the human is at the keyboard of the `wayland`-mode client**, driving the UI and reporting what
  they see.

A worldserver restart drops the client's connection, so after a code deploy the human re-logs in
(~15 s).  **SQL-only staging needs no restart at all** - currency/project rows are read live - which
is the fast iteration path for scenarios like the archaeology one.  On the client side an addon change
is a `/reload`, and UI evidence while the human drives comes from them typing `/wth dump` while the
agent waits for the SavedVariables file (the human-in-the-loop dump above).

`sway` stays the mode for **agent-driven pixel work** (`shot`/`record`); `wayland` is for the human's
eyes - the split `1239f50` measured (35-55 % CPU, nothing on the wire, vs ~109 % plus 15.6 MiB/s for
X+VNC).

#### Container-local, headless, X-free

Wine renders through `winewayland.drv` into that compositor; there is **no X server anywhere**. The
container runs as **root** (the compositor's runtime dir and the prefix/state are root-owned) and the
game is dropped back to `CLIENT_UID` by `client.sh launch` via `setpriv`, because the Wine prefix
belongs to that uid. The mechanism — the GPU/GBM requirement, the `client-inputd` seat, and why the
compositor's virtual keyboard is the key path — is [`docs/client-input-isolation.md`](client-input-isolation.md)
and [`docs/history/client-slice-design-2026-10-03.md`](history/client-slice-design-2026-10-03.md); the
commands are in the `wow-client-slice` skill.

##### Input

| path | scope | verdict |
|---|---|---|
| `client-inputd` (one held `zwp_virtual_keyboard_v1` + one held `zwlr_virtual_pointer_v1`, real evdev/pc105 keymap) | the slice's compositor | holds the seat's keyboard **and pointer** capabilities - wine binds `wl_keyboard` to it and keeps it; **no kernel device, nothing reaches the host** |
| `keyinject` (per-invocation virtual keyboard) | the slice's compositor | correct keys for wine (`key`/`type`, `addon dump`, `enter-world`'s Return); needs the capability `client-inputd` holds |
| seat-cursor warp (`swaymsg seat - cursor set X Y`) + `client-inputd`'s `/state/input.fifo` | the slice's compositor | `click`/`move`/`button`: an absolute warp through sway's own IPC, the button over the fifo; wine adopts the warp even while it holds a `zwp_relative_pointer_v1` (item 328) |
| `wtype` | the slice's compositor | reaches the compositor, wrong keys for wine (above) - do not use for the game |
| `wlrctl` | - | **retired**: a device per request cannot hold the capability wine binds against |

**The pointer is back (item 328).**  `client-inputd` again holds a `zwlr_virtual_pointer_v1` beside the
keyboard, `docker/wlr-virtual-pointer-unstable-v1.xml` is restored, and the seat reports a POINTER
capability.  Motion is an **absolute seat-cursor warp** through sway's own IPC
(`swaymsg seat - cursor set X Y`); a press/release goes into the daemon's `/state/input.fifo`.  Wine
adopts the warp to the pixel even while it holds a `zwp_relative_pointer_v1` (relative mode) - which
corrects item 326: its "an absolute click can never land" was a property of the *deleted* fifo
`motion_absolute` path, not of the compositor.  The ops are `click <x> <y> [left|middle|right]`,
`move <x> <y>` and `button <left|middle|right> <press|release>`.  Measured 2026-10-04 on slice
`mouse-verify` (7/7 warps exact; clicking Enter World and the Dungeon Finder's Find Group both take
effect) - evidence `docs/evidence/mouse-verify/EVIDENCE.md`.

##### Traps

* `sway`'s IPC socket is per-process (`sway-ipc.<uid>.<pid>`): `client.sh` discovers it inside the
  container rather than passing a path.
* The compositor's socket files **outlive it**: after sway segfaults, `wayland-1` and
  `sway-ipc.<uid>.<pid>` are still on disk, so "the file exists" is not liveness.  Measured
  2026-10-06 (item 349): a client whose sway had crashed still read `compositor: 0 globals, ipc ok`
  while nothing could draw, and a `launch` spent its whole 150 s to report only `NOT logged in`.
  `status` now asks the compositor itself - an IPC round-trip plus the registry count (48 globals
  when alive, 0 when dead) - and prints `compositor: DEAD` with the cure; `launch` refuses a dead one
  in seconds instead of starting a launcher into a display that cannot draw.  `./client.sh <slice>
  restart` re-runs the entrypoint (new sway + `client-inputd`) and now reports the compositor it
  brought back.

The X-era modes' end-to-end checks (`visible`/`host`/`wayland`) and their cost measurements are the
historical record in `docs/history/framework-log.md`, under *Moved out of docs/dev-stacks.md
(2026-09-28)*.

### Driving it: `./client.sh`

The ops are **the script's own table** - `./client.sh --help` prints it and
the `wow-client-slice` skill says how to use them - because a list copied into prose rots: the
`wow_client` device used to carry a hand-written one, and at `bf9aab8` it named 15 ops while
`client.sh` dispatched 18 (item 328's `click`/`move`/`button` were in no place the model reads).
`CLIENT_OPS` is now the one source: `--help` prints it, `--ops` prints it as JSON with the
client-action DSL's inventory attached, and the device builds its parameter *enum* from `--ops`.
`tools/client-testing/tests/selftest.sh` checks that table against the dispatch arms in both
directions and `.omp/tools/tests/wow_client_surface.ts` builds the device from the real `--ops`
output; both run in `./check.sh`.

**A `launch` replaces a client that is already running.** `launch` closes the launcher and the game
first, then starts its own - because a re-launch during a test used to leave the human with two
clients, i.e. two windows on their own desktop in `wayland` (user, 2026-10-07).  It prints what it
closed (pids + argv) and what it is starting; `launch --keep-existing` is the explicit opt-out.
`close [--wait SECS]` is that same reap on its own (SIGTERM, a polled wait, SIGKILL after `--wait`,
default `5`; then the prefix's `wineserver`), and is a no-op with a message when nothing is running.
The detection is a **process-table** one - `pgrep -f "Wow\.exe|Burralis Game Launcher\.exe"` inside
the container, `ps`/`/proc` if the image ever loses `pgrep`, zombies skipped - so it is the same in
both display modes and never asks sway (whose socket file outlives a crashed compositor, item 349)
or the host's compositor.

**And a container's client world presents only once** (item 366, measured 2026-10-07): after a client
has *rendered* in a client container, the next `Wow.exe` there creates its D3D12 device and then exits
before its first present - no dump, nothing in any log, no wine process left, an empty `/dev/shm` - and
nothing but a container restart clears it (a `close`d client, a reaped one and a client that died on
its own leave the same state).  `client.sh` records this: `start_launcher` writes
`<state>/client-world-used`, `launch` restarts the container when that marker is set or when it just
reaped a client, and clears it once the container is fresh; `close` leaves it set and says the next
launch will restart the container.  A launch that fails without ever presenting prints that signature
and the cure, instead of reading like a login or pixel problem.

**The recorded client-action DSL (item 347)** turns a hand-driven flow into a named, re-runnable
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

Three rules the recorded flows encode, all measured 2026-10-06 (slice `347-mail`, evidence
`docs/evidence/347-mail/EVIDENCE.md` of its branch, and slice `347-verify`): which login flow a client
shows is a property of its **prefix**, so `enters-world` (the template's: character list only) and
`first-login` (a fresh prefix's: licence picker + realm dialog) are separate tests - the picker's `key
Down` on a client that never draws it moves the *character* selection; **a click is a request, not an
action** - one in three-to-five was silently swallowed (nothing logged, the same command working later
from the same state), so a test verifies the consequence (`assert-db`, a shot) instead of assuming it;
and **the login screens are drawn after `launch` returns** - `launch`'s readiness is the client's world
socket (`client.sh`'s `wait_login` polls :8185, one-second cadence), so a click issued then lands on a
blank Warband list and is lost, which is how `run-test enters-world` exited **0** as the wrong
character ("in world: Chana is online", the last-played default, instead of the row it clicked).  The
row click now lives in `character-pick-rayna` (a bound `sleep`, then the click twice - idempotent) and
its verdict is the server's, `assert-db ... characters.online`: the harness cannot see a highlight.

**The `login-glue` state closes the last screen the flows could only guess at (item 348).**  A flow
that must wait for a login screen has no bar to read, so it waited on `launch`'s bound or on a
`sleep`; `screen-state.py` now names the account-login screens too - the licence picker (a popup over
the client's `AccountLogin` state, so the same painting) and the realm dialog (`RealmListUI`) - from
the frame.  Measured on slice `glue-cap` (2026-10-06, `docs/evidence/glue-cap/` of branch
`slice/glue-cap`): the picker draws as soon as the client's battlenet account carries a **second
licence** (the template's `TEST@TEST` has one, so slices cloned from it log straight past; one
`auth.account` row was enough, no `Config.wtf` edit), and the realm dialog draws only while the realm
is **OFFLINE** (`realmlist.flag = 2`; with the worldserver up the client goes `login` -> `charselect`
and never shows it).  The picker has not opened the world socket, so `launch` cannot succeed on such a
client (`launch --wait 45` -> NOT logged in): `tests/first-login.test` launches with `--no-wait` and
`actions/first-login.txt` gates on `wait-screen login-glue 60` - the bound becomes a measurement.

Two hidden rules of `db`/`assert-db`, both fixed 2026-10-06: their SQL runs in `characters` (a query
that needs another schema says `USE world;` itself, and wins), and `assert-db` captures through
`stack.sh db --batch` (mysql `-N -B`).  Without the first, an unqualified table name dies with `ERROR
1046 (3D000) No database selected` - the first live `mail-send` run never reached the server; without
the second, the first line of the capture is mysql's *column header*, so "the first cell" is the column
name, which is exactly what an assertion compares (measured against the live db container).

Two things a *fresh* client does to a flow, both measured on slice `347-reverify` (2026-10-06): it draws
its **"What's New" panel the moment the character enters the world**, and that panel sits over the
mailbox pixel (`772,372`) - three `mail-send` runs never reached a game object (`GAMEOBJ_USE`: 0 in the
worldserver log) until `click @news-close` was added before it (the panel's Close button, read off the
run's own shot; the click is harmless when no panel is drawn, which is why it is unconditional); and
**`client.sh down` is not the end of the session** - the worldserver holds the character for a few
seconds and then writes its own logout save *over* any setup SQL, so one run logged in 30 yards from
the mailbox with `money` back at 0.  `wait-db "SELECT online FROM characters WHERE guid=8" == 0 60`
is that gate (the row's `online=0` is written by the same save), and it costs nothing when the character
is already offline.

The same shape applies to a *click's consequence*: the server answers ~0.2 s later, so an `assert-db`
straight after a click reads the pre-click state.  `run-test mail-send` failed twice on a send that had
happened because its first post-send assert ran at ~0.1 s while the `mail` row commits at ~0.23 s
(347-mail2, measured by replicating the test's tail and polling); the gate is `wait-db ... > 0 30`, and
after it the row's fields are stable enough to assert.
Screenshots and clips land in `client-evidence/`, which goes with the stack on `stack.sh rm` (2026-10-01:
nothing is archived — copy out or commit what you must keep, see *Layout*); the 126 GB reflinked tree and
the prefix are deleted. The addon's on-screen readout (`/wth overlay`,
`Modules/Overlay.lua`) - how item 88 was settled - is in the same skill and in
`tools/client-testing/addons/WowTestHarness/README.md`.

### Cross-slice observer (attach/detach, item 460)

One cheap observer slice's client can play on **another** slice's worldserver:
`./client.sh <obs> attach <target> [--character NAME] [--account EMAIL:PASS] [--dry-run]`, then
`./client.sh <obs> launch --portal 127.0.0.1 --account obs@obs:obs` and `enter-world`; `detach` undoes it.
The recipe is item 454's (`trinitycore/docs/evidence/sky454/NOTES.md`), automated in order: stop the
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

### Reading state out of the client: the encoded pixel bar (item 243)

`./client.sh <slice> read` answers "what does the *client* think right now?" from pixels instead of
logs. `Modules/Screen.lua` paints a **static, one-row bar of 36 one-pixel textures at the window's
top-left corner**, each cell a `(R,G,B)` triple: three magic cells, version + field count, a rolling
sequence, a checksum, then one cell per field packed as `(value_hi, value_lo, field_id)`. The reader
crops only that box and decodes it:

    ./client.sh <slice> read                  # JSON: sequence, checksum_ok, and the 30 fields
    ./client.sh <slice> read --raw            # keep the PPM instead
    grim -g "$(python3 tools/client-testing/read-state.py --box)" -t ppm - \
        | python3 tools/client-testing/read-state.py     # the same loop by hand

Why a bar and not a screenshot: `grim` copies 36x1 pixels (a region capture - no PNG encoder, no
`docker cp` of a frame), PPM is a header plus raw RGB so there is **no channel-order ambiguity**, and
the magic cells make the read *self-checking* - a channel swap, a scaled bar or a torn paint is
reported as a bad capture rather than decoded into plausible numbers. The affine convention
(`value = raw * scale + offset`; `x`/`y` biased by +17067 yd, `z` by +2000 at 0.1 yd) lives in
`read-state.py`'s `FIELDS`, which is the spec the Lua encoder mirrors; a field this client cannot
supply is written as **field id 0** and skipped, so the bar's geometry never depends on the client's
API surface. The crop has exactly one definition - `read-state.py`'s `BAR_BOX`, which `client.sh`
imports for its `grim -g` - so the Lua encoder, the capture box and the decoder cannot drift apart.
The bar also carries the **aiming** group (ids 25-30, item 347): the screen rect, `IsEnabled` and
mouse focus of the frame `/wth ui` selected, which is how a driver aims a click at a protected
control and knows in advance whether the click can do anything (the `wow-client-slice` skill).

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

### The harness flags (item 321 residue)

The old `queue-shot` driver and `tools/client-testing/lfg-queue-shot.sh` stay **deleted**; with the
pointer restored, queueing is a plain click flow: `key i` opens the Group Finder, then
`./client.sh <slice> click <x> <y>` clicks a dungeon row and the Find Group button (which emits
`CMSG_DF_JOIN` - measured on slice `mouse-verify`, 2026-10-04). Locate the controls first with the
harness's `/wth queue` locator, which prints their names and screen-space rects/centres.
Two flags from that round survive and are useful: `launch
--no-harness` parks the `WowTestHarness` overlay (a 1180x300 black box at TOOLTIP strata that would
otherwise sit over the Dungeon Ready dialog), and `shot`/`record` warn when the frame came from a
harness-loaded client.  `read --wait-for NAME=VALUE [--timeout S]` polls the pixel bar until a field
reaches a value (e.g. the proposal's drawn role: the client draws "Damage" while the server sent
tank/healer, so during a proposal `lfg_role_drawn` reads 3 while the server log shows `roles:
2`/`roles: 4`).

### Traps (each cost a cycle to find)

The client-side traps that the skill owns - empty `Logs/*.log` as readiness evidence, `docker exec`
needing `-i`, the i386 loader, the non-relocatable prefix, the glibc floor, the launcher's consent
prompt, `enter-world`, the `WINEDLLOVERRIDES`/`DXVK_ENABLE_NVAPI` pinning - are in
the `wow-client-slice` skill. Two are not:

* **Never pipe into `head`/`grep -q` under `pipefail`** in this container's own scripts: SIGPIPE
  turns the pipeline into 141 and that killed the entrypoint once.
* **Rebuilding the client image is not automatic**: `stack.sh` builds it only when it is *missing*
  (`require_client_image`), so after editing `docker/Dockerfile.wowclient`/`client-entry.sh` run
  `docker build -f docker/Dockerfile.wowclient -t trinitycore/wowclient:local docker/` yourself
  (found when a slice ran a pre-`client-inputd` image and its keys silently died for want of the
  seat's capability holder).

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

## Slice details worth knowing

(Four facts that had no other home; the long form is
[`docs/history/dev-stacks-narrative-2026-10-03.md`](history/dev-stacks-narrative-2026-10-03.md).)

* **`rm` reaps the slice's stray reader processes** (`tail`/`grep`/`watch`/`docker logs` whose cwd is
  inside the slice), so a teardown does not leave a handle on a live log. `list` counts a dir without
  `.env` as *unregistered*, `rm --all` walks every registered one, and the reap is not optional
  (2026-09-29: four orphans up 3-16 h, `stacks/` at 303 GB).
* **The promotion conf-key scan's vocabulary** is the branch's *own* `worldserver.conf.dist` (a dotted
  literal is a key when the dist documents it, or when it is in our `Bot.*` namespace). **Known blind
  spot:** a key read from a *config table* (`.Name = "…"sv` in an array) is invisible to both passes, so
  a boot `WARN` is the only oracle for that class.
* **There is no runtime cap** (item 728): the only automatic stop is delegate's idle kill (10 min with no
  tool event). `stack.sh new` records the creating run's pid (`WOW_RUN_PID`) in `<stack>/.run`, and the stale
  sweeps keep a stack while that run lives.
* **A fresh slice's cloned `characters` DB carries the compiled guides**, and `stack.sh new` refreshes
  them *before* the first boot (checksum-compared against the live DB), so the slice boots once:
  `./stack.sh new` **31.8 s → 19.0 s** (roadmap item 238).

## The Dungeon Finder and the character's Chromie Time era

A character in Chromie Time may only queue the expansions its era's mask covers: `LFGMgr::GetLockedDungeons`
marks every dungeon outside it locked, the client greys it out, and the dungeon list "will not accept a
selection" - no error anywhere else. Set an era whose record mask includes the dungeon's expansion and
relog (`/camp`):

    .chromietime list                 # the timeline records + masks this client ships
    .chromietime cata                 # on the selected player; `off` leaves the timeline
    .bots chromietime <bot> cata      # same for a bot / pool character

An era's coverage is its `ExpansionMask` (`chromietime list` prints it); in this client the Cataclysm
record (id 5, `0x009`) is the only one carrying the Classic bit, so a Classic dungeon needs `cata`.
The worldserver also logs the reason: when a real player's lock list is built and their era locks dungeons,
an INFO line on the `lfg` logger names the player, the era and the locked dungeons, so a slice's
`Server.log` says why a selection was refused.

## The workflow backend (`framework/work.sh` + `framework/lib/guards.mjs`)

Every gate in front of `integrate` / `publish` / `promote`, and the whole `check` op, live in **one
implementation**, `framework/lib/guards.mjs`; `framework/work.sh` runs it and the `.omp`
integration/promotion tools are thin adapters over it, so the CLI and the tools refuse exactly the same
things. The command surface is [`framework/README.md`](../framework/README.md); the narrative (the
safeguard list, the bun requirement, the adapters) moved to
[`docs/history/dev-stacks-narrative-2026-10-03.md`](history/dev-stacks-narrative-2026-10-03.md).
