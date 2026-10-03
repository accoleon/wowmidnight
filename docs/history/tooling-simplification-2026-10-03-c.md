# Tooling simplification round (3) — 2026-10-03

The third 2026-10-03 streamlining pass (see
[`streamline-2026-10-03-decisions.md`](streamline-2026-10-03-decisions.md) and
[`tooling-simplification-2026-10-03.md`](tooling-simplification-2026-10-03.md)). Prompt: *"continue
streamlining and simplifying the tools available in this project. What else could be simplified and
made more effective and token efficient?"* Three parallel read-only audits the earlier passes had not
deep-dived — `framework/` + the `.omp` framework modules, `dev-tools/`, and the per-tool test
harnesses — plus local measurements; every headline was re-verified before editing.

## What landed

| # | change | effect |
|---|---|---|
| 1 | New `tools/tests/harness.sh` — the ONE assertion vocabulary (`check`/`contains`/`absent`/`exit_is`/`run`/`finish`); six selftests source it | ~117 duplicated helper lines removed across `bot-config`/`status`/`roadmap`/`traps`/`sql-migration`/`build`; a suite's bespoke runner (sql-migration's tool-args `run`, build's `resolve`) is a documented override |
| 2 | `.omp/tools/lib/framework/guards.ts` — one bridge to `framework/lib/guards.mjs`; `runGuards`/`GuardsRun`/the exec-parse-error body | The identical ~20-line helper was copy-pasted into `wow_integration`/`wow_promotion`/`wow_prune_slices`; now one. The per-concern payload TYPES stay in their modules (each narrows only what it reads) |
| 3 | `framework/README.md` drift fixed | bundle row loses the stale "(5.1 MB)" (now ~27 MB); the `work.sh` layout line lists all nine verbs; the gate table gains the `roadmap` gate it omitted and the `conf` gate now names `configs/bots.d/bots.conf` too; `prune` listed among the thin adapters |
| 4 | `framework/lib/guards.mjs` DEFAULTS | four keys never read anywhere (`patchMap`, `stacksDir`, `templates`, `maxBranches`) deleted |
| 5 | `wow_update_third_party_cores.ts` prose | the retired "patch series" phrasing fixed; the tombstone bullet for the deleted `NokrebCore` repack dropped (the directory no longer exists) |
| 6 | `dev-tools/wowdb2/tests/test_compilers.py` + `tools/tests/run-all.sh` | the stale rotation assertion (`(72, 0, 6552` → the current `'native', 72, 0, 6552` — the emitter gained a strategy column; the spell values are unchanged) fixed, and the 23-test wowdb2 suite (~32 s) + the nav-links suite (~1.2 s) wired into the full tier — they had run in no tier |
| 7 | `dev-tools/nav-links/README.md` | the `samples/authored-mouths.jsonl` file (referenced only as "the 3-pair route sample") now named by path |

## Verification

`./check.sh` full tier: **24 suites, 0 failed** (was 22). `--fast`: 15 suites, **2.57 s**.
`bash -n` on every touched shell script; `tool-load-smoke.sh` loads all 12 `.omp` modules after the
`guards.ts` extraction.

## Decided against (or still open)

- **Bundle tip/sync** is still computed in two places (`work.sh` `bundle_head`/`bundle_in_sync` vs
  `guards.mjs` `bundleTip`/`bundleInSync`). Left forked on purpose: `work.sh status|start` must run
  without `bun`, and merging would force the gate runtime onto the ungated verbs.
- The `.omp` concern modules keep their unreachable registration metadata (`name`/`label`/…): the
  2026-10-01 merge kept that shape deliberately.

## The four answered decisions (this round)

| decision | answer | landed |
|---|---|---|
| AGENTS.md *Slice layout* is 2026-10-01 history | offload it, keep the live trap + pointers | the 232-logs story and the "recipe is historical" rule are gone from AGENTS.md (they were already verbatim in `docs/dev-stacks.md`); a one-line pointer replaces them. ~600 B off every always-loaded prompt |
| `<concern>.<verb>` declared in `wow_framework.ts` **and** in each module | derive the wrapper's list from the modules | each concern exports its `OPS`; `wow_framework.ts` builds `CONCERNS` from them. One source — a module-only verb can no longer be unreachable |
| `patch-map.tsv` `new_sha` no longer resolves after the 2026-09-30 rebase | annotate as pre-rebase historical | `framework/README.md` *Reading the retired numbering* now says `new_sha` is historical only and the resolution path is `old_sha`/`subject`; the awk example drops the dead `-> new_sha` |
| prune and cores concerns had no test | add one each | `.omp/tools/tests/wow_prune_slices.ts` (report deletes nothing, prune `git branch -D`s exactly the prunable names, a guards failure is `isError`) and `.omp/tools/tests/wow_update_third_party_cores.ts` (clean+behind → ff, `core=` narrows, a dirty/wrong-remote checkout is never merged, `status` writes nothing). Both wired into `run-all.sh`, full **and** fast tiers |

## Verification (this round, all)

`./check.sh` full tier: **26 suites, 0 failed**. `--fast`: 17 suites, **2.7 s**.
