CREATE TABLE IF NOT EXISTS `bot_dungeon_guide` (
  `instance_map` int unsigned NOT NULL,
  `lfg_dungeon_id` int unsigned NOT NULL DEFAULT '0' COMMENT 'the raid finder wing (LFGDungeons id) of the guide, 0 for the map guide',
  `source` varchar(16) NOT NULL DEFAULT 'zygor',
  `guide` varchar(255) NOT NULL,
  `map_name` varchar(64) NOT NULL,
  `ui_maps` varchar(64) NOT NULL DEFAULT '',
  `floors` tinyint unsigned NOT NULL DEFAULT '0',
  `faction` varchar(16) NOT NULL DEFAULT 'Both',
  `level_min` smallint unsigned DEFAULT NULL,
  `level_max` smallint unsigned DEFAULT NULL,
  `boss_count` smallint unsigned NOT NULL DEFAULT '0',
  PRIMARY KEY (`instance_map`,`source`,`guide`),
  KEY `idx_bot_dungeon_guide_key` (`source`,`guide`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
SET @ddl := IF((SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'bot_dungeon_guide' AND COLUMN_NAME = 'lfg_dungeon_id') = 0,
  'ALTER TABLE `bot_dungeon_guide` ADD COLUMN `lfg_dungeon_id` int unsigned NOT NULL DEFAULT ''0'' COMMENT ''the raid finder wing (LFGDungeons id) of the guide, 0 for the map guide'' AFTER `instance_map`', 'DO 0');
PREPARE stmt FROM @ddl;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
