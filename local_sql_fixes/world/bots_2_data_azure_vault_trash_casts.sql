-- The Azure Vault (map 2515): the trash casts the abilities the guide names.
-- closing the "the post-Leymor trash never casts" half of the
-- audit.
-- WHY THIS FILE EXISTS, AND WHY IT IS NOT `creature_template_spell`
-- 's audit blamed the silence on `creature_template_spell` having no row
-- for any of the map's 44 entries. That inference is wrong in *both* directions,
-- and the code says so:
-- * Nothing in this core casts from `creature_template_spell` on its own. The
-- table is loaded into `CreatureTemplate::spells` (ObjectMgr.cpp:567-600) and
-- copied to `Creature::m_spells` (Creature.cpp:571-572). Its only readers are
-- - `CombatAI`/`CasterAI`/`TurretAI` rotations (CombatAI.cpp:55,198-230;
-- `AISpellInfo` is derived from the *spell* data, UnitAI.cpp:182-230, so
-- no extra table is needed),
-- - the charm/possess and vehicle action bars (CharmInfo.cpp:93-105,
-- Player.cpp:22602-22615),
-- - `PassiveAI`/`TemporarySummon` trigger openers (PassiveAI.cpp:113-123,
-- TemporarySummon.cpp:207),
-- - `ScriptedCreature::SelectSpell` and `Creature::HasSpell`.
-- It is never sent to the client. So the audit's "it is the client's spell
-- list (nameplate/cast bar)" is not what this tree does with it either.
-- * A creature with an empty `AIName` never reaches any of those readers:
-- `CreatureAISelector::SelectAI` finds no script, falls to `SelectFactory`,
-- and the permit check picks `AggressorAI` (CreatureAISelector.cpp:52-83) -
-- whose whole `UpdateAI` is `UpdateVictim()` (CombatAI.cpp:39-47). Adding
-- `creature_template_spell` rows to these 44 entries would therefore change
-- nothing at all; and `AIName='CasterAI'` with no rows would also cast
-- nothing. The missing piece is the *caster*: `AIName` plus the rows that say
-- what to cast and when.
-- This world DB's own convention for that is SmartAI: 12016 of its creatures run
-- `SmartAI` and 5721 of the 9586 `creature_template_spell` rows belong to SmartAI
-- creatures whose abilities are cast by `smart_scripts` rows (`CombatAI`/
-- `CasterAI`/`TurretAI` are used by 3 entries in the whole DB). So the entries
-- below get `AIName = 'SmartAI'` and explicit cast rows - no `creature_template_spell`
-- rows, which for a SmartAI creature would be inert metadata.
-- WHERE THE ABILITIES COME FROM (all measured, none invented)
-- The user's reference is the wowhead strategy guide
-- <https://www.wowhead.com/guide/dungeons/azure-vault-strategy>. Its trash
-- sections name each mob's abilities and *link them to client spell IDs*; those
-- links are the only source used here. Every ID below was re-checked against the
-- client's own `SpellName.db2` (dev-tools/wowdb2) and has exactly the guide's
-- name, e.g.
-- guide "[[NPC 186740 Arcane Construct]]'s [[SPELL 387067 Arcane Bash]] frontal"
-- -> SpellName 387067 = "Arcane Bash"
-- What is NOT in the client data, and is therefore authored here:
-- * the *cadence*. Almost none of these spells carries a cooldown row
-- (`SpellCooldowns` gives Arcane Bash 3 s category recovery; the rest have
-- none), because in retail the rotation lives in encounter scripts that are
-- not in this repo. Each row's comment says what its window is and where it
-- came from; the two Arcane Tender rows copy the numbers of the *existing*
-- `npc_arcane_tender` script (boss_leymor.cpp:226-227,244-251) instead.
-- * the same-mob inferences, marked [SAME NAME] below: 196116/187139 are the
-- identically named twins of 187160/196117 (same model, same tuning - item
-- 140), so they get the same ability; 196115 is the second-generation Arcane
-- Tender whose kit is mirrored from the scripted 191164.
-- What is deliberately NOT here:
-- * `187242 Tarasek Looter` is the negative control: the guide (and the wowhead
-- NPC page) gives it no ability, so it keeps `AggressorAI` and stays a melee
-- mob. Nothing in this file touches it.
-- * `191164 Arcane Tender` already has the C++ `npc_arcane_tender` binding;
-- `CreatureAISelector::SelectAI` prefers a script over `AIName`, so a
-- SmartAI binding here would be dead config.
-- * three abilities are only *partly* portable from the client data, and the
-- rows say so rather than pretending: 386526 Null Stomp's payload is
-- `SPELL_EFFECT_DUMMY` + `SPELL_EFFECT_JUMP_CHARGE` (the leap works, the
-- stomp damage needs a spell script for the dummy), 370225 Shriek's first
-- effect is `SPELL_EFFECT_SCRIPT_EFFECT` (same), and 371005 Splintering
-- Shards is only the direct-damage part of the guide's bleed circle.

UPDATE `creature_template` SET `AIName`='SmartAI' WHERE `entry` IN (186740, 186741, 187139, 187154, 187155, 187159, 187160, 187240, 188100, 189555, 190510, 191739, 196117);
UPDATE `creature_template` SET `faction`=14, `AIName`='SmartAI' WHERE `entry`=196116;

