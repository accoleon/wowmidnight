# mplus-run - play a set of full Mythic+ keys on a slice and report it

One CLI for every Mythic+ dungeon with a data file: `play` runs a measured set on a slice, `report` puts it beside older
sets and the reference logs, `changes` answers whether a change showed. No run writes a script of its own.

```
tools/mplus-run/mplus-run play SLICE --dungeon den-of-nalorakk --levels 20x4,24x4 --out DIR [--down] [--dry-run]
tools/mplus-run/mplus-run play SLICE --dungeon den-of-nalorakk --refs all --levels 24x8 --out DIR
tools/mplus-run/mplus-run verify SLICE [--stage FILE | --refs RUN,RUN]
tools/mplus-run/mplus-run report DIR/bots-events.sqlite.zst --dungeon den-of-nalorakk --against old=ARCHIVE:RUN --out DIR/report
tools/mplus-run/mplus-run changes ARCHIVE --feature pull --type chain --where result=draw --by with --by spell
tools/mplus-run/mplus-run dungeons
```

Exit codes: 0 done, 1 `verify` found a bot that differs, 2 an unusable input, a failed check or a set that is not whole, 3 a set
`play` saved whole with a bot that differs from its logged player or without an answer of the check, 130 stopped. A stop prints its reason on stderr as
the last line; a caller that pipes the output (`| tee`) needs `set -o pipefail` to get the code.

## Server stalls

A **server stall** is a time of 1000 ms or more, inside a key, in which the server stands still (an overloaded host): a
party has no `member_sample`, `damage_taken` or `damage_done` row of its members, which are sampled about twice a
second in a fight and out of one. All parties lose members at once after it, which reads like bad play. It is read per
party, since the parties' rows are written at different moments of a long update, and counts when at least one other
party of the server that writes rows on both sides of it has a silence of half as long in that time (a set of one party
takes its own rows). A death **follows** a stall that ended at most 6 s before it (or 0.3 s after its row). An archive
without position samples is "not measured".

`play` prints one line per stall of the server while the keys run and warns with the count at the end; it does not stop
the set. `report` says per set how many stalls its parties have (each party's counted), how long, at which seconds of the
keys' clocks, in how many keys and how many deaths follow one. With a stall it also names each key's stalls, the stall
before each death, gives deaths, keys without a death, wipes and medians both for all keys and without the keys a stall
touched (the other tables count every key), and says so where two sets are compared. `changes` warns the same way.

## play

It runs from the checkout that holds `stacks/active/SLICE` and refuses the live stack.

1. A slice whose event archive holds keys gets a fresh database and archive first (`./stack.sh reset-db SLICE`, then
   `./stack.sh up SLICE`; tree, build, configs and branch stay). The archive of the earlier set is removed: what is kept of it
   is what its `--out` saved. Then writes the settings of a measured set (`EXPECTED` in `play.py`) into the slice's own configuration files and restarts its
   server when one differs. Then checks, all named at once when they fail: the server runs the slice tree's committed
   revision, no migration is pending, no `FATAL` or `Missing name` line since the start, no key was played on the slice, and the
   tree's generated rotation SQL carries `contrib/bots/rotations/` (`compile_dsl.py --verify-migrations` in the slice's tree;
   the stale rows are named with the fix, `compile_dsl.py --migration`; a tree without the script is said and passes).
