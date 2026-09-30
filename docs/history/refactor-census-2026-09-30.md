# Context compaction census — 2026-09-30

The static record of the `AGENTS.md` / `ROADMAP.md` / `ROADMAP-done.md` compaction: what moved, where
the verbatim bytes are, and how every pre-existing record was kept findable. Every number below was
measured by command on the final files; nothing here is an estimate.

## Before → after (bytes)

| file | before | after | factor | note |
|---|---|---|---|---|
| `AGENTS.md` | 80 492 | **8 016** | 10.0× | within the 6–8 KiB target, under the 8192 hard bound |
| `ROADMAP.md` | 213 315 | **17 217** | 12.4× | index; 76 open-item rows + 14 decision rows |
| `ROADMAP-done.md` | 108 330 | **27 807** | 3.9× | index; 210 delivered rows, every one kept |
| `docs/dev-stacks.md` | 28 813 | 46 686 | — | grew: it absorbed the `wow-slice` contract + the workflow backend |
| `docs/operations.md` | — | 13 308 | new | build/run/verify + GM console + the corrected build surface |
| `docs/traps.md` | — | 34 196 | new | the `AGENTS.md` traps, verbatim (two dated edits) |
| `docs/decision-digest.md` | — | 3 506 | new | the user preference, verbatim |
| `docs/history/agents-state-2026-09-30.md` | — | 19 745 | new | the `## State` snapshot, verbatim + dated |
| `docs/history/README.md` | — | 2 986 | new | index of the durable record |
| `.omp/skills/wow-packaging/SKILL.md` | — | 10 952 | — | repointed + the corrected build contract |
| `.omp/skills/wow-sql-fixes/SKILL.md` | — | 11 691 | — | repointed + the corrected build contract |
| `.omp/skills/wow-bot-framework/SKILL.md` | — | 10 484 | — | repointed + the corrected build contract |

## Verbatim preservation (byte-exact)

| file | bytes | sha256 |
|---|---|---|
| `docs/history/agents-verbatim-2026-09-30.md` | 80 492 | `4bf11fc83848310a174bca19fb230106745d084aa5b7c6b0477b8f8fcb2cf916` |
| `docs/history/roadmap-verbatim-2026-09-30.md` | 213 315 | `7b87af7fa2cc2a1797add205809f8728d4c3ee01a032dca5e6ec61e766a928e2` |
| `docs/history/roadmap-done-verbatim-2026-09-30.md` | 108 330 | `ffc74692f0261ebdf4850504a4fb6a1b42bc1d56fea08e65bb09afbefe25ee2a` |

Each hash is the hash of the **pre-compaction original** (the copies were taken before any trimming) and
was re-verified after the trim. Both index files point into these archives by line number (`Ln`), and
every pointer was checked to resolve (`1 ≤ n ≤ 264` for the roadmap, `≤ 251` for the done file).

## Coverage

* `ROADMAP.md`: 76 table rows before → 76 open-item rows in the index; **0 IDs missing**.
* `ROADMAP-done.md`: 210 table rows before → 210 rows in the index; **0 IDs missing**.
* Decision records: all 14 blocks (10 dated `Decided …` batches plus the 4 answer rows for
  `94/96/133/139`, `D1`, `D2`, `154 (placement)`) are listed with a pointer (`L18 … L146`).
* Duplicate and split IDs are **not collapsed**: `154`, `178`, `199`, `221`, `264`, `266`, `267` appear
  as many times as the source has rows, and each row keeps its own verbatim excerpt.
* Partial outcomes stay distinguishable: the index carries the row's own leading marker (`SOLVED`,
  `DELIVERED`, `CORRECTED`, `ACCEPTANCE CAVEAT`, …) and the done index defaults to `delivered` while
  preserving `read half`, `deferred` (3), `no-go`, `recorded gap`, `refuted`, `closed as measured`.
* Item numbers with no surviving record (`85, 89, 93, 102, 111, 130, 146`; `158–168` are patch numbers)
  keep their explanatory paragraph in the index.
* No completion claim was invented: excerpts are verbatim prefixes of the source rows.

## Safety contract retained in `AGENTS.md`

Present and greppable: source identity (`framework/work.sh status|check`, the bundle is the committed
revision, `/etc/wowmidnight-build-identity`), the migration rules (free + newer, one mounted stream,
an edit re-runs the recorded hash → a new drop id in the same landing), slice ownership
(`stacks/active/<slice>/` only), no live writes from tooling work (and the stray-write classification),
no global client input (`keyinject`, never `/dev/uinput`/`dotool`), one slice per item owns its
acceptance. Detail recipes live in `docs/traps.md`, `docs/dev-stacks.md` and
`docs/client-input-isolation.md`.

