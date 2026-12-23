-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_28_02_world_cape_zulgurub_vision_chain.sql
-- Roadmap item 84: the Cape of Stranglethorn "vision of Zul''Gurub -> 26814 High Priest Venoxis, all handed over at
-- Maywiki (44084) in the Explorers''Gurub: the guide''s Portal", goober 204386)
--     click 26813##204386
-- and the four objectives behind it are credit placeholders and named actors that this
-- world database never spawns:
--   26810  objective 265759  MONSTER 43245 "Zanzil the Outcast"      creature rows: 0
--   26811  objective 254283  MONSTER 43253 "Troll Hole Credit"      creature rows: 0
--   26812  objective 267606  MONSTER 43257 "High Priestess Jeklik"  creature rows: 0
--   26813  objective 265261  MONSTER 43321 "Plunging into ZG Credit" creature rows: 0
--   26814  objective 267293  MONSTER 43323 "High Priest Venoxis"    creature rows: 0
-- none of the five has a `KillCredit1/2` mapping, a summoning spell that is cast anywhere,
-- or a smart/event script, so `Player::KilledMonsterCredit` - credit by *entry*, the only
-- thing a MONSTER objective reacts to - has nothing to deliver it.  `gameobject` had no row
-- for 204386 either, so the two `click` steps the route carries found nothing within their
-- search radius and handed the step back to its hint handling.
-- WHAT THIS FILE DOES.  It spawns the object the guide itself names, at **each point the route''s own *Complete Quest* button, which submits the quest with the
-- **player** as the reward source.  The core implements exactly that
-- (`WorldSession::HandleQuestgiverChooseRewardOpcode`: `Object* object = _player` for a
-- quest with the flag), and the bot controller does too since patch 0181, so these four
-- quests need **no ender relation at all** - which is why this file deliberately adds none:
-- the four `creature_questender` rows an earlier revision staged (26810-26813 -> Maywiki)
-- were both unnecessary and a fabrication the guide contradicts.
-- 26814 is the one quest *without* the flag: it is handed in at Maywiki, whose
-- `creature_questender` row already exists (44084 -> 26814, and 26808/26809).  Its
-- `creature_queststarter` row, however, names only 43323 - an actor this database never
-- spawns - so the quest could never be *accepted* either.  Maywiki is where the whole chain
-- is handed over, so the starter relation is added for him (one row) instead of spawning a
-- Zul''s own steps stand on ---
-- the point 26810's objective step and 26811's own `click 26811##204386` line both resolve to
-- (`61.09,44.06` of the Cape''s objective point and 26813''s objective point (the guide''s own objective point. It is 16-20 yd from 397151 and on another level of the
-- same building: a bot standing on its guide point could not *walk* to that one inside
-- the whole travel budget (`the walk to its target spent the whole 240000 ms travel
-- budget (guide point (-12230, -1450) is 3 yd away); skipping` -> `objective_unreachable`),
-- which no amount of credit logic can fix. One object per point the route stands on.
-- 2. what using it credits (event 64 with filter 1 = `OnGossipHello` only, i.e. exactly
--    `GameObject::Use`, what a client''SmartGameObjectAI''Zanzil''s Portal - On use - credit Zanzil the Outcast (quest 26810 objective 265759)''Zanzil''s Portal - On use - credit Troll Hole Credit (quest 26811 objective 254283)''Zanzil''s Portal - On use - credit High Priestess Jeklik (quest 26812 objective 267606)''Zanzil''s Portal - On use - credit Plunging into ZG Credit (quest 26813 objective 265261)''Zanzil''s Portal - On use - credit High Priest Venoxis (quest 26814 objective 267293)');
-- 3. the one quest of the five without `QUEST_FLAGS_AUTO_COMPLETE` (26814) needs a starter
--    that exists: Maywiki, who hands the whole chain over and is already its ender ---------

DELETE FROM `creature_queststarter` WHERE `id`=44084 AND `quest`=26814;
INSERT INTO `creature_queststarter` (`id`, `quest`) VALUES
(44084, 26814);

DELETE FROM `gameobject` WHERE `guid` IN (397150, 397151, 397152, 397153);
INSERT INTO `gameobject` (`guid`, `id`, `position_x`, `position_y`, `position_z`, `rotation3`, `spawntimesecs`, `animprogress`, `state`, `VerifiedBuild`) VALUES
(397150, 204386, -13682.3, -306.5, 8, 1, 120, 255, 1, 69933),
(397151, 204386, -12219.4, -1466.6, 130.6, 1, 120, 255, 1, 69933),
(397152, 204386, -12025.3, -1704.4, 39.3, 1, 120, 255, 1, 69933),
(397153, 204386, -12230.3, -1450.2, 130.6, 1, 120, 255, 1, 69933);

UPDATE `gameobject_template` SET `AIName`='SmartGameObjectAI' WHERE `entry`=204386;

DELETE FROM `smart_scripts` WHERE `entryorguid`=204386 AND `source_type`=1;
INSERT INTO `smart_scripts` (`entryorguid`, `source_type`, `id`, `link`, `event_type`, `event_param1`, `action_type`, `action_param1`, `target_type`, `comment`) VALUES
(204386, 1, 0, 0, 64, 1, 33, 43245, 7, 'Zanzil\'s Portal - On use - credit Zanzil the Outcast (quest 26810 objective 265759)'),
(204386, 1, 1, 0, 64, 1, 33, 43253, 7, 'Zanzil\'s Portal - On use - credit Troll Hole Credit (quest 26811 objective 254283)'),
(204386, 1, 2, 0, 64, 1, 33, 43257, 7, 'Zanzil\'s Portal - On use - credit High Priestess Jeklik (quest 26812 objective 267606)'),
(204386, 1, 3, 0, 64, 1, 33, 43321, 7, 'Zanzil\'s Portal - On use - credit Plunging into ZG Credit (quest 26813 objective 265261)'),
(204386, 1, 4, 0, 64, 1, 33, 43323, 7, 'Zanzil\'s Portal - On use - credit High Priest Venoxis (quest 26814 objective 267293)');
