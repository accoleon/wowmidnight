---
name: wow-patch-review
description: The review gate for the framework patch series — what to check before a slice branch is integrated or a commit is promoted to the live stack, and how to spawn the reviewer for it. Read when a batch of C++/SQL work is about to land.
---

### Reviewing a `slice/*` branch before it lands

The repo has three gates — `tools/framework/framework integration check`, `promotion check`, and the human —
and no *reader*. Measured 2026-10-01 over every recorded spawn (395): `reviewer` was used **4 times**
and `security-reviewer` **0**, while 95 `wow_slice` agents committed C++ into `slice/*` branches that
were replayed onto `bots` with only the 1-note advisor in between. This skill is the missing reader: a
bounded, read-only pass over one branch's diff.

**When.** Before `op=integration.integrate` replays a batch, and before any commit that a slice will
hand back, when the change touches the four classes below. Not for docs-only work, not for a branch
whose acceptance evidence is already live and cited.

**After (item 720, 664).** A review that passes ends in the merge queue, not a manual integrate: the findings go
to the user as one AskUserQuestion naming `item N` (Approve / Hold / Re-brief), and on their `Approve…`
`roadmap queue add N --sha <the reviewed tip>` records it (the hook refuses `queue add` without that answer; the CLI refuses it unless the tip still
equals that SHA; the run's own `acceptance:` line informs the review, it does not gate the queue, and while the item is still `ready-for-review` - claim it first), and `tools/queue/drain` replays,
builds, promotes, watches and verifies it under the landing lock. Nothing is enqueued without this step, `auto`
vplan or not. A failing review is not enqueued; brief the follow-up instead.

**How to spawn it.** `task` with `agent: "reviewer"` (read-only, no slice needed), one item per branch:

```json
{"agent": "reviewer",
 "task": "Review branch slice/<name> @ <sha> in the trinitycore clone against the four classes in .omp/skills/wow-patch-review/SKILL.md. The diff is `git -C trinitycore diff bots...slice/<name>`. Report findings only.",
 "solutionSpace": "findings open; no known defect"}
```

Give it the branch tip and the merge base; it needs no worktree of its own and must not run a stack. If
a check needs a *running* server it is not a review question — that is a `wow_slice` job.

### The four classes (each has already cost this repo a live failure)

1. **Migrations.** The updater orders files by basename and decides per file whether to apply, so: an id
   that is not **free and newer** than the newest applied row is skipped *silently* (then the worldserver
   crash-loops on the missing column); a basename in **two mounted streams** (`sql/updates/<db>/master/`
   and `local_sql_fixes/<db>/`) aborts the whole update; an **edited already-applied file** re-applies at
   boot, so an edit must ship a new drop id in the same landing. Run the one implementation, do not
   re-derive: `tools/sql-migration/wow-sql-migration check --tree trinitycore --json` (exit 1 = findings).
2. **A `Bot.*` key the code reads must be in the conf the worldserver mounts** — `configs/worldserver.conf`
   *and* the tree's `worldserver.conf.dist`, in the same commit. A key present but never read is also a
   defect. `ConfigMgr::GetValueDefault` WARNs per read of an unset key, which is how this shows up live
   (`Missing name …`), not as a crash.
3. **Patch identity is immutable.** A patch id/number is never renumbered, reused or edited in place —
   the fix is a **new** id. `framework/patch-map.tsv` is the frozen vocabulary; `tools/framework/framework cores status`
   and `framework/work.sh log` are the readable history.
4. **Live-surface writes.** A slice owns `stacks/active/<name>/` and nothing else: a diff touching
   `configs/*.conf`, the live `trinitycore/` tree, an applied migration, or root-repo `tools/**`,
   `dev-tools/**`, `.omp/**`, `docs/**` is out of scope and must be refused, not reviewed (to find them:
   `git -C trinitycore diff bots...slice/<name> --name-only`).

### What a finding looks like

One entry per finding: `path:line` (or the command) + the observed evidence, and the defect stated as
the failure it causes. `docs/traps.md` is the subsystem index — cite the trap it matches.

Not findings: style, prose, commit-message polish, naming once it resolves, a restatement of
`AGENTS.md`, and verification the branch's own evidence already demonstrates (a `characters` row read
after `saveall`, a log line from the run). If the review finds nothing, say so in one line — an empty
review is a valid result and must not be padded.
