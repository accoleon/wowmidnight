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

`OUT.sql` is a characters-DB file: `CREATE TABLE IF NOT EXISTS bot_boss_event_cast`, `DELETE FROM bot_boss_event_cast`,
sorted multi-row `INSERT`s. It is byte-for-byte deterministic for the same input (sorted, no timestamps). Columns:
`script_name, event_id, spell_id, target_kind, source` (`src/server/scripts/...:line` of the cast call). The primary
key is `(script_name, event_id, spell_id)`; when one event casts the same spell twice the first cast in source order
wins. The coverage summary (BossAI scripts found, scripts with rows, rows by target_kind, unresolved names with
`path:line`) goes to stderr and to `--report`.

## Staleness guard

The characters migration `sql/updates/characters/master/*_characters_bot_boss_event_cast.sql` on the trinitycore
clone's `bots` branch is generated, so an upstream change to a boss script (a rebase of `bots` onto origin/master)
leaves it stale. `check_ref.py` checks a git ref, not the working tree: it extracts `src/server/scripts` and the one
`*_characters_bot_boss_event_cast.sql` at the ref (`git archive`) into a temp dir and runs `--check` on them.

```bash
tools/boss-event-compiler/check_ref.py [--repo trinitycore] [--ref bots]   # 0 current, 1 stale / not exactly one SQL file, 2 unreadable ref
```

A stale file prints the regenerate command; run it in the clone and commit the result on `bots` (the file is
idempotent and edited in place):

```bash
cd trinitycore && ../tools/boss-event-compiler/compile_boss_events.py --scripts src/server/scripts --sql sql/updates/characters/master/<file>
```

Two callers: `./check.sh` runs `tools/tests/boss-event-ref.py` (full tier; `refs/heads/bots` of `trinitycore/`, plus a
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
- Several casts in one case (also both branches of `cond ? SPELL_A : SPELL_B`, and `RAND(...)` /
  `DUNGEON_MODE(a, b)` / `RAID_MODE(a, b)`): one row per spell. A case with no cast yields no row.
- Constants: `enum` / `enum class` (explicit values, implicit increments, expressions over other enumerators, `+ - * | & << >>`,
  hex), `static constexpr`/`const` integers, and `#define NAME value` / `NAME MODE_MACRO(a, b)`, from the .cpp and from
  its local `#include "x.h"` headers (transitive, resolved next to the includer, else the nearest same-named header in
  the scripts tree). `Q::NAME` matches the enum, struct or namespace named `Q`; where a name is defined twice, the
  nearest preceding definition in the same file wins.
- Comments, string and character literals are masked before any matching.

## Forms not handled

- Spells chosen at run time: a variable, member (`_spellId`), array element (`BlinkSpells[i]`), function result
  (`GetNextTeleportSpell()`), or a container pick. These are listed as unresolved, never guessed.
- Casts made in a helper the case calls (`CastBreath();`, `AqusirrEventHandler::Execute(...)`); the case yields no row.
- Cases that fall through without `break;` into the next label (only their own casts count).
- `TaskScheduler scheduler` lambdas, script-private event maps (`_events`, a local `EventMap`), and non-BossAI
  creatures (SmartAI is the other predictor path).
- BossAI base classes in another file, and BossAI subclasses with no registration macro / `CreatureScript` string
  (abstract bases); the report lists the unregistered classes.
- Event ids scheduled or dispatched through a non-constant expression; ids outside 1..65535.
- Difficulty-specific spell ids behind `DUNGEON_MODE` / `RAID_MODE` yield one row for every id (not keyed by difficulty).
- Preprocessor conditionals (`#if`) are not evaluated; every branch is read.
