-- ---------------------------------------------------------------------------
-- Fixture for the `prereq_missing` head triage of 2026-09-28 (slice `prereqheads2`,
-- roadmap item 126): four bots parked on four chain heads, so the same fixture can
-- be run twice - once against the live world data (the before arm, which shows the
-- failure the live ledger rows record) and once with
-- `local_sql_fixes/world/2026_09_29_30_world_prereq_head_chain_givers.sql` applied
-- (the after arm, which shows the head reached, completed, and its successor
-- accepted).
--
-- The four bots are the pool's own first four (guid order; `Bot.AutoLogin.Min = 4`):
--   9  Levelbot  1/1 (human warrior, 34)  head 25395 "The Stolen Keg"      (Wetlands, map 0 zone 11)
--   6  Trailbot  1/1 (human warrior, 27)  head 25815 "The Third Fleet"     (Wetlands, map 0 zone 11)
--   7  Furybot   1/1 (human warrior, 31)  head 25638 "A Desperate Plea" (Kelp'thar Forest, map 0 zone 4815)
--   10 Everard   1/8 (human mage,    35)  head 25884 "Come Hell or High Water" (Kelp'thar Forest, map 0 zone 4815)
--
-- What is seeded, exactly:
--   * `character_bot_route`: guide_key copied from the guide's own row (never typed),
--     `step` = the route index of the `talk` leg just before the head's own `accept`
--     row - the index the route builder gives it (`ORDER BY step_order, id`,
--     faction = the bot's own; the engine's index is `ROW_NUMBER() - 1`, which is
--     what `bot_guide_step.id` order gives; the first cursor tried (a `step` read
--     from a WHERE-filtered window function) landed one guide block early and was
--     visible in the log as `skipped 1 already-satisfied step(s)`, so the indices
--     below are the unfiltered ones):
--       21167 talk 41075 -> 1 ... 21166 accept 26137 -> 1
--       21252 talk 1239  -> 87,  21253 accept 25815 -> 88
--       21311 talk 41435 -> 146, 21312 accept 25854 -> 147
--       39702 talk 41344? n/a; 39703 accept 25884 -> 201 (Vashj'ir, 874 Alliance rows)
--     `goal` = 5 (`BotGoal::Questing`), `giveups` NULL.
--   * `characters`: map/position/orientation/zone only - the bot is parked on the
--     giver it has to talk to (or, for 25395, on the `accept 26137` giver, because
--     that breadcrumb of the same route is 25395's own exclusive-group prerequisite
--     and the route does it at index 1-4 anyway).
--   * `character_queststatus` / `_objectives` / `_rewarded`: **cleared** for the four
--     bots. No quest state is injected anywhere: every head is accepted, worked and
--     turned in by the controller in the run itself.
--   * `bot_problematic_quests`: the cloned ledger's rows for the four chains are
--     deleted, so `RestoreGivenUpQuests` cannot pre-load the head as given up. The
--     give-up rows the *before* arm then writes are its own.
-- ---------------------------------------------------------------------------
USE characters;

DELETE FROM character_bot_route WHERE guid IN (6, 7, 9, 10);

-- head 25395: the route's first block is `accept 26137` (a breadcrumb 25395's
-- exclusive group accepts) - start the bot there, not at 25395's own accept, so no
-- quest state has to be injected for 25395's prerequisite.
INSERT INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 9, guide, 1, 5, NULL FROM bot_guide_step WHERE id = 21166;
-- head 25815 (its own `PrevQuestID` is NULL, and no quest points `NextQuestID` at it)
INSERT INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 6, guide, 87, 5, NULL FROM bot_guide_step WHERE id = 21252;
-- head 25638: the guide's own block is `click 203128` (index 147) then `accept 25638`
-- (148); the gameobject is the quest's declared starter and had no spawn.
INSERT INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 7, guide, 147, 5, NULL FROM bot_guide_step WHERE id = 39649;
-- head 25884 (its own `PrevQuestID` is NULL, no dependent previous quest)
INSERT INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 10, guide, 201, 5, NULL FROM bot_guide_step WHERE id = 39703;

-- Parked positions: 1343 Mountaineer Stormpike (-4817.9,-2695.6,326.7 = 26137's own
-- POI blob 32), 25815's POI blob -1 (-3796,-837,1), 41435 Fradd Swiftgear's own spawn
-- (-2861,-1498.9,11.1 = 25854's POI blob -1), and the world point `ResolveCoordinate`
-- gives 25884's accept step (Kelp'thar Forest/0 64.21,59.91 -> -5138.3,3271.6, ~-118
-- from the spawns standing on it).
UPDATE characters SET map = 0, zone = 11,   position_x = -4817.9, position_y = -2695.6, position_z = 326.7, orientation = 0 WHERE guid = 9;
UPDATE characters SET map = 0, zone = 11,   position_x = -3795,   position_y = -840,    position_z = 1,     orientation = 0 WHERE guid = 6;
UPDATE characters SET map = 0, zone = 4815, position_x = -4581.1, position_y = 3489.9,  position_z = -99,   orientation = 0 WHERE guid = 7;
UPDATE characters SET map = 0, zone = 4815, position_x = -5138.3, position_y = 3271.6,  position_z = -118,  orientation = 0 WHERE guid = 10;

DELETE FROM character_queststatus            WHERE guid IN (6, 7, 9, 10);
DELETE FROM character_queststatus_objectives WHERE guid IN (6, 7, 9, 10);
DELETE FROM character_queststatus_rewarded   WHERE guid IN (6, 7, 9, 10);

DELETE FROM bot_problematic_quests
 WHERE quest_id IN (26137, 25395, 25770,          -- Levelbot
                    25815, 25816, 25817, 25818, 25819,  -- Trailbot
                    25638, 25794,                 -- Furybot
                    25884, 27708, 25471, 25334);  -- Everard

SELECT 'fixture' AS what, r.guid, c.name, r.guide_key, r.step, r.goal
FROM character_bot_route r JOIN characters c ON c.guid = r.guid
WHERE r.guid IN (6, 7, 9, 10) ORDER BY r.guid;
