# The open region — revision pass + decision round (2026-10-08)

Steering (verbatim): *"ultrathink on open roadmap items, prune, consolidate or revise them for ease and
speed of delivery."* The open region at the time was **12 records + 3 deferred**: 317 `partial`
(user-paused), 207 `partial`, 191 `parked`, and nine `open` (354, 355, 356, 359, 360, 363, 369, 374, and
— after the split below — 375).

Nothing in the region was objectively dead: every record still pointed at real, un-delivered work. What
follows is therefore (1) the revision pass, which changed the **record shape and the recorded facts**,
and (2) the round of calls only the user could make.

## 1. The revision pass (commit `6562b35`)

Every open-region record now opens with **`Done when:`** — the observable acceptance a `wow_slice` brief
can be written from — and the evidence that narrows it follows. Before, several records led with a run
history and left the target to be reconstructed from it.

| what was wrong | record | fix |
|---|---|---|
| the status cell carried a whole run narrative (~950 B of 317's note printed in `roadmap list --full`) | 317, 207, 363, 369, 356, 355, 233, 191 | note slashed to a status clause (≤ ~200 B); the evidence moved into `what`/`delivered` |
| `what` held the **pre-334 census** (16 families / 8,150) while `note` held the newer one (7,423 @ `cac42e05dadd`) — two states in one record | 317 | one state, plus the classified residual split into the cheap/consistency class, the content-authoring class and the log-only class |
| a citation that had rotted: `Player.cpp:19296` for the dragonriding TODO | 233 | `Player::_LoadAuras`, `Player.cpp:19466` (verified this session) |
| line-number citations that rot with the code | 356 (`BotAI.cpp:521-603`) | the symbol (`BotAI::UpdateSpacing`) |
| a record-repair annotation whose repair had landed | 233 | replaced by a status clause |
| "the first step is the confirming check of what our DB already has" — an unperformed first step that made the item un-priceable | 359, 360 | **performed** (read-only, live DB): no club-finder table, no `perks_vendor_items`, no delve table in `world`/`characters`/`hotfixes`; `hotfixes.perks_activity` + `_locale` exist with 0 rows. Both ports are real gaps and unblocked |
| numbers restated in prose that the implementation already measures | 369 | points at `tools/tdb-port/README.md` (its smart_scripts section), keeps the acceptance |
| a second job buried in another item's tail ("Still open from item 335 too: `creature_template` … for the 845 spawn rows") | 369 → **375** | minted as item 375 (the template half of the same port), rank 20 |
| the fork-only vs derivable split of the port's bulk was unstated | 360 | recorded: 69 of its 92 KB is `AtalAman_spawns.sql`, a spawn pack `tools/tdb-port` can derive; ~14 KB is fork-only |

Verified: `roadmap check --quiet` = 0 findings; `tools/roadmap/tests/selftest.sh` OK; `./check.sh --fast`
20 passed / 0 failed.

## 2. Round 1 — answers (verbatim, 2026-10-08)

Presentation: an 8-question `ask` digest (chip header `<item> · <topic>`), each carrying its measured
evidence, 2–4 options with the tradeoff, the recommendation marked.

| # | chip | question (short) | answer (verbatim) |
|---|---|---|---|
| 1 | `233 · skyriding` | how to scope the largest open port (engine half ships disabled) | **Narrow: land phase 1 (DB2 stores + loaders + the area gate), then re-decide** |
| 2 | `359 / 360 · stefalwow substrata` | two confirmed-gap ports, ~14 KB each | **Keep both; land them in one slice** |
| 3 | `191 · human-in-the-loop` | parked on a changed premise (328 deleted the human-visible path) | **Close** |
| 4 | `363 · archaeology goal scope` | whole loop, dig step only, or route steps | **Whole loop, its own goal and its own travel** |
| 5 | `363 · archaeology policy` | site choice, keystones, fragments | **Nearest own site; save keystones for the 45-fragment plan first; fragments stay inside the goal** |
| 6 | `207 · arm-A control` | (b) is a control that can also be settled by source | **Accept (b) by argument; keep (a) as the single remaining measurement** |
| 7 | `354 + 207(a) · observation slice` | both are observation-only on the same scaffold | **One observation slice covers both, ranked adjacent** |
| 8 | `open region · order` | what a slice picks up next | **Cheapest-and-ready first: 374, 375, 369 → 355, 356 → 354+207 (one slice) → 363 → 359, 360 → 233 last** |

## 3. The fold-in

* **233** — `what` now opens with phase 1 (DB2 stores + loaders + the `IsAdvancedFlyableArea` gate) and
  lists phase 2+ as filed-and-to-be-re-priced. Note records the call.
* **191** — `closed` (user call), date 2026-10-08, with the closure excerpt (the 2026-09-29 d20 decision
  was "overlay first, learn/record after"; 328 deleted the surface, `/wth overlay` is item 88's LFG
  readout). It leaves the open region; `roadmap list --all` still shows it.
* **363** — scope and policy settled inside the item, so it is now slice-ready.
* **207** — (b) marked accepted-by-argument; (a) is the only remaining measurement; cross-references 354.
* **354** — cross-references 207(a); both carry the shared slice.
* **359 / 360** — each notes it lands in one slice with the other.
* **Ranks re-cut to the agreed order** (gaps of 10): 374 (10), 375 (20), 369 (30), 355 (40), 356 (50),
  354 (60), 207 (70), 363 (80), 359 (90), 360 (100), 233 (110), 317 (120). **317 was moved to the end
  without being asked**: it is user-paused, and a "what next" list must not lead with a stopped item.

No `AGENTS.md` rule was implied by any answer, so none changed.

## 4. Deliberately not asked

* **317** — the user already ruled (2026-10-02 "Stop here; 317 stays a recorded partial"; 2026-10-03
  paused). Re-asking a settled call reads as not listening; the record was repaired instead.
* **62 / 74 / 143** — the `deferred` region is by definition "deliberately not work"; there is nothing to
  decide.
* Anything the repo, the config or the tools answer — e.g. whether `359/360`'s schemas exist (checked
  live, read-only) and where item 335's entry-level half stopped (read from the tool's own README).

## 5. Still open after the round

The region is 12 records again (11 actionable + 317 paused). Three of them are *observations* with no
code left (354, 207(a), and 374's live half), two are ports (359, 360) gated on nothing but a landing
window, one is the domain port in phases (233), and the rest are code (355, 356, 363) or tooling
(369, 375) with their acceptance written. No item in the region is waiting on an unanswered design
question any more.
