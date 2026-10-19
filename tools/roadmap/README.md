# tools/roadmap — the roadmap item index

One master, one implementation, **one mutation path**. The master is `$RUNTIME_ROOT/roadmap/items.sqlite` - outside git since item 721 (`roadmap --where` prints it) (schema 2):
`items` keyed by the item number (`num INTEGER PRIMARY KEY`) with a `priority` 1..5 attribute, and
`item_deps`, the many-to-many "waits on" relation. The region is derived from the lifecycle and never
stored, so changing a lifecycle can never collide with the order. Every mutation is a single-row upsert.
It is a **tool-only artifact: never hand-edited**; every change goes through the CLI (`add`, `record`,
`done`), which refuses any write that would introduce a `check` finding. The **vocabulary** (record
fields, the `lifecycle` enum, the per-region table columns) is `roadmap vocab`;
[`docs/roadmap-format.md`](../../docs/roadmap-format.md) is the rationale (the pointer scheme, the
legacy-status mapping, the gates).

```bash
tools/roadmap/roadmap list                 # the actionable items (open .. promoting) by priority
tools/roadmap/roadmap list --brief         # the 4 short columns; --fields id,status,L for your own set
tools/roadmap/roadmap list --all           # adds parked + deferred
tools/roadmap/roadmap list --status closed # any lifecycle subset
tools/roadmap/roadmap list --reverse       # bottom-up: the top-ranked rows print last (the Claude Code /roadmap view)
tools/roadmap/roadmap search lfg           # regex over key/id/what/delivered/artifact, ALL regions
tools/roadmap/roadmap ids                  # num, lifecycle, priority - one line each; the cheapest complete index
tools/roadmap/roadmap show 417             # one record by number (a legacy alias like 234-first-half also works)
tools/roadmap/roadmap show 234 --fields what,delivered
tools/roadmap/roadmap add --what "what is left" --qualifier "descriptor" --priority 2 --depends-on 375   # mint an item
tools/roadmap/roadmap done 260 --evidence "…" --artifact "patch 0253"
tools/roadmap/roadmap record 234 --lifecycle reviewing  # edit ONE record's fields
tools/roadmap/roadmap record 234 --priority 1                            # 1 = highest .. 5; ties by number
tools/roadmap/roadmap record 234 --depends-on 12,40 --no-depends-on 7    # waits on #12 and #40, no longer on #7
tools/roadmap/roadmap vplan set 234 --verdict auto --file plan.md   # the live-verification plan (item 611)
tools/roadmap/roadmap verify 234 --auto -m "…"   # verifying -> verified (`--fail`: -> open, attempt recorded)
tools/roadmap/roadmap check                # validate the master
tools/roadmap/roadmap next-id              # the next free item number
tools/roadmap/roadmap stats                # counts per region/lifecycle
tools/roadmap/roadmap vocab                # the closed enums, record fields and table columns, as data
tools/roadmap/roadmap dump                 # the master as canonical JSONL (the pre-migration text)
tools/roadmap/roadmap import file.jsonl    # rebuild the master from canonical JSONL (migration/recovery)
tools/roadmap/roadmap setup-git            # install the git driver that diffs the master as JSONL
```

`--root <dir>` (or `$ROADMAP_ROOT`) selects the repo root; the default is the root resolved from the script. The
flag is accepted before or after the subcommand. The master resolves in one place (item 721): `--db <path>` >
`$ROADMAP_DB` > `<root>/roadmap/items.sqlite` when `--root`/`$ROADMAP_ROOT` was given (the fixtures) >
`$RUNTIME_ROOT/roadmap/items.sqlite` (RUNTIME_ROOT as in `tools/stack/runtime-trees.sh`: the env, else
`dirname(<main checkout>)/wowmidnight-runtime`), so the main checkout and every linked worktree share one file.

