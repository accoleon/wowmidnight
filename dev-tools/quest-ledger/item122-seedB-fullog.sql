-- Fixture B2: the in-range refusal (`accept_refused`). The bot holds 25 quests, so
-- `Player::SatisfyQuestLog` refuses the accept *after* the giver was found in range -
-- the handler's silent `return` that used to leave no trace.
USE characters;
REPLACE INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 9, guide, 18, 5, NULL FROM bot_guide_step WHERE id = 41603;
UPDATE characters SET position_x=-4944.65, position_y=-6709.21, position_z=14.2848, map=0, zone=4922, orientation=0 WHERE guid=9;
DELETE FROM character_queststatus WHERE guid=9;
DELETE FROM character_queststatus_rewarded WHERE guid=9;
DELETE FROM bot_problematic_quests WHERE quest_id=28597;
INSERT INTO character_queststatus (guid, quest, status, explored, acceptTime, endTime)
  SELECT 9, ID, 3, 0, UNIX_TIMESTAMP(), 0 FROM world.quest_template WHERE ID BETWEEN 26000 AND 26060 LIMIT 35;
SELECT 'fixture B2' k, COUNT(*) log_rows FROM character_queststatus WHERE guid=9;
