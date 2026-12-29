# mplus-compare

Offline reference-vs-ours analyses of a retail Mythic+ fight against bot telemetry. The reference is a stored
`mplus-ref` run (or `CODE#FIGHT`) read only from the Warcraft Logs response cache; ours is a bots-events archive
(`.sqlite` or `.sqlite.zst`). No network, no live database.

```
tools/mplus-compare/mplus-compare anchors     --ref 26582959 --ours ARCHIVE[:RUN,...]
tools/mplus-compare/mplus-compare audit       --ref 26582959 --ours ARCHIVE --window run --ref-end 125 --pulls 10
tools/mplus-compare/mplus-compare survival    --ref 26582959 --ours ARCHIVE                 # gather:1 by default
tools/mplus-compare/mplus-compare tank-position --ref 26582959 --window gather:1            # reference side; ours has no positions
tools/mplus-compare/mplus-compare all         --ref 26582959 --ours ARCHIVE --out DIR       # report.md + report.json
tools/mplus-compare/mplus-compare abilities   --ref 26968381 --ours ARCHIVE[:RUN] [--more-refs ID,...] [--length 100]   # also uptime, presses
tools/mplus-compare/mplus-compare accept      --ref 26582959 --ours ARCHIVE[:RUN] [--limit-sec 1921] [--plan FILE] [--json OUT]
```

