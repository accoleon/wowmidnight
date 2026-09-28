-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_28_02_world_cape_zulgurub_vision_chain.sql
--
-- Roadmap item 84: the Cape of Stranglethorn "vision of Zul'Gurub" chain
-- (26809 Backdoor Dealings -> 26810 -> 26811 -> 26812 -> 26813 -> 26814), whose five
-- `prereq_missing` ledger rows are all downstream of one missing piece of world data.
--
-- WHAT THE CHAIN IS.  Quest 26819 (Akiris by the Bundle) -> 26808 (Maywiki) -> 26809 ->
-- 26810 Eliminate the Outcast -> 26811 Through the Troll Hole -> 26812 High Priestess
-- Jeklik -> 26813 Plunging Into Zul'Gurub -> 26814 High Priest Venoxis, all handed over at
-- Maywiki (44084) in the Explorers' League Digsite.  From 26811 on the goal is a *vision*
-- of Zul'Gurub: the guide's own step for 26811 and 26813 is
--
--     click 26811##204386        ("Zanzil's Portal", goober 204386)
--     click 26813##204386
--
-- and the four objectives behind it are credit placeholders and named actors that this
-- world database never spawns:
--
--   26810  objective 265759  MONSTER 43245 "Zanzil the Outcast"      creature rows: 0
--   26811  objective 254283  MONSTER 43253 "Troll Hole Credit"      creature rows: 0
--   26812  objective 267606  MONSTER 43257 "High Priestess Jeklik"  creature rows: 0
--   26813  objective 265261  MONSTER 43321 "Plunging into ZG Credit" creature rows: 0
--   26814  objective 267293  MONSTER 43323 "High Priest Venoxis"    creature rows: 0
--
-- none of the five has a `KillCredit1/2` mapping, a summoning spell that is cast anywhere,
-- or a smart/event script, so `Player::KilledMonsterCredit` - credit by *entry*, the only
-- thing a MONSTER objective reacts to - has nothing to deliver it.  `gameobject` had no row
-- for 204386 either, so the two `click` steps the route carries found nothing within their
-- search radius and handed the step back to its hint handling.
--
-- WHAT THIS FILE DOES.  It spawns the object the guide itself names, at **each point the route's own
-- steps stand on** (four: 26810/26811, 26812, 26813 and 26814 - one per point, because the objective
-- search is a walk and two of the points are 16-20 yd apart on different levels of the same building
-- and are not reachable from each other), and gives it the script the click runs (the quest-26736
-- "Kurzen Cage" shape, patch 0125 / world SQL `2026_09_27_01`): one `OnGossipHello`
-- `CALL_KILLEDMONSTER` per placeholder objective, target = the player who used it.  A bot
-- therefore completes the vision the way the guide describes it - walk to the portal, use
-- it, the vision credits - and never needs the five unspawned actors.
--
-- 26810-26813 carry `QUEST_FLAGS_AUTO_COMPLETE` (65544 / 589824 / 524288 + 65536): their
-- turn-in is the client's own *Complete Quest* button, which submits the quest with the
-- **player** as the reward source.  The core implements exactly that
-- (`WorldSession::HandleQuestgiverChooseRewardOpcode`: `Object* object = _player` for a
-- quest with the flag), and the bot controller does too since patch 0181, so these four
-- quests need **no ender relation at all** - which is why this file deliberately adds none:
-- the four `creature_questender` rows an earlier revision staged (26810-26813 -> Maywiki)
-- were both unnecessary and a fabrication the guide contradicts.
--
-- 26814 is the one quest *without* the flag: it is handed in at Maywiki, whose
-- `creature_questender` row already exists (44084 -> 26814, and 26808/26809).  Its
-- `creature_queststarter` row, however, names only 43323 - an actor this database never
-- spawns - so the quest could never be *accepted* either.  Maywiki is where the whole chain
-- is handed over, so the starter relation is added for him (one row) instead of spawning a
-- Zul'Gurub boss in the Cape overworld; the objective is credited by the portal like the
-- rest of the vision.
--
-- Deliberately **not** here: any `creature` row for 43245 / 43253 / 43257 / 43321 / 43323.
-- A spawn would *disable* the object path (`BotQuestMgr::GetSpawnlessMonsterObjectives` is
-- empty once the entry has a spawn anywhere) and put an untuned boss in the overworld.
--
-- Every statement is idempotent.
-- ---------------------------------------------------------------------------

