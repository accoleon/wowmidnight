-- ---------------------------------------------------------------------------
-- The Blasted Lands `prereq_missing` cascade of roadmap item 132 (19 open rows
-- for race 1 / class 1 and 2 on 2026-09-27).
--
-- Root cause, world data: the four `phase_area` rows that put every character
-- standing in area 4 (Blasted Lands) into the Warlords-of-Draenor "present"
-- phases {2801, 3971, 3972, 3146} - while 2 071 of the zone's 2 080 spawns
-- carry no phase at all - made the zone invisible to everyone in it. The file
-- that fixes it is local_sql_fixes/world/2026_09_27_07_world_blasted_lands_
-- present_phase.sql; the proof is in that file's header and in the roadmap
-- item.
--
-- `fixed = 1` is what `.bots problems fix <questId> <reason>` writes, so the
-- `detail` carries the reason after this file is applied. Idempotent: the
-- `detail NOT LIKE '%roadmap 132%'` guard makes a re-application a no-op.
-- ---------------------------------------------------------------------------

-- 1) The rows whose chain head is a *creature giver the phasing hid*. The live
--    log names the head of each chain with the bot standing on the giver's own
--    spawn point ("giver N not in range (guide point ... is 0 yd away)"), and
--    the slice-stack probe shows the same creature found once the phases are
--    gone. 25714 -> 25716 -> 26157 -> 26158 -> 26159 -> 26160;
--    25702 -> 25703; 26166 -> 26161 -> 26162; 26170 -> 26171;
--    26173 -> 26174; 26175 -> 26184 -> 26185 -> 26186 -> 26187.
UPDATE `bot_problematic_quests`
   SET `fixed` = 1, `Decision` = 'fixed',
       `detail` = CONCAT(`detail`,
       ' | closed 2026-09-27 (roadmap 132): the giver this chain hangs on was hidden by the Warlords-of-Draenor "present" phases that world.phase_area applied to every character in Blasted Lands (area 4 -> 2801/3146/3971/3972) while 2071 of the zone''s 2080 spawns carry no phase; local_sql_fixes/world/2026_09_27_07_world_blasted_lands_present_phase.sql drops them and the zone is reachable again'),
       `proof` = CONCAT(COALESCE(`proof`, ''),
       'phase_area(AreaId=4) rows removed by 2026_09_27_07_world_blasted_lands_present_phase.sql; before: bot standing on the giver''s spawn (guide point 0 yd away) logged "giver N not in range" and .bots scaling found no creature within 100 yd of six probed entries; after: the giver is found and the quest is accepted on the slice stack')
 WHERE `reason` = 'prereq_missing' AND `fixed` = 0
   AND `guide_key` LIKE '%Blasted Lands%'
   AND `quest_id` IN (25703, 25716, 26157, 26158, 26160, 26161, 26162, 26171,
                      26174, 26184, 26185, 26186, 26187)
   AND `detail` NOT LIKE '%roadmap 132%';

-- 2) Kept OPEN, `Decision` recorded: the two rows whose head is *not* a hidden
--    giver but a breadcrumb no guide step ever takes.
--    * 25710 (and its successor 25711) needs one of 28673 / 28857 rewarded.
--      28857 is accepted by exactly one step in the whole compiled guide set -
--      `Un'Goro Crater (15-70)` index 129 - and 28673 only by three Hero's
--      Call boards (gameobjects) no guide clicks; no character has ever held
--      either (`SELECT COUNT(*) FROM character_queststatus WHERE quest IN
--      (28857, 28673, 27919)` = 0 rows, and the same for `_rewarded`).
--    * 25715 needs 27919 rewarded, and 27919 has *no* accept step in any guide.
--    Both are guide/content gaps, not phasing: the givers are on the map
--    (28857 -> Innkeeper Vizzie 11118, 27919 -> Anchorite Avuun 17127).
UPDATE `bot_problematic_quests`
   SET `Decision` = 'user_call',
       `detail` = CONCAT(`detail`,
       ' | 2026-09-27 (roadmap 132): NOT the phasing defect (fixed for the givers); this chain head is a breadcrumb the compiled route never takes - 28857 has exactly one accept step (Un''Goro Crater index 129) and 28673 only three Hero''s Call board gameobjects, 27919 has none at all; a guide/content call, so the row stays open')
 WHERE `reason` IN ('prereq_missing', 'quest_declined') AND `fixed` = 0
   AND `guide_key` LIKE '%Blasted Lands%'
   AND `quest_id` IN (25710, 25711, 25715)
   AND `detail` NOT LIKE '%roadmap 132%';
