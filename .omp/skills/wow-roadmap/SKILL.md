---
name: wow-roadmap
description: The roadmap item index — `$RUNTIME_ROOT/roadmap/items.sqlite` (outside git) is the single master (tool-only) and the only artifact. Read before listing open work, minting an item, marking one done, or recording any roadmap change.
---

### The roadmap index: one master, no rendered markdown

**`$RUNTIME_ROOT/roadmap/items.sqlite` is the single artifact** (outside git since item 721; `roadmap --where`; every write in `roadmap log N`; hourly `roadmap backup`, `roadmap restore <stamp>`; a linked worktree writes only `dispatch end`/`run add`/`brief set --source handback`) — a tool-only SQLite database, with no generated
markdown anywhere and **nothing to hand-edit**: every change goes through `tools/roadmap/roadmap`
(`tools/roadmap/README.md`, `docs/roadmap-format.md`). One row per item, keyed by its
**number** (`num`), with a `priority` 1..5 (1 = highest) and `item_deps`, the "waits on" relation. The region
is derived from the lifecycle, never stored. The CLI prints every view on demand.

```bash
tools/roadmap/roadmap list                    # actionable items (open .. promoting) by priority, ready first
tools/roadmap/roadmap list --all              # adds parked + deferred
tools/roadmap/roadmap search lfg              # regex over id/aliases/qualifier/what/delivered/artifact, ALL lifecycles
tools/roadmap/roadmap ids                     # num, lifecycle, priority - one line each
tools/roadmap/roadmap show 401                # one record by number (a legacy alias like 234-first-half also works)
tools/roadmap/roadmap add --what "what is left" --qualifier "descriptor"   # mint an item (the ONLY create verb)
tools/roadmap/roadmap done 260 --evidence "…" --artifact "patch 0253"
tools/roadmap/roadmap record 234 --lifecycle delivered --append-evidence "…"   # edit ONE record's fields
tools/roadmap/roadmap record 234 --priority 1 --depends-on 12            # priority 1..5; waits on #12
tools/roadmap/roadmap check                   # validate the master; exit 1 = findings
tools/roadmap/roadmap brief set 572 --file b.md   # the versioned task brief a delegated run reads (new rev); show|edit|log|check
tools/roadmap/roadmap brief check 572         # hard gate: Goal, Files, Acceptance (command + expected), Do not touch
tools/roadmap/roadmap next-id                 # next free item number
tools/roadmap/roadmap stats                   # counts per region / lifecycle
tools/roadmap/roadmap vocab                   # the closed enums, record fields and columns, as data
tools/roadmap/roadmap dump                    # the master as canonical JSONL (the text projection)
tools/roadmap/roadmap import file.jsonl       # rebuild the master from canonical JSONL (migration/recovery)
```

### The item flow: brief -> ready -> `/dispatch` -> review (item 574)

The lifecycle IS the stage (item 602): `open → in-progress | ready-for-dispatch → running → ready-for-review →
reviewing → integrating → integrated → promoting → delivered | verifying → verified`; the tools below move it, so other sessions
see what is taken. The UserPromptSubmit hook prints one `[roadmap] item N: …` line when a prompt names one open item;
act on it. `work on N` **claims** the item (`open → in-progress`, `ready-for-review → reviewing`); a line saying the
item is `held` means another session may own it - ask the user before touching it.

1. **No brief, or a weak one** (`no brief`, `check FAIL`): grill the user, write the brief (always the main session:
   `roadmap brief set N --file F`, gate `roadmap brief check N --agent A`). Never delegate writing the brief.
   A **slice** item's grilling always asks these four (item 626; user 2026-10-16: "The observable, The staged
   state, The counterfactual, Time budget"): **the observable** - the exact log/console/db line that proves it;
   **the staged state** - the GM commands (`.go`, `.tele`, `.bots ...`, `.wth`) that put the bot where the line
   fires within minutes; **the counterfactual** - the same staging with one toggle that must *not* produce the
   line; **the time budget** - minutes of live run. Acceptance is staged by GM by default ("Staged by GM"):
   state -> trigger -> line, never a long organic watch; a statistical claim goes to the live vplan. The answers
   become `## Staging` - a fenced block of the GM commands and `budget: N min` - and `brief check --agent
   wow_slice` refuses a brief without them, a budget over 35 min, or any window/watch over 10 min.
   A trigger that **casts from a client** names the cast sampler (item 702), never a raw `client.sh key` loop:
   `tools/client-testing/cast-sampler.py <slice> <spell> <N> [--target NAME]` (or `cast-sample <spell> <N>` in a
   `.test`) judges every cast by its `spells.cast GO|FAIL` Server.log line and exits 1 on the first miss; the
   slice's own `configs/worldserver.conf` needs `Logger.spells.cast=3,Server`.
   The same grilling produces the **live-verification plan** (item 611; user 2026-10-16: "Full plan asked"): draft
   the steps run on live after delivery - each command, its expected output - and the verdict `auto` (an agent
   alone: `tools/status/status`, `observe live db|console|logs`, startcheck, `.wth` client-rpc) or `human` (the
   user in a client). A bot line (`INFO Bot '...'`) lives in `Bots.log`, not `Server.log`: count it with
   `observe live logs --log Bots.log --since-boot --match count --grep RE` or a `check --since-boot` file
   (both span the rotated copies since boot, item 665) - a plan that counts bot lines in Server.log reads 0.
   `Bot.Debug.*` lines (`spellhit:`, `empower-*`) are bot lines too. A restart never wipes `Bots.log`, it
   renames it to `Bots.log.<UTC stamp>`, so a plan whose teardown restarts live counts **before** that restart:
   after it, `--since-boot` no longer sees the run (item 628 read "0 after" from the fresh file).
   Put the **whole plan** to the user as a digest question (draft in the option preview)
   before saving it: `roadmap vplan set N --verdict auto|human --file F` (`vplan check N` is its gate: an
   "expected" always, a command for `auto`). `dispatch ready` refuses without one.
