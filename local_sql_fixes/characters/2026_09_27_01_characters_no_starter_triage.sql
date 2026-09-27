-- ---------------------------------------------------------------------------
-- The `no_starter` triage rows of roadmap item 105 (25 rows open on 2026-09-27).
--
-- Closes every open `no_starter` row with the reason it is closed: 8 fixed by
-- world data (local_sql_fixes/world/2026_09_27_03_world_no_starter_quest_givers.sql),
-- 13 superseded by the item-source path (roadmap item 54, ae91169c5d), 4
-- classified as not this project's gap. See that world file for the evidence
-- tags and the per-quest detail; this file is the ledger half.
--
-- `fixed` = 1 is what `.bots problems fix <questId> <reason>` writes (and the
-- `detail` is appended exactly as that command's triage convention does), so
-- `detail` carries the reason after this file is applied. Idempotent: the
-- `detail NOT LIKE '%roadmap 105%'` guard makes a re-application a no-op.
-- ---------------------------------------------------------------------------

-- 1) Fixed by world data: the missing relation. A/B on the slice stack, bot
--    parked on the accept step's compiled route index (111 = 26598, 254 = 13661):
--    before = this row's own detail, after = the accept.
UPDATE `bot_problematic_quests`
   SET `fixed` = 1, `detail` = CONCAT(`detail`,
       ' | closed 2026-09-27 (roadmap 105): creature_queststarter row authored in local_sql_fixes/world/2026_09_27_03_world_no_starter_quest_givers.sql (guide talk step names the giver, no client-data item/spell starts the quest)')
 WHERE `reason` = 'no_starter' AND `fixed` = 0 AND `quest_id` IN (13661, 26598)
   AND `last_seen` < '2026-09-27 09:00:00'
   AND `detail` NOT LIKE '%roadmap 105%';

-- 2) Fixed by world data: quest 26296's giver. Both the item-shaped row (the
--    start item 58117's loot rows are all QuestRequired = 1) and the three
--    "no source of any kind" rows are the same gap: TDB lost one row of
--    Captain Alpert's (42425) run of starters (26295/26296/26297/26319).
UPDATE `bot_problematic_quests`
   SET `fixed` = 1, `detail` = CONCAT(`detail`,
       ' | closed 2026-09-27 (roadmap 105): creature_queststarter(42425, 26296) authored in local_sql_fixes/world/2026_09_27_03_world_no_starter_quest_givers.sql; the client accept marker sits on Captain Alpert and he already starts 26295/26297/26319')
 WHERE `reason` = 'no_starter' AND `fixed` = 0 AND `quest_id` = 26296
   AND `last_seen` < '2026-09-27 09:00:00'
   AND `detail` NOT LIKE '%roadmap 105%';

-- 3) Fixed by world data: quest 26617's start item had no dropper row at all.
UPDATE `bot_problematic_quests`
   SET `fixed` = 1, `detail` = CONCAT(`detail`,
       ' | closed 2026-09-27 (roadmap 105): creature_loot_template(43454, 59143) authored in local_sql_fixes/world/2026_09_27_03_world_no_starter_quest_givers.sql (Zygor kills "Good-Boy" Bruce for the coin; wowhead names him as its dropper)')
 WHERE `reason` = 'no_starter' AND `fixed` = 0 AND `quest_id` = 26617
   AND `last_seen` < '2026-09-27 09:00:00'
   AND `detail` NOT LIKE '%roadmap 105%';

-- 4) Superseded, not a defect here: these quests are started by a *looted item*
--    (client ItemSparse.StartQuestID) whose loot rows exist with
--    QuestRequired = 0, so `BotQuestMgr::UseItemQuestSource` (roadmap item 54)
--    hunts the guide's own kill target instead of writing a row. The rows are
--    pre-item-path recordings: their text has no item clause at all, which the
--    current `DescribeMissingStarter` always prints. Re-proved on the slice
--    stack at the recorded step index (26353, index 205): no row, a murloc hunt.
UPDATE `bot_problematic_quests`
   SET `fixed` = 1, `detail` = CONCAT(`detail`,
       ' | closed 2026-09-27 (roadmap 105): stale - the quest is started by a looted item (ItemSparse.StartQuestID) whose loot row exists with QuestRequired = 0, so the item-source path (roadmap item 54, ae91169c5d) hunts the guide''s dropper instead of writing this row; no relation is missing')
 WHERE `reason` = 'no_starter' AND `fixed` = 0 AND `quest_id` IN (123, 26252, 26353, 26519)
   AND `last_seen` < '2026-09-27 09:00:00'
   AND `detail` NOT LIKE '%roadmap 105%';

-- 5) Classified: not this project's gap (per-quest reason in the detail).
UPDATE `bot_problematic_quests`
   SET `fixed` = 1, `detail` = CONCAT(`detail`,
       ' | closed 2026-09-27 (roadmap 105): classified - item-started (item 193874 Qalashi Plans) and no loot table hands the item out, but its dropper Meatgrinder Sotok (186777) has no spawn in this DB, so the loot row belongs with the unported Waking Shores spawn set (no_drop_source bucket)')
 WHERE `reason` = 'no_starter' AND `fixed` = 0 AND `quest_id` = 65995
   AND `last_seen` < '2026-09-27 09:00:00'
   AND `detail` NOT LIKE '%roadmap 105%';

UPDATE `bot_problematic_quests`
   SET `fixed` = 1, `detail` = CONCAT(`detail`,
       ' | closed 2026-09-27 (roadmap 105): classified - no client-data starter (no ItemSparse.StartQuestID, no SPELL_EFFECT_QUEST_START), no creature/gameobject starter or ender, no creature within 200 yd of the accept marker and the guide accepts it from the Scouting Map (a GAMEOBJECT_TYPE_GENERIC entry the core refuses) - nothing to author')
 WHERE `reason` = 'no_starter' AND `fixed` = 0 AND `quest_id` IN (72267, 72268)
   AND `last_seen` < '2026-09-27 09:00:00'
   AND `detail` NOT LIKE '%roadmap 105%';

UPDATE `bot_problematic_quests`
   SET `fixed` = 1, `detail` = CONCAT(`detail`,
       ' | closed 2026-09-27 (roadmap 105): classified - no client-data starter and no world relation; its accept marker is 1.4 yd from Unatos (193015), a QUESTGIVER-flagged NPC that starts only 72406 and ends nothing, while the guide accepts all three zone-select quests at one shared point 3 000+ yd away - an NPC relation cannot be established')
 WHERE `reason` = 'no_starter' AND `fixed` = 0 AND `quest_id` = 72269
   AND `last_seen` < '2026-09-27 09:00:00'
   AND `detail` NOT LIKE '%roadmap 105%';
