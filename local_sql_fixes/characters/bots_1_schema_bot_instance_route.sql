CREATE TABLE IF NOT EXISTS `bot_instance_route` (
  `instance_map` int unsigned NOT NULL COMMENT 'the instance map the waypoints lie on',
  `ordinal` int unsigned NOT NULL COMMENT 'order along the route, 0-based',
  `world_x` float NOT NULL COMMENT 'world x on instance_map',
  `world_y` float NOT NULL COMMENT 'world y on instance_map',
  `world_z` float DEFAULT NULL COMMENT 'the floor the point lies on (NULL = unknown: arrival is judged in 2D)',
  `arrive_radius` float NOT NULL DEFAULT '6' COMMENT 'how close counts as arrived',
  `label` varchar(96) NOT NULL DEFAULT '' COMMENT 'the boss/step name the point came from',
  `source` varchar(32) NOT NULL DEFAULT 'compiled' COMMENT 'compiled | boss | entrance',
  PRIMARY KEY (`instance_map`,`ordinal`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