**The shared master (item 721).** Nothing commits it. Every write is one `BEGIN IMMEDIATE` transaction (sqlite
locking, 10 s busy timeout) that appends one `item_events` row per changed field - `roadmap log N [--limit K]
[--json]`, newest write first. `roadmap backup` takes an online sqlite backup into
`$RUNTIME_ROOT/roadmap/backups/items-<UTC stamp>.sqlite` and prunes to the newest 48 + the newest of each of the
newest 14 UTC days; `backup --install|--uninstall|--status` drives the hourly `wow-roadmap-backup.timer`
(`tools/roadmap/systemd/`, copied with the main checkout's path). `roadmap restore <stamp> [--dry-run]` backs up
the current master first, refuses while a dispatch runs, and carries the later events over. From a linked
worktree only `dispatch end`, `run add` and `brief set --source handback` may write (exit 2 otherwise);
an explicit fixture master bypasses the gate. `roadmap relocate` was the one-time cutover.

## Reading output: `--fields`, `--brief`, `--width`, `--json`

The tables are the human view; every reading command (`list`, `search`, `ids`, `show`) also takes the
same output controls, so a caller pays only for the columns it reads.

| flag | effect |
|---|---|
| `--fields a,b,c` | project columns; names are the record fields (`id`, `priority`, `status`, `what`, `delivered`, `L`, `depends_on`, `aliases`, …; `#`, `P`, `deps` and `pointer` alias `id`/`priority`/`depends_on`/`L`). `--fields all` = the default set |
| `--brief` | the 4 short columns: `#`, `status`, `what`, `L` — the token-cheap view of the open index |
| `--width N` | cap each cell at N characters (a trailing `…` marks the cut); default 120 for tables, and `0`/`--full` disables the cap |
| `--full` | no cell cap (same as `--width 0`) |
| `--limit N` | keep the first N rows after ranking |

`--json` is always the **compact projection** (`num`, `lifecycle`, `priority`, `depends_on`, `region`;
`list --json --fields all` prints the whole record) — the long prose fields are opt-in so a consumer that
only ranks and filters does not carry them. A bad field name, a negative `--width`/`--limit` and a bad
`search` regex are usage errors (exit 2) that print nothing above the message.

`search <regex>` matches `id`/`aliases`/`qualifier`/`what`/`delivered`/`artifact` case-insensitively across **all**
regions, so a delivered item is findable without dumping the master; its table is the open-index
shape, so a done row's `what is left` cell is `—`. `ids` is one `num`, `lifecycle`, `priority` line per
record (~15 B a row) for callers that need the complete index and nothing else.

## Adding and editing

`add` is the **only create verb**: it takes `--num` (default `next-id`), `--qualifier`, `--lifecycle`
(default `open`), `--priority` (default 3), `--depends-on`, `--note`, `--what`, `--evidence`,
`--artifact`, `--pointer` (default `—`) and `--date` (default today). It refuses, before the master is
written, any record that would introduce a finding. `record <num>` sets only the named fields of one
record, and `done <num>` retires one (and prints the items it left with no open dependency). Both refuse a
change that would introduce a new finding: a dependency on a missing item, on itself or in a cycle, a bad
pointer, or a terminal lifecycle with no `delivered` excerpt. A lifecycle change needs no ordering flag;
`--rank` is refused and the error names `--priority`.

## The text form: `dump` / `import`, and reviewing the binary master

The master is binary, so none of it is hand-editable. `dump` prints the **canonical JSONL** (one record
per line in `vocab`'s field order, sorted by num, so a mutation's diff is that one line), and `import`
reads that text back. That is how the fixtures are built and how to recover. `import` refuses a stream
with findings, or one carrying a schema-1 field (`key`, `id`, `rank`). A schema-1 blob in history still
dumps, in its own legacy JSONL, so `git log -p` across the 2026-10-09 migration stays readable.

Until the item-721 history rewrite, the master's OLD git blobs stay readable: `setup-git` installs a `diff.sqlite.textconv`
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
| `$RUNTIME_ROOT/roadmap/items.sqlite` | the master — the only artifact, tool-only (never hand-edit), outside git |
| `$RUNTIME_ROOT/roadmap/backups/` | the hourly online backups (`roadmap backup`, `restore`) |
| `tools/roadmap/systemd/` | `wow-roadmap-backup.{service,timer}` (`roadmap backup --install`) |
| `docs/history/roadmap-migration-report-2026-10-02.md` | the frozen one-time seed report (the provenance of the master's records) |
| `tools/roadmap/roadmap` | this CLI (Python 3, stdlib only — `sqlite3` is stdlib) |
| `tools/roadmap/sqlite-textconv` | the git textconv that renders the master as canonical JSONL |
| `tools/roadmap/tests/` | pytest unit tests of the CLI module, offline (`uv run --with pytest --with hypothesis python -m pytest -q tools/roadmap/tests`) |

## Where `check` runs by itself

* `framework/lib/guards.mjs promotion` — a `roadmap:` blocker refuses a promote while the master has a
  finding (`--diagnostics` prints the record count; a tree with no master is not gated, so the guard
  fixtures and slice worktrees are unaffected).

## Exit codes

`0` ok · `1` `check` found something · `2` usage or master unreadable.

## Run cost and time (schema 4, item 423)

`item_runs` (one row per run: route, agent, model, wall-clock start/end/duration, calls, tokens, `usd_api`, quota
percent) and `cost_rates` hold the cost facts; the views `item_cost`, `route_cost` and `agent_cost` aggregate them.
Rationale and units: [`docs/roadmap-format.md`](../../docs/roadmap-format.md) (*Schema 3*).

```bash
tools/roadmap/roadmap run add 423 --phase run --route deepseek --model deepseek-flash --agent wow_tooling --started 2026-10-09T10:00:00Z --ended 2026-10-09T10:40:00Z --usd 0.03 --calls 80
tools/roadmap/roadmap run list 423         # the rows (all items without a number)
tools/roadmap/roadmap run status 423       # run count, last acceptance, the run lock (item 722; read-only, --json)
tools/roadmap/roadmap cost 423             # item_cost: runs, seconds per phase, usd_api, quota points, usd_amortized, $/h
tools/roadmap/roadmap cost --by-route      # route_cost per route+phase (add a number for one item)
tools/roadmap/roadmap cost --by-agent      # agent_cost per agent+model+phase
tools/roadmap/roadmap rate list            # pro_usd_per_month, weeks_per_month
tools/roadmap/roadmap rate set pro_usd_per_month 100
tools/roadmap/roadmap backfill-runs        # dry run: rows from `pro …` segments and pi sessions; --apply writes
tools/roadmap/roadmap migrate              # schema 2-7 -> 8 (any write does this itself)
```

## Briefs (schema 6, item 572)

`item_briefs` holds the versioned task text a delegated run reads. `roadmap brief set N --file F|-
[--source S]` saves a new rev, `show N [--rev R] [--json]`, `edit N` ($EDITOR), `log N`, and
`check N [--file F]` - the hard gate (exit 1) for `## Goal`, `## Files`, `## Acceptance` (a command and
"expected") and `## Do not touch`; warnings for no `## Source map` / `## Prior evidence`.
`tools/delegate/delegate --route claude --item N <agent>` runs the gate, then a background `claude -p`
that reads the brief and writes a hand-back rev (`--source handback`).

## Dispatch (schema 8, item 574)

`item_dispatch` is the fire-and-forget state beside the lifecycle (`docs/roadmap-format.md`). The commands:
`dispatch ready N --agent {wow_tooling,wow_slice} --model M` (needs a passing brief), `dispatch status [N] [--json|--line]`,
`dispatch launch N [--force]` (what the human's `/dispatch N` runs; detached, returns at once), `dispatch end N --exit CODE
[--error T]` (called by `delegate`), `dispatch clear N`, `dispatch prompt-context` (the UserPromptSubmit hook line).
Each transition also moves the lifecycle (item 602); `--fields …,dispatch` prints the row's state.
`transit begin|end|status` (`item_transit`) holds integrating/promoting for `tools/framework/framework … --item N`. Test overrides: `WOW_DISPATCH_DELEGATE`, `WOW_USAGE_CMD`, `WOW_NOTIFY_CMD`, `WOW_STATE_DIR`.

every `record` mirrors an open `usage mark` into the item's `run` + `orchestration` rows;
`delegate --item N` writes the pi run. A repeated source rewrites its row, so both are idempotent.
