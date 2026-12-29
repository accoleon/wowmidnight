---
name: wow-supervise
description: Run a supervisor loop on a broad roadmap item - ask the user its acceptance once, then dispatch, review and land slice runs continuously until the goal is met. Use when the user types /wow-supervise <item>, or asks to work an item in a loop, land automatically and keep working.
argument-hint: <item> [goal]
---

# Supervisor loop

A supervisor session owns one broad item (a raid, a dungeon, a leveling bot, a class's rotations) and keeps
work running under the weekly pace: it dispatches `wow_slice` runs, reviews each one (the `wow-roadmap` skill),
lands what improves the item and starts the next run, without waiting on the user between runs.

## Start: one question round
1. Read `tools/roadmap/roadmap show N`, `tools/usage/usage pace`, the stored references
   (`tools/wcl-ref/wcl-ref show`, `docs/reference/`) and the items N waits on.
2. One AskUserQuestion round, the default marked recommended, asking only what the item's `decided:` notes
   leave open:
   - **Goal and order**: the sub-goals in order (a boss, then the wing's next boss; a level band; a spec
     group) and when the loop ends.
   - **Acceptance** per sub-goal. Encounter default: a kill with no wipe; kill time between the reference and
     the reference + 25%; each boss ability's casts, timing and damage taken within 0.75-1.33 of the reference
     over the phases reached. Leveling default: the next level band with no GM help.
   - **Reference**: default the top-ranked kill without wipes at the item's difficulty, pulled once and stored
     under `docs/reference/wcl/`, the raid staged as that kill's players (`stage-library from-report`); several
     references when variation between raids matters.
   - **Milestone output**: a take (`tools/take/take run`, the `wow-client-recording` skill) and its upload when a
     sub-goal passes (default none).
3. Record the answers as `decided:` notes on the item: they are the loop's contract.
4. Mark the item `roadmap record N --qualifier umbrella`: its slices land under its number and the queue leaves it
   open; the loop closes it with `roadmap done N` when the goal is met.

## The loop
- **Keep changes moving, not servers.** For each gap, trace the cause in the C++, the SQL, DB2 and the stored logs
  and archives, and name the change before starting a run. Start a run when there is a change to write or confirm
  and `usage pace` shows room for this session's billing (`slice_room` on the plan, `api_slice_room` in a
  `claude-api` session); a run that starts a
  worldserver also needs `host_server_room` above 0, a run that only reads and writes code does not; unused room is not a reason to start one. A run's report wakes the session.
- A run the hook redirects to the API (`dispatch-redirect`) runs from the given Bash command with
  `run_in_background`; the loop waits for its exit notification and reviews it like an Agent run.
- **Runs are slices of the item** (`i<N>` plus letters). A new item only for a separate concern (a tool,
  another system), after `roadmap search` finds none open.
- **Combine reviewed runs only with `tools/framework/framework squash <slice> --into <landing slice> --message "..."`**,
  never with git merge, cherry-pick or a hand-made squash. It commits the run with a `Squashed-Slice` trailer,
  removes the run's stack and deletes its branch. **Land the landing slice only with `roadmap queue add`**; the
  queue removes its stack and deletes its branch. **A rejected run is parked with `framework hold <slice> --item N`
  or left to the prune**, never removed by hand.
- **Land without asking** every reviewed change that is solved for its own task and moves the item toward
  retail. A fix that makes a mechanic more correct lands even when the measured result gets worse (a harder
  boss, a slower kill); the gap it exposes is fixed in the bot framework, rotations, talents and guides,
  never by weakening the mechanic.
- **Measure every pull against the reference**: Read the archives already recorded first; a new pull is made only
  to confirm a change. The encounter report (`tools/telemetry/telemetry ... --ref`) per
  spec and role - damage, healing, damage taken, casts per minute, cooldowns, deaths, kill time; a Mythic+
  run's trash and gathers with `tools/mplus-compare/mplus-compare all` (the `wow-mplus-compare` skill), whose
  ranked gaps pick the next run. A bot that beats its reference player is reviewed critically: it can hide
  missing mechanics, positioning or wrong damage numbers.
- **Close measuring gaps in the tools.** When a comparison with the reference (Warcraft Logs, raider.io, video) is
  missing, approximate, slow or needs a script of its own, extend the shared tool or the bot event log so the next
  run has it; a run writes no reader of its own.
- **A sub-goal passes** on its acceptance: record it on the item, produce the milestone output, start the next
  sub-goal the same way.
- **Report at each landing** in text: what landed, the measured change against the reference, what runs next.
  The user can redirect at any time.
- **Ask only** when the acceptance itself is in question, a change needs a live-surface edit, or neither
  budget has room for the rest of the week.

## Leveling-bot variant
Read the bot's stalls from its recorded events (`tools/telemetry/telemetry`, `tools/leveling/leveling`) when a fix
lands or a run reports, not on a timer. For each stall, find the cause in the code and the data, start its fix run,
and move the bot past the quest by GM command (`.bots quest`, `.bots guide stage`) while the fix runs; rewind after the landing only when a later quest needs it. A long unattended watch runs from a terminal as
`tools/bot-watch/bot-watch run <bot>`.

Compare leveling speed with `tools/bot-race/bot-race live <bot>...` (its README), never with quest XP, quests per hour
or a reader of the run's own. Pair one bot of each class per guide source, created together. Quote the same-levels
section, and beside it the XP per online hour and the stalls. Start a new window with `--since` after a change to the XP
rate. Run it before choosing which guides bots use and after a landing that changes a route.
