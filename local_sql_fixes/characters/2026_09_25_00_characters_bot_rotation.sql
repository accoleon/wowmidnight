--
-- RETIRED 2026-09-30 (roadmap item 267): the `bot_strategy` table this file creates is dropped by
-- `sql/updates/characters/master/2026_09_30_24_characters_bot_strategy_retired.sql`; the strategy
-- policy and the ladder live in `bot_rotation_strategies` now. The definition below is inert - an
-- applied migration never re-runs - and is kept only as the record of how the table was shaped.
--
-- Player bots (local): class ability rotation tables (M4).
--
-- The *spell list* (`bot_rotation`) is derived from Blizzard's Single Button
-- Assistant data (`AssistedCombat*.db2`) and is compiled locally by
-- tools/rotation-compiler/compile_rotations.py into build/rotation/rotations.sql,
-- then imported by tools/rotation-compiler/import-rotations.sh. That data is
-- NOT committed to the repository; only this schema is, plus the hand-authored
-- condition layer (`bot_rotation_condition`) and class defaults
-- (`bot_rotation_spec`).
--
--   bot_rotation            ordered spell priority list per specialization,
--                           per strategy
--   bot_rotation_condition  hand-authored gates for individual spells
--   bot_rotation_spec       default rotation spec per class
--   character_bot_rotation  per-character persisted override (spec + strategy)
--   bot_strategy            the strategies and their combat-policy rules
--
-- Idempotent: safe for the worldserver auto-updater to re-apply.

