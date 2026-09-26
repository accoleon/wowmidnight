-- ---------------------------------------------------------------------------
-- Quest 26209 "Murder Was The Case That They Gave Me" (Westfall) -- roadmap item 46.
--
-- The quest's four objectives are QUEST_OBJECTIVE_MONSTER rows whose ObjectID is
-- a *credit placeholder*, not a kill target [L]:
--
--   world.quest_objectives:
--     26209 type 0 -> 42414 "Clue #1 obtained" ... 42417 "Clue #4 obtained"
--   world.creature_template: 42414-42417 exist as "Furlbrow Murder Info 001-004"
--   world.creature:          SELECT ... WHERE id BETWEEN 42414 AND 42417 -> 0 rows
--
-- The clue is obtained by *talking* to the homeless NPCs around the Jansen Stead
-- and paying the gossip option - which is exactly what the guide the bots compile
-- their route from says to do [G]:
--
--   ZygorGuidesViewer/Guides-Retail/Leveling/ZygorLevelingAllianceCATA.lua:1172-1175
--     step
--     Talk to NPC's around this area
--     '|clicknpc West Plains Drifter##42391, Transient##42383, Homeless Stormwind Citizen##42384, Homeless Stormwind Citizen##42386
--     Select _"Maybe a couple copper will loosen your tongue. Now tell me, did you see who killed the Furlbrows?"_ |gossip 38008
--     Obtain Clue #1 |q 26209/1 |goto Westfall/0 59.0,18.2
--
--   the same "clicknpc / Select / Obtain Clue #N" block repeats for Clue #2/3/4
--   (:1176-1191), and :1355 "The Homeless include Homeless Stormwind Citizens,
--   West Plains Drifters, and Transients." The Wowhead page for the quest lists the
--   four objectives the same way ("Clue #N obtained", npc 42414-42417).
--
-- What is missing in this data -- all measured on the live DB [L]:
--
--   * creature_template.npcflag = 0 for the four homeless entries. A client can
--     therefore never open the gossip window at all: both
--     WorldSession::HandleGossipHelloOpcode and HandleGossipSelectOptionOpcode go
--     through Player::GetNPCIfCanInteractWith(guid, UNIT_NPC_FLAG_GOSSIP, ...)
--     (NPCHandler.cpp:160/193), which returns nullptr without the flag.
--   * no smart_scripts row credits anything on the option select, so paying the
--     copper did nothing (the ledger's `objective_no_credit` rows for 26209).
--
-- What already exists and is *not* touched here [L]:
--
--   * gossip_menu 11635 (TextID 16250) and its two options, already bound to
--     42383/42384/42386/42391 through creature_template_gossip:
--       GossipOptionID 38009, OptionID 0, BoxMoney 0   - "Did you see who killed the Furlbrows?"
--       GossipOptionID 38008, OptionID 1, BoxMoney 2   - "Maybe a couple copper will loosen your tongue..."
--     The guide's own `|gossip 38008` names the priced one. BoxMoney is copper
--     and the core takes it itself: Player::OnGossipSelect ends with
--     ModifyMoney(-cost) (Player.cpp:14256).
--   * 42400 (the second "West Plains Drifter" template, 14 spawns) is left alone:
--     the guide does not name it, it has no creature_template_gossip row, and the
--     four entries above are the ones the guide tells the player to click.
--
-- The credit is a *chance per attempt* (the quest's own notes: "bribing may not
-- always work either"), and one successful bribe grants one clue. SmartAI
-- expresses both, so no C++ is involved:
--
--   * SMART_EVENT_GOSSIP_SELECT (62) with event_param1 = menu 11635 and
--     event_param2 = the option's OrderIndex (1 = the 2-copper bribe). The handler
--     passes packet.GossipID as the menu and GossipMenuItem::OrderIndex as the
--     action (NPCHandler.cpp:236), which is what SmartScript.cpp:3579 compares.
--   * SMART_ACTION_CALL_KILLEDMONSTER (33) is the core's "credit the player with a
--     creature kill for quest objectives" action: for a target other than NONE/SELF
--     it calls Player::KilledMonsterCredit(entry) (SmartScript.cpp:926-936), and a
--     MONSTER objective goes straight to
--     Player::UpdateQuestObjectiveProgress(QUEST_OBJECTIVE_MONSTER, entry, 1, guid)
--     (Player.cpp:16779) - credit by *entry*, so the placeholder needs no spawn.
--     The empty victim guid only matters for a quest flagged
--     QUEST_FLAGS_EX_NO_CREDIT_FOR_PROXY (Player.cpp:16791); quest 26209 has
--     FlagsEx = 0.
--   * SMART_TARGET_ACTION_INVOKER (7) is the player who selected the option
--     (SmartScript.cpp:2851).
--   * exactly one clue per successful bribe: the random phase is rolled first
--     (SMART_ACTION_RANDOM_PHASE_RANGE 1..5, SmartScript.cpp:915) and the four
--     credit lines are gated on event_phase_mask 1/2/4/8 for phases 1/2/3/4
--     (IsInPhase: mask bit = phase - 1, SmartScript.cpp:4364). Phase 5 matches no
--     line, so that bribe buys nothing and the player bribes again - the retry the
--     quest is about.
--
-- All statements are idempotent: the DELETE removes exactly the rows the INSERT
-- below adds.
-- ---------------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- 1) The four homeless NPCs can be gossiped with and run SmartAI.
--    UNIT_NPC_FLAG_GOSSIP = 1. AIName must be 'SmartAI' or SmartAIMgr skips the
--    smart_scripts rows below (SmartScriptMgr.cpp:113).
-- ---------------------------------------------------------------------------

UPDATE `creature_template` SET `npcflag` = `npcflag` | 1, `ainame` = 'SmartAI'
WHERE `entry` IN (42383, 42384, 42386, 42391);

-- ---------------------------------------------------------------------------
-- 2) The bribe: option OrderIndex 1 of menu 11635 credits one of the four
--    "Clue #N obtained" objectives. One set of five lines per homeless entry.
-- ---------------------------------------------------------------------------

