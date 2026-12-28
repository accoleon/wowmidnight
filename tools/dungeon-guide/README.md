# dungeon-guide: native dungeon guides

`compile_dungeon_guide.py` compiles the committed `dungeon_guides/*.guide` files (one per dungeon or raid) into one
characters-DB migration, the way `contrib/bots/rotation-dsl/compile_dsl.py` (in the framework tree) compiles `contrib/bots/rotations/`. A dungeon with
a file here is walked from the file; `tools/guide-compiler/compile_guides.py` skips the Zygor guide of its
instance map (no `bot_guide_step`, `bot_dungeon_guide`, `bot_guide_step_path` or `bot_instance_route` row for it)
and prints the skipped guide in its summary.

```sh
tools/dungeon-guide/compile_dungeon_guide.py                       # report only, writes nothing
tools/dungeon-guide/compile_dungeon_guide.py --check --out F.sql   # diff against the written file
tools/dungeon-guide/compile_dungeon_guide.py --write --out <slice tree>/sql/updates/characters/<file>
tools/dungeon-guide/compile_dungeon_guide.py --offline             # grammar only: no world DB, DB2 or mmaps (tests)
tools/dungeon-guide/compile_dungeon_guide.py --encounters --write --out <slice tree>/sql/updates/characters/<file>
```

`<file>` is the file that owns the guide's rows (`tools/sql-migration/wow-sql-migration owner --db characters`), or
the path `wow-sql-migration subject <subject> --db characters` prints for a new one. `--db` is the world DB's mysql
command prefix (default: tc-probe's), `--dbc` the client DB2 directory and `--mmaps` the navmesh directory (both
default to `data/`, found through git from a worktree). `--offline` never writes: its SQL has no
`bot_instance_route` rows.

## The source format

Line based; a line starting with `#` is a comment; ` | text` ends a line with a label or comment.

```
dungeon Den of Nalorakk            # the guide key and the dungeon's name
map 2825                           # the instance map
floor 1 2514                       # floor number and its UiMap (repeat per floor)
faction Both                       # optional: Both (default) | Alliance | Horde
levels 88 90                       # optional: bot_dungeon_guide.level_min / level_max
tip - text                         # before the first step: an intro tip with no role

use gameobject 616377 gossip 40087 0 from X Y Z to X Y Z radius 6 | comment
gate 241812 28803 6                # boss entry, world state id, value (done when the state reads >= value)
with creature 244941 | comment     # an entry the party uses for the gate (gameobject|creature [gossip M O])
boon 241812 creature 257419 aura 1271545 [refresh S] [form SPELL] | comment   # an object used for a party aura
kill_first 245567 [ENTRY...] | comment   # trash the damage dealers switch to while it fights the party
focus 241869 [ENTRY...] | comment        # the creature of a pack the damage dealers stay on until it is dead
carry_kill 241812 241809 [ENTRY...] | comment   # the kill order of the creatures carried into the boss's pull
reflect [kicked] 1241214 [SPELL...] | comment   # enemy spells a Spell Reflection turns back or deflects
stand chain CHAIN party X Y Z [tag SPAWN,...] | comment   # the members wait at the place, the tank brings the gather there
stand chain CHAIN tank [X Y Z] | comment   # the party goes with the tank to its last pack, or to the place
named_route ID NAME tank SPECIALIZATION [seconds N] | comment   # another Mythic Keystone route of the dungeon; stands above the lines that name it
named_route ID NAME given | comment   # a route only a party that was given it by name follows
phase keystone[/NAME] gather CHAIN|pulls N[,N...] "name" [tank X Y Z] | comment   # a gather of the route (below)
phase keystone[/NAME] boss ENTRY "name" [on cast|aura SPELL | on health PCT]   # a boss of the route, or a phase of its fight
phase keystone[/NAME] way "name"       # what lies between the phase before and the next
lust route [NAME/]7 | comment             # a Mythic Keystone route pull the party casts its Bloodlust on
walk X Y Z UIMAP | label           # a point walked before the next kill (z is for the checks only)
kill 241812 X Y UIMAP [radius R] | boss name
pull CHAIN [of NAME] spawn S[,S...] | label  # the creature spawns (creature.guid) one chained pull gathers; chain ids and spawns are unique per map
route keystone/NAME PULL spawn S[,S...] [into BOSS [keys MIN[-MAX]]] | label   # a pull of a named route
passage keystone/NAME ID before PULL spawn S[,S...] way X Y Z jump X Y Z by walk | comment   # creatures passed unfought (below)
tip ROLE text                      # ROLE = EVERYONE | TANK | HEALER | DAMAGE, or `-` for none
```

