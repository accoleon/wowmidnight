# voidspark-compiler — Voidspark's APL family into rotation *data* (roadmap item 264)

The port's unit is **one `bot_rotation_strategies` row per (strategy, spec)** — the policy knobs
plus a **ladder column holding a compiled DSL** (user-decided 2026-09-30, answer 1: *"DSL rows now"*;
this pulls item 267's format forward). The strategy abstraction stays a GoF `BotRotationStrategy`
whose implementations' content is data: loaded and cached once, selected per class/spec/role,
executed by one generic evaluator, with **no per-strategy C++ added**.

This is a **one-shot importer**, not a build step: it emits the first revision of
`bot_rotations_dsl/voidspark/**` from the pinned third-party APL family, and is re-run only when that
family moves. From that first revision on the committed `.dsl` is the source - a tuning edit is a
`.dsl` edit, and `tools/rotation-dsl/compile_dsl.py` is what turns it into a row.

## The DSL

The grammar the mapper emits is the **shared** rotation DSL: the executable parser is
`tools/rotation-dsl/dslcheck.py`, the declared gate vocabulary is `tools/rotation-dsl/dsl_vocab.py`,
and the productions, targets, actions and vocabulary rules are documented with that tooling in
`tools/rotation-dsl/README.md` ("The grammar"). **This file documents the mapping onto it** - it
carries no second copy of the grammar.

The vocabulary is a serialization of Voidspark's *own* predicate surface — one gate name per
snapshot call — so the C++ evaluator implements each gate once and the port's fidelity is limited
only by rules that are structurally unexpressible (answer 4: *"add whatever the family demands"*).
The mapper's own tables (`ctx.*` → gate `SNAPSHOT`, `TARGET_ALIASES`, `RAW_FIELDS`, …) stay here in
`aplmap.py`; the gate *vocabulary* those tables emit against is the shared `dsl_vocab.py`.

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
52 rule tables / 1 245 rules** (`docs/history/third-party-cores-voidspark-findings.md`). One spec by hand is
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
   Measured on the family (2026-10-04): **39 spec units, 1 086 source rules seen (the inventory's own
   total - the two agree), 774 mapped / 302 hard-refused / 10 harmless**; the mapped source rules
   emit **786 DSL rules**, because a *picked* action (its spell id or target comes from a value
   helper) is split into one rule per return branch. The template `Apl_Warrior_Protection` maps
   **all 31** rules and is the one spec published. (A *harmless* rule is one whose only spell id is
   absent from this build - dead weight the ladder may drop - so it neither blocks its spec nor
   counts as a refusal.) (`CLASS_DEATH_KNIGHT`/`CLASS_DEMON_HUNTER` are spelled with an
   underscore where the other eleven are not - five spec units were silently absent from the report
   until the class lookup normalised that.) The id validator reproduces the mine's own claim
   (401150, the bogus Avatar id, is absent) and finds **five more ids absent from 69933**
   (121411, 152173, 152262, 196937, 203538 — each confirmed by the server's own `.lookup spell id`
   answering `No spells found!`), which is exactly the drift answer 5 anticipated.
3. **`--publish [DIR]`** — *built 2026-10-04*: after `--dsl`, write each **clean** spec into the
   committed tree (default `bot_rotations_dsl/voidspark`) as `<spec>_<slug>.dsl` - the row file
   `compile_dsl.py` reads. The header is the family's policy (`strategy voidspark`, `spec <id>`,
   a one-line `comment`, `hold_tank_swing 0`, `wait_for_attack_ms 0`, `out_of_melee_ladder 1`),
   then a provenance comment block, then the ladder (one rule per line). The slug mirrors
   `bot_rotations_dsl/native/<spec>_<slug>.dsl` when that exists (spec 73 → `protection`), else the
   APL identifier lowercased (`Apl_Warrior_Arms` → `warrior_arms`). Two safety rules: **every file
   is validated before any is written** (`dslcheck.parse_document` plus `compile_dsl.py`'s
   name/dir agreement - the `strategy` directive is the directory, the filename's leading number is
   the `spec`; any problem aborts *all* writes and is printed instead), and a destination that
   exists and differs is **never overwritten** - the new text lands beside it as
   `<dest>.reimport`. With the family as it stands the only published spec is 73, whose committed
   row is hand-tuned, so `--publish` writes `73_protection.dsl.reimport` and reports it.
4. **The policy per spec** — a **new** migration keying the strategy row by `(name, spec_id)` with a
   **spec-0 “any” row** and the `spec → 0 → refuse` fallback (answer 2); an *edit* to an applied
   migration never re-runs, so this cannot be bolted onto an existing file. It creates
   `bot_rotation_strategies` — the DDL and the resolution rule are in **The target row** above.
