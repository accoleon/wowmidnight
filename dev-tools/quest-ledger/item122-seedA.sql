-- Fixture A (roadmap item 122 defect 1): quest 6391's accept step (Dun Morogh guide,
-- route index 178) for Levelbot (guid 9, race 1 class 1), plus the *second* gate that
-- the live 583 rows show: a dependent quest the core wants rewarded (6392 gets
-- NextQuestID = 6391, so 6391's DependentPreviousQuests = [6387, 6392] and the core
-- refuses 6391) while the row's prerequisite 6387 is exempt (Dwarf|Gnome|race-12 only).
USE world;
UPDATE quest_template_addon SET NextQuestID = 6391 WHERE ID = 6392;
USE characters;
REPLACE INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 9, guide, 178, 5, NULL FROM bot_guide_step WHERE id = 19980;
UPDATE characters SET position_x=-5664.08, position_y=-497.684, position_z=397.424, map=0, zone=1, orientation=0 WHERE guid=9;
DELETE FROM character_queststatus WHERE guid=9 AND quest IN (6387,6391,6388,6392);
DELETE FROM character_queststatus_rewarded WHERE guid=9 AND quest IN (6387,6391,6388,6392);
DELETE FROM bot_problematic_quests WHERE quest_id IN (6387,6388,6391,6392) AND reason IN ('quest_declined','accept_refused','accept_unreached','not_takeable','no_starter');
UPDATE bot_problematic_quests SET fixed=0, Decision='undecided', proof=NULL,
       occurrences=2, last_seen='2026-09-25 19:49:57'
 WHERE quest_id=6391 AND reason='prereq_missing' AND race=1 AND `class`=1;
SELECT (@seed := 'fixture A') k, r.guide_key, r.step, r.goal FROM character_bot_route r WHERE r.guid=9;
SELECT quest_id, reason, occurrences, fixed, Decision, (proof IS NULL) proof_null FROM bot_problematic_quests WHERE quest_id IN (6388,6391);
