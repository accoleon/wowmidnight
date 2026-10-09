@AGENTS.md

# Claude Code layer

The CLIs are the tooling surface (user, 2026-10-09); the docs and skills name them directly, and every
harness file only calls them. Call them with Bash - the hook in `.claude/settings.json` refuses the
noisy and live-surface shapes, with the cheaper route in the reason. The main ones:
`tools/roadmap/roadmap`, `tools/traps/traps`, `tools/status/status.sh`, `tools/usage/usage`, `tools/observe/observe`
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

## Cost routing (user, 2026-10-08: "Cost effectiveness is paramount")

The human is on Claude Pro: Claude tokens are the scarce resource, a full day of work is the goal.

- **Delegate the mechanical work off Claude.** A slice run (stand up, build, observe, commit, reap) and a
  well-specified source-only tooling change go to `tools/delegate/delegate <agent> "<brief>"` - pi on
  `deepseek/deepseek-flash` (~$0.001/turn, billed outside Claude). Run it with Bash
  `run_in_background: true` and `timeout` unset; you are notified when it ends and read only its
  report. A tooling brief gets its own worktree first:
  `git worktree add .claude/worktrees/<name> -b tooling/<name>` then `--cwd .claude/worktrees/<name>`.
  `--thinking high` for a debugging brief; `--model` to pick another pi model.
- **Write the brief so the cheap model cannot guess**: the goal, the files, the acceptance command and
  its expected output, what not to touch. A vague brief costs a second run and a Claude review.
- **Claude subagents are the fallback**, not the default: use one (`wow_slice` = sonnet,
  `wow_tooling` = haiku) only when a delegate run failed twice or the task needs Claude-grade
  judgement. Never fan out Explore/general-purpose agents for a search Grep/Glob answers directly.
- **Route by quota** (provisional, user 2026-10-09): before delegating, run `tools/usage/usage route <est>`
  (`tooling`, `followup`, `slice` or a percent) and follow it. **Every delegated run names its item**
  (user 2026-10-09): `delegate --item N`, and `item N`/`#N` in an Agent call's description - the
  PreToolUse hook refuses a `delegate` without `--item` and a `wow_*` Agent call without an item. Both open
  the item's mark themselves (`usage mark N start --if-absent --route/--model/--agent`). Main-session-only
  work is marked too: a prompt naming one open item (`item N`/`#N`/`work on N`/a bare open number) opens or
  resumes its `main` segment and closes the session's other ones (UserPromptSubmit hook), SessionEnd
  closes them, and `record --commit` with no mark rebuilds one from the transcript + quota history. The run's end is
  marked automatically (`usage handback`, from the `SubagentStop` hook and `delegate`), and every `roadmap record <id> --commit` rewrites the item's
  `pro 5h a→c% … (run …, after …) [mark …]` segment, so the orchestration after the run (review,
  integrate, promote) is counted too; the mark is consumed when the item goes delivered/closed.
- **One slice at a time** unless the user asks for parallel work.
- **Read narrow**: `roadmap show <id>` not `list`, `observe … --match count` before a log dump,
  `offset/limit` on the big docs, `--help`/`--ops` instead of reading `stack.sh`/`client.sh`/`dev-loop.sh`
  (80+ KB each).
- **Verify by exit status and a grep**, not by reading whole outputs back; review a delegate's work
  with `git -C <tree> show --stat` and the evidence lines it reported before opening files.
