# The roadmap format — the contract's rationale

One master, one implementation. An item is a **record** with closed fields, and every table the repo
shows is printed from those records by `tools/roadmap/roadmap`.

**The vocabulary is data, not prose.** `roadmap vocab` prints the closed `lifecycle`/`verified` sets, the
record fields and the five-cell column sets per region; `roadmap vocab --json` is the same document, and the
CLI prints it as `tools/roadmap/roadmap vocab`. The **command surface** (flags, output controls, exit codes)
is `tools/roadmap/README.md` and `roadmap --help`. This file keeps what neither carries: the pointer scheme,
the legacy-status mapping, and the gates.

| surface | what it is |
|---|---|
| `roadmap/items.sqlite` | **the master** — a tool-only SQLite database (`items` keyed by `num`, `item_deps`); the only artifact, and never hand-edited |
| `tools/roadmap/roadmap` | the one implementation every other surface shells out to |
| `tools/roadmap/roadmap` from Bash | the **model's** path: compact, token-priced (`list` defaults to `--brief`, `show <id>` pulls one record) |
| `/roadmap` (`.omp/extensions/roadmap.ts`) | the **human's** path: prints the tables into the transcript, and a `context` hook strips them from every provider request (zero model tokens) |

The master is the only artifact and it is **tool-only**: the CLI's `list` / `search` / `show` / `ids` /
`stats` print the tables on demand, and every change goes through the CLI (`add`, `record`, `done`) —
nothing hand-edits the database, and each mutation refuses a change that would introduce a finding.

**Schema 2 (2026-10-09, item 401).** `items` has one row per item, keyed by the item number
(`num INTEGER PRIMARY KEY`), and `priority` (1 = highest .. 5, default 3) is an ordinary attribute that
many items share. `item_deps(num, depends_on)` is the many-to-many "waits on" relation between items (both
are foreign keys to `items`, a self-dependency is a `CHECK`, and a cycle is a `check` finding). The region
is a `CASE` on the lifecycle in the `records` view, never a stored column. Every mutation is a single-row
upsert. Schema 1 stored the region and a `UNIQUE(region, rank)`. That made ordering part of an item's
identity: `record <n> --lifecycle delivered` carried the item's open rank into the done region and was
refused whenever a done row already held that rank (`rank 20 already used in region done`, naming the
*other* item). The schema-2 migration renumbered the 21 rows that shared a number with another row: the
row whose legacy key was the bare number kept it, and the others got 402-422 with their legacy labels in
`aliases`. It also mapped the open region's ranks onto priorities 1-5 in their existing order.
`roadmap dump` prints the canonical JSONL (sorted by num, and the git textconv's text, which still renders
a schema-1 blob in its own legacy JSONL); `roadmap import` reads it back (the migration and recovery
path). The index markdown files were removed 2026-10-04; their hand-written
intros are archived in `docs/history/roadmap-index-intros-2026-10-04.md`.

## The record, and where the addressing bites

`roadmap vocab` prints the fields; the ones whose meaning is not self-evident: `num` is the key and the
`#` column (`id` is its display string); `qualifier` is a short descriptor; `aliases` (comma-separated)
are the legacy labels an item answered to under schema 1 (`234-first-half`, `2 / 40`), and they still
address it (`show 234-first-half`); `priority` orders the open and deferred regions (1 first, then ready
before waiting, then num); `depends_on` lists the items it waits on; `note` prints beside the lifecycle;
`what` / `delivered` are the open regions' two text cells (on a done row `delivered` is the excerpt);
`artifact` is what carries it; `date` is `YYYY-MM-DD` (required on `done`, informational otherwise).

`num` is the address and it is unique. A bare number always means that item. An alias is unique too,
and it can never be another item's number.

## `pointer` — the frozen archives

The two pre-master markdown files are kept verbatim and addressable by line: `L<n>` = line n of
`docs/history/roadmap-verbatim-2026-09-30.md` (the open index), `D<n>` = line n of
`docs/history/roadmap-done-verbatim-2026-09-30.md` (the delivered index), `—` = no archived line (every
record minted after the seed).

