-- Defect 3 BEFORE (unpatched binary, no `proof` column): the item-121 convention,
-- appending the verdict to `detail`.
USE characters;
UPDATE bot_problematic_quests
   SET detail = CONCAT(LEFT(detail, 2500), ' | BEWEIS-BEFORE item-122: closure proof appended to detail at ', NOW())
 WHERE quest_id = 6388 AND reason = 'prereq_missing' AND race = 1 AND `class` = 1;
SELECT quest_id, RIGHT(detail, 60) tail, occurrences FROM bot_problematic_quests
 WHERE quest_id = 6388 AND reason = 'prereq_missing' AND race = 1 AND `class` = 1;
