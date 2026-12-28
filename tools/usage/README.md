# usage

`tools/usage/usage` (stdlib Python) meters the Claude plan quota from the status
line's cache (`$WOW_STATE_DIR/statusline-input.json`, default `~/.cache/wowmidnight`).

| command | does |
|---|---|
| `usage now [--json]` | weekly percent (and the 5h one on a plan that has it; else `h5` is null), resets, reading age (warns on stderr >120 s) |
| `usage pace [--json]` | the pacing governor (below): plan and API paces, `billing_choice`, `billing_reason`, `slice_cap`, `capped_by`, `live_slices`, `slice_room`, `api_slice_cap`, `api_slice_room`, `reset_due`, `reset_notice`, `promo_multiplier`, `promo_ends`, `plan_allowance`, `projected_wk_at_reset`, `projected_wk_at_cap`, `host_servers`, `host_server_cap`, `host_server_room` |
| `usage servers [--start NAME] [--json]` | the running slice worldservers and the host's room for more; `--start` exits 3 when slice NAME's has none |
| `usage offers [show] [--json]` | the limit resets and usage promotions found, each reset's use, the last check and any failing source |
| `usage offers refresh [--force]` | read the sources that are due (the status line's refresh runs it detached) and notify when a held reset is due |
| `usage offers used\|held\|auto ID` | overrule the detected use of a limit reset; `auto` follows the detection again |
| `usage ledger add --tool T --cost USD [--model M] [--note N]` | append one API-billed run to `$RUNTIME_ROOT/usage/api-ledger.jsonl` (`{ts, tool, cost_usd, model, note}`) |
| `usage ledger session --session S --cost USD [--model M]` | append the API-billed session's cost since its last row (tool `session`); the status line calls it |
| `usage session [--billing auto\|api\|plan] [ARGS...]` | exec Claude Code on the plan or the API key per the `sessions` billing (below) |
| `usage ledger show [--cycle] [--json]` | the ledger rows and their total; `--cycle`: since the last credit refill |
| `usage mark <item> start\|show` | open (or resume) the item's main mark, `$STATE/usage-marks/<item>.json` (local, not committed); `start` takes `--model M` and `--from-transcript [--transcript P]`; `--route main` is accepted and ignored |
| `usage handback <item>` | close that item's open main segment (no item = exit 2; no mark = exit 2). `--main [--session S]` closes every open main segment (of that session) |
| `usage delta <item> [--consume]` | `pro 5h 26→31% wk 8→9%` since the mark's first reading, or "5h window reset during run" |
| `usage delta <item> --json` | one entry per main segment: `started_at`, `ended_at`, `model`, `usd`, `duration_s`, `note`, `models` |
| `usage agents <item> [--json]` | the Agent-tool subagent transcripts that name the item, then its `tools/dispatch/dispatch` runs (see below) |
| `usage on-prompt` / `on-session-end` | the UserPromptSubmit / SessionEnd hooks |

No `rate_limits` in the input (API-key session) -> "unavailable", exit 3.

Test: `tools/usage/tests/selftest.sh` (the pace and ledger cases: `tools/usage/tests/test_pace.py`).

## Pace

`usage pace` spreads two refilling budgets evenly over their cycles. A pace is the use so far over the even use by
now: 1.0 is even, under 1.0 is behind (room to spend).

- **plan:** `plan_pace = wk_used / (100 * week_elapsed)`, `week_elapsed = 1 - resets_in / 604800`; 1.0 in the
  week's first hour. A reading older than an hour (or one from before the week reset) leaves it unknown
  (`plan_pace` null, `plan_unknown` says why): no throttling from it, so no slice cap.
- **offers in the plan pace** (`## Offers`): a held limit reset that expires inside the week adds 100 to the week's
  budget, and the current 100 has its own even line that ends at the reset's deadline; the pace is the lower of the two.
  A reset used this week adds the percent used before it to both sides. While a usage promotion runs and ends before
  the week does, the week's even line ends with the promotion (a percent buys more until then). The server already
  counts promoted usage at its lower rate, so the percent itself is not scaled. `plan_spend_by` is the date the even
  line runs to; `billing_choice` spends the plan down toward it.
- **api:** `api_pace = api_spent / (monthly_usd * cycle_elapsed)` over the ledger rows since the last refill (00:00
  `tz` on `refill_day`); 1.0 in the cycle's first hour. `api_left`, `cycle_start`, `next_refill`.
- **billing_choice** (with `billing_reason`, the rule that decided), first match:
  1. `plan` when $5 or less of the credit is left, or `api_pace` is over `api_pace_ceiling` (1.1);
  2. when the plan week resets within `plan_spend_down_h` (24) hours and `plan_pace` is under 1.0, the plan is
     spent down: `plan`; when the credit refills within `api_spend_down_days` (3) days and `api_pace` is under
     1.0, the credit is spent down: `api`; when both, the one further behind its pace (a tie: `plan`);
  3. else `api` when `api_pace` is under `plan_pace` (an unknown plan pace counts as 1.0), else `plan`.
- **per-tool billing:** `billing` in the config maps `research`, `bot-watch`, `queue-judge` and `sessions` to
  `api`, `plan` or `auto` (`pace --json` carries it as `billing_config`; the default is `auto` for each tool and
  `plan` for `sessions`). One helper, `tools/lib/claude_billing.py`,
  resolves it for research, bot-watch, the queue drainer's judge and `usage session`: an explicit flag, then
  `WOW_CLAUDE_BILLING`, then the tool's config entry, then `billing_choice`; `auto` or an unset source falls through,
  an unreadable pace is `plan`.
- **session launcher:** `usage session [--billing auto|api|plan] [ARGS...]` execs `claude-api` (the API key) or
  `claude` under `CLAUDE_CONFIG_DIR=~/.claude-personal` (the plan), passing every ARG through (`--bg`, `-p`, a
  prompt); one stderr line names the choice and its reason. Without `claude-api` on PATH the choice is `plan`. An
  API session gets `--model <api_session_model>` (default `opus`) unless ARGS name a `--model`.
- **API session ledger:** the status line of a session whose config dir is `~/.claude-api` (what the `claude-api`
  wrapper sets; `ANTHROPIC_API_KEY` alone is not used, a shell can export it without billing the session) runs
  `usage ledger session`, which appends the cost since the session's last row (tool `session`; the mark is
  `$STATE/ledger-marks/<session_id>`, so redraws add only the new spend). research, bot-watch and the drainer write
  their own rows; their `-p` sessions have no status line, so no spend is counted twice.
