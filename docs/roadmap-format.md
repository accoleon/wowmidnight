# The roadmap format — the contract's rationale

One master, two generated indexes, one implementation. An item is a **record** with closed fields, and
every table the repo shows is rendered from those records by `tools/roadmap/roadmap`.

**The vocabulary is data, not prose.** `roadmap vocab` prints the closed `lifecycle`/`verified` sets, the
record fields and the five-cell column sets per region; `roadmap vocab --json` is the same document, and the
`wow_roadmap` device exposes it as `op=vocab`. The **command surface** (flags, output controls, exit codes)
is `tools/roadmap/README.md` and `roadmap --help`. This file keeps what neither carries: the pointer scheme,
the legacy-status mapping, and the gates.

| surface | what it is |
|---|---|
| `roadmap/items.jsonl` | **the master** — one JSON record per line; the only thing to edit |
| `ROADMAP.md` | `roadmap:open` + `roadmap:deferred` regions are **generated**; the rest is hand-authored prose |
| `ROADMAP-done.md` | the `roadmap:done` region is **generated**; the rest is hand-authored prose |
| `tools/roadmap/roadmap` | the one implementation every other surface shells out to |
| `wow_roadmap` (`.omp/tools/wow_roadmap.ts`) | the **model's** path: compact, token-priced (`list` defaults to `--brief`, `show <id>` pulls one record) |
| `/roadmap` (`.omp/extensions/roadmap.ts`) | the **human's** path: prints the tables into the transcript, and a `context` hook strips them from every provider request (zero model tokens) |

A generated region is delimited by `<!-- BEGIN roadmap:<name> … -->` / `<!-- END roadmap:<name> -->`.
**Editing inside a sentinel block is a bug** — `roadmap check` fails on drift and `roadmap render`
overwrites it. Edit the master, then `roadmap render`.

## The record, and where the addressing bites

`roadmap vocab` prints the fields; the ones whose meaning is not self-evident: `key` is the stable slug
address (`178-2`, `234-first-half`, never reused); `num`/`id`/`qualifier` are the number prose uses, the `#`
column, and its parenthetical part; `note` renders beside the lifecycle; `rank` orders a region in gaps of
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
a row as a completion); `import-legacy` reports every move.

Regions are derived, never stored: `deferred → deferred`, `open|partial|blocked|parked → open`,
`delivered|closed|gap → done`. The distinctions prose keeps confusing: `blocked` is actionable but gated on
something outside the code (a scenario, data, the operator); `parked` is a stop the user called, kept
visible; `deferred` is tracked as deliberately-not-work (negative controls, by-design absences).

`verified` is orthogonal to `lifecycle`: `yes` renders a `v` after the lifecycle, `no` and `n/a` render
nothing — a row is delivered and *separately* verified or not, which is why the legacy's
`FIXED AND VERIFIED`, `PENDING-HUNK EXERCISED` and `ACCEPTANCE CAVEAT` collapse into two fields instead of
three more spellings.

## The rendered tables (fixed)

`roadmap vocab` prints the five headers of each region; the rules `roadmap check` asserts for every row:
exactly five cells (an unescaped `|` in stored text is escaped on render, so a row can never break the
table); `status` = `lifecycle`, then `(<note>)`, then ` v` when verified; empty `delivered` / `artifact` /
`pointer` render as `—`; regions are ordered by `rank` (and `roadmap list` prints the same five columns,
ranked).

## Reading and mutating

`list`/`search`/`ids`/`show` and their output controls (`--fields`, `--brief`, `--width`/`--full`,
`--limit`, `--json` compact projection) are the README's. The two mutations carry rules worth stating:
`done` requires `--evidence` (a verbatim excerpt) and a date, and removes the row from the open index in
the same operation — there is no tombstone and no second place to forget; `record` changes only the named
fields and is refused **before** the master is written if the change would introduce new `check` findings.
`done --commit` / `record --commit` `git add` exactly `ROADMAP.md`, `ROADMAP-done.md` and `roadmap/`
(a pathspec, so a concurrent agent's staged edits can never be swept in), render first so the pre-commit
region guard never sees a stale region, and skip the commit when the master has findings.

## Checking

`roadmap check` exits `1` on findings, `0` otherwise (`2` usage / master unreadable, `3` a sentinel is
missing). Findings: a `lifecycle`/`verified` outside the closed set; a duplicate `key`, a non-slug key, a
duplicate `rank` within a region; a `pointer` not shaped `L<n>` / `D<n>` / `—`, one its archive cannot
resolve, or a newline inside a field; a terminal record with no `delivered` excerpt, or a bad `date`; an
open-side record with no `what`; a generated region that differs byte-for-byte from what `render` would
write. Warnings (non-fatal) name terminal records with no `date` — most imported legacy rows have none.

`check --json` prints the one document every other consumer reads (`ok`, `records`, `findings`,
`warnings`). Two gates run it against the same document: **`framework/lib/guards.mjs promotion`** (a
`roadmap:` blocker refuses a promote; an unparseable document *while the master and the tool are present*
fails closed — a gate that did not run must not look like one that passed; a tree without
`roadmap/items.jsonl` is not gated, so the fixtures and slice worktrees are unaffected) and
**`.omp/hooks/pre/roadmap-drift.ts`** (a `git commit` staging a roadmap file is refused while the regions
disagree with the master; it fails open if the check itself cannot run, because a document gate must not
hold the repository's commits hostage).
