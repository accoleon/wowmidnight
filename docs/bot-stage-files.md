# Bot stage files

A stage file (`<name>.stage`, UTF-8) describes the end state of a set of bots: who they are, their talents,
gear, bags, quest state, reputations, skills, position, route and goal, and the party or raid they form. The
worldserver parses and validates the whole file, then converges every bot to it asynchronously, one lane per
bot. Running the same file again gives the same set. The reverse, `.bots stage save`, writes a character's
state as a stage file.

## Lexical

- `#` to the end of a line is a comment; SimulationCraft's own `# ...` bag-item lines inside a `simc` block
  are comments too. Blank lines are ignored; a line may end in CRLF.
- A block starts at column 0. Its properties are the following lines indented by any whitespace. A `simc`,
  `gear` or `bags` property opens a nested block: the lines indented deeper than it.
- Keywords and race, class, spec, gender and slot words are case-insensitive. A race, class or spec name
  matches its DB2 name (ChrRaces, ChrClasses, ChrSpecialization) with spaces, hyphens, underscores and
  apostrophes removed: `NightElf`, `night-elf`, `deathknight`, `BeastMastery`.

## Blocks

```
include <path>                   # another stage file, relative to Bot.Stage.Dir (library/... for the library)

defaults                         # properties every bot gets unless it sets its own
  <property>...

template <TemplateName>          # a named property set; not a bot
  <property>...

bot <Name>[,<Name>...] [<word>...] [from <TemplateName>]
  <property>...

bots <count> [<word>...] [from <TemplateName>]   # <count> bots with generated names
  <property>...

party <Leader>,<Name>,...        # 2-5 bots; formed once every named bot is ready
raid  <Leader>,<Name>,...        # 2-40 bots; converted to a raid, then the rest invited
  finder [<dungeonId>]           # optional: the formed group enters that finder dungeon at once
  instance <mapId> <normal|heroic|mythic|DifficultyID>   # optional, not with finder: the group enters that map
  cleared <DungeonEncounter id>[,...]   # optional, with finder or instance: those bosses are already dead
  camera <Name> [self|manual]           # optional: that member is the slice client's character
  worldstate <id> <value>        # optional, with instance or cleared: a per-map world state on the group's instance
```

