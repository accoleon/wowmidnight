-- ---------------------------------------------------------------------------
-- Quest 26736 "Spared from Madness" (Northern Stranglethorn, Alliance) -- roadmap item 99.
--
-- The quest's three objectives are QUEST_OBJECTIVE_MONSTER (type 0) rows whose ObjectID is a
-- *credit placeholder*, not a kill target [L]:
--
--   world.quest_objectives:
--     266964 type 0 -> 43921 "Berrin Burnquill"  (StorageIndex 0, "Rescue Berrin Burnquill")
--     266965 type 0 -> 43920 "Emerine Junis"     (StorageIndex 1, "Rescue Emerine Junis")
--     266966 type 0 -> 43919 "Osborn Obnoticus"  (StorageIndex 2, "Rescue Osborn Obnoticus")
--   world.creature:          SELECT COUNT(*) FROM creature WHERE id IN (43919,43920,43921) -> 0
--   world.creature_template: the three exist (VerifiedBuild 69497, the current client) with
--                            KillCredit1 = KillCredit2 = 0 and npcflag = 0 - they are neither
--                            spawned anywhere nor clickable.
--   world.smart_scripts:     nothing summons them (no action_param1 in 43919..43921 anywhere in
--                            the table) and no creature_template names one of them in
--                            KillCredit1/KillCredit2, so no kill can credit the objectives.
--
-- The credit, per the guide the bots compile their route from [G]:
--
--   ZygorGuidesViewer/Guides-Retail/Leveling/ZygorLevelingAllianceCATA.lua:3332-3336
--     step
--     click Kurzen Cage##4154
--     |tip Upstairs inside the building.
--     Rescue Berrin Burnquill |q 26736/1 |goto Northern Stranglethorn/0 56.5,20.3
--     Rescue Emerine Junis    |q 26736/2 |goto Northern Stranglethorn/0 56.5,20.3
--     Rescue Osborn Obnoticus |q 26736/3 |goto Northern Stranglethorn/0 56.5,20.3
--
-- i.e. the interaction that frees the three prisoners is a *gameobject click*, and
-- warcraft.wiki.gg/wiki/Spared_from_Madness says the same in its notes ("All three are found at
-- [56.4, 20.2], upstairs in the house at Kurzen's Compound. Interact with the Kurzen Cage to free
-- them", and each of the three speaks after that one interaction). The guide's own id is stale -
-- 4154 is the creature template "Salt Flats Scavenger" in this data - but the *object* is here:
--
--   world.gameobject_template: entry 204828 "Kurzen Cage", type 0 (GAMEOBJECT_TYPE_DOOR)
--   world.gameobject:          one spawn, guid 200314, at (-11571.2, -568.727, 33.6836) map 0
--                              - the compound's upstairs house, i.e. the guide's own coordinate.
--
-- What is missing in this data - all measured on the live DB [L]:
--
--   * gameobject_template.AIName is '' for 204828, so no SmartGameObjectAI is created for the
--     entry and SmartAIMgr skips any smart_scripts row for it (SmartScriptMgr.cpp: the loader
--     requires `gameObjectInfo->AIName == "SmartGameObjectAI"`).
--   * no smart_scripts row credits anything when the cage is used, so using it - what the guide
--     tells the player to do, and what a bot's `GameObject::Use` does - left the three objectives
--     at 0. That is the ledger's `objective_no_credit` row for 26736 ("objective total 0 at the
--     give-up after 3 rewind(s); objective 266964 ... 266966", 4 rows / 93 hits, 06:56).
--
-- The class this shape belongs to (live, 2026-09-27): 13 quests / 21 open rows / 390 hits carry
-- at least one MONSTER objective whose creature entry has no spawn anywhere and no KillCredit
-- mapping (the query is in AGENTS.md, "A spawn-less MONSTER objective credited by an object").
-- 26209's share is already fixed (its priced gossip; local_sql_fixes/world/2026_09_26_02_*), its
-- row merely never closed; 26736 is this file plus the controller path below.
--
-- What this file adds, and why in this shape:
--
--   * `AIName = 'SmartGameObjectAI'` on 204828, so the rows below are loaded at all.
--   * three smart_scripts rows on the *gameobject* (source_type 1) crediting 43921/43920/43919.
--     SMART_EVENT_GOSSIP_HELLO (64) with filter 1 (OnGossipHello only) is the event
--     GameObject::Use raises for a player who clicks the object -
--     WorldSession::HandleGameObjectUseOpcode -> obj->Use(player) -> AI()->OnGossipHello
--     (GameObject.cpp) - which is a client's click; filter 2 would be the spell-click path
--     (HandleSpellClick -> OnReportUse) and filter 0 both.
--     SMART_ACTION_CALL_KILLEDMONSTER (33) is the core's "credit the player with a creature kill
--     for quest objectives" action: for a target other than NONE/SELF it calls
--     Player::KilledMonsterCredit(entry) (SmartScript.cpp:926-936), and a MONSTER objective goes
--     straight to UpdateQuestObjectiveProgress(QUEST_OBJECTIVE_MONSTER, entry, 1, guid)
--     (Player.cpp) - credit by *entry*, so a placeholder needs no spawn.
--     SMART_TARGET_ACTION_INVOKER (7) is the player using the object: ProcessAction stores the
--     event's unit as the last invoker (SmartScript.cpp:320), and the invoker is what the click
--     carries. The empty victim guid only matters for a quest flagged
--     QUEST_FLAGS_EX_NO_CREDIT_FOR_PROXY (Player.cpp) - quest 26736 has FlagsEx = 0.
--   * all three objectives credit on the one use, which is what the quest's own notes describe
--     (one interaction frees the three; each of them then speaks).
--
-- The controller half lives in the same slice (BotQuestMgr::CreditGameObjectDeliveredObjective,
-- reached from DoHint): a spawn-less MONSTER objective whose *objective step* names a point is
-- credited by using the scripted gameobject standing on that point, which is the client's click -
-- because the route compiler drops Zygor's `click <gameobject>##<id>` lines (there is no
-- gameobject-click verb in tools/guide-compiler/compile_guides.py), the compiled step keeps only
-- its coordinate. Without this file, that path finds the cage but its use credits nothing.
--
-- What is deliberately *not* here:
--   * no spawn for 43919/43920/43921. They are the credit targets, and the controller's
--     spawn-less-objective path is gated on "the objective's entry has no spawn anywhere"
--     (BotQuestMgr::GetSpawnlessMonsterObjectives): spawning them would switch the bot to the
--     kill path, where a spawned-but-friendly prisoner can never be killed, trading a working
--     credit for a stuck step. The prisoners standing invisibly in the cage is a cosmetic gap,
--     not this fix's subject.
--   * the `spawn_tracking` rows the quest's POIs name (SpawnTrackingID 47187 for 266964/266966,
--     absent from world.spawn_tracking/spawn_tracking_quest_objective) are not restored: they
--     only drive per-player visibility and POI delivery, not the credit.
--
-- All statements are idempotent: the DELETE removes exactly the rows the INSERT below adds.
-- ---------------------------------------------------------------------------

UPDATE `gameobject_template` SET `AIName` = 'SmartGameObjectAI'
WHERE `entry` = 204828;

DELETE FROM `smart_scripts` WHERE `entryorguid` = 204828 AND `source_type` = 1 AND `id` BETWEEN 0 AND 2;

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`,
 `event_chance`, `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `target_type`, `comment`) VALUES
(204828, 1, 0, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43921, 0, 0, 7, 'Kurzen Cage - On use - credit Berrin Burnquill (quest 26736 objective 266964)'),
(204828, 1, 1, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43920, 0, 0, 7, 'Kurzen Cage - On use - credit Emerine Junis (quest 26736 objective 266965)'),
(204828, 1, 2, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43919, 0, 0, 7, 'Kurzen Cage - On use - credit Osborn Obnoticus (quest 26736 objective 266966)');
