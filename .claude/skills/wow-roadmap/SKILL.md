---
name: wow-roadmap
description: The roadmap item index — `$RUNTIME_ROOT/roadmap/items.sqlite` (outside git) is the single master (tool-only) and the only artifact. Read before listing open work, minting an item, marking one done, or recording any roadmap change.
---

### The roadmap index: one master, no rendered markdown

**`$RUNTIME_ROOT/roadmap/items.sqlite` is the single artifact** (outside git; `roadmap --where`; every write in `roadmap log N`; hourly `roadmap backup`, `roadmap restore <stamp>`; a linked worktree writes only `run add`/`run acceptance`) — a tool-only SQLite database, with no generated
markdown anywhere and **nothing to hand-edit**: every change goes through `tools/roadmap/roadmap`
(`tools/roadmap/README.md`, `docs/roadmap-format.md`). One row per item, keyed by its
**number** (`num`), with a `priority` 1..5 (1 = highest) and `item_deps`, the "waits on" relation. The region
is derived from the lifecycle, never stored. The CLI prints every view on demand; `roadmap --help` lists every verb.

An item is a feature to build or a defect to fix. A routine operation that has its own skill and scripts (an
upstream update and the bots rebase: the `wow-self-updating` skill) is run, not minted.

### The item flow: claim -> scope -> run -> review -> land

The lifecycle IS the stage: `open → in-progress → integrating → integrated → promoting → delivered |
verifying → verified`; the tools below move it, so other sessions see what is taken. The UserPromptSubmit hook
prints one `[roadmap] item N: …` line when a prompt names one open item; act on it. `work on N` **claims** the
item (`open → in-progress`); a line saying the item is `held` means another session may own it - ask the user
before touching it. The session that claims an item scopes it, runs it, reviews it and lands it. Read every
note in `roadmap show N` before scoping - earlier sessions' decisions, held branches, hand-offs and the queue's
failed-landing lines.

