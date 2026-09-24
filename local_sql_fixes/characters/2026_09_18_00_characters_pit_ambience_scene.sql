-- ---------------------------------------------------------------------------
-- Companion to 2026_09_18_02_world_pit_ambience_scene.sql.
--
-- Removes the already-applied "Ambience (DNT)" play-scene aura (spell 312605)
-- from characters so they are not stuck in scene 2380 when they next log in.
-- The matching spell_area row is removed in the world DB, so the aura will not
-- be re-applied on entering area 10527.
--
-- This file lives in local_sql_fixes/characters and is auto-applied by the
-- TrinityCore DB updater via the `$/sql/custom/characters` include. Idempotent.
-- ---------------------------------------------------------------------------

DELETE FROM `character_aura` WHERE `spell` = 312605;