CREATE TABLE IF NOT EXISTS `bot_rotation` (
  `id`         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `spec_id`    INT UNSIGNED NOT NULL,
  `step_index` INT UNSIGNED NOT NULL,
  `spell_id`   INT UNSIGNED NOT NULL,
  -- Character level at which the spell becomes available. Baseline class
  -- abilities use their real SkillLineAbility/SpellLevels level; spec/talent
  -- abilities are floored at the specialization unlock level (10).
  `min_level`  TINYINT UNSIGNED NOT NULL DEFAULT 1,
  -- Which strategy this step belongs to (roadmap item 221). `native` is the
  -- compiled Single Button Assistant ladder (tools/rotation-compiler, which
  -- replaces only its own rows); any other value is a hand-authored ladder.
  `strategy`   VARCHAR(32) NOT NULL DEFAULT 'native',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_bot_rotation_step` (`strategy`, `spec_id`, `step_index`),
  KEY `idx_bot_rotation_spell` (`spell_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Upgrade an existing bot_rotation table created before level gating (MySQL has
-- no ADD COLUMN IF NOT EXISTS).
SET @bot_rotation_min_level := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation' AND column_name = 'min_level');
SET @bot_rotation_alter := IF(@bot_rotation_min_level = 0,
  'ALTER TABLE `bot_rotation` ADD COLUMN `min_level` TINYINT UNSIGNED NOT NULL DEFAULT 1 AFTER `spell_id`',
  'SELECT 1');
PREPARE bot_rotation_stmt FROM @bot_rotation_alter;
EXECUTE bot_rotation_stmt;
DEALLOCATE PREPARE bot_rotation_stmt;

-- Upgrade an existing bot_rotation table created before the strategy key
-- (roadmap item 221). Every existing row is the compiled ladder, i.e. `native`.
SET @bot_rotation_strategy_col := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation' AND column_name = 'strategy');
SET @bot_rotation_strategy_alter := IF(@bot_rotation_strategy_col = 0,
  'ALTER TABLE `bot_rotation` ADD COLUMN `strategy` VARCHAR(32) NOT NULL DEFAULT ''native'' AFTER `spell_id`',
  'SELECT 1');
PREPARE bot_rotation_strategy_stmt FROM @bot_rotation_strategy_alter;
EXECUTE bot_rotation_strategy_stmt;
DEALLOCATE PREPARE bot_rotation_strategy_stmt;

-- ... and into the step key, so two strategies can each carry the step indexes
-- they want (the ladder is a priority list per strategy).
SET @bot_rotation_strategy_key := (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation'
    AND index_name = 'uq_bot_rotation_step' AND column_name = 'strategy');
SET @bot_rotation_strategy_key_alter := IF(@bot_rotation_strategy_key = 0,
  'ALTER TABLE `bot_rotation` DROP INDEX `uq_bot_rotation_step`, ADD UNIQUE KEY `uq_bot_rotation_step` (`strategy`, `spec_id`, `step_index`)',
  'SELECT 1');
PREPARE bot_rotation_strategy_key_stmt FROM @bot_rotation_strategy_key_alter;
EXECUTE bot_rotation_strategy_key_stmt;
DEALLOCATE PREPARE bot_rotation_strategy_key_stmt;

CREATE TABLE IF NOT EXISTS `bot_rotation_condition` (
  -- The strategy the row belongs to (roadmap item 221), first because it is the
  -- key: the same (spec, spell) may be gated differently by two strategies.
  `strategy`            VARCHAR(32)      NOT NULL DEFAULT 'native',
  `spec_id`             INT UNSIGNED     NOT NULL,
  `spell_id`            INT UNSIGNED     NOT NULL,
  -- 0 = none, 1 = current victim, 2 = self, 3 = a party member that needs the
  -- spell (roadmap item 96: the healer's target - the tank first, else the lowest
  -- health; `BotRotationMgr::ResolvePartyHealTarget` applies the band in
  -- `target_hp_max` and the "already healed" aura in `target_aura_missing`, and
  -- only the party's healer inside an instance can reach the kind)
  `target_type`         TINYINT UNSIGNED NOT NULL DEFAULT 1,
  -- Hostile units within 10y of the target (0 / 255 = no gate)
  `min_targets`         TINYINT UNSIGNED NOT NULL DEFAULT 0,
  `max_targets`         TINYINT UNSIGNED NOT NULL DEFAULT 255,
  -- Aura requirements (0 = no requirement). The stack columns are the minimum
  -- stack count of that aura (0 = only require the aura to be present).
  `self_aura`           INT UNSIGNED     NOT NULL DEFAULT 0,
  `self_aura_stacks`    TINYINT UNSIGNED NOT NULL DEFAULT 0,
  -- Aura *timer* windows (roadmap item 2's remaining half): 0 = no constraint,
  -- otherwise the aura named above must have at most this many milliseconds left
  -- (read from the aura's own countdown, `Aura::GetDuration()`), so a row can
  -- express "Cast {470057} when {188389} has 6 seconds or less remaining". The
  -- window refines the presence column: an absent aura holds the step closed,
  -- exactly like the stack columns.
  `self_aura_remaining_max_ms`   INT UNSIGNED NOT NULL DEFAULT 0,
  `self_aura_missing`   INT UNSIGNED     NOT NULL DEFAULT 0,
  `target_aura`         INT UNSIGNED     NOT NULL DEFAULT 0,
  `target_aura_stacks`  TINYINT UNSIGNED NOT NULL DEFAULT 0,
  `target_aura_remaining_max_ms` INT UNSIGNED NOT NULL DEFAULT 0,
  `target_aura_missing` INT UNSIGNED     NOT NULL DEFAULT 0,
  -- Health-percent windows (100 / 0 = no gate)
  `target_hp_max`       TINYINT UNSIGNED NOT NULL DEFAULT 100,
  `target_hp_min`       TINYINT UNSIGNED NOT NULL DEFAULT 0,
  `self_hp_max`         TINYINT UNSIGNED NOT NULL DEFAULT 100,
  `self_hp_min`         TINYINT UNSIGNED NOT NULL DEFAULT 0,
  -- Primary power (rage/energy/...) threshold (0 = no gate)
  `min_power`           SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `max_power`           SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  -- 1 = the victim must be casting an interruptible spell right now (interrupts)
  `target_casting`      TINYINT UNSIGNED NOT NULL DEFAULT 0,
  -- Out-of-melee gate (roadmap item 221): the step only fires while the bot is at
  -- least this many yards from its own target (`BotRotationCondition::MinRange`).
  -- Voidspark's ranged engage (`Heroic Throw`) and gap closers (`Charge`,
  -- `Intercept`) carry it; 0 = no gate.
  `min_range`           FLOAT            NOT NULL DEFAULT 0,
  -- The pile-on OR clause (roadmap item 221): with at least `pile_targets`
  -- hostile units within 10 yd of the step's target, the step is *also* allowed
  -- while the bot is at or below `self_hp_max_pile` percent health - the second
  -- window beside the (AND-ed) `self_hp_max` one. Voidspark's pre-emptive
  -- cooldowns are exactly this shape: "Shield Wall at <= 35 %, or a heavy pile
  -- while HP is still high". 0 = no such clause.
  `pile_targets`        TINYINT UNSIGNED NOT NULL DEFAULT 0,
  `self_hp_max_pile`    TINYINT UNSIGNED NOT NULL DEFAULT 0,
  -- 0 = any time, 1 = in combat only, 2 = out of combat only
  `in_combat`           TINYINT UNSIGNED NOT NULL DEFAULT 1,
  `enabled`             TINYINT UNSIGNED NOT NULL DEFAULT 1,
  PRIMARY KEY (`strategy`, `spec_id`, `spell_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Upgrade an existing bot_rotation_condition table created before the interrupt
-- gate.
SET @bot_rotation_target_casting := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'target_casting');
SET @bot_rotation_condition_alter := IF(@bot_rotation_target_casting = 0,
  'ALTER TABLE `bot_rotation_condition` ADD COLUMN `target_casting` TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER `max_power`',
  'SELECT 1');
PREPARE bot_rotation_condition_stmt FROM @bot_rotation_condition_alter;
EXECUTE bot_rotation_condition_stmt;
DEALLOCATE PREPARE bot_rotation_condition_stmt;

-- Upgrade an existing bot_rotation_condition table created before the aura stack
-- gates (ClassCodex stack rows: "Cast {30455} if you have 2 stacks of {112965}").
SET @bot_rotation_self_aura_stacks := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'self_aura_stacks');
SET @bot_rotation_condition_stack_alter := IF(@bot_rotation_self_aura_stacks = 0,
  'ALTER TABLE `bot_rotation_condition` ADD COLUMN `self_aura_stacks` TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER `self_aura`',
  'SELECT 1');
PREPARE bot_rotation_condition_stack_stmt FROM @bot_rotation_condition_stack_alter;
EXECUTE bot_rotation_condition_stack_stmt;
DEALLOCATE PREPARE bot_rotation_condition_stack_stmt;

SET @bot_rotation_target_aura_stacks := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'target_aura_stacks');
SET @bot_rotation_condition_target_stack_alter := IF(@bot_rotation_target_aura_stacks = 0,
  'ALTER TABLE `bot_rotation_condition` ADD COLUMN `target_aura_stacks` TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER `target_aura`',
  'SELECT 1');
PREPARE bot_rotation_condition_target_stack_stmt FROM @bot_rotation_condition_target_stack_alter;
EXECUTE bot_rotation_condition_target_stack_stmt;
DEALLOCATE PREPARE bot_rotation_condition_target_stack_stmt;

-- Upgrade an existing bot_rotation_condition table created before the aura timer
-- gates (ClassCodex window rows: "Cast {470057} when {188389} has 6 seconds or
-- less remaining").
SET @bot_rotation_self_aura_remaining := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'self_aura_remaining_max_ms');
SET @bot_rotation_condition_self_timer_alter := IF(@bot_rotation_self_aura_remaining = 0,
  'ALTER TABLE `bot_rotation_condition` ADD COLUMN `self_aura_remaining_max_ms` INT UNSIGNED NOT NULL DEFAULT 0 AFTER `self_aura_stacks`',
  'SELECT 1');
PREPARE bot_rotation_condition_self_timer_stmt FROM @bot_rotation_condition_self_timer_alter;
EXECUTE bot_rotation_condition_self_timer_stmt;
DEALLOCATE PREPARE bot_rotation_condition_self_timer_stmt;

SET @bot_rotation_target_aura_remaining := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'target_aura_remaining_max_ms');
SET @bot_rotation_condition_target_timer_alter := IF(@bot_rotation_target_aura_remaining = 0,
  'ALTER TABLE `bot_rotation_condition` ADD COLUMN `target_aura_remaining_max_ms` INT UNSIGNED NOT NULL DEFAULT 0 AFTER `target_aura_stacks`',
  'SELECT 1');
PREPARE bot_rotation_condition_target_timer_stmt FROM @bot_rotation_condition_target_timer_alter;
EXECUTE bot_rotation_condition_target_timer_stmt;
DEALLOCATE PREPARE bot_rotation_condition_target_timer_stmt;

-- Upgrade an existing bot_rotation_condition table created before the strategy
-- key (roadmap item 221): the column, then the primary key it belongs to.
SET @bot_rotation_cond_strategy_col := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'strategy');
SET @bot_rotation_cond_strategy_alter := IF(@bot_rotation_cond_strategy_col = 0,
  'ALTER TABLE `bot_rotation_condition` ADD COLUMN `strategy` VARCHAR(32) NOT NULL DEFAULT ''native'' FIRST',
  'SELECT 1');
PREPARE bot_rotation_cond_strategy_stmt FROM @bot_rotation_cond_strategy_alter;
EXECUTE bot_rotation_cond_strategy_stmt;
DEALLOCATE PREPARE bot_rotation_cond_strategy_stmt;

SET @bot_rotation_cond_strategy_key := (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition'
    AND index_name = 'PRIMARY' AND column_name = 'strategy');
SET @bot_rotation_cond_strategy_key_alter := IF(@bot_rotation_cond_strategy_key = 0,
  'ALTER TABLE `bot_rotation_condition` DROP PRIMARY KEY, ADD PRIMARY KEY (`strategy`, `spec_id`, `spell_id`)',
  'SELECT 1');
PREPARE bot_rotation_cond_strategy_key_stmt FROM @bot_rotation_cond_strategy_key_alter;
EXECUTE bot_rotation_cond_strategy_key_stmt;
DEALLOCATE PREPARE bot_rotation_cond_strategy_key_stmt;

-- Upgrade an existing bot_rotation_condition table created before the
-- out-of-melee range gate (roadmap item 221).
SET @bot_rotation_min_range := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'min_range');
SET @bot_rotation_condition_range_alter := IF(@bot_rotation_min_range = 0,
  'ALTER TABLE `bot_rotation_condition` ADD COLUMN `min_range` FLOAT NOT NULL DEFAULT 0 AFTER `target_casting`',
  'SELECT 1');
PREPARE bot_rotation_condition_range_stmt FROM @bot_rotation_condition_range_alter;
EXECUTE bot_rotation_condition_range_stmt;
DEALLOCATE PREPARE bot_rotation_condition_range_stmt;

-- ... and the pile-on clause columns (roadmap item 221).
SET @bot_rotation_pile_targets := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_rotation_condition' AND column_name = 'pile_targets');
SET @bot_rotation_condition_pile_alter := IF(@bot_rotation_pile_targets = 0,
  'ALTER TABLE `bot_rotation_condition` ADD COLUMN `pile_targets` TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER `min_range`, ADD COLUMN `self_hp_max_pile` TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER `pile_targets`',
  'SELECT 1');
PREPARE bot_rotation_condition_pile_stmt FROM @bot_rotation_condition_pile_alter;
EXECUTE bot_rotation_condition_pile_stmt;
DEALLOCATE PREPARE bot_rotation_condition_pile_stmt;

-- The strategies themselves (roadmap item 221): one row per strategy, the
-- combat-policy half that is not a spell in a ladder. Every column but the three
-- flags is NULL-able, and NULL means "this strategy does not overrule it, take
-- the `Bot.Assist.*` config key" - so the conf still documents the default the
-- `native` strategy plays, and a strategy overrules only where it decided to.
--
--   threat_ceiling        Bot.Assist.ThreatCeiling (one enemy)
--   threat_ceiling_aoe    Bot.Assist.ThreatCeilingAoe (several at once)
--   wait_for_attack_ms    Bot.Assist.WaitForAttack (the pull grace)
--   hold_tank_swing       whether the ceiling also holds the tank (0 on both)
--   peel_taunt            the engine's class-taunt peel (`BotAI::TryTankTaunt`)
--   out_of_melee_ladder   run the ladder while out of melee reach of the victim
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

CREATE TABLE IF NOT EXISTS `bot_rotation_spec` (
  `class`   TINYINT UNSIGNED NOT NULL,
  `spec_id` INT UNSIGNED     NOT NULL,
  `comment` VARCHAR(64)      NOT NULL DEFAULT '',
  PRIMARY KEY (`class`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `character_bot_rotation` (
  `guid`     BIGINT UNSIGNED NOT NULL,
  `spec_id`  INT UNSIGNED    NOT NULL DEFAULT 0,
  -- The per-bot strategy override (roadmap item 221): '' = follow
  -- `Bot.Rotation.Strategy`. It lives in the same row as the spec because the two
  -- are one operator decision (".bots rotation"/".bots strategy").
  `strategy` VARCHAR(32)     NOT NULL DEFAULT '',
  PRIMARY KEY (`guid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Upgrade an existing character_bot_rotation table created before the strategy
-- override.
SET @character_bot_rotation_strategy := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'character_bot_rotation' AND column_name = 'strategy');
SET @character_bot_rotation_strategy_alter := IF(@character_bot_rotation_strategy = 0,
  'ALTER TABLE `character_bot_rotation` ADD COLUMN `strategy` VARCHAR(32) NOT NULL DEFAULT '''' AFTER `spec_id`',
  'SELECT 1');
PREPARE character_bot_rotation_strategy_stmt FROM @character_bot_rotation_strategy_alter;
EXECUTE character_bot_rotation_strategy_stmt;
DEALLOCATE PREPARE character_bot_rotation_strategy_stmt;

-- Default rotation spec per class, used when the bot's real specialization has
-- no compiled rotation.
--
-- This is the *normal* case for every bot: bots never open the specialization
-- UI, so `characters.primarySpecialization` stays at the class's pre-spec
-- "initial" specialization (1444-1465; warrior 1446, mage 1449, ...). Those
-- initial specs ship no Single Button Assistant list, so without a row here
-- `BotRotationMgr::GetRotationSpec` returns 0, `UpdateBot` bails out, no spells
-- are taught and the bot is auto-attack-only from level 10 (BASELINE_MAX_LEVEL)
-- upwards. Every playable class therefore needs a row.
--
-- The pick is a single-target/leveling-friendly DPS spec per class; talent
-- gating is not modelled (see tools/rotation-compiler/README.md). These are our
-- own choices, not Blizzard data.
DELETE FROM `bot_rotation_spec`;
INSERT INTO `bot_rotation_spec` (`class`, `spec_id`, `comment`) VALUES
( 1,   72, 'warrior -> Fury'),
( 2,   70, 'paladin -> Retribution'),
( 3,  253, 'hunter -> Beast Mastery'),
( 4,  259, 'rogue -> Assassination'),
( 5,  258, 'priest -> Shadow'),
( 6,  251, 'death knight -> Frost'),
( 7,  262, 'shaman -> Elemental'),
( 8,   64, 'mage -> Frost'),
( 9,  265, 'warlock -> Affliction'),
(10,  269, 'monk -> Windwalker'),
(11,  103, 'druid -> Feral'),
(12,  577, 'demon hunter -> Havoc'),
(13, 1467, 'evoker -> Devastation');

-- Hand-authored condition layer. The spell list itself is imported separately;
-- these rows only gate the Fury abilities. Spells without a row fall back to
-- "positive -> self / otherwise -> current victim, in combat".
-- Scoped to the spells this file owns: the generated rotations_utility.sql owns the
-- interrupt/defensive rows for the same specs and must not be wiped by a re-apply
-- (the worldserver updater re-applies this file on change, the generated one is
-- imported by tools/rotation-compiler/import-rotations.sh).
DELETE FROM `bot_rotation_condition`
  WHERE `strategy` = 'native' AND `spec_id` = 72 AND `spell_id` IN (6673, 6343, 190411, 1719, 107574, 184367, 227847, 5308);
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`, `self_aura`, `self_aura_missing`,
   `target_aura`, `target_aura_missing`, `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `in_combat`) VALUES
  -- Battle Shout: keep up at all times, self buff.
  (72,   6673, 2,   0, 255, 0,   6673, 0, 0, 100, 0, 100, 0,   0, 0, 0),
  -- Thunder Clap / Whirlwind: cleave only (2+ enemies).
  (72,   6343, 1,   2, 255, 0,      0, 0, 0, 100, 0, 100, 0,   0, 0, 1),
  (72, 190411, 1,   2, 255, 0,      0, 0, 0, 100, 0, 100, 0,   0, 0, 1),
  -- Recklessness / Avatar: offensive cooldowns, one application each.
  (72,   1719, 2,   0, 255, 0,   1719, 0, 0, 100, 0, 100, 0,   0, 0, 1),
  (72, 107574, 2,   0, 255, 0, 107574, 0, 0, 100, 0, 100, 0,   0, 0, 1),
  -- Rampage: spend rage at 80+.
  (72, 184367, 1,   0, 255, 0,      0, 0, 0, 100, 0, 100, 0,  80, 0, 1),
  -- Bladestorm: cleave cooldown.
  (72, 227847, 1,   2, 255, 0,      0, 0, 0, 100, 0, 100, 0,   0, 0, 1),
  -- Execute: only under the Fury execute threshold.
  (72,   5308, 1,   0, 255, 0,      0, 0, 0,  35, 0, 100, 0,   0, 0, 1);

-- Shadow priest (258): from the ClassCodex prose drafts
-- (tools/rotation-compiler/compile_classcodex.py, roadmap item 2), reviewed and
-- kept only where the gate does not depend on a talent the bot cannot have.
--   "Cast {32379} if any pet is active or the target is below 20% health."
--      -> Shadow Word: Death is an execute; without the gate the bot spends it at
--         full health (and it hurts the caster).
--   "Keep {34914} and {589} active" is *not* gated here: the engine's default DoT
--      gate (patch 0037) already refreshes a running aura near its expiry, and a
--      `target_aura_missing` row would be worse (it would wait for the aura to
--      drop completely).
-- The remaining drafts (proc/aura windows, hero-talent steps, charge capping) are
-- review-only: a proc aura a talent-less bot never gets would disable the ability.
DELETE FROM `bot_rotation_condition` WHERE `strategy` = 'native' AND `spec_id` = 258 AND `spell_id` IN (32379);
INSERT INTO `bot_rotation_condition`
  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`, `self_aura`, `self_aura_missing`,
   `target_aura`, `target_aura_missing`, `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,
   `min_power`, `max_power`, `in_combat`) VALUES
  (258, 32379, 1, 0, 255, 0, 0, 0, 0, 20, 0, 100, 0, 0, 0, 1);
