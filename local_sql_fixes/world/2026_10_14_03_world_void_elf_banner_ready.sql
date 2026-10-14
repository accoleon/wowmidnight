-- Item 520: the Void Elf banner in the Stormwind embassy (gameobject 273853, spawn 6000625) spawned with
-- state 0 (GO_STATE_ACTIVE, already in use), so it could not be clicked and 'Learn about the Void Elves'
-- (A Choice of Allies, 50239, objective 296727) never completed. Every other banner in the room spawns
-- with state 1 (GO_STATE_READY). Idempotent.
UPDATE `gameobject` SET `state`=1 WHERE `guid`=6000625 AND `id`=273853 AND `state`=0;
