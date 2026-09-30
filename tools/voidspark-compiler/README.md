# voidspark-compiler — Voidspark's APL family into rotation *data* (roadmap item 264)

The port's unit is **a configuration row per spec**, not a per-spec C++ file: the design contract
(roadmap row 264, user, verbatim) is a `BotRotationStrategy` abstraction whose implementations'
content is sql — the `bot_strategy` policy row plus the `bot_rotation` / `bot_rotation_condition`
ladders — loaded and cached once, selected per class/spec/role, executed by the existing generic
walker, with **no per-strategy C++ added**. Patch 0215 is that seam; this tool fills the data.

## Why a compiler rather than hand-authored rows

The mine ships **39 per-spec APLs (1 086 rules) plus 13 per-class baselines at spec 0 (159 rules) =
52 rule tables / 1 245 rules**. One spec by hand is one roadmap item (~24 rotation rows + ~20
condition rows + spell-id verification), so the family is ~39 such items and degrades quadratically
(each class's unexpressible set differs); the *gates* are a small, enumerable vocabulary
(`knows_spell`, `is_ready`, `has_aura`, `aura_stacks`, `enemies_within`, `attackers_count`, `hp_pct`,
`power`, `find_aura`, `in_combat`, …) and the 13 baselines are already mechanical (macro
invocations, zero hand analysis). Mappability is nevertheless **per rule, not per file**: a rule's
body is ordinary C++ and some are multi-branch `if` ladders (e.g. `ShouldShieldWall` has four exit
conditions), so those are **refused with a reason**, never guessed.

Architecture follows `tools/rotation-compiler/compile_classcodex.py`: **draft SQL plus a per-spec
refusal report** (rules seen, rows drafted, every refusal with its reason) and `--safe-only`.
Nothing is applied automatically and no migration is edited (see the trap below).

## Where the sources are

Inside `third-party-cores/Voidspark/patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch`
(11.7 MB) — that repo is a *packaging* repo with no `src/` tree on disk, and a `grep` over the patch
stops at ~4 MB while its core hunks sit past line 266k, so **the patch must be read by line**, never
by grep (AGENTS.md's mining trap). Each `Apl_*.cpp` is a file-static
`ApRule const kRules[] = { { ShouldX, DoX, "name" }, … }`; the actions call one of four emitter verbs
(`cast`, `cast_at`, `start_attack`, `pet_cast`).

## Stages

1. **`--inventory`** — *done and verified*: extract every `Apl_*` translation unit from the patch,
   parse its `ApRule` arrays and count rules/verbs per file. It reproduces the findings doc's
   measured family **exactly**: 39 per-spec APLs / 1 086 rules, 13 baselines / 159, 52 tables /
   1 245 rules (`cast` 1 125 exact; `cast_at`/`start_attack` differ by one from the doc's count
   because this counts every call site in a file, including helper definitions).
2. **The mapper + refusal report** (`--safe-only`) — predicate → our condition vocabulary, action →
   a `bot_rotation` step, one draft row per mappable rule, everything else refused with its reason.
3. **The policy per spec** — a **new** migration (`bot_strategy` gains a spec dimension,
   `PRIMARY KEY (name, spec_id)`); an *edit* to an applied migration never re-runs, so this cannot be
   bolted onto an existing file.
4. **Fidelity review and the A/B** — regenerate Protection from `Apl_Warrior_Protection.cpp`, diff it
   against our 24 live `voidspark` rows (the 6 documented drops must appear as explicit refusals, the
   4 silent re-expressions as diffs), then A/B native-vs-voidspark with the metrics logger
   (patches 0255-0257). **Item 221's earlier A/B is confounded, not established**: its null verdict
   blamed the Stockade trash, and item 262 measured that the deaths were the party's own aggro
   (nothing hostile within 26 yd of the landing; the blob was bought by the tank's walk), so a clean
   comparison is only possible now.
