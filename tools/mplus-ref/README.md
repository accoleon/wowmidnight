# mplus-ref

Retail Mythic+ runs that carry a video and a Warcraft Logs fight, saved as one offline pair for recon: spec rotations (the
players' casts), `BotInstanceController` routes and planning (route key, boss pull times, a video), and dungeon fidelity
(spawns, enemy forces, abilities). raider.io knows the video and the run; Warcraft Logs holds the combat log; `mplus-ref` joins
them on one clock and stores the result.

```
tools/mplus-ref/mplus-ref find DUNGEON [--season S] [--region R] [--affixes A] [--page N] [--pages N] [--min-key N] [--max-key N]
                                       [--limit N] [--no-wcl] [--offline] [--json]
tools/mplus-ref/mplus-ref find DUNGEON --character NAME-REALMSLUG-REGION
tools/mplus-ref/mplus-ref find DUNGEON --wcl-key N [--players K]
tools/mplus-ref/mplus-ref save RUN_ID [--video all|SPEC|none] [--no-wcl] [--offline]
tools/mplus-ref/mplus-ref save DUNGEON --best N [find options] [--video ...]
tools/mplus-ref/mplus-ref list [DUNGEON]
tools/mplus-ref/mplus-ref show RUN_ID
tools/mplus-ref/mplus-ref races [RUN_ID...] [--offline]
tools/mplus-ref/mplus-ref events RUN_ID... [--offline] [--reserve N] [--wait]
tools/mplus-ref/mplus-ref path RUN_ID [--file json|wcl|video]
tools/mplus-ref/mplus-ref corridor DUNGEON ROUTE RUN_ID... [--guide F] [--db CMD | --spawns TSV] [--mmaps DIR] [--write] [--json]
tools/mplus-ref/mplus-ref replay RUN_ID --out FILE [--from SEC] [--until SEC] [--dbc DIR]
```

`DUNGEON` is raider.io's slug (`den-of-nalorakk`). `list`, `show` and `path` read the store only (no network).

## Sources

- **raider.io** (public API, no credentials): `mythic-plus/runs` (the listing, 20 runs a page: key, completion time, clear time,
  `videos`), `mythic-plus/run-details` (videos with `startVideoTimeSeconds`, the roster, `weekly_modifiers`, and for a logged run
  `logged_details`: per-boss pull times in UTC, `route_key`, `total_enemy_forces`, the enemies killed with their forces, deaths),
  `characters/profile` (`mythic_plus_recent_runs`, `mythic_plus_best_runs`). Responses are cached gzipped under
  `$RUNTIME_ROOT/cache/raiderio` by URL; live requests are 6 s apart with a plain User-Agent; HTTP 429 waits for Retry-After.
- **Warcraft Logs** through `tools/lib/wcl.py` (`GuardedWcl`: response cache under `$RUNTIME_ROOT/cache/warcraftlogs`, the hourly
  points guard `--reserve`/`--wait`, credentials from `~/.config/wcl.env`, never printed), 3 s between live queries; about 35 points
  a run.

## What the listing can reach

`mythic-plus/runs` ranks by score and takes no key-level filter (`mythic_level` is refused as a parameter); without an access key
it ends at page 100, so a dungeon lists its top 2000 runs only (+23 to +25 at the time of writing; `--min-key`/`--max-key` filter
the rows read). Low keys (the bots start at +2) come through two other routes:

- `--character NAME-REALMSLUG-REGION`: the character's recent and best runs of the dungeon, any key level (names stay in the
  runtime caches).
- `--wcl-key N`: Warcraft Logs' ranking of the dungeon at key level N (`characterRankings` with `bracket` N-1) names players; each
  player's raider.io profile gives that key's run. Slow (one profile request per player), `--players K` bounds it.
  Warcraft Logs answered the rankings of key levels above +2 with "no database points remaining" (a refusal at full budget), so
  only `--wcl-key 2` worked; a profile lists the 10 most recent runs and the best run per dungeon, and few low keys carry a video.

