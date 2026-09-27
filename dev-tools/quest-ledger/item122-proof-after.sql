-- Defect 3 AFTER: the verdict goes to `proof` (and, to show the frozen-detail half,
-- a tail is appended to `detail` too).
USE characters;
UPDATE bot_problematic_quests
   SET proof = CONCAT(COALESCE(proof, ''), 'BEWEIS-AFTER item-122: closure proof carried by the proof column, written at ', NOW()),
       detail = CONCAT(LEFT(detail, 2500), ' | BEWEIS-AFTER item-122: closure proof appended to detail at ', NOW())
 WHERE quest_id = 6388 AND reason = 'prereq_missing' AND race = 1 AND `class` = 1;
SELECT quest_id, proof, RIGHT(detail, 60) tail, occurrences FROM bot_problematic_quests
 WHERE quest_id = 6388 AND reason = 'prereq_missing' AND race = 1 AND `class` = 1\G
