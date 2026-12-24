-- Global Affix Stalker (171322): mythic+ only, and inert.
-- Idempotent: both statements are absolute assignments.
-- If a mythic+ affix system is ever implemented in this core, it should *create* this
-- controller itself (as retail does) rather than rely on a world spawn.
-- UNIT_FLAG_NON_ATTACKABLE

UPDATE `creature` SET `spawnDifficulties`='8,23' WHERE `guid` IN (9001224, 9001503, 9001806);
