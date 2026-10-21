# `bot_rotations_dsl/` — the bot rotation strategies, as source

**This directory is the source of truth for what a bot casts.** One file per (strategy, spec) is one
`characters.bot_rotation_strategies` row: a small header of directives (the row's own columns: the
combat policy) and then the ladder as DSL rules. `sql` is the delivery mechanism, not the source —
the worldserver loads the compiled rows, and the compiler in `tools/rotation-dsl/` turns these files
into the SQL that adds or updates them.

The DSL is the specification for everything the bot framework does in a bot's actions. The native
ladders/rotations/strategy and Voidspark's APLs share it; the committed `.dsl` is the source (the APL compiler
reruns only when the Voidspark third-party core updates), and a tuning or refinement is a `.dsl` edit compiled
into SQL rows, not a change to the C++ framework unless functionality is missing.

## Layout

```
bot_rotations_dsl/
  <strategy>/                  # the `bot_rotation_strategies.name` - `native`, `voidspark`, ...
    <spec_id>_<slug>.dsl       # one row; `spec_id` 0 is that strategy's "any" row
  _shared/                     # shared blocks (rules only), never a strategy
    recovery.dsl               # out-of-combat recovery: Recuperate below 80 %
```

A line `include _shared/<name>.dsl` in a spec file splices that block's rules into the row at that
line (compile time - the SQL row carries them, preceded by a `# include ...` comment). Every native
and voidspark spec row includes `_shared/recovery.dsl` as its first rung; the `0_any` rows and the
rule-less demon hunter baseline do not, so a spec a strategy does not cover still plays nothing.
A shared-block edit changes every including row: recompile and ship them all.

The directory name and the file's `strategy` directive must agree, and the filename's leading number
must equal the `spec` directive — the compiler refuses a file that disagrees with its own name,
because the name is what a reviewer reads.

## A file

```
strategy voidspark
spec 73
comment Voidspark tank ladder (warrior Protection): panic block, peel chain, mitigation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_ladder 1

# comments are free-form
when ((in_combat and knows(taunt)) and ready(taunt)) and untaunted_enemy -> cast taunt untaunted
```

| directive | column | absent means |
|---|---|---|
| `strategy` (required) | `name` | — |
| `spec` (required) | `spec_id` | — |
| `comment` | `comment` | empty |
| `threat_ceiling` | `threat_ceiling` | NULL — inherit `Bot.Assist.ThreatCeiling` |
| `threat_ceiling_aoe` | `threat_ceiling_aoe` | NULL — inherit `Bot.Assist.ThreatCeilingAoe` |
| `hold_tank_swing` | `hold_tank_swing` | 0 |
| `wait_for_attack_ms` | `wait_for_attack_ms` | NULL — inherit `Bot.Assist.WaitForAttack` |
| `out_of_melee_ladder` | `out_of_melee_ladder` | 0 |

Rules are one per line, first match wins, `#` starts a comment. **The grammar is
`tools/rotation-dsl/dslcheck.py`** — an executable reference parser, not prose: the productions,
the gate names, the target vocabulary and the action set all live there, and the importer and
the compiler validate every file against it. It checks *names* as well as shape, so a typo'd gate,
symbol or set is refused by `compile_dsl.py --check` instead of reaching a row the worldserver then
refuses at load (which costs that spec its whole rotation). A new *gate* is engine surface: declare
it in `tools/rotation-dsl/dsl_vocab.py`'s `GATES` and implement one predicate for it in the
evaluator (C++) — `dslcheck.py --check-engine` is what keeps the two sides honest. Everything inside
the grammar — thresholds, order, which spell, which target — is a DSL edit.

### Spell ids: numbers, and the one derived name

A spell id is normally the literal one the client data carries (`cast 318038`). It may instead be a
**derived spell** — a name the engine resolves against the bot itself at evaluation time, so one rule
line serves every class that has the ability:

```
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
```

`taunt` is the bot's own class taunt, read from its class-ability data (`SkillLineAbility` rows whose
spell carries `SPELL_EFFECT_ATTACK_ME`, gated by the ability's own level, lowest id wins). The monk's
Provoke is the **one documented exception**: its only effect is a bare `SPELL_EFFECT_DUMMY`, and its
taunt effect is on the script-cast 116189, which is not a class ability — so much the worse for
discovery, and the reason is in the C++. A derived name is legal wherever an id is: as an action's id
and as an expression atom (`ready(taunt)`, `knows(taunt)`). A class **without** a taunt resolves it to
`0`, which every gate (and the cast path) answers false for, so a rule like the one above is inert
where it cannot apply. The vocabulary is `BotRotationMgr.cpp`'s `DERIVED_SPELLS[]`, and
`dslcheck.py --check-engine` cross-checks it exactly like the gate table.

**A gate's id is not always the spell its rule casts.** `weapon_imbued(<id>)` asks "does a weapon
already carry the temporary enchant this spell applies", so it names the spell that *carries* the
enchant. For the two shaman imbues that is the enchant spell the core script casts (334302 Windfury /
334294 Flametongue), not the imbue itself: 33757 and 318038 are a bare `SPELL_EFFECT_DUMMY` with no
relation in the data to their enchant, so the ladder names it.

## The pipeline

```
Voidspark's APL family (third-party-cores/Voidspark/patches/…)
        │  tools/voidspark-compiler --dsl          (import; rerun only when the mine updates)
        ▼
bot_rotations_dsl/**/*.dsl          ◄──── tuning and refinement happens HERE (a file edit)
        │  tools/rotation-dsl/compile_dsl.py            (build; validates with dslcheck)
        ▼
bot_rotation_strategies rows (SQL)  ──► the updater applies them; BotRotationMgr::Load reads them
```

The Voidspark importer is one-shot: it writes into this directory and is not part of the routine loop.

## Adding a strategy or a spec

1. Write `bot_rotations_dsl/<strategy>/<spec>_<slug>.dsl` (start by copying a sibling; the header is
   the whole policy).
2. Add a `(strategy, 0)` file if the strategy should carry an "any" row — resolution walks exact
   spec → spec 0 → refuse (`BotRotationMgr`), so a strategy with no matching row plays nothing.
3. Run the compiler, apply the SQL, watch the worldserver's `Bot rotation manager …` line.

`.bots strategy <bot> <name>` and `Bot.Rotation.Strategy` pick which strategy a bot plays; this
directory decides what each strategy *is*.
