-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_40_world_quest_starter_npcflags.sql
-- A creature that *starts* a quest but does not carry `UNIT_NPC_FLAG_QUESTGIVER`
-- cannot be talked to by the core''s route
-- loops on that step for ever (live: quest 25707 The Future of the Rockpool, 23
-- occurrences over ten hours).
--   quest 25707 is started by creature 41402 "Abandoned Bloodwash Crate" (Blasted
--   Lands).  The crate IS the giver: `creature_queststarter (41402, 25707)` exists,
--   the template is faction 35 (friendly) with `npcflag = 1` (gossip) - only the
--   questgiver flag is missing, so the "!" and the interaction a client would use
--   are both off.  No item starts the quest either (`ItemSparse.StartQuestID = 25707`
--   has no rows in this client''Trailbot' step 119 (accept) quest 25707: cannot interact with giver
--    (distance, npc flag or state)` with the giver 5 yd away (so not distance),
-- and after it the same fixture logs `accepted quest 25707`.
-- Idempotent (`npcflag | 2` under a guard).

UPDATE `creature_template` SET `npcflag`=3 WHERE `entry`=41402;
