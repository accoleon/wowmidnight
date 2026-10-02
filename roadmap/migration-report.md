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