5. **The C++ evaluator** (item 267) — the recursive-descent parser over the grammar above plus one
   predicate per gate, and the per-spec `bot_strategy` resolution. A slice job: the DSL is the frozen
   interface, and it ships with this tool's refusal report as its specification.
6. **Fidelity review and the A/B** — regenerate Protection from `Apl_Warrior_Protection.cpp`, diff it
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
  `aplmap.py`'s `gate_target()` - the one place a gate node becomes target text, reached from both
  `translate_action` and `two_arm_action`: an axis / `_guid` suffix comes off before the target
  lookup (`victim_info_x -> victim_info`, and the alias folds `victim_info -> victim`), and a gate
  whose *selection* reads its arguments keeps the call instead (roadmap item 344 - `cast 96231
  kick_target(in_battleground or in_arena, 5)`, `cast 8921 enemy_without_my_aura(8921, 40)`, `cast
  3411 lowest_hp_on_map(map_id, unknown, 45)`), because a picked unit is emitted as
  `<local>->guid` and the local's own node is the selector call the `_guid` field read would drop.
  A bare `enemy_without_my_aura` target - which reads `Args[0]` and answered `0` - is gone with it;
  the detector re-runs on every `--dsl`.

Measured 2026-09-30 across all 39 spec units: **0 fidelity failures, 0 `mapped+refused` mismatches,
0 conformance errors in the published text**.

Run it standalone as `python3 tools/rotation-dsl/dslcheck.py <file.dsl>` — one line per
offending rule, a count, and a non-zero exit when anything fails. It checks names as well as shape:
an unknown action, target, gate, symbol or quantifier set is a refusal, so a typo cannot reach a
`bot_rotation_strategies` row (`--check-engine` re-reads the engine's own tables and reports any name
where this parser and `BotRotationMgr.cpp` disagree).

## Item 266: the declared value vocabulary and the residue

The 302 hard refusals of the 2026-10-04 census are closed by the *declared* value vocabulary, not
by a caller split. `aplmap.VALUE_HELPERS` names every non-bool helper the family branches on
(`WoundedFriendCount` → `count(party_members, hp_pct <= N)`, `MagicAfflictedAllyCount` → the
`dispellable` count, the pointer pickers → their selector gate, `Known*`/`Best*` → a **derived**
spell name, `TargetDistSq` → `target_distance * target_distance`); `HelperMap.resolve` consults it
*before* the `helper … through a branch` refusal. `PickKnown` is keyed by its constant **pair**
(`consts.get(modern), consts.get(legacy)`), so one derived name covers the five variant pairs.
`DISPEL_WALKS` + `dispel_walk_selector` read the ordered `dispel_candidate(DispelType::X)` walk out
of a helper body (including the inlined lambda form) and name its selector gate.

