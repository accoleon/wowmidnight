# tools/tests — the test suites

A suite is here only when a silent break of what it covers damages the live server, a database, git history or
uncommitted work. A test that feeds a tool made-up input and expects the output its own change wrote is not.

| command | what it runs |
|---|---|
| `./check.sh` | every suite, except those marked `+` in the list, which run only for a commit that touches their paths |
| `./check.sh --staged` | the suites of the tools the staged paths belong to: the pre-commit hook |
| `./check.sh --list` | nothing: prints each suite with the paths that select it (the table in `run-all.sh`) |
| `tools/tests/install-git-hooks.sh` | sets `core.hooksPath=.githooks` in this clone |

A suite that cannot run (missing `bun`) fails. Bypass the hook for a commit that is itself the fix with
`git commit --no-verify`.

`shellcheck.sh` runs shellcheck over every tracked bash file outside `trinitycore/` and `docs/`; silence a finding
only with `# shellcheck disable=SCxxxx  # <reason>` on the statement.
