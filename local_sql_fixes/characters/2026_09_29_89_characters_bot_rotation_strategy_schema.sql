-- Item 221's schema, re-homed so the worldserver updater actually applies it.
--
-- RETIRED 2026-09-30 (roadmap item 267): `bot_strategy` is dropped by
-- `sql/updates/characters/master/2026_09_30_24_characters_bot_strategy_retired.sql`; its column set and
-- the ladder now live in `bot_rotation_strategies`. This file's definitions are inert (applied already).
--
-- WHY THIS FILE EXISTS. The strategy keys on the rotation tables and the `bot_strategy` table belong to the
-- *canonical* schema file `2026_09_25_00_characters_bot_rotation.sql`, whose own header says it is "safe for
-- the worldserver auto-updater to re-apply" - true of its content, but useless in the one case that mattered:
-- an *edit* to an already-applied migration never re-runs, because the updater skips any name that is not
-- newer than the newest applied row. The characters stream is past `2026_09_29_81`, so `2026_09_25_00` was
-- skipped, the live DB had no `strategy` column, and patch 0215 prepares statements on it - i.e. the
-- worldserver would have crash-looped with `Unknown column 'strategy' in 'field list'`.
--
-- The blocks below are the *same* idempotent upgrades, extracted verbatim from that file (every one is
-- information_schema-guarded and `bot_strategy` is `CREATE TABLE IF NOT EXISTS`), so:
--   * on a FRESH database, `2026_09_25_00` already creates everything and each block here is a no-op;
--   * on the EXISTING live database, this file performs the upgrade.
-- Applying it twice is a no-op in either case.

-- Upgrade an existing bot_rotation table created before the strategy key (roadmap item 221).
-- Every existing row is the compiled ladder, i.e. `native`.
SET @bot_rotation_strategy_col := (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'bot_rotation' AND column_name = 'strategy');
SET @bot_rotation_strategy_alter := IF(@bot_rotation_strategy_col = 0, 'ALTER TABLE `bot_rotation` ADD COLUMN `strategy` VARCHAR(32) NOT NULL DEFAULT ''native'' AFTER `spell_id`', 'SELECT 1');
PREPARE bot_rotation_strategy_stmt FROM @bot_rotation_strategy_alter;
EXECUTE bot_rotation_strategy_stmt;
DEALLOCATE PREPARE bot_rotation_strategy_stmt;

-- ... and into the step key, so two strategies can each carry the step indexes they want.
SET @bot_rotation_strategy_key := (SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema = DATABASE() AND table_name = 'bot_rotation' AND index_name = 'uq_bot_rotation_step' AND column_name = 'strategy');
SET @bot_rotation_strategy_key_alter := IF(@bot_rotation_strategy_key = 0, 'ALTER TABLE `bot_rotation` DROP INDEX `uq_bot_rotation_step`, ADD UNIQUE KEY `uq_bot_rotation_step` (`strategy`, `spec_id`, `step_index`)', 'SELECT 1');
PREPARE bot_rotation_strategy_key_stmt FROM @bot_rotation_strategy_key_alter;
EXECUTE bot_rotation_strategy_key_stmt;
DEALLOCATE PREPARE bot_rotation_strategy_key_stmt;

-- Upgrade an existing bot_rotation_condition table created before the strategy key: the column, then the
-- primary key it belongs to.
SET @bot_rotation_cond_strategy_col := (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'strategy');
SET @bot_rotation_cond_strategy_alter := IF(@bot_rotation_cond_strategy_col = 0, 'ALTER TABLE `bot_rotation_condition` ADD COLUMN `strategy` VARCHAR(32) NOT NULL DEFAULT ''native'' FIRST', 'SELECT 1');
PREPARE bot_rotation_cond_strategy_stmt FROM @bot_rotation_cond_strategy_alter;
EXECUTE bot_rotation_cond_strategy_stmt;
DEALLOCATE PREPARE bot_rotation_cond_strategy_stmt;

