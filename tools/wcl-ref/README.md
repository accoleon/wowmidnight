# wcl-ref

The retail reference kill of any dungeon or raid encounter, stored in the repo under `docs/reference/wcl/`, so a bot pull
is compared with it (`telemetry TARGET encounter ID --ref`) and a slice is staged to match it, with no hand query.

```
tools/wcl-ref/wcl-ref fetch ENCOUNTER --difficulty D [--size N] [--slug S] [--no-stage] [--offline] [--replace] [--keystone N] [--boss NAME] [--dungeon NAME] [--runs N]
tools/wcl-ref/wcl-ref export --report CODE --fight ID (--out DIR | --store) [--allow-wipe] [--replace] [--no-stage] [--offline]
tools/wcl-ref/wcl-ref export ENCOUNTER --ranked N --difficulty D [--rank-by execution|speed|dps] (--out DIR | --store) [--clean] [--default-size] [--replace] [--no-stage] [--offline]
tools/wcl-ref/wcl-ref rebuild [REF...] [--stage] [--online]
tools/wcl-ref/wcl-ref list [ENCOUNTER] [--difficulty D]
tools/wcl-ref/wcl-ref path ENCOUNTER|run:RUN [--difficulty D] [--ref CODE#FIGHT] [--file stage|json|txt]
tools/wcl-ref/wcl-ref show ENCOUNTER [--difficulty D] [--ref CODE#FIGHT]
tools/wcl-ref/wcl-ref events ENCOUNTER --ability ID[,ID] [--difficulty D] [--ref CODE#FIGHT | --kills N [--rank-by R]] [--type T] [--limit N] [--json]
tools/wcl-ref/wcl-ref casts ENCOUNTER --ability ID[,ID] [--difficulty D] [--ref CODE#FIGHT | --kills N [--rank-by R]] [--json]
tools/wcl-ref/wcl-ref spawns ENCOUNTER [--difficulty D] [--ref CODE#FIGHT | --kills N [--rank-by R]] [--offline] [--json]
tools/wcl-ref/wcl-ref players ENCOUNTER [--difficulty D] [--ref CODE#FIGHT | --kills N [--rank-by R]] [--spec S] [--entries N] [--json]
tools/wcl-ref/wcl-ref buffs ENCOUNTER --player LABEL[,LABEL] [--difficulty D] [--ref CODE#FIGHT] [--offline] [--json]
tools/wcl-ref/wcl-ref resources ENCOUNTER [--player LABEL[,LABEL]] [--difficulty D] [--ref CODE#FIGHT] [--offline] [--json]
```

`D` is `raid-finder`, `raid-normal`, `raid-heroic`, `raid-mythic` (a raid) or `dungeon-normal`, `dungeon-heroic`, `dungeon-mythic`,
`dungeon-mythic-plus`: the words of `telemetry --wcl --difficulty`, `spawn-recon --difficulty` and `stage-library build
--difficulty` too (`raid finder`, `lfr`, `mythic+` and `m+` are aliases; a bare `normal`, `heroic` or `mythic` is refused as ambiguous; the map is `DIFFICULTIES` in `tools/lib/wcl.py`). The size
defaults to 25 (raid finder, normal, heroic), 20 (mythic) and 5 (a dungeon). The difficulty maps to Warcraft Logs'
`fight.difficulty` and the game's DifficultyID (raid finder 1/17, normal 3/14, heroic 4/15, mythic 5/16; dungeon normal 1/1,
heroic 2/2, mythic 10/23, mythic-plus 10/8). A dungeon encounter's fights carry `fight.difficulty` 10 for Mythic and Mythic+
alike: 6596 dungeon encounter fights in the response cache hold 10, none 23 or 8, and every Mythic+ zone lists difficulty 10.

## What `fetch` writes

`docs/reference/wcl/<encounter>-<difficulty token>-<slug>.{json,txt,stage}`, for example
`3470-raid-finder-nekzali.json`. The token is the difficulty's name (`raid-finder`, `dungeon-mythic-plus`). A stored file of
the same encounter and difficulty keeps its stem, and `fetch` refuses to replace it unless `--replace` is given
(`rebuild --online` re-downloads the stored report and fight instead).

