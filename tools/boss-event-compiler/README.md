# boss-event-compiler

Offline extractor: TrinityCore boss scripts -> `(ScriptName, EventMap event id) -> spell` table for the bot healer
predictor. A BossAI script schedules a cast as `events.ScheduleEvent(EVENT_X, ...)` with a script-local enum id, and
the spell appears only in the dispatch `case EVENT_X: DoCastVictim(SPELL_X);`. The predictor reads a creature's pending
`events` ids and looks them up here, keyed by the creature's ScriptName.

```bash
tools/boss-event-compiler/compile_boss_events.py --scripts trinitycore/src/server/scripts --sql OUT.sql [--report OUT.md]
tools/boss-event-compiler/compile_boss_events.py --scripts trinitycore/src/server/scripts --check OUT.sql   # exit 1 when stale
tools/boss-event-compiler/tests/selftest.sh
```

`OUT.sql` is a characters-DB file: `DROP TABLE IF EXISTS bot_boss_event_cast`, `CREATE TABLE bot_boss_event_cast`,
sorted multi-row `INSERT`s (dropping the table lets a database that holds an older column list converge). It is
byte-for-byte deterministic for the same input (sorted, no timestamps). Columns:
`script_name, event_id, spell_id, site, target_kind, source` (`src/server/scripts/...:line` of the cast call). The primary
key is `(script_name, event_id, spell_id)`; when one event casts the same spell twice the first cast in source order
wins. `site` (tinyint) numbers the cast calls reached from one `(script_name, event_id)` 0, 1, 2... in source / visit
order (a helper's casts are numbered where the helper is called); all alternative spells of one cast call (member-variable
values, both ternary branches, a `DUNGEON_MODE` define's extra ids) share its site. The coverage summary (BossAI
scripts found, scripts with rows, rows by target_kind, unresolved names with `path:line`, the polling-tick rows
dropped and their list) goes to stderr and to `--report`.

## Hits of other spells

`event_hits.tsv` names the damage spells an event brings about through another path than a cast in its case (an area trigger, a
summoned creature, a spell script): script, event name, spell name or id, target kind. The compiler adds them by name, so they
follow the event ids when a script changes, and it refuses a row whose event or spell the script does not have.

## Staleness guard

The characters migration `sql/updates/characters/bots/bots_2_data_bot_boss_event_cast.sql` on the trinitycore
clone's `bots` branch is generated, so an upstream change to a boss script (a rebase of `bots` onto origin/master)
leaves it stale. `check_ref.py` checks a git ref, not the working tree: it extracts `src/server/scripts` and the one
`bots_2_data_bot_boss_event_cast.sql` at the ref (`git archive`) into a temp dir and runs `--check` on them.

```bash
tools/boss-event-compiler/check_ref.py [--repo trinitycore] [--ref bots] [--compiler FILE] [--pending-slices]   # 0 current, 1 stale / not exactly one SQL file, 2 unreadable ref
```

A stale file prints the regenerate command; run it in the clone and commit the result on `bots` (the file is
idempotent and edited in place):

```bash
cd trinitycore && ../tools/boss-event-compiler/compile_boss_events.py --scripts src/server/scripts --sql sql/updates/characters/bots/bots_2_data_bot_boss_event_cast.sql
```

A slice build runs the same comparison early: after a successful build, `./dev-loop.sh --stack <slice>` runs
`compile_boss_events.py --check` on the slice tree's working copy of `src/server/scripts` and its one
`bots_2_data_bot_boss_event_cast.sql`. A stale file prints a warning with the one regenerate command (`cd <tree> &&
.../compile_boss_events.py --scripts src/server/scripts --sql sql/updates/characters/bots/bots_2_data_bot_boss_event_cast.sql`) on stderr; the
build still succeeds. A missing `uv`, scripts directory or SQL file (or several SQL files) skips the check silently, and
the live loop (no `--stack`) does not run it. `tools/stack/tests/dev-loop-boss-event.sh` covers it with a fake compiler.

