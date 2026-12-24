---
name: wow-bot-staging
description: Stage a slice's bots - race, class, spec, level, talents, gear, bags, quest state, reputations, skills, position, route, party or raid - from one stage file in one call (`./stack.sh new --stage`, `./stack.sh stage`); build one from the stage library, a Warcraft Logs fight, or a saved live character (`observe <target> stage-save`). Use when developing new content or reconstructing a dungeon, raid or quest from an external reference (Warcraft Logs, guides, Wowhead, Zygor points), whenever a slice run or an Agent prompt needs named bots in a given state, before writing a `## Staging` block, and instead of sending `.bots` lines one by one; or to save a live character's state (`observe live stage-save`) for investigating a live problem with SQL and the C++.
---

### One file, one call

A run's bots come from a **stage file**, never from console lines sent and awaited one by one. The format,
the validation and the runner's rules are [`docs/bot-stage-files.md`](../../../docs/bot-stage-files.md).

```
include library/the-venomous-abyss/heroic/priest-holy.p50.stage

defaults
  level 90
  goal none

bot TankA human male deathknight blood
  talents CoPAAAAAAAAAAAAAAAAAAAAAAAAAAMzMzMjZG...
  gear
    head=,id=212011,bonus_id=6652/10356/1520,gem_id=213743
  at Dornogal

bot Aria,Bren dwarf female priest holy from priest_holy_p50

bot Cael nightelf male hunter beastmastery
  simc
    <a pasted /simc export>
  quest 79476 held 3/8 1/1

party TankA,Aria,Bren,Cael
```

1. Write `<name>.stage`, or start from one of the four sources below.
2. After writing or editing a stage file, run `tools/stage-library/stage-library check <file>` and read every
   finding: fix the file, or, for a bot staged wrongly on purpose (a dual wield or two-hander counter-test, a
   wrong-stat item), add `# intended: <reason>` to that line so the check prints it as acknowledged.
