# bot-watch

Keeps one live questing bot moving. `run` polls the bot; a stall goes through three stages so the plan quota pays
only for a code fix: a triage without a model, a read-only diagnosis session on the API key, and, for a code fix,
one headless plan-billed `claude -p` session that claims or mints the roadmap item, runs the `wow_slice`, reviews
it and queues the fix. The script then waits for the landing, restages and resumes the bot, and polls again. Each
session starts from a fresh context holding just that stall.

```
tools/bot-watch/bot-watch check <bot>            # one poll: the state line, DONE or a stop reason (exit 1 stuck)
tools/bot-watch/bot-watch run <bot> --dry-run    # the packet, the triage outcome and both prompts; runs nothing
tools/bot-watch/bot-watch run <bot>              # the watch-and-fix loop (the user launches it in a terminal)
tools/bot-watch/bot-watch run <bot> --diagnosis-billing plan --daily-api-usd 10   # diagnosis on the plan
```

`run` options: `--to-level` (default 90), `--interval` (seconds between polls, 120), `--dwell-min` (15),
`--model` (opus; the fix session and its follow-up), `--permission-mode` (auto; the fix session; headless mode
denies a tool call the mode and the project allow list do not allow, so `bypassPermissions` is the fallback),
`--max-fixes N`, `--diagnosis-model` (sonnet), `--diagnosis-billing api|plan` (api; default from
`WOW_CLAUDE_BILLING`; `--billing` is the older name of this option), `--diagnosis-budget-usd` (2, the cap of each
diagnosis session), `--daily-api-usd` (25), `--fix-billing api|plan` (plan), `--max-budget-usd` (20, the cap of
each fix session when `--fix-billing api`).

## Stall rules

| verdict | condition |
|---|---|
| `stopped` | the bot has a `bot_stopped` row (a guide stop) |
| `offline` | offline with no stop row for 3 polls |
| `no-progress` | level, xp, guide step and position (5 yd buckets) unchanged for 5 polls |
| `step-dwell` | no new furthest guide step for `--dwell-min`; a drop of more than 20 steps is a new guide |

A poll, restage step or resume that fails is retried 10 times 30 s apart: live is down while a landing
restarts it.

## The three stages

The context packet comes first: the verdict, the state line, the `bot_stopped` and `character_bot_route` rows and
the bot's last 60 `bots-events.sqlite` rows. Each triage outcome is one log line.

1. **Triage, no model.**
   - The signature (kind, guide step, stop reason) matches the fix applied last: the strikes rule below.
   - The stop reason matches a rule in `restage-rules.json`: its restage steps run, then the bot resumes.
   - A roadmap item names a quest id from the packet (`roadmap search` over the `quest*` columns of the
     `bot_stopped` and `character_bot_route` rows; only `open`, `in-progress`, `integrating`, `integrated` and
     `promoting` items whose text names the id):
     - `in-progress`, `integrating`, `integrated` or `promoting` means a session or the merge queue holds it. No
       fix starts and the bot is resumed once. If the same signature returns, the run waits with no cap, polling
       the item's lifecycle every 300 s and logging each change and once an hour. When the item is `open` again,
       the stall is handled as a new one; in any other lifecycle (delivered, verifying, parked, ...) the run
       sleeps 60 s first if the item landed, restages, resets the detector and polls again.
     - `open` means nobody holds it. There is no resume: the diagnosis runs at once with a `roadmap:` line in the
       packet naming the item, and a `code_fix` diagnosis with a null `item` takes that item, so the fix session
       claims it.
2. **Diagnosis.** A new stall gets a read-only session (`--diagnosis-model`, `--permission-mode
   dontAsk`, `--max-budget-usd`) whose tools are Read, Grep, Glob, `tools/roadmap/roadmap search|show`,
   `tools/traps/traps search|show`, `tools/observe/observe live db|logs` and `tools/telemetry/telemetry live`.
   `--diagnosis-billing auto` (the default) asks `tools/usage/usage pace` per diagnosis and takes its
   `billing_choice`: the API key through `claude-api` when the monthly credit is further behind its pace than the
   plan's weekly limit, else the plan; `api` or `plan` pin it.
   It ends with `BOT_WATCH_DIAGNOSIS {json}` (the last such line wins; an unparseable line is `give_up`):
   `verdict` (`restage_only`, `code_fix`, `give_up`), `restage` (steps), `item` (an open item, or null with `what`
   for a new one), `cause`, `code_paths` (file:line), `staging` (stage-file or GM lines), `time_budget_min`,
   `trace` (true only when the slice must trace the cause itself) and `note`.
   Each API-billed diagnosis adds its `total_cost_usd` to the local day's total in
   `$RUNTIME_ROOT/bot-watch/spend.json` (`{"YYYY-MM-DD": usd}`, the last 30 days kept). At `--daily-api-usd` the
   diagnosis runs on the plan instead (`claude` under `~/.claude-personal`) and one line says so. Every API-billed
   session (diagnosis, and a fix under `--fix-billing api`) is also appended to the API credit's ledger
   (`usage ledger add --tool bot-watch`); a failed ledger write is logged and never stops the watch.
3. **Fix.** `restage_only` runs the diagnosis's restage steps and resumes the bot: no plan session. `give_up`
   stops the run. `code_fix` starts the plan-billed `claude -p` session (`--model`, `--fix-billing`) with the
   diagnosis and the packet: it claims the named item or mints one from `what`, runs the `wow_slice` (sonnet; opus
   with a `## Trace` section naming the cause when `trace` is true, because a headless session cannot answer the
   hook's confirmation), reviews the run, queues it and ends with `BOT_WATCH_RESULT {...}`: `queued` (item and
   restage steps), `restage_only` or `give_up`. Restage steps: `{"db": "characters"|"world", "sql": ...}`,
   `{"console": ".bots ..."}`, `{"wait_online": true}`, `{"sleep": s}`.

A `queued` result runs `roadmap queue wait N`; a failed landing gets one follow-up fix session, a second failure
stops. After the landing and 60 s for the live restart, the restage steps run in order, then `.bots resume <bot>`
unless a step resumed it. The terminal shows each session as it runs (assistant text, one line per tool call, the
slice agent's lines indented under `│`).

`run` stops (exit 1) on `give_up` (either session), on `--max-fixes`, when the same verdict (kind, step, stop
reason) returns right after a fix twice, or when a landing fails twice. A wait for a held item is not a fix and counts toward neither limit. Exit 2 is a known failure (`bot-watch: <reason>`).

## restage-rules.json

`{"comment": "...", "rules": [{"reason": "<regex>", "restage": [<step>...]}]}`. The regex is searched in the
`bot_stopped` reason; the first match wins. `{bot}` and `{guid}` in a step string become the bot's name and guid.
The file ships with an empty list: a reason is added only once its restage is known to be the whole fix.

## Logs

`$RUNTIME_ROOT/bot-watch/<bot>/<UTC stamp>/`: `packet.txt`, `diagnosis.stream.jsonl`, `diagnosis.err.log`,
`diagnosis.result.txt`, `claude-N.stream.jsonl` (the fix session's raw stream), `claude-N.err.log`,
`claude-N.result.txt`. `$RUNTIME_ROOT/bot-watch/spend.json` holds the daily API spend.

## Tests

`tools/bot-watch/tests/selftest.sh`: the detector, the result and diagnosis parsers, the triage, the spend cap, the
restage validator, the stream renderer and the run loop against fakes; no stack and no model call.
