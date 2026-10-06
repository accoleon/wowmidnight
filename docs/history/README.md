# docs/history — the durable record

Everything here is **verbatim**: the narrative behind a decision (how it was reached, what was
measured, which trap was found), the pre-compaction snapshots of the files that now carry only an
index, the session handoffs, and the 2026-09-30 context-compaction's own handoff and census. Nothing
in this directory is current guidance — for that read
[`AGENTS.md`](../../AGENTS.md) and the rest of [`docs/`](../).

| file | what it is |
|---|---|
| [`dev-stacks-narrative-2026-10-03.md`](dev-stacks-narrative-2026-10-03.md) | the relocation/topology/reap rationale and the `wow_slice` hand-off prose moved out of `docs/dev-stacks.md` on 2026-10-03 (54 162 B → 35 268 B); the operational reference keeps the layout, commands, workflow, client driving and traps |
| [`client-slice-design-2026-10-03.md`](client-slice-design-2026-10-03.md) | the client display/input design moved out of `docs/dev-stacks.md` on 2026-10-03 — the container-local X-free compositor, the GPU/GBM requirement, the `client-inputd` seat and why the compositor's virtual keyboard is the key path (`docs/client-input-isolation.md` is the live mechanism doc) |
| [`streamline-2026-10-03-decisions.md`](streamline-2026-10-03-decisions.md) | the 2026-10-03 streamlining audit's ten decisions, verbatim, with the byte/commit measurements each rested on |
| [`tooling-simplification-2026-10-03.md`](tooling-simplification-2026-10-03.md) | the second 2026-10-03 streamlining pass (root libs, the Python compilers, the rotation-compiler retirement, the OMP tool/hook layer, config) — what each of the ten decisions changed, and the `--help`-launches-the-work trap it paid for and then guarded |
| [`omp-config-notes-2026-10-03.md`](omp-config-notes-2026-10-03.md) | the measurements and alternatives behind `.omp/config.yml`, moved verbatim out of the config on 2026-10-03 (the config became values-only); includes the three generations of the `isolated: true` decision, the advisor-volume measurement and the DeepInfra rejection |
| [`retired-rotation-compiler-2026-10-03/`](retired-rotation-compiler-2026-10-03/) | the retired `emit_native_dsl.py` + `compile_classcodex.py`, kept byte-verbatim with a README — their target tables (`bot_rotation*`, `bot_strategy`) were dropped 2026-09-30 and the `.dsl` tree + `tools/rotation-dsl/compile_dsl.py` are the live rotation path |
| [`roadmap-prose-2026-10-03.md`](roadmap-prose-2026-10-03.md) | the hand-written prose moved out of `ROADMAP.md` on 2026-10-03 (the "waiting on you" / "decisions taken" / "no surviving record" / artifacts sections); the root `ROADMAP.md` was removed 2026-10-04; its hand-written intro is kept in [`roadmap-index-intros-2026-10-04.md`](roadmap-index-intros-2026-10-04.md) |
| [`roadmap-index-intros-2026-10-04.md`](roadmap-index-intros-2026-10-04.md) | the hand-written intros of the removed `ROADMAP.md`/`ROADMAP-done.md` (numbering, artifacts, status, verbatim pointer) kept verbatim after the files were deleted 2026-10-04; the master `roadmap/items.jsonl` + `tools/roadmap/roadmap` are the live surface |
| [`gm-commands-vendored-upstream.md`](gm-commands-vendored-upstream.md) | the vendored upstream GM-command wiki dump (302 KB), moved out of `docs/reference/` on 2026-10-03 — `docs/operations.md` is the live GM-console doc |
| [`third-party-cores-*-findings.md`](third-party-cores-bench-2026-10-01.md) (10 files) | the third-party core mine analyses, moved out of `docs/third-party-cores/` on 2026-10-03; the live `tools/tdb-port` and skill references point here |
| [`agents-verbatim-2026-09-30.md`](agents-verbatim-2026-09-30.md) | the **whole pre-compaction `AGENTS.md`** (80 492 B, sha256 `4bf11fc83848310a174bca19fb230106745d084aa5b7c6b0477b8f8fcb2cf916`), byte-exact. Its sections now live as: `docs/operations.md` (build/run/verify + GM console), `docs/traps.md` (traps), `docs/decision-digest.md` (the digest format), `docs/history/agents-state-2026-09-30.md` (the State snapshot), `docs/dev-stacks.md` (the `wow-slice` contract), and the compact contract in `AGENTS.md` |
| [`agents-state-2026-09-30.md`](agents-state-2026-09-30.md) | the former `## State (2026-09-30)` section as a dated snapshot: branch tip, image, applied migrations, roster, extraction provenance — **run the status commands for current state** |
| [`roadmap-verbatim-2026-09-30.md`](roadmap-verbatim-2026-09-30.md) | the pre-compaction `ROADMAP.md` (213 315 B, sha256 `7b87af7fa2cc2a1797add205809f8728d4c3ee01a032dca5e6ec61e766a928e2`), byte-exact. The pointer lives in the record's `pointer` field (`L<n>`/`D<n>`, resolved by `tools/roadmap/roadmap show`) — a line number in the corresponding verbatim file, the full acceptance text, evidence and the user's verbatim answers. The master's `pointer` field spells the same idea unambiguously (`L<n>` = this file, `D<n>` = the delivered one; [`docs/roadmap-format.md`](../roadmap-format.md)) |
| [`roadmap-done-verbatim-2026-09-30.md`](roadmap-done-verbatim-2026-09-30.md) | the pre-compaction `ROADMAP-done.md` (108 330 B, sha256 `ffc74692f0261ebdf4850504a4fb6a1b42bc1d56fea08e65bb09afbefe25ee2a`), byte-exact, same pointer scheme |
| [`roadmap-index-2026-10-02.md`](roadmap-index-2026-10-02.md) | the roadmap CLI's token-priced reads (`--fields`/`--brief`/`--width`, compact `--json`, `search`, `ids`, `check --quiet`) with the before/after byte table, the `L<n>`/`D<n>` pointer census (206 of the 251 unlabelled pointers addressed the *delivered* archive) and its repair, the two digest answers verbatim, and the live `done 234 --evidence "x"` a smoke harness caused and how it was undone |
| [`framework-log.md`](framework-log.md) | the framework's history, patch by patch (the branch's own narrative) |
| [`roadmap-narrative.md`](roadmap-narrative.md) | the roadmap narrative moved out of `ROADMAP.md` on 2026-09-27 (the *why* behind the items) |
| [`roadmap-done-narrative.md`](roadmap-done-narrative.md) | the delivered items' narrative moved out of `ROADMAP-done.md` on 2026-09-27 |
| [`roadmap-handoffs.md`](roadmap-handoffs.md) | dated session handoffs moved out of `ROADMAP.md` on 2026-09-26 (how the work was sequenced) |
| [`refactor-handoff-2026-09-30.md`](refactor-handoff-2026-09-30.md) | the 2026-09-30 context-compaction refactor's **stop checkpoint**: ownership, what landed, the review findings still open at the stop, and the resume sequence — the authoritative starting point for resuming that refactor |
| [`refactor-census-2026-09-30.md`](refactor-census-2026-09-30.md) | that refactor's **measured census**: before/after byte sizes, the three verbatim hashes, ID and `Ln`-pointer coverage, and the path moves applied to current guidance — plus the `## Final synchronization (resumed 2026-09-30)` section appended at the final doc sync, with freshly measured numbers |
| [`slice-speed-2026-09-30.md`](slice-speed-2026-09-30.md) | what a slice costs to start (31.8 s → 19.0 s) and to iterate (16.6 s per one-TU cycle), the measurements behind `tools/stack/readiness.sh` and the host `/build` directory, and the seeded build template that was **implemented, measured four ways and removed** |
| [`slice-agent-audit-2026-10-01.md`](slice-agent-audit-2026-10-01.md) | the 97-spawn audit of the `wow_slice` agent: the tool/context tables, the 39.2 h of agent time (21.1 h tools, 18.1 h model at 4.70 s per call), and the effort default the caller controls |
| [`slice-dev-speed-2026-10-01.md`](slice-dev-speed-2026-10-01.md) | the slice start gate (`start_interval: 1 s`), the 2.9 GB of MySQL binlog in the template, the slice's own `sql/` mount, `--bots` doing nothing - plus the promote's own bug and the sway geometry gate's closure |
| [`client-shot-speed-2026-10-01.md`](client-shot-speed-2026-10-01.md) | what a *screenshot* task costs: the 79-minute LFG ready-popup A/B, its four arm durations, the 5.6 % that was slice standup, and the four measured causes of the rest (`/reload` readback, coordinate-guessed UI driving, transient popups, the harness overlay's forced retake) |
| [`item347-harness-frame-drive-2026-10-06.md`](item347-harness-frame-drive-2026-10-06.md) | the client harness's read-and-drive half: the recorded client-action DSL (`tools/client-testing/`), the two frame-read fixes the aim loop needed, the three recorded login/mail flows, and the five live passes that found five defects (the launch/screen timing, `stack.sh db`'s missing schema and column header, a fresh client's "What's New" panel over the mailbox, the logout save over a test's setup, the 0.23 s send-to-row commit) |
| [`db-memory-2026-10-03.md`](db-memory-2026-10-03.md) | whether more MySQL memory (or a tmpfs datadir) speeds up a stack's startup: one slice, 512 MiB vs 3 GiB buffer pool, **Δ 0.36 s (noise)** while the pool deletes 500 MiB/boot of InnoDB reads - the host NVMe served 0.1 MiB, so it was all page cache; the boot is CPU/parse-bound (229 phases ≈ wall). Also the dead `--innodb-log-file-size` the slice file carried, and why the template's 2 GiB redo cannot simply be deleted (the template is an unclean snapshot - removing it aborts every slice's mysqld) |
| [`client-input-isolation-design-2026-09-29.md`](client-input-isolation-design-2026-09-29.md) | the 2026-09-29 design round behind [`docs/client-input-isolation.md`](../client-input-isolation.md): the uinput incident, libinput's two rules (device-add only; the divergent udev view containment needs), the seven-option tree (A–G) and the keystroke-free validation recipes |
| [`client-seatless-input-2026-10-01.md`](client-seatless-input-2026-10-01.md) | the measurements that closed it: the seatless compositor (`get_seats` capabilities 0 → **3**, wine's `capabilities(1)` → `capabilities(3)`, no `/dev/input` holder), a held right button + motion rotating the camera **12.49 %** of pixels against **12.47 %** with libinput present, Return → `characters.online = 1` — and the honest UI-click limit (item 321's Dungeon Finder flow is the only measured click oracle) |
| [`xfree-client-acceptance-2026-10-01.md`](xfree-client-acceptance-2026-10-01.md) | the acceptance run for item 325's X-free, input-isolated client: the isolation measurements (seat capabilities **3** from the two `wlr_virtual_*` devices, `DeviceCgroupRules=null`, no `/dev/input` in the container, no holder on the host, `geometry` `verdict: exact`), the proof that motion and buttons reach wine, and the two defects the run exposed and fixed — the root-owned `/state/input.fifo` the host could not write at all, and `keyinject type` resolving `(`/`)` to the keypad's `<KPRN>`/`<KPPR>` keys so a whole `/run SetLFGRoles(...)` line lost its parentheses — plus the click-coordinate question (item 326, settled by `xfree-click-delivery-2026-10-02.md`: winewayland's relative pointer) and item 323's two scenario-blocked observations (item 327) |

**Read these with a range, not whole.** The directory is 3.0 MB over 46 markdown files; the biggest are
`framework-log.md` 629 KB, `roadmap-narrative.md` 505 KB, `roadmap-done-narrative.md` 336 KB,
`gm-commands-vendored-upstream.md` 303 KB and `roadmap-verbatim-2026-09-30.md` 208 KB. Every `Ln` pointer in
a record's `pointer` field (`L<n>`/`D<n>`, resolved by `tools/roadmap/roadmap show`) names the line that answers a question, so read
`framework-log.md:2874`, `roadmap-narrative.md:4461-4470`, or grep for the fact first — and the
`read`-tool rule in
[`.omp/hooks/pre/noise-guard.ts`](../../.omp/hooks/pre/noise-guard.ts) refuses a whole-file read of
anything over 100 KB without one.

**Old paths in these files are historical, on purpose.** They record where a file was at the time —
`local_sql_fixes/cpp/{work.sh,bots.bundle,patch-map.tsv,README.md}` (now `framework/…`),
`tools/voidspark-compiler/dslcheck.py` (now `tools/rotation-dsl/dslcheck.py`), `stacks/<name>/` for an
active slice (now `stacks/active/<name>/`; archive directories never moved). The current locations are
in `AGENTS.md`, the skills under `.omp/skills/`, and the files above's own replacement docs. Do not
rewrite a historical citation here to the new path — it would falsify the record; add a pointer instead.

**One class of cited path is now *gone*, not moved (2026-10-01).** The `stacks/<slice>-logs-<stamp>/`
archives these records cite by name — and `stacks/evidence-archive-*/` entries other than
`stacks/evidence-archive-20260930/` — were deleted (user decision: a reaped stack keeps no log archive;
232 directories, 17 GB, 87% of it capped `DBErrors.log` rotations). A citation of one is a **recorded
measurement whose source is gone**, which is why the rule above still forbids rewriting it: the numbers
and the commands stand on their own. The one surviving archive is kept because eight committed files
under `trinitycore/docs/evidence/*/RAW-WINDOWS.md` cite it by exact path and sha256.
