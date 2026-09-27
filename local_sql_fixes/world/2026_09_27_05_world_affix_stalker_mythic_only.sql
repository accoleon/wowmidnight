-- ---------------------------------------------------------------------------
-- Global Affix Stalker (171322): mythic+ only, and inert.
--
-- Reported by the user 2026-09-27, in a normal Dragonflight dungeon entered through the
-- Dungeon Finder as a level-16 character (The Azure Vaults, map 2526): in the combat log
-- the stalker was "constantly hitting me/party members while in the dungeon, causing me to
-- lose health and quickly die". Its purpose in retail is to *cast* affixes for heroic/mythic
-- quality dungeons - it is a controller, not a combatant, and it has no business at all on
-- normal or heroic difficulty.
--
-- What TDB ships, and why the two statements below are the fix:
--   * `creature.spawnDifficulties` for all three of its spawns is '1,2,8,23' - every
--     difficulty (1 = Normal, 2 = Heroic, 8 = Mythic, 23 = Mythic+). The sibling spawn
--     197697 on map 2521 shows the intended encoding for a mythic-only spawn: '8,23'.
--   * `creature_template.faction` is 14 (hostile) and `unit_flags` (33554432) does not carry
--     UNIT_FLAG_NON_ATTACKABLE (0x2), so it aggroes and auto-attacks the party.
-- Retail's stalker is a friendly, non-attackable controller, so it is set that way here:
-- faction 35 is the friendly faction the world data already uses (see the creature-hostility
-- filter in the item-120 analysis, which excludes 31/35/188 as friendly).
--
-- Idempotent: both statements are absolute assignments.
--
-- If a mythic+ affix system is ever implemented in this core, it should *create* this
-- controller itself (as retail does) rather than rely on a world spawn.
-- ---------------------------------------------------------------------------

UPDATE `creature` SET `spawnDifficulties` = '8,23' WHERE `id` = 171322;

UPDATE `creature_template`
   SET `faction` = 35,
       `unit_flags` = `unit_flags` | 2            -- UNIT_FLAG_NON_ATTACKABLE
 WHERE `entry` = 171322;
