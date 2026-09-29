-- ---------------------------------------------------------------------------
-- Roadmap item 62 - the ledger closure for quest 26674 `Mistmantle's Revenge`,
-- objective 253786 (MONSTER, creature 315 `Stalvan Mistmantle`). Decided
-- 2026-09-29 (r6, verbatim): "**Retire the row, document the control** in the
-- ledger's own notes".
--
-- WHAT IS CLOSED (the row, verbatim state before this file, read 2026-09-29):
--   * `bot_problematic_quests` PK is (quest_id, reason, race, class). QUEST 26674 has
--     TWO `objective_no_credit` rows:
--         (26674, objective_no_credit, race 1, class 1)   occurrences 25, last_seen 2026-09-27 08:53:58
--         (26674, objective_no_credit, race 1, class 10)  occurrences  1, last_seen 2026-09-27 08:26:46
--     both `fixed = 0`, `Decision = 'undecided'`, `proof = NULL`, and both carrying the
--     item-113 negative-control note in `detail`.
--   (The quest's four `quest_item_missing` rows - (race 1, class 1/2/5/8) - are a different
--   reason bucket, already `fixed = 1` / `Decision = 'data_gap'`; they are NOT touched here.)
--
-- WHY IT IS NOT A DEFECT. The row's premise is that nothing can credit objective 253786
-- ("creature 315 has no spawn anywhere ... so nothing can credit it"). That is true of the
-- world *spawn* and was true of the bot *then*; it is not true of the delivery:
--   * 26674's `StartItem` is 59363 `Mistmantle Family Ring`, handed out at accept;
--   * its on-use spell 82029 is `SPELL_EFFECT_SEND_EVENT` -> `event_scripts` 25759, which is
--     `SCRIPT_COMMAND_KILL_CREDIT` (command 8) datalong 315 - the row the world DB was
--     missing until `local_sql_fixes/world/2026_09_26_11_world_quest_item_objective_credit.sql`
--     added it (that file's evidence: all 13 of 13 other `SEND_EVENT` item spells in this
--     data carry such a row);
--   * and the controller's own-item path uses the ring on the bot itself for that objective,
--     so the quest the item belongs to is the quest credited (patch 0105 is item 62's own
--     patch: `ResolveUseStepQuest` + `DescribeUndeliverableObjectives`, which is what wrote
--     the "objective 253786 (creature 315) has no spawn..." detail this row carries; the
--     own-item use itself is patch 0137 = inner `fe1661fb76`, roadmap item 108).
-- Re-verified 2026-09-29 in the live `world` DB: `quest_objectives` 253786 = QuestID 26674,
-- Type 0 (MONSTER), ObjectID 315, Amount 1; `quest_template` 26674 StartItem 59363;
-- `creature` 315 = 0 spawns and no `creature_template` names 315 in `KillCredit1`/
-- `KillCredit2`; `event_scripts` 25759 = command 8, datalong 315; item 59363's on-use 82029
-- (client `ItemEffect`, read with dev-tools/wowdb2).
--
-- IT IS THE DETECTOR'S DOCUMENTED NEGATIVE CONTROL. Its last `objective_no_credit` write
-- (2026-09-27 08:53:58) PREDATES the credit path's deploy (2026-09-27 09:22:54) and the
-- detector has not re-written the row since, which is the proof that the
-- `objective_no_credit` signal does not fire falsely against a creditable objective. It must
-- never be re-opened as a defect. The standing note is
-- dev-tools/quest-ledger/README.md -> *Documented negative controls*.
--
-- WHAT IS LEFT (not this row): optional fidelity - a real spawn for 315 instead of the
-- own-item workaround - which is item 62's world-data half and was deliberately not changed
-- (2026-09-29).
--
-- `Decision = 'bot_gap'` because the gap the row recorded was the controller's (a spawn-less
-- objective had no delivery path); `fixed = 1` is the retry switch that says the shipped
-- bot-side path removed it.
--
-- CONVENTION (item 122): the verdict goes in `proof`, never appended to `detail`. `detail` is
-- the live context and `CHAR_UPS_BOT_PROBLEM` refreshes it on every re-arm; `proof` is not
-- written by the writer at all, and once it is set the writer stops refreshing `detail` too
-- (`detail = IF(COALESCE(proof,'') = '', VALUES(detail), detail)` in
-- `trinitycore/src/server/database/Database/Implementation/CharacterDatabase.cpp`), so the
-- item-113 note already in `detail` is preserved exactly as it stands. `occurrences` and
-- `last_seen` keep counting, which is how a regression would show.
--
-- APPLIED to the live `characters` DB 2026-09-29 (the before/after SELECTs are in the item's
-- report). Idempotent: the guard on `proof` makes a re-apply a no-op.
-- ---------------------------------------------------------------------------
USE `characters`;

UPDATE `bot_problematic_quests`
   SET `proof` = CONCAT(
         'CLASSIFIED (item 62, 2026-09-29): RETIRED - the objective is credited through the',
         ' controller''s own-item path, so this row is not a defect and must never be',
         ' re-opened as one. 26674''s StartItem 59363 "Mistmantle Family Ring" is used on the',
         ' bot itself for objective 253786 (the controller''s own-item path; item 62''s own',
         ' patch 0105 - ResolveUseStepQuest + DescribeUndeliverableObjectives, which wrote this',
         ' row''s "objective 253786 (creature 315) has no spawn anywhere" detail; the use',
         ' itself is patch 0137 = inner fe1661fb76, roadmap item 108), and the ring''s on-use',
         ' 82029 is SEND_EVENT -> event_scripts 25759 = SCRIPT_COMMAND_KILL_CREDIT datalong',
         ' 315, shipped by local_sql_fixes/world/2026_09_26_11_world_quest_item_objective_credit.sql.',
         ' Re-verified 2026-09-29: objective 253786 = MONSTER creature 315 amount 1; creature',
         ' 315 has 0 spawns and no creature_template names it in KillCredit1/KillCredit2;',
         ' event_scripts 25759 = command 8, datalong 315; item 59363''s on-use is 82029',
         ' (client ItemEffect). THE DETECTOR''S NEGATIVE CONTROL: this row''s last',
         ' objective_no_credit write (last_seen 2026-09-27 08:53:58) predates that path''s',
         ' deploy (2026-09-27 09:22:54) and the detector has not re-written it since, which is',
         ' the proof the objective_no_credit signal does not fire falsely against a creditable',
         ' objective - see dev-tools/quest-ledger/README.md, "Documented negative controls".',
         ' What is left is optional fidelity (a real spawn for 315 instead of the own-item',
         ' workaround), not this row (roadmap item 62, decided 2026-09-29).'),
       `Decision` = 'bot_gap',
       `fixed` = 1
 WHERE `quest_id` = 26674
   AND `reason` = 'objective_no_credit'
   AND `race` = 1
   AND `class` IN (1, 10)
   AND COALESCE(`proof`, '') NOT LIKE '%CLASSIFIED (item 62%';
