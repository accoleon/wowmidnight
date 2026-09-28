-- ---------------------------------------------------------------------------
-- objcredit2 slice fixtures (2026-09-28): three bots parked on the objective
-- `objective_no_credit` rows this task works, so the failure and then the fix can
-- be observed verbatim. Same shape as dev-tools/quest-ledger/item122-seedA.sql.
--
--   Levelbot (guid 9,  Human warrior 34) -> Badlands guide, accept of 27693 "The Warden's Game"
--   Furybot  (guid 7,  Human warrior 31) -> Burning Steppes guide, accept of 28202 "A Perfect Costume"
--   Trailbot (guid 6,  Human warrior 27) -> Swamp of Sorrows guide, accept of 27795 "Tides of Darkness"
--                                           (the block also carries 27843 / 27845 / 27849)
--
-- Route indices are `(step_order, id)` positions inside the faction-filtered guide
-- (character_bot_route.step), verified against the item-122 fixture's own 178 for
-- bot_guide_step id 19980.
--
-- Apply *after* logging the bot out (its logout flushes its own cursor over this
-- row) and *before* logging it back in.
-- ---------------------------------------------------------------------------
USE characters;

-- Levelbot: Badlands, accept step of quest 27693 (bot_guide_step id 22851 -> index 123),
-- parked on the Stone Slab the guide's objective step names.
REPLACE INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 9, guide, 123, 5, NULL FROM bot_guide_step WHERE id = 22851;
UPDATE characters SET position_x = -6964.6, position_y = -3445.2, position_z = 200.6,
       map = 0, zone = 3, orientation = 0 WHERE guid = 9;
DELETE FROM character_queststatus WHERE guid = 9 AND quest = 27693;
DELETE FROM character_queststatus_rewarded WHERE guid = 9 AND quest = 27693;

-- Furybot: Burning Steppes, accept step of quest 28202 (bot_guide_step id 23286 -> index 69),
-- parked on Thelaron Direneedle at the camp the guide's objectives sit in.
REPLACE INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 7, guide, 69, 5, NULL FROM bot_guide_step WHERE id = 23286;
UPDATE characters SET position_x = -7958.64, position_y = -1897.23, position_z = 132.058,
       map = 0, zone = 46, orientation = 0 WHERE guid = 7;
DELETE FROM character_queststatus WHERE guid = 7 AND quest = 28202;
DELETE FROM character_queststatus_rewarded WHERE guid = 7 AND quest = 28202;

-- Trailbot: Swamp of Sorrows, accept step of quest 27795 (bot_guide_step id 24244 -> index 155),
-- parked on Joanna Blueheart; the block that follows carries the whole Marshtide group.
REPLACE INTO character_bot_route (guid, guide_key, step, goal, giveups)
  SELECT 6, guide, 155, 5, NULL FROM bot_guide_step WHERE id = 24244;
UPDATE characters SET position_x = -10140.5, position_y = -3791.99, position_z = 17.4134,
       map = 0, zone = 8, orientation = 0 WHERE guid = 6;
DELETE FROM character_queststatus WHERE guid = 6 AND quest IN (27795, 27843, 27845, 27849);
DELETE FROM character_queststatus_rewarded WHERE guid = 6 AND quest IN (27795, 27843, 27845, 27849);

SELECT r.guid, r.step, r.goal, (r.giveups IS NULL) AS giveups_null, LEFT(r.guide_key, 58) AS guide
  FROM character_bot_route r WHERE r.guid IN (6, 7, 9);
SELECT guid, name, level, zone, ROUND(position_x, 1) x, ROUND(position_y, 1) y
  FROM characters WHERE guid IN (6, 7, 9);