1. **Scope** (before the first run).
   **Dependencies come first.** Before any design question, name every subsystem the acceptance *uses*, not
   only the one it changes: travel/routing (a bot that walks anywhere), death recovery, goals/guide selection,
   the pool, LFG. For each one, run `tools/roadmap/roadmap search '<subsystem re>'` and `tools/traps/traps search
   '<subsystem re>'`, then `roadmap show` the open items it lists and `traps show <id>` each trap that touches
   the acceptance. Put every open blocker in the first AskUserQuestion round ("wait on N" vs "proceed"), and on
   "wait" record it with `roadmap record N --depends-on M`.
   **Research before design.** Find how the problem is already solved before writing code, and cite each
   source (path or URL) in the scope and the Agent prompt.
   - **Every item**: `rg` across this repo and `trinitycore/`, and a web search for the mechanic, the
     quest/creature/spell id and the error text.
   - **Quest, NPC, spawn, phase and world defects**: `rg -n '<id>' third-party-cores/` (RoleplayCore,
     stefalwow, Voidspark and CataclysmPreservationProject carry scripts and SQL TrinityCore master lacks); the
     client's questing addons (`client/_retail_/Interface/AddOns/` `ZygorGuidesViewer`, `RXPGuides`,
     `BtWQuests`: the step order, NPC ids, coordinates and prerequisites a player sees); Questie's database
     (`github.com/Questie/Questie`: Classic-era quest starters, enders and spawns).
   - **Core (C++) defects**: TrinityCore upstream - `git -C trinitycore log origin/master -S'<symbol>'`, its
     issues and pull requests (`gh search issues|prs --repo TrinityCore/TrinityCore '<term>'`). A fix upstream
     is taken, not rewritten.
   - **Bot behaviour defects** (movement, stuck recovery, quest pickup, group
     play): how the other bot frameworks solve it - mod-playerbots
     (`third-party-cores/azerothcore-wotlk/modules/mod-playerbots/`),
     LoA-Pandaria-Playerbots, and the 12.0.7 `pbot` bots
     (`third-party-cores/wow-midnight-server/bots/src/`).
   - **Spells, talents, rotations and ability mechanics**: SimulationCraft's action priority lists
     (`github.com/simulationcraft/simc`, branch `midnight`, `ActionPriorityLists/default/<class>_<spec>.simc`),
     QuestionablyEpic's healer data (`github.com/Voulk/QuestionablyEpic`) and Warcraft Logs (the v2 GraphQL
     API; client credentials `WCL_ID`/`WCL_SECRET` in `~/.config/wcl.env`, never printed or written into git)
     for real players' cast order, buff uptime and target choice for the spec. DB2
     (`dev-tools/wowdb2/bin/wowdb2`) is the ground truth for a spell's data; these sources tell how players use it.
   - **A more complete source** (an addon or core with better quest or spell data): name it in the scope or
     report with its URL, license and coverage, and put adding it to the user. An approved one goes into the
     `CORES` list in `tools/framework/lib/wow_update_third_party_cores.ts` and is fetched with `framework cores
     pull`, never a hand clone.
   **Analysis before a server.** Trace the cause in the C++, the SQL and DB rows, DB2 and the stored logs and
   archives, and name the change (file:line, rows) before any Agent call. A run writes that change and confirms
   it; a run whose task is to see what happens is not dispatched. When the cause needs a reading no stored data
   holds, the prompt names the hypothesis and the log line that settles it, and the run changes the code on the
   answer.
   A **slice** item's scope names three things: **the observable** - the exact log/console/db line that proves
   it; **the staged state** - a stage file for the bots (the `wow-bot-staging` skill: race, class, spec,
   level, talents, gear, quests, position, group) plus any other GM commands (`.go`, `.wth`) that put the bot
   where the line fires within minutes; a boss item's stage starts the group at that boss, a wing or trash item's
   at the entrance or after the boss before its stretch (`cleared`, the `wow-bot-staging` skill); and how many parties or raids run at once in each wave (the `wow_slice` agent's
   parallel-party rule: N pulls of one build are concurrent copies, never a sequence); the Agent prompt states that
   count; **the time budget** - minutes of run. Acceptance names the test it needs: a GM-staged test
   (state -> trigger -> line) shows one mechanic works; a claim that bots reach or complete it needs an organic
   run (the `wow_slice` agent's staging rule). **Pick the test target from data, never by trial runs**: query
   smart_scripts/creature/creature_template_difficulty and DB2 (`dev-tools/wowdb2/bin/wowdb2`,
   `tools/dungeon-scout`).
2. **Run**: one `wow_slice` Agent call, `run_in_background: true` (the session is notified when it ends),
   description `item N: <one line>`, model opus when the run must find a cause, design a mechanism, or reconstruct retail behavior from videos, guides, logs or images; sonnet when the change and its check are already specified (re-runs, verification, re-records). The prompt holds the
   cause (file:line), the change to make or the hypothesis to settle, the observable, a `## Staging` fenced block naming the stage file and every other GM line the
   run may stage with, and the time budget. A tooling item is a `wow_tooling` call with `isolation: "worktree"`.
3. **Review** (this session, with the scope's context). The session is the run's **critical reviewer**: it
   decides from the code whether the change makes sense and fixes the item's problem. The report is the run's
   claims; a log count confirms what the code shows and is not the review.
   (a) **Read the whole change**: `git -C stacks/active/<slice>/tree diff bots...HEAD` - every hunk, the
   functions each hunk calls and the callers that reach it.
   (b) **Review it as code**, with the `wow-patch-review` skill: does the change follow from the traced cause,
   does it fix that cause or only the symptom the check reads, which paths it misses. Each finding is
   `path:line`, the failure it causes, and the fix.
   (c) **Check the run tested the problem**: the staged state reaches the case the change handles (a case no
   real character or bot can be in, or a test started from another run's leftover state, is a staging defect,
   not a code result); the cited lines exist in the slice's raw logs; the result moves the item's Done-when, checked against something the change did not
   compute (a DB2 row, the saved zone, the source addon's answer, the previous run's baseline).
   A run that fights a boss is checked against the boss's stored reference kill
   (`docs/reference/wcl/<encounter>-<difficulty>-<slug>.json`, `tools/wcl-ref/wcl-ref show <encounter>`) on that
   kill's own raid, staged from its `.stage`. A boss-mechanics change passes on mechanic fidelity: each boss
   ability's damage taken over 5 k/s, its casts and its timing within 0.75-1.33 of the reference over the phases
   the pull reaches, avoidable damage at or below it; a missing or weaker mechanic fails. A kill passes between the
   reference time and the reference + 25%; a faster kill fails (missing or weak mechanics), and a wipe is not a
   kill. A Mythic+ run's claim is re-measured with `tools/mplus-compare/mplus-compare` on the slice's archive
   against the same reference and window (the `wow-mplus-compare` skill).
   (d) **Verdict**: **solved** - the code fixes the cause and the run exercised it - or **not solved**: what is
   wrong or unproven, by `path:line` or by the staging step that missed it.
   A change whose effect the diff and the data prove (SQL rows, a guide or rotation edit, a C++ branch whose
   inputs are known) is solved on a green build and a worldserver boot that applies its SQL, with no staged run,
   and is queued as a pass. A change to timing, movement, combat outcome or a client's view needs its staged check.
   A defect with a clear fix is fixed and committed on the slice branch in this session, and the new tip is reviewed.
   A run that goes another round (a report with a `## Next` section, or a not-solved review) is continued by a
   new `wow_slice` run on the same slice, never by a message to the finished run: its prompt is
   `roadmap handoff N --slice <slice>` plus the review's findings.
4. **Land.** A run whose report says `acceptance: pass` and whose review's verdict is solved is queued with no
   question: `roadmap queue add N --sha <reviewed tip>`. Otherwise the review goes to the user as text, then one
   AskUserQuestion naming `item N` that lists the findings by `path:line`, options `Approve…` / `Hold` /
   `Re-run`; `queue add` on `Approve…`. In a supervisor loop (the `wow-supervise` skill), a solved review lands
   without asking whenever the change moves the item toward retail, even while the item's acceptance still fails. A head not named `i<N>` names its branch: `--kind slice --branch
   slice/<name>` for a slice, `--branch work/<name>` for an Agent worktree (Claude Code names it, e.g.
   `agent-…`); otherwise the queue looks for `work/i<N>`; a vplan, if the item has one, must pass `roadmap vplan check N`.
   A slice item that needs a live config change carries it on a companion root-repo branch (default `work/i<N>`,
   a diff in `configs/` only), reviewed with the slice and queued with it: `queue add N --kind slice --conf-branch
   [<branch>] --conf-sha <reviewed tip>`; the drainer merges it into main before the promote and reverts it with a
   failed watch. A repo head that changes `configs/` lands with a live restart and the watch.
   `queue add` refuses (exit 2) when the tip moved or a slice head fails the integration guards. The queue
   daemon (`tools/queue/drain serve`, started by `queue add` on demand, exits when the queue stays empty) lands
   it under the one landing lock - batched promote, bisect on a build failure, retag-and-reset rollback on a
   failed live watch, then the auto verification - so **no manual integrate/promote, no record of the
   landing**. The drainer reports to no session (only a desktop popup), so **right after `queue add`, start
   `roadmap queue wait N` with Bash `run_in_background: true`** (30 s poll; exit 0 landed, 1 failed/dropped/45
   min timeout/daemon gone, printing the failing log lines) and, when it wakes the session, report the outcome
   to the user; a `failed` row is back at `in-progress` - read the lines, decide. An item whose qualifier is
   `umbrella` keeps its lifecycle across a landing: the landing appends its `integrated`/`delivered` evidence line
   and the queue records the verification plan's result as a note; `roadmap done N` closes it. `roadmap queue status|log
   N|drop N` to look or withdraw. Only when the queue cannot take it, `tools/framework/framework integration
   integrate --item N` then `promotion promote --item N` (or `isolate remove i<N>` for tooling) are the
   fallback.
   **The slice's stack** comes back held and stays held through the review and the landing (the held-stack
   rules: `docs/dev-stacks.md`). On `Hold`, run `tools/framework/framework hold <slice> --item N`: it renames the branch
   `hold/<name>`, reaps the stack (`./stack.sh rm <slice> --keep-branch`) and records the branch on the item.
   After the landing the queue removes the slice's stack and branch, and `framework/work.sh hygiene` removes what is
   left before it reports. A branch it still lists needs a decision: land it or `framework hold` it.
5. **Re-run.** A not-solved verdict is debugged here first: the code path, the DB/DB2 rows, the offline
   harness. Another Agent call is made only for a question that needs a running server. Its prompt - and a
   re-run put to the user - names the code finding or hypothesis it tests, what this session's debugging
   showed, and why the staging reaches the case. No re-run repeats a staging to watch for a cause nobody has
   traced.
6. **`verifying`** (status-line `verify:N`, or the `verify: #N has an auto plan` line `framework promote --item N`,
   `record --lifecycle delivered` or `done` prints - any move to delivered sends an item whose plan is `auto` here):
   after a promote, the live watch first; then run `roadmap vplan show N` yourself and record it:
   `roadmap verify N --auto -m "<evidence lines>"` on a pass (→ verified), or
   `roadmap verify N --auto --fail -m "<what failed>"` (→ `auto-verify-failed`, no retry; still shipped). An
   **`auto-verify-failed`** item (status-line `vfail:N`) is settled by a person: read the attempt (`vplan log N`),
   then `verify N` (→ verified) or `verify N --fail` (→ open, rework); a wrong plan gets a new `vplan set` rev. A `human`
   item stays `delivered` for the user's `/roadmap verify N`. `vplan log N` lists the plan revs and every attempt.

`/roadmap` is a human-only view (CLAUDE.md): its output is not in your context. When the user says "act on
item N", call `tools/roadmap/roadmap` yourself — `show <id>` for the one record, `list`/`ids`/`search` for the index.

**Vocabulary (closed — never invent a status).** `roadmap vocab` prints the lifecycles, the work flow
between them and the derived region; `waiting` is set by the master's triggers, never by hand.

| need | do |
|---|---|
| "what's open, by priority" | `roadmap list` (dependencies first, then priority, then num) |
| "where is X / was it delivered" | `roadmap search <regex>` (matches all lifecycles, incl. done) |
| the complete index, cheaply | `roadmap ids` (num, lifecycle, priority) |
| only some columns | `roadmap list`/`show` `--fields a,b,c` (`--brief` = the four short columns) |
| one item in full | `roadmap show <num>` (shows what it waits on and what it blocks) |
| **add an item** | `roadmap add --what "…" [--qualifier …] [--lifecycle open] …` — the ONE create verb; it allocates `num` from `next-id` (`--priority`, default 3; `--depends-on M,K`), and refuses a finding. Never hand-edit the master |
| retire an item | `roadmap done <num> --evidence "…"` — appends the delivery, runs `check` and reports findings. `--evidence` is required (`--date` defaults to today) |
| edit an existing item | `roadmap record <num> --lifecycle <l> --priority N --depends-on M` — sets only the named fields, refuses a change that would introduce a finding |
| add a note | `roadmap record <num> --note "…"` — appends one entry (`show` prints every entry, newest last; nothing is overwritten); `--note "…" --supersede-note ID` replaces an entry that is no longer true, `--clear-note` retires all; retired entries stay readable |
| after a roadmap change | `roadmap check` (exit 1 = fix it) |

**Rules that bite.** `num` is the address and it is unique; `aliases` are other labels that address an item.
A terminal (`delivered`/`closed`/`gap`) record needs a `delivered` excerpt; a new one needs a `date` too (a
terminal row without one is a warning only). The master is **tool-only** — never edit it by hand; `dump`/`import`
are the JSONL text round trip (recovery). `framework/lib/guards.mjs promotion` refuses a promote on a `roadmap:`
blocker, so run `roadmap check` after a roadmap change.

**What goes in a record.** The item's `what` and evidence state the current goal, the Done-when and the
facts the next session needs. `what` holds the current goal and Done-when. A note is one line of state the next
session needs that `what` does not carry: a `decided:`/`proposed:` scope choice, a `held:` branch and tip, a
hand-off (stack, branch, next step), a regression sighting, a failed run's traced cause. Write one when that
state changes; when a note stops being true, supersede it instead of restating it.
