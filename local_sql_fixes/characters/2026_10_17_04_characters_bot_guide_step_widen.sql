-- Player bots (item 486): widen the two compiled-guide text columns the
-- `Daily Guides\...` corpus overflows. Its longest step line is 551 chars
-- (`bot_guide_step.guide_text` was VARCHAR(512)) and its longest condition
-- source 476 (`bot_guide_step_condition.raw` was VARCHAR(255)); in strict mode
-- the import aborts on `Data too long`, so both become TEXT.
--
-- Idempotent on purpose: import-routes.sh re-applies every
-- `*characters_bot_guide*.sql` on each import (before the condition table may
-- exist on a fresh DB), and the worldserver auto-updater applies the file once.
--

SET @stmt := IF((SELECT DATA_TYPE FROM information_schema.COLUMNS
                  WHERE TABLE_SCHEMA = DATABASE()
                    AND TABLE_NAME = 'bot_guide_step'
                    AND COLUMN_NAME = 'guide_text') = 'varchar',
                'ALTER TABLE `bot_guide_step` MODIFY COLUMN `guide_text` TEXT NULL',
                'DO 0');
PREPARE widen_bot_guide_step FROM @stmt;
EXECUTE widen_bot_guide_step;
DEALLOCATE PREPARE widen_bot_guide_step;

SET @stmt := IF((SELECT DATA_TYPE FROM information_schema.COLUMNS
                  WHERE TABLE_SCHEMA = DATABASE()
                    AND TABLE_NAME = 'bot_guide_step_condition'
                    AND COLUMN_NAME = 'raw') = 'varchar',
                'ALTER TABLE `bot_guide_step_condition` MODIFY COLUMN `raw` TEXT NULL',
                'DO 0');
PREPARE widen_bot_guide_step_condition FROM @stmt;
EXECUTE widen_bot_guide_step_condition;
DEALLOCATE PREPARE widen_bot_guide_step_condition;
