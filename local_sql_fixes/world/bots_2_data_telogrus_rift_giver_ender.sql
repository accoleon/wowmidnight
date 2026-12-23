-- Item 520: Telogrus Rift (48962) had no quest giver, no quest ender and no prerequisite, so the
-- Void Elf unlock chain stopped after The Ghostlands (49787). Zygor/retail: accept from Alleria at the
-- top of Dawnstar Spire, turn in to Anduin Wrynn (126301) in the Stormwind embassy at the spot where
-- Aysa Cloudsinger (126332) stands now; Anduin is not spawned on this server.
--  * giver: the summoned High Elf Ranger / Alleria (130919, linked summon of spell_area 258930, which
--    stays with the player from 49787 until 48962 is rewarded; it already ends 49787)
--  * ender: Aysa Cloudsinger (126332), who stands on Anduin's retail spot
--  * prerequisite: The Ghostlands (49787)
-- Idempotent.

DELETE FROM `creature_questender` WHERE `id`=126332 AND `quest`=48962;
INSERT INTO `creature_questender` (`id`, `quest`) VALUES
(126332, 48962);
