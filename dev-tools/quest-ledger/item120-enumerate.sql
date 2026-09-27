-- ---------------------------------------------------------------------------
-- Roadmap item 120: the enumeration behind
-- local_sql_fixes/world/2026_09_27_04_world_creature_questitem_only_loot_rows.sql
-- and dev-tools/quest-ledger/item120-family.tsv
--
-- Run against a world DB (the slice stack's copy of the live one; the live DB
-- was only ever *read*). It answers the one question the item is about: which
-- items does the client's own per-creature QuestItem list name, which of those
-- can the core never hand out (they are in no loot table at all), and which
-- quests need them.
--
-- "No loot table" here means every table the core can hand an item out of, at
-- ItemType = 0, with reference_loot_template followed to every reachable level
-- (the loot templates nest through ItemType = 1 rows):
--   creature_loot_template, gameobject_loot_template, item_loot_template,
--   spell_loot_template, skinning_loot_template, pickpocketing_loot_template,
--   prospecting_loot_template, milling_loot_template, disenchant_loot_template,
--   fishing_loot_template, mail_loot_template, reference_loot_template
--   (reachable only), npc_vendor, gameobject_questitem.
-- Deliberately NOT treated as a source, because the defect is that the item has
-- one and it is missing/no loot row exists: quest_template.StartItem with
-- ProvidedItemCount (the quest hands it over - that *is* handled, see the
-- `provided` column of the table below) and the client's own
-- SpellEffect.EffectItemType list (a spell creates it - also handled).
-- ---------------------------------------------------------------------------

SET SESSION group_concat_max_len = 10000000;

WITH RECURSIVE
-- reference_loot_template entries reachable from a real loot holder
refs AS (
  SELECT DISTINCT Item AS RLTE FROM creature_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM gameobject_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM item_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM spell_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM skinning_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM pickpocketing_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM prospecting_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM milling_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM disenchant_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM fishing_loot_template WHERE ItemType = 1
  UNION SELECT DISTINCT Item FROM mail_loot_template WHERE ItemType = 1
),
rlt(Entry) AS (
  SELECT RLTE FROM refs
  UNION
  SELECT r.Item FROM rlt JOIN reference_loot_template r ON r.Entry = rlt.Entry WHERE r.ItemType = 1
),
-- every item the core can actually hand out
src AS (
  SELECT Item FROM creature_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM gameobject_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM item_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM spell_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM skinning_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM pickpocketing_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM prospecting_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM milling_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM disenchant_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM fishing_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM mail_loot_template WHERE ItemType = 0
  UNION SELECT Item FROM npc_vendor
  UNION SELECT ItemId FROM gameobject_questitem
  UNION SELECT r.Item FROM rlt JOIN reference_loot_template r ON r.Entry = rlt.Entry WHERE r.ItemType = 0
),
cqi AS (SELECT DISTINCT ItemId FROM creature_questitem),
nosrc AS (SELECT ItemId FROM cqi WHERE ItemId NOT IN (SELECT Item FROM src))
SELECT cqi_rows.ItemId       AS item_id,
       nosrc.ItemId,
       qo.QuestID,
       qo.Amount,
       (SELECT GROUP_CONCAT(DISTINCT cq.CreatureEntry ORDER BY cq.CreatureEntry)
          FROM creature_questitem cq WHERE cq.ItemId = nosrc.ItemId) AS carriers
FROM nosrc
JOIN quest_objectives qo ON qo.Type = 1 AND qo.ObjectID = nosrc.ItemId
ORDER BY nosrc.ItemId, qo.QuestID;

-- Counts at the time of writing (2026-09-27, world DB):
--   creature_questitem:           171005 rows / 4588 distinct items
--   family (the SELECT above):     2476 (item, quest) pairs / 2183 items / 2060 quests
--   of those, item has a carrier with ctd.LootID <> 0 (shape A, fixable by one
--     creature_loot_template row): 184 pairs   -> 178 after removing the
--     spell-created / quest-provided items and item 192493 (see the SQL header)
--   item is created by a client spell:  67 pairs
--   quest provides the item at accept:  13 pairs
--   every carrier has ctd.LootID = 0: 2218 pairs
--
-- Supporting query: which carrier of an item has a loot table at all, and which
-- loot id a row would have to use (creature_loot_template.Entry is the
-- *LootID*, not the creature entry, and a shared LootID serves every creature
-- pointing at it):
--
--   SELECT cq.ItemId, cq.CreatureEntry, MAX(COALESCE(ctd.LootID, 0)) AS LootID
--   FROM creature_questitem cq
--   LEFT JOIN creature_template_difficulty ctd
--          ON ctd.Entry = cq.CreatureEntry AND ctd.DifficultyID = cq.DifficultyID
--   GROUP BY cq.ItemId, cq.CreatureEntry;