- **include** merges the other file's blocks as if written at that point. Includes nest; an absolute path,
  `..` or `\` is refused, and a cycle, a missing file or a template or bot defined twice across files is an
  error that names both places.
- **Header words** (`bot`/`bots` line) are resolved by vocabulary, in any order: a race, a gender
  (`male`/`female`), `alliance` or `horde` (the faction of a race that has both; without it the race's
  default form is used and `check` warns), a class, a spec of that class, and a number (the level).
  `bot TankA Human Male DeathKnight Blood 90`.
- **A name list** (`bot Aria,Bren,Cael from Healer`, spaces after the commas allowed) stamps the block once
  per name. Names follow the game's character-name rules.
- **Generated names** (`bots <count>`) are the same for the same file, block line and index. A generated
  name is never one a player character holds; an existing bot of that name, race and class is reused.
- **Precedence**, lowest first: `defaults`, the template, the `simc` block, the header words, the bot's own
  property lines. A quest named on two layers takes the higher layer's state; escape lines add up in layer
  order.
- **finder** (the one property of a `party` or `raid` block): once the group is formed, it enters the dungeon
  finder's dungeon `<dungeonId>` at once, as the finder's own LFG group with every member accepted
  (`LFGMgr::MakeGroupFromPremade`, completed by `UpdateProposal` and `MakeNewGroup`), with no queue, settle
  time or proposal wait. A raid enters a raid finder wing that takes its member count; a party enters an LFG
  dungeon (not a random one) or a raid finder wing. Without an id it takes the first `Bot.Raid.DungeonId` wing
  that takes the raid's size, or the first `Bot.Dungeon.DungeonId` for a party. Each member's role is its
  spec's, and the roles must fit the dungeon's tank, healer and damage counts. A refusal (the size, the roles,
  a lock, a member not in the world) fails the block's line with its reason; an id that is not such a dungeon,
  or a member list the dungeon cannot take, refuses the file. A `Group.finder.instant` row records the result,
  the dungeon, the members and `ms`. Without `finder`, a staged raid with `goal raiding` queues through its
  leader after the stage ends (`BotLfgMgr::QueuePremadeRaids`). A `raid`/`party` block with `finder` sets
  `goal none` on each member whose bot block has no `goal` line, so a staged finder bot never follows the
  default questing route - not before the finder entry, not after the run ends or a restart tears it down; a
  member's own `goal` line wins. The stage counts one extra line per such member.
- **instance** `<mapId> <normal|heroic|mythic|DifficultyID>` (a `party` or `raid` block): the entry for content the
  dungeon finder does not offer (normal, heroic and mythic raids; mythic dungeons). Once the group is formed it
  sets the group's difficulty and enters the map at its entrance. A raid map takes difficulty 14 (`normal`), 15
  (`heroic`) or 16 (`mythic`), a dungeon map 1, 2 or 23. A refusal fails the file: a map that is not a raid or a
  dungeon, a difficulty the map does not have, a dungeon map with more than 5 members, `instance` given twice, or
  `instance` together with `finder`.
- **camera** `<Name> [self|manual]` (a `party` or `raid` block; one per file): the member is created on, or moved
  to, the client's game account (`Bot.Stage.CameraAccount`) before its first login, and its deserter and dungeon
  cooldown auras are cleared before the group forms; a `finder` group's line ends once the camera stands on the
  instance map. The client's login on that account logs the bot out inside the instance and takes the character
  with its group seat; with `self` (the default) the runner turns `.bots self on` on 5 s after it is in the world.
  A client logged in on the account fails the line; another bot on the account is logged out. A `party` of one is
  valid when its member is the camera and the block has no `finder`, `instance`, `cleared` or `worldstate` line:
  the client then queues it (`.bots lfg join`).
- **cleared** `<DungeonEncounter id>[,<id>...]` (with `finder` or `instance` in the same block): the bosses the
  group has already killed. Once the group is in the instance, each listed boss is killed through its own script
  (`Unit::Kill` on its creatures, so its death handler, boss state and follow-up spawns run); a boss with no loaded
  creature gets its boss state set to done and its creatures despawned. After the listed bosses die, `cleared` also
  kills every hostile creature outside an encounter, and the creatures in its formation or linked respawn. That covers
  creatures within the run's pull range plus the group's gather radius of the navmesh path from the group's respawn
  point (the dungeon entrance), through the cleared bosses, to the next boss. It also covers those within the boss
  room clear range of that boss. The next boss is the guide's next Kill order; with no guide, it is the one open boss.
  The group stands on that order's last path waypoint, outside the encounter's aggro reach, and its guided run starts
  at that order. Encounter creatures, unlisted bosses and the next boss's encounter are never killed. When no next
  boss can be picked, the group stands at the last cleared boss. Each boss reports whether it was killed or its state
  was set. A refusal fails the file: an id that is
  not a DungeonEncounter row, an encounter of another map than the block's, an id listed twice, `cleared` given
  twice, or `cleared` without `finder` or `instance`. A staged group that `finder` or `instance` entered is
  exempt from the all-bot teardown until its run ends.
- **worldstate** `<id> <value>` - with `instance` or `cleared`, sets that per-map world state (a `world_state` row
  with MapIDs, e.g. Fury of the Dead 31740 on map 3004) on the group's instance map when the group is placed, before
  the entry quests; a realm-wide state (no MapIDs) is refused. The reply carries `worldstate <id> = <value>`.
- `pulls_done <n>`: the pulls of the group's keystone route up to number n are dead once the key's clock runs.
  `used <spawn id> ...`: with `pulls_done`, creature spawns the group has clicked by then, such as a gate's
  offerings.
- **finder_role** `tank|healer|dps`: the role the bot queues as in the dungeon finder, apart from its
  specialization (a Blood Death Knight in a damage seat). Allowed on a bot, in `defaults` and in templates; a role
  none of the class's specializations fills is refused. The finder's role check, a `finder` entry and the raid
  queue seat the bot in that role, and the run treats it as that role (tank choice, taunts, heal targets); the bot
  keeps its spec, talents, gear and rotation. The role holds until the bot is staged again; restaging without the
  line clears it. `stage-library from-report` and `wcl-ref` write it on the players a reference's spec roles put
  past the dungeon's seats (an extra tank: no taunt, then fewest casts; an extra healer: least healing done), with
  the evidence in a `#` comment, and `telemetry encounter --ref` reports those players apart as off-role.