## Several references per encounter and difficulty

`export --store` adds further kills to the store: `<encounter>-<difficulty>-<slug>-<report code>-<fight id>.{json,txt,stage}`.
The **default** of an encounter and difficulty is the stored kill named without a report code and fight (for example
`3470-raid-finder-nekzali.json`), so a reader that is given only the encounter keeps reading the file it always read, and
changing the default is a rename visible in git. The first reference stored for an encounter and difficulty takes that name.
A kill already stored is skipped (it counts among the N, and no query is made) unless `--replace`; a stored `.json` gets
`rank` and `rank_by` (the ranking position at export time and the ranking) when it has none. `rebuild` rewrites every stored
reference, and a reader works from the stored files alone (with `--offline`, no Warcraft Logs call).

- `list [ENCOUNTER] [--difficulty D]`: one row per stored reference: report#fight, rank and ranking when known, kill length,
  size, and `default`.
- Every reader of a stored reference (`show`, `path`, `events`, `casts`, `players`, `spawns`, `buffs`, `telemetry TARGET
  encounter ID --ref`) takes the selector `--ref CODE#FIGHT`, which resolves from the store; without it the default is read.
  `telemetry ... --ref` also takes a file path. `spawns --kills N` reads a kill that is stored with its spawns from the store
  instead of Warcraft Logs; `events --kills N` queries the ability events of each kill.
- `--kills N` of `events`, `casts`, `players` and `spawns`, and `export --ranked N`, read the first page of a ranking chosen by
  `--rank-by`: `execution` (default) and `speed` are Warcraft Logs' `fightRankings(difficulty, metric)`, which ranks the
  fights; `dps` is `characterRankings(difficulty, metric: dps)`, which orders the logs by their best player's damage per second
  (the order earlier references came from). `players --spec` always reads that spec's character ranking.
- `./stack.sh stage SLICE --ref ENCOUNTER[@D][:CODE#FIGHT]` (repeatable) and `./stack.sh new ... --ref ...` stage the `.stage`
  of stored references; several make one raid each in one composed file (`stage-library compose`). `--ref run:RUN` names the reference of a
  stored raider.io run (`docs/reference/mplus`) and stages its party with its key and route; `path run:RUN` and `rebuild run:RUN --stage` take
  the same word. The prefix keeps a run id apart from an encounter id, and nobody has to look up the report and fight.

- **The kill** of `fetch`: the first ranked kill of the size on the first page of `characterRankings(difficulty, metric: dps)`
  (default order) whose report holds no wipe of the encounter before the kill. `export --ranked` ranks by `--rank-by`
  (default `execution`).
- **`.json`** (every number of the text, unrounded): the kill (report, fight, `duration_s`, phases, deaths); damage taken by
  ability in Warcraft Logs' grouping (one row per ability id, every source merged); damage done by target and per
  player spec; the boss casts with their times; and `players`, one row per player of the report: name, spec in
  Warcraft Logs' icon spelling (`Class-Spec`), role, item level, damage done, healing done and damage taken (amount
  and per second over `table_duration_s`, the tables' `totalTime`) and `cooldown_casts`. A player's `name` is its label,
  `<spec> <rank by damage done among that spec>`; no retail character name is stored. Per player also: `actor_id` (the
  report's id), `active_s`, `stats` (primary stat and value, crit, haste, mastery, versatility, stamina from
  `playerDetails(includeCombatantInfo: true)`), `abilities` (`damage` and `healing`, keyed by ability id: name, amount, casts
  and amount per cast, from the DamageDone and Healing tables' `abilities` and the cast events; the tables carry no hit
  counts), `cast_counts` (every cast spell) and `buffs_received` (external cooldowns and buffs from another player: Power
  Infusion, Innervate, Pain Suppression, Guardian Spirit, Ironbark, Life Cocoon, Blessing of Sacrifice and Protection, Time
  Dilation, Source of Magic, Ebon Might, Prescience, Blistering Scales, Symbiotic Relationship and the Blessings of the
  Seasons: applications, uptime from the apply and remove events, source specs).
