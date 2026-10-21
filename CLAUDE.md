@AGENTS.md

# Claude Code layer

The CLIs are the tooling surface; the docs and skills name them directly, and every
harness file only calls them. Call them with Bash - the hook in `.claude/settings.json` refuses the
noisy and live-surface shapes, with the cheaper route in the reason. The main ones:
`tools/roadmap/roadmap`, `tools/traps/traps`, `tools/status/status`, `tools/usage/usage`, `tools/observe/observe`
(console/db/logs/ready for a slice or live), `./stack.sh`, `./dev-loop.sh --stack`, `./client.sh`,
`tools/framework/framework` (integration/promotion/prune/cores), `tools/sql-migration/wow-sql-migration`,
`tools/bot-config/wow-bot-config`, `dev-tools/wowdb2/bin/wowdb2`, `tools/delegate/delegate`.

A name only the history still uses: `wow_stack`/`wow_live`/`wow_client`/`wow_framework`/… are the omp/pi
wrappers over those same CLIs, `xd://`/`local://`/`artifact://` are omp URL schemes (a scratchpad file
here), and `task`/`isolated: true` are omp/pi delegation (here: `tools/delegate/delegate`, or the Agent
tool with `isolation: "worktree"`).

Human-only views (never in the model's context): `/roadmap`, `/wstatus`, `/traps` (the
`.claude/skills/wow-ui` mod) and the status line (`tools/hooks/statusline.sh`: live-vs-`bots` drift,
active slices, open items). Do not re-run those for the human; fetch single records on demand instead.

## Reporting and corrections

- **Times to the user are local, labelled PDT** (user 2026-10-13); the live DB's `NOW()` and every roadmap
  stamp are UTC - convert (UTC-7).
- **A correction lands where it governs, never in Claude Code's memory** (user 2026-10-19: "why are you
  storing specification for roadmap items in there instead of the roadmap item?"; item 664: "I keep telling
  you to update the skills but it does not seem to happen?"). An item's facts go in the item (`record`,
  `brief`); a rule for slice runs goes in the `<engine>` block of `.claude/agents/wow_slice.md` (and the
  `.omp/`/`.pi/` copies) plus a trap record; a workflow rule goes in its skill or doc - in the same session.
  Memory (`~/.claude-personal/.../memory/`) reaches no subagent, tool or other harness.

## Cost routing (user, 2026-10-10: "prefer to use a claude subagent if there is usage remaining, and when the the estimated rate of usage will allow for efficient use before reset. use deepseek only when the estimated usage/rate of usage will hit claude usage limits.")

The human is on Claude Max 5x (user, 2026-10-13: upgraded from Pro): Claude tokens are still the budget, a
full day of work is the goal. `usage` percentages are of the current plan's windows; the per-run 5h figures
recorded before 2026-10-13 are Pro-relative (about 5x larger than the same run costs now).