## Properties

| property | end state |
|---|---|
| `level <n>` | the bot is exactly level n (up or down) |
| `spec <name>` | the active specialization |
| `talents <export string>` | the Blizzard talent loadout export string, decoded against the spec's tree; the bot's talents are exactly that loadout (ranks the level cannot buy are reported) |
| `gear provision [tank\|healer\|dps] [normal\|heroic\|mythic\|mplus <n>\|raid]` | `BotGearMgr::ProvisionOnCommand`'s set |
| `gear` + nested SimulationCraft slot lines | the equipped set is exactly the listed slots; unlisted equipment slots are emptied, bags are untouched. The set is pinned: the automatic gear pass leaves it alone, across restarts, until `.bots delete` or an operator's `.bots gear <bot> provision` |
| `simc` + a pasted `/simc` export | its `level`, `race`, `spec`, `talents` and slot lines; a profile with no slot lines sets no gear; other keys are ignored |
| `bags` + nested lines `<bag>.<slot>=,id=<item>[,count=<n>][,bonus_id=a/b][,enchant_id=n][,gem_id=a/b]` | bag 0 is the backpack (slots from `INVENTORY_SLOT_ITEM_START`), bags 1-4 the equipped bags, the containers themselves `bag1=,id=<item>` ... `bag4=`; the carried items are exactly the listed ones (bank untouched) |
| `money <copper>` | the money |
| `reputation <factionId> <standing>` | the faction's standing value, one line per faction |
| `currency <currencyId> <amount>` | the currency amount, one line per currency |
| `skill <skillLineId> <value>/<max>` | a profession or secondary skill at that value and maximum |
| `runes <spellId>... \| none` | the Omnium Folio rune passives the bot carries, exactly, one per Folio tier in tier order (Core, tier 2, Lingering, stat, capstone); `none` carries no rune. A bot with no `runes` line takes its spec's default build (`Bot.OmniumFolio.DefaultBuild`). `stage-library from-report` writes the line from the rune events each logged player is the source of |
| `spells <spellId>...` | learned spells a restore does not get back on its own (trainer, recipe, riding, quest-reward spells); never a stand-in for the spell a test exercises |
| `quests rewarded <id>...` | each quest is rewarded |
| `quest <id> held [<n>/<max> ...]` | the quest is in the log, its objectives at the given counts in objective order (`StorageIndex`); no counts = just accepted |
| `quest <id> complete` | the quest is in the log with every objective complete |
| `route "<guide key>" step <n>` | the bot's guide route and step (`.bots guide stage`'s staging) |
| `chromietime <timeline\|off>` | the Chromie Time era |
| `at <game_tele name>` / `at <map> <x> <y> <z> [<o>]` / `at quest <id>` / `at creature <entry>` | the bot's position |
| `goal <goal>` | `.bots goal`'s goal |
| `.bots <verb> ...` | an escape line: the console command, in this bot's lane, after the bot's state is applied, in file order |

Quests, reputations, currencies, skills and spells the file does not name are left as they are.

### SimulationCraft slot lines

`<slot>=[<name>],id=<itemId>[,bonus_id=a/b/c][,enchant_id=n][,gem_id=a/b][,crafted_stats=a/b][,crafting_quality=n][,context=n]`

Slots: `head neck shoulder back chest shirt tabard wrist hands waist legs feet finger1 finger2 trinket1
trinket2 main_hand off_hand`. Unknown keys on a slot line are warnings.

A crafted item whose log entry holds no type-25 bonus row stages with `crafted_stats=<a>/<b>` (ITEM_MOD ids 32 crit,
36 haste, 40 versatility, 49 mastery) taken from the logged stat sheet; `stage-library from-report` writes it with a
`# crafted-stats-unlogged` comment.

## Validation (before any bot is touched)

Every name and id is resolved and checked: race, class, spec, gender and faction word; the spec belongs to
the class and the race can be that class; the level is a number in range; item ids, bonus lists, enchants
(the enchant's item class and slot) and gems (against the item's sockets with its bonus lists); the item
fits its slot, the class's armor type and weapon proficiency, two-handers and off-hand weapons (dual wield,
Titan's Grip); unique-equipped items and equip limit categories; quest ids and objective indexes;
game_tele names, map coordinates, Chromie Time timelines, `gear provision` arguments, factions, currencies,
skill lines, spells and guide steps; templates and includes; the talent string decodes for the spec; a
party or raid has no member twice, no bot in two groups and one faction, and takes no property but
`finder`, `instance`, `cleared`, `worldstate` and `camera`. A bot name held by a player
character is a warning, and its run line fails without touching the character. Any error refuses the whole
file, listing every error with its file and line; `.bots stage check <file>` runs this pass alone and lists
the bots it would stage.

