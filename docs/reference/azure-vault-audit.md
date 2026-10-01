# The Azure Vault (map 2515) - full content audit (roadmap item 142)

One inventory of the whole dungeon, with a verdict and the evidence per item, produced after the user hit three
consecutive content gaps there (items 134 Leymor, 140 trash, 141 Book of Translocation) and asked for the map to be
swept as a whole rather than one report at a time. Behavioural reference: the user's
<https://www.wowhead.com/guide/dungeons/azure-vault-strategy>; `third-party-cores/stefalwow/` (a 12.x fork) and
`third-party-cores/azerothcore-wotlk/modules/mod-playerbots/` for anything they answer.


> **Correction (2026-09-27, item 145):** this audit attributes the post-Book trash's silence to `creature_template_spell` having no row. That is **wrong in both directions**, and it was settled by a controlled experiment: adding those rows alone for entry 186741 (`ainame=[]`, `cts rows=2`) produced **0 casts** while the mob was fighting (52 engagement lines) and a scripted neighbour cast 17×; and `creature_template_spell` is **not** the client's spell list either - nothing sends it to a client. The silence was an **empty `AIName`**: `CreatureAISelector::SelectAI` (`CreatureAISelector.cpp:30-107`) falls through to `AggressorAI` for a hostile non-civilian, and `AggressorAI::UpdateAI` (`CombatAI.cpp:39-42`) is only `UpdateVictim()`, so there is no cast path at all. The fix is a caster-capable AI plus the spells it reads (`SmartAI` + `smart_scripts`), which took the same entries to 44×/3× casts.

**Read this before adding Azure Vault content.** It says what already works, so the next surprise is a line in this
table rather than another round trip.