SET @bot_rotation_cond_strategy_key := (SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND index_name = 'PRIMARY' AND column_name = 'strategy');
SET @bot_rotation_cond_strategy_key_alter := IF(@bot_rotation_cond_strategy_key = 0, 'ALTER TABLE `bot_rotation_condition` DROP PRIMARY KEY, ADD PRIMARY KEY (`strategy`, `spec_id`, `spell_id`)', 'SELECT 1');
PREPARE bot_rotation_cond_strategy_key_stmt FROM @bot_rotation_cond_strategy_key_alter;
EXECUTE bot_rotation_cond_strategy_key_stmt;
DEALLOCATE PREPARE bot_rotation_cond_strategy_key_stmt;

-- Upgrade an existing bot_rotation_condition table created before the out-of-melee range gate (roadmap item 221).
SET @bot_rotation_min_range := (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'min_range');
SET @bot_rotation_condition_range_alter := IF(@bot_rotation_min_range = 0, 'ALTER TABLE `bot_rotation_condition` ADD COLUMN `min_range` FLOAT NOT NULL DEFAULT 0 AFTER `target_casting`', 'SELECT 1');
PREPARE bot_rotation_condition_range_stmt FROM @bot_rotation_condition_range_alter;
EXECUTE bot_rotation_condition_range_stmt;
DEALLOCATE PREPARE bot_rotation_condition_range_stmt;

-- ... and the pile-on clause columns: with at least `pile_targets` hostile units within 10 yd of the step's
-- target, the step is also allowed while the bot is at or below `self_hp_max_pile` percent health.
SET @bot_rotation_pile_targets := (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'pile_targets');
SET @bot_rotation_condition_pile_alter := IF(@bot_rotation_pile_targets = 0, 'ALTER TABLE `bot_rotation_condition` ADD COLUMN `pile_targets` TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER `min_range`, ADD COLUMN `self_hp_max_pile` TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER `pile_targets`', 'SELECT 1');
PREPARE bot_rotation_condition_pile_stmt FROM @bot_rotation_condition_pile_alter;
EXECUTE bot_rotation_condition_pile_stmt;
DEALLOCATE PREPARE bot_rotation_condition_pile_stmt;

-- The strategies themselves: one row per strategy, the combat-policy half that is not a spell in a ladder.
-- Every column but the two flags is NULL-able, and NULL means "this strategy does not overrule it, take the
-- `Bot.Assist.*` config key" - so the conf still documents the default `native` plays.
CREATE TABLE IF NOT EXISTS `bot_strategy` (
  `name`                VARCHAR(32)      NOT NULL,
  `comment`             VARCHAR(255)     NOT NULL DEFAULT '',
  `threat_ceiling`      FLOAT            NULL,
  `threat_ceiling_aoe`  FLOAT            NULL,
  `hold_tank_swing`     TINYINT UNSIGNED NOT NULL DEFAULT 0,
  `wait_for_attack_ms`  INT              NULL,
  `peel_taunt`          TINYINT UNSIGNED NOT NULL DEFAULT 0,
  `out_of_melee_ladder` TINYINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Upgrade an existing character_bot_rotation table created before the per-bot strategy override.
SET @character_bot_rotation_strategy := (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'character_bot_rotation' AND column_name = 'strategy');
SET @character_bot_rotation_strategy_alter := IF(@character_bot_rotation_strategy = 0, 'ALTER TABLE `character_bot_rotation` ADD COLUMN `strategy` VARCHAR(32) NOT NULL DEFAULT '''' AFTER `spec_id`', 'SELECT 1');
PREPARE character_bot_rotation_strategy_stmt FROM @character_bot_rotation_strategy_alter;
EXECUTE character_bot_rotation_strategy_stmt;
DEALLOCATE PREPARE character_bot_rotation_strategy_stmt;
