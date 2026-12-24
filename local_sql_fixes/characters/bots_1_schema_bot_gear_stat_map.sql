CREATE TABLE IF NOT EXISTS `bot_gear_stat_map` (
  `stat_key` varchar(32) NOT NULL,
  `source` varchar(16) NOT NULL,
  `item_mod_type` smallint unsigned NOT NULL DEFAULT '0',
  `comment` varchar(64) NOT NULL DEFAULT '',
  PRIMARY KEY (`stat_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
