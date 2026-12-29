# Porting an analysis of tools/mplus-compare to Polars (item 2158)

Goal: the calculation is done by Polars on frames read from the archive over ADBC; Python only names the windows, builds the expressions and formats the
finished rows. No loop over events, hits, casts or samples in Python, no forked process, no `Ours.rows`/`Ours.q` per member or party. A loop over
the parties, specializations or finished report rows is fine. Where a rule is truly sequential (each step depends on the last kept one), follow the way
`sides.Sides.spaced` does it (split into independent stretches, walk them side by side), and only keep a small Python loop when the rows are few; say so in the report.

Start: in your worktree run `git merge --ff-only work/mplus-polars` (a local branch; it holds the shared layer). Work only in your worktree.
Read first: `tools/mplus-compare/frames.py` (readers: hits, events, auras, taken, heals, payload, typed_rows, log_events, names), `sides.py` (casts, our_hits, log_blows,
log_casts, pressed over windows), and `census.py`, `targets.py`, `audit.py` as the pattern to follow: a module per analysis with `plan(ctx)` and `section(ctx, got)`, wired
through `ANALYSES` or its command in `mplus-compare`, the old functions deleted once nothing else uses them (grep the other modules of mplus-compare and mplus-run too).

**One plan, collected once.** An analysis declares its outputs and never manages interim results:
- `plan(ctx) -> {name: LazyFrame}`: the frames of the finished rows its tables print, sorted and rounded nowhere else; `section(ctx, got)` formats `got` {name: DataFrame} into the Section.
  The caller collects: `got = frames.results(plan(ctx))` for one command, and one `frames.results` over the plans of all analyses for `all` (names prefixed by the analysis).
- No `.collect()`, `pl.collect_all`, `.collect().lazy()`, `DataFrame` arithmetic or `.rows()` inside a plan. Polars orders the work, pushes filters and columns down and runs it.
- The readers of frames.py are lazy sources: nothing is read until the plan is collected, and then once, with the columns the plan uses. A frame several outputs share
  gets `.cache()` (`Sides.once` does that): without it Polars pushes a different projection into each branch and reads or computes it once per branch.
- A rule that is truly sequential goes into the plan as `LazyFrame.map_batches(function, schema=...)`: a deferred step that gets its finished input as a DataFrame. Only there.
- What Python must know before it can write the plan (the windows of the gathers, the members, the log's player list) comes from `ctx`. If an analysis needs numbers of its own first,
  say so in the report: that is a second plan, and there should be none if a join or a window expression can do it.

Contract: arguments, printed text, exit codes, notes and the `--out` files stay byte for byte the same. The one allowed difference is the last printed digit
of a value that lies on the rounding edge of a floating point sum; list each one you find with both exact values. Ties in a sort must come out as before.
Known traps: Polars divides by a constant inexactly, so milliseconds go through `frames.seconds`; a float window bound is compared as float; a column passed as a
keyword in `select` is placed last; `ref.events(..., check=True)` must still be called for the window so that uncovered pages fail as before; `--ours` may be left out;
old archives have no typed tables, no `member_aura` and no `member_sample` (`P.db.typed`, `P.db.sampled`, `aura_casters`): read them from the `event` table's payloads.
Polars is never used in a process before that process forks: the `all` command and other commands may still fork, and that is taken out elsewhere.

Checks: `tools/mplus-compare/engines/same /home/accoleon/wowmidnight NAME mplus-compare COMMAND ARGS… --out OUT` runs main's tool and yours and says whether they agree
(set SAME to a directory of your own under $TMPDIR). Run every command you port on:
  --ref 27700909 --level 22 --ours E/i1903mat-set22/bots-events.sqlite.zst
  --ref 27915621 --level 22 --ours E/i1903rgp-set22/bots-events.sqlite.zst
  --ref 26218741 --level 22 --ours E/i1903br-set22/bots-events.sqlite.zst
  the first with `--window gather:1`, with `--window 100.3-400.7`, and with `--party` naming two parties (the suffixes a report prints)
  --ref 27700909 alone (no --ours)
  an old archive: --ref 26968381 --level 0 --ours /home/accoleon/wowmidnight-runtime/cache/telemetry-zst/325ca526353bdc07/bots-events.sqlite
where E = /home/accoleon/wowmidnight-runtime/evidence (read only). Commands without these options: their nearest equivalents. No command may be slower than main's on the first
three. The host is shared with running game servers: at most two comparisons at a time, under `nice`; no test command over 9 minutes.

Boundaries: do not edit archive.py, places.py, phases.py, gathers.py, stretch.py, byplace.py, forks.py, logevents.py or tools/mplus-run (another part of the item changes them). `frames.py` and
`sides.py` only by adding functions. Code comments in the present tense say what the code does or a reason it cannot show: no item numbers, dates, or story of the change. Plain words, the
project's names. Python house style: docs/python-tooling.md. No edits to docs/, README, skills, CLAUDE.md or AGENTS.md. Write no memory. Do not push, do not land.
Commit on your worktree's branch, message ending with the line `Co-Authored-By: Claude <noreply@anthropic.com>`, and report: branch and commit, each command with its `same` lines (times
included), every remaining Python loop over rows and why, allowed differences found, anything not done.
