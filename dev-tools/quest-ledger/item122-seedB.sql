-- Fixture B (roadmap item 122 defect 2): quest 28597's accept step (Twilight Highlands
-- guide, route index 18) for Levelbot, parked in Eastern Plaguelands ~6 800 yd from the
-- giver (the live fleet's own situation: the route resumed at the step while the bot
-- stood 7 680 yd away), with no bot ever having accepted 28597.
USE characters;
REPLACE INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 9, guide, 18, 5, NULL FROM bot_guide_step WHERE id = 41603;
UPDATE characters SET position_x=1400.0, position_y=-4400.0, position_z=80.0, map=0, zone=23, orientation=0 WHERE guid=9;
DELETE FROM character_queststatus WHERE guid=9 AND quest=28597;
DELETE FROM character_queststatus_rewarded WHERE guid=9 AND quest=28597;
DELETE FROM bot_problematic_quests WHERE quest_id=28597;
SELECT 'fixture B' k, r.guide_key, r.step FROM character_bot_route r WHERE r.guid=9;
SELECT COUNT(*) rows_for_28597 FROM bot_problematic_quests WHERE quest_id=28597;
