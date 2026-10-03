# dev-stacks.md — the narrative and duplicates moved out (2026-10-03)

`docs/dev-stacks.md` is the operational reference for per-slice stacks. These sections were moved here
verbatim: they were history, or a second copy of a file that owns the rule. Nothing below is current
guidance — for the stack operations read [`docs/dev-stacks.md`](../dev-stacks.md); for the slice contract,
[`AGENTS.md`](../../AGENTS.md) and [`.omp/agents/wow_slice.md`](../../.omp/agents/wow_slice.md); for the
workflow gates, [`framework/README.md`](../../framework/README.md).

---

## Why this exists

On 2026-09-26 three **independent** slices (0075 LFG random pool, 0076 path-spline fix, 0077
item-sourced quests) had to be serialized by four shared resources: the single `trinitycore/`
working tree, the single dev-loop builder container, the single live `worldserver` (with its 20-bot
pool and its `characters` DB), and the single `framework/work.sh publish`. A slice stack removes all four.

---

## Handing a slice to the `wow_slice` agent (one slice per agent)

The workflow above is what the project **`wow_slice` agent** (`.omp/agents/wow_slice.md`) encodes, so a
slice is a *handoff* instead of a checklist. Its tools (`wow_stack`, `wow_client`, `wow_db2`), the
`modelRoles.wow_slice` role and its prompt live in that agent definition — model+effort is
`deepseek/deepseek-flash:low` in `.omp/config.yml`, the tool `.omp/tools/wow_stack.ts` — and the
contract the slice works under is `AGENTS.md` itself (*Slice layout*, *Safety contract*, *Work routing*).

**Spawning it: leave `effort` unset.** The agent's own `thinkingLevel` is `low` and that is what an
omitted `effort` resolves to (measured 2026-10-01: from one `high` parent, three identical spawns with
`effort` omitted / `"lo"` / `"hi"` ran `low` / `low` / `high`). So `modelRoles.wow_slice` and that
frontmatter field already carry the cheap default, and the *caller* is the only lever — `effort: "hi"`
is a deliberate escalation for a debugging brief, not a habit. 76 of the 88 recorded spawns ran `high`
because the caller asked for it, and thinking is ~32% of the context re-sent on every one of a slice's
~155 model calls (`docs/history/slice-agent-audit-2026-10-01.md`); `task.maxEffort` stays `high` so a
debugging slice can still escalate.

