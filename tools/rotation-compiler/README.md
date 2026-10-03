# Rotation compiler

Compiles Blizzard's **Single Button Assistant** data into a **local** artifact,
`build/rotation/rotations.sql` (plus `rotations_utility.sql`, `rotations.json`) — the DB2-side
re-import of the ladder.

It is **not** what the engine plays. Since 2026-09-30 the committed `bot_rotations_dsl/**` tree is
the source and `tools/rotation-dsl/compile_dsl.py` renders the `characters.bot_rotation_strategies`
rows the server loads; this compiler re-derives the ladder from the client data so the committed
files can be regenerated and cross-checked. `build/` is git-ignored — the artifact is local.

The two former companions of this tool — the `emit_native_dsl.py` DSL importer and the
`compile_classcodex.py` condition drafter — are retired (their target tables were dropped) and kept
verbatim in `docs/history/retired-rotation-compiler-2026-10-03/`; see *Retired tools* below.

## Why

The Single Button Assistant (SBA) is a client feature: the client reads
`AssistedCombat.db2`, `AssistedCombatRule.db2` and `AssistedCombatStep.db2` and
casts whatever its rule engine picks from an ordered, condition-gated spell list
per specialization. Bots have no client, so the server has to run the rotation
itself (`BotRotationMgr`, patch 0013).

This tool reads the `AssistedCombat` / `AssistedCombatStep` files and emits the
ordered spell list per specialization. The rule engine is **not** ported; the
conditions are the gate layer the committed DSL carries. It also emits a **class
baseline rotation** for the pre-specialization levels (see below) under synthetic
spec ids `100000 + class` (e.g. `100001` = warrior).

## Baseline rotation (levels 1-9)

A character cannot choose a specialization before level 10, and the SBA lists
only contain a spec's abilities (the warrior Fury list, for example, is all
level 10+ except Slam). The class abilities a real character learns
**automatically** before level 10 (Charge, Shield Slam, Hamstring, Victory
Rush, ...) are therefore missing from every spec rotation.

`build_baseline_rotations` assembles one rotation per class from two sources:

* **`BASELINE_ROTATIONS`** in this tool: a curated, priority-ordered list of the
auto-learned abilities that need to be added (e.g. warrior `Charge`);
* **the SBA lists themselves**: every spell of the class's specializations
whose `min_level` is below `SPEC_UNLOCK_LEVEL` (10), in SBA priority order
(e.g. warrior `Shield Slam`, `Slam`).

The result carries `spec_id = 100000 + class`, and the committed
`bot_rotations_dsl/native/<class>_baseline.dsl` is the row the engine plays for
every bot below level 10 (see the `baseline` handling in `BotRotationMgr`'s
`GetRotationSpec`). `min_level` is the real `SkillLineAbility`/`SpellLevels`
unlock level, so the bot only gains each ability when a real character would.

Utility (taunts, interrupts, defensives, heals) and pet summons are deliberately
kept out of the baseline.

## Level gating

Each emitted row carries a `min_level`. Bots must not receive an ability before a
real character of the same class/level would have it (patch 0013's first version
learned the whole Fury kit at level 1, which was wrong). The compiler derives it
from the game data:

* a **baseline class ability** (a `SkillLineAbility` row for the class with
  `AcquireMethod` 1/2/4) uses `max(SpellLevel, BaseLevel)` from `SpellLevels` —
  e.g. Slam unlocks at 1, Charge at 2, Shield Slam at 3, Hamstring at 4,
  Battle Shout/Execute/Heroic Throw at 10;
* everything else (specialization and talent abilities, which the data does not
  give a per-level unlock) is floored at `SPEC_UNLOCK_LEVEL` (10), because
  specializations cannot be chosen before level 10 and talent points start there.

Talent abilities are additionally gated in-game by talent points/tree rows; the
compiler cannot model that. `BotRotationMgr` only teaches (and only considers)
steps whose `min_level <= bot level`. A level-1 warrior thus has just Slam; the
full Fury kit appears at 10, and the baseline rotation (above) is what the bot
uses at levels 1-9 instead of the spec rotation.

## Utility layer (interrupts + defensives)

The Single Button Assistant is a *damage* priority list, so it ships no utility.
`CLASS_UTILITY` in `compile_rotations.py` adds two abilities per class to **every
specialization** of that class:

|slot|placement|gate the compiler emits|
|---|---|---|
|interrupt|step 0|`target_casting = 1` — "the victim is casting something an interrupt can stop"|
|defensive|step 1|`self_hp_max = <defensive_hp>` (25-45 %, per class)|

Placement is what makes them work: the runtime casts the **first** step whose gates
pass, so a defensive parked at the bottom of the list would never be reached while
any filler above it was castable, and a `target_casting` gate is closed almost all
of the time, so an interrupt at the top costs nothing when the victim is not
casting.

The steps land in `build/rotation/rotations.sql` (a **local** artifact, no longer
imported anywhere) and their condition rows in `build/rotation/rotations_utility.sql`;
the ladder the engine plays is the committed DSL, compiled by
`tools/rotation-dsl/compile_dsl.py`. The artifact's job is regeneration and
cross-checking: a fresh DB2 compile is compared against the committed files so drift
is visible rather than silently mixed in.