2. Waits, with a deadline (`--wait`), for a host load under `--load-max` and a longest world tick under `--tick-max`.
3. Writes `set.stage`: the dungeon's one-party stage file once per key, with a name suffix (`aa`, `ab`, ... per level) and
   the key's level. `--stage FILE` takes another party; without `--levels` the file is a whole set and is staged as it is.
   A file of several parties deals them to the keys in their order, over and over: with
   `dungeons/den-of-nalorakk-parties.stage` (seven logged +24 groups, the eighth again the first) `--levels 24x8` plays each once, and `dungeons/den-of-nalorakk-parties-20.stage` holds the logged
   +20 groups for `--levels 20x5`. `set.json`
   names each key's route. `--refs RUN,RUN` takes the parties of logged raider.io runs from the reference store instead (`wcl-ref path
   run:RUN`, the files `stack.sh --ref run:RUN` stages), each on its own route: one key each at its logged level, or dealt over the keys of
   `--levels`. `--refs all` is every stored run of the dungeon that has a stage, of the levels `--levels` names. A run that is not stored is fetched
   (`mplus-ref save RUN --logs-only`). `stack.sh stage` gets 75 s a party, at least 600 s (`--stage-timeout S` sets another limit).
   After the staging `play` waits, at most 300 s, until every party is through its preparation for the key (its `Group.run.keystone`
   rows reach the ready check or a later step), then `stage-library verify` compares every bot with its logged player (`verify.txt`) while the keys
   are read. The parties of the bots that differ are compared again for about 60 s, and only a bot that differs every time counts (a passing aura does
   not). Such a difference, or a check that never answers, does not stop the set: it is played to its end, `set.json` (`bots_checked`) and the
   top of the report name it, and `play` exits 3. The server starts each key itself and nothing holds it: a party that was ready before the others, or before
   the staging returned, is in its key while it is compared. `--no-verify` leaves the check out, and `set.json` (`bots_checked`) and the
   report say that the bots were not checked.
4. Samples the update time and the host load (`tick.txt`) and the performance rows (`perf.txt`) while the keys run.
5. Reads the slice's own event archive, naming each server stall as it happens, until every key has finished, its run has ended, or it has reached the give-up time:
   the data file's `give_up_s`, else the key limit plus 4 %. Such a key is "not timed, given up", with its progress.
   A server that starts again while keys run (a new row in the archive's `run` table, or a new start time of the slice's
   worldserver container) ends the watch at once. The set is still saved (step 6, the logs the old server rolled among them), each key
   not yet over is "server stopped at N s" in `set.json` (N: its clock at its last row), the crash is printed with its time and
   the `coredumpctl list` lines of that time where the command exists, and `play` exits 2.
   `--until S` plays one stretch: every key is over at second S of its clock ("played to S s") and none is given up before; with a
   stage file that starts past a boss (`cleared` in docs/bot-stage-files.md) a set of one place takes minutes.
6. Saves `bots-events.sqlite.zst`, the server's logs, `set.json` (the keys with their results) and `MD5SUMS`. `--down` then
   takes the containers down.

A stopped `play` (Ctrl-C, SIGTERM) kills every process it started and saves nothing; the staged parties play on in the slice.

## report

Every key of every set is cut at the same second, the give-up time (`--span S` sets another, `--span 0` reads whole keys).
A key is given up sooner, in `play` and in `report` by the same rule, at the second from which it cannot be timed: its clock, the penalty
of its deaths (`death_penalty_s`, 15) and the seconds the fastest stored log of its level still needed with the same enemy forces and bosses
dead are together over the limit by more than `spare_s` (120). `--no-give-up` leaves the rule out.
A key that had not ended when the archive's `run` table goes on to a later run is "server stopped at N s": the totals
count it under "server stopped", not among the keys finished of so many, the means against older sets leave it out, and a line at the
top names it.
`report.md` holds the tables to read (totals, the keys, damage by place and part, pulls no log makes, presses, the last also key by key, then the front page and the rest), `report.json` every row behind them; the same input writes the same bytes. The seconds
of each part go to stderr. A log's tables are computed once and kept under `$RUNTIME_ROOT/cache/mplus-run` until the tool, the data
file or the log changes. So are the tables of each key and every `mplus-compare` result (`cache/mplus-run/results`), by the archive's
content, the options, the tools' files, the dungeon's data, the game data the names come from and the stored logs with their cached
responses; `--no-cache` computes all of it again and keeps nothing there. What `mplus-compare` keeps of the logs, the routes and the
game data (`cache/mplus-compare`, its README) is used with `--no-cache` too. A report runs at niceness 10 in at most 6 processes at a time
(`--jobs`) beside its own, one a job (`../mplus-compare/forks.py`), the heaviest first: the logs and the routes' ways, then the keys and `accept`, then the
analyses, which begin with the logs' events, the gathers and the keys' rows already read.

| table | what a row says |
|---|---|
| totals | per level and set: finished, in time, deaths, wipes, forces, boss fights, seconds by class |
| front page | per level: damage by spec and place, ours / the log of the keys, and the potions, raid haste and cooldowns that the set and the logs use in different places (`mplus-compare`'s `abilities` and `presses`); the seconds a key loses to its log per place, split into wipes, time out of combat and time in the fight; one line per wipe (what the first death took, what was alive, the gather, the yards to the tank, what stood ready); what starts the deaths; what else was in the fight as a boss was begun; each mean beside the older sets with the chance that the keys' spread alone makes the difference |
| keys | time or "not timed", deaths, wipes, boss kills, forces, where the party stood |
| damage by place and part | the one damage comparison with the log. Per key and set: damage and DPS beside the log over the same seconds, and the seconds it is behind (the second the key is read to less the second the log had dealt as much). Per place and part (`gather`, `stack`, `boss`) and set, the largest losses of the set first: seconds, damage, DPS, creatures struck per second, creatures in the fight, creatures killed and enemy forces added (% of the need), ours / log, and the seconds lost (of a finished place ours less the log's; of one not finished the damage short of the log's over the same seconds, at its DPS). A place a key has not finished is read `to` the key's last second, beside the same seconds from the log's own arrival there. Under it each key's three largest losses: what each side struck (ours with spawn ids), the tank's walk, and the longest stand reasons, healer holds, blocked approaches and way pulls |
| pulls no log makes | the spawns the parties fight that no stored log of the dungeon has a creature of (a log's creature is the spawn of its entry nearest to where it was first seen; the spawns' places are those our keys fought them at): health, keys, seconds fought, why pulled (`way_pull`, `route_pull added`, joined) |
| presses | per spec, key and member beside the player of its spec in the log, over the first fight of 20 s and more and over all fight seconds: presses and idle seconds. A press is a cast no other ability triggered, one per 0.7 s: the casts Warcraft Logs marks `fake` and the triggered ones it does not mark (`TRIGGERED` in `behind.py`) are left out; a member's dead seconds are left out of ours |
| deaths of each key | per key and set, one row: the second the key is read to, the seconds of every death, the first wipe (from the first death of the run of deaths, each 30 s or less after the one before, to the one that left no member alive) and what dealt the killing blows |
| target changes by the auto attack | per spec over every key of a set, ours and the log's player to the same second (the key's span or our first wipe): changes of target and returns to the earlier one a minute of swinging, interrupts off the swing target and the swings that turned to them; ours by the reason of the target row before each change (the measure: `mplus-compare` [Target changes](../mplus-compare/README.md#target-changes)) |
| by member and by creatures in the fight | enemy forces and bosses by the clock; DPS and idle seconds per spec by place and part beside the log; the seconds until 25, 50, 75 and 90 % of a place's damage is dealt; DPS by the number of creatures in the fight |
| seconds per place | seconds, seconds out of combat and creatures alive beside the logs; the largest losses. When the keys have different logs it is the second table of *Each key beside its log* |
| damage taken | per place, the tank and the others apart: hits, mean hit and total of each creature's spells beside the log; a place a key has not finished beside the same seconds from the log's arrival there |
| deaths | what the member died to, whether the creature was in the gather, what stood ready, whether the death starts a group |
| creatures' lives | per place and creature: killed, seconds in the fight, damage taken, others left as it died, beside the log |
| off the route | per level, set and key two shares of the yards the tank walks, boss fights and death left out, beside the same shares of the logs the guide's `corridor` lines were read from (`mplus-ref corridor`; the reference, and the range of the others). *Off the route*: outside the corridor and over 10 yd from every log's tank way; the stretches and the places count this one. *Outside the reference's corridor*: by the half widths alone. A log is measured against the other logs, whose ways are filled without it; the reference is off the route by the other logs alone, since the corridor is its own way. *Yd left out* of both: where the nearest way is a straight line and no log has a recorded way within 10 yd of it. The logs' ways are kept in `$RUNTIME_ROOT/cache/mplus-run`; every pack on no pull that was woken: when, how near each member was, and what woke it - a hit in the same moment (the member, the spell, whether it also struck creatures of the fight), a member within its aggro radius, a creature that walks a path coming to a member, else unknown. The radius is 17 yd plus 2 yd for the samples' half second |
| what keeps the party alive | per place: damage taken, absorbed and healed a second by healer, tank and others, the largest healing spells, beside the log |
| gathers | packs, draws, creatures struck; the planner's death chance against the deaths; the tank's part against its deaths; what a wipe costs; its reasons with what they cost, and each risky gather |
| seconds out of combat | by cause, and the longest waits with the tank's rows and the reasons |
| mplus-compare | points of `accept` per set, largest gaps of `all`; their files lie beside the report, with the full `abilities`, `uptime` and `presses` tables in `compare-LEVEL/report.md` (`abilities` against the log of the keys, the other two against every stored log of its level) |

A second is one of: **fight** (a blow between the party and a creature it struck, gaps up to 5 s closed), **recover** (a member
dead, or 60 s after the last one stood up), **draw** (the tank's chain from its begin to its stand), **walk** (the tank over
2 yd/s), **wait**. A **place** runs from its first blow to the first blow of the next one; its mean takes the keys that
finished it (*Damage by place and part* and *Damage taken by place* also show a place not finished). The time of a key is the server's, with the death penalties in it; every other second is counted from the key's
start without them.

Every key is compared with one stored log, the same in every table and in `mplus-compare`. It is a log of the key's level:

1. the log the key's route was read from (the first run of the guide's `corridor` comment), when that was played at the key's level;
2. else, of the stored logs of the key's level, the one whose group has the most specializations of the party, then the fewest deaths, then the shortest
   time; without a log of that level, of those of the nearest level.

*The log each key is compared with*, at the top of the report, names per party and route the log, its level, its group, the specializations it shares and why it
was chosen. Eligible is every run in `docs/reference/mplus/REFERENCE` with a Warcraft Logs fight; a new log joins by its stored run and its cached events. A log that cannot be read, or that gives a place of the data
file no start, is left out with a note that names the reason, and the next choice takes its place. The deaths of a run raider.io joins to no log are counted from the penalties in its time.

A set whose keys have different logs gets the section *Each key beside its log*: the result, the seconds lost and the largest losses, and the seconds per
place of every set's keys (out of combat; creatures in the fight), with `to` for a place the key has not finished. `mplus-compare` then judges each group of keys by its log.
*Off the route* is the exception: it measures the walk against the logs the route's corridor was read from, whatever their level.

## changes

Rows of one feature and type (`tools/telemetry/telemetry` lists them), per level and key. `--where` tests a field (`=` with
`|` between values, `!=`, `>`, `>=`, `<`, `<=`, `~` contains); `--by` counts per value; `--value` gives a field's median and
range; `--merge S` joins repeats. For every group: rows with a death or a wipe within `--within` seconds, the seconds to the
member's own next blow, and with `--then FEATURE.TYPE:FIELD=VALUE` whether such a row of the party followed. `member`, `role`,
`key` and `second` are fields too.

## A dungeon's data file

`dungeons/KEY.toml`. `mplus-run dungeons` names what a file lacks and which table goes without it; `name`, `map` and
`challenge_mode` are enough to list, play (with `--stage`) and report it.

| field | meaning |
|---|---|
| `name`, `map`, `challenge_mode` | the dungeon; the key limit and the bosses' encounter ids and names come from DB2 |
| `give_up_s` | seconds at which a key is given up (default: the limit plus 4 %) |
| `limit_s` | the key limit, only where DB2 has none |
| `reference` | the `docs/reference/mplus` directory, whose runs the keys are compared with |
| `guide` | the dungeon guide with the `route keystone` lines (spawns of every route pull) |
| `stage` | the one-party stage file; the party of a logged run is the `.stage` of its reference (`wcl-ref path run:RUN`), `dungeons/KEY-parties.stage` and `dungeons/KEY-parties-LEVEL.stage` hold several, written by `stage-library compose` |
| `strikes_from_afar` | creatures whose blows land before the party fights them |
| `[[boss]]` | `encounter` (DungeonEncounter id), `creature`; `name` only where DB2 has none |
| `[[place]]` | in the order of the way: `name` and how it starts - `boss` (encounter), `after` (the boss's last blow), `pulls` (route pulls per route name), `creatures` (first blow on one of them). The first place starts at 0. A place a log does not tell by these takes one of the log rules below, which `places.py` applies to the party's first blow on each creature |
| `log_pause` (of a place), `log_pause_s` | the places before one boss with `log_pause = true` begin after the pauses of over `log_pause_s` without a first blow on a new creature; the log has to make as many pauses as there are such places |
| `log_new`, `log_creatures`, `log_area` (of a place) | from the boss before the place: the first blow on a creature not struck before (`log_new = true`), on one of these entries, or on one that stands within `[x, y, yards]` at its first blow (cached positions) |

`defensives.toml` holds the defensive spells and cooldowns a death's row checks, by specialization and race.

## Files

`archive.py` is the module that knows the event archive's tables, rows and payload fields; `results.py` keeps a report's results between runs; `places.py` reads a data file's places and
finds where each begins (shared with `mplus-compare`); `play.py` plays a set;
`behind.py` holds what the damage comparison reads by the second, the pulls no log makes and the presses;
`offroute.py` holds the walk against the corridor and what woke a pack; `mplus-run` holds the tables and the commands.
