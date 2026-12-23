-- ---------------------------------------------------------------------------
-- Global Affix Stalker (171322): mythic+ only, and inert.
-- Reported by the user 2026-09-27, in a normal Dragonflight dungeon entered through the
-- Dungeon Finder as a level-16 character (The Azure Vaults, map 2526): in the combat log
-- the stalker was "constantly hitting me/party members while in the dungeon, causing me to
-- lose health and quickly die". Its purpose in retail is to *cast* affixes for heroic/mythic
-- quality dungeons - it is a controller, not a combatant, and it has no business at all on
-- normal or heroic difficulty.
-- What TDB ships, and why the two statements below are the fix:
--   * `creature.spawnDifficulties` for all three of its spawns is '1,2,8,23' - every
--     difficulty (1 = Normal, 2 = Heroic, 8 = Mythic, 23 = Mythic+). The sibling spawn
--     197697 on map 2521 shows the intended encoding for a mythic-only spawn: '8,23'.
--   * `creature_template.faction` is 14 (hostile) and `unit_flags` (33554432) does not carry
--     UNIT_FLAG_NON_ATTACKABLE (0x2), so it aggroes and auto-attacks the party.
-- Retail''8,23' WHERE `id` = 171322;

UPDATE `creature` SET `spawnDifficulties`='8,23' WHERE `guid` IN (9001224, 9001503, 9001806);
