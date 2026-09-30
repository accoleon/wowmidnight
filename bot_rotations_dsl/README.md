# `bot_rotations_dsl/` — the bot rotation strategies, as source

**This directory is the source of truth for what a bot casts.** One file per (strategy, spec) is one
`characters.bot_rotation_strategies` row: a small header of directives (the row's own columns: the
combat policy) and then the ladder as DSL rules. `sql` is the delivery mechanism, not the source —
the worldserver loads the compiled rows, and the compiler in `tools/rotation-dsl/` turns these files
into the SQL that adds or updates them.

The user's framing (2026-09-30, verbatim): *"DSL (domain specific language) is like a simplified
expression language that can represent how a bot should act. The DSL should be the specification for
everything our bot framework can do in terms of a bot's actions. The goal was to port both our
original native ladders/rotations/strategy, name it as strategy. Then voidspark's apl into the
_same_ DSL. We then intend to commit the DSL into a `bot_rotations_dsl` subdir from the project
root, and use _that_ as the source (that means the apl compiler doesn't always need to rerun, unless
voidspark third-party-core gets updated), and tunings and refinments to a bot's rotations can be
done directly in the DSL, then compiled into SQL rows to be applied, rather than modifying the C++
bot framework core/engine, unless functionality that is not present is required."*

## Layout

```
bot_rotations_dsl/
  <strategy>/                  # the `bot_rotation_strategies.name` - `native`, `voidspark`, ...
    <spec_id>_<slug>.dsl       # one row; `spec_id` 0 is that strategy's "any" row
```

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
peel_taunt 0
out_of_melee_ladder 1

# comments are free-form
when (in_combat and knows(355)) and ready(355) and untaunted_enemy -> cast 355 untaunted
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
| `peel_taunt` | `peel_taunt` | 0 |
| `out_of_melee_ladder` | `out_of_melee_ladder` | 0 |

Rules are one per line, first match wins, `#` starts a comment. **The grammar is
`tools/voidspark-compiler/dslcheck.py`** — an executable reference parser, not prose: the productions,
the gate names, the target vocabulary and the action set all live there, and both the importers and
the compiler validate every file against it. It checks *names* as well as shape, so a typo'd gate,
symbol or set is refused by `compile_dsl.py --check` instead of reaching a row the worldserver then
refuses at load (which costs that spec its whole rotation). A new *gate* is engine surface (C++);
everything inside the grammar — thresholds, order, which spell, which target — is a DSL edit.

## The pipeline

```
Voidspark's APL family (third-party-cores/Voidspark/patches/…)
        │  tools/voidspark-compiler --dsl          (import; rerun only when the mine updates)
        ▼
our SBA/native ladder + the live condition rows
        │  tools/rotation-compiler/emit_native_dsl.py   (import, once)
        ▼
bot_rotations_dsl/**/*.dsl          ◄──── tuning and refinement happens HERE (a file edit)
        │  tools/rotation-dsl/compile_dsl.py            (build; validates with dslcheck)
        ▼
bot_rotation_strategies rows (SQL)  ──► the updater applies them; BotRotationMgr::Load reads them
```

The importers are one-shot: they exist so the DSL could start from the two real ladders (native's 575
steps + 151 condition rows, and Voidspark's APLs) instead of from guesswork. They write into this
directory and are not part of the routine loop. Native's import read the **live rows**, because a
branch migration had re-authored two of its ladders after the last DB2 compile; that drift is
reported by `emit_native_dsl.py --check`.

## Adding a strategy or a spec

1. Write `bot_rotations_dsl/<strategy>/<spec>_<slug>.dsl` (start by copying a sibling; the header is
   the whole policy).
2. Add a `(strategy, 0)` file if the strategy should carry an "any" row — resolution walks exact
   spec → spec 0 → refuse (`BotRotationMgr`), so a strategy with no matching row plays nothing.
3. Run the compiler, apply the SQL, watch the worldserver's `Bot rotation manager …` line.

`.bots strategy <bot> <name>` and `Bot.Rotation.Strategy` pick which strategy a bot plays; this
directory decides what each strategy *is*.
