# The roadmap format — the contract's rationale

One master, one implementation. An item is a **record** with closed fields, and every table the repo
shows is printed from those records by `tools/roadmap/roadmap`.

**The vocabulary is data, not prose.** `roadmap vocab` prints the closed `lifecycle` set, the
record fields and the five-cell column sets per region; `roadmap vocab --json` is the same document, and the
CLI prints it as `tools/roadmap/roadmap vocab`. The **command surface** (flags, output controls, exit codes)
is `tools/roadmap/README.md` and `roadmap --help`. This file keeps what neither carries: the pointer scheme,
the legacy-status mapping, and the gates.

| surface | what it is |
|---|---|
| `$RUNTIME_ROOT/roadmap/items.sqlite` | **the master** — a tool-only SQLite database (`items` keyed by `num`, `item_deps`) outside git (item 721; `roadmap --where`, the event log `roadmap log N`, hourly backups); the only artifact, and never hand-edited |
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
address it (`show 234-first-half`); `priority` orders the open and deferred regions (see "The item tables"); `depends_on` lists the items it waits on; `note` is a short provenance line `show` prints (not the status cell);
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

## `lifecycle` — the closed set, and the legacy mapping

`roadmap vocab` prints the enums. A legacy **status cell** is a lifecycle's source, and prose in the row's
text is not: the pre-master delivered index listed some rows whose outcome word says they are *not*
completions, and the seed maps those spellings to the lifecycle they name (`no-go` → `closed`,
`recorded gap` → `gap`, `read half` → `partial` (open since schema 9), `refuted` → `closed`) and keeps it, so the row leaves the
done index for the region its lifecycle names. The index's own header forbids the alternative (reading such
a row as a completion); the seed's report records every move.

**The work stages are lifecycles** (item 602, user 2026-10-16: several Claude sessions coordinate through the
roadmap, so it shows what is in flight and nobody stomps on it). The tools move an item; any session may:

| lifecycle | set by | means |
|---|---|---|
| `open` | `add`; `dispatch clear` / a new brief rev on an un-launched ready item | nobody is on it |
| `in-progress` | the prompt hook on `work on N` (from `open`) | a session is building it by hand |
| `ready-for-dispatch` | `dispatch ready N` (passing brief) | the user can `/dispatch N` |
| `running` | `dispatch launch` | a background run owns the item and its worktree |
| `ready-for-review` | `dispatch end` (ok **or** failed), or a read finding the run's pid gone | the run handed back |
| `reviewing` | the prompt hook on `work on N` (from `ready-for-review`) | a session is reviewing the hand-back |
| `integrating` | `framework integration integrate --item N` while it runs | held by that process (`item_transit`) |
| `integrated` | the same command, on success | on the `bots` branch, not live |
| `promoting` | `framework promotion promote --item N` while it runs | held by that process |
| `delivered` | the same command, on success; `done`/`record` for work that is not promoted | deployed to live |
| `verifying` | instead of `delivered`, by any of those, when the item's latest plan is `auto` (item 611) | the main session runs the plan |
| `waiting` | the master itself (schema 14, item 729): a `verifying` item with an unsettled dependency, and back to `verifying` when the last one settles | its plan cannot run yet; nothing to do on it |

A stage that does not apply is skipped (a tooling item goes `open → in-progress → delivered` with
`record --lifecycle delivered` at the merge). `record --lifecycle` sets any value by hand except `waiting`, which
only the master's triggers set (`record`/`add` refuse it). A failed or killed
integrate/promote puts its items back where they were: `transit end --fail`, or - the process died - the next
`list` / `transit status` / `transit begin` finds the pid gone and reverts it (`check` reports it meanwhile).
`partial` and `blocked` are gone (schema 9 folded them into `open`): a blocked item is an `item_deps` row.

Regions are derived, never stored: `deferred → deferred`, the work stages, `parked`, `delivered`, `verifying` and `waiting → open`,
`verified|closed|gap → done`. `parked` is a stop the user called, kept visible; `deferred` is tracked
as deliberately-not-work (negative controls, by-design absences).

