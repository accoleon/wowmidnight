---
name: wow-roadmap
description: The roadmap item index — `$RUNTIME_ROOT/roadmap/items.sqlite` (outside git) is the single master (tool-only) and the only artifact. Read before listing open work, minting an item, marking one done, or recording any roadmap change.
---

### The roadmap index: one master, no rendered markdown

**`$RUNTIME_ROOT/roadmap/items.sqlite` is the single artifact** (outside git; `roadmap --where`; every write in `roadmap log N`; hourly `roadmap backup`, `roadmap restore <stamp>`; a linked worktree writes only `dispatch end`/`run add`/`brief set --source handback`) — a tool-only SQLite database, with no generated
markdown anywhere and **nothing to hand-edit**: every change goes through `tools/roadmap/roadmap`
(`tools/roadmap/README.md`, `docs/roadmap-format.md`). One row per item, keyed by its
**number** (`num`), with a `priority` 1..5 (1 = highest) and `item_deps`, the "waits on" relation. The region
is derived from the lifecycle, never stored. The CLI prints every view on demand.

```bash
tools/roadmap/roadmap list                    # actionable items (open .. promoting) by priority, ready first
tools/roadmap/roadmap list --all              # adds parked + deferred
tools/roadmap/roadmap search lfg              # regex over id/aliases/qualifier/what/delivered/artifact, ALL lifecycles
tools/roadmap/roadmap ids                     # num, lifecycle, priority - one line each
tools/roadmap/roadmap show N                  # one record by number (a legacy alias also works)
tools/roadmap/roadmap add --what "what is left" --qualifier "descriptor"   # mint an item (the ONLY create verb)
tools/roadmap/roadmap done N --evidence "…" --artifact "…"
tools/roadmap/roadmap record N --lifecycle delivered --append-evidence "…"   # edit ONE record's fields
tools/roadmap/roadmap record N --priority 1 --depends-on M               # priority 1..5; waits on #M
tools/roadmap/roadmap check                   # validate the master; exit 1 = findings
tools/roadmap/roadmap brief set N --file b.md # the versioned task brief a delegated run reads (new rev); show|edit|log
tools/roadmap/roadmap next-id                 # next free item number
tools/roadmap/roadmap stats                   # counts per region / lifecycle
tools/roadmap/roadmap vocab                   # the closed enums, record fields and columns, as data
tools/roadmap/roadmap dump                    # the master as canonical JSONL (the text projection)
tools/roadmap/roadmap import file.jsonl       # rebuild the master from canonical JSONL (migration/recovery)
```

### The item flow: brief -> ready -> `/dispatch` -> review

The lifecycle IS the stage: `open → in-progress | ready-for-dispatch → running → ready-for-review →
reviewing → integrating → integrated → promoting → delivered | verifying → verified`; the tools below move it, so other sessions
see what is taken. The UserPromptSubmit hook prints one `[roadmap] item N: …` line when a prompt names one open item;
act on it. `work on N` **claims** the item (`open → in-progress`, `ready-for-review → reviewing`); a line saying the
item is `held` means another session may own it - ask the user before touching it.