- **the plan's slice cap follows the measured use:** `slice_cap` is the number of runs that uses up the plan on time:
  the percent left in the week's budget (a held reset included) per hour until `plan_spend_by`, or the current
  allowance per hour until a held reset's deadline when that is more (`plan_need_per_h`, until `plan_need_by`), divided by the percent a slice
  uses per hour (`burn_per_slice_h`), rounded up, from `min_slices` (1) to `max_agents` (32), a ceiling against a faulty measurement; `capped_by` names what decided, and `pace` prints where the week ends when allowance will expire. The use per slice is
  measured after every account reading over the last 24 hours: the weekly percent used over the hours of the plan's
  `wow_slice` transcripts, main sessions' use included. It is kept at the normal rate, so a promotion's start or end
  changes it at once. The bands below apply only before the first measurement (2 percent and 6 slice-hours).
- **slices:** without a measurement `slice_cap = base_slices + ` the delta of the first `bands` entry whose pace the plan's pace is
  under (at or above the last: the last delta), never under `min_slices`; `api_slice_cap` is the same with
  `api_bands` (default: the same bands) applied to `api_pace` (always known). `live_slices` counts the `wow_slice`
  subagent transcripts written in the last 6 h that have not ended (`.meta.json` not finished, last transcript row not a user interruption such as TaskStop, and a write within 45 minutes) and whose parent Claude Code
  session is still running (as `tools/progress/progress`; `tools/lib/claude_sessions.py`: a registered session
  whose pid is gone or has another start time has ended its runs; an unregistered parent keeps a run live for 20
  minutes after its last write). A run counts under its parent session's config dir: `live_slices_api`
  (`~/.claude-api`) and `live_slices_plan` (any other); `live_slices` is the total. A live `wow_slice` run of
  `tools/dispatch/dispatch` (its registry, `$RUNTIME_ROOT/dispatch/`) counts in `live_slices_api`; `wow_tooling`
  runs count nowhere. `slice_room = slice_cap -
  live_slices_plan` and `api_slice_room = api_slice_cap - live_slices_api`. The PreToolUse hook denies a
  `wow_slice` Agent call with a `pace-wait` reason when the room of the session's own billing (its
  `CLAUDE_CONFIG_DIR`) is 0 or less: the session keeps working and calls again once a slice reports or the room
  opens (the reason carries a background wait on `pace --json`);
  item-watch starts plan sessions and reads `slice_room`. In a plan session the hook first redirects a
  `wow_slice`/`wow_tooling` Agent call to `tools/dispatch/dispatch` while `billing_choice` is api and
  `api_slice_room` is above 0 (`tools/dispatch/README.md`).
