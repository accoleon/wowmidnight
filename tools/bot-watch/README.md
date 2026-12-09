# bot-watch

Keeps one live questing bot moving. `run` polls the bot; on a stall it hands the bot to one headless
`claude -p` session that diagnoses it, claims or mints the roadmap item, runs the `wow_slice`, reviews it and
queues the fix. The script then waits for the landing, restages and resumes the bot, and polls again. The
model is called only on a stall, and each call starts from a fresh context holding just that stall.

```
tools/bot-watch/bot-watch check <bot>            # one poll: the state line, DONE or a stop reason (exit 1 stuck)
tools/bot-watch/bot-watch run <bot> --dry-run    # the context packet and the prompt a stall would send; runs nothing
tools/bot-watch/bot-watch run <bot>              # the watch-and-fix loop (the user launches it in a terminal)
tools/bot-watch/bot-watch run <bot> --billing api --model sonnet --max-budget-usd 20   # on the API key's credits
```

`run` options: `--to-level` (default 90), `--interval` (seconds between polls, 120), `--dwell-min` (15),
`--model` (opus), `--permission-mode` (auto; headless mode denies a tool call the mode and the project allow
list do not allow, so `bypassPermissions` is the fallback), `--max-fixes N`.

## Stall rules

| verdict | condition |
|---|---|
| `stopped` | the bot has a `bot_stopped` row (a guide stop) |
| `offline` | offline with no stop row for 3 polls |
| `no-progress` | level, xp, guide step and position (5 yd buckets) unchanged for 5 polls |
| `step-dwell` | no new furthest guide step for `--dwell-min`; a drop of more than 20 steps is a new guide |

A poll, restage step or resume that fails is retried 10 times 30 s apart: live is down while a landing
restarts it.

## The fix cycle

1. The context packet: the verdict, the state line, the `bot_stopped` and `character_bot_route` rows and the
   bot's last 60 `bots-events.sqlite` rows.
2. `claude -p --output-format stream-json --verbose` with the prompt. `--billing plan` (the default) runs `claude`
   under the personal account (`CLAUDE_CONFIG_DIR=~/.claude-personal`, what the `claude-personal` alias sets) on the
   plan quota; `--billing api` (or `WOW_CLAUDE_BILLING=api`) runs the `claude-api` wrapper, which bills the Anthropic
   API key, with `--max-budget-usd` (default 20) capping each session. The terminal shows the session as it
   runs (assistant text, one line per tool call, the slice agent's lines indented under `│`).
3. The session ends with `BOT_WATCH_RESULT {...}`: `queued` (item and restage steps), `restage_only` or
   `give_up`. Restage steps: `{"db": "characters"|"world", "sql": ...}`, `{"console": ".bots ..."}`,
   `{"wait_online": true}`, `{"sleep": s}`.
4. `queued`: `roadmap queue wait N`; a failed landing gets one follow-up session, a second failure stops.
5. After the landing and 60 s for the live restart, the restage steps run in order, then `.bots resume <bot>`
   unless a step resumed it.

`run` stops (exit 1) on `give_up`, on `--max-fixes`, when the same verdict (kind, step, stop reason) returns
right after a fix twice, or when a landing fails twice. Exit 2 is a known failure (`bot-watch: <reason>`).

## Logs

`$RUNTIME_ROOT/bot-watch/<bot>/<UTC stamp>/`: `packet.txt`, `claude-N.stream.jsonl` (the raw stream),
`claude-N.err.log`, `claude-N.result.txt`.

## Tests

`tools/bot-watch/tests/selftest.sh`: the detector, the result parser, the restage validator, the stream
renderer and the run loop against fakes; no stack and no model call.