1. **No brief, or a weak one**: grill the user, write the brief (always the main session:
   `roadmap brief set N --file F`). Never delegate writing the brief.
   **Dependencies come first.** Before any design question, name every subsystem the acceptance *uses*, not
   only the one it changes: travel/routing (a bot that walks anywhere), death recovery, goals/guide selection,
   the pool, LFG. For each one, run `tools/roadmap/roadmap search '<subsystem re>'`, then read the open items
   it lists and the known defects in `docs/traps.md` for it. Put every open blocker in the first
   AskUserQuestion round ("wait on N" vs "proceed"), and on "wait" record it with `roadmap record N
   --depends-on M` and park the item.
   **Framework work plugs into the framework.** Before the first design question, and again in every brief and
   umbrella: (a) open the spec with the user's objective, and check every slice and acceptance against it;
   (b) name, with `file:line` from `rg`, the framework code the work extends: the call site that will use it,
   the compiler that feeds it, the evaluator, the executor and the state it reads. Also name the behaviour of
   the source it mirrors, read from that source: Zygor's own call path
   (`client/_retail_/Interface/AddOns/ZygorGuidesViewer`: `Waypoints.lua`, `Pointer.lua`, `Parser.lua`
   `ConditionEnv`) and TrinityCore's own rules (spawns, `game_event`, `conditions`, `areatrigger_teleport`);
   (c) the design extends that code. A parallel component (a second compiler or evaluator, a substitute player
   state, a standalone harness, generated test cases, an "oracle") is offered only when the user asks for one,
   never as a recommended option; (d) acceptance is what real bots do on a slice or on live (Bots.log, DB).
   Agreement between two copies of the same code is not acceptance.
   A **slice** item's grilling always asks these four: **the observable** - the exact log/console/db line that
   proves it; **the staged state** - the GM commands (`.go`, `.tele`, `.bots ...`, `.wth`) that put the bot
   where the line fires within minutes; **the counterfactual** - the same staging with one toggle that must
   *not* produce the line; **the time budget** - minutes of live run. Acceptance is staged by GM by default:
   state -> trigger -> line, never a long organic watch; a statistical claim goes to the live vplan. The answers
   go into the brief. **Pick the test target from data, never by trial runs**: query
   smart_scripts/creature/creature_template_difficulty and DB2 (`dev-tools/wowdb2/bin/wowdb2`,
   `tools/dungeon-scout`) and put the chosen target and its query evidence in the brief.
   A trigger that **casts from a client** names the cast sampler, never a raw `client.sh key` loop:
   `tools/client-testing/cast-sampler.py <slice> <spell> <N> [--target NAME]` (or `cast-sample <spell> <N>` in a
   `.test`) judges every cast by its `spells.cast GO|FAIL` Server.log line and exits 1 on the first miss; the
   slice's own `configs/worldserver.conf` needs `Logger.spells.cast=3,Server`.
   **A live-verification plan only when the change does something on live** (bot behaviour, server code, SQL,
   config). Docs, skills and tooling items carry none and land straight to `verified`. A plan holds the steps
   run on live after delivery - each command, its expected output - and the verdict `auto` (an agent alone: `tools/status/status`,
   `observe live db|console|logs`, startcheck, `.wth` client-rpc) or `human` (the user in a client). A bot line
   (`INFO Bot '...'`, including `Bot.Debug.*` lines like `spellhit:`, `empower-*`) lives in `Bots.log`, not
   `Server.log`: count it with `observe live logs --log Bots.log --since-boot --match count --grep RE` or a
   `check --since-boot` file (both span the rotated copies since boot). A restart renames `Bots.log` to
   `Bots.log.<UTC stamp>` and `--since-boot` then no longer sees the run, so a plan whose teardown restarts live
   counts **before** that restart. Put the **whole plan** to the user as a digest question (draft in the option
   preview) before saving it: `roadmap vplan set N --verdict auto|human --file F`. `vplan check N` is its gate:
   an "expected" always; `auto` needs numbered `1.` steps, each with its command (the drainer runs each step's
   first command, so a `-` bullet list would run its first backticked prose word).
   **A proof checks what the change computes, against something it did not compute.** A check of a value
   against itself cannot fail. For each value the change derives, the proof names an independent oracle (a DB2
   row, the character's saved zone, the source addon's own answer) and the previous run's **baseline numbers**.
   A TC/DB2 call the brief prescribes is read at its ranking/selection code, not just its signature (the
   `uimap-position-areaid-continent` trap). Exact corpus counts in a Done-when shift with every Zygor update, so
   write invariants (`= what the import printed`, `> 0`).
