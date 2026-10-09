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
|open work + the decisions waiting on you|`tools/roadmap/roadmap list` (the human's zero-token view is `/roadmap`) — the master is `roadmap/items.sqlite` (tool-only; `roadmap dump` is its JSONL)|
| delivered items (same item numbers) | `tools/roadmap/roadmap search <re>` / `show <id>` |
|the roadmap master, its vocabulary and the one `roadmap` CLI|[`docs/roadmap-format.md`](docs/roadmap-format.md), `roadmap/items.sqlite` (tool-only), `tools/roadmap/`|
| how a decision was reached — narrative, measurements, verbatim answers | [`docs/history/`](docs/history/) |
| build/run/verify, GM console | [`docs/operations.md`](docs/operations.md) |
| the root repo's evidence sets, and why the raw-window rule is the tree's only | [`docs/evidence/README.md`](docs/evidence/README.md) |
| the decision-digest format (user preference), asked through AskUserQuestion | [`docs/decision-digest.md`](docs/decision-digest.md) |
|traps, by subsystem|`tools/traps/traps` (`show <id>` = one trap + its section; `list`/`search`/`vocab`) over `tools/traps/registry.jsonl`; the narrative is [`docs/traps.md`](docs/traps.md), enforcement in [`docs/traps-index.md`](docs/traps-index.md), the guards run with `./check.sh`|
|bot config (`Bot.*` options)|`tools/bot-config/wow-bot-config show <Key>` (the key's comment block + value) / `where <Key>` (C++ read sites), over `configs/bots.d/bots.conf` — the conf is the reference, not a table in a skill|
| per-slice stacks + the `wow_slice` contract | [`docs/dev-stacks.md`](docs/dev-stacks.md) |
| packaging: `bots` branch, bundle, `work.sh` | [`framework/README.md`](framework/README.md), the `wow-packaging` skill |
| build tooling / Docker image | [`docs/build-tooling.md`](docs/build-tooling.md) |
| client input isolation | [`docs/client-input-isolation.md`](docs/client-input-isolation.md) |

Skills (the Skill tool; files `.omp/skills/*/SKILL.md`, linked from `.claude/skills/`): `wow-bot-framework`, `wow-bot-config`,
`wow-bot-commands`, `wow-bot-goals-questing`, `wow-packaging`, `wow-self-updating`, `wow-sql-fixes`,
`wow-history-issues`, `wow-client-slice`, `wow-rotation-dsl`, `wow-patch-review`, `wow-roadmap`.

**`bot_rotations_dsl/` is the authored source of the rotations** (user steering 2026-09-30): one
`<strategy>/<spec>_<slug>.dsl` per `bot_rotation_strategies` row; the grammar is the executable
`tools/rotation-dsl/dslcheck.py`, the declared gate vocabulary is `tools/rotation-dsl/dsl_vocab.py`,
and `tools/rotation-dsl/compile_dsl.py` renders the SQL. A tuning edit is a file edit; only a **new
gate** is a C++ change.

## Slice layout (2026-10-01 — read this before trusting any older recipe)

An **active** slice stack lives at **`stacks/active/<name>/`** (`tree/`, `logs/`, `configs/`, `mysql/`);
`./stack.sh new|list|rm` and `tools/observe/observe` address it by name. Templates stay
`stacks/db-template` / `stacks/client-template`, beside the curated evidence sets
`stacks/evidence-archive-<date>/` (`20260930`, `20261008`). **A reaped stack keeps no log archive**: a slice's record is its
**committed branch** plus the roadmap item's own evidence lines — never a log dump. An older recipe
citing `stacks/<name>/tree` means `stacks/active/<name>/tree`; one citing `stacks/<slice>-logs-<stamp>/`
is pre-2026-10-01. The full layout, and its history, is [`docs/dev-stacks.md`](docs/dev-stacks.md).

**The runtime trees do not live in the checkout** (item 318). `client/`, `data/`, `mysql/`, `tdb/`,
`logs/` and `stacks/{active,db-template,client-template}` are **absolute symlinks** into
`/home/accoleon/wowmidnight-runtime/` - a same-filesystem rename, so nothing was copied and no
container restarted (a bind mount holds the inode, not the name). Reading and writing *through* the
checkout path is always right; **replacing a whole tree must target the real path**
([`tools/stack/runtime-trees.sh`](tools/stack/runtime-trees.sh)'s `runtime_dir`), and **a copy whose
source is one of those names must dereference it** (`cp -RH --preserve=all`, never `cp -a` - the `-a`
form turns the destination into a second link to the *live* datadir, which is how the live mysqld was
killed once; `docs/traps.md`). `tools/stack/runtime-relocate.sh --check|--apply|--undo` moves them.

## Safety contract (never broken)

1. **Source identity.** The release authority is the clone's **committed `refs/heads/bots`**, and it must
   be clean — a release build never uses a dirty working tree. The thin `framework/bots.bundle` is that
   revision's **distribution/recovery export**: a bare build never reads it, no `publish` is needed to
   build an already-committed revision, and a lagging bundle is *reported* (`bundle_sync: behind`),
   never refused. `framework/work.sh status|check` reports the branch/bundle/upstream state, and the live
   stack must report the same commit (`docker exec wowmidnight-worldserver /usr/local/bin/worldserver
   --version`). `integrate` and `promote` stage and commit the re-export themselves (pathspec-scoped;
   `BUNDLE_COMMIT=0` opts out). Image == live == branch tip, or the drift is fixed before anything is
   measured.
2. **Migrations.** An id must be **free and newer** than the newest applied row; a non-newer id is
   skipped *silently* and the server crash-loops on the missing column. This binds the ids **this fork
   authors**; a file **inherited from upstream** (present at the same tree-relative path in the tree's
   `origin/master`) is applied by basename and is exempt (`check` reports it as `upstreamStale`), and
   **upstream's ids take priority** — when a fork migration collides with an upstream id, the fork's
   file is the one re-homed (`tools/sql-migration next`). A migration name must exist in
   **exactly one** mounted stream (the tree's `sql/updates/<db>/master/` or `local_sql_fixes/<db>/`) —
   the updater aborts the whole update on a duplicate. **Editing an already-applied migration re-runs
   it** (the updater compares the recorded content hash), so an edit to an applied file must ship with a
   **new drop id in the same landing**; annotate in a newer file instead. A slice's SQL lives in the
   slice's own tree. The rules have one implementation, `tools/sql-migration/wow-sql-migration` (`next` allocates a free, newer id; `check` flags duplicate names, non-newer ids, edited applied files and orphaned rows) — the promote guard runs the same `check --json`.
3. **Slice ownership.** A slice owns `stacks/active/<slice>/` only. It never writes the live
   `configs/*.conf`, the live `trinitycore/` tree, or root-repo `tools/**`, `dev-tools/**`, `.omp/**` —
   those are one shared working copy and concurrent writers clobber each other. Commit **before**
   `stack.sh rm`: the reap deletes the worktree, and since 2026-10-01 it keeps **no log archive** either,
   so an uncommitted slice leaves nothing at all.
   **Inside its own worktree an evidence set is TREE-relative** — `docs/evidence/<set>/`, because the
   worktree root *is* the tree; `trinitycore/docs/evidence/<set>/` lands a second `trinitycore/`
   directory inside it, and a raw `*.log`/`*.png` belongs in `stacks/evidence-archive-<date>/` with a
   `RAW-WINDOWS.md` row, never in the tree (traps `evidence-raw-window-R`, `evidence-tree-top-R`; the
   rule is [`trinitycore/docs/evidence/README.md`](trinitycore/docs/evidence/README.md)). No landing may
   add a top-level entry to the tree at all — its top level is upstream's plus `docs/`.
4. **No live writes from tooling work.** Docs/tools/refactor work never touches the live stack: no
   `docker compose` against the live compose file, no writes to a live DB, no edits to applied
   migrations, and no `work.sh integrate|promote` as a side effect of another task. Stray writes are classified:
   `configs/*.conf`, `docker-compose.yml` and a dirty `trinitycore/` are **live-surface** (refuse);
   everything else is warned about by path. Read `git status --short` before a record commit, commit by
   explicit path while subagents run, and read a file's staged diff before committing it if a live
   subagent may hold it.
5. **No path from the human's input to the game.** The client container holds **no host input device at
   all** — no `/dev/input`, no `/run/udev`, no device cgroup rule, no `input` group, no `seatd` — and its
   seat's capabilities are asserted by container-local devices a resident holder keeps alive
   (`client-inputd`, one virtual keyboard and one virtual pointer; `keyinject` sends the keys on the
   keyboard capability, real evdev keycodes, and `click`/`move`/`button` warp the seat cursor and send
   the button over `/state/input.fifo`). **Never** add any of those grants back, and never `/dev/uinput`/
   `dotool`: uinput is kernel-global and its keystrokes follow the *host's* focus (2026-09-29), and a
   mounted `/dev/input` puts the human's own keyboard on the seat. `wtype` is not a substitute
   (positional keymap). The one deliberate exception is the opt-in `wayland` display mode
   (`./client.sh <slice> display wayland`), where the human is at that client's keyboard **on purpose**
   for the human-driven loop in `docs/dev-stacks.md`: it binds the host **compositor's socket**, never
   an input device, so every grant above stays out. Mechanism and oracles:
   [`docs/client-input-isolation.md`](docs/client-input-isolation.md).
6. **One slice per item owns its acceptance** (user, 2026-09-30): the live acceptance run ships inside
   the same slice that writes the code, never as a later verification pass. A slice agent's runtime cap
   is 50 minutes and it is a hard kill — commit early, keep evidence in a file inside the slice.

## Current status (run these; never trust a snapshot)

```bash
tools/status/status.sh        # one call: compose ps, work.sh status/check, the live --version,
                              # stack.sh list/live, dev-loop --status   (human view: /wstatus)
```
It cannot tail a log; the info log is `logs/worldserver/Server.log` (`DBErrors.log` is capped — never
cat it). Full set (build/deploy, DB, bot state, the quest-defect ledger, GM console):
[`docs/operations.md`](docs/operations.md).

## Work routing

- **A task that needs a real server run is a slice job.** Hand it to the `wow_slice` agent through
  `tools/delegate/delegate wow_slice "<brief>"` (pi on DeepSeek, Bash `run_in_background: true`; the
  Claude `wow_slice` subagent is the fallback — `CLAUDE.md` *Cost routing*); it owns the stack,
  worktree, build, run, commit and teardown. Keep the default `low` thinking; pass `--thinking high`
  only when the brief is a debugging task, because 76 of the 88 recorded spawns ran `high` purely
  because the caller asked and thinking is ~32% of the context re-sent on every one of a slice's ~155
  model calls. The main session may *inspect* a slice (`./stack.sh logs`,
  `tools/observe/observe <slice> logs|console|db`) but never stands one up,
  builds it or tears it down. Reap it when the task ends: `./stack.sh list` prints every stack's age
  and flags the stale ones, `./stack.sh rm --stale <hours>` sweeps them (a stack with bots online is
  kept). A session-start hook (`tools/hooks/session-sweep.sh`) sweeps older than **2 h** by itself —
  far outside the 50-minute slice cap, with the same bots-online guard — because the rule alone did not
  hold, and `stack.sh new` sweeps older than `STACK_STALE_HOURS` (3 h) before it creates, catching the
  leak a session-start hook cannot see (`--no-sweep` opts out). Leftovers are not free — each holds a
  datadir, three containers and, before 2026-10-01, a
  builder that shrank every other build's `-j` — and 32% of the slices created 2026-09-29..10-01 were
  never reaped.
- **Root-repo tooling is not slice work** (`tools/**`, `dev-tools/**`, `docs/**`, `.omp/**`) — the main
  session owns it, and a slice cannot write it.
- **A tooling landing is not done until the roadmap says so** (user, 2026-10-09: otherwise the roadmap
  goes stale). Merge, `tools/isolate/isolate remove <name>` and `tools/roadmap/roadmap record <id> --commit`
  are one step, taken without being asked: append the evidence and artifacts, set `--what` to what is
  left, and change the lifecycle only on the user's word. `--what` *replaces* the field, so carry the
  original "Done when" text forward in it.
- **A branch an item deliberately left un-integrated is renamed `hold/<name>`, never left in `slice/*`
  and never deleted.** The classifier lists it but keeps it out of the ready set (2026-10-08: item 236's
  closed patch sat in `slice/lfgpending236` for a day, so an unqualified `integrate` would have re-landed
  it), and `prune` never touches it; only `--branches hold/<name>` replays it. `slice/*` branches that
  can neither be replayed nor pruned are the leak `work.sh hygiene` now surfaces.
- **Ask the user with the decision digest**: every choice needing their call is a batched question
  digest (4 per round — one AskUserQuestion call, its maximum — options with the tradeoff,
  recommended marked, answers recorded **verbatim** immediately), never prose buried in a report — [`docs/decision-digest.md`](docs/decision-digest.md).
- **Always ask for clarifications, never assume** (user preference, 2026-10-08): when a task is
  ambiguous or a choice exists, pose it in the digest **through AskUserQuestion** (see
  [`docs/decision-digest.md`](docs/decision-digest.md)) before acting; a guess that needs
  reversing is more expensive than the question.
- **Reading order for a new task:** this contract → `tools/roadmap/roadmap list` for
  what is open → the skill for the subsystem → `docs/operations.md` / `docs/traps.md` when running or
  debugging.