**The two live-surface mutations are refused from a slice.** `wow_framework op=integration.integrate` and
`wow_framework op=promotion.promote` write `bots` and re-stand the **live** stack, so `wow_framework`
refuses those two ops when it detects it is running inside a subagent session (`.omp/tools/lib/subagent_guard.ts`,
which reads the session's own `session_init` record); `report`/`check` stay available to a slice. This
is an affordance guard, not a sandbox — a slice also holds `bash`, so its prompt still carries the
boundary — and it exists because an agent's `tools:` list cannot express it: project custom tools are
auto-enabled into every unrestricted session whatever that list says.

Three things the tool exists to prevent, all measured: `stack.sh logs`/`console` never return
(`tail -f` / `docker attach`), `stack.sh exec` is `-it` and dies on any non-tty caller, and
`./dev-loop.sh` **without** `--stack` deploys into the live stack. The agent therefore never runs
`framework/work.sh`, never `docker compose` against `docker-compose.yml`, and uses `template` only when the
task asks (it stops the live worldserver for ~20 s). A task's new `Bot.*` key goes into the slice's own
`configs/worldserver.conf` **and** the slice tree's `worldserver.conf.dist`, never the live pair — a key
the code reads and the conf lacks floods `Missing name …` (2026-09-29: a slice's `Bot.Dungeon.Wipe*`
keys were written into the live conf and swept into a records commit by a blind `git add -A`; they were
reverted).

Two facts from the 2026-10-01 audit of the **97 recorded slice agents** (2026-09-29 → 10-01) shape that
prompt, and both are worth re-checking before the next one — the full census, the tool/context tables
and the decisions are in [`docs/history/slice-agent-audit-2026-10-01.md`](slice-agent-audit-2026-10-01.md):

* **AGENTS.md is not delivered to a task subagent** - the harness drops any inherited context file named
  `agents.md` - so the four rules a slice can actually break are repeated in the agent's own `<contract>`
  block. Slice agents almost never read it otherwise (8 reads in 97 spawns).
* **Half of a slice's wall clock is model round trips**: 39.2 h of agent time over 97 spawns, 21.1 h in
  tools (4.6 h of that the live A/B arms' own waits) and 18.1 h in 155 model calls at 4.70 s each - and
  only 24% of turns carried more than one tool call. The loop section therefore requires independent
  calls to be **batched into one turn**, and `wow_stack logs grep=…` is a whole-file `grep -a` with
  `match=tail|head|count` rather than the bounded 20k-line window it used to scan (the slice
  `Server.log` has measured 63k-1.3M lines; 1,077 of the recorded `bash` calls were hand-rolled
  log greps, and 9% of `logs` calls came back empty).

---

## The `wow_slice` agent contract lives in `AGENTS.md`

The contract is [`AGENTS.md`](../../AGENTS.md) — *Slice layout*, *Safety contract* (items 3 and 6), *Work
routing* — and the pre-compaction bytes it replaced are kept verbatim in
[`docs/history/agents-verbatim-2026-09-30.md`](agents-verbatim-2026-09-30.md) (lines 293-446,
plus the two same-day path moves). This file carried a third, 165-line copy (extracted here 2026-09-30);
it was removed so each rule has one owner — `AGENTS.md` for the contract, `docs/history/` for its
verbatim early wording, `.omp/tools/*` for each tool's own report. Four details that existed only in
that copy are kept here (two more — the `modelRoles`/tool pointer and the slice `Bot.*` key rule — sit
in *Handing a slice to the `wow_slice` agent* above):

* **`rm` also reaps the slice's stray processes** — reader-shaped commands (`tail`/`grep`/`watch`/`docker logs`/…)
  whose working directory is inside the slice, which otherwise survive the teardown holding a handle on a
  live log (2026-09-29: two from `slice-dungeonend`, PPID 1, cwd a deleted directory, still up hours
  later). It leaves anything that is not a reader alone, so a shell parked in the directory is safe.
  `list` counts a slice dir without `.env` as *unregistered* rather than as inventory, `rm --all` walks
  every registered one, and the live stack, `wowmidnight-builder` and any slice in flight are the only
  things `docker ps` should show besides BuildKit. The reap is not optional: 2026-09-29 found four
  orphaned slices up for 3-16 h with `stacks/` at 303 GB.
* **The promotion conf-key scan's vocabulary** is the branch's *own* `worldserver.conf.dist` — a dotted
  literal is a config key when the dist documents it, or when it is in our `Bot.*` namespace — which is
  what keeps logger names, DB2 filenames and DLLs out without a caller allow-list, and what lets a core
  key a `Bot.*`-scoped sweep could not see through (`Death.DungeonReviveAtEntrance`, patch 0214; its
  default resolves against the same dist, and a default that is a C++ symbol is reported as unresolved
  rather than as a value to paste). **Known blind spot, measured 2026-09-30:** both passes pattern-match
  a *call* carrying a quoted literal, so a key read from a **config table** (`.Name = "…"sv` in an array,
  as in `World.cpp:620-621`) is invisible to both — `ExtendedAccountNameLengthLimit` is the example
  (upstream's, documented at `worldserver.conf.dist:634-638`, its per-read WARN showing up in a boot the
  scan calls `missing: none`). Widening the scan to the table style is the durable fix; until then a boot
  WARN is the only oracle for that class.
* **The runtime cap is a config value, not a convention** — `task.maxRuntimeMs` = 3000000 in
  `.omp/config.yml` (the 50-minute hard kill of `AGENTS.md` *Safety contract* 6): the agent stops
  mid-sentence, so commit early and often. A brief that needs a full dungeon run is timeboxed and its
  unfinished half handed over as a named follow-up (2026-09-29: `DungeonEnd` was killed after
  committing 205/210 but before a run completed; a continuation resumed it on the *running* stack —
  `wow_stack op=status`, never `op=new` — with its findings carried in the brief).
* **A fresh slice's cloned `characters` DB carries the compiled guides, and `stack.sh new` refreshes
  them *before* the slice's first boot** (roadmap item 238; the ordering changed 2026-09-30). It dumps
  `bot_dungeon_guide`, `bot_guide_map`, `bot_guide_next` and `bot_guide_step` from the live
  `wowmidnight-db` into the slice as soon as the DB is healthy, so `BotGuideMgr` reads them in the
  single boot that follows. It used to run *after* the first boot plus a restart, because the guide
  tables "do not exist in the DB template at all" and an import before the boot failed with
  `ERROR 1146 Table 'characters.bot_dungeon_guide' doesn't exist` (measured 2026-09-29, slice
  `entrance242`, where only a hand run after the boot worked). That premise is now false: the template
  is a reflink snapshot of the live datadir, it carries all five `bot_guide_*` tables, and their `.ibd`
  files are **byte-identical to the live DB's** (verified 2026-09-30: `bot_guide_step` 83,886,080 B
  md5 `f85a6096cc09`, `bot_dungeon_guide` `d1f337b08b89`, `bot_guide_map` `6b8b6549b292`,
  `bot_guide_next` `1717534edfbe`, `bot_guide_class` `84a7c6dc1818`) — so the import is a refresh of
  rows that already exist, not a schema-creating migration, and the slice boots once (measured:
  `./stack.sh new` **31.8 s → 19.0 s**). `import_slice_data` still prints its `WARNING:` line (and the
  run then uses the proximity pack finder) when the template really has no `bot_guide_*` table, which is
  what it did before, minus the second boot.
  Confirm on the slice's first boot with `Bot guide content levels: 808 guide(s) resolved from 32262
  step row(s)` (2026-09-30, slice `slice-gatecheck`); if the import failed, the recipe that repairs it by
  hand is `docker exec wowmidnight-db mysqldump -uroot -ptrinitycore --no-create-info --insert-ignore
  --single-transaction characters bot_dungeon_guide bot_guide_map bot_guide_next bot_guide_step |
  docker exec -i <slice-db> mysql -uroot -ptrinitycore characters`, then a worldserver restart so
  `BotGuideMgr::Load` reads them. The guides are what the *live* DB — not the framework branch — carries:
  before the import existed, a fresh slice booted `549 step(s)` and `0 dungeon guide(s)` until
  `tools/guide-compiler/import-routes.sh` (172,510 `bot_guide_step` rows, 289 `bot_dungeon_guide` rows
  over 198 maps) was run against the *slice's* DB (2026-09-29). Without them a run silently uses the
  proximity pack finder and is not the live stack's behaviour.
  `./stack.sh template` is what refreshes the snapshot; the guides move with the rest of the DB.

---

## The workflow backend: `framework/work.sh` + `framework/lib/guards.mjs` (2026-09-30)

`framework/work.sh` is the direct CLI — `start`, `status`, `check`, `rebase`, `log`, `integrate`,
`publish`, `promote` (the full story is [`framework/README.md`](../../framework/README.md)).

Every gate in front of `integrate` / `publish` / `promote`, and the whole `check` op, live in **one
implementation**: `framework/lib/guards.mjs` — *the ONE implementation of the workflow safeguards*:
bundle integrity + ancestry (`check`), the integration gates (`integration`) and the promotion gates
(`promotion`). `framework/work.sh` runs it as a subprocess for its own gates, and the `.omp`
integration/promotion tools are thin adapters over it, so the direct CLI and the tools refuse exactly
the same things: an in-flight or already-integrated slice branch, a dirty live surface
(`configs/*.conf`, `docker-compose.yml`, `trinitycore/`, `local_sql_fixes/{world,characters}/`), a
dirty tree, a bundle not based on `origin/master`, an unset live conf key, the migration check
(stale ids, duplicate names, changed applied files) implemented by `tools/sql-migration`, and a
missing `./trinitycore/sql` mount. CLI:
`bun framework/lib/guards.mjs <check|integration|promotion> [--check|--targets] [--json]
[--diagnostics]` (`--diagnostics` prints the full scan; reports are concise by default).

Consequences worth knowing:

* **One implementation, no drift.** A check cannot exist in one entry point and be missing from another.
  **`bun` is a hard requirement of `framework/work.sh`** (2026-10-01 — it was `node`) — a missing bun
  fails the check loudly instead of silently passing it. `work.sh` resolves bun through `PATH` and then
  through bun's own install directory (`$BUN_INSTALL/bin`, default `~/.bun/bin`), so a non-interactive
  shell — cron, a hook, `bash -c` — works on a host where bun is installed but no rc file was sourced.
  (The host's node lives inside nvm and is never activated, which is why the node requirement failed
  every gated command until this change.)
* **The module never mutates.** It reads, decides and reports; the mutating commands stay in
  `framework/work.sh`, which re-runs the *mutable half* of the gates immediately before it writes — a
  tree, a slice or the live surface can change between a report and an act (the mutable-condition rule).
* **It imports nothing outside the Node standard library** (and nothing from omp), so it runs anywhere
  the host `bun` does — bun implements the same `node:child_process`/`node:fs`/`node:url` builtins this
  module uses, and the whole fixture suite (169 assertions across the three harnesses) passes under it.
* **The `.omp` adapters**: `wow_framework`'s `integration` (`report|check|integrate`) and `promotion`
  (`report|check|promote`) ops keep their ops and gain one optional `diagnostics: boolean`
  parameter (concise by default, full scan when set); the mutation still goes through
  `framework/work.sh`. `wow_stack`, `wow_client` and `wow_framework`'s `prune` op are unchanged in surface and
  address active slices under `stacks/active/<name>/`.

## The runtime-tree relocation — why (2026-10-01, item 318)

Moved here verbatim on 2026-10-03 (only the link path in the last paragraph was repaired); the symlink
layout block, the three operational rules and the reap rule stayed in `docs/dev-stacks.md`.

Why: every copy of the checkout paid for them - a `cp -a` of the root was 165 GB, and omp's own
`isolated: true` worker copies walk git-*ignored* trees (the recorded failure was
`FICLONE …/mysql/auto.cnf: Permission denied`). Moved behind symlinks, a copy carries links.
`stacks/*.yml`, `stacks/README.md`, `stacks/evidence-archive-*/` and `initdb/` deliberately stay in the
checkout.

Evidence (2026-10-01): the live db container's `/var/lib/mysql` and the worldserver's `/trinity/data`
inodes equal the relocated directories'; a `stack.sh new` slice cloned an **independent** datadir
(different inode, same device, 30 MiB gained) and booted it with 227,633 `creature_template` rows; and
`git clean -xdn` fell from walking 285 GB to **0.027 s**.

**A reaped stack leaves no log archive** (user, 2026-10-01). `stack.sh rm` used to `mv` the slice's
`logs/` (and its `client-evidence/`) to `stacks/<slice>-logs-<stamp>/` and keep it forever; 232 such
directories reached **17 GB**, **87% of it capped `DBErrors.log` rotations** that `AGENTS.md` says never
to read — for a question the committed slice branch and the roadmap item's own evidence lines already
answer. They were deleted and no new one is created: **write the evidence you want to keep into the
slice's committed branch or the roadmap item, because the reap takes the logs.** A recipe citing
`stacks/<slice>-logs-<stamp>/` is therefore **pre-2026-10-01**: the measurement stands, its log source is
gone (noted at the citation, never falsified — the rule in
[`docs/history/README.md`](README.md)).
