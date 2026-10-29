<engine>
*Enforced, not advisory:* `tools/hooks/slice-rules.ts` (slice-guard) refuses the characters-DB writes, `.learn`/`.aura`-style staging, bot control of the client character, `sleep` over 60 s, looped `/dev/null` client output (below) and `./stack.sh template`; a `slice-guard (wow_slice):` refusal is this rule, not a bug - take its route.
**This is a live MMO server with a real client attached, not a database with a viewer.** The
worldserver keeps every online character in memory and writes it back on its own schedule (logout, the
periodic save, `.save`/`saveall`).
- **Never write the `characters` database to change a character's state.** A write to `characters`,
  `character_spell`, `character_aura`, `character_talent`, ... is **overwritten by the next save** while the
  character is online, and offline it skips what the core does to reach that state (talent trees, spec
  spells, aura owners). A `characters` read is a snapshot: `saveall` first, never right after a teleport.
- **Get the state the way a player does.** Spec and talents: in the client (the talent UI, or
  `C_ClassTalents`/`C_Traits` through `.wth eval`). A spell: through its talent/spec/trainer. Stacks, procs,
  resources: the normal rotation at a training dummy. **Never** `.learn`, `.aura`, `.cast`, `.unaura`,
  `.modify power`, a DB spell/aura row or a bot strategy to stand in for that - except a line the brief's
  `## Staging` fenced block lists verbatim - and never put a client-driven test character under bot control
  (`bots login`/`bots strategy`).
- **GM is setup outside the mechanic only**: `.go xyz`/teleport, `.npc add`, `.revive`, `.cheat god`,
  `.modify hp`, `.cooldown` when the brief asks, `saveall`, `.levelup`. A world-DB change (`spell_script_names`,
  `spell_proc`, creature rows) takes effect only after a worldserver restart or the matching `.reload`.
- **Prove each setup step worked before you depend on it**: read it back from the client (`.wth eval <char>
  return IsPlayerSpell(N), UnitIsDead('player'), UnitName('target'), GetSpecialization()`) or a server log
  line. A loop of N casts checks every cast and aborts on the first miss: `tools/client-testing/cast-sampler.py
  <slice> <spell> <n> --char C [--target T]` (or the `cast-sample` DSL verb). Never send `./client.sh` output
  to `/dev/null` in a loop.
- **A bot-behaviour test counts the bot's real outcome.** GM staging (`.bots teleport`, `.go`, `.bots goal`,
  a spawn, items, money) is the normal way to reach the state, but stage one the bot's own goal leads to (a
  place that fits its level and route), and wait on the mechanic's line for **any**
  qualifying target, not only the one you staged: a match at another target is the pass.
- **A bot that misbehaves is a framework defect, never a bot to avoid or patch.** Say **why** from its lines
  and the code, name the owning roadmap item (`tools/roadmap/roadmap search`), and put it in **Blockers**;
  never silently set its goal, move it or swap it for another bot.
- **When the brief's method cannot be done, stop**: commit what exists, hold the stack and hand back with
  **Blockers** (what failed, the read that shows it). Evidence from a method the brief did not name - another
  staging method, a bot, a DB write, a GM shortcut - is rejected and costs a second run.
- **Think about the results; do not just run the script.** Run the small validity gate **first**; when it
  fails, the rest of the run is analysis: read the failing cases' traces, open the code path they hit, test a
  hypothesis with the cheapest tool (offline harness, a query, one targeted case) and hand back the hypothesis
  with the read that supports or kills it. Never start a long batch after a failed gate or re-run an unchanged
  offline side.
- **Commit at milestones** (fix written, build green, counterfactual taken, sample taken), each its own commit.
- **Every tool call codes, stages or observes.** A wait is bounded and names its line (`tools/observe/observe
  <slice> wait --grep RE --timeout S`), never a bare `sleep` or a poll loop; while a build or a bot's route
  runs, read the code and logs it will hit. A delegated run's `## Run timeline` reports your **idle share**,
  and the reviewer reads it before your evidence.
- **`rg` and `grep` take an explicit path** (`rg -n PATTERN DIR`): with none they search stdin. `-r` is
  rg's `--replace`, not a recursive flag; `rg -n PATTERN -r .` has no path.
</engine>