- **dispatch caps:** `dispatch_cap_usd` (default `{"opus": 10, "sonnet": 5}`, carried in `pace --json`) is the
  `--max-budget-usd` of a dispatched run per model.

Config: `$RUNTIME_ROOT/usage/api-credit.json`, written with the defaults when missing (`monthly_usd` 200,
`refill_day` 10, `tz` America/Los_Angeles, `base_slices` 3, `bands` `[[0.8, 2], [1.0, 1], [1.15, 0], [1.3, -1]]`,
`min_slices` 1, `max_agents` 32 (old name `max_slices`), `max_servers` 8, `api_bands`, `api_pace_ceiling` 1.1, `plan_spend_down_h` 24, `api_spend_down_days` 3, `billing`,
`api_session_model` opus, `dispatch_cap_usd`, `reset_use_at` 95, `reset_lead_h` 6; a key missing from an existing file takes its default). Every run writes `$STATE/usage-pace.json`, which the status line reads for its
`api $S/$M · agents R/C api R/C · servers R/C` segment (free agents of the plan's cap, then of the API credit's; free slice worldservers of the host's cap; the spend summed from the ledger since `cycle_start`).

## Offers

`tools/lib/claude_offers.py` keeps `$RUNTIME_ROOT/usage/offers.json` with no hand edits. Each source has its own due
time; a failing one keeps its last facts, shows in `usage pace` and `usage offers`, and is tried again after 30 minutes.

- **the usage endpoint** (`GET https://api.anthropic.com/api/oauth/usage`, every 10 minutes, with the plan login's token;
  an expired token is left for Claude Code to renew): the weekly percent. While it is under 15 minutes old
  the pace uses it over the status line's reading, which an idle session redraws with an old percent. A fall of 5 points or more to under half,
  inside one weekly window, is a used limit reset. A reset that Anthropic gives to everyone looks the same: `usage offers
  held ID` corrects it. The endpoint's reset grants (`cedar_ember`) are stored and shown but not paced on: the server
  answers `surface` (not offered to this client). The endpoint is undocumented.
- **Claude Code's promo notice** (`.claude.json` of the plan's config dir): its link leads to the terms article.
- **the help center** (every 6 hours): the sitemap (`ETag`) names the offer articles by their address and when each
  changed. A new or changed article is read once by a tool-less `claude -p` on the plan (`--safe-mode`, `$0.50` cap) that
  returns kind, dates, multiplier, scope and whether this plan gets it. An offer is kept only with a dated end, a sane
  length and a quote that is in the article. `WOW_OFFERS_CLAUDE` replaces the command in tests.

A published reset counts as held until it is used or expires: no source tells whether this account still has it. Only
offers on the whole weekly limit are paced on; a reset for some models or the five-hour limit is listed.

**A reset is used by hand** in Claude > Settings > Usage: Anthropic documents no other way, and it cannot be undone. It is
due at `reset_use_at` (95) percent of the week or `reset_lead_h` (6) hours before it expires; then the status line shows
`USE FREE RESET`, the prompt hook tells the session, and `notify-send` fires once per reason. The reset leaves the
weekly reset day where it is.

Test: `tools/usage/tests/test_offers.py`.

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
`$` and the subagents as `agent:<id>` rows with tokens and times and no `$`. Then every `tools/dispatch/dispatch`
run of the item (`tools/lib/dispatch_registry.py`): `agent_id` `dispatch-<run>`, `session` its session id, the
times, tool calls and tokens of its own session transcript (`<config_dir>/projects/*/<session id>.jsonl`; the
registry's times before it exists), `in_main_segment` false, plus `dispatch_run`, `live` and `usd` (the run's
ledger cost).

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