DELETE FROM `smart_scripts` WHERE `source_type`=0 AND `entryorguid` IN (186740, 186741, 187139, 187154, 187155, 187159, 187160, 187240, 187246, 188100, 189555, 190510, 191739, 196102, 196115, 196116, 196117);
INSERT INTO `smart_scripts` (`entryorguid`, `source_type`, `id`, `link`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `action_type`, `action_param1`, `target_type`, `target_param1`, `target_param2`, `comment`) VALUES
(186740, 0, 0, 0, 3000, 5000, 8000, 12000, 11, 387067, 2, 0, 0, 'Arcane Construct - In combat - Cast Arcane Bash (front cone, client SpellCooldowns 3 s category; window authored)'),
(186741, 0, 0, 0, 2500, 4500, 3500, 6000, 11, 371306, 2, 0, 0, 'Arcane Elemental - In combat - Cast Arcane Bolt on the tank (no client cooldown; filler window authored)'),
(186741, 0, 1, 0, 9000, 14000, 14000, 20000, 11, 386546, 2, 0, 0, 'Arcane Elemental - In combat - Cast Waking Bane, the must-interrupt CC (window authored)'),
(187139, 0, 0, 0, 3000, 5500, 8000, 12000, 11, 371005, 2, 0, 0, 'Crystal Thrasher - In combat - Cast Splintering Shards [SAME NAME as 196117]'),
(187154, 0, 0, 0, 3000, 5000, 6000, 9000, 11, 389804, 2, 0, 0, 'Unstable Curator - In combat - Cast Heavy Tome on the tank (window authored)'),
(187154, 0, 1, 0, 8000, 12000, 12000, 16000, 11, 371358, 1, 0, 0, 'Unstable Curator - In combat - Cast Forbidden Knowledge (self-centred aura that triggers the ground swirls 371357)'),
(187155, 0, 0, 0, 7000, 10000, 14000, 20000, 11, 377488, 1, 0, 0, 'Rune Seal Keeper - In combat - Cast Icy Bindings (self-centred area root + DoT, aura 26 + aura 3)'),
(187155, 0, 1, 0, 2500, 4500, 5000, 8000, 11, 377503, 2, 0, 0, 'Rune Seal Keeper - In combat - Cast Condensed Frost on the tank (window authored)'),
(187159, 0, 0, 0, 8000, 12000, 20000, 30000, 11, 370225, 1, 0, 0, 'Shrieking Whelp - In combat - Cast Shriek (self-centred; its SCRIPT_EFFECT pull is not in this core, see header)'),
(187160, 0, 0, 0, 3500, 5500, 9000, 13000, 11, 370764, 2, 0, 0, 'Crystal Fury - In combat - Cast Piercing Shards at the tank (45 deg cone, window authored)'),
(187240, 0, 0, 0, 5000, 8000, 12000, 18000, 11, 391136, 5, 100, 1, 'Drakonid Breaker - In combat - Charging Shoulder Slam at a random player on the threat list (maxDist 100, playerOnly)'),
(187240, 0, 1, 0, 6000, 9000, 15000, 20000, 11, 396991, 1, 0, 0, 'Drakonid Breaker - In combat - Cast Bestial Roar (group AoE centred on the caster; window authored)'),
(187246, 0, 0, 0, 4000, 7000, 10000, 15000, 11, 386526, 2, 0, 0, 'Nullmagic Hornswog - In combat - Leap-charge the tank with Null Stomp (its dummy payload is not in this core, see header)'),
(188100, 0, 0, 0, 8000, 12000, 20000, 30000, 11, 370225, 1, 0, 0, 'Shrieking Whelp - In combat - Cast Shriek (same as 187159)'),
(189555, 0, 0, 0, 5000, 8000, 12000, 17000, 11, 374885, 1, 0, 0, 'Astral Attendant - In combat - Cast Unstable Power (self force-cast that drops the blue ground swirls; window authored)'),
(190510, 0, 0, 0, 3000, 5000, 6000, 9000, 11, 377105, 2, 0, 0, 'Vault Guard - In combat - Cast Ice Cutter on the tank (window authored)'),
(190510, 0, 1, 0, 10000, 14000, 22000, 30000, 11, 374778, 1, 0, 0, 'Vault Guard - In combat - Cast Brilliant Scales (self magic-damage-taken buff, the guide\'s purge target)'),
(191739, 0, 0, 0, 4000, 6000, 10000, 14000, 11, 391118, 2, 0, 0, 'Scalebane Lieutenant - In combat - Cast Spellfrost Breath (tank frontal; window authored)'),
(191739, 0, 1, 0, 3000, 5000, 7000, 10000, 11, 377105, 2, 0, 0, 'Scalebane Lieutenant - In combat - Cast Ice Cutter, the Vault Guard\'s ability (window authored)'),
(191739, 0, 2, 0, 10000, 14000, 22000, 30000, 11, 374778, 1, 0, 0, 'Scalebane Lieutenant - In combat - Cast Brilliant Scales (same purge target as the Vault Guard)'),
(196102, 0, 0, 0, 4000, 7000, 10000, 15000, 11, 387564, 1, 0, 0, 'Conjured Lasher - In combat - Cast Mystic Vapors (group-wide DoT centred on the caster; window authored)'),
(196115, 0, 0, 0, 22000, 22000, 22000, 22000, 11, 375596, 1, 0, 0, 'Arcane Tender - In combat - Cast Erratic Growth (375596, the channel 191164 casts; 22 s as in npc_arcane_tender)'),
(196115, 0, 1, 0, 12000, 12000, 12000, 12000, 11, 375652, 1, 0, 0, 'Arcane Tender - In combat - Cast Wild Eruption (12 s as in npc_arcane_tender; its spell script spell_wild_eruption runs)'),
(196116, 0, 0, 0, 3500, 5500, 9000, 13000, 11, 370764, 2, 0, 0, 'Crystal Fury - In combat - Cast Piercing Shards [SAME NAME as 187160]'),
(196117, 0, 0, 0, 3000, 5500, 8000, 12000, 11, 371005, 2, 0, 0, 'Crystal Thrasher - In combat - Cast Splintering Shards on its target (window authored)');
