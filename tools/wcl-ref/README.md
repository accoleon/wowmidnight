# wcl-ref

The retail reference kill of any dungeon or raid encounter, stored in the repo under `docs/reference/wcl/`, so a bot pull
is compared with it (`telemetry TARGET encounter ID --ref`) and a slice is staged to match it, with no hand query.

```
tools/wcl-ref/wcl-ref fetch ENCOUNTER --difficulty D [--size N] [--slug S] [--no-stage] [--offline] [--replace]
tools/wcl-ref/wcl-ref rebuild [--stage] [--online]
tools/wcl-ref/wcl-ref show ENCOUNTER [--difficulty D]
```

`D` is `raid finder`, `normal`, `heroic`, `mythic` (a raid) or `dungeon normal`, `dungeon heroic`, `dungeon mythic`,
`dungeon mythic+`. The size defaults to 25 (raid finder, normal, heroic), 20 (mythic) and 5 (a dungeon). The difficulty
maps to Warcraft Logs' `fight.difficulty` and the game's DifficultyID as `telemetry --wcl` does (raid finder 1/17, normal
3/14, heroic 4/15, mythic 5/16; dungeon normal 1/1, heroic 2/2, mythic 10/23, mythic+ 10/8).

## What `fetch` writes

`docs/reference/wcl/<encounter>-<difficulty token>-<slug>.{json,txt,stage}`, for example
`3470-raid-finder-nekzali.json`. The token is the difficulty with `-` for spaces and `-plus` for `+`. A stored file of
the same encounter and difficulty keeps its stem, and `fetch` refuses to replace it unless `--replace` is given
(`rebuild --online` re-downloads the stored report and fight instead).

- **The kill**: the first ranked kill of the size on the first page of `characterRankings(difficulty, metric: dps)`
  (default order) whose report holds no wipe of the encounter before the kill.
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

## Cache and points

All Warcraft Logs access goes through `tools/lib/wcl.py`: responses are cached under
`$RUNTIME_ROOT/cache/warcraftlogs` (the sha256 of the query text), credentials are `WCL_ID`/`WCL_SECRET` in
`~/.config/wcl.env`, and a query stops when fewer than `--reserve` (40) points remain this hour. The files written before
that stay; rerun the command after the hourly reset and the cache resumes it. A kill costs about 2 points plus about 4 for
the `.stage`; the per-player data adds one Buffs table query and one events query per external buff the fight holds (about 2
points each; the Buffs table lists which externals exist, so a fight without one costs a single query).

An earlier fetcher cached its responses under `$RUNTIME_ROOT/cache/wcl`, keyed by the sha256 of `[query, variables]`.
A query that fetcher asked is answered from there when the new cache lacks it and is stored under the new key
(`--legacy-cache DIR` names another directory), so nothing it fetched is queried again.

`rebuild` rewrites every stored `.json` and `.txt` from the cache alone (`--stage` also the `.stage`, from the
stage-library cache); it lists the references whose responses are missing and exits 2. `--online` queries what the cache
lacks (the stored report and fight, never a new kill) and prints the points spent.

## Tests

`tools/wcl-ref/tests/selftest.sh`: a fixture cache and a fake transport; no network, no DB2.
