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
| `event` | `id`, `run_id`, `t` (UTC epoch ms), `guid` (NULL = not one bot), `subsystem`, `feature`, `type`, `by` (`bot` / `gm` / `framework`), `map`, `x`, `y`, `z`, `level`, `payload` (JSON), `attempt_id`, `trip_id` (the spans open when it was written; NULL = none) |
| `step` | one per (`guid`, `guide`, `step_index`), kept across logins and runs: `zygor_step`, `action`, `quest_id` |
| `attempt` | one try at a step: `guid`, `step_id`, `run_id`, `opened_ms`, `opened_by` (fresh / relog_resume / boot_resume / gm_resume / gm_stage), `ended_ms`, `ended_by` (done / skipped / failed / route_stop / given_up / interrupted), `reason` (the failure reason; interrupted: logout / stage / rewind / route_end / superseded), `framework_attempts`, `target_npc`, `target_go`, `target_item` |
| `trip` | one routed trip: `guid`, `attempt_id` (NULL = outside a step attempt), `run_id`, `trip_no`, `site`, `opened_ms`, `ended_ms`, `outcome`, `detail`, `from_uimap`, `to_uimap`, `to_map/x/y/z`, `cost_s`, `hops`, `hops_done`, `replans` |
| `hop` | one hop of a trip: `trip_id`, `hop` (1-based), `kind`, `edge_id`, `title`, `opened_ms`, `ended_ms`, `outcome` (done / failed / trip_closed), `how` |
| `segment` | one stretch of a bot's timeline with one goal, situation, target, activity class and movement command: `guid`, `run_id`, `attempt_id`, `trip_id`, `hop_id` (the spans open at the time; NULL = none), `opened_ms`, `ended_ms`, `ended_by` (goal / situation / target / activity / move / span / logout / shutdown), `goal`, `situation`, `target_guid`, `target_entry`, `activity`, the totals below, `path_result` (the PathGenerator `PathType` of the running point movement when BotSteer issued it; NULL = none or not BotSteer's), `path_left_yd` (the distance left along that movement's spline at close) |

A span row (`attempt`, `trip`, `hop`) is inserted when the span opens and updated when it closes; `ended_ms` NULL
is a span that is still open, or one a crash or kill left open. Span ids come from a counter per table seeded from
the file's `MAX(id)`, so an event carries its ids before the writer has inserted the row.

### Per-update accounting

Every bot update (`BotAI::UpdateAI` -> `BotQuestMgr::UpdateActivity`, for a bot with quest-controller state)
classifies what the bot is doing - the first class that matches: `dead` (not alive or a ghost), `transit` (taxi
flight, transport, vehicle, being teleported, flying, or a map change since the last update), `combat`, `retreat`
(the retreat state), `rest` (the rest state), `cast` (casting, a loot window, or an interaction whose source is within
10 yd), `unclassified` (no movement reading yet: the first update), `walking` (a point movement is active and the bot
moved), `moving_other` (moved without one: chase, knockback, fall), `standing`. The ms since the last update go to
that class, and the 2D distance moved (same map only) to the odometer.

`attempt`, `trip`, `hop` and `segment` rows carry the totals over their own time, written when they close (an
unclosed row keeps them NULL): `dead_ms`, `transit_ms`, `combat_ms`, `retreat_ms`, `rest_ms`, `cast_ms`,
`walking_ms`, `moving_other_ms`, `standing_ms`, `unclassified_ms`, `odometer_yd`, `max_step_yd` (the largest
single-update move: a same-map teleport or a knockback shows here), `repaths` (updates that found a point movement
running a spline id not seen before: a new MovePoint, the next steer leg, or the generator relaunching its path).
Opens, closes and updates read one clock (the `opened_ms` / `ended_ms` UTC epoch ms) and flush the interval since
the last update first, so for every closed row the ten `*_ms` columns sum to `ended_ms - opened_ms` exactly.

A segment ends at a change of goal, situation, target, activity class or movement command, and at every attempt /
trip / hop open or close (`span`), so it never crosses a span boundary; a logout or shutdown ends it (`logout` /
`shutdown`) before the spans close. A segment that would close in the ms it opened is not written. The cost is the
`bot_activity` BotPerf timer (`Bot.Perf.Enable`).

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
| `Guide.step.open` | `guide`, `step`, `zygor_step`, `action`, `quest_id`, `objective`, `npc_id`, `npc_name`, `gameobject_id`, `item_id`, `from_step` (-1 = none), `step_map`, `step_x`, `step_y` - written once each time the bot's step changes |
| `Guide.step.skipped` | `guide`, `step`, `zygor_step`, `action`, `quest`, `kind` (the `bot_guide_step_defect` kind: quest_missing / no_starter / no_ender / starter_unspawned / ender_unspawned), `giver` (a `talk` row skipped with its step's dead row: the unspawned giver it would talk to) - a row the compiler proved dead, passed before any travel, search or interaction; no `step.open` or ledger row for it |
| `Guide.step.done` | `guide`, `step`, `zygor_step`, `ms` (since its `step.open`) |
| `Guide.quest.accepted` | `step` (-1 = none), `quest`, `quest_level`, `from` (npc / gameobject / item), `entry` (the giver), `giver_guid` |
| `Guide.quest.objective` | `step`, `quest`, `objective` (QuestObjective id), `objective_type`, `object` (its ObjectID), `from`, `to`, `required` (the objective's Amount) - written when the count the bot sees for an objective of a quest on its log changes; a count first seen is the baseline, not a row |
| `Guide.quest.objectives_done` | `step`, `quest` - once per quest while it is on the log, after the `objective` row that completes it |
| `Guide.quest.reward_picked` | `step`, `quest`, `item`, `choice` (index; -1 = a package), `of` (choices), `package` (0 = none), `why` |
| `Guide.quest.turned_in` | `step`, `quest`, `quest_level`, `to` (npc / gameobject / self: an auto-complete quest, `entry` 0), `entry` (the ender), `xp` (what `Player::RewardQuest` granted; 0 at max level), `reward_item` (0 = none) |
| `Guide.quest.given_up` | `step`, `quest`, `reason`, `then` (abandoned / kept / abandon_refused) |
| `Guide.quest.problem` | `step`, `quest`, `reason` (the PROBLEM_* key), `problem_type`, `detail`, `recorded` (false when the ledger guard or `Bot.Questing.LogProblems = 0` refused it) |
| `Guide.interact.talk` / `gossip` / `click` / `use` / `cast` | `step`, `entry`, `guid`, `quest`, `result`, `kind` (the site: talked_to / interacting / not_an_objective / bound_step / scripted / scripted_pick / spell_click / ride / lock_key / plain_use), objective `total_from`/`total_to` where the site reads it; gossip: `menu`, `option`, `option_text`; click: `spell`, `cast_result`, `wanted_entry` (a substitute's wanted gameobject); use: `item`, `spell`, `gameobject`, `result` (used / credited / seated / holding / scene_ended_no_credit / needs_focus / walking_to_scene); cast (a `cast` step): `spell` (the spell cast: the step's, or the item-enchant ability a trade-skill step spell stands for), `step_spell`, `result` (cast / credited) |
| `Travel.plan.planned` | `from_map/x/y/z`, `from_uimap`, `to_map/x/y/z`, `to_uimap` (the UiMaps the router resolved), `found`, `hops`, `expanded`, `ms`, `us` (the plan in microseconds), `links` (implicit-link checks made), `cost_s` - every router query, a trip's or not |
| `Travel.plan.parity` | `source` (trip/step), `to_map/x/y`, `found`, `hops`, `cost_s`, `fast_us`, `ref_us`, `fast_links`, `ref_links`, `match`, `why` - one per bot of `.bots router parity` (the precomputed links against the per-pair reference scan) |
| `Travel.executor.trip_open` | `trip_no`, `site`, `to_map/x/y/z`, `to_uimap`, `from_uimap`, `plan_to_uimap`, `cost_s`, `plan_len_yd`, `straight_yd` (same map), `route` (the hops) |
| `Travel.executor.hop_open` | `trip_no`, `hop`, `hops`, `kind`, `edge_id`, `title`, `cost_s`; walk: `dst_x/y`, `z_given` (0 = none), `z_used`, `z_source` (given / vmap / grid / bot), `d2`; edge: `edge_kind` |
| `Travel.executor.move` | `trip_no`, `hop`, `d2`, `path_found`, `path_type` (PathGenerator flags), `points`, `path_len`, `end_x/y/z`, `end_to_dst` - each MovePoint a walk hop issues |
| `Travel.executor.mount` | `trip_no`, `hop`, `kind` (walk / fly), `mounted`, `d2`, `summary` - a walk/fly hop's mount attempt that cast (mounted or casting) or failed; a hop the walk covers faster, indoors or below the riding level writes nothing |
| `Travel.executor.watchdog` | `trip_no`, `hop`, `change` (progress / held / no_progress_5s / fired), `d2`, `best`, `best_age_ms` - written when the walk watchdog's state changes |
| `Travel.executor.hop_action` / `hop_failed` / `hop_done` | `trip_no`, `hop`, `edge_id`, `edge_kind`, `title`; action: `summary`; failed: `reason`, `summary`, `then` (stop / backoff); done: `ms`, `how` (edge: landed / jumped / map_changed / at_dst) |
| `Travel.executor.replan` | `trip_no`, `why`, `found`, `cost_s`, `route` |
| `Travel.executor.teleported` | `trip_no`, `hop`, `hops`, `kind`, `edge_id`, `map`, `x`, `y` - a teleport the trip did not plan (a GM port, a summon, corpse recovery, a fast-forward) completed while the trip was open: the current hop was a walk/fly hop, or an edge hop that had not acted and is not an areatrigger hop. The `trip_close` (`teleported`) follows; the step controller plans again from the new position, with no `bot_stopped` row |
| `Travel.executor.trip_close` | `trip_no`, `outcome` (arrived / the abandon reason / superseded / cleared / logout / teleported), `detail`, `ms`, `hops_done`, `hops`, `replans` |
| `Travel.steer.leg` | `caller`, `dst_x/y/z`, `leg_x/y/z` (the leg's end, at most 80 yd 2D ahead), `turn_deg` (0 / ±30 / ±60), `leg`, `far`, `d2`, `path_type`, `points`, `path_len`, `leg_cause` (none = a navmesh path or TrinityCore's swim/fly line), `dst_shortcut` (the direct path's shortcut cause: none / no_navmesh / ignore_pathfinding / start_tile / dest_tile) - each leg a steered walk issues |
| `Travel.steer.blocked` | `caller`, `dst_x/y/z`, `d2`, `legs`, `dst_shortcut`, `tries` (each refused candidate as `bearing-or-label:path_type:z:cause`), `flying`, `can_fly`, `swimming` - no candidate leg was walkable |
| `Travel.steer.fall` | `caller`, `dst_x/y/z`, `ground_z`, `drop`, `dst_shortcut` - a bot hovering over 10 yd above the ground is dropped before it steers |
| `Combat.target.situation` | `from`, `to` (travelling / objective_area / grinding), `step` (-1 = none), `score` (the objective-area score), `block` (the target block the new situation plays) - written when the situation changes |
| `Combat.target.decision` | `situation`, `verb` (engage / rest / hold / yield), `rule` (the block), `line` (the block's rule that decided), `bot_hp`, `candidates` (`attackers`, `party_fights`, `in_the_way`, `objectives`, `in_range`); a pick: `entry`, `guid`, `name`, `distance`, `hp`, `objective`; rest: `rest_pct` - written when the situation, verb, pick or rule changes |
| `Combat.target.area` | `situation` (objective_area / grinding), `step` (-1 = none), `ms`, `yards` (walked under the bot's own power), `kills` (the layer's picks that died), `ended_by` (situation / step) - written when a stint in a fighting situation on one step ends |
| `Items.loot.pass` | `corpses` (opened in the pass), `legs` (0 / 1), `yards` (walked on the leg), `why` (lull / quest_item) - one per area-loot pass over the bot's queued corpses |
| `Debug.eventlog.dropped` | `n`, `max_queued` (the writer's queue was full) |

## Reading it

`tools/telemetry/telemetry <live|slice|file> <view>` reads the file: `bots`, `runs`, a bot's `timeline`,
`steps`, `attempts`, `trips`, a trip's `hops`, `segments`, and the arithmetic views `activity` (time per
class: a span's own totals beside the sum over its segments), `efficiency` (straight-line yards / odometer) and
`router` (the router's `cost_s` against the seconds taken); each derived value's definition is in its `--help`,
and each summary prints the command that lists its rows.

`sqlite3 -readonly <file>` reads while worldserver writes (WAL). One bot's timeline:

```sql
SELECT strftime('%H:%M:%f', t/1000.0, 'unixepoch') AS utc, subsystem||'.'||feature||'.'||type AS ev, by,
       json_extract(payload, '$.step') AS step, json_extract(payload, '$.reason') AS reason
FROM event JOIN bot USING (guid) WHERE bot.name = 'Milton' ORDER BY t, id;
```

One bot's steps, each step's attempts in order, each attempt's trips and each trip's hops (open spans included):

```sql
SELECT s.step_index, s.action, a.id AS attempt, a.run_id, a.opened_by, COALESCE(a.ended_by, 'OPEN') AS ended_by,
       a.reason, t.id AS trip, COALESCE(t.outcome, CASE WHEN t.id IS NOT NULL THEN 'OPEN' END) AS trip_outcome,
       h.hop, h.kind, COALESCE(h.outcome, CASE WHEN h.id IS NOT NULL THEN 'OPEN' END) AS hop_outcome
FROM step s JOIN attempt a ON a.step_id = s.id LEFT JOIN trip t ON t.attempt_id = a.id LEFT JOIN hop h ON h.trip_id = t.id
WHERE s.guid = (SELECT guid FROM bot WHERE name = 'Milton') ORDER BY a.opened_ms, a.id, t.id, h.id;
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

A Guide step, Travel executor or Combat target event carries the ids of the attempt and trip open on the bot's state:
`.Span(state.EvAttemptId, state.EvTripId)`. `sBotEventLog->OpenAttempt` / `OpenTrip` / `OpenHop` return a new id and
queue the row's insert; `CloseAttempt` / `CloseTrip` / `CloseHop` queue its update.

`Emit()` only queues (map threads and the world thread emit concurrently); one writer thread owns the
connection and inserts every 250 ms in one transaction. Every `BotEvent` setter is a no-op while the log is
off. A call site moved to an event drops its Bots.log line. `SCHEMA_VERSION` changes with the tables (a column,
an index) or with the meaning of an existing field; a new event or a new payload field keeps it, so the file
keeps a bot's history across builds.