## Path moves applied to current guidance (historical citations left verbatim)

* `local_sql_fixes/cpp/{work.sh,bots.bundle,patch-map.tsv,README.md}` → `framework/…`
* `tools/voidspark-compiler/dslcheck.py` → `tools/rotation-dsl/dslcheck.py`; the declared gate vocabulary
  moved from `aplmap.py`'s `GATES` to `tools/rotation-dsl/dsl_vocab.py`
* an active slice stack: `stacks/<name>/…` → `stacks/active/<name>/…` (templates and all archives stay
  at their existing paths; `stacks/compose*.yml` and `stacks/README.md` did not move)
* `./work.sh` → `framework/work.sh`

The two deliberate exceptions are documented at the point of use: the quoted header of an
**already-applied migration** and the `git show …^:local_sql_fixes/cpp/patches/0255-…patch` recovery
command in `docs/traps.md`, both of which name a path that is correct only in this repo's git history.

## Verification performed

Static only (no builds, no tests, no formatters — the final smoke wave is separate): ID coverage
(0 missing), verbatim hashes, pointer resolution, every relative link in the changed files resolves,
the AGENTS.md byte bound, and the presence of the six safety invariants. Owner manifests were collected
from WorkflowLayout (paths, `framework/lib/guards.mjs`, the tool surfaces) and RotationLanguage
(`tools/rotation-dsl/*`), and BuildRelease (build identity, `tools/build/*`).

## Post-census corrections (2026-09-30)

* **No "nothing pending" claim.** `ROADMAP.md` states that no question *in the former Waiting-on-you
  section* is awaiting an answer, and explicitly that this is **not** "nothing is open" — a row in
  `## Open items` may still pose a choice, to be posed with the digest, never inferred.
* **DSL grammar prose.** RotationLanguage's final manifest puts the productions in
  `tools/rotation-dsl/README.md` ("The grammar", with the importer pointer); the skill points there and
  to the `TARGETS`/`ACTIONS`/`DIRECTIVES` tables that stay in the parser.
* **Status semantics**, documented in both indexes: the `status` column is the **row's own leading
  marker, verbatim** (`open` when a ROADMAP row carries none, `delivered` when a done row carries none);
  excerpts are verbatim prefixes, so each row's own words remain the authority, and a partial outcome
  (`ACCEPTANCE CAVEAT`, `CORRECTED`, `VERIFIED UNREACHABLE`, `read half`, `deferred`, `no-go`,
  `recorded gap`, `refuted`) is never to be read as a completion.
