# item-watch

Carries a list or range of roadmap items from claim to landing. It is a script loop with no model context of its
own: each item gets one fresh headless plan-billed `claude -p` session that follows the wow-roadmap item flow
(claim, scope, one `wow_slice` run, the critical review, queue). The script decides skip or run, waits for room
under the `wow_slice` cap, parses the session's final result line, waits for the landing and, after a failed
landing, starts one follow-up session.

```
tools/item-watch/item-watch run --dry-run <items>        # each item's skip decision and prompt; starts nothing
tools/item-watch/item-watch run <items>                  # the loop (the user launches it in a terminal)
tools/item-watch/item-watch run --parallel 2 --no-wait <items>
tools/item-watch/item-watch run --resume $RUNTIME_ROOT/item-watch/<stamp>
```

## Options

| option | meaning |
|---|---|
| `ITEMS` | `N`, `A-B` or a comma list of both (`A-B,C,D-E`); processed in ascending order |
| `--resume DIR` | continue the run whose state directory is DIR; the item list and options come from its state file |
| `--parallel 1..3` | sessions at once (default 1); more than 3 is refused, the limit being 3 Claude Code sessions |
| `--max-attempts N` | sessions per item before it is given up (default 1); a later attempt's prompt carries the earlier reason; the landing follow-up is separate and always at most one |
| `--model` | the session model (default `opus`) |
| `--permission-mode` | passed to `claude --permission-mode` (default `auto`) |
| `--no-wait` | stop the loop when the slice cap has no room instead of waiting |
| `--pace-interval S` | seconds between pace checks while waiting (default 300) |
| `--dry-run` | print the pace line, the session argv, each item's decision and the full prompt; no state, no session |

Exit 0 when every item is settled (`landed`, `hold`, `give_up`, `skipped`), 1 when the loop stopped, 2 on a usage
or tooling error. A summary of every item prints at the end.

## Per-item flow

1. **Skip decision** from `roadmap show N --json`, printed with its reason. An item runs only when its lifecycle is
   `open` or `in-progress`. The roadmap's prompt hook calls an `in-progress` item held by another session unless
   the session took it; the loop uses the same test, taking its own state file as the claim: an `in-progress` item
   runs only when this loop started it earlier (a resume), otherwise it is skipped as held. A missing item and any
   other lifecycle are skipped.
2. **Pace check** (below), then one session. The prompt starts with `work on N`, so the prompt hook claims the item
   (open to in-progress), and tells the session to follow the item flow.
3. **Result line.** The session ends with one final line, `ITEM_WATCH_RESULT ` and a JSON object:

   | outcome | fields | when |
   |---|---|---|
   | `queued` | `item`, `sha` (hex) | the run's report says `acceptance: pass`, the review verdict is solved and the session ran `roadmap queue add` itself |
   | `hold` | `item`, `branch` (`hold/<name>`), `reason` | anything that needs the user's approval; the session renames the branch, reaps the stack with `./stack.sh rm <slice> --keep-branch` and records `roadmap record N --note` naming findings by path:line |
   | `give_up` | `item`, `reason` | the item cannot be carried |

   The last such line wins and is parsed strictly: a missing line, bad JSON, a different `item`, a non-hex `sha`,
   a `hold` branch outside `hold/`, or a missing `reason` is a `give_up` carrying the parse error (logged). A
   session that times out (6 h) or exits without a result is also a `give_up`.
4. **Landing.** `queued` waits with `roadmap queue wait N`, re-waiting while the item is still queued or landing.
   A failed landing starts one follow-up session whose prompt carries the failing lines and asks it to fix and
   re-queue; a second failed landing stops the whole loop (exit 1). `hold` and `give_up` settle only that item;
   the loop continues with the next.

## Pace check and permission prompts

A headless session cannot answer the PreToolUse hook's prompt for a `wow_slice` run past the weekly pace cap, so
the loop reads `usage pace --json` before each session and starts one only when `slice_room` minus the sessions it
started in the last 15 minutes (whose slice may not be launched yet) is at least 1. Without room it logs the
reading and checks again every `--pace-interval` seconds; with `--no-wait` it stops (exit 1) and leaves the item
`pending` for a resume. An unreadable pace stops the loop.

`.claude/settings.json` is not changed. Its `ask` entries are live-surface edits (`configs/`, `docker-compose.yml`,
`trinitycore/`, `local_sql_fixes/`), `docker compose`, `./build-trinitycore.sh`, `work.sh integrate|promote`,
`framework integration integrate`, `framework promotion promote`, `framework prune prune`, `work.sh publish`,
`./dev-loop.sh` and `./stack.sh template`. A headless session cannot be asked about them: in `auto` mode the
classifier decides and a refused call fails instead of prompting. The prompt forbids those commands, so a session
that needs one ends with `hold`. `--permission-mode bypassPermissions` lifts the refusals; the PreToolUse hook's
refusals for a subagent's live routes still apply.

## State and logs

`$RUNTIME_ROOT/item-watch/<YYYYmmdd-HHMMSS>/` (`RUNTIME_ROOT` defaults to `wowmidnight-runtime` beside the main checkout):

- `state.json`: the options and, per item, `status` (`pending`, `running`, `queued`, `landed`, `hold`, `give_up`,
  `skipped`), `attempts`, `followups`, `sessions`, `sha`, `outcome` and `note`. Written after every change.
- `<item>-<n>.stream.jsonl`, `<item>-<n>.err.log`, `<item>-<n>.result.txt`: the raw stream, stderr and final text of
  the n-th session of the item (follow-up sessions count on).

The loop holds nothing else. The terminal shows each session's text and tool calls, prefixed `[item N]`.

## Resume

`run --resume <stamp-dir>` reloads `state.json` and continues: settled items stay settled, a `queued` item only
waits for its landing, a `pending` item starts, and an item left `running` by an interrupted loop starts a new
session without counting the cut-off one against `--max-attempts`.

## Tests

`tools/item-watch/tests/selftest.sh` runs `test_item_watch.py` against a fake roadmap, usage and claude: no stack,
no model call.
