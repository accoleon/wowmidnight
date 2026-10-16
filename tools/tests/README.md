# tools/tests — the guard suite

The executable half of [`docs/traps.md`](../../docs/traps.md). A trap is a failure this repo paid for;
each guard has a selftest that proves the guard still runs.

## Entry points

| command | what it runs |
|---|---|
| `./check.sh` | every suite (shell + bun) |
| `./check.sh --fast` | the docker-free tier (no runtime trees; ~6.5 s parallel) — what the pre-commit hook runs |
| `./check.sh -j N` / `--serial` | suites in parallel (default min(nproc/2, 8)), output buffered and printed in list order |
| `./check.sh --list` | the suites, and which tier runs them |
| `tools/tests/hooks-path.sh` | `core.hooksPath` is the relative `.githooks`, so each worktree runs its own hook + check.sh (item 536 F8) |
| `tools/tests/doc-recipes.sh` | no tracked doc runs a multi-word command from `$VAR` (zsh does not word-split it; item 536 F5) |
| `tools/tests/install-git-hooks.sh` | set `core.hooksPath=.githooks` (tracked `pre-commit` → `./check.sh --fast`) |

A suite that cannot run (missing `bun`) **fails**; it never passes silently. The run continues past a
failure so one broken suite reports all of them.

The commit hook is the tracked `.githooks/pre-commit`; bypass a commit that is itself the fix with
`git commit --no-verify`. Automated path-scoped commits that must never be gated (the bundle re-export
in `framework/work.sh`) pass `--no-verify` themselves.

## Suites

Shell: `tools/{build,roadmap,sql-migration,stack,tdb-port}/tests/*.sh`, `framework/tests/guards-*.sh`,
`tools/tests/{bounded-out,bounded-out-py,build-bounded,status-bounded,tool-load-smoke}.sh`.
The bounded-output contract (roadmap 384) has twins in `tools/lib/bounded-out.sh` and
`tools/lib/bounded-out.ts`, and the stdlib port `tools/lib/bounded_out.py` that `observe` and `status` bound their
human text with (the `.sh` twin remains only for `build-trinitycore.sh`); `bounded-out.py` is tested through `tools/tests/bounded-out-py.sh`.

`tools/tests/shellcheck.sh` (both tiers, roadmap 389) runs shellcheck over every tracked bash file
outside `trinitycore/` and `docs/`, at `--severity=style` (every level; item 395 ratcheted it from
`warning`), following sourced files (`-x`; the
repo-root `.shellcheckrc` resolves `source` paths from the sourcing script). The binary is the pinned
`shellcheck-py` wheel through `uvx` - no host package; `uv` is required, and the first run needs the
network to cache it. `SHELLCHECK_SEVERITY=warning` narrows the level for a one-off look.
Silence a finding only with `# shellcheck disable=SCxxxx  # <reason>` on the statement; the test
suites carry one file-wide `SC2015` disable (`test && pass || fail` - their reporters always return 0).
Bun: `.omp/hooks/tests/*.ts`, `.omp/extensions/tests/*.ts`, `tools/traps/tests/registry.mjs`,
`tools/tests/bounded-out.test.ts`.

## The trap registry

`tools/traps/registry.jsonl` is one record per trap: `enforced` (guard + test, the test must be in
`run-all.sh`), `guard` (a code path removes the hazard, no test yet), `advisory` (no in-repo signal to
guard — stays prose), `obsolete` (kept for the record). `tools/traps/tests/registry.mjs` validates it
and renders [`docs/traps-index.md`](../../docs/traps-index.md); `--write` regenerates the index.
