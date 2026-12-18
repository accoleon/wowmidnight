---
name: wow-rotation-dsl
description: The bot rotation DSL — `contrib/bots/rotations/` in the TrinityCore `bots` branch is the committed source of every strategy row, one file per (strategy, spec), compiled to SQL by `contrib/bots/rotation-dsl/compile_dsl.py`. Read before tuning a bot's rotation, adding a spec/strategy, or adding a gate.
---

## The rotation DSL and its source tree

**`contrib/bots/rotations/` (in the framework tree) is the source of what a bot casts**. One file per
(strategy, spec) *is* one `characters.bot_rotation_strategies` row: a header of directives (the row's
combat policy) and then the rotation. SQL is the delivery mechanism; a tuning edit is a file edit, and
the only C++ change a behaviour edit needs is a **new gate**.

**Before tuning a rotation**, research the spec's real priority (SimulationCraft, QuestionablyEpic,
Warcraft Logs, DB2): the `wow-roadmap` skill's "Research before design".

```
contrib/bots/rotations/
  <strategy>/                 # == bot_rotation_strategies.name (native, voidspark, …)
    <spec_id>_<slug>.dsl      # == spec_id (0 = the strategy's "any" row); slug is for the reader
```

`contrib/bots/rotations/README.md` is the tree's layout; the grammar, the header directives, the pipeline and
adding a strategy are in `contrib/bots/rotation-dsl/README.md` (paths are relative to the framework tree: a slice's
`stacks/active/<name>/tree`, or `trinitycore/`). The directory name must equal the
`strategy` directive and the filename's leading number the `spec` directive; the compiler refuses a
disagreement.

### The grammar is executable

`dslcheck.py` is the reference parser **and** the specification the C++
evaluator implements — the productions are written out in
`contrib/bots/rotation-dsl/README.md` ("The grammar"), and the
tables they are enforced from (`TARGETS`, `ACTIONS`, the quantifier shape, the header
`DIRECTIVES`) live in the parser beside it. Do not re-derive the grammar from prose.

* A bare gate in a boolean position is truthiness (`in_combat`, `knows(871)`).
* Arithmetic over value gates is allowed: `(victim_hp * 100) / victim_max_hp <= 20`.
* `party_member` is **not** `lowest_ally`: it is the party's tank while
  it is inside the rule's band, else the lowest-health member, skipping anyone not hurt, already
  carrying the rule's aura-missing aura, or already the target of a heal in flight — and its gates
  filter the *candidate list*, not one picked member.
* A gate name is checked, not assumed: the **declared** vocabulary is
  `contrib/bots/rotation-dsl/dsl_vocab.py` (`GATES: name -> (kind, arity)` — the one place a new gate is
  declared), and `dslcheck.py` carries the engine's own
  (`ENGINE_GATES`/`ENGINE_SYMBOLS`/`ENGINE_SETS`) and refuses a name outside them, because the C++
  loader refuses such a rotation *all-or-nothing per (strategy, spec)*. `dslcheck.py --check-engine`
  re-reads `BotRotationMgr.cpp`'s `GATES[]`/`SYMBOLS[]`/`SETS[]` and reports every name the two sides
  disagree about, so the declared copy cannot drift silently. A genuinely new gate is engine surface
  (C++), never papered over in a rotation. Gate **arity** is read from that same table: a `GATES[]` row
  declares the minimum arguments its body reads, and a call with fewer (e.g. `has_aura()`) is refused —
  the bodies answer `Args.empty() ? 0`, so a short call would be a silently dead rule. Extra arguments
  stay accepted (several bodies ignore them by design), so it is a minimum, not an exact count.

### The loop

```bash
# in the slice's tree (stacks/active/<name>/tree), edit contrib/bots/rotations/**/*.dsl, then:
python3 contrib/bots/rotation-dsl/dslcheck.py contrib/bots/rotations/native/73_protection.dsl   # one file
python3 contrib/bots/rotation-dsl/dslcheck.py --check-engine   # declared vocabulary vs the engine tables
python3 contrib/bots/rotation-dsl/compile_dsl.py --migration   # regenerates the one generated file (…_characters_bot_rotation_generated.sql) in place
python3 contrib/bots/rotation-dsl/compile_dsl.py --verify-migrations   # the generated file equals the source
# from the root repo:
tools/rotation-dsl/dslview.py --tree <tree> --class paladin   # each rotation as a priority list: Rebuke > Avenging Wrath > ...
tools/rotation-dsl/dslview.py --tree <tree> native/70 --rules # per rule: action, target, condition (spell ids by name)
```

Commit the `.dsl` edit and the regenerated file together; the merge queue refuses a head whose generated file differs
from the source (`--verify-migrations` names each stale row) or that adds another migration writing
`bot_rotation_strategies` or `bot_target_strategies`. Watch the worldserver's `Bot rotation manager loaded …` line at boot.
The worldserver loads rows, not files: a tuning edit is live only after the migration is applied and the server
restarts.

### Recipes

* **Change a threshold / an order** — edit the rule line; rules are first-match-wins, so moving a rule
  up is how a priority changes.
* **Add a rule** — write it anywhere below the rules it must lose to; a spell the bot does not know
  (`knows(id)`) is simply false, so a rule can lead a rotation unconditionally.
* **Add a spec** — copy the closest sibling, set `spec <id>` and the filename's number, keep the
  rotation; the policy directives are the file's own.
* **Add a strategy** — `contrib/bots/rotation-dsl/README.md` ("Adding a strategy or a spec"); a strategy
  with no rotation for the bot's spec is *refused* rather than played.
* **Retune the combat policy** — the directives; a `NULL` (absent) column means "inherit the
  `Bot.Assist.*` config key".

### What needs C++ (and what does not)

* A **new gate** (a predicate the DSL does not have): declare it in `contrib/bots/rotation-dsl/dsl_vocab.py`'s
  `GATES` (name, kind, arity — the single declared vocabulary `dslcheck.py` reads), and implement one
  predicate in the evaluator's `GATES[]` with its **arity** in the same row — that engine table is the
  authority `dslcheck.py --check-engine` compares against, and the arity is what stops a short call from
  becoming a silently dead rule. That is the only engine surface the DSL cannot reach.
* Everything else — which spell, when, on whom, in what order, under what thresholds — is a DSL edit.
* The walker's global behaviour stays in C++: GCD/cooldown handling behind `ready(id)`, the
  cast preconditions, target resolution for `party_member`, and the derived-default gate bodies the
  native rotation names (`own_aura_up`, `weapon_imbued`, `poison_class_up`, `heal_not_needed`,
  `dot_still_running`).

### The importers (one-shot, not part of the loop)

* `tools/voidspark-compiler/compile_voidspark.py --dump-spell-names <tsv> --dsl …` — Voidspark's APL family
  → DSL. Rerun only when `third-party-cores/Voidspark` updates; the `--dump-spell-names` producer is the
  only supported id oracle (a raw DB2 record scan misses the WDC5 copy ids and refuses every spec).
* `contrib/bots/rotations/native/*.dsl` are hand-maintained; there is no importer.

### Traps

* **A rule the grammar cannot express is refused, never guessed** — the importers report it, and a spec
  is published all-or-nothing.
* **`--check` is not a validator of the DB** — it compares the tree against the rendered artifact. The
  applied rows are what the server plays.
* **A new file that disagrees with its own name/directory fails the whole run** (the compiler names the
  file and the fix).
* **Two strategies may both cover one spec** (native's and voidspark's `73_protection.dsl` are
  different rotations); the bot's strategy decides which plays.
