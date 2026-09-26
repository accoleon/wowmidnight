--
-- World data: the Trader's Gilded Brutosaur mount carries its vendors.
-- Roadmap item 63. Reported live (2026-09-26): summoning the mount (spell 465235) mounts the
-- player, but neither the auctioneer nor the mail courier retail seats on it ever appears.
--
-- The client's own data names every id below (read with dev-tools/wowdb2, our own DB2 reader):
--
--   wowdb2 find SpellEffect --where SpellID=465235
--     -> Effect 6 (APPLY_AURA), EffectAura 78 (SPELL_AURA_MOUNTED), EffectMiscValue1 305,
--        EffectMiscValue2 230
--   ... compare the two passenger mounts that already work in this dataset:
--     61447 (mammoth, Horde) misc1 32640 -> creature_template 32640 has VehicleId 313
--     61425 (mammoth, Alliance) misc1 32633 -> creature_template 32633 has VehicleId 312
--   so the mount aura's EffectMiscValue1 is the *creature entry the core creates as the mount's
--   vehicle*, and that creature's `creature_template.VehicleId` names its kit.
--
--   wowdb2 get Vehicle --id 8702            -> SeatID1 24814, SeatID2 24815 (the Brutosaur's kit)
--   wowdb2 get VehicleSeat --id 24814/24815 -> attachments 13 / 14
--
-- In this dataset creature 305 is `White Stallion` with `VehicleId = 0` (VerifiedBuild 69497, so
-- it is not a stale row) and the two passengers exist as plain templates with nothing wiring them:
--
--   231085 Killia        (subname 'Auctioneer')   npcflag 0 -> UNIT_NPC_FLAG_AUCTIONEER 0x00200000
--   231086 Melanie Morten (subname 'Mail Courier') npcflag 0 -> UNIT_NPC_FLAG_MAILBOX   0x04000000
--
-- Neither 231085 nor 231086 is spawned anywhere in the world (they exist only as mount passengers),
-- so setting their flags is contained.
--
-- Deliberately NOT taken from `SQL Fixe.sql`, the foreign file that ships a version of this fix:
--
--   * its `REPLACE INTO creature_template` rows for 305 / 231085 / 231086, which rewrite those rows
--     column by column from an older build (its VerifiedBuilds are 56110/64502, ours 69497) and would
--     replace current data - see the file's assessment in AGENTS.md;
--   * its `npcflag |= 0x01000000` (SPELLCLICK) on creature 305: not needed - the spellclick *row* added
--     below is what the vehicle-accessory loader wants, and the flag on the template would additionally
--     make the one *spawned* instance of 305 (map 1, -8336 770) clickable to summon a mount.
--
--     This file first omitted the spellclick row too, on the theory that the player casts the mount
--     spell from the item and the row is only for boarding a creature vehicle. The live test of
--     2026-09-26 disproved that: the mount summoned with **no passengers at all**, while both working
--     passenger mounts (32640/32633 -> 61424, 62809 -> 122729) carry such a row and their NPCs do spawn
--     (they then drop off - roadmap item 65, a separate upstream bug).
--
-- Verification is split: the seated passengers are server-side observable, the auction and mail
-- *frames* need a real client (the same limitation as Chromie's timeline UI, see AGENTS.md).
--

-- ===========================================================================
-- 1) the vehicle kit on the creature the mount spell names
-- ===========================================================================
UPDATE `creature_template` SET `VehicleId` = 8702 WHERE `entry` = 305;

-- ===========================================================================
-- 2) who rides it: kit 8702's slot 1 (seat 24814) = mail courier, slot 2 (seat 24815) = auctioneer,
--    with the same summon shape our working passenger mounts use (32640/32633/62809:
--    summontype 6, summontimer 30000)
-- ===========================================================================
DELETE FROM `vehicle_template_accessory` WHERE `entry` = 305;
--    `minion = 1`, not 0: the core's own description of the column (`Vehicle::InstallAccessory`)
--    is that a minion's fate is bound to the vehicle - "will despawn when the vehicle despawns".
--    Live, 2026-09-26: with 0 the two passengers stayed in the world after the player dismounted
--    (the foreign file used 0 too), while every working passenger mount carries 1
--    (32640/32633/62809 all `minion 1`).
INSERT INTO `vehicle_template_accessory`
(`entry`, `accessory_entry`, `seat_id`, `minion`, `description`, `summontype`, `summontimer`, `RideSpellID`) VALUES
(305, 231086, 0, 1, 'Trader''s Gilded Brutosaur - Mail Courier (Melanie Morten)', 6, 30000, NULL),
(305, 231085, 1, 1, 'Trader''s Gilded Brutosaur - Auctioneer (Killia)', 6, 30000, NULL);

