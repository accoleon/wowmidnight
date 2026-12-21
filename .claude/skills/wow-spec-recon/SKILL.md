---
name: wow-spec-recon
description: Player spec behavior reconstruction - a class spec's rotation priority, its talents' and procs' mechanics and its tier set bonuses - from the guides (Wowhead, Icy Veins, Method), SimulationCraft and QuestionablyEpic source, Warcraft Logs reference kills and DB2, compared with what our bot does. Read before tuning or debugging a bot's rotation, implementing a talent, proc or set bonus, or explaining why a spec's damage or healing is off retail.
---

# spec-recon: sources in, a sourced priority and a ours-vs-retail gap list out

The `wow-spawn-recon` skill rebuilds what a creature does; this one rebuilds what a player spec does. The rotation
itself is edited in the DSL (the `wow-rotation-dsl` skill); this skill decides what the rotation and the spell
scripts should do and proves where ours differ from retail.

## Sources

| source | gives | how |
|---|---|---|
| Warcraft Logs reference kills | what a real player of the spec cast, per minute and in order; buffs and their stacks; damage per hit with the caster's attack power or spell power at the cast; talents, gear and stats | `tools/wcl-ref/wcl-ref casts\|buffs\|events\|players`, `tools/telemetry/telemetry <slice> encounter N --ref` |
| Wowhead, Icy Veins, Method guides | the priority list per hero tree and build, the opener, the notes behind each line | Loading guide pages, Reading a saved guide page |
| SimulationCraft (`github.com/simulationcraft/simc`) | the action priority list (`ActionPriorityLists/default/<class>_<spec>.simc`) and each talent's, proc's and set bonus's implementation (`engine/class_modules/sc_<class>.cpp`) | `tools/research/research`, or the file read directly |
| Raidbots | runs SimulationCraft; adds no logic of its own. Its report names the SimulationCraft build and the talent string | only when a sim result is the reference |
| QuestionablyEpic (QE Live) | healer specs: spell values, set bonus and trinket models | `tools/research/research` |
| DB2 (`dev-tools/wowdb2/bin/wowdb2 spell <id>`) | the client data: effects, class masks, proc flags and chance, procs per minute, cooldown, charges | always, before a fix |
| third-party cores (`third-party-cores/`) | an existing script for the spell | `rg -n '<spell id>' third-party-cores/` |

A guide line is a target, not client data: where it and DB2 disagree, DB2 holds for the mechanic and the guide
for the priority. A value no source gives is fitted to the Warcraft Logs reference and says so in its comment.

## Choosing the build

Read the reference player's talents (`wcl-ref players`, the stage file) before reading a guide: the hero tree,
the cooldown choice (for Enhancement: Doom Winds, Ascendance or Deeply Rooted Elements) and the set pieces decide
which guide variant applies. The guide variant that matches the reference player's build is the source; another
hero tree's list fills only a line the matching list has no entry for.

## Loading guide pages

`tools/research/research "<question>"` (Bash `run_in_background`, then its findings file) answers a question across
the guides and SimulationCraft. For a guide's exact list, run `tools/spec-recon/spec-recon guide <file-or-url>
--tree <hero tree> [--build B] [--tab single|aoe|opener-single|opener-aoe]`: a URL loads by a plain fetch, then
headless Firefox (`tools/lib/pageload.py`, which reads Wowhead's script-held guide markup and passes Icy Veins'
challenge); with no `--tree` it lists the trees and builds the page offers. When neither reads the page, ask the user to save it from their browser (File > Save Page As,
HTML) into `docs/reference/` and read the saved file. A copy-paste from the page is incomplete: a line with a
collapsed note drops out.

## Reading a saved guide page

`spec-recon guide <saved file>` applies the rules below and prints the numbered lines with their notes; the formats
are for a page it does not parse.

- **Icy Veins**: one HTML holds every hero tree and build. Each `<li>` of the priority carries
  `rotation_line_preset-N_on|off` and `rotation_line_talent-N_on|off` classes; the build presets are the
  `data-preset` lists of `rotation_preset_item`, the talent names the labels of `rotation_switch_talent-N`. Keep a
  line whose classes all hold for the chosen preset and talents. A line's note is its `<details><summary>` block.
  The tabs are `rotation_build_0..3`: single target, AoE, single-target opener, AoE opener.
- **Wowhead**: the guide is the markup string passed to `WH.markup.printHtml(...)`. Hero trees are
  `[div display-options="...-Master"]` blocks, a line's hover note is the `[tooltip name=...]` it names, and
  `{spell N}` names a spell (resolve with `wowdb2`).
- **Method**: plain HTML; the hero tree sections are in the page text.

Write the chosen lists, with every line's note and condition, to the run's evidence as the source record.

## Ours against retail

Compare one measure at a time, each against the same reference player:
1. **Casts per minute** of every rotation spell and the cast order in the cooldown windows.
2. **Damage per minute and hits per minute** per spell.
3. **Damage per hit divided by the caster's attack power or spell power at the cast** (Warcraft Logs records it
   on the cast; ours from the `spells.dmgcalc` logger: `Logger.spells.dmgcalc=2,Server` in the slice's
   worldserver.conf logs base, power, coefficients and each spell modifier per hit). Per-hit damage alone mixes
   gear, buffs, critical strikes and taken modifiers.
4. **Buff uptime, stacks and proc rate** (`wcl-ref buffs` against our aura events), and a resource's gains and
   spends per minute by source.
In a Mythic+ dungeon, `tools/mplus-compare/mplus-compare audit` and `census` give measures 1 and 2 per spec and
ability against the stored retail run (the `wow-mplus-compare` skill).
A rate that matches solo against a target dummy but not in a raid points at the bot (movement, targeting, a
rotation gate); a rate that is off solo points at a spell script or client data.

## Checks that find spec defects

- An effect whose `SpellClassMask` is empty affects every spell of the family (`SpellInfo::IsAffected`).
- An aura with no proc-capable effect gets no generated proc entry: it needs a `spell_proc` row to proc at all.
- A triggered spell sharing a spender's class mask can consume the spender's resource; `TRIGGERED_DISALLOW_PROC_EVENTS`
  stops only procs nested inside the cast.
- A talent whose aura is a dummy does nothing without a script; a tooltip's "a share of the hit" is a script.
- A set bonus is a spell on the item set (`wowdb2`); its proc data may fire on any spell where the bonus names one.
- A bot rotation gate reading a spell's base cast time refuses an instant the caster's modifiers make.

## Hand-off

The run's report gives the sourced priority (which guide, which build, every note), the gap table ours against
retail, and each defect's cause with file:line, DB2 fact or Warcraft Logs numbers. Rotation changes go through the
`wow-rotation-dsl` skill; spell and set bonus scripts through a `wow_slice` run.
