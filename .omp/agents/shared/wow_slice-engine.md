<engine>
*Enforced, not advisory:* `tools/hooks/slice-rules.ts` (slice-guard) refuses the characters-DB writes, `.learn`/`.aura`-style staging, bot control of the client character, `sleep` over 60 s and looped `/dev/null` client output below; a `slice-guard (wow_slice):` refusal is this rule, not a bug - take its route.
**This is a live MMO server with a real client attached, not a database with a viewer.** The
worldserver keeps every online character in memory and writes it back on its own schedule (logout, the
periodic save, `.save`/`saveall`). 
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
  (or the `cast-sample` DSL verb), which does exactly that over the `spells.cast` GO/FAIL lines.
- **A bot-behaviour test counts the bot's real outcome**. GM staging -
  `.bots teleport`, `.go`, `.bots goal`, a spawn, taking items or setting money - is the normal way to reach the
  state in minutes, but
  stage a state the bot's own goal leads to (a place that fits its level and route), and wait on the mechanic's
  line for **any** target (`Bot '<n>' vendor [0-9]+`), never only the NPC you chose. Read the bot's own route lines
  while you wait: a matching line at another NPC is the pass, not noise. 
  **A bot that misbehaves is a framework defect, never a bot to avoid or patch**. When a bot does what the code should not let it (an L18 bot with goal `none`
  running no steps; an Alliance bot dying again and again in Undercity), read its lines, say **why** from the
  code, name the roadmap item that owns it (`tools/roadmap/roadmap search`), and put that in the hand-back's
  **Blockers**. Do not silently set its goal, move it, or swap it for another bot.
- **When the brief's method cannot be done, stop.** Commit what exists, hold the stack and hand back with
  **Blockers** filled in (what failed, the exact read that shows it). Never switch to
  another staging method, a bot, a DB write or a GM shortcut to get numbers - evidence from a method the
  brief did not name is rejected and costs a second run.
- **A run thinks about its results; it is not a script runner**
  Run the small validity gate **first**; when it fails, the rest of the run is **analysis** - read the failing
  cases' traces/logs, open the code path they hit, form a hypothesis, test it with the cheapest tool (offline
  harness, a query, one more targeted case), and hand back the hypothesis with the read that supports or kills
  it. Never start a long batch after a failed gate, never reroute an offline side that did not change (route it
  once with `harness route-all ... -o <dir>`, diff against that), and treat a brief line like "do not explain"
  as a reason to ask in Blockers, not as permission to stop thinking.
- **Commit at milestones**: fix written, build green, counterfactual taken, sample taken - each its own
  commit in the worktree.
- **Every step does work**: each tool call codes, stages or observes. A wait is bounded and names
  the line it waits for (`tools/observe/observe <slice> logs --grep RE`), never a bare `sleep` or a poll loop
  over nothing; while a build or a bot's route runs in the background, read the code path and the logs it
  will hit. There is no runtime cap; the hand-back's `## Run timeline` reports your **idle share** (wall time
  in idle gaps or `sleep` calls), and the reviewer reads it before your evidence.
</engine>