* **Build-source contract (final).** BuildRelease's first manifest — bundle authoritative, `publish`
  required before a build — was **rejected and corrected in implementation**, not by a change of the
  user's decision. The docs now carry the corrected contract: the release authority is the clone's
  **committed `refs/heads/bots`**; `framework/bots.bundle` is **distribution/recovery only** (a bare
  build never reads it; a lagging bundle is *reported* as `bundle_sync: behind`, never refused; no
  `publish` is needed to build an already-committed revision); framework mode refuses a dirty worktree on
  host **and** builder (so `docker compose build` matches the script), a linked worktree, and a `--rev`
  that is not on the branch; vanilla is `origin/master` (or an upstream `--rev`). The image build is
  **persistent and incremental**: staged sources/objects/CMake cache in a BuildKit cache mount (`/cache`,
  id `wowmidnight-trinity-images`), ccache in its own (`wowmidnight-trinity-ccache`),
  timestamp-preserving staging, self-reconfigure on a revision or source-membership change, packaging per
  build. Oracles: `/etc/wowmidnight-build-identity` (with `source-files-sha256`, `build-cache`,
  `build-action`, `build-reason`) and `worldserver --version` → `<sha> … (bots branch)`, no `+`.
  `node` on `PATH` is required only by the gated `framework/work.sh` commands
  (`check`/`publish`/`integrate`/`promote`), never by a bare build.
  Applied to: `AGENTS.md` (intro + safety #1), `ROADMAP-done.md` (artifact legend), `docs/operations.md`
  (the build surface, JSON identity keys, helpers, prerequisites, smoke and oracle recipes),
  `docs/traps.md` (recreate trap + provenance note) and the skills `wow-packaging`, `wow-sql-fixes`,
  `wow-bot-framework`.
* **`.dockerignore`** (verified by reading the file itself): an allowlist of **two** trees —
  `trinitycore/**` (sources *and* `.git`, ~1.4 GB, because the committed `refs/heads/bots` in that object
  store *is* the release authority) and `tools/build/**`. `framework/` is **not** in the build context.
* **Attribution.** The build smoke recipes quoted in `docs/operations.md` are **BuildRelease's runs**,
  labelled as such. Every check in this census was static (file reads, greps, byte counts, hash
  equality); ContextDocs ran no build, test, formatter or deploy, and touched no live service, applied
  migration or nested C++ tree.

## Final synchronization (resumed 2026-09-30)

Appended by the resumed doc-sync pass. Everything below was **measured on the current (still
uncommitted) tree** with the command named, at this pass's end; numbers in the sections *above* are the
earlier measurements and are **historical where they differ** — notably `docs/traps.md` (34 196 B
above → 36 692 B now) and `docs/operations.md` (13 308 B above → 11 974 B now), both edited after the
post-census section was written.

### Byte sizes (method: `wc -c`)

| file | bytes | note |
|---|---|---|
| `AGENTS.md` | **8 016** | unchanged; hard bound 8 192 — **pass** |
| `ROADMAP.md` | **17 217** | unchanged |
| `ROADMAP-done.md` | **27 807** | unchanged |
| `docs/traps.md` | **36 692** | 34 210 B at this pass's start (+2 482: the live slice-recipe path, the C++ comment note, the exception blockquote); the 34 196 B above is the pre-stop figure |
| `docs/build-tooling.md` | **18 627** | the build's single authority; +388 in the review follow-up (the `revision_data.h` / SQL-only wording) |
| `docs/dev-stacks.md` | **46 686** | unchanged |
| `docs/client-input-isolation.md` | **35 508** | unchanged |
| `docs/bot-questing-strategy.md` | **22 232** | unchanged |
| `docs/bot-autogearing.md` | **7 787** | unchanged |
| `docs/operations.md` | **11 974** | −1 334: the duplicated identity JSON/recipes removed before the stop |
| `docs/decision-digest.md` | **3 506** | unchanged |

### Verbatim archives (method: `sha256sum`) — byte sizes unchanged, all three **match the pinned hashes**

| file | bytes | sha256 | verdict |
|---|---|---|---|
| `docs/history/agents-verbatim-2026-09-30.md` | 80 492 | `4bf11fc83848310a174bca19fb230106745d084aa5b7c6b0477b8f8fcb2cf916` | match |
| `docs/history/roadmap-verbatim-2026-09-30.md` | 213 315 | `7b87af7fa2cc2a1797add205809f8728d4c3ee01a032dca5e6ec61e766a928e2` | match |
| `docs/history/roadmap-done-verbatim-2026-09-30.md` | 108 330 | `ffc74692f0261ebdf4850504a4fb6a1b42bc1d56fea08e65bb09afbefe25ee2a` | match |

No archive was edited in this pass (or any other).

### `Ln` pointers (method: extract every `| L<n> |` row ending from each index, then require the row's
third cell — the verbatim excerpt — to occur in normalized line `n` of the archive)

* `ROADMAP.md`: **90 pointers, 0 out of range** (archive 265 lines, requirement `1 ≤ n ≤ 264`; largest
  seen `L239`). All 90 excerpts are contained in the archive line they point at, with the one documented
  rendering difference below.
* `ROADMAP-done.md`: **210 pointers, 0 out of range** (archive 252 lines, requirement `≤ 251`; largest
  seen `L251`). All 210 excerpts are contained in their archive line.
* Coverage unchanged: **76/76** open rows, **210/210** done rows.
* The single non-literal excerpt is `ROADMAP.md`'s `L188` row, which renders the row's embedded cell
  separator in `guide's |invehicle scene` as `/ inv` so the index table stays parseable; the pointer is
  correct and the archive keeps the original.

### Relative links (method: a scan of every markdown link target across the owned files, each resolved
against its own file's directory)

* **Every relative link in the files changed by this pass resolves.**
* Six historical files under `docs/history/` — the three archives plus `framework-log.md`,
  `roadmap-narrative.md`, `roadmap-done-narrative.md` — carry **root-relative** links (`ROADMAP.md`,
  `docs/build-tooling.md`, …) that no longer resolve from inside `docs/history/`: they were written when
  those files lived at the repo root. They are left as-is on purpose (the three are byte-pinned; the
  narratives are dated records), and `docs/history/README.md` states the rule.
