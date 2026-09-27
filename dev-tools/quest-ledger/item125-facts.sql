-- Item 125 fact table: what the fleet's quest logs actually hold (run against the LIVE
-- `characters` DB, 2026-09-27; reads only).
--
-- The limit is a compile-time constant, not a table: MAX_QUEST_LOG_SIZE = 35
-- (trinitycore/src/server/game/Quests/QuestDef.h:43), enforced by
-- Player::CanAddQuest -> Player::SatisfyQuestLog (Player.cpp:14528 / :15491), which
-- `WorldSession::HandleQuestgiverAcceptQuestOpcode` calls *after* the giver was found
-- and CanTakeQuest passed - so a full log is an in-range refusal, not a reachability one.
--
-- `wanted_now` is "a step of the bot's own faction copy of its current guide names this
-- quest at or after its cursor"; `no_step_at_all` is "no step of that copy names it at
-- all", i.e. neither the step walk nor RewindToUnfinishedQuest (which scans the whole step
-- list at the route's end) can reach it again this pass.
WITH
-- The step list the controller loads (BotGuideMgr::LoadRouteSteps): one entry per row for
-- the bot's faction, indexed exactly as `State::Step` indexes `BotGuideRoute::Steps`
-- (ORDER BY step_order, id; faction = 'Both' OR faction = <the bot's>).
factions(faction) AS (SELECT 'Alliance' UNION ALL SELECT 'Horde'),
numberer AS (
  SELECT s.guide, f.faction, s.quest_id,
         ROW_NUMBER() OVER (PARTITION BY s.guide, f.faction ORDER BY s.step_order, s.id) - 1 AS idx
  FROM bot_guide_step s JOIN factions f ON s.faction IN ('Both', f.faction)
  WHERE s.source = 'zygor' AND s.quest_id IS NOT NULL AND s.quest_id <> 0
),
-- One row per quest: a guide names the same quest in several steps (27201 at indexes 269 and
-- 271), and joining the raw numbering would count its log row once per step.
numbered AS (
  SELECT guide, faction, quest_id, MIN(idx) AS first_idx, MAX(idx) AS last_idx
  FROM numberer GROUP BY guide, faction, quest_id
),
routes AS (
  SELECT r.guid, r.guide_key, r.step, r.giveups,
         CASE WHEN c.race IN (1,3,4,7,11,22,25,29) THEN 'Alliance' ELSE 'Horde' END AS faction
  FROM character_bot_route r JOIN characters c ON c.guid = r.guid
),
-- `giveups` is `quest=head:reason` per entry, ';'-separated (BotMgr.h:83, item 119/122);
-- JSON_TABLE is the cheapest splitter MySQL 8 has.
given_up AS (
  SELECT DISTINCT r.guid, CAST(SUBSTRING_INDEX(jt.entry, '=', 1) AS UNSIGNED) AS quest_id
  FROM routes r,
       JSON_TABLE(CONCAT('["', REPLACE(COALESCE(r.giveups, ''), ';', '","'), '"]'), '$[*]'
                  COLUMNS (entry VARCHAR(64) PATH '$')) jt
  WHERE jt.entry LIKE '%:%' AND SUBSTRING_INDEX(jt.entry, '=', 1) REGEXP '^[0-9]+$'
),
classified AS (
  SELECT l.guid, l.quest, l.status,
         (g.quest_id IS NOT NULL) AS given_up,
         COALESCE(n.last_idx >= r.step, 0) AS wanted_now,
         (n.quest_id IS NULL)     AS no_step_at_all
  FROM character_queststatus l
  JOIN routes r ON r.guid = l.guid
  LEFT JOIN given_up g ON g.guid = l.guid AND g.quest_id = l.quest
  LEFT JOIN numbered n ON n.guide = r.guide_key AND n.faction = r.faction AND n.quest_id = l.quest
)
SELECT 'fleet (29 bots with a route)' AS scope, COUNT(*) AS log_rows,
       SUM(given_up) AS given_up_on_log,
       SUM(NOT given_up AND wanted_now) AS wanted_now,
       SUM(NOT given_up AND NOT wanted_now) AS other,
       SUM(NOT given_up AND no_step_at_all) AS no_step_at_all
FROM classified
UNION ALL
SELECT CONCAT('bot ', c.guid), COUNT(*), SUM(c.given_up), SUM(NOT c.given_up AND c.wanted_now),
       SUM(NOT c.given_up AND NOT c.wanted_now), SUM(NOT c.given_up AND c.no_step_at_all)
FROM classified c
WHERE c.guid IN (SELECT guid FROM classified GROUP BY guid HAVING COUNT(*) >= 35)
GROUP BY c.guid
ORDER BY log_rows DESC, scope;

-- Which of those dead-weight quests the ledger *already* holds an open defect row for - the
-- half that says the fleet's own triage, and not a new question, put them there. 2026-09-27:
-- 20 / 23 / 22 / 20 / 22 of the 35 rows of bots 11 / 22 / 24 / 26 / 31 (race+class cell, fixed=0).
--
--   WITH f(guid) AS (SELECT 11 UNION ALL SELECT 22 UNION ALL SELECT 24 UNION ALL SELECT 26 UNION ALL SELECT 31)
--   SELECT c.guid, COUNT(*) AS log_rows,
--          SUM(EXISTS(SELECT 1 FROM bot_problematic_quests p
--                      WHERE p.quest_id = c.quest AND p.race = ch.race AND p.class = ch.class
--                        AND p.fixed = 0)) AS with_open_ledger_row
--     FROM character_queststatus c JOIN characters ch ON ch.guid = c.guid JOIN f ON f.guid = c.guid
--    GROUP BY c.guid;