- **Role** comes from the spec. Tanks: Warrior-Protection, Paladin-Protection, DeathKnight-Blood,
  DemonHunter-Vengeance, Druid-Guardian, Monk-Brewmaster. Healers: Priest-Holy, Priest-Discipline, Paladin-Holy,
  Shaman-Restoration, Druid-Restoration, Monk-Mistweaver, Evoker-Preservation. Every other spec is damage.
- **Cooldown casts** are counted from the friendly cast events (`type == "cast"`; the Casts table cuts each player's ability
  list), by spell id with its name. A spell is a cooldown when its own DB2 `SpellCooldowns` row (DifficultyID 0) has
  `max(RecoveryTime, CategoryRecoveryTime) >= 60000`; a spell with no row counts when every spell of its name has such a
  row. DB2 is read through `dev-tools/wowdb2`.
- **`.txt`**: the same numbers as short per-role and per-spec sections.
- **`.stage`**: `stage-library from-report <code> --fight <id>` of the same report and fight: a bot per player with exact
  gear and talents, and a raid block. A header line `# reference: <stem>.json` names the reference, and each bot's line
  is preceded by `# reference-player: <label>`, the label of its player in the `.json`. `.bots stage` runs it (the `wow-bot-staging` skill).

## `export`: a given report fight or the top ranked kills

`export` writes the reference files of a chosen kill to a directory of the caller's choosing, without reading or replacing the
stored reference of the encounter (a run that compares several kills, each against its own retail kill, reads them with
`telemetry TARGET encounter ID --ref PATH`). The files are `<slug>-<report code>-<fight id>.{json,txt,stage}` in `--out`, built by the
same code as `fetch` (the same schema, `spawns` included); nothing is written under `docs/reference/wcl/` unless `--out` is that directory or `--store` is given.

- `export --report CODE --fight ID --out DIR`: the encounter and difficulty come from the fight (a raid fight, or a whole Mythic+
  run: its `keystone` is stored, no window, and its `.stage` is the party that starts the key; a dungeon boss is `fetch`). A fight that is not a kill is refused unless `--allow-wipe`; with `--difficulty` given, a fight of another difficulty is refused.
- `export ENCOUNTER --ranked N --difficulty D (--out DIR | --store)`: the ranked kills of the first page of the `--rank-by`
  ranking (the order `spawns --kills` and `events --kills` read), written until N are. `--clean` skips a kill whose report holds a wipe of the
  encounter before it; `--default-size` skips a kill that is not of the difficulty's default size (25 for raid finder). Only
  fights of `--difficulty` count. One
  line per ranked kill passed over or written: rank, ranking, difficulty, report code, fight, duration, size, and `written` or `skipped, <reason>`.
  The reports' fight lists cost points; `--reserve`, `--wait` and `--offline` are the shared guard of `fetch`.

## Dungeon bosses

Warcraft Logs ranks a dungeon as a whole (one fight per Mythic+ run, `encounterID` 12825 for Den of Nalorakk) and holds
Mythic+ logs only, so a dungeon boss (`fetch 3208 --difficulty dungeon-mythic-plus`, 3208 = the DungeonEncounter id) is the stretch
of a ranked run's fight from the boss's first combat event to its death. The boss and dungeon names come from the client's DB2
(`--boss`, `--dungeon` name them without it); the dungeon's ranking encounter is found through `tools/lib/wcl.py`
(`dungeon_encounter`, `dungeon_runs`, `boss_window`, shared with `spawn-recon logs`). The run is a ranked one at the lowest key
level that has runs (`--keystone N` picks another; the rankings' `bracket` is the key level minus one). Every query of the
reference carries the window, so the tables, players and buffs are the boss's own; the `.json` holds `keystone`, `window_ms`
and `interrupt_runs`, the `.txt` header names them, and no `.stage` is written. `events ENCOUNTER --kills N` reads N such runs.
Other dungeon difficulties are refused.

## Healer mana

`resources ENCOUNTER` stores the mana of the reference kill's healers (or of `--player` labels) in the `.json` as
`player_resources`, keyed by the player's label: per player `samples` (`[seconds into the fight, mana]` of every cast, from
the `classResources` of `events(dataType: Casts, includeResources: true, sourceID)`), `max`, `spent` (the sum of the casts'
`cost`, which Warcraft Logs reports on most casts but not all), `energized` (the `Resources` events' `resourceChange` net of
`waste`, resource type 0 = mana) and `duration_s`. Two queries per healer (a paged cast query and a `Resources` query), about
5 points each; the response cache holds them, `--offline` reads the stored rows, `rebuild` keeps them for the same report and
fight. The printed and `--json` summary comes from `wcllib.mana_summary` (`tools/lib/wcl.py`), the same function
`telemetry TARGET encounter ID --ref --players` applies to our bot's mana rows: the first reading is the start, the minimum,
the end, the seconds under 20 % of the maximum (linear between readings), spent and gained per minute (gained = end - start +
spent: regeneration and energize together, so a healer capped at its maximum counts less than it regenerated) and a series in
10 s buckets. A reading is the mana at a cast, so a stretch with no cast is interpolated, not measured.