## Execution

Per bot, in this order: create (or reuse a roster bot of the same race and class) as a `staged` bot -> login
-> level -> spec -> talents (waits until applied) -> gear -> bags, money, reputations, currencies, skills,
spells -> quests -> Chromie Time -> position (waits until the teleport ends) -> goal and route -> escape
lines. A bot's `goal` and `route` lines run as one action, the goal first, with no bot update between them, so
the bot selects no guide of its own before its route is staged. A lane holds its bot at goal None from the create or reuse until the lane's last line has run; a lane
without a `goal` line then gets back the goal the bot had before the hold. A goal other than questing
releases a unit the bot possesses for a quest's pet actions. Bots run concurrently; a line that needs an online bot waits until it is in world and able to take
it (login, teleport, combat, stun, a cast that locks equipping), at most `Bot.Stage.WaitTimeout`. A
`party`/`raid` block runs once every bot it names has finished. A failed line is reported and the run goes
on; a failed create skips that bot's other lines. Creating a bot never blocks the world thread: its game
account and character row are written asynchronously, one account allocation at a time.

## Running a stage file

| how | command |
|---|---|
| a new slice | `./stack.sh new <slice> --stage <path> [--suffix X]`: returns once the set is staged, with the summary and the time from `new`; exit 1 when a line failed, was refused or timed out |
| a running slice | `./stack.sh stage <slice> <path> [--timeout S] [--suffix X]`: exit 0 only when no line failed, was refused or timed out |
| a stored reference | `./stack.sh stage <slice> --ref <encounter>[@<difficulty>][:<code>#<fight>]` (repeatable) and `./stack.sh new <slice> --ref ...`: the `.stage` of a stored Warcraft Logs reference (`tools/wcl-ref/wcl-ref list`), the encounter's default without `:code#fight`; several `--ref` stage one raid each from one composed file (`stage-library compose`), a bot name two of them share respelled in the later one |
| validate only | `.bots stage check <file>` |
| on demand, by hand | `.bots stage <file>` (returns at once); `.bots stage status` for progress |
| at worldserver start | `Bot.Stage.File = "<file>"` in `bots.conf`: the first boot per characters database runs it; a later boot skips it while its name and content hash match a `bot_stage_startup` row; a changed file, or a run cut off before `done:`, runs again |

