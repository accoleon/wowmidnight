# progress

`tools/progress/progress` answers "what is the progress?" for the Claude Code Agent runs (`wow_slice`,
`wow_tooling`, any subagent) started from sessions in this repo. It is a plain read: no model call, one
read-only `docker ps` per live slice.

## What it reads

- `<config>/projects/<project-dir>/<session-id>/subagents/agent-<id>.jsonl` and its `agent-<id>.meta.json`
  (`agentType`, `description`, `model`, `finished`). `<config>` is each existing one of `~/.claude-personal`
  and `~/.claude-api` (`--config-dir`, repeatable, overrides). `<project-dir>` is every directory under
  `projects/` whose name starts with the repo root path with `/` and `.` turned into `-` (worktree and
  sub-directory projects share the prefix; `--project-prefix` overrides).
- The first user record is the run's prompt: the item number, the slice name (`Slice name: X`, `slice-iNNNN`,
  `./stack.sh new X`, `stacks/active/X`) and the time budget (`Time budget: 3 h`, `budget: 90 min`,
  `2 h wall clock`, `45 minutes`) come from it; the item number also from the description.
- The runs `tools/dispatch/dispatch` started: each `$RUNTIME_ROOT/dispatch/<run>/meta.json` (`--dispatch-dir`
  overrides) and its session transcript `<config>/projects/*/<session id>.jsonl`. The id is `dispatch-<run>`, the
  item, agent, model and description come from the record, and the run is live while the registry's pid runs
  (`tools/lib/dispatch_registry.py`); a record with no `ended_at` and a dead pid is `[ended: ...]`.
- The slice's container status: `docker ps -a --filter name=wow-<slice>-worldserver --format '{{.Status}}'`.
  No docker, no slice or no container prints `-`.

## Output

One block per run, newest first: `item N · type · model · description`, then started (America/Los_Angeles,
PST/PDT), elapsed, budget and elapsed as a percentage of it, idle (seconds since the last record; `quiet`
when over 10 minutes), tool call count, the last tool calls (Bash command or file path, 100 characters),
the last assistant text line and the slice with its container status. A run whose meta is not finished
is `[ended: interrupted by the user]` when its last transcript row is the harness interruption row (a stopped
run), and `[ended: no write for N min]` when its transcript has not been written for 45 minutes (a slice's longest
quiet wait, a build, is about 30), not live (`run_end` in `tools/lib/claude_sessions.py`, shared with `usage`). A run whose parent Claude Code session has ended is
`[ended: parent session gone]`, not live: the parent is dead when `<config>/sessions/<pid>.json` names its
session id and the pid is gone or has another start time (`procStart` against field 22 of `/proc/<pid>/stat`);
a parent in no registry (a headless `claude -p` run) counts as live only while the transcript was written in
the last 20 minutes (`tools/lib/claude_sessions.py`). A
finished run shows `[done]` and the first line of its final text.

## Flags

| flag | meaning |
|---|---|
| (none) | live runs, plus ended runs within `--since` |
| `--item N` | only runs naming item N, finished ones within `--since` too |
| `--all` | finished runs within `--since` too |
| `--json` | the same data as a JSON list |
| `--since HOURS` | window for finished and ended runs (default 24) |
| `--tail N` | recent tool calls shown (default 3) |

Tests: `tools/progress/tests/selftest.sh` (synthetic transcripts, fake docker, offline).