`phase` lines name the phases of a route in its order. `--phase` compiles them into `bot_dungeon_phase`, from which the server knows the phase
its party is in; offline tools read the lines themselves (`mplus-compare`). A gather is one chain (`pull CHAIN of NAME`), or `pulls N,...` for route pulls no `pull` line holds; its creatures are the
spawns of that chain which the route's pulls hold. Its stand point is where the tank stops and fights: `tank X Y Z` on the line, else
the place of the chain's `stand` line. The `stand` line says where the server's tank goes; the phase line's own point only says where the
stand is, so a point the tank is not sent to stands on the phase line. A boss's own line comes before the phases of its fight, each begun by a server event: a cast, an aura or a health
share. A route with `phase` lines fails the check when a chain that holds creatures of the route is named by none, a gather has no
stand point, or a gather names no pull of the route. `<guide>.spawns.tsv` beside a guide holds the entry and place (`guid entry x y z`)
of the spawns its phases mark, for the tools that read a log without a world database.

A `boon` names the kill step it belongs to (its boss entry, like `gate`). While that step is current and the party is
out of combat, a living member without the aura (or, with `refresh`, holding it under S seconds) sends the puller to
the nearest spawn of the entry that still has its spellclick flag (a gameobject: selectable). The member nearest it
that meets the creature's spellclick conditions uses it; when none does, the nearest member that knows the `form`
spell walks to it, casts the spell on itself and then uses it. The step goes on once every member has the aura or no
usable spawn or able member is left. Table `bot_dungeon_boon`; `BotDungeonMgr::BoonEval` / `BoonAct`.

A `kill_first` line lists creature entries the damage dealers kill before the rest of a fight, in priority order across
the lines (an entry once per guide). While one of them lives and fights the party (in combat with a member, or summoned
by one, as a prison is) and no encounter policy of the guide is engaged, the instance controller's target lane
(`BotAI::PlanTargetOrders`, `BotTargetPlan::Plan`) orders every damage dealer onto the first one (lowest priority, then
the one summoned first); the tank is ordered onto it only while it tanks nothing else, and the healers are not ordered.
Table `bot_dungeon_kill_first`, loaded by `BotInstanceController::LoadKillFirst`.

A `reflect` line lists enemy spells a warrior's Spell Reflection turns back at the caster or deflects. In a dungeon with `reflect` lines the
rotation gate `reflectable(N)` holds for these spells alone, and the party leaves a cast of one aimed at a warrior whose Spell Reflection is
ready to finish. `reflect kicked` is a spell that is still interrupted, because it goes on to other members. Table `bot_dungeon_reflect`,
loaded by `BotInstanceController::LoadReflect`.

A `focus` line lists creature entries the damage dealers of a running Mythic Keystone stay on until they are dead, the first by its place across the
lines (an entry once per guide, none that is a `kill_first` one). From the moment such a creature stands in the stack on the tank the target lane makes
it the party's priority enemy (`BotPriorityEnemy::Pick`): after the `kill_first` creatures, an enemy whose death ends the hazard and a costly
summoner, before every other choice by cost. The tank keeps its threat rules. Which entries: `mplus-compare targets --more-refs`. Table
`bot_dungeon_focus`, loaded by `BotInstanceController::LoadFocus`.

