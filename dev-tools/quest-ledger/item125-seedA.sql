-- Fixture A (roadmap item 125): the guards. Bot 26 (Jonah, level 18 human warrior) is parked on the
-- Western Plaguelands (15-70) Alliance guide's index 267 = the `accept 27202` step
-- (`bot_guide_step.id = 22711`), standing at its giver Thurman Grant (creature 45165, map 0
-- 955.5/-1419.6/66.3, the world point `ResolveCoordinate` gives the step's zone point).
-- The log is the live full-log bot 24's own occupancy - 35 rows, 32 of them quests no step of *any*
-- Alliance copy of this guide names (leftovers of Duskwood / Northern Stranglethorn / Redridge /
-- Elwynn quests an earlier guide accepted) - with three rows swapped for the guard cases:
--   27160  the sweep's victim: given up for this route, no step of it at/after the cursor, and no
--          quest the route wants depends on it (no quest_template_addon row at all).
--   27201  guard A ("the route still runs one of its steps"): given up, and its `kill`(269) and
--          `turnin`(271) are *ahead* of the cursor.
--   27205  guard C ("a wanted successor is judged by it"): given up, all its steps (262/264) behind
--          the cursor, and 27201's PrevQuestID is 27205 (`SatisfyQuestPreviousQuest`).
USE characters;
REPLACE INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 26, guide, 267, 5, '27160=27160:objective_no_credit;27201=27201:objective_unreachable;27205=27205:no_drop_source'
    FROM bot_guide_step WHERE id = 22711;
UPDATE characters SET position_x=957, position_y=-1420, position_z=66.3221, map=0, zone=0, orientation=0 WHERE guid=26;
DELETE FROM character_queststatus WHERE guid=26;
DELETE FROM character_queststatus_objectives WHERE guid=26;
INSERT INTO character_queststatus (guid, quest, status, explored, acceptTime, endTime) VALUES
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
  (26, 60891, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 27160, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 27201, 3, 0, UNIX_TIMESTAMP(), 0),
  (26, 27205, 3, 0, UNIX_TIMESTAMP(), 0);
INSERT INTO character_queststatus_objectives (guid, quest, objective, data) VALUES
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
-- The give-ups' own ledger rows: `RestoreGivenUpQuests` puts an entry of `giveups` back into
-- `State::GivenUpQuests` only while the ledger holds that head's row *open* for the bot's own
-- race/class (item 119/122's contract), so the three entries above are seeded with the rows they
-- name. `27160`/`objective_no_credit` and `27201`/`objective_unreachable` are the live ledger's own
-- reasons for those quests in other race/class cells; the (race 1, class 1) cells are this fixture's.
INSERT INTO bot_problematic_quests (quest_id, reason, problem_type, race, class, detail, guide_key, step_index, occurrences, `Decision`)
VALUES
  (27160, 'objective_no_credit',      'quest', 1, 1, 'fixture A: the give-up the log slot is freed from', '', 24, 1, 'undecided'),
  (27201, 'objective_unreachable',    'quest', 1, 1, 'fixture A: guard A (its kill/turn-in steps are ahead of the cursor)', '', 249, 1, 'undecided'),
  (27205, 'no_drop_source',           'quest', 1, 1, 'fixture A: guard C (27201 wants it as its PrevQuestID)', '', 262, 1, 'undecided')
ON DUPLICATE KEY UPDATE fixed = 0;

SELECT 'fixture A' AS fixture, COUNT(*) AS log_rows FROM character_queststatus WHERE guid=26;
