# Refactor handoff — stopped at the user's request, 2026-09-30

## STOP / delivery status

User: **"Stop and record progress asap, the main agent model is running out of usage."**
All workers were told to stop immediately, preserve edits/evidence, interrupt only their own disposable builds, and report remaining commands. **This is NOT a completed/accepted refactor.** No commits or live promotion were requested or performed. Changes are uncommitted. The outer repo was clean when work began. No nested C++ or applied migration changes were authorized.

Implementation is present, but independent review found defects and final real-image/module proof was still running at the stop. Do not promote or claim completion from the implementation reports alone. Before resuming a worker, check whether its old job/process is still alive; never create two owners.

## User decisions / scope

- Priorities: reduce agent context, speed up build workflow, simplify commands/layout.
- Keep nested TrinityCore clone + tracked thin bundle.
- Build authority: **explicit clean committed `bots` revision**, NOT published bundle. Bare build may use a committed branch revision ahead of the bundle. Bundle is export/recovery; promotion additionally requires it synced for recoverability.
- Automatic context: small contract (6–8 KiB), linked detail, preserved verbatim decisions/evidence.
- Implementation/review delegated to deepseek-flash. User explicitly approved saving overrides; cfg tool saved GLOBAL `task.agentModelOverrides` for task/reviewer/sonic/scout to `deepseek/deepseek-flash:low`. No project .omp/config.yml edits intended.
- Slice-owned SQL was deferred and is NOT part of this change. No live deployment/restart.
- Shared brief: `local://refactor-contract.md` (session artifact); persistent ownership summary below.

## Implemented work and ownership

### ContextDocs

Owns AGENTS.md, both roadmap indexes, docs/history archives, docs/operations.md, docs/traps.md, docs/decision-digest.md, docs/dev-stacks.md, affected .omp skills and wow-slice agent path instructions. Also granted current path corrections in docs/third-party-cores/{voidspark-apl-family-findings,roleplaycore-findings}.md.

- AGENTS originally 80,492 B; latest reported size around 8,016 B (edits continued; remeasure once at final sync, bound <=8192).
- ROADMAP originally 213,315 B -> 17,217 B; done originally 108,330 B -> around 27,807 B.
- Original records copied byte-exactly to docs/history/{agents,roadmap,roadmap-done}-verbatim-2026-09-30.md.
- Original SHA256: agents `4bf11fc83848310a174bca19fb230106745d084aa5b7c6b0477b8f8fcb2cf916`; roadmap `7b87af7fa2cc2a1797add205809f8728d4c3ee01a032dca5e6ec61e766a928e2`; done `ffc74692f0261ebdf4850504a4fb6a1b42bc1d56fea08e65bb09afbefe25ee2a`.
- Preservation census: 76/76 open rows, 210/210 done rows, 14/14 decision pointers; duplicate IDs/partial outcomes retained. Independent reviewer corroborated prefix/ID/hash preservation.
- Final doc synchronization/census remains; avoid duplicating full JSON schemas and smoke recipes across operations/skills/build guide. Build details should have one authority: docs/build-tooling.md.

### RotationLanguage — implemented and exercised

- Moved tools/voidspark-compiler/dslcheck.py -> tools/rotation-dsl/dslcheck.py, no shim.
- Shared vocabulary now tools/rotation-dsl/dsl_vocab.py; grammar no longer depends on Voidspark importer.
- Updated compile_dsl.py, compile_voidspark.py, aplmap.py, emit_native_dsl.py and compiler READMEs + bot_rotations_dsl/README.md.
- Agent measured before/after **byte-identical 203,907-byte SQL, 56 rows**; 7 valid/invalid grammar A/B cases identical, including derived taunt and short-arity refusal; --check-engine agrees (79 gates, 16 declaring arity); importer CLIs load. Temporary A/B tree removed.
- Independent review found no DSL defect. No authored .dsl, SQL, or C++ changed.

### WorkflowLayout

Owns framework/, stack.sh, client.sh, stacks compose/readme, .omp/tools, .gitignore, local_sql_fixes/README.md; granted tools/client-testing/lfg-role-probe.sh active-path change.

