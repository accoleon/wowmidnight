@AGENTS.md

# Claude Code layer

The CLIs are the tooling surface; call them with Bash. The PreToolUse hook refuses noisy shapes and a
subagent's live routes, and a main-session live-surface change is an `ask` prompt (`.claude/settings.json`).
Main CLIs: `tools/{roadmap/roadmap,traps/traps,status/status,usage/usage,observe/observe,framework/framework,delegate/delegate}`,
`tools/sql-migration/wow-sql-migration`, `tools/bot-config/wow-bot-config`, `dev-tools/wowdb2/bin/wowdb2`,
`./stack.sh`, `./dev-loop.sh --stack`, `./client.sh`.

`trinitycore/` is gitignored, so Grep/`rg` from the repo root skip it: pass a path under `trinitycore/src/...`.

`/roadmap`, `/wstatus`, `/traps` and the status line are human-only views (never in your context): do not
re-run them for the human; fetch single records on demand.

## Reporting

- **Times to the user are local (America/Los_Angeles), labelled PDT or PST**: the live DB's `NOW()` and
  roadmap stamps are UTC - convert.

## Roadmap records

- **A roadmap record states facts and decisions in neutral words** (`scope = X; acceptance = Y`): never a
  user quote, a `verbatim` attribution, a `(Recommended)` label, or who picked a model, route or dispatch.

## Delegation and cost

The budget is the Claude plan quota; `tools/usage/usage route` picks the route for a run.

| route | when | how |
|---|---|---|
| Agent tool | short work this session waits on | `Explore`, `wow_tooling` (`isolation: "worktree"`), `wow_slice` (sonnet; opus for a debugging brief) |
| `/dispatch N` | a briefed item run | the `wow-roadmap` skill; the human launches it |
| deepseek | `usage route` answers `deepseek` | `tools/delegate/delegate --item N <agent> "<brief>"`, Bash `run_in_background: true`, no `timeout`; read only its report; `--thinking high` for debugging |

- **Write the brief so the executor cannot guess**: goal, files, source map (file:line + function names
  located with `rg`), acceptance command and expected output, what not to touch.
- **Every delegated run names its item**: `delegate --item N`, or exactly one `item N`/`#N` in a `wow_*`
  Agent description. A re-run goes through `roadmap dispatch ready N`.
- **Reviewing a run**: the `wow-roadmap` skill, step 5. Trace each hand-back claim to the transcript, raw
  logs and branch code; only the user's `Approve…` lets `roadmap queue add N` run.
- **Verify your own commands by exit status and a grep**, not by reading whole outputs back (never a
  substitute for opening a delegate's outputs in a review).
- **Up to 3 slices active at once** (each holds a datadir and three containers).
- **One item per main session**: when an item lands (and background work is finished), say the session
  should end; the roadmap record is the hand-off.
