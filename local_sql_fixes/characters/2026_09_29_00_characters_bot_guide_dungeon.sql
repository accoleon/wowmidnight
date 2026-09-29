-- The *dungeon* half of the compiled guide data (roadmap item 49's guide slice).
--
-- The leveling guides answer "where does this bot level next"; a dungeon guide
-- answers "which instance is this, in what order are its bosses, where do I
-- stand, and what does my role have to watch out for". `bot_guide_step` already
-- carries the interaction lines (`kill <Boss>##<npcId>`, `talk`, `click`, `use`)
-- and `bot_guide_map` the selection; what was missing is the *instance* key
-- (the guide is selected by level band today, with no map/instance column
-- anywhere) and the role-tagged tactic lines Zygor writes next to each boss.
--
-- This migration adds:
--   * `bot_guide_step.instance_map` - the instance's own map id (90 for
--     Gnomeregan). The guide's `|goto <zone>/<floor>` coordinates resolve onto
--     it: the compiler resolves the zone's `UiMapAssignment` (via
--     dev-tools/wowdb2) to that map, and also stores the *world* x/y it converts
--     to (`world_x`/`world_y`), so the runtime never re-derives the geometry;
--   * `bot_guide_step.floor` - Zygor's floor index inside the dungeon
--     (`|goto Gnomeregan/3` is floor 3), preserved as data because the floors
--     are separate client maps over one instance map;
--   * `bot_guide_step.role` + `.tip` - a role-annotated tactic line
--     (`_TANK/DAMAGE:_` / `|grouprole TANK or DAMAGE` / `|tip ... |grouprole
--     HEALER`), the text kept verbatim so a bot holding that role can act on it
--     (or at least say it);
--   * `bot_guide_step.outcome_id` - the outcome the guide names
--     (`Defeat Grubbis |scenariogoal 24958`, `... |scenariostage 1`);
--   * `bot_guide_step.arrive_radius` - the arrival tolerance Zygor writes after
--     the coordinate (`|goto Gnomeregan/1 72.60,69.50 < 8`);
--   * `bot_dungeon_guide` - one row per dungeon guide: which instance map it is
--     for, its map/zone name, the floor UiMap ids, its band and how many bosses
--     its body names. This is the "which guide for this instance map" key the
--     runtime asks when a party is inside an instance.
--
-- Idempotent: safe for the worldserver auto-updater (and for
-- tools/guide-compiler/import-routes.sh, which applies every
-- `*characters_bot_guide*.sql`) to re-apply.
--
-- The *data* is derived from the licensed Zygor guide addon and is never
-- committed; only this schema is (see docs/bot-questing-strategy.md).

-- instance_map: the instance map the guide's coordinates resolve onto.
SET @bot_guide_step_instance_map := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'instance_map');
SET @bot_guide_step_alter := IF(@bot_guide_step_instance_map = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `instance_map` INT UNSIGNED NULL AFTER `coord_map`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- floor: Zygor's floor index inside the dungeon (`|goto Gnomeregan/3`).
SET @bot_guide_step_floor := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'floor');
SET @bot_guide_step_alter := IF(@bot_guide_step_floor = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `floor` TINYINT UNSIGNED NULL AFTER `instance_map`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- world_x / world_y: the `|goto` percentage converted to world coordinates on
-- `instance_map` (the conversion the client does with `UiMapAssignment`, done
-- once at compile time because the floors are separate client maps).
SET @bot_guide_step_world_x := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'world_x');
SET @bot_guide_step_alter := IF(@bot_guide_step_world_x = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `world_x` FLOAT NULL AFTER `floor`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

SET @bot_guide_step_world_y := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'world_y');
SET @bot_guide_step_alter := IF(@bot_guide_step_world_y = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `world_y` FLOAT NULL AFTER `world_x`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- arrive_radius: the tolerance the guide writes after the coordinate
-- (`|goto Gnomeregan/1 72.60,69.50 < 8`), 0 = the guide names none.
SET @bot_guide_step_arrive := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'arrive_radius');
SET @bot_guide_step_alter := IF(@bot_guide_step_arrive = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `arrive_radius` FLOAT NULL AFTER `world_y`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- role: TANK / HEALER / DAMAGE / EVERYONE - the role a tactic line is addressed
-- to (`|grouprole TANK or DAMAGE`, `_HEALER_`), NULL when the line is general.
SET @bot_guide_step_role := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'role');
SET @bot_guide_step_alter := IF(@bot_guide_step_role = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `role` VARCHAR(16) NULL AFTER `arrive_radius`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- tip: the tactic text of that line, verbatim.
SET @bot_guide_step_tip := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'tip');
SET @bot_guide_step_alter := IF(@bot_guide_step_tip = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `tip` VARCHAR(512) NULL AFTER `role`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- outcome_id: the scenario goal/stage id the guide names for the step's outcome
-- (`Defeat Grubbis |scenariogoal 24958`).
SET @bot_guide_step_outcome := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step' AND column_name = 'outcome_id');
SET @bot_guide_step_alter := IF(@bot_guide_step_outcome = 0,
  'ALTER TABLE `bot_guide_step` ADD COLUMN `outcome_id` INT UNSIGNED NULL AFTER `tip`',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- ... and its index, in the same idempotent shape (MySQL has no
-- `CREATE INDEX IF NOT EXISTS`).
SET @bot_guide_step_map_idx := (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE() AND table_name = 'bot_guide_step'
    AND index_name = 'idx_bot_guide_step_instance_map');
SET @bot_guide_step_alter := IF(@bot_guide_step_map_idx = 0,
  'CREATE INDEX `idx_bot_guide_step_instance_map` ON `bot_guide_step` (`instance_map`)',
  'SELECT 1');
PREPARE bot_guide_step_stmt FROM @bot_guide_step_alter;
EXECUTE bot_guide_step_stmt;
DEALLOCATE PREPARE bot_guide_step_stmt;

-- One row per *dungeon* guide: the instance-map key the runtime asks for when a
-- party stands inside an instance ("which guide is this map's?"). Derived by the
-- compiler from the guide's own `|goto` zone/floor coordinates and the client's
-- `UiMapAssignment` rows (which is where the instance map id comes from - the
-- guides name a UiMap id, e.g. `mapid=226`, not the map).
CREATE TABLE IF NOT EXISTS `bot_dungeon_guide` (
  `instance_map` INT UNSIGNED      NOT NULL,
  `source`       VARCHAR(16)       NOT NULL DEFAULT 'zygor',
  `guide`        VARCHAR(255)      NOT NULL,
  `map_name`     VARCHAR(64)       NOT NULL,
  `ui_maps`      VARCHAR(64)       NOT NULL DEFAULT '',
  `floors`       TINYINT UNSIGNED  NOT NULL DEFAULT 0,
  `faction`      VARCHAR(16)       NOT NULL DEFAULT 'Both',
  `level_min`    SMALLINT UNSIGNED NULL,
  `level_max`    SMALLINT UNSIGNED NULL,
  -- How many boss steps the guide's body carries (the kill/defeat lines), so a
  -- run can say how far into the instance it is without walking the steps.
  `boss_count`   SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (`instance_map`, `source`, `guide`),
  KEY `idx_bot_dungeon_guide_key` (`source`, `guide`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
