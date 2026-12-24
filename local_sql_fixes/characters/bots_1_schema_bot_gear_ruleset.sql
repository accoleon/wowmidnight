CREATE TABLE IF NOT EXISTS `bot_gear_ruleset` (
  `spec_id` int unsigned NOT NULL,
  `class` tinyint unsigned NOT NULL,
  `spec_index` tinyint unsigned NOT NULL,
  `spec_name` varchar(32) NOT NULL DEFAULT '',
  `primary_stat` tinyint unsigned NOT NULL DEFAULT '0',
  `white_score_weight` float NOT NULL DEFAULT '0',
  `enabled` tinyint unsigned NOT NULL DEFAULT '1',
  PRIMARY KEY (`spec_id`),
  KEY `idx_bot_gear_ruleset_class` (`class`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
