# The roadmap format — the contract's rationale

One master, one implementation. An item is a **record** with closed fields, and every table the repo
shows is printed from those records by `tools/roadmap/roadmap`.

**The vocabulary is data, not prose.** `roadmap vocab` prints the closed `lifecycle`/`verified` sets, the
record fields and the five-cell column sets per region; `roadmap vocab --json` is the same document, and the
`wow_roadmap` device exposes it as `op=vocab`. The **command surface** (flags, output controls, exit codes)
is `tools/roadmap/README.md` and `roadmap --help`. This file keeps what neither carries: the pointer scheme,
the legacy-status mapping, and the gates.

| surface | what it is |
|---|---|
| `roadmap/items.sqlite` | **the master** — a tool-only SQLite database (`items` content, `numbers`, `ordering`); the only artifact, and never hand-edited |
| `tools/roadmap/roadmap` | the one implementation every other surface shells out to |
| `wow_roadmap` (`.omp/tools/wow_roadmap.ts`) | the **model's** path: compact, token-priced (`list` defaults to `--brief`, `show <id>` pulls one record) |
| `/roadmap` (`.omp/extensions/roadmap.ts`) | the **human's** path: prints the tables into the transcript, and a `context` hook strips them from every provider request (zero model tokens) |

The master is the only artifact and it is **tool-only**: the CLI's `list` / `search` / `show` / `ids` /
`stats` print the tables on demand, and every change goes through the CLI (`add`, `record`, `done`) —
nothing hand-edits the database, and each mutation refuses a change that would introduce a finding. The
database's three tables keep the record's content, its **number** (`numbers`) and its place in a
region's **order** (`ordering`, `UNIQUE(region, rank)`) apart, so re-ranking touches neither the record
nor its number and the engine enforces what was once only checked. `roadmap dump` prints the canonical
JSONL (the pre-migration format, and the git textconv's text); `roadmap import` reads it back (the
migration and recovery path). The index markdown files were removed 2026-10-04; their hand-written
intros are archived in `docs/history/roadmap-index-intros-2026-10-04.md`.

## The record, and where the addressing bites

`roadmap vocab` prints the fields; the ones whose meaning is not self-evident: `key` is the stable slug
address (`178-2`, `234-first-half`, never reused); `num`/`id`/`qualifier` are the number prose uses, the `#`
column, and its parenthetical part; `note` prints beside the lifecycle; `rank` orders a region in gaps of
10; `what` / `delivered` are the open regions' two text cells (on a done row `delivered` is the excerpt);
`artifact` is what carries it; `date` is `YYYY-MM-DD` (required on `done`, informational otherwise).

`key` is the address. `id`/`num` are what prose says and **may repeat** across records (the legacy really
does number two different `178` rows); `roadmap done 178` refuses an ambiguous id and prints the keys.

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
`(<note>)`, then ` v` when verified; empty `delivered` / `artifact` / `pointer` print as `—`; regions are
ordered by `rank` (and `roadmap list` prints the same five columns, ranked).

## Reading and mutating

`list`/`search`/`ids`/`show` and their output controls (`--fields`, `--brief`, `--width`/`--full`,
`--limit`, `--json` compact projection) are the README's. The mutations carry rules worth stating:
`add` is the **only** create verb (it allocates `key`/`num`/`id` from `next-id` and the region's next
rank, defaults `pointer` to `—` and `date` to today); `done` requires `--evidence` (a verbatim excerpt)
and a date and removes the row from the open index in the same operation — there is no tombstone and no
second place to forget; `record` changes only the named fields. All three refuse **before** the master
is written if the change would introduce new `check` findings. `add --commit` / `done --commit` /
`record --commit` `git add` exactly `roadmap/` (a pathspec, so a concurrent agent's staged edits can
never be swept in), and skip the commit while the master has findings.

## Checking

`roadmap check` exits `1` on findings, `0` otherwise (`2` usage / master unreadable). Findings: a
`lifecycle`/`verified` outside the closed set; a duplicate `key`, a non-slug key, a duplicate `rank` within
a region; a `pointer` not shaped `L<n>` / `D<n>` / `—`, one its archive cannot resolve, or a newline inside
a field; a terminal record with no `delivered` excerpt, or a bad `date`; an open-side record with no
`what`. Warnings (non-fatal) name terminal records with no `date` — most imported legacy rows have none.

`check --json` prints the one document every other consumer reads (`ok`, `records`, `findings`,
`warnings`). One gate runs it against the same document: **`framework/lib/guards.mjs promotion`** (a
`roadmap:` blocker refuses a promote; an unparseable document *while the master and the tool are present*
fails closed — a gate that did not run must not look like one that passed; a tree without
`roadmap/items.sqlite` is not gated, so the fixtures and slice worktrees are unaffected). The pre-commit
hook `.omp/hooks/pre/roadmap-drift.ts` was removed with the generated regions on 2026-10-04.