Two more callers: `./check.sh` runs `tools/tests/boss-event-ref.py` (full tier; `refs/heads/bots` of `trinitycore/`, plus a
fixture that renames one `case EVENT_...:` label in a scratch copy and expects the stale failure; an absent clone
prints a NOTE, skips the clone check and runs the fixture on a synthetic boss script), and `framework/lib/guards.mjs` runs the check against the
framework branch (a promotion blocker, an integration warning; skipped with a warning when the tool, the clone or `uv`
is missing).

## target_kind

| call in the event's case | kind |
|---|---|
| `DoCastVictim(S)` | `victim` |
| `DoCastAOE(S)` | `aoe` (`DoCast(nullptr, S)`) |
| `DoCastSelf(S)`, `DoCast(me, S)`, `me->CastSpell(me, S, ...)` | `self` |
| `DoCast(t, S)` / `me->CastSpell(t, S)` where `t` is `SelectTarget(SelectTargetMethod::MaxThreat ...)` or `me->GetVictim()` (inline or via a local variable) | `victim` |
| the same with `Random`, `MinDistance`, `MaxDistance`, `MinThreat` | `random` |
| `Cast(S, target, ...)` (target classified as above), `CastAt(S, position, ...)` (`aoe`): the wrapper names in `WRAPPER_CASTS` | as the target |
| bare `DoCast(S)` | `spellinfo` |
| any other target expression | `other` |

Bare `DoCast(uint32 spellId)` (`UnitAI::DoCast`) targets from the spell's `AISpellInfo` (computed from its effects at
startup): `AITARGET_VICTIM` -> the current victim; `AITARGET_ENEMY` -> a random enemy in the spell's range;
`AITARGET_DEBUFF` -> the victim if it qualifies, else a random enemy without the aura; `AITARGET_SELF` / `ALLY` / `BUFF`
and spells with no AISpellInfo entry -> the creature itself. The runtime classifies from SpellInfo; the table only says
`spellinfo`.

## Forms handled

- Scope: classes deriving `BossAI` or `WorldBossAI` (directly, or through a base class declared in the same file).
  The event map is the inherited `events`.
- ScriptName: `RegisterXxxAI(name)` macros (any `Register*AI*(` in the file; ScriptName = the macro argument),
  `new GenericCreatureScript<X>("name")`, and the older `class boss_x : public CreatureScript` wrapper whose
  constructor passes `CreatureScript("name")` around a nested `struct boss_xAI : public BossAI` (ScriptName = the string).
- Dispatch: `void ExecuteEvent(uint32 eventId) override { switch (eventId) ... }` (inline or defined out of class as
  `Class::ExecuteEvent`), `while (uint32 eventId = events.ExecuteEvent()) { switch ... }`,
  `if (uint32 eventId = events.ExecuteEvent()) { switch ... }`, `switch (events.ExecuteEvent())`, and
  `if (eventId == EVENT_X) { ... }` chains in those bodies.
- Case labels: `case A: case B:` fallthrough groups share the cast list; a segment runs to the next top-level label, so
  nested blocks, `if`/`else` branches and `break;`/`return;` inside it are all read.
- Helper calls: in an event's case body (or `if (eventId == X)` segment), a call to a member function of the same boss
  class (`Name(...)` or `this->Name(...)`; not `obj->Name`, `obj.Name` or `Ns::Name`) contributes the casts in that
  function's body, followed to depth 2 (the helper, and the helper it calls) and cycle-safe. A function defined out of
  class (`boss_x::Name(...) { ... }`) in the same file counts. The helper's own local target variables
  (`Unit* tank = me->GetVictim();`) resolve inside the helper; the row's `source` is the cast call's line in the helper.
  A helper that holds the event dispatch itself (`return UpdateAI(0u)`) and the bodies of lambdas inside a helper
  (scheduled for later) are skipped.
- Member-variable spells: a spell argument that is an identifier not resolvable as a constant but declared as a data
  member of the boss class takes every value it is given: its default member initializer plus each `name = <expr>;`
  assignment anywhere in the class or in an out-of-class member definition of the file. Each resolvable value is an
  alternative (one row each, one site); an unresolvable value is listed as unresolved.