- **Route by quota left and burn rate** (user, 2026-10-10, replacing the deepseek-first default): before
  every delegation or model choice, read `tools/usage/usage now` (5h % + reset, weekly % + reset) and
  `tools/usage/usage route <est>` (`tooling`, `followup`, `slice` or a percent), and say the reading and
  the choice in one line. **Default to a Claude subagent** (`wow_slice`, `wow_tooling`; sonnet when the
  task needs judgement) whenever quota is left and the projected rate of use fits before the reset;
  quota that resets unused is wasted. **Use deepseek only when** the projection (current % + the queued
  work's estimate) would hit the 5h or weekly limit before it resets.
- **The deepseek route** (the overflow valve): `tools/delegate/delegate <agent> "<brief>"` - pi on
  `deepseek/deepseek-flash` (~$0.001/turn, billed outside Claude). Run it with Bash
  `run_in_background: true` and `timeout` unset; you are notified when it ends and read only its
  report. `--thinking high` for a debugging brief; `--model` to pick another pi model.
- **The Claude background route** (item 572): `tools/delegate/delegate --route claude --item N <agent>` -
  a background `claude -p` on `~/.claude-personal` (agent `.claude/agents/<agent>.md`, model = `--model`,
  else the agent's, else sonnet), billed to the Max plan, run with `run_in_background: true`. It takes
  **no task text**: the task is the item's brief, `tools/roadmap/roadmap brief show N` (versioned in
  `item_briefs`; `brief set N --file F`, `edit`, `log`); delegate refuses to launch (exit 2) without
  one. The run saves its hand-back as
  the next rev (`--source handback`); read that, not the transcript, to brief the follow-up. It runs
  with `bypassPermissions` (user 2026-10-16: an allow-list miss in `-p` stalls silently); the PreToolUse
  hook still enforces the contract, `wow_tooling` is refused without a worktree `--cwd`, and any denial
  heads the report and lands in `item_runs.denials`. The row records the exact `model_id` and the
  per-model split (`roadmap cost --by-model`).
- **Fire-and-forget dispatch** (item 574): grill + write the brief in the main session, `roadmap dispatch ready N
  --agent A --model M` once the user confirms, then tell them `/dispatch N` and stop - the run is detached
  (`roadmap dispatch launch`, quota-gated, 3 at once) and returns as `review`/`failed` with a popup (the reviewing session reviews it critically, puts the findings to the user
  in one AskUserQuestion naming the item, and only on their `Approve…` runs `roadmap queue add N` - the hook refuses it
  otherwise; the merge queue `tools/queue/drain` lands it with the slice's stack still held - no reap, no manual
  integrate; nothing is enqueued unreviewed; the session then waits on `roadmap queue wait N` in the background and
  reports landed/failed - the drainer itself tells no session); flow in
  `.omp/skills/wow-roadmap/SKILL.md`.
- **Write the brief so the executor cannot guess**: the goal, the files, the acceptance command and
  its expected output, what not to touch. A vague brief costs a second run and a review. A port brief
  carries the **source map** (file:line and function names in the source core, located by the main
  session with `rg`), and a follow-up run's brief cites the previous run's hand-back rev (`roadmap brief show N --rev R`)
  (item 452: late source reads were 14-25% of slice context, and item 448's five runs re-read the same code).
  A **re-brief** states what the previous run actually did (from its transcript, the slice's logs and the
  diff, not its hand-back) and what the new brief changes because of it (user 2026-10-19).
- **Every delegated run names its item**: `delegate --item N`, and `item N`/`#N` in an Agent call's description - the
  PreToolUse hook refuses a `delegate` without `--item` and a `wow_*` Agent call without an item. Both open
  the item's mark themselves (`usage mark N start --if-absent --route/--model/--agent`). Main-session-only
  work is marked too: a prompt naming one open item (`item N`/`#N`/`work on N`/a bare open number) opens or
  resumes its `main` segment and closes the session's other ones (UserPromptSubmit hook), SessionEnd
  closes them, and `record` with no mark rebuilds one from the transcript + quota history. The run's end is
  marked automatically (`usage handback`, from the `SubagentStop` hook and `delegate`), and every `roadmap record <id>` rewrites the item's
  `pro 5h a→c% … (run …, after …) [mark …]` segment, so the orchestration after the run (review,
  integrate, promote) is counted too; the mark is consumed when the item goes delivered/closed.
- **`work on N` on a `ready-for-review` item makes this session its critical reviewer** (user 2026-10-18:
  "the main session is the critical reviewer that will review all relevant evidence/work/output from the
  dispatched item, seeking to prove that the item is either solved or actually needs better guidance to
  solve"). The claim (`reviewing`) is a review, not a hand-off: read *all* of it - the hand-back, the diff, the
  run's own logs/traces/outputs, the evidence set, the acceptance command's real output - and drive it to one
  of two proven verdicts against the item's Done-when: **solved** (every claim traced to raw evidence, baseline
  valid, acceptance unchanged) -> `Approve…`, or **needs better guidance** (name what the brief missed or got
  wrong, with the evidence that shows it) -> `Re-brief` with that guidance. "Looks fine" is not a verdict;
  a claim you could not trace is a finding. Method: `wow-roadmap` skill, step 5.
  **Assume nothing - not success, not failure** (user 2026-10-18: "the majority of dispatched items seem to be
  idling in the slice, not doing work, then hallucinating evidence that the reviewer does not review, simply
  taking it as truth. That needs to stop."). `review`/`failed`, the hand-back, `acceptance: pass` and every
  count in them are the run's *claims*, written by the model under review. Rebuild
  what actually happened from sources the model could not author: the run's transcript (`Transcript:` /
  `## Run timeline` in the hand-back; `~/.cache/wowmidnight/delegate/*-<agent>.jsonl`) - which tool calls
  ran, their real outputs, where the wall time went (idle sleeps/waits vs work) - the slice's own
  `Server.log`/`Bots.log` (`tools/observe/observe <slice> logs --match count --grep RE`), and the branch's
  code (`git show`). A number in the evidence that no tool output in the transcript produced is fabricated
  until shown otherwise, and the review says so; a run that mostly waited is reported as such, whatever its
  hand-back says.
- **Up to 3 slices active at once** (user, 2026-10-13: "have up to 3 slices active/concurrent"); the
  quota routing above still applies to each launch, and each slice still holds a datadir and three containers.
- **One item per main session** (user, 2026-10-15, item 458: "Fresh session per item"): every turn
  re-sends the whole conversation, and turns at >=250k context were 29% of main turns but 57% of main
  context (`tools/usage/transcript-audit --main --turns`). When an item lands, end the session and start
  the next item fresh; the roadmap record is the hand-off. Work still running in the background (a slice
  awaiting review/promote) is the exception - finish it first, then say the session should end.
- **Verify a command by exit status and a grep**, not by reading whole outputs back. That rule is for
  *your own* commands, never a substitute for **reviewing a delegate's run** (user 2026-10-18, item 687:
  six runs were approved from counts while the comparison's baseline had been invalid since run 2, and the
  roadmap record said so). A review opens the run's own outputs - the failing cases, their routes/traces/
  logs - and re-checks the comparison's **baseline** (is the reference itself measured with today's
  inputs and fixes?) before reading the run's conclusions or the record's framing; it tests the next
  hypothesis offline before any rerun (`wow-roadmap` skill, review step). `git show --stat` and the
  reported evidence lines are where a review starts, not what it is.
