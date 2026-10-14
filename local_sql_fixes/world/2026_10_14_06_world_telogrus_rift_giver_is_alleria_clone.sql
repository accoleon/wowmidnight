-- Item 529: Telogrus Rift (48962) is now offered by the owner-only Alleria Windrunner clone 126321
-- (tree migration 2026_10_14_05_world_telogrus_rift_scenario.sql), as on retail. Drop the interim giver
-- row 2026_10_14_04_world_telogrus_rift_giver_ender.sql added on the shared follower 130919
-- ('High Elf Ranger', seen by other players), so 48962 has one giver. Idempotent.
DELETE FROM `creature_queststarter` WHERE `id` = 130919 AND `quest` = 48962;
