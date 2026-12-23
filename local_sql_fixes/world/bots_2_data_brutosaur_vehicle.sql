-- World data: the Trader's Gilded Brutosaur mount carries its vendors.
--. Reported live: summoning the mount (spell 465235) mounts the
-- player, but neither the auctioneer nor the mail courier retail seats on it ever appears.
-- The client's own data names every id below (read with dev-tools/wowdb2, our own DB2 reader):
-- wowdb2 find SpellEffect --where SpellID=465235
-- -> Effect 6 (APPLY_AURA), EffectAura 78 (SPELL_AURA_MOUNTED), EffectMiscValue1 305,
-- EffectMiscValue2 230
--... compare the two passenger mounts that already work in this dataset:
-- 61447 (mammoth, Horde) misc1 32640 -> creature_template 32640 has VehicleId 313
-- 61425 (mammoth, Alliance) misc1 32633 -> creature_template 32633 has VehicleId 312
-- so the mount aura's EffectMiscValue1 is the *creature entry the core creates as the mount's
-- vehicle*, and that creature's `creature_template.VehicleId` names its kit.
-- wowdb2 get Vehicle --id 8702 -> SeatID1 24814, SeatID2 24815 (the Brutosaur's kit)
-- wowdb2 get VehicleSeat --id 24814/24815 -> attachments 13 / 14
-- In this dataset creature 305 is `White Stallion` with `VehicleId = 0` (VerifiedBuild 69497, so
-- it is not a stale row) and the two passengers exist as plain templates with nothing wiring them:
-- 231085 Killia (subname 'Auctioneer') npcflag 0 -> UNIT_NPC_FLAG_AUCTIONEER 0x00200000
-- 231086 Melanie Morten (subname 'Mail Courier') npcflag 0 -> UNIT_NPC_FLAG_MAILBOX 0x04000000
-- Neither 231085 nor 231086 is spawned anywhere in the world (they exist only as mount passengers),
-- so setting their flags is contained.
-- Deliberately NOT taken from `SQL Fixe.sql`, the foreign file that ships a version of this fix:
-- * its `REPLACE INTO creature_template` rows for 305 / 231085 / 231086, which rewrite those rows
-- column by column from an older build (its VerifiedBuilds are 56110/64502, ours 69497) and would
-- replace current data - see the file's assessment in AGENTS.md;
-- * its `npcflag |= 0x01000000` (SPELLCLICK) on creature 305: not needed - the spellclick *row* added
-- below is what the vehicle-accessory loader wants, and the flag on the template would additionally
-- make the one *spawned* instance of 305 (map 1, -8336 770) clickable to summon a mount.
-- Verification is split: the seated passengers are server-side observable, the auction and mail
-- *frames* need a real client (the same limitation as Chromie's timeline UI, see AGENTS.md).
-- 1) the vehicle kit on the creature the mount spell names
-- 2) who rides it: kit 8702's slot 1 (seat 24814) = mail courier, slot 2 (seat 24815) = auctioneer,
-- with the same summon shape our working passenger mounts use (32640/32633/62809:
-- summontype 6, summontimer 30000)
-- 3) a seated passenger must offer something to click
-- AUCTIONEER
-- MAILBOX
--...and they must actually run SmartAI, or their rows are inert: the worldserver said so at every boot -
-- SmartAIMgr::LoadSmartAIFromDB: Creature entry (231085) is not using SmartAI, skipped loading.
-- so the `SMART_ACTION_ENTER_VEHICLE` rows of section 6 never executed and the passengers never boarded.
-- `SQL Fixe.sql`'s rows carry `AIName = 'SmartAI'` for exactly this reason (its other cosmetic fields,
-- `IconName 'Buy'`/`'mail'`, are not needed).
-- 4) where a passenger lands when it steps off - pure additions (we have no rows for these seats)
-- 5) the vehicle creature needs its spellclick row, exactly like the working mounts
-- (32640/32633 -> 61424 "Mounts the target, limited to the outdoors, following normal
-- vehicle rules"; 62809 -> 122729). Without it the vehicle-accessory loader reports
-- `Table 'vehicle_template_accessory': creature template entry 305 has no data in
-- npc_spellclick_spells` and the summoned mount had no passengers at all.

UPDATE `creature_template` SET `VehicleId`=8702 WHERE `entry`=305;

DELETE FROM `vehicle_seat_addon` WHERE `SeatEntry` IN (24814, 24815);
INSERT INTO `vehicle_seat_addon` (`SeatEntry`, `ExitParamX`, `ExitParamY`, `ExitParamValue`) VALUES
(24814, -2, 2, 1),
(24815, -2, -2, 1);

DELETE FROM `vehicle_template_accessory` WHERE `entry`=305;
INSERT INTO `vehicle_template_accessory` (`entry`, `accessory_entry`, `seat_id`, `minion`, `description`) VALUES
(305, 231086, 0, 1, 'Trader\'s Gilded Brutosaur - Mail Courier (Melanie Morten)'),
(305, 231085, 1, 1, 'Trader\'s Gilded Brutosaur - Auctioneer (Killia)');
