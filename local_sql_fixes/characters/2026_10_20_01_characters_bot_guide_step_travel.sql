--
-- Player bots (local/out-of-tree): a guide step's travel options and resolved UiMap (roadmap item 746).
--
-- `loc_uimap` is the UiMap the step's `|goto` resolved through (compile_guides.py resolve_zone, or the
-- same step's donor row for `loc_source='inherited'`): the router's destination UiMap, instead of a
-- guess from the nearest travel node. NULL = a row with no zone-frame point.
-- `notravel` is Zygor's `|notravel` on the goal (Parser.lua:2234 waypoint_notravel -> Pointer.lua
-- direct=true -> LibRover Node.lua:146: one forced start->end link, flown if the zone is flyable).
-- `travelcfg` is the step's `|travelcfg <field>,<value>` / `|nohearth` (Parser.lua:2513-2520 ->
-- Waypoints.lua:226 LibRover cfgNodeStepOverride) as sorted `field=0|1` pairs, comma-joined; NULL = none.
--
-- Written by tools/guide-compiler/compile_guides.py; the data itself is licensed content and is not
-- committed. Idempotent on purpose: import-routes.sh re-applies every `*characters_bot_guide*.sql` on
-- each import, and the worldserver auto-updater applies the file once.
--

SET @has_column := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'bot_guide_step'
                      AND COLUMN_NAME = 'loc_uimap');
SET @stmt := IF(@has_column = 0,
                'ALTER TABLE `bot_guide_step` ADD COLUMN `loc_uimap` INT NULL AFTER `loc_source`',
                'DO 0');
PREPARE alter_bot_guide_step FROM @stmt;
EXECUTE alter_bot_guide_step;
DEALLOCATE PREPARE alter_bot_guide_step;

SET @has_column := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'bot_guide_step'
                      AND COLUMN_NAME = 'notravel');
SET @stmt := IF(@has_column = 0,
                'ALTER TABLE `bot_guide_step` ADD COLUMN `notravel` TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER `loc_uimap`',
                'DO 0');
PREPARE alter_bot_guide_step FROM @stmt;
EXECUTE alter_bot_guide_step;
DEALLOCATE PREPARE alter_bot_guide_step;

SET @has_column := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'bot_guide_step'
                      AND COLUMN_NAME = 'travelcfg');
SET @stmt := IF(@has_column = 0,
                'ALTER TABLE `bot_guide_step` ADD COLUMN `travelcfg` VARCHAR(128) NULL AFTER `notravel`',
                'DO 0');
PREPARE alter_bot_guide_step FROM @stmt;
EXECUTE alter_bot_guide_step;
DEALLOCATE PREPARE alter_bot_guide_step;
