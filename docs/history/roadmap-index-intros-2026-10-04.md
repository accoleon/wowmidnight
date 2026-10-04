# Index-file intros, archived 2026-10-04

On 2026-10-04 `ROADMAP.md` and `ROADMAP-done.md` were removed completely: `roadmap/items.jsonl` is the
single roadmap master and `tools/roadmap/roadmap` is the only view, so the intros — the numbering,
artifacts, status and verbatim-pointer conventions and the LFG rule — are kept here as the record. The
master's `pointer` field (`L<n>`/`D<n>`) still resolves against the two frozen archives in this directory
([`roadmap-verbatim-2026-09-30.md`](roadmap-verbatim-2026-09-30.md) and
[`roadmap-done-verbatim-2026-09-30.md`](roadmap-done-verbatim-2026-09-30.md)).

## `ROADMAP.md` — its hand-written intro (the generated sentinel regions are not copied)

# WoW: Midnight — bots: open work (index)

This file is an index: its intro, decision record, "waiting on you", the numbers with no
surviving record and the artifact list were moved on 2026-10-03 to
[`docs/history/roadmap-prose-2026-10-03.md`](docs/history/roadmap-prose-2026-10-03.md). The master is
[`roadmap/items.jsonl`](roadmap/items.jsonl); the blocks between the `roadmap:open` / `roadmap:deferred`
sentinels below are rendered from it by [`tools/roadmap/roadmap`](tools/roadmap/roadmap) — editing inside a
sentinel is a bug, and `roadmap check` fails on drift.

## `ROADMAP-done.md` — its hand-written intro (the generated sentinel regions are not copied)

# WoW: Midnight — bots: delivered items (index)

**Index only — one row per delivered roadmap item: a verbatim excerpt of what shipped, the artifact that
carries it, and a line pointer into the full row.** Item numbers are the ones
[`ROADMAP.md`](ROADMAP.md) (open work) and [`AGENTS.md`](AGENTS.md) (current state) use. The design, the
live evidence, the measurements and the traps behind these rows — the narrative that used to be this
file — are verbatim in
[`docs/history/roadmap-done-narrative.md`](docs/history/roadmap-done-narrative.md).

**Numbering.** A 2026-09-25 renumbering left some deliveries with two numbers, so both are shown
(`7 / 25`). Rows **11, 13–23, 30, 32, 33** come from the older `## Done` numbering, which the source
never restates as a current item number; every other row's number is stated in a heading or in the
item's own text. The numbers `ROADMAP.md` lists as open are always the current ones. An item listed in
both files is split across them — this file is the delivered half, `ROADMAP.md` the remainder — so
neither file is complete alone.

**Artifacts.** `patch NNNN` = a *frozen citation* into the retired numbering, resolved by
[`framework/patch-map.tsv`](framework/patch-map.tsv)
(`number`/`old_file`/`subject`/`old_sha`/`new_sha`/`note`; the subject is the authority for what a patch
did). The surviving artifact is the `bots` branch, published as the thin git bundle
[`framework/bots.bundle`](framework/bots.bundle) by `framework/work.sh publish` for distribution and
recovery — a release build takes the clone's committed `bots` branch, not the bundle. `world SQL` /
`characters SQL` = a file in
`local_sql_fixes/{world,characters}/`, applied by the worldserver's own updater. `slice NAME` = a
per-slice stack ([`docs/dev-stacks.md`](docs/dev-stacks.md)) whose branch was not necessarily promoted;
its record is in the narrative.

**Status.** `delivered` is the file's default; a row that carries its own marker keeps it, so a
*partial*, *deferred*, *no-go*, *recorded gap* or *refuted* outcome is never silently read as a
completion.

**Verbatim pointer.** Every `Ln` is a line in
[`docs/history/roadmap-done-verbatim-2026-09-30.md`](docs/history/roadmap-done-verbatim-2026-09-30.md) —
the byte-exact copy of the pre-compaction `ROADMAP-done.md` (sha256
`ffc74692f0261ebdf4850504a4fb6a1b42bc1d56fea08e65bb09afbefe25ee2a`). Excerpts are verbatim prefixes,
never paraphrases.

## `ROADMAP-done.md` — its hand-written prose after the generated region

**Capabilities removed after delivery.** Item 328 (2026-10-02) deleted the pointer surface that rows 243,
321 and 322 above delivered - `client.sh click`/`queue-shot`, `tools/client-testing/lfg-queue-shot.sh`,
`/state/input.fifo`, the `watch` relay, `display`/`geometry` - so those rows describe a keyboard-only
ancestor of today's tool; row 243's bar decodes live again as of item 330.

The pre-compaction text of this file — every row above in full, with its evidence and measurements — is
[`docs/history/roadmap-done-verbatim-2026-09-30.md`](docs/history/roadmap-done-verbatim-2026-09-30.md).
