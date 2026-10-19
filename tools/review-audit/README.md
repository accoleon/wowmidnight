# review-audit (item 724)

What a dispatched run **really** did, from what the run could not write: its transcript (every tool
call and its real output) and its commits. The hand-back and the evidence NOTES are the run's claims;
this checks them. Facts only, never a verdict. The reviewer judges.

```
tools/review-audit/review-audit item N [--json] [--save]       # newest hand-back rev + that run's transcript
tools/review-audit/review-audit audit RUN.jsonl [--handback F] [--item N] [--repo DIR]... [--json] [--save]
```

delegate runs it at every run's end (`--save`) and appends the text as `## Review audit` to the
hand-back rev that carries `## Run timeline`. `--save` writes `$RUNTIME_ROOT/roadmap/audits/<N>.json`,
which two things read: the `work on N` line (`roadmap dispatch prompt-context`, its headline) and the
`queue add N` approval gate (`tools/hooks/claude-pretooluse.ts`). That gate refuses an Approve whose
AskUserQuestion question does not name every `Uk` and `Ak`.

## The three sections

- **(a) waits**: every Bash call of 2+ min that polls or waits (sleep, until, while,
  `timeout … bash -c`, pgrep, a followed tail). It prints what the call awaited (the loop condition's
  file or process, else the command `timeout` ran) and whether a later call read that target. The
  footer is the merged wait time over wall time. This is a fact, not an "idle" verdict: a wait on
  the run's own harness can be real work.
- **(b) claims**: what is checked comes from the hand-back (minus `## Run timeline`,
  `## Review audit`, `## Do not touch`) and the NOTES.md lines **added by the run's commits**. The
  run's commits are those naming the item (a standalone `N`) inside the run's time window, across
  all refs of `trinitycore/` and the root repo. A claim is a backtick span with whitespace, an
  `Nx <text>` count, or an `N passed, M failed`. Tokens are lowercase and split on whitespace,
  punctuation and `-`, keeping `.` and `_` inside a token; 1-char tokens are dropped except digits.
  - **traced**: one line of a tool output holds all the claim's tokens in order. For a count, that
    line also holds N, or one output has exactly N such lines. The final token may be cut short at
    the line's end, because `observe check` prints a regex's first 60 chars.
  - **not evidence**: the output of a call that *reads a document* (`roadmap brief|show|vplan|log|search`,
    cat/grep/sed/tail of a `*.md` or `*.check`, the Read/Grep/Glob tools) and any output line
    containing a backtick (markdown prose). Without that, a hand-back copying its brief would come
    out traced.
  - **cited command**: a span that reads like a command (a path, a flag, a known program) and
    appears in some tool call's input.
  - **UNTRACED** (U1..Un): everything else. A log line the run only *grepped for* (count 0) stays
    UNTRACED.
  - **skipped**: whitespace-free spans (identifiers, paths, config keys) and `<placeholder>` templates.
- **(c) acceptance edits** (A1..Ak): every Edit/MultiEdit/Write/`sed -i`/redirect on an acceptance
  file (`*.check`, `tests/`, `selftest`, `test_*.py`, `*.test.ts`, or a `## Acceptance` text) that
  the run did not create earlier in the same run. The rule is "any edit to a pre-existing file"
  (user 2026-10-18). An Edit whose new text keeps the old text whole is marked `(addition only)`.

## Known false alarms (each answered in one line of the approval question)

- Command or subcommand names in prose that were not run as written (`drain install`, `revive Andra`
  sent through `observe console`).
- Code or SQL expressions in NOTES (`MinDurabilityPct <= …`, `SELECT COUNT(*) …`).
- Staging steps whose evidence is an input, not an output (`4x Sunfire Silk Backpack` was a DB INSERT).
- A tooling run's test-expectation change (720: selftest `version 12` -> `13`) is a real edit to an
  assertion. It is flagged on purpose.

The run-7 case of item 664 is the reference: (c) shows A1, the `sed -i` that widened `consume.check`
from `<3000 ms` to `<6000 ms` after the sampler showed 4001-5599 ms. Every claim in that hand-back
traces to a PASS or log line.

`tests/selftest.sh` holds one planted case per rule (`tests/fixtures/`).
