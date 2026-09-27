-- Revert the seeded second gate (the DPQ member) so 6391 is judged by its real data.
USE world;
UPDATE quest_template_addon SET NextQuestID = 0 WHERE ID = 6392;
SELECT ID, PrevQuestID, NextQuestID FROM quest_template_addon WHERE ID IN (6391,6392);
