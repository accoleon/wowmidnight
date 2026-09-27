-- Item 125 fixture teardown: the stack is thrown away, but leave bot 26 as it was found.
USE characters;
DELETE FROM character_bot_route WHERE guid=26;
DELETE FROM character_queststatus WHERE guid=26;
DELETE FROM character_queststatus_objectives WHERE guid=26;
DELETE FROM bot_problematic_quests WHERE reason='quest_log_full';
DELETE FROM bot_problematic_quests WHERE quest_id IN (27160,27201,27205) AND race=1 AND `class`=1;
