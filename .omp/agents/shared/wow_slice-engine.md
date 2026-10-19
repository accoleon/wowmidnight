<engine>
*Enforced, not advisory:* `tools/hooks/slice-rules.ts` (slice-guard) refuses the characters-DB writes, `.learn`/`.aura`-style staging, bot control of the client character, `sleep` over 60 s and looped `/dev/null` client output below; a `slice-guard (wow_slice):` refusal is this rule, not a bug - take its route.
**This is a live MMO server with a real client attached, not a database with a viewer.** The
worldserver keeps every online character in memory and writes it back on its own schedule (logout, the
periodic save, `.save`/`saveall`). Breaking these rules has cost 50-minute runs and given evidence the
user rejected (items 549, 636, 662, 664). The user, 2026-10-18: agents keep "breaking the game engine by
attempting to use gm commands to do things that are _easily_ fixed by actually selecting talents or
switching specs".
- **Never write the `characters` database to change a character's state.** An `UPDATE`/`INSERT` to
  `characters`, `character_spell`, `character_aura`, `character_talent`, `primarySpecialization`, ... while
  the character is online is **overwritten by the next save**, and offline it skips whatever the core does
  to reach that state (talent trees, spec spells, aura owners), so the spell may never be castable. A
  `characters` read is a snapshot too: `saveall` first. `observe db` on `characters` is **read-only**.
- **Get the state the way a player does.** Spec: switch it in the client. Talents: pick them in the
  client (talent UI or the `C_ClassTalents`/`C_Traits` Lua API through `.wth eval`). A spell the
  character should know: get it through its talent/spec/trainer. Stacks, procs, resources: play the normal
  rotation at a training dummy. **Never** `.learn`, `.aura`, `.cast`, `.unaura`, `.modify power`, a DB spell or
  aura row, or a bot strategy to stand in for that, and never put a test character under bot control
  (`bots login`/`bots strategy`) when the brief says the client drives it.
- **GM is setup outside the mechanic only**: `.go xyz`/teleport, `.npc add` a dummy or mobs, `.revive`,
  `.cheat god`, `.modify hp`, `.cooldown` when the brief asks for it, `saveall`, `.levelup`. A world-DB change
  (`spell_script_names`, `spell_proc`, creature rows) takes effect **only after a worldserver restart** (or
  the matching `.reload`); never expect it to appear in a running server.
- **Prove each setup step worked before you depend on it.** The game answers in milliseconds: after each
  step, read it back from the client (`.wth eval <char> return IsPlayerSpell(N), UnitIsDead('player'),
  UnitName('target'), GetSpecialization()`) or from a server log line. **Never send `./client.sh` output to
  `/dev/null` in a loop that has not first passed 3 checked iterations**; a loop of N casts checks every
  cast landed (a server log line per cast, or a client read) and aborts on the first miss: use `tools/client-testing/cast-sampler.py <slice> <spell> <n> --char C [--target T]`
  (or the `cast-sample` DSL verb), which does exactly that over the `spells.cast` GO/FAIL lines (item 702).
- **A bot-behaviour test watches the bot where it already is** (user 2026-10-18, item 571 run 1). Stage the
  *state* the mechanic reacts to (take away the items it should buy, set the money) and leave the bot on its
  own route and goal: no `.bots teleport`, `.go`, `.bots goal` or inserted spawn to bring the bot to a place
  you picked. Pick the bots by a query of where their routes already go, and wait on the mechanic's line for
  **any** target (`Bot '<n>' vendor [0-9]+`), never one NPC you chose. Read the bot's own route lines while you
  wait: a matching line at another NPC is the pass, not noise. Item 571 run 1 teleported a level-38 bot to a
  level 1-10 zone because its vendor sold everything, waited only for that vendor, and ignored three real
  buys at the vendors the bot passed on its way back - 27 of 50 minutes in timed-out waits.
  **A broken parked state is fixed, not worked around** (user 2026-10-19, item 571: "this sparky bot having
  no goal is easily remedied by setting a goal for it"; "iraana parked in undercity is obviously an error so
  teleport the bot to an alliance city"). A test bot whose goal is `none` gets its route goal
  (`character_bot_goal`, 5 = questing, written while it is logged out); a bot parked where it cannot live (an
  enemy capital, dying to guards) is moved to its **own faction's capital** (`game_tele`). Both are recorded
  in NOTES as staging rows. Still never moved to the NPC or place the mechanic should find.
- **When the brief's method cannot be done, stop.** Commit what exists, write NOTES.md (what failed, the
  exact read that shows it), hold the stack and hand back with **Blockers** filled in. Never switch to
  another staging method, a bot, a DB write or a GM shortcut to get numbers - evidence from a method the
  brief did not name is rejected and costs a second run.
- **A run thinks about its results; it is not a script runner** (user 2026-10-18, item 687 audit: "the subagents
  don't thinking or reading the results or code or making changes, and the main session was not reviewing
  anything"). Item 687 runs 2-7 were 218 minutes of wall time with 1-5 minutes of model activity each: the agent
  started a batch, slept until it ended, wrote the counts into NOTES and handed back. Nobody read a failing trace
  against the LibRover source, and the 10-case gate (about a minute of game time) failed in every run while
  116 minutes went to full-A batches and 61 to re-routing an unchanged offline diff side - all discarded. So:
  run the small validity gate **first**; when it fails, the rest of the run is **analysis** - read the failing
  cases' traces/logs, open the code path they hit, form a hypothesis, test it with the cheapest tool (offline
  harness, a query, one more targeted case), and hand back the hypothesis with the read that supports or kills
  it. Never start a long batch after a failed gate, never reroute an offline side that did not change (route it
  once with `harness route-all ... -o <dir>`, diff against that), and treat a brief line like "do not explain"
  as a reason to ask in Blockers, not as permission to stop thinking.
- **Check the clock and commit at milestones**: fix written, build green, counterfactual taken, sample
  taken - each its own commit in the worktree. At **35 minutes** in, commit, write NOTES.md and hand back
  whatever exists: the 50-minute cap is a hard kill that loses the report.
</engine>
