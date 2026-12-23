# bot-watch

Keeps one live questing bot leveling. `run` polls the bot; a stall goes through three stages so the plan quota
pays only for a code fix: a triage without a model, a read-only diagnosis session on the API key, and, for a code
fix, one headless plan-billed `claude -p` session that claims or mints the roadmap item, runs the `wow_slice`,
reviews it and queues the fix. The bot does not wait for a fix: GM commands move it past the stalled quest
(a forward) and it keeps questing while the fix session runs in the background. After the landing the script
rewinds the bot to the quest only when the diagnosis says the bot needs it, and resumes it in any case. Each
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
each fix session when `--fix-billing api`), `--max-parallel-fixes` (1, the fix sessions in flight at once).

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
       fix starts. When the packet names the bot's Zygor step (`character_bot_route.step_order`), the default
       forward below moves the bot past the stall; otherwise the bot is resumed once, and if the same signature
       returns, the run waits with no cap, polling
       the item's lifecycle every 300 s and logging each change and once an hour. When the item is `open` again,
       the stall is handled as a new one; in any other lifecycle (delivered, verifying, parked, ...) the run
       sleeps 60 s first if the item landed, restages, resets the detector and polls again.
     - `open` means nobody holds it. There is no resume: the diagnosis runs at once with a `roadmap:` line in the
       packet naming the item, and a `forward` or `code_fix` diagnosis with a null `item` takes that item, so the
       fix session claims it.
2. **Diagnosis.** A new stall gets a read-only session (`--diagnosis-model`, `--permission-mode
   dontAsk`, `--max-budget-usd`) whose tools are Read, Grep, Glob, `tools/roadmap/roadmap search|show`,
   `tools/traps/traps search|show`, `tools/observe/observe live db|logs`, `tools/telemetry/telemetry live`,
   `sqlite3 -safe -readonly` on `logs/worldserver/` and `git -C trinitycore log|show`, with the Zygor guides,
   `logs/worldserver` and `third-party-cores` as `--add-dir`. A shell function, variable or loop is denied: the
   permission check matches the literal command text, and the prompt says so.
   `--diagnosis-billing auto` (the default) asks `tools/usage/usage pace` per diagnosis and takes its
   billing (`WOW_CLAUDE_BILLING`, then the config's `billing.bot-watch`, then `billing_choice`: the API key through
   `claude-api` or the plan, by `tools/usage/README.md`'s rule); `api` or `plan` pin it.
   It ends with `BOT_WATCH_DIAGNOSIS {json}` (the last such line wins; an unparseable line is `give_up`):
   `verdict` (`restage_only`, `forward`, `code_fix`, `give_up`), `restage` (steps), `forward` (steps that move
   the bot past the stalled quest now), `after_landing` (steps that rewind it to the quest after the fix lands;
   empty when the bot does not need the quest), `item` (an open item, or null with `what` for a new one; `forward`
   and `code_fix` need one of them), `cause`, `code_paths` (file:line), `staging` (stage-file or GM lines),
   `time_budget_min`, `trace` (true only when the slice must trace the cause itself) and `note`.
   Each API-billed diagnosis adds its `total_cost_usd` to the local day's total in
   `$RUNTIME_ROOT/bot-watch/spend.json` (`{"YYYY-MM-DD": usd}`, the last 30 days kept). At `--daily-api-usd` the
   diagnosis runs on the plan instead (`claude` under `~/.claude-personal`) and one line says so. Every API-billed
   session (diagnosis, and a fix under `--fix-billing api`) is also appended to the API credit's ledger
   (`usage ledger add --tool bot-watch`); a failed ledger write is logged and never stops the watch.
3. **Forward or fix.**
   - `restage_only` runs the diagnosis's restage steps and resumes the bot: no plan session.
   - `forward` (the quest kills the bot, or no fix is known or worth a session now) runs the `forward` steps and
     keeps watching: no plan session. The item covering the stall stays open; with no `item`, the script mints
     one from `what` (`roadmap add`).
   - `give_up` forwards too (the diagnosis's `forward` steps, else the default forward) and keeps watching.
   - `code_fix` runs the `forward` steps and resumes the bot at once, then starts the plan-billed `claude -p`
     session (`--model`, `--fix-billing`) in the background and keeps polling. The session claims the named item
     or mints one from `what`, runs the `wow_slice` (sonnet; opus when `trace` is true, the cause not yet found in
     the code), reviews the run, queues it and ends with `BOT_WATCH_RESULT {...}`: `queued` (item, restage steps,
     and optionally `after_landing`, which replaces the diagnosis's), `restage_only`, `forward` (no fix can be
     made now; the item stays open) or `give_up`.

   The default forward, used when the diagnosis gives no `forward` steps and the packet names the bot's Zygor
   step: `.bots goal <bot> none`, `.bots resume <bot>`, wait_online, `.bots quest <bot> remove <quest>` (the
   `bot_stopped` quest), `.bots goal <bot> questing`, `.bots guide stage <bot> <step_order + 1>`. Steps:
   `{"db": "characters"|"world", "sql": ...}`, `{"console": ".bots ..."}`, `{"wait_online": true}`,
   `{"sleep": s}`; after a list, `.bots resume <bot>` runs unless a step resumed it.

A queued fix runs `roadmap queue wait N` in the background; a failed landing gets one follow-up fix session. The
outcome is acted on between two polls: after a landing the script sleeps 60 s for the live restart, runs the
`after_landing` steps (none: no rewind) and resumes the bot in any case, then resets the detector. A session that
ends without a landing (`restage_only`, `forward`, `give_up`, a second failed landing, an error) leaves the
forwarded bot where it is and the item open; a `restage_only` with `after_landing` steps runs them.
`--max-parallel-fixes` sessions run at once: a code-fix stall while they are all busy is diagnosed and forwarded at
once, and its fix session starts when one ends. At DONE or a stop, a fix not started yet is dropped (its item
stays open) and the run waits for the sessions in flight to end; Ctrl-C kills them.

When neither the diagnosis nor the packet gives a forward step, a `code_fix` keeps the bot at the stall: the
session runs in the foreground (after any session in flight), and after the landing and the restart the result's
restage steps run, then the resume. A `give_up` or `forward` result then forwards the bot, and without a forward
step the run stops. The terminal shows each session as it runs (assistant text, one line per tool call, the slice
agent's lines indented under `│`).

`run` stops (exit 1) on `--max-fixes` (each handled stall counts, a forward included), when the same verdict
(kind, step, stop reason) returns right after a fix or forward twice, when forwarding fails twice on the same
guide step (a failure of a forward step is logged and polled past once), on a `give_up` or `forward` with no
forward step known, and, for a bot kept at the stall, when a landing fails twice. A wait for a held item is not a
fix and counts toward neither limit. Exit 2 is a known failure (`bot-watch: <reason>`).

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
restage validator, the stream renderer, the forward and the background fix sessions, and the run loop against
fakes; no stack and no model call.
