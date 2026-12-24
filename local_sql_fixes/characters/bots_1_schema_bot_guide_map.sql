CREATE TABLE IF NOT EXISTS `bot_guide_map` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `race` tinyint unsigned NOT NULL DEFAULT '0',
  `class` tinyint unsigned NOT NULL DEFAULT '0',
  `faction` tinyint unsigned NOT NULL DEFAULT '0',
  `min_level` tinyint unsigned NOT NULL DEFAULT '1',
  `max_level` tinyint unsigned NOT NULL DEFAULT '120',
  `source` varchar(16) NOT NULL,
  `guide` varchar(255) NOT NULL,
  `kind` enum('zone','side','daily','reputation','profession','petsmount','achievement','title') NOT NULL DEFAULT 'zone',
  `priority` int NOT NULL DEFAULT '0',
  `enabled` tinyint unsigned NOT NULL DEFAULT '1',
  PRIMARY KEY (`id`),
  KEY `idx_bot_guide_map_band` (`race`,`class`,`min_level`,`max_level`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
