# Rotation compiler (M4)

Compiles Blizzard's **Single Button Assistant** data into the bot rotation table.

## Why

The Single Button Assistant (SBA) is a client feature: the client reads
`AssistedCombat.db2`, `AssistedCombatRule.db2` and `AssistedCombatStep.db2` and
casts whatever its rule engine picks from an ordered, condition-gated spell list
per specialization. Bots have no client, so the server has to run the rotation
itself (`BotRotationMgr`, patch 0013).

This tool reads the `AssistedCombat` / `AssistedCombatStep` files and emits the
ordered spell list per specialization into `characters.bot_rotation`
(`spec_id`, `step_index`, `spell_id`). The rule engine is **not** ported; the
conditions are expressed by the hand-authored `bot_rotation_condition` layer with
TrinityCore's own spell/aura/resource APIs. See
`local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql`.

It also emits a **class baseline rotation** for the pre-specialization levels
(see below) under synthetic spec ids `100000 + class` (e.g. `100001` =
warrior). `BotRotationMgr` selects it while the bot is below level 10.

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

The result is stored in `bot_rotation` under `spec_id = 100000 + class`, and
`BotRotationMgr` uses it for every bot below level 10 (see the `baseline`
handling in `GetRotationSpec`). `min_level` is the real
`SkillLineAbility`/`SpellLevels` unlock level, so the bot only gains each
ability when a real character would.

Utility (taunts, interrupts, defensives, heals) and pet summons are deliberately
kept out of the baseline; the hand-authored conditions in
`local_sql_fixes/characters/2026_09_25_01_characters_bot_rotation_baseline.sql`
gate the self-buffs (apply once, out of combat) and the charge opener.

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
compiler cannot model that, so a bot's rotation jumps to the full spec kit at
level 10. Finer talent gating would need talent-tree simulation.

`BotRotationMgr` therefore only teaches (and only considers) steps whose
`min_level <= bot level`. A level-1 warrior thus has just Slam; the full Fury kit
appears at 10. The baseline rotation (above) is what the bot uses at levels 1-9
instead of the spec rotation, so it also gets Charge, Shield Slam and the other
auto-learned class abilities as soon as they unlock.

## Utility layer (interrupts + defensives)

The Single Button Assistant is a *damage* priority list, so it ships no utility.
`CLASS_UTILITY` in `compile_rotations.py` adds two abilities per class to **every
specialization** of that class:

|slot|placement|gate the compiler emits|
|---|---|---|
|interrupt|step 0|`target_casting = 1` — "the victim is casting something an interrupt can stop"|
|defensive|step 1|`self_hp_max = <defensive_hp>` (25-45 %, per class)|

Placement is what makes them work: `BotRotationMgr::UpdateBot` casts the **first**
step whose gates pass, so a defensive parked at the bottom of the list would never
be reached while any filler above it was castable, and a `target_casting` gate is
closed almost all of the time, so an interrupt at the top costs nothing when the
victim is not casting.

The steps land in `build/rotation/rotations.sql` (a **local** artifact, not
committed and no longer imported: since item 267 the ladder the engine plays is the
committed DSL, `bot_rotations_dsl/native/*.dsl`, compiled into
`bot_rotation_strategies` by `tools/rotation-dsl/compile_dsl.py`), and their
condition rows are generated into `build/rotation/rotations_utility.sql`. This
compiler's remaining jobs are the **import** (`emit_native_dsl.py --write-dsl`,
once, when the SBA data or the classcodex table changes) and the **cross-check**: a
fresh DB2 compile is compared against the live rows and the drift is printed
(`--check`), which is how the two ladders a branch migration re-authored after the
last import stay visible.

The pre-spec baseline (levels 1-9) deliberately gets **no** utility: its spells are
clamped to level 9, and handing a level-9 warrior an ability that unlocks much
later would be wrong. Spec/talent restrictions are not modelled either (a Fury
ability may land on an Arms warrior) — the same limitation the SBA data itself
has.