`named_route` adds a Mythic Keystone route beside the guide's own. ID starts at 1; NAME is lower-case letters, digits and
hyphens, at most 32 characters, not `default` or `auto`; SPECIALIZATION is a tank's ChrSpecialization id (66, 73, 104, 250,
268, 581). `given` in place of `tank SPECIALIZATION` makes a route no party follows by itself (`tank_spec` 0): a stage file's
`keystone_route NAME` gives it, and a party without one keeps the route it had. The ID and name are each used once per guide, and the route has at least one `route keystone/NAME` line. Chain ids
are unique across all routes. Several routes for one specialization each carry `seconds N`, the projected time of the key on
that route. A party follows the route it was given, else the one of its tank's specialization with the fewest seconds whose
passages it can open, else the guide's own. A passage past creatures of none of the route's pulls is open to a party when it
has a `walk`, or a member has the spell of one of its `conceal` means. Table `bot_dungeon_route`; the route pull, pull chain and lust tables hold the ID in
their `route` column (0: the guide's own route). Both compiler outputs (guide steps and `--encounters`) carry its rows.

A `lust` line names a `route keystone` pull the party lusts on (a pull number once per guide; the guide must hold that
route line). In a running Mythic Keystone, out of a boss pull, once a creature of one of the pull's spawns fights the
party, the instance controller's lust lane (`BotRotationMgr::PlanLustOrders`) orders Bloodlust (or Heroism, Time Warp,
Fury of the Aspects) 3 s later from the member with the spell ready within 40 yd of that creature, while no member is
sated. Keystone trash with no `lust` line is never lusted on; a boss pull's lust is its pull plan's. Table
`bot_dungeon_lust` (`map_id`, `difficulty_id` = 8, `pull`), its spawns read from `bot_dungeon_route_pull`.

A `route DIFFICULTY PULL spawn S[,S...] [into BOSS [keys MIN[-MAX]]] | label` line is one pull of the difficulty's pull
route (`keystone` = Mythic Keystone, DifficultyID 8), in route order, bound to the `kill` after it. `into BOSS` (the
entry of that next `kill`) carries the pull into the boss's pull: once the boss can be pulled (its gate is open), the
puller gathers every carried pull of the boss as one chained pull, brings the creatures to the boss and pulls it while
they live; the damage dealers kill the carried creatures first (`BotTargetPlan`, after the guide's kill-first
creatures, in the `carry_kill` order) while their cleave reaches the boss. `keys MIN[-MAX]` holds the carry to those keystone levels; at other
levels the pull is fought where it is pulled. Table `bot_dungeon_route_pull` (`into_boss`, `key_min`, `key_max`),
compiled by `--encounters`; `BotCarryOrders` (what waits for the carry boss), `BotPullApproachOrders` (the carry
gather).

A `passage` line is a stretch of a pull route on which the party passes creatures it does not fight there
(`BotPassageOrders`), written on one line:

```
passage DIFFICULTY[/NAME] ID before PULL spawn S[,S...] way X Y Z way|jump X Y Z [way|jump X Y Z ...] [calm SECONDS] [by MEANS ...] | comment
MEANS = walk | conceal SPELL [turn SPELL at X Y Z] | hold SPAWN | lure SPAWN drop SPELL [guard SPELL] [at X Y Z]

passage keystone/blood 2 before 32 spawn 11000460,12197000 way 4780 -4868 -42 way 4798 -4868.5 -55.9 jump 4818.8 -4860.9 -55.4 by conceal 114018 turn 1725 at 4811 -4871 -55.7 | one Shroud of Concealment
```

