CREATE TABLE IF NOT EXISTS `character_bot_rotation` (
  `guid` bigint unsigned NOT NULL,
  `spec_id` int unsigned NOT NULL DEFAULT '0',
  `strategy` varchar(32) NOT NULL DEFAULT '',
  PRIMARY KEY (`guid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
