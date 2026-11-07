@AGENTS.md

# Claude Code layer

The CLIs are the tooling surface; call them with Bash. The PreToolUse hook refuses a subagent's live
routes; the `ask` list in `.claude/settings.json` prompts on a main-session Edit of a live-surface
file and on the listed live commands. A Bash write to a live-surface file is not checked by either.
Main CLIs: `tools/{roadmap/roadmap,traps/traps,status/status,usage/usage,observe/observe,framework/framework,delegate/delegate}`,
`tools/sql-migration/wow-sql-migration`, `tools/bot-config/wow-bot-config`, `dev-tools/wowdb2/bin/wowdb2`,
`./stack.sh`, `./dev-loop.sh --stack`, `./client.sh`.

## Memory and instructions

- **No memory.** The agent never creates memory files and never stores memory, rules or guidance anywhere
  outside the git-tracked instructions, the auto-memory directory included. A decision made for one item
  stays in that item's roadmap record or commit message; it is not a standing rule.
- **Every change to the instructions needs the user's approval first.** Guidance or a rule for CLAUDE.md,
  AGENTS.md, `.claude/agents/`, the skills or `docs/*.md` is written only after the user approves its
  wording.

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

The cost table asks for concise writing; it never limits how much code a review or a fix reads.

- **Every delegated run names its item**: `delegate --item N`, or exactly one `item N`/`#N` in a `wow_*`
  Agent description. A re-run goes through `roadmap dispatch ready N`.
- **Reviewing a run**: the `wow-roadmap` skill, step 5. Review the branch's C++ and SQL as code, then check
  the hand-back's claims against the slice's raw logs; only the user's `Approve…` lets `roadmap queue add N` run.
- **Up to 3 slices active at once** (each holds a datadir and three containers).
- **One item per main session**: when an item lands, say the session
  should end; the roadmap record is the hand-off.
