# Bot event log

The bot framework's structured log: typed events in one SQLite file per stack, written by worldserver
(`src/server/game/Bots/BotEventLog.{h,cpp}`). An event replaces a Bots.log text line for the call sites
moved to it; Bots.log keeps the lines not moved yet.

## Where

| stack | file |
|---|---|
| live | `logs/worldserver/bots-events.sqlite` |
| slice | `stacks/active/<slice>/logs/worldserver/bots-events.sqlite` |

`Bot.EventLog.Level` (0 = off) and `Bot.EventLog.File` (`tools/bot-config/wow-bot-config show <Key>`). The file
is a debugging record, not world state: the binary creates its tables, and a file written under another schema
version (`PRAGMA user_version`, `BotEventLog::SCHEMA_VERSION`) is renamed `<file>.v<old>.<UTC stamp>` and a new
one started. A slice's file goes with the slice.

## Tables

| table | rows |
|---|---|
| `run` | one per server start: `run_id`, `started_ms` (UTC epoch ms), `build`, `label` |
| `bot` | guid -> `name`, `race`, `class` |
| `event` | `id`, `run_id`, `t` (UTC epoch ms), `guid` (NULL = not one bot), `subsystem`, `feature`, `type`, `by` (`bot` / `gm` / `framework`), `map`, `x`, `y`, `z`, `level`, `payload` (JSON) |

## Names

`subsystem.feature.type`, one naming scheme for events (and, as code and config move to it, for files and
`Bot.*` keys):

| subsystem | features |
|---|---|
| Pool | login, logout, roster, park |
| Guide | selection, cursor, step, quest, interact |
| Travel | plan, executor, flight, navlink |
| Combat | target, rotation, heal, spacing, retreat, avoid, rest, death, spec |
| Group | finder, run, lead, pull, wipe, wedge, invite, follow |
| Items | gear, loot, sell, repair, vendor, bags |
| Archaeology | - |
| Debug | eventlog, perf, wth, test |

A GM action on a bot is recorded under the subsystem it acts on, with `by = 'gm'`.

## Events written

| event | payload |
|---|---|
| `Pool.login.requested` | `reason` (pool, gm_login, created, lfg_fill), `account` |
| `Pool.login.attached` | - (the bot's position and level are the columns) |
| `Pool.logout.logout` | `reason` (step_relog, step_stopped, route_stopped, parked, roster_disabled, over_max, login_failed, shutdown) |
| `Guide.selection.selected` | `guide`, `steps` |
| `Guide.selection.history` | `finished` (guides excluded), `deadly` (guides avoided), `deadly_deaths` |
| `Guide.cursor.resumed` | `guide`, `step`, `steps`, `zygor_step`, `action`, `quest_id`, `cursor` |
| `Guide.cursor.skipped` | `guide`, `n`, `now_at`, `steps` |
| `Guide.step.failed` | `guide`, `step`, `zygor_step`, `action`, `quest_id`, `reason`, `detail`, `framework_attempts`, `then` (relog / stop) |
| `Guide.step.retry` | `guide`, `fail_step`, `resumed_at`, `cursor_fail_step`, `framework_attempts` |
| `Debug.eventlog.dropped` | `n`, `max_queued` (the writer's queue was full) |

## Reading it

`sqlite3 -readonly <file>` reads while worldserver writes (WAL). One bot's timeline:

```sql
SELECT strftime('%H:%M:%f', t/1000.0, 'unixepoch') AS utc, subsystem||'.'||feature||'.'||type AS ev, by,
       json_extract(payload, '$.step') AS step, json_extract(payload, '$.reason') AS reason
FROM event JOIN bot USING (guid) WHERE bot.name = 'Milton' ORDER BY t;
```

A step's failures across logins:

```sql
SELECT bot.name, json_extract(payload, '$.guide') AS guide, json_extract(payload, '$.step') AS step,
       json_extract(payload, '$.reason') AS reason, count(*) AS n
FROM event JOIN bot USING (guid) WHERE subsystem = 'Guide' AND feature = 'step' AND type = 'failed'
GROUP BY 1, 2, 3, 4 ORDER BY n DESC;
```

## Writing an event

```cpp
BotEvent("Guide", "step", "failed").Bot(bot).Str("guide", key).UInt("step", index).Str("reason", reason).Emit();
```

`Emit()` only queues (map threads and the world thread emit concurrently); one writer thread owns the
connection and inserts every 250 ms in one transaction. Every `BotEvent` setter is a no-op while the log is
off. A call site moved to an event drops its Bots.log line; a new field or event bumps `SCHEMA_VERSION`.