3. Stage it:
   - for a new slice, `./stack.sh new <slice> --stage <file>`: the first boot stages the set, and `new`
     returns when it is done;
   - for a running slice, `./stack.sh stage <slice> <file>`: it prints the per-bot summaries and every
     line that did not apply;
   - a stored Warcraft Logs reference's `.stage`: `--ref <encounter>[:<code>#<fight>]` in place of the file, on
     either command; several `--ref` stage one raid each, the same encounter repeated included (a shared bot name is respelled in
     the later copy); `--suffix X` does the same for a stage file. N pulls of one build are staged this way as
     concurrent copies (the `wow_slice` agent's parallel-party rule).
   - a raid or party that has to be inside its raid finder wing or LFG dungeon: `finder [<dungeonId>]` under its
     `raid`/`party` block enters it at once as the finder's own group, with no queue; several such blocks in one
     file enter together.
   - a raid or party in a normal, heroic or mythic instance: `instance <mapId> <difficulty>` under its
     `raid`/`party` block sets the group's difficulty and enters the map at its entrance.
   - a raid or party that starts past earlier bosses: `cleared <DungeonEncounter id>[,...]` under a block with
     `finder` or `instance` kills those bosses through their own scripts once the group is in the instance (it sets
     the boss state to done when no creature of the boss is loaded), places the group at the last one, and the
     bots' guided run starts after it.
   - a recording's camera: `camera <Name>` under the `party`/`raid` block puts that member on the slice client's game
     account; a take file builds on it (the `wow-client-recording` skill, `tools/take/take run`).

   A file with an error is refused whole, with every error and its line, before any bot is touched.
4. A non-zero exit lists each failed line with the console's reply. Fix the file and run it again: the run
   converges, so the bots that already match are left as they are.

### Four sources

- **The stage library** (`stage-library/`): one real logged character's loadout per raid, difficulty, class,
  spec and tier (`p25`, `p50`, `p90`, `top`). Use `include` the template, then `bot X <race> <class> from
  <template>`. Pick the tier the test needs: `p50` for a typical player, `p25` for a gear floor, `p90` or
  `top` for a well-geared one. `stage-library/README.md` lists the coverage.
- **A logged fight**: `tools/stage-library/stage-library from-report <code> --fight <id> --out <file>`
  gives every player of that fight as a bot with its exact gear and talents, plus the raid block.
- **A logged Mythic+ party**: `./stack.sh stage <slice> --ref run:<raider.io run>` (also on `new`) stages the run's
  five players as logged: race, talents, items with enchants and gems, runes, consumables, party.
  `tools/stage-library/stage-library verify <slice> <file>` compares the staged bots with the file and the log's stat
  sheet; it exits 1 when one differs.
- **A live character**: `tools/observe/observe live stage-save <file> <bot>` saves a bot's whole state
  (position, route step, quest log, gear, bags, reputations, skills, the stop reason in the header) to
  `$RUNTIME_ROOT/stage-saves/live/`. The saved file is the character's state for investigating a live problem
  with SQL and the C++, without a slice. A player character is saved only with `--as <NewBotName>`. Keep and edit saved files as the
  starting state of later runs.

### Boss and dungeon encounters: stage and measure against the reference kill

- `tools/wcl-ref/wcl-ref show <encounter>` finds the stored reference kill (`list <encounter>` shows every stored one,
  `--ref <code>#<fight>` picks one); when none is stored,
  `tools/wcl-ref/wcl-ref fetch <encounter> --difficulty raid-finder` (or raid-normal, raid-heroic, raid-mythic,
  dungeon-normal, dungeon-heroic, dungeon-mythic, dungeon-mythic-plus; a bare normal, heroic or mythic is refused) picks the first ranked kill with no earlier wipe and writes
  `docs/reference/wcl/<encounter>-<difficulty>-<slug>.json`, `.txt` and `.stage`. It stops at the hourly points
  reserve; a rerun resumes from the cache.
- A slice that develops an encounter stages that `.stage`: the kill's own raid or party, every player's spec, gear
  and talents. Before measuring, the run checks the staged bots' item levels and stats (`.bots stats`) against the
  reference players.
- Measure each pull with `tools/telemetry/telemetry <slice> encounter <N> --ref`: kill time against the band
  (reference to reference + 25%), raid totals, per role, per spec, cooldowns per spec, damage taken by ability,
  damage done by target, boss casts. `--json` carries the same.
- A reference's `.stage` carries its encounter's `finder` or `instance` line and the `cleared` line for the bosses
  before it (`wcl-ref`, `stage-library from-report`).
- Commit new `docs/reference/wcl/` files with the item.

### Rules

- **The stage file is the run's bot setup.** The Agent prompt's `## Staging` block names the file (its
  path, or its contents) beside the other GM lines the run may use. The slice guard checks the escape lines
  of the file and of every file it includes, like console lines.
- **Exact items come from a SimulationCraft profile, a library template or a save**; a party that only
  needs to be geared for its content uses `gear provision <role> <context>`.
- **A staged group enters its dungeon finder dungeon with `finder`, any other difficulty with `instance`**, never
  by waiting on the raid finder queue, staggering raids, or teleporting into the instance: the group the stage
  forms is what the run driver, the difficulty and loot read. A block without either queues through its leader
  only when the test is the queue itself.
- **A run starts where its test starts.** An item that develops, debugs or traces one boss stages its group at
  that boss: `cleared` names every earlier boss the instance needs done. An item that develops a wing, a route or
  the trash between bosses stages from the instance's entrance, or with `cleared` up to the boss before the
  stretch under test.
- **Talents are the Blizzard loadout export string**: from a template, a save, `bot_talent_build`, or the
  in-game export.
- **Quest state, spells and skills restore a starting state**: never a stand-in for the quest or spell the
  test exercises.
- **Keep a run's stage file with its evidence** (`docs/evidence/i<N>/` on the slice branch), so a re-run
  stages the same set. Saved files that can hold player data stay in `$RUNTIME_ROOT/stage-saves`.
- **A staged set is a GM-staged test**: it shows that one mechanic works. A claim that bots reach a state
  on their own needs an organic run (the `wow_slice` agent's staging rule).
