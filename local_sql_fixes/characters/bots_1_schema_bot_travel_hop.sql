CREATE TABLE IF NOT EXISTS `bot_travel_hop` (
  `kind` tinyint unsigned NOT NULL,
  `source` bigint unsigned NOT NULL,
  `destination` bigint unsigned NOT NULL,
  `stop_a` int unsigned NOT NULL DEFAULT '0',
  `stop_b` int unsigned NOT NULL DEFAULT '0',
  `seconds` int unsigned NOT NULL,
  `samples` int unsigned NOT NULL DEFAULT '1',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`kind`,`source`,`destination`,`stop_a`,`stop_b`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
