# bot-watch

Keeps one live questing bot leveling. `run` polls the bot; a stall goes through three stages so the plan quota
pays only for a code fix: a triage without a model, a read-only diagnosis session on the API key, and, for a code
fix, one headless plan-billed `claude -p` session that claims or mints the roadmap item, runs the `wow_slice`,
reviews it and queues the fix. The bot does not wait for a fix: GM commands move it past the stalled quest
(a forward) and it keeps questing while the fix session runs in the background. After the landing the script
rewinds the bot to the quest, and the fix is **proven** only when the bot turns the quest in with no GM credit. Each
stall is a record on disk that the next run resumes. Each session starts from a fresh context holding just that stall.

```
tools/bot-watch/bot-watch check <bot>            # one poll: the state line, DONE or a stop reason (exit 1 stuck)
tools/bot-watch/bot-watch run <bot> --dry-run    # the packet, the triage outcome and both prompts; runs nothing
tools/bot-watch/bot-watch run <bot>              # the watch-and-fix loop (the user launches it in a terminal)
tools/bot-watch/bot-watch run <bot> --diagnosis-billing plan --daily-api-usd 10   # diagnosis on the plan
tools/bot-watch/bot-watch report [<bot>]         # per guide: proven, unproven, pending and failed quests
tools/bot-watch/bot-watch import <bot> --dry-run # the records the log directories give (without --dry-run: write them)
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
| `step-dwell` | no new furthest guide step for `--dwell-min`; another guide key or a drop of more than 20 steps is a new guide |

The detector starts afresh after each rewind and return, and the first step seen then has 30 minutes more for the
travel. During a proof only another guide key is a new guide, and the target level does not end the run. A stall during
a proof does not count toward the same-signature rule.

A poll, restage step or resume that fails is retried 10 times 30 s apart: live is down while a landing
restarts it.

## The three stages

The context packet comes first: the verdict, the state line, the `bot_stopped` and `character_bot_route` rows and
the bot's last 60 `bots-events.sqlite` rows. Each triage outcome is one log line.

1. **Triage, no model.**
   - The bot's own store already owes a fix for the quest: the default forward moves the bot on, no diagnosis.
   - The signature (kind, guide step, stop reason) matches the fix applied last: the strikes rule below.
   - The stop reason matches a rule in `restage-rules.json`: its restage steps run, then the bot resumes.
   - A roadmap item names a quest id from the packet (`roadmap search` over the `quest*` columns of the
     `bot_stopped` and `character_bot_route` rows; only `open`, `in-progress`, `integrating`, `integrated` and
     `promoting` items whose text names the id):
     - `in-progress`, `integrating`, `integrated` or `promoting` means a session or the merge queue holds it. No
       fix starts. When the packet names the bot's Zygor step (`character_bot_route.step_order`), the default
       forward below moves the bot past the stall and the record waits for the item; otherwise the bot is resumed once, and if the same signature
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
   the bot past the stalled quest now), `item` (an open item, or null with `what` for a new one; `forward`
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
     one from `what` (`roadmap add`). The stall is recorded as `dropped`.
   - `give_up` forwards too (the diagnosis's `forward` steps, else the default forward) and keeps watching.
   - `code_fix` first gives the stall its roadmap item: the diagnosis's, else the open item that names the quest, else
     a new one from `what`. A failed mint stays in the record (`mint_error`, shown by `report`) and is tried again
     every 300 s; the fix starts once it has its item. Then the `forward` steps run, the bot resumes, and the
     plan-billed `claude -p` session (`--model`, `--fix-billing`) starts in the background. The session claims the
     item, runs the `wow_slice` (sonnet; opus when `trace` is true, the cause not yet found in
     the code), reviews the run, queues it and ends with `BOT_WATCH_RESULT {...}`: `queued` (item, and the
     restage steps of a bot that waits at the stall), `restage_only`, `forward` (no complete fix can be made now;
     the item stays open) or `give_up`. A session queues only a head that meets every part of the item's Done-when; otherwise it records on the item what is
     done and what is not, and names the undone part in `partial`.

   The default forward, used when the diagnosis gives no `forward` steps and the packet names the bot's Zygor
   step: `.bots goal <bot> none`, `.bots resume <bot>`, wait_online, `.bots quest <bot> remove <quest>` (the
   `bot_stopped` quest), `.bots goal <bot> questing`, `.bots guide stage <bot> <step_order + 1>`. Steps:
   `{"db": "characters"|"world", "sql": ...}`, `{"console": ".bots ..."}`, `{"wait_online": true}`,
   `{"sleep": s}`; after a list, `.bots resume <bot>` runs unless a step resumed it.

A queued fix runs `roadmap queue wait N` in the background; a failed landing gets one follow-up fix session. The
outcome is acted on between two polls: after a landing the script sleeps 60 s for the live restart, resumes the bot
and resets the detector; the proof follows. A session that ends without a landing (`forward`, `give_up`, a second failed
landing) leaves the forwarded bot where it is and the record `dropped`; `restage_only` means the fix is live already,
so the record goes to its proof. A session that dies leaves the record `pending`; one run starts at most 3 sessions
that die for one record. `--max-parallel-fixes` sessions run at once, never two for one item. At DONE or a stop the
run waits for the sessions in flight to end; Ctrl-C kills them. The fixes not started stay `pending`.

When neither the diagnosis nor the packet gives a forward step, a `code_fix` keeps the bot at the stall: the
session runs in the foreground (after any session in flight), and after the landing and the restart the result's
restage steps run, then the resume. Without a guide step there is nothing to rewind to, so such a fix stays unproven.
A `give_up` or `forward` result forwards the bot, and without a forward step the run stops. The terminal shows each session as it runs (assistant text, one line per tool call, the slice
agent's lines indented under `│`).

`run` stops (exit 1) on `--max-fixes` (each handled stall counts, a forward included), when the same verdict
(kind, step, stop reason) returns right after a fix or forward twice, when forwarding fails twice on the same
guide step (a failure of a forward step is logged and polled past once), on a `give_up` or `forward` with no
forward step known, and, for a bot kept at the stall, when a landing fails twice. A wait for a held item is not a
fix and counts toward neither limit. Exit 2 is a known failure (`bot-watch: <reason>`).

## The fix store

`$RUNTIME_ROOT/bot-watch/<bot>/fixes.json` holds one record per guide and quest (per guide step when no quest is known):
the log directories of its stalls, the guide key, step index, `step_order`, quest id, item, state, the diagnosis, the
last forward steps, every quest they credited or removed (`credits`: `reward`, `complete`, `remove`, `objective`, or `sql`
for a statement on the `character_queststatus` tables), the proofs and the stamps. It is replaced atomically on each
change. A file that cannot be read stops the command and is left as it is. `lock` in the same directory gives one
process ownership of the bot; a second `run` or `import` exits 2.

| state | meaning |
|---|---|
| `pending` | a fix is owed: waiting for a slot, for its roadmap item, or for the session that holds the item |
| `fixing` / `landing` | a fix session is at work / its head is in the merge queue |
| `landed` | the fix is live and its proof has not run; `blocked` says why one cannot |
| `proving` | the bot is rewound to the quest |
| `proven` | the bot finished the quest with no GM credit since the rewind |
| `failed` | the bot stalled again during the proof, or the 3 proofs are used |
| `dropped` | the bot was moved past the quest and no fix is owed here (`forward`, `give_up`, a session with no landing) |

`run` resumes the store: `pending` fixes start; a `fixing` or `landing` record of an ended run goes back to waiting for its
landing when the item is in the queue, else its fix session is started again; `landed` ones are proven; a proof in
progress goes on. The item of each record without a session here (`pending`, `dropped`, `failed`) is read every 300 s:
when it has landed since, the record goes straight to its proof. An item that had already landed when the stall was
recorded is a regression and needs a fix first.

## The proof

Landed fixes are proven one at a time: guides in the order the bot reached them, quests by `step_order`. A proof starts
only when no stall is open, the bot is not dead (health and ghost flag of the poll) and its last fight event in
`bots-events.sqlite` is not a recent `engage`.

1. The bot's cursor (guide key and `step_order`) is stored.
2. `.bots goal <bot> none`, `.bots resume <bot>`, wait_online, `.bots quest <bot> remove <quest>` (progress and
   rewarded flag), `.bots goal <bot> questing`, `.bots guide stage <bot> <step_order> <guide key>` on the last accept row
   of the quest at or before the stall. Rewarded prerequisites stay. A quest with no accept row in the guide is put
   back with `.bots quest <bot> add <quest>` and the stalled row is staged, since the guide treats each step of a quest
   that is not in the log as done.
3. **Proven**: the quest is rewarded (or turned in by the bot, for a quest the core never stores as rewarded) and
   `bots-events.sqlite` shows no GM `reward` or `complete` of it since the rewind. A GM credit makes the proof void and
   it is run again. A record with no quest id is proven when the bot passes the stalled step.
4. **Failed**: any stall, or the guide moving past the quest's last row without the turn-in. The item gets a note and,
   if it had landed, returns to `open`. A new diagnosis runs with the earlier attempt named in its packet, and the fix
   is owed again. After 3 proofs the record stays `failed`.
5. The bot is staged at its stored cursor. When the quest is not proven and the bot had it before the rewind, `.bots
   quest <bot> reward <quest>` gives it back, so later quests of the chain stay open; the credit is recorded.

A rewind cannot work in these cases. The record stays `landed` (unproven) with the reason in `blocked`, and is tried again
by the next run or after another quest is proven:

- the bot is above the quest's maximum level;
- a quest of the same exclusive group, or the quest a breadcrumb leads to, is already taken;
- the quest can be taken only while its parent quest is in progress, or its prerequisite is not rewarded;
- a daily, weekly or monthly quest is done for its period: `remove` keeps that record;
- the stall has no guide step, or `.bots guide stage` refuses it (the guide was recompiled, or every later step is done);
- the bot passes the accept row without taking the quest (a class, race, condition or phase refusal).

What a proof does not show: the bot is at a higher level than at the stall, so a fix for a fight it lost is tested with
an easier fight; phases, spawns and world state that later quests changed are not rewound; and items left in the bags
count toward an item objective, those a GM `complete` gave included.

## report and import

`report` prints, per bot and guide, the counts and one row per quest: `proven`, `unproven` (the bot was moved past it and
no proof has succeeded, or a forward credited or removed it beside the stalled quest), `pending` and `failed`. A guide is
`clean` only when every row is proven.

`import <bot>` builds records from the log directories (`packet.txt`, `diagnosis.result.txt`, the last
`claude-N.result.txt`) and matches the roadmap by the session's item, the diagnosis's item, then the quest id in the
item's text: an open or held item before a landed one. A landed item makes the record `landed`; a code fix without one is
`pending`, and the next `run` mints its item and starts it. The logs do not show whether a forward ran, so its credits
are recorded as applied. Repeating the import changes nothing unless the logs or the items did: a record no run has
changed is rebuilt, so a log directory that was incomplete is completed, and a record a run has changed keeps its state
unless the logs hold a newer stall.

## restage-rules.json

`{"comment": "...", "rules": [{"reason": "<regex>", "restage": [<step>...]}]}`. The regex is searched in the
`bot_stopped` reason; the first match wins. `{bot}` and `{guid}` in a step string become the bot's name and guid.
The file ships with an empty list: a reason is added only once its restage is known to be the whole fix.

## Logs

`$RUNTIME_ROOT/bot-watch/<bot>/<UTC stamp>/`: `packet.txt`, `diagnosis.stream.jsonl`, `diagnosis.err.log`,
`diagnosis.result.txt`, `claude-N.stream.jsonl` (the fix session's raw stream), `claude-N.err.log`,
`claude-N.result.txt`. Beside them: `fixes.json` and `lock`. `$RUNTIME_ROOT/bot-watch/spend.json` holds the daily API spend.

## Tests

`tools/bot-watch/tests/selftest.sh`: the detector, the result and diagnosis parsers, the triage, the spend cap, the
restage validator, the stream renderer, the forward and the background fix sessions, the fix store and its resume, the
proof on a simulated bot, `report`, `import`, and the run loop against fakes; no stack and no model call.