* Fixed here: `.omp/skills/wow-bot-goals-questing/SKILL.md` linked `docs/bot-questing-strategy.md`
  root-relative, which does not resolve from `.omp/skills/<name>/`; it is now
  `../../../docs/bot-questing-strategy.md`, the form the sibling `wow-rotation-dsl` skill already used.

### Corrections and verifications applied in this pass

1. **`docs/traps.md` live slice recipe.** The manual-branch recipe (`git -C … cherry -v bots slice/…`)
   now uses the live path `stacks/active/<slice>/tree`; `stacks/<slice>-logs-<stamp>/` and every quoted
   migration/`git show` path stay verbatim, and the deliberate exceptions are still documented at the
   point of use. The file's header now records **four** edits (was two) and names each — the fourth
   being the added C++ comment note.
2. **Third-party present-tense pointers.** `docs/third-party-cores/voidspark-apl-family-findings.md:36-37`
   and `docs/third-party-cores/roleplaycore-findings.md:589` now say `framework/bots.bundle` /
   `framework/patch-map.tsv`. Records stay byte-verbatim: roleplaycore `:283-284` (the `grep -l … 
   local_sql_fixes/cpp/patches/*.patch` measurement) and voidspark `:24` (a patch-file citation).
3. **Deliberately stale C++ comments.** `BotRotationDsl.h:36,38,47` and
   `BotRotationMgr.cpp:434-435,595` still name `tools/voidspark-compiler/dslcheck.py` and
   `tools/voidspark-compiler/aplmap.py`'s `GATES` — both moved (to `tools/rotation-dsl/dslcheck.py` and
   `tools/rotation-dsl/dsl_vocab.py`) — and the same comments also name the *generated* `refusals.md`
   report, which is not a path and still exists as `compile_voidspark.py --dsl` output (default
   `build/voidspark`). The quotes, that distinction and the reason (no C++ edit was authorized; nothing
   resolves the strings) are recorded **once**, in `docs/traps.md`; no C++ file was touched. The same
   distinction fixed a live pointer in an owned README: `tools/rotation-compiler/README.md:365` named
   the report as `tools/voidspark-compiler/refusals.md`; it now says "the compiler's own `refusals.md`
   report (`compile_voidspark.py --dsl … --out <dir>`)".
4. **Assertion count 57 → 58** in `docs/build-tooling.md` and `docs/operations.md`. Measured, not
   inferred: `bash tools/build/tests/selftest.sh` (git only — no docker, no cmake, no network; 2.3 s)
   exits 0 with **58 PASS and 0 FAIL** lines. Statically the script has 57 `check` call sites plus one
   hand-rolled guard (`[ … ] && echo "PASS  14 changed file gets a new timestamp"`, selftest.sh:275-277),
   i.e. 58 runtime assertions. **The test was not changed**; the docs were. Not fixed here (not owned):
   the script's own header comment lists cases 1–20 and omits case 21.
5. **Packaging skill verified against the implementation.** `.omp/skills/wow-packaging/SKILL.md:79-84`
   already states the default `check` as bundle *integrity* (`git bundle verify` + `list-heads`) plus
   *ancestry* (`git merge-base --is-ancestor`) with no worktree, and `--rebase` as the distinct,
   opt-in expensive replay — matching `framework/work.sh:25-27`, `:100-110`, `:207-211`. No change
   needed.
6. **No build-detail duplication.** `AGENTS.md` carries only the verdict string (`bundle_sync: behind`);
   `docs/operations.md` names `docs/build-tooling.md` as the single home for the JSON identity keys,
   cache ids, invalidation rules and smoke/negative-case recipes, and repeats none of them (the earlier
   `docs/operations.md` attribution line above is superseded on this point).
7. **`docs/history/README.md`** now indexes **all ten** files present in `docs/history/` — it was
   missing `refactor-handoff-2026-09-30.md` and `refactor-census-2026-09-30.md` — and states that the
   directory's root-relative links are historical, not current.
