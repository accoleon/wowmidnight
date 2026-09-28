-- ---------------------------------------------------------------------------
-- The `accept_refused` bucket of the live ledger (2026-09-28), triaged with the
-- item-108 pattern: one verdict and the proving query per row.  Statements match
-- `fixed = 0` and append a `CLASSIFIED (...)` tail; safe to re-apply.
--
-- 25707 The Future of the Rockpool (23 occurrences, the bucket's live pressure):
--   FIXED - see local_sql_fixes/world/2026_09_29_40_world_quest_starter_npcflags.sql.
--   The giver 41402 "Abandoned Bloodwash Crate" had `creature_queststarter (41402, 25707)`
--   but `npcflag = 1` (gossip only), so the core's QUESTGIVER gate refused the
--   interaction; no item starts the quest (`ItemSparse.StartQuestID = 25707` is empty).
--   Slice `nosource`: before, the bot 5 yd away logged "cannot interact with giver
--   (distance, npc flag or state)"; after, "accepted quest 25707 (quest level 27, bot
--   level 27)".
--
-- 40716 The Sixth and 28656 Strange Life Forces: NOT fixable from this data - neither
--   has a `creature_queststarter` or `gameobject_queststarter` row, and the guide's own
--   accept line names no NPC (`accept The Sixth##40716 |goto Dalaran L/10 57.57,45.75`;
--   `accept Strange Life Forces##28656 |goto Winterspring/0 24.4,48.9`), so the giver's
--   identity is in neither the world DB nor the route.
-- ---------------------------------------------------------------------------
--
-- `fixed = 1` is used ONLY where a fix shipped and a retry is wanted (25707: the crate's
-- npcflag).  The two rows that need a giver no data here carries keep `fixed = 0` and get only
-- the decision: an open row holds the give-up/counting state, so the route does not walk back
-- to a quest it cannot accept (a closed row is the retry switch, patch 0130).
USE characters;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (accept_refused 2026-09-28): FIXED - the giver creature 41402 "Abandoned Bloodwash Crate" carried `creature_queststarter (41402, 25707)` but only `npcflag = 1` (gossip), so the core''s UNIT_NPC_FLAG_QUESTGIVER gate refused the interaction and the route looped here. World SQL `2026_09_29_40_world_quest_starter_npcflags.sql` sets `npcflag |= 2`; verified in slice `nosource`: "cannot interact with giver (distance, npc flag or state)" with the giver 5 yd away before, "accepted quest 25707 (quest level 27, bot level 27)" after. No item starts the quest, so the crate is its only source.')
 WHERE quest_id=25707 AND reason='accept_refused' AND fixed=0;

UPDATE bot_problematic_quests SET `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (accept_refused 2026-09-28): not fixable from this data - quest 40716 has no `creature_queststarter` and no `gameobject_queststarter` row, and the guide''s own accept line names no NPC either (`accept The Sixth##40716 |goto Dalaran L/10 57.57,45.75`), so neither the world DB nor the compiled route carries the giver. Needs the giver''s identity (a newer content source or an authored relation).')
 WHERE quest_id=40716 AND reason='accept_refused' AND fixed=0;

UPDATE bot_problematic_quests SET `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (accept_refused 2026-09-28): not fixable from this data - quest 28656 has no `creature_queststarter` and no `gameobject_queststarter` row, and the guide''s accept line names no NPC (`accept Strange Life Forces##28656 |goto Winterspring/0 24.4,48.9`; its turn-in is at 25.21,58.47, i.e. a different NPC). Needs the giver''s identity.')
 WHERE quest_id=28656 AND reason='accept_refused' AND fixed=0;
