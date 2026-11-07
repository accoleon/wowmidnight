---
name: wow-patch-review
description: The code review of a `slice/*` branch before it lands - correctness first, then the four landing defect classes. Read in every review of a slice hand-back that changes C++ or SQL.
---

### Reviewing a `slice/*` branch before it lands

The gates are `tools/framework/framework integration check`, `promotion check` and the human; this
skill is the *reader* between them: a bounded, read-only pass over one branch's diff.

**When.** Every review of a slice hand-back that changes C++ or SQL (the `wow-roadmap` skill, step 5), and
before the integration replays a batch. Not for docs-only work.

**Who.** The main session is the reviewer (CLAUDE.md "Reviewing a run"); it needs no worktree and does
not run a stack. The diff is `git -C trinitycore diff bots...slice/<name>` (`--name-only` for the file
list). A check that needs a *running* server is a `wow_slice` job.

**After.** A review that passes ends in the merge queue, not a manual integrate: the findings go to the
user as one AskUserQuestion naming `item N` (Approve / Hold / Re-brief), and on their `Approve…`
`roadmap queue add N --sha <the reviewed tip>` records it (the hook refuses `queue add` unless this session
has an answer starting `Approve` to a question naming the item; the CLI refuses it unless the tip still equals that SHA; the run's own `acceptance:` line informs
the review, it does not gate the queue; the item must be claimed while `ready-for-review`), and
`tools/queue/drain` replays, builds, promotes, watches and verifies it under the landing lock. Nothing is
enqueued without this step. A failing review is not enqueued; brief the follow-up instead.

### Correctness (every review)

Read the whole diff and the code around each hunk, then answer for each change:
- **Cause**: does it fix the cause the brief traced, or only the symptom the check looks at?
- **Coverage**: the classes, specs, maps, bot and player sessions, offline and logout paths it does not handle.
- **Lifetime**: a `Unit*`/`Player*` used after it can be removed, a container changed while it is iterated,
  a null not checked, a timer or event left behind.
- **SQL**: the rows the statement changes against the rows the item means (run the `SELECT` form on the
  slice's DB), keys and joins, idempotency.
- **Simpler**: duplicated logic, dead code, a TrinityCore helper that already does it.

### The four landing classes

1. **Migrations.** The updater orders files by basename and decides per file whether to apply: an id
   that is not **free and newer** than the newest applied row is skipped *silently* (then the worldserver
   crash-loops on the missing column); a basename in **two mounted streams** (`sql/updates/<db>/master/`
   and `local_sql_fixes/<db>/`) aborts the whole update; an **edited already-applied file** re-applies at
   boot, so an edit ships a new drop id in the same landing. Run the one implementation, do not
   re-derive, against the slice's own worktree:
   `tools/sql-migration/wow-sql-migration check --tree stacks/active/<name>/tree --json` (exit 1 = findings).
2. **Bot config keys.** A `Bot.*` key the code reads must have a line in `configs/bots.d/bots.conf`
   (`tools/bot-config/wow-bot-config where <Key>`); a key in the conf that nothing reads is also a
   defect. An unset key WARNs `Missing name …` on every read.
3. **Patch identity is immutable.** A patch id/number is never renumbered or reused, and no new one is
   minted: new work is cited by commit subject or sha. `framework/patch-map.tsv` is the frozen vocabulary;
   `framework/work.sh log` (or `git -C trinitycore log --oneline bots`) is the readable history.
4. **Live-surface writes.** A slice owns `stacks/active/<name>/` and nothing else: a diff touching
   `configs/*.conf`, the live `trinitycore/` tree, an applied migration, or root-repo `tools/**`,
   `dev-tools/**`, `.claude/**`, `docs/**` is out of scope and must be refused, not reviewed. An evidence
   set the slice commits under its own tree's `docs/evidence/<set>/` is in scope (`docs/dev-stacks.md`).

### What a finding looks like

One entry per finding: `path:line` (or the command) + the observed evidence, and the defect stated as
the failure it causes. `docs/traps.md` is the subsystem index — cite the trap it matches.

Not findings: formatting, commit-message polish, and a restatement of AGENTS.md. If the review
finds nothing, say so in one line.
