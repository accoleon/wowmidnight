CREATE TABLE IF NOT EXISTS `bot_rotation_spec` (
  `class` tinyint unsigned NOT NULL,
  `spec_id` int unsigned NOT NULL,
  `comment` varchar(64) NOT NULL DEFAULT '',
  PRIMARY KEY (`class`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
