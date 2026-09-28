-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_40_world_quest_starter_npcflags.sql
--
-- A creature that *starts* a quest but does not carry `UNIT_NPC_FLAG_QUESTGIVER`
-- cannot be talked to by the core's own gate: `Player::GetNPCIfCanInteractWith(...,
-- UNIT_NPC_FLAG_QUESTGIVER, ...)` refuses, so the accept fails with the generic
-- "cannot interact with giver (distance, npc flag or state)" - and the bot's route
-- loops on that step for ever (live: quest 25707 The Future of the Rockpool, 23
-- occurrences over ten hours).
--
--   quest 25707 is started by creature 41402 "Abandoned Bloodwash Crate" (Blasted
--   Lands).  The crate IS the giver: `creature_queststarter (41402, 25707)` exists,
--   the template is faction 35 (friendly) with `npcflag = 1` (gossip) - only the
--   questgiver flag is missing, so the "!" and the interaction a client would use
--   are both off.  No item starts the quest either (`ItemSparse.StartQuestID = 25707`
--   has no rows in this client's data), so the crate is the only intended source.
--   This is the same repair patch 0081 shipped for the homeless NPCs (there the
--   missing flag was `npcflag |= 1`, here `|= 2`).
--
-- NOT fixed here, deliberately: exactly the same shape occurs 217 times in this
-- world database (`creature_queststarter` joined to a template without the flag),
-- but it is **not** one defect.  The bulk of it is ordinary creatures whose starter
-- row encodes "this creature drops the item that starts the quest" - `682
-- Stranglethorn Tiger` (18 spawns), `684 Shadowmaw Panther` (13), `687 Jungle
-- Stalker` (52), `9999 Ringo` - and giving those the questgiver flag would grow a
-- quest-giver "!" and an empty gossip menu on a plain mob.  The flag is repaired
-- per entry, for the creature the relation actually means ("use me"), after the
-- accept was reproduced failing on it in a slice.  41402 is the one a live ledger
-- row blames; the rest stay until a row blames them too.
--
-- Verified in slice `nosource` (2026-09-28): before the fix
--   `Bot 'Trailbot' step 119 (accept) quest 25707: cannot interact with giver
--    (distance, npc flag or state)` with the giver 5 yd away (so not distance),
-- and after it the same fixture logs `accepted quest 25707`.
--
-- Idempotent (`npcflag | 2` under a guard).
-- ---------------------------------------------------------------------------

UPDATE `creature_template`
   SET `npcflag` = `npcflag` | 2
 WHERE `entry` = 41402
   AND (`npcflag` & 2) = 0;
