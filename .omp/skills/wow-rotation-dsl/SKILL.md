---
name: wow-rotation-dsl
description: The bot rotation DSL — `bot_rotations_dsl/` is the committed source of every strategy row, one file per (strategy, spec), compiled to SQL by `tools/rotation-dsl/compile_dsl.py`. Read before tuning a bot's rotation, adding a spec/strategy, or adding a gate.
---

## The rotation DSL and its source tree

**`bot_rotations_dsl/` is the source of what a bot casts** (user steering 2026-09-30). One file per
(strategy, spec) *is* one `characters.bot_rotation_strategies` row: a header of directives (the row's
combat policy) and then the ladder. SQL is the delivery mechanism; a tuning edit is a file edit, and
the only C++ change a behaviour edit needs is a **new gate**.

```
bot_rotations_dsl/
  <strategy>/                 # == bot_rotation_strategies.name (native, voidspark, …)
    <spec_id>_<slug>.dsl      # == spec_id (0 = the strategy's "any" row); slug is for the reader
```

`bot_rotations_dsl/README.md` is the tree's own contract. The directory name must equal the
`strategy` directive and the filename's leading number the `spec` directive; the compiler refuses a
disagreement.

### The grammar is executable

`dslcheck.py` is the reference parser **and** the specification the C++
evaluator implements — the productions are written out in
[`tools/rotation-dsl/README.md`](../../../tools/rotation-dsl/README.md) ("The grammar"), and the
tables they are enforced from (`TARGETS`, `ACTIONS`, the quantifier shape, the header
`DIRECTIVES`) live in the parser beside it. Do not re-derive the grammar from prose.

```
when <expr> -> <action>          # one rule per line, first match wins, '#' starts a comment
expr  := ternary / or / and / not / cmp / add / mul / atom      # see the file for the exact BNF
atom  := '(' expr ')' | gate | number | symbol
gate  := NAME [ '(' expr {',' expr} ')' ]        # args are expressions: kick_target(in_battleground or in_arena, 5)
quant := ('any' | 'count' | 'first') '(' set ',' expr ')'   # `first` returns the matching element (a unit)
action:= 'cast' id [target] [empower N] | 'pet_cast' id [target] | 'cast_at' id 'at' target [empower N]
       | 'start_attack' target ('else' target)*
target:= victim | current_target | untaunted | interruptible | kick | lowest_ally
       | lowest_mana_ally | group_tank | attacker | nearby_enemy | self | focus | party_member
       | first '(' set ',' expr ')'                 # the aggregate's element: a unit, so also a target
```

* A bare gate in a boolean position is truthiness (`in_combat`, `knows(871)`).
* Arithmetic over value gates is allowed: `(victim_hp * 100) / victim_max_hp <= 20`.
* `party_member` is **not** `lowest_ally`: it is native's `target_type = 3` — the party's tank while
  it is inside the rule's band, else the lowest-health member, skipping anyone not hurt, already
  carrying the rule's aura-missing aura, or already the target of a heal in flight — and its gates
  filter the *candidate list*, not one picked member.
* A gate name is checked, not assumed: the **declared** vocabulary is
  `tools/rotation-dsl/dsl_vocab.py` (`GATES: name -> (kind, arity)` — the one place a new gate is
  declared), and `dslcheck.py` carries the engine's own
  (`ENGINE_GATES`/`ENGINE_SYMBOLS`/`ENGINE_SETS`) and refuses a name outside them, because the C++
  loader refuses such a ladder *all-or-nothing per (strategy, spec)*. `dslcheck.py --check-engine`
  re-reads `BotRotationMgr.cpp`'s `GATES[]`/`SYMBOLS[]`/`SETS[]` and reports every name the two sides
  disagree about, so the declared copy cannot drift silently. A genuinely new gate is engine surface
  (C++), never papered over in a ladder. Gate **arity** is read from that same table: a `GATES[]` row
  declares the minimum arguments its body reads, and a call with fewer (e.g. `has_aura()`) is refused —
  the bodies answer `Args.empty() ? 0`, so a short call would be a silently dead rule. Extra arguments
  stay accepted (several bodies ignore them by design), so it is a minimum, not an exact count.

### The header directives (the row's own columns)

