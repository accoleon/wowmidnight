# Retired rotation compilers (2026-10-03)

Two tools of `tools/rotation-compiler/` are kept here **byte-verbatim**, as the record of how the
committed `bot_rotations_dsl/` tree and the ClassCodex condition rows were produced. Their target
tables — `characters.bot_rotation`, `bot_rotation_condition` and `bot_strategy` — were dropped on
2026-09-30
(`trinitycore/sql/updates/characters/master/2026_09_30_25_characters_bot_rotation_tables_retired.sql`),
and the `.dsl` tree is now the source the engine's `bot_rotation_strategies` rows are compiled from
by `tools/rotation-dsl/compile_dsl.py`.

## `emit_native_dsl.py`

The one-shot importer that read Blizzard's Single Button Assistant data (`AssistedCombat*.db2`) plus
the live `bot_rotation` / `bot_rotation_condition` rows and wrote `bot_rotations_dsl/native/*.dsl`,
one `bot_rotation_strategies` row per (strategy, spec); its `--check` compared a fresh import against
the committed files and the live rows (and was the fidelity gate for both). It is retired because the
tables it read are gone — the `.dsl` tree it produced is the source now, and
`tools/rotation-dsl/compile_dsl.py` renders it.

## `compile_classcodex.py`

The drafter that read the ClassCodex addon's Icy Veins priorities (and `build/rotation/rotations.sql`)
and emitted reviewable `bot_rotation_condition` drafts, with a per-spec refusal report, into
`build/rotation/`. It is retired with the table it emitted into; the reviewed rows it produced are
committed (see `local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql`), and the
gate vocabulary it argued for lives on in `tools/rotation-dsl/dsl_vocab.py`.

The files are kept **verbatim** — they are not runnable against the current schema and are not part of
any pipeline. Current guidance is `tools/rotation-compiler/README.md` (the one live tool) and
`bot_rotations_dsl/README.md` + `.omp/skills/wow-rotation-dsl/SKILL.md` for the live rotation path.
