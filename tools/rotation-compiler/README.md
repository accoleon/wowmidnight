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

The steps are compiled into `build/rotation/rotations.sql` (like the SBA data);
their condition rows are generated into `build/rotation/rotations_utility.sql`
and imported by `import-rotations.sh` in the same transaction. That file deletes
only the utility spells it owns, so the hand-authored layer in
`local_sql_fixes/characters/` is untouched.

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
tools/rotation-compiler/import-rotations.sh          # recompile + import
tools/rotation-compiler/import-rotations.sh --check  # row counts
```

## Usage

```bash
# compile + import into the live characters DB (requires wowmidnight-db)
tools/rotation-compiler/import-rotations.sh

# just report what is loaded
tools/rotation-compiler/import-rotations.sh --check

# compile only (writes build/rotation/rotations.sql)
tools/rotation-compiler/compile_rotations.py --dbc data/dbc/enUS --out build/rotation --sql --json
```

The DB2 files are produced by `./extract-client-data.sh` (stage 1) into
`data/dbc/enUS`. If they are missing, re-run the extraction.

## ClassCodex condition drafts (roadmap item 2)

`compile_classcodex.py` reads the ClassCodex addon data (per class -> spec -> hero-talent
variant -> situation, an ordered list of priority steps written for humans, e.g. *"Cast
{184367} with more than 100 Rage or if {184361} is not active"*) and emits

* `build/rotation/classcodex_conditions_draft.sql` — a **reviewable draft** of
  `bot_rotation_condition` rows, every row carrying its source text as a comment, and
* `build/rotation/classcodex_report.txt` — per spec: steps seen, draft rows, and everything
  it refused to map with the reason.

Nothing is applied automatically (it is our tooling; the addon data is licensed and stays
local). What makes the draft usable rather than noise:

* only **instructions** are considered (`Cast`/`Use`/`Keep`/... at the start) — the corpus
  also holds notes like *"12+ targets: threshold for manually DoTing targets"*, which must
  never become a cast condition;
* a rule fires only when the prose says **whose** aura/health/power it is (self vs the
  current victim); a bare `{X} is not active` is mapped to the self side and reported;
* **hero-talent steps are skipped** — bots have no hero talents;
* a gate on the spell's **own** aura is dropped as self-defeating (*"Rip requires Rip active
  on the target"* would gate spell 1079 on aura 1079, i.e. never fire);
* a row is emitted only for a spell that is actually in that spec's compiled
  `bot_rotation` list — otherwise the gate would be dead data;
* **"Keep {X} active" is never drafted.** That is DoT upkeep, which the engine's default
  gate already handles (patch 0037 refreshes a running DoT near its expiry). A
  `target_aura_missing` row would be *worse*: it waits for the aura to fall off completely.

```bash
# drafts for the situation our rotations use, keeping only talent-independent gates
tools/rotation-compiler/compile_classcodex.py --safe-only

# every candidate (aura/proc gates included), with the per-step verdict
tools/rotation-compiler/compile_classcodex.py --safe-only --show-steps