The pre-spec baseline (levels 1-9) deliberately gets **no** utility: its spells are
clamped to level 9, and handing a level-9 warrior an ability that unlocks much
later would be wrong. Spec/talent restrictions are not modelled either (a Fury
ability may land on an Arms warrior) — the same limitation the SBA data itself
has.

Spell ids were verified against this build with `lookup spell id <id>` on the
worldserver console (name) and cross-checked against `SkillLineAbility.db2`
(class) and `SpellLevels.db2` (unlock level). Warlock has no bot interrupt: Spell
Lock (19647) and Axe Toss (89766) belong to the pet, and bots do not manage pets.

## Priority overrides (placement, not gates)

The runtime casts the **first** step whose gates pass, so the SBA order is the priority: a
step gated tightly (an execute window, a proc) is almost unreachable when the SBA list buries it
behind fillers that are ready on every tick. `compile_rotations.py` carries a small per-spec
`PRIORITY_OVERRIDES` table that moves them to the front of the compiled list (everything else
keeps its SBA order):

```python
PRIORITY_OVERRIDES = {
    258: [32379],            # shadow priest: Shadow Word: Death (execute below 20%)
    64:  [30455],            # frost mage: Ice Lance (the Fingers-of-Frost stack consumer)
    262: [470057, 470411],   # elemental: the Voltaic Blaze pair
    263: [470057, 470411],   # enhancement: the same pair
}
```

The utility layer is injected *after* this step, so an overridden spell ends up behind only the
interrupt (index 0) and the defensive (index 1) — both closed almost all of the time, which is
what makes the execute step effectively first when its window opens.

A pair the SBA list does not ship needs this table **and** `CLASSDEX_EXTRA_STEPS`, applied in
that order (`PRIORITY_OVERRIDES` first, then the insertion): for spec 262 the promotion lifts
470411 out of the middle of the list, and the insertion then lands 470057 directly in front of
it — in front of the Flametongue imbue that otherwise owns every GCD.

The table is for *placement* only; whether a step may fire is the DSL gate layer's job. A row
that exists but is placed too late looks exactly like a row that does not fire.

## Usage

```bash
# compile the SBA data into the local artifact (cross-checked against the committed DSL)
tools/rotation-compiler/compile_rotations.py --dbc data/dbc/enUS --out build/rotation --sql --json

# render the committed DSL into the rows the engine actually plays
python3 tools/rotation-dsl/compile_dsl.py --check    # is the rendered SQL current?
python3 tools/rotation-dsl/compile_dsl.py --write    # render build/rotation/bot_rotation_strategies.sql
```

The DB2 files are produced by `./extract-client-data.sh` (stage 1) into
`data/dbc/enUS`. If they are missing, re-run the extraction.

## Adding a spec

The ladder is a file now. To add or change one:

1. Edit (or copy the closest sibling of) the spec's `.dsl` file under
   `bot_rotations_dsl/native/` — its header directives are the combat policy, its rules are the
   ladder. `.omp/skills/wow-rotation-dsl/SKILL.md` has the recipes and the gate vocabulary
   (`tools/rotation-dsl/dsl_vocab.py`); a genuinely new gate is the one thing that needs a C++
   change.
2. Use `.bots rotation <bot> <spec>` to override per bot, and `state rotation` in party/raid
   chat to inspect it.

A default row already exists for **every** class in `bot_rotation_spec` (warrior → Fury 72,
mage → Frost 64, ...): bots never open the specialization UI, so their primary specialization
stays at the class's pre-spec "initial" spec, which ships no SBA list — the class default is
what makes a bot cast abilities from level 10 on.

## Data licensing

The compiled spell ids are derived from the game client and are **not** committed. `build/` is
git-ignored; only the compiler, the schema and the hand-authored condition layer live in the
repository.

One exception, since 2026-09-30: `bot_rotations_dsl/**/*.dsl` *is* committed — it is the source
the rows are compiled from (its own README has the layout and the pipeline), so those files are
reviewed like any other data change, while the SQL under `build/` stays local.

## Retired tools

* `emit_native_dsl.py` — the one-shot importer that wrote `bot_rotations_dsl/native/*.dsl` from
  the SBA data and the live `bot_rotation` / `bot_rotation_condition` rows, and gated them with
  `--check`.
* `compile_classcodex.py` — the drafter that read the ClassCodex addon's Icy Veins priorities and
  emitted reviewable `bot_rotation_condition` drafts into `build/rotation/`.

Both targeted tables that were dropped on 2026-09-30
(`2026_09_30_25_characters_bot_rotation_tables_retired.sql`) and are archived, byte-verbatim, under
`docs/history/retired-rotation-compiler-2026-10-03/` (with a README). Their outputs survive: the
`.dsl` tree is the source, and the reviewed ClassCodex rows are committed under
`local_sql_fixes/characters/`.

## Where to get the gates from

Blizzard's SBA lists are deliberately simple: no interrupts, defensives, racials, pets or hero
talents. The client's **ClassCodex** addon
(`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`) holds, per class → spec → hero-talent
variant → level band, an **ordered priority list written for human players** with `{spellId}`
placeholders and prose conditions. It was the reference for filling the gate layer and the input
of the retired `compile_classcodex.py`; the rows it produced are committed, and it stays useful as
documentation when hand-authoring a ladder.
