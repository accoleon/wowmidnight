# `.omp/config.yml` — the narrative behind the live policy (moved 2026-10-03)

The measurements, alternatives and dates that chose each setting, moved verbatim out of
[`../../.omp/config.yml`](../../.omp/config.yml) on 2026-10-03 (the config file became values-only
plus a one-line pointer per block; the file no longer carries its own history). **Nothing here is
current guidance** — the live settings are the config file; this is the *why*.

The original policy was decided 2026-09-29 (the ledger's round 9: `local://lfg220-decisions.md`),
aimed at agent and subagent efficiency in *this* project: a C++ game server edited through slices, a
docs-heavy repo whose records are the review surface, and heavy parallel subagent use with long live
runs. Related history: [`slice-agent-audit-2026-10-01.md`](slice-agent-audit-2026-10-01.md) (the
`wow_slice` effort default), [`db-memory-2026-10-03.md`](db-memory-2026-10-03.md).

## modelRoles

- **wow_slice** — the `wow_slice` task agent (`.omp/agents/wow_slice.md`), renamed from `slice` on
  2026-09-29 so the agent's name cannot be confused with the noun (a slice stack), and to the
  underscore form on 2026-10-01 so every agent and tool id in this project reads the same way
  (`wow_stack`, `wow_client`, `wow_db2`, `wow_sql_migration`, `wow_framework`). Slice work is
  mechanical: stand the stack up, edit the worktree, build, read bounded logs, commit, tear down.
  Flash at `low` is what that costs least while still following the checklist; a slice that turns
  into real debugging gets `high` **per spawn** (`task.enableEffort`), not by editing the file.
  **The `low` is the default and the caller is the only lever (measured 2026-10-01).** With
  `effort` omitted a spawn runs at the agent's own `thinkingLevel` (`low`); `effort: "lo"` gives
  `low` and `effort: "hi"` gives `high` — verified by three same-brief spawns from one `high`
  parent. Nothing here can enforce the choice, so the rule is a habit: **omit `effort` for the
  mechanical loop and pass `hi` only when the brief is a debugging task**. Of the 88 recorded
  `wow_slice` spawns, 76 ran `high` because the caller passed it, and thinking is ~32 % of the
  context re-sent on every one of a slice's ~155 model calls (the audit in
  `docs/history/slice-agent-audit-2026-10-01.md`), so the over-ask is the whole cost.
- **scout** — read-only codebase research; cheapest useful model.
- **advisor** — reviews every completed turn (`advisor.enabled`); `low` keeps it cheap while still
  able to read a diff.
- **smol / tiny / memory / judge** — the *unset* roles resolve `@smol` -> `@default`, i.e. the
  high-effort model, and `judge` runs `find`, TTSR rule judging and commit-message drafting.
  Pinning them to `flash:minimal` makes background work nearly free.
- **web** — the `web_search` chain's primary. Was `web/duckduckgo` (the free scraper, and it
  answered the setup wizard's question); switched 2026-09-29 to the Codex **grounded** search,
  which bills the ChatGPT subscription already logged into `agent.db` instead of a scraped SERP —
  an answer plus citations rather than ten raw links. `gpt-6-luna` is the cheapest of the nine
  codex models that declare the `codex` grounding (nom. 0.1/0.5 per Mtok, measured 9.7 s per
  query). Codex ignores `recency` and re-emits `site:`/`after:` into the query text; the
  credential-free engines that follow in `retry.fallbackChains.web` still cover a Codex failure.
  One-off override without touching the file: `omp search --model openai-codex/gpt-6-luna "…"`
  (in-session `web_search` has no per-call model field — it follows this role).

## task

- **enableLsp** — subagents get code intelligence: a slice writing C++ learns a signature from
  clangd instead of from a ~25 s build-error cycle (2026-09-29: `GetContentTuningData` takes
  `std::span<uint32 const>`).
