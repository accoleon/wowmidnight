--
-- Player bots (local/out-of-tree): the guide's own words on a step.
--
-- `guide_text` is the line Zygor wrote, with its directives stripped (`|q`,
-- `|goto`, `|only if`, `|scenariogoal`, `|grouprole`, colour codes) and, for a
-- `kill 1 <name>##<entry>` line, its leading count and `##` suffix. It is what
-- the run's chat voice echoes to the party (`Bot.Dungeon.GuideChat`), so the
-- bot tank narrates the guide ("Press _I_ and queue for The Stockade", "Click
-- here to skip Bael'Gar") while a role holder says that step's own tactic line.
--
-- A leveling step carries NULL: the *dungeon* half is what has a party to talk
-- to. Written by tools/guide-compiler/compile_guides.py; the data itself is
-- licensed content and is not committed.
--
-- Idempotent on purpose: import-routes.sh re-applies every
-- `*characters_bot_guide*.sql` on each import, and the worldserver auto-updater
-- applies the file once.
--

SET @has_column := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'bot_guide_step'
                      AND COLUMN_NAME = 'guide_text');
SET @stmt := IF(@has_column = 0,
                'ALTER TABLE `bot_guide_step` ADD COLUMN `guide_text` VARCHAR(512) NULL AFTER `outcome_id`',
                'DO 0');
PREPARE alter_bot_guide_step FROM @stmt;
EXECUTE alter_bot_guide_step;
DEALLOCATE PREPARE alter_bot_guide_step;