## Interrupts

Every stored reference has an `interrupts` section (`schema` 2): per enemy spell the cast bars begun (`begincast`), completed
(a later `cast` of the same spell by the same unit), interrupted (an `interrupt` event ends the bar: `extraAbilityGameID` is the
kicked spell, `abilityGameID` the kick), the interrupted fraction, the kick casts fired at the bars (a cast of a kick spell on the
caster while its bar is open, `KICK_SPELLS`), kicks per interrupted cast and the kick casts without an `interrupt` event within
600 ms; per kicker spec the interrupt count; and the fraction of all kick casts that did not land (`null` with a note when the log
holds no kick cast). A dungeon boss pools `--runs` ranked runs (default 5), since one run holds a few casts of a spell.
`rebuild` regenerates the section; an offline `rebuild` that lacks the interrupt responses keeps the stored one.

## `events`: abilities in a kill

`events ENCOUNTER --ability ID[,ID]` reads the events of those abilities (Warcraft Logs ability ids, any source and target:
casts, damage, buffs and debuffs) in the stored reference kill, or with `--kills N` in the first N kills of the encounter's
ranking (page 1, default order, the group size of the difficulty). Without `--difficulty` the encounter's one stored
reference gives it (an error names the choices when it has several). `--type cast,damage,applydebuff,...` keeps only those
event types.

Per kill a timeline (`--limit` rows, default 60; 0 = all): time from the pull, type, source, target, amount (the absorbed
part beside it), `x` and `y` when the event carries them, ability. A player is its spec (`Priest-Discipline#274`), never a
character name. Then per ability: the first event, events per type, the casts, the interval between casts (without casts,
between volleys; per source, then the median with min-max), targets per volley and amount per target hit. A volley is the
events of one source within one second of each other. With `--kills` a closing block gives the median over the kills.
`--json` prints every event and summary. One query per page of 10000 events, plus the report's actors and abilities, its
fights and its player details (all cached, and the stored kill's fights and details are already cached).

Example: `wcl-ref events 3470 --ability 1292034` (Possession Barrage) prints the 200 damage events of the two volleys of the
stored Nek'zali kill, 25 targets each, and the summary line `first 36.8 s ... interval 146.2 s ... targets per volley 25.0 ...
amount per target 229124`.

## `players`: a census of the ranked kills

`players ENCOUNTER` reads `playerDetails(includeCombatantInfo: true)` of the first `--kills N` ranked kills (default 10) and
prints per spec: players, item level, the primary stat and the secondary stats (median, min-max), and the talents: how many
loadouts differ, the share of the most common, and the talent entries (`TraitNodeEntry` ids with their spell names from DB2)
that are not in every loadout with the number of players holding each (`--entries`, default 30; 0 = all). `--spec
Class-Spec` (`Priest-Discipline`) ranks that spec instead (healer specs by healing) and counts its ranked player in each
kill. `--json` carries every number and each player's talent entries without the character name. The loadout is the entry
list; the client export string is `stage-library from-report`'s.

## `casts`: casts per minute over the ranked kills

`casts ENCOUNTER --ability ID[,ID] [--kills N] [--difficulty D] [--json]` reads, for the first `--kills N` ranked kills (default
10; the same kills as `events --kills`), one Warcraft Logs Casts table per ability (`table(dataType: Casts, abilityID: ...)`,
all abilities of a kill in one request). Per kill, per player (spec and actor id, `Druid-Restoration#28`, never a character
name) and ability it prints the table's cast count, the kill length and casts per minute. A closing block gives per ability
and spec the number of players, the kills they are in, and the median, min and max casts per minute. A player that never cast
the ability has no table entry and is not counted; pets are skipped. The cast count is the table's, not counted from events.

