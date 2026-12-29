# tools/roadmap — the roadmap item index

One master, one implementation, **one mutation path**. The master is `$RUNTIME_ROOT/roadmap/items.sqlite` - outside git (`roadmap --where` prints it):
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
tools/roadmap/roadmap handoff 234 --slice i234a   # a fresh wow_slice prompt for a send-back: Done-when, latest notes, branch + commits, evidence README Next, stage files, an empty ## Task (reads only)
tools/roadmap/roadmap add --what "what is left" --qualifier "descriptor" --priority 2 --depends-on 375   # mint an item
tools/roadmap/roadmap done 260 --evidence "…" --artifact "<what shipped>"
tools/roadmap/roadmap record 234 --lifecycle in-progress  # edit ONE record's fields
tools/roadmap/roadmap record 234 --note "decided: X"                     # APPENDS a note (never replaces); `--note-by human|session|queue`
tools/roadmap/roadmap record 234 --supersede-note 12,15 [--note "…"]     # retire those note ids (kept, shown as superseded)
tools/roadmap/roadmap record 234 --clear-note                            # retire every active note (none is deleted)
tools/roadmap/roadmap record 234 --priority 1                            # 1 = highest .. 5; ties by number
tools/roadmap/roadmap record 234 --depends-on 12,40 --no-depends-on 7    # waits on 12 and 40, not on 7
tools/roadmap/roadmap vplan set 234 --verdict auto --file plan.md   # the live-verification plan; warns (stderr) when an `observe db` SELECT fails EXPLAIN on live
tools/roadmap/roadmap vplan check 234 [--file plan.md --verdict auto] [--no-dry-run]   # format gate; also EXPLAINs the plan's `observe <t> db` SELECTs on live
tools/roadmap/roadmap verify 234 --auto -m "…"   # verifying -> verified (`--fail`: -> auto-verify-failed, attempt recorded)
tools/roadmap/roadmap check                # validate the master
tools/roadmap/roadmap next-id              # the next free item number
tools/roadmap/roadmap stats                # counts per region/lifecycle
tools/roadmap/roadmap vocab                # the closed enums, record fields and table columns, as data
tools/roadmap/roadmap dump                 # the master as canonical JSONL
tools/roadmap/roadmap import file.jsonl    # rebuild the master from canonical JSONL (migration/recovery)
```

`--root <dir>` (or `$ROADMAP_ROOT`) selects the repo root; the default is the root resolved from the script. The
flag is accepted before or after the subcommand. The master resolves in one place: `--db <path>` >
`$ROADMAP_DB` > `<root>/roadmap/items.sqlite` when `--root`/`$ROADMAP_ROOT` was given (the fixtures) >
`$RUNTIME_ROOT/roadmap/items.sqlite` (RUNTIME_ROOT as in `tools/stack/runtime-trees.sh`: the env, else
`dirname(<main checkout>)/wowmidnight-runtime`), so the main checkout and every linked worktree share one file.

**The shared master.** Nothing commits it. Every write is one `BEGIN IMMEDIATE` transaction (sqlite
locking, 10 s busy timeout) that appends one `item_events` row per changed field - `roadmap log N [--limit K]
[--json]`, newest write first. `roadmap backup` takes an online sqlite backup into
`$RUNTIME_ROOT/roadmap/backups/items-<UTC stamp>.sqlite` and prunes to the newest 48 + the newest of each of the
newest 14 UTC days; `backup --install|--uninstall|--status` drives the hourly `wow-roadmap-backup.timer`
(`tools/roadmap/systemd/`, copied with the main checkout's path). `roadmap restore <stamp> [--dry-run]` backs up
the current master first and carries the later events over. From a linked
worktree only `run add` and `run acceptance` may write (exit 2 otherwise);
an explicit fixture master bypasses the gate.

## Item notes

An item's notes are an append-only history in `item_notes` (`id`, `num`, `at` UTC, `session`, `author`
`human|session|queue`, `text`, `superseded_by`). `record N --note TEXT` (also `add --note`, `done --note`) appends one
entry; the author is `--note-by`, else `session` when `$ROADMAP_SESSION`/`$CLAUDE_CODE_SESSION_ID` names a session, else
`human`. An append equal to the newest active entry by the same author is a no-op, so a repeated queue status line
adds nothing. `--supersede-note ID[,ID]` retires entries (`superseded_by` = the new entry's id when `--note` is given in
the same call, else 0) and `--clear-note` retires every active entry; nothing is deleted. `show N` prints every entry,
oldest first, as `#id YYYY-MM-DD HH:MM author[ session]: text` with `(superseded by #k)` / `(retired)` on a retired one;
`--json` carries `notes` (a list of `{id, at, session, author, text, superseded_by}`) and `note`, the newest active
entry's text (what `--fields note` and the `list` column print). `dump` writes `{"kind":"note",...}` lines after the
items and `import` reads them (an older dump whose item lines carry `note` becomes one entry each); `check` flags a note
whose item or retiring entry is missing; `log N` records each append and retirement. `tools/queue/drain` writes its
status lines with `--note-by queue`. `items.note` remains as an unused blank column.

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
with findings, one with an unknown field, and a target master of another schema version.

## The `L` cell: `L<n>` / `D<n>`

`pointer` is `L<n>` / `D<n>` (a line of an archived open / delivered index) or `—` (no archived line). `check`
validates the token's shape; it resolves the line only where the archive file is present.

## Files

