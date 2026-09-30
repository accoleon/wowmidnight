# voidspark-compiler — Voidspark's APL family into rotation *data* (roadmap item 264)

The port's unit is **one `bot_rotation_strategies` row per (strategy, spec)** — the policy knobs
plus a **ladder column holding a compiled DSL** (user-decided 2026-09-30, answer 1: *"DSL rows now"*;
this pulls item 267's format forward). The strategy abstraction stays a GoF `BotRotationStrategy`
whose implementations' content is data: loaded and cached once, selected per class/spec/role,
executed by one generic evaluator, with **no per-strategy C++ added**.

## The DSL

One rule per line, first match wins, `#` starts a comment. The vocabulary is a serialization of
Voidspark's *own* predicate surface — one gate name per snapshot call — so the C++ evaluator
implements each gate once and the port's fidelity is limited only by rules that are structurally
unexpressible (answer 4: *"add whatever the family demands"*).

```
when <expr> -> <action>

expr    := ternary
ternary := or ( '?' expr ':' expr )?
or      := and ( 'or' and )*
and     := not ( 'and' not )*
not     := 'not' not | cmp
cmp     := add ( ('<=' | '>=' | '<' | '>' | '==' | '!=') add )?
add     := mul ( ('+' | '-') mul )*
mul     := atom ( ('*' | '/') atom )*
atom    := '(' expr ')' | gate | number | symbol
gate    := NAME [ '(' expr {',' expr} ')' ]        # args are expressions, not only numbers
quant   := ('any' | 'count') '(' set ',' expr ')'
action  := 'cast' id [target] | 'pet_cast' id [target]
         | 'cast_at' id 'at' target                 # the position form; the evaluator
                                                    # falls back to 'cast' with no position
         | 'start_attack' target ('else' target)*    # an ordered chain; the first available wins
target  := 'victim' | 'current_target' | 'untaunted' | 'interruptible' | 'kick'
         | 'lowest_ally' | 'lowest_mana_ally' | 'group_tank' | 'attacker'
         | 'nearby_enemy' | 'self' | 'focus' | 'party_member'
```

* The grammar above is **executable**: `dslcheck.py` is the reference parser, it runs over every
  rule `--dsl` publishes, and it is what the C++ evaluator implements.
* **`party_member`** (added 2026-09-30 for native's `target_type = 3`) is the one target whose
  *candidate list* is filtered by the rule's own gates: the party's tank while it is inside the
  rule's band, else the lowest-health member, skipping anyone not actually hurt, already carrying
  the rule's aura-missing aura, or already the target of a heal in flight
  (`BotRotationMgr::ResolvePartyHealTarget`). It is **not** `lowest_ally` — a healer ladder's aura
  gate must move to the next candidate, not veto the single member the target already picked.
* A bare gate in a boolean position is truthiness (`in_combat`, `knows(871)`, `has_aura(12975)`).
* **Arithmetic over value gates is allowed**, so a computed guard such as
  `(victim_hp * 100) / victim_max_hp <= 20` needs no engine special case.
* **Aggregates**: `any(<set>, <expr>)` and `count(<set>, <expr>)` over the family's loop shapes
  (`for (auto const& a : ctx.bot.raw().combat.attackers) if (… ) return true`), where the element's
  fields are unqualified inside the quantifier (`any(attackers, max_hp >= 5000000)`).
* `symbol` is an enum constant the family compares against (`role == tank`).
* The gate vocabulary, its arity and the `ctx.*` → gate mapping are the tables at the top of
  `aplmap.py`; a gate the mapper emits that is not listed there is reported as engine surface to add.
* `dslcheck.py` also refuses a gate, symbol or quantifier set the **engine** does not carry, because
  the loader (`BotRotationMgr::Load` → `BotRotationDsl::Parse`) refuses such a ladder all-or-nothing
  per `(strategy, spec)` — a typo that got past the parser therefore cost a spec its whole rotation
  at the next boot (measured 2026-09-30). The declared vocabulary lives in `dslcheck.py`
  (`ENGINE_GATES`/`ENGINE_SYMBOLS`/`ENGINE_SETS`, from `aplmap.GATES` plus the mapper's derived
  names and the quantifier element fields) and
  `python3 tools/voidspark-compiler/dslcheck.py --check-engine` re-reads `BotRotationMgr.cpp`'s own
  `GATES[]`/`SYMBOLS[]`/`SETS[]` and reports any name the two sides disagree about. `--check-engine
  [<BotRotationMgr.cpp>]` accepts a path, so a slice can check its own worktree's copy.
* **Arity is read from the engine, not declared here.** `GATES[]` rows carry an optional fourth
  column (the minimum arguments the gate's body reads); `dslcheck` loads it and refuses a call with
  fewer — a call like `has_aura()` otherwise parses and the body answers `Args.empty() ? 0`, i.e. a
  rule that is silently always false. `--check-engine` prints how many gates declare one, so the
  state is visible instead of assumed.

Example (the template, `Apl_Warrior_Protection.cpp`, generated — verbatim):

```
# Taunt (threat-grab)
when ((in_combat and knows(355)) and ready(355)) and untaunted_enemy -> cast 355 untaunted
# Challenging Shout (4+)
when ((in_combat and knows(1161)) and ready(1161)) and count(alive_nearby_enemies, hp > 0) >= 4 -> cast 1161
# Intercept (gap close)
when (((in_combat and victim) and knows(198304)) and ready(198304)) and enemies_within(8) == 0 -> cast 198304 victim
# Shield Block (mitigate)
when (((in_combat and knows(2565)) and ready(2565)) and power(1) >= 20) and not has_aura(2565) -> cast 2565
```

## Why a compiler rather than hand-authored rows

The mine ships **39 per-spec APLs (1 086 rules) plus 13 per-class baselines at spec 0 (159 rules) =
52 rule tables / 1 245 rules** (`docs/third-party-cores/voidspark-findings.md`). One spec by hand is
one roadmap item (~24 rotation rows + ~20 condition rows + spell-id verification), so the family is
~39 such items and degrades quadratically; the *gates* are a small enumerable vocabulary, so the
mapping is **per rule, not per file**. A rule the translator cannot express is **refused with its
reason and its rule name**, never guessed — and, by answer 3 (*all-or-nothing per spec*), a spec with
any refusal is not published at all and stays `native`.

## The target row (stage 3's contract)

One row per (strategy, spec) in `characters.bot_rotation_strategies`, a **new** migration (an edit
to an applied one never re-runs; ids must sort after the applied stream — characters
`2026_09_30_21`, world `2026_09_30_07` as of 2026-09-30 — and a migration name must exist in exactly
one mounted stream):

```sql
CREATE TABLE `bot_rotation_strategies` (
  `name`                varchar(32)      NOT NULL,
  `spec_id`             int unsigned     NOT NULL DEFAULT 0,  -- 0 = the strategy's "any" row
  `comment`             varchar(255)     NOT NULL,
  `threat_ceiling`      float            DEFAULT NULL,
  `threat_ceiling_aoe`  float            DEFAULT NULL,
  `hold_tank_swing`     tinyint unsigned NOT NULL DEFAULT 0,
  `wait_for_attack_ms`  int              DEFAULT NULL,
  `peel_taunt`          tinyint unsigned NOT NULL DEFAULT 0,
  `out_of_melee_ladder` tinyint unsigned NOT NULL DEFAULT 0,
  `ladder`              mediumtext       NOT NULL,            -- the compiled DSL, one rule per line
  PRIMARY KEY (`name`, `spec_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

Resolution is answer 2: exact `(name, spec)`, else `(name, 0)`, else refuse. The table is the renamed
`bot_strategy` with the ladder column added, and it **retires `bot_rotation` (599 rows) and
`bot_rotation_condition` (151) as the runtime representation** — so both strategies must arrive as
ladder text, `voidspark` from the APL family (this tool) and `native` from the classcodex/SBA source
(`tools/rotation-compiler`, item 266's follow-on 2), or the engine keeps two loaders.
`bot_rotation_spec` (the 13 class → default spec rows) stays: it is a mapping, not a ladder.

## Where the sources are

Inside `third-party-cores/Voidspark/patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch`
(11.7 MB) — that repo is a *packaging* repo with no `src/` tree on disk, and a `grep` over the patch
stops at ~4 MB while its core hunks sit past line 266k, so **the patch must be read by line**, never
by grep (AGENTS.md's mining trap). Each `Apl_*.cpp` is a file-static
`ApRule const kRules[] = { { ShouldX, DoX, "name" }, … }`; the actions call one of four emitter verbs
(`cast`, `cast_at`, `start_attack`, `pet_cast`), and the class/spec come from the unit's own
`RegisterRotation(CLASS_X, <spec>, ApRotation{kRules})`.

## Stages

1. **`--inventory`** — *done and verified*: extract every `Apl_*` translation unit from the patch,
   parse its `ApRule` arrays and count rules/verbs per file. It reproduces the findings doc's measured
   family **exactly**: 39 per-spec APLs / 1 086 rules, 13 baselines / 159, 52 tables / 1 245 rules.
2. **`--dsl`** — *built 2026-09-30*: translate every rule to the DSL, validate every emitted spell id
   against the server's spell data (`--spell-names`), write one `.dsl` per clean spec plus
   `refusals.md` (per spec: rules mapped, and every refusal with its reason) and `spell-ids.txt`.
   **The id oracle has one supported producer, `--dump-spell-names`** (added 2026-09-30 after the
   trap was measured): the server's spell data is the client's `SpellName` DB2 **including the WDC5
   copy table**, so 974 (Earth Shield), 23922 (Shield Slam) and 12294 (Mortal Strike) exist only as
   copy ids — a TSV built from the DB2's own record list lacks them and **publishes 0 of 52 specs**
   (231 of 510 emitted ids read as unknown). Through `dev-tools/wowdb2`'s `by_id` the run reproduces
   the numbers below exactly.
   Measured on the family: **39 spec units, 1 086 rules seen (the inventory's own total - the two
   agree), 771 mapped / 315 refused**; the template `Apl_Warrior_Protection` maps **all 31** rules
   and is the one spec published. (`CLASS_DEATH_KNIGHT`/`CLASS_DEMON_HUNTER` are spelled with an
   underscore where the other eleven are not - five spec units were silently absent from the report
   until the class lookup normalised that.) The id validator reproduces the mine's own claim
   (401150, the bogus Avatar id, is absent) and finds **five more ids absent from 69933**
   (121411, 152173, 152262, 196937, 203538 — each confirmed by the server's own `.lookup spell id`
   answering `No spells found!`), which is exactly the drift answer 5 anticipated.
3. **The policy per spec** — a **new** migration keying the strategy row by `(name, spec_id)` with a
   **spec-0 “any” row** and the `spec → 0 → refuse` fallback (answer 2); an *edit* to an applied
   migration never re-runs, so this cannot be bolted onto an existing file. It creates
   `bot_rotation_strategies` — the DDL and the resolution rule are in **The target row** above.
4. **The C++ evaluator** (item 267) — the recursive-descent parser over the grammar above plus one
   predicate per gate, and the per-spec `bot_strategy` resolution. A slice job: the DSL is the frozen
   interface, and it ships with this tool's refusal report as its specification.
5. **Fidelity review and the A/B** — regenerate Protection from `Apl_Warrior_Protection.cpp`, diff it
   against our 24 live `voidspark` rows (the 6 documented drops must appear as explicit refusals, the
   4 silent re-expressions as diffs), then A/B native-vs-voidspark with the metrics logger
   (patches 0255-0257). **Item 221's earlier A/B is confounded, not established**: its null verdict
   blamed the Stockade trash, and item 262 measured that the deaths were the party's own aggro
   (nothing hostile within 26 yd of the landing; the blob was bought by the tank's walk), so a clean
   comparison is only possible now.

## Fidelity guard

**Three** invariants are checked for every unit and printed into `refusals.md`; a spec that fails
any is **not published**, so neither a dropped disjunct nor a rule the evaluator could not read can
pass as a mapped rule (the all-or-nothing gate alone could not see either):

* `rules == mapped + refused` — no rule silently lost;
* per rule, `disjuncts emitted >= true-returning paths in the source` (the early-return style yields
  exactly one top-level disjunct per `return` that can be true). `ShouldShieldWall` — three exits
  (an unconditional `hp<=20` floor, the pre-emptive pile-on lever, and the staggered `hp<=35` branch
  that holds behind Last Stand) — reports `true-returns=3 disjuncts=3`; the first version of the
  walker zeroed the running state after a taken return instead of narrowing it, and rendered that
  rule with one disjunct, which this check now fails.
* **every published rule parses under `dslcheck.py`** — the grammar is *executable*, and this file
  is the one the C++ evaluator implements. Added 2026-09-30 after the defect it exists for was
  measured: the mapper emitted `cast_at 228920 at victim_info_x` (the position form naming a struct
  *field* rather than its owner) in the published spec, a token the documented grammar had no
  production for — it had passed both other invariants and the id validator, and would have failed
  in the evaluator as "the DSL is wrong" rather than "the mapper is". The fix is in
  `aplmap.py`'s `TARGET_ALIASES`/`two_arm_action` (an axis suffix comes off before the target
  lookup, and `victim_info -> victim`); the detector re-runs on every `--dsl`.

Measured 2026-09-30 across all 39 spec units: **0 fidelity failures, 0 `mapped+refused` mismatches,
0 conformance errors in the published text**.

Run it standalone as `python3 tools/voidspark-compiler/dslcheck.py <file.dsl>` — one line per
offending rule, a count, and a non-zero exit when anything fails. It checks names as well as shape:
an unknown action, target, gate, symbol or quantifier set is a refusal, so a typo cannot reach a
`bot_rotation_strategies` row (`--check-engine` re-reads the engine's own tables and reports any name
where this parser and `BotRotationMgr.cpp` disagree).

## Refusal classes still open (measured 2026-09-30)

| class | rules | what it needs |
|---|---|---|
| parameterised helper predicates (`TargetExecuteRange(ctx, 35)`, 76×) | 76 | inline the helper at the call site with its arguments substituted |
| two-arm actions (`if (v) e.cast_at(S, v->pos); else e.cast(S, victim)`) | 34 | a DSL decision (see the round's digest) |
| struct locals (`HealTarget t{ ctx.bot.raw().guid, … }`, 39×) | 39 | named-field binding for the family's local structs |
| `Duration::count()` on an aura (`a->remaining.count() <= 4500`, 31×) | 31 | an aura-remaining gate in seconds |
| the `AlwaysInCombat -> DoAutoAttack` target-resolution chain | 19 | a DSL decision (see the round's digest) |
| brace/array initialisers, `else if` chains deeper than one, action bodies that mutate a target | rest | per-rule refusal, reported |

Usage:

```
compile_voidspark.py --inventory                                      # the family, no files written
compile_voidspark.py --dump-spell-names build/voidspark/ids.tsv       # the id oracle (by_id)
compile_voidspark.py --dsl --spell-names build/voidspark/ids.tsv [--out build/voidspark]
```

`--dbc <dir>` overrides the DB2 directory for `--dump-spell-names` (default `data/dbc/enUS`).