DELETE FROM `smart_scripts`
WHERE `entryorguid` IN (42383, 42384, 42386, 42391) AND `source_type` = 0 AND `id` BETWEEN 0 AND 4;

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`,
 `event_chance`, `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `target_type`, `comment`) VALUES
-- 42383 Transient
(42383, 0, 0, 0, '', 62, 0, 100, 0, 11635, 1, 0, 0, 0, 31,  1,    5, 0, 0, 'Transient - On gossip select option 1 of menu 11635 - roll which clue this bribe buys (phase 1-4 = clue, 5 = refused)'),
(42383, 0, 1, 0, '', 62, 1, 100, 0, 11635, 1, 0, 0, 0, 33, 42414, 0, 0, 7, 'Transient - On gossip select option 1 of menu 11635 - credit Clue #1 (quest 26209 objective 42414)'),
(42383, 0, 2, 0, '', 62, 2, 100, 0, 11635, 1, 0, 0, 0, 33, 42415, 0, 0, 7, 'Transient - On gossip select option 1 of menu 11635 - credit Clue #2 (quest 26209 objective 42415)'),
(42383, 0, 3, 0, '', 62, 4, 100, 0, 11635, 1, 0, 0, 0, 33, 42416, 0, 0, 7, 'Transient - On gossip select option 1 of menu 11635 - credit Clue #3 (quest 26209 objective 42416)'),
(42383, 0, 4, 0, '', 62, 8, 100, 0, 11635, 1, 0, 0, 0, 33, 42417, 0, 0, 7, 'Transient - On gossip select option 1 of menu 11635 - credit Clue #4 (quest 26209 objective 42417)'),
-- 42384 Homeless Stormwind Citizen
(42384, 0, 0, 0, '', 62, 0, 100, 0, 11635, 1, 0, 0, 0, 31,  1,    5, 0, 0, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - roll which clue this bribe buys (phase 1-4 = clue, 5 = refused)'),
(42384, 0, 1, 0, '', 62, 1, 100, 0, 11635, 1, 0, 0, 0, 33, 42414, 0, 0, 7, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - credit Clue #1 (quest 26209 objective 42414)'),
(42384, 0, 2, 0, '', 62, 2, 100, 0, 11635, 1, 0, 0, 0, 33, 42415, 0, 0, 7, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - credit Clue #2 (quest 26209 objective 42415)'),
(42384, 0, 3, 0, '', 62, 4, 100, 0, 11635, 1, 0, 0, 0, 33, 42416, 0, 0, 7, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - credit Clue #3 (quest 26209 objective 42416)'),
(42384, 0, 4, 0, '', 62, 8, 100, 0, 11635, 1, 0, 0, 0, 33, 42417, 0, 0, 7, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - credit Clue #4 (quest 26209 objective 42417)'),
-- 42386 Homeless Stormwind Citizen
(42386, 0, 0, 0, '', 62, 0, 100, 0, 11635, 1, 0, 0, 0, 31,  1,    5, 0, 0, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - roll which clue this bribe buys (phase 1-4 = clue, 5 = refused)'),
(42386, 0, 1, 0, '', 62, 1, 100, 0, 11635, 1, 0, 0, 0, 33, 42414, 0, 0, 7, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - credit Clue #1 (quest 26209 objective 42414)'),
(42386, 0, 2, 0, '', 62, 2, 100, 0, 11635, 1, 0, 0, 0, 33, 42415, 0, 0, 7, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - credit Clue #2 (quest 26209 objective 42415)'),
(42386, 0, 3, 0, '', 62, 4, 100, 0, 11635, 1, 0, 0, 0, 33, 42416, 0, 0, 7, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - credit Clue #3 (quest 26209 objective 42416)'),
(42386, 0, 4, 0, '', 62, 8, 100, 0, 11635, 1, 0, 0, 0, 33, 42417, 0, 0, 7, 'Homeless Stormwind Citizen - On gossip select option 1 of menu 11635 - credit Clue #4 (quest 26209 objective 42417)'),
-- 42391 West Plains Drifter
(42391, 0, 0, 0, '', 62, 0, 100, 0, 11635, 1, 0, 0, 0, 31,  1,    5, 0, 0, 'West Plains Drifter - On gossip select option 1 of menu 11635 - roll which clue this bribe buys (phase 1-4 = clue, 5 = refused)'),
(42391, 0, 1, 0, '', 62, 1, 100, 0, 11635, 1, 0, 0, 0, 33, 42414, 0, 0, 7, 'West Plains Drifter - On gossip select option 1 of menu 11635 - credit Clue #1 (quest 26209 objective 42414)'),
(42391, 0, 2, 0, '', 62, 2, 100, 0, 11635, 1, 0, 0, 0, 33, 42415, 0, 0, 7, 'West Plains Drifter - On gossip select option 1 of menu 11635 - credit Clue #2 (quest 26209 objective 42415)'),
(42391, 0, 3, 0, '', 62, 4, 100, 0, 11635, 1, 0, 0, 0, 33, 42416, 0, 0, 7, 'West Plains Drifter - On gossip select option 1 of menu 11635 - credit Clue #3 (quest 26209 objective 42416)'),
(42391, 0, 4, 0, '', 62, 8, 100, 0, 11635, 1, 0, 0, 0, 33, 42417, 0, 0, 7, 'West Plains Drifter - On gossip select option 1 of menu 11635 - credit Clue #4 (quest 26209 objective 42417)');

-- What is deliberately *not* here:
--   * no spawn for 42414-42417. They are credit placeholders (the four "info"
--     creatures); the objective is credited by entry, which is why the spawns are
--     not needed and inventing coordinates for them would only create four
--     killable-but-meaningless NPCs.
--   * no credit on option 38009 (the free "Did you see who killed the Furlbrows?").
--     Retail's free branch is the one that mostly turns the hobo hostile; the guide
--     (and therefore the bots) uses the priced option, which the quest is
--     completable through.