| directive | column | absent means |
|---|---|---|
| `strategy` (required) | `name` | — |
| `spec` (required) | `spec_id` | — |
| `comment` | `comment` | empty |
| `threat_ceiling`, `threat_ceiling_aoe` | same | NULL — inherit `Bot.Assist.*` |
| `wait_for_attack_ms` | same | NULL — inherit `Bot.Assist.WaitForAttack` |
| `hold_tank_swing`, `peel_taunt`, `out_of_melee_ladder` | same | 0 |

### The loop

```bash
python3 tools/rotation-dsl/compile_dsl.py --check     # validate the tree + is the built SQL current?
python3 tools/rotation-dsl/compile_dsl.py --write     # render build/rotation/bot_rotation_strategies.sql
python3 tools/rotation-dsl/dslcheck.py bot_rotations_dsl/native/73_protection.dsl   # one file
python3 tools/rotation-dsl/dslcheck.py --check-engine   # declared vocabulary vs the engine tables
tools/rotation-dsl/dslview.py --class paladin          # each ladder as a priority list: Rebuke > Avenging Wrath > ...
tools/rotation-dsl/dslview.py native/70 --rules         # per rule: action, target, condition (spell ids by name)
```

Apply the SQL through the normal migration path (a slice's tree migration, or `local_sql_fixes/` when
no branch carries it) and watch the worldserver's `Bot rotation manager loaded …` line at boot. The
worldserver loads rows, not files: a tuning edit is live only after the SQL is applied and the server
restarts.

### Recipes

* **Change a threshold / an order** — edit the rule line; rules are first-match-wins, so moving a rule
  up is how a priority changes.
* **Add a rule** — write it anywhere below the rules it must lose to; a spell the bot does not know
  (`knows(id)`) is simply false, so a rule can lead a ladder unconditionally.
* **Add a spec** — copy the closest sibling, set `spec <id>` and the filename's number, keep the
  ladder; the policy directives are the file's own.
* **Add a strategy** — a new directory + one file per spec, and a `0_any.dsl` when the strategy
  should answer for specs it does not cover (resolution walks spec → 0 → refuse). `.bots strategy
  <bot> <name>` and `Bot.Rotation.Strategy` select it; a strategy with no ladder for the bot's spec
  is *refused* rather than played.
* **Retune the combat policy** — the directives; a `NULL` (absent) column means "inherit the
  `Bot.Assist.*` config key".

### What needs C++ (and what does not)

* A **new gate** (a predicate the DSL does not have): declare it in `tools/rotation-dsl/dsl_vocab.py`'s
  `GATES` (name, kind, arity — the single declared vocabulary `dslcheck.py` reads), and implement one
  predicate in the evaluator's `GATES[]` with its **arity** in the same row — that engine table is the
  authority `dslcheck.py --check-engine` compares against, and the arity is what stops a short call from
  becoming a silently dead rule. That is the only engine surface the DSL cannot reach.
* Everything else — which spell, when, on whom, in what order, under what thresholds — is a DSL edit.
* The walker's global behaviour stays in C++: GCD/cooldown handling behind `ready(id)`, the
  cast preconditions, target resolution for `party_member`, and the derived-default gate bodies the
  native ladder names (`own_aura_up`, `weapon_imbued`, `poison_class_up`, `heal_not_needed`,
  `dot_still_running`).

### The importers (one-shot, not part of the loop)

* `tools/voidspark-compiler/compile_voidspark.py --dump-spell-names <tsv> --dsl …` — Voidspark's APL family
  → DSL. Rerun only when `third-party-cores/Voidspark` updates; the `--dump-spell-names` producer is the
  only supported id oracle (a raw DB2 record scan misses the WDC5 copy ids and refuses every spec).
* the native SBA-ladder importer — **retired 2026-10-03** (its target tables were dropped), kept
  byte-verbatim under `docs/history/retired-rotation-compiler-2026-10-03/` — do not run it. It wrote
  `bot_rotations_dsl/native/*.dsl` once from native's SBA ladder + the live condition rows, and it
  **never overwrote a hand-tuned file**: the fresh import landed as a `.reimport` sibling and the
  difference was named.

### Traps

* **A rule the grammar cannot express is refused, never guessed** — the importers report it, and a spec
  is published all-or-nothing.
* **`--check` is not a validator of the DB** — it compares the tree against the rendered artifact. The
  applied rows are what the server plays.
* **A new file that disagrees with its own name/directory fails the whole run** (the compiler names the
  file and the fix).
* **Two strategies may both cover one spec** (native's and voidspark's `73_protection.dsl` are
  different ladders); the bot's strategy decides which plays.
