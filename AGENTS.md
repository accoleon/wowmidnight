# WoW: Midnight — TrinityCore Docker stack + player-bot framework

TrinityCore **master** (12.x / Midnight, live client build **12.1.0.69933**) on Docker Compose, plus a
server-side **player-bot framework** built from the clone's committed `bots` branch and published as the
thin git bundle `framework/bots.bundle` (distribution/recovery — a build never needs it; `bots` is the
development branch — the `wow-packaging` skill).

This file is the **contract and the map**: the rules no session may break, the layout, and where every
detail lives. The long-form version it replaced is verbatim in
[`docs/history/agents-verbatim-2026-09-30.md`](docs/history/agents-verbatim-2026-09-30.md).

## Where to read what (on demand)

| need | read |
|---|---|
|open work + the decisions waiting on you|`tools/roadmap/roadmap list` (the human's zero-token view is `/roadmap`) — the master is `$RUNTIME_ROOT/roadmap/items.sqlite`, outside git (tool-only; `roadmap dump` is its JSONL, `roadmap log N` its event log)|
| delivered items (same item numbers) | `tools/roadmap/roadmap search <re>` / `show <id>` |
|the roadmap master, its vocabulary and the one `roadmap` CLI|[`docs/roadmap-format.md`](docs/roadmap-format.md), `$RUNTIME_ROOT/roadmap/items.sqlite` (tool-only, outside git), `tools/roadmap/`|
| how a decision was reached — narrative, measurements, verbatim answers | [`docs/history/`](docs/history/) |
| build/run/verify, GM console | [`docs/operations.md`](docs/operations.md) |
| the root repo's evidence sets, and why the raw-window rule is the tree's only | [`docs/evidence/README.md`](docs/evidence/README.md) |
| the decision-digest format (user preference), asked through AskUserQuestion | [`docs/decision-digest.md`](docs/decision-digest.md) |
|traps, by subsystem|`tools/traps/traps` (`show <id>` = one trap + its section; `list`/`search`/`vocab`) over `tools/traps/registry.jsonl`; the narrative is [`docs/traps.md`](docs/traps.md), enforcement in [`docs/traps-index.md`](docs/traps-index.md), the guards run with `./check.sh`|
|bot config (`Bot.*` options)|`tools/bot-config/wow-bot-config show <Key>` (the key's comment block + value) / `where <Key>` (C++ read sites), over `configs/bots.d/bots.conf` — the conf is the reference, not a table in a skill|
| per-slice stacks + the `wow_slice` contract | [`docs/dev-stacks.md`](docs/dev-stacks.md) |
| packaging: `bots` branch, bundle, `work.sh` | [`framework/README.md`](framework/README.md), the `wow-packaging` skill |
| build tooling / Docker image | [`docs/build-tooling.md`](docs/build-tooling.md) |
| Python CLI tooling (uv/PEP 723, plumbum/psutil/click house style) | [`docs/python-tooling.md`](docs/python-tooling.md) |
| dungeon kickable-caster ranking / tuning audit | `tools/dungeon-scout/dungeon-scout` (`casters`, `tuning`; `--help`) over `tools/observe/observe <target> db` + `dev-tools/wowdb2` |
| a rotation ladder as a human-readable priority list (`Avenging Wrath > Execution Sentence > ...`) | `tools/rotation-dsl/dslview.py [strategy[/spec]] [--class C] [--rules]` |
| bot-ledger quest prerequisite heads (breadcrumb + exclusive-group-sibling classify + fix SQL) | `tools/quest-prereqs/quest-prereqs <target> classify` / `siblings` / `emit-sql` (`--help`) over `tools/observe/observe <target> db` |
| quest NPCs/objects with no spawn: classify + candidate spawn SQL (guide coords vs wowhead) | `tools/spawn-scout/spawn-scout` (`scan`, `sql`, `fetch`; [README](tools/spawn-scout/README.md)) |
| rotated worldserver log retention (gzip >1 d, delete >5 d, 10 GiB cap; hourly timer) | tools/log-retention/log-retention (run/install/status; --help) |
| client input isolation | [`docs/client-input-isolation.md`](docs/client-input-isolation.md) |

Skills (the Skill tool; files `.omp/skills/*/SKILL.md`, linked from `.claude/skills/`): `wow-bot-framework`, `wow-bot-config`,
`wow-bot-commands`, `wow-bot-goals-questing`, `wow-packaging`, `wow-self-updating`, `wow-sql-fixes`,
`wow-history-issues`, `wow-client-slice`, `wow-client-rpc`, `wow-rotation-dsl`, `wow-patch-review`, `wow-roadmap`, `wow-video-recon`.

**`bot_rotations_dsl/` is the authored source of the rotations** (user steering 2026-09-30): one
`<strategy>/<spec>_<slug>.dsl` per `bot_rotation_strategies` row; the grammar is the executable
`tools/rotation-dsl/dslcheck.py`, the declared gate vocabulary is `tools/rotation-dsl/dsl_vocab.py`,
and `tools/rotation-dsl/compile_dsl.py` renders the SQL. A tuning edit is a file edit; only a **new
gate** is a C++ change.

## Slice layout (read [`docs/dev-stacks.md`](docs/dev-stacks.md) before trusting an older recipe)

An **active** slice stack lives at `stacks/active/<name>/` (`tree/`, `logs/`, `configs/`, `mysql/`);
`./stack.sh new|list|rm` and `tools/observe/observe` address it by name. A reaped stack keeps **no log
archive**: a slice's record is its **committed branch** plus the roadmap item's evidence lines. An older
recipe citing `stacks/<name>/tree` means `stacks/active/<name>/tree`.

**The runtime trees are not in the checkout** (item 318): `client/ data/ mysql/ tdb/ logs/` and
`stacks/{active,db-template,client-template}` are absolute symlinks into `/home/accoleon/wowmidnight-runtime/`.
Reading/writing *through* the checkout path is right; **replacing a whole tree must target the real path**
(`runtime_dir` in `tools/stack/runtime-trees.sh`), and **a copy whose source is one of those names must
dereference it** (`cp -RH --preserve=all`, never `cp -a` - it links to the *live* datadir and killed the
live mysqld once; `docs/traps.md`). Relocation: `tools/stack/runtime-relocate.sh --check|--apply|--undo|--restore`.

## Safety contract (never broken)

1. **Source identity.** The release authority is the clone's **committed `refs/heads/bots`**, and it must
   be clean — a release build never uses a dirty working tree. The thin `framework/bots.bundle` is that
   revision's **distribution/recovery export**: a bare build never reads it, no `publish` is needed to
   build an already-committed revision, and a lagging bundle is *reported* (`bundle_sync: behind`),
   never refused. `framework/work.sh status` reports the branch/bundle/upstream state; `check` is the bundle integrity/ancestry preflight (`check --rebase` is the distinct replay check). The live
   stack must report the same commit (`docker exec wowmidnight-worldserver /usr/local/bin/worldserver
   --version`). `integrate` and `promote` write the re-export themselves - the runtime-dir bundle
   (`$RUNTIME_ROOT/framework/bots.bundle`, behind the ignored `framework/bots.bundle` link; item 721), no commit. Image == live == branch tip, or the drift is fixed before anything is
   measured.
2. **Migrations.** An id must be **free and newer** than the newest applied row; a non-newer id is
   skipped *silently* and the server crash-loops. This binds ids **this fork authors** (an upstream-inherited
   file is exempt; upstream's ids win and the fork's file is re-homed). A name must exist in **exactly one**
   mounted stream. **Editing an applied migration re-runs it**: ship a **new drop id in the same landing**
   instead. A slice's SQL lives in its own tree. One implementation: `tools/sql-migration/wow-sql-migration`
   (`next` allocates, `check` validates; `--help` for the rest; the promote guard runs `check --json`).
3. **Slice ownership.** A slice owns `stacks/active/<slice>/` only; it never writes the live
   `configs/*.conf`, the live `trinitycore/` tree, or root-repo `tools/**`, `dev-tools/**`, `.omp/**`.
   It **commits before anything is torn down** and hands the stack back with
   `./stack.sh hold <slice> "item N: <one line>"` + `./stack.sh down <slice>`; the orchestrator
   reviews and reaps it with `./stack.sh rm <slice>`. A slice runs `./stack.sh rm` itself **only**
   when its brief says "reap when done" - the reap deletes the worktree and keeps no log archive.
   Inside its worktree an evidence set is **TREE-relative** (`docs/evidence/<set>/`, not
   `trinitycore/docs/...`); a raw `*.log`/`*.png` goes to `stacks/evidence-archive-<date>/` with a
   `RAW-WINDOWS.md` row, never in the tree; no landing adds a top-level tree entry (traps
   `evidence-raw-window-R`, `evidence-tree-top-R`; [`trinitycore/docs/evidence/README.md`](trinitycore/docs/evidence/README.md)).
4. **No live writes from tooling work.** Docs/tools/refactor work never touches the live stack: no
   `docker compose` against the live compose file, no writes to a live DB, no edits to applied
   migrations, and no `work.sh integrate|promote` as a side effect of another task. Stray writes are classified:
   `configs/*.conf`, `docker-compose.yml` and a dirty `trinitycore/` are **live-surface** (refuse);
   everything else is warned about by path. Read `git status --short` before a record commit, commit by
   explicit path while subagents run, and read a file's staged diff before committing it if a live
   subagent may hold it.
5. **No path from the human's input to the game.** The client container holds **no host input device** -
   no `/dev/input`, `/run/udev`, device cgroup rule, `input` group or `seatd`; its seat is fed by
   container-local `client-inputd` devices. **Never** add those grants back, never `/dev/uinput`/`dotool`
   (kernel-global, follows the *host's* focus) and `wtype` is no substitute. The one exception is the opt-in
   `./client.sh <slice> display wayland` mode (binds the compositor socket, never a device). Mechanism:
   [`docs/client-input-isolation.md`](docs/client-input-isolation.md).
6. **One slice per item owns its acceptance** (user, 2026-09-30): the live acceptance run ships inside
   the same slice that writes the code, never as a later verification pass. A slice agent's runtime cap
   is 50 minutes and it is a hard kill — commit early, keep evidence in a file inside the slice.

## Current status (run these; never trust a snapshot)

```bash
tools/status/status        # one call: compose, work.sh, live --version, stacks   (human view: /wstatus)
```
It cannot tail a log; the info log is `logs/worldserver/Server.log` (`DBErrors.log` is capped — never
cat it). Full set (build/deploy, DB, bot state, the quest-defect ledger, GM console):
[`docs/operations.md`](docs/operations.md).

## Work routing

- **A task that needs a real server run is a slice job.** Hand it to the `wow_slice` agent through
  the Claude `wow_slice` subagent while the Claude plan quota and its burn rate allow, or
  `tools/delegate/delegate wow_slice "<brief>"` (pi on DeepSeek) when they would hit the limit
  (`CLAUDE.md` *Cost routing*); it owns the stack, worktree, build, run, commit and teardown. For a
  delegate run, keep the default `low` thinking; `--thinking high` only for a debugging brief. The main session may *inspect* a slice (`./stack.sh logs`,
  `tools/observe/observe <slice> logs|console|db`) but never stands one up, builds it or tears it down.
  The slice **holds** its stack (`./stack.sh hold <slice> "item N: <one line>"` + `down`) and hands
  it back; the orchestrator reviews, then reaps with `./stack.sh rm <slice>`. `./stack.sh list` shows a
  hold and flags stale stacks, `./stack.sh rm --stale <hours>` sweeps them (bots online = kept, held =
  skipped); the session-start hook (2 h) and `stack.sh new` (3 h) sweep too. Leftovers each hold a
  datadir and three containers.
- **A readied item is dispatched by the human** (item 574): `roadmap dispatch ready N` after the brief passes,
  the user runs `/dispatch N`, the run comes back as `review`/`failed`; the main session reads the hand-back,
  integrates, records and `dispatch clear`s (`.omp/skills/wow-roadmap/SKILL.md`, `docs/roadmap-format.md`).
- **Root-repo tooling is not slice work** (`tools/**`, `dev-tools/**`, `docs/**`, `.omp/**`) — the main
  session owns it, and a slice cannot write it.
- **A tooling landing is not done until the roadmap says so** (user, 2026-10-09: otherwise the roadmap
  goes stale). Merge, `tools/isolate/isolate remove <name>` and `tools/roadmap/roadmap record <id>`
  are one step, taken without being asked: append the evidence and artifacts, set `--what` to what is
  left, and move the lifecycle to the stage the work reached (`delivered` once it is merged/live). The
  lifecycle carries the work stage (in-progress … integrating, integrated, promoting, delivered) so the
  sessions coordinating through the roadmap see what is in flight (item 602, `docs/roadmap-format.md`).
  `--what` is the item's current goal and next step: rewrite it from what is true now, re-checked against
  the record (a baseline or plan the record marks invalid is not carried), never copied forward unread.
- **A branch an item deliberately left un-integrated is renamed `hold/<name>`, never left in `slice/*`
  and never deleted.** The classifier lists it but keeps it out of the ready set (2026-10-08: item 236's
  closed patch sat in `slice/lfgpending236` for a day, so an unqualified `integrate` would have re-landed
  it), and `prune` never touches it; only `--branches hold/<name>` replays it. `slice/*` branches that
  can neither be replayed nor pruned are the leak `work.sh hygiene` now surfaces.
- **Simplicity and consistency of the workflow come first** (user, 2026-10-18: "simplicity and consistency
  of the workflow is paramount, since complex tooling fails far more easily"): prefer the simpler rule or
  tool over a new mechanism.
- **Ask the user with the decision digest**: every choice needing their call is a batched question
  digest (4 per round — one AskUserQuestion call, its maximum — options with the tradeoff,
  recommended marked, each decision recorded immediately as one line), never prose buried in a report — [`docs/decision-digest.md`](docs/decision-digest.md).
- **Always ask for clarifications, never assume** (user preference, 2026-10-08): when a task is
  ambiguous or a choice exists, pose it in the digest **through AskUserQuestion** (see
  [`docs/decision-digest.md`](docs/decision-digest.md)) before acting; a guess that needs
  reversing is more expensive than the question.
- **Reading order for a new task:** this contract → `tools/roadmap/roadmap list` for
  what is open → the skill for the subsystem → `docs/operations.md` / `docs/traps.md` when running or
  debugging.