`delivered` means deployed to live and awaiting the user's QA: it stays in the open region (and on the default
`list`) and does **not** satisfy a dependency (user 2026-10-16: "verification cannot happen until delivery").
`verified` (user 2026-10-13) is the end state after it - the delivered item confirmed working. A dependency is
met only by `verified|closed|gap`; an item that will never be confirmed leaves the list on purpose, through
`closed` or `gap`, never by staying `delivered`. There
is no separate `verified` field (item 488 dropped the column; schema 5 turned every delivered+`yes` row into
lifecycle `verified`). The legacy `FIXED AND VERIFIED` maps to `verified`; `PENDING-HUNK EXERCISED` and
`ACCEPTANCE CAVEAT` stay `delivered`. Set it with `roadmap verify N… [--force] [-m note]` (item 606:
delivered only unless `--force`, all or nothing, stamps `verified DATE (user)`, one commit, no usage segment, drops
an open usage mark; the human's form is `/roadmap verify N… [-- note]`), or `record N --lifecycle verified`.

`verifying` (item 611, user 2026-10-16) is `delivered` for an item whose **live-verification plan** says `auto`:
deployed, and an agent can confirm it alone. Every route into delivered (`transit end --ok` from `promoting`,
`done`, `record --lifecycle delivered`, and `vplan set` on an already-delivered item) checks the latest plan: `auto` lands in
`verifying`, printing the run line; `human` stays `delivered`; no plan lands in `verified` (nothing to check); the status line shows `verify:N`. The main session ("Promote
prints, main runs") runs `vplan show N` - after the post-promote live watch - and records it: `verify N --auto -m
"<evidence>"` → `verified`, stamped `verified DATE (auto): …`; `verify N --auto --fail -m "<what failed>"` →
`open`, stamped `verify failed DATE (auto): …` ("Back to open, no retry"; a fail keeps the usage mark, the item is
rework). A `human` plan, or no plan, leaves the item `delivered` for the user. `verifying` is open-region and on
the default `list`, and like `delivered` it does not satisfy a dependency.

## The item tables (fixed)

`roadmap vocab` prints the five headers of each region; the printer gives every row exactly five cells (a
`|` in stored text is escaped, so a printed row can never break the table), `status` = the `lifecycle` word
alone (item 602: no note, no dependency); `list`'s `waits on` column names each dependency not yet in a terminal
lifecycle; empty `delivered` / `artifact` / `pointer` print as `—`. `roadmap list` adds a `P` (priority)
column and orders by one query (`LIST_ORDER_SQL`, item 729): region; in the open and deferred regions `waiting` rows
last (read reversed, above all the work), then **chain priority** (the best priority of the item and of every item
that waits on it, directly or not), then **depth** (the longest waits-on path below it), then num; the done region is
by num. Only a dependency in the same region orders anything. So a row always lists after what it waits on - except a
waiter of a `waiting` item, which lists before it - and a P1 umbrella pulls its whole chain ahead of ready P5 work.

`item_deps` is a DAG, kept by the database: a trigger refuses any edge that would close a cycle, whoever writes it
(`check` still reports a cycle in an imported stream before it reaches the database).

## Reading and mutating

`list`/`search`/`ids`/`show` and their output controls (`--fields`, `--brief`, `--width`/`--full`,
`--limit`, `--json` compact projection) are the README's. The mutations carry rules worth stating:
`add` is the **only** create verb (it allocates `num` from `next-id`, defaults `priority` to 3,
`pointer` to `—` and `date` to today; `--depends-on 12,40` sets its dependencies); `done` requires `--evidence` (a verbatim excerpt)
and a date and removes the row from the open index in the same operation — there is no tombstone and no
second place to forget, and it prints the items it left with no open dependency; `record` changes only
the named fields (`--priority`, `--depends-on` adds, `--no-depends-on` removes). At a landing, `record`
appends the evidence and artifacts, moves the lifecycle to the stage the work reached (`delivered` once it
is merged/live), and rewrites `--what` - the item's current goal and next step - from what is true now,
re-checked against the record (a baseline or plan the record marks invalid is not carried), never copied
forward unread. A lifecycle change never
needs an ordering flag. `--rank` is refused and the error names `--priority`. All three refuse **before** the master
is written if the change would introduce new `check` findings. Nothing is committed: the master is not in git
(item 721, `$RUNTIME_ROOT/roadmap/items.sqlite`, `roadmap --where`); every write logs one `item_events` row
per changed field (`roadmap log N`), the hourly `roadmap backup` timer keeps 48 hourly + 14 daily copies
(`roadmap restore <stamp>`), and a linked worktree may write only `dispatch end`, `run add` and
`brief set --source handback`.

## Checking

`roadmap check` exits `1` on findings, `0` otherwise (`2` usage / master unreadable). Findings: a
`lifecycle` outside the closed set, or a `priority` outside 1..5; a duplicate `num`; an
alias that is another item's number or another item's alias; a dependency on a missing item, on itself,
or in a cycle; a `pointer` not shaped `L<n>` / `D<n>` / `—`, one its archive cannot resolve, or a newline inside
a field; a terminal record with no `delivered` excerpt, or a bad `date`; an open-side record with no
`what`. Warnings (non-fatal) name terminal records with no `date` — most imported legacy rows have none.

`check --json` prints the one document every other consumer reads (`ok`, `records`, `findings`,
`warnings`). One gate runs it against the same document: **`framework/lib/guards.mjs promotion`** (a
`roadmap:` blocker refuses a promote; an unparseable document *while the master and the tool are present*
fails closed — a gate that did not run must not look like one that passed; a tree whose tool
resolves no master is not gated, so the fixtures and slice worktrees are unaffected). The pre-commit
hook `.omp/hooks/pre/roadmap-drift.ts` was removed with the generated regions on 2026-10-04.

## Schema 3 — run cost and time (item 423, 2026-10-09)

User decisions (verbatim): Schema = "item_runs table"; Unit = "Both, via a rates table"; Time = "Wall clock
per phase"; Backfill = "Parse what exists". Nothing about runs lives on `items`: a run is its own fact, so
cost and time are two groups of columns of the same row.

**`item_runs`** — one row per stretch of work on an item: `num` (FK, cascade), `phase` (`run` = the delegated
work, `orchestration` = what the main session spends after it: review, integrate, promote, records), `route`
(`deepseek|sonnet|haiku|opus|main|other`, the billing class), `model` (the resolved id: `claude-haiku-5-5`,
`deepseek-flash`, …; for a Claude run it is what was *asked for*, often an alias), `model_id` (schema 7: the exact
id that did the most output, e.g. `claude-sonnet-5-5`), `agent` (schema 4, user 2026-10-09: who ran it - `wow_tooling`, `wow_slice`, `main`,
`Explore`, `fork`, …; free text, `''` on rows from before it), `started_at` / `ended_at` (ISO-8601 UTC, `ended_at` NULL =
still open), `duration_s` (wall clock; `check` requires it to agree with the timestamps within a second),
`tool_calls`, `tokens` (input + output), `cache_read` / `cache_create` (schema 7: the cache input tokens, kept
apart so `tokens` means the same on old rows), `usd_api`, `pro_5h_pct`, `pro_wk_pct`, `denials` (schema 7: tool
calls the run was refused - `result.permission_denials` of a `--route claude` run), `source`, `note`. `source` says where the row came
from — `mark:<start>` (a `usage mark`, written by every `record`), `delegate:<log>` (written by
`delegate --item N`), `backfill:<file|segment>` or `manual` — and a repeated non-manual source for the same
`(num, phase)` **rewrites its row in place**, which is what keeps `record`, `delegate` and
`backfill-runs --apply` idempotent.

**Units.** `usd_api` is *real* dollars for a `deepseek` row (pi's own `cost.total`) and the
**API-equivalent** dollars for a Claude row (the delta of the status line's `cost.total_cost_usd`; that figure
is per Claude Code *session*, so `usage` subtracts only within one `session_id` and otherwise stores NULL with
the note `session changed`). `pro_5h_pct` / `pro_wk_pct` are **quota percentage points** of the Pro windows
(NULL when a window reset in between). Dollars of Pro quota are derived, never stored: **`cost_rates`**
(`pro_usd_per_month` = 20, `weeks_per_month` = 4.345; edit with `roadmap rate set <key> <value>`) turn the
weekly percent into `usd_amortized = pro_wk_pct / 100 * pro_usd_per_month / weeks_per_month`; a deepseek row
contributes its real `usd_api` to the amortized figure, since that money was actually spent.

**Views.** `item_cost` (per item: `runs`, `run_s`, `orch_s`, `total_s`, `usd_api`, `pro_5h_pct`, `pro_wk_pct`,
`usd_amortized`, `usd_api_per_hour` = `usd_api / (total_s / 3600)`, NULL when no duration) and `route_cost`
(the same aggregates per `route` and `phase`, for steering), `agent_cost` (per `agent`, `model`, `phase`) and
`model_cost` (schema 7: tokens per exact `model_id`, `agent`, `phase` from `item_run_models`).
`roadmap cost [<num>] [--by-route|--by-agent|--by-model]` prints them,
`roadmap show <num>` ends with a one-line summary when the item has runs.

**The metric is cost *and* time**: dollars per hour of wall clock (`usd_api_per_hour`) next to quota points per
phase, so "cheap but slow" and "fast but burns the week" are both visible.

**Text form.** `dump` appends the runs and any edited rates *after* the item lines as
`{"kind": "run", …}` (sorted by num, started_at, phase, source; `id` is not dumped) and
`{"kind": "rate", "key", "value", "note"}` lines. Item lines keep their shape and a default rate is not a dump
line (import seeds it), so a mutation's textconv diff is still its own line. `import` reads them back and
refuses a run on a missing item, a bad closed value or an inconsistent duration.

**`item_briefs`** (schema 6, item 572) — the versioned task text a delegated run reads: `num` (FK), `rev`
(1..n per item, a `set` is max+1), `body` (markdown), `created_at`, `source` (`main` | `handback` | …);
primary key `(num, rev)`. `dump` emits `{"kind":"brief",…}` lines after the rates, `import` reads them back,
`check` refuses a brief on a missing item or a rev gap. `roadmap brief show|set|edit|log <num>`;
`delegate --route claude --item N` refuses an item with no brief.

**`item_run_models`** (schema 7, item 572; user 2026-10-16: "having a model-version number of what the
delegate ran would definitely help with analyzing usage values") — the per-model split of one run: `run_id` (FK
to `item_runs.id`, cascade), `model_id`, `input_tokens`, `output_tokens`, `cache_read`, `cache_create`, `usd_api`
(API-equivalent; only a `claude -p` stream reports it); primary key `(run_id, model_id)`. Sources: a `--route claude`
run's `result.modelUsage` (exact, incl. side models such as Haiku); a mark row's transcripts (`usage delta --json`:
a main phase = its session's own transcript in the window, sidechain entries excluded; an Agent-tool run = every
`subagents/*.jsonl` whose first prompt names the item). **Subagent transcripts write `output_tokens` at stream
start** (no `stop_reason`), so a split from them is a lower bound on output - the row's note says how many
messages; input and cache counts are exact. `dump` carries the split as a `models` list on the run line (most
output first; `id` is never dumped). `roadmap run add --model-id/--cache-read/--cache-create/--denials/--models
<json>` writes them; `roadmap run backfill-models [<num>] [--dry-run]` fills rows that have no split from the
transcripts still on disk (idempotent; 2026-10-16: 158 of 173 Claude rows matched).

**`item_dispatch`** (schema 8, item 574) — the CURRENT dispatch state of an item, one row per item beside (never
inside) the lifecycle: `num` (PK, FK), `state` (`ready` | `running` | `review` | `failed`), `brief_rev` (the rev it
was readied at), `agent` (`wow_tooling` | `wow_slice`), `model`, `pid` / `pid_start` (field 22 of `/proc/<pid>/stat`),
`log`, `worktree`, `ready_at` / `started_at` / `ended_at` (UTC), `exit_code`, `error`, `usage_reading` (the
`usage now` line at ready time). Transitions: `dispatch ready N --agent A --model M` (non-terminal item with a brief,
no dependency still open - item 595; from `failed` only after a new non-`handback` brief rev) -> `ready`; **run gate (item 722)**: `roadmap run status N [--json]` prints `runs` (the item's `delegate:` run rows + unpaired `wow_*` `mark:` rows), `last_acceptance` (the newest `handback` rev's `acceptance: pass|fail|not-run` line; missing = `not-run`), `nonpass_since_reset` and `locked`. Each run pairs with the first `handback` rev saved at or after its start; no rev or no `acceptance: pass` = non-pass. The count resets at a pass or at a brief rev whose `## Root cause` section is new or changed; `nonpass_since_reset >= 2` locks. `dispatch ready` with `runs >= 1` needs a `## Prior run` section citing a hand-back rev's timestamp (`YYYY-MM-DDTHH:MM`), and a locked item is refused (`item N locked: K non-pass runs since …`) until a new `## Root cause` (what failed, the evidence line, why the next run differs) is written; `dispatch ready --force` skips only the lock (never `## Prior run`) and is the user's, via `! <command>` (the hook refuses it from the model). `dispatch launch --force` stays the quota gate only. delegate kills a run idle for 10 min (`--idle-min`) and appends a `## Run timeline` to the hand-back. a `brief set|edit` on a `ready`
item deletes the row; `dispatch launch N [--force]` (the human's `/dispatch N`; refused unless `ready` at the
current rev, with 3 rows already `running`, while a `depends_on` item is not
terminal (`waits on #N (open)`; `--force` does not lift it, item 595), or when `usage route --json` says `deepseek` and not `--force`) ->
`running` with a detached `delegate --route claude` (launch re-runs `ready`'s brief and vplan gates first and refuses with their findings, item 673; delegate's early refusals call `dispatch end --exit 2 --error <reason>`; a pid-gone row appends the last line of its log; a linked worktree's snapshot copy is never reconciled and never pops) (wow_tooling in `.claude/worktrees/i<N>` on `tooling/i<N>`);
`delegate` calls `dispatch end N --exit CODE` when the run ends -> `review` (0) | `failed`, with a `notify-send`
popup; every read (`dispatch status`, `launch`, `list`, `prompt-context`) turns a `running` row whose pid is gone
into `failed` (`run process gone (pid N)`; a read that cannot write shows `failed?`); `dispatch clear N` drops the
row after the review is integrated and recorded. `dispatch status --line` is the status-line form
(`run:574 review:575 failed:580`); `dispatch prompt-context` is the UserPromptSubmit hook line. `dump` emits
`{"kind":"dispatch",…}` lines after the briefs. Since schema 9 each transition also moves the item's lifecycle
(ready -> `ready-for-dispatch`, launch -> `running`, review|failed -> `ready-for-review`), so `list` shows the
stage in the status cell; `--fields …,dispatch` still prints the row's own state.

**`item_transit`** (schema 9, item 602) — the items an integrate/promote holds: `num` (PK), `lifecycle`
(`integrating` | `promoting`), `prev` (restored on failure), `pid` / `pid_start`, `started_at`. `roadmap transit
begin N[,M] --to integrating|promoting --pid P` refuses an item another live process holds (the collision guard);
`transit end N[,M] --ok [--evidence T]` moves them on (`integrated` / `delivered`, appending
`<lifecycle> <UTC stamp> (<T>)` to `delivered`; delivered also sets `date`); `--fail` restores `prev`.
`tools/framework/framework` calls both around `integrate` / `promote`, which require `--item N[,M]` (`--item none`
lands without touching the roadmap). `transit status` lists the rows. The table is not dumped (transient).

**`item_queue`** (schema 13, item 720) — the local merge queue: `id` (queue order), `num`, `kind` (`slice` = a branch of
the framework clone, `tooling` = a `.claude/worktrees` branch), `branch`, `sha` (the approved tip), `approved_by`
(`auto` | `main`), `approved_at`, `state`, `batch_id`, `prev_sha` (bots before the batch, the rollback target), `log`
(path), `updated_at`, `note`. States: `queued` -> `landing` (a drain took it) -> `landed` | `failed`; `dropped` =
withdrawn. Operational state: no foreign key, kept by `import`, not dumped. Verbs: `roadmap queue add N [--sha S]
[--kind K] [--branch B] [--auto]` (the **mechanical approval gate**, exit 2 + one line on refusal: the user's review
decides, so the run's `acceptance:` line and `run status` are not gates (user 2026-10-20, item 744); the branch exists and its tip is `--sha`/the current tip,
the item is past review (not `ready-for-dispatch`/`running`/`ready-for-review` - user 2026-10-18: a dispatched run
is reviewed before it can land), a slice head passes the integration guards (`framework/lib/guards.mjs integration --targets --branches slice/iN`, what
`work integrate` runs - item 736), and for `--auto` the latest vplan verdict is `auto`; the gate and the insert run in
the queue daemon, `tools/queue/drain serve`, which `add` starts when none is listening, so a refusal is the CLI's exit 2),
`queue status
[--all] [--json]` (+ the daemon's state), `queue log N`, `queue drop N`, and `queue set N ...` (the drainer's writer). `dispatch end`
never enqueues: the reviewing session's `queue add` records the user's approval (an `Approve…` answer to an AskUserQuestion naming the item, item 664). `tools/queue/drain` lands the queue (`docs/operations.md`).

**`item_verify_plans`** (schema 11, item 611; user 2026-10-16: "Own table", "Versioned + results table") — the
live-verification plan: `num`, `rev` (max+1, PK with num), `verdict` (`auto` | `human`), `body` (markdown: the
steps, each command, its expected output), `created_at`, `source`. Optional: an item gets one only when its
change does something on live; one without a plan lands straight to `verified`. Written in the grilling with
`vplan set N --verdict V --file F` after the user confirms the whole plan; `vplan check` is the format rule (an
"expected" always; `auto` also needs numbered `1.` steps - the queue drainer's split - each with a command, fenced
or backticked); `dispatch ready` refuses a plan that fails it. `vplan show [--rev R]`, `vplan log` (revs + attempts).
The dispatched run's fixed prompt names `vplan show N`, so the slice proves the same expected output.
**`item_verify_runs`** — one row per attempt: `num`, `at`, `result` (`pass` | `fail`), `runner` (`auto` |
`user`), `plan_rev`, `evidence`; written by every `verify`. Both dump as `{"kind":"vplan",…}` / `{"kind":"vrun",…}`.

**Migration.** A schema-2..10 master still reads (`list`, `check`, `dump`…); its first *write* (or `roadmap
migrate`) upgrades it in place — 2: the new tables, the seeded rates and the views; 3: the `agent` column
(rows with route `main` get agent `main`) and the `agent_cost` view; 4: `items` rebuilt without `verified`;
5: the `item_briefs` table; 6: the `model_id`/`cache_read`/`cache_create`/`denials` columns, `item_run_models` and
`model_cost`; 7: the `item_dispatch` table; 8: `items` rebuilt with the schema-9 lifecycle set (`partial`/`blocked`
-> `open`, or the dispatch row's stage: ready -> `ready-for-dispatch`, running -> `running`, review|failed ->
`ready-for-review`) and the `item_transit` table; 9: the `records` view puts delivered in the open region; 10: `items`
rebuilt with `verifying` in the lifecycle CHECK, and the `item_verify_plans`/`item_verify_runs` tables; 12: `item_events`;
13: `item_queue` (below); 14: `items` rebuilt with `waiting` in the lifecycle CHECK, and the item triggers (the DAG
guard, and `waiting` re-derived on every lifecycle/dependency change). Nothing else.

**Capture.** `usage mark <id> start [--route R] [--model M] [--agent A] [--if-absent]` records who runs it, and
is automatic for every delegated run: `delegate --item N` and the PreToolUse hook on an Agent call naming
`item N`/`#N` open it with `--if-absent` (an open mark is kept), and the hook refuses a `delegate` without
`--item` or a `wow_*` Agent call without an item. Main-session-only work: a `main` mark
holds segments - the UserPromptSubmit hook opens/resumes one when a prompt names exactly one open item and
closes the session's other open segments, SessionEnd closes the session's, and `record` with no
mark opens one at the transcript's first prompt naming the item (priced from `usage-history.jsonl`, which
the status line appends); each segment is a `run` row, route/agent `main`, source `mark:<start>#<i>`; `record` mirrors the
mark's `pro …` segment into a `run` row (mark → handback) and an `orchestration` row (handback → now, route
`main`, agent `main`, the status line's model); with no handback yet there is one open `run` row. A deepseek mark's `usd_api`
is left to the `delegate` row (the status line's cost is the orchestrator's, not the run's); when that cost grew by
$0.01 or more during the run, the row's note says `main session overlapped ($X api-equiv); quota % includes it`
(user 2026-10-09: note it, do not split it). One deepseek run has two clocks; the **mark row's** (main-session
hand-off -> take-back) is the run's time, so on `record` the delegate row inside the
mark window keeps `usd_api`/calls/tokens, drops `ended_at`/`duration_s` and notes `pi wall clock Ns`. `delegate --item N`
writes the pi run itself. Both are fail-soft.

**Backfill.** `roadmap backfill-runs` (dry run; `--apply` writes) parses the `pro 5h a→b% wk c→d%
[(run …, after …)] [[mark T]]` segments of every `delivered` field (no mark: the item date at T00:00Z, noted
`time unknown`) and the pi sessions under `~/.pi/agent/sessions/*wowmidnight*/`. A session is attached to an
item only when its first user message names exactly one existing item (`item N`, `roadmap N`, `work on N`,
`#N`); the rest are listed, never guessed.