| path | role |
|---|---|
| `$RUNTIME_ROOT/roadmap/items.sqlite` | the master — the only artifact, tool-only (never hand-edit), outside git |
| `$RUNTIME_ROOT/roadmap/backups/` | the hourly online backups (`roadmap backup`, `restore`) |
| `tools/roadmap/systemd/` | `wow-roadmap-backup.{service,timer}` (`roadmap backup --install`) |
| `tools/roadmap/roadmap` | this CLI: a link to the built program, `/home/accoleon/wowmidnight-runtime/bin/roadmap` |
| `tools/roadmap/src/` | its Rust source; `schema.sql` is the whole schema |
| `tools/roadmap/tests/cli.rs` | the tests: one process per call on a master of their own |
| `tools/roadmap/build.sh` | builds and installs the program; `--test` runs the tests |

## Building

`tools/roadmap/build.sh` builds with the Rust version it names (through mise) and replaces the installed program in one
rename, so every checkout uses the new one at once. The post-merge hook runs it in the main checkout when a merge changes
`tools/roadmap/`; run it by hand on a fresh clone or after a commit made directly on main. `./check.sh --staged` runs the
tests when a commit touches `tools/roadmap/`; the full `./check.sh` does not. A checkout elsewhere points the link at its
own `$RUNTIME_ROOT/bin/roadmap`.

A changed table is a change to `schema.sql`, `SCHEMA_VERSION` and an upgrade step for the existing master: the program
refuses a master of any other version. The verification plan's steps are parsed by `tools/lib/vplan_steps.py` (Python,
shared with the queue drainer), which `vplan set`, `vplan check` and `queue add` call.

## Where `check` runs by itself

* `framework/lib/guards.mjs promotion` — a `roadmap:` blocker refuses a promote while the master has a
  finding (`--diagnostics` prints the record count; a tree with no master is not gated, so the guard
  fixtures and slice worktrees are unaffected).

## Exit codes

`0` ok · `1` `check` found something · `2` usage or master unreadable.

## Run cost and time

`item_runs` (one row per run: route, agent, model, wall-clock start/end/duration, calls, tokens, `usd_api`, quota
percent history) hold the cost facts; the views `item_cost`, `route_cost` and `agent_cost` aggregate time and `usd_api`.
`pro_*_pct`, the `cost_rates` table and the `deepseek` route are history: nothing writes them.
Rationale and units: [`docs/roadmap-format.md`](../../docs/roadmap-format.md) (*Run cost and time*).

```bash
tools/roadmap/roadmap run add 423 --phase run --route sonnet --model claude-sonnet-5-5 --agent wow_tooling --started <utc-ts> --ended <utc-ts> --usd 0.03 --calls 80
tools/roadmap/roadmap run list 423         # the rows (all items without a number)
tools/roadmap/roadmap run acceptance 423 pass --source manual   # append the run's acceptance (pass|fail|not-run)
tools/roadmap/roadmap run status 423       # run count + the newest acceptance row (read-only, --json)
tools/roadmap/roadmap cost 423             # item_cost: runs, seconds per phase, usd_api, $/h
tools/roadmap/roadmap cost --by-route      # route_cost per route+phase (add a number for one item)
tools/roadmap/roadmap cost --by-agent      # agent_cost per agent+model+phase
```

## Claims, acceptance, transit

The session that claims an item scopes, runs (in-session Agent-tool calls), reviews and lands it; nothing is
dispatched and nothing is stored as a brief. `prompt-context` is the UserPromptSubmit hook: stdin JSON
`{"prompt": …}`, one `[roadmap] item N: lifecycle …` line when the prompt names exactly one open item, and a prompt
saying `work on N` claims an `open` item (`open -> in-progress`); a held item prints the `held` notice. A `work on N`
prompt on an item it claims or that is `in-progress` prints hook JSON instead: that line as `additionalContext` plus
`sessionTitle` `Item N: <what>` (at most 60 characters), which names the session and its agent-view row.
`run acceptance N pass|fail|not-run [--source S]` appends an `item_acceptance` row (the SubagentStop hook calls it);
`run status N [--json]` is `{runs, last_acceptance}` (the newest row, or `null`). `item_briefs` and `item_dispatch`
are history tables no verb writes; `dump` still prints them.
`transit begin|end|status` (`item_transit`) holds integrating/promoting for `tools/framework/framework … --item N`. Test overrides: `WOW_USAGE_CMD`, `WOW_STATE_DIR`, `WOW_REFRESH_CMD`.

every `record` mirrors an open `usage mark` into the item's rows: one `run` row per main segment (route `main`, `usd_api` =
the segment's status-line $ delta) and one `run` row per subagent transcript naming the item (source `agent:<id>`,
tokens, times and tool calls, no `$`). A repeated source rewrites its row, so it is idempotent.

## Merge queue and live configuration

`roadmap queue add N [--kind slice|repo] [--sha S] [--conf-branch [BRANCH]] [--conf-sha S]` approves a reviewed head and
hands it to the queue daemon (`tools/queue/drain`), which lands it. `--conf-branch` rides a slice head: a root-repository
branch (default `work/i<N>`; `--tool-branch` is the same option) whose diff against main touches only `configs/` and
`tools/boss-event-compiler/` is recorded with its tip
(`item_queue.conf_branch`, `conf_sha`) and lands with the slice head as one landing. The add refuses a branch that is
missing, whose tip is not `--conf-sha`, that changes nothing, or whose diff leaves those two paths; a head that changes more
than them is its own `--kind repo` row.

The drainer merges every companion branch into main just before the batch's promote, so the promote's restart reads
it; a failed promote or live watch reverts those merges on main with a `git revert -m 1` commit and re-stands the
servers. A held schema batch keeps the conf merged with the binary. A `repo` head whose diff touches `configs/` is
merged, the servers restart, the live watch runs, and a failed watch reverts the merge, restarts again and fails the head;
a repo head that leaves `configs/` alone lands without a restart. The queue table is operational state: `dump` and
`import` leave it alone.
