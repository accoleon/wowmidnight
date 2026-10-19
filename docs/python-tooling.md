# Python tooling

The house style for this repo's Python CLIs. The pilot is `tools/observe/observe` (item 396): one
executable file, `uv` runs it with its own pinned dependencies, no repo imports.

**Why port bash at all** (user 2026-10-09, items 389-397: "reliability and ease of use, along with reduced
token/context use (since it is more reliable)"): the bash bug classes (`set -e` bare-assignment aborts,
pipefail/SIGPIPE false failures, `|| true` masking) cost debugging sessions, and a tool that fails clearly saves
model retries and log reads. Line count is **not** the goal - the observe pilot grew from 239 bash lines to 387,
and that was accepted. Judge a port by parity tests, clear failures and terse output; each port gets a behaviour
suite against the bash first, then a port that must pass it unchanged.

## The header to copy

```python
#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["plumbum>=2.0,<3", "psutil>=7.2,<8", "click>=8.5,<9"]
# ///
```

A PEP 723 block; `uv run --script <file>` builds an isolated env from the cached wheels. Keep the
file one executable unit at its existing path: no package, no `pyproject.toml`, no repo import, so
a test can copy the file alone into a scratch root.

## The stack

| library | for |
|---|---|
| click | the CLI: a group + subcommands, `IntRange`/`Choice` validation, generated `--help` |
| plumbum | external commands: `local["docker"]["exec", ...]`, pipelines, `retcode=0`/`retcode=None` |
| psutil | process trees: `children(recursive=True)` + `kill()` for console/exec cleanup |
| pexpect | only when a pty session is genuinely shorter than the plumbum/setsid form (not used yet) |

## Byte parity

A tool that reads logs is bytes end to end. plumbum's `run()` decodes with the filesystem encoding
and drops invalid bytes, so read raw: `proc = cmd.popen(...); out, _ = proc.communicate()` (or
`cmd.popen(stdout=f)`). Never translate a user regex to Python `re`: it stays POSIX ERE through
`grep -aE` / `grep -acE`. Verify a port against the old tool byte-for-byte (stdout, stderr, rc)
before deleting it.

## What is contract vs what may change

Contract: exit codes (0/1/2/124/130), stdout data bytes, runtime error texts (`<tool>: <reason>`
on stderr, exit 2), and side effects (temp-file cleanup, killed process trees).
May change: generated help and usage text, and usage-error wording (click still exits 2).

## Style

- Prefer the library call to a hand-rolled loop (psutil for trees, click for parsing).
- No defensive `try`/`except` around code that cannot fail; one top-level handler turns the known
  failure types into `<tool>: <reason>` + exit 2.
- One call per line when it fits in 110 columns; no one-argument-per-line formatting.
- plumbum 2's `run()` always returns `(rc, stdout, stderr)`; with the default `retcode=0` it raises on a
  nonzero exit, so unpack three and keep the old `(stdout, stderr)` shape out of new code.
- Keep WHY comments that encode a trap (SIGPIPE, the pty kill order, the whole-file grep); drop
  comments that restate the code.

## uv

`uv` is required on every host and in the delegate sandbox. A cold cache needs network once; after
that, run a script's deps offline with any invocation, e.g. `uv run --script <file> --help` (the
`--help` exits before the script does anything). The shebang passes `--quiet`: a cold env
otherwise prints `Installed N packages` on stderr, which is part of a tool's contract.
`uv run --script` leaves ONE fixed-name `uv-<hash>.lock` per script in `$TMPDIR` (not per run).
It is uv's file, not the tool's: a test that asserts an empty `$TMPDIR` excludes `uv-*.lock`;
a tool never deletes it.
- click: a command taking a free-form positional (a console line, SQL, an exec argv) sets
  `context_settings={"ignore_unknown_options": True}`, or `-x`/`--comment` would be parsed as an
  unknown option where the bash passed it through.
