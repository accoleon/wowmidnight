@AGENTS.md

# Claude Code layer

The CLIs are the tooling surface; the docs and skills name them directly, and every
harness file only calls them. Call them with Bash - the hook in `.claude/settings.json` refuses the
noisy and live-surface shapes, with the cheaper route in the reason. The main ones:
`tools/roadmap/roadmap`, `tools/traps/traps`, `tools/status/status`, `tools/usage/usage`, `tools/observe/observe`
(console/db/logs/ready for a slice or live), `./stack.sh`, `./dev-loop.sh --stack`, `./client.sh`,
`tools/framework/framework` (integration/promotion/prune/cores), `tools/sql-migration/wow-sql-migration`,
`tools/bot-config/wow-bot-config`, `dev-tools/wowdb2/bin/wowdb2`, `tools/delegate/delegate`.

Docs written for the omp/pi harness name its wrappers over these same CLIs: the
`wow_stack`/`wow_live`/`wow_client`/`wow_framework`/… devices (`xd://…`), `local://`/`artifact://` files
(here: a scratchpad file), and `task`/`isolated: true` delegation (here: the Agent tool with
`isolation: "worktree"`, or `/dispatch`).

Human-only views (never in the model's context): `/roadmap`, `/wstatus`, `/traps` (the
`.claude/skills/wow-ui` mod) and the status line (`tools/hooks/statusline.sh`: live-vs-`bots` drift,
active slices, open items, quota). Do not re-run those for the human; fetch single records on demand instead.

## Reporting

- **Times to the user are local (America/Los_Angeles), labelled PDT or PST**: the live DB's `NOW()` and
  every roadmap stamp are UTC - convert.

## Delegation and cost

The human is on Claude Max 5x: Claude tokens are the budget, a full day of work is the goal, and quota
that resets unused is wasted. The status line shows the 5h and weekly quota; read `tools/usage/usage now`
only when it is near a limit.

| route | when | how |
|---|---|---|
| Agent tool, in session | short work this session waits on: a search, a tooling change, a slice check | `Explore`, `wow_tooling` (with `isolation: "worktree"`), `wow_slice`; the model is the agent file's |
| `/dispatch N` | a briefed item run | grill the user, write the brief, run `roadmap dispatch ready N --agent A --model M` once the user confirms, tell them to type `/dispatch N`, and stop - the human launches it (the `wow-roadmap` skill) |
| deepseek | only when the quota would run out before it resets | `tools/delegate/delegate --item N <agent> "<brief>"` with Bash `run_in_background: true` and `timeout` unset; read only its report. `--thinking high` for a debugging brief |

- **Write the brief so the executor cannot guess**: the goal, the files, the source map (file:line and
  function names in the source core, located with `rg`), the acceptance command and its expected output,
  and what not to touch. A vague brief costs a second run and a review.
- **Every delegated run names its item**: `delegate --item N`, and `item N`/`#N` in a `wow_*` Agent call's
  description; the PreToolUse hook refuses one without it. The hooks record the run's quota marks and
  hand-back themselves.
- **Reviewing a run** (`work on N` on a `ready-for-review` item, or a `dispatch=review` popup): this session
  is the item's critical reviewer. The hand-back, its `acceptance: pass` and every count in it are claims by
  the model under review; trace each one to sources it could not author - the run's transcript, the slice's
  raw logs, the branch's code - re-check the comparison's baseline, and check whether the run changed its own
  acceptance. A claim that cannot be traced is a finding. End with one verdict against the item's Done-when:
  **solved** -> an `Approve…` digest question naming the item; **needs better guidance** -> `Re-brief` with
  what the brief missed. Only on the user's `Approve…`, run `roadmap queue add N` (the hook refuses it
  otherwise), wait on `roadmap queue wait N` in the background, and report landed/failed. Method: the
  `wow-roadmap` skill, step 5.
- **Verify your own commands by exit status and a grep**, not by reading whole outputs back. This never
  replaces opening a delegate's own outputs in a review.
- **Up to 3 slices active at once**; each holds a datadir and three containers.
- **One item per main session**: every turn re-sends the whole conversation, so a long session makes every
  turn dearer. When an item lands, say the session should end; the roadmap record is the hand-off. Work
  still running in the background (a slice awaiting review/promote) is finished first.
