-- ---------------------------------------------------------------------------
-- The Azure Vault (map 2515): the trash casts the abilities the guide names.
-- Roadmap item 145, closing the "the post-Leymor trash never casts" half of the
-- item-142 audit.
--
-- WHY THIS FILE EXISTS, AND WHY IT IS NOT `creature_template_spell`
-- ----------------------------------------------------------------
-- Item 142's audit blamed the silence on `creature_template_spell` having no row
-- for any of the map's 44 entries. That inference is wrong in *both* directions,
-- and the code says so:
--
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
--
-- This world DB's own convention for that is SmartAI: 12016 of its creatures run
-- `SmartAI` and 5721 of the 9586 `creature_template_spell` rows belong to SmartAI
-- creatures whose abilities are cast by `smart_scripts` rows (`CombatAI`/
-- `CasterAI`/`TurretAI` are used by 3 entries in the whole DB). So the entries
-- below get `AIName = 'SmartAI'` and explicit cast rows - no `creature_template_spell`
-- rows, which for a SmartAI creature would be inert metadata.
--
-- WHERE THE ABILITIES COME FROM (all measured, none invented)
-- ----------------------------------------------------------
-- The user's reference is the wowhead strategy guide
-- <https://www.wowhead.com/guide/dungeons/azure-vault-strategy>. Its trash
-- sections name each mob's abilities and *link them to client spell IDs*; those
-- links are the only source used here. Every ID below was re-checked against the
-- client's own `SpellName.db2` (dev-tools/wowdb2) and has exactly the guide's
-- name, e.g.
--
--   guide "[[NPC 186740 Arcane Construct]]'s [[SPELL 387067 Arcane Bash]] frontal"
--     -> SpellName 387067 = "Arcane Bash"
--
-- What is NOT in the client data, and is therefore authored here:
--   * the *cadence*. Almost none of these spells carries a cooldown row
--     (`SpellCooldowns` gives Arcane Bash 3 s category recovery; the rest have
--     none), because in retail the rotation lives in encounter scripts that are
--     not in this repo. Each row's comment says what its window is and where it
--     came from; the two Arcane Tender rows copy the numbers of the *existing*
--     `npc_arcane_tender` script (boss_leymor.cpp:226-227,244-251) instead.
--   * the same-mob inferences, marked [SAME NAME] below: 196116/187139 are the
--     identically named twins of 187160/196117 (same model, same tuning - item
--     140), so they get the same ability; 196115 is the second-generation Arcane
--     Tender whose kit is mirrored from the scripted 191164.
--
-- What is deliberately NOT here:
--   * `187242 Tarasek Looter` is the negative control: the guide (and the wowhead
--     NPC page) gives it no ability, so it keeps `AggressorAI` and stays a melee
--     mob. Nothing in this file touches it.
--   * `191164 Arcane Tender` already has the C++ `npc_arcane_tender` binding;
--     `CreatureAISelector::SelectAI` prefers a script over `AIName`, so a
--     SmartAI binding here would be dead config.
--   * three abilities are only *partly* portable from the client data, and the
--     rows say so rather than pretending: 386526 Null Stomp's payload is
--     `SPELL_EFFECT_DUMMY` + `SPELL_EFFECT_JUMP_CHARGE` (the leap works, the
--     stomp damage needs a spell script for the dummy), 370225 Shriek's first
--     effect is `SPELL_EFFECT_SCRIPT_EFFECT` (same), and 371005 Splintering
--     Shards is only the direct-damage part of the guide's bleed circle.
--
-- Every statement is idempotent, in the shape the item-46 file
-- (`2026_09_26_02_world_quest_26209.sql`) and item 141's Book fix already use: the
-- UPDATE is an absolute assignment, and the DELETE removes every `smart_scripts`
-- row of the 17 entries (`source_type` 0) before the INSERT re-adds the 25 below.
-- The DELETE reaches nothing else: the map had zero `smart_scripts` rows before
-- this fix (the audit's check, re-confirmed by the item-140 slice).
-- ---------------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- 1) The casting entries run SmartAI. Without this the rows below are skipped:
--    SmartAIMgr only assembles a script for a creature whose AIName is 'SmartAI'.
-- ---------------------------------------------------------------------------

UPDATE `creature_template` SET `AIName` = 'SmartAI'
WHERE `entry` IN (186740, 186741, 187139, 187154, 187155, 187159, 187160, 187240,
                  187246, 188100, 189555, 190510, 191739, 196102, 196115, 196116, 196117);

-- ---------------------------------------------------------------------------
-- 2) The casts. event_type 0 = SMART_EVENT_UPDATE_IC (InitialMin, InitialMax,
--    RepeatMin, RepeatMax; the event is skipped outside combat, SmartScript.cpp:3785),
--    action 11 = SMART_ACTION_CAST. SmartScript delays a cast while the creature
--    is already casting instead of dropping it (SmartScript.cpp:3795-3806), and
--    melee is driven by the core for every creature (Creature.cpp:873), so a
--    SmartAI mob both swings and casts.
--
--    target_type: 2 = SMART_TARGET_VICTIM (the tank), 1 = SMART_TARGET_SELF (an
--    AoE/self-aura the spell centres on its caster), 5 = SMART_TARGET_HOSTILE_RANDOM
--    (params maxDist, playerOnly, powerType; SmartScript.cpp:2820-2831) for the
--    guide's "targets a random player".
-- ---------------------------------------------------------------------------

