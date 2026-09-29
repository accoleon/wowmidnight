# talent-compiler — Zygor leveling builds → `characters.bot_talent_build`

Compiles the ZygorGuidesViewer leveling guides' suggested builds into the ordered per-spec
purchase list `bot_talent_build`, replayed by `BotTalentMgr` for every bot with a real
specialization (roadmap 94→178). Committed: the tool, the schema
`local_sql_fixes/characters/2026_09_28_00_characters_bot_talent_build.sql` and this README;
nothing derived from the addon.

## What it reads

|source|what it gives|
|---|---|
|`Guides-Retail/TalentAdvisor-Builds.lua`|four ordered name arrays per class→spec→hero side (`classtalents`, `spectalents`, `herolefttalents`, `herorighttalents`)|
|`Code-Retail/TalentAdvisor-Data.lua`|`[class][spec][heroIndex][TalentName] = "x,y,choice"` — node position + choice ordinal|
|`data/dbc/enUS` (via `dev-tools/wowdb2`)|ChrSpecialization, TraitTreeLoadout, TraitNode, TraitNodeEntry, TraitNodeXTraitNodeEntry, TraitDefinition, SpellName, SpecSetMember, TraitCond, TraitNodeXTraitCond, TraitNodeGroupXTraitCond, TraitNodeGroupXTraitNode|
|`client/_retail_/…/ZygorGuidesViewer`|the addon (default `--addon`), read by sandboxed `extract.lua`|

## Why a *name* and a *coordinate* are both needed

A coordinate is ambiguous: class-tree roots overlap across specs (the death-knight specs);
hero-tree coordinates repeat across the two subtrees. The compiler indexes
`(tree, PosX, PosY, TalentName)` and matches the addon's `choice` ordinal against the node
entry ordinal; the node *name* is client data (`TraitDefinition.OverrideName`, else
`SpellName.Name` of `TraitDefinition.SpellID`), never the addon.

## Strictness rules

* **A whole build is refused, never a pick** — a partial tree is a *different* tree; `--out`
  is written only if ≥1 build resolved, starting with `DELETE FROM bot_talent_build`, so a
  spec that stops resolving loses its rows then.
* **Ambiguity is an error**: matching node entries narrow via `SpecSetMember` / `TraitCond`
  spec ownership, else the spec's starter loadout (`TraitTreeLoadoutEntry`); >1 survivor
  refuses the build and prints the candidates.
* **One entry per choice node** — two entries refuse the build.
* **Ranks must fit `TraitNodeEntry.MaxRanks`**: a repeated name is one, a tiered list
  (`{"x,y,1","x,y,2","x,y,3"}`) one per tier, matching the repetition count.
* **Hero sides must not contradict** (right-hero excludes left-hero); all hero picks land in
  *one* `TraitSubTreeID`.
* **The hero `SubTreeSelection` row is explicit** before the first hero purchase: the core
  activates a subtree only if the config carries it (`TraitMgr::ValidateConfig`); hero nodes
  without it are dead ranks.

## Purchase order + output

Zygor orders *within* an array but stamps no cross-array levels, so the compiler interleaves
class pick *i*, spec pick *i* and, from index 30, hero pick *i-30*. It is a *request* order:
the runtime commits a rank only if `TraitMgr::ValidateConfig` accepts the prefix, so a rank
whose currency is not unlocked yet is skipped that tick and retried on level-up.

```sql
DELETE FROM `bot_talent_build`;
INSERT INTO `bot_talent_build` (`spec_id`, `step_order`, `trait_node_id`, `trait_node_entry_id`) VALUES …
```

`step_order` is 1..N, one row per rank.

## Usage

```bash
tools/talent-compiler/import-talents.sh # schema + compile + import, one txn (autocommit=0)
tools/talent-compiler/import-talents.sh --check # row counts
python3 tools/talent-compiler/compile_talents.py # mapping report
```

Env: `DB_CONTAINER`, `DB_NAME`, `DB_USER`, `DB_PASS`, `TALENT_OUT`, `DBC_DIR`, `ADDON_DIR`.

## Coverage (2026-09-27, client 69933, 38 builds)

37 of 38 specs map, 3 035 purchased ranks. The refusal is Augmentation Evoker
(`evoker_aug_leveling`): its class-tree pick `Time Spiral` at `3900,6900,2` matches no node
entry in this client's data, so it is skipped — Augmentation bots keep their spec's baseline
kit and buy no talents.