2. **Brief + plan pass, the user confirms**: `roadmap dispatch ready N --agent wow_tooling|wow_slice --model M`
   (records the brief rev and the quota reading; a later `brief set|edit` un-readies it). Both `ready` and
   `launch` refuse while a dependency is still open (`waits on #N (open)`), and `--force` does not lift that.
3. **`dispatch=ready`**: tell the user to type `/dispatch N` (`/dispatch N --force` past the quota gate) and **stop**.
   You never launch it; the human's slash command runs `dispatch launch` with zero model tokens. Up to 3 run at once.
4. **`dispatch=running`**: wait; do not touch the brief or the item's worktree.
5. **`dispatch=review`** (popup + status-line `review:N`): **review, ask the user, then queue.** Nothing is
   enqueued automatically. `work on N` here makes the session the item's **critical reviewer**: read all the
   relevant evidence, work and output, and end with one proven verdict - **solved** (each claim traced to raw
   evidence, baseline valid, acceptance unchanged, Done-when met) or **needs better guidance** (what the brief
   missed or got wrong, shown by the evidence, becomes the re-brief's new guidance). An untraceable claim is a
   finding, never a pass.
   **Assume nothing - not that it worked, not that it failed.** The dispatch state, the hand-back,
   `acceptance: pass` and its counts are claims by the model under review. **First rebuild what happened** from
   what it could not write: (0) the `idle share:` line of the `## Run timeline` (wall time in idle gaps or `sleep`
   calls) - the verdict opens with it, before any evidence is read, and checks it against the transcript's own
   waits; (1) the transcript (`Transcript:` + `## Run timeline` in the newest hand-back rev;
   `~/.cache/wowmidnight/delegate/<stamp>-<agent>.jsonl`): the tool calls actually made, their real outputs, and
   the wall-time split - sleeps/polls/waits vs builds, runs and edits; (2) the slice's raw logs
   (`tools/observe/observe <slice> logs --match count --grep RE`, `--log Bots.log`): does each claimed line exist,
   at the claimed time, the claimed number of times; (3) the branch code (`git show`): does the diff do what the
   hand-back says. Every evidence number must match a tool output in the transcript or a raw log line you counted
   yourself; one that matches neither is reported as **fabricated**. A run whose timeline is mostly waiting is
   reported as idle, and its re-brief targets why (a script it waited on, a missing staging step), not the code.
   (a) Read the hand-back (`roadmap brief show N`, the newest rev) and `git show --stat` of the branch - where the
   review starts, not what it is. (b) **A review is analysis**: open the run's own outputs (the slice's
   Server.log lines, traces, routes) and the code they ran through; check each claimed count against the raw
   lines (does every claimed effect follow its cause?); re-check the comparison's **baseline** and whether the
   run **changed its own acceptance** after seeing results (a widened bound, a dropped assert); and say plainly
   what the run settled or did not **against the item's Done-when** - a correct fix that does not move Done-when
   is said to be so. **Check the item, not just the run**: re-read the item's Done-when, `roadmap vplan show N`
   and the baseline the runs compare against, and test each against every invalid/refuted/superseded finding in
   the item's record; a conflict goes to the user as its own question, ahead of the run verdict, and is fixed
   (`record --what`, `vplan set`) before the next brief. **Check the inputs are real**: before debugging a
   failing or unreachable case, ask whether a real character (or bot) could be in that state - two oracles fed
   the same impossible input agree and prove nothing. An invalid case is a case-set defect put to the user as
   its own question, never a stub to fix or a gap to ledger; the same check applies when generating or approving
   a test set. **A misbehaving bot is a framework defect**: each unexpected bot behaviour in the run's logs gets
   its cause from the code + log lines and its owning item (`roadmap search`; reopen one closed without the fix,
   or propose a new one), in (c)'s question, before anything is re-run.
   (c) **The user approves, never you**: one AskUserQuestion naming `item N` - the findings in the question,
   options `Approve…` / `Hold` / `Re-brief` (recommended first), plus any landing choice (a migration squash,
   say). Record the decision as one line (`record N --append-evidence`).
   (d) On an `Approve…` answer: `roadmap queue add N --sha <reviewed tip>`. A slice not named `i<N>` needs
   `--kind slice --branch slice/<name>` (otherwise the queue looks for `tooling/i<N>`); a vplan, if the item has
   one, must pass `roadmap vplan check N`. The PreToolUse hook refuses `queue add N` without that answer in this session
   (`tools/hooks/approval-record.ts` records it), and `queue add` itself refuses (exit 2) while the item is still
   `ready-for-dispatch`/`running`/`ready-for-review`, when the tip moved, or when a slice head fails the
   integration guards. The queue daemon (`tools/queue/drain serve`, started by `queue add` on demand, exits when
   the queue stays empty) lands it under the one landing lock - batched promote, bisect on a build failure,
   retag-and-reset rollback on a failed live watch, then the auto verification - so **no manual
   integrate/promote, no record of the landing**. The drainer reports to no session (only a desktop popup), so
   **right after `queue add`, start `roadmap queue wait N` with Bash `run_in_background: true`** (30 s poll;
   exit 0 landed, 1 failed/dropped/45 min timeout/daemon gone, printing the failing log lines) and, when it wakes
   the session, report the outcome to the user; a `failed` row is back at `ready-for-review` - claim it, read
   the lines, decide. `roadmap queue status|log N|drop N` to look or withdraw. Only when the queue cannot take
   it, `tools/framework/framework integration integrate --item N` then `promotion promote --item N` (or
   `isolate remove i<N>` for tooling) are the fallback. (e) `roadmap dispatch clear N`.
   **The slice's stack:** the slice already handed it back held (`./stack.sh hold` + `down`). Leave it held: the
   guard replays a *named* branch whose stack is held, stopped and clean, and the stale sweep reaps a held stack once
   its branch is in `bots`. Never "leave it up for review" past the review - the review is done before `queue add`.
   A branch the user chose to keep out of `bots` (`Hold`) is renamed `hold/<name>` and its stack reaped
   (`./stack.sh rm <slice> --keep-branch`); a `Re-brief` reaps the stack after the rerun's brief cites its evidence.
   **Before briefing a rerun:** test the next hypothesis by the cheapest route first (offline harness, a DB/DB2
   query, reading the source) - a rerun is briefed only for what that cannot answer; a brief after a failed gate
   contains the gate plus an analysis step, never a batch or a diff that depends on it, and never forbids the
   executor from explaining what it sees.
