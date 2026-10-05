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
  `world_x` FLOAT NOT NULL COMMENT 'world x on instance_map (z is resolved at runtime)',
  `world_y` FLOAT NOT NULL COMMENT 'world y on instance_map',
  `arrive_radius` FLOAT NOT NULL DEFAULT 6.0 COMMENT 'how close counts as arrived',
  `label` VARCHAR(96) NOT NULL DEFAULT '' COMMENT 'the boss/step name the point came from',
  `source` VARCHAR(32) NOT NULL DEFAULT 'compiled' COMMENT 'compiled | boss | entrance',
  PRIMARY KEY (`instance_map`,`ordinal`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