`ctx.group.lowest_hp_on_map(map_id, role, x, y, z, yards)` keeps the family's positional args minus
the `x, y, z` triple (the engine derives the position from the bot itself): the engine reads
Args[0] = map id, Args[1] = role filter, Args[2] = yard range, e.g.
`lowest_hp_on_map(map_id, healer, 45)`. The role is the existing symbol token
`tank`/`healer`/`damage`/`unknown` (the family's `Role::Dps` normalises to `damage`); a call passing
neither role nor range stays valid (arity is the engine's minimum).

`("derived", name)` is one node through the whole mapper: `render` prints the bare name,
`collect_gates` skips it, `P.call` returns it for the picked-id helpers, and `translate_action`
accepts it in spell position. Its 13 names (`taunt` + the twelve picked abilities) sit in
`dslcheck.ENGINE_DERIVED_SPELLS`; the engine resolves each per bot.

Vocabulary the mapper also needed and hands to the vocabulary step
(`local://voidspark266-undeclared-names.txt`): `kick_target_guid`, `hamstring_target_hp`,
`lowest_mana_caster_guid`/`_max_mana`, `lowest_friend_guid`/`_valid`, `victim_info_x/y/z`, the
`dispel_type` element field, `pet_aura_remaining`. Three names the refusal text once listed need
**no** row: `online` folds to `alive` and `casting_spell` to `spell_id` (`ELEM_FIELD_ALIASES`),
and `self_pos_x/y/z` is already declared by `dsl_vocab.py` and answered by the engine's
`G_SelfPosX/Y/Z`.

### The residue

Empty: the two classes the 2026-10-04 census refused are both closed, and every other class maps.

* **the two-emitter pet idiom** (3 rules: `ShouldPetSpellLock -> DoPetSpellLock` and
  `ShouldPetInterrupt -> DoPetInterrupt` ×2) — one source action emitted **both** `pet_cast` Lock
  and Axe Toss "so whichever pet is out lands the matching one". The DSL ladder is one emitter per
  rule and first-match-wins, so it closes as **two mutually exclusive rules** guarded by the
  declared `pet_has_spell(id)` gate: `… and pet_has_spell(<lock id>) -> pet_cast <lock id> <target>`
  and `… and not pet_has_spell(<lock id>) -> pet_cast <axe id> <target>`, both constants resolved
  through the mapper's const table. The rule's own predicate is unchanged, so exactly one arm can
  fire per tick.
* **`DoBeaconOfFaith`** (1 rule) — the action's inline member-selecting loop now maps to the generic
  `first(<set>, <expr>)` target: `cast <id> first(party_members, not has_aura(<id>))`. The loop's
  other filters (`online && hp > 0`, not self, no Beacon of Light, `role == Tank || Dps`) are the
  rule's own predicate — `ShouldBeaconOfFaith`'s member scan, emitted as the existing
  `any(party_members, …)` aggregate — which the ladder evaluates before the action.

Two classes that looked structural above are **closed**, not refused: `e.cancel_cast()` maps to the
declared `cancel_cast` action verb (the grammar's `ACTIONS`/production and the engine's
`ActionKind::CancelCast` land together), and `ShouldRollTheBones`'s six-id accumulator loop maps to
the declared aura set — `count(own_auras, spell_id == A or … )` plus
`any(own_auras, (spell_id == A or …) and remaining_ms <= k)` (`AURA_SET_LOOP_RE` +
`aura_min_under`; the family's `remaining` is the engine's `remaining_ms`).

The last vocabulary set the mapper emits and does not yet resolve (engine `GATES[]` rows in
flight, `local://voidspark266-undeclared-names.txt`) is 22 rules: `kick_target_guid`,
`hamstring_target_hp`, `lowest_mana_caster_guid`/`_max_mana`, `lowest_friend_guid`/`_valid`,
`victim_info_x/y/z`, the `dispel_type` element field, `pet_aura_remaining` (and the
`charges` engine-API gap, one rule).

`ShouldMetamorphosis`'s `spell = …; else if …` chain, `ShouldDarkness`'s `if (++wounded >= 3)`
counter and the `else { float bx, by, bz; … }` action arm are **not** in the residue: the
brace-less `else` chain is joined and recursed (the `else` runs first so the `then` branch's alias
bindings win), `if (++n >= k)` is read textually, and `action_arms` joins its emitter tail with
`"; "` so a position preamble reaches `translate_action` as separate statements.

The classes the first pass *expected* are **not** in the measured histogram, because they were
closed (or measured differently) in this pass:

* helper call-arguments bind at the call site (`HelperMap.resolve` binds the caller's
  expression/constant into the helper's parameters, so `TargetExecuteRange(ctx, 35)` and friends
  inline correctly);
* an aura alias's `.count()` reads map to the declared `self_aura_remaining`/`target_aura_remaining`
  (`P.arrow`; the family's `.count()` is seconds, the gate is milliseconds, so the compared constant
  is scaled ×1000);
* a braced `std::initializer_list` argument (`PickKnownAndReady(ctx, {A, B, C})`) is parsed as a
  constant list and the helper's `for (id : ids)` is unrolled at translation time (`P.atom`'s `{`,
  `Walker.run`'s list branch), so the *predicate* side of every Paladin `PickKnownAndReady` rule
  maps. What is left of those rules is the action, which re-picks the id (`if (id) e.cast(id, …)`)
  and needs the per-candidate split;
* the **two-arm action** (`if (auto const* v = P) e.cast_at(S, …); else e.cast(S, T);`) no longer
  blocks its rule: `translate_action_arms` emits **one guarded DSL rule per arm** (arm 1 keeps the
  rule's own predicate *and* the arm guard, arm 2 its negation), which is sound because the DSL
  ladder is first-match-wins; the same mechanism splits a *picked-id* action (a local bound to a
  dispatched helper) into one rule per return branch;
* `AlwaysInCombat -> DoAutoAttack` **does** cross a shared header: the helpers live in
  `Apl_Baseline_Common.h`, `ApHealHelpers.h`, `ApDispelHelpers.h`, `ApCrowdControl.h`, which
  `shared_tables` parses into one table (`iter_functions` now tolerates a leading `[[nodiscard]]`,
  without which `ApInPvp`/`CanBeCCd`/`PickOffTargetCC` were invisible and surfaced as "unknown
  snapshot call ApInPvp()"); the chain shape itself is `target_chain`;
* `else if` chains are handled recursively by `Walker.run_if`, any depth;
* the struct-local initialisers (`HealTarget t{ … }`, `ObjectGuid const a[2] = {…}`) and the
  `int64_t(…)` cast are understood by the decl/`P.atom` paths;
* a `ctx.bot.guid()` cast target reads as `self`, `ObjectGuid::Empty`/`nullptr` as the pointer gate's
  own truthiness (`P.cmp`), and `cause -> interruptible` is in `TARGET_ALIASES`.

### What the next step needs

The 18 demanded gates of the parallel engine spec (§`local://voidspark266-gates-spec.md`) plus the
nine mapper names above; the `at <pointer-gate>` production (any gate declared `"ptr"` is an action
target, so no per-token list); `noop` as the `DoNothing` rung. The residue is now empty: the
two-emitter pet idiom closes on the declared `pet_has_spell` gate and `DoBeaconOfFaith` on the
generic `first(<set>, <expr>)` target (see **The residue** above).

Usage:

```
compile_voidspark.py --inventory                                      # the family, no files written
compile_voidspark.py --dump-spell-names build/voidspark/ids.tsv       # the id oracle (by_id)
compile_voidspark.py --dsl --spell-names build/voidspark/ids.tsv [--out build/voidspark]
compile_voidspark.py --dsl --spell-names build/voidspark/ids.tsv --publish [DIR]
```

`--dbc <dir>` overrides the DB2 directory for `--dump-spell-names` (default `data/dbc/enUS`).
`--publish` takes an optional directory (default `bot_rotations_dsl/voidspark`); it is the
committed-tree writer described in **Stages** above, and it refuses (writing nothing) if any file
it would write fails `dslcheck.py`.

## Contradictions in the emitted ladder (roadmap item 345)

`dslcheck.py` proves each published rule *parses* and that every name in it exists; neither it nor
`--publish`'s name/dir check can see that a rule's **predicate is unsatisfiable**. The pass that
finds them is `contradictions.py`; it is clean over the whole tree and wired into `./check.sh`:

```
$ python3 tools/voidspark-compiler/contradictions.py
  94 file(s), 1761 rule(s): 0 dead, 0 with a dead branch
```

The 2026-10-05 publish was not: 26 of the then-1761 committed rules demanded two literals that
cannot both hold — 3 could never fire (`105_restoration.dsl:39` Innervate, `268_brewmaster.dsl:43`
Detox, `581_vengeance.dsl:31` a Metamorphosis arm) and 23 more kept a live branch while losing one
case (the single-target/boss arm of every `victim_info` picker, the interrupt arm of the two Mighty
Bash ladders, one dispel-class arm in each of the six resto/holy/mistweaver/preservation ladders).

The cause was the emission, and item 345 fixed it in `aplmap.py`:

* `action_arms` no longer merges a sibling's negation into an arm's guard. An arm carries *its own*
  condition; the ladder is first-match-wins (`BotRotationDsl.h`), so the earlier arm already decides
  that case and the negated guard only risked contradicting the rule's own predicate (`… and not
  victim_info` beside a `victim_info` disjunct).
* `Walker._run_if` gives a no-`else` body that falls through a live continuation on *both* sides of
  the condition (`not c` as well as `c`), so a predicate like `ShouldBloodlust`'s
  `if (members) { … return false; } return …` no longer loses the `not members` case.
* `if (!m) m = Y;` is modelled as a *picker* (`("pick", [A, B])`): the disjunction `A or B` in a
  boolean position (so Detox's three `dispel_candidate` arms and Immolate's two `find_aura` arms are
  the chain the source builds), the last branch for a member read.
* `drop_conflicting` drops, at emission, only the `or`-disjuncts an appended guard makes
  unsatisfiable — so the committed text moves only where the guard actually conflicted.

The pass is text-level and needs no engine or DB: it consumes `dslcheck.tokenize` and
`dslcheck.split_document`, walks each predicate into its conjunctive-normal-form alternatives, and
reports the ones demanding two literals that cannot both hold (`--json`, `--dead-only`; exit 1 on a
finding). It runs over any directory of `.dsl` files (default `bot_rotations_dsl`) and is part of
the fast tier in `tools/tests/run-all.sh`.

It sees a rule in isolation, not the ladder: a rule an *earlier* rule shadows is still "satisfiable"
and is not reported. That is why the fix keeps each arm's predicate distinct rather than dropping
guards wholesale - see item 345's decision record.