6. **`verifying`** (status-line `verify:N`, or the `verify: #N has an auto plan` line `framework promote --item N`,
   `record --lifecycle delivered` or `done` prints - any move to delivered sends an item whose plan is `auto` here):
   after a promote, the live watch first; then run `roadmap vplan show N` yourself (quota-routed like any work) and
   record it: `roadmap verify N --auto -m "<evidence lines>"` on a pass (→ verified), or
   `roadmap verify N --auto --fail -m "<what failed>"` (→ open, no retry; the item is rework). A `human`
   item stays `delivered` for the user's `/roadmap verify N`. `vplan log N` lists the plan revs and every attempt.
7. **`dispatch=failed`** (`run process gone` = killed): read the log (`roadmap dispatch status N`), revise the brief
   (a new rev by you; the run's own hand-back rev does not count), then `dispatch ready N` again.
   **Run gate**: `roadmap run status N` shows `runs`, `last_acceptance` (the hand-back's `acceptance:` line) and
   `locked` (2 non-pass runs since the last pass or the last new `## Root cause`). A re-run's brief needs `## Prior run`
   citing a hand-back rev's `YYYY-MM-DDTHH:MM`; a locked item needs a new `## Root cause` (what failed, the evidence line,
   why the next run differs). `dispatch ready N --force` skips only the lock and is the user's (`! <command>`; the hook
   refuses it from you). A run idle 10 min is killed; its hand-back ends with a `## Run timeline`.

