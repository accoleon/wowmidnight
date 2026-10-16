# usage

`tools/usage/usage` (stdlib Python, roadmap item 400) meters the Claude Pro quota from the status
line's cache (`$WOW_STATE_DIR/statusline-input.json`, default `~/.cache/wowmidnight`) and routes work.

| command | does |
|---|---|
| `usage now [--json]` | 5h / weekly percent, resets, reading age (warns on stderr >120 s) |
| `usage mark <item> start\|show` | snapshot to `$STATE/usage-marks/<item>.json` (local, not committed); `start` requires `--route` (item 425) |
| `usage handback <item>` | add the run-ended snapshot to that item's mark only (item 582; no item = exit 2). `--hook` reads the SubagentStop payload (item from the agent's `.meta.json` description, else its first prompt), `--run-end` is delegate's form; both exit 0 silently on no item, no mark or a main mark |
| `usage delta <item> [--consume]` | `pro 5h 26→31% wk 8→9%`, or "5h window reset during run"; after a handback `… (run 5h a→b% wk …, after 5h b→c% wk …)` |
| `usage route <est%\|tooling\|followup\|slice>` | `sonnet` / `deepseek` / `main-only` + reason (a name's value/basis is derived, item 494) |
| `usage estimates [--json]` | the named estimates: value, n, median, p75, max, source (`data`/`fallback`) |
| `usage pi <session.jsonl>` | `delegate cost: $X, N calls, model M` from a pi session or event log |

No `rate_limits` in the input (API-key session) -> "unavailable", exit 3.

The routing rule and its constants are provisional (top of the file): projected = 5h% + estimate;
below 65 -> sonnet, below 80 -> deepseek, else main-only (the top 20% is the orchestrator's reserve).
Weekly pace adjusts the fill line: ahead of the linear pace -> 50; 5h reset <60 min away and behind pace -> 75.

### Derived estimates (item 494)

The three named estimates are read from the roadmap master's `item_runs` (read-only, `WOW_ROADMAP_ROOT`
honored); `usage estimates` prints each one's value, n, median, p75, max and source. Per ITEM:
`slice` = agent `wow_slice` on `sonnet`/`opus`; `tooling` = agent `wow_tooling` on `sonnet`/`opus`;
each is the sum of that item's Phase `run` rows for the agent PLUS its Phase `orchestration` rows (the
review/integrate that follows a run is real quota spend). `followup` = the `main`-route rows of items
with no delegated (non-`main`) run - main-session-only work. Rows with a NULL `pro_5h_pct`, a note
`window reset`, or a note `time unknown` are excluded. The reported value is the p75 of the per-item
totals (conservative: routing should not underestimate); with fewer than 3 items, or an unreadable
master, it falls back to the hand-set constant and says `fallback`. `usage route slice` prints the
value with that basis, e.g. `est slice 9% (p75 of n=7 items, sonnet/opus wow_slice, run+orchestration)`.
A numeric EST is unchanged. Test: `tools/usage/tests/estimates.sh` (fixture master).

Integrations: `roadmap record <id> --commit` appends the delta line (and deletes the mark) when a start
mark exists (`--no-usage` opts out; fail-soft). `tools/delegate/delegate` prints
`delegate cost: ...` from its own event stream (pi runs `--no-session`, so there is no session file).
The handback is automatic: the `SubagentStop` hook in `.claude/settings.json` and `tools/delegate/delegate`
run `usage handback --hook`/`--run-end <item>` when a run ends - on that run's own mark only, never
another open item's (item 582) - so the recorded delta splits the run (start..last run end) from the
orchestration after it (review, integrate, promote, records). The item's last run end wins; the reading is the
status line's, up to 30 s old.

Test: `tools/usage/tests/selftest.sh`.

## Run rows (item 423)

`usage mark <item> start [--route sonnet|haiku|opus|deepseek|main|other] [--model M] [--agent A] [--if-absent]` also stores the status line's
`cost.total_cost_usd`, `session_id` and `model.id`. `usage delta <item> --json` prints the same run/after
split as data (`started_at`, `handback_at`, `now`; per phase `h5`, `wk`, `usd`, `duration_s`, `note`) - `usd`
is only a difference inside one `session_id` (else null, note `session changed`) and a quota window that reset
is null. `--if-absent` keeps an open mark: `delegate --item N` and the PreToolUse hook (an Agent call naming
`item N`/`#N`) open marks with it, so a delegated run is marked with no manual step (schema 4 adds `agent`).
Main-session-only work needs no manual mark either (user 2026-10-09): `usage on-prompt` (UserPromptSubmit)
opens/resumes a `--route main` mark's segment when a prompt names one open item and closes the session's
other open main segments; `usage on-session-end` (SessionEnd) closes the session's; `handback --main
[--session S]` does it by hand; a run-end `handback --hook`/`--run-end` never touches a main mark. The status line appends each
reading to `$STATE/usage-history.jsonl` (~1 week), and `mark <item> start --from-transcript [--transcript P]`
(run by `roadmap record --commit` when no mark exists) opens the mark at the first transcript prompt naming
the item, priced from that history.
`roadmap record --commit` writes it into `item_runs` (`roadmap run list <item>`); the text line is
unchanged. `usage.pi_session_info(path)` (cost, calls, model, tokens, first/last timestamps, first user text)
backs `roadmap backfill-runs`.

## Per-model tokens (item 572)

`delta --json` attaches `models` (`[{model_id, input_tokens, output_tokens, cache_read, cache_create, calls,
partial_calls}]`, most output first) to every phase, read from the Claude Code transcripts under
`<config>/projects/<this checkout's slug>*` (`CLAUDE_CONFIG_DIR`, `~/.claude-personal`, `~/.claude`;
`WOW_TRANSCRIPT_ROOTS` overrides, `""` = none - the selftests set it). A main segment / orchestration phase is
its `session_id`'s own transcript in the window (sidechain entries excluded); an Agent-tool run is every
`*/subagents/*.jsonl` whose first prompt names the item. A message is counted once (the last entry of its id).
Subagent entries are written at stream start (`stop_reason` null), so their `output_tokens` is a lower bound
(`partial_calls`); input and cache counts are exact. A `delegate --route claude` run is a top-level session
matched by neither - its split is the stream's `result.modelUsage` on the delegate row. `usage models --rows
FILE|-` answers a batch of windows (`[{key, item, kind: main|sub, since, until, session?}]` -> `{key:
[models]}`); `roadmap run backfill-models` uses it.

## Transcript audit (item 447)

`tools/usage/transcript-audit [--days N | --since YYYY-MM-DD] [--top N] [--json]` reads this repo's Claude
subagent transcripts (`$CLAUDE_CONFIG_DIR/projects/<main-checkout slug>/*/subagents/agent-*.jsonl`) and
prints where the runs spent wall time and turns: a summary (runs, turns/run, context growth, cache-read
tokens), tool wall time split into poll/wait loops vs other Bash vs each tool, Bash command families, and
hook refusals by guard. It is the before/after instrument for build/test friction work; the 2026-10-11
baseline is in the script's docstring and on roadmap item 447.

`--turns` (item 452) adds the turn split: each model call (records grouped by message id - a call with
thinking and parallel tool uses is one turn, not one per record) is classed by the step it takes
(recover, poll, build, verify, edit, commit, orient, read, say, other) and weighted by the context it
sends, so turns x context shows which steps cost the most. `--agent wow_slice` keeps one subagent type.