- Polling ticks: an event whose case body re-arms the same event with a delay of 1000 ms or less at the top level of the
  body (a bare `{ }` block around the body counts as top level; inside `if`/`else`/`for`/`while` it does not) is a
  polling tick and emits no rows. Re-arm forms: `events.Repeat(D)`, `events.ScheduleEvent(<same event>, D)`,
  `events.RescheduleEvent(<same event>, D)`; `D` is `300ms`, `1s`, `Milliseconds(300)`, `Seconds(1)`,
  `std::chrono::milliseconds(300)`, a bare integer (milliseconds) or a `[static] constexpr|const Milliseconds|Seconds|
  std::chrono::milliseconds NAME = <literal>;` constant. The dropped rows are listed under `## polling ticks (no rows)`
  in the coverage report, with a count line.
- Several casts in one case (also both branches of `cond ? SPELL_A : SPELL_B`, and `RAND(...)` /
  `DUNGEON_MODE(a, b)` / `RAID_MODE(a, b)`): one row per spell. A case with no cast yields no row.
- Constants: `enum` / `enum class` (explicit values, implicit increments, expressions over other enumerators, `+ - * | & << >>`,
  hex), `static constexpr`/`const` integers, and `#define NAME value` / `NAME MODE_MACRO(a, b)`, from the .cpp and from
  its local `#include "x.h"` headers (transitive, resolved next to the includer, else the nearest same-named header in
  the scripts tree). `Q::NAME` matches the enum, struct or namespace named `Q`; where a name is defined twice, the
  nearest preceding definition in the same file wins.
- Comments, string and character literals are masked before any matching.

## Forms not handled

- Spells chosen at run time: a local or parameter variable, a member assigned a non-constant value, array element
  (`BlinkSpells[i]`), function result (`GetNextTeleportSpell()`), or a container pick. These are listed as unresolved,
  never guessed (a member's constant values still yield rows).
- Casts made in another class's method (`echoAI->CastEchoingMaul(tank)`, `AqusirrEventHandler::Execute(...)`), a helper
  nested deeper than 2, or a function defined in another file.
- Cases that fall through without `break;` into the next label (only their own casts count).
- `TaskScheduler scheduler` lambdas, script-private event maps (`_events`, a local `EventMap`), and non-BossAI
  creatures (SmartAI is the other predictor path).
- BossAI base classes in another file, and BossAI subclasses with no registration macro / `CreatureScript` string
  (abstract bases); the report lists the unregistered classes.
- Event ids scheduled or dispatched through a non-constant expression; ids outside 1..65535.
- Difficulty-specific spell ids behind `DUNGEON_MODE` / `RAID_MODE` yield one row for every id (not keyed by difficulty).
- Preprocessor conditionals (`#if`) are not evaluated; every branch is read.

## Landing a compiler change with its SQL

A compiler change makes the SQL on `bots` stale, and the SQL regenerated on a slice branch is stale against the
compiler on main, so neither can land first. They land as a pair:

1. The compiler change is committed on a root `work/<name>` branch and the regenerated SQL on a `slice/<name>` branch of the clone. The
   root pre-commit (`check_ref.py --pending-slices`) passes when `bots` is stale but an unlanded `slice/*` branch
   (not in `bots`, carrying a different SQL file) is current under the new compiler. A boss script change whose SQL is
   not regenerated on any slice branch still fails.
2. `roadmap queue add N --kind slice --tool-branch work/<name>` queues the slice with the root branch as its companion
   (its diff against main may touch only `configs/` and `tools/boss-event-compiler/`). The drainer's promotion
   guard (`WOW_GUARDS_EXTRA_COMPILER`, the strict `check_ref.py --compiler FILE`, no pending-slices leniency) runs
   the companion's compiler against the batch tip, so a slice whose SQL does not match the new compiler is still
   refused. The drainer merges the companion into main before the promote and reverts it with a failed promote or watch.