Files are read from `Bot.Stage.Dir` (`/stage`; a slice mounts `stacks/active/<slice>/stage` there, and
`stack.sh stage` copies the root repo's `stage-library/` to its `library/`). A file argument is a bare
name. One run at a time. `--suffix X` appends X (letters) to every bot name in the file (a name is cut so base and suffix
stay within 12 characters) and stages `<stem>-X.stage`, so a fresh roster needs no rename script.

`stage-library from-report` writes a `.bots give <bot> <flask item> 1` escape line in the block of each player that had a flask aura at the pull (bots use a carried flask before a pull).

A file written by `stage-library from-report` carries comments the stage parser ignores: `# reference: <file>.json` (the stored
reference kill the file was written from) and, above each `bot` line, `# reference-player: <label>` (the label of that bot's
player in the reference); `telemetry TARGET encounter N --ref --players` pairs the bots with the reference players by them.

## Results

- `/logs/stage/<file>.out`: one line per action as it finishes,
  `L<line> <ok|fail|refused|timeout|exists> <ms> <bot> <action> | <reply>` (`L<file>:<line>` for a line from
  an included file); then one summary line per bot, e.g.
  `TankA: created, Alliance, level 90, Blood, talents 82/82, gear 16/16 ilvl 678, at Dornogal, goal none`;
  then the done line.
- `Bots.log` ends the run with
  `Stage '<file>' done: <n> lines, <ok> ok, <fail> failed, <refused> refused, <timeout> timed out, <ms> ms`
  and the runner's longest world update.

## Checking a stage file

`tools/stage-library/stage-library check [<file-or-dir>...]` (default `stage-library/`) reads stage files as the
runner does (`include`, `defaults`, `template`, header words, a `gear` block, a `simc` block, `.bots give ... <slot>`
lines) and reports, one line per finding as `file:line: bot: kind: detail`, what looks wrong for the bot's spec:

- `main-stat`: gear whose main stat is not the spec's (agility, strength or intellect);
- `weapon`: an item the class cannot use, an off hand or second weapon behind a two-hander, a second one-hander for
  a spec that cannot dual wield;
- `role`: the spec's role against the bot's `gear provision` role, `goal` and `party`/`raid` seat;
- `loadout`: for `p50`, `p90` and `top` library templates and raid stages, an empty slot, fewer than 4 pieces of
  the spec's class set, an item far below the loadout's item level;
- `unknown-id`: an item, bonus list, enchant, gem or spell the DB2 files lack.

The check is a report: the exit status is 0 with findings (`--strict` exits 1 when one is not acknowledged;
`--fail-on parse,unknown-id` exits 1 when one of those kinds is not acknowledged: `./stack.sh stage` and `new --stage` run
it before anything is staged). A
deliberate oddity (a counter-test of dual wield, a two-hander with an off hand, a wrong-stat item) carries
`# intended: <reason>` at the end of its line, or on the `bot` header line for all of that bot's findings; the stage
parser ignores everything after `#`, and the check prints the finding as `acknowledged: <reason>`.

## The stage library

`stage-library/<raid>/<difficulty>/<class>-<spec>.<tier>.stage` holds one `template` each
(`<class>_<spec>_<tier>`, e.g. `deathknight_blood_p50`): `spec`, `talents` and a `gear` block. A template is
the whole loadout of one real logged character: the one nearest the tier's item-level percentile (`p25`,
`p50`, `p90`) of that spec at that difficulty, or (`top`) the best-ranked character of that spec. The header
holds the sample size, the percentiles and the source report and fight; no player name.
`stage-library/README.md` lists the coverage.

```
include library/the-venomous-abyss/heroic/deathknight-blood.p50.stage
bot TankA human male deathknight blood 90 from deathknight_blood_p50
```

`tools/stage-library/stage-library` writes stage files from Warcraft Logs: `from-report <code> --fight <id>`
turns one logged fight into a stage file (every player a bot with a generated name, its spec, talents and
exact gear, and a `raid` or `party` block); `build --zone <id>` rebuilds the library.

## Saving a character

`.bots stage save <file> <char>[,<char>...] [as <Name>[,<Name>...]]` writes the characters' state as a stage
file: identity, level, spec and faction, the talent loadout as an export string, gear, bags, money, position,
the quest log (rewarded, and held with objective counts), route and step, goal, Chromie Time, reputations,
currencies, skills and learned spells. Characters saved together that share a group get a `party`/`raid`
block.

- It runs on any stack, live included: it reads the character and writes `<LogsDir>/stage/saved/<file>`,
  never the database. An online character is read from memory; an offline one (a stopped bot) from its saved
  rows, after its own logout save has committed.
- A bot keeps its name unless `as` gives one; a player character is saved only `as` a new bot name, and
  staging the file never touches the original.
- The header names the stack, the time (UTC) and each character as `# <name> guid <n> ...`, with the bot's
  stop reason and route.
- The command replies `Stage save '<file>' started: <n> characters`; Bots.log gets
  `Stage save '<file>': <n> characters, <m> lines -> <path>` once the file is complete, or
  `Stage save '<file>' failed: <reason>`.
- `tools/observe/observe <target> stage-save <file> <char>[,...] [--as <Name>[,...]]` sends it, waits for that
  line, copies the file to `$RUNTIME_ROOT/stage-saves/<target>/<stamp>-<file>` (outside git: it can hold player
  data) and prints the `./stack.sh stage` command; `observe <target> stage-saves` lists them.

Staging a saved file and saving the copy again gives the same file, except the header and the name.

## What a stage file may stage

A stage file is GM setup under the same rules as a console line: the `<engine>` block of
`.claude/agents/wow_slice.md`. The slice guard reads a file passed to `stack.sh stage`/`--stage` and every
file it includes, and refuses a non-`.bots` escape line or a `.bots aura` / `.bots set ... unaura` line that
the task's `## Staging` block does not list.