`events` reads the cast events of an ability correctly: its query pages through `nextPageTimestamp`, filters only on
`ability.id`, and returns every friendly source. In the stored Nek'zali kill `events 3470 --ability 8936 --type cast` gives 37
casts, which is the Casts table's 27 (Druid-Restoration#28) plus 10 (Druid-Restoration#136); the table's 27 is one druid, not
two. The `summary` line counts casts of all sources of the ability together, and the timeline prints only `--limit` rows (60).

## Damage by target per phase and enemy unit lifetimes

A stored reference (`schema` 4) carries `damage_done.phases` (per Warcraft Logs phase, from the fight's `phaseTransitions`: start and
end seconds, and the damage the friendlies dealt to each target entry, total and per second) and `adds` (per enemy NPC entry the
units: first damage taken, `death` event, lifetime, and the median lifetime of the units that died; a unit with no death is
`alive` and its lifetime runs to the end of the kill). `fetch` and `rebuild --online` query them (one table per phase, then the
fight's enemy damage-taken and death events; a `target.id` filter expression returns nothing for these, so every enemy event is
read); an offline rebuild lacking those responses keeps the stored fields. `telemetry ... --ref` sets them beside our pull.

## `spawns`: enemy NPCs per kill

Every stored reference has a `spawns` section (`schema` 3): per enemy NPC of the fight its creature `entry` (the fight's
`enemyNPCs` `gameID`), `name` and `kind` (from the report's NPC actors), `instance_count` (distinct units of the entry in the
fight) and `group_count`, `pet_owner`. A unit Warcraft Logs lists no actor for (an areatrigger, a spirit that is no creature,
a Latent Cultist of Nek'zali) has no row: its count cannot be read from the logs. A dungeon boss's window has no `spawns`
(the counts are the whole fight's). `rebuild` regenerates the section; an offline `rebuild` lacking the response keeps the stored
one. `telemetry TARGET encounter ID --ref` prints it as the Spawns table.

`spawns ENCOUNTER [--kills N]` (default 10) reads the same `enemyNPCs` of the first N ranked kills (the kills of `events --kills`)
and prints per entry the instances per kill and per minute of the kill (mean, min, max; a kill without the entry counts 0, since
kill lengths differ), the mean over the kills that hold it, the groups per kill, and each kill's counts. One query per kill
(about 1 point), cached.

## Cache and points

All Warcraft Logs access goes through `tools/lib/wcl.py`: responses are cached under
`$RUNTIME_ROOT/cache/warcraftlogs` (the sha256 of the query text), credentials are `WCL_ID`/`WCL_SECRET` in
`~/.config/wcl.env`, and a query stops when fewer than `--reserve` (40) points remain this hour. The files written before
that stay; rerun the command after the hourly reset and the cache resumes it. A kill costs about 2 points plus about 4 for
the `.stage`; the per-player data adds one Buffs table query and one events query per external buff the fight holds (about 2
points each; the Buffs table lists which externals exist, so a fight without one costs a single query).

The points guard is `GuardedWcl` in `tools/lib/wcl.py`, shared with `stage-library`: `--reserve N` stops, `--wait` sleeps to
the hourly reset. Every command prints the points it used. The cooldown lookup (`Cooldowns` in the same file) caches its
answers in `$RUNTIME_ROOT/cache/spell-cooldowns.json` together with the DB2 build (`data/BUILD` and the size and mtime of
`SpellCooldowns.db2` and `SpellName.db2`); data from another build discards the cache.

`rebuild` rewrites every stored `.json` and `.txt`, or those of the references named, from the cache alone (`--stage` also the `.stage`, from the
stage-library cache); it lists the references whose responses are missing and exits 2. `--online` queries what the cache
lacks (the stored report and fight, never a new kill) and prints the points spent.

## Tests

`tools/wcl-ref/tests/selftest.sh`: a fixture cache and a fake transport; no network, no DB2.