A run with a video and no Warcraft Logs fight is reported as `no log`, not an error: a report is found only through its roster
members' last 100 reports, so an old run falls outside.

## The match

A roster member's `recentReports` that overlap `[completed_at - clear_time_ms, completed_at]` are read for their `fights(killType:
Encounters)`; the fight is the dungeon's encounter (Den of Nalorakk 12825, `wcllib.dungeon_encounter`) with `keystoneLevel` equal to the
run's key and an end within 5 s of `completed_at` (`keystoneTime` equals the clear time on a true match). Several reports can hold one
fight (different loggers): the closest end is stored and the others are listed as `other_logs`.

## The one clock

`clock` in the stored run: the Warcraft Logs fight starts a few seconds before raider.io's run start (completion time minus clear
time; the countdown); `fight_start_minus_run_start_s` is that difference. raider.io's `startVideoTimeSeconds` is the video time of the
run start, so `video_s_at_fight_start[videoId]` is `startVideoTimeSeconds` plus the difference: fight time 0 in video time. Each
pull in `pulls` has `fight_start_s`/`fight_end_s` (seconds from the fight start, from the pull's UTC time) and `video_start_s` per
video. raider.io's own `approximate_relative_*` agree within about a second. A downloaded file starts at video time
`media.video_s_at_file_start`: the file time of a fight time `t` is `t + video_s_at_fight_start - video_s_at_file_start`.

The store holds fight seconds. What `show`, `route`, `burst`, `guard`, `strike`, `mplus-compare` and `mplus-run` print is seconds from the start of
the key's timer, as our own keys count; `key_lead` in `tools/lib/wcl.py` is the one place that joins the two, and each report states its value.

## The store

- `docs/reference/mplus/<dungeon-slug>/<run id>.json` (git): the run (key, affixes, times, score, `route_key`, `total_enemy_forces`,
  roster with each player's race, talent string and item level, deaths, the enemies killed with their forces and times), the log match, the clock, the boss pulls, the videos. Players are
  `Class-Spec n` labels (the labels of `wcl-ref`); no character name, realm or guild is stored. The `pov` of a video is the label of
  the player who recorded it.
- `races` adds each player's race, talent string and item level to stored runs (all of them without a RUN_ID) from the raider.io record, joined by label, class
  and spec; no other field changes and no video is downloaded. `--offline` reads the response cache only.
- The Warcraft Logs fight is stored through `wcl-ref export --report CODE --fight ID --store` under `docs/reference/wcl/`
  (`12825-dungeon-mythic-plus-<slug>[-<code>-<fight>]`; the first stored run of a dungeon is the default reference of
  `wcl-ref players|casts|spawns|events 12825 --difficulty dungeon-mythic-plus`; later ones take `--ref CODE#FIGHT`). A Mythic+ fight is
  stored whole (`keystone` set, no `window_ms`). Its `.stage`, the run's party with its key and route, is written once the run is stored
  (`wcl-ref rebuild run:RUN --stage`) and again when `route --write` puts its route in the guide.
- `events` reads every event page of the runs' logs, the actors and the specs into the Warcraft Logs response cache. `save` does not:
  `route`, `corridor`, `burst`, `guard`, `strike` and `mplus-compare` read a saved run only after it. A stopped read resumes from the cache.
- Videos: `video-recon fetch URL --name mplus-<run>-<spec> --start S --end E` into `$RUNTIME_ROOT/reference/media` (outside git): from 10 s
  before the run to the clear time plus 60 s. Twitch VODs expire; save early. `path RUN --file video` prints the files.

## The corridor

`corridor den-of-nalorakk keystone/blood RUN_ID...` reads how the tanks of the stored runs walked the pulls of a guide's route from the
positions in their logs, and prints (or with `--write` puts in the guide) the `corridor` and `avoid` lines of `tools/dungeon-guide/README.md`.

