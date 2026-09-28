-- ---------------------------------------------------------------------------
-- Roadmap item 84 (slice 'capechain'): the ledger closure for the Cape-of-Stranglethorn /
-- Zul'Gurub "Backdoor Dealings" chain (26819 -> 26808 -> 26809 -> 26810 -> 26811 -> 26812 ->
-- 26813 -> 26814), staged for the live `characters` DB.  Written the way item 108/112 wrote
-- theirs: every statement matches `fixed = 0`, appends a `CLASSIFIED (item 84): ...` tail to
-- `detail` and sets a decision, so re-applying it (or editing it) is safe.
--
-- Read live 2026-09-28 02:20 UTC, `characters.bot_problematic_quests`, guide 'The Cape of
-- Stranglethorn (10-70)', race 1 class 1:
--
--   26810 prereq_missing oc 4  last_seen 2026-09-27 12:40:51  "prerequisite quest 26809 not rewarded (it is incomplete)"
--   26811 prereq_missing oc 5  last_seen 2026-09-27 12:40:52  "prerequisite quest 26810 not rewarded (it is incomplete)"
--   26812 prereq_missing oc 5  last_seen 2026-09-27 12:50:04  "prerequisite quest 26811 not rewarded (it is none)"
--   26813 prereq_missing oc 5  last_seen 2026-09-27 12:50:04  "prerequisite quest 26812 not rewarded (it is none)"
--   26814 prereq_missing oc 5  last_seen 2026-09-27 12:50:04  "prerequisite quest 26813 not rewarded (it is none)"
--
-- 26810's row is closed as `route_artifact`: its premise is stale.  26809 "Backdoor Dealings"
-- (the head it hangs off) *is* credited on the current route - the compiled Cape route carries
-- the guide's own `click 26809##204361` (bot_guide_step id 21940, route index 59) and the
-- controller's spawn-less-objective path credits both of its objectives by using the Totem of
-- Hir'eek (roadmap item 99).  Slice `capechain`, one bot on route index 53, the three
-- predecessor rewards seeded, before/after in
-- dev-tools/quest-ledger/item84-evidence.log:
--
--   Bot 'Levelbot' used gameobject 'Totem of Hir'eek' (entry 204361) for quest 26809 (its MONSTER objective has no spawn)
--   Bot 'Levelbot' credited spawn-less objective 43252 of quest 26809 by using gameobject 'Totem of Hir'eek' (entry 204361)
--   Bot 'Levelbot' credited spawn-less objective 43245 of quest 26809 by using gameobject 'Totem of Hir'eek' (entry 204361)
--   Bot 'Levelbot' credited the spawn-less objective of quest 26809 with gameobject 'Totem of Hir'eek' (entry 204361): objective total 0 -> 2
--   Bot 'Levelbot' turned in quest 26809 (quest level 26, bot level 26, 3600 xp)
--
-- Every one of those five rows has `last_seen` on 2026-09-27, i.e. before the route re-import
-- that added the `click` lines: the DB template the slices clone (snapshotted 2026-09-26 10:05)
-- has 697 Cape steps and *no* `click 26809` row at all, the live DB has 735 and the line.
--
-- 26811-26814 are closed as `data_gap`: they are the cascade of head **26810**, whose own
-- give-up row (`objective_no_credit`, objective 265759 -> creature 43245 "Zanzil the Outcast")
-- this world never places and whose route carries no step that can credit it (no `kill 43245` -
-- the compiler emitted `objective 26810 1`; no scripted gameobject within 60 yd of its point).
-- Per the item-108 rule the head's own give-up row is the retry channel and **stays open**;
-- closing the four successor rows changes no behaviour.  The chain's own data gaps and the
-- staged fix are:
--
--   local_sql_fixes/world-staging/2026_09_28_00_world_cape_zulgurub_vision_chain.sql
--     NOT applied to the live DB.  Two spawns of 204386 "Zanzil's Portal" at the guide's own
--     two click points + SmartAI crediting 43253/43321/43245; 43257/43323 placed at their own
--     objective points (the route's own `kill` steps hunt them); the four missing
--     `creature_questender` relations (26810-26813 -> Maywiki 44084).
--
-- Verified on the slice with that file applied by hand (see item84-evidence.log for the whole
-- before/after): quest 26810's own dead objective is credited by the portal's use, and the
-- chain runs on past it instead of cascading.
-- ---------------------------------------------------------------------------
USE characters;

UPDATE bot_problematic_quests SET fixed=1, decision='route_artifact',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): not a defect of quest 26810 - this is the successor side of head 26809, and 26809 IS credited on the current route: bot_guide_step id 21940 is the guide''s own `click 26809` -> gameobject 204361 (route index 59) and the controller''s spawn-less-objective path credits both objectives by using the Totem of Hir''eek (slice log "credited spawn-less objective 43252 of quest 26809 by using gameobject ''Totem of Hir''eek'' (entry 204361)" ... "objective total 0 -> 2", then "turned in quest 26809"). This row''s premise predates the route re-import that added the `click` lines (the 2026-09-26 10:05 DB template has 697 Cape steps and no click row; live has 735). 26810''s OWN defect - objective 265759 -> creature 43245 "Zanzil the Outcast", no spawn anywhere, no KillCredit mapping, no script, and no `kill 43245` line in the route - is the separate open row (reason objective_no_credit) and stays open as the retry channel; its data fix is staged in local_sql_fixes/world-staging/2026_09_28_00_world_cape_zulgurub_vision_chain.sql')
 WHERE quest_id=26810 AND reason='prereq_missing' AND race=1 AND `class`=1 AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, decision='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): not a defect of quest 26811 - this is the cascade of head 26810, whose own objective 265759 (creature 43245 "Zanzil the Outcast") has no world.creature spawn anywhere, no creature_template KillCredit1/2, no smart_scripts/event_scripts/summon-group delivery and no `kill 43245` step in the compiled route (the compiler emitted `objective 26810 1`), so nothing can credit it; the work item is 26810''s own give-up row, kept open. 26811''s own objective 254283 (creature 43253 "Troll Hole Credit") is credited by using gob 204386 "Zanzil''s Portal", which the route''s own `click 26811##204386` names and which has 0 spawns in this world; the spawn + the SmartAI credit are staged in local_sql_fixes/world-staging/2026_09_28_00_world_cape_zulgurub_vision_chain.sql (not applied live)')
 WHERE quest_id=26811 AND reason='prereq_missing' AND race=1 AND `class`=1 AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, decision='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): not a defect of quest 26812 - this is the cascade of head 26810 (its detail names the intermediate 26811, which 26810''s failure skipped with it). 26812''s own objective 267606 (creature 43257 "High Priestess Jeklik") is hunted by the route''s own `kill 43257` step, but the creature has 0 spawns anywhere in this world - and it is also the quest''s own starter, so its absence blocks the accept too; the spawn is staged in local_sql_fixes/world-staging/2026_09_28_00_world_cape_zulgurub_vision_chain.sql (not applied live). The work item for the cascade is 26810''s own give-up row, kept open')
 WHERE quest_id=26812 AND reason='prereq_missing' AND race=1 AND `class`=1 AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, decision='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): not a defect of quest 26813 - this is the cascade of head 26810. 26813''s own objective 265261 (creature 43321 "Plunging into ZG Credit") is credited by using gob 204386 "Zanzil''s Portal", which the route''s own `click 26813##204386` names and which has 0 spawns in this world; the spawn + the SmartAI credit are staged in local_sql_fixes/world-staging/2026_09_28_00_world_cape_zulgurub_vision_chain.sql (not applied live). The work item for the cascade is 26810''s own give-up row, kept open')
 WHERE quest_id=26813 AND reason='prereq_missing' AND race=1 AND `class`=1 AND fixed=0;

UPDATE bot_problematic_quests SET fixed=1, decision='data_gap',
  detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 84): not a defect of quest 26814 - this is the cascade of head 26810. 26814''s own objective 267293 (creature 43323 "High Priest Venoxis") is hunted by the route''s own `kill 43323` step, but the creature has 0 spawns anywhere in this world - and it is also the quest''s own starter, so its absence blocks the accept too; the spawn is staged in local_sql_fixes/world-staging/2026_09_28_00_world_cape_zulgurub_vision_chain.sql (not applied live). The work item for the cascade is 26810''s own give-up row, kept open')
 WHERE quest_id=26814 AND reason='prereq_missing' AND race=1 AND `class`=1 AND fixed=0;