-- ===========================================================================
-- 3) a seated passenger must offer something to click
-- ===========================================================================
UPDATE `creature_template` SET `npcflag` = `npcflag` | 0x00200000 WHERE `entry` = 231085; -- AUCTIONEER
UPDATE `creature_template` SET `npcflag` = `npcflag` | 0x04000000 WHERE `entry` = 231086; -- MAILBOX

-- ...and they must actually run SmartAI, or their rows are inert: the worldserver said so at every boot -
--   SmartAIMgr::LoadSmartAIFromDB: Creature entry (231085) is not using SmartAI, skipped loading.
-- so the `SMART_ACTION_ENTER_VEHICLE` rows of section 6 never executed and the passengers never boarded.
-- `SQL Fixe.sql`'s rows carry `AIName = 'SmartAI'` for exactly this reason (its other cosmetic fields,
-- `IconName 'Buy'`/`'mail'`, are not needed).
UPDATE `creature_template` SET `ainame` = 'SmartAI' WHERE `entry` IN (231085, 231086);

-- ===========================================================================
-- 4) where a passenger lands when it steps off - pure additions (we have no rows for these seats)
-- ===========================================================================
DELETE FROM `vehicle_seat_addon` WHERE `SeatEntry` IN (24814, 24815);
INSERT INTO `vehicle_seat_addon`
(`SeatEntry`, `SeatOrientation`, `ExitParamX`, `ExitParamY`, `ExitParamZ`, `ExitParamO`, `ExitParamValue`) VALUES
(24814, 0, -2, 2, 0, 0, 1),
(24815, 0, -2, -2, 0, 0, 1);

-- ===========================================================================
-- 5) the vehicle creature needs its spellclick row, exactly like the working mounts
--    (32640/32633 -> 61424 "Mounts the target, limited to the outdoors, following normal
--    vehicle rules"; 62809 -> 122729). Without it the vehicle-accessory loader reports
--    `Table 'vehicle_template_accessory': creature template entry 305 has no data in
--    npc_spellclick_spells` and the summoned mount had no passengers at all.
-- ===========================================================================
DELETE FROM `npc_spellclick_spells` WHERE `npc_entry` = 305;
INSERT INTO `npc_spellclick_spells` (`npc_entry`, `spell_id`, `cast_flags`, `user_type`) VALUES
(305, 465235, 1, 0);

-- ===========================================================================
-- 6) the passengers seat themselves - the piece `SQL Fixe.sql` had and we did not.
--
--    TC's `VehicleJoinEvent::Execute` will not finish a board unless the vehicle base carries a
--    `SPELL_AURA_CONTROL_VEHICLE` cast by the passenger, which is what `npc_spellclick_spells.spell_id`
--    is for; the working mounts point at a *ride* spell (61424 / 122729) while the Brutosaur's only
--    mount spell is 465235 (a `SPELL_AURA_MOUNTED` aura). The foreign file solved exactly that with
--    `SMART_ACTION_ENTER_VEHICLE (155, seat id)` on `SMART_EVENT_UPDATE (60, 1s, 1s)` targeting
--    `SMART_TARGET_OWNER_OR_SUMMONER (23)` - i.e. "every second, enter my summoner's vehicle at seat
--    N", verbatim below. That also explains the symptom: an accessory that never enters a seat is never
--    removed by the vehicle's uninstall, so it stands where it was summoned and nothing despawns it.
--
--    Not copied from that file: its `SMART_EVENT_HAS_AURA (23, 465235) -> SMART_ACTION_FORCE_DESPAWN
--    (41, 1000)` rows, which are its workaround for running `minion = 0`. We keep `minion = 1`, so once
--    the passenger is really seated its fate is bound to the vehicle and the uninstall does the work.
--    Its seats are also swapped relative to its own accessory rows; here the AI uses the same seats.
-- ===========================================================================
DELETE FROM `smart_scripts` WHERE `entryorguid` IN (231085, 231086) AND `source_type` = 0 AND `id` = 0;
INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`, `event_chance`,
 `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`, `event_param_string`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `action_param4`, `action_param5`, `action_param6`,
 `action_param7`, `action_param_string`, `target_type`, `target_param1`, `target_param2`, `target_param3`,
 `target_param4`, `target_param_string`, `target_x`, `target_y`, `target_z`, `target_o`, `comment`) VALUES
(231085, 0, 0, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 1, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Killia - on update - enter the summoner''s vehicle, seat 1 (Trader''s Gilded Brutosaur)'),
(231086, 0, 0, 0, '', 60, 0, 100, 0, 1, 1, 0, 0, 0, '', 155, 0, 0, 0, 0, 0, 0, 0, NULL, 23, 0, 0, 0, 0, NULL, 0, 0, 0, 0, 'Melanie Morten - on update - enter the summoner''s vehicle, seat 0 (Trader''s Gilded Brutosaur)');