- The first run is the reference; a pull it does not fight is read from the next run that does. A log's creature is the spawn of its entry
  nearest to where it was first seen, and logs are compared pull by pull, so their order and their clocks may differ.
- `to` leads from the end of the pull before through the pull's creatures, `drag` from the last creature to the stand, `stand` is the
  place with the most seconds of the tank. Pulls fought at one place have the same stand, and the last of them has the drag.
- The half width holds three quarters of the other tanks that go the same way (3 to 12 yd, a stand 5 to 15; 5 where none does), and is cut
  so that its edge stays 17 yd from a pack the route pulls later.
- Where the log has no place of the tank, the way is read from its party, then from the other tanks; what is left is a straight line, named in a note.
- `avoid` lists the packs on no pull with the least distance of the tanks that left them alone, for packs within 45 yd of a way.
- Heights come from the client's navmesh (`--mmaps`), at a place without one from the nearest creature spawn: a log has none.

The spawns come from the world database (`--db`), or from a file (`--spawns`: guid, entry, x, y, z).

## Burst windows

`burst RUN_ID --route NAME [--write]` reads from a stored run's cached log when the party pressed its cooldowns together, and prints
(or with `--write` puts in the guide) the `burst` lines of `tools/dungeon-guide/README.md`.

- Counted casts (`tools/lib/burst_spells.py`, the one place for the overrides): potions, raid haste, on-use trinkets, and spells with a
  cooldown of 25 s or more and an offensive effect in the client data (`--dbc`), under the id of the player's spellbook.
- Potions, raid haste, trinkets and cooldowns of 60 s or more make windows: casts less than 12 s apart are one group, a group over 30 s
  is cut at its largest gap, and a group of three members or more, or with a potion or raid haste, is a window. A use outside every
  window joins the nearest within 15 s, else it is the rotation's and left out; so is a member's second use in a window. Shadow Dance, Secret Technique, Goremaw's Bite, Holy Armaments and the shaman's instant-cast buttons are listed
  only within 10 s of a window.
- A window from 5 s before a boss's first blow to its last is the boss's: `boss ENTRY +S`, S seconds after the first blow. Any other is
  anchored on the route pull the party damaged most in its first 20 s: `route PULL +S`, S seconds after the tank came to the stand of
  that pull's gather. A window that begins before its anchor has its earlier casts at offset 0; a note names each.
- The spawns come from the world database (`--db`), or from a file (`--spawns`).

## Defensives and healing cooldowns

`guard RUN_ID --route NAME [--write]` reads every defensive and healing cooldown of the party from the same log, and prints (or with
`--write` puts in the guide) the `guard` lines of `tools/dungeon-guide/README.md`. Its options and anchors are those of `burst`.

- Counted casts: health potions, healthstones, and spells with a cooldown of 25 s or more whose effect in the client data lowers damage
  taken, absorbs, raises maximum health, heals others than the caster or makes immune. `GUARD_INCLUDE` in `tools/lib/burst_spells.py`
  adds spells that work through a script, a triggered spell or a totem; `GUARD_EXCLUDE` leaves out the spells
  that only move the party. A cast `burst` counts is no guard cast.
- Every use is kept, a member's second one and one alone too. Uses less than 12 s apart are one window, one over 30 s is cut at its
  largest gap. Uses after the party's last blow of the run are left out; a note names each.
- A window that begins before its anchor, while the tank still gathers, has negative seconds: `+-6`. One in whose first 20 s no pull is
  fought is anchored on the pull fought nearest in time; a note names it.
- `in neither list` names the casts with a cooldown of 25 s or more that are neither burst nor guard casts, with their uses per member.

## Strike orders

`strike RUN_ID --route NAME [--write]` reads which kinds of creature each damage dealer strikes in turn at each gather of the route, and
prints (or with `--write` puts in the guide) the `strike` lines of `tools/dungeon-guide/README.md`. Its options are those of `burst`.

