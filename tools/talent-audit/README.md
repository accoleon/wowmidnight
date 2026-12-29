# talent-audit

Lists every spell a spec build has and says whether our core does something with it.

    tools/talent-audit/talent-audit --stage docs/reference/wcl/12825-dungeon-mythic-plus-den-of-nalorakk.stage \
        --server-log logs/worldserver/Server.log --out-dir docs/evidence/talent-audit
    tools/talent-audit/talent-audit --talents <export string> [--json] [--all-spells]
    tools/talent-audit/talent-audit --wcl Rq8vjW6TXLaMwYPA#1 --bot Brewmaster     # through stage-library from-report

Input is a talent export string (`--talents`), the bots of a stage file (`--stage`, `--bot` filters by Class-Spec),
or a Warcraft Logs report#fight (`--wcl`). The decoder is `stage-library`'s `Talents` (the Python port of
`BotTalentMgr::DecodeExportString`).

## The spells

| kind | source |
|---|---|
| `talent`, `hero` | each selected trait node entry -> `TraitDefinition.SpellID`, with its rank |
| `granted` | entries the core grants the spec for free (`TraitCond` type Granted) |
| `spec-passive` | `SpecializationSpells` of the spec with the spell level reached |
| `class-passive` | `SkillLineAbility` of the class skill lines, acquire method 1, 2 or 4, as `Player::LearnSkillRewardedSpells` |
| `mastery` | `ChrSpecialization.MasterySpellID` |
| `active` | the spec and class spells that are not passive; listed only with `--all-spells`, always counted as spells the player has |

## The verdicts

- `script`: a `spell_script_names` row names a class registered in `trinitycore/src/server/scripts`
  (`RegisterSpellScript`, the pair and `WithArgs` forms, `...Loader("name")`). A script whose
  `Spell N did not pass Validate() function of script X` line is in `--server-log` is not attached: the spell is judged by
  its effects and carries the Validate flag.
- `core`: the effect type has a handler in `SpellEffects.cpp` that is not `EffectNULL`/`EffectUnused`; the aura type has a real
  handler in `SpellAuraEffects.cpp`, or `HandleNoImmediateEffect`/`HandleNULL` and a game source other than
  `SpellAuraDefines.h`, `SpellInfo.cpp` and the `Bot*` files names it (a query reads it); a proc aura has proc flags or a
  `spell_proc` row and a trigger spell in client data; a spell modifier (`ADD_FLAT/PCT_MODIFIER`, `_BY_SPELL_LABEL`) matches a
  spell the player has (same `SpellFamilyName` and a shared class mask bit, an empty mask is the whole family; a label the spell
  carries in `SpellLabel`). A triggered spell that is itself unhandled makes the caller unhandled (two levels).
- `dummy-unhandled`: `SPELL_AURA_DUMMY`, `PERIODIC_DUMMY`, `SPELL_EFFECT_DUMMY`, `SCRIPT_EFFECT` with no script; a type with no
  handler and no reader; a spell modifier matching nothing the player has. A DUMMY aura may be read by another spell's script
  through `HasAura`; the reason names the game and spell script sources that contain the spell id.
- `unknown`: a type missing from the handler tables, a proc aura with neither proc flags nor a `spell_proc` row, a trigger spell
  absent from client data, a spell with no effects.

Heuristics that cannot see: scripts attached by hooks to other spells, `SpellMgr` proc defaults, conditions on
`LearnedOrAutomaticCharLevel` class spells, and per-difficulty effects (difficulty 0 only).

## World rows

Default: the world SQL replayed in order (the pinned TDB dump, `trinitycore/sql/updates/world`):
`INSERT`/`REPLACE`/`DELETE` of `spell_script_names` and `spell_proc`; other statement forms are counted as not understood.
`--db "docker exec tc-probe-db mysql --default-character-set=utf8mb4 -uroot -ptcprobe world -N -e"` reads the exact rows from the tc-probe snapshot instead.

## Tests

    uv run --with pytest --with click python -m pytest tools/talent-audit/tests -q