Spell ids were verified against this build with `lookup spell id <id>` on the
worldserver console (name) and cross-checked against `SkillLineAbility.db2`
(class) and `SpellLevels.db2` (unlock level). Warlock has no bot interrupt: Spell
Lock (19647) and Axe Toss (89766) belong to the pet, and bots do not manage pets.

To add a class to the table: add the entry, then

```bash
tools/rotation-compiler/emit_native_dsl.py --write-dsl   # refresh the committed DSL for native
tools/rotation-dsl/compile_dsl.py --write                # render bot_rotation_strategies rows
python3 tools/rotation-dsl/compile_dsl.py --check        # is the rendered SQL current?
```

## Usage

```bash
# import the SBA/classcodex ladder into the committed DSL (once; the DSL is the source after)
tools/rotation-compiler/emit_native_dsl.py --write-dsl

# the fidelity gate: live rows vs the committed files vs the generated SQL
tools/rotation-compiler/emit_native_dsl.py --check

# compile only (writes build/rotation/rotations.sql - a local artifact, cross-checked)
tools/rotation-compiler/compile_rotations.py --dbc data/dbc/enUS --out build/rotation --sql --json
```

The DB2 files are produced by `./extract-client-data.sh` (stage 1) into
`data/dbc/enUS`. If they are missing, re-run the extraction.

## ClassCodex condition drafts (roadmap item 2)