- **enableEffort / maxEffort** — a per-spawn reasoning effort, so `low` for mechanical work and
  `high` for "debug the dungeon run" without editing the file; `maxEffort` stops a stray `max`
  from spending 32k thinking tokens.
- **showResolvedModelBadge** — see which model a subagent actually ran (cost/quality attribution,
  and a mis-resolved role shows up immediately rather than after the fact).
- **maxRuntimeMs / maxConcurrency** — a slice legitimately runs two 500 s live A/B arms (the 218
  wipe cascade), but a *wedged* subagent must not run all night: 50 min wall clock, and 10
  concurrent workers because every slice owns its own worldserver container and database clone.
  (The comment formerly said "6 concurrent workers" beside `maxConcurrency: 10`; corrected
  2026-10-03.)
- **prewalk** — the bundled generic `task` agent plans on its own model, then switches to the
  cheap one at the first edit (long mechanical tasks: roadmap folds, data batches).

### task.isolation — three generations of the decision

Decided 2026-09-29, rounds G+H: a subagent opting in with `isolated: true` gets its own CoW copy of
the checkout and returns a patch. The **decided class is exactly the outer repo's `tools/**` and
`dev-tools/**`** — the compiler trees a slice may not own (its worktree is a worktree of the
*trinitycore* repo) and where two concurrent writers otherwise clobber hunks in the single shared
checkout. `.omp/tools/*.ts` is deliberately **excluded**: a broken workflow tool does not error at
the call site, it silently drops its `xd://` device (an unescaped backtick in
`lib/framework/wow_integration.ts` cost an hour on 2026-09-29), so those stay main-session-only.
`apply: false` is deliberate too: nothing an isolated agent produces touches the checkout by
itself — the patch is reviewed, in keeping with the integrate -> publish -> promote gates. Never
used for slice work: slices already own a worktree, a reflinked `characters` DB and portless
containers, which isolation cannot provide.

