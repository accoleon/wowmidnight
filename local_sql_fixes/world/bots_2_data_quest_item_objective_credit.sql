-- local_sql_fixes/world/2026_09_26_11_world_quest_item_objective_credit.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
-- the world-data half. Three quests hand the player a quest
-- item (quest_template.StartItem + quest_template_addon.ProvidedItemCount 1,
-- so `Player::GiveQuestSourceItem` puts it in the bags at accept) whose on-use
-- is supposed to credit a MONSTER objective - and nothing in this world DB can
-- credit that objective. The family's *fourth* member works and shows the two
-- shapes the missing rows take:
-- 26391 "Extinguishing Hope": item 58362 Milly's Fire Extinguisher, on-use
-- 80199 -> triggered 80208, objective 42940 (12 spawns, the objective entry
-- IS the spawned trigger) + smart_scripts 42940 `SPELLHIT 80208 ->
-- CALL_KILLEDMONSTER 42940` (live: "used quest item 58362 (spell 80199 ->
-- 80208) on 'Northshire Vineyards Fire Trigger' (entry 42940)" -> 26391
-- status 1, objective data 8).
-- 26674 "Mistmantle's Revenge" - 59363 Mistmantle Family Ring, objective
-- 253786 (MONSTER 315 Stalvan Mistmantle x1)
-- The credit is deliberately the *credit* and not `command 10` (summon 315):
-- the objective is credited by the item's own use without placing a creature
-- in the world, which is the smallest wiring that makes the objective
-- creditable. What remains after it is a *bot-side* gap (footer), not data.
-- 26720 "A Curse We Cannot Lift" - 60206 Harris's Ampule, objective 266347
-- (MONSTER 43860 'Lurking Worgen Kill Credit' x1, "Lurking Worgen captured")
-- [L] 43860 is a credit *placeholder*: 0 spawns, no `creature_template` names
-- it in KillCredit1/2, no SAI, no ScriptName.
-- [L] Its real creature exists and is spawned: 43814 Lurking Worgen, one spawn
-- (guid 279596, map 0 at -11025.8, 251.4, 33.0). The guide's own step is
-- `kill Lurking Worgen##43814` ("|tip Just get it to low health") - the
-- bot route carries it at step 160 (bot_guide_step 20578).
-- [L] The family convention that this TDB follows for exactly this shape
-- (measured in the same zone, same guide, same table):
-- quest 26778 "Ghoul slain" (44032 Raven Hill Ghoul Kill Credit x20)

UPDATE `creature_template` SET `KillCredit1`=43860, `unit_flags`=512 WHERE `entry`=43814;
UPDATE `creature_template` SET `KillCredit1`=43930 WHERE `entry`=43923;

DELETE FROM `event_scripts` WHERE `id`=25759;
INSERT INTO `event_scripts` (`id`, `delay`, `command`, `datalong`, `datalong2`, `dataint`) VALUES
(25759, 0, 8, 315, 0, 0);
