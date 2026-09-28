-- ---------------------------------------------------------------------------
-- Roadmap item (slice `nostarter2`, 2026-09-28): the ledger closure for the live
-- `no_starter` bucket after item 105's closure - 9 open rows / 7 quests, all
-- triaged against the world DB, the compiled guide and the client's own data.
--
-- The world-data half is
--   local_sql_fixes/world/2026_09_29_10_world_no_starter_quest_sources.sql
--   APPLIED TO THE SLICE WORLD DB (and re-applied on a slice worldserver
--   restart); the parent integrates and applies it to the live DB, so this file
--   is written, not applied, exactly like the other item closures.
--
-- Verified in slice `nostarter2` with the fixture bot Levelbot (guid 9, race 1
-- class 1, level 34, the same race/class the live rows carry): a hand-written
-- `character_bot_route` cursor on the accept step + `.bots teleport`, the
-- failure line reproduced first, then the accept. The verbatim lines are in
-- stacks/nostarter2/evidence.log.
--
--   fixed (=1, Decision='data_gap'):
--     25377 (3 rows) - the start item 53053 "Tattered Treasure Map" had no loot
--       row anywhere; its dropper, Clacksnap Pincer (39918), is named by the
--       guide's own step and by wowhead. Source verified: the bot's item path now
--       resolves it ("hunting 'Clacksnap Pincer' (entry 39918) for item 53053 of
--       quest 25377"); the kill -> loot -> accept was NOT observed (camp gate).
--     25736 (1 row) - the start item 55243 "Floodsurge Core"'s only loot row was
--       QuestRequired=1; the row now rolls for a player not yet on the quest.
--       Source verified: "hunting 'Torrention' (entry 41167) for item 55243 of
--       quest 25736"; the kill -> loot -> accept was NOT observed (combat).
--     40823 / 40824 / 42128 / 44089 (4 rows) - the Legion Warlock order-hall
--       givers Calydus (101097) and Ritssyn Flamescowl (101921) had no
--       `creature_queststarter` row for any quest and no spawn; the SQL adds the
--       relations and spawns them in Dreadscar Rift (map 1107) on the guide's own
--       accept points (== the client's own accept markers). Verified end to end:
--       "accepted quest 40823 (quest level 34, bot level 34)", ditto 40824, 42128
--       (walked 39 yd to the giver) and 44089.
--
--   NOT fixed here (=1, Decision='data_gap'): 40716 "The Sixth" - the giver is a scenario summon this DB does not carry; see its row.
--
-- What this closure does NOT claim: the Dreadscar order-hall chain is now
-- *playable*. Accepting was the missing half this bucket names; the objectives
-- of 40823/40824/42128/44089 (the Dreadscar scenario, the Dalaran reagent
-- pickups, the artifact player-choice) live on an entirely unspawned map 1107
-- and are a different work item (`objective_no_credit` / `objective_unhandled` -
-- the slice run recorded those). Driving past the four also surfaces the next
-- tranche of the same missing-relation shape (the guide's other Calydus/Ritssyn
-- accepts: 40684, 40495, 40731, 43984, 43100, 42168, 42125, and the
-- `Dreadscar Battle Plans` accepts 39718/39731/39733/39735/44555). They are not
-- in this bucket and are left to the next triage on purpose.
--
-- Idempotent: every statement matches fixed=0.
-- ---------------------------------------------------------------------------
USE characters;

-- ===========================================================================
-- 1) The two item-start quests: the drop source is shipped.
-- ===========================================================================

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (no_starter bucket, slice nostarter2): the start item 53053 "Tattered Treasure Map" had no loot row in any table; world SQL `2026_09_29_10` adds it to its dropper Clacksnap Pincer (39918, 16 default-phase spawns at the guide''s own camp) with QuestRequired 0 so it rolls before the quest is taken (wowhead item=53053 and the guide''s own "kill Clacksnap Pincer##39918+" step with the "you will eventually automatically accept this quest after looting" tip). VERIFIED AT THE SOURCE (the row''s own claim disproved): the accepted fix is that the item path now resolves a source - slice line "step 112/874 (accept) quest 25377 ... hunting ''Clacksnap Pincer'' (entry 39918) for item 53053 of quest 25377 (objective total 0)" - where this row read "item 53053 ... has no drop source in creature_loot_template or a gameobject loot table". NOT OBSERVED: the kill -> loot -> auto-accept completion. The slice bot cycles the camp (hold-off gate: "3 living creature(s) (limit 2), so the fight is not opened") and no loot event is logged for any bot in the slice or the live stack; that is the combat/camp class of item 126, not the loot row. Closed because the source the row names is shipped, not because the accept was seen.')
 WHERE quest_id=25377 AND reason='no_starter' AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (no_starter bucket, slice nostarter2): the start item 55243 "Floodsurge Core"''s only loot row (creature_loot_template 41167 -> 55243) had QuestRequired=1, so it could only roll for a player already on the quest it starts - the chicken-and-egg this row names; world SQL `2026_09_29_10` sets it to 0 (the item''s own guide step kills Torrention 41167; wowhead item=55243 agrees). VERIFIED AT THE SOURCE (the row''s own claim disproved): "GetItemSourceCreatures(55243, withoutQuest=true)" is no longer empty - the slice bot at the accept step logs "step 59/258 (accept) quest 25736 ... hunting ''Torrention'' (entry 41167) for item 55243 of quest 25736 (objective total 0)" (it walks to and attacks Torrention), where this row read "its loot can only be rolled for a player already on this quest". NOT OBSERVED: the kill -> loot -> auto-accept completion - the level-34 fixture warrior cannot finish Torrention''s two-spawn camp even after the fixture phased/removed the second spawn and weakened the template, and no loot event is logged for any bot in the slice or the live stack. Closed because the gate the row names is removed, not because the accept was seen.')
 WHERE quest_id=25736 AND reason='no_starter' AND fixed=0;

-- ===========================================================================
-- 2) The Legion Warlock order-hall accepts: the missing relations + spawns.
-- ===========================================================================

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (no_starter bucket, slice nostarter2): Calydus (101097) had no creature_queststarter row for any quest and no spawn at all; world SQL `2026_09_29_10` adds (101097, 40823) and spawns him in Dreadscar Rift (map 1107) on the guide''s own accept point, which is also 44089''s client accept marker (3121,1106,286). Verified in the slice: the reproduced failure "step 90/212 (accept) quest 40823 npc 0: ... no quest giver id (guide named none, world DB has no source of any kind)" -> "Bot ''Levelbot'' accepted quest 40823 (quest level 34, bot level 34)".')
 WHERE quest_id=40823 AND reason='no_starter' AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (no_starter bucket, slice nostarter2): Ritssyn Flamescowl (101921) had no creature_queststarter row for any quest, no spawn, and only UNIT_NPC_FLAG_SPELLCLICK (the core''s accept path needs UNIT_NPC_FLAG_QUESTGIVER); world SQL `2026_09_29_10` adds (101921, 40824), the flag and a spawn at (2984,1157) - the guide''s own turnin-40823/accept-40824 point and 40823''s objective blob. Verified in the slice: "step 95/212 (accept) quest 40824 npc 0: guide point (2984, 1157) is 0 yd away" -> "accepted quest 40824 (quest level 34, bot level 34)".')
 WHERE quest_id=40824 AND reason='no_starter' AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (no_starter bucket, slice nostarter2): Calydus (101097); world SQL `2026_09_29_10` adds (101097, 42128) and the spawn (same row as 40823''s). Verified in the slice with the bot parked 41 yd away: "step 111/212 (accept) quest 42128 npc 0: guide point (3121, 1106) is 39 yd away" -> "walk 0 s" -> "accepted quest 42128 (quest level 34, bot level 34)" (the quest''s objectives then fail as objective_unhandled/objective_no_credit - different work items).')
 WHERE quest_id=42128 AND reason='no_starter' AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (no_starter bucket, slice nostarter2): Calydus (101097); world SQL `2026_09_29_10` adds (101097, 44089) and the spawn. Verified in the slice: "step 153/212 (accept) quest 44089 npc 0: guide point (3121, 1106) is 0 yd away" -> "accepted quest 44089 (quest level 34, bot level 34)".')
 WHERE quest_id=44089 AND reason='no_starter' AND fixed=0;

