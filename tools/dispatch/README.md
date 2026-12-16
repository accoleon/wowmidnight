# dispatch

Runs a `wow_slice` or `wow_tooling` job as a headless `claude-api` process, billed to the API credit. An Agent-tool
subagent always bills the way its parent session does, so a plan session cannot put an Agent call on the API.
This tool starts the run as a separate process instead.

```
tools/dispatch/dispatch run --agent wow_slice --model opus --description "item N: slice run" --prompt-file task.md
tools/dispatch/dispatch resume <run-prefix> --prompt "Follow-up: ..."
tools/dispatch/dispatch list [--item N] [--json]
tools/dispatch/dispatch show <run-prefix | session id>
```

The main session runs `run` (or `resume`) as one Bash call with `run_in_background`. The command blocks until the
run ends, so its exit notification wakes the session. It then prints:

```
report: $RUNTIME_ROOT/dispatch/<run>/report-1.md
session: <uuid>
cost: $1.2500 (cap $5)
status: ok (exit 0)
worktree: <path> (branch work/<name>)      # wow_tooling only
```

## run

- Starts `claude-api -p --agent <agent> --model <model> --session-id <uuid> --max-budget-usd <cap>
  --output-format json --permission-mode auto --permission-prompts none --tools <the agent file's tools:>`.
  The prompt goes on stdin. `CLAUDE_PROJECT_DIR` is not passed down, so the run's hooks resolve from its own cwd.
- `--description` (else the prompt) names exactly one item (`item N` / `#N`).
- **Cap:** `--max-budget-usd`, else `dispatch_cap_usd[<model>]` from `$RUNTIME_ROOT/usage/api-credit.json`
  (carried in `usage pace --json`; default `{"opus": 10, "sonnet": 5}`; the same defaults apply when the pace
  cannot be read).
- **Room:** the run is refused (exit 2) when `usage pace --json` cannot be read or its `api_slice_room` is 0 or
  less. `--ignore-room` starts it anyway. The same gate applies to both agents and to `resume`.
- **cwd:** a `wow_slice` run starts in the main checkout. A `wow_tooling` run gets its own worktree, the same way an
  Agent call with `isolation: "worktree"` does: `tools/isolate/isolate create dispatch-i<item>-<id> --ref main`,
  which makes `.claude/worktrees/<name>` on branch `work/<name>`. The prompt gets a closing line that names the
  worktree. `framework land <name> --item N` lands it.
- **Permission mode:** `auto` (default). The auto-mode classifier and the project's `deny`/`ask` rules review each
  call, the same as an Agent-tool run of an auto-mode session. `--permission-prompts none` denies anything that
  would prompt, so nothing waits for a person. `--permission-mode dontAsk` pre-approves the agent's tool list
  (`--allowedTools`) and denies everything else, with no classifier. Use it only if auto mode is unavailable to the
  API key. In both modes the PreToolUse hook guards the session as the agent's own (`agent_type` set, no
  `agent_id`): it refuses the live routes and enforces the slice rules. It reads the task's `## Staging` from the
  session's own transcript.
- `--timeout-min` (default 360) kills the process tree. So does a SIGTERM or Ctrl-C to the dispatcher; the
  invocation still gets its registry entry and ledger row (status `killed`).

## The run dir and the registry

`$RUNTIME_ROOT/dispatch/<UTC stamp>-<agent>-i<item>-<id>/` holds `prompt-<n>.md`, `out-<n>.json` (the raw
`--output-format json` output), `err-<n>.log`, `report-<n>.md` (the result text, or a `(no result: ...)` line with
the stderr tail) and `report.md` (a copy of the latest report). `<n>` is 1 for `run` and counts up with each
`resume`. `meta.json` is the registry record (`tools/lib/dispatch_registry.py`): agent, model, item,
description, session id, config dir (`~/.claude-api`), cwd, worktree/branch, status, `cost_usd` (the sum over the
invocations) and `invocations` (one per run/resume: times, exit code, status `ok|cap|failed|timeout|killed`, cost, cap,
report). While the `claude-api` process runs, `pid` and `proc_start` are set and `ended_at` is null. A run is
live only while that pid exists with that start time, so a killed dispatcher leaves no live run. The hook's
redirected prompts go in `$RUNTIME_ROOT/dispatch/prompts/`.

- **Ledger:** every invocation appends one row: `usage ledger add --tool dispatch-<agent> --cost <total_cost_usd>
  --model <model> --note "<run> #<n> <status>"`. A run that hits the cap or fails still writes its row. When the
  output reports no cost (a crash), the row has cost 0 and the note `cost unknown: no result`. A `-p` session has
  no status line, so its spend is never counted twice.
- **Live count:** `usage pace` adds the live `wow_slice` dispatched runs to `live_slices_api`, so they use up
  `api_slice_room`. `wow_tooling` runs count nowhere, dispatched or not, the same as Agent-tool runs.
- **Discovery:** `tools/progress/progress` (`--item N`) and `usage agents N` list dispatched runs from the registry
  and their session transcripts (`<config_dir>/projects/*/<session id>.jsonl`). Their id is `dispatch-<run>`.
  `usage agents` adds `dispatch_run`, `live` and `usd` (the run's ledger cost).

## resume

`resume <run> --prompt-file F | --prompt TEXT [--model M]` continues the same session (`--resume <session id>`, in
the run's cwd) under a fresh cap. A live run is refused. The follow-up's cost is its own ledger row. `total_cost_usd`
of a resumed `-p` process counts only that process's spend.

## The redirect

The PreToolUse hook (`tools/hooks/claude-pretooluse.ts`) denies a `wow_slice` or `wow_tooling` Agent call from a
session that is not on the API when all of these hold:

- `usage pace --json` has `billing_choice` api;
- `api_slice_room` is above 0;
- the call's `model` is opus or sonnet (none means sonnet, the agent files' default).

The hook writes the call's prompt under `$RUNTIME_ROOT/dispatch/prompts/`. The denial carries the exact `dispatch
run` command (agent, model, description, prompt file) to run with `run_in_background`. An unreadable pace, an
API session, a room of 0 or a failed prompt write leaves the Agent call to the plan's own guard (the slice cap's
ask, or allow).

## Exit status

0 the run produced a result; 1 it failed, hit the cap or timed out (the report says which); 2 a usage error or a
refusal (`dispatch: <reason>` on stderr).

Tests: `tools/dispatch/tests/selftest.sh` (fake `claude-api`, `usage` and `isolate` on PATH; no model call).
