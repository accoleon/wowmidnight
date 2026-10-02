# The roadmap format — vocabulary and contract

One master, two generated indexes, one implementation. This is the vocabulary that keeps the item list
from being re-invented every time it is asked for: an item is a **record** with closed fields, and every
table the repo shows is rendered from those records by `tools/roadmap/roadmap`.

| surface | what it is |
|---|---|
| `roadmap/items.jsonl` | **the master** — one JSON record per line; the only thing to edit |
| `ROADMAP.md` | `roadmap:open` + `roadmap:deferred` regions are **generated**; the rest is hand-authored prose |
| `ROADMAP-done.md` | the `roadmap:done` region is **generated**; the rest is hand-authored prose |
| `tools/roadmap/roadmap` | the one implementation: `list`, `show`, `done`, `check`, `render`, `next-id`, `stats` |
| `wow_roadmap` (`.omp/tools/wow_roadmap.ts`) | the omp device that shells out to that CLI |

A generated region is delimited by `<!-- BEGIN roadmap:<name> … -->` / `<!-- END roadmap:<name> -->`.
**Editing inside a sentinel block is a bug** — `roadmap check` fails on drift and `roadmap render`
overwrites it. Edit the master, then `roadmap render`.

## The record

| field | type | meaning |
|---|---|---|
| `key` | string | stable unique id, a kebab slug (`178-2`, `234-first-half`); never changes, never reused |
| `num` | int / null | the item number as used in prose; `null` for a record the legacy never numbered |
| `id` | string | the `#` column as displayed (`234 (first half)`) |
| `qualifier` | string | the parenthetical part of `id`, alone (`first half`) |
| `lifecycle` | enum | where the item stands (below) |
| `verified` | enum | `yes` / `no` / `n/a` — a **separate axis** from `lifecycle` |
| `note` | string | optional short qualifier rendered beside the lifecycle (`user call`, `negative control`) |
| `rank` | int | position within its region; every open item has one, gaps of 10 for insertion |
| `what` | string | open regions: what is left to do |
| `delivered` | string | open regions: what shipped so far · done region: the delivered excerpt |
| `artifact` | string | the thing that carries it (patch/branch/SQL/slice), or `—` |
| `pointer` | string | `L<n>` into the frozen verbatim archive, or `—` |
| `date` | string / null | `YYYY-MM-DD`; required on a `roadmap done`, informational otherwise |

`key` is the address. `id`/`num` are what prose says and may repeat across records (the legacy really
does number two different `178` rows); `roadmap done 178` refuses an ambiguous id and prints the keys.

## `lifecycle` — the closed set

| lifecycle | region | means |
|---|---|---|
| `open` | open | actionable, nothing delivered |
| `partial` | open | a half was delivered; the remainder is the item (was "open (partial)") |
| `blocked` | open | actionable but gated on something outside the code (a scenario, data, the operator) |
| `parked` | open | a stop the user called; kept visible, not work right now |
| `deferred` | deferred | tracked as deliberately-not-work (negative controls, by-design absences) |
| `delivered` | done | shipped — terminal, leaves the open index |
| `closed` | done | closed without delivery: refuted, superseded or unreachable |
| `gap` | done | a recorded, accepted gap kept as a record |

The three regions are derived, never stored: `deferred → deferred`, `open|partial|blocked|parked → open`,
`delivered|closed|gap → done`.

A legacy status cell is the lifecycle's source, and prose in the row's text is not: the pre-master
delivered index listed some rows whose outcome word says they are *not* completions, and the seed maps
those spellings to the lifecycle they name (`no-go` → `closed`, `recorded gap` → `gap`, `read half` →
`partial`, `refuted` → `closed`) and keeps it, so the row leaves the done index for the region its
lifecycle names. The index's own header forbids the alternative (reading such a row as a completion);
`import-legacy` reports every move.

## `verified`

`verified` is orthogonal: `yes` renders a `v` after the lifecycle (`delivered v`), `no` and `n/a` render
nothing. A row is delivered and *separately* verified or not — which is why the legacy's
`FIXED AND VERIFIED`, `PENDING-HUNK EXERCISED` and `ACCEPTANCE CAVEAT` all collapse into two fields
instead of three more spellings.

## The rendered tables (fixed)

Open region:

```
| # | status | what is left | delivered so far | L |
|---|---|---|---|---|
```

Deferred region: `| # | status | why it is not work | delivered so far | L |`

Done region: `| # | status | delivered (verbatim excerpt) | artifact | L |`

Rules that hold for every row, asserted by `roadmap check`:

* exactly five cells; an unescaped `|` in stored text is escaped on render, so a row can never break the
  table (the pre-master file had six such rows);
* `status` is `lifecycle`, then `(<note>)` when there is a note, then ` v` when verified;
* empty `delivered` / `artifact` / `pointer` render as `—`;
* regions are ordered by `rank`; `roadmap list` prints the same five columns, ranked.

## `roadmap list` defaults

Default output is the **actionable** set: `lifecycle ∈ {open, partial}`, ranked by `rank`. `--all` adds
`parked` and `deferred`; `--status` takes an explicit list; `--part` restricts to a region; `--json`
emits the machine form (`framework`-style consumers read this).

## Marking an item done

```
roadmap done <key> --evidence "the verbatim excerpt of what shipped" [--date YYYY-MM-DD]
                   [--artifact "patch 0253; slice pull226"] [--verified yes] [--note "…"]
                   [--pointer L<n>] [--no-render]
```

It sets `lifecycle=delivered`, records the date (**today** unless given), re-ranks into the done region
and re-renders. The row leaves the open index in the same operation — there is no tombstone and no
second place to forget. `--evidence` and the date are required; a delivery with no recorded excerpt is
what `ROADMAP-done.md` exists to prevent.

## Checking

`roadmap check` exits `1` on findings and `0` otherwise (exit `2` usage / master unreadable, `3` a
sentinel is missing):

* a `lifecycle`/`verified` outside the closed set;
* a duplicate `key`, a non-slug key, a duplicate `rank` within a region;
* a malformed `pointer`, a newline inside a field;
* a terminal record with no `delivered` excerpt, or a bad `date`;
* an open-side record with no `what`;
* a generated region that differs byte-for-byte from what `render` would write.

Warnings (non-fatal) name terminal records with no `date` — most of the imported legacy rows have none
(`check` prints the count); every new `roadmap done` carries one.

`check --json` prints the one document every other consumer reads: `ok` (no findings), `records` (the
master's record count), `findings` and `warnings`. Two gates run it against the same document:

* **`framework/lib/guards.mjs promotion`** — a `roadmap:` blocker refuses a promote; an unparseable
  document *while the master and the tool are present* fails closed (a gate that did not run must not
  look like one that passed), and a tree without `roadmap/items.jsonl` is not gated at all, so the guard
  fixtures and slice worktrees are unaffected. `promotion --diagnostics` prints the record count and
  `promotion --json` carries the whole `roadmap` object.
* **`.omp/hooks/pre/roadmap-drift.ts`** — a `git commit` whose staged set contains `ROADMAP.md`,
  `ROADMAP-done.md` or a `roadmap/` file is refused while the generated regions disagree with the master
  (it checks only when the staged copy equals the working copy, and fails open if the check itself cannot
  run: a document gate must not hold the repository's commits hostage).
