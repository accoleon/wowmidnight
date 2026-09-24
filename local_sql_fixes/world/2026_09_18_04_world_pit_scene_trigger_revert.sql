-- ---------------------------------------------------------------------------
-- Revert the SmartQuest scene trigger for "Who Lurks in the Pit" (55639).
--
-- Investigation result: scene 2380 is the client scene package
-- "NPE 9 - Hrun's Tomb Escape - (STM)" (scene_template 2380 -> ScriptPackageID
-- 2773). Its client script is an escape sequence that calls e.g.
--     scene:SetGameCameraTarget(playerActor, 0, 20)
--     WaitForTrigger("Player Ride Gryphon")
--     WaitForTrigger("Begin Transition")
--     scene:TriggerServerEvent("Teleport")
-- TrinityCore implements only SMSG_PLAY_SCENE and SMSG_CANCEL_SCENE; there is no
-- server -> client scene trigger packet. A scene that blocks on WaitForTrigger
-- can therefore never finish, which is exactly what produced the original
-- "stuck cinematic" (the TDB spell_area aura re-played it on every login).
--
-- So the escape scene must not be triggered on quest accept (or on area entry).
-- The 2026_09_18_02 world/characters fixes stay in place; this file removes the
-- incorrect trigger added by the former 2026_09_18_03 file (replaced).
--
-- If the escape visual is wanted later it needs (a) a dedicated TC SceneScript
-- plus a new server->client trigger packet, or (b) a non-scene DB implementation
-- (teleport + objective credit). Neither belongs in a pure SQL fix.
--
-- Idempotent.
-- ---------------------------------------------------------------------------

UPDATE `quest_template_addon`
SET `ScriptName` = ''
WHERE `ID` = 55639 AND `ScriptName` = 'SmartQuest';

DELETE FROM `smart_scripts`
WHERE `entryorguid` = 55639 AND `source_type` = 5;
