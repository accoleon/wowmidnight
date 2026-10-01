# The slice agent, measured (2026-10-01 audit of 97 recorded spawns)

What a `wow-slice` subagent actually costs, where its wall clock goes, and which of the three surfaces
around it (`wow_stack`, `stack.sh`/`dev-loop.sh`, the agent's own prompt) were spending it. The
measurements come from the harness's own records, not from instrumenting anything:

* **the spawn transcripts** — `~/.omp/agent/sessions/-wowmidnight/<session>/<Agent>.jsonl`, the 97
  subagent sessions whose stored system prompt is the `wow-slice` agent body (2026-09-29 → 2026-10-01);
  tool-call spans, result bytes and timings are all in there;
* **`~/.omp/stats.db`** — the per-API-call token/latency rows, for the 14 of those sessions whose
  `session_file` still resolves;
* four read-only scouts over `stack.sh`, `dev-loop.sh`, `client.sh` and the tool sources.

Nothing here is current guidance for how to *drive* a slice — that is
[`docs/dev-stacks.md`](../dev-stacks.md) and `AGENTS.md`.

## The budget, per slice agent

| | value |
|---|---|
| spawns | **97**, wall clock 39.2 h total, **median 24.4 min**, max 85.8 min; 6 over the 50-minute cap |
| tool calls | **15,488** (median 163 per agent); **1.25 calls per assistant turn** — 76% of turns issue one |
| tool time | **21.1 h (54% of wall)**, of which **4.6 h is `sleep` inside `bash`** (the live A/B arms) |
| model time | **18.1 h (46%)**: 155 calls/agent × **4.70 s** (ttft 1.52 s, **874 output tokens/call**) |
| context | final **852 KB ≈ 213k tokens**; **58 MB re-sent per agent**; 6.53 GB across the 97 (~1.6 B tokens) |
| context mass | thinking 32% · `read` results 20% · bash results 16% · bash args 7.5% · edit args 5% · `wow_stack` args 4.1% |
| price | 99.4% cache hit, **$0.249 per agent** — tokens are not the problem, turns are |

Tool census (`n`, total, median per call):

| tool | n | total | median | what it is |
|---|---|---|---|---|
| `bash` | 6,957 | 410.6 min | 0.0 s | 3,114 text extraction, 658 sleep/wait, 5,036 carrying a `cd` prefix |
| `wow_stack` | 2,576 | 342.0 min | 0.7 s | see the ops below |
| `read` | 2,271 | 15.7 min | 0.0 s | mean result 4.8 KB |
| `edit` | 1,266 | 0.3 min | 0.0 s | 248 of them `write` |
| `wow_client` | 1,217 | 83.9 min | 0.6 s | `type` 401, `shot` 384, `launch` 37 |
| `wow_db2` / `grep` / `wait` | 259 / 399 / 153 | 11.9 / 5.7 / **389.5 min** | — | `wait` = waiting on background jobs (6.5 h) |

`wow_stack` ops: `console` **662 calls, 10.0 s median (1.9 h)** · `build` 146, 21.9 s · `new` 117, 26.9 s
· `up` 127, 17.8 s · `rm` 87, 6.8 s · `logs` 230, 0.0 s · `db` **837, 0.04 s** (the cheap op, and the most
used after `console`).

## What a spawn starts with

The stored `session_init.systemPrompt` is the same shape in all 97: **21,149 B ≈ 5,267 tokens**, of which
the harness scaffolding is 2,127 (40%), the `wow-slice` body 1,062, the caller's `context` ~830
(variable), the skills index 337, the workstation block 302 and the `xd://` catalog 226. The four
`wow_*` tool schemas add 1,446 tokens (`wow_stack` alone 707, 27 parameters).

**`AGENTS.md` is not injected into a task subagent** — the harness drops any inherited context file named
`agents.md` — so `<repo-rules>` appears in **0 of the 97** prompts and AGENTS.md was read by hand in 8 of
97 spawns. The agent def therefore carried no slice-safety rules at all before this landing.

## Defects the numbers exposed

1. **`wow_stack logs` could not answer the question it exists for.** With a filter it read a fixed
   **20,000-line tail window** (`wow_stack.ts`); slice `Server.log`s measured **63k lines to 1,307,730**
   (`pathbudget246`), so the answer was silently drawn from the last 1.5% of the log. Agents worked
   around it 1,077 times with bash `grep` (~11/agent), and 9% of `logs` calls returned empty.
2. **`console` always paid its whole hold**: `printf … | timeout <wait> script -qec 'docker attach …'`
   burns `wait` (default 8 s) whether the command answered in 0.2 s or not — 662 calls, 10.0 s median,
   with agents hand-tuning `wait` from 2 s to 110 s.
3. **Turn count, not tool time, is the lever nobody was watching**: 12.1 min of the 24.4 min median is
   model round trips, and 76% of turns issue a single call.
4. **`new` failed 22% of the time** (`error: branch 'bots' already exists`, 26 of 117) because `rm`
   keeps an un-integrated branch — with an error that said neither where the branch came from nor how to
   proceed.
5. **Builder accounting was wrong in the expensive direction.** `JOBS = 28 / (running *-builder
   containers)`, floor 8 — and builders are `sleep infinity` containers that were **never stopped**, so
   four live slices pinned *every* build to 8 jobs on a 32-thread host, and a concurrent build jittered
   a running A/B arm.
6. **32% of slices leaked**: 31 agents left one stack alive, 3 left two (37 of 117 created); 6 agents
   overran the 50-minute cap, which is a hard kill with no teardown — each leftover holding a datadir,
   three containers and a builder.
7. **The `wow-slice-briefing` skill (managed) carried 8 claims contradicted by the repo**: pre-09-30
   `stacks/<name>` paths, "keeps the archived logs" (no archive since 2026-10-01), the superseded
   manual guide-import trap, the retired `instance run: … N kill(s) …` format, and a spawn recipe with
   no `solutionSpace`.
8. **Cheap already, left alone**: `db` (837 calls, 0.04 s), `status`, deploy (0.65 s), and the tokens
   themselves (99.4% cache hit).

## Decisions (user, 2026-10-01 — answers verbatim)

| question | answer |
|---|---|
| objective | "Wall clock per slice first" |
| scope | all four: agent def + briefing skill; `wow_stack`/`wow_client` tool fixes; `stack.sh`/`dev-loop.sh` trims; slice janitor |
| `logs` op | "Full-file scan with head/tail/count" |
| `console` op | "Early-return on output idle" |
| turn batching | "Require it in the loop section" |
| `AGENTS.md` not injected | "Compact block in the agent body" |
| briefing skill | "Rewrite it against current docs" |
| builders | "Stop the builder at cycle end + count only busy ones" |
| `new` trims | "Trim all three" |

## What landed

| surface | change |
|---|---|
| `.omp/tools/wow_stack.ts` | `logs` with `grep` is a whole-file `grep -a` with `match=tail\|head\|count` (`count` = one count per top-level alternative, computed in one call); `console` watches the pty and returns when the output has been quiet for ~1.2 s, then strips the `TC> ` echo/prompt frame; `rm` gained `staleHours`; descriptions updated |
| `.omp/agents/wow-slice.md` | a `<contract>` block (the four rules a slice can break, since AGENTS.md never arrives), a required **batch your calls** rule in `<loop>`, the new op semantics, and "reap before your last turn" |
| `~/.omp/agent/managed-skills/wow-slice-briefing/SKILL.md` | rewritten against current docs: the three traps that still bite, the `solutionSpace` spawn contract, the reap instruction, the current `instance run` format, `rm --stale`, and the guide-check replacement for the import trap |
| `stack.sh` | `new`: the guides are checked by `CHECKSUM TABLE` on both sides (0.23 s) and imported **only when they differ** (the common path skips an 83 MB dump+insert); the second helper container (a `du` for one info line) and the closing `cmd_status` probe set are gone; the branch-collision error now names all three ways out. `list` prints each stack's **age**, flags the stale ones (`STALE_HOURS`, default 6) and names orphaned builders. `rm --stale <hours>` reaps every stack older than that, keeping any with bots online |
| `dev-loop.sh` | `builder_jobs` divides 28 by the **builds in flight** (a host-visible `.dev-loop-building` marker with epoch + pid, written by `build`; a dead pid is stale and ignored) instead of by running containers; the builder is **stopped at the end of every cycle** and restarted by `ensure_builder` (~0.5 s) |

## What was verified, and how

* `logs` (fresh `omp -p` process, fixture log of 3,000 lines with a marker at line 7): `match=count` →
  `1000 bucket=beta`; `alpha|gamma` → two counts of 1,000 each; `match=head lines=2` → lines #1 and #4
  (**from the start of the file**, which the old window could not reach); default → the last two matches;
  a pattern with no match → `0 nomatchatall-xyz`; `marker-7$` → `1`.
* `new` on slice `stackverify`: the ordered output is `mysql: … filesystem gained 70 MiB …` →
  `compiled guides are already current (checksum 854208095,…) - no import needed` → one boot
  (`waiting for … ok (boot line, 10s)`) → the two new closing lines, with
  `Bot guide content levels: 808 guide(s) resolved from 32262 step row(s)` in the log proving that boot
  read the guides.
* `console` mechanism, same container, same command: **1.543 s** (watchdog) vs **10.020 s** (the old
  `timeout 8` shape, which overran its own cap by 2 s), both with a complete `server info` block. Driven
  end to end through **five fresh `omp -p` processes** on slice `consolev` (`server info`, `saveall`,
  `bots list`, `uptime`, and a bogus command with `wait=2`): every answer came back complete and
  unframed - the `TC> <command>` echo line and the trailing bare `TC> ` prompts are gone from all five,
  and the last run's residual prompt token glued to the first output line
  (`TC> TrinityCore rev. …`) is stripped too (the server emits prompt and text with no separator). Wall
  times 5.9-10.5 s are *nested-omp* wall clock (~4.5-5.5 s of startup and inference), not the console hold.
* builder: `docker inspect -f '{{.State.Running}}' wow-stackverify-builder` → `false` immediately after
  a build; the next cycle restarts it.
* `builder_jobs`: 1 / 2 / 3 builds in flight → `-j28` / `-j14` / `-j9` (the first cut forgot to count the
  calling build — three compiles printed `-j14`, i.e. 42 threads on 32 — found by the verification slice
  and fixed). Re-confirmed on `consolev` with the live stack's own builder container Up in both runs:
  `-j14` with one marker, `-j28` without, i.e. the divisor is marker-driven, not container-driven.
* `list` prints the AGE column (`stackverify 0h`); `rm` leaves no container, no worktree and no log
  archive; `new` with a kept branch prints the three-ways-out error verbatim.

**One measurement caveat, and it will bite the next verifier too:** the tool module is loaded once per
`omp` process, so a subagent spawned from a session that started *before* an edit still runs the old
module (observed twice: `match=count` ignored, `rm staleHours` rejected, while the same calls in a fresh
`omp -p` process were correct). Tool edits are therefore verified with a fresh process, never with an
in-session spawn.

## Left on the table (measured, deliberately not taken)

* **The 27-parameter flat schema.** Every call serialises all of them, 86% of the argument bytes are
  `null`s — 0.70 MB of the 0.82 MB of `wow_stack` arguments, which is 3.5% of all re-sent bytes. At a
  99.4% cache hit that is about a cent per slice, and the alternative (a 13-branch `discriminatedUnion`)
  goes through the OpenAI strict-mode normaliser, which inlines branches and makes every remaining
  property required-nullable; a malformed call costs a whole turn, which is the thing being optimised.
  Deferred on purpose, not overlooked.
* **The A/B arms' own waits** — 4.6 h of the 39.2 h (28%), plus 6.5 h in the `wait` tool. That is the
  measurement, not overhead; the house unit is a 450-500 s arm and "one live run at a time" is a rule.
* **Thinking** is 32% of the re-sent context and ~870 output tokens per turn on the recorded average;
  `minimal` would cut model latency but **could not be measured** (below) — so the role stays `low`.
* **The boot gate** (11.5 s of a 16.6 s one-TU cycle) is real work, and the linker is still bfd (no
  `ld.lld`/`mold` in the builder image).

## The think-effort question (2026-10-01 — asked, measured, and still open)

The user's answer was "keep `low`; measure `minimal` on one slice first". Three routes were tried; none
produced a `minimal` arm, and each failed for a different structural reason - which is itself the
finding:

| route | what happened |
|---|---|
| flip `modelRoles.wow-slice` to `:minimal`, spawn from the running session | the child's own `thinking_level_change` row reads **low**: the project config, like the tool modules, is loaded once per `omp` process |
| `omp -p … --thinking minimal` | four single-turn runs, all recorded **low** - the CLI flag did not move the recorded level |
| flip the role **and** spawn from a fresh `omp -p` process | the child recorded **high**: it inherited the spawning session's level, i.e. the role's `:minimal` suffix did not resolve |

So a `minimal` arm needs the effort mechanism to apply at all before it can be compared. Until then the
switch is untestable and the role stays `low` (what the user answered).

The three arms that *did* run - the same brief each time (create a slice, append one string to a log
line, build, prove it live, commit, reap), all three reaped, ~1.5 min of wall clock each:

| arm | recorded level | model calls | out tokens/call | reasoning/call | median call |
|---|---|---|---|---|---|
| `ThinkAb` | low | 13 | 272 | 45 | 1.47 s |
| `ThinkAbLow` | low | 16 | 308 | 100 | 1.63 s |
| `ThinkAbMin` | **high** | 3 | 364 | 3 | 2.16 s |

Two things this settles. **Task shape dominates per-call output** - 272-364 tokens on a mechanical loop
against the 969/call average of the recorded 97 (which were long A/B debug sessions) - so one arm's
per-call figure cannot be extrapolated into a slice budget. And **the recorded `thinking_level_change`
row in the child's own transcript is the only proof of which effort a spawn actually ran at**; a config
edit, a CLI flag and a role string are each unreliable on their own (the first two were provably inert
here, the third silently fell back).
