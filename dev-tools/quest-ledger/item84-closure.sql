-- ---------------------------------------------------------------------------
-- Roadmap item 84: the ledger closure for the Cape-of-Stranglethorn / Zul'Gurub
-- "vision" chain (26819 -> 26808 -> 26809 Backdoor Dealings -> 26810 Eliminate the Outcast
-- -> 26811 Through the Troll Hole -> 26812 High Priestess Jeklik -> 26813 Plunging Into
-- Zul'Gurub -> 26814 High Priest Venoxis).
--
-- WRITTEN FROM THE VERIFIED END STATE (2026-09-28).  An earlier revision of this file closed
-- the successors as `data_gap` while the chain's turn-in half was still open ("26812's turn-in
-- has nothing to walk to").  That half is fixed and the fix is live:
--
--   * world SQL `2026_09_28_02_world_cape_zulgurub_vision_chain.sql` - four spawns of
--     gameobject 204386 "Zanzil's Portal" (one per point the route's own steps stand on),
--     `SmartGameObjectAI` with one `OnGossipHello` -> `CALL_KILLEDMONSTER` per placeholder
--     objective (43245 / 43253 / 43257 / 43321 / 43323), and `creature_queststarter
--     (44084, 26814)` - APPLIED TO THE LIVE WORLD DB (worldserver re-applied it on
--     2026-09-28 04:5x UTC; `SELECT COUNT(*) FROM gameobject WHERE id = 204386` = 4).
--   * patch 0181 - an `QUEST_FLAGS_AUTO_COMPLETE` quest (26810-26813) is turned in with the
--     **player** as the reward source, the way `HandleQuestgiverChooseRewardOpcode` does for
--     `object = _player`; the four quests need no ender relation at all, so the missing
--     `creature_questender` rows that made their turn-in unreachable are gone as a problem.
--   * patch 0182 - a bot whose remembered entry point is the instance map itself leaves it.
--
-- VERIFIED in the `cape84verify` slice (level-30 human warrior, cursor on `accept 26810`, no
-- manual teleport): 26810, 26811, 26812, 26813 and 26814 each accept, credit their objective
-- by using the portal, turn in, and land in `character_queststatus_rewarded`; 26813's own
-- lines are `guide point (-12230, -1450) is 17 yd away` -> `walk 3 s` -> `used gameobject
-- 'Zanzil's Portal' (entry 204386) for quest 26813` -> `credited the spawn-less objective of
-- quest 26813 ... objective total 0 -> 1` -> `turned in quest 26813`, and
-- `objective_unreachable` appears nowhere.  26809 needs no data change (its credit is the
-- route's own `click 26809` -> Totem of Hir'eek, item 99's path) - its rows are stale premises.
--
-- ONE RESIDUAL, NOT THIS DEFECT AND NOT A LEDGER ROW OF ITS OWN: 26812's route walks 1 868 yd
-- to the vision area (279 899 ms measured) while `Bot.Questing.TravelTimeout` defaults to
-- 240 s, so under the shipped default a live bot gives up 218 yd short and 26813/26814 cascade
-- behind it.  The walk exists because the guide's own step for that leg is an `|invehicle`
-- scene/vehicle teleport the compiler drops.  Recorded open in ROADMAP.md item 84 (a decision
-- on the budget, or carrying the marker).  Closing these rows therefore lets a live bot retry
-- the chain; with the default budget the retry re-records 26812-26814 as
-- `objective_unreachable`, which is the budget's row, not this closure's question.
--
-- Every statement matches `fixed = 0` and appends a `CLASSIFIED (item 84): ...` tail, so
-- re-applying (or editing) this file is safe.  Item-108 rule respected: closing a *successor*
-- row changes no behaviour by itself; here the head rows are closed too, because the defect
-- they were the retry channel for (the missing data) is what shipped.
-- ---------------------------------------------------------------------------
USE characters;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='route_artifact',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): not a defect - the route the bots run already credits this quest. bot_guide_step carries the guide''s own `click 26809` line (route index 59) and the controller''s spawn-less-objective path credits both objectives by using the Totem of Hir''eek (verified earlier: "used gameobject ''Totem of Hir''eek'' (entry 204361) for quest 26809" -> "objective total 0 -> 2" -> "turned in quest 26809"). This row''s premise predates the route re-import that added the `click` lines.')
 WHERE quest_id=26809 AND reason IN ('objective_no_credit','prereq_missing') AND race=1 AND `class`=1 AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): the missing world data is shipped. Objective 265759 (creature 43245 "Zanzil the Outcast") has no spawn and no other delivery in this world; the chain''s own object now credits it: world SQL `2026_09_28_02` spawns gameobject 204386 "Zanzil''s Portal" at the route''s own points with `SmartGameObjectAI` (OnGossipHello -> CALL_KILLEDMONSTER 43245), applied to the live world DB. Verified end to end in slice `cape84verify`: "credited the spawn-less objective of quest 26810 with gameobject ''Zanzil''s Portal'' (entry 204386): objective total 0 -> 1" -> "turned in quest 26810".')
 WHERE quest_id=26810 AND reason IN ('objective_no_credit','prereq_missing') AND race=1 AND `class`=1 AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): the successor side of head 26810, whose missing data is shipped (see 26810''s row). 26811''s own objective 254283 (creature 43253 "Troll Hole Credit") is credited by using gameobject 204386 "Zanzil''s Portal", which the route''s own `click 26811##204386` names - spawned by world SQL `2026_09_28_02` with the OnGossipHello credit, applied live. 26810-26813 carry QUEST_FLAGS_AUTO_COMPLETE, so patch 0181 turns them in with the **player** as the reward source and no ender relation is needed (the missing `creature_questender` rows are no longer a problem). Verified: "credited the spawn-less objective of quest 26811 with gameobject ''Zanzil''s Portal'' ... objective total 0 -> 1" -> "turned in quest 26811".')
 WHERE quest_id=26811 AND reason='prereq_missing' AND race=1 AND `class`=1 AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): the successor side of head 26810 (its detail names 26811, which was skipped with the head). 26812''s own objective 267606 (creature 43257 "High Priestess Jeklik") has no spawn; the chain''s own object credits it (world SQL `2026_09_28_02`, applied live), and its turn-in needs no ender (QUEST_FLAGS_AUTO_COMPLETE + patch 0181). Verified: "credited the spawn-less objective of quest 26812 with gameobject ''Zanzil''s Portal'' ... objective total 0 -> 1" -> "the walk charged 279899 ms to travel" -> "turned in quest 26812".  NOTE the residual: that walk is 1 868 yd and the shipped `Bot.Questing.TravelTimeout` = 240 s, so a live bot under the default gives up 218 yd short (ROADMAP item 84).')
 WHERE quest_id=26812 AND reason='prereq_missing' AND race=1 AND `class`=1 AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): the successor side of head 26810. 26813''s own objective 265261 (creature 43321 "Plunging into ZG Credit") is credited by using gameobject 204386 "Zanzil''s Portal", which the route''s own `click 26813##204386` names - spawned by world SQL `2026_09_28_02` **at its own point** (guid 397153; the point is 16-20 yd from 26812''s and on another level, which is why the object is spawned once per point), applied live. Verified: "guide point (-12230, -1450) is 17 yd away" -> "walk 3 s" -> "credited the spawn-less objective of quest 26813 ... objective total 0 -> 1" -> "turned in quest 26813".')
 WHERE quest_id=26813 AND reason='prereq_missing' AND race=1 AND `class`=1 AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, `Decision`='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): the successor side of head 26810. 26814''s own objective 267293 (creature 43323 "High Priest Venoxis") has no spawn, and its declared starter 43323 does not exist either; world SQL `2026_09_28_02` credits the objective from the chain''s own object at 26814''s point and adds `creature_queststarter (44084, 26814)` (Maywiki hands the whole chain over and is already 26814''s ender), applied live. 26814 is the one quest of the five without QUEST_FLAGS_AUTO_COMPLETE, so it is handed in at Maywiki - the route''s coordinate-less turn-in falls back to his spawn (patch 0086/0129). Verified: "credited the spawn-less objective of quest 26814 with gameobject ''Zanzil''s Portal'' ... objective total 0 -> 1" -> "turned in quest 26814".')
 WHERE quest_id=26814 AND reason='prereq_missing' AND race=1 AND `class`=1 AND fixed=0;
