# voidspark-compiler — Voidspark's APL family into rotation DSL

A **one-shot importer**, not a build step: it translates the pinned third-party Voidspark APL family into
the shared rotation DSL and imports into the framework tree's `contrib/bots/rotations/voidspark/`. The committed `.dsl` is the
source (a tuning edit is a `.dsl` edit, and `contrib/bots/rotation-dsl/compile_dsl.py`
turns it into a `bot_rotation_strategies` row); re-run this tool only when the family moves.

The grammar is the shared one: parser `contrib/bots/rotation-dsl/dslcheck.py`, gate vocabulary
`contrib/bots/rotation-dsl/dsl_vocab.py`, documented in `contrib/bots/rotation-dsl/README.md` (all in the framework tree). This tool's own mapping
tables (`ctx.*` to gate, `TARGET_ALIASES`, `RAW_FIELDS`) live in `aplmap.py`.

```bash
compile_voidspark.py --inventory                            # the family: files, rules, verbs
compile_voidspark.py --dump-spell-names build/vs-ids.tsv    # the spell-id oracle
compile_voidspark.py --dsl --spell-names build/vs-ids.tsv --out build/voidspark
compile_voidspark.py --dsl --spell-names build/vs-ids.tsv --publish   # + the committed tree
```

## Inputs

The APLs sit inside `third-party-cores/Voidspark/patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch`
(11.7 MB, no `src/` tree on disk); read it by line, never by grep, which stops at ~4 MB. Each `Apl_*.cpp`
is a file-static `ApRule const kRules[] = { { ShouldX, DoX, "name" }, … }` registered with
`RegisterRotation(CLASS_X, <spec>, ApRotation{kRules})`; actions call `cast`, `cast_at`, `start_attack` or
`pet_cast`. The family is 39 per-spec APLs plus 13 per-class baselines (spec 0).

The spell-id oracle is the server's `SpellName` DB2 **including the WDC5 copy table** (974, 23922 and
12294 exist only as copy ids); `--dump-spell-names` is its one supported producer, through
`dev-tools/wowdb2`'s `by_id`. A TSV built from the record list alone publishes no spec.

## Output and guards

* `--dsl` writes one `.dsl` per clean spec plus `refusals.md` (per spec: rules mapped, every refusal with
  its rule name and reason) and `spell-ids.txt`. A rule the translator cannot express is **refused**, never
  guessed, and a spec with any refusal is not published (it stays `native`). A rule whose only spell id is
  absent from the build is *harmless*: dropped, not a refusal.
* Each unit is checked and printed into `refusals.md`; failing any check blocks its spec: `rules == mapped +
  refused`; per rule, emitted disjuncts >= the source's true-returning paths; every published rule parses
  under `dslcheck.py`.
* `--tree DIR` names the framework tree the importer reads `dslcheck.py` and `contrib/bots/rotations/` from and `--publish` writes into (default `$SRC`, else `<root>/trinitycore`). Run the importer against a slice's `stacks/active/<name>/tree`, never the live clone.
* `--publish [DIR]` (default `<tree>/contrib/bots/rotations/voidspark`) validates every file before writing any
  (`dslcheck.parse_document` plus `compile_dsl.py`'s name/dir agreement) and never overwrites a differing
  destination: the new text lands beside it as `<dest>.reimport`. The file name is `<spec>_<slug>.dsl`, the
  slug mirroring `contrib/bots/rotations/native/` when that exists, else the APL name lowercased.
* Gate targets are produced in `aplmap.py`'s `gate_target()`: an axis or `_guid` suffix comes off before
  the target lookup, and a gate whose selection reads its arguments keeps the call
  (`cast 96231 kick_target(in_battleground or in_arena, 5)`).

## Target row

One row per (strategy, spec) in `characters.bot_rotation_strategies`; its columns (the policy knobs plus
`rotation`) and how a row is built and shipped are in `contrib/bots/rotation-dsl/README.md` ("What a row is",
"The pipeline").