- Moved local_sql_fixes/cpp/{work.sh,bots.bundle,patch-map.tsv,README.md} -> framework/. No old-path shims.
- Bundle preserved: 5,095,846 bytes, SHA256 `984414f6268d0e4a3eba86a1e39bbf0d3783a1b54eb0366a640269219a397da0`.
- Patch map preserved: 313 lines, SHA256 `ee17ef51389c8e0f754e91f29a7f3a3de0fcdc73eb522b5fc50000eea76e4e64`.
- Shared node-loadable safety backend framework/lib/guards.mjs; work.sh and thin integration/promotion adapters use it. Default compact reports, --diagnostics for detail. CLI check default = integrity+ancestry; --rebase = distinct scratch replay.
- Reported timings: cheap check 62 ms, scratch replay 4323 ms; these are worker measurements, not end-to-end build acceleration.
- Active stacks now **stacks/active/<name>/**. Historical evidence dirs, archives and templates stay at original stacks/<archive> and stacks/{db,client}-template paths. Worker measured zero active stacks before change. Cleanup is structurally bounded to active/.
- Initial report: 64 disposable fixture assertions passed, but independent review then found critical uncovered defects (below). Do not treat that count as final acceptance.
- `.gitignore` unanchored `build/` initially hid tools/build helpers; BuildRelease reported it and WorkflowLayout anchored it to `/build/` (reported fixed).

### BuildRelease — corrected implementation, full image proof unfinished

Owns build-trinitycore.sh, update-trinitycore.sh, dev-loop.sh, docker/Dockerfile.trinitycore, docker-compose.yml, .dockerignore, docs/build-tooling.md, tools/build/.

First attempt was rejected: bundle-authoritative build + fresh compile tree contradicted user decisions. Latest implementation supersedes that attempt:
- Clone's refs/heads/bots is source; --rev pins an on-branch commit. Bundle lag/missing does not block bare build. Vanilla selects explicit upstream independent of host checkout.
- Host script and Docker/Compose selection use same committed-source semantics; dirty tracked tree refused for framework mode.
- BuildKit persistent staged source/index + objects/PCH under cache id `wowmidnight-trinity-images`, sharing=locked; ccache separate id `wowmidnight-trinity-ccache`. Per-build install/package path outside cache.
- Helpers: tools/build/{release-source,select-source,stage-source,release-build,cmake-common}.sh and tests/selftest.sh.
- Timestamp-preserving staged checkout; reconfigure on revision/membership, wipe objects on toolchain/config identity changes. Common CMake flags shared with dev-loop; dev-loop auto-detects source membership changes.
- --print-plan --json provides machine interface. Runtime image identity intended at /etc/wowmidnight-build-identity plus worldserver --version.
- Reported selftest 58 assertions, plans/negative ref cases/Compose config/frontend checks passed. Real image NOT yet accepted. One newly added gitignore/source-wiring assertion may violate project test policy; BuildReview was checking tests.

## Review findings / unfinished corrections (check latest files and reports; fixes may have landed just before STOP)

### WorkflowReview and ContextDslReview

1. **P1 client path:** client.sh ENVF (~52) and EDIR (~61) still used stacks/<slice> even though stack.sh creates stacks/active/<slice>. All client commands would fail; screenshots would go outside owned dir. WorkflowLayout was told to fix both functional roots and prove actual CLI/env/evidence routing with disposable fixture.
2. **P1 named integration gate:** guards.mjs `integrationGuards(d, opts.targets ? null : targets)` skipped per-branch guards in --targets mode, exactly what work.sh uses before mutation. Must pass resolved targets so named dirty/in-flight/already-integrated branches refuse. Behavioral negative fixture must prove no mutation/CHERRY_PICK_HEAD.
3. **CLI fails-open on special paths:** guard compared import.meta.url to raw `file://${process.argv[1]}`. Needs URL/realpath-safe invocation check for spaces/#/% and symlink path while preserving import-side-effect freedom. WorkflowLayout told to fix and exercise special-path negative exit/output.
4. Packaging skill still described default check as scratch replay. ContextDocs told to document cheap ancestry default and explicit --rebase.
5. docs/traps.md has old LIVE slice recipes; translate those to stacks/active, but **do NOT translate preserved archive paths `stacks/<slice>-logs-*/`** (reviewer overreached on that example).
6. Current third-party findings bundle/map links must use framework/. Historical quotes remain verbatim.
7. Final compaction census numbers were stale during ongoing edits; remeasure at final doc sync, no premature 'final' claims.
8. Nested C++ comments BotRotationDsl.h / BotRotationMgr.cpp still name old grammar/aplmap paths; no C++ changes authorized. Record intentionally unchanged historical paths in succinct current note.

Owners were notified of all these before STOP. Need their stop checkpoints to establish which fixes landed.

## Verification workers at STOP

- **BuildProof**: real isolated image build/cache/revision/vanilla proof. Must use a dedicated verification image REPOSITORY, not only tag, because root script may also write a revision tag. Do not overwrite trinitycore/trinitycore:local or its normal revision tags. Force compile RUN while preserving cache mounts (e.g. Docker --no-cache-filter for actual build stage) to prove persistent incremental behavior: normal layer-cache hit merely reuses old identity and proves nothing about incremental compilation. Actual command/job status pending stop report.
- **BuildReview** (reviewer): corrected source/build cache correctness, CMake/RUNPATH/cache invalidation and tests. Final findings not yet received at time of this handoff's initial write.
- **ToolLoadProof**: genuine current .omp TypeScript loading and report/check API, avoiding stale xd:// snapshot and avoiding transformed bare harness import. Existing worker proof used a /tmp transformed import and was not accepted as true loader proof. Final result pending.
- WorkflowReview and ContextDslReview completed static review; see findings above. No need to rerun reported failures merely to reconfirm.

Session reports available as agent://BuildRelease, WorkflowLayout, ContextDocs, RotationLanguage, WorkflowReview, ContextDslReview, BuildProof, BuildReview, ToolLoadProof; history://<name> if registry output unavailable. Actual transcript IDs may be needed in a fresh session; persistent code/docs and this handoff are authoritative starting points.

## Resume sequence (only after user authorizes resumption)

1. Establish all old workers/disposable builds have stopped; read stop checkpoints before spawning replacements.
2. Review current uncommitted tree; preserve all changes. Do not blindly git add -A. No commits were requested yet.
3. Finish specific review fixes through owning deepseek workers; check final BuildReview/BuildProof/ToolLoadProof evidence.
4. Exercise corrected paths once, complete real image + forced-cache-run proof and real tool imports. No live promotion.
5. Final doc synchronization and measured census; remove only created disposable fixtures/images after recording evidence.
6. Report evidence and remaining limits honestly. Do not claim build speedup from cache planning/tests or layer-cache reuse.

## Final stop acknowledgements (received after initial handoff)

**All workers reported stopped; no owned build/review/probe commands remain running.**

- **BuildProof:** interrupted its actual Docker build with SIGTERM (exit 143, about 44 seconds into context/build start). No image was produced. Verification namespace `wowmidnight-verify/trinitycore` is empty. Existing `trinitycore/trinitycore:local` and `:35e787d8b5fb` remain image `871330ad8a83`; DB/worldserver/bnetserver remain up. BuildKit may retain partially populated new cache mounts; do not prune. Evidence remains `/tmp/bp/runA.log`, `/tmp/bp/images-before.txt`, `/tmp/bp/containers-before.txt`. Image identity, real warm-cache proof, revision switch, and vanilla image remain UNVERIFIED. `--no-cache-filter=builder` is supported. User cancellation, not a build failure.
- **BuildReview:** stopped before review completed; no confirmed defect in read sections, but no approval can be inferred from its schema's `overall_correctness: correct` (confidence 0.4). Compose/slice parity and cache-lock claims remain open. Likely documentation correction: SQL-only commits still change revision_data.h and therefore GitRevision.cpp (at least one TU plus relink), contrary to “no TU recompiles.”
- **ToolLoadProof:** no assigned module load/API proof completed. No commands remain, no repo edits. Temporary probes removed. Node 24.12 natively strips TypeScript and type-only package imports, so actual `.ts` dynamic import may need no transformation. Fresh `omp --mode rpc` loader probe was planned but never spawned because a temporary hash helper passed ArrayBuffer to crypto.update (use Buffer/TypedArray). Real harness package on disk is upstream pi, not omp loader; real omp loader lives in executable. Do not substitute stale xd:// tool registrations as proof.
- **WorkflowLayout:** last fixes DID land before stop: client.sh ACTIVE/ENVF/EDIR now use active/; --targets passes resolved targets to integrationGuards; CLI entry is URL+realpath-safe. It ALSO added stderr liveness records and work.sh assertions so silently skipped gates fail closed. **None of those last changes was executed or smoke-tested afterward.** Review this extra liveness protocol for needless complexity, then prove refusal behavior. Unexecuted regression script remains `/tmp/guards-fixture/fixes.sh`; it covers named refusal/no mutation, positive integrate/publish, client routing, special-path/symlink/import behavior. `.gitignore` root-build anchoring also landed. No commands remain.
- **ContextDocs:** final edits removed duplicated identity JSON/recipes from operations, corrected packaging default-check semantics, translated two live-slice paths in traps. A pattern-matching edit aborted before the third `git -C stacks/<slice>/tree ...` recipe and remaining steps. Still pending: that recipe and provenance note; present-tense third-party bundle/map pointers; deliberately unchanged C++ comment note; assertion count says 57 vs BuildRelease 58; final census. Last measured AGENTS 8016 B; newest doc byte counts not remeasured.
- **BuildRelease:** stopped with no running commands or further edits. Last report 58 selftest assertions; no real image built by this worker. Review gitignore assertion against behavioral-test policy before retaining it.
- Both earlier review workers stopped, made no edits, and have no running commands. Their findings are already recorded above; client/integration/URL fixes are now implemented but UNVERIFIED, superseding the earlier “still unfixed” review snapshots.

No cleanup beyond safe interruption was performed after the user's stop. Leave disposable evidence in place for resumption; do not mistake it for a completed acceptance run.