> **Correction (2026-09-27, item 153):** this audit calls `Polymorphic Rune` (195638) and `Errant Pages` (196205)
> **"INERT"** triggers. That is **wrong**: both ran `AggressorAI` and meleed players for 119-432 damage per swing, and the
> audit's "measured inert" probe could not have seen it - it counted log lines *naming the creature*, and a bot that
> cannot target the prop emits none while it is being hit. The instrument that works is `Logger.entities.unit=2`, which
> logs `AttackerStateUpdate: Creature-0-1-2515-0-196205-... attacked Player-1-... for 205 dmg` (`Unit.cpp:2338`):
> **245** such lines for 195638 and **64** for 196205 on a slice stack with a bot standing on each, and **0** lines in
> which a bot targets either prop. Item 153 fixed both
> (`2026_09_27_13_world_azure_vault_polymorphic_rune_trap.sql`): 195638 is now the SmartAI polymorph ground trap the
> icy-veins guide describes ("circles on the ground ... polymorph you for 20 sec ... a small grace period to get out of
> the circle ... also dispellable"), 196205 is `NullCreatureAI`. The two table rows and section 6 are corrected in place;
> `Cosmetic Barrier Stalker` (196211) is the third entry of the same shape and is deliberately left for a human.

Evidence sources: live world DB (`wowmidnight-db`, read-only), client DB2s via `dev-tools/wowdb2`
(`data/dbc/enUS`), the live branch's source (`trinitycore/`, branch `bots`), a purpose-built slice stack
(`azurevaultsweep`, logs archived under `stacks/azurevaultsweep-logs-20260927-130248/`), and the worldserver's own
`DBErrors.log` (its startup pass reports bad `creature_template`/`gameobject` data by entry).

> **Note (2026-10-01): the `stacks/*-logs-*/` archive paths cited in this audit were removed and no longer
> resolve.** The citations are kept verbatim as the record of what was measured and where it came from — the
> measured values, the A/B arms and the commands stand on their own. Not rewritten, per
> [`docs/history/README.md`](../history/README.md): a killed citation is noted, never falsified.

## Map facts

| | |
|---|---|
| creatures | **225 spawns / 44 entries**, one area (`zoneId/areaId` 13954), every spawn `PhaseId 0`, `terrainSwapMap 0` |
| gameobjects | **19 spawns / 15 entries** |
| instance | `instance_template(2515, parent 0, 'instance_azure_vault')`; registered by `dragon_isles_script_loader.cpp:26,46` |
| difficulty | all spawns `spawnDifficulties '2,8,23,1'` (1 normal, 2 heroic, 8 mythic, 23 m+); `LFGDungeons` 2332 = map 2515 DifficultyID 1 |
| `StaticFlags1..8` | **all zero for every entry on every difficulty** (1, 2, 23) - so no `IGNORE_COMBAT` anywhere; this was checked per row, not just at DifficultyID 0 |
| `creature_static_flags_override` | no rows for the map |
| `creature_template_spell` | **no rows for any of the map's 44 entries** (and only 5 rows in the whole 180000-200000 range, of 9586 total) - see gap G1 |
| `smart_scripts` | **no row for any creature on the map**. The single map-adjacent row (`entryorguid 190510`, `source_type 1`) belongs to gameobject 190510 `Captured Jormungar Spawn`, not to creature 190510 `Vault Guard` - entry numbers are per-table and this map has several collisions |

Column notes for the creature table below. `uf1/uf2/uf3` are the *effective* `unit_flags`/`2`/`3`
(`*` = the core strips that bit at load, see `ObjectMgr.cpp:1119-1141` and the `DBErrors.log` lines per entry).
`AI the core picks` is derived from this tree's rules: empty `AIName` -> select-by-permit
(`CreatureAISelector.cpp:71-83`), i.e. `NullCreatureAI` for `flags_extra & 0x80` triggers (`PassiveAI.cpp:38-47`),
`CritterAI` for `type 8`, `ReactorAI` for civilian/neutral-to-all (`ReactorAI.cpp:21-26`), `AggressorAI` otherwise
(`CombatAI.cpp:32-37`). `faction 0` is **not** "neutral": `FactionTemplate.db2` has no id 0, so
`ObjectMgr::CheckCreatureTemplate` (`ObjectMgr.cpp:1022-1027`) rewrites it to **35** = Faction 31 "Villian"
(FriendGroup 1, EnemyGroup 0) = *friendly to players*.

## 1. Every spawned creature entry

| entry | name | n | z | faction | uf1 | uf2 | uf3 | fx | AI the core picks | ScriptName | spawn MovementType | RegenHealth | spawn auras | script in tree | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 171322 | Global Affix Stalker | 1 | 594.5..594.5 | 35 Villian (FRIENDLY) | NON_ATTACKABLE + UNINTERACTIBLE | REGEN_POWER | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | by design (item 130 shipped) - faction 35 + NON_ATTACKABLE, spawnDifficulties 8,23 |
| 186644 | Leymor | 1 | 555.6..555.6 | 16 Monster | UNK_6 | 0 | 0 | 0 | AggressorAI | `boss_leymor` | 0 | 1 | - | ours+stefalwow | WORKS after item 134 (boundary z); `boss_leymor` bound; Reg=1 harmless once engaged |
| 186737 | Telash Greywing | 1 | 339.6..339.6 | 16 Monster | UNK_6 | 0 | 0 | 0 | AggressorAI | `boss_telash_greywing` | 0 | 1 | - | ours+stefalwow | WORKS - `boss_telash_greywing` bound, 3x Vault Rune 197204 in creature_summon_groups, AT 26586 scripted |
| 186738 | Umbrelskul | 1 | 157.8..157.8 | 16 Monster | UNK_6 | 0 | 0 | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - no ScriptName and no `boss_umbrelskul.cpp` here or in stefalwow: melee-only "boss", none of its mechanics. defer 138 |
| 186739 | Azureblade | 1 | 428.1..428.1 | 16 Monster | UNK_6 | 0 | 0 | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - no ScriptName and no `boss_azureblade.cpp` here or in stefalwow. defer 138 |
| 186740 | Arcane Construct | 5 | 425.2..425.7 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 | ,- | none anywhere | OK as a body - hostile, AggressorAI, no aura; but NO SPELLS (creature_template_spell empty, see gap G1): Arcane Bash missing |
| 186741 | Arcane Elemental | 10 | 425.3..510.5 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | OK as a body; NO SPELLS: Arcane Bolt / Waking Bane missing |
| 187139 | Crystal Thrasher | 2 | 510.5..594.3 | 14 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 |  | none anywhere | FIXED by item 140 (2026_09_27_09: cleared the per-spawn 375407 Ready-Defense stun); faction 14 was already right |
| 187154 | Unstable Curator | 3 | 508.1..508.1 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 | 387789,387789 18950 | none anywhere | OK as a body; NO SPELLS: Heavy Tome / Forbidden Knowledge missing (carries spawn aura 387789) |
| 187155 | Rune Seal Keeper | 5 | 425.3..508.2 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0,2 | 1 | - | none anywhere | OK as a body; NO SPELLS: Icy Bindings / Condensed Frost missing |
| 187159 | Shrieking Whelp | 3 | 594.3..594.7 | 14 Monster | 0 | REGEN_POWER | 0 | 0 | AggressorAI | - | 2 | 1 | 370756 370223 | none anywhere | OK as a body, RANDOM-wander/patrol spawns; NO SCRIPT: the guides Shriek (pull-the-area cast) is absent |
| 187160 | Crystal Fury | 9 | 510.5..594.3 | 14 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 |  | none anywhere | FIXED by item 140 (2026_09_27_09 cleared 375407); faction 14 was already right |
| 187240 | Drakonid Breaker | 5 | 342.5..389.2 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0,2 | 1 | -,18950 | none anywhere | OK as a body; NO SPELLS: Shoulder Slam / Bestial Roar missing |
| 187242 | Tarasek Looter | 14 | 342.5..388 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0,2 | 1 | ,- | none anywhere | OK as a body; NO SPELLS |
| 187246 | Nullmagic Hornswog | 10 | 343.3..393.3 | 16 Monster | UNK_6 + SKINNABLE* | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | OK as a body; NO SPELLS: Null Stomp missing |
| 188100 | Shrieking Whelp | 3 | 510.5..510.5 | 14 Monster | 0 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 | 370756 371042 | none anywhere | OK as a body; NO SCRIPT: Shriek absent (same gap as 187159) |
| 188714 | Small Arcane Rune | 6 | 427.3..510.4 | 148 neutral | IMMUNE_TO_NPC + UNINTERACTIBLE | REGEN_POWER + UNTARGETABLE_BY_CLIENT + INFINITE_AOI* | FORCE_HIDE_NAMEPLATE | 0 | ReactorAI | - | 0 | 1 | 371537 | none anywhere | by design - neutral-to-all rune trigger, IMMUNE_TO_NPC, visibilityDistanceType 5; no script, cosmetic |
| 189555 | Astral Attendant | 6 | 425.4..427.8 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | OK as a body; NO SPELLS: Unstable Power missing |
| 190510 | Vault Guard | 6 | 427.8..432.1 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0,2 | 1 | - | none anywhere | OK as a body; NO SPELLS: Ice Cutter missing |
| 190517 | Azure Vaults Crystal | 1 | 426.7..426.7 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC + UNINTERACTIBLE | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 |  | none anywhere | by design - IMMUNE_TO_PC / IMMUNE_TO_NPC crystal prop, inert |
| 191164 | Arcane Tender | 3 | 555.6..555.6 | 16 Monster | UNK_6 + SKINNABLE* | REGEN_POWER | 0 | 0 | AggressorAI | `npc_arcane_tender` | 0 | 1 | - | ours+stefalwow | WORKS - `npc_arcane_tender` bound (the Leymor ritual casters, item 134) |
| 191313 | Bubbling Sapling | 12 | 555.5..555.9 | 16 Monster | 0 | REGEN_POWER | 0 | 0 | AggressorAI | - | 1 | 1 | - | none anywhere | OK as a body - hostile, RANDOM wander 3 (this is the one legitimate "wanders" family); spawned 12x |
| 191739 | Scalebane Lieutenant | 1 | 427.7..427.7 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 2 | 1 | 377980 378065 18950 | none anywhere | OK as a body; NO SPELLS: Spellfrost Breath / Ice Cutter missing |
| 194602 | Book of Translocation | 1 | 511.1..511.1 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - the "Proceed onward." gossip option has no handler (menu 28961); no ScriptName/AIName in this tree or stefalwow. defer 141 |
| 194618 | Book of Translocation | 1 | 508.1..508.1 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - npcflag=1 GOSSIP with NO creature_template_gossip row at all: right-click opens nothing. defer 141 |
| 194712 | Book of Translocation | 3 | 509.3..509.4 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - menu 29009/29011/29012/29013 "Proceed onward." with no handler. defer 141 |
| 194713 | Book of Translocation | 1 | 425.7..425.7 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - menu 29009/29011/29012/29013 "Proceed onward." with no handler. defer 141 |
| 194714 | Book of Translocation | 1 | 344.6..344.6 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - menu 29009/29011/29012/29013 "Proceed onward." with no handler. defer 141 |
| 194715 | Book of Translocation | 3 | 340.5..340.5 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - menu 29009/29011/29012/29013 "Proceed onward." with no handler. defer 141 |
| 195432 | Book of Translocation | 1 | 426.7..426.7 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - npcflag=1 GOSSIP with NO creature_template_gossip row at all: right-click opens nothing. defer 141 |
| 195434 | Book of Translocation | 1 | 426.3..426.3 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - npcflag=1 GOSSIP with NO creature_template_gossip row at all: right-click opens nothing. defer 141 |
| 195638 | Polymorphic Rune | 64 | 342.5..508.1 | 16 Monster | UNINTERACTIBLE | NOCOMBATLOG_NPCS* | UNK0* + UNK23 + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | **CORRECTED, and now FIXED (item 153): it is a polymorph ground trap that was fighting.** `UNIT_FLAG_UNINTERACTIBLE` stops *being attacked* (`Unit.cpp:8602`, `Object.cpp:2385`) but not *attacking* (`Creature.cpp:2111` checks only the victim), so the empty `AIName` + hostile faction 16 made it `AggressorAI` and it **meleed** - measured **245** hits of 119-432 dmg on a bot standing on it, 0 log lines with a bot targeting it. The icy-veins guide describes it exactly ("circles on the ground ... polymorph you for 20 sec ... a small grace period to get out of the circle ... also dispellable"); item 153 implements that: `AIName='SmartAI'`, `REACT_PASSIVE` on spawn, then a 3 s-grace cycle casting **386368** (chicken polymorph, `MECHANIC_POLYMORPH`, MAGIC-dispellable, `SpellDuration` 20 s on diff 0/2) on players still within 4 yd. After: 0 melee lines, cast verified |
| 196102 | Conjured Lasher | 16 | 594.3..595.2 | 16 Monster | UNK_6 + SKINNABLE* | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | OK as a body - hostile, template aura 177645 "Submerged"; NO SPELLS: Mystic Vapors missing. NOTE unit_flags 67108928 is SKINNABLE / UNK_6, NOT rooted (and the core strips SKINNABLE) - item 140s "rooted" reading was wrong |
| 196115 | Arcane Tender | 2 | 594.3..594.5 | 16 Monster | UNK_6 + SKINNABLE* | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | HALF-BROKEN - the second Arcane Tender generation has NO ScriptName (no reference row either) while 191164 has npc_arcane_tender |
| 196116 | Crystal Fury | 6 | 425.2..508.5 | 14 Monster | 0 | 0 | 0 | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | FIXED by this slice (2026_09_27_08): was faction 0 -> core forced 35 (friendly, inert); now 14 |
| 196117 | Crystal Thrasher | 2 | 425.7..508.2 | 16 Monster | UNK_6 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0,2 | 1 | - | none anywhere | OK - hostile Crystal Thrasher, no aura stun, fights normally (this is the one the bot already fought before any fix) |
| 196205 | Errant Pages | 3 | 509.2..509.6 | 14 Monster | UNINTERACTIBLE | REGEN_POWER + NOCOMBATLOG_NPCS* | UNK0* + UNK23 + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | **CORRECTED, and now FIXED (item 153): it was fighting too.** Same shape as 195638 and the same bug: **64** measured melee hits (119-432 dmg) on a bot standing on it, 0 lines with a bot targeting it - 387789 is a cosmetic aura (`SPELL_EFFECT_SPAWN` 46 + `AURA_DUMMY`), so ALL of its damage was melee. Its wowhead page lists no abilities and no location and neither guide describes it, so there is nothing to implement faithfully: minimal non-aggression fix, `AIName='NullCreatureAI'` (REACT_PASSIVE + `SetCanMelee(false)`, `PassiveAI.cpp:32-36`). After: 0 melee lines |
| 196211 | Cosmetic Barrier Stalker | 2 | 334.3..416.6 | 14 Monster | UNINTERACTIBLE | REGEN_POWER + NOCOMBATLOG_NPCS* | UNK0* + UNK23 + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | 387834,387835 | none anywhere | **THIRD entry of the same shape on this map (faction 14 + UNINTERACTIBLE + empty AIName + no script + `AggressorAI`), NOT touched by item 153** - the user reported two props and neither guide describes this barrier or its intent, so it is a human decision, not a silent change. Item 153's census (395 spawned entries are hostile + UNINTERACTIBLE + `AggressorAI`; 392 of them with no script/spells/summon) puts it in the same class as the two above, and it is the same kind of trap/barrier prop |
| 196693 | Shimmering Geode | 3 | 157.8..157.8 | 14 Monster | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | by design - IMMUNE_TO_PC + IMMUNE_TO_NPC crystal prop (Umbrelskul room), inert |
| 197081 | Sindragosa | 1 | 594.5..594.5 | 35 Villian (FRIENDLY) | 0 | REGEN_POWER | 0 | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | PARTIAL - gossip 29759 has 3 teleport options with no handler (agent 0 OptionNpc/GossipNpcOptionID/SpellID all empty) and she is spawned from the start rather than after Leymor; destinations absent (spell_target_position has no map-2515 row). see gaps G2 |
| 197643 | Icy Crystal | 1 | 342.5..342.5 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC + UNINTERACTIBLE | UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 |  | none anywhere | by design - IMMUNE_TO_PC / IMMUNE_TO_NPC, creature_template_movement HoverInitiallyEnabled 1, no script |
| 198422 | Tome of Transmogrification | 2 | 389.2..511 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - npcflag=1 GOSSIP but NO creature_template_gossip row and no menu anywhere -> right-click does nothing at all |
| 199545 | Book of Translocation | 1 | 339.6..339.6 | 35 Villian (FRIENDLY) | IMMUNE_TO_PC + IMMUNE_TO_NPC | REGEN_POWER + UNTARGETABLE_BY_CLIENT | UNK0* + FORCE_HIDE_NAMEPLATE | 0 | AggressorAI | - | 0 | 1 | - | none anywhere | BROKEN - npcflag=1 GOSSIP with NO creature_template_gossip row at all: right-click opens nothing. defer 141 |
| 199614 | Telash Greywing | 1 | 388.9..388.9 | 16 Monster | UNK_6 + IMMUNE_TO_PC + IMMUNE_TO_NPC | 0 | UNK0* | 0 | AggressorAI | - | 0 | 1 |  | none anywhere | by design INERT - IMMUNE_TO_PC + IMMUNE_TO_NPC; this is the entry azure_vault.h:44 calls BOSS_TELASH_GREYWING while 186737 is the boss. defer 138 |

## 2. Every gameobject on the map

Columns: entry | name | type | Data0 | Data1 | Data7 (pageID) | Data10 (spell) | Data19 (gossipID) | Data20 (AllowMultiInteract) | ScriptName | IconName | spawns | spawnDifficulties | z | `gameobject.state`.

| 245606 | Cylinder Collision | 5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | x2 | 2,8,23,1 | 556.3 | 1 |
| 246779 | Font of Power | 49 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | x1 | 8,23 | 594.5 | 1 |
| 247008 | Cylinder Collision | 5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | x2 | 2,8,23,1 | 556.3 | 1 |
| 252248 | Instance Portal | 5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | x2 | 1,2,8,23 | 597.5 | 1 |
| 319264 | [DNT] Collision - Box | 5 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | x1 | 2,8,23,1 | 560.8 | 1 |
| 343701 | Collision Cylinder (1.1) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | x2 | 2,8,23,1 | 344.5 | 1 |
| 377951 | 10DU_ArcaneVaults_Door01 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | x1 | 2,8,23,1 | 555.8 | 1 |
| 377952 | 10DU_ArcaneVaults_Door01 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | - | - | x1 | 2,8,23,1 | 427.6 | 0 |
| 380536 | 10DU_ArcaneVaults_Door01 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | - | - | x1 | 2,8,23,1 | 556 | 0 |
| 380537 | 10FX_Generic_Dragon_Blue_Door02 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | x1 | 2,8,23,1 | 431.3 | 1 |
| 385528 | Archival Parchment | 10 | 0 | 0 | 0 | 0 | 30293 | 1 | - | openhandglow | x1 | 2,8,23,1 | 595.4 | 1 |
| 385529 | Archival Parchment | 10 | 0 | 0 | 0 | 0 | 30294 | 1 | - | openhandglow | x1 | 2,8,23,1 | 511.5 | 1 |
| 385530 | Archival Parchment | 10 | 0 | 0 | 0 | 0 | 30295 | 1 | - | openhandglow | x1 | 2,8,23,1 | 429.1 | 1 |
| 385531 | Archival Parchment | 10 | 0 | 0 | 0 | 0 | 30296 | 1 | - | openhandglow | x1 | 2,8,23,1 | 389.6 | 1 |
| 385532 | Archival Parchment | 10 | 0 | 0 | 0 | 0 | 30297 | 1 | - | openhandglow | x1 | 2,8,23,1 | 344.5 | 1 |

Verdicts:

* **245606 x2, 247008 x2, 319264, 343701 x2** - collision geometry (rows/boxes/cylinders) with no lock and no script.
  **By design**: they are the invisible walls. The core has no `Use` case for type 5 beyond the generic path and none
  at all that matters here, so "does nothing when clicked" is correct.
* **252248 `Instance Portal` x2** - the same position twice (`-5040.0, 1013.9, 597.5`) with `spawnDifficulties`
  `1,2,8,23` and `2,8,23,1`, i.e. **the same effective set twice**: a cosmetic duplicate. type 5 generic,
  `Data3` (GiganticAOI) 1, no script -> clicking it does nothing in this core. **Leaving the dungeon does not depend
  on it**: the map's spawned areatrigger (below) carries the teleport action.
* **246779 `Font of Power`** - type **49 = `GAMEOBJECT_TYPE_KEYSTONE_RECEPTACLE`**, only on difficulties `8,23`
  (mythic/m+), `Data0` (its only field: InteractRadiusOverride) 0, no ScriptName, and `GameObject::Use` has **no case**
  for type 49. So it is **inert**: the mythic+ keystone placement is not implemented for this object. Consistent with
  the rest of the M+ surface in this repo; recorded, not a defect to fix here.
* **377951 / 377952 / 380536 (`10DU_ArcaneVaults_Door01`) and 380537 (blue door)** - type 0 doors, no lock, no
  script. `380536` (`GO_ARCANE_VAULTS_DOOR_LEYMOR_ENTRANCE`) and `377951` (`..._LEYMOR_EXIT`) are bound by
  `instance_azure_vault.cpp`'s `DoorData` (`azure_vault.h:53-54`), so the instance closes/opens them: **by design**.
  `377952` and `380537` are not in that `DoorData` and carry `state` 0/1 respectively - decoration/collision.
  Note the core does **not** read `door.startOpen` (`GameObject.cpp:1108` only reads `transport.startOpen`), so the
  `Data0 = 1` on 377952/380536 is inert; `gameobject.state` is what decides.
* **385528-385532 `Archival Parchment` x5** - type **10 goober**, and this is the interesting one: `Data19` is set
  (`30293..30297`) and in this tree's layout (`GameObjectData.h:254-303`) goober field 19 **is `gossipID`**, so
  `GameObject::Use` calls `PrepareGossipMenu(this, 30293..30297)` (`GameObject.cpp:2875-2878`). `world.gossip_menu`
  has **no row for any of those ids** (nearest neighbours 30243 and 30312), so clicking a parchment opens an *empty*
  gossip: no text, no option, no action (it does flip its own state, because `Data20 = AllowMultiInteract = 1`).
  The only `npc_text` at those ids is `30293`, whose `BroadcastTextID0` 121622 is unrelated Grimtotem quest text
  ("...the one they call $ct. So this "Earthen Ring" answers to you now...") from an ancient build
  (`VerifiedBuild 22810`). A search of the whole world DB for a candidate parchment text found nothing
  (`npc_text` -> `broadcast_text` rows mentioning "Archival"/"Azure Vault" are all other zones' objects).
  **Verdict: broken, and not restorable from this tree** - neither this DB nor `stefalwow` contains the menu, and its
  text is not in the client data we can read. Needs the retail/client content.
* **`Tome of Transmogrification` (creature 198422 x2)** belongs in the interaction list even though it is a creature:
  `npcflag = 1` (GOSSIP) with **no `creature_template_gossip` row** -> right-click opens nothing at all.

## 3. The encounters

| boss | entry | `ScriptName` | script file | verdict |
|---|---|---|---|---|
| Leymor | 186644 | `boss_leymor` | `AzureVault/boss_leymor.cpp` (both trees) | **works** after item 134's boundary-z fix; instance script carries exactly one boundary, and the room's `z 555.59` is now in it |
| Azureblade | 186739 | *(none)* | **none, in either tree** | **not ported**: this core has no `boss_azureblade.cpp` at all. As spawned it is a hostile `AggressorAI` melee mob with no spells - a tank-and-spank, not the fight. Roadmap item 138 |
| Telash Greywing | 186737 | `boss_telash_greywing` | `AzureVault/boss_telash_greywing.cpp` (both trees) | **works**: the script is bound, its 3 `Vault Rune` 197204 summons are in `creature_summon_groups`, its ATs (30679 `Frozen Ground`, 26586 `at_telash_greywing_vault_rune`) and its 6 spell scripts + conditions are all present |
| Telash Greywing | **199614** | *(none)* | - | the **second** entry: `IMMUNE_TO_PC + IMMUNE_TO_NPC` -> it can neither attack nor be attacked. This is the *cosmetic/quest* actor, and `azure_vault.h:44` names **this** entry `BOSS_TELASH_GREYWING` while the encounter's data is bound to 186737. A code-constant bug, not a world-data one. Roadmap item 138 |
| Umbrelskul | 186738 | *(none)* | **none, in either tree** | **not ported**, same shape as Azureblade. Roadmap item 138 |

So of the four encounters, **two run and two are unported content** - and neither of the two is a binding oversight
(no `boss_azureblade.cpp`/`boss_umbrelskul.cpp` exists anywhere, and the AzureVault script directory is byte-identical
between this tree and `stefalwow`).

Supporting data that *is* present for the two working bosses (checked, because a missing one would look like a boss
bug): `creature_summon_groups` for 186737 (3x 197204), `areatrigger_template` 29766/29888/29793/30679/30743,
`areatrigger_create_properties` 25356/25390/25515/26505/26586 (with `at_leymor_arcane_eruption` and
`at_telash_greywing_vault_rune` bound), `spell_script_names` for all 13 Leymor/Telash spells, the `conditions` rows
(374720/375732/375738/375652/374570/390209/388008), `conversation_template` 19967 + its actor (guid 9001910 ->
creature 186737), and `creature_text` for both.

Two smaller gaps in that support: `creature_template_movement` has a row for 197643 but **not for 197204**
(`stefalwow` has `Ground 0, Flight 1, Rooted 1` for it), so the summoned Vault Rune is not rooted/hovering; and
`creature_template_addon` has no Leymor row at all (correct - `boss_leymor::JustAppeared` applies the Stasis aura
itself, which is why `stefalwow`'s SQL deletes that row too).

## 4. Gossip and interaction: every menu reachable in the dungeon

| what | menu | options | handler | verdict |
|---|---|---|---|---|
| `Book of Translocation` 194602 / 194712 / 194713 / 194714 / 194715 (11 spawns) | 28961 / 29009 / 29011 / 29012 / 29013 | one each: "Proceed onward." | **none** - `OptionNpc 0`, `GossipNpcOptionID NULL`, `SpellID NULL`, `ActionMenuID 0`, and the creatures have no `ScriptName`/`AIName` (and no script in either tree) | **dead option** - the menu opens and does nothing. Roadmap item 141 |
| `Book of Translocation` 194618 / 195432 / 195434 / 199545 (4 spawns) | *(none)* | - | - | **no `creature_template_gossip` row** although `npcflag = 1`: right-click opens nothing. Item 141 |
| `Sindragosa` 197081 | 29759 | "Take me to the Arcane Conservatory." / "... the Mausoleum of Legends." / "... the Crystal Chambers." | **none** | **dead options**. She is the guide's in-dungeon teleport NPC ("as soon as you defeat the first boss ... an NPC will spawn right from where you have entered the dungeon") and she is also **spawned from the start** rather than after Leymor. The destinations are not derivable from this data: `spell_target_position` has **no map-2515 row**, and `areatrigger_template_actions` carries no action for her. See gap G2 |
| `Archival Parchment` 385528-385532 (goobers) | 30293..30297 (declared by `Data19`) | - | **no menu rows at all** | broken, text missing - see section 2 |
| `Tome of Transmogrification` 198422 x2 | *(none)* | - | - | `npcflag = 1` with no menu: does nothing |

Cross-check that these are not merely unbound: `gossip_menu_option` contains the Book's five menus and Sindragosa's
29759 exactly as listed, **and nothing else in the world DB mentions these areas** (no orphaned menu hides the
missing handler), and `gossip_menu` has no row for the parchment ids. `stefalwow`'s tree and SQL were searched for a
goober/gossip script for the parchment, the Book or the Tome: **none exists there either**, so these are unported
content rather than a binding oversight.

## 5. Doors, areatriggers and instance hooks

* `instance_template(2515, parent 0, 'instance_azure_vault')` - bound, and the instance script holds `DoorData`
  (380536 + 377951), `BossBoundaryData` (one: `DATA_LEYMOR`, fixed by item 134) and `DungeonEncounterData` for all
  four bosses.
* **The exit works**: the map's only spawned areatrigger is `areatrigger(SpawnId 12, create-properties 12, map 2515,
  -5040.02/1013.91/597.489, "10.x Dungeon - The Azure Vault - Exit")`, and `areatrigger_template_actions` gives it
  `ActionType 2` (= `AREATRIGGER_ACTION_TELEPORT`), `ActionParam 100023` -> `world_safe_locs 100023` = map **2444**
  (-5615.5, 1258.95, 807.088) "The Azure Vault - Exit". So walking into it teleports the player back to the Azure
  Span (`AreaTrigger::DoActions`, `AreaTrigger.cpp:1295-1312`).
* **The entrance works the same way**: `areatrigger` SpawnId 11 on map 2444 (-5635.07, 1262.29, 809.337) ->
  `world_safe_locs 100022` = inside 2515 (-5050.48, 1024.56, 594.216), which is also the `lfg_dungeon_template`
  landing point (2332-2335, 2498).
* `areatrigger_teleport` has **no** row for either (nor for any Dragon Isles instance) - the whole 10.x generation
  uses the spawned-areatrigger system instead, so its absence is **by design**, not a gap.
* `access_requirement` has no row for 2515 (no attunement).

## 6. The trash packs against the reference

The reference's trash families and what this world DB can do with them:

| family | entry(ies) | state |
|---|---|---|
| `Crystal Fury` / `Crystal Thrasher` | 187160 (9), 196116 (6), 187139 (2), 196117 (2) | **two independent defects, both now fixed**: (a) the 11 spawns of 187160/187139 carried a per-spawn `creature_addon.auras = 375407` "Ready Defense" = infinite `SPELL_AURA_MOD_STUN`, which rooted/pacified them (item 140, `2026_09_27_09_world_azure_vault_crystal_trash_dormant_stun.sql`); (b) **196116 was `faction 0` -> the core forced faction 35 (friendly) -> it could neither attack nor be attacked** (this audit, `2026_09_27_08_...crystal_fury_faction.sql`). 196117 was already correct and is the one that fought normally before either fix |
| `Arcane Tender` | 191164 (3, scripted) / 196115 (2, **no script**) | the scripted pair runs the Leymor ritual; the second generation at z ~594 has no `ScriptName` in either tree, so it is a plain hostile caster-less mob |
| `Conjured Lasher` | 196102 (16) | hostile, fights. `unit_flags 67108928` is `SKINNABLE (0x04000000) + UNK_6 (0x40)`, **not** a root (`UNIT_FLAG_DISABLE_MOVE` does not exist in this client's flag set), and the core strips the SKINNABLE bit anyway. Its `creature_template_addon.auras 177645` is "Submerged" |
| `Shrieking Whelp` | 187159 (3) / 188100 (3) | hostile, on waypoint patrols; no script, so the guide's `Shriek` (the cast that pulls the room) does not exist |
| `Bubbling Sapling` | 191313 (12) | the only family that legitimately *wanders*: spawn `MovementType 1` (RANDOM) with `wander_distance 3` |
| post-Book trash: `Arcane Construct`, `Astral Attendant`, `Vault Guard`, `Scalebane Lieutenant`, `Drakonid Breaker`, `Nullmagic Hornswog`, `Tarasek Looter`, `Unstable Curator`, `Rune Seal Keeper`, `Arcane Elemental` | 186740, 189555, 190510, 191739, 187240, 187246, 187242, 187154, 187155, 186741 | hostile, `AggressorAI`, no aura, no script: they **aggro, chase and melee correctly** (measured: a bot teleported into the post-Book area was attacked by an `Unstable Curator` and a `Crystal Thrasher` before any fix). They **cast nothing**: no `creature_template_spell` row exists for any of them, so no `Piercing Shards`, `Splintering Shards`, `Arcane Bolt`, `Waking Bane`, `Heavy Tome`, `Icy Bindings`, `Arcane Bash`, `Ice Cutter`, `Spellfrost Breath`, `Shoulder Slam`, `Bestial Roar` or `Null Stomp` - gap G1 |
| `Polymorphic Rune` 195638 (64) | | **the audit's "inert" reading was wrong (item 153).** It is a polymorph ground trap and it was **fighting**: a bot standing on its spawn took **245** melee hits of 119-432 damage (`Logger.entities.unit=2` -> `AttackerStateUpdate: Creature-0-1-2515-0-195638-... attacked Player-1-...`, `Unit.cpp:2338`) while **0** log lines showed a bot targeting it, because `UNIT_FLAG_UNINTERACTIBLE` only stops *being* attacked (`Unit.cpp:8602`, `WorldObject::IsValidAttackTarget` `Object.cpp:2385`, `Creature::_IsTargetAcceptable` `Creature.cpp:2650`). The audit's own probe (30 s, counting lines *naming* the creature) could not see that - a bot that cannot target the prop emits no line while it is hit. Why it fought: empty `AIName` + faction 16 (hostile) -> `AggressorAI` (`CombatAI.cpp:32-37`), and `Creature::Update` melees from having a victim (`Creature.cpp:873`). **FIXED** by item 153 (`2026_09_27_13_...polymorphic_rune_trap.sql`), which implements the guide's trap (see the entry row above) |
| same shape: `Errant Pages` 196205 (3), `Cosmetic Barrier Stalker` 196211 (2) | | `UNIT_FLAG_UNINTERACTIBLE`, hostile faction, empty `AIName`, no script, template cosmetic auras (`387789`, `387834`/`387835`). 196205 is **the same bug and was measured fighting** (64 melee hits); item 153 gives it `AIName='NullCreatureAI'` (the guides do not describe it, so nothing is invented). 196211 is the same shape and is **left alone for a human decision**. After the fix: 0 melee lines from either entry |
| inert props (by design) | 190517 `Azure Vaults Crystal`, 197643 `Icy Crystal`, 196693 `Shimmering Geode`, 188714 `Small Arcane Rune`, 171322 `Global Affix Stalker` | `IMMUNE_TO_PC + IMMUNE_TO_NPC` or neutral-to-all, or (171322) item 130's friendly non-attackable controller |
| `Sindragosa` 197081 | | a friendly gossip NPC, spawned from instance start |

Movement, for the record: spawn-row `MovementType` is what wins in this core (a spawn `0` is literal IDLE, it never
means "inherit" - `Creature.cpp:567,1957`), so of 225 spawns **201 are IDLE, 12 RANDOM** (the saplings) and
**12 WAYPOINT** (`creature_addon.PathId`: `Shrieking Whelp` 187159 x3, `Drakonid Breaker` x1, `Tarasek Looter` x6,
`Scalebane Lieutenant` x1, ...). Every entry's template `MovementType` of 1/2 is therefore overridden and inert.

## 7. The fix this audit shipped

`local_sql_fixes/world/2026_09_27_08_world_azure_vault_crystal_fury_faction.sql` (one statement):
`UPDATE creature_template SET faction = 14 WHERE entry = 196116 AND faction = 0`.

Chain, verified by measurement rather than by reading:

1. BEFORE (fresh slice stack `azurevaultsweep`, boot `stacks/azurevaultsweep-logs-20260927-130248/worldserver/DBErrors.log.2026-09-27_19-51-09`):
   `Creature (Entry: 196116) has non-existing faction template (0). This can lead to crashes, set to faction 35.`
2. AFTER (boot `..._19-54-47`, and again `..._20-00-44`): **0** such lines. In between, a manual revert produced
   the line again at `..._19-58-21`, so the A/B was run in both directions and the migration file itself was the
   thing that flipped it (the `updates` row was deleted and the updater re-applied it).
3. In game, same bot, same command (`.bots teleport Everard -5378 1117 508.5 2515`), same Fury-only spawn:

   | state | log lines naming `Crystal Fury` | naming `Unstable Curator` (10 yd away) |
   |---|---|---|
   | BEFORE (`stacks/azurevaultsweep-logs-20260927-130248/worldserver/item142-A-before-isolated.log`) | **0** | 14 |
   | AFTER (`.../item142-B-after-isolated.log`) | **10** | 0 |

   i.e. before the fix the bot ignored the Fury standing 0.2 yd away and attacked a Curator 10 yd away instead;
   after it, it fights the Fury.

Negative control: `187160 = 14`, `187139 = 14`, `196117 = 16`, `196102 = 16`, `191164 = 16`, `171322 = 35` are all
unchanged by the migration, and the updater's per-boot data-error pass for **every other entry on the map** is
byte-for-byte the same before and after.

## 8. Item 153's fix: the two untargetable props that were fighting

`local_sql_fixes/world/2026_09_27_13_world_azure_vault_polymorphic_rune_trap.sql` (2 `UPDATE`s, 2 `DELETE`s, 3
`INSERT`ed `smart_scripts` rows). Verified on slice stack `azureprops` (binary `4a62116b69f0`); the live stack already
applied it through the updater at `2026-09-27 21:43:09` and the recorded hash matches the file.

Protocol: one arm per worldserver boot (the `Server` log appender opens with mode `w`, so a boot truncates it), the same
three bots and the same three `.bots teleport <bot> <x> <y> <z> 2515` positions in both arms - `-5343.2 1125.8 508.5` on
a top-ring `Polymorphic Rune`, `-5293 1098.3 508.5` on a second one, `-5362 1091.9 509.5` on `Errant Pages` - with
`Logger.entities.unit=2` for the melee half and `Logger.scripts.ai=2` for the trap half. The "BEFORE" arm is the shipped
file reverted on the slice (`AIName` emptied, the three rows deleted) and re-applied for the "AFTER" arm; nothing else
differs between the arms.

| | BEFORE (`stacks/azureprops-logs-20260927-144534/worldserver/item153-A-before.log`) | AFTER (`.../item153-B-after.log`) |
|---|---|---|
| `AttackerStateUpdate: Creature-0-1-2515-0-195638-...` (Rune melee) | **180** hits, 0-441 dmg | **0** |
| `AttackerStateUpdate: Creature-0-1-2515-0-196205-...` (Pages melee) | **63** hits, 0-721 dmg | **0** |
| bot log lines *targeting* either prop (`.bots` rotation) | **0** | **0** |
| `SMART_ACTION_CAST:: ... casts spell 386368 on target Player-1-...` | **0** | **23** (2 distinct rune guids onto 2 different players) |
| `Spell 386368 not cast ... the target (Player-1-...) already has the aura` | 0 | **21** |
| props still present in the world | `Spell: 387789 added to creature Creature-0-1-2515-0-196205-...` | same |
| other map-2515 mobs still fight (control) | - | `186741` Arcane Elemental melees the bot at the same spot |

The AFTER arm's "already has the aura" lines are the direct evidence that the polymorph is on the player the rune cast it
on, and the bots' positions drift while polymorphed (they wander). The control line matters: the fix does not make the map
passive - ordinary hostile trash there still fights.

Both entries are still in the world after the fix - the trap only works because the rune is there, casting every ~3-4 s,
and the Pages' cosmetic aura is still applied to them on spawn - so the fix is "it stopped fighting", not "it
disappeared".

**A limitation to know before reading guids in these logs:** the last field of a creature guid in the log
(`Creature-0-1-2515-0-195638-0000000002`) is a small per-load index, **not** the `creature.guid` (the map's Rune spawns are
9001812..9001898), and `characters.position_*` is only written on save. So a log line cannot be tied to a specific spawn or
to a specific live position, and this section deliberately counts "the props" rather than individual spawns. One per-spawn
observation stayed unexplained for exactly that reason and is not part of the result: with the fix applied, one 40 s window
in which a bot whose `characters` row was on the sixth top-ring Rune produced neither a melee nor a cast, while the same
position was caught by the trap in later windows.

## 9. Gaps (what this audit could not settle)

* **G1 - no creature abilities anywhere in modern content.** `creature_template_spell` has 9586 rows in total but
  **5** in 180000-200000, and **none** for this map's 44 entries, so every modern-dungeon trash mob - not just here -
  is a melee-only body. This is a TDB content gap with a large blast radius, not an Azure Vault defect, and it is not
  portable from `stefalwow` (its SQL has no rows for these entries either). It is what "the trash does not do what the
  guide says" means in practice.
* **G2 - Sindragosa's three teleport destinations** are not in this DB (`spell_target_position` has no map-2515 row;
  the gossip options carry no spell/NPC-option id) and not in `stefalwow`. Fixing it means either retail coordinates
  or a client test; guessing them would be inventing content.
* **G3 - the `Archival Parchment` text** does not exist in this world DB (menu ids 30293-30297 have no
  `gossip_menu` row and no candidate text anywhere), so the readable parchment cannot be restored from this tree.
* **G4 - what comes after the Book of Translocation.** The guide's post-Book section (Arcane Construct, Astral
  Attendant, Vault Guard, Scalebane Lieutenant) *is* spawned and hostile, but the guide's own transition sentence
  ("Once you take the Book of Translocation, you will face a few new non-boss-enemies") implies the Book opens the
  path; with the Book's option dead, whether the party can reach that section on foot is untested. The
  `Cosmetic Barrier Stalker` (196211) at z 416.6/334.3 is the barrier the Book probably removes.
* **G5 - `Polymorphic Rune`/`Errant Pages`/`Cosmetic Barrier Stalker` - SETTLED for the first two (item 153), OPEN for the
  third.** The audit's "inert" verdict was wrong: the probe counted log lines *naming* the creature, and a prop that cannot
  be targeted produces none while it hits you. Measured properly (`Logger.entities.unit=2`), 195638 and 196205 meleed a bot
  standing on them 245 and 64 times. Both are fixed (`2026_09_27_13_world_azure_vault_polymorphic_rune_trap.sql`): 195638 is
  the guide's polymorph trap (SmartAI, never in combat, 3 s grace then spell 386368 on players still inside), 196205 is
  `NullCreatureAI`. **Still open:** `Cosmetic Barrier Stalker` (196211) is byte-for-byte the same shape and is left for a
  human, and the repo-wide class is larger than this map (item 153's census: 395 spawned entries are hostile +
  `UNIT_FLAG_UNINTERACTIBLE` + `AggressorAI`, 392 with no script/spells/summon - see G7).
* **G6 - encounter mechanics for Azureblade and Umbrelskul** are absent content, sized by item 138, not by this audit.
* **G7 - the class `Errant Pages` belongs to, repo-wide (item 153).** Method: for every `creature_template` with
  `unit_flags & 0x02000000` (`UNIT_FLAG_UNINTERACTIBLE`) that has at least one `creature` spawn, resolve the AI the way
  `CreatureAISelector` does (script first, then `AIName`, then the permits of `PassiveAI.cpp:39-127`, `CombatAI.cpp:32-37`,
  `ReactorAI.cpp:21-27`, `GuardAI.cpp:24-30`) and test the faction with the client's own `FactionTemplate` DB2
  (`FactionTemplateEntry::IsNeutralToAll`/`IsHostileToPlayers`, `DB2Structure.h:1720-1754`). Result: **2992** such entries;
  **1125** resolve to `AggressorAI`; **395** of those are hostile to players (so they will aggro and melee a player who
  comes close); **392** of the 395 carry no `ScriptName`, no `smart_scripts` row, no `creature_template_spell` row and are
  not in `creature_summon_groups` - i.e. no positive evidence of combat intent. This map's members are exactly **three**
  (195638, 196205, 196211). The counter-examples that are *correctly* passive show what the difference is: a
  `flags_extra & CREATURE_FLAG_EXTRA_TRIGGER` bit (`World Trigger` 22515, `Headless Horseman - Fire (DND)` 23537) selects
  `NullCreatureAI` by permit, and a neutral faction (`Falling Boulder` 40708) selects `ReactorAI` - so 22515/23537/40708 are
  NOT in the class. What the census cannot say is *intent*: `Quivering Egg Sac` (111193, 143 spawns) is a member of the
  class and looks like a deliberate prop, so it needs a human, not a migration. The other members with the most spawns,
  i.e. the human-decision list to look at first (`entry name spawns`): `36176 Alliance Sailor` 221, `43228 Stone Trogg
  Berserker` 216, `111193 Quivering Egg Sac` 143, `48543 Falling Rubble Bunny` 129, `43234 Stone Trogg Geomancer` 125,
  `218067 Cocoon` 118, `101072 Corrupted Dragon Egg` 111, `46147 Valiona` 82, `59209 Books` 71, `44208 Twilight Strafe
  Bunny` 69, `113206 Drogbar` 69, `28891 Scarlet Miner` 66, `52608 Twisted Shadow` 65, `100533 Corrupted Egg` 65, and this
  map's `195638 Polymorphic Rune` 64 (already fixed). The predicate, if it needs re-running:
  `SELECT ct.entry, ct.name, ct.faction, ct.npcflag, ct.type, ct.flags_extra, ct.AIName, ct.ScriptName FROM
  creature_template ct JOIN creature c ON c.id = ct.entry WHERE (ct.unit_flags & 0x02000000) <> 0 GROUP BY ct.entry;`
  then resolve the AI as described and keep the rows whose faction template has `EnemyGroup & 1`.
