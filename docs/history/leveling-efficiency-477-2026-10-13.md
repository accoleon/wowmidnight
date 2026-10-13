# Item 477 — why the live bots are not levelling (2026-10-13)

User 2026-10-13: "the live server has been running for weeks now - the bots should have easily levelled
up to max level (90). Why are they still stuck at low levels?"

Read-only study of the live stack (binary `d40e6e01b354`, 23 bots online): `characters` +
`character_bot_goal` + `character_queststatus*`, `.bots list`, `logs/worldserver/Bots.log{,.2026-10-11*,.2026-10-13*}`
(about 2.5 days of bot log).

## Scope: 9 of the 23 bots were never expected to level

`character_bot_goal.goal = 0` (`None` = idle by design): Garth 15, Shank 16, Jayson 16, Dyrius 16,
Conjurus 16, Quiver 17, Sparky 18, Haiden 21, Havoctest 60. Their only log lines are buffs and the
`[spacing] ... both parked` de-stack. **They are excluded from everything below.** Giving them a goal
is a fleet decision, not a defect.

## The 14 questing bots (goal 5): roughly 400 h played, almost all of it at their current level

`totaltime` vs `leveltime` (hours at the current level):

| bot | lvl | played h | h at level | `.bots list` route | state |
|---|---|---|---|---|---|
| Jeremiah | 30 | 407 | 61 | Legion Intro@159/159 | finished, idle |
| Thibault | 30 | 407 | 42 | Legion Intro@159/159 | finished, idle |
| Jonah | 33 | 407 | 361 | Legion Intro@159/159 | finished, idle |
| Kuthbert | 33 | 407 | 50 | Legion Intro@159/159 | finished, idle |
| Furybot | 34 | 431 | 317 | Legion Intro@159/159 | finished, idle |
| Botwarrior | 35 | 412 | 304 | Legion Intro@159/159 | finished, idle |
| Raiford | 36 | 407 | 117 | Legion Intro@159/159 | finished, idle |
| Levelbot | 38 | 431 | 121 | Legion Intro@159/159 | finished, idle |
| Nolen | 21 | 410 | 302 | Operation: Shieldwall@286 | finished, idle |
| Trailbot | 30 | 431 | 353 | Blueprint: Hundred-Fathom Lure | finished, idle |
| Alden | 48 | 407 | 329 | Felwood (15-70)@302/352 | turn-in loop, quest 28385 |
| Everard | 45 | 432 | 30 | Badlands (15-70)@220/233 | turn-in loop, quest 27826 |
| Morlune | 39 | 411 | 333 | Badlands (15-70)@166/233 | turn-in loop, quest 27826 |
| Hadrian | 35 | 433 | 274 | Vashj'ir (30-70)@346/874 | turn-in loops, 25812/26181/25540 |

Two DB samples 54 s and 100 s apart showed 0 XP gained by any questing bot. Given the state of each
bot this is expected, not noise (character saves are periodic).

## Causes, ranked by bots affected

1. **A finished route with no successor parks the bot until it relogs (10 of 14).**
   `BotQuestMgr.cpp:3886-3930`: at the end of the route, `RewindToUnfinishedQuest`, then
   `GetNextRoute`/`GetNextRouteRaw`, and otherwise `state.Finished = true` plus "finished guide route". There
   is no re-selection of a level-appropriate guide. On each login the bot resumes at the last step and
   finishes again (24× "resumed ... Legion Intro at step 159/159" followed by "finished guide route").
   Legion Intro has **no row** in `bot_guide_next`, and its breadcrumb 42782 is `prereq_missing` in
   the ledger (prereq 40519 is never rewarded). So the 8 Legion bots never reach the Broken Isles.
   -> item 478.
2. **Guide selection hands a levelling bot a non-levelling guide (2 of 14; also how the 8 Legion bots reached a dead end).**
   Nolen (L21) is on `Pandaria\Operation: Shieldwall` (a faction/daily guide). Trailbot (L30) is on
   `BfA\Mechagon Island\Blueprints\Blueprint: Hundred-Fathom Lure`. Each one ends, and cause 1 parks it.
   -> item 479.
3. **A turn-in that keeps failing rewinds forever and is never written to the ledger (4 of 4 still-active bots).**
   The pattern is "retrying turn-in of quest N (attempt 1..10)", then "step N (turnin) timed out ... skipping", then
   "requeueing unfinished quest N ... rewind k", repeated (90 retries per quest in 2.5 days). All five
   quests are `status = 1` (complete) in `character_queststatus`. None of them is in
   `bot_problematic_quests`. -> item 480.
4. **Quest data defects behind those loops.** Hadrian's enders 41324 (25812), 41600 (26181) and
   39881 (25540) have **no `creature` spawn** in the world DB. Everard/Morlune's ender 46654 (27826,
   Badlands, -6989,-3941 map 0) and Alden's ender GO 207104 (28385, map 1) *are* spawned, so their failure is
   still undiagnosed (phase, reach, or turn-in gossip). -> item 481.

Not measured here: the XP/hour of a bot while it is actually questing (no bot was in that state).
That is the next measurement once causes 1-3 are fixed.
