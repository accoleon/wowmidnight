# Structured log: design

The bot framework records what every bot does as typed rows in SQLite instead of text lines in Bots.log. This
file is the whole design: what is built is described in [`docs/bot-events.md`](bot-events.md); each part not yet
built is a roadmap item that points at its section here (`tools/roadmap/roadmap search 'structured-log-design'`).

## Purpose and boundary

- The log exists to troubleshoot and develop the bot framework: questing, travel, combat, grouping. It records
  what the bot did and why, per bot, in the detail a reader needs to answer "what happened to this bot" with one
  query instead of reading a shared log file.
- Routing is never measured alone. A trip is one span inside a bot's guide step; a fight, a retreat or the step's
  objective that interrupts it is recorded on the same timeline.
- The code records and retrieves. Derived values are plain arithmetic over stored rows with a written definition
  (`walking_ms` = the sum of segment durations whose activity is `walking`). Nothing in the code labels a cause,
  gives a verdict or explains; interpretation is the reader's, and every summary number can be broken down into the
  rows it came from.
- It is framework code, like Bots.log: there is no external reference to validate it against. A category the
  classifier cannot place is stored as `unclassified`, never folded into a default.

## Store and writer

- One SQLite file per stack (`Bot.EventLog.File`, default `/logs/bots-events.sqlite`), persistent across server
  restarts; `run` is a column. A slice's file goes with the slice.
- A debugging record, not world state: the binary creates its tables. `SCHEMA_VERSION` (`PRAGMA user_version`)
  changes with the tables or with the meaning of an existing field; a new event or payload field keeps it.
  `./check.sh` (`tools/tests/bot-event-log-schema.py`) fails a change to `SCHEMA_SQL` or a macro it names
  that keeps `SCHEMA_VERSION`, in the trinitycore working tree, unpublished `bots` commits and `slice/*`
  branches. A file written under another version is renamed `<file>.v<old>.<UTC stamp>` and a new one started.
- At startup a file at the current version whose first run (`MIN(run.started_ms)`) is older than
  `Bot.EventLog.MaxAgeDays` (default 7; 0 = never) is renamed the same way and a new one started; a file with no
  `run` row is never past the limit. Then, on every start, only the newest `Bot.EventLog.KeepFiles` (default 4;
  0 = keep all) set-aside files by stamp stay, each removed with its `-wal`/`-shm`; a schema-version aside counts
  like an age aside. The defaults hold about a week of runs per file (0.8-1.2 GB) and about five weeks of history.
- Concurrency: map threads and the world thread only append to an in-memory queue under a mutex; one writer thread
  owns the only connection and inserts a batch every 250 ms in one transaction (WAL, `synchronous=NORMAL`). The
  queue is bounded; a dropped event is counted and the count is written as `Debug.eventlog.dropped`.
- `run` carries the build and a label a GM command sets (`counterfactual`, `fixed`), so two binaries' runs on one
  slice sit in one file.

## Record model

The root is the bot character: one continuous timeline across logins, relogs and server restarts. Login, logout
and relog are events on it with their reason, never boundaries.

| level | what | how it is stored |
|---|---|---|
| step | (character, guide, step) | a row, kept across logins and runs |
| attempt | one try at a step: opened by (fresh, relog resume, boot resume, `.bots resume`, GM stage), ended by (done, skipped, failed + reason, route stop, given up, interrupted + why), the framework's own attempt counter at the end, the entity it targeted | a row inserted when it opens and updated when it closes; events carry `attempt_id` |
| trip | one routed trip: plan, resolved UiMaps, outcome | a row inserted when it opens and updated when it closes; events carry `trip_id` |
| hop | one hop of a trip | a row inserted when it opens and updated when it closes |
| event | one fact at one time (below) | the `event` table |

Each attempt, trip and hop row carries the totals of the per-update accounting below over its own time. An
attempt or trip that never closed (a crash) stays an open row.

## Naming

`Subsystem.feature.type` for events, and, as the code and config move to it, `Bot<Subsystem>Mgr` for files and
`Bot.<Subsystem>.<Feature>.<Key>` for config keys. A GM action on a bot is recorded under the subsystem it acts on
with `by = 'gm'`.

| subsystem | features |
|---|---|
| Pool | login, logout, roster, park |
| Guide | selection, cursor, step, quest, interact, route |
| Travel | plan, executor (incl. the walk watchdog), flight, navlink, steer, teleport |
| Combat | target, rotation, heal, spacing, retreat, avoid, rest, death, spec |
| Group | finder (dungeon and raid finder), run, lead, pull, wipe, stuck, invite, follow |
| Items | gear, loot, sell, repair, vendor, bags, consumable |
| Archaeology | state, site, walk, travel, dig, solve |
| Debug | startup, eventlog, perf, wth, test |

Dungeon, raid and scenario are data on Group events (instance type, size, difficulty), not names. A dungeon
guide's steps are `Guide.step`, its nav links `Travel.navlink`, its boss fights each bot's `Combat`.

Renaming config keys and code files to this scheme happens one subsystem at a time, Travel first (the routed
executor moves out of `BotQuestMgr` into the Travel code, its keys follow).

## Events

Every event has the common columns `run_id`, `t` (UTC epoch ms), `guid`, `subsystem`, `feature`, `type`, `by`,
`map`, `x`, `y`, `z`, `level`, and a JSON payload of its own fields. A call site moved to an event stops writing
its Bots.log line. The fields of the events already written are listed in `docs/bot-events.md`.

