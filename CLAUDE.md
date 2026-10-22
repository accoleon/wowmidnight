@AGENTS.md

# Claude Code layer

The CLIs are the tooling surface; the docs and skills name them directly, and every
harness file only calls them. Call them with Bash - the PreToolUse hook refuses the noisy shapes (with the
cheaper route in the reason) and a subagent's live routes; in the main session a live-surface change is
an `ask` permission prompt to the human (`.claude/settings.json`). The main ones:
`tools/roadmap/roadmap`, `tools/traps/traps`, `tools/status/status`, `tools/usage/usage`, `tools/observe/observe`
(console/db/logs/ready for a slice or live), `./stack.sh`, `./dev-loop.sh --stack`, `./client.sh`,
`tools/framework/framework` (integration/promotion/prune/cores), `tools/sql-migration/wow-sql-migration`,
`tools/bot-config/wow-bot-config`, `dev-tools/wowdb2/bin/wowdb2`, `tools/delegate/delegate`.

`trinitycore/` is gitignored, so Grep/`rg` from the repo root skip it: pass a path under `trinitycore/src/...`.

Human-only views (never in the model's context): `/roadmap`, `/wstatus`, `/traps` (the
`.claude/skills/wow-ui` mod) and the status line (`tools/hooks/statusline.sh`: live-vs-`bots` drift,
active slices, open items, quota). Do not re-run those for the human; fetch single records on demand instead.

## Reporting

- **Times to the user are local (America/Los_Angeles), labelled PDT or PST**: the live DB's `NOW()` and
  every roadmap stamp are UTC - convert.

## Roadmap records

- **A roadmap record states facts and decisions in neutral words**: item fields, briefs, verify plans and
  verify runs. A decision is written as the decision itself (`scope = X; acceptance = Y`), a requirement or
  observation as a plain statement. A record never quotes the user, never carries a `verbatim` attribution or
  a `(Recommended)` option label, and never records who picked a model, route or dispatch.

## Delegation and cost

The human is on Claude Max 5x: Claude tokens are the budget, a full day of work is the goal, and quota
that resets unused is wasted. Before choosing the deepseek route, read `tools/usage/usage now`.

| route | when | how |
|---|---|---|
| Agent tool, in session | short work this session waits on: a search, a tooling change, a slice check | `Explore`, `wow_tooling` (with `isolation: "worktree"`), `wow_slice` (sonnet; pass opus for a debugging brief); otherwise the model is the agent file's |
| `/dispatch N` | a briefed item run | grill the user, write the brief, run `roadmap dispatch ready N --agent A --model M` once the user confirms, tell them to type `/dispatch N`, and stop - the human launches it (the `wow-roadmap` skill) |
| deepseek | only when the quota would run out before it resets | `tools/delegate/delegate --item N <agent> "<brief>"` with Bash `run_in_background: true` and `timeout` unset; read only its report. `--thinking high` for a debugging brief |

- **Write the brief so the executor cannot guess**: the goal, the files, the source map (file:line and
  function names in the source core, located with `rg`), the acceptance command and its expected output,
  and what not to touch. A vague brief costs a second run and a review.
- **Every delegated run names its item**: `delegate --item N`, and exactly one `item N`/`#N` in a `wow_*`
  Agent call's description; the PreToolUse hook refuses one without it, and refuses a `wow_*` Agent run of an
  item that already has a run - a re-run goes through `roadmap dispatch ready N`. The hooks record the run's
  quota marks and hand-back themselves.
- **Reviewing a run** (`work on N` on a `ready-for-review` item, or a `dispatch=review` popup): the
  `wow-roadmap` skill, step 5. The hand-back's claims are the reviewed model's - trace each to the transcript,
  the raw logs and the branch's code; only the user's `Approve…` lets `roadmap queue add N` run.
- **Verify your own commands by exit status and a grep**, not by reading whole outputs back. This never
  replaces opening a delegate's own outputs in a review.
- **Up to 3 slices active at once**; each holds a datadir and three containers. `roadmap dispatch` caps
  running dispatched runs at 3 as well.
- **One item per main session**: every turn re-sends the whole conversation, so a long session makes every
  turn dearer. When an item lands, say the session should end; the roadmap record is the hand-off. Work
  still running in the background (a slice awaiting review/promote) is finished first.