**MEASURED 2026-09-30 (the round-G trial and its two retests): `isolated: true` does not work in
this checkout yet** — see the `isolation.backend` block below for the three attempts, the exact
FICLONE error and the two real fixes (both outside a config edit). **Decided 2026-10-01 (round 2 of
the build-tooling audit, verbatim: *"Add a `wow_isolate` tool"*): the backend stays off and the
isolation a worker gets is `wow_isolate`** — a `git worktree` of this repo at
`.omp/worktrees/<slug>`, measured 30 ms / 13 MB / 355 tracked files, because it carries the commit
and no ignored tree at all. The copy backend cannot be fixed from here (omp is a compiled ELF,
`sudo -n` is unavailable, and moving the runtime trees behind symlinks would alias the live datadir
through `stack.sh`'s `cp -a` clone sites). So: do not spawn `isolated: true`; a worker that must
not touch the shared checkout gets one from `wow_isolate op=create name=<slug>` (it edits
`tools/**`, `dev-tools/**`, `docs/**`, `.omp/**` and runs the checks that need no runtime), and a
worker that needs no edit at all hands back a diff as before.

**SUPERSEDED 2026-10-01 (item 318, measured in this checkout): `isolated: true` WORKS again**, and
what blocked it was exactly "real fix 2" below — the runtime trees moved behind symlinks. Before,
the mirror walked `mysql/` (uid 999, EACCES -> `FICLONE … auto.cnf`), `client/` 128 GB, `data/`
30 GB; now it reflinks the checkout in ~26 s and the runtime names arrive **as the symlinks
themselves** (`lrwxrwxrwx … -> /home/accoleon/wowmidnight-runtime/mysql`), so the datadir is never
opened. Measured in a fresh `omp -p` spawn: `pwd -P` = `/home/accoleon/.omp/wt/<id>/m`, its `.`
inode 53678345 != the live checkout's, a `touch` of a new file landed **in the mirror and not in
the checkout**, and a tracked edit in a tiny probe repo did not reach the parent (`apply: false`
holds — the patch goes to `~/.omp/agent/sessions/<session>/<Agent>.patch`). Cost, measured: ~26 s
wall and 20 GB *apparent* per mirror at **0.00 B exclusive** (`btrfs filesystem du -s`), because
the mirror is reflinked — 18 GB of that is `third-party-cores/`. Two caveats: (1) the mirror
**persists after the spawn** (`~/.omp/wt/<id>/m` was not reaped — 2 spawns left 2 mirrors;
`rm -rf` them: they are not registered `git worktree`s, so `git worktree prune` never sees them);
(2) the reflink copy walks *ignored* entries and aborts on a non-regular file — a gitignored FIFO
in the probe repo produced `unsupported file type in reflink source: …/heavy_pipe`. So for a worker
editing `tools/**`/`dev-tools/**`: `isolated: true` is a real FS sandbox that also carries the
ignored paths, at ~26 s plus a mirror to delete; `wow_isolate` stays the 30 ms option when the
worker needs only the source tree.

**DECIDED 2026-10-01 (user, verbatim: *"Per task — mirror when it must run, worktree for
source-only"* and *"Yes — session-start hook deletes `~/.omp/wt/*` older than 2 h"*):** the routing
is per task — `isolated: true` when the worker has to *run* something (its mirror carries the
ignored runtime symlinks, so `data/` and the rest resolve), `wow_isolate` for a source-only edit
(30 ms); and `.omp/hooks/pre/wt-reaper.ts` deletes stale mirrors at session start (>2 h, and only a
mirror *of this repository* — it tests for `m/stack.sh`, so another project's in-flight mirror
survives). Verified by fixtures: a stale owned mirror reaped, a fresh one and a foreign one kept.

## isolation.backend (the `isolated: true` copy backend)

**MEASURED 2026-09-30: isolation does not work in this checkout yet, for a reason no backend
setting fixes.** Three spawns: (1) `auto` -> `FICLONE …/mysql/auto.cnf: Permission denied` in
7.3 s; (2) after the switch was written in the wrong place (under `task.isolation`, where the
schema has no `backend` key, so it ran `auto` again) -> the same error in 8.6 s, which is the
misconfiguration, not a verdict; (3) with `cfg://isolation/backend` reading back `overlayfs` ->
**the same FICLONE error in 8.9 s**, i.e. the PAL resolved past the overlay hint and cloned
file-by-file again ("walking the candidate list when a backend is unavailable").

The obstacle is the *source*: the mirror copy is not gitignore-aware, so it walks the whole
checkout, and `mysql/` is a live MySQL 8 datadir (uid 999, mode 0640, gid `adm` — this user is not
in `adm`, so `head -c1 mysql/auto.cnf` -> EACCES) while the other ignored runtime trees are
`client/` 127 GB, `data/` 30 GB, `logs/` 5.7 GB. The repo root is **not** a btrfs subvolume
(`btrfs subvolume show .`: "Not a Btrfs subvolume"), so no subvolume-snapshot backend applies, and
no exclude/skip knob exists in the settings schema. Real fixes, both outside a config edit: make
the datadir readable (root: `usermod -aG adm accoleon` — but the copy then still walks ~165 GB of
ignored trees per spawn), or move the runtime trees out of the checkout and mount them where the
compose files expect them. **2026-10-01 (round 2 of the build-tooling audit): the isolation a
worker gets instead is `wow_isolate`** (`.omp/tools/wow_isolate.ts`) — a `git worktree` of this
repository, 30 ms / 13 MB / 355 tracked files, holding the commit and no ignored tree: exactly the
~165 GB the copy backend cannot skip. Its worktree is a source-edit surface, not a runnable stack
(a worker that needs a real server run is a `wow_slice` job).

**`wow_isolate`'s own caveat, measured 2026-10-01** by a `task` worker asked to edit a root-repo
file with the shared checkout off limits: a `git worktree` carries **committed** files only, so a
file that is still untracked in the checkout (`tools/stack/runtime-trees.sh` at the time) is simply
*absent* inside the isolate — copy it in first (`cp <path> .omp/worktrees/<slug>/<path>`), or the
edit is made against nothing. The worker reached for the tool unprompted (`read xd://wow_isolate`
succeeds — it is a device, not an inlined tool) and its plan was otherwise the intended one:
create -> edit -> hand back a diff or a commit -> `op=remove`.

## advisor

The advisor is a second model reviewing every completed turn. This project's work is
high-consequence (C++ in a game server, live DB writes, a patch series others build on) and runs
long autonomous stretches with many subagents.

Measured 2026-10-01 over the 35 advisor-enabled sessions ($8.21 advisor vs $19.55 primary +
$34.14 subagents = 13.3 % of spend): the spend was never the problem, the volume was. 559 notes
were injected, 496,856 chars ~= 124k tokens — 35 % of the primary's own visible text (34-47 % in
the heaviest sessions) — and only ~45 % of note batches drew any visible response (258 inert;
`blocker` alone was 91 %). The value sits in `blocker`/hard-`concern` about irreversible or
expensive mistakes; the rest was verification the primary performs anyway plus nits. Hence `1`, and
`.omp/WATCHDOG.md` scopes what is worth raising at all. Raise it again only with a new measurement.

## memory / autolearn

- **memory** — cross-session recall, *local*: SQLite + local embeddings, no API key. The project's
  method is durable written records, and the lessons it keeps re-learning (patch numbers are
  immutable; a slice agent never writes outside `stacks/<slice>/`; a new `Bot.*` key the code reads
  must be in the live conf or the worldserver floods `Missing name …`) belong in recall, not in
  another re-derivation.
- **autolearn** — after a stop, nudge a capture turn: lessons to memory plus managed skills under
  `~/.omp/agent/managed-skills`. This repo works by skills and its workflow keeps gaining rules, so
  let that accumulate; `autoContinue: false` keeps it a passive reminder rather than an extra turn.

## compaction

Long sessions: save the generated handoff document to markdown, where this repo's own handoff
record lives (`docs/history/roadmap-handoffs.md`).

`thresholdTokens` (added 2026-10-01). Unset, `thresholdPercent`/`thresholdTokens` are both -1,
which is legacy reserve-based behaviour — and against `deepseek-flash`'s **1M** window that meant
compaction effectively never fired before ~750k. Measured over the provider's whole history
(`.omp/../stats.db`, 40,408 requests, 8.81B prompt tokens): avg prompt 218k, median 190k, p90 420k,
p99 753k, max 850k; requests over 100k = 76 % of them, holding 94 % of all prompt tokens; capping
every prompt at 150k would remove 43 % of prompt tokens, at 200k 31 %, at 300k 15 %. Prompt tokens
are ~60 % of the bill (cache-read $30.64 = 46 % + cache-miss $9.46 = 14 % of $67.30), so this is
the only large lever left: caching is already at 98.5 % hit and `cost_no_cache_input` shows the
cache is worth 96 % ($1,649.61 -> $67.30). 250k is the compromise — it keeps long slice/roadmap
work legible while deleting the 400k+ tail. The tradeoff is real: compaction costs one
summarisation call and discards older detail, so re-derive the number from
`~/.omp/agent/ds-cache-stats.jsonl` (per-request `cacheRead`/`input`) after a week rather than
trusting this estimate. Signal that it is too tight: rising cache-miss tokens from re-reading files
the summary dropped.

## retry

Cross-provider fallback (added 2026-10-01, the same audit). `retry.fallbackChains` defined only
`web`, so a `deepseek` 5xx/429 had no escape: `retry.modelFallback` was true but nothing to fall
back *to*, and the run just burned `maxRetries: 10` on the same endpoint. Tier-2 here is the
ChatGPT Plus subscription already authed in `agent.db` (`openai-codex` oauth), so the fallback is
free at the margin instead of paying a second API. Deliberately **not** OpenRouter: it charges
5.5 % on credits / 5 % on BYOK and gives no passthrough guarantee for DeepSeek's 50 % off-peak
schedule, so it is the wrong tool for cost — only for provider reach.

**DeepInfra-as-peak-overflow: researched 2026-10-01, rejected on measurement.** The idea was a
shell wrapper that picks a `--config` overlay by UTC clock and sends peak-hour traffic to a
DeepInfra `deepinfra/deepseek-ai/DeepSeek-V4.1-Flash` entry (Flex tier, `compat.extraBody:
{service_tier: flex}`). The mechanism works — `--config` outranks this file and was verified live
(`omp models --config <overlay with disabledProviders:[deepseek]>` drops the provider) — but the
economics do not. DeepInfra Flex is $0.16 / $0.0048 / $0.48 per M (miss / cache-hit / output) vs
DeepSeek off-peak $0.15 / $0.003 / $0.60, so Flex **loses on the dominant cache-hit line and never
beats off-peak**. Replayed over the provider's own history (stats.db, 39,444 flash requests, 8.57B
cache-hit tokens at h=99.4 %): actual $64.74, all-off-peak $56.14, **Flex $67.47**, Standard
$84.34, Priority $126.51. Restricted to just the peak-window traffic it targets (5,789 requests):
peak $17.21, **shifting it off-peak $8.60**, Flex $10.61 — so Flex loses to a free scheduling
change by 23 %. It also queues up to 10 minutes and can return 429, which is fatal for a
median-135-call sequential agent loop. **Use the off-peak calendar instead.** Windows, if the
no-config route is ever wanted: peak is Mon-Fri 01:00-04:00 and 06:00-10:00 UTC = 18:00-21:00 and
23:00-03:00 PDT; everything else, plus weekends and Chinese public holidays, is half rate (omp's
catalog models only weekday+minute, so it shows `↑` through e.g. the 2026-10-01..07 golden week
while DeepSeek actually bills `↓`).