| subsystem | events (fields) |
|---|---|
| Pool | `login.requested` / `attached`, `logout.logout` (reason, by); `roster.enabled` / `disabled` / `mode` (by), `roster.created` / `deleted` / `create_failed` (by), `park.parked` (kind roster or stop) / `released` (gm_resume, gm_stage, build_changed) / `held` |
| Guide | `selection.selected` / `refused` / `none` / `history` / `goal_applied`; `cursor.resumed` / `skipped` / `dropped` / `rewound` / `fast_forward` / `finished`; `step.open` / `done` / `failed` / `retry` / `hold` / `bound` / `watch` / `stuck` / `travel_budget` / `diag` / `floor`; `quest.accepted` / `turned_in` / `reward_picked` / `given_up` / `declined` / `problem` (quest, giver or ender entry, xp, reward item, reason); `interact.*` (talk, gossip, click, use, ride, cast, pet_action, scene: entry, guid, result); `route.loaded` / `dungeon_loaded` |
| Travel | `plan.planned`; `teleport.teleported` (source, offline; by gm) / `movement_dropped`; `steer.moveto` / `walk_check` / `walk_probe` (by gm); `executor.trip_open` / `hop_open` / `move` / `watchdog` / `hop_action` / `hop_failed` / `hop_done` / `replan` / `trip_close` / `map_arrived` / `exit_object` / `portal_refused` / `mount_ability` / `dismount`; `plan.no_travel_mode` / `step_off_map` / `exit_object`; `navlink.areatrigger`; `flight.leg` (`how` taxi: `from`, `to`, `hops`, `result`, `why`, `instant`, `stale_path_cleared`; taxi continued: `to_map`, `node`, `path`; `how` fly: `from_x/y/z`, `to_x/y/z`, `result` launched / refused / not_worth / landed, `dist`, `cruise_z`, `capability`, `why`, `air_s`, `ride_s`, `from_target_yd`, `ground_z`); `navlink.cross` (`via` dungeon / steer, `link`, `kind`, `result`, `reason` / `caller`, `from_x/y/z`, `far_x/y/z`, `distance`, `why`, `after_s`) |
| Combat | `target.situation` (from, to, step, score, block), `target.decision` (verb, entry, guid, distance, hp, rule, line, candidates); `rotation.engage` / `fight_end` (target entry, result), `rotation.cast_unverified` (spell); `retreat.start` / `end`; `spacing.step_aside` / `back_off`; `rest.start` / `end` (ms, hp from and to); `death.died` / `revived` / `environmental` / `no_entrance` / `held`; `spec.spec_set` / `talent` |
| Group | `finder.queue` / `candidate` / `proposal` / `teleport` / `fill` / `stale`; `run.enter` / `sync` / `conjure` / `end` / `leave`; `lead.drive` / `anchor` / `leash` / `regroup`; `pull.pull` / `kill`; `wipe.wipe` / `recover`; `stuck.stuck`; `invite.invite`; `follow.follow` |
| Items | `loot.looted` / `empty` / `left` / `pass`; `sell.sold` (how, why, items); `bags.kept` (once per item guid per login) / `given`; `gear.equipped` / `refused` / `stat_mismatch` / `role_set` / `role_piece`; `repair.repaired` (simulated or vendor); `vendor.visit` (detour / passed / abandoned / done); `consumable.used` / `none` |
| Archaeology | `state.stopped` / `stopped_in_tick` / `gated`; `site.heading` / `chosen` / `none` / `death` / `left` / `unreachable`; `walk.progress` / `stuck`; `travel.failed` / `arrived`; `dig.survey` / `find_looted` / `find_empty`; `solve.cast` |
| Debug | `eventlog.dropped`; perf windows; `wth` queries and actions; GM commands that are not about one subsystem (`test.hurt` / `enemycast` / `summon` / `target` / `set` / `cast`) |

## Per-update accounting

Each bot update classifies what the bot is doing and adds the elapsed milliseconds to that activity, and the
horizontal distance moved since the last update to an odometer; both are held in memory and written on the spans
when they close. One `hypot` and a few flag checks per bot per update; nothing is written per update.

Classes, the first that matches wins:

| class | test |
|---|---|
| dead | not alive, or a ghost |
| transit | in flight, on a taxi path, on a transport, being teleported |
| combat | in combat |
| retreat | the retreat state is active |
| rest | the rest state is active |
| cast | casting, or an interaction is open (gossip, loot, quest dialog) |
| walking | a point movement generator is active and the bot moved this update |
| moving_other | it moved with no point generator (a chase, a knockback, a fall) |
| standing | none of the above, not moving |
| unclassified | a combination the classes do not cover |

Per span: ms per class, `unclassified_ms`, odometer yards, the largest single-update move (a teleport or knockback
shows there), re-path count. Segment rows (one per change of goal, situation, target, activity or movement
command) carry the same totals over their own time, plus the path result and the distance left along it.

## Reading

`tools/telemetry/telemetry` reads one stack's file: a bot's timeline, a step's attempts, a trip's hops and segments, the
arithmetic views (time per activity, path efficiency = straight-line distance / odometer, router predicted vs
actual seconds), each with the rows it summarizes one command away. It retrieves and computes; it does not label
causes. Plain `sqlite3 -readonly` reads the same file.

## Text log migration

Every bot-framework log call site becomes an event under its subsystem; a moved site stops writing text. The
subsystems' event work moves their own sites; whatever remains afterwards (startup summaries, the core's
login-holder lines) is moved last, and Bots.log keeps only what the framework writes before the store opens.