8. **Follow-up from the fresh build review (same pass, docs-only).** `docs/build-tooling.md` no longer
   claims a SQL-only commit touches no compiler input: `revision_data.h` is regenerated by `genrev` on
   **every** build (its `revision_data.h ALL` custom target, `src/genrev/CMakeLists.txt:12`) and
   `src/common/GitRevision.cpp:19` includes it, so any revision change recompiles `GitRevision.cpp`
   (plus the generated `ScriptLoader.cpp` when scripts build as a dynamic loader) and relinks — ccache
   spares the rest of the tree. `framework/README.md` no longer claims `build-trinitycore.sh` warns
   about a moved local `master` (it has no such check; `framework/work.sh:231-243` is the only
   warner, and the parenthetical now names only `status`). No code, script or framework *logic* was
   touched.

### Limits of this pass

Byte counts, hashes, pointer resolution and link resolution were measured; nothing was built, no
container, live stack, applied migration or nested C++ file was touched, and the tree remains
uncommitted. The single residual doubt is the `ROADMAP.md` `L188` rendering difference, explained
above; the archives themselves were re-hashed, so no pointer can have moved under it.

### After the build-fix pass (same day, later)

The fix pass for the review findings edited three of the files above; current bytes (method `wc -c`):

| file | bytes | what changed since the table above |
|---|---|---|
| `docs/build-tooling.md` | **20 206** | +1 579: the measured `--force-run` / `--no-cache` wording, the `force_run` JSON key, the assertion count |
| `docs/operations.md` | **12 166** | +192: the `--force-run` flag row and the measured warm-rerun wording |
| `build-trinitycore.sh` | 14 079 | not in the table above: plan-first dirty handling, `--force-run`, corrected `--no-cache` help |

`docs/traps.md` (36 692), `docs/dev-stacks.md` (46 686) and everything else in the tables are unchanged;
`AGENTS.md` is still 8 016 B (≤ 8 192) and the three archives still hash to their pinned values
(re-checked). The assertion count is now **59** (`bash tools/build/tests/selftest.sh` → 59 PASS /
0 FAIL): item 4 above described the 58 state; the non-behavioural `.gitignore` `check-ignore` block was
deleted and a behavioural case was added (a dirty copied tree with `APPLY_LOCAL_FRAMEWORK=0` stages on
`master`). Both docs now say 59. These edits are docs/scripts only — no archive, pointer or link rule
changed in the fix pass.

### Evidence carried from the resumed pass (2026-09-30)

One-line versions of the measurements this resume produced (raw logs lived under `/tmp/bp2/`, `/tmp/bp3/`,
`/tmp/refactor-verify/`; the durable claims are these). Code state per row is labelled: **pre-fix** =
BuildProof's A/B/C/C2/D, before the review fixes; **final** = on the committed code.

| area | measurement |
|---|---|
| slice gates | fixture suite **106/106**, byte-identical git snapshots on every refusal; two real defects fixed: the `--targets` integration gate never emitted its liveness line (every `work.sh integrate` refused), and a stopped empty cherry-pick mutated the tree on refusal |
| build, cold (pre-fix) | 1599 CXX + 76 C units, ccache 0 hits, 176 s — measured under `--no-cache` (a guaranteed cold build, so it stands as the cold case) |
| build, warm | RUN re-executed with the mounts intact, **0 compile units / 0 links, 18–20 s** (B3 pre-fix; proofF3/proofF4/proofH final) |
| revision switch (pre-fix) | any revision change regenerates `revision_data.h`: a docs-only delta cost exactly 1 TU (`GitRevision.cpp`) + 7 relinks (C2) |
| vanilla (pre-fix) | builds and verifies as `source-mode=vanilla` / `master` (D) |
| ccache (final) | effective dir = the mounted `/home/circleci/.cache/ccache`, `max_size=30.0 GB`, `sloppiness=pch_defines,time_macros`, `Cache size (GB): 0.3 / 30.0`; the build now prints and the identity now records `ccache-dir=`, and release-build.sh refuses (exit 7) a ccache dir that is not the mount |
| forcing flags | `--no-cache` and `--no-cache-filter=builder` both serve the RUN's mounts **empty on read** and their writes **land** (re-captured probe, `/tmp/bp2/probe-matrix2.txt`; the earlier "preserved" probe was invalid — its stage was not named `builder`, so the filter matched no stage); `--force-run` (a RUN cache-key nonce) is the supported way to observe warm work |
| tools | the four `.omp` tools load from the current bytes under fresh `omp --mode rpc` processes (path + sha256 identity; re-probed after the type-only edits) |
| selftest | **59 PASS / 0 FAIL** |

`docs/build-tooling.md` is 20 312 B after the effective-ccache and forcing-flag wording; the 20 206 B in
the table above predates that edit. All of the above is committed.
