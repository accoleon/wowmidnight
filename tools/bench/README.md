# bench — baseline transcript metrics (roadmap item 387)

`bench` is a stdlib-only Python CLI that reads Claude Code session transcripts and prints the
baseline cost/context metrics item 387 asks for. It makes no model calls and never writes anything.

## Commands

| command | what it prints |
|---|---|
| `bench sessions [--dir D] [--json]` | one row per main session (top-level `*.jsonl` in `D`) |
| `bench session <id-prefix> [--dir D] [--json]` | one main session plus its `subagents/agent-*.jsonl` as child rows |
| `bench delegate [--json]` | finished delegate runs from the roadmap `item_runs` table (`source` = `delegate:*`) |
| `bench commands [--dir D] [--top N] [--words W] [--json]` | top Bash command shapes by summed `tool_result` bytes (main sessions + subagents; default N=15, W=2) |

Default `--dir` is `~/.claude-personal/projects/-home-accoleon-wowmidnight/`. Input shape: top-level
`*.jsonl` are main sessions; `<sessionId>/subagents/agent-*.jsonl` (+ `.meta.json`) are subagent runs.
A line that is not valid JSON is counted in `malformed_lines` and skipped; unknown line types
(`attachment`, `system`, `mode`, …) are ignored. Exit 1 is never used: `0` ok, `2` usage/unknown id.

## Metrics (one line each)

| metric | definition |
|---|---|
| `wall_s` | seconds from the first to the last timestamp in the file |
| `assistant_calls` | count of `assistant` lines with `message.usage`, deduped by `message.id` (which Claude Code repeats across per-block lines) |
| `tool_calls` | count of `tool_use` content blocks (deduped by `tool_use.id`) |
| `tool_errors` | count of `tool_result` blocks with `is_error: true` |
| `retries` | `tool_use` blocks whose `name` + `input` equals an earlier one in the same session |
| `start_context_tokens` | `input_tokens + cache_creation + cache_read` of the first assistant usage |
| `result_bytes` | total UTF-8 bytes of all `tool_result` content (str, or list of `{text}`) = model-visible tool output |
| `input_uncached` | sum of `input_tokens + cache_creation_input_tokens` |
| `cache_read` | sum of `cache_read_input_tokens` |
| `cache_hit_pct` | `cache_read / (cache_read + input_tokens + cache_creation) * 100` (round 2) |
| `output_tokens` | sum of `output_tokens` |
| `models` | distinct `message.model` values seen in the file |
| `top_tools` | top 5 tool names by summed `result_bytes` (tool name resolved through its `tool_use.id`) |
| `commands` | per-Bash-command-shape `count`, `result_bytes`, `max_result_bytes` over main sessions + subagents (item 426: evidence for noise-guard hook rules); the shape (JSON key `program`) is taken from `input.command` with leading `cd … &&`/`cd …;` and `VAR=…` assignments stripped, then the program plus up to W-1 following bare-word subcommands, stopping at the first flag/path (`git status -s` → `git status`, `git -C t show` → `git`, `cat a/b` → `cat`; `--words 1` = program only); result bytes resolved through `tool_use.id`, sorted total desc |
| `malformed_lines` | JSON lines that failed to parse (never fatal) |

## Delegate data

`tools/delegate/delegate` already records each finished run in the roadmap: `roadmap run add <id>`
writes an `item_runs` row with `source = delegate:<log>` (model, route, agent, tool calls, `usd_api`)
and the item's quota mark contributes the wall-clock `duration_s`. `bench delegate` reads those rows
via `tools/roadmap/roadmap run list --json` and joins the `mark:*` run row for duration when the
delegate row has none. If no `delegate:*` row exists it prints exactly

    no persistent delegate run data; see item_runs via `roadmap cost <id>`

and exits 0. It never invents data and does not modify `delegate`.

## Not covered by this baseline pass

Item 387 also names these metrics; this pass does **not** implement them:

- orphan processes / stacks (live process and container accounting),
- build-vs-model wait (how much wall time was build vs model),
- per-item wall time (clocks attached to a roadmap item across sessions),
- delegate-vs-subagent-vs-main comparison (the three execution shapes side by side),
- proposals (derived recommendations from the metrics).

## Test

`tools/bench/tests/selftest.sh` builds a synthetic transcript dir in a `mktemp` dir and asserts the
exact metric values above with `python3` extraction through the repo shell harness; no network and no
model calls. It also asserts a malformed line is counted without crashing.