2. **Brief + plan pass, the user confirms**: `roadmap dispatch ready N --agent wow_tooling|wow_slice --model M`
   (records the brief rev and the quota reading; a later `brief set|edit` un-readies it). Both `ready` and
   `launch` refuse while a dependency is still open (`waits on #N (open)`), and `--force` does not lift that.
3. **`dispatch=ready`**: tell the user to type `/dispatch N` (`/dispatch N --force` past the quota gate) and **stop**.
   You never launch it; the human's slash command runs `dispatch launch` with zero model tokens. Up to 3 run at once.
4. **`dispatch=running`**: wait; do not touch the brief or the item's worktree.
5. **`dispatch=review`** (popup + status-line `review:N`): read the hand-back (`roadmap brief show N`, the newest rev)
   and `git show --stat` of the branch (`tooling/i<N>` worktree `.claude/worktrees/i<N>`, or the slice), integrate
   (`tools/isolate/isolate remove i<N>` + `record N --lifecycle delivered` for tooling;
   `tools/framework/framework integration integrate --item N` then `promotion promote --item N` for slices - they
   set integrating → integrated → promoting → delivered and refuse an item another session holds),
   `roadmap record N`, then `roadmap dispatch clear N`.
   **A review is analysis, not a read of the hand-back** (user 2026-10-18, item 687 audit: "the main session was
   not reviewing anything" - six reruns were approved from file counts and diff lines). Before briefing a rerun:
   (a) open the run's own outputs (the failing cases' traces, routes, logs) and the code they ran through, and say
   what the run settled or did not against the hypothesis it was sent to test; (b) test the next hypothesis by the
   cheapest route first (offline harness, a DB/DB2 query, reading the source) - a rerun is briefed only for what
   that cannot answer; (c) a brief after a failed gate contains the gate plus an analysis step, never a batch or a
   diff that depends on it, and never forbids the executor from explaining what it sees; (d) when a run is long,
   rebuild its timeline from the transcript and check the model was working, not waiting on a script.
6. **`verifying`** (status-line `verify:N`, or the `verify: #N has an auto plan` line `framework promote --item N`,
   `record --lifecycle delivered` or `done` prints - any move to delivered sends an item whose plan is `auto` here):
   after a promote, the live watch first; then run `roadmap vplan show N` yourself (quota-routed like any work) and
   record it: `roadmap verify N --auto -m "<evidence lines>"` on a pass (→ verified), or
   `roadmap verify N --auto --fail -m "<what failed>"` (→ open, no retry; the item is rework). A `human`
   item stays `delivered` for the user's `/roadmap verify N`. `vplan log N` lists the plan revs and every attempt.
   **Landing through the queue (item 720)**: nothing is enqueued automatically (user 2026-10-18: a dispatched run is
   reviewed before it can land). A run that ends as `review` waits at `ready-for-review`; the session that claims it
   (lifecycle `reviewing`) reviews it and approves with `roadmap queue add N --sha <reviewed tip>` (refused while the
   item is still `ready-for-dispatch`/`running`/`ready-for-review`, or without `acceptance: pass`, or when the tip moved). The drainer (`tools/queue/drain`, a systemd `.path` unit on the
   trigger file) lands the queue under the one landing lock - batched promote, bisect on a build failure, retag-and-reset
   rollback on a failed live watch, then the auto verification - so a queued item needs no manual integrate/record;
   `roadmap queue status|log N|drop N` to look or withdraw.
7. **`dispatch=failed`** (`run process gone` = killed): read the log (`roadmap dispatch status N`), revise the brief
   (a new rev by you; the run's own hand-back rev does not count), then `dispatch ready N` again.
   **Run gate (item 722)**: `roadmap run status N` shows `runs`, `last_acceptance` (the hand-back's `acceptance:` line) and
   `locked` (2 non-pass runs since the last pass or the last new `## Root cause`). A re-run's brief needs `## Prior run`
   citing a hand-back rev's `YYYY-MM-DDTHH:MM`; a locked item needs a new `## Root cause` (what failed, the evidence line,
   why the next run differs). `dispatch ready N --force` skips only the lock and is the user's (`! <command>`; the hook
   refuses it from you). A run idle 10 min is killed; its hand-back ends with a `## Run timeline`.

