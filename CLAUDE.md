@AGENTS.md

# Claude Code layer

The CLIs are the tooling surface; call them with Bash. The PreToolUse hook refuses a subagent's live
routes; the `ask` list in `.claude/settings.json` prompts on a main-session Edit of a live-surface
file and on the listed live commands. A Bash write to a live-surface file is not checked by either.
Main CLIs: `tools/{roadmap/roadmap,traps/traps,status/status,usage/usage,observe/observe,framework/framework}`,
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
  user quote, a `verbatim` attribution, a `(Recommended)` label, or who picked a model or route. An entry is
  `decided:` only when the user chose it in this session; a session's own design or hypothesis is `proposed:`
  and is re-checked against the code before a run relies on it.

## Item work and cost

The budget is the Claude plan quota (`tools/usage/usage now`). A main session carries one goal - an umbrella
item or a run of related items - from claim to landing: it dispatches the runs, reviews them and lands them. It
ends when the goal is met or the user ends it; parallel goals run in separate sessions.

| work | how |
|---|---|
| a change that needs a server run | `wow_slice` Agent call from the session that claimed the item (opus when the run must find a cause, design a mechanism, or reconstruct retail behavior from videos, guides, logs or images; sonnet when the change and its check are already specified: re-runs, verification, re-records) |
| root-repo tooling | `wow_tooling` Agent call, `isolation: "worktree"` |
| a wide search | `Explore` |
| Warcraft Logs data (a kill, its players, casts, damage, gear) | `tools/wcl-ref/wcl-ref`, `tools/telemetry/telemetry … --ref`, `tools/stage-library/stage-library from-report`, `tools/spawn-recon/spawn-recon logs` |
| a Mythic+ gap against the retail reference (before a fix run's prompt, when reviewing its report) | `tools/mplus-compare/mplus-compare all --ref … --ours … --out DIR` (the `wow-mplus-compare` skill) |
| web research (wowhead, Icy Veins, SimulationCraft, third-party cores, addons) | `tools/research/research "<question>"` with Bash `run_in_background` (Sonnet on the API credits, capped), then read its findings file |
| a wow_slice or wow_tooling run the pace bills to the API (the PreToolUse hook denies the Agent call with `dispatch-redirect` and the command) | run the given `tools/dispatch/dispatch run …` as one Bash call with `run_in_background`; review its report as an Agent run's; `tools/dispatch/dispatch resume <run>` sends a follow-up |
| the state of a running Agent run | `tools/progress/progress` (`--item N`) before reading its transcript |

Concise writing never limits how much code a review or a fix reads.

- **Every `wow_*` Agent call names its item**: exactly one `item N`/`#N` in the description.
- **The weekly pace caps the live `wow_slice` runs per billing** (`tools/usage/usage pace`): a plan session's runs
  count against the plan's cap, a `claude-api` session's against the API credit's cap; the PreToolUse hook refuses
  a run past the session's cap with a `pace-wait` reason and names its room under the cap; the loop keeps working
  and makes the call again when a slice reports or room opens. A goal
  session runs on the plan; the hook sends a run to the API credit when `billing_choice` picks it
  (`tools/dispatch/dispatch`). The host's room for slice worldservers is separate (`tools/usage/usage servers`):
  `./stack.sh up`/`new` and `./dev-loop.sh --stack` exit 3 without it; `--force` is for a person.
- **The Agent prompt is the run's task**: the cause or code path read in this session, the observable, a
  `## Staging` block that starts the parties at the measured window, and a check that names that window and
  ends there - one wave per build, never a fixed-length wave - and the time budget. Nothing is stored as a brief.
- **The session that ran it reviews it** as its critical reviewer: whether the branch's C++ and SQL make
  sense and fix the problem, then the report's claims against the slice's raw logs (the `wow-roadmap` skill).
  A failed run is debugged in this session before the next Agent call.
- **Up to 3 Claude Code sessions work items at once**; the slice worldservers running at once are limited by
  `max_servers` and the available memory (`tools/usage/usage servers`).