-- ===========================================================================
-- 3) 40716 "The Sixth" - NOT fixable from world SQL, closed for the user.
-- ===========================================================================

UPDATE bot_problematic_quests SET `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (no_starter bucket, slice nostarter2): NOT fixable from this data, the same verdict as its accept_refused row (dev-tools/quest-ledger/acceptrefused-closure.sql). The giver IS named by the guide''s own preceding leg - ZygorLevelingCommonLEGION.lua:25520-25522 "talk Ritssyn Flamescowl##103506 |tip Appears next to you." then "accept The Sixth##40716" - but he is a scenario summon that this world DB does not carry: 103506 has no creature_queststarter row and no spawn (creature has 0 rows), nothing summons it (smart_scripts has no SMART_ACTION_SUMMON_CREATURE for it, the template has no ScriptName), the route cannot even place the step ("the step''s coordinate cannot be resolved": its coord_map "Dalaran L" is not an AreaTable zone), and the ender 101456 (Circle of Wills) has no spawn either, so a starter-only fix would trade this row for a no_ender row. The client''s accept marker (-842,4447,696, map 1220) sits ~45 yd below every Legion-Dalaran spawn within 20 yd of it (742.62 / 737.61 / 740.24 - world.creature), i.e. an approximate point inside the city rather than a standing spot; authoring a permanent duplicate of a scenario NPC there is not a one-row fix. Needs the Legion intro scenario, or an explicit decision to author the NPC. (Contrast the four Dreadscar rows, whose givers are stationary order-hall NPCs standing on their own client markers - those are fixed above.)')
 WHERE quest_id=40716 AND reason='no_starter' AND fixed=0;
