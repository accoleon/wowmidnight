-- Fixture B (roadmap item 125): the live shape. The same cursor and position, and live bot 24's
-- log *and* its real give-up blob: none of the 35 quests it holds is one this WPL route pass has
-- given up on (the blob's entries are all off the log), so the give-up sweep of `FreeQuestLogSlot`
-- has nothing to free and the policy of `Bot.Questing.AbandonUnwantedQuests` is what answers.
USE characters;
REPLACE INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 26, guide, 267, 5, '26935=26999:quest_declined;26954=26954:prereq_missing;26999=26999:quest_declined;27000=26999:quest_declined;27001=26999:quest_declined;27002=26999:quest_declined;27017=27017:prereq_missing;27054=27057:prereq_missing;27055=27057:prereq_missing;27057=27057:prereq_missing;27152=27152:prereq_missing;27153=27152:prereq_missing;27154=27152:prereq_missing;27155=27152:prereq_missing;27157=27157:prereq_missing;27162=27162:prereq_missing;27163=27163:prereq_missing;27165=27165:quest_declined;27166=27165:quest_declined;27170=27170:prereq_missing;27171=27170:prereq_missing;27172=27170:prereq_missing;27173=27170:prereq_missing;27174=27170:prereq_missing'
    FROM bot_guide_step WHERE id = 22711;
UPDATE characters SET position_x=957, position_y=-1420, position_z=66.3221, map=0, zone=0, orientation=0 WHERE guid=26;
DELETE FROM character_queststatus WHERE guid=26;
DELETE FROM character_queststatus_objectives WHERE guid=26;
INSERT INTO character_queststatus (guid, quest, status, explored, acceptTime, endTime) VALUES
  (26, 46, 1, 0, UNIX_TIMESTAMP(), 0),
  (26, 52, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 193, 1, 0, UNIX_TIMESTAMP(), 0),
  (26, 194, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26209, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26269, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26344, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26347, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26378, 1, 0, UNIX_TIMESTAMP(), 0),
  (26, 26503, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26506, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26511, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26570, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26571, 1, 0, UNIX_TIMESTAMP(), 0),
  (26, 26616, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26674, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26727, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26729, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26732, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26734, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26735, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26739, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26742, 1, 0, UNIX_TIMESTAMP(), 0),
  (26, 26746, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26760, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26763, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26777, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26781, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 26782, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 27368, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 27372, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 27382, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 27384, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 27432, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 60891, 3, 0, UNIX_TIMESTAMP(), 0);
INSERT INTO character_queststatus_objectives (guid, quest, objective, data) VALUES
  (26, 46, 0, 8),
  (26, 52, 0, 7),
  (26, 52, 1, 5),
  (26, 193, 0, 1),
  (26, 194, 0, 2),
  (26, 26344, 0, 3),
  (26, 26347, 0, 2),
  (26, 26503, 0, 1),
  (26, 26506, 0, 4),
  (26, 26506, 2, 1),
  (26, 26511, 0, 1),
  (26, 26570, 0, 18),
  (26, 26571, 0, 1),
  (26, 26571, 1, 1),
  (26, 26729, 0, 2),
  (26, 26742, 0, 1),
  (26, 26746, 0, 1),
  (26, 26763, 0, 2),
  (26, 26777, 0, 2),
  (26, 27382, 0, 2);
SELECT 'fixture B' AS fixture, COUNT(*) AS log_rows FROM character_queststatus WHERE guid=26;