# a different situation (AoE list) or a single spec
tools/rotation-compiler/compile_classcodex.py --situation aoe --spec 258
```

`--safe-only` keeps just the gates that hold for a **talent-less** bot: a resource threshold,
an execute range, a cleave count. That filter exists because of the one hazard worth knowing
about this data: the prose describes a *talented* character, so a proc/aura gate ("Cast X with
a Y proc") can *silence* an ability for a bot that never gets the proc. Review those rows by
hand before committing them; the rows committed so far (spec 258, Shadow Word: Death execute)
are the talent-independent ones.

### What the reader gets wrong if you do not fix it

Three failure modes were found by reviewing the first drafts against the codex by hand
(2026-09-25). All three are fixed in the tool, because each one *silently* produced either
no data or wrong data:

| Failure | What it looked like | Fix |
|---|---|---|
| a step that is **just a spell id** (`{47568}`, `{49020}`, …) | the whole Frost death knight / Devastation evoker / Beast Mastery / Assassination / Windwalker lists were reported "not an instruction" and never read (`0 draft rows`, and a *false* "the codex has nothing for this spec") | `INSTRUCTION` also matches a leading `{id}` |
| **every** `{id}` in the step counted as a cast the step names | `"Cast {391528}. Always line up with {106951} and {5217}"` drafted three rows (Convoke *and* Berserk *and* Tiger's Fury, the latter two gated on Rip) — gates for spells the step only *mentions* | the step's **leading** id is the button (`CAST_TARGET`); the rest is prose |
| a passive id in a `Cast` line (`"Cast {228264}"` = Voidform) | drafted a condition row for a spell that is not a button; the manager skips passives when casting, so the row would be dead data | `KNOWN_PASSIVE`, verified per id with `lookup spell id <id>` on this build |

Two more traps that are *data*, not tool bugs, and cost a review round each:

* **the same spell under a second id.** Affliction's `"Cast {232670} as a filler"` is the
  modern id of the Shadow Bolt the compiled list already carries as `686` (`lookup spell id`
  names both "Shadow Bolt"). A "missing step" is not missing until the *name* is compared.
* **hero-talent-only specs.** The Assassination rogue and Beast Mastery hunter codex entries
  mark **every** step `heroRequired`, so a bot (which has no hero talents) gets nothing from
  them — the two specs with the least data are the two whose codex entry is entirely
  hero-gated. The reader reports `0 draft row(s)` for them, which is correct, not a bug.

### What the codex actually improved (2026-09-25)

Reviewing the drafts against the run-time engine produced exactly one class of *safe,
automatic* improvement, and it is a big one: **the SBA list is not situation-aware.** It
orders one list for everything, so several specs list an AoE spell ahead of their
single-target fillers — the engine's "cast the first step whose gates pass" walk then used it
on one mob (frost mage Blizzard before Ice Lance/Frostbolt, frost death knight Frostscythe,
feral Swipe/Primal Wrath, devastation Pyre, assassination Crimson Tempest). The codex ships
a **separate list per situation**, so "AoE list names it, single-target list does not" is a
cleave gate we can derive: those six rows are in
`local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql`
(threshold: the prose's own number, e.g. Pyre at 3; else 2).

What is deliberately **not** carried, and why (so the next pass does not redo the review):

| codex step | why it stays out |
|---|---|
| `199786` Glacial Spike, `431044` Frostfire Bolt (frost mage), `198590` Drain Soul (affliction), `433082` Slicing Winds (windwalker), `470057` Voltaic Blaze (elemental) | the codex names them but its own gate is an **aura stack count** ("5 Icicles", "12 or more stacks"), a **timer** ("Flame Shock has 6 s left") or nothing at all. Appended behind an always-ready filler they are dead data; put in front they *replace* a working filler with a talent the bot does not have. They need a `self_aura_stacks` column (and, for the proc-gated ones, the proc provider learned) before they are worth carrying |
| `210152` Death Sweep, `201427` Annihilation (havoc demon hunter) | carried — they are the same button as Blade Dance / Chaos Strike in demon form, so `CLASSDEX_EXTRA_STEPS` inserts them in front of those and the condition row gates them on the **transform aura 162264** (`spell_dh.cpp`'s `SPELL_DH_METAMORPHOSIS_TRANSFORM`, *not* the cast spell's own 191427) plus their Fury cost. Live: `rotation cast spell 210152 on 'Murloc'` in a Meta window, and never outside it |
| `383327` Final Verdict / `406647` Templar Slash (retribution), `210152`-style hero alternates | hero-talent steps; a bot has no hero talents |
| passives in a `Cast` line (`228264` Voidform, `1240401` Void Volley, `1247777` Comet Storm, `1250566`, `1260264`, `1272694`, `325201`, `384376`, `406646`) | not buttons (`KNOWN_PASSIVE`) |

The remaining gap the drafts exposed is a **layer** gap, not a data gap: `bot_rotation_condition`
can express "has this aura", not "has N stacks of it", and a proc gate is only meaningful for a
bot that actually has the proc *passive* in its spellbook (patch 0042 learns the passives that
appear as rotation steps — that is how Victory Rush got its chain). Both are the next concrete
work for roadmap item 2.

## Priority overrides (placement, not gates)

The runtime casts the **first** step whose gates pass, so the SBA order is the priority: a
step the condition layer gates tightly (an execute window, a proc) is almost unreachable when
the SBA list buries it behind fillers that are ready on every tick. ClassCodex's own lists put
those steps first for the same reason, and `compile_rotations.py` carries a small per-spec
`PRIORITY_OVERRIDES` table that moves them to the front of the compiled list (everything else
keeps its SBA order):

```python
PRIORITY_OVERRIDES = {
    258: [32379],  # shadow priest: Shadow Word: Death (execute below 20%)
}
```

The utility layer is injected *after* this step, so an overridden spell ends up behind only the
interrupt (index 0) and the defensive (index 1) — both closed almost all of the time, which is
what makes the execute step effectively first when its window opens. Verified live on the shadow
priest: `32379` sat behind thirteen ready steps and never fired; after the override it fires when
the victim crosses the 20% gate.

The table is for *placement* only. Whether a step may fire is still the condition layer's job
(`bot_rotation_condition`, and the committed rows live in
`local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql`); a row that exists but
is placed too late looks exactly like a row that does not fire.

## Data licensing

The compiled spell ids are derived from the game client and are **not**
committed. `build/` is git-ignored; only the compiler, the schema and the
hand-authored condition layer live in the repository.

## Adding a spec

1. `tools/rotation-compiler/import-rotations.sh` populates `bot_rotation` for
   every specialization the client ships.
2. Add hand-authored rows to `bot_rotation_condition` for the spec (target type,
   resource, target count, aura/HP gates). Without a row the engine uses the
   default gates: a positive spell is aimed at the bot itself but skipped while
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
