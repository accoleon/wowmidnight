# roadmap/items.jsonl seed report (one-time import, 2026-10-02)

Every line below is a decision the seeder made while reading the pre-master markdown. The pre-master text is in git history.

- note: delivered row 321 had an unescaped pipe in its text; re-joined
- note: delivered row 329 had an unescaped pipe in its text; re-joined
- imported 220 delivered records from ROADMAP-done.md
- moved to delivered: 258
- moved to delivered: 259
- dropped (already in ROADMAP-done.md) item 261
- moved to delivered: 262
- dropped (already in ROADMAP-done.md) item 265
- dropped (already in ROADMAP-done.md) item 267
- dropped (already in ROADMAP-done.md) item 268
- dropped (already in ROADMAP-done.md) item 2
- dropped (already in ROADMAP-done.md) item 230
- dropped (already in ROADMAP-done.md) item 221
- dropped (already in ROADMAP-done.md) item 226
- dropped (already in ROADMAP-done.md) item 227
- dropped (already in ROADMAP-done.md) item 228
- dropped (already in ROADMAP-done.md) item 231
- dropped (already in ROADMAP-done.md) item 232
- dropped (already in ROADMAP-done.md) item 235
- moved to delivered: 241
- moved to delivered: 242
- dropped (already in ROADMAP-done.md) item 243
- moved to delivered: 244
- moved to delivered: 245
- dropped (already in ROADMAP-done.md) item 250
- dropped (already in ROADMAP-done.md) item 251
- dropped (already in ROADMAP-done.md) item 252
- moved to delivered: 253
- dropped (already in ROADMAP-done.md) item 267 (DELIVERED 2026-09-30, promoted — see `ROADMAP-done.md`)
- dropped (already in ROADMAP-done.md) item 269 (DELIVERED 2026-09-30, promoted — see `ROADMAP-done.md`)
- moved to delivered: 314
- moved to delivered: 315
- moved to delivered: 316
- note: item 318 had an unescaped pipe in its text; cells re-joined
- dropped (already in ROADMAP-done.md) item 318
- dropped (already in ROADMAP-done.md) item 320
- dropped (already in ROADMAP-done.md) item 321
- dropped (already in ROADMAP-done.md) item 322
- moved to delivered: 323
- moved to delivered: 325
- dropped (already in ROADMAP-done.md) item 328
- note: item 329 had an unescaped pipe in its text; cells re-joined
- dropped (already in ROADMAP-done.md) item 329
- dropped (already in ROADMAP-done.md) item 330
- kept open: 53, moved: 13, dropped as duplicates: 26

## 2026-10-02 — the audit's verdicts applied to the master

The seed read the pre-audit markdown, so 22 rows the audit had code-verified as **already delivered**
were still `open`, 10 were **halves** and 2 are **controls, not work**. Applied to the master (one record
per item; the audit's own `file:line` evidence is the `delivered` excerpt):

- partial (remainder narrowed to the audit's text): 154 (entrances), 154, 49, 207, 218, 224, 229, 234,
  264 (compiler), 266
- delivered (entered the delivered index; excerpt from the audit's done row): 196, 199, 199 (follow-ons),
  238, 206, 210, 211, 264 / 266 (the consolidated Voidspark row)
- closed by measurement: 240
- deferred (left the open index for the `roadmap:deferred` region): 62 (negative control), 74
- stale open twins removed — the item was already recorded delivered: 209, 205, 220, 246, 247, 248, 249,
  267 (superseded), 264 (verified), 266 (DSL consequences), 266 (shape answer), 266 (round 2),
  264/266/267 (steering)

Result: open region 53 → 29 (16 `open`, 12 `partial`, 1 `parked`), deferred 2, done 242.

Provenance: the audit session's edits had been lost from the working tree. Its deterministic
transformation (its own `eval` payload, read from the session transcript) was replayed and compared
byte-for-byte against a full read of the file it produced, taken by the next session: 180/180 lines, no
unexplained difference. The verdicts then entered the master rather than the markdown, because the
markdown is generated.

## 2026-10-02 — the delivered index's own non-delivery markers applied to the master

The seed took every row of the pre-master delivered index at its status cell, and six of its rows state in
their *text* that they are not completions. The index's own header forbids reading those as completions
("a partial, deferred, no-go, recorded gap or refuted outcome is never silently read as a completion"),
so each was reclassified to the lifecycle its text names, by an explicit, reviewed mapping — the marker is
prose, and inferring lifecycles from prose is neither deterministic nor auditable:

- 149: delivered → closed (no-go) — "follower dungeons / creature-follower party AI: no-go (decision, not a delivery)" (L209)
- 69: delivered → gap — "the Dragon Isles instances' empty spawns: recorded gap, not work" (L211)
- 143: delivered → deferred — "Ruby Life Pools' boss AIs: deferred (authoring from the wowhead strategy page, not a port)" (L212); its text became the record's `what`
- 53: delivered → closed (by decision) — "the mine analyses' remaining candidates closed/deferred by decision" (L214)
- 74 (the done table's listing-half row, L213) is the *same* subject as the existing deferred record `74`
  ("the Group Finder **listing** half is absent by design") → **merged**: the archive pointer L213 moved
  onto the surviving record and the duplicate was dropped. The read half (`74-2`, patch 0104) stays delivered.
- 74-2: a clarity note only — `delivered (read half)`; its lifecycle is unchanged.

The **importer** was fixed in the same landing, so no legacy file can be flattened again: a delivered-row
status that maps to a non-terminal lifecycle now keeps it, is reported (`moved out of the done index: <id>
is a <life> row, not a delivery`) and is placed in the region that lifecycle names, ranked with that
region's own rows. `parse_legacy_status` learned the status-cell markers the pre-master index used
(`recorded gap` → gap, `no-go` → closed, `refuted` → closed, `read half` → partial). Covered by
`tools/roadmap/tests/selftest.sh` (a fixture delivered-table row of each kind, plus the move report line).

Result: open region 29 (unchanged), deferred 2 → 3, done 242 → 240, records 273 → 272.


## 2026-10-02 — user calls applied to the master

- **191 parked** (`note: user call`): "human-in-the-loop: instruct, don't replay" — nothing had been
  built, and the user stopped it as pointless for now. `parked`, not `closed`: the vocabulary's `closed`
  is refuted/superseded/unreachable, while `parked` is "a stop the user called; kept visible, not work
  right now". It leaves the default `list` (rank 300) and stays in `list --all`.
- **`154 (entrances)` merged into `234`**: `154` labelled two unrelated campaigns — the original **loot**
  item (`154`, `154-2`, `154-3`) and the **entrance** campaign, which collided at import and survived on
  the `(entrances)` qualifier alone. The entrance pair was itself duplicated: `234`'s remainder read
  `"the same 7 raid maps / 80 ids as item 154 (entrances)"`, its `delivered` named the same two SQL files,
  and its done half `234-first-half` already existed. The duplicate record was dropped, the entrance
  campaign now carries the number 234 (pointer L163 — the campaign's own acceptance text — moved onto it),
  and `154` labels loot only. The survivor keeps the campaign's rank 10; `234`'s own 210 is freed.
  The entrance corpus's applied SQL still cites item 154 (`2026_09_29_98:4`, `2026_09_30_02:4`) — a
  migration comment cannot be edited (a content change makes the updater re-run the file), so the former
  number is recorded here and in the surviving record's `delivered` text.

Result: open region 29 → 28 (open 16 → 15, partial 12 → 11, parked 1 → 2); records 272 → 271.
