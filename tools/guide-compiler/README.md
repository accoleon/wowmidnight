# Guide compiler

Turns the **Zygor (`ZygorGuidesViewer`)** leveling guides and the **RestedXP (`RXPReloaded  Retail`)** guides
bundled with the game client into a normalized quest route the server-side bot engine can walk. Both sources
compile to the same record and the same closed verb set (`accept`, `turnin`, `kill`, `collect`, `talk`, `use`,
`cast`, `click`, `fpath`, `home`, `buy`, `objective`, `ding`), so every pass after the parser and the SQL
writer treat them alike. Full design:
[`docs/bot-questing-strategy.md`](../../docs/bot-questing-strategy.md).

## Licensing — read this first

Zygor Guides are commercial software and RestedXP is paid/freemium; the guide data
lives on your own client, for personal use on your own server. **Do not commit the
compiler's output** (`build/guide-routes/`) or any derived guide text to the
repository — only this script, our own code, belongs in version control. `build/`
is `.gitignore`d for that reason.

## Usage

```bash
# from the repo root
tools/guide-compiler/compile_guides.py \
    --client client/_retail_ \
    --out build/guide-routes \
    --coverage --sql
```

`--source zygor` is the default. `--source rxp` compiles the RestedXP guides, `--source all` both (see
[RestedXP guides](#restedxp-guides---source-rxp)). `routes.sql` empties `bot_guide_step` of every non-native
row before it inserts, so a compile that is imported replaces every source: import `--source all` to keep both
(`import-routes.sh --compile` passes it). `routes.sql` also deletes and re-inserts the `bot_guide_map` rows of the
sources it compiled: the Zygor starter rows with a Zygor compile, every `source = 'rxp'` row with a RestedXP one.

`compile_guides.py --help` is the option reference (`--kind`, `--source`, `--dbc`, `--coverage`,
`--sql`, `--allow-unresolved`, `--check-report`, `--scripted-events-report`, ...).

**Speed.** A compile is one process, but for the navmesh tiles that `world_z` reads in a process pool. Each mysql call starts a client through `--db`, and a lookup by name scans
the whole table, so a pass that asks per row or per guide reads the table once and indexes it (`table_read`,
`EventData.smart_rows`, `EventData.creatures`), and a client DB2 is opened once (`dbc_table`). These reads live for
one run; nothing is cached on disk. A new pass follows the same rule, and looks rows up in an index rather than
scanning all records per row.

Outputs:

* `routes.jsonl` — one normalized record per step.
* `targets.jsonl` — (with `--db`) what the leveling rows need from the world ("The target list" below).
* `floor_unproven.jsonl` — (with `--db` and a navmesh directory) the leveling points whose floor nothing proves
  ("Heights" below).
* `summary.json` — guide/step counts by source and action.
* `coverage.txt` — (with `--coverage`) how much of the route exists in this DB.
* `report.md`, `defects.tsv`, `characters_bot_guide_step_defect.sql` — (with `--db`) tc-probe's checks
  (below).
* `routes.sql` — (with `--sql`) import for the `bot_guide_step` schema, starting
  with `TRUNCATE TABLE bot_guide_step;` so it is safe to re-import. A `use` step's
  `##<id>` (`use the Milly's Fire Extinguisher##58362`) is emitted as `item_id`,
  which the runtime prefers over scanning bags; a `cast` step's `##` is a
  *spell* id, deliberately not mapped; a `click` step's `##<id>`
  (`click Kurzen Cage##4154`) is `gameobject_id` — see below.

The **instance route skeleton** rides in the same file: with `--sql`
the compiler also emits `bot_instance_route`, one ordered waypoint list per instance
map — the map's `world_safe_locs` entrance anchor (source `entrance`), the guide's
own positioned steps (source `compiled`) and each boss it names at that boss's spawn
on the map from `world.creature` (source `boss`), in the guide's boss order.
Consecutive points within 5 yd collapse; a map several guides share (Maraudon's 349
carries three wings) keeps all of them, in guide order. This is the skeleton the
runtime walks when the compiled guide has no actionable order left, or the map has
no compiled guide at all.

Each row carries `world_z`, the floor its point lies on (NULL = unknown; the runtime then judges arrival in 2D):
a `boss` row takes its spawn's z; a `compiled` row whose step names a creature (`npc_id` / `npc_ids`) takes the
z of that creature's spawn on the map nearest the row's x, y, only when the spawn lies within the row's arrive
radius (at least 8 yd) in 2D, never a spawn on another floor; an `entrance` row takes `world_safe_locs.LocZ`.
The 5 yd dedup keeps the z of the row it keeps. The compile prints `instance route world_z: <source> N z / M
NULL, ...`, and `import-routes.sh --check` prints the same counts from the imported table.

Step record fields:

```
source, guide, guide_group, guide_subgroup, display_name, next,
level_min, level_max, faction, file,
order, action, quest_id, objective_index, npc_id, npc_name, item_id,
gameobject_id, coords, no_walk, in_vehicle
```

**One route per (guide, faction), each Zygor step once.** The runtime loads a leveling guide's
`Both` rows together with the bot's own faction's (a dungeon guide's rows all at once), so a title's
registrations are resolved before parsing. A leveling copy's `faction` is its file's
`UnitFactionGroup` guard (the text guess only for an unguarded file). A faction copy beats a shared
one: the shared copy compiles under the name of a faction that has no copy of its own, and is not
compiled when both have one. Two or more copies for one faction are the viewer's race/class variants
(the Argent Tournament's Valiant and Champion Rank dailies): when each carries a `hideif`, they compile
to one route in file order; each variant's first step gets the entry jump
`|complete <hideif> |or |next` to the next variant (the last one to the guide's end), so a bot plays
the one variant its race/class is shown, and every label after the first variant is renamed
`<label>~variant<i>` so its jumps and sticky windows stay inside it. Copies with no `hideif` keep the
first registered one, as the viewer's GetGuideByTitle does. A dungeon title compiles its first copy
in the viewer's `Autoload.xml` order. The compile prints what it merged and dropped, and the route
census: the routes the runtime would load with a step_order in more than one run (none expected).

**Zygor's travel markers survive compilation.** `|noway`
(the leg is a flight path, portal or boat) becomes `no_walk`, and `|invehicle` (the
leg is a vehicle or client scene — `Begin the Mind Vision |invehicle`, `Begin Flying
to Suramar |invehicle`) becomes `in_vehicle`. Both are `bot_guide_step` columns the
runtime reads: the controller refuses the walk mode for a `|noway` hop and *skips* an
`|invehicle` step outright, because the framework drives no vehicle and runs no scene.

**Zygor's travel options survive too.** `|notravel` on a goal becomes
`notravel` (Zygor routes such a goal as one forced start->end leg, LibRover Node.lua:146);
the step's `|travelcfg <field>,<value>` / `|nohearth` become `travelcfg` on every row of the
step (`use_hearth=0,use_taxi=0`; none in the shipped guides today), and the UiMap a row's
`|goto` resolved through is kept as `loc_uimap` (inherited rows take the donor's) - the
router's destination UiMap. Schema: `trinitycore/sql/updates/characters/bots/bots_1_schema_bot_guide_step.sql`.
The compile prints `|notravel: N line(s) in parsed steps, M kept on a row`; a line no row keeps
is a prose line with no `|goto` (inline `[x,y]` coordinates), dropped like any other.

**`fpath <node>` is carried as its own `fpath` step.** Zygor's
flight-path discovery line (`fpath Thelsamar |goto Loch Modan/0 33.9,50.9`) would
compile as a plain `objective` walk, so no bot would learn the node; it compiles to the
`fpath` action at the flight master's point (the block's `talk <flight master>##<id>`
row precedes it), and a line with no `|goto` is kept rather than dropped as prose. The
node name stays in `routes.jsonl` as `fpath_name` (not a column); `summary.json` counts
`fpath_steps` / `fpath_no_coords`. The runtime walks it as a `goto`.

**A quest purchase is its own `buy` step.** `buy Rhapsody Malt##2894 |q 384/2` under the
block's `talk Innkeeper Belm##1247` compiles to `action = buy` with `item_id` = the item,
`npc_id` = the block's talk vendor (NULL when the block names none) and the line's
quest/objective; the runtime buys until the objective credits. The vendor's `talk` row is
dropped (bound to the purchase's objective it would only gossip). A `buy` with no `|q Q/N`
(`|complete itemcount(...)`) stays an `objective` row, and one with no `##<item>`
(`Buy a Round |q 86903/2`, a gossip purchase) stays bound to the block's talk.
`summary.json` counts `buy_steps` / `buy_no_vendor` / `buy_vendor_talk_dropped`.

**A level gate is its own `ding` step, and `#include` is expanded.**
Zygor's `Reach Level 86 |ding 86` (and a line that is `ding 50` alone) compiles to a `ding` row at the line's step order with the `bot_guide_step.ding_level`
column = N (NULL on every other row; the runtime grinds the bot to that level). It keeps the line's `|only if` and the step's `|goto` when the block has
one; a `ding` row with no point is valid (the runtime grinds where the bot is). Before parsing,
each `#include "<name>", param="value"` line in a leveling/daily route is replaced by the text
`ZygorGuidesViewer:RegisterInclude("<name>",[[...]])` registered, `%param%` substituted, nested
includes expanded, exactly as the viewer's `Parser.lua` does; an include file's
`UnitFactionGroup` guard limits it to the guides of that faction's files. Expanded rows carry
`include` (the include name) in `routes.jsonl`, not a column. An include with no definition for
the guide file's faction leaves its line dropped and is listed in the compile
output and `summary.json` (`include_undefined`); `summary.json` also counts `ding_steps`,
`include_lines_expanded` and `include_rows`.

**An id-less talk line gets its NPC from the block, else from the world data.**
Zygor writes most talk interactions twice: `talk Baros Alexston##79243` names the NPC and
`Speak with Baros to Build your Garrison |q 34586/1 |goto ...` carries the objective with no id,
so it would compile to a `talk` row with `npc_id` NULL. Such a row takes the block's
`talk ...##<id>`: the only one, else the one whose name the prose contains or shares the most
words with; a tie stays NULL (`block_ambiguous`). With `--db`, a row still NULL is resolved by
name before the location fallback: the longest word prefix of its name or prose that
`creature_template` carries, and among that name's entries the only one, the only one starting
or ending a quest the step accepts/turns in, the one spawned nearest the step's point within
300 yd, or the only one spawned on the step's map. How each row was bound is `talk_bound` in
`routes.jsonl` (not a column); `summary.json` counts them (`talk_bound`) and lists the rows
still without an `npc_id` (`talk_unbound`).

**A target-less use row gets its creature from the item's spell.** A guide often names the
creature a quest item works on only in a `|tip` (`use the Harvest Watcher Heart##57954` /
`|tip Use it on an Overloaded Harvest Golem.`), so the `use` row has `npc_id` NULL. With `--db`,
before the location fallback, the item's on-use spells (`ItemXItemEffect` + `ItemEffect`,
TriggerType 0) are looked up in `conditions` source type 13 (spell implicit target): the
positive `CONDITION_OBJECT_ENTRY_GUID` rows on a unit name the entries the spell accepts
(79436 -> 42381). Exactly one entry over all the item's spells binds the row (`conditions`);
several leave it NULL (`conditions_ambiguous`) for the engine's nearest-of-entries fallback.
How each row went is `use_bound` in `routes.jsonl`; the compile prints the counts and
`summary.json` carries them (`use_bound`).

**An id-less `click <name>` can mean a spellclick creature.** With `--db`, after the nearest-spawn pass, a row
whose name has no selectable gameobject (`gameobject_template_addon.flags & 0x10` clear) spawned within
`CLICK_NAME_SPAWN_RADIUS` of its point, and a spawned creature of that name within the same radius that has
npcflag SPELLCLICK and an `npc_spellclick_spells` row, compiles as a `talk` row on that creature, as
`clicknpc <name>##<entry>` does (`in_vehicle` when it boards). A selectable object near the point wins. A click row
left on a not-selectable object falls back to the `objective` row. The compile prints each changed row.

**`click <gameobject>##<id>` is carried as its own step.** The
parser maps `click` to the `click` action (`talk|speak|clicknpc` stay the creature
form) and emits `gameobject_id`, the `bot_guide_step` column the runtime reads
(`BotGuideStep::GameObjectId` → `BotQuestMgr::DoClick`). Two details make it usable:

* **the block context.** A Zygor block is one objective: `click Kurzen Cage##4154` /
  `Rescue Berrin Burnquill |q 26736/1 |goto Northern Stranglethorn/0 56.5,20.3`.
  The click line carries neither the quest nor the point, so the step takes the
  block's first `|q <quest>/<n>` and its first `|goto` — without which the compiled
  click would be a target with nowhere to go.
* **resolving Zygor's own id.** It is not always an entry: in older lines it is the
  object's **displayId** (`click Kurzen Cage##4154` is gameobject 204828, displayId
  4154), and such an id can collide with an unrelated entry
  (`click Melithar's Stolen Bag##323+` is 195074, displayId 323; entry 323 is
  `Arcanite Lode`). Names compare without case, punctuation, a leading `the` or a
  plural `s`. In order: the id is the entry when that entry carries the line's name;
  else the gameobject whose displayId is the id and whose name is the line's (the
  lowest spawned one, since the runtime clicks any same-named object in reach); else
  the id when the world has it at all; else the line's own *name* **if exactly one
  gameobject carries it** (a name several entries share, like `Legion Portal`, stays
  unresolved). A stale id with no match keeps its old meaning — an `objective` step
  walking to its own point. Click lines with *no* `##<id>` at all (`click Soulwell`) stay
  prose (`objective`).

**World facts.** Every world-DB fact - spawns, quest givers, the coverage id sets - comes from tc-probe
(`tools/tc-probe/README.md`): `--db` defaults to its snapshot (`tools/tc-probe/tc-probe snapshot build`), the
world tables live loads without a live stack, and `world_points` / `creature_givers` / `tc_world` are the
compiler's only accessors. With `--db` on the command line, `probe_steps` checks every leveling row before
`routes.jsonl` is written: a row whose target (`npc_id`, else `gameobject_id`) is event-only gets the
`game_event` gate (an OR of its events) ANDed into its `only` condition through `and_event_gate` (the
condition parser's own DNF); an accept / turn-in step gets tc-probe's giver rule (`giver_defect`, the
exemptions read from `--dbc` too): a dead-target defect (`quest_missing`, `no_starter`, `starter_unspawned`,
`no_ender`, `ender_unspawned`) only when static data proves it, else a report-only `no_*_exempt` /
`starter_unspawned_exempt` / `unspawned_runtime`; an
all-phased target no `phase_area` row reaches is a report-only `phase_unreached`. A defect's id is the row's
`bot_guide_step.id` in the same compile's `routes.sql`.

Compile with `--db` set to a reachable `world` DB to get the id resolution and the
click/objective counts (`gameobject index: N entries`); without it the
ids are carried as Zygor wrote them and the runtime's own `GetGameObjectTemplate`
check is the only one.

## Arrival radius of a leveling arrival row

A leveling `|goto x,y < N` carries Zygor's arrival radius. `assign_arrive_radius` stores N as
`bot_guide_step.arrive_radius` on an arrival row only: action `objective`, no objective index, no
npc/gameobject/item id, no instance map, and the row's own line carries the `< N`. A line with `|c` (the goto is
Zygor's completion test), a `|noway` line (a teleport, vehicle or fall reaches it) and any other such line keep
it; a line whose leading verb is an interaction (`Click`, `Use`, `Talk to`, `Kill`, ...) whose target did not
resolve gets none, because the interaction completes the step. The compile prints `arrive radius: <guide>: N`
per guide, the total, and the per-class counts with five sample lines each. A dungeon row's radius comes from its
own `dungeon_block_context` path.

## RestedXP guides (`--source rxp`)

The guides are the `RXPGuides.RegisterGuide([[...]])` blocks of
`client/_retail_/Interface/AddOns/RXPReloaded  Retail/Retail/Retail.lua`. The base addon's guides
(`RXPGuides/Guides/**`) are never routes; `RXPGuides/Guides/Retail/Snippits.lua` is read only to resolve an
`#include` target the Reloaded file does not define. The syntax is the addon's own loader
(`RXPGuides/GuideLoader.lua` `ParseGuide` and `applies()`, `GuideWindow.lua` `ProcessGuideTable`, and one function
per `.verb` in `functions.lua`). The front end writes each step as the text the Zygor leveling parser reads
(`rxp_lower_step`), so binding, conditions, location and the SQL writer are the Zygor code paths.

* **Guide.** The key is `<#group>\<#name>`, the form `#next` and `#include` use (a bare name is in the including
  guide's group). `#subgroup` colour codes are stripped and its `(a-b)` is the level band (else the name's). The
  faction is a header `<< Alliance` / `<< Horde` line, else a `(A)` / `(H)` name suffix, else `Both`. A header
  line that is a single class (`<< Hunter`) locks the guide to that class. A key registered twice keeps the
  first, as the addon does. `#next` is the guide's `next`.
* **Steps.** One `step` is one `order` (from 0). `#include` expands as the viewer does: a header `#include`
  first, a step's `#include` after the step (a step that is only an include is not a step), `name@first-last`
  limits it to a label range, a `<<` on the include conditions every included row. A step the viewer hides for
  a new account at xp rate 1 (`#disabled`, `#xprate` outside 1, `#veteran`) is not compiled.
* **Wrong points.** `goto-overrides.tsv` (hand-kept) moves a `.goto` that does not lead to its step's `.target`
  creature, before a point-less `#completewith` step borrows it; the compile prints
  `RestedXP points corrected by goto-overrides.tsv: N` and names an unused line as `STALE goto override`.
* **`<<` tags** follow `applies()`: `/` separates alternatives, spaces AND the words of one, `!` negates, `(...)`
  groups, a number is a level floor, `DK` is the Death Knight, a word that is no class, race, faction or level
  never matches. A tag on the `step` line is an `only` condition on every row of the step; a tag on a `.accept`,
  `.turnin`, `.mob`, ... line conditions that row. `.isOnQuest` / `.isNotOnQuest` / `.isQuestTurnedIn` /
  `.isQuestAvailable` / `.isQuestComplete` / `.isQuestNotComplete` / `.itemcount` / `.aura` / `.maxlevel` and a
  skip-form `.xp L,1` are `only` conditions of the step (the addon skips the step when they do not hold).
* **Verbs.**

  | RestedXP | row |
  |---|---|
  | `.accept Q` | `accept`, `quest_id` Q, the quest name from the `>>` text |
  | `.turnin Q`, `.dailyturnin Q` | `turnin` |
  | `.complete Q,N[,K]` with `.mob <name>` | `kill` bound to `Q/N` (K = the objective's `count`); `npc_id` from the world pass |
  | `.complete Q,N` with `.target <name>`, no `.mob` / `.use` / `.cast` | `talk` bound to `Q/N` (a kill objective makes it a `kill`) |
  | `.complete Q,N` with `.use ITEM` / `.cast SPELL` / `.usespell SPELL` | `use` / `cast` bound to `Q/N` |
  | several `.complete` in one step | each `Q/N` has a row, see *Several objectives* below |
  | `.complete Q,N` alone | typed by the quest's objective: item `collect`, monster `kill`, game object `click`, talk-to `talk`; else `objective` |
  | `.collect ITEM,N[,Q,flags]` | `collect`, `item_id`, `item_count` N (`Q/O` when the flag names one objective) |
  | `.fp <name>`, `.home <name>`, `.buy ITEM,N[,Q,O]`, `.xp L[+x]` | `fpath`, `home`, `buy`, `ding` (`ding_level` L) |
  | `.vehicle`, `.exitvehicle` | an `objective` row with `in_vehicle` / `out_vehicle` |
  | `.skipgossipid ID`, `.gossipoption ID` | `gossip_option_id` on every row of the step |
  | `.chromietime N` | a `talk` row on Chromie (creature 167032) with her "Select a timeline" gossip option 51901 (the row the Zygor Chromie Time guide's dispatch step has), placed before the step's other action rows and gated by a `chromie_policy` condition (`arg1` N, the UIChromieTimeExpansionInfo id): the runtime runs it only when `Bot.ChromieTime.Expansion` resolves to N |
  | `.goto UiMapID,x,y[,radius]` | the point of the step's rows: an action row takes the nearest `.goto` before it, else the first; the radius is `arrive_radius`; a step with no action line is one `objective` walk row per `.goto` |
  | `#completewith L` | the step is `sticky`; the steps after it up to label L (`next` = the following step) list its order in `sticky_orders` when it has a kill row: a `.mob`, or a `.complete` the world pass types as a kill. The runtime works a sticky step on the way by its kill rows only, so a step of only collect, click, talk or use rows opens no window |
  | `.complete` + `.target` in a `#completewith` step with no `.goto`, accept or turn-in | no row when a later step without `#completewith`, shown under no further condition, has the same objective: the addon shows the step as a reminder and never waits on it |
  | `.mob <name>` in a `#completewith` step with no `.complete` | no row: a kill on the way to label L's step, which no objective ends (the step keeps its `.goto` walk) |
  | `.use ITEM` of gear or a bag (ItemSparse `InventoryType` set), no `.complete` in the step | no row: it equips the item, which the bot's gear logic does |

  The quest objective index `N` is the Nth shown objective of the quest (`quest_objectives` by `Order,
  StorageIndex`, hidden objectives skipped), as in a Zygor `|q Q/N`.
* **Location.** A point names a UiMap (`coord_frame` `uimap`, `coord_map` the UiMapID); its percentage converts to
  a world point through `UiMapAssignment` exactly as a zone point does (`loc_source` `zone`).
* **World pass** (`--db`, `resolve_rxp_rows`). RestedXP names creatures and gives no entry. A `kill` row takes the
  creature entries that credit its objective and carry the name (a creature whose `KillCredit` is the objective
  counts), else the objective's own creature, else the name's only entry, else the same-named entries with a spawn
  within 300 yd of the row's point (`npc_ids` when several). A `talk` row whose objective
  is a kill objective is a `kill` row; it stays a `talk` row when no creature that credits the objective spawns (a
  credit-only entry such as `Kill Credit: Council RP` 193016) and a gossip creature of the row's name spawns at its
  point, and takes that creature.
  A `talk` row takes its talk-to objective's creature, else the Zygor name pass (`resolve_talk_npc_names`) binds it. Every other pass (the unspawned kill
  ids, the location fallback, respawn, scripted events, tc-probe) runs on RestedXP rows as on Zygor ones.
* **Scenarios, zones, achievements, spells, quest ids** (each outcome is counted in `coverage.txt`):

  | RestedXP | lowering |
  |---|---|
  | `.isInScenario S[,label]` | the step's `only` condition `in_scenario` (`arg1` S); no id = `in_scenario` with `arg1` NULL (any scenario). A label's jump is the same walk when every step up to the label is skipped outside the same scenario (the compile checks this and counts it), so the label is not compiled as a jump |
  | `.enterScenario S1,S2,..` | the step's `only` condition: not `in_scenario` S1 and not S2 (a skip while inside any listed scenario) |
  | `.scenario stage,idx[,max]` | an `objective` row `Scenario ...` with the `complete` condition `scenario_criteria` (`arg1` ScenarioStep id, `arg2` the CriteriaTree id of the step's idx-th criterion, `arg3` max or NULL). `arg2` comes from the DB2s: ScenarioStep `Criteriatreeid`, then the CriteriaTree rows whose `Parent` is that tree by `OrderIndex` then id, a child with children of its own replaced by them; 0 when the DB2s give none (the runtime then tests the whole step). A `+stage` goal is dropped (complete at once) |
  | `.zone text,M` | an `objective` row `Arrive ...` with the `complete` condition `ui_map` (`arg1` M) |
  | `.zoneskip text,M[+M2/..][,flags]` | the step's `only` condition: not `ui_map` M, M2 (flag 1: `ui_map` M or M2) |
  | `.subzoneskip text,area[,flags]` | the step's `only` condition: not `area_zone` and not `area_sub` of the area (flag 1: either; flag 2 is dropped) |
  | `.achievementComplete id` / `.achievementIncomplete id` | the step's `only` condition `achievement` (`arg1` id): the step shows only when earned / only when not earned. A form with a criterion is dropped: the runtime reads whole achievements |
  | `.achievement text,id` | an `objective` row `Earn ...` with the `complete` condition `achievement`; a criterion form is dropped |
  | `.train text,spell[,flags]` | flag 1 (text only): the step's `only` condition `spell_known` negated (skipped once known; flag 2 reverses it); otherwise an `objective` row `Learn ...` with the `complete` condition `spell_known` (negated for flag 2). The server teaches class spells at level up (`Player::GiveLevel`: `LearnSpecializationSpells`, `LearnDefaultSkills`); the bots have no trainer visit, so a profession spell stays unknown |
  | `.convertquest src,dst` | applied at compile time to the guide's quest ids (the addon applies the table to every quest id of the guide): an `.accept`, `.turnin`, `.dailyturnin`, `.complete` line of `src` becomes a line of `dst` under the conversion's `<<` tag (and the original under the tag no conversion has), and `.isOnQuest` and the like test the converted id the same way |
  | `#requires L` | not compiled: the addon holds the step while step L is active; the runtime finishes or skips every step before it starts the next, and `sticky` is load-only, so the labelled step is never active when the step starts (`coverage.txt` counts whether the label precedes, follows or names no step) |

  A goal row (`Scenario`, `Arrive`, `Earn`, `Learn`) takes the nearest `.goto` before it; a step with no `.goto`
  has no point and the Zygor parser drops a row with no point as prose, so the compile counts that goal as dropped.
* **Not compiled** (each is counted in `coverage.txt`): `.vendor`, `.fly`, `.hs`, `.abandon`, `.reputation`,
  `.subzone` and the like have no verb or condition kind; `.timer`, `.macro`, `.disablecheckbox`, `.line`,
  `.waypoint`, `.unitscan`, `.link`, `#title`, `#arrowtext`, `#hidewindow`, `#optional`, `#loop` are display only; a
  `.goto` beyond the ones a row starts at is a path point (below), not a row; a `.goto` whose zone is not a UiMapID
  is dropped.
* **`#next`.** A value may list alternatives separated by `;` (the addon takes the first that names an active
  guide): the first that names a compiled guide is the guide's `next`, the last when none does. The group before
  the last `\` is the group of that alternative and of the ones after it. `coverage.txt` counts the links that name
  no compiled guide (`rxp_next_unresolved`: the target and whether a guide of that name exists in another group).
* **Class and race variants.** A step with `.complete` lines carrying `<<` tags (one quest per class variant) writes
  its `.mob` / `.use` / `.cast` / talk rows once per variant, each with its own `|q` and its `|only if`; no row is
  bound to the first variant. `.complete` lines with no tag share the step's bound rows. The further objectives of
  one variant, or of an untagged step, are *Several objectives*. A kill row with no quest in a step whose `.xp N,1`
  gate skips it at level N completes at
  `level >= N`.
* **Several objectives** (`rxp_assign_objectives`, in the world pass). Every `.complete Q,N` of a step has a row with
  that quest and objective, except in a `#completewith` reminder whose rows are dropped (above). A kill or talk row goes to the objective its named creature credits, with a copy for each
  further kill, talk-to or progress bar objective it credits; one that credits none of them stays on the step's first
  objective. An item objective that some creature or object loots is a `collect` row with its item and, in `npc_id` /
  `npc_ids` (else `gameobject_id`), those the step names that hold it. Of the objectives no named creature
  credits, one that nothing spawned credits or loots goes to the step's talk rows that credit nothing, and the rest,
  other than lootable items, talk-to and game object objectives, to its use and cast rows (game object ones too when
  the first is one), each in line order. An objective left over is typed by its kind, as `.complete Q,N` alone. In a step with bound rows the added rows are bound too and carry
  the same `complete` condition. The added rows have the step's `step_order`. Without `--db` a further objective
  stays an `objective` row.
* **Hunt points.** A step's `.goto` points no row starts at are `hunt_raw` of the step's `kill`, `collect` and
  `objective` rows (and any bound row), located by `apply_hunt_points` like a Zygor "find more around" point and
  written to `routes_points.sql` (`source` `zygor`). A step whose rows are only `accept` / `turnin` / `talk` keeps
  no point (`goto dropped: a path point of a step with no kill / collect / objective row`).
* **Selection rows** (`bot_guide_map`, source `rxp`; `rxp_map_rows`). `routes.sql` deletes every `source = 'rxp'`
  row and inserts: (a) one race starter per race of a `#defaultfor` header, priority 100000, the band and faction
  the guide's rows carry. The guide is, among the guides listing the race that no other of them names as its
  `#next` for that race, the first by chapter letters (`ab)` before `ac)`), then the longest `#next` chain of
  compiled guides, the `RestedXP Midnight` copy on a tie. A `!Class` of the header becomes one row per class the
  race can be minus the excluded ones (a row's `class` is the one class it is for); a bare class word restricts the
  rows to it. (b) race 0 band rows for the `(a-b)` subgroups `Default`, `Speedrun Route`, `Campaign`, `Alt Leveling`
  and `Sojourner` of `RestedXP Speed Leveling` and `RestedXP Midnight` (not Remix, Loremaster, Delve, Treasure,
  Tips, Pre-, Multibox, Prey, Adventure Mode), band = the label, priority `min_level * 1000 + LEAST(steps, 999)`,
  faction as the bands file derives it. A guide with `#defaultfor` is race-bound and gets no band row. `#disabled`
  (not loaded by the addon), `#internal` (a chain or include target hidden from the guide list) and `#veteran`
  guides get no row; a step's `#veteran` / `#disabled` follow the new-account rule above. `import-routes.sh` sets
  the rxp rows' `kind` to `zone` after its kind derivation.
* **`coverage.txt`** ends with a RestedXP section: per command its occurrences, mapped, dropped and ignored rows
  with the reason of each outcome (`rxp_command` / `rxp_outcome` lines), then per lowered row kind the lines
  lowered, the rows kept and the rows the step-unit binding folded away (`rxp_rows`), the `bot_guide_map` row counts
  with one `rxp starter row` line per race and guide, and the hunt point counts.

## A Zygor step is one unit

A `step` is one objective: action lines (`use the Milly's Fire Extinguisher##58362`) and
a verb-less completion line that carries the quest and the point
(`Extinguish #8# Vineyard Fires |q 26391/1 |goto Northshire/0 54.4,78.6`). The compiler
binds them instead of emitting each line as its own row:

* **Binding.** In a step with at least one `|q <quest>/<n>`, every `use`, `cast`, `kill`,
  `talk`/`speak`/`clicknpc`, `target` and `click` line without a `|q` of its own takes the
  step's first `|q` pair as `quest_id`/`objective_index`, wherever the `|q` line sits.
  Rows stay in line order.
* **A chest feeding a `collect`.** A `click` on a chest (type 3) whose `chestLoot` /
  `chestPersonalLoot` table holds the item of a `collect ...##<item> |q q/o` line of the same
  step is that collect's source, not an objective of its own. It takes that pair as
  `quest_id`/`objective_index` but stays **unbound**: a bound row loops on itself until the
  objective is full, so the collect row (which loots the chest) would never run
  (`click Melithar's Stolen Bag##323+` / `collect 5 Melithar's Stolen Bags##46700 |q 28715/1`).
  The compile prints the count (`chest click(s) left unbound`); without the world DB the
  click stays bound.
* **A collect's wrong item id.** A `collect|loot <name>##<item> |q q/o` line whose objective
  `o` (1-based, `quest_objectives` by `Order, StorageIndex`) is an ITEM objective of another
  item takes that objective's item, before the step is read (so the chest pairing above sees
  it), when the line's item is no ITEM objective of the quest and either the two ItemSparse
  names match ignoring case and punctuation, or the line's id is in neither Item.db2 nor
  ItemSparse.db2 (`collect Ragged Wolf-Hide Cloak##57541 |q 24492/2` -> 49755). A differently
  named item is the objective's source and stays. The compile prints the swaps (`collect
  line(s) took their objective's item`); without the world DB or `--dbc` the ids stay.
* **A collect's count.** A `collect|loot|buy N <name>##<item>` line's leading count is the
  row's `item_count` (an int; NULL when the line has none), written to `bot_guide_step.item_count`
  with `--item-count-column` (like `--pet-action-column` and `--gossip-option-column`; `import-routes.sh`
  passes each flag only when the target DB has the column). It is written on every such row, not only
  when it differs from the quest objective's Amount: a source item (a `use` step's spell consumes
  it) has no objective, so the line's count is the only number the bot has. A swapped item id keeps
  the line's count. Without the flag `routes.sql` is unchanged.
* **A gossip option's text.** A step's `Select _"I challenge you, death knight!"_` line (with or without a
  `|gossip N`) gives its rows `gossip_option_text`: the words verbatim, Zygor colour codes (`|cFFRRGGBB`, `|r`)
  stripped, at most 255 characters, NULL when the step has none. A row's own line text wins, else the step's
  first, as `gossip_option_id` is carried (also on a step with no `|gossip`). This core's world DB holds mostly
  placeholder `gossip_menu_option.GossipOptionID` values, so the text is the hint that matches
  `gossip_menu_option.OptionText`. routes.jsonl always carries it; `routes.sql` writes
  `bot_guide_step.gossip_option_text` with `--gossip-option-text-column`, which `import-routes.sh` passes only when
  the target DB has the column.
* **Point.** The action line's own `|goto` wins; otherwise it takes the `|goto` of the
  step's `|q` line.
* **Completion.** A bound row's `complete` condition is the AND of
  `countremains(q,o) == 0` over every `|q` pair of the step, ANDed with the line's own
  `|complete`. Its `only` condition stays the line's own.
* **The `|q` line.** A verb-less `|q` line of a step with a bound row is not emitted. In a
  step with no action line it stays a walk-to row. `collect N Item##id |q q/o` lines keep
  their own row, and their pair counts for the step.
* **`respawn_s`.** A bound row carries the longest `spawntimesecs` of its target, so the
  runtime can wait for a respawn. The target is the creature or object the step names
  (`kill X##id`, `clicknpc ##id`, `click ##id`, the row's own `npc_id`/`gameobject_id`), else
  the `ObjectID` of the quest objective when its `quest_objectives.Type` is 0 (monster) or
  2 (game object); the objective index is the position in `ORDER BY Order, StorageIndex`,
  the order the core lists `Quest::GetObjectives()`. The value is the maximum over that
  entry's spawns on the row's map within 300 yd of the row's point, else over all of its
  spawns on the map. It needs `--db`; a compile without it emits NULL. The column is
  `bot_guide_step.respawn_s INT NULL`, added by the schema migration.

  An unbound `kill`, `mob`, `talk`, `click`, `use` or `collect` row carries the **shortest** `spawntimesecs` of the
  spawns near its point, since the bot goes on with the first one that is back: those within 120 yd, else within 300 yd,
  else the nearest one on the map. Its target is the row's own creature or object, what drops or sells its item, else the
  quest objective's creature (with those that name it in `KillCredit1/2`), object or item. A spawn of a game event does not count
  beside a permanent one, an object with a negative `spawntimesecs` (it waits for a script) never. NULL: nothing stands on
  the row's map. How many spawns stand near is `spawns_near` in `targets.jsonl`, not a column.
* **`bound`.** `bot_guide_step.bound` is 1 on a bound row: the controller runs the row until
  its `complete` condition holds. It evaluates `complete` only on bound rows; the `|complete`
  of an unbound row is compiled but not evaluated.

The compile summary prints the bound rows, the dropped `|q` rows and the rows with
`respawn_s`.


## The target list

`targets.jsonl` has one line per distinct (`role`, `kind`, `entry`, `map`, `quest`, `objective`) a leveling row of either
source needs. `tools/quest-audit/quest-audit targets` checks it against a world.

| field | meaning |
|---|---|
| `role` | `target` (killed, talked to, clicked, used, collected, or the objective's own), `starter`, `ender` |
| `kind`, `entry`, `name` | `creature`, `gameobject` or `item`; `quest` for a giver neither the addon nor a relation row names. `name` is the addon's |
| `any_of` | other `[kind, entry]` that do as well: the row's further ids, the other givers of the quest |
| `named` | the addon names the entry; false when it comes from the quest objective or relation |
| `quest`, `objective`, `objective_type`, `objective_id` | the row's quest objective |
| `needs` | the guides that need it: `source`, `guide`, `faction`, step `orders`, `points` (hunt points included) |
| `map`, `point`, `area` | the first point |
| `spawns_near`, `nearest_yd`, `respawn_s` | spawns within the respawn rule's reach, yards to the nearest, the shortest respawn |
| `from`, `from_count` | an item's creatures, objects and vendors, the nearest first (at most 12), and how many there are |
| `script_credit` | the C++ scripts that credit the objective |
| `exempt` | why the quest needs no giver |

A number that `|scenariogoal ...##N` gives a row is a scenario criterion and no target.

## Heights

Each leveling row with a point has `world_z`, the height of the floor it means, and `z_source`, the evidence, best first
(`guide_heights.py`). It needs `--db` and the navmesh (`--mmaps`, by default `mmaps` beside the parent of `--dbc`).

| `z_source` | evidence |
|---|---|
| `spawn` | the target's nearest spawn within the row's arrive radius (at least 8, at most 40 yd): the row's own creature or object, the starter or ender, the objective's, what holds the item, the giver of the credit |
| `areatrigger` | the areatrigger that gives the credit, or that the quest objective or `areatrigger_involvedrelation` names, within the same reach |
| `poi` | the client's quest POI height, by the rules of `BotGuideMgr` (`QuestPoiHeight`, `QuestPoiPointHeight`), with a floor within 5 yd of it |
| `spawn_wide` | all spawns of the target within 40 yd clearly stand on the same floor |
| `navmesh`, `navmesh_water` | the point has one floor; the second: only a water surface |
| `step_text` | the point has two floors and the step's text names one (cave, downstairs, underwater, at the top, on the ledge...) |

The first four take the height of the navmesh floor next to them (a spawn's within 8 yd). A target that flies, swims or
hovers away from every floor, or stands where the navmesh has no floor, keeps its own height; `z_mark` is `flying`, `swimming`,
`hovering` or `off_mesh`. "Inside the building" and "upstairs" prove no floor: the navmesh counts a house's base and roof too.

`world_z` is NULL when nothing proves a floor. `floor_unproven.jsonl` lists these places with the reason, the floors there and
the rows with their text: `several_floors`, `no_floor` (the navmesh has none within 4 yd), `no_mesh` (the map has no tiles, as a
transport) and `in_vehicle` (a ride; only a spawn or areatrigger proves its height). A `|notravel` row is treated like any other.

`routes.sql` writes the column with `--world-z-column` (`import-routes.sh` passes it when the target DB has
`bot_guide_step.world_z FLOAT DEFAULT NULL`). A Zygor hunt point without a height gets one by the same rules except the step's
text, in its `z` (`bot_guide_step_point.z`, no flag: the column is part of the table).

## A `use` row linked to its step's `|havebuff` goal

Zygor's `use <item>##<id>` goal has no completion of its own; the step is done by the `|havebuff
<name>##<spell>` goal of the same step. A `use` row with an `item_id` in a step that carries one or more
`|havebuff` goals gets those auras as its `complete_cond` (`bot_condition` kind `aura`; several goals,
such as the `|or` disguise variants, are alternatives, so any one aura completes the row). A `use` row's
own `|complete` stays and is ANDed with the aura. The row also takes the havebuff goal's `|q N` as its
`quest_id` when it has none. The link stays inside one step; `|nobuff` and `|only if not hasbuff` are not
read. `summary.json` counts the linked rows as `use_havebuff_linked`.

## bot_guide_step_jump and accept_or

Zygor's intra-guide jumps and `|or` accept groups. Each step line's `|next "<label>"` / `|next "<guide key>"`
becomes a jump on the step's first row: a `|complete <expr> |or |next` line is checked on step entry and every
skip pass (`on_complete` 0, condition = the expression and the line's/block's `only if`); every other `|next`
fires when the step completes (`on_complete` 1). `|confirm` choices are not compiled except the
`CONFIRM_NEXT_CHOICES` table (Chromie Time: eligibility -> "Yes - Choose a Different Expansion", the Wrath zone
choice -> Borean Tundra, the Cataclysm "Return to Chromie" -> the guide's end, the Dragonflight section -> the
Full Zone intro). A row-less step's jumps fold into the jumps that target it and move to the nearest earlier
step with rows. The accept rows of a step with two or more `accept ... |or` lines (the `'|accept` / `|accept`
alternative lines included) get `accept_or = 1`.

`--sql` writes them to `routes_jumps.sql` (not `routes.sql`; the jumps' conditions are `bot_condition` rows in
`routes.sql`): `TRUNCATE TABLE bot_guide_step_jump;`, one INSERT per jump and the `accept_or` UPDATEs.
`import-routes.sh` imports it only where the table exists and prints `jump rows: N imported, M in
routes_jumps.sql`. The compile prints `jumps: N row(s) (...)`, `jumps with an unresolved label: K` and one
line per unresolved label. Schema: `sql/updates/characters/bots/bots_1_schema_bot_guide_step_jump.sql`
in the framework tree.

## bot_guide_step_point

Hunt points: where else a bound row's targets stand. A zygor point comes from the step block's "find more
around" lines (`[x,y]`, `[x,y] |notinsticky`, bare `x,y`, `[x,y].`, `[Zone/0 x,y]`, `[Zone x,y]`, and the
multi-line `You can find more around:` followed by one `[x,y]` per line); a point without a zone takes the
block's `|goto` zone. It is located like a row (`resolve_zone` + `uimap_world`), dropped when it does not
resolve (`unresolved`) or lies within 30 yd of the row's own point or an earlier point of the row. A bound row
with an `npc_id` and no zygor point gets `source='spawns'` points instead: this server's creature spawns of the
entry on the row's map within 150 yd of its point, greedy-clustered with a 40 yd link, one centroid per cluster,
at most 6, nearest first, the cluster holding the row's own point skipped. Without `--db` there is no fallback.
The fallback keys on `npc_id` only (the quest objective targets are not consulted).

`--sql` writes them to `routes_points.sql` (not `routes.sql`): `TRUNCATE TABLE bot_guide_step_point;` and one
INSERT per point. `import-routes.sh` imports it after `routes.sql` only when the target DB has the table, and
otherwise prints one line saying it skipped. The compile prints
`hunt points: zygor=N spawns=M unresolved=K rows=R`.

```sql
bot_guide_step_point (step_id INT UNSIGNED, idx TINYINT UNSIGNED, map_id SMALLINT UNSIGNED, x FLOAT, y FLOAT,
z FLOAT NULL, source ENUM('zygor','spawns'), PRIMARY KEY (step_id, idx))
```

`step_id` is the row's `bot_guide_step.id` (its index in `records`, as `step_insert_sql` numbers it). `z` is
the spawn centroid's z for a spawns point and the proven floor for a zygor point ("Heights"), or NULL (the runtime
takes the ground height).

## Importing into the server

The compiled route is loaded into the live `characters` database, where the runtime
`BotQuestMgr` reads it. The schema is committed
(`trinitycore/sql/updates/characters/bots/bots_1_schema_bot_*.sql`, also applied by the worldserver
auto-updater); the **data is not**. After the rows, `import-routes.sh` applies two
committed files: `sql/updates/characters/bots/bots_2_data_guide_step_corrections.sql`
(framework tree), the corrections the addons' data needs, and
`trinitycore/sql/updates/characters/bots/bots_2_data_guide_map.sql`, which derives the selection rows
(`bot_guide_map`) from the steps. The import names each statement of the corrections file that matched no row, by line and
quest (`unmatched-statements.py`); it goes on, since such a statement is only out of date. A DELETE that precedes the INSERT
of the same rows, and one of a step's points, path or jumps, is not named.

```bash
# recompile + apply schema + import (one shot)
tools/guide-compiler/import-routes.sh --compile

# import an existing build, or just report the row count
tools/guide-compiler/import-routes.sh
tools/guide-compiler/import-routes.sh --check
```

## Recompile workflow

```bash
./update-client.sh --check      # see if the client/guides moved
./update-client.sh              # reflink the new client
tools/guide-compiler/import-routes.sh --compile
```

## Status

`import-routes.sh --check` reports the imported row counts and `--coverage` the quest/NPC coverage
against the world DB. `BotGuideMgr` selects a route from
`bot_guide_map` by race/class/level band, resolves the Zygor zone coordinates and drives `BotQuestMgr` through
accept/kill/turnin/talk/objective steps, skipping the guide's conditional variants the bot cannot take and timing
out unsupported steps.

**A dungeon or raid body is keyed to its *instance* map from the client's own
finder row.** `bot_dungeon_guide.instance_map` is the
map the run is handed to (`GetDungeonRoute` looks up the instance map), so the
compiler reads it from `LFGDungeons` rather than from the UI-map's world map — for
a dungeon whose UI map hangs off a continent that world map *is* the continent. The lookup is: the guide's own `lfgid=` when it carries
one, else a `_norm_lfg_name` match on the guide's display name and its `|goto`
zone, over the finder rows that are a **place** — `TypeID = 1` (dungeon) **or
`TypeID = 2` (raid)**, both with `MapID > 0`. Two details matter:

* **the raid rows are admitted**: some instances have only `TypeID = 2` finder
  rows (`Icecrown Citadel` on 631), and a raid's only `TypeID = 1` row can be an
  unrelated scenario (`The Eye of Eternity`'s is the mage class-mount scenario on 1729).
* **a leading article is dropped** (`The Violet Hold` -> `violet hold`), so the
  guide reaches the `Violet Hold` finder entries on 608 instead of only the
  `The Violet Hold` Timewalking rows on 1494. When a name spans two maps the row
  with the lowest `DifficultyID` wins — the original instance over its clone.

The UI-map world map is still the fallback when the finder names nothing (and the
only source for a floor's coordinate rectangle either way).

**A dungeon body's boss rows resolve their creature entry from the name.** The dungeon parser keeps `##<entry>` where Zygor writes it
(`kill 1 Viscous Fallout##7079`), but the outcome line it writes after the bosses
(`Defeat Viscous Fallout |scenariogoal 24959`) carries no id — and a summon-only
event boss carries none anywhere (`Defeat Grubbis |scenariogoal 24958`; Gnomeregan's
Grubbis is 7361 with no `creature` row). A NULL `npc_id` makes the runtime unable to
kill-gate the step, so `resolve_dungeon_npc_ids()` fills it against the world DB,
with the same evidence order `resolve_click_object()` uses for gameobjects:

1. a name exactly one `creature_template` entry carries — that entry (Grubbis 7361);
2. a name several entries carry — the one whose `creature` row lies on the step's
   own instance map, nearest its point within `GUIDE_NPC_SPAWN_MATCH_RADIUS`
   (`Hogger`: 448 in Elwynn, 46254 in The Stockade → 46254);
3. otherwise left NULL, counted, and named in `coverage.txt`
   (`kill steps with no npc id: …`) — raid bosses whose many templates share a name
   and have no spawn at all, and Zygor's prose ("the 4 enemies in the room").

The fill runs before the cross-file dedup (which keys on `npc_id`), so a boss's
id-less twin collapses into its id-bearing row and a compiled guide holds one kill
row per boss per order.

**And a kill line's `##<entry>` is checked against the spawn table too.** Zygor
writes the entry the guide was authored on, and that entry can be a
`creature_template` row with **no `creature` row on any map** - `kill 1 Ol'
Waxbeard##210149` against the 210153 Darkflame Cleft actually spawns - which
leaves the step as un-killable as a NULL id does. `resolve_dungeon_kill_ids()`
runs immediately after the fill above and repoints such a row to the same-named
entry spawned on the row's own instance map, nearest the row's own point when
several spawns share the name (the encounter markers below take precedence over
that distance); the replaced id stays on the row as `npc_id_zygor`
for the report. Only a *phantom* - no `creature` row on **any** map - is treated
as stale: an entry spawned on another map, or a shared or
scripted spawn, is a real creature (a guide-keying question). A row that resolves to nothing keeps its entry and is flagged
`npc_id_unspawned`, counted on stdout (`dungeon kill ids repointed off an
unspawned entry: …`) and named in `coverage.txt` - a map-wide spawn gap
(The Dawnbreaker's three kill rows) or a summon-only boss whose name no spawn
carries. Two same-named spawns and no `world_x`/`world_y` on the row is the same
flag, never a guess.

**A spawned entry can be the wrong entry too: the same-named *decoy*.** 2515 step
2 kills `199614 Telash Greywing`, and that entry *is* spawned on 2515 - so the
phantom rule above keeps it - but it is scenery: no `ScriptName`, `unit_flags`
832 (`IMMUNE_TO_PC|IMMUNE_TO_NPC`), the boss's display model, ~50 yd above the
arena (`trinitycore/src/server/scripts/.../azure_vault.h:45-54`), while the
encounter is 186737 (`boss_telash_greywing`, `creature_template_difficulty.LootID`
186737). Both spawn on the map, so `resolve_dungeon_kill_ids()` ranks the
candidates - the same-named entries this map spawns, plus the row's own entry
when it spawns here - by `creature_template.ScriptName` first, then that
`LootID`, then the spawn nearest the row's own point, and repoints only when the
order names a single entry; the row is flagged `npc_id_decoy` and its old id
stays on it as `npc_id_zygor`. Two marked candidates, or none, keep the row where
it was - flagged `npc_id_marker_ambiguous`, counted on stdout
(`dungeon kill ids repointed by the encounter markers: …`) and named in
`coverage.txt` - because guessing between two scripted twins is worse than the
decoy.

**A kill/mob line can name an entry no map spawns while the quest's own objective creature
does: `kill-id-overrides.tsv` repoints it.** `kill 6 Crazed Leper Gnome##46391 |q 27670/1`:
46391 is a `KillCredit1` alias with 0 spawns, the objective creature 46363 (same name) has 40, and the
bot hunts only `step.NpcId`. `kill-id-overrides.tsv` is hand-kept, read like `zone-map-overrides.tsv`
(columns: guide glob, quest id, objective index, zygor npc, our npc, reason). A matching kill/mob row
gets `npc_id` = our npc and keeps the Zygor id as `npc_id_zygor`; stdout says
`kill ids repointed by kill-id-overrides.tsv: N` and prints an unused line as `STALE kill-id override`.
A line rewrites one row, so a step that compiles to two rows takes two lines.
Its rows are **hand-checked, not derived**. A line is added only when all four hold:

1. the Zygor npc has 0 spawns and the candidate spawns (the candidate is the quest objective's creature
   when it spawns, else the spawned creature whose `KillCredit1/2` is that objective);
2. the candidate's `creature_template.name` equals the Zygor npc's name (and the Zygor line's text);
3. the candidate spawns on the row's map within 300 yd of the row's own point;
4. RXP's line for that quest/objective, if RXP has the quest, names the same creature.

Two candidates that both pass with no single nearest count as a failure. The candidate query is in the
file's git history (`git log -- tools/guide-compiler/kill-id-overrides.tsv`).

**A leveling kill/mob row no override line covers is resolved from the world DB**
(`resolve_unspawned_kill_ids`, with `--db`, before the location fallback). Zygor names the retail creature;
this world can lack its spawns (`kill Ale-Addled Hozen##57672, Mischievous Virmen##57671 |q 30075/1`:
57672 has 0 spawns here, 24 on retail). A row whose `npc_id` has no spawn takes, in order:

1. `line_id` - the line's own other `##id` (`npc_ids`) that spawns nearest the row's point (line order
   when the row has no point or none of them spawns on its map); it becomes `npc_id`, first in `npc_ids`;
2. `objective_credit` - the creatures whose death credits the row's objective (`|q Q/N`, counted over the
   objectives that are not HIDDEN): a MONSTER objective's ObjectID, or for a PROGRESS_BAR objective the
   ObjectIDs of the quest's PART_OF_PROGRESS_BAR MONSTER objectives. A creature credits one when it names
   it in `KillCredit1/2`, or is that entry and carries the row's npc's name (a spawned objective entry of
   another name - Xuen for "Spirit of Hatred", a credit stalker - is what the script credits, not a
   creature to fight). Those spawning on the row's map within 300 yd of its point become `npc_ids`,
   nearest first.

**A kill/mob row of a duel step is repointed to the talked-to npc** (`resolve_credit_caster_kill_ids`, with `--db`,
before the pass above and the scripted-event pass, which then read the new `npc_id`). The row's step has a talk row
bound to the same quest and a MONSTER objective at the row's `|q Q/N`; the talk npc's own script casts a spell with a
KILL_CREDIT (90) or KILL_CREDIT2 (134) effect whose MiscValue1 is that objective's ObjectID (`--dbc` SpellEffect);
and its `creature_template` name equals the kill row's npc's. "Its own script" is the SmartAI rows of the entry
(source_type 0, plus the action lists of source_type 9 it starts through action 80/87/88) with cast action
11/85/86/134 naming the spell, or the C++ struct the entry's `ScriptName` names (the class or its `<name>AI`, under
`--tc-src`, enum constants resolved from the file) with a `CastSpell`/`DoCast` of it. `kill Death Knight Initiate##28392+`
with `talk Death Knight Initiate##28406` (12733/1, "Defeat 5 Death Knights in a Duel"): 28406 is the duel opponent
and casts 52994 (KILL_CREDIT2 on 29025) on the player at its defeat; 28392 only spawns in Acherus. The row takes
`npc_id` 28406, keeps 28392 as `npc_id_zygor` and says `kill_id_how = credit_caster`. A talk npc of another name,
or one whose script casts no credit spell for the objective, leaves the row alone. stdout counts the rule as
`credit_caster=N` on the `kill rows off an unspawned npc:` line.

A row whose Zygor step has a click/talk/use row bound to the same quest is left to the scripted-event pass
(`event_step`): that row starts the event (44815's Telemancy Orb makes the Loyalist Sycophants attackable).
A repointed row keeps Zygor's id as `npc_id_zygor` and says which rule in `kill_id_how` (routes.jsonl
only). A row neither rule resolves keeps its id and carries `kill_credit_unresolved` (the reason).
`coverage.txt` names a row whose objective a spawned creature does credit outside the test
(`kill_credit_unresolved:nearest_creditor_<N>_yd`, `creditor_off_map`, `no_point`) and only counts the
rest (`no_spawned_creditor`, `not_a_kill_objective`, `no_objective`, `event_step`: mostly creatures only a
script summons). stdout prints every count on the `kill rows off an unspawned npc:` line.

**A kill/mob row on a kill-credit entry becomes the action that gives the credit** (`resolve_credit_givers`, with `--db`,
after the location fallback). The addon names a MONSTER objective's ObjectID, often an invisible credit creature. A row
qualifies when no creature of its entry that can be fought spawns within 120 yd of its point (a trigger, an uninteractible
creature, and a faction 35 or immune one without a script cannot be fought) and its step has no `use` row of an item whose spell
gives the credit. `load_credit_givers` reads what gives each credit:

| source | row |
|---|---|
| SmartAI gossip select / hello, spell click, an `npc_spellclick_spells` spell, a C++ `OnGossipSelect` / `OnGossipHello` / `OnSpellClick` | `talk` |
| a gameobject's SmartAI, use spell (goober, chest, spellcaster) or C++ hook | `click` |
| SmartAI out-of-combat sight or a timer that credits players near, an areatrigger's SmartAI | `objective` at the place |
| a creature that names the entry in `KillCredit1/2`, SmartAI death or health, a C++ `JustDied` | `kill` |

SmartAI credits by action 33 or by casting a spell with a KILL_CREDIT effect (through trigger and force cast effects two
levels deep); its links and action lists are followed back to the event that starts them. The givers with the row's own
creature name come first, unless only another one stands at the point itself; then the nearest within 300 yd. Same-named
givers become `npc_ids`. The addon's point stays unless the giver's spawn lies farther from it than a walk to it ends.
`credit_giver` names the source and `npc_id_zygor` keeps the entry (routes.jsonl only).

The row stays, with the reason in `credit_giver_unresolved`, when the runtime finds the giver of a kill row by itself
(`runtime`: a gossip hello within 40 yd, a spell click within 400, a point inside the range of a sight, timer or
areatrigger credit; a gossip option and an object are always named), when its step uses the item that credits
(`step_item`), when the nearest giver is a creature to kill (`creature_dies`), and for `giver_ambiguous` (another kind of
giver within 10 yd of the nearest, or an unnamed one of several beyond 60 yd), `giver_far`, `giver_unspawned`, `no_giver` and `no_point`. `coverage.txt` counts every reason and
lists the last five kinds, one line per objective and creature.

**A talk row takes the gossip option that credits its objective** (`fix_talk_options`) when no menu of its npc offers the
addon's, or when SmartAI credits by another option of the npc's own menu. An option that credits another objective of
the quest, one the guide has no row for, moves the row to that objective.

**A row's `|q Q/N` follows the quest's present objectives** (`fix_objective_numbers`). Past the last objective, the row
takes the number of the one objective its creature, object or item is, or it is dropped when its guide has a row for a
present objective (`use` and `cast` rows stay). A `collect` row also takes its item's number when N is another item's.

**A click row of an item objective names the object that holds the item** (`fix_click_item_objects`): the holder of the same
name nearest the point within 300 yd, when the row's own object neither holds it nor has a spell or script.

A prose kill line whose own text names no id takes its ids from its `|kill` segment
(`Kill Deeps enemies around this area |kill Deeps Larva##215733,Deeps Spitter##215735`).

**`guide_text` is the guide's own line, for the run's chat.**
`line_prose()` strips the directives (`|q`, `|goto`, `|only if`, `|scenariogoal`,
`|grouprole`, the colour codes), a kill line's leading count and its `##` suffix,
and keeps everything else verbatim — so `Click here to skip Bael'Gar` and a `|tip`
payload survive (except the human-facing sentences the quest-text rule below removes,
`Follow the path` and `Press _I_ and queue for The Stockade` among them). The count
strip is limited to the acquisition verbs on purpose: `Phase 2 will start` and
`WAVE 3` are prose. `BotGuideWalkOrders::GuideChat` says it (`Bot.Dungeon.GuideChat`).

**The guide's human-facing rows are removed at compile time.**
`GuideChat` says a step's `guide_text` and every `tip` row out loud, and some of
those rows are written for a person looking at the guide addon's own UI rather than
at the game: *"Opening the world map will display an ant trail guiding you through
the current floor"* is a **Zygor feature** (the trail is drawn by the reader's own
Zygor install, so the sentence is addressed to that install), and *"Press _I_ and
queue for …"* is the addon's pre-instance instruction. A bot has neither surface,
so the sentence is removed where it is compiled — not filtered from the chat at
runtime and not behind a switch: the data is what should not exist. `human_facing_rule()` names the pattern that caught a sentence:

| rule | what it catches |
|---|---|
| `ant-trail` | the addon's own map overlay ("Opening the world map will display an ant trail …") |
| `world-map`, `mini-map`, `map-look` | the map or minimap used as a place to *look for markers* ("On your minimap.", "Refer to your map to locate them.") |
| `queue-ui` | the finder's queue/group UI — the dungeon lead-in family (`DUNGEON_LEAD_IN_RE` covers the "Press _I_ and queue" / "enter the dungeon with your group" spellings) |
| `guide-link` | the addon's own guide window or its linked video ("use the dungeon guide", "we have a comprehensive video guide …") |
| `path-prose` | the bare "follow the path" navigation sentence the addon's arrow carries (names no creature, spell or mechanic) |

A matched `tip` row is **dropped**: `action = 'tip'` carries no target, and
`IsActionableGuideStep` (`BotGuideWalkOrders.cpp`) returns false for `Tip`, so the row is only
its sentence. A matched row the run *acts on* — an `objective` waypoint with
coordinates, or a `kill` — keeps its row, its target and its point and only loses
`guide_text`, because the guide walk is not this rule's surface. `finish()` prints the coverage line (`tip rows dropped: N`),
the per-rule counts and the distinct wordings caught, so the blast radius is
visible every run and a wording that is really a tactic shows up in that table.

## Ahead-of-time placement of leveling steps

The compiler, not the server, turns a Zygor `|goto <zone>/<floor> x,y` into a map id and world
position. The runtime reads the columns and does no AreaTable-name lookup.

Pipeline: `(zone, floor)` -> UiMapID by Zygor's own table (`Libs-Retail/LibRover-1.0/data.lua`:
`["Zone"] = {[floor]=UiMapID}`; the parser also takes `['Zone']`, a trailing `-- comment` and the one
`default=<floor>` field, `Dalaran L`) -> `UiMapAssignment` + `uimap_world` (percent 0..100) ->
`(map_id, world_x, world_y)`. Resolution order: (1) exact LibRover key; (2) the name minus one lone
trailing capital (`Foo L` -> `Foo`) when that is a key; (3) rows of `zone-map-overrides.tsv`
(`guide_glob zone floor uimap_id reason`, floor `*` = any). A floor the zone lacks resolves only for a
one-floor zone. A zone nothing resolves makes the compile print a per-guide list and exit 1;
`--allow-unresolved` continues with `loc_source='unresolved'`. Override rows no step used are printed as
`STALE`. A numeric zone (`|goto 718 x,y`) is a bare UiMapID; the two that occur are override rows.

**A dungeon row carries its floor, its conditions and its walk.** A row with a point (`world_x/y`) also stores
`map_id` (the instance map), `loc_uimap` (the floor's UiMap) and `loc_source='zone'`, so the runtime's
`HasCoordinate()` holds and the floor resolver runs; a row with no point keeps those NULL (acts where the bot
stands; `'stand'` is the leveling resolver's own verdict). A `|goto Zone x,y` with no floor is floor 1. A
dungeon row's `only_cond` is the same `bot_condition` id a leveling row's is (the block's standalone `|only if`
and the line's own); `heroic_dung()` compiles to the kind `heroic_dung` (no argument). Zygor `path` lines
(`path<TAB>x,y<TAB>Zone/N x,y`) compile to ordered `bot_guide_step_path` points, each on its own floor in world
coordinates, on the step's first located row (a block with only a path hands its points to the next row of the
guide). `--sql` writes them to `routes_paths.sql` (`TRUNCATE TABLE bot_guide_step_path;` and one INSERT per
point); `import-routes.sh` imports it only where the table exists and `--check` prints its row count.
A dungeon step whose walk Zygor has no `path` for takes hand-kept points from `step-path-overrides.tsv`
(`guide_glob kill_ids idx x y uimap_id source`; world x, y; `uimap_id` is the floor and has to be a floor of the
instance map; `0` stores `loc_uimap` NULL, no floor). The rows of one (guide, kill ids) pair are a block that replaces the Zygor path points of the
step whose kill row carries one of the ids (a step without a block keeps its compiled path); a block no step
used prints as `STALE step-path override`, and the summary prints `dungeon step paths replaced by
step-path-overrides.tsv: N step(s)`. A dungeon
title registered by both faction files with identical bodies compiles once as `Both`; with differing bodies it
compiles as two copies (faction `Alliance` and `Horde`, the second appended after every other row), listed in the
compile output.

A dungeon whose instance map has a native guide file (`dungeon_guides/*.guide`, `tools/dungeon-guide/README.md`) is
skipped: no `bot_guide_step`, `bot_dungeon_guide`, `bot_guide_step_path` or `bot_instance_route` row for it, and the
summary prints `native dungeon guide: skipped the Zygor guide ...`. `routes.sql` therefore deletes the rows that are
not native (`bot_guide_step` / `bot_dungeon_guide` with `source <> 'native'`, `bot_instance_route` of the non-native
maps) instead of truncating, and the step-side tables (`bot_guide_step_path` / `_point` / `_jump`) delete
`step_id < 1000000000`; a Zygor id at or above that (the native range) stops the compile.

`bot_guide_step` columns filled for leveling rows only (dungeon rows carry `instance_map`, `floor`,
`world_x/y`, `map_id`, `loc_uimap`, `loc_source` and `only_cond` instead):

```sql
ALTER TABLE bot_guide_step
  ADD COLUMN map_id INT NULL, ADD COLUMN area_id INT NULL, ADD COLUMN loc_source VARCHAR(12) NULL;
-- world_x / world_y / floor already exist (floor = Zygor's floor index for a zone step)
```

* `map_id` the assignment's MapID; `area_id` its AreaID when non-zero else NULL. This is the
  assignment's area, NOT the area at the point: a whole-map box has AreaID 0 and the true area of a
  coordinate needs terrain data the compiler does not read.
* `loc_source`: `zone` (LibRover), `manual` (override row), `inherited` (taken from the located row of
  the SAME step: same source+guide+faction+step order; never from another step), `unresolved`.
  NULL = no point in the whole step, unless the location fallback below ran.

**Location fallback.** A leveling row still at
`loc_source` NULL/`unresolved` after inheritance is placed in this order, and a compile without `--db`
leaves NULL/`unresolved`:

1. `npc`: a spawn of the row's `npc_id`; else, for accept/turnin, of the quest's `creature_queststarter`
   / `creature_questender` creatures. The spawn nearest the row's anchor (the nearest-by-step-order
   located row of the same guide) on the anchor's map; with no anchor, the first spawn when the NPC has
   exactly one map. `area_id` stays NULL.
2. `poi`: `quest_poi` + `quest_poi_points` of the quest: objective `objective_index - 1` (the DB is
   0-based), else the quest-wide blob (`ObjectiveIndex` -1); the centroid is the mean of the blob's
   points, the map is `quest_poi.MapID`; a blob on the anchor's map wins.
3. `stand`: no coordinates at all; the bot acts where it stands.

A turn-in of an auto-complete quest (`quest_template.Flags & 0x10000`, Zygor's "Click the Complete Quest
Box") skips 1 and 2 and is placed `stand`: the bot submits it from the quest log with itself as the
source, so its ender's spawn is never needed. The compile line counts them as
`auto-complete turn-ins as stand=N`.

An `accept` row that 1 does not place, whose quest has a creature starter of which none has a spawn (a
summoned companion) and no gameobject starter, skips 2 and is placed `stand`: the runtime finds a summoned
starter around the bot, and the quest POI is usually the turn-in's place. The compile line counts them as
`accepts of summon-only starters as stand=N`.

The compile prints the counts (`npc=, poi=, stand=`) beside the existing `zone/manual/unresolved/inherited`.

**Instance entrance and exit.** A guide line with a map-only goto and `|noway` or `|c`
(`Enter the Deadmines |goto The Deadmines |noway |c`) is kept as a row when the name is an instance in the
client's finder table, and so is any such line after it up to the next (`Leave the Deadmines |goto Westfall/17
|noway |c`). With `--db` the compiler places them from `areatrigger_teleport` + `world_safe_locs` and the
client `AreaTrigger` (the source map):

* enter: the target of the trigger whose target map is the instance; with several, the one whose source
  trigger is on the map the previous located row stands on, nearest to that row. `map_id` = the instance map.
  The row is kept only when that source trigger lies within 40 yd (2D) of the previous located row, i.e. the
  guide walked to the entrance portal; otherwise (a Group Finder queue: `Enter the Auchindoun Dungeon
  |goto Auchindoun/1 |noway |c`) the line, its context and its leave line stay dropped. Without
  `--db` every enter line is dropped.
* rows inside with no point of their own (`use the Incense Burner`) take that entrance (`inherited`), and the
  location fallback keeps them on the instance map: a `quest_poi` or spawn on another map is never used for them.
* leave: the target of the instance's own exit trigger (source map = the instance) onto the map the goto
  names, so arriving there is the completion. `no_walk` and the `|c` condition are unchanged.

The entrance / exit row's `loc_source` is `manual` (the column is an enum; no new value). A kept leave row nothing
resolves is `unresolved`. The compile prints each placed row
(`instance transition: ...`) and `coverage.txt` lists them (`instance_transition:` lines, `UNRESOLVED` with
the reason). A map-only goto on a name that is no instance and outside one (`Leave the Lost Isles |goto Durotar`)
stays dropped, as does one with no `|noway` / `|c` (`Enter The Rookery Dungeon |goto The Rookery/5`).

**Step conditions.** Every compiled condition - a step's `only` / `complete` and a travel
edge's gate (tools/travel-compiler) - is rows of ONE table, `bot_condition (owner, cond_id, alt, kind, arg1, arg2,
arg3, op, negate, raw)`, keyed by a content hash (`condition_key` / `condition_id`: same rows, same id, one copy).
A leveling step names its conditions with the columns `only_cond` / `complete_cond` (NULL = none) and `future`
(`|future`); `routes.sql` replaces only the `owner = 'guide'` rows (INSERTs after the step INSERTs). routes.jsonl
carries the rows as `conditions` on each record (with `role`). The DDL is the server side's.

**One parser for both Zygor environments.** A guide `|only if` is Lua Zygor `loadstring`s into
`ZGV.Parser.ConditionEnv` (Parser.lua:1513 MakeCondition; a miss falls through to `_G`, :1507); a LibRover travel
`cond` is Lua in LibRover's `cond_env` (LibRover-1.0.lua:745-765, `__index=_G`). `compile_condition` parses that
Lua once (`_CondParser`, after Zygor's own race/spec/class-word grouping, Parser.lua:1536-1551) and types every
call through ONE spelling table, `COND_CALLS` (ConditionEnv names, cond_env names, the WoW API both reach). All
that is static is resolved here, before runtime, the way mmaps are generated offline: names -> ids, map-art
phases -> PhaseIDs (UiMapXMapArt.db2), event names -> `game_event` ids (`COND_EVENTS`), named phases
(`COND_PHASES`) -> their quest/POI/level tests, server-less features -> constants. Constants fold away (a step
whose `only` folds false gets one `never` row; true = no row), and an alternative that holds a test and its
negation is pruned (a contradiction folds to false). The server evaluates only live facts of the real Player.

* `role`: `only` (`|only if`, or a line that is only `only if ...`, which gates every record of its step
  block), `complete` (`|complete`), `future` (`|future`). An inline directive attaches to its own line's
  record; several `only if` on one record are ANDed.
* `alt` / shape: OR of ANDs. Rows sharing (step_id, role, alt) are ANDed, the alts of a (step_id, role)
  ORed. `not` is pushed onto the tests (`negate=1`); `not (a or b)` is one alt of two negated tests.
* `kind` (one row = one test; `arg1/arg2/arg3/op`; `negate` as written):
  * quests and counts: `quest_completed`/`quest_active`/`quest_ready` (`completedq`/`haveq`/`readyq`, arg1 =
    quest; several ids are an OR, Parser.lua:593/647/664, and `completedq`/`haveq` expand a quoted `'a-b'` range
    to its ids (Parser.lua:295 ParseRanges); `completedallq(a,b)` is an AND inside one alt;
    `questpossible(q)` / bare `questpossible` (the record's own quest) = `quest_active`), `currency` / `item`
    (`curcount` / `itemcount`, arg1 = id, op + arg2 = count; a bare call means `> 0`; a multi-id `itemcount` is
    the sum, so `>= 1` / `> 0` is an OR of the items' `> 0` tests, `== 0` their AND negated, any other number is
    unparsed), `money` (`GetMoney()`, op + arg2 = copper), `currency_max` (`curmax(c) OP n`), `objective_remaining` (`countremains(q,obj) OP n`:
    arg1 = quest, arg2 = objective index, **arg3 = n**, op), `renown` (`factionrenown(f) OP n`).
  * who: `faction` (0 = Alliance, 1 = Horde), `race` (ChrRaces id; a faction-split race is an OR of its
    ids), `class`, `spec` (ChrSpecialization id; a bare `Frost` is the OR of every Frost spec, which is
    the addon's meaning, `Augmentation Evoker` is spec AND class), `gender` (arg1 = 2 male / 3 female),
    `level` (op + arg2), `skill` (SkillLine id, op, arg2; `hasprof(p[,n])` = `>= n`, bare `> 0`),
    `reputation_rank` (arg1 = Faction id, op, arg2 = the standard standing Hated=1 ... Neutral=4, Friendly=5
    ... Exalted=8) and `reputation_value` (`ZGV:GetReputation(id).friendRep` = the friendship points).
  * where/what state: `area_zone` / `area_sub` (AreaTable id, resolved from the name; a name shared by
    several areas is an OR of them), `aura` (`hasbuff`, arg1 = spell id, arg2 = stacks when given),
    `wmo_area` (arg1 = a WMOAreaTable id: a `subzone` name no AreaTable row has is the minimap text of a room
    inside a building; the lowest id of that name, and the server compares the current room's name with it),
    `in_vehicle`, `in_scenario` (`inscenario` / `inscenario(id)`, Parser.lua:964; arg1 = scenario id or NULL), `scenario_criteria` (`scenariocriteria(step, tree[, max])`, the RestedXP `.scenario` goal: arg1 = ScenarioStep id, arg2 = CriteriaTree id of the step's criterion or 0 for the whole step, arg3 = max or NULL; true while the bot's scenario is the step's and the step is done, a later step is current, or the criterion is complete / its progress is arg3), `walking` (not flying), `indoors`, `chromie_time` (arg1 = UnitChromieTimeID, NULL = any), `chromie_policy` (arg1 = UIChromieTimeExpansionInfo id: true when `Bot.ChromieTime.Expansion` resolves to it; the RestedXP `.chromietime N` row),
    `achievement` (arg1, arg2 = criteria or NULL), `phase` (arg1 = PhaseID: a map-art phase `C_Map.GetMapArtID(uimap)
    == art` resolved through UiMapXMapArt; the art without a phase is NOT any of the other arts' phases; the
    quest-defined phases expand to `quest_*` rows), `spell_known` (`knowspell` / `IsSpellKnown` / `IsPlayerSpell`),
    `game_event` (arg1 = world.game_event eventEntry, `isevent` / `ZGV:FindEvent`), `player_condition` / `world_state_expression`
    (arg1 = PlayerCondition / WorldStateExpression id: an AreaPOI, `IsPOIActive` / `areapoi`, is resolved to the two
    the client shows it by, AreaPOI.db2 Field8 / Field10), `ui_map` (arg1 = the player's UiMap, `ZGV.CurrentMapID ==`).
  * `never`: the whole condition folded to never true (`covenantfeature`, `hasfollower`, `torghast`, `garrisonlvl`,
    `hasbuilding`, `hasblueprint`, the covenant words, literal `false`, the battle-pet calls `haspet` / `activepet` /
    `petlevel` (= 0, so a Snail Racing step gated on a pet is skipped), a Grand Commendation's
    `ZGV:GetReputation(x).hasBonus` (the server never sets the bonus), a quest call with no ids `completedq(,,)`,
    ...); `raw` keeps the text.
  * `always`: a `complete` expression that folds true (`|complete true`): Zygor marks the goal done at once
    (Goal.lua:3664), so it is one row, not "no condition"; `raw` keeps the text. An `only` that folds true is no row.
  * `future`, `unparsed`.
* Names resolve at compile time from AreaTable / Faction / SkillLine / ChrSpecialization (zones through
  LibRover first, like `|goto`). A name nothing resolves is listed and fails the compile (unless
  `--allow-unresolved`); `condition-name-overrides.tsv` gives it ids by hand, or `none` (= stays an
  `unparsed` row on purpose); a row no condition used is reported STALE.
* `ditto` = the goal above's `only if` (recursively), `default` = `not (` every conditioned sibling goal's
  `only if` `)` (Goal.lua:3536-3545); a `default` too wide for the 16-alt DNF product is one `unparsed` row `default`
  and is counted. `|sticky` (any form) is the step column `sticky` (a standalone `|sticky` line marks its
  whole block); it is not a condition. A standalone step gate is the line `|only if <expr>` (Parser.lua:2335).
* `unparsed`: whatever `COND_CALLS` does not type (`questactive` - task-quest availability, Parser.lua:1089, not `haveq`'s in-log test, Parser.lua:664 -, `dist`,
  `goaltype`, `questonmap`, a quoted `completedq("q/obj")`, ...): the row keeps the atom's Lua text
  in `raw`. An expression that does not tokenize/parse, or whose DNF passes 16 alternatives in an AND's product
  (128 in a plain OR, such as a long quest list), is ONE
  unparsed row holding the whole text. Nothing is dropped and the compile never fails on a condition.
  The compile prints the role x kind counts and the top unparsed names.
* `routes.sql` of this compiler needs that DDL first (the INSERT names the columns).

**Starter guides' selection rows.** The compiler owns every `bot_guide_map` row whose guide starts
`Leveling Guides\\Starter Guides\\`: `routes.sql` ends with `DELETE FROM bot_guide_map WHERE guide LIKE
'Leveling Guides\\\\Starter Guides\\\\%'` and one INSERT per row of `STARTER_ROWS` (pinned by a test: allied races, Earthen, Haranir, Dracthyr, the
Death Knight / Demon Hunter starters, Exile's Reach), plus a `bot_guide_class` row for each class-gated starter guide the derivation missed (the loader
lets `bot_guide_class` win over the column an import rewrites). The selection file
(`trinitycore/sql/updates/characters/bots/bots_2_data_guide_map.sql`, re-applied whole and
idempotent) spares that prefix in its race-0 DELETE, writes `Earthen Exploration Leveling (10-71)` for races
85 and 84 instead of race 0, and keeps each generated row's `kind` across its DELETE + INSERT.

**Markup in names.** Zygor directives (`|q`, `|goto`, `|scenariogoal`, `|scenariostage`, `|complete`,
`|only`, `|count`, ...) and a leading `#N#` count never reach `npc_name`. `|q <id>[/<n>]` and `|goto`
already have columns (`quest_id`, `objective_index`, the coordinates); when the cut text held anything
else, the original text is kept in `guide_text`.

**`--check-report`** (SELECT-only through `--db`; written to `<out>/check-report.txt`): (i) accept/turnin
points against the nearest spawn of the quest's creature starter/ender on the converted map (median and
counts within 5/15/50/150 yd; givers spawned only on other maps are listed, Zygor's map is kept);
(ii) kill/talk creature or click object against its nearest spawn on that map (outliers > 150 yd,
report only).

**Scripted-event steps** (`--scripted-events-report`; SELECT-only through `--db`, reads the DB2s through `--dbc` and
the C++ scripts under `--tc-src`, default the main checkout's `trinitycore/src` found through git so a worktree
works; written to `<out>/scripted-events.txt`). Some steps cannot be done by acting on what they name: the quest
credit arrives through a scripted event the bot must start, hold through and only then act on. "Watch the
dialogue" is only a hint (it is flavour on most talk steps); the decision is server data. A step with a `|q Q/N`
goal (or a `use` row on a quest with no objectives) is a candidate when the credit is a proxy: the quest has no
`quest_objectives` rows, or objective N (monster, item, gameobject, talkto) has an ObjectID the step does not
name (a named creature's KillCredit1/2 counts as naming it; an item objective is met by a named item, creature
or object). A `use` whose item spell is itself the credit (KILL_CREDIT 90/134 for the ObjectID, QUEST_COMPLETE 16)
is not an event. Each candidate resolves, with nothing committed as a table, to four fields on its `routes.jsonl`
records plus `event_ref`, the place the hold was read:

* `event_trigger`: `use:<item>` (the step's use row), `talk:<npc>` / `click:<go>` (the step's rows), or
  `areatrigger:<id>` (a DB2 AreaTrigger on the step's map whose box/sphere holds the step's resolved world point,
  tested in 2D the way `Position::IsWithinBox` does, and that has `areatrigger_scripts` or SmartAI source_type 2
  rows); `at_spawn:<SpawnId>` (a `world.areatrigger` spawn on the step's map, joined to its
  `areatrigger_create_properties` row, whose shape holds the step's resolved world point in 2D the way
  `AreaTrigger::SearchUnitInSphere` / `SearchUnitInBox` do - a sphere has radius `ShapeData0`, a box has HALF extents
  `ShapeData0..2` turned by the spawn's `Orientation` - and that has a script: a `ScriptName` on the spawn or its
  create properties (a C++ `AreaTriggerAI`), or SmartAI rows of the template id with `source_type` 11 (template not
  custom) or 12 (custom), the types `SmartScript::OnInitialize` picks for a spawned areatrigger); `unknown` when none
  applies. A plain `objective` row (a `|q Q/N` goal at a point naming no npc, object or item) is a candidate when a
  scripted DB2 areatrigger or a scripted spawned areatrigger holds its point. When a DB2 `areatrigger:<id>` and a spawn
  both hold the point, the DB2 trigger wins if its hold is anything but `none` (the server already runs that kind); a
  DB2 trigger with no scene yields to a spawn that has one. `at_spawn` rows reach `routes.sql` under the same
  `event_in_scope` rule; the server's executor does not read the kind yet.
* `event_hold_ms` + `event_hold_src`: `smartai` (the timed action list the trigger's smart rows start, delays
  `event_param1` summed, nested lists added; a random list is unresolved; an areatrigger whose own rows hold no
  scene follows the spell its smart rows cast - CAST 11, SELF_CAST 85, CROSS_CAST 86, INVOKER_CAST 134 - through
  `TRIGGER_SPELL` 64 / `FORCE_CAST` 140 effects to the effect-28 summon and takes the summoned creature's
  JUST_SUMMONED timed list, ref `smartlist:<id> via spell <id>`), `conversation` (a smart
  `CREATE_CONVERSATION`: `conversation_template` -> the `ConversationLine` chain, each line its
  `BroadcastTextDuration` + `AdditionalDuration`; a C++ `CreateConversation` whose ConversationAI schedules the credit
  at `GetLineEndTime(locale, LINE)` holds up to the end of that line, ref `... (to credit line <LINE>)`, else the whole
  chain), `cpp` (the named script: from the hook the trigger reaches -
  an areatrigger's `OnTrigger` -> the `->AI()->SetGUID/DoAction/SetData` it calls on the creature whose
  ScriptName struct is found by entry, or a gossip/quest hook of the talked-to creature or clicked object - follow
  `ScheduleEvent(X, delay)` through the `case X:` blocks summing the delays, `5s`, `8s + 500ms`, `Seconds(n)`,
  `Milliseconds(n)`, until the block that ends the scene: `SetImmuneToAll(false)`, `AttackStart(`, a cast of the
  credit spell, a vehicle eject; a branch, loop, repeat, random delay or non-literal delay is `unresolved`; a spawned
  areatrigger's `AreaTriggerAI` follows `OnUnitEnter` - then `OnInitialize`, `OnCreate` - to
  `Conversation::CreateConversation(<id or enum constant of the file>, ...)`, which is the `conversation` source
  below with the file:line of the call in the ref, or to the creature AI the hook calls), `none`
  (a resolved trigger with no scene) or `unresolved` (`event_hold_ms` is null; `event_ref` says why).
* `event_end`: `vehicle_exit` (the item's spell summons a creature with a VehicleId), `targets_attackable` (a
  creature the step kills has IMMUNE_TO_PC 0x100 or NOT_SELECTABLE 0x2000000 in `unit_flags`, or no static
  `creature` spawn), `credit`.

Every compile with `--db` resolves them; `routes.sql` carries them as `bot_guide_step.event_trigger`
(the kind), `event_trigger_id`, `event_hold_ms`, `event_hold_src`, `event_end` and `event_ref` only on the rows in
scope (`event_in_scope`): a hold read from the data (`smartai`, `conversation`, `cpp`, > 0 ms), or a
`targets_attackable` end with a known trigger. Every other row (an unresolved candidate, a hold-`none` `credit`)
has NULL there and keeps the plain step behaviour; the server's scripted-event executor
(`BotQuestMgr::DoScriptedEvent`) acts on the rest.

The report lists the candidate count (resolved vs unresolved, and the actionable ones: hold > 0 or end !=
credit), counts by trigger kind, hold_src and end, then one line per candidate (guide, step, quest/objective,
trigger, hold_ms, hold_src with its smart list or file:line, end, why it is a candidate).

Zygor's `|q Q/N |count K` (Goal.lua `GOALTYPES.q`: done when the objective's progress reaches K) becomes
`countremains(Q,N) <= Amount-K` (`apply_objective_counts`, with `--db`): a bound row's `== 0` of the pair that
carries the count, or an alternative of a non-bound row's own `|complete`. Amount is the Nth objective of the quest's
`quest_objectives` rows in `Order, StorageIndex` order, HIDDEN ones skipped (the runtime's `GetGuideQuestObjective`);
a PROGRESS_BAR objective counts as 100, since its K is a percent of the bar;
K >= Amount stays `== 0`, a pair with no objective row keeps its old condition. The compile summary's `|count` line
counts the three outcomes.