- An attack is an auto attack, which shows the selected target; a member with fewer than 20 of them in the run (an Elemental Shaman, a
  Retribution Paladin) is read by its casts at creatures. Only attacks on creatures of the gather's own route pulls count, from the tank's
  stand to its next stand or a boss's first blow.
- A step is a turn to a kind that lasts 4 s and has 3 attacks. A shorter one (an interrupt, a stop, a step out of reach) is left out and its
  time goes to the step before it. A step is `dead` when the creature the member struck last was dead as it turned to the next kind. Beside each step stand its attacks on the kind of all the member's attacks in those seconds.
- A gather with too few attacks of a member has no line for it; a note names it. Of two members of one specialization the first is read.

## The replay file

`replay RUN_ID --out FILE` writes where each player of a stored run stood and what it cast, from the run's cached log, on the key's
clock. The file is UTF-8 text with `#` comments and fields separated by one space; seconds have two decimals and may be negative in
the countdown; rows of one kind are sorted by second. It holds the logged character names: keep it outside git.

```
run <raider.io id>
member <n> <class> <spec> <logged name>          n = 1..5: the tank, the healer, the damage dealers
at <second> <n> <x> <y>                          the player's place in the game's map coordinates (yards)
cast <second> <n> <spellId> self
cast <second> <n> <spellId> member <m>
cast <second> <n> <spellId> creature <entry> [<x> <y>]     x y: where the creature was at the cast, when the log has it
cast <second> <n> <spellId> none
```

- A place comes from any event whose resources are the player's own (`resourceActor`), as source or as target. A repeated place is
  kept once a second.
- A cast is a completed cast at the second the server presses it: of one with a cast bar, the second the bar began. A cancelled bar
  gives no second to a later instant cast (the bound is the spell's cast time in the client data). Repeats of one spell within
  0.25 s are one cast.
- The log gives no ground point, so no row says `ground`; a ground-targeted spell is `none`.
- `SPELL_AS` of `tools/lib/burst_spells.py` writes a cast under its spellbook id.
- Left out and counted: casts of pets, totems and guardians, spells the client data marks passive, pickups the log writes as casts.
- `doubtful` ids stay in the file and are listed in its comments and the output: casts at the millisecond of another cast, and casts
  soon after another id of the same name (a triggered copy).

## The route

`route RUN_ID --name NAME --id N` prints the route a stored run played as lines of the dungeon's guide (`tools/dungeon-guide/README.md`), `--write` puts
them in the guide in place of the older lines of that route, `--json` prints the numbers. The route is a `named_route ... given`: no party follows it by itself.

- A creature of the log is the spawn of its entry nearest to where it was first seen; one dragged before its first blow is the free spawn in a pack that
  fights beside it. The packs that died are the pulls, in the order of their first blows.
- Pulls fought at one stand of the tank, or struck within 35 s of the last first blow of a gather that still lives, are one `pull` chain; its `stand` line says
  where the log's tank stood and until when. A pack more than half of which outlives the boss's first blow is carried `into` it.
- `lust route` on the pull a Bloodlust was cast in; one in a boss fight is a comment, as are the uses of `--objects` (offerings) and creatures left alive.
- A `passage` of the guide is taken over when the log's tank also comes past its creatures.
- `--also` adds spawns the log's party leaves alive (a pack passed under Shroud of Concealment that a bot party cannot pass), `--without` leaves spawns out.
  The notes name the packs passed under a concealment.
- The last line gives the forces of the route beside those the key needs; each boss's comment gives them so far.

The way follows with `corridor` for the new route, its own run first.

## Not available

The Mythic Dungeon Tools route behind `route_key`: raider.io exposes no public route endpoint (`api/v1/mythic-plus/route`, `routes`
answer 404), so only the key is stored. A page `https://keystone.guru/<route_key>` may show the route
itself: its pulls, and lines and notes only where its author drew them.

## Tests

`tools/mplus-ref/tests/selftest.sh`: recorded and anonymized fixtures, fake transports and fake tools; no network.