DELETE FROM `smart_scripts`
WHERE `source_type` = 0 AND `entryorguid` IN
      (186740, 186741, 187139, 187154, 187155, 187159, 187160, 187240,
       187246, 188100, 189555, 190510, 191739, 196102, 196115, 196116, 196117);

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`,
 `event_chance`, `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `action_param4`, `action_param5`, `action_param6`, `action_param7`,
 `target_type`, `target_param1`, `target_param2`, `target_param3`, `target_param4`, `comment`) VALUES
-- 186740 Arcane Construct - "Watch out for the Arcane Construct's Arcane Bash frontal ability."
(186740, 0, 0, 0, '', 0, 0, 100, 0, 3000, 5000, 8000, 12000, 0, 11, 387067, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Arcane Construct - In combat - Cast Arcane Bash (front cone, client SpellCooldowns 3 s category; window authored)'),
-- 186741 Arcane Elemental - "will cast Arcane Bolt on tank, and a must-interrupt Waking Bane crowd control ability."
(186741, 0, 0, 0, '', 0, 0, 100, 0, 2500, 4500, 3500, 6000, 0, 11, 371306, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Arcane Elemental - In combat - Cast Arcane Bolt on the tank (no client cooldown; filler window authored)'),
(186741, 0, 1, 0, '', 0, 0, 100, 0, 9000, 14000, 14000, 20000, 0, 11, 386546, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Arcane Elemental - In combat - Cast Waking Bane, the must-interrupt CC (window authored)'),
-- 187139 Crystal Thrasher - [SAME NAME] twin of 196117
(187139, 0, 0, 0, '', 0, 0, 100, 0, 3000, 5500, 8000, 12000, 0, 11, 371005, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Crystal Thrasher - In combat - Cast Splintering Shards [SAME NAME as 196117]'),
-- 196117 Crystal Thrasher - "will cast Splintering Shards, which puts a circle around a target"
(196117, 0, 0, 0, '', 0, 0, 100, 0, 3000, 5500, 8000, 12000, 0, 11, 371005, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Crystal Thrasher - In combat - Cast Splintering Shards on its target (window authored)'),
-- 187154 Unstable Curator - "Apart from Heavy Tome casts on your tank, the Unstable Curator will spawn Forbidden Knowledge ground swirls"
(187154, 0, 0, 0, '', 0, 0, 100, 0, 3000, 5000, 6000, 9000, 0, 11, 389804, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Unstable Curator - In combat - Cast Heavy Tome on the tank (window authored)'),
(187154, 0, 1, 0, '', 0, 0, 100, 0, 8000, 12000, 12000, 16000, 0, 11, 371358, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Unstable Curator - In combat - Cast Forbidden Knowledge (self-centred aura that triggers the ground swirls 371357)'),
-- 187155 Rune Seal Keeper - "Icy Bindings is a groupwide root with a DoT component, cast by the Rune Seal Keeper ... Condensed Frost, a low-damage ability exclusively targeting your tank"
(187155, 0, 0, 0, '', 0, 0, 100, 0, 7000, 10000, 14000, 20000, 0, 11, 377488, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Rune Seal Keeper - In combat - Cast Icy Bindings (self-centred area root + DoT, aura 26 + aura 3)'),
(187155, 0, 1, 0, '', 0, 0, 100, 0, 2500, 4500, 5000, 8000, 0, 11, 377503, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Rune Seal Keeper - In combat - Cast Condensed Frost on the tank (window authored)'),
-- 187159 / 188100 Shrieking Whelp - "Stop the Shrieking Whelp's Shriek however possible using CCs before the cast finishes"
(187159, 0, 0, 0, '', 0, 0, 100, 0, 8000, 12000, 20000, 30000, 0, 11, 370225, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Shrieking Whelp - In combat - Cast Shriek (self-centred; its SCRIPT_EFFECT pull is not in this core, see header)'),
(188100, 0, 0, 0, '', 0, 0, 100, 0, 8000, 12000, 20000, 30000, 0, 11, 370225, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Shrieking Whelp - In combat - Cast Shriek (same as 187159)'),
-- 187160 Crystal Fury - "do a frontal cone, Piercing Shards, that is aimed by your tank"
(187160, 0, 0, 0, '', 0, 0, 100, 0, 3500, 5500, 9000, 13000, 0, 11, 370764, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Crystal Fury - In combat - Cast Piercing Shards at the tank (45 deg cone, window authored)'),
-- 196116 Crystal Fury - [SAME NAME] twin of 187160
(196116, 0, 0, 0, '', 0, 0, 100, 0, 3500, 5500, 9000, 13000, 0, 11, 370764, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Crystal Fury - In combat - Cast Piercing Shards [SAME NAME as 187160]'),
-- 187240 Drakonid Breaker - "Shoulder Slam targets a random player and charges at them ... Bestial Roar which deals heavy group AoE damage"
(187240, 0, 0, 0, '', 0, 0, 100, 0, 5000, 8000, 12000, 18000, 0, 11, 391136, 0, 0, 0, 0, 0, 0, 5, 100, 1, 0, 0,
 'Drakonid Breaker - In combat - Charging Shoulder Slam at a random player on the threat list (maxDist 100, playerOnly)'),
(187240, 0, 1, 0, '', 0, 0, 100, 0, 6000, 9000, 15000, 20000, 0, 11, 396991, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Drakonid Breaker - In combat - Cast Bestial Roar (group AoE centred on the caster; window authored)'),
-- 187246 Nullmagic Hornswog - "Null Stomp ... it prefers to jump on Ranged players"
(187246, 0, 0, 0, '', 0, 0, 100, 0, 4000, 7000, 10000, 15000, 0, 11, 386526, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Nullmagic Hornswog - In combat - Leap-charge the tank with Null Stomp (its dummy payload is not in this core, see header)'),
-- 189555 Astral Attendant - "Avoid Unstable Power ground blue swirls from the Astral Attendant."
(189555, 0, 0, 0, '', 0, 0, 100, 0, 5000, 8000, 12000, 17000, 0, 11, 374885, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Astral Attendant - In combat - Cast Unstable Power (self force-cast that drops the blue ground swirls; window authored)'),
-- 190510 Vault Guard - "the Vault Guard's Ice Cutter ... If you do have Purge effect, use it for Brilliant Scales."
(190510, 0, 0, 0, '', 0, 0, 100, 0, 3000, 5000, 6000, 9000, 0, 11, 377105, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Vault Guard - In combat - Cast Ice Cutter on the tank (window authored)'),
(190510, 0, 1, 0, '', 0, 0, 100, 0, 10000, 14000, 22000, 30000, 0, 11, 374778, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Vault Guard - In combat - Cast Brilliant Scales (self magic-damage-taken buff, the guide''s purge target)'),
-- 191739 Scalebane Lieutenant - "mini-boss has a tank frontal in the form of Spellfrost Breath. This mob also uses Ice Cutter, which is identical to the Vault Guard's."
(191739, 0, 0, 0, '', 0, 0, 100, 0, 4000, 6000, 10000, 14000, 0, 11, 391118, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Scalebane Lieutenant - In combat - Cast Spellfrost Breath (tank frontal; window authored)'),
(191739, 0, 1, 0, '', 0, 0, 100, 0, 3000, 5000, 7000, 10000, 0, 11, 377105, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 0,
 'Scalebane Lieutenant - In combat - Cast Ice Cutter, the Vault Guard''s ability (window authored)'),
(191739, 0, 2, 0, '', 0, 0, 100, 0, 10000, 14000, 22000, 30000, 0, 11, 374778, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Scalebane Lieutenant - In combat - Cast Brilliant Scales (same purge target as the Vault Guard)'),
-- 196102 Conjured Lasher - "keep Mystic Vapors group-wide AoE damage-over-time effect interrupted on the Conjured Lasher at all times"
(196102, 0, 0, 0, '', 0, 0, 100, 0, 4000, 7000, 10000, 15000, 0, 11, 387564, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Conjured Lasher - In combat - Cast Mystic Vapors (group-wide DoT centred on the caster; window authored)'),
-- 196115 Arcane Tender - [SAME NAME / same kit] twin of the scripted 191164. The two
-- windows are copied from npc_arcane_tender (boss_leymor.cpp:226-227, 244-251:
-- Erratic Growth every 22 s, Wild Eruption every 12 s, both DoCastAOE) so this
-- second generation casts what the first one does. It does NOT get the script's
-- Leymor stasis ritual, which is that first generation's scripted role.
(196115, 0, 0, 0, '', 0, 0, 100, 0, 22000, 22000, 22000, 22000, 0, 11, 375596, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Arcane Tender - In combat - Cast Erratic Growth (375596, the channel 191164 casts; 22 s as in npc_arcane_tender)'),
(196115, 0, 1, 0, '', 0, 0, 100, 0, 12000, 12000, 12000, 12000, 0, 11, 375652, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
 'Arcane Tender - In combat - Cast Wild Eruption (12 s as in npc_arcane_tender; its spell script spell_wild_eruption runs)');

-- ---------------------------------------------------------------------------
-- Deliberately absent, with the reason (so the next reader does not re-add it):
--   * `creature_template_spell` rows for any of these entries. SmartAI does not
--     read `m_spells`; the table is consumed by `CombatAI`/`CasterAI`/`TurretAI`
--     and by charm/vehicle action bars (see header). They would be inert.
--   * 187242 Tarasek Looter - the guide gives it no ability; it stays
--     `AggressorAI` melee-only, and is the negative control for this fix.
--   * the bosses 186644/186737/186738/186739 and the inert props of the map.
-- ---------------------------------------------------------------------------
