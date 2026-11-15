# Bot event log

The bot framework's structured log: typed events in one SQLite file per stack, written by worldserver
(`src/server/game/Bots/BotEventLog.{h,cpp}`). An event replaces a Bots.log text line for the call sites
moved to it; Bots.log keeps the lines not moved yet.

## Where

| stack | file |
|---|---|
| live | `logs/worldserver/bots-events.sqlite` |
| slice | `stacks/active/<slice>/logs/worldserver/bots-events.sqlite` |

`Bot.EventLog.Level` (0 = off), `Bot.EventLog.File`, `Bot.EventLog.MaxAgeDays` (default 7; 0 = never rotate for
age) and `Bot.EventLog.KeepFiles` (default 4; 0 = never remove a set-aside file)
(`tools/bot-config/wow-bot-config show <Key>`). The file
is a debugging record, not world state: the binary creates its tables, and a file written under another schema
version (`PRAGMA user_version`, `BotEventLog::SCHEMA_VERSION`) is renamed `<file>.v<old>.<UTC stamp>` and a new
one started; so is a file whose first run is older than `MaxAgeDays`, at startup. Startup then removes all but the
newest `KeepFiles` set-aside files. A slice's file goes with the slice.

## Tables

| table | rows |
|---|---|
| `run` | one per server start: `run_id`, `started_ms` (UTC epoch ms), `build`, `label` (set by `.bots eventlog label <text>`) |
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
| Guide | selection, cursor, step, quest, interact, route |
| Travel | plan, executor, flight, navlink, steer, teleport |
| Combat | target, rotation, heal, spacing, retreat, avoid, rest, death, spec, metrics |
| Group | finder, run, lead, pull, wipe, wedge, invite, follow |
| Items | gear, loot, sell, repair, vendor, bags, consumable |
| Archaeology | state, site, walk, travel, dig, solve |
| Debug | eventlog, perf, wth, test |

A GM action on a bot is recorded under the subsystem it acts on, with `by = 'gm'`.

## Events written

