-- Roadmap item 49: the instance route/waypoint layer beyond the compiled guide's own points.
--
-- The compiled Zygor guide (`bot_guide_step`'s dungeon columns) gives a run a boss order
-- and the points the guide names. A run that has exhausted them - or a map with no
-- compiled guide at all - had nothing but a 60 yd search around the party and froze where
-- it stood (`holds the run: no fightable creature within 60 yd ... the search is a radius
-- around the party, not a route through the instance`).
--
-- This table is the *authored skeleton* that fills that gap: one ordered waypoint list per
-- instance map, emitted by tools/guide-compiler from the guide's own positioned steps and
-- from each named boss's spawn on the map (`world.creature`), so the run can keep
-- advancing. The runtime routing layer (`BotDungeonMgr`, gated by
-- `Bot.Dungeon.Route.Enabled`) follows these rows when it has no compiled guide order left;
-- a map with no rows here falls back to the map-wide nearest live spawn anchor, so no run
-- stalls at the end of its guide.
--
-- Only the schema is committed: the rows are derived from the licensed Zygor addon and are
-- never committed (see docs/bot-questing-strategy.md). Idempotent, so the worldserver
-- auto-updater and tools/guide-compiler/import-routes.sh can both re-apply it.
CREATE TABLE IF NOT EXISTS `bot_instance_route` (
  `instance_map` INT UNSIGNED NOT NULL COMMENT 'the instance map the waypoints lie on',
  `ordinal` INT UNSIGNED NOT NULL COMMENT 'order along the route, 0-based',
  `world_x` FLOAT NOT NULL COMMENT 'world x on instance_map',
  `world_y` FLOAT NOT NULL COMMENT 'world y on instance_map',
  `world_z` FLOAT NULL COMMENT 'the floor the point lies on (NULL = unknown: arrival is judged in 2D)',
  `arrive_radius` FLOAT NOT NULL DEFAULT 6.0 COMMENT 'how close counts as arrived',
  `label` VARCHAR(96) NOT NULL DEFAULT '' COMMENT 'the boss/step name the point came from',
  `source` VARCHAR(32) NOT NULL DEFAULT 'compiled' COMMENT 'compiled | boss | entrance',
  PRIMARY KEY (`instance_map`,`ordinal`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- The point's floor (a boss row: its spawn's z; a compiled row naming a creature: that creature's nearest spawn; an
-- entrance row: the entrance's teleport target), so the run's arrival at a row checks the floor as well as the 2D
-- radius. Added to a table created before the column existed.
SET @has_column := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'bot_instance_route'
                      AND COLUMN_NAME = 'world_z');
SET @stmt := IF(@has_column = 0,
                'ALTER TABLE `bot_instance_route` ADD COLUMN `world_z` FLOAT NULL COMMENT ''the floor the point lies on (NULL = unknown: arrival is judged in 2D)'' AFTER `world_y`',
                'DO 0');
PREPARE alter_bot_instance_route FROM @stmt;
EXECUTE alter_bot_instance_route;
DEALLOCATE PREPARE alter_bot_instance_route;
