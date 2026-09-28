# talent-compiler — Zygor leveling builds → `characters.bot_talent_build`

Compiles the local ZygorGuidesViewer leveling guides' suggested talent builds into the
ordered per-specialization purchase list `bot_talent_build`, which `BotTalentMgr` replays
for every bot that carries a real specialization (roadmap items 94→178).

Nothing derived from the addon is committed. Only the tool, the schema
(`local_sql_fixes/characters/2026_09_28_00_characters_bot_talent_build.sql`) and this
README live in the repository.

## What it reads

| source | what it gives |
|---|---|
| `Guides-Retail/TalentAdvisor-Builds.lua` | per class → spec → hero side, four ordered name arrays per leveling build (`classtalents`, `spectalents`, `herolefttalents`, `herorighttalents`) |
| `Code-Retail/TalentAdvisor-Data.lua` | `[class][spec][heroIndex][TalentName] = "x,y,choice"`, the node position and the choice ordinal |
| `data/dbc/enUS` (via `dev-tools/wowdb2`) | `ChrSpecialization`, `TraitTreeLoadout`, `TraitNode`, `TraitNodeEntry`, `TraitNodeXTraitNodeEntry`, `TraitDefinition`, `SpellName`, `SpecSetMember`, `TraitCond`, `TraitNodeXTraitCond`, `TraitNodeGroupXTraitCond`, `TraitNodeGroupXTraitNode` |
| `client/_retail_/…/ZygorGuidesViewer` | the addon itself (default `--addon`) |

Both Lua files are loaded by `extract.lua` in a sandboxed `lua` process, which prints one
JSON object per build. No addon code executes.

## Why a *name* and a *coordinate* are both needed

A coordinate alone is ambiguous: several specializations share one class tree and their
roots overlap (the death-knight specs sit on the same nodes), and a hero tree's
coordinates repeat across the two hero subtrees. The compiler therefore indexes
`(tree, PosX, PosY, TalentName)` and matches the addon's `choice` ordinal against the
node entry ordinal.

The node's *name* comes from the client's own data — `TraitDefinition.OverrideName`, else
the `SpellName.Name` of `TraitDefinition.SpellID` — never from the addon.

## Strictness rules

* **A whole build is refused, never a single pick.** A partially-resolved tree is a
  *different* tree, not an incomplete one. `--out` is only written when at least one build
  resolved, and its first statement is `DELETE FROM bot_talent_build`, so a spec that stops
  resolving loses its rows in the same run.
* **Ambiguity is an error, not a coin flip.** If a coordinate matches more than one node
  entry, the compiler narrows with `SpecSetMember` / `TraitCond` spec ownership and, as a
  last resort, the specialization's own starter loadout (`TraitTreeLoadoutEntry`); when
  that leaves more than one candidate the build is refused and the candidates are printed.
* **A choice node may only be bought with one entry** — two different entries of the same
  choice node refuse the build.
* **Rank purchases must fit `TraitNodeEntry.MaxRanks`.** A name repeated in the array is a
  rank; a tiered coordinate list (`{"x,y,1","x,y,2","x,y,3"}`) expands to one rank per
  tier and must match the name's repetition count.
* **Hero sides must not contradict** (a build with right-hero picks may not have left-hero
  picks) and all hero picks must land in *one* `TraitSubTreeID`.
* **The hero `SubTreeSelection` row is emitted explicitly**, immediately before the first
  hero purchase: this core activates a hero subtree only when the config carries that
  selection entry (`TraitMgr::ValidateConfig`), so hero nodes without it would be dead
  ranks.

## Purchase order

Zygor supplies order *within* each array but no cross-array level stamps, so the compiler
interleaves: class pick *i*, spec pick *i*, and — from index 30 on — hero pick *i-30*.
This is a *request* order, not a guarantee: the runtime commits a rank only when the core's
`TraitMgr::ValidateConfig` accepts the resulting prefix, so a rank whose class, spec or
hero currency has not unlocked at the bot's level is skipped on that tick and retried when
the bot levels. A step that never becomes legal costs nothing.

## Output

```sql
DELETE FROM `bot_talent_build`;
INSERT INTO `bot_talent_build` (`spec_id`, `step_order`, `trait_node_id`, `trait_node_entry_id`) VALUES …
```

`step_order` is 1..N and one row is one rank.

## Usage

```bash
tools/talent-compiler/import-talents.sh            # compile + import into the live DB
tools/talent-compiler/import-talents.sh --check     # row counts only
python3 tools/talent-compiler/compile_talents.py    # prints the per-spec mapping report
```

`import-talents.sh` applies the schema, compiles and imports inside one transaction with
`autocommit=0`. Env overrides: `DB_CONTAINER`, `DB_NAME`, `DB_USER`, `DB_PASS`,
`TALENT_OUT`, `DBC_DIR`, `ADDON_DIR`.

## Coverage (2026-09-27, client 69933, 38 suggested builds)

37 of 38 specializations map, 3 035 purchased ranks. The one refusal is Augmentation
Evoker (`evoker_aug_leveling`): its class-tree pick `Time Spiral` at `3900,6900,2` matches
no node entry in this client's data, so the build is skipped and named — Augmentation bots
keep their spec's baseline kit and no purchased talents.

Every suggestion the compiler cannot map is printed with the exact reason; a new addon
revision or a client-data change shows up as a coverage change in that report, not as
silently wrong rows.
