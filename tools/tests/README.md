# tools/tests — the guard suite

The repository's test suites and the runner. A test belongs here when a plausible edit breaks real behaviour and the
test catches it; one that restates a constant, a help text or its own fixture does not.

## Entry points

| command | what it runs |
|---|---|
| `./check.sh` | every suite (shell + bun) |
| `./check.sh --fast` | every suite outside the runner's `SLOW` list |
| `./check.sh --staged` | the suites the staged paths can break: their own directory's, plus `precommit-map.txt` — what the pre-commit hook runs |
| `./check.sh -j N` / `--serial` | suites in parallel (default min(nproc/2, 8)), output buffered and printed in list order |
| `./check.sh --list` | the suites, and which of them `--fast` leaves out |
| `tools/tests/hooks-path.sh` | `core.hooksPath` is the relative `.githooks`, so each worktree runs its own hook + check.sh |
| `tools/tests/doc-recipes.sh` | no tracked doc runs a multi-word command from `$VAR` (zsh does not word-split it) |
| `tools/tests/install-git-hooks.sh` | set `core.hooksPath=.githooks` (tracked `pre-commit` → `./check.sh --quiet --staged`) |

A suite that cannot run (missing `bun`) **fails**; it never passes silently. The run continues past a
failure so one broken suite reports all of them.

The commit hook is the tracked `.githooks/pre-commit`; bypass a commit that is itself the fix with
`git commit --no-verify`.

## Suites

`./check.sh --list` is the list: every suite (`tools/tests/run-all.sh`
registers them). The bounded-output contract has twins in `tools/lib/bounded-out.sh`,
`tools/lib/bounded-out.ts` and `tools/lib/bounded_out.py`, each with its own suite.

`tools/tests/shellcheck.sh` runs shellcheck over every tracked bash file
outside `trinitycore/` and `docs/`, at `--severity=style` (every level), following sourced files (`-x`; the
repo-root `.shellcheckrc` resolves `source` paths from the sourcing script). The binary is the pinned
`shellcheck-py` wheel through `uvx` - no host package; `uv` is required, and the first run needs the
network to cache it. `SHELLCHECK_SEVERITY=warning` narrows the level for a one-off look.
Silence a finding only with `# shellcheck disable=SCxxxx  # <reason>` on the statement; the test
suites carry one file-wide `SC2015` disable (`test && pass || fail` - their reporters always return 0).
