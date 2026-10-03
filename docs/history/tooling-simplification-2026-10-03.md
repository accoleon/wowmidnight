# Tooling simplification round — 2026-10-03

The second 2026-10-03 streamlining pass (the first is
[`streamline-2026-10-03-decisions.md`](streamline-2026-10-03-decisions.md)). Prompt: *"keep
examining the project tooling, omp tools, scripts, and suggest simplifications and streamlining."*
Four parallel read-only audits (the `.omp` tool layer, the root shell scripts, the `tools/`
compilers, `tools/` infra) plus repo-hygiene scans; every headline claim was re-verified locally
before the ten decisions were put to the user (all ten answered "Recommended").

## What landed

| # | change | effect |
|---|---|---|
| 1 | Retired `tools/rotation-compiler/emit_native_dsl.py` (1470) + `compile_classcodex.py` (557) to `docs/history/retired-rotation-compiler-2026-10-03/` | −2027 lines / −101 KB removed from the live tree; their target tables (`bot_rotation*`, `bot_strategy`) were dropped 2026-09-30 and `emit_native_dsl`'s default path read them (it errored), while it duplicated `compile_dsl.py`'s `bot_rotation_strategies` renderer |
| 2 | New `tools/lib/pycommon.py`; six compilers migrated; the two docker-free DSL checks wired into `run-all.sh` | One repo-root bootstrap, one class-id table (it had already drifted: `CLASS_DEATH_KNIGHT` vs `CLASS_DEATHKNIGHT`), one SQL-literal escaper; `compile_dsl.py --check` (0.06 s) + `dslcheck.py --check-engine` (0.01 s) now run at commit |
| 3 | `tools/stack/lib.sh` grown (usage_from / image_exists / container_exists / online_bots / online_names / reflink_* / slice vocabulary); the five bypassing root scripts source it; new `tools/build/build-guard.sh` owns the one configure-guard decision | 4 local `log` + 2 divergent `die` (~`ERROR:` vs `error:`) collapsed; 7 copy-pasted `online=1` queries → 2 helpers; 16 `docker inspect` probes → 2; the cmake reconfigure guard (two stamp formats, ~105 lines) → one decision; `extract-client-data.sh`'s hardcoded `/home/accoleon/wowmidnight` fixed |
| 4 | `wow_roadmap` tool + `/roadmap` extension learn `record` (and `import-legacy`) | The CLI's `record`/`import-legacy` were unreachable; `/roadmap record 234 --rank 5` silently ran `show record` |
| 5 | `wow_stack` learns `rm --force/--all`, `new --reuse/--fresh/--no-sweep` | A dirty slice worktree had no tool-level escape |
| 6 | `.omp/config.yml` 281 lines / 19.9 KB → 77 lines / 2.76 KB; narrative → [`omp-config-notes-2026-10-03.md`](omp-config-notes-2026-10-03.md) | Values-only config; the 6-vs-10 `maxConcurrency` comment fixed |
| 7 | `xdevInlineDevices` → `["wow_live","wow_stack"]` | Each inlined device schema costs ~0.9k tokens in *every* prompt incl. subagents; `wow_db2`/`wow_client` are slice-agent tools and load on demand |
| 8 | `stack-reaper.ts` detaches its sweep; selftests for both reapers added | It `await`ed a 180 s sweep inside `session_start` (contradicting its own header); both destructive hooks now have tests in the full tier |
| 9 | New `prune` op in `framework/lib/guards.mjs`; `wow_prune_slices.ts` calls it | Deleted ~90 lines of re-implemented `worktree list --porcelain` / `stack.sh list` parsing; the "never prune a running slice" guard now uses the tested source and fails **closed** |
| 10 | Verified drift corrections | `tools/README.md` 13→15 rows + dead `bot_rotation` row fixed; `tools/traps/tests/registry.mjs` gained the reverse trap-anchor check and an exact (not substring) suite-membership check; `sql-migration --help` "basenames"→"tree-relative paths"; `tdb-port` docstring `--expect-pilot` and the `--volume` argument order; timing docs to the measured value |

## A trap paid for during verification (and now guarded)

Smoking `./extract-client-data.sh --help` **launched the real 4-stage extraction** against the
shared `data/` runtime tree — the script had no argument parsing at all. `update-tdb.sh` had the same
hole in its arg `case` (no catch-all): an unknown flag fell through and fetched TDB + re-pointed
`docker-compose.yml`. Both got an explicit `-h|--help` arm and a `*) die` default, and a new
`tools/tests/arg-guard.sh` asserts every root script exits non-zero on an unknown flag (it runs in
both tiers; `timeout 5` catches a block instead of a rejection). The trap is registered as
`root-script-arg-guard`.

The live stack was unaffected (containers stayed up; the extraction stages 3–4 never ran, and the
`data/` trees the server reads — maps/vmaps/mmaps — were untouched).

## Verification

`./check.sh` full tier: **19 suites, 0 failed** (was 14 suites). `--fast`: 12 suites, **1.79 s**
measured, the number now stated in `check.sh`, `run-all.sh`, `tools/tests/README.md`,
`docs/operations.md` and `.githooks/pre-commit`. Every changed root script smoke-tested with
`--help`; `compile_dsl`/`dslcheck`/`guards-fixes`/`guards-fixture` all green; the Python outputs were
`cmp`-verified byte-identical by the migrating worker.

## Deliberate non-changes

- `dev-tools/wowdb2/tests/test_compilers.py`'s `unittest` discovery is **not** in the guard suite: it
  takes 32 s and has two pre-existing failures on the retired rotation path. Only the two fast,
  docker-free DSL checks were wired.
- `compile_dsl.py --check`'s diff-against-`--out` half is vacuous in a fresh checkout (the default
  `--out` is under the gitignored `build/`); the tree-grammar + self-check half is what runs.
- `framework/work.sh`, `runtime-relocate.sh`, `release-source.sh`/`select-source.sh`/`stage-source.sh`
  and `log-retention/prune-logs.sh` still carry their own `log`/`die`/usage spelling and were left
  alone (outside the audited files; a future pass).
- The `guards.mjs` prune tool keeps `git branch -D` in the tool, not the library (the library stays
  read-only).
