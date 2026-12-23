-- ---------------------------------------------------------------------------
-- Quest 26736 "Spared from Madness" (Northern Stranglethorn, Alliance) -- roadmap item 99.
-- The quest''s Compound. Interact with the Kurzen Cage to free
-- them", and each of the three speaks after that one interaction). The guide''s upstairs house, i.e. the guide''s `GameObject::Use` does - left the three objectives
--     at 0. That is the ledger''s share is already fixed (its priced gossip; local_sql_fixes/world/2026_09_26_02_*), its
-- row merely never closed; 26736 is this file plus the controller path below.
-- What this file adds, and why in this shape:
--   * `AIName = 'SmartGameObjectAI'` on 204828, so the rows below are loaded at all.
--   * three smart_scripts rows on the *gameobject* (source_type 1) crediting 43921/43920/43919.
--     SMART_EVENT_GOSSIP_HELLO (64) with filter 1 (OnGossipHello only) is the event
--     GameObject::Use raises for a player who clicks the object -
--     WorldSession::HandleGameObjectUseOpcode -> obj->Use(player) -> AI()->OnGossipHello
--     (GameObject.cpp) - which is a client''s "credit the player with a creature kill
--     for quest objectives" action: for a target other than NONE/SELF it calls
--     Player::KilledMonsterCredit(entry) (SmartScript.cpp:926-936), and a MONSTER objective goes
--     straight to UpdateQuestObjectiveProgress(QUEST_OBJECTIVE_MONSTER, entry, 1, guid)
--     (Player.cpp) - credit by *entry*, so a placeholder needs no spawn.
--     SMART_TARGET_ACTION_INVOKER (7) is the player using the object: ProcessAction stores the
--     event''s own notes describe
--     (one interaction frees the three; each of them then speaks).
-- The controller half lives in the same slice (BotQuestMgr::CreditGameObjectDeliveredObjective,
-- reached from DoHint): a spawn-less MONSTER objective whose *objective step* names a point is
-- credited by using the scripted gameobject standing on that point, which is the client''s `click <gameobject>##<id>` lines (there is no
-- gameobject-click verb in tools/guide-compiler/compile_guides.py), the compiled step keeps only
-- its coordinate. Without this file, that path finds the cage but its use credits nothing.
-- What is deliberately *not* here:
--   * no spawn for 43919/43920/43921. They are the credit targets, and the controller''s entry has no spawn anywhere"
--     (BotQuestMgr::GetSpawnlessMonsterObjectives): spawning them would switch the bot to the
--     kill path, where a spawned-but-friendly prisoner can never be killed, trading a working
--     credit for a stuck step. The prisoners standing invisibly in the cage is a cosmetic gap,
--     not this fix''s POIs name (SpawnTrackingID 47187 for 266964/266966,
--     absent from world.spawn_tracking/spawn_tracking_quest_objective) are not restored: they
--     only drive per-player visibility and POI delivery, not the credit.
-- All statements are idempotent: the DELETE removes exactly the rows the INSERT below adds.

UPDATE `gameobject_template` SET `AIName`='SmartGameObjectAI' WHERE `entry`=204828;

DELETE FROM `smart_scripts` WHERE `entryorguid`=204828 AND `source_type`=1;
INSERT INTO `smart_scripts` (`entryorguid`, `source_type`, `id`, `link`, `event_type`, `event_param1`, `action_type`, `action_param1`, `target_type`, `comment`) VALUES
(204828, 1, 0, 0, 64, 1, 33, 43921, 7, 'Kurzen Cage - On use - credit Berrin Burnquill (quest 26736 objective 266964)'),
(204828, 1, 1, 0, 64, 1, 33, 43920, 7, 'Kurzen Cage - On use - credit Emerine Junis (quest 26736 objective 266965)'),
(204828, 1, 2, 0, 64, 1, 33, 43919, 7, 'Kurzen Cage - On use - credit Osborn Obnoticus (quest 26736 objective 266966)');
