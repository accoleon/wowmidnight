# tools/roadmap — the roadmap item index

One master, two generated indexes, one implementation. The **vocabulary** (record fields, the `lifecycle`
and `verified` enums, the per-region table columns) is `roadmap vocab`; [`docs/roadmap-format.md`](../../docs/roadmap-format.md)
is the rationale (the pointer scheme, the legacy-status mapping, the gates).

```bash
tools/roadmap/roadmap list                 # the ranked actionable items (open + partial)
tools/roadmap/roadmap list --brief         # the 4 short columns; --fields id,status,L for your own set
tools/roadmap/roadmap list --all           # adds parked + deferred
tools/roadmap/roadmap list --status closed # any lifecycle subset
tools/roadmap/roadmap search lfg           # regex over key/id/what/delivered/artifact, ALL regions
tools/roadmap/roadmap ids                  # key, id, lifecycle - one line each; the cheapest complete index
tools/roadmap/roadmap show 234-first-half  # one record by key (id or number also work)
tools/roadmap/roadmap show 234 --fields what,delivered
tools/roadmap/roadmap done 260 --evidence "…" --artifact "patch 0253"
tools/roadmap/roadmap record 234 --lifecycle partial --note "in review"  # edit ONE record's fields
tools/roadmap/roadmap check                # validate the master AND the rendered regions
tools/roadmap/roadmap render               # rewrite the sentinel regions from the master
tools/roadmap/roadmap next-id              # the next free item number
tools/roadmap/roadmap stats                # counts per region/lifecycle
tools/roadmap/roadmap vocab                # the closed enums, record fields and table columns, as data
```

`--root <dir>` (or `$ROADMAP_ROOT`) selects the repo root; the default is the current directory. The
flag is accepted before or after the subcommand.

## Reading output: `--fields`, `--brief`, `--width`, `--json`

The tables are the human view; every reading command (`list`, `search`, `ids`, `show`) also takes the
same output controls, so a caller pays only for the columns it reads.

| flag | effect |
|---|---|
| `--fields a,b,c` | project columns; names are the record fields (`id`, `status`, `what`, `delivered`, `L`, `rank`, …; `#` and `pointer` alias `id`/`L`). `--fields all` = the default set |
| `--brief` | the 4 short columns: `#`, `status`, `what`, `L` — the token-cheap view of the open index |
| `--width N` | cap each cell at N characters (a trailing `…` marks the cut); default 120 for tables, and `0`/`--full` disables the cap |
| `--full` | no cell cap (same as `--width 0`) |
| `--limit N` | keep the first N rows after ranking |

`--json` is always the **compact projection** (`key`, `id`, `lifecycle`, `verified`, `rank`, `region`;
`list --json --fields all` prints the whole record) — the long prose fields are opt-in so a consumer that
only ranks and filters does not carry them. A bad field name, a negative `--width`/`--limit` and a bad
`search` regex are usage errors (exit 2) that print nothing above the message.

`search <regex>` matches `key`/`id`/`what`/`delivered`/`artifact` case-insensitively across **all**
regions, so a delivered item is findable without dumping `items.jsonl`; its table is the open-index
shape, so a done row's `what is left` cell is `—`. `ids` is one `key`, `id`, `lifecycle` line per record
(~18 B a row) for callers that need the complete index and nothing else.

## The `L` cell: `L<n>` / `D<n>`

`pointer` addresses the frozen archives by line: `L<n>` = line n of
`docs/history/roadmap-verbatim-2026-09-30.md` (the pre-master `ROADMAP.md`, the open index), `D<n>` = line n
of `docs/history/roadmap-done-verbatim-2026-09-30.md` (the pre-master `ROADMAP-done.md`), `—` = no archived
line. `check` resolves each pointer **where its archive is present** — the line must exist and must name the
item (its own row, or a number of it in backticks: a line of the archives' decision prose names several
items) — and `show` prints the archive beside the token. A tree without the archives (a slice worktree, the
fixtures) checks the token's shape only.

## Files

| path | role |
|---|---|
| `roadmap/items.jsonl` | the master — the only thing to edit |
| `ROADMAP.md` | `roadmap:open` + `roadmap:deferred` sentinel regions are generated; other lines are prose |
| `ROADMAP-done.md` | the `roadmap:done` region is generated; other lines are prose |
| `roadmap/migration-report.md` | the one-time seed report (what `import-legacy` decided) |
| `tools/roadmap/roadmap` | this CLI (Python 3, stdlib only) |
| `tools/roadmap/tests/selftest.sh` | the contract, offline (no docker, no network) |

Editing inside a sentinel block is a bug: `check` reports the drift and `render` overwrites it.

## Where `check` runs by itself

* `framework/lib/guards.mjs promotion` — a `roadmap:` blocker refuses a promote (`--diagnostics` prints
  the record count; a tree with no master is not gated, so the guard fixtures and slice worktrees are
  unaffected).
* `.omp/hooks/pre/roadmap-drift.ts` — a `git commit` that stages a roadmap file is refused while the
  regions disagree with the master (selftest: `bun run .omp/hooks/tests/roadmap-drift.ts`).

## The one-time seed

`import-legacy` reads the pre-master `ROADMAP.md` / `ROADMAP-done.md`, builds the JSONL master, splices
the sentinel regions in, and writes `roadmap/migration-report.md` (every drop, move and re-joined
unescaped-pipe row). It refuses to run when the master already exists (`--force` to redo). It is retained
because it is the provenance of the master's 272 records and is exercised by the selftest.

A delivered-index row whose status cell names a non-terminal lifecycle keeps it — the row is reported
(`moved out of the done index: <id> is a <life> row, not a delivery`) and placed in the region that
lifecycle names, ranked with that region's rows. Coercing it to `delivered` would be the one silent
flattening `check` cannot see, because `delivered` is itself valid. The status-cell markers the pre-master
index used are mapped: `recorded gap` → `gap`, `no-go` → `closed`, `refuted` → `closed`, `read half` →
`partial`.

## Exit codes

`0` ok · `1` `check` found something · `2` usage or master unreadable · `3` a sentinel region is missing.
