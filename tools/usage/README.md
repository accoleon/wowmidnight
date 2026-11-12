# usage

`tools/usage/usage` (stdlib Python) meters the Claude plan quota from the status
line's cache (`$WOW_STATE_DIR/statusline-input.json`, default `~/.cache/wowmidnight`).

| command | does |
|---|---|
| `usage now [--json]` | 5h / weekly percent, resets, reading age (warns on stderr >120 s) |
| `usage mark <item> start\|show` | open (or resume) the item's main mark, `$STATE/usage-marks/<item>.json` (local, not committed); `start` takes `--model M` and `--from-transcript [--transcript P]`; `--route main` is accepted and ignored |
| `usage handback <item>` | close that item's open main segment (no item = exit 2; no mark = exit 2). `--main [--session S]` closes every open main segment (of that session) |
| `usage delta <item> [--consume]` | `pro 5h 26→31% wk 8→9%` since the mark's first reading, or "5h window reset during run" |
| `usage delta <item> --json` | one entry per main segment: `started_at`, `ended_at`, `model`, `usd`, `duration_s`, `note`, `models` |
| `usage agents <item> [--json]` | the Agent-tool subagent transcripts that name the item (see below) |
| `usage on-prompt` / `on-session-end` | the UserPromptSubmit / SessionEnd hooks |

No `rate_limits` in the input (API-key session) -> "unavailable", exit 3.

Test: `tools/usage/tests/selftest.sh`.

## Run rows

Every mark is a main mark: its `segments` (`[{start, end}]`, `end` null while open) hold the status line's
`cost.total_cost_usd`, `session_id` and `model.id` at each end. The status line's `cost.total_cost_usd` of a main
session includes the spend of that session's Agent-tool subagents, so a segment's `usd` already contains an
in-session slice or tooling run. `usd` is only a difference inside one `session_id` (else null, note
`session changed`). `usage delta <item> --json` carries no quota percent.

`usage on-prompt` (UserPromptSubmit) opens/resumes the item's segment when a prompt names one open item and closes
the session's other open segments; `usage on-session-end` (SessionEnd) closes the session's. The status line appends
each reading to `$STATE/usage-history.jsonl` (~1 week), and `mark <item> start --from-transcript [--transcript P]`
(run by `roadmap record` when no mark exists) opens the mark at the first transcript prompt naming the item, priced
from that history.

`usage agents <item> --json` lists every `<config>/projects/<slug>*/<session>/subagents/agent-<id>.jsonl` whose
`.meta.json` description (else first prompt) names the item: `agent_id`, `session` (the parent session, the
directory name), `agent` (`agentType`), `model`, `route` (sonnet|opus|haiku|other), first/last timestamp,
`duration_s`, `tool_calls`, `models` (per-model tokens) and `in_main_segment` (the item's mark had a segment open
in that session at the subagent's first entry). `roadmap record` writes the segments as `route main` rows with the
`$` and the subagents as `agent:<id>` rows with tokens and times and no `$`.

## Per-model tokens

`delta --json` attaches `models` (`[{model_id, input_tokens, output_tokens, cache_read, cache_create, calls,
partial_calls}]`, most output first) to every segment, read from the Claude Code transcripts under
`<config>/projects/<this checkout's slug>*` (`CLAUDE_CONFIG_DIR`, `~/.claude-personal`, `~/.claude`;
`WOW_TRANSCRIPT_ROOTS` overrides, `""` = none - the selftests set it). A main segment is its `session_id`'s own
transcript in the window (sidechain entries excluded); a subagent row is its own transcript. A message is counted once (the last entry of its id).
Subagent entries are written at stream start (`stop_reason` null), so their `output_tokens` is a lower bound
(`partial_calls`); input and cache counts are exact. `usage models --rows
FILE|-` answers a batch of windows (`[{key, item, kind: main|sub, since, until, session?}]` -> `{key:
[models]}`); `roadmap run backfill-models` uses it for history rows.

## Transcript audit

`tools/usage/transcript-audit [--days N | --since YYYY-MM-DD] [--top N] [--json]` reads this repo's Claude
subagent transcripts (`$CLAUDE_CONFIG_DIR/projects/<main-checkout slug>/*/subagents/agent-*.jsonl`) and
prints where the runs spent wall time and turns: a summary (runs, turns/run, context growth, cache-read
tokens), tool wall time split into poll/wait loops vs other Bash vs each tool, Bash command families, and
hook refusals by guard. It measures where subagent runs spend time.

`--turns` adds the turn split: each model call (records grouped by message id - a call with
thinking and parallel tool uses is one turn, not one per record) is classed by the step it takes
(recover, poll, build, verify, edit, commit, orient, read, say, other) and weighted by the context it
sends, so turns x context shows which steps cost the most. `--agent wow_slice` keeps one subagent type.