`compile_classcodex.py` reads the ClassCodex addon data (per class -> spec ->
hero-talent variant -> situation, an ordered list of priority steps written for
humans, e.g. *"Cast {184367} with more than 100 Rage or if {184361} is not
active"*) and emits

* `build/rotation/classcodex_conditions_draft.sql` — a **reviewable draft** of
  `bot_rotation_condition` rows, every row carrying its source text as a comment, and
* `build/rotation/classcodex_report.txt` — per spec: steps seen, draft rows, and everything
  it refused to map with the reason.

Nothing is applied automatically (it is our tooling; the addon data is licensed and stays
local). The guards, and the reader bugs they closed, are documented in
`docs/history/framework-log.md` (*ClassCodex condition drafts* / *ClassCodex → the compiled
rotation*): only **instructions** are mapped (`INSTRUCTION`, which also matches a step that is
just a leading `{id}`) — the corpus also holds notes like *"12+ targets: threshold for
manually DoTing targets"*, which must never become a cast condition; the step's **leading** id
is the button (`CAST_TARGET`), the rest is prose; a passive id in a `Cast` line is
`KNOWN_PASSIVE`; a gate on the spell's **own** aura is dropped as self-defeating (*"Rip
requires Rip active on the target"*); a row is emitted only for a spell in that spec's compiled
`bot_rotation` list; and **"Keep {X} active" is never drafted** (DoT upkeep the engine's
default gate already handles). `--safe-only` keeps only the gates that hold for a
**talent-less** bot: a resource threshold, an execute range, a cleave count.

```bash
# drafts for the situation our rotations use, keeping only talent-independent gates
tools/rotation-compiler/compile_classcodex.py --safe-only

# every candidate (aura/proc gates included), with the per-step verdict
tools/rotation-compiler/compile_classcodex.py --safe-only --show-steps

# a different situation (AoE list) or a single spec
tools/rotation-compiler/compile_classcodex.py --situation aoe --spec 258
```

The one hazard worth knowing about this data: the prose describes a *talented*
character, so a proc/aura gate ("Cast X with a Y proc") can *silence* an ability for a bot that
never gets the proc. Review those rows by hand before committing them; the rows committed so
far (spec 258, Shadow Word: Death `32379` execute) are the talent-independent ones.

**Not carried as a rule for the next pass** (so the review is not redone): a gate needing
`self_aura_stacks` ("5 Icicles", "12 or more stacks") gains nothing here;
**hero-talent steps are skipped** (a bot has no hero talents); passives in a `Cast` line are
`KNOWN_PASSIVE`; havoc's `210152` Death Sweep / `201427` Annihilation are inserted by
`CLASSDEX_EXTRA_STEPS` and gated on the **transform aura 162264** (`spell_dh.cpp`'s
`SPELL_DH_METAMORPHOSIS_TRANSFORM`, *not* the cast spell's own 191427) plus their Fury cost.

The **Voltaic Blaze pair** is the second thing carried, for both shaman specs that can have it
(spec 262 elemental and spec 263 enhancement, the *timer* half of item 2): the codex's single
target list says *"Cast {470057} when {188389} has 6 seconds or less remaining"*, and since
2026_09_26 the condition layer can express that window
(`target_aura` + `target_aura_remaining_max_ms`, and `target_aura_missing` for the Flame Shock
button 470411 that starts the DoT; the rows are
`local_sql_fixes/characters/2026_09_26_04_characters_bot_rotation_timers.sql` for enhancement and
the branch migration `sql/updates/characters/master/2026_09_29_92_characters_bot_rotation_elemental_voltaic_blaze.sql` for
elemental). Blizzard's **elemental** SBA list ships neither 470057 nor
the placement, so spec 262 needs *both* halves of the placement table: `CLASSDEX_EXTRA_STEPS`
inserts 470057 in front of the button it upgrades (470411) and `PRIORITY_OVERRIDES` lifts the
pair in front of the fillers/imbues - measured on one engagement before that, elementals cast
the Flametongue imbue 13 times and 470411 **zero** times.

## Priority overrides (placement, not gates)

The runtime casts the **first** step whose gates pass, so the SBA order is the priority: a
step the condition layer gates tightly (an execute window, a proc) is almost unreachable when
the SBA list buries it behind fillers that are ready on every tick. ClassCodex's own lists put
those steps first for the same reason, and `compile_rotations.py` carries a small per-spec
`PRIORITY_OVERRIDES` table that moves them to the front of the compiled list (everything else
keeps its SBA order):

```python
PRIORITY_OVERRIDES = {
    258: [32379],            # shadow priest: Shadow Word: Death (execute below 20%)
    64:  [30455],            # frost mage: Ice Lance (the Fingers-of-Frost stack consumer)
    262: [470057, 470411],   # elemental: the Voltaic Blaze pair (see the section above)
    263: [470057, 470411],   # enhancement: the same pair
}
```

The utility layer is injected *after* this step, so an overridden spell ends up behind only the
interrupt (index 0) and the defensive (index 1) — both closed almost all of the time, which is
what makes the execute step effectively first when its window opens.

A pair the SBA list does not ship needs this table **and** `CLASSDEX_EXTRA_STEPS`, and the two
are applied in that order (`PRIORITY_OVERRIDES` first, then the insertion): for spec 262 the
promotion lifts 470411 out of the middle of the list, and the insertion then lands 470057
directly in front of it — in front of the Flametongue imbue that otherwise owns every GCD.

The table is for *placement* only. Whether a step may fire is still the condition layer's job
(`bot_rotation_condition`, and the committed rows live in
`local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql`); a row that exists but
is placed too late looks exactly like a row that does not fire.

## The `native` ladder as DSL (roadmap item 266, follow-on 2)

Roadmap item 264 moves the runtime representation to `bot_rotation_strategies`: one row per
(strategy, spec) whose `ladder` column holds the compiled DSL (`tools/rotation-dsl/` - the grammar,
the gate vocabulary and `compile_dsl.py`; the row's DDL is in `tools/voidspark-compiler/README.md`,
"The target row"). `native` has to arrive in the same representation or the
engine keeps two loaders, and `emit_native_dsl.py` (in this directory) emits it — one rule per
`bot_rotation` step, first match wins, `cast <spell_id> [target]`. Since 2026-09-30 the DSL is
the **committed source** (`bot_rotations_dsl/README.md`), so this tool is the *one-shot importer*: it
writes `bot_rotations_dsl/native/` once (`--write-dsl`) and is the fidelity gate for it
(`--check`), exactly as `tools/voidspark-compiler` was the one-shot importer for `voidspark`:

```
emit_native_dsl.py [--out FILE] [--check] [--dbc DIR]
emit_native_dsl.py --write-dsl [--dsl-dir DIR]                     # the committed source files
emit_native_dsl.py --dump-live build/rotation/native_rows.tsv      # freeze the row source
emit_native_dsl.py --live-rows build/rotation/native_rows.tsv --check
```

`--out` defaults to `build/rotation/native_dsl.sql`: the `INSERT` text for
`bot_rotation_strategies` (the columns of item 264's DDL, in that order), one row per spec —
the 40 specialization ids live today, the 12 live class baseline ids and the 13th baseline id
(`100012`), whose ladder is empty exactly as its absent `bot_rotation` rows leave it — with the
`native` policy columns copied from the live `bot_strategy` row (`peel_taunt = 1`, the comment
verbatim, the rest NULL/0 as it is). The report goes next to it (`native-report.md`).

### The committed source files

Since 2026-09-30 the DSL **is the source** (`bot_rotations_dsl/README.md`), so `--write-dsl`
writes the committed files into `bot_rotations_dsl/native/`, and each file is one
`bot_rotation_strategies` row: the header directives (`strategy native`, `spec <id>`, `comment`
from the live `bot_strategy` row, then its policy columns — the three NULL-able ones omitted,
which is how the file says "inherit the `Bot.Assist.*` key"), a short provenance comment, and
then exactly the rules the SQL ladder carries.

The filename is `<spec_id>_<slug>.dsl`, the slug being the spec's name lower-cased
(`62_arcane`, `1468_preservation`), `<class>_baseline` for a class baseline id
(`100001_warrior_baseline`, `100012_demon_hunter_baseline` — the empty one), and `any` for the
strategy's `(name, 0)` row (`0_any.dsl`). The leading number is the `spec` directive, which is
what keeps the two specs that share a name in this data set (`66_protection`,
`73_protection`) apart.

`0_any.dsl` is the strategy's "any" row: resolution walks exact `(native, spec)` → `(native, 0)`
→ refuse (item 264's answer 2), so that file carries the policy for every spec the strategy does
not name and **no rules at all** — a zero-rule row contributes the policy but never an empty
ladder, so a spec this strategy does not cover resolves exactly as it does today instead of
becoming a bot that casts nothing. The 53 ladder files each repeat their policy directives
explicitly; nothing inherits from the `0` row (an absent directive means NULL/default, not
"inherit from `0_any`"), so the row the engine reads is the row the file says.

**The import happens once, and never silently.** A missing file is written; a file whose
directives and rules already equal a fresh import is left alone (a comment-only difference is
reported and left alone — comments are free-form); a file that **differs** is a human-tuned
file: the importer does **not** overwrite it, it writes the fresh content to a
`<file>.reimport` sibling and names the file, and `--check` fails on it. Applying a re-import
is therefore an explicit act (`cp x.dsl.reimport x.dsl`, or delete the file and re-run). From
here, tuning is a file edit and `tools/rotation-dsl/compile_dsl.py` turns the files into SQL.

### Where the rows come from

The **live `bot_rotation` / `bot_rotation_condition` rows are the authority**, not this
compiler's output: the step sequence and `min_level` are read from the live table, and the
gates from the condition rows (plus the engine's derived defaults where a step has no row).
The reason is that a branch migration may re-author a live ladder after the last import —
`2026_09_29_95_...holy_paladin_ladder.sql` replaced spec 65's, `2026_09_29_96_...icicles_ladder.sql`
shifted spec 64's, `2026_09_29_92_...elemental_voltaic_blaze.sql` added spec 262's condition
rows — and the contract is "play exactly what the rows play today". `--check` therefore prints
a **cross-check** of a fresh DB2 compile against the live rows (specs 65 and 262 differ today,
with the compiler table that accounts for each added spell named), so the drift is visible
rather than silently mixed in. `--dump-live` writes the rows the tool read (rotation,
condition and strategy lines as TSV) and `--live-rows` reads them back, which is how a caller
regenerates the SQL without the stack and how the promote can be re-checked later; the two
paths produce byte-identical SQL.

### The gates

A step with a condition row emits every non-default column as its gate (`target_type` picks the
action's target: `victim`, `self`, `party_member`, `untaunted`, `lowest_ally`), and it emits the
engine's own walker checks too, because they are gates in their own right: `knows(id)`
(`HasSpell`, with `EnsureSpellsKnown` granting the spell at `min_level`), `self_level >= min_level`,
`ready(id)` (off cooldown *and* off the global cooldown), the combat gate (`in_combat` /
`not in_combat`), and `victim` for a step that needs a live victim.

A step **with no row** emits the engine's derived default instead
(`BotRotationMgr.cpp`'s `DefaultGatesPass`), as explicit gates: `not own_aura_up(id)`,
`not weapon_imbued(id)`, `not poison_class_up(id)`, `not heal_not_needed(id)` and
`not dot_still_running(id)`. Each folds the spell-data half of its clause (is the spell
positive? a heal? a periodic-damage spell? does it apply a weapon enchant? a rogue poison?),
which is what lets one AND-set express both the positive and the negative branch the engine
takes. Such a rule carries **no target**: `cast <id>` is the engine's derived target (the bot
when the spell is positive, else the current victim), and the evaluator must derive it the same
way. A column the engine never reads for that row (`min_range` on a self-targeted step, a pile
clause short-circuited by `self_hp_max = 100`, stacks without their aura) is dropped and named
in the report — an inert column is not a gate.

Fourteen predicates the native rows need were missing from `dsl_vocab.GATES` and were added there
(one gate per predicate, named from the native column it serializes): `self_level`,
`self_aura_remaining`, `self_power`, `target_hp_pct`, `target_aura`, `target_aura_stacks`,
`target_aura_remaining`, `target_enemies_within`, `target_distance`, and the five
derived-default gates above. `--check` lists each with its arity and native column, and the
emitter refuses (never emits) a gate that is not declared in both that table and the grammar.

### `--check`

`--check` writes the SQL, reads the ladders *back out of the file*, and per spec compares them
against the live rows: rule count (plus the refused rules), the spell sequence in `step_index`
order, every `min_level`, the target token, and the clause list gate by gate — the emitted text
is re-parsed and matched against a clause list built independently from the row's columns, so a
dropped column, a wrong constant, a reordered or duplicated rule is a failure, not a pass. It
also runs every ladder through `dslcheck.py`, the executable grammar. Green means: every live
step is either one rule that says exactly what the row says, or a reported refusal. Exit code 1
on any mismatch, 0 when there is none.

`--check` is the gate for the **committed files** too, and per file it is stricter than the SQL
side: the file must exist, `dslcheck.parse_document` must be clean, the directory name must be
the `strategy` directive and the filename's leading number must be the `spec` directive, every
policy directive must equal the live `bot_strategy` row's column (a NULL column means the
directive must be *absent*; the flags and `comment` may be left out and then mean `0`/empty),
and the rules must match the live rows column for column — the same comparison the SQL ladder
gets. A file the importer does not emit (a hand-written `native/0_any.dsl`, say) is validated
for its own naming and directives and reported, but its rules are its own and are not compared
with rows that do not exist. A `.reimport` sibling and a file that differs from a fresh import
are named in the output; a missing file fails. So `--check` fails exactly when the source and
the rows have drifted apart — which is the moment a human decides which one is right.

A **refusal** is a step that cannot be fully expressed. It is never guessed: the rule is left
out of the ladder, marked in place with a `# REFUSED step N: spell X - <reason>`, and listed in
the report with its reason. The class of refusals the emitter knows is exactly the one it can
name — a target token the grammar lacks, a fractional `min_range` (the DSL's numbers are
integers), a target-count or target-side gate on a step with no target (the engine reads those
against the bot's victim) — and the live rows have none today. A spec with a refusal is
therefore reported as *not fully expressed* and must be looked at before its ladder is
published; refusing is the all-or-nothing discipline of the compiler's own `refusals.md` report
(`compile_voidspark.py --dsl … --out <dir>`),
while a *green* spec is faithful column for column.

What a ladder row does **not** carry is the walker's global behaviour, which stays in the
engine and is the evaluator's (item 267): the per-tick early-outs (an in-flight cast, the
rotation interval), the instance/party requirement of the three party-side target kinds, the
`spellInfo` existence and passive skip, the mounted dismount, the out-of-melee rule (the
`out_of_melee_ladder` policy column), the party resurrect and the heal swap. The per-step gates
are all in the ladder, including the three the walker tests in code rather than in a column:
`knows(id)` (with `EnsureSpellsKnown` granting the spell at `min_level`), `self_level` and
`ready(id)` (off cooldown *and* off the global cooldown).

## Data licensing

The compiled spell ids are derived from the game client and are **not**
committed. `build/` is git-ignored; only the compiler, the schema and the
hand-authored condition layer live in the repository.

One exception, since 2026-09-30: `bot_rotations_dsl/**/*.dsl` *is* committed — it is the source
the rows are compiled from (its own README has the layout and the pipeline), so those files are
reviewed like any other data change, while the SQL under `build/` stays local.

## Adding a spec

1. `tools/rotation-compiler/emit_native_dsl.py --write-dsl` imports the ladder for
   every specialization the client ships into the committed DSL
   (`bot_rotations_dsl/native/`), which since item 267 is the source the engine's
   `bot_rotation_strategies` rows are compiled from.
2. Tune the spec's `.dsl` file directly — its header directives are the combat
   policy, its rules are the ladder. A gate the DSL does not have (`tools/rotation-dsl/dsl_vocab.py`'s
   `GATES`) is the one thing that needs the C++ evaluator, and everything else —
   order, thresholds, which spell, which target — is a file edit. Without a
   matching rule the engine's derived defaults still apply inside the gate bodies
   (`own_aura_up`, `heal_not_needed`, …): a positive spell is aimed at the bot itself but skipped while
   its own aura is up, a positive heal is only cast below 90 % health, and a
   negative spell is aimed at the current victim — all in combat only. Rows are
   only needed for anything smarter than that (buffs applied out of combat,
   cooldowns, cleave/AoE gates, rage/power thresholds, execute windows,
   `target_casting` for an interrupt). A damage-over-time spell is refreshed
   automatically: while its periodic aura is up the default gate skips it until
   the aura is about to expire.
3. A default row already exists for **every** class in `bot_rotation_spec`
   (warrior → Fury 72, mage → Frost 64, ...): bots never open the specialization
   UI, so their primary specialization stays at the class's pre-spec "initial"
   spec, which ships no SBA list — the class default is what makes a bot cast
   abilities from level 10 on. Change a row if a different leveling spec is
   wanted.
4. Use `.bots rotation <bot> <spec>` to override per bot, and
   `state rotation` in party/raid chat to inspect it.

## Where to get the gates from

Blizzard's SBA lists are deliberately simple: no interrupts, defensives, racials,
pets or hero talents. The client ships **ClassCodex**
(`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`) which holds, per class → spec
→ hero-talent variant → level band, an **ordered priority list written for human
players** with `{spellId}` placeholders and prose conditions, e.g.

```
Cast {43265} if you have a {81136} proc and {434157} is not currently active.
Cast {50842} in AoE (5 or more targets) to keep its charges rolling.
Cast {49028} on cooldown.
Use {206930} as your filler to consume runes.
```

That is the reference for filling `bot_rotation_condition`: the prose maps onto our
gate columns (`self_aura`, `target_aura_missing`, `min_targets`, `self_hp_max`,
`min_power`, `in_combat`, ...). Compiling it automatically is roadmap item 2; until
then treat it as documentation when hand-authoring a spec.