`roadmap dispatch status [N] [--json|--line]` shows the rows. The rules live in the CLI (`docs/roadmap-format.md`).

The human's zero-token view of the same CLI is `/roadmap` (the `wow-ui` mod); the model calls the CLI.

`/roadmap` in the composer is the **human's** view: the extension prints the same tables into the
transcript and a `context` hook keeps them out of your context, so their output is not something you
have seen. When the user says "act on item N", call `tools/roadmap/roadmap` yourself — `show <id>` for the one
record, `list`/`ids`/`search` when you need the index.

**Reading is token-priced.** `list` prints the fixed five-column table; `--brief` drops `delivered so
far` and `--fields a,b,c` projects any column set (`--fields all` = the default; a bad name is exit 2).
`--json` is a **compact projection** (`num`, `lifecycle`, `priority`, `depends_on`, `region`) — `--json
--fields all` is the whole record — so a caller that only ranks and filters never carries the prose.
`search <regex>` finds a delivered item too, `ids` is the cheapest complete index, and `check --quiet`
keeps the exit code but drops the warning block. Pass `--brief` to `list` for the four short columns.

**Vocabulary (closed — never invent a status).** `lifecycle` ∈
`open | in-progress | ready-for-dispatch | running | ready-for-review | reviewing | integrating | integrated | promoting |
parked | deferred | delivered | verifying | verified | closed | gap` (`roadmap vocab`); `delivered` = deployed to live (complete),
`verifying` = delivered with an `auto` plan the main session still has to run, `verified` = the
delivered item confirmed working (end state; `verify N…`, the human's `/roadmap verify N…`). Region is derived: `deferred → deferred`, the work stages + `parked → open`,
`delivered|verifying → open`, `verified|closed|gap → done`. Rendered status = the lifecycle word alone; `list`'s `waits on` column names each unmet dependency. `pointer` is
`L<n>` / `D<n>` — line n of the frozen open / delivered archive
(`docs/history/roadmap-verbatim-2026-09-30.md` / `docs/history/roadmap-done-verbatim-2026-09-30.md`) — or
`—`; `check` resolves it where the archive is present (`show` prints which archive).

| need | do |
|---|---|
| "what's open, by priority" | `roadmap list` (dependencies first, then priority, then num) |
| "where is X / was it delivered" | `roadmap search <regex>` (matches all lifecycles, incl. done) |
| the complete index, cheaply | `roadmap ids` (num, lifecycle, priority) |
| only some columns | `roadmap list`/`show` `--fields a,b,c` (`--brief` = the four short columns) |
| one item in full | `roadmap show <num>` (shows what it waits on and what it blocks) |
| **add an item** | `roadmap add --what "…" [--qualifier …] [--lifecycle open] …` — the ONE create verb; it allocates `num` from `next-id` (`--priority`, default 3; `--depends-on 12,40`), and refuses a finding. Never hand-edit the master |
| retire an item | `roadmap done <num> --evidence "verbatim excerpt"` — appends the delivery, runs `check` and reports findings. `--evidence` and a date are required |
| edit an existing item | `roadmap record <num> --lifecycle <l> --priority N --depends-on 12 --note "…"` — sets only the named fields (a lifecycle change never needs an ordering flag; `--rank` is gone), refuses a change that would introduce a finding |
| before committing a roadmap change | `roadmap check` (exit 1 = fix it) |

**Rules that bite.** `num` is the address and it is unique. The 21 schema-1 rows that shared a number
were renumbered to 402-422, and their old labels live in `aliases`. A terminal
(`delivered`/`closed`/`gap`) record needs a `delivered` excerpt; a new one needs a `date` too. The master
is **tool-only** — never edit it by hand; `dump`/`import` are the JSONL text round trip (migration and
recovery), and `setup-git` installs the `diff.sqlite.textconv` driver so `git diff`/`git log -p` on the
database print that JSONL.

**One gate runs `check` for you.** `framework/lib/guards.mjs promotion` refuses a promote on a
`roadmap:` blocker (a tree with no master is not gated). So before committing a roadmap change, run
`roadmap check` yourself — exit 1 means fix it first.

**Legacy provenance.** The pre-master markdown (68 open rows with 22 status spellings, 36 already
delivered, 6 rows breaking their own table with an unescaped `|`) was seeded once into the master; every
drop/move/re-join is in `docs/history/roadmap-migration-report-2026-10-02.md`. The pre-master text is frozen in
`docs/history/roadmap-verbatim-2026-09-30.md` / `docs/history/roadmap-done-verbatim-2026-09-30.md`, which
is what the `L<n>` / `D<n>` pointers still resolve against. Most seeded terminal rows carry no date
(warning only; `check` prints the count) — new deliveries always do.
