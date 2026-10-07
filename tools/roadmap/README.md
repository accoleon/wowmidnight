# tools/roadmap — the roadmap item index

One master, one implementation, **one mutation path**. The master is `roadmap/items.sqlite`, a
three-table SQLite database — `items` (the record's content), `numbers` (the item number) and
`ordering` (the per-region `rank`) — so a number and a place in the order are not entangled in a line.
It is a **tool-only artifact: never hand-edited**; every change goes through the CLI (`add`, `record`,
`done`), which refuses any write that would introduce a `check` finding. The **vocabulary** (record
fields, the `lifecycle` and `verified` enums, the per-region table columns) is `roadmap vocab`;
[`docs/roadmap-format.md`](../../docs/roadmap-format.md) is the rationale (the pointer scheme, the
legacy-status mapping, the gates).

```bash
tools/roadmap/roadmap list                 # the ranked actionable items (open + partial)
tools/roadmap/roadmap list --brief         # the 4 short columns; --fields id,status,L for your own set
tools/roadmap/roadmap list --all           # adds parked + deferred
tools/roadmap/roadmap list --status closed # any lifecycle subset
tools/roadmap/roadmap search lfg           # regex over key/id/what/delivered/artifact, ALL regions
tools/roadmap/roadmap ids                  # key, id, lifecycle - one line each; the cheapest complete index
tools/roadmap/roadmap show 234-first-half  # one record by key (id or number also work)
tools/roadmap/roadmap show 234 --fields what,delivered
tools/roadmap/roadmap add --what "what is left" --qualifier "descriptor"   # mint an item (the one create verb)
tools/roadmap/roadmap done 260 --evidence "…" --artifact "patch 0253"
tools/roadmap/roadmap record 234 --lifecycle partial --note "in review"  # edit ONE record's fields
tools/roadmap/roadmap record 234 --rank 135                              # re-rank within the region
tools/roadmap/roadmap check                # validate the master
tools/roadmap/roadmap next-id              # the next free item number
tools/roadmap/roadmap stats                # counts per region/lifecycle
tools/roadmap/roadmap vocab                # the closed enums, record fields and table columns, as data
tools/roadmap/roadmap dump                 # the master as canonical JSONL (the pre-migration text)
tools/roadmap/roadmap import file.jsonl    # rebuild the master from canonical JSONL (migration/recovery)
tools/roadmap/roadmap setup-git            # install the git driver that diffs the master as JSONL
```

`--root <dir>` (or `$ROADMAP_ROOT`) selects the repo root; the default is the current directory. The
flag is accepted before or after the subcommand. `--db <path>` reads that database instead of
`<root>/roadmap/items.sqlite` (for `dump` / the textconv).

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
regions, so a delivered item is findable without dumping the master; its table is the open-index
shape, so a done row's `what is left` cell is `—`. `ids` is one `key`, `id`, `lifecycle` line per record
(~18 B a row) for callers that need the complete index and nothing else.

## Adding and editing

`add` is the **only create verb**: it takes `--num` (default `next-id`), `--qualifier`, `--lifecycle`
(default `open`), `--verified`, `--note`, `--what`, `--evidence`, `--artifact`, `--pointer` (default `—`)
and `--date` (default today), allocates the region's next free rank (`max + 10`) when `--rank` is
omitted, and refuses — before the master is written — any record that would introduce a finding.
`record <key>` sets only the named fields of one record; `done <key>` retires one. Both refuse a
change that would introduce a new finding (a rank already used in the region, a bad pointer, a
terminal lifecycle with no `delivered` excerpt).

## The text form: `dump` / `import`, and reviewing the binary master

The master is binary, so none of it is hand-editable. `dump` prints the **canonical JSONL** (one record
per line, sorted by region/rank) — the exact text format the master used before it became a database —
and `import` reads that text back, which is how the one-time migration built the database, how the
fixtures are built, and how to recover. `import` refuses a stream with findings.

To make `git diff` / `git log -p` on the master readable, `setup-git` installs a `diff.sqlite.textconv`
driver pointing at `tools/roadmap/sqlite-textconv` (which runs `dump --db`), and `.gitattributes` routes
`roadmap/items.sqlite` through it. Without the driver git shows "Binary files differ"; it never attempts
a text merge.

## The `L` cell: `L<n>` / `D<n>`

`pointer` addresses the frozen archives by line: `L<n>` = line n of
`docs/history/roadmap-verbatim-2026-09-30.md` (the pre-master open index), `D<n>` = line n
of `docs/history/roadmap-done-verbatim-2026-09-30.md` (the pre-master delivered index), `—` = no archived
line. `check` resolves each pointer **where its archive is present** — the line must exist and must name the
item (its own row, or a number of it in backticks: a line of the archives' decision prose names several
items) — and `show` prints the archive beside the token. A tree without the archives (a slice worktree, the
fixtures) checks the token's shape only.

## Files

| path | role |
|---|---|
| `roadmap/items.sqlite` | the master — the only artifact, tool-only (never hand-edit) |
| `roadmap/migration-report.md` | the frozen one-time seed report (the provenance of the master's records) |
| `tools/roadmap/roadmap` | this CLI (Python 3, stdlib only — `sqlite3` is stdlib) |
| `tools/roadmap/sqlite-textconv` | the git textconv that renders the master as canonical JSONL |
| `tools/roadmap/tests/selftest.sh` | the contract, offline (no docker, no network) |

## Where `check` runs by itself

* `framework/lib/guards.mjs promotion` — a `roadmap:` blocker refuses a promote while the master has a
  finding (`--diagnostics` prints the record count; a tree with no master is not gated, so the guard
  fixtures and slice worktrees are unaffected).

## Exit codes

`0` ok · `1` `check` found something · `2` usage or master unreadable.
