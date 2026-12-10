-- Delete the 22 placeholder Dragon Isles (map 2444) spawns of the spawn pack (guids 99029810-99029831, z 7200,
-- random movement that logs invalid-coordinate lines) again after the pack. The pack deletes and re-inserts its whole
-- guid range whenever it re-applies, which restores these rows, and the updater does not re-run the earlier
-- 2026_10_18_05 delete. Idempotent.
DELETE FROM `creature_addon` WHERE `guid` BETWEEN 99029810 AND 99029831;
DELETE FROM `creature` WHERE `guid` BETWEEN 99029810 AND 99029831 AND `map` = 2444 AND `position_z` >= 7000;