| subcommand | question it answers | reference pages it needs |
|---|---|---|
| `audit` | damage per in-combat second per spec and per ability; casts/min, hits/cast, per hit, crit, targets per second; per spec, for all damage and the ten largest abilities, [damage by the number of creatures struck](#damage-and-windows) | DamageDone/Friendlies (else DamageTaken/Enemies), Casts/Friendlies |
| `survival` | the tank's incoming damage, avoidance, absorbs, the spec's deferred-damage pool (Stagger), healing received, effective loss; [damage taken in the window](#damage-and-windows) by member and enemy ability | DamageTaken/Friendlies, Healing/Friendlies |
| `gather` | first damage on the new pack (on both sides the creatures of the window's fight, none damaged before it) from the stand, burst and area casts with the creatures they hit, the pack's compaction | DamageDone/Friendlies, Casts/Friendlies, positions (optional) |
| `healer` | the healer's per-second timeline, heal targets by role, proactive casts, ours' projection at the pick against the damage that came | DamageTaken/Friendlies, Healing/Friendlies, Casts/Friendlies |
| `mana` | the healer's mana every 10 s beside the logged healer's; per spell the casts, mana and healing a minute | Casts/Friendlies (classResources), Healing/Friendlies |
| `power` | per spec and spell the energy, rage, Maelstrom … held at the cast, % of the most, and the share of casts at the limit, beside the logged player; of a druid, the casts read in its specialization's form | Casts/Friendlies (classResources) |
| `tank-gather` | the tank's casts per category during the gather (tag/damage, mobility, mitigation/control), walk speed, health at the stand ([the stand](#phases-and-gathers)); then every [gather](#phases-and-gathers) on the clock of its first blow: its length, the defensives standing 1 s after the stand begins, the tank's lowest health, per creature the tank's first strike and the damage it has done there when another member first strikes it, and its casts second by second from the stand, ours beside the logs' with p values (the unit of a p is the log and the key of one party, never a creature or a gather) | Casts and DamageDone/Friendlies, DamageTaken/Friendlies, positions (optional) |
| `tank-position` | per 0.5 s the tank's speed and direction against its facing (forward, strafe, back), the creatures within 30 and 8 yd and behind, the pack's spread and centroid; per phase (walk, stand) the median speed, direction shares, time to 90% of the pack within 8 yd, spread at stand +0/+4/+8 s | positions (resources) on any cached page; the reference side only: ours carries no creature positions and no continuous tank facing, so it prints a line saying what is missing |
| `kicks` | enemy casts begun, interrupted, stopped, completed per caster | Casts/Enemies, Interrupts/Friendlies |
| `census` | every ability's casts and damage events per minute per spec; abilities the reference casts and ours never does; `triggered`: the log counts casts a talent triggers, the damage events compare | Casts/Friendlies |
| `buffs` | every buff each player holds, applications a minute and time up, with the buffs only one side has |
| `healing` | heals given by player and spell, and the absorbs that stopped damage on each player |
| `cooldowns` | the abilities the reference casts within 3 s of each cooldown, how often ours does, and the damage of the 12 s after it on a pack; what is a cooldown is read from the log's whole fight |
| `align --on ENTRY [--watch ENTRY,…]` | one stretch of the key, each member beside the logged player of its spec on one clock (second 0 = the party's first hit on ENTRY): the life of the watched creatures, the creatures its casts name, its casts in order, its damage on them every `--step` seconds, and per ability casts, hits, damage per hit and what is missing; one log and its party per call (`--ref`, `--party`), `--window` ([`align` windows](#damage-and-windows)). Also: each member's first damage after the pull (the first damage of its side in the window), the creature and whether the tank had struck it; the party's damage, in all and on the first creature of ENTRY, in the first `--first` seconds (35) after its first hit; that creature's death and each cast of `--casts-of SPELL` (repeatable; ticks 5 s apart or closer are one cast); how often each member changes its target ([Target changes](#target-changes)) |
| `targets` | each ability's share of the casts and its damage a cast, by the number of creatures the other members strike; what the damage dealers aim their targeted casts at while creatures of several entries live, per log of `--ref` and `--more-refs` and ours, and the pairs the logs agree on; a spell and another id of its name within 1.5 s are one cast | Casts and DamageDone/Friendlies |
| `idle` | the share of combat without an action, over the fight and after each cooldown; our hits that have no cast row, counted as actions |
| `leaves` | the creatures alive in the fight, and their health, when the tank leaves it for a pull over 40 yd away | DamageDone/Friendlies, DamageTaken/Friendlies, positions |
| `follow` | each member's distance to the tank while it walks with a living fight, and our walks with the party farthest off | DamageDone/Friendlies, DamageTaken/Friendlies, positions |
| `abilities`, `uptime`, `presses` | by place of the dungeon: damage per spec and ability, buffs, potion and cooldown use ([By place](#by-place)) | DamageDone, DamageTaken and Casts/Friendlies of the whole fight |
| `timeline` | each member of our keys beside the logged member of its specialization, by phase, its log chosen by route; the largest differences ranked ([By phase](#by-phase)) | Casts, Interrupts and Deaths/Friendlies, Casts/Enemies, DamageDone and DamageTaken/Friendlies of the whole fight |
| `kills` | whole key, every stored log of about the keys' level beside every key: how long each creature lives, when each role first damages it, the damage on it by specialization, its finished casts, the kill order of each gather, and the creatures that live longer with us ranked ([Kills](#kills)) | DamageDone, DamageTaken and Casts/Friendlies, Casts/Enemies of the whole fight; Deaths and summon events where cached |
| `all` | every analysis above (`tank-position` only when a cached page carries positions; the three by place only when a dungeon data file names the reference); `--out DIR` writes a markdown report with the ranked gaps. It is one process and one plan ([How it is counted](#how-it-is-counted)) | all of the above |
| `anchors` | the cached reference pages, the reference players and gathers, which of our chains hold the creatures of each, every party's chains | - |
| `accept` | pass or fail per acceptance point of our keystone runs ([Acceptance](#acceptance)) | a stored run with boss pulls and `enemies`; Casts/Enemies, DamageTaken and DamageDone/Friendlies of the whole fight |

### Target changes

The auto attack lands on the selected target whatever else is cast, so a change of the creature it strikes is a change of target.
Ours is read from `damage_white` (a member's own swings; `damage_done` with spell 0 holds the pets' too), a log's from ability 1 of the
player itself, not of its pets. A swing on another creature less than 0.1 s after a swing is the extra strike of a proc. The figures:
changes and the changes back to the earlier target while it lived, both a minute of swinging (gaps count 4 s at most); interrupts made
while a swing target was at hand (within 4 s), those on another creature, and those after which the swings moved to the kicked creature
within 4 s. For ours each change is also counted under the reason of the last `Combat.target.assist` `drop` row between its two swings
(its `attack` row when there is no drop; a drop that only says the member switches
carries the attack row's reason beside it). Healers, the Elemental Shaman and a member whose log or archive holds no swing (a Retribution
Paladin) have no row. Both sides are read over the same key seconds: `align` from the window's start to `--until`, else to our party's
first wipe (the first death of the run of deaths that leaves no member alive), else to the window's end; `mplus-run report` per key
to its span or its party's first wipe.

## How it is counted

Every analysis is one Polars plan over lazy frames; Python lays out the plan and prints its results. Every command runs at niceness 19 (`tools/lib/background.py`), behind the game
servers, on as many threads as Polars takes; `POLARS_MAX_THREADS` is Polars' own variable to give it fewer.

- `frames.py` holds the sources and the one collect. A source of an archive is a SQLite query a member over ADBC, read side by side by READERS
  threads from the file mapped into memory; the rows of a large table are kept, so that the next plan of the process does not read them again; one of a log is the Arrow file beside its merged events (`logtables.py`).
- `sides.py` holds what several analyses read of a log and of our parties in the same words: hits, casts, windows.
- An analysis is a generator: it yields `{name: LazyFrame}`, is sent the collected frames and returns its section. `frames.attempted` collects the
  plans of all the analyses that run together at once, so that a source two of them read is read once.
- `frames.shared` marks a step several branches start from. Polars merges only the branches that stay equal once it has pushed each one's
  columns and filters down; without the mark every branch reads the archive again.
- Every step of a plan costs each thread some work, however few rows it has: rows of a hundred windows, keys or kinds go through one step with a column that tells them apart, not through a
  step each. A span that overlaps no other is found by an as-of join, not by a join of every row with every span.
- The streaming engine keeps no order: a frame whose order counts is sorted last, by a full key.

## Inputs

- `--ref`: a stored `mplus-ref` run by any of its names (`ID`, `log-ID`, `run:ID`, its route key, `CODE#FIGHT`;
  `docs/reference/mplus/<dungeon>/<id>.json`; an unknown name lists the stored ones) or `CODE#FIGHT`. Fetch missing pages
  with `tools/wcl-ref/wcl-ref` first; `anchors` lists what the cache holds per data type.
- `--ours PATH[:RUN,...]` (repeatable; optional, without it only the reference is printed). Parties are the
  `Group.run.keystone` rows with `result=running`; `--level` (default: the reference's key level, 0 = any) and
  `--party SUFFIX,...` select them. Members' specs come from `Combat.spec.spec_set`, roles from the spec. Ours is
  matched to the reference by spec; `tank-gather` falls back to the tank role when no party has the reference
  tank's spec, and says so.
- `--more-refs ID,...`: further logs for the analyses [by place](#by-place), and for `targets`' tables of what the dealers aim at. They are read whole; a pair is listed when three logs
  or more hold ten casts on it and each lies ten points off an even split on the same side.
- A keystone log's seconds count from the start of the key's timer, as ours do (the countdown before it is negative); the report's header gives the
  fight second that is and what it was read from. A raid log's count from its pull. `--window`, `--ref-end`, `--ref-begin` and `--ref-stand` take these seconds.
- `--window`: `run`, `gather[:K]`, `chain:N`, `boss:ENTRY` (first blow to death, each side on its own clock) or `FROM-TO` ([phases and gathers](#phases-and-gathers)).
  `--ref-begin`/`--ref-stand` replace the detected anchors; `--before`/`--after` cut stand windows.
- `hits --spell N [--aura A]`: the spread of the plain hits of an ability on both sides, apart by whether the player's aura A stands, and the share of the
  log's unmitigated amount that lands. `uses [--lead S]`: each cooldown's uses on the clock of the window and the last one before it.

- Per-spec spell roles (interrupt, mobility, mitigation, tag, burst, deferred-damage pool) are the `SPEC_KIT` table
  keyed by spec id; a spell the table does not name falls back to its DB2 SpellEffect rows.

## Damage and windows

- **A log's casts are the pressed ones**: a cast another ability or the dungeon made is left out of casts, casts a minute, idle time and
  the divisor of hits a cast. Its damage and hits count.
- **Damage dealt** is amount plus absorbed on both sides, in every analysis: a creature's ward takes no part of a hit away.
- **By the number of creatures struck** (`audit`): each second of a player's combat is in one class, 1, 2-4, 5-8 or 9+, the creatures the whole
  party of its side strikes in it. Per class: seconds, damage a second, hits a second and damage a hit, and the shortfall split into fewer hits
  (the missing hits a second at the reference's damage a hit) and smaller hits (the rest). The column of 7 and more targets in the table per
  spec counts the creatures the player itself strikes.
- **Damage taken in the window** (`survival`, with `--window` FROM-TO, `gather:K`, `chain:N` or `boss:ENTRY`): per member and enemy ability
  the hits that land, the damage before absorbs, absorbed and taken, a member of the specialization; the logs' unmitigated damage too, which
  ours does not record.
- **`taken --ours DB [--level N] [--party P] [--top N]`**: the damage the members take from creatures, each key beside the log its route was
  read from, by place and as a whole, by creature and ability. Damage is before absorbs and after armor and every other reduction. Only
  places both sides finished count.
- **`align` windows**: `--window FROM-TO` is the same key seconds on both sides (default 0-300). A named window is each side's own: a gather's
  from its begin to `--after` seconds past its stand, a boss's from its first blow to its death.
- **`tank-gather` windows**: a gather's figures are those from its begin to its stand; a window that marks no begin ahead of its stand
  (FROM-TO, a boss) is measured whole.

## Phases and gathers

A phase is what the route of a side marks in the dungeon guide (`phase` lines, `tools/dungeon-guide/README.md`): a gather, a boss, or
the way after one. No command reads a phase or a stand from how a side moved. Every command that names one (`anchors`, `gather`,
`survival`, `healer`, `mana`, `tank-gather`, `tank-position`, `timeline`, `kills`, the analyses [by place](#by-place) and `--window
gather:K` or `chain:N`) reads it through `phases.py`, the same for a log and for a key of ours:

- **begin**: the first blow on a creature the phase marks (a boss: on the boss);
- **stand** (gathers): the first second from the begin at which the tank is within 10 yd of the marked stand point, while the gather's
  creatures live;
- **end**: the last death of a marked creature. A phase one of whose creatures is not seen to die has the last death seen;
- **way**: from the end of the phase before to the begin of the next.

A key's route is the one its party was given; a log's is its own route `log-<run id>`, and a log without one has no phases. A creature of
ours is the spawn its `pull engaged` row names; another creature, and every creature of a log, is the spawn of its entry nearest to where
it was first seen (`<guide>.spawns.tsv`, within mplus-ref's 45 yd). The tank's places are the log's resources, and our `member_sample`
rows (the events' own places in an archive without them). A tank that never comes to the point is reported as `never at the marked
stand, nearest N yd`, and one without places as `no positions of the tank`: that gather has no stand, no draw and no stand window.
`--ref-stand` replaces the log's stand alone.

The K-th gather of `gather:K` is the K-th gather phase of the log's route, in the route's order, whose creatures the log struck; a party's
gather K is the phase of its route with that name. `chain:N` is the phase of our chain N. Without a data file, a guide or a route with
phases, a stand window needs `--ref-begin` and `--ref-stand`, and ours has none.

The chain's `stand` row is the controller's own order. It stands in one column, `controller's stand order, s after arrival`: the seconds
from the tank's arrival at the marked point to that row. It is compared with no log.

`phase-points --dungeon D` prints stand points for gather lines that hold `tank 0 0 0`: where the tank of the route's log stands when the
gather's creatures die, or, for a gather it leaves unfought (under half of them die), its nearest pass by the pack. `--log ROUTE=RUN` names
the log of a route that is not named `log-RUN`.

## Casts of ours

A cast is counted once, whoever ordered it: the `rotation`, `heal`, `cooldown`, `consumable`, `trinket`, interrupt and gather rows,
and for a cast none of them holds the order's fired row (`controller.order`, `rotation.defensive_order` and the external, dispel, stop
and follow-up orders) or the aura a member's own defensive puts on itself. An order whose spell has a row within 1.5 s, under its own
id or the override cast in its place, is that cast.

## Output

Plain text by default, `--json` for machine use, `--out DIR` for `report.md` and `report.json`. Every section lists
its `source:` lines (data types, telemetry rows, window, definitions). The ranked gaps weigh each term's shortfall
`|1 - ours/reference|` (capped at 3) by the reference value's share of its table, so a large ability with a large
shortfall leads; a term where ours is ahead is not listed.

A window the cached pages do not cover stops the command with exit 2 and names the data type and the cached span;
`all` prints the other analyses and exits 1.

## By place

A place here is a [phase](#phases-and-gathers) of the side's route, from its begin to the next phase's begin (`--dungeon KEY` names the
data file whose guide marks them; default: the file whose `reference` directory holds the `--ref` run). A log without phases of its own
route is refused. A log's reading is kept under `$RUNTIME_ROOT/cache/mplus-compare`; logs and keys are read in one plan each.

The same directory holds what takes long to read and changes seldom. Each file is named by the state of what it is made from, so none is
read once that changes, and any of them can be deleted:

| file | holds | named by |
|---|---|---|
| `events-CODE-FIGHT-…` | the merged events of one kind of a log (`logevents.py`) | the pages, their files' size and time, `logevents.py`, the Python version |
| `….arrow`, `….spans` beside it | the columns the plans read of those events, and the spans the pages cover (`logtables.py`) | the same, and the columns |
| `route-…` | a route of the dungeon guide as the phases read it (`phases.py`) | the guide, the spawns, the code that reads them |
| `db2-TABLE-…` | the spell names and effects of the game data | the table's file, the columns, the function that makes it |

Ratios are taken over a window that begins at the place's first blow on both sides and is equally long on both: `--length`
seconds (100), cut at the end of the shorter side (its next place, the first wipe of ours in the place, or the end of the
key). Every log is paired with every key that reached the place and holds the spec, and a value is the mean over the pairs;
the tables state the length, the keys and the logs.

- **`abilities`**: damage, share of the spec's damage, hits and damage a hit, reference against ours, ranked by the damage
  missing. Damage is amount plus absorbed on creatures, pets on their owner; ours is `damage_done`, which holds the white
  hits (`Melee`; `damage_white` and `damage_pet_white` describe the same swings and are not added). Abilities merge by
  name (the logs' ability lists, the telemetry name cache, DB2 SpellName). `(creature's spell)` marks damage a member deals
  with a spell the creatures use on the party.
- **`uptime`**: buffs whose share differs by 10 points or more. A share is of the seconds in which the member itself deals
  damage, those with the buff up at a blow: the log's from the `buffs` field of its damage events, ours from `member_aura`.
  Only buffs both sides record are compared: a name no `buffs` field of the logs read holds is listed in a note (more logs
  in `--more-refs` make the field's set surer), and a name the field holds that no key's `member_aura` ever does (a debuff,
  a passive, or one ours lacks) has its own table. The damage potions are one buff, Bloodlust, Heroism and their like one.
- **`presses`**: the second and place of every use of a damage potion, raid haste and major cooldown (`MAJOR` in
  `byplace.py`), a line per log and per key of ours, and by place the share of logs and of keys that used it there. Ours are
  the `cast_verified`, `cast_unverified` (not-cast reasons left out), `heal`, `cooldown`, `consumable`, `trinket` and
  `lust_order` rows; `rotation.cast` rows are notes about casts, not uses. One member's rows of one of them within 10 s are
  one use. A place where more than half of one side uses something and fewer than half of the other is flagged and listed
  first.

## By phase

`timeline --ours SET [--ours …] [--party …] [--level N] [--ref RUN] [--out DIR]` (`timeline.py`) takes archives alone: a key is compared
with the log `mplus-run report` compares it with (`Dungeon.log_beside`: the log its route was read from), or with `--ref`. `report.md` holds the
tables, `report.json` every number; the terminal shows the ranked list with `--out`, every table but the per-key ones without.

- **Phases** are [the route's](#phases-and-gathers): a gather's `draw` (begin to stand), `stand` (to its end), `walk` (a way of the route,
  or what follows a phase to the next begin), and a boss. A gather without a stand has no `draw` and no `stand` phase and is named in a
  note. A phase our key ends early is compared with as many seconds of the log's.
- **Places** are read at a member's casts on both sides, as a log has them only there. A distance needs three casts.
- **Seconds without a cast** and casts count the spells both sides cast, by name (an override has another id), over every feature that writes
  a cast of ours: `rotation`, `heal`, `cooldown`, `encounter.move_ability`, trinkets, interrupts, the gather's `chain`. What one side alone casts is
  listed apart, with the signs of a proc: the share made together with another cast, and how many specializations cast it.
- **Clicks**: the logs' `Placing Offering`, `Gather Berries` and `Burn Incense`, our `gate` and `boon` uses, and what the others do within 5 s.
- **What follows an ability**: for every ability of a creature that lands on a member, each spell of a logged member that comes at least 2.5 times its
  usual rate in the 6 s after, from three casts or more, beside ours. No list of spells is searched. The ratio can be chance or the size of the pack
  the ability comes with, so the windows, the casts and the casts the usual rate makes there stand beside it. The windows of every log and key are
  pooled by specialization.
- **The ranking** puts every difference in member seconds of one key; the conversions stand above the list. Both directions are listed.

A log has no auras on members (no Debuffs page is read): an ability that deals no damage and is not cast on a member has no landing in a log.

## Kills

`kills --ours SET [--ours …] [--party …] [--level N] [--around N | --more-refs ID,…] [--out DIR]` (`kills.py`) needs no `--ref` and no window. The logs are
the stored ones of the dungeon within `--around` key levels (2) of a key of ours whose cached events cover the whole fight; one the cache does not cover is named in
a note, and two uploads of one key count once. With `--out` the terminal shows the ranked list, the places and the kill order; `report.md` and `report.json` hold
every table.

- **What a member does to a creature is its damage on it**: area damage, cleave, damage over time, and pets on their owner. The casts that name the creature stand in
  a column of their own (`aimed`) and judge nothing: a creature nobody names can be everybody's first kill.
- **Life** runs from the appearance to the death. A summoned creature appears at the log's summon event, else as its summoner's cast of the summoning spell ends (ours:
  `Combat.timeline.enemy_cast`); which spells summon a creature is read from the summon events of every stored log of the dungeon. Every other creature counts from the
  first blow on it or by it (at most 5 s before the party's first, as [by place](#by-place)) and is marked `~`, approximate. When one creature of an entry has no
  appearance on either side, all of the entry count from the first blow on both. 20 s without a blow begin a life anew, a boss's excepted.
- **A creature counts as killed** by its death event, a killing blow, or a `creature_combat` row that ended `killed` or `yielded`; a boss at its last blow when the
  encounter was won. The others (despawned with their summoner, left behind) are in the count and in no time. A creature that dies of under 1000 damage is left out.
- **Cells** are the median with the quartiles in brackets. A specialization's damage a second, and its shares of the party's and of its own damage, are sums over the
  creature's killed lives in the parties that hold it.
- **The weight** of the ranked list is our creatures a key x (extra seconds x the damage a second the creature deals to the party in the logs + its extra finished casts
  a life x the damage of a finished one there), in thousands. A cast-bar spell that deals no damage under its own name (a summon, a heal, a smaller maximum of health)
  adds nothing: read its count.
- **By phase**, both sides: from the last death before the phase to its begin, from that death to the stand, the phase's begin to its end,
  and the controller's column.
- **Kill order**: per [gather](#phases-and-gathers) of two creatures or more, the seconds from the stand to each kill, and the entry's place in the order by its median. A log
  or key whose route has no phases is in no table by phase.

A creature's health grows with the key level, so a log a level lower kills it sooner with the same damage: `damage on it` shows the difference.

## Acceptance

`accept` judges every keystone party of `--ours` (repeatable; `--party`, `--level` as above) against the reference.
A ratio passes inside 0.75-1.33, ends included. A point is `pass`, `fail` or `not measured`.

| point | how |
|---|---|
| keystone finished, per party | one of the two readings below; a finished key passes with its time within `--limit-sec` |
| boss killed and kill time, per party that reached it | the `encounter` rows; kill time over the reference pull's duration. A boss no party reached or killed is one `not measured` point |
| casts, first cast, interval per boss ability (by name) | reference `begincast` against `Combat.timeline.enemy_cast_begin`, pooled over all pulls; first cast and interval are medians, a pull that lasted past 1.33 times the reference's time without the cast counting as never |
| damage taken per member and ability, per spec | reference amount + absorbed against `Combat.damage.taken` `original`; an ability the reference takes none of fails when ours take any |
| `--plan` lines | one number per query |

The keystone table names each party's reading:

| reading | when | finished, time, forces, deaths |
|---|---|---|
| `server rows` | the party (run, group, instance) has a `Group.run.keystone_forces` or `keystone_complete` row from the key start on | finished only with a `keystone_complete` row: time = its `elapsed_ms` (death penalties included); forces, penalty, deaths and end are that row's. Not finished: forces from the last `keystone_forces` row, penalty and deaths from the last `keystone_penalty` row (0 without one). A note is printed when the completion row's `limit_ms` or `in_time` disagrees with `--limit-sec` |
| `kill estimate` | otherwise | finished = every reference boss killed and the forces of the party's `Group.pull.kill` rows (per creature the reference run's values) at the reference's total; time = key start to the later of the two plus death penalties (5 s; 15 s under Xal'atath's Guile, not below the final minute) |

Bosses killed and wipes are read the same way in both.

Each of our pulls is held against what the reference shows within the same number of seconds (past the reference's
kill, its rate); when the reference has nothing that early and ours does, against its whole-kill rate over our pulls'
lengths. Creatures with Enemy Forces are trash and are left out of the boss's casts and damage. Casts with no cast bar
are not in the event log: they are listed, not judged (their damage is). Wipes, deaths and the share of the run in
combat (gaps of at most 5 s joined) are printed for information. GM help is not checked.

`--plan` is a text file, one check per line, `#` for comment lines:

```
name | SELECT ... (one row, one column) | LOW..HIGH      # or >=X, <=X, =X
```

The query runs on each `--ours` database, opened read-only with only reads authorized; `:run` is the selected run id
when `PATH:RUN` names one. A NULL result is `not measured`.

Exit 0: every point passes. Exit 1: a point fails or is not measured. Exit 2: unusable input, including a plan
query that is not a SELECT, returns no row or does not return one number.

## Reproduced numbers

The reference is `26582959` (`Rq8vjW6TXLaMwYPA#1`, +24 Den of Nalorakk). Archives are
`$RUNTIME_ROOT/evidence/<set>/bots-events-final.sqlite.zst`.

| analysis | command | term | original | mplus-compare |
|---|---|---|---|---|
| audit | `audit --ours i1903bm:3,4 --window run --ref-end 125 --pulls 10` | party damage per in-combat s, ours/reference | 0.29 | 0.29 |
| | | Brewmaster / Restoration / Arms / Outlaw / Feral ratio | 0.36 / 0.44 / 0.31 / 0.40 / 0.17 | 0.36 / 0.44 / 0.31 / 0.40 / 0.17 |
| | | reference per in-combat s (Brewmaster, Restoration, Arms, Outlaw, Feral) | 474k, 87k, 1.12M, 894k, 1.51M | same |
| | | 7+ targets ratio Brewmaster / Restoration / Arms / Feral | 0.48 / 0.70 / 0.47 / 0.33 | 0.48 / 0.69 / 0.47 / 0.33 |
| survival | `survival --ours i1903bv` (gather:1, detected stand 31 s) | effective loss /s, reference / ours | 156k / 335k | 155.5k / 334.6k |
| | | Stagger cleared share, reference / ours | 0.76 / 0.36 | 0.76 / 0.36 |
| | | melee swings /s, reference / ours | 5.8 / 2.45 | 5.78 / 2.45 |
| | | tanks dead in the window | 16 of 18 | 16 of 18 |
| gather | `gather --ours i1903by:6 --ref-begin 16 --ref-stand 31` | parties | 13 | 13 |
| | | first cast after the stand, ours median: Avatar / Bladestorm / Primal Wrath / Invoke Niuzao | +0.2 / +2.3 / +3.2 / +0.4 s | +0.22 / +2.33 / +3.18 / +0.38 s |
| | | Keg Smash: before the stand / after (median creatures) / first after | 45 (5) / 49 (14) / +2.3 s | 45 (5) / 49 (14) / +2.30 s |
| | | Incarnation / Tiger's Fury / Adrenaline Rush / Killing Spree first after | +0.3 / +0.4 / +0.6 / +8.2 s | +0.29 / +0.39 / +0.61 / +8.22 s |
| | | Chain Heal first after | +9.9 s | +11.9 s (see below) |
| | | Feral first damage, reference / ours median; Arms stack /s reference / ours | +1.4 / -6.5; 1.79M / 588k | +1.4 / -6.45; 1.79M / 587.8k |
| healer | `healer --ours i1903cb:4,5,6 --ref-stand 31` | Brewmaster stand picks; median now / projected / predicted loss / rate loss % | 192; 92 / 0 / 208 / 56 | 192; 92.4 / 0 / 207.5 / 55.8 |
| | | actual original / removed %; projected 0; swing term | 246 / 70; 136; 186 | 246.1 / 70.2; 136; 186 |
| tank-gather | `tank-gather --ours i1903ch:5,6 --ref-begin 16 --ref-stand 31` | parties; tank speed yd/s reference / ours | 15; 11.8 / 6.9 | 15; 11.8 / 6.92 |
| | | casts /s mitigation/control, tag/damage, mobility, other (ours; reference) | 0.60, 0.38, 0.25, 0.13 (0.13, 0.47, 0.27, 0.07) | 0.60, 0.37, 0.25, 0.13 (0.13, 0.47, 0.27, 0.07) |
| | `... --ours i1903cc:7,8,9,10` | parties; speed; mitigation/control /s | 72; 7.0; 0.52 | 72; 6.96; 0.52 |
| | `... --ours i1903cf:5,6,7` | parties; mitigation/control /s | 27; within 0.52-0.60 | 27; 0.56 |

Chain Heal differs by definition: the original took every `Combat.heal.cast` row (the healer's pick) as a cast,
so a pick whose cast never went off counted and a cast with both a rotation row and a pick counted twice (73 rows
after the stand). mplus-compare takes the rotation rows without a not-cast reason, a pick only for a spell with no
rotation row, and the same spell within 0.35 s once (40 casts). Counting every pick gives +9.9 s again.

## A second reference with no code change

`all --ref 27681167 --ours i1903cf --level 0 --ref-begin 17 --ref-stand 42` (`8AfJQyt2FxjqMhZD#1`, +23 Den of
Nalorakk; Guardian tank, Holy healer, Elemental, Arms, Subtlety):

- generic as written: the reference players and specs (playerDetails), its gathers (first-contact clusters),
  `audit`, `census`, `gather` and `kicks` for the spec ours shares (Arms) and per caster; the DB2 category fallback
  for Guardian and Holy spells; `tank-gather` compares the Guardian with every party's Brewmaster by role.
- read through a fallback: the cache holds DamageDone/Friendlies only for 91-452 s, so damage done is read from the
  DamageTaken/Enemies pages (the same events), and the report says so.
- stops loudly: `survival` and `healer` (no DamageTaken/Friendlies or Healing pages are cached) and the reference
  stand (no position pages: `--ref-stand` is required).