| event | payload |
|---|---|
| `Pool.login.requested` | `reason` (pool, gm_login, created, lfg_fill), `account` |
| `Pool.login.attached` | - (the bot's position and level are the columns) |
| `Pool.login.holder_failed` / `holder_queued` / `holder_ready` | `account`; queued and ready carry the bot's guid. The core's bot login (`WorldSession::HandleBotPlayerLogin`): the login query holder failed to initialize / was queued / came back and `HandlePlayerLogin` runs; by framework |
| `Pool.login.create_spell_failed` | `spell`, `result` (SpellCastResult), `in_world` - a first-login create spell of the race/class the core refused for a bot |
| `Pool.login.room_spell_failed` | `spell`, `result` - the Dracthyr login room's movie spell refused for a bot (`zone_the_forbidden_reach`) |
| `Pool.login.refused` | `reason` (already_logged_in / no_account_name), `account` - `LoginBot` returned without a login |
| `Pool.login.failed` | `reason`, `attempt`, `retry_s` - a pool login attempt that produced no player; the pool retries after `retry_s` (the attempt that parks the bot is the park event) |
| `Pool.logout.logout` | `reason` (step_relog, step_stopped, route_stopped, parked, roster_disabled, over_max, login_failed, shutdown) |
| `Pool.roster.enabled` / `disabled` | `why` (gm_login / gm_logout), `account` - by gm; written only when the roster flag changes (a park writes `park.parked` instead) |
| `Pool.roster.mode` | `mode` (auto / staged) - by gm (`.bots mode`) |
| `Pool.roster.created` | `name`, `account`, `race`, `class`, `gender`, `source` (cover / min) - a bot the pool created at startup |
| `Pool.roster.filled` / `exhausted` / `coverage` | filled: `ms`, `created`, `enabled`, `min`, `stopped`; exhausted: `race`, `gender` (no free NameGen name left); coverage: `covered`, `total` (Alliance race/class combinations) |
| `Pool.roster.resized` / `short` | resized: `min_from`, `min_to`, `max_from`, `max_to` (a config reload); short: `short`, `min` (enabled bots below `Bot.AutoLogin.Min`; created at the next startup) |
| `Pool.roster.create_failed` | `reason` (no_free_name / no_free_name_any / create_bot / bnet_account / bnet_lookup / game_account / character_commit / login_commit / owned_by_other_account / no_create_info / invalid_name / no_account_name / player_create), and the values that case has: `name`, `race`, `class`, `gender`, `result`, `source`, `email`, `account`, `account_name`, `wanted_account`, `min`; by gm for `.bots create`, framework otherwise |
| `Pool.roster.account_created` | `kind` (bnet: `email`, `account`, `first_game_account`; game: `name`, `account`, `bnet_account`); by gm or framework |
| `Pool.roster.character_created` / `character_exists` | `name`, `account`; created: `race`, `class`, `mode` (npe / normal); by gm or framework |
| `Pool.roster.deleted` | `name`, `account` - by gm (`.bots delete`, also when the delete was deferred to the bot's logout) |
| `Pool.park.parked` | `kind` roster: `reason` (no_bnet_account / login_failed), `detail`, `attempts`, `account` - the pool disables the bot; `kind` stop: `stop_kind` (quest / route), `guide`, `step`, `reason`, `detail`, `quest_id`, `attempts` - a `bot_stopped` row keeps it offline until released; by framework |
| `Pool.park.released` | `reason` (gm_resume / gm_stage: by gm; build_changed: by framework at boot, one per `bot_stopped` row of another build, with `stop_build`; a `step_kills_bot` release also writes the bot's `bot_stop_release` row), `guide`, `step`, `stop_reason` |
| `Pool.park.kept` | `reason` (step_kills_bot_repeat), `guide`, `step`, `quest_id`, `stop_reason`, `stop_build`, `release_build` - by framework at boot: a `step_kills_bot` row of another build whose bot was already released once at the same guide, step and quest (`bot_stop_release`, `release_build` = that release's build) stays, so the bot stays offline until `.bots resume` |
| `Pool.park.held` | `why` (serving_wait_beyond_max) - by framework: a bot kept online beyond `Bot.AutoLogin.Max` while it serves the wait it was seated in |
| `Guide.selection.selected` | `guide`, `steps`, `via` (absent: the route a login starts; level_match: `level`, `map`, `content_min`, `band_min`, `band_max`, `skipped_content_above`, `skipped_prereq`; off_map: the same without the band; post_cap_kind: `kind`; next_guide: `travelling`, `next_map`, `jump` (taken / not_taken; empty = no step jump), `jump_guide`; reselect_no_successor: `left`, `travelling`) |
| `Guide.selection.refused` | `guide` (empty when no one guide is meant), `reason`: chain_successor_deadly / chain_successor_prereq_blocked (`quest`, `prereq`) / chain_successor_not_a_route_for_bot (`detail`) / chain_successor_content_above_level (`content_min`, `level`) / chain_successor_on_other_map (`guide_map`, `map`, `followed`: the on-map route taken instead) / chain_successor_on_other_map_no_route (`guide_map`, `map`) / side_guides, content_above_level, opening_quest_prereq_blocked, no_guide_for_race_class (`level`, `count`, `content_min`, `quest`, `prereq`, `race`, `class` as the case has them) / condition_valid_false (`detail`) |
| `Guide.selection.none` | `reason` (no_guide_for_race_class: `race`, `class`, `level` - the bot parks with no route; post_cap_kind_empty / post_cap_kind_not_implemented: `kind`, the post-cap kind that gave no route) |
| `Guide.selection.goal_applied` | `result` (applied: `goal`; invalid: `raw`, the persisted value, and the default goal is derived) - a bot's persisted goal read at login; carries the guid only |
| `Guide.selection.history` | `finished` (guides excluded), `deadly` (guides avoided), `deadly_deaths`; `kind` route_deadly: `guide`, `deaths`, `level` - a route reached the death count in the bot's route history and selection avoids it (guid only); `kind` deadly_fallback: `level`, `excluded`, `first` - every guide that fits is one the bot keeps dying in, so selection runs without the exclusion |
| `Guide.selection.goal_set` | `from` (default = no goal set before), `to` - by gm (`.bots goal`) |
| `Guide.selection.chromie_time` | `expansion`, `offline` (written for the next login) - by gm (`.bots chromietime`) |
| `Guide.cursor.resumed` | `guide`, `step`, `steps`, `zygor_step`, `action`, `quest_id`, `step_map` (the map the resumed step is on; the bot travels there first when it is elsewhere), `cursor` |
| `Guide.cursor.skipped` | `guide`, `n`, `now_at`, `steps` |
| `Guide.cursor.dropped` | `guide`, `cursor_step` (the persisted step), `reason`: goal_changed (`recorded_goal`, `goal`) / not_loaded / side_guide (`level`) / not_a_route_for_bot (`detail`) / condition_valid_false / content_above_level, next_steps_above_level (`content_min`, `level`) / other_map (`guide_map`, `map`) / step_past_end (`steps`; the guide restarts) / chained_kept (`result` kept, `level`: the cursor is kept) - the login's persisted cursor is not resumed and a route is selected |
| `Guide.cursor.rewound` | `result` rewound (`reason` prereq_step_not_run, `to_step`, `action`, `prereq`, `quest`, `prereq_status`: the accept of `quest` waits on the route's own step for its prerequisite) / retry (`reason` objectives: `quest`, `to_step`, `action`, `attempt`; turn_in: `quest`, `attempt`) / requeued (`reason` unfinished_quest, `quest`, `to_step`, `action`, `rewind`) / refused (`reason` given_up_this_pass + `detail`, already_rewound_this_pass, prereq_status_final + `prereq_status`, no_step_can_make_progress + `route_steps`, `has_route_step`, `cursor`, `prereq_status`, no_rewind_left + `retries`; `prereq`, `quest`) |
| `Guide.cursor.fast_forward` | `kind`: homebind_moved (`from_map`, `to`, `area`) / intro_quest_given (`quest`, `ms`, `map`) / quest_skipped (`quest`, `reason`) / cannot_reward (`quest`, `status`) / map_not_questable (`map`, `start`, `rewarded`, `quests`, `skipped`, `level_before`, `level`, `xp`, `to`) / start_park_exit (`route`, `map`, `to`) - the start-map fast-forward and park exit |
| `Guide.cursor.finished` | `result` finished (`guide`) / parking (`why` no_successor_none_fits: `guide`, `level`; no_route_reachable: `map`, `level`) |
| `Guide.cursor.staged` | `guide`, `step`, `step_order`, `cleared_stop` (the stage released a stop first), `restage` (a `.bots quest` edit within the stage window applied it again) - by gm |
| `Guide.step.failed` | `guide`, `step`, `zygor_step`, `action`, `quest_id`, `reason`, `detail`, `framework_attempts`, `then` (relog / stop); a route stop (`StopForRoute`: the router finds no route) writes `then` stop with `guide`, `step`, `quest_id`, `reason`, `detail` only |
| `Guide.step.retry` | `guide`, `fail_step`, `resumed_at`, `cursor_fail_step`, `framework_attempts` |
| `Guide.step.open` | `guide`, `step`, `zygor_step`, `action`, `quest_id`, `objective`, `npc_id`, `npc_name`, `gameobject_id`, `item_id`, `from_step` (-1 = none), `step_map`, `step_x`, `step_y` - written once each time the bot's step changes; on the Gilneas map from step_order 35 on also `phases`, `aura_76642`, `area`, `x`, `y`; a kill step also `alive_within_reach` (`[{entry, alive}]`: the living objective creatures within `reach_yd`), `reach_yd`, `phases` |
| `Guide.step.skipped` | `guide`, `step`, `zygor_step`, `action`, `quest`, `kind` (the `bot_guide_step_defect` kind: quest_missing / no_starter / no_ender / starter_unspawned / ender_unspawned), `giver` (a `talk` row skipped with its step's dead row: the unspawned giver it would talk to), `via_giver` (that case), `detail` (the defect's text) - a row the compiler proved dead, passed before any travel, search or interaction; no `step.open` or ledger row for it; `kind` cond_only_false (`step_map`: a step whose `cond only` does not apply to the bot, passed without travelling there) / ground_hazard (the step kept walking the bot into a ground hazard) |
| `Guide.step.done` | `guide`, `step`, `zygor_step`, `ms` (since its `step.open`), `why` where the advancing site names one (left_map_with_it / ding_gate_met / arrived_over_point / item_objectives_full / objectives_complete) |
| `Guide.step.hold` | `kind`: assist_hold / release (`guide`, `steps`, `budget_clock_ms`, `travel_charged_ms`, `interact_charged_ms`; release: `held_ms`) - the party assist holds the route; instance_hold / instance_still_held (`map`, `lfg_state`, `guide`, `steps`) / inside_own_instance / back_on_world_map (`map`, `guide`, `steps`) - the route waits while the bot is in an instance; jump_hold (`guide`, `zygor_step`, `timeline`: a step that completes only through jumps, none of which applies) |
| `Guide.step.bound` | `kind`: complete (`guide`, `quest`, `objective`, `action`, `group_first`, `group_end`) / loop (`guide`, `from_step`, `to_step`, `action`, `quest`, `objective`) / wait_respawn (`action`, `quest`, `entry`, `respawn_s`, `budget_ms`) / hunt_point (`quest`, `point`, `points`, `source`, `x`, `y`, `z`) / hunt_all_empty (`quest`, `points`) - a bound step group |
| `Guide.step.watch` | `kind` phase (`phases`, `aura_76642`, `alive`, `vehicle`, `q14221_rewarded`, `was_phases`, `was_flags`, `was_vehicle`, `area`, `zone`, `x`, `y`, `z`, `zygor_step`, `quest`) / set_down (`x`, `y`, `z`, `halted`, `stopped`, `forced_rest`, `alive`, `movie`, `assist_hold`, `finished`, `travel_plan`, `hist_open`, `since_last_run_ms`, `in_vehicle`, `carried_seat`, `casting`, `combat`, `spline_final`, `mm_type`) - the Gilneas phase and set-down watches |
| `Guide.step.stuck` | `kind` level (`level`, `level_min`, `guide`, `dwell_min`) / step (`guide`, `dwell_min`, `level`) - once per level / step past the stuck threshold of played time |
| `Guide.step.travel_budget` | `kind` arrived (`action`, `quest`, `travel_charged_ms`, `travel_timeout_ms`, `interact_budget_ms`, `interact_charged_ms`, `target`; under `Bot.Questing.Debug`) / spent (`action`, `quest`, `budget_ms`, `target`: the walk spent the whole travel budget) |
| `Guide.step.diag` | `kind` cursor (`steps`, `action`, `quest`, `npc`, `target`) / reason (`action`, `quest`, `reason`, `detail`) - why a step cannot proceed, under `Bot.Questing.Debug` |
| `Guide.step.floor` | `zygor_step`, `step_id`, `quest`, `x`, `y`, `uimap`, `from_x/y/z`, `floors` (every floor, its UiMap, path type, length, end offset), `rule`, `z` - a step point with more than one floor, once per (bot, step) per 30 s, under `Bot.Questing.Debug` |
| `Guide.quest.accepted` | `step` (-1 = none), `quest`, `quest_level`, `from` (npc / gameobject / item), `entry` (the giver), `giver_guid` |
| `Guide.quest.objective` | `step`, `quest`, `objective` (QuestObjective id), `objective_type`, `object` (its ObjectID), `from`, `to`, `required` (the objective's Amount) - written when the count the bot sees for an objective of a quest on its log changes; a count first seen is the baseline, not a row |
| `Guide.quest.objectives_done` | `step`, `quest` - once per quest while it is on the log, after the `objective` row that completes it; a quest already complete when first seen (login, or accepted complete) has none |
| `Guide.quest.reward_picked` | `step`, `quest`, `item`, `choice` (index; -1 = a package), `of` (choices), `package` (0 = none), `why` |
| `Guide.quest.turned_in` | `step`, `quest`, `quest_level`, `to` (npc / gameobject / self: an auto-complete quest, `entry` 0), `entry` (the ender), `xp` (what `Player::RewardQuest` granted; 0 at max level), `reward_item` (0 = none) |
| `Guide.quest.given_up` | `step`, `quest`, `reason`, `then` (abandoned / kept / abandon_refused); reason no_log_slot_to_free adds `slots_used`, `slots` |
| `Guide.quest.declined` | `step`, `quest`, `reason`: or_alternative_held / no_starter_alternative_has_one (`alternative`) / variant_prerequisite_outside_race_class / prerequisite_declined (`prereq`) / other_branch_taken (`branch`, `prereq`) / gates (`detail`: the take-quest gates that refused it) - an accept step the bot does not take |
| `Guide.quest.problem` | `step`, `quest`, `reason` (the PROBLEM_* key), `problem_type`, `detail`, `recorded` (false when the ledger guard or `Bot.Questing.LogProblems = 0` refused it), `first_sighting` (this call put a defect the ledger did not know yet) |
| `Guide.quest.staged` | `quest`, `verb` (add / complete / reward / remove), `status` (QuestStatus after it) - by gm |
| `Guide.quest.problem_marked` | `quest`, `reason`, `status` (fixed, or the decision set) - by gm; no bot |
| `Guide.quest.edited` | `quest`, `window_s`, `note`, `step_order`, `index`, `from_index` - a quest edit inside the restage window put the cursor back at the staged step |
| `Guide.interact.talk` / `gossip` / `click` / `use` / `cast` | `step`, `entry`, `guid`, `quest`, `result`, `kind` (the site: talked_to / interacting / not_an_objective / bound_step / scripted / scripted_pick / spell_click / ride / lock_key / plain_use), objective `total_from`/`total_to` where the site reads it; gossip: `menu`, `option`, `option_text`; click: `spell`, `cast_result`, `wanted_entry` (a substitute's wanted gameobject); use: `item`, `spell`, `gameobject`, `result` (used / credited / seated / holding / scene_ended_no_credit / needs_focus / walking_to_scene); cast (a `cast` step): `spell` (the spell cast: the step's, or the item-enchant ability a trade-skill step spell stands for), `step_spell`, `result` (cast / credited) |
| `Guide.interact.use` (by `kind`) | gameobject (`gameobject`, `name`, result used) / gameobject_objective (`gameobject`; credited: `use_did_not_credit`; gave_up: `reason`) / spawnless_monster (`gameobject`, `name`) / spawnless_objective (`gameobject`, `objective_entry` or `total_from`/`total_to`) / click_credit_wait (`gameobject`, `wait_ms`, result holding) / pay (`name`, `copper`, `total_from`, `total_to`, result paid) / scripted_area_trigger (`script`, `x`, `y`, `z`, result area_trigger) / text_emote (`text_emote`; gave_up: `reason`) / spellcaster (`spell`, `why` zone_change) / inn (`home_map`, `home_x/y/z`, result bound_hearthstone) / quest_item (`item`, `spell`, `yd` or `why` spell_conditions_name_creature / spell_makes_objective_item + `objective_item`, `guide_item`) / quest_item_cast (`item`, `spell`, `cast_spell`, `cast_result`, `guide_item`) / quest_item_self (`item`, `spell`, `objective`, `objective_entry` or `why` monster_objective_not_in_world / objective_item_no_source + `detail`) / scripted (result started: `trigger`, `hold_ms`, `hold_src`, `end`; walking_to_scene: `areatrigger`, `yd`, `x`, `y`, `z`; holding: `trigger`, `why`, `wait_ms`; joining_fight: `trigger`, `other`; rearm: `trigger`, `rearm`, `of`; restarted / gave_up: `trigger`, `why`, `end`, `ms`, gave_up `triggers`; event_ended: `how`, `ms`; credited: `ms`) |
| `Guide.interact.gossip` (gameobject) | result no_option (`option`, `menu`, `options`) / picked (`option`, `menu`, `option_text`): the step's gossip id on a gameobject |
| `Guide.interact.ride` | `entry`, `guid` (the vehicle), `quest`, `result` seated (`seat`, `clicks`) / left (`why` spells_serve_no_open_objective / arrived_at_point / no_point_to_drive_to) |
| `Guide.interact.click` (ride) | `kind` ride, result ride_click: `click`, `spell`, `outcome` - one ride spell-click on a quest vehicle |
| `Guide.interact.cast` (vehicle) | `kind` vehicle_attacker / vehicle_target, `spell`, `vehicle`, `cast_result`, `result` (cast / refused), `exact_yd`; attacker: `victim_is`, `area_covers`, `rider_attackers`, `vehicle_attackers`, `rider_hp_pct`, `quest_status`; target: `yd`, `x`, `y`, `z` - a vehicle spell of a quest vehicle |
| `Guide.interact.pet_action` | `entry`, `guid` (the possessed unit), `quest`, `result` possessed (`slot`) / fired (`slot`, `spell`; `why` no_open_objective, or `spell_name`, `objective`, `target_entry`, `yd`, `firing`) / flying (`objective`, `x`, `y`, `z`, `target_entry`, `yd`, `speed`) / regaining (`slot`, `click_step`, `gameobject`, `attempt`) / dismissed (`why`, `quest_status`, `step_action`, `step_quest`) - a possessed unit's pet bar |
| `Guide.interact.scene` | `result` trigger (`scene`, `trigger`, `package`, `instance`, `ms`, `wait_for`) / movie_started, movie_complete (`movie`) / choice_picked (`choice`, `response`, `spec`, `spec_name`) / choice_not_offered (`choice`, `response`, `spec`) - the scene triggers, movies and PlayerChoice answers the framework plays for a bot |
| `Guide.route.loaded` | `result` loaded (`guide`, `source`, `steps`, `bound`, `faction` both / Alliance / Horde) / jumps (`guide`, `jumps`, `steps`) / empty (`reason` no_steps, `guide`, `source`) / jump_dropped (`reason` condition_without_rows, `guide`, `jump_row`, `ord`, `cond`) / refused (`reason` condition_without_rows, `step_id`, `role`, `cond`) - a guide route loaded on first use; no bot |
| `Guide.route.dungeon_loaded` | `result` loaded (`map`, `guide`, `source`, `steps`, `kill_steps`, `tips`) / empty (`reason` no_steps, `guide`, `map`) - a dungeon guide loaded on first use; no bot |
| `Travel.plan.planned` | `from_map/x/y/z`, `from_uimap`, `to_map/x/y/z`, `to_uimap` (the UiMaps the router resolved), `found`, `hops`, `expanded`, `ms`, `us` (the plan in microseconds), `links` (implicit-link checks made), `cost_s` - every router query, a trip's or not |
| `Travel.plan.parity` | `source` (trip/step), `to_map/x/y`, `found`, `hops`, `cost_s`, `fast_us`, `ref_us`, `fast_links`, `ref_links`, `match`, `why` - one per bot of `.bots router parity` (the precomputed links against the per-pair reference scan) |
| `Travel.executor.trip_open` | `trip_no`, `site`, `to_map/x/y/z`, `to_uimap`, `from_uimap`, `plan_to_uimap`, `cost_s`, `plan_len_yd`, `straight_yd` (same map), `route` (the hops) |
| `Travel.executor.hop_open` | `trip_no`, `hop`, `hops`, `kind`, `edge_id`, `title`, `cost_s`; walk: `dst_x/y`, `z_given` (0 = none), `z_used`, `z_source` (given / vmap / grid / bot), `d2`; edge: `edge_kind` |
| `Travel.executor.move` | `trip_no`, `hop`, `d2`, `path_found`, `path_type` (PathGenerator flags), `points`, `path_len`, `end_x/y/z`, `end_to_dst` - each MovePoint a walk hop issues |
| `Travel.executor.mount` | `trip_no`, `hop`, `kind` (walk / fly), `mounted`, `d2`, `summary` - a walk/fly hop's mount attempt that cast (mounted or casting) or failed; a hop the walk covers faster, indoors or below the riding level writes nothing |
| `Travel.executor.watchdog` | `trip_no`, `hop`, `change` (progress / held / no_progress_5s / fired), `d2`, `best`, `best_age_ms` - written when the walk watchdog's state changes |
| `Travel.executor.hop_action` / `hop_failed` / `hop_done` | `trip_no`, `hop`, `edge_id`, `edge_kind`, `title`; action: `summary`; failed: `reason`, `summary`, `then` (stop / backoff); done: `ms`, `how` (edge: landed / jumped / map_changed / at_dst) |
| `Travel.executor.replan` | `trip_no`, `why`, `found`, `cost_s`, `route` |
| `Travel.executor.teleported` | `trip_no`, `hop`, `hops`, `kind`, `edge_id`, `map`, `x`, `y`, `z` - a teleport the trip did not plan (a GM port, a summon, corpse recovery, a fast-forward) completed while the trip was open: the current hop was a walk/fly hop, or an edge hop that had not acted and is not an areatrigger hop. The `trip_close` (`teleported`) follows; the step controller plans again from the new position, with no `bot_stopped` row |
| `Travel.executor.trip_close` | `trip_no`, `outcome` (arrived / the abandon reason / superseded / cleared / logout / teleported), `detail`, `ms`, `hops_done`, `hops`, `replans` |
| `Travel.plan.step_off_map` | `guide`, `step`, `from_map`, `to_map`, `found` - the resumed guide step is on another map; under the bots debug log level only, as the router query (`found`, which writes its own `plan.planned`) runs only then |
| `Travel.plan.no_travel_mode` | `map`, `guide`, `why` - the bot cannot travel to the guide's map and selects a route on its own map; throttled to `TRAVEL_PLAN_LOG_INTERVAL_MS` |
| `Travel.plan.exit_object` | `why` (no_route / cannot_walk_out), `from_map`, `from_x/y/z`, `to_x/y/z`, `step`, `object`, `entry`, `object_x/y/z`, `landing_map`, `landing_x/y/z` - the step's travel takes a teleport object out of the map |
| `Travel.executor.exit_object` | `what`: `use` (`object`, `entry`, `x/y/z`), `took` (`map`, `x/y/z`, `area`), `not_moved` (`object`, `entry`), `not_reached` (`object`, `entry`, `after_s`, `left_yd`) |
| `Travel.executor.map_arrived` | `via` (cross_map: `map`; guide: `map`, `guide`) - the cross-map travel or the guide's route travel reached its map |
| `Travel.executor.portal_refused` | `entry`, `spell`, `result`, `silenced`, `pacified`, `fleeing`, `confused`, `stunned`, `rooted` - the portal's cast did not start a teleport |
| `Travel.executor.mount_ability` | `what`: `riding_granted` (`skill_from`, `skill_to`), `skyriding_learned` (`spell`, `known`, `spellinfo`), `warband_mount_granted` (`spell`), `foreign_dismounted` (`spell`, `warband_spell`) - `BotTravelMgr::EnsureMountAbility` |
| `Travel.executor.dismount` | `spell` (the removed mount aura, 0 none) - `BotTravelMgr::Dismount` |
| `Travel.steer.leg` | `caller`, `dst_x/y/z`, `leg_x/y/z` (the leg's end, at most 80 yd 2D ahead), `turn_deg` (0 / ±30 / ±60), `leg`, `far`, `d2`, `path_type`, `points`, `path_len`, `leg_cause` (none = a navmesh path or TrinityCore's swim/fly line; for a flying bot `air` = the direct line, `air_cruise` = PlanFlightLine's climb/cruise/descend, `air_land_near` = a landing in the open near a ground target under a model, the walk in steered on the ground), `dst_shortcut` (the direct path's shortcut cause: none / no_navmesh / ignore_pathfinding / start_tile / dest_tile / air); an air leg adds `air_tries`, `min_clearance`, `land`, `ground_target`, `speed`, and an `air_land_near` leg `near_x/y/z` (the landing point), `near_ring`, `near_walk_len`, `near_judged`, `near_refused` (refusal counts of the candidates before it) - each leg a steered walk issues |
| `Travel.steer.blocked` | `caller`, `dst_x/y/z`, `d2`, `legs`, `dst_shortcut`, `tries` (each refused candidate as `bearing-or-label:path_type:z:cause`; a flying bot's `air:<why> cruise:<why>`, then ` near:<reason=count,...>` when no landing near the target was found - nosurface, roof, water, height, nopoly, budget, path<hex>, gap, long, fly), `flying`, `can_fly`, `swimming` - no candidate leg was walkable |
| `Travel.steer.fall` | `caller`, `dst_x/y/z`, `ground_z`, `drop`, `dst_shortcut` - a bot hovering over 10 yd above the ground is dropped before it steers |
| `Travel.steer.hold` | `caller`, `dst_x/y/z`, `why` (`in_flight`: the bot rides a taxi, `IsInFlight`) - BotSteer::MoveTo issued nothing; one row per taxi ride, not one per call (a bot on its own flying mount, `IsFlying`, steers as usual) |
| `Travel.steer.moveto` | `x`, `y`, `z`, `timeout_s`, `mode` - by gm (`.bots moveto`) |
| `Travel.steer.walk_check` | `reason`, `validated`, `kind`, `map`, `from_x/y/z`, `to_x/y/z`, `segment`, `at_x/y`, `ground_z`, `line_z`, `detail`, `steps`, `probes`, `rays`, `max_below`, `max_above`, `hit_x/y/z`, `hit_go`, `slides`, `grids_loaded`, `walk_us`, `trace` - by gm (`.bots walkcheck`) |
| `Travel.steer.walk_probe` | `map`, `x`, `y`, `z`, `grid`, `vmap`, `go_floor`, `height`, `height_novmap`, `go_floor_doors_open`, `height_doors_open` - by gm (`.bots walkprobe`) |
| `Travel.teleport.teleported` | `source` (coords / tele / quest / creature / place), `to_map`, `to_x/y/z`, `offline` (the position is written for the next login) - by gm (`.bots teleport`, `.bots place`) |
| `Travel.teleport.refused` | `source` (as `teleported`), `to_map`, `to_x/y/z`, `from_map`, `reason` (a TransferAbortReason name from `Map::PlayerCannotEnter` for another map, or map_disabled / teleport_state / battleground_map / expansion / unknown), `detail` (the reason number, `arg`, MapDifficultyXConditionId, or the teleport state) - `Player::TeleportTo` refused an online bot's teleport; by gm (`.bots teleport`, `.bots place`) |
| `Travel.teleport.movement_dropped` | `motion`, `live_spline`, `spline_x/y/z`, `to_x/y/z` - movement planned before a teleport, dropped when the teleport is acknowledged; by framework |
| `Travel.flight.leg` | `how` (taxi / fly), `result`. taxi, one row per `BotTravelMgr::BoardTaxi` verdict: `from` / `to` (taxi node ids), `hops`, `result` (boarded / unknown_node / no_route / core_refused), `why` (core_refused: the core's preconditions), `instant` (InstantFlightPaths), `stale_path_cleared` (a taxi path restored from a logout mid-flight was cleared first); taxi `result` continued: `to_map`, `node`, `path` - the flight stepped over a map boundary. fly, `from_x/y/z` and `to_x/y/z` on every row but landed: launched: `dist` (2D), `cruise_z`, `capability`; refused: `why` (an area on the line refuses flying / terrain too high / vmap obstacle / the mount capability here); not_worth: `air_s`, `ride_s`; landed: `to_x/y/z` (the leg's target), `from_target_yd`, `ground_z` (-200000 when no ground lies under the probe) |
| `Travel.navlink.cross` | `via` (dungeon / steer), `link`, `kind`, `result`, `from_x/y/z` (where the hop started), `far_x/y/z` (the far mouth). dungeon (`BotDungeonMgr::TryNavLinkCross` / `UpdateCross`): `reason` (the caller: follow / stalled / nopath / guide / route), `result` hop / crossed / timed_out / dropped / refused / would_refuse; crossed and timed_out: `distance` (yd to the far mouth); timed_out: `after_s`; dropped: `why` (hazard / wipe); refused / would_refuse: `why` (the walk validator's reason). steer (`BotSteer::MoveTo`): `caller`, `distance`, `result` hop at the launch, then one crossed (within 3 yd of the far mouth) or timed_out (10 s without it) row judged on the bot's later steer ticks; `Travel.steer.nav_link` phase=hop is written beside the hop row |
| `Travel.navlink.areatrigger` | `what` (enter / leave / resend / stays / refused_run / reenter), `trigger`, `map`; enter: `teleport_trigger`; resend: `retry`, `retries_max`, `x/y/z`; stays: `retries`; refused_run: `to_map`, `to_x/y/z`, `x/y/z` - the bot's area-trigger scan (`BotMgr`) |
| `Combat.target.situation` | `from`, `to` (travelling / objective_area / grinding), `step` (-1 = none), `score` (the objective-area score), `block` (the target block the new situation plays) - written when the situation changes |
| `Combat.target.decision` | `situation`, `verb` (engage / rest / hold / yield), `rule` (the block), `line` (the block's rule that decided), `bot_hp`, `candidates` (`attackers`, `party_fights`, `in_the_way`, `objectives`, `in_range`); a pick: `entry`, `guid`, `name`, `distance`, `hp`, `objective`; rest: `rest_pct` - written when the situation, verb, pick or rule changes |
| `Combat.target.area` | `situation` (objective_area / grinding), `step` (-1 = none), `ms`, `yards` (walked under the bot's own power), `kills` (the layer's picks that died), `ended_by` (situation / step) - written when a stint in a fighting situation on one step ends |
| `Combat.rotation.engage` | `entry`, `guid`, `name`, `started_by` (bot: the bot's own engage stamped a unit of this fight within the 10 s before it opened; attacked otherwise), `distance`, `bot_hp`, `target_hp` - a fight that opens and kills the bot between two updates still writes engage, then fight_end result=died |
| `Combat.rotation.fight_end` | `ms`, `kills`, `result` (won / died / retreat / evade), `hp_from`, `hp_to`, `entry` |
| `Combat.rotation.cast_unverified` | `spell`, `site`, `why`; the not-applied row (`why` the core's reason): `target_entry`, `hp_from`, `hp_to`, `read_ms`, `deferrals`; `why` dropped_unchecked_bot_stopped / dropped_unchecked_queue_full / target_gone / the verifier's skip reason (that row also carries `power_before`, `runes_before`); failed_cast_end: `cancel_site`, `result`, `cast_ms`, `moving`, `distance`, `cast_distance`, `caster_dead`; cancelled_by_core: `cancel_site`, `result`, `left_ms`, `cast_ms`, `moving`, `by_spell`, `caster_dead` |
| `Combat.rotation.strategy_set` | `what` (strategy: `strategy`, `effective`; rotation: `spec`, `strategy`) - by gm |
| `Combat.target.mark` | `icon`, `cleared`; set: `entry`, `spawn` - by gm (`.bots mark`); by bot: `icon`, `cleared` false, `entry`, `target`, `icon_name` - the skull the party's marking bot sets |
| `Combat.retreat.start` | `step`, `hp`, `floor_pct`, `ttd_s`, `ttk_s`, `losing`, `attackers`, `distance`, `new_hostiles`, `retreat_no`, `attackers_text` |
| `Combat.retreat.end` | `ended_by` (recovered / budget / died / logout), `ms`, `hp`, `recover_pct`, `attackers`, `in_combat` - a retreat open at the death closes with died before `death.died`; at a logout with logout (`ms` only) |
| `Combat.spacing.step_aside` | `phase` (start / end), `other_entry`, `other_guid`, `apart_yd`, `n` (end row) |
| `Combat.spacing.back_off` | `other_entry`, `other_guid`, `distance`, `min_yd`, `max_yd`, `bearing`, `mob_orientation`, `absolute`, `relative` |
| `Combat.rest.start` | `rest_id`, `seg`, `step`, `hp`, `mana`, `line_pct`, `opened_by` (gm / ready_gate / mana_line / health_line) |
| `Combat.rest.end` | `rest_id`, `seg`, `ms`, `hp_from`, `hp_to`, `mana_from`, `mana_to`, `line_pct`, `recuperate`, `exit`, `reason`, `aura_end`, `opened_by` (the start row's opener), `combat_by` (reason=combat: bot or the attacker that opened the fight; - otherwise), `held_for`, `food`, `drink` |
| `Combat.death.died` | `cause` (creature / player: a killer; environmental: no killer and an environmental damage tick within 2 s; self: no killer otherwise; unknown: no `Unit::Kill` seen), `env_type` (0 exhausted, 1 drowning, 2 fall, 3 lava, 4 slime, 5 fire; 0 unless environmental), `killer_entry`, `killer_guid`, `killer_name`, `killer_level` (`GetLevelForTarget(bot)`), `killer_raw_level`, `killer_max_hp` (0 / empty without a creature or player killer), `bot_max_hp`, `map`, `x`, `y`, `z`, `instance` (read in `Unit::Kill`), `attackers`, `hp_before`, `mana_before`, `guide`, `step`, `quest_id`, `dungeon_map` - a session that starts on a dead bot writes none (the previous session wrote it) |
| `Combat.death.environmental` | `env_type`, `damage`, `hp` (percent before the tick), `in_water`, `under_water`, `map`, `x`, `y`, `z`, `motion` (movement generator type); env_type 3 adds `liquid_status`, `liquid_level`, `liquid_type`, `liquid_flags` - one per tick of `Player::EnvironmentalDamage`, only at `Bot.EventLog.Level` >= 1 |
| `Combat.death.revived` | `how` (in_place / offset / dungeon_entrance: written by the corpse-recovery revive after `OnBotResurrected`; resurrected_by_player: the first update that sees the bot alive), `dead_ms` (from the death; after a dead login, from the login), `offset_yd`, `step`, `deaths_at_step` (this death counted), `offset_tried`, `offset_not_clear`, `offset_no_floor`, `offset_no_walk` (a failed search for a revive point away from the camp, on its in_place row; 0 otherwise) - the third death at a step writes it before `Guide.step.failed` and the step_relog logout |
| `Combat.death.no_entrance` | `map`, `instance_id`, `reason` - `ReviveAtDungeonEntrance` resolves no entrance; the bot keeps the framework revive |
| `Combat.death.held` | `rule` (Carrier / CarrierTooFar / OtherInstance / NoCarrier: the dungeon death's decision; WipeRecovery: the wipe latched), `reason`, `held_ms` (since the death; 0 on the decision row), `hold_ms`, `own_hold_ms` (WipeRecovery: the hold the corpse's own death decision set) - written by `HandleDungeonDeath` at the decision and where a wipe latches |
| `Combat.spec.spec_set` | `from`, `to`, `from_name`, `to_name`, `why` (roster / player_choice / lfg_role / gm), `by`, the role and class counts |
| `Combat.spec.talent` | `spec`, `ranks` (0 in selection mode), `level`, `mode` |
| `Combat.rotation.cast` | `what` (cast / start_attack / peel / override / victory_rush_heal / recuperate / pet_probe / idle / starts_melee / not_cast), `strategy`, `spell`, `target`, `line` (the rotation rule); cast: ; peel: `target_entry`, `target_hp`, `on`; override: `cast_id`; victory_rush_heal: `hp_from`, `hp_to`, `max_hp`, `gain`, `ten_pct`; recuperate: `result`, `mounted`, `resting`, `hp`; pet_probe: `pet_guid`, `resolved`, `pet_entry`, `alive`, `in_world`, `loading`, `pet_spells`, `marks`; idle: `why`; starts_melee: `why`, `distance`, `in_combat`, `victim_targets_bot`; not_cast: `gate` (ready / gcd / retreat_cast_time / hazard_escape / vehicle_seat; hazard_escape: an in-instance hazard escape is under way and the spell would hold the bot in place), `site`, vehicle_seat adds `vehicle_entry` - cast, start_attack, peel, pet_probe, idle only under `Bot.Rotation.Debug` where the text was gated |
| `Combat.rotation.cast_refused` | `strategy`, `spell`, `result`, `result_id`, `site`, `line`; NO_POWER adds `power`, `power_now`, `power_max`, `power2`, `power2_now`, `power2_max`, `cost` (`type:amount` pairs) - one per (bot, spell) (NO_POWER: one per 5 s bucket); `again` = true on the later rows of an override cast (debug text) |
| `Combat.rotation.cast_verified` | `spell`, `target_entry`, `target`, `hp_from`, `hp_to`, `aura`, `site`, `cast_distance`, `deferrals`, `deferred_by`, `read_ms`, `power_before` (the bot's primary power before the cast, Runic Power x10 for a Death Knight), `runes_before` (a Death Knight's ready runes, -1 for every other class) - the verifier read health or an aura moved |
| `Combat.rotation.cast_cancelled` | `spell`, `cancel_site`, `result`, `left_ms`, `cast_ms`, `moving`, `by_spell` - the core cancelled a cast-time cast, under `Bot.Rotation.Debug` |
| `Combat.rotation.cast_miss` | `spell`, `target`, `result` - the core's hit result of a cast, under `Bot.Debug.SpellHits` |
| `Combat.rotation.interrupt` | `what` (band_probe / claim_release / claim_skip / claim_inject / kick / missed_casting / casting_cancel / retreat_interrupt), `victim_entry`, `victim_guid`, `cast_id`, `spell`, `rank`, `remaining_ms`, `holder`, `reason`, `claim`, `own_spell`, `window_ms`, `site` (the fields of the text line of that name) - band_probe under `Bot.Rotation.Debug` |
| `Combat.rotation.channel_cancel` | `spell`, `hp`, `mana` |
| `Combat.rotation.derived_spell` | `derived`, `resolved` - once per (bot, derived spell, level) under `Bot.Rotation.Debug` |
| `Combat.rotation.resurrect` | `what` (known / no_spell / raised / refused / dead_member_priority), `target`, `spell`, `result`, `in_combat`, `distance`, `map`, `known_spells`, `out_of_combat`, `battle_res`, `picked`, `tank`, `healer`, `first`, `dead_in_reach` |
| `Combat.rotation.pet_stance` | `pet`, `pet_entry` - a passive pet set to defensive |
| `Combat.heal.cast` | `target`, `spell`, `band_pct`, `now_pct`, `projected_pct`; with the heal prediction on `net_pct_per_sec`, `window_hits`, `window_damage_pct`, `window_heal_pct`, `window_s`, `incoming`; with `Bot.Heal.IncomingPredict` on also `loss_pct`, `rate_loss_pct` (damage rate x look-ahead), `damage_rate_pct_per_sec`, `look_ahead_s`, `due_pct` (cast bars + predicted casts + swings), `heal_rate_pct_per_sec`, `predicted` (the SmartAI predicted-cast list, text); `incoming` and `predicted` entries end with `learned` (the learned store's average) and `halved` (the hit lands on a healer's own absorb-shared cast) markers |
| `Combat.heal.enemy_timer` | `caster`, `entry`, `source` (update_ic / health_pct ...), `event`, `spell`, `cast_ms`, `land_ms`, `target_kind` (victim / random hostile / random hostile not top / area), `victim_count`, `victims` (text: each victim's percentage and `[damage; store avg over hits or empty; SpellInfo estimate]`), `split_over` (random targets); health_pct adds `health_pct`, `band_pct`, `drain_pct_per_sec` - one per predicted enemy cast and healer, only under `Bot.Rotation.Debug` |
| `Debug.heal.incoming_largest` / `prune` / `learned_flush` | incoming_largest (bot): `pct`, `unit`, `within_ms` - a new largest `incoming_pct` answer since boot; prune: `pruned`, `idle_ms`, `kept` (by framework, every 10 s a damage window was dropped); learned_flush: `rows`, `shutdown` (by framework, the learned enemy damage write-back) |
| `Combat.heal.predict` | `target`, `now_pct`, `projected_pct`, `over`, `over_now_pct`, `over_projected_pct` - the projection changed the pick, under `Bot.Rotation.Debug` |
| `Combat.heal.nothing` | `reason`, `spell`, `band_pct` |
| `Combat.heal.swap` / `swap_declined` / `swap_kept` | swap: `cast_id`, `to`, `to_hp`, `delta`, `from`, `from_hp`, `cancelled_spell`, `left_s`, `replacement_spell`, `replacement_gcd_left_ms`, `remaining_ms`, `since_last_ms`; swap_declined: `spell`, `target`, `target_hp`, `delta`, `not_far_enough`, `out_of_range`, `covered`; swap_kept: `to`, `to_hp`, `from`, `from_hp`, `why`, `spell` - the two declines under `Bot.Rotation.Debug` |
| `Combat.spacing.out_of_melee` | `what` (summary / closed / out), `strategy`, `enemy`, `entry`, `out_s`, `combat_s`, `closes` (summary), `distance` (out) |
| `Combat.spacing.posture` | `what` (melee / ranged / geometry / take_spot_behind), `target`, `entry`, `distance`, `melee_reach`, `threat`, `off_facing_deg`, `behind`, `attackers` (melee); `min_yd`, `max_yd` (ranged); geometry: `x`, `y`, `facing`, `target_guid`, `target_x`, `target_y`, `target_facing`, `victim`, `attackers`; take_spot_behind: `victim` |
| `Combat.spacing.step_back` | `what` (step / escape_too_far), `target`, `entry`; step: `outside_arc`, `attackers`, `step_yd`; escape_too_far (the in-instance escape found no spot that keeps the victim; once per refusal streak): `source`, `spell`, `radius`, `limit_yd` (the farthest from the victim, centre to centre, a spot may be), `in_melee`, `chosen` (refused), `candidates`, `safe` (geometry-safe spots) |
| `Combat.avoid.hazard` | `what` (clear / front_arc / ground / avoiding / cancel_cast / finish_cast / no_spot), `source`, `spell`, `radius`, `arc_deg` (front_arc); the in-instance front_arc and ground: `chosen` (straight: away from the effect / cone: sideways out of the arc / ring: a spot on a ring around the victim, or the bot without one), `candidates` (spots generated), `safe` (outside every known effect and within the hold), `spot_x`, `spot_y`, `victim_yd` (the spot's centre distance to the victim, 0 without one), `limit_yd` (the hold, centre to centre, 0 without a victim), `keeps_posture` (the spot is where the combat posture keeps the bot: outside the ranged or healer band's inner edge, or behind the target for a melee damage dealer); no_spot (no victim to keep and no usable spot; once per refusal streak): `candidates`, `safe`; cancel_cast and finish_cast: `spell` (id), `left_ms` (the cast time left; the quest path's cancel_cast has none); finish_cast (the in-instance escape lets the cast that holds the bot in place end first, then moves): `why` (grace: 500 ms or less left / source_low_hp: the spell targets the hazard's own unit at 20% health or less), `target_hp` (-1 when the spell does not target the source) |
| `Combat.target.assist` | `what` (attack / drop / dismounted / quest_cap_expired / quest_ends), `aided`, `target`, `entry`, `reason`; drop: `target`, `entry`, `reason` (why the assist let go of its target); quest_cap_expired: `cap_s`; quest_ends: `ms`, `reason` |
| `Combat.target.threat_hold` | `what` (resume_holding_enemy / hold_no_threat / hold_ceiling / resume_under_line / resume_window_over), `target`, `entry`, `holder`, `against`, `mine`, `hers`, `share_pct`, `ceiling_pct`, `enemies`, `wait_ms` |
| `Combat.target.stealth_hold` | `target`, `entry`, `distance`, `cooldown_ms`, `hold_ms` |
| `Combat.target.attack` | `name`, `entry`, `guid`, `level` (the spawn's), `level_for_bot`, `bot_level`, `bot_hp`, `objective`; a non-objective pick adds `item`, `quest` - the bot starts attacking the pick of the quest controller |
| `Combat.target.grind` | `what` (start / done / kill), `step`, `action`, `level`, `gate`, `radius`, `x`, `y`, `budget_min` (start); `start_level`, `minutes`, `kills`, `gate` (done); `kills`, `name`, `entry`, `level` (kill) |
| `Combat.target.unreachable` | `name`, `entry`, `spawn`, `ms`, `closest_yd`, `distance` - the pick has no line of sight and made no progress |
| `Combat.retreat.line` | `dir_x`, `dir_y`, `from_x`, `from_y`, `from_z`, `old_z`, `traced`, `z`, `x`, `y`, `reach`, `us` - one per candidate line of a retreat choice |
| `Combat.retreat.blocked` | `step`, `at_x`, `at_y`, `at_z`, `hp`, `attackers`, `progress_yd`, `to_x`, `to_y`, `to_z`, `away_yd`, `new_hostiles`, `in_s` |
| `Combat.retreat.regroup` | `step`, `action`, `hp`, `recover_pct` - on the hold-log timer |
| `Combat.retreat.feign_death_end` | none - the bot stands up from Feign Death, no attacker left |
| `Combat.rest.spot` | `harm`, `x`, `y`, `z`, `map`, `liquid_status`, `liquid_level`, `liquid_entry`, `liquid_flags`, `in_water`, `under_water`, `immune`, `breath_timer`, `collision` |
| `Combat.rest.drops_victim` | `victim`, `entry`, `guid`, `distance`, `rest_id`, `seg` |
| `Combat.spec.pinned_rotation` / `deferred_in_combat` / `rotation_fallback` / `strategy_override` / `role_unassigned` | pinned: `pinned`, `spec`, `lfg_role_spec`; deferred: `lfg_role_spec`; fallback: `spec`, `strategy`, `used`; strategy_override: `what` (unknown / login), `strategy` (by guid); role_unassigned: `role`, `spec`, `spec_id`, `class`, `why` (no bot) |
| `Combat.death.resurrection_answer` | `what` (accepted / declined), `resurrecter`, `resurrecter_guid`; accepted: `battle_res`; declined: `reason` (combat_resurrection_charge_spent) - a bot's answer to a resurrect request; the stand-up is the `death.revived` row how=resurrected_by_player |
| `Combat.metrics.spellhit` | `caster`, `caster_entry`, `caster_guid`, `spell`, `victim`, `amount`, `absorbed`, `resisted`, `blocked`, `crit`, `sp`, `kind` - under `Bot.Debug.SpellHits`; the caster's bot when it is a player, the victim's otherwise |
| `Combat.metrics.threat` | `enemy`, `entry`, `enemy_guid`, `holder`, `holder_guid`, `strategy`, `totals` (by the holder when it is a player) |
| `Combat.metrics.split` | `bot`, `strategy`, `direction`, `counterpart`, `entry`, `damage`, `hits`; or `more_counterparts` (no bot) |
| `Combat.metrics.run` | `group`, `map`, `dungeon_id`, `pulls`, `kills`, `deaths`, `seconds`, `why` (no bot) |
| `Combat.metrics.bot` | `name`, `strategy`, `dealt`, `dealt_hits`, `victims`, `taken`, `taken_hits`, `attackers`, `deaths` (by guid) |
| `Group.*` (every row) | the instance block on `finder.*` and `run.enter` / `run.end` / `run.leave`: `lfg_dungeon` (LFGDungeons id), `map` (its map), `instance_id` (0 before the instance exists), `difficulty`, `instance_type` (`dungeon` / `raid` / `scenario`, from the LFGDungeons row: a `ScenarioID` is a scenario, `LFGDungeonData::raid` a raid; `unknown` for an id the finder does not hold), `group_size`, `group`; every other Group row carries the join key `group` (the group guid, "" for none) and `instance_id`. `by` is `framework` where the manager acts on the bot |
| `Group.finder.candidate` | `dungeon`, `verdict` (candidate / not_candidate / surplus: a candidate the full party passed over), `reason` (open / era_match / dead / battleground / deserter / in_group / seated_by_fill / join_backoff / locked / party_full), `detail` - one verdict per bot per queue attempt, written when its (dungeon, verdict, reason, detail) changes |
| `Group.finder.queue` | `result` (queued / rejected / locked / left / kept / short / replaced / requeued / none / role_check); queued: `role`, `roles`, `lfg_state`, `by_queue` (self_queue / wait_fill), `wait_of`, `era_from` / `era_to` / `era_to_name` when the bot entered the dungeon's Chromie Time to queue; rejected / locked: `gate` or `lock`, `backoff_s`; left: `why` (the finder's timeline restore carries `era_from` / `era_to`), `wait_of`; kept: `lfg_state` (per bot, on a change of state), `why`; short: `seated`, `of`, `candidates`, `can_tank` / `can_heal` / `can_damage`, `online`, `locked_band` / `locked_era` / `locked_other`, `passed_over` (on a change of seated/of); role_check: `roles`, `role`; none: `why`, `wait_of`; config (by framework, `Bot.Dungeon.QueueWithoutPlayer` on): `why` dungeon_id_not_set, or party_size with `configured`, `dungeon_size`, `dungeon`, `tanks`, `healers`, `damage` |
| `Group.finder.proposal` | `result` (sent / accepted), `proposal`, `state` |
| `Group.finder.teleport` | `result` (missed / resent / reached / gave_up / dropped), `tries`, `of`, `from_map` - the re-sends of a finder teleport a bot missed; a bot the finder's first teleport lands writes `run.enter` only |
| `Group.finder.fill` | `wait_of` (the waiting player's guid), `wait_of_name`, `role`, `class`, `level`, `name`, `reused`, `result` (reusing / waking / creating / created / ready / seated / gone / not_seated / error), `error`, `why` |
| `Group.finder.stale` | `result` (watching / disbanded: no member is on the run's dungeon map / returned: sent back into its live run, once per run / deferred: an encounter is in progress in the run / left / deserter_removed), `why` (deferred: encounter_in_progress; left from a live run: dead / return_failed / teleport_pending / refused), `member_inside` (returned / deferred / left from a live run: a member on the run's map), `lfg_state`, `on_map`, `members` / `bots`, `player` (a real player's claim), `had_deserter`, `had_cooldown`, `stuck_seconds` |
| `Group.run.enter` | `what` (entrance / member: one per member, the first tick it is seen on the run's map / start / landing / guide); entrance, landing: `x`, `y`, `z`; landing: `aggro_count`, `aggro_names`; start: `puller`, `members`, `has_tank`; guide: `guide` ("" = no compiled dungeon guide), `steps` |
| `Group.run.sync` | `result` (open / over / safety_net / holding), `landed`, `members`, `waiting`, `timeout_s`, `human`, `human_moved_yd`; alive_again: `group` - a recovering member of the run is alive again |
| `Group.run.conjure` | `result` (placed / took / no_item / waited), `object`, `go`, `item`, `count`, `owner`, `pending`; walk_checked: `verdict` (refused / would_refuse), `go`, `go_x/y/z`, `why` (the walk validator's reason), `segment`, `at_x/y`, `ground_z`, `line_z` - the conjure-take leg failed the walk validator |
| `Group.run.end` | one row per run: `ended_by` (finished / finder_complete / wipe_policy / human_leash / no_human / party_gone: written by the dungeon run where its departure starts - the ending phase's end, the wipe policy's or the human leash's stand-down, the finder sweep ending it with no human - before the members' `run.leave` rows, or when it closes with no departure; stale / no_human for a run no driver owns, written by the finder sweep), `why`, `pulls`, `deaths`, `seconds`, `killed` (the last `pull.kill` `kill_n`), `done` / `total` (boss encounters), `wipes`; the sweep's rows: `human`, `bots`, `requeue` |
| `Group.run.leave` | `result` (left_group: the finder departure, per bot / left_run: the bot's run state closed / ending_over / drained / watching / sending / teleported / stuck / stranded / completed_transfer), `why`, `to` (homebind / entry / map), `to_map`, `on_map`, `had_deserter`, `had_cooldown`, `teleport_in_flight` |
| `Group.lead.drive` | `result` (advancing: on a change of anchor / anchor_gave_up / guide_end / ending / finder_complete), `anchor`, `source`, `anchor_x` / `anchor_y`, `distance`, `seconds`, `guide`; ending: `ended_by`, `why`; finder_complete: `done`, `total`, `excluded` |
| `Group.lead.anchor` | `result` (suspended / released), `human`, `follow_enabled` |
| `Group.lead.leash` | `result` (void / stood_down / chat), `human`, `moved_yd`, `wait_s`, `why`, `members`; chat: `what`, `speaker_role`, `text` |
| `Group.lead.regroup` | `result` (holding / gave_up / gathered / strung_out: the last two on a change of shape), `near`, `members`, `radius`, `why`, `straggler`, `straggler_yd`, `recovering`, `pack_engaged`, `timeout_s` |
| `Group.pull.pull` | `result` (pulling / held / gave_up / cleared), `pull_n`; pulling: `entry`, `name`, `pack`, `target_x` / `target_y`; held: `why` (density / no_candidate), `range`, `engaged`, `puller_hp_pct`; pulling and held: `refused` (the candidates the puller passed over since the last pull row, per reason: puller_health / max_engaged / max_nearby / no_path / other); gave_up: `seconds`, `entry`, `name`, `distance`; cleared: `kills`, `deaths` |
| `Group.pull.kill` | `entry`, `name`, `guid`, `spawn_id`, `kill_n`, `booked` (credited from the run's kill book), `in_pack` (the committed pack's) |
| `Group.wipe.wipe` | `result` (detected / disengage / regroup: the last two on a change of shape), `dead`, `members`, `window_deaths`, `window_s`, `encounter`, `seconds`, `distance`, `radius`, `wipe_n` |
| `Group.wipe.recover` | `result` (regrouped / relocated / stood_down), `seconds`, `radius`, `stuck_s`, `reachable`, `why`, `members`, `out_of_wipes`, `wipe_n` |
| `Group.wedge.wedge` | `result` (recorded / refused: a kind outside the vocabulary), `classification`, `detail`, `measurement`, `known` (false = the ledger's first sighting), `members`, `lfg_dungeon`, `map` |
| `Group.invite.invite` | `inviter`, `inviter_guid`, `result` (accepted / ignored); by gm when it answers `.bots invite` |
| `Group.follow.follow` | `state` (following / puller / nobody / stopped), `target`, `target_guid`, `slot`, `of`, `why` - written when (target, state) changes |
| `Guide.step.open` / `done` / `failed` / `tip` (a dungeon guide) | `guide` (the dungeon guide key), `step` (the guide's step order), `action`, `quest_id`, `npc_id`, `npc_name`, the run's join key; open (on a change of step): `objective`, `step_map`, `step_x` / `step_y`, `floor`, `distance`, `followed`; done: `ms`; failed: `reason` (quest_row / unresolved_object / outside_instance / no_point_target_absent / no_progress), `detail`, `idle_s`, `yards`, `then` (skipped / gave_up); tip: `kind` (party_chat / member_tip), `speaker_role`, `tactic`, `role`, `text`, `mechanism` |
| `Items.loot.pass` | `corpses` (opened in the pass), `legs` (0 / 1), `yards` (walked on the leg), `why` (lull / quest_item) - one per area-loot pass over the bot's queued corpses |
| `Items.loot.looted` | `from` (creature / gameobject / dungeon: a dungeon run's pack loot, written for the member that looted), `entry`, `guid` (the corpse's or gameobject's counter), `name`, `quest` and `item` (a gameobject looted for a quest item; 0 otherwise) - one per corpse or gameobject the bot emptied something from |
| `Items.loot.empty` | `entry` (the gameobject), `item` (the quest item it was opened for) - a quest gameobject that yielded no loot |
| `Items.loot.left` | `item`, `count`, `reason` (inv_full / not_in_store / max_count / refused), `result` (InventoryResult) - a loot item left in the container after the surplus sale |
| `Items.sell.sold` | `how` (remote: the simulated sale `SellSurplus`; vendor: a vendor visit), `why` (sweep: the `Bot.AutoSell.Interval` sweep / bag_pressure: a loot item needed the room / replaced: the gear swap put the replaced piece in the bags / quest_reward: a reward the bags refused / vendor), `n`, `copper`, `items` (JSON array of `[entry, count, copper]`) - one per `SellSurplus` call or vendor visit that sold something |
| `Items.bags.kept` | `item`, `item_guid`, `name`, `why` (role_set: `KeepForRole` keeps it for another role's set / spec_restore: a weapon of the spec a seated bot goes back to), `spec`, `role` (empty for spec_restore), `score`, `future` - once per (bot, item guid) per login, and again only when `why`, `role`, `spec` or `score` changes; the record is cleared at logout |
| `Items.bags.given` | `item`, `n` (bags added), `slots_each`, `free_from`, `free_to` (free inventory slots before / after); by framework. `.bots give`: `item`, `n` (items stored), by gm |
| `Items.bags.problem` | `problem` (not_an_item / not_a_bag / no_slots), `item`; not_a_bag: `class`, `subclass` - `Bot.Bags.ItemId` cannot give the bot bags |
| `Items.gear.equipped` | `item`, `type_key`, `slot`, `score`, `replaced_score`, `replaced_item` (0 = the slot was empty), `spec` (the spec the swap scored for) - one per advisor swap |
| `Items.gear.refused` | `item`, `slot`, `type_key`, `why` (cannot_equip / slot_locked / no_room_for_replaced), `result` (InventoryResult); no_room_for_replaced adds `replaced_item` - a swap the core or the bags refused |
| `Items.gear.stat_mismatch` | `item`, `slot` (main_hand / off_hand), `item_stat`, `spec`, `spec_stat` - once per (bot, item, spec): the worn weapon carries another main stat, so the slot counts as missing |
| `Items.gear.role_set` | `role` (the LFG role, or own_spec), `spec`, `shield_tank`, `result` (provisioned / nothing / no_spec / no_ruleset), `picks`, `scanned`, `scored`, `carried`, `scaled_up`, `level_scaling`, `worn_better`, `conjured`, `equipped`, `dropped` - one per role-set provisioning pass that reaches an outcome |
| `Items.gear.role_piece` | `role`, `item`, `slot`, `outcome` (no_bag_room / swept / not_worn / skipped / worn_kept / to_bags), `usable`, `upgrade`, `best_slot`, `score`, `worn_score` (the verdict's; false / 255 / 0 where the site has none), `reason` - a generated piece that did not end up worn, a worn piece kept over a generated one (`item` = the worn entry), or a two-hander moved to the bags for a shield set |
| `Items.gear.conjured` | `spell`, `item`, `count` - a conjure spell's items appeared in the bags |
| `Items.repair.repaired` | `how` (simulated: `Bot.AutoRepair.Enabled`'s free repair / vendor), `copper` (0 simulated), `broken` (an item was broken), `left_copper` (vendor: the repair it could not afford; 0 otherwise), `vendor` (entry; 0 simulated) |
| `Items.vendor.visit` | `phase` (detour / passed / abandoned / done), `vendor` (entry), `spawn`, `name` (not on passed); detour and passed: `distance`, `off_way_yd`, `way_x`, `way_y` (0 = no heading), `repair_work`, `sellable`; passed: `allowance_yd`; abandoned: `why` (vendor_not_found / travel / combat / timeout); done: `repaired_copper`, `sold`, `sold_copper`, `left` - a visit that repairs writes `repair.repaired`, then `sell.sold` when it sold, then `phase=done` |
| `Items.consumable.used` | `category`, `item`, `name`, `hp`, `mana` (percent before the cast), `in_combat`, `recuperate` |
| `Items.consumable.none` | `category`, `why` (cooldown / aura_up / vehicle_seat / empty) - written once per due check with nothing usable |
| `Archaeology.state.stopped` | `erased` (the dig State entry existed) - `StopBot` |
| `Archaeology.state.stopped_in_tick` | - the bot was stopped during a tick, State not written back |
| `Archaeology.state.gated` | `why` (the gate: in combat / casting / in flight / cross-map travel in progress / waiting on a re-survey step ...), `static_ticks` - throttled to once per 30 s per bot |
| `Archaeology.site.heading` | `site`, `dist_yd` - the nearest own site chosen |
| `Archaeology.site.chosen` | `from_map`, `site`, `map`, `x`, `y`, `est_s` - no own site on this map; an own site on another map was chosen |
| `Archaeology.site.none` | `map` - no active site with finds left, once per 60 s |
| `Archaeology.site.death` | `deaths`, `site` |
| `Archaeology.site.left` | `site`, `deaths`, `combat_s`, `skip_min` - a hostile site left and skipped |
| `Archaeology.site.unreachable` | `why` no_route: `site`, `map`; no_progress: `site`, `closest_yd`, `dist_yd`, `progress_yd`, `give_up_s`, `skip_min` |
| `Archaeology.walk.progress` | `site`, `target_x/y`, `dist_yd`, `best_yd`, `path_found`, `path_type`, `points`, `no_progress_s` - every `WALK_LOG_MS` of the walk to a site |
| `Archaeology.walk.stuck` | `static_ticks` - a point move that made no progress was cleared |
| `Archaeology.dig.survey` | `survey_n`, `site`, `result` (SpellCastResult) |
| `Archaeology.dig.find_looted` | `find_n`, `currency`, `from`, `to` - one per branch currency that changed |
| `Archaeology.dig.find_empty` | `find_n` - the find loot attempt returned nothing |
| `Archaeology.solve.cast` | `project`, `spell`, `currency`, `fragments`, `result` |
| `Travel.executor.map_change` | `from_map`, `to_map`, `to_x/y/z`, `options` (TeleportToOptions), `spell` (the teleport spell, 0 none), `alive`, `transport` (guid or `none`), `casting` (the spell being cast, 0 none) - every bot teleport that changes map, written before it runs (the bot columns are the origin) |
| `Guide.selection.chromie` | `what` (intro_quest_removed: `state` retired / incomplete, `expansion`, `quest`; intro_quest_offered: `quest`, `title`; selection_spell: `spell`, `record`; timeline_visual: `spell`, `record`; present_visual: `spell`; entered: `expansion`, `era`, `level` - the bot entered Chromie Time) - a bot's Chromie Time steps (`Player::EnsureChromieTime` and its casts); a human player writes none |
| `Guide.interact.vehicle` | `what` (the Stagecoach ride of the Exodus quest, a bot rider only): `harness_summoned`, `rider_seated` (`caravan`, `caravan_entry`, `seat`), `node` (`node`, `harness_x/y/z`, `seated`, `caravan_x/y`, `caravan_charmer`, `caravan_mover`), `set_down`, `path_timeout`, `path_ended`, `rider_watch` (`sample_s`, `mm_type`, `mm_slot`, `mm_prio`, `spline_final`, `spline_id`, `spline_dest_x/y/z`, `in_vehicle`, `vehicle_base`, `trans`, `trans_x/y/z`, `state_move`, `movinfo_transport`), `died` (`killer`), `despawn`, `passenger_left` (`seat`); `harness` / `vehicle` / `vehicle_entry` name the creature |
| `Guide.interact.scene_completed` | `scene` (the scene instance id) - a scene the bot completes server-side (no client acknowledges it) |
| `Guide.quest.spell_offer` | `result` (accepted / cannot_take), `quest`, `spell` - a quest a spell offers the bot (`SpellEffects` quest-offer effect) |
| `Combat.rotation.empower` | `what` (release: `spell`, `cast`, `rank`, `ranks`, `stage`, `release` early / channel-end, `elapsed_ms`, `diff_ms`, `stage1_ms/2/3`, `min_ms`; dream_breath_payload: `cast`, `spell`, `rank`, `pct`, `caster_aura_ms`; spiritbloom_payload: `targets_healed`; eternity_surge_hit: `hit`; fire_breath_payload: `dot_ticks`) - a bot's empowered cast; the payload `what`s only with `Bot.Debug.Empower` on |
| `Combat.rotation.interrupt_outcome` | `victim_entry`, `victim_guid`, `cast`, `spell` (the victim's cast), `result` (interrupted / not-interruptible / not-casting) - a bot's kick |
| `Combat.rotation.divine_toll` | `what` (cast: `source_spell`, `spell`, `target`; power: `targets`, `holy_power_from`, `holy_power_to`) - a bot paladin's Divine Toll dispatch |
| `Debug.startup.<type>` | by framework; no bot (`guid` NULL) except `stops_row`, `route_cursor` and the `route_cursors` problem rows, which carry the bot's guid; one event per loader, written as `BotMgr::Initialize` runs it (after the store opens). `type` and fields: `guide_maps` / `guide_start_maps` (`guides`); `guide_step_conditions` (`conditions`, `kinds`); `guide_content_levels` (`guides`, `step_rows`); `guide_classes` (`guides`); `guide_validity` (`guides`, or `problem` condition_without_rows + `guide`, `cond`, `owner`); `dungeon_guide_key` (`map`, `guide`, `source`; one per row); `guide_manager` (`route_candidates`, `quest_starters`, `creature_entries`, `gameobject_starters`, `gameobject_entries`, `item_starters`, `chain_links`, `dungeon_guides`); `instance_routes` (`waypoints`, `maps`); `guide_hunt_points` (`points`, `zygor`, `spawns`); `conditions` (`guide_rows`, `guide_conditions`, `travel_rows`, `travel_conditions`, `unknown_kinds`, `ms`, or `problem` unknown_kind / unknown_owner + `kind` / `owner`, `rows`); `rotation_rows` (`problem` default_ready_does_not_parse / bad_posture / ready_refused / rotation_refused / policy_row_has_rotation / no_rule / no_policy_row / healer_without_heal_rule with `strategy`, `spec`, `error` ...); `rotation_strategy` (`strategy`, `config_default`, `steps`, `specs`, `policy`); `rotation_manager` (`strategies`, `spec_rotations`, `steps`, `class_defaults`, `dsl_rotations`, `dsl_rules`, `refused`, `default_strategy`); `role_spec_map` (`map`); `talent_builds` (`builds`, `purchase_steps`, `rejected`, or `problem` invalid_node + `spec`, `node`, `entry`); `target_layer` (`problem` builtin_block_does_not_parse / unknown_situation / block_refused + `situation`, `strategy`, `spec`, `block`, `error`); `gear_manager` (`rulesets`, `stat_weights`, `item_types`, `stat_keys`); `heal_predict` (`predict_ms`, `on`); `heal_incoming` (`on`, `lead_absorb_ms`, `lead_external_ms`, `lead_heal_ms`); `heal_learned_load` (`rows`); `spec_manager` (`roster_bots`, `tanks`, `healers`, `dps`); `travel_executor` (`mount_speed_multiplier`, `mount_min_level`, `mount_up_s`, `flight`); `vendor_index` (`vendors`, `repair`, `patrolling`, `maps`); `wedge_ledger` (`known`, `closed`); `combat_metrics` (`threat_interval_s`; only with the key on); `problem_ledger` (`known`, `closed`); `event_summoned` (`rows`, `maps`) / `event_summoned_map` (`map`, `bosses`, `text`); `map_spawn_index` / `creature_spawn_index` / `creature_loot_index` / `gameobject_loot_index` / `reference_loot_index` / `gameobject_quest_item_index` / `creature_quest_item_index` / `creature_loot_id_index` / `kill_credit_index` (item and entry counts, `us`; built on first use); `start_fast_forward` (`start`, `maps`, `quests`, `intro_wait_s`, `alliance_dest`, `horde_dest`, or `problem` no_maps_or_quests); `stops_cleanup` (`deleted`, `build`) / `stops_row` (`guide`, `step`, `reason`) / `stops` (`stopped`); `route_cursors` (`converted`, `unknown_route`, `past_end`, or `problem` guide_not_loaded / index_past_end + `name`, `guide`, `index`) / `route_cursor` (`name`, `guide`, `index`, `zygor_step`, `action`, `quest`, `row_id`, or `to` route_end); `framework` (`enabled`, `test_bot`); `test_bot` (`problem` create_failed, `name`, `error`); `pool` (`active`, `min`, `max`, `roster`) / `pool_adopted` (`adopted`, `email`) / `pool_online` (`started`, `target`); `chromie_spells` (`indexed`); the ones that also run after startup carry `phase` (startup / reload): `navlinks` (`links`, `maps`; reload by gm: `.bots navlinks reload`), `chromie_policy` (`setting`, `timeline`, `era`, `min_level`, `disabled`, or `problem` not_a_timeline), `perf` (`enabled`, `window_s`) |
| `Debug.perf.window` | by framework; `timer`, `bots`, `window_s`, `calls`, `acted`, `total_us`, `mean_us`, `p50_us`, `p95_us`, `p99_us`, `max_us`, `core_pct` - one per BotPerf timer per window (the BOTPERF line's fields) |
| `Debug.perf.guide_conditions` | by framework; `counts` (`kind=true/false/unknown` summary), once per 500 condition rows |
| `Debug.test.chat_state` | `asked` (goal / rotation), `answer` - a bot answering `state goal` / `state rotation` in group chat |
| `Debug.test.hurt` / `enemycast` / `summon` / `target` / `set` / `cast` | the test staging commands, by gm. hurt: `phase` (start / done), `pct_per_s`, `seconds`, `ticks`, `tick_ms`, `hp_pct`; enemycast: `entry`, `summon_guid`, `level`, `health`, `spell`, `hp_pct`, `result`; summon: `phase` (summoned / despawned), `entry`, `summon_guid`, `mode` (passive / attack), `hp_pct`, `reason`; target: `victim_entry`, `victim_guid`, `distance`, `in_combat`, `dismounted`; set: `what`, `a`, `b` (-1 = none); cast: `spell`, `target`, `result`, `staged`, `auras` |
| `Debug.eventlog.dropped` | `n`, `max_queued` (the writer's queue was full) |

## Reading it

`tools/telemetry/telemetry <live|slice|file> <view>` reads the file: `bots`, `runs`, a bot's `timeline`,
`steps`, `attempts`, `trips`, a trip's `hops`, `segments`, and the arithmetic views `activity` (time per
class: a span's own totals beside the sum over its segments), `efficiency` (straight-line yards / odometer) and
`router` (the router's `cost_s` against the seconds taken); each derived value's definition is in its `--help`,
and each summary prints the command that lists its rows.

A file set aside at startup (`<file>.v<N>.<stamp>`) is read with the same views: `telemetry <target> files`
lists the current file and every set-aside one, oldest first (schema, runs, time span, events, size), and
`telemetry <target>@<stamp>` (a unique stamp prefix or `current` also works) reads one. `run_id` and the span
ids restart in every file, so a run or span is addressed by (file, id). `runs`, `bots` and `timeline` take
`--since` / `--until` (since inclusive, until exclusive); without `@<stamp>` they read every file whose time
span overlaps the range and add a `file` column. A view needing a table the file's schema lacks fails
naming the file and the table; `bots` and a range read leave that table's counts blank and name it in the footer.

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