`roadmap dispatch status [N] [--json|--line]` shows the rows. The rules live in the CLI (`docs/roadmap-format.md`).

`/roadmap` in the composer is the **human's** zero-token view (the `wow-ui` mod): it prints the same tables into
the transcript and a `context` hook keeps them out of your context, so their output is not something you have
seen. When the user says "act on item N", call `tools/roadmap/roadmap` yourself — `show <id>` for the one record,
`list`/`ids`/`search` when you need the index.

**Reading is token-priced.** `list` prints the fixed five-column table; `--brief` drops `delivered so
far` and `--fields a,b,c` projects any column set (`--fields all` = the default; a bad name is exit 2).
`--json` is a **compact projection** (`num`, `lifecycle`, `priority`, `depends_on`, `region`) — `--json
--fields all` is the whole record — so a caller that only ranks and filters never carries the prose.
`search <regex>` finds a delivered item too, `ids` is the cheapest complete index, and `check --quiet`
keeps the exit code but drops the warning block.

**Vocabulary (closed — never invent a status).** `lifecycle` ∈
`open | in-progress | ready-for-dispatch | running | ready-for-review | reviewing | integrating | integrated | promoting |
parked | deferred | delivered | verifying | waiting | verified | closed | gap` (`roadmap vocab`); `delivered` = deployed to live (complete),
`verifying` = delivered with an `auto` plan the main session still has to run, `waiting` = verifying with an unsettled
dependency (set by the master's triggers, never by hand), `verified` = the
delivered item confirmed working (end state; `verify N…`, the human's `/roadmap verify N…`). Region is derived: `deferred → deferred`, the work stages + `parked → open`,
`delivered|verifying|waiting → open`, `verified|closed|gap → done`. Rendered status = the lifecycle word alone; `list`'s `waits on` column names each unmet dependency. `pointer` (`L<n>` / `D<n>` / `—`) is a
legacy field from the seeded markdown; its archives are gone, so `check` validates its shape only.

| need | do |
|---|---|
| "what's open, by priority" | `roadmap list` (dependencies first, then priority, then num) |
| "where is X / was it delivered" | `roadmap search <regex>` (matches all lifecycles, incl. done) |
| the complete index, cheaply | `roadmap ids` (num, lifecycle, priority) |
| only some columns | `roadmap list`/`show` `--fields a,b,c` (`--brief` = the four short columns) |
| one item in full | `roadmap show <num>` (shows what it waits on and what it blocks) |
| **add an item** | `roadmap add --what "…" [--qualifier …] [--lifecycle open] …` — the ONE create verb; it allocates `num` from `next-id` (`--priority`, default 3; `--depends-on M,K`), and refuses a finding. Never hand-edit the master |
| retire an item | `roadmap done <num> --evidence "…"` — appends the delivery, runs `check` and reports findings. `--evidence` and a date are required |
| edit an existing item | `roadmap record <num> --lifecycle <l> --priority N --depends-on M --note "…"` — sets only the named fields, refuses a change that would introduce a finding |
| before committing a roadmap change | `roadmap check` (exit 1 = fix it) |

**Rules that bite.** `num` is the address and it is unique; renumbered rows keep their old labels in `aliases`.
A terminal (`delivered`/`closed`/`gap`) record needs a `delivered` excerpt; a new one needs a `date` too (seeded
terminal rows without one are a warning only). The master is **tool-only** — never edit it by hand; `dump`/`import`
are the JSONL text round trip (migration and recovery), and `setup-git` installs the `diff.sqlite.textconv` driver
so `git diff`/`git log -p` on the database print that JSONL. `framework/lib/guards.mjs promotion` refuses a promote
on a `roadmap:` blocker, so run `roadmap check` before committing a roadmap change.

**What goes in a record.** The item's `what`, evidence and brief state the current goal, the Done-when and the
facts the next session needs. A decision is recorded as the decision itself ("scope: stop on all but correct
skips"), not as a transcript of the question round.
