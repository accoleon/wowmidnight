-- ---------------------------------------------------------------------------
-- Fix: logging out inside the pit (Exile's Reach area 10527) leaves the
-- character stuck in a non-interactive "cinematic" on the next login.
-- Cause: `spell_area` applies spell 312605 "Ambience (DNT)" whenever the player
-- is inside area 10527 (quest 55879 / 59942 rewarded). Spell 312605 has the
-- effect `Apply Aura: Play Scene (2380)`. TrinityCore replays that scene every
-- time the aura is (re)applied, including on login, but has no script to drive
-- or complete scene 2380 - so the client sits in a broken scene with no skip
-- prompt and unloaded addons.
-- TrinityCore has no working implementation for this ambient scene, so disable
-- the area aura entirely. The quest itself (55639) is unaffected.
-- This file lives in local_sql_fixes/world and is auto-applied by the
-- TrinityCore DB updater via the `$/sql/custom/world` include. Idempotent.

DELETE FROM `spell_area` WHERE `spell`=312605 AND `area`=10527 AND `aura_spell`=0 AND `racemask`=0 AND `gender`=2 AND `quest_start` IN (55879, 59942);
