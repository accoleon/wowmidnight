# Item 536: tooling simplification + speed survey (2026-10-14)

Main-session survey, measured on the dev box (9950X3D, live stack running with 152 bots unless noted).
Timings are medians of 1-5 runs with a `perf_counter` wrapper around `subprocess.run`.

## Measurements

| command | wall | note |
|---|---|---|
| `framework/work.sh hygiene` | **84.5 s** | see F1 |
| `tools/status/status` | **63.4 s**, always `fail` | runs hygiene under a 60 s timeout (F1), plus `stack.sh list` rc=1 (F2) |
| `./check.sh --fast` (pre-commit hook) | 7.4 s | every commit; F4 |
| `tools/framework/framework promotion check` | 3.7 s | fine |
| `./update-client.sh --check` | 0.16 s | fine |
| `framework/work.sh status` / `check` | 0.07 / 0.08 s | fine |
| `tools/selfupdate/selfupdate --dry-run` | 0.08 s | fine |
| `tools/observe/observe live logs --match count` | 0.08 s | fine |
| `tools/roadmap/roadmap show/list` | 0.04 s | fine |
| `tools/usage/usage now/route/on-prompt/handback` | 0.03-0.04 s | fine (per prompt / per subagent stop) |
| PreToolUse hook (`bun claude-pretooluse.ts`) | 0.007 s | per tool call; fine |
| SessionStart / SubagentStop autohold / statusline | 0.01 s | fine |

The per-call harness overhead (hooks) is negligible. The cost sits in two gates.

## Findings, ranked

### F1. `work.sh hygiene` re-hashes a 24-million-line deletion 18 times (84 s -> ~1 s)

`cmd_hygiene` (framework/work) runs the full `bun framework/lib/guards.mjs integration` gate to print one
line. Git trace2 of that gate: 44 git processes, of which 18 are `git cherry -v bots <branch>` at
28.5-28.8 s each (run in parallel batches -> 84 s wall, 510 s summed).

`git cherry` patch-ids every commit of `merge-base..bots`. Every `slice/*` / `hold/*` branch was cut
before today's rebase (item 533), so its merge-base is the old upstream base and the range covers the
whole framework series, including **81377b0123 "Delete sql/old: 20,224 per-expansion archives"**
(20,224 files, 24,008,370 deleted lines). Measured: `git show 81377b0123 | git patch-id --stable` =
13.51 s; every other framework commit together = 0.36 s; the whole series in one pass = 13.80 s.
So the files are gone from the tree but the *deletion diff* is the most expensive object in history,
and the gate recomputes it per branch.

Fixes (any one suffices; 1+2 together are robust):
1. **pathspec**: compute the bots-side patch-ids with `-- . ':!sql/old'` (no slice ever touches
   `sql/old`; the deletion commit's diff becomes empty). One-line change where guards.mjs calls cherry,
   or replace `git cherry` with `git log -p --format=... <range> -- . ':!sql/old' | git patch-id --stable`.
2. **cache**: patch-ids are immutable per commit sha - a `.git/wow-patch-id-cache` (sha -> patch-id)
   makes every later run O(new commits). Also covers the other big cleanup commits
   (a793fed88a 76k lines, 9d3c5eb148 61k, 8a7886f403 16k).
3. **compute once**: the bots-side set is the same for every branch with the same merge-base; build it
   once per run instead of once per branch (18x fewer hashes even without 1/2).
4. **prune**: 13 of 18 branches are `integrated` (`slices: 18 (0 ready, 0 stale, 1 in flight,
   13 integrated, 4 held)`); `tools/framework/framework prune` would leave 5.

### F2. `stack.sh list` exits 1 whenever an orphan stack dir holds a mysql datadir

`stack.sh:998-1005`: `size="$(du -sh "$ACTIVE/$n" | cut -f1)"` under `set -euo pipefail`
(`stack.sh:126`). A slice's `mysql/` is owned by uid 999 (the container's mysql user), so `du` hits
`Permission denied`, exits 1, pipefail propagates, `set -e` kills `list` right after it printed the
"unregistered stack directories" header - no rows, rc=1. Every consumer (`tools/status/status`,
`framework promotion check` "stacks: ./stack.sh list failed") reports a failure that is really this.
Fix: `du ... 2>/dev/null || true` (or `root_run du` like the template code), and a test with a
uid-999 directory. Current orphan: `stacks/active/alleria529` (item 529's QA stack skeleton, no .env).

### F3. `tools/status/status` hides F1/F2 as a generic `fail`

It shells out to hygiene with a 60 s cap and to `stack.sh list`; both fail for the reasons above, so the
one-call status view has said `fail status exit=1` for every session. After F1/F2 it should be ~1 s and
green; consider having it print the failing sub-check's first stderr line instead of only `exit=1`.

### F4. Pre-commit runs the whole `--fast` tier on every commit (7.4 s)

Fine for code commits, but `roadmap record --commit` commits only `roadmap/items.sqlite` and still pays
7.4 s each (this session: ~20 record commits = ~2.5 min), and a flaky suite
(`tools/hooks/tests/statusline.sh`, failed twice, passed on rerun) left a `roadmap add` staged but
uncommitted. Fix: scope the hook to the suites whose paths are staged (a path -> suite map in
run-all.sh), roadmap-only commits run `roadmap check` only; and fix or quarantine the flaky statusline
test.

### F5. Shell-variable command strings in briefs/recipes break under zsh

The user's shell is zsh, which does not word-split `$M`; a recipe of the form
`M="uv run --script tools/x"; $M run` fails with "no such file or directory" (this session's first
benchmark attempt). The mmapbench README and the selfupdate brief skeleton should use a function or the
full command. (Docs-only.)

### F6. Big single-file scripts

`client.sh` 102 KB, `stack.sh` 91 KB, `dev-loop.sh` 55 KB, `tools/tdb-port/tdb-port` 169 KB,
`tools/guide-compiler/compile_guides.py` 182 KB, `tools/roadmap/roadmap` 107 KB. Not a speed problem
(all the read-only paths above are <0.2 s), but they are why `--help`/grep-by-offset is mandatory
reading discipline. Not worth a rewrite on its own; split only along a seam a change already needs
(e.g. stack.sh's template/client-template code, which item 534 just grew).

### F7. Rollback is not possible after a client patch, and only partially otherwise

(User question 2026-10-14.) A client patch is one-way: Battle.net ships only the newest retail client,
so a server rollback is only meaningful within one client build. Within a build, a true rollback needs:
versioned `data-<build>/` with `data` as a symlink and slices pinning `DATA_DIR` to a build; a reflink
snapshot of the live MySQL datadir taken by `promote` (`mysql.pre-<rev>`, ~1 s, MiB of CoW); and one
`framework promotion rollback` that retags the image (images are already tagged per commit), restores
the DB snapshot, moves the data symlink back, resets `bots`, runs the watch, and refuses when the
client build changed since the snapshot.

## Suggested filing

| pick | size | win |
|---|---|---|
| F1 (pathspec + cache + compute-once) + F3 | small, framework/lib/guards.mjs | hygiene 84 s -> ~1 s, status green |
| F2 | one line + test | `stack.sh list` / status / promotion check stop false-failing |
| F4 | medium, run-all.sh + .githooks | ~7 s per roadmap commit, no flaky half-commits |
| F1.4 prune | command run | 13 dead branches gone |
| F7 rollback | medium, new item | true rollback within a client build |
| F5 | docs | - |
