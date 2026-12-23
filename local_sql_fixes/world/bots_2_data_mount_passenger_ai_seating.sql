-- World data: the mammoth's and the yak's passengers ride their seats - the *Brutosaur''s `npc_spellclick_spells` row **and requires that spell to carry a `SPELL_AURA_CONTROL_VEHICLE`**
--   (`Unit.cpp`: "Spell {} specified in npc_spellclick_spells is not a valid vehicle enter aura!" otherwise). Its
--   board is therefore:
--     * the Brutosaur  - spell 465235 is its **mount** aura, not a ride aura -> the board FAILS, nothing seats the
--       passengers, and the only board is the one their own AI performs (`SMART_ACTION_ENTER_VEHICLE`) - which
--       places them correctly;
--     * the mammoths   - spell 61424 IS a ride aura -> the installer boards them itself, and the client draws that
--       state as a mounted NPC standing on the ground beside the vehicle;
--     * the yak        - spell 122729 likewise.
--   So the recipe below is the Brutosaur's, applied to the other two: **make the installer's board fail** by
--   pointing the vehicle's spellclick row at a non-ride spell (each mount's own, exactly as the Brutosaur'' AI do the single board. Client data (`wowdb2`):
--   `61425` and `61447` are MOUNT auras (misc1 = 32633 / 32640), `84101` is the yak''s board. A *second* board on an accessory
-- that is already seated drives `Unit::_EnterVehicle`''s Hakmud
-- never appeared, the yak lost its despawn). With the installer''s fate to the
-- vehicle, so the uninstall on a dismount removes it - the Brutosaur''s board must fail: point each vehicle''s Tundra Mammoth (A): its mount aura
--    (seats from each NPC''s have no rows at all)
-- ===========================================================================
-- the mammoth NPCs already run SmartAI; the yak''SmartAI' WHERE `entry` IN (62821, 62822);

UPDATE `creature_template` SET `AIName`='SmartAI' WHERE `entry` IN (62821, 62822);
