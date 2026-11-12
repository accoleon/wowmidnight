# usage

`tools/usage/usage` (stdlib Python) meters the Claude plan quota from the status
line's cache (`$WOW_STATE_DIR/statusline-input.json`, default `~/.cache/wowmidnight`).

| command | does |
|---|---|
| `usage now [--json]` | 5h / weekly percent, resets, reading age (warns on stderr >120 s) |
| `usage mark <item> start\|show` | snapshot to `$STATE/usage-marks/<item>.json` (local, not committed); `start` requires `--route` |
| `usage handback <item>` | add the run-ended snapshot to that item's mark only (no item = exit 2). `--hook` reads the SubagentStop payload (item from the agent's `.meta.json` description, else its first prompt), `--run-end` takes the item from the command line; both exit 0 silently on no item, no mark or a main mark |
| `usage delta <item> [--consume]` | `pro 5h 26→31% wk 8→9%`, or "5h window reset during run"; after a handback `… (run 5h a→b% wk …, after 5h b→c% wk …)` |

No `rate_limits` in the input (API-key session) -> "unavailable", exit 3.
orchestration after it (review, integrate, promote, records). The item's last run end wins; the reading is the
status line's, up to 30 s old.

Test: `tools/usage/tests/selftest.sh`.

## Run rows

`usage mark <item> start [--route sonnet|haiku|opus|main|other] [--model M] [--agent A] [--if-absent]` also stores the status line's
`cost.total_cost_usd`, `session_id` and `model.id`. `usage delta <item> --json` prints the same run/after
split as data (`started_at`, `handback_at`, `now`; per phase `h5`, `wk`, `usd`, `duration_s`, `note`) - `usd`
is only a difference inside one `session_id` (else null, note `session changed`) and a quota window that reset
is null. `--if-absent` keeps an open mark: the PreToolUse hook (an Agent call naming
`item N`/`#N`) opens marks with it, so a slice or tooling run is marked with no manual step.
Main-session-only work needs no manual mark either: `usage on-prompt` (UserPromptSubmit)
opens/resumes a `--route main` mark's segment when a prompt names one open item and closes the session's
other open main segments; `usage on-session-end` (SessionEnd) closes the session's; `handback --main
[--session S]` does it by hand; a run-end `handback --hook`/`--run-end` never touches a main mark. The status line appends each
reading to `$STATE/usage-history.jsonl` (~1 week), and `mark <item> start --from-transcript [--transcript P]`
(run by `roadmap record` when no mark exists) opens the mark at the first transcript prompt naming
the item, priced from that history.
`roadmap record` writes it into `item_runs` (`roadmap run list <item>`) as well as the text line. `usage.pi_session_info(path)` (cost, calls, model, tokens, first/last timestamps, first user text)
backs `roadmap backfill-runs`.

## Per-model tokens

`delta --json` attaches `models` (`[{model_id, input_tokens, output_tokens, cache_read, cache_create, calls,
partial_calls}]`, most output first) to every phase, read from the Claude Code transcripts under
`<config>/projects/<this checkout's slug>*` (`CLAUDE_CONFIG_DIR`, `~/.claude-personal`, `~/.claude`;
`WOW_TRANSCRIPT_ROOTS` overrides, `""` = none - the selftests set it). A main segment / orchestration phase is
its `session_id`'s own transcript in the window (sidechain entries excluded); an Agent-tool run is every
`*/subagents/*.jsonl` whose first prompt names the item. A message is counted once (the last entry of its id).
Subagent entries are written at stream start (`stop_reason` null), so their `output_tokens` is a lower bound
(`partial_calls`); input and cache counts are exact. `usage models --rows
FILE|-` answers a batch of windows (`[{key, item, kind: main|sub, since, until, session?}]` -> `{key:
[models]}`); `roadmap run backfill-models` uses it.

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