`check` resolves a pointer **where its archive is present**: the line must exist, and it must name the item
— its own table row, or a number of it in backticks, because a line of the archives' decision prose names
several items. The seed's bare `L<n>` values were line numbers of the *delivered* archive for 206 of the
251 they annotated; they were disambiguated on 2026-10-02 (item 199's re-points and the two that named
nothing anywhere became `—` are in that day's diff). A tree without the archives (a slice worktree, the
fixtures) validates the token's shape only — the same "not gated" stance as a tree with no master.

## `lifecycle` / `verified` — the closed sets, and the legacy mapping

`roadmap vocab` prints the enums. A legacy **status cell** is a lifecycle's source, and prose in the row's
text is not: the pre-master delivered index listed some rows whose outcome word says they are *not*
completions, and the seed maps those spellings to the lifecycle they name (`no-go` → `closed`,
`recorded gap` → `gap`, `read half` → `partial`, `refuted` → `closed`) and keeps it, so the row leaves the
done index for the region its lifecycle names. The index's own header forbids the alternative (reading such
a row as a completion); the seed's report records every move.

Regions are derived, never stored: `deferred → deferred`, `open|partial|blocked|parked → open`,
`delivered|closed|gap → done`. The distinctions prose keeps confusing: `blocked` is actionable but gated on
something outside the code (a scenario, data, the operator); `parked` is a stop the user called, kept
visible; `deferred` is tracked as deliberately-not-work (negative controls, by-design absences).

`verified` is orthogonal to `lifecycle`: `yes` prints a `v` after the lifecycle, `no` and `n/a` print
nothing — a row is delivered and *separately* verified or not, which is why the legacy's
`FIXED AND VERIFIED`, `PENDING-HUNK EXERCISED` and `ACCEPTANCE CAVEAT` collapse into two fields instead of
three more spellings.

## The item tables (fixed)

`roadmap vocab` prints the five headers of each region; the printer gives every row exactly five cells (a
`|` in stored text is escaped, so a printed row can never break the table), `status` = `lifecycle`, then
`(<note>)`, then ` v` when verified, then ` waits on #N` for each dependency not yet in a terminal
lifecycle; empty `delivered` / `artifact` / `pointer` print as `—`. `roadmap list` adds a `P` (priority)
column and orders by priority, ready before waiting, then num; the done region is by num.

## Reading and mutating

`list`/`search`/`ids`/`show` and their output controls (`--fields`, `--brief`, `--width`/`--full`,
`--limit`, `--json` compact projection) are the README's. The mutations carry rules worth stating:
`add` is the **only** create verb (it allocates `num` from `next-id`, defaults `priority` to 3,
`pointer` to `—` and `date` to today; `--depends-on 12,40` sets its dependencies); `done` requires `--evidence` (a verbatim excerpt)
and a date and removes the row from the open index in the same operation — there is no tombstone and no
second place to forget, and it prints the items it left with no open dependency; `record` changes only
the named fields (`--priority`, `--depends-on` adds, `--no-depends-on` removes). A lifecycle change never
needs an ordering flag. `--rank` is refused and the error names `--priority`. All three refuse **before** the master
is written if the change would introduce new `check` findings. `add --commit` / `done --commit` /
`record --commit` `git add` exactly `roadmap/` (a pathspec, so a concurrent agent's staged edits can
never be swept in), and skip the commit while the master has findings.

## Checking

`roadmap check` exits `1` on findings, `0` otherwise (`2` usage / master unreadable). Findings: a
`lifecycle`/`verified` outside the closed set, or a `priority` outside 1..5; a duplicate `num`; an
alias that is another item's number or another item's alias; a dependency on a missing item, on itself,
or in a cycle; a `pointer` not shaped `L<n>` / `D<n>` / `—`, one its archive cannot resolve, or a newline inside
a field; a terminal record with no `delivered` excerpt, or a bad `date`; an open-side record with no
`what`. Warnings (non-fatal) name terminal records with no `date` — most imported legacy rows have none.

`check --json` prints the one document every other consumer reads (`ok`, `records`, `findings`,
`warnings`). One gate runs it against the same document: **`framework/lib/guards.mjs promotion`** (a
`roadmap:` blocker refuses a promote; an unparseable document *while the master and the tool are present*
fails closed — a gate that did not run must not look like one that passed; a tree without
`roadmap/items.sqlite` is not gated, so the fixtures and slice worktrees are unaffected). The pre-commit
hook `.omp/hooks/pre/roadmap-drift.ts` was removed with the generated regions on 2026-10-04.
