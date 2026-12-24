CREATE TABLE IF NOT EXISTS `bot_gear_stat_weight` (
  `spec_id` int unsigned NOT NULL,
  `stat_key` varchar(32) NOT NULL,
  `weight` float NOT NULL,
  PRIMARY KEY (`spec_id`,`stat_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
