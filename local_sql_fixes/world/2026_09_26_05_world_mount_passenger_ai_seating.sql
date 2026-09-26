--
-- World data: the mammoth's and the yak's passengers ride their seats - the *Brutosaur's* recipe, completed.
-- Roadmap item 65.
--
-- Why the Brutosaur is the only correct vendor mount (measured 2026-09-26):
--
--   `Vehicle::InstallAccessory` boards an accessory with `Unit::HandleSpellClick`, which casts the spell from the
--   vehicle's `npc_spellclick_spells` row **and requires that spell to carry a `SPELL_AURA_CONTROL_VEHICLE`**
--   (`Unit.cpp`: "Spell {} specified in npc_spellclick_spells is not a valid vehicle enter aura!" otherwise). Its
--   board is therefore:
--     * the Brutosaur  - spell 465235 is its **mount** aura, not a ride aura -> the board FAILS, nothing seats the
--       passengers, and the only board is the one their own AI performs (`SMART_ACTION_ENTER_VEHICLE`) - which
--       places them correctly;
--     * the mammoths   - spell 61424 IS a ride aura -> the installer boards them itself, and the client draws that
--       state as a mounted NPC standing on the ground beside the vehicle;
--     * the yak        - spell 122729 likewise.
--
--   So the recipe below is the Brutosaur's, applied to the other two: **make the installer's board fail** by
--   pointing the vehicle's spellclick row at a non-ride spell (each mount's own, exactly as the Brutosaur's row
--   points at its own mount aura), then let the passengers' AI do the single board. Client data (`wowdb2`):
--   `61425` and `61447` are MOUNT auras (misc1 = 32633 / 32640), `84101` is the yak's own spell with no ride aura,
--   while `61424` and `122729` are the ride auras being replaced.
--
--   The vehicles themselves are **never spawned** in this world (`creature` has no row for 32633, 32640 or 62809),
--   so their spellclick rows have no other observable effect.
--
-- What this deliberately does NOT do: add anything beside the installer's board. A *second* board on an accessory
-- that is already seated drives `Unit::_EnterVehicle`'s "reenter in a new seat" path, and a join that does not
-- complete there is aborted by `VehicleJoinEvent::Abort`, which **unsummons** the accessory (that is what broke
-- the mounts when it was tried as a patch and as AI rows on top of the ride-spell board - the mammoth's Hakmud
-- never appeared, the yak lost its despawn). With the installer's board failing, the AI board is the only one.
--
-- `minion = 1` on the accessory rows (already there, as TDB ships them) is what binds a passenger's fate to the
-- vehicle, so the uninstall on a dismount removes it - the Brutosaur's despawn mechanism.
--

-- ===========================================================================
-- 1) the installer's board must fail: point each vehicle's spellclick spell at a non-ride spell
-- ===========================================================================
UPDATE `npc_spellclick_spells` SET `spell_id` = 61425 WHERE `npc_entry` = 32633;  -- Traveler's Tundra Mammoth (A): its mount aura
UPDATE `npc_spellclick_spells` SET `spell_id` = 61447 WHERE `npc_entry` = 32640;  -- Traveler's Tundra Mammoth (H): its mount aura
UPDATE `npc_spellclick_spells` SET `spell_id` = 84101 WHERE `npc_entry` = 62809;  -- Grand Expedition Yak: its own spell (no ride aura)

-- ===========================================================================
-- 2) the passengers board themselves, once the installer's board is gone
--    (seats from each NPC's own `vehicle_template_accessory` row; `id = 10` is free - the mammoth NPCs use id 0
--     for their ON_AURA_REMOVED dismount script, the yak's have no rows at all)
-- ===========================================================================
DELETE FROM `smart_scripts`
 WHERE `source_type` = 0 AND `id` = 10
   AND `entryorguid` IN (32638, 32639, 32641, 32642, 62821, 62822);

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`, `event_chance`,
 `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`, `event_param_string`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `action_param4`, `action_param5`, `action_param6`,
 `action_param7`, `action_param_string`, `target_type`, `target_param1`, `target_param2`, `target_param3`,
 `target_param4`, `target_param_string`, `target_x`, `target_y`, `target_z`, `target_o`, `comment`) VALUES
(32638, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 1, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Hakmud of Argus - on update - enter the summoner''s vehicle, seat 1 (Traveler''s Tundra Mammoth)'),
(32639, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 2, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Gnimo - on update - enter the summoner''s vehicle, seat 2 (Traveler''s Tundra Mammoth)'),
(32641, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 2, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Drix Blackwrench - on update - enter the summoner''s vehicle, seat 2 (Traveler''s Tundra Mammoth)'),
(32642, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 1, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Mojodishu - on update - enter the summoner''s vehicle, seat 1 (Traveler''s Tundra Mammoth)'),
(62821, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 0, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Mystic Birdhat - on update - enter the summoner''s vehicle, seat 0 (Grand Expedition Yak)'),
(62822, 0, 10, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 1, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Cousin Slowhands - on update - enter the summoner''s vehicle, seat 1 (Grand Expedition Yak)');

-- the mammoth NPCs already run SmartAI; the yak's two have none
UPDATE `creature_template` SET `ainame` = 'SmartAI' WHERE `entry` IN (62821, 62822);
