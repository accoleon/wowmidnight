# WoW: Midnight — TrinityCore Docker stack + player-bot framework

TrinityCore **master** (12.x / Midnight) on Docker Compose, plus a
server-side **player-bot framework** built from the clone's committed `bots` branch and published as the
thin git bundle `framework/bots.bundle` (distribution/recovery — a build never needs it; `bots` is the
development branch — the `wow-packaging` skill).

This file is the **contract and the map**: the rules no session may break, and where every detail
lives.

## Where to read what (on demand)

| need | read |
|---|---|
|open work + the decisions waiting on you|`tools/roadmap/roadmap list` (the human's zero-token view is `/roadmap`) — the master is `$RUNTIME_ROOT/roadmap/items.sqlite`, outside git (tool-only; `roadmap dump` is its JSONL, `roadmap log N` its event log)|
| delivered items (same item numbers) | `tools/roadmap/roadmap search <re>` / `show <id>` |
|the roadmap master, its vocabulary and the one `roadmap` CLI|[`docs/roadmap-format.md`](docs/roadmap-format.md), `$RUNTIME_ROOT/roadmap/items.sqlite` (tool-only, outside git), `tools/roadmap/`|
| why a rule or change exists | its commit message (`git log -S`), the item's roadmap record |
| build/run/verify, GM console | [`docs/operations.md`](docs/operations.md) |
| the root repo's evidence sets, and why the raw-window rule is the tree's only | [`docs/evidence/README.md`](docs/evidence/README.md) |
| the decision-digest format (user preference), asked through AskUserQuestion | [`docs/decision-digest.md`](docs/decision-digest.md) |
|traps, by subsystem|`tools/traps/traps` (`show <id>` = one trap + its section; `list`/`search`/`vocab`) over `tools/traps/registry.jsonl`; the narrative is [`docs/traps.md`](docs/traps.md), enforcement in [`docs/traps-index.md`](docs/traps-index.md), the guards run with `./check.sh`|
|bot config (`Bot.*` options)|`tools/bot-config/wow-bot-config show <Key>` (the key's comment block + value) / `where <Key>` (C++ read sites), over `configs/bots.d/bots.conf` — the conf is the reference, not a table in a skill|
| per-slice stacks + the `wow_slice` contract | [`docs/dev-stacks.md`](docs/dev-stacks.md) |
| packaging: `bots` branch, bundle, `work.sh` | [`framework/README.md`](framework/README.md), the `wow-packaging` skill |
| build tooling / Docker image | [`docs/build-tooling.md`](docs/build-tooling.md) |
| Python CLI tooling (uv/PEP 723, plumbum/psutil/click house style) | [`docs/python-tooling.md`](docs/python-tooling.md) |
| a rotation ladder as a human-readable priority list (`Avenging Wrath > Execution Sentence > ...`) | `tools/rotation-dsl/dslview.py [strategy[/spec]] [--class C] [--rules]` |
| bot-ledger quest prerequisite heads (breadcrumb + exclusive-group-sibling classify + fix SQL) | `tools/quest-prereqs/quest-prereqs <target> classify` / `siblings` / `emit-sql` (`--help`) over `tools/observe/observe <target> db` |
| quest NPCs/objects with no spawn: classify + candidate spawn SQL (guide coords vs wowhead) | `tools/spawn-scout/spawn-scout` (`scan`, `sql`, `fetch`; [README](tools/spawn-scout/README.md)) |
| rotated worldserver log retention (gzip >1 d, delete >5 d, 10 GiB cap; hourly timer) | tools/log-retention/log-retention (run/install/status; --help) |

Skills (the Skill tool; files `.omp/skills/*/SKILL.md`, linked from `.claude/skills/`): `wow-bot-framework`, `wow-bot-config`,
`wow-bot-commands`, `wow-bot-goals-questing`, `wow-packaging`, `wow-self-updating`, `wow-sql-fixes`,
`wow-history-issues`, `wow-client-slice`, `wow-client-rpc`, `wow-rotation-dsl`, `wow-patch-review`, `wow-roadmap`, `wow-video-recon`.

## Safety contract (never broken)

1. **Source identity.** The release authority is the clone's **committed, clean `refs/heads/bots`** — a
   release build never uses a dirty working tree. The live stack must report the same commit
   (`docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version`): image == live == branch
   tip, or the drift is fixed before anything is measured. The bundle is only its distribution export
   (the `wow-packaging` skill).
2. **Migrations.** Allocate an id with `tools/sql-migration/wow-sql-migration next` and run its `check`
   before committing. **Never edit an applied migration** (editing re-runs it): ship a new id in the same
   landing instead.
3. **No live writes from tooling work.** Docs/tools/refactor work never touches the live stack: no
   `docker compose` against the live compose file, no writes to a live DB, no edits to applied
   migrations, and no `work.sh integrate|promote` as a side effect of another task. `configs/*.conf`,
   `docker-compose.yml` and a dirty `trinitycore/` are **live-surface**: the main session changes them only with the user's approval, and subagents
   are refused.

## Writing guidance

CLAUDE.md, AGENTS.md, `.claude/agents/`, the skills and `docs/*.md` are loaded as instructions, so they
state the **current** rule or mechanism, in the present tense, and nothing else:

- No dates, item/patch/run numbers, user quotes or incident stories. Who asked, when and what went wrong
  goes in the commit message and the roadmap record.
- A user's question or complaint gets an answer or a fix, not a new rule. Add a rule only when the user
  asks for one, worded as a rule and confirmed; change or delete an existing rule rather than stacking a
  second one beside it.
- `tools/tests/guidance-prose.ts` (in `./check.sh`) and the PreToolUse hook enforce the markers.

## Current status (run these; never trust a snapshot)

Re-run `tools/status/status` for live state (compose, work.sh, live `--version`, stacks; the human view is
`/wstatus`) before acting on live state; never act on a reading from an earlier turn. Logs: `logs/worldserver/Server.log` holds the current server
run only (each restart renames it with a timestamp; `log-retention` gzips it after 1 day and deletes it
after 5); `Bots.log` and `DBErrors.log` roll over at 10 MiB. Search them, don't cat them.

## Work routing

- **A task that needs a real server run is a slice job** (the `wow_slice` agent).
- **A readied item is dispatched by the human** (`/dispatch N`); the main session critically reviews the
  hand-back before anything lands (the `wow-roadmap` skill).
- **A tooling landing is not done until the roadmap says so**: once it may land (a delegated run after the
  user's `Approve…`; main-session work the user asked for at once), merge, `tools/isolate/isolate remove <name>`
  and `tools/roadmap/roadmap record <id>` are one step, taken without asking again (what `record` sets:
  [`docs/roadmap-format.md`](docs/roadmap-format.md)).
- **Park a branch an item deliberately leaves un-integrated as `hold/<name>`** (the `wow-packaging` skill).
- **Restart live to apply a landed fix**: when a merged fix needs a restart, restart (pre-restart check + the ready+90s watch) rather than a
  non-persistent GM workaround or waiting for the next restart. This lifts only the don't-disturb-players
  hesitation; the safety contract still holds.
- **Simplicity and consistency of the workflow come first**: prefer the simpler rule or
  tool over a new mechanism.
- **Choices that need the user's call go in a decision digest**: a batched AskUserQuestion (4 per round,
  options with the tradeoff, recommended marked), never prose buried in a report; the routine steps of an
  approved task are not asked again — [`docs/decision-digest.md`](docs/decision-digest.md).
