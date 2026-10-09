# `.pi/` — the pi coding-agent surface

This repository is driven by two harnesses: the original **oh-my-pi** (`.omp/`) and **pi**
(`.pi/`). Item 376 ported the omp slice tooling so a pi-only session can run the same work without
falling back to raw `bash` or the omp harness. Nothing here owns a rule: every tool shells out to the
**one implementation** the omp tool already used, so the CLI, the guards and the model read the same
answer.

## Layout

| path | what |
|---|---|
| `settings.json` | project pi settings: the discovered-tool list (see *Exposure* below) |
| `extensions/wow_roadmap.ts`, `extensions/roadmap.ts` | the roadmap tool + `/roadmap` command (ported first) |
| `extensions/wow_stack.ts` | per-slice stack: `list`/`new`/`build`/`logs`/`console`/`db`/`bots`/`exec`/`rm` (→ `stack.sh`, `dev-loop.sh --stack`) |
| `extensions/wow_client.ts` | the slice's headless client; the op list is discovered from `./client.sh --ops` |
| `extensions/wow_db2.ts` | client DB2 data (→ `dev-tools/wowdb2`) |
| `extensions/wow_sql_migration.ts` | migration ids / stream safety (→ `tools/sql-migration/wow-sql-migration`) |
| `extensions/wow_live.ts` | the LIVE stack: `db`/`console`/`logs`/`ready` |
| `extensions/wow_status.ts` | one-call status/drift snapshot (→ `tools/status/status.sh`) |
| `extensions/wow_traps.ts` | the trap registry (→ `tools/traps/traps`) |
| `extensions/lib/observe.ts` | the pty console idiom + whole-file log scan, shared by `wow_stack`/`wow_live` |
| `extensions/lib/subagent_guard.ts` | refuses the live-surface routes inside a subagent |
| `extensions/task/` | the `task` delegation (single/parallel/chain), from pi's subagent example |
| `extensions/task/supervisor.ts` | the subprocess supervisor: bounded TERM->SIGKILL (process exit tracked apart from stream close), POSIX process-group kill, per-child timeout/cancel/spawn failures |
| `agents/wow_slice.md` | the slice agent: owns `stacks/active/<slice>/` and nothing else |
| `agents/wow_tooling.md` | source-only implementer pinned to `deepseek/deepseek-flash`, low thinking; requires an assigned isolated root-tooling worktree |
| `extensions/tests/` | bun selftests, wired into `./check.sh` (both tiers) |

## Exposure

`tool_search` and the three workhorses — `task`, `wow_stack`, `wow_live` — are active at startup
(`settings.json`). Everything occasional (`wow_roadmap`, `wow_client`, `wow_db2`, `wow_sql_migration`,
`wow_status`, `wow_traps`) is registered `deferred`, so its schema stays out of every prompt and the
model reaches it through `tool_search`. This mirrors omp's `xdevInlineDevices: ["wow_live", "wow_stack"]`
policy: the two tools that replaced ~15% of main-session bash load eagerly, the rest on demand.

## Delegation

`task` spawns a separate `pi` process (`--mode json -p --no-session`) per subagent, with the agent's
own system prompt, model/thinking level and `--tools` allowlist. Project agents load from
`.pi/agents/`; the two here are `wow_slice` (owns one slice stack end to end) and `wow_tooling`
(source-only, pinned to `deepseek/deepseek-flash` at low thinking, for root-repo tooling in an
assigned isolated worktree). The child is marked `WOW_SUBAGENT=<agent>`, which
`lib/subagent_guard.ts` reads to refuse `wow_live console` (and any future integration/promotion
route) from inside a slice.

A child that exceeds the runtime cap (default 50 min, the omp `task.maxRuntimeMs` policy) is
terminated by `task/supervisor.ts`: a group `SIGTERM`, then a `SIGKILL` after a 5 s grace if the
group (or, on Windows, the direct child) is **still alive after the grace** — never `proc.killed`,
which flips on signal send. Process exit (`exit`) is tracked separately from stdio closure (`close`),
so a leader that exits on SIGTERM still has its same-group descendants escalated, and the wait is
bounded. On POSIX the child is spawned detached, so the group kill reaches same-group descendants (a
wrapper script, a `tail -f`) even after the leader exits; a descendant that deliberately escapes the
group (`setsid`/`detached`) is not sandboxed. Group liveness distinguishes `ESRCH` (the group is
gone) from `EPERM`/other failures (the group may still exist), and a signal that cannot be delivered
is reported in the result's `terminationError` rather than silently swallowed. On Windows there are
no process groups here, so only the direct child is signalled and a detached descendant can outlive
it.

Timeout, cancellation and spawn failure are **per-child `SingleResult` failures**, not thrown errors:
a parallel batch still reports every successful sibling (`isError` is true if any child failed) and a
chain stops at the failed step. Unknown agents and invalid request shapes are errors too. Partial
output/usage accumulated before a kill is preserved in the result. The offline supervisor behaviour
(TERM-ignoring child and descendant, leader-exit, aborts, malformed JSONL, mixed batches) is pinned in
`.pi/extensions/tests/task.ts` against a fake child executable — no model or live stack.

Differences from the omp agent to keep in mind:

- pi's built-in tools are `read`, `write`, `edit`, `grep`, `find`, `ls`, `bash` (omp used `glob`).
- There is no `yield` tool: the agent finishes with a final Markdown report (`## Summary`, `## Slice`,
  `## Branch`, `## Changes`, `## Evidence`, `## Blockers`).
- The slice contract, SQL rules and evidence-path rules are unchanged — they are the same
  `AGENTS.md` safety contract.

## Verify

```bash
./check.sh --fast          # includes .pi/extensions/tests/{roadmap,tools,task}.ts
```

`tools/tests/tool-load-smoke.sh` also imports every `.pi/extensions/*.ts` and
`.pi/extensions/*/index.ts`, so an unparseable extension fails the suite instead of silently
disappearing.
