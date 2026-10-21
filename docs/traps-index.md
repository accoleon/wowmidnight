# Traps index

Generated from `tools/traps/registry.jsonl` by `tools/traps/tests/registry.mjs --write` — do not edit.
The narrative for each trap is in [`traps.md`](traps.md); this is which guard enforces it and which
test proves the guard (`enforced`), which has a guard but no test yet (`guard`), which has no in-repo
signal to guard and stays prose (`advisory`), and which is kept only for the record (`obsolete`).

Query it with `tools/traps/traps list|search|show <id>|vocab` (the human's zero-token view is `/traps`);
`show` slices one record's narrative section out of `traps.md`, so the narrative is read on demand.

85 records: 16 guard, 5 obsolete, 40 advisory, 24 enforced.

| trap | section | enforcement | guard | test |
|---|---|---|---|---|
| `bot-mgr-shared-container-race` | Bot rotation ladders and the dungeon finder | enforced | `tools/bot-race-guard/bot-race-guard` | `tools/tests/bot-race-guard.sh` |
| `client-compositor-liveness` | Client slice input and rendering | enforced | `client.sh:compositor_alive` | `tools/client-testing/tests/compositor-liveness.sh` |
| `client-container-machine-id` | Client slice input and rendering | enforced | `tools/stack/lib.sh:ensure_machine_id` | `framework/tests/guards-fixes.sh` |
| `client-second-launch-dies` | Client slice input and rendering | enforced | `client.sh:WORLD_USED` | `tools/client-testing/tests/launch-world-used.sh` |
| `commit-before-reap` | Container, stack and agent lifecycle | enforced | `stack.sh:worktree_dirty` | `tools/stack/tests/rm-guard.sh` |
| `slice-stale-seeded-build` | Container, stack and agent lifecycle | enforced | `tools/stack/lib.sh:ensure_slice_rev` | `tools/stack/tests/slice-rev-guard.sh` |
| `workflow-tool-load` | Editing workflow tools | enforced | `tools/tests/tool-load-smoke.sh` | `tools/tests/tool-load-smoke.sh` |
| `evidence-raw-window-R` | Evidence archive and reap predicates | enforced | `framework/lib/guards.mjs:annotateTreeAdds` | `framework/tests/guards-fixture.sh` |
| `evidence-tree-top-R` | Evidence archive and reap predicates | enforced | `framework/lib/guards.mjs:annotateTreeAdds` | `framework/tests/guards-fixture.sh` |
| `integrate-named-integrated` | Log-reading guardrails and work.sh integration | enforced | `framework/lib/guards.mjs:integrationGuards` | `framework/tests/guards-fixes.sh` |
| `recursive-grep-noise` | Log-reading guardrails and work.sh integration | enforced | `tools/hooks/noise-rules.ts` | `.omp/hooks/tests/noise-guard.ts` |
| `rtk-rewrite-defeats-verb-rule` | Log-reading guardrails and work.sh integration | enforced | `tools/hooks/noise-rules.ts:denoise` | `.omp/hooks/tests/noise-guard.ts` |
| `scope-home-absolute-false-block` | Log-reading guardrails and work.sh integration | enforced | `tools/hooks/noise-rules.ts:expandHome` | `.omp/hooks/tests/noise-guard.ts` |
| `streaming-logs` | Log-reading guardrails and work.sh integration | enforced | `tools/hooks/noise-rules.ts` | `.omp/hooks/tests/noise-guard.ts` |
| `dberrors-log-noise` | Reading server state, logs and character rows | enforced | `tools/hooks/noise-rules.ts:DBErrors` | `.omp/hooks/tests/noise-guard.ts` |
| `observe-console-eof-stops-worldserver` | Reading server state, logs and character rows | enforced | `tools/observe/observe:op_console` | `tools/tests/observe-console-eof.sh` |
| `root-script-arg-guard` | Runtime trees, symlinks and relocation | enforced | `tools/tests/arg-guard.sh` | `tools/tests/arg-guard.sh` |
| `slice-branch-before-rename` | Slice ownership, replays and worktree git | enforced | `framework/lib/guards.mjs:integrationGuards` | `framework/tests/guards-fixes.sh` |
| `slice-worktree-git-C` | Slice ownership, replays and worktree git | enforced | `framework/lib/guards.mjs` | `framework/tests/guards-fixes.sh` |
| `migration-duplicate-name` | SQL migration ids, streams and re-apply rules | enforced | `tools/sql-migration/wow-sql-migration` | `tools/sql-migration/tests/selftest.sh` |
| `migration-edit-reapplies` | SQL migration ids, streams and re-apply rules | enforced | `tools/sql-migration/wow-sql-migration` | `tools/sql-migration/tests/selftest.sh` |
| `migration-id-free-newer` | SQL migration ids, streams and re-apply rules | enforced | `tools/sql-migration/wow-sql-migration` | `tools/sql-migration/tests/selftest.sh` |
| `tool-ts-syntax-silent` | Tool authoring in .omp and stub hosts | enforced | `tools/tests/tool-load-smoke.sh` | `tools/tests/tool-load-smoke.sh` |
| `tool-vocabulary-from-the-cli` | Tool authoring in .omp and stub hosts | enforced | `client.sh:ops_json` | `tools/client-testing/tests/selftest.sh` |
| `client-contrast-50` | Client slice input and rendering | guard | `client.sh:Contrast` | — |
| `client-input-isolation` | Client slice input and rendering | guard | `docker-compose.yml` | — |
| `client-prefix-win-build` | Client slice input and rendering | guard | `client.sh:stamp_win_build` | — |
| `stack-sweep-resumed-stack` | Container, stack and agent lifecycle | guard | `stack.sh` | — |
| `evidence-archive-predicate` | Evidence archive and reap predicates | guard | `stack.sh:orphan_stack_dirs` | — |
| `extraction-mask` | Extraction masks and tile ids | guard | `extract-client-data.sh` | — |
| `conf-dir-recursive` | Framework config and RBAC | guard | `framework/lib/guards.mjs:confScanVerdict` | — |
| `conf-ini-section` | Framework config and RBAC | guard | `configs/bots.d/bots.conf` | — |
| `config-dir-flag` | Framework config and RBAC | guard | `docker-compose.yml:--config-dir` | — |
| `force-recreate-restores-image` | Image builds, recreate and rebuild cost | guard | `dev-loop.sh` | — |
| `patch-number-frozen` | Packaging and retired path vocabulary | guard | `framework/lib/guards.mjs` | — |
| `bind-mount-mv-exdev` | Runtime trees, symlinks and relocation | guard | `tools/stack/runtime-relocate.py` | — |
| `git-clean-deletes-links` | Runtime trees, symlinks and relocation | guard | `tools/stack/runtime-relocate.py` | — |
| `symlink-copy-H` | Runtime trees, symlinks and relocation | guard | `stack.sh:copy_reflink` | — |
| `tooling-not-slice-owned` | Slice ownership, replays and worktree git | guard | `.omp/tools/lib/subagent_guard.ts` | — |
| `slice-own-tree-sql` | Slice SQL mounts and the updater | guard | `dev-loop.sh` | — |
| `dungeon-era-chromietime` | Bot rotation ladders and the dungeon finder | advisory | — | — |
| `bot-sessions-packet-noise` | Bot sessions and packet noise | advisory | — | — |
| `uimap-position-areaid-continent` | Bot travel router and TC map lookups | advisory | — | — |
| `bot-route-cursor-cache` | Bots as saved characters | advisory | — | — |
| `bots-saved-characters` | Bots as saved characters | advisory | — | — |
| `client-bindings-no-interacttarget` | Client slice input and rendering | advisory | — | — |
| `client-dead-type-say` | Client slice input and rendering | advisory | — | — |
| `client-glue-no-world-socket` | Client slice input and rendering | advisory | — | — |
| `client-gm-go-leashed-character` | Client slice input and rendering | advisory | — | — |
| `client-go-interaction-aim` | Client slice input and rendering | advisory | — | — |
| `client-input-chord-syntax` | Client slice input and rendering | advisory | — | — |
| `client-launch-precedes-ui` | Client slice input and rendering | advisory | — | — |
| `client-paren-keysym` | Client slice input and rendering | advisory | — | — |
| `agent-registry-loss` | Container, stack and agent lifecycle | advisory | — | — |
| `compose-restand-race` | Container, stack and agent lifecycle | advisory | — | — |
| `db-template-redo` | Container, stack and agent lifecycle | advisory | — | — |
| `dockerd-sigkill` | Container, stack and agent lifecycle | advisory | — | — |
| `slice-run-without-analysis` | Container, stack and agent lifecycle | advisory | — | — |
| `trinitycore-checkout-on-master` | Container, stack and agent lifecycle | advisory | — | — |
| `client-image-bakes-the-entrypoint` | Diagnosing a slice test with a human at the keyboard | advisory | — | — |
| `server-log-truncated-on-restart` | Diagnosing a slice test with a human at the keyboard | advisory | — | — |
| `staging-item-bag-slot-shirt` | Diagnosing a slice test with a human at the keyboard | advisory | — | — |
| `tc-log-trace-compiled-out` | Diagnosing a slice test with a human at the keyboard | advisory | — | — |
| `workflow-tool-snapshot` | Editing workflow tools | advisory | — | — |
| `tile-name-formula` | Extraction masks and tile ids | advisory | — | — |
| `rbac-ids-header` | Framework config and RBAC | advisory | — | — |
| `pch-blast-radius` | Image builds, recreate and rebuild cost | advisory | — | — |
| `bot-postcast-check` | Measuring the bot's rotation from a live run | advisory | — | — |
| `cpp-comments-stale-paths` | Packaging and retired path vocabulary | advisory | — | — |
| `bot-test-teleport-off-route` | Reading server state, logs and character rows | advisory | — | — |
| `character-staging-db-gm` | Reading server state, logs and character rows | advisory | — | — |
| `characters-row-snapshot` | Reading server state, logs and character rows | advisory | — | — |
| `dberrors-one-boot` | Reading server state, logs and character rows | advisory | — | — |
| `position-z-oracle-roofs-and-drift` | Reading server state, logs and character rows | advisory | — | — |
| `reload-config-truncates-logs` | Reading server state, logs and character rows | advisory | — | — |
| `stack-db-no-schema-no-machine-output` | Reading server state, logs and character rows | advisory | — | — |
| `migration-retirement-home` | SQL migration ids, streams and re-apply rules | advisory | — | — |
| `rollback-across-schema-migration` | SQL migration ids, streams and re-apply rules | advisory | — | — |
| `stub-maxbuffer` | Tool authoring in .omp and stub hosts | advisory | — | — |
| `tool-module-in-lib` | Tool authoring in .omp and stub hosts | advisory | — | — |
| `bot-rotation-importer-removed` | Bot rotation ladders and the dungeon finder | obsolete | — | — |
| `classcodex-drafter-archived` | Bot rotation ladders and the dungeon finder | obsolete | — | — |
| `native-dsl-importer-archived` | Bot rotation ladders and the dungeon finder | obsolete | — | — |
| `source-directory-mirror` | Obsolete SourceDirectory mirror | obsolete | — | — |
| `dberrors-cumulative` | Reading server state, logs and character rows | obsolete | — | — |
