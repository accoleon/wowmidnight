-- ---------------------------------------------------------------------------
-- The Azure Vault (map 2515): the trash casts the abilities the guide names.
-- Roadmap item 145, closing the "the post-Leymor trash never casts" half of the
-- item-142 audit.
-- WHY THIS FILE EXISTS, AND WHY IT IS NOT `creature_template_spell`
-- ----------------------------------------------------------------
-- Item 142''s 44 entries. That inference is wrong in *both* directions,
-- and the code says so:
--   * Nothing in this core casts from `creature_template_spell` on its own. The
--     table is loaded into `CreatureTemplate::spells` (ObjectMgr.cpp:567-600) and
--     copied to `Creature::m_spells` (Creature.cpp:571-572). Its only readers are
--       - `CombatAI`/`CasterAI`/`TurretAI` rotations (CombatAI.cpp:55,198-230;
--         `AISpellInfo` is derived from the *spell* data, UnitAI.cpp:182-230, so
--         no extra table is needed),
--       - the charm/possess and vehicle action bars (CharmInfo.cpp:93-105,
--         Player.cpp:22602-22615),
--       - `PassiveAI`/`TemporarySummon` trigger openers (PassiveAI.cpp:113-123,
--         TemporarySummon.cpp:207),
--       - `ScriptedCreature::SelectSpell` and `Creature::HasSpell`.
--     It is never sent to the client. So the audit's "it is the client's spell
--     list (nameplate/cast bar)" is not what this tree does with it either.
--   * A creature with an empty `AIName` never reaches any of those readers:
--     `CreatureAISelector::SelectAI` finds no script, falls to `SelectFactory`,
--     and the permit check picks `AggressorAI` (CreatureAISelector.cpp:52-83) -
--     whose whole `UpdateAI` is `UpdateVictim()` (CombatAI.cpp:39-47). Adding
--     `creature_template_spell` rows to these 44 entries would therefore change
--     nothing at all; and `AIName='CasterAI'` with no rows would also cast
--     nothing. The missing piece is the *caster*: `AIName` plus the rows that say
--     what to cast and when.
-- This world DB''SmartAI''s reference is the wowhead strategy guide
-- <https://www.wowhead.com/guide/dungeons/azure-vault-strategy>. Its trash
-- sections name each mob''s own `SpellName.db2` (dev-tools/wowdb2) and has exactly the guide''s [[SPELL 387067 Arcane Bash]] frontal"
--     -> SpellName 387067 = "Arcane Bash"
-- What is NOT in the client data, and is therefore authored here:
--   * the *cadence*. Almost none of these spells carries a cooldown row
--     (`SpellCooldowns` gives Arcane Bash 3 s category recovery; the rest have
--     none), because in retail the rotation lives in encounter scripts that are
--     not in this repo. Each row''s payload is
--     `SPELL_EFFECT_DUMMY` + `SPELL_EFFECT_JUMP_CHARGE` (the leap works, the
--     stomp damage needs a spell script for the dummy), 370225 Shriek''s bleed circle.
-- Every statement is idempotent, in the shape the item-46 file
-- (`2026_09_26_02_world_quest_26209.sql`) and item 141''s check, re-confirmed by the item-140 slice).
-- 1) The casting entries run SmartAI. Without this the rows below are skipped:
--    SmartAIMgr only assembles a script for a creature whose AIName is 'SmartAI'.
-- 2) The casts. event_type 0 = SMART_EVENT_UPDATE_IC (InitialMin, InitialMax,
--    RepeatMin, RepeatMax; the event is skipped outside combat, SmartScript.cpp:3785),
--    action 11 = SMART_ACTION_CAST. SmartScript delays a cast while the creature
--    is already casting instead of dropping it (SmartScript.cpp:3795-3806), and
--    melee is driven by the core for every creature (Creature.cpp:873), so a
--    SmartAI mob both swings and casts.
--    target_type: 2 = SMART_TARGET_VICTIM (the tank), 1 = SMART_TARGET_SELF (an
--    AoE/self-aura the spell centres on its caster), 5 = SMART_TARGET_HOSTILE_RANDOM
--    (params maxDist, playerOnly, powerType; SmartScript.cpp:2820-2831) for the
--    guide''s Arcane Bash frontal ability."
-- 186741 Arcane Elemental - "will cast Arcane Bolt on tank, and a must-interrupt Waking Bane crowd control ability."
-- 187139 Crystal Thrasher - [SAME NAME] twin of 196117
-- 196117 Crystal Thrasher - "will cast Splintering Shards, which puts a circle around a target"
-- 187154 Unstable Curator - "Apart from Heavy Tome casts on your tank, the Unstable Curator will spawn Forbidden Knowledge ground swirls"
-- 187155 Rune Seal Keeper - "Icy Bindings is a groupwide root with a DoT component, cast by the Rune Seal Keeper ... Condensed Frost, a low-damage ability exclusively targeting your tank"
-- 187159 / 188100 Shrieking Whelp - "Stop the Shrieking Whelp''Shrieking Whelp - In combat - Cast Shriek (self-centred; its SCRIPT_EFFECT pull is not in this core, see header)''Shrieking Whelp - In combat - Cast Shriek (same as 187159)''Crystal Fury - In combat - Cast Piercing Shards at the tank (45 deg cone, window authored)''Crystal Fury - In combat - Cast Piercing Shards [SAME NAME as 187160]''Drakonid Breaker - In combat - Charging Shoulder Slam at a random player on the threat list (maxDist 100, playerOnly)''Drakonid Breaker - In combat - Cast Bestial Roar (group AoE centred on the caster; window authored)''Nullmagic Hornswog - In combat - Leap-charge the tank with Null Stomp (its dummy payload is not in this core, see header)''Astral Attendant - In combat - Cast Unstable Power (self force-cast that drops the blue ground swirls; window authored)''s Ice Cutter ... If you do have Purge effect, use it for Brilliant Scales."
-- 191739 Scalebane Lieutenant - "mini-boss has a tank frontal in the form of Spellfrost Breath. This mob also uses Ice Cutter, which is identical to the Vault Guard''Scalebane Lieutenant - In combat - Cast Spellfrost Breath (tank frontal; window authored)''Scalebane Lieutenant - In combat - Cast Ice Cutter, the Vault Guard''s ability (window authored)''Scalebane Lieutenant - In combat - Cast Brilliant Scales (same purge target as the Vault Guard)''Conjured Lasher - In combat - Cast Mystic Vapors (group-wide DoT centred on the caster; window authored)''s
-- Leymor stasis ritual, which is that first generation''Arcane Tender - In combat - Cast Erratic Growth (375596, the channel 191164 casts; 22 s as in npc_arcane_tender)''Arcane Tender - In combat - Cast Wild Eruption (12 s as in npc_arcane_tender; its spell script spell_wild_eruption runs)');
-- Deliberately absent, with the reason (so the next reader does not re-add it):
--   * `creature_template_spell` rows for any of these entries. SmartAI does not
--     read `m_spells`; the table is consumed by `CombatAI`/`CasterAI`/`TurretAI`
--     and by charm/vehicle action bars (see header). They would be inert.
--   * 187242 Tarasek Looter - the guide gives it no ability; it stays
--     `AggressorAI` melee-only, and is the negative control for this fix.
--   * the bosses 186644/186737/186738/186739 and the inert props of the map.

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