## tools (inline device schemas)

Inline the most-used project tools' schemas in the system prompt (saves a `read xd://…` round trip
each session); `xdevInlineDevices` applies in this mode, hence "builtins" rather than "catalog".
`wow_live` joined 2026-10-01 (the audit that created it): the live stack was the only surface with
no tool, and `bash` reached it for ~15 % of the main session's calls.

Changed 2026-10-03 (the tooling-simplification audit): the list dropped `wow_db2` and `wow_client`
— both are slice-agent tools, and each inlined device schema costs ~0.9k tokens in *every* prompt
including subagents; they load on demand (`read xd://wow_db2`). The remaining two are the
main-session workhorses.

## edit

The edit wire contract. DeepSeek is in the harness's model-family fallback list, so the default
`hashline` mode resolves to `replace` here (`omp://tools/edit.md`) — ONE hunk per call, which is
why agents routed around it: 690 recorded `python3 - <<PY` calls in the 2026-09-29..10-01 window,
232 of them writing files (92 ROADMAP.md, 39 client.sh, 33 AGENTS.md). `apply_patch` carries
multiple files and hunks in one call. Decided 2026-10-01 ("flip it and measure on one file") — the
measurement is the `docs/history/` note for this change; revert this line if the mode turns out to
be less reliable for this model.

## Deliberately NOT enabled

Rationale kept from the earlier configuration:

- **browser** — no Chromium surface in this project's verification loop; the game client is driven
  through the wow_client tool, not a browser.
- **debug** — C++ is debugged with gdb/printf inside the containers, not DAP.
- **ida** — no IDA install.
- **astEdit/astGrep** — edits are .patch files and C++; structural rewrite has had no use.
- **goal/plan** — ROADMAP.md and the decision ledger are the plan; plan mode is not used.
- **eval.tools** — no eval-defined tools are exposed to subagents.
- **secrets** — decided off 2026-09-29: a private local realm with no external reach.
- **github** — no fork remote; the patch series is the shipped artifact.
- **autolearn.autoContinue / advisor.syncBacklog("off")** — no extra waiting or hidden turns.