-- 1. the portal the two `click` steps name, at the points the route's own steps stand on ---

DELETE FROM `gameobject` WHERE `guid` IN (397150, 397151, 397152, 397153);

INSERT INTO `gameobject`
(`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `phaseUseFlags`, `PhaseId`, `PhaseGroup`, `terrainSwapMap`,
 `position_x`, `position_y`, `position_z`, `orientation`, `rotation0`, `rotation1`, `rotation2`, `rotation3`,
 `spawntimesecs`, `animprogress`, `state`, `ScriptName`, `StringId`, `VerifiedBuild`) VALUES
-- the point 26810's objective step and 26811's own `click 26811##204386` line both resolve to
-- (`61.09,44.06` of the Cape's 0,0 map -> -13682.3,-306.5,8.0)
(397150, 204386, 0, 0, 0, 0, 0, 0, 0, -1, -13682.3, -306.5, 8.0, 0, 0, 0, 0, 1, 120, 255, 1, '', NULL, 69933),
-- 26812's objective point and 26813's `click 26813##204386` point are 13-20 yd apart
-- (-12219.4,-1466.6,130.6 is the objective step, -12230.3,-1450.2 the click); the objective
-- step searches 60 yd and the click step 120 yd, so one spawn serves both
(397151, 204386, 0, 0, 0, 0, 0, 0, 0, -1, -12219.4, -1466.6, 130.6, 0, 0, 0, 0, 1, 120, 255, 1, '', NULL, 69933),
-- 26814's objective point (the guide's own coordinate for the last step of the vision)
(397152, 204386, 0, 0, 0, 0, 0, 0, 0, -1, -12025.3, -1704.4, 39.3, 0, 0, 0, 0, 1, 120, 255, 1, '', NULL, 69933),
-- 26813's own objective point. It is 16-20 yd from 397151 and on another level of the
-- same building: a bot standing on its guide point could not *walk* to that one inside
-- the whole travel budget (`the walk to its target spent the whole 240000 ms travel
-- budget (guide point (-12230, -1450) is 3 yd away); skipping` -> `objective_unreachable`),
-- which no amount of credit logic can fix. One object per point the route stands on.
(397153, 204386, 0, 0, 0, 0, 0, 0, 0, -1, -12230.3, -1450.2, 130.6, 0, 0, 0, 0, 1, 120, 255, 1, '', NULL, 69933);

-- 2. what using it credits (event 64 with filter 1 = `OnGossipHello` only, i.e. exactly
--    `GameObject::Use`, what a client's click ends in; target 7 = the player who used it) ---

UPDATE `gameobject_template` SET `AIName` = 'SmartGameObjectAI'
WHERE `entry` = 204386;

DELETE FROM `smart_scripts` WHERE `entryorguid` = 204386 AND `source_type` = 1 AND `id` BETWEEN 0 AND 4;

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`,
 `event_chance`, `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `target_type`, `comment`) VALUES
(204386, 1, 0, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43245, 0, 0, 7, 'Zanzil''s Portal - On use - credit Zanzil the Outcast (quest 26810 objective 265759)'),
(204386, 1, 1, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43253, 0, 0, 7, 'Zanzil''s Portal - On use - credit Troll Hole Credit (quest 26811 objective 254283)'),
(204386, 1, 2, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43257, 0, 0, 7, 'Zanzil''s Portal - On use - credit High Priestess Jeklik (quest 26812 objective 267606)'),
(204386, 1, 3, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43321, 0, 0, 7, 'Zanzil''s Portal - On use - credit Plunging into ZG Credit (quest 26813 objective 265261)'),
(204386, 1, 4, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43323, 0, 0, 7, 'Zanzil''s Portal - On use - credit High Priest Venoxis (quest 26814 objective 267293)');

-- 3. the one quest of the five without `QUEST_FLAGS_AUTO_COMPLETE` (26814) needs a starter
--    that exists: Maywiki, who hands the whole chain over and is already its ender ---------

DELETE FROM `creature_queststarter` WHERE `id` = 44084 AND `quest` = 26814;

INSERT INTO `creature_queststarter` (`id`, `quest`) VALUES
(44084, 26814);