DIFFICULTY and `/NAME` are a `route` line's; ID (from 1, unique in its route) numbers the passage; PULL is the `route`
pull of the same route it leads to. `spawn` lists the creatures passed (`creature.guid`). The points are the way in order:
the party gathers at the first and the passage ends at the last; `jump` is a point reached by a jump from the one before
it. `calm` is for a dungeon whose hazard comes and goes: the party starts only while SECONDS of the time without it are left at
the way's end, where the next pull is drawn with no shelter on the way (without the word: the walk to the nearest shelter, 10 at
most). Each `by` is a means, tried in line order: `walk` (the way is clear of every creature), `conceal SPELL` (a member casts
it over the party; with `turn`, that member casts the turn spell at X Y Z on the walk, turning the creatures there),
`hold SPAWN` (a member holds one of the passed creatures under a crowd control) and `lure SPAWN drop SPELL [guard SPELL] [at X Y Z]` (a member
lets the creature notice it and casts the drop spell once the others are out of its reach; the guard spell, its own or another
member's, is cast on it first). With no means left, or no `by` at all,
the creatures are pulled. Tables `bot_dungeon_passage`, `bot_dungeon_passage_point`, `bot_dungeon_passage_spawn` and
`bot_dungeon_passage_means` (`ordinal` = place in the line), compiled by `--encounters`, which deletes every row of the
four and inserts the guides' rows again.

`corridor` and `avoid` lines hold how the tank walks a keystone route; `tools/mplus-ref/mplus-ref corridor ... --write` writes them from
the logs of retail runs:

```
corridor keystone[/NAME] PULL to|drag|stand IDX X Y Z HALF_WIDTH
avoid keystone[/NAME] KEEP_YD spawn S[,S...] | comment
```

`to` is the way from the end of the pull before through the pull's creatures, `drag` the way from the last creature to the stand, `stand`
(one point, IDX 0) where the pull is fought; IDX counts from 0 in the order walked, HALF_WIDTH is the yards to either side. `avoid` is a pack on
no pull of the route and the distance the tank keeps from it. `--corridor` compiles both into `bot_dungeon_corridor` and
`bot_dungeon_avoid`, whose definitions are the `bots_1_schema` files; it deletes the rows of every dungeon guide's map and inserts them again:

```
tools/dungeon-guide/compile_dungeon_guide.py --corridor --write --out F      # bots_2_data_bot_dungeon_corridor.sql
```

A `burst` line is what one member presses in a burst window; `tools/mplus-ref/mplus-ref burst ... --write` writes them from the log of
a retail run:

```
burst route [NAME/]PULL +SECONDS spec ID | ACTION@OFFSET[, ACTION@OFFSET...]  # log N s; names
burst boss [NAME/]ENTRY +SECONDS spec ID | ...
```

The window starts SECONDS after the party's tank comes to the stand of the route pull, or after the boss's first blow. ID is the
member's ChrSpecialization id; ACTION is `potion` (a damage potion), `trinket` (on-use), `haste` (raid haste) or a spell id of the
player's spellbook; OFFSET is seconds from the window's start, in the order pressed. Lines with one route, anchor and SECONDS are one
window, numbered from 1 per route in file order. `--burst` compiles them into `bot_dungeon_burst` (its definition is a `bots_1_schema`
file) and deletes the rows of every dungeon guide's map first:

```
tools/dungeon-guide/compile_dungeon_guide.py --burst --write --out F         # bots_2_data_bot_dungeon_burst.sql
```

| column | value |
|---|---|
| `map_id`, `route`, `window` | the map, the named route's id, the window |
| `anchor`, `anchor_id`, `anchor_s` | 0 a route pull's stand, 1 a boss's first blow; the pull or boss entry; the seconds after it |
| `spec`, `step` | the specialization; the place of the action in its line, from 1 |
| `action`, `spell` | 0 the spell, 1 damage potion, 2 on-use trinket, 3 raid haste; the spell id, 0 for 1 to 3 |
| `offset_ms` | milliseconds from the window's start |

It refuses a route pull that is not a `route` line, a boss with no `kill` line, an unknown specialization id and, unless
`--offline`, a spell the client data does not have. It warns of a spell pressed again in the reference log (`log N s`) sooner than
its cooldown gives back a charge; talents that shorten a cooldown are not read.

A `guard` line is what one member uses of its defensives and healing cooldowns in a window; `tools/mplus-ref/mplus-ref guard ... --write`
writes them:

```
guard route [NAME/]PULL +SECONDS spec ID | ACTION@OFFSET[>SPEC][, ...]  # log N s; names
guard boss [NAME/]ENTRY +SECONDS spec ID | ...
```

It has the form and the checks of a `burst` line, with these differences: SECONDS may be negative (`+-6`: the window begins 6 s before
the tank comes to the stand); ACTION is `healthpot` (a health potion), `healthstone` or a spell id; `>SPEC` is the ChrSpecialization id
of the member a spell is cast on, when that is another member. `--guard` compiles them into `bot_dungeon_guard`:

```
tools/dungeon-guide/compile_dungeon_guide.py --guard --write --out F         # bots_2_data_bot_dungeon_guard.sql
```

| column | value |
|---|---|
| `map_id`, `route`, `window`, `anchor`, `anchor_id`, `spec`, `step`, `offset_ms` | as in `bot_dungeon_burst`; the windows have their own numbers |
| `anchor_ms` | milliseconds from the anchor to the window's start, negative before it |
| `action`, `spell` | 0 the spell, 1 health potion, 2 healthstone; the spell id, 0 for 1 and 2 |
| `target_spec` | the specialization of the member the spell is cast on, 0 for the caster itself or no target |

A `strike` line is the order in which one damage dealer strikes the kinds of creature of a gather; `tools/mplus-ref/mplus-ref strike ... --write`
writes them:

```
strike route [NAME/]FIRST-LAST spec ID | ENTRY SECONDS[ dead][, ...]  # log N s; NAME n of m
```

FIRST to LAST are the route pulls of the gather, ENTRY is a creature entry and SECONDS how long the member stays on that kind; `n of m` of its
attacks in those seconds were on it. A member turns to the next kind when the seconds are over or no creature of the kind lives; `dead` holds it past the seconds, twice as long at most, until the creature it strikes is dead. The
kill-first creatures, a creature of a `focus` line, a summoner of kill-first creatures and one that others' deaths enrage come before the
order. A pull that is no `route` line, an unknown specialization and a second line of a specialization for a pull are refused. `--strike`
compiles them into `bot_dungeon_strike`:

```
tools/dungeon-guide/compile_dungeon_guide.py --strike --write --out F        # bots_2_data_bot_dungeon_strike.sql
```

| column | value |
|---|---|
| `map_id`, `route`, `spec` | as in `bot_dungeon_burst` |
| `pull`, `last_pull` | the first and the last route pull of the gather |
| `step`, `entry`, `lasts_ms`, `to_death` | the kind's place in the order, from 1; the creature entry; milliseconds on it; 1 for `dead` |

The `phase` lines are compiled by `--phase`:

```
tools/dungeon-guide/compile_dungeon_guide.py --phase --write --out F        # bots_2_data_bot_dungeon_phase.sql
```

| column | value |
|---|---|
| `map_id`, `route` | as in `bot_dungeon_burst` |
| `ordinal`, `name` | the phase's place in the route, from 1; its name |
| `kind` | 0 a gather, 1 a boss, 2 a way, 3 a phase of the boss's fight |
| `chain`, `pulls` | of a gather: its `pull` line, or 0 and the route pulls |
| `entry` | the boss |
| `x`, `y`, `z` | where the tank stops and fights a gather |
| `begins_on`, `begins_value` | of a phase of a fight: 1 a cast, 2 an aura, 3 a health share; the spell or the percent |

The server (`BotRoutePhase`) holds one present phase per party. It goes on when the phase's last creature or its boss is dead, when the party
draws a later gather, or when a later boss is engaged. A gather has three steps: `walk` until the first blow on a creature it marks, `draw`, and
`stand` once its packs are drawn and the tank is at the point, or fights them where its walk ended. Each change is a `Group.phase.step` row.

A `carry_kill BOSS ENTRY [ENTRY...] | comment` line is the order the damage dealers kill the creatures carried into
BOSS's pull in (a `route ... into BOSS` line names the boss): the listed entries first, in order, then the rest. Table
`bot_dungeon_carry_kill` (`map_id`, `boss_entry`, `idx`, `entry`), loaded by `BotInstanceController::LoadCarryKill`.

Run order is file order. A `tip` follows its `kill` (or opens the guide); a `walk` belongs to the next `kill`;
a `use` ends a walk chain, so walks come after it, never before. There is no gather step kind.

## What it compiles to

For each file, the migration deletes the map's native rows and inserts them again (re-running changes nothing):

| source line | rows |
|---|---|
| `kill`, `tip` | `bot_guide_step`, `source = 'native'`, ids `1000000000 + map * 1000 + n`; a tip row carries its kill's order, floor and point (an intro tip has none) |
| `pull` | `bot_dungeon_pull_chain` (`map_id`, `chain`, `ordinal` = position in the line, `spawn_id`, `entry` from `world.creature`); the map's rows are deleted and inserted again; the label is documentation only; not emitted by `--offline` |
| `walk` | `bot_guide_step_path` rows of the next kill step, in order (`map_id`, `x`, `y`, `loc_uimap`) |
| `use` | `bot_nav_link`, `kind = 'use'`, `verified = 1`, `created_by = 'native:<file name>'` |
| `gate` + `with` | `bot_dungeon_gate` |
| `boon` | `bot_dungeon_boon` (created by the migration when missing) |
| `kill_first` | `bot_dungeon_kill_first` (`map_id`, `idx` = the entry's place across the lines, `entry`; created by the migration when missing) |
| `reflect` | `bot_dungeon_reflect` (`map_id`, `spell`, `kicked`; created by the migration when missing) |
| `focus` | `bot_dungeon_focus` (`map_id`, `idx` = the entry's place across the lines, `entry`; created by the migration when missing) |
| `lust` | `bot_dungeon_lust` (`map_id`, `difficulty_id` = 8, `pull`; created by the migration when missing) |
| the header | `bot_dungeon_guide` (replaces any source's row of the map: the runtime keeps the last key per map) |
| the map's entrance and each kill's spawn | `bot_instance_route` (`entrance` from `world_safe_locs`, `boss` from the kill entry's nearest spawn) |

The Zygor rows of the map stay in `bot_guide_step`. The SQL header names the source file and its sha256.

## Compile checks

Each refuses the whole run (exit 1, nothing written) with `file:line: what`:

- a leg is not FOLLOWABLE under `dev-tools/nav-links` (each consecutive walk pair, and the last walk to the kill
  point at its nearest spawn's z);
- a kill entry missing from `world.creature_template` or without a spawn on the instance map;
- a `pull` spawn that is not a `world.creature` spawn on the instance map;
- a `passage` whose way has under two points, with no spawn, a pull or ID of 0, a repeated spawn or ID, a `before` pull
  that is not a `route` line of its route, a `conceal` without a spell, or a `hold` without a spawn of the passage; with
  `--encounters` and not `--offline`, a passed spawn that is not a `world.creature` spawn on the instance map and a
  conceal or turn spell missing from the client `SpellName`;
- a `corridor` pull that is not a `route` line of its route, a pull without a stand, a missing IDX, two points over 30 yd apart, an
  avoided spawn that is on a pull of the route; with `--corridor` and not `--offline`, an avoided spawn that is not on the instance map
  and a corridor whose middle passes within 17 yd of a creature the route pulls later (pulls of one `pull` chain or one stand, and the
  creatures a `passage` leads past, excepted);
- a floor's UiMap that is not a UiMap of the instance map (client DB2 `UiMapAssignment`, through `dev-tools/wowdb2`);
- a use or gate-use entry missing from `gameobject_template` / `creature_template`, or a gossip menu + option
  missing from `gossip_menu_option`;
- a walk or kill on a UiMap that is not a declared floor, a walk with no kill after it, a gate whose boss has no
  `kill`, two files for one map.

## Raid finder wing guides

A raid file (`raid NAME`) holds one guide per raid finder wing: a `wing` line opens it, and the dungeon guide lines
after it (`floor`, `faction`, `levels`, `tip`, `use`, `gate`, `with`, `walk`, `kill`) belong to it until the next
`wing` line. Encounter blocks may stand before, between or after the wings.

```
raid The Venomous Abyss
map 3004
wing 3316 | The Soulcoilers      # the LFGDungeons id of the wing (DifficultyID 17) and its name
floor 1 2606
walk X Y Z UIMAP | label
kill ENTRY X Y UIMAP | boss name
```

Each wing compiles like a dungeon guide, keyed `NAME: wing name`, into one `bot_dungeon_guide` row with
`lfg_dungeon_id` set (the migration adds the column when it is missing; 0 is a map's own guide). The wings share the
map's step id range in file order, and the map's `bot_instance_route` holds the entrance and every wing's boss rows.
A raid file with wing guides also removes the map's rows of every other source (`bot_guide_step` and their
`bot_guide_step_path`). The worldserver gives a raid finder instance (the LFGDungeons id it was created for, else
the party's finder dungeon) only its own wing's guide (`BotGuideMgr::GetDungeonRoute`), never another source's guide
of a map with a native guide. Compile checks: a repeated wing id, a dungeon line outside a `wing` block, and every
dungeon guide check per wing.

## Encounter blocks

A guide file also holds the encounter policies the bots fight its bosses by: one `encounter` block per boss,
compiled by `--encounters` into its own characters-DB migration and loaded by the worldserver into
`BotEncounter::Policy` (`BotEncounter::LoadPolicies`, at startup and on `.bots encounter reload`; `.bots encounter
dump` prints every loaded field). A raid's file starts `raid NAME` instead of
`dungeon NAME` and holds `map`, encounter blocks and its raid finder wing guides (above). Block order is the order the worldserver tries the policies in (the first whose boss is engaged near the bot).

```
raid The Venomous Abyss
map 3004
encounter 3470 | Nek'zali the Soulcoiler         # the DungeonEncounter id
  boss 259927 | name                             # each boss entry of the encounter (at least one)
  priority 263050 | name                         # adds the marking tank marks, in this order
  intercept 261763 | name                        # adds a damage dealer steps on
  spread 261509 | name                           # walking adds the damage dealers split over
  shield 1289696 | name                          # the boss's shield aura while the priority adds live
  soak CASTER SPELL radius YD soakers N [prefer_low AURA] [at_caster|areatrigger] | name
  tank_swap AURA stacks N [hold SPELL[,SPELL]] [per_boss] [close YD] | name
  no_go YD | name                                # a disk round the boss's home nobody stands in
  stand boss YD bearing ANGLE ranged YD healer YD ranged_arc ANGLE healer_arc ANGLE
  carried AURA min YD dispel_min YD dispel_clear YD [burst SPELL burst_delay_ms MS] [dispel_wait_left_ms MS] | name
  arena X Y radius YD | name                     # the round floor the fight stays on (an island once its bridges withdraw)
  walk_out CASTER SPELL yards YD | name
  cover ENTRY from CASTER during SPELL stand YD [tank YD] arc ANGLE | name   # the party stands behind ENTRY while CASTER casts SPELL at it
  tank_at BOSS X Y from PCT to PCT [before CAST_SPELL lead MS] | name   # where the boss's tank stands; the boss follows
  raid_cooldown SPELL from MS to MS | name
  tactic VERB TARGET roles ROLE[,ROLE] [if CONDITION[,CONDITION]] [gap MS]
  tanks each_boss | name                         # the controller's tank lane holds one party tank on each boss
  tank_soak CASTER SPELL [share F] [gap MS] | name   # the caster's tank stands in each impact of SPELL announced for it
  still_home BOSS | name                         # the boss's tank waits by its home while the script holds it away
  stand between BOSS BOSS gap YD | name          # the melee spot that reaches two bosses whose bodies lie within YD
  hazard SPELL KIND AREA_SPELL [area_yd YD] [gather ENTRY] [drop_edge] | comment   # a bot_hazard_spell_area row
  swim X Y Z to X Y Z radius R | comment         # a bot_nav_link swim row (a fallen member swims out)
end
```

`drop_edge` (an `aura` hazard only) marks an aura whose area lands at its bearer on expiry and builds up where it lands: the
bearer carries it to the outer edge of the walkable floor, away from earlier drops of the same aura (`bot_hazard_spell_area.drop_edge`).

The soak lane (`BotSoakOrders`, the instance controller) answers each `soak` circle with `soakers` living non-tank
members: by default the circle forms on the member a creature of `CASTER` casts `SPELL` at; `at_caster` puts it round the
casting creature; `areatrigger` makes each areatrigger the caster's `SPELL` created a circle round itself, answered until
it is gone (the areatrigger's script reports the member that touched it), and one a scripted impact still to land covers
gets its soaker once the impacts are over or 6 s of it are left. `prefer_low AURA` takes the members with the fewest
stacks of `AURA` first, the nearest first among equals.

`cover` (`BotAI::UpdateEncounterCover`): while a creature of `CASTER` casts `SPELL` at a creature of `ENTRY`, and while that
creature holds the spell's aura, every member stands behind it on the side away from the caster: a tank `tank` yards
behind it on the line from the caster (default: `stand`), the others `stand` yards behind it spread evenly over `arc` each
side of the line in guid order; a member already inside the arc within `stand` and 3 yd holds where it stands. A tank in
a tank soak set stays in the soak. The caster must be a `boss` of the block. Table `bot_encounter_cover`.
A negative `stand` or `tank` (above -5) is that many yards before the cover, on the line and the same for every member.

`tank_at` places the boss's tank at X Y while the boss's health is at most the first percentage and above the second; with
`before CAST_SPELL lead MS` the line holds only from MS before the boss begins that cast until the cast ends. The first line
that holds wins, so a line with a cast stands above the line of the same health band without one. Lines for one cast with the
same lead are alternative spots, taken while creatures nobody can stand by hold the first; a line with a shorter lead is the
next leg of the way. The boss comes to melee reach of its tank from the side it was held on, and faces the tank. Ground
effects, soaks, cover and shelters outrank the spot; a real player is never placed. The spot may lie past the `arena` rim. It
needs `tanks` and a `boss` of the block; a line below one that already holds its health band without a cast, and a repeated
spot for one cast, are refused. Table `bot_encounter_tank_at`.

The tank lane (`BotTankOrders`, the instance controller) runs an encounter with `tanks each_boss`: one party tank
holds each engaged boss (the boss's current tank first), and the lane's taunt orders carry out the `tank_swap` (a boss
whose tank carries `stacks` of the aura goes to a tank with fewer than half; `per_boss` counts only the stacks the boss
itself applied, never during a `hold` cast or a tank soak set) and the taunt back that leaves each tank one boss. At the
pull each boss is taunted once by its lane tank (an opening taunt), even when it is already the boss's victim; the
own-target and peel taunts leave the lane's bosses to it. A boss that holds its ground (no combat movement) is taunted from inside its melee reach less `close` yards. `tank_soak`
orders the tank an impact of `SPELL` is announced for (the boss script's pending impact; else the caster's tank) into
it, within `share` of its radius, until it lands; between impacts of one set (`gap` ms apart at most, default 2500) it
holds by the last. `still_home` orders the boss's tank to its home, within its melee reach, while the script holds the
boss farther away than that; the order outranks a front arc whose reach from its caster ends short of the home spot.
`stand between` gives the melee members (and the tanks, when both bosses hold their
ground) a pair stand order in the positions lane at a spot that reaches both bosses, out of every ground hazard, front
shape and harmful liquid. The lane takes no walk-out or carried-aura taunt: a block with `tanks` has no `walk_out` or
`carried`. Without `tanks` a `tank_swap` is each tank's own (the per-bot swap).

An ANGLE carries its unit: `180deg` or `1.22rad`. The tactic vocabulary is C++ in `BotEncounter.cpp`, named here:
verbs `slow root stun knockback grip`; target selectors `walking_add` (the encounter's walking spread add in reach,
the bot's victim first) and `walking_add_grip` (the walking add a grip pulls away from the boss's home); roles `tank
healer melee ranged damage`; condition `not_slowed`.

| table | rows |
|---|---|
| `bot_encounter` | one per block: ids, `ordinal`, shield, no-go, stand, carried aura and tank swap fields |
| `bot_encounter_unit` | `kind` boss / priority / intercept / spread, in line order |
| `bot_encounter_soak`, `bot_encounter_hold_cast`, `bot_encounter_walk_out`, `bot_encounter_raid_cooldown`, `bot_encounter_tactic` | one per rule, in line order |
| `bot_encounter_arena` | one per block with an `arena` line |
| `bot_encounter_tanks` | one per block with a `tanks` line, with the `tank_swap` line's `per_boss` and `close` |
| `bot_encounter_tank_soak`, `bot_encounter_still_home`, `bot_encounter_tank_at` | one per rule, in line order |
| `bot_encounter_stand_pair` | one per block with a `stand between` line |
| `bot_encounter_cover` | one per `cover` line, in line order |
| `bot_hazard_spell_area` | one per `hazard` line, its comment `dungeon_guides/<file>: ...` |
| `bot_nav_link` | one per `swim` line, `kind = 'swim'`, `created_by = 'dungeon_guides/<file>'`, upserted on the table's unique key |

The migration creates the tables (`CREATE TABLE IF NOT EXISTS`), deletes every row and inserts the blocks of every file
again (re-running changes nothing). Of `bot_hazard_spell_area` it deletes the rows a guide wrote (their comment) and the
trigger ids the `hazard` lines name, of `bot_nav_link` the swim rows a guide wrote; the rows of other sources stay. Compile checks, each refusing the whole run with `file:line: what`: an unknown
line or field, a repeated one-per-block line, a value out of range, a block with no `boss`, a `stand` (or a carried
aura's distances) without `no_go`, a `tank_soak`, `still_home` or `tank_swap ... per_boss|close` without `tanks`, `tanks`
with `walk_out` or `carried`, a `tank_soak` caster, `still_home` or `stand between` entry that is not a `boss` of the
block, a `stand between` of one boss twice, an unknown `hazard` kind, a `swim` link whose mouths are one point, a walking-add tactic without a `spread` line, an encounter id given twice; and,
unless `--offline`: a creature entry missing from `world.creature_template`, a spell id missing from the client
`SpellName`, an encounter id that is not a client `DungeonEncounter` of the file's map, and a tactic verb, selector,
role or condition the engine's `BotEncounter.cpp` (`--engine`, default `trinitycore/src/server/game/Bots/`) does not
name, or one it names that the compiler does not know.

## Tests

`uv run --script tools/dungeon-guide/tests/test_dungeon_guide.py` (offline fixtures, a fake world DB command and a
fake nav-links); `tools/guide-compiler/tests/selftest.sh` runs it with the guide compiler's tests.
