-- Schema for the bot guide route data (M2 groundwork).
--
-- The *data* loaded into bot_guide_step is derived from the licensed Zygor /
-- RestedXP guide addons that ship with the game client. It is compiled locally
-- by tools/guide-compiler/compile_guides.py into build/guide-routes/routes.sql
-- and imported by tools/guide-compiler/import-routes.sh. That data is NOT
-- committed to the repository; only this schema is (see
-- docs/bot-questing-strategy.md, licensing rule).
--
-- Idempotent: safe for the worldserver auto-updater to re-apply.

CREATE TABLE IF NOT EXISTS `bot_guide_step` (
  `id`              INT UNSIGNED     NOT NULL,
  `source`          VARCHAR(16)      NOT NULL,
  `guide`           VARCHAR(255)     NOT NULL,
  `faction`         VARCHAR(16)      NOT NULL DEFAULT 'Both',
  `level_min`       SMALLINT UNSIGNED NULL,
  `level_max`       SMALLINT UNSIGNED NULL,
  `step_order`      INT UNSIGNED     NOT NULL,
  `action`          VARCHAR(32)      NOT NULL,
  `quest_id`        INT              NULL,
  `objective_index` INT              NULL,
  -- The item a `use` step names (`use the Milly's Fire Extinguisher##58362`); the
  -- runtime prefers it over scanning the bags. A `cast` step's `##` is a *spell*
  -- id and is deliberately not mapped here.
  `item_id`         INT UNSIGNED     NULL,
  -- The gameobject a `click` step clicks (`click Kurzen Cage##4154`, compiled into
  -- gameobject 204828): the controller walks to it and uses it. Zygor's own id is
  -- resolved against `gameobject_template` at compile time - it may be a Cata-era
  -- id the world no longer has - and the controller checks the entry again before
  -- it walks anywhere.
  `gameobject_id`   INT UNSIGNED     NULL,
  `npc_id`          INT UNSIGNED     NULL,
  `npc_name`        VARCHAR(255)     NULL,
  `coord_frame`     VARCHAR(16)      NULL,
  `coord_map`       VARCHAR(64)      NULL,
  `x`               FLOAT            NULL,
  `y`               FLOAT            NULL,
  -- Zygor's `|noway` marker: the step must not be walked (the guide expects a
  -- flight path, portal or boat to cover it). The controller refuses the walk
  -- mode for such a step and demands an actionable one from `BotTravelMgr`.
  `no_walk`         TINYINT(1)       NOT NULL DEFAULT 0,
  -- Zygor's `|invehicle` marker (roadmap item 84): the guide expects a vehicle
  -- or a client scene to carry the bot (`Begin the Mind Vision |invehicle`,
  -- `Begin Flying to Suramar |invehicle`). The framework drives no vehicle and
  -- runs no scene, so the controller *skips* such a step instead of walking its
  -- point - walking a leg the guide meant to be ridden is what spent a whole
  -- travel budget on it. The marker survives compilation so the controller can
  -- tell the two apart.
  `in_vehicle`      TINYINT(1)       NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `idx_bot_guide_step_guide` (`source`, `guide`, `step_order`),
  KEY `idx_bot_guide_step_quest` (`quest_id`),
  KEY `idx_bot_guide_step_npc`   (`npc_id`),
  KEY `idx_bot_guide_step_action`(`action`),
  KEY `idx_bot_guide_step_level` (`level_min`, `level_max`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Upgrade a table created before the item id was carried (MySQL has no
-- ADD COLUMN IF NOT EXISTS).
SET @bot_guide_step_item_id := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'item_id');
SET @bot_guide_step_alter := IF(@bot_guide_step_item_id = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `item_id` INT UNSIGNED NULL AFTER `objective_index`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- Same for the `|noway` travel marker.
SET @bot_guide_step_no_walk := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'no_walk');
SET @bot_guide_step_alter := IF(@bot_guide_step_no_walk = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `no_walk` TINYINT(1) NOT NULL DEFAULT 0 AFTER `y`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- Same for the gameobject a `click` step clicks (roadmap item 103).
SET @bot_guide_step_gameobject_id := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'gameobject_id');
SET @bot_guide_step_alter := IF(@bot_guide_step_gameobject_id = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `gameobject_id` INT UNSIGNED NULL AFTER `item_id`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- Same for Zygor's `|invehicle` vehicle/scene marker (roadmap item 84).
SET @bot_guide_step_in_vehicle := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'in_vehicle');
SET @bot_guide_step_alter := IF(@bot_guide_step_in_vehicle = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `in_vehicle` TINYINT(1) NOT NULL DEFAULT 0 AFTER `no_walk`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;