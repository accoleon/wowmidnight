CREATE TABLE IF NOT EXISTS `bot_condition` (
  `owner` varchar(8) NOT NULL,
  `cond_id` int unsigned NOT NULL,
  `alt` smallint unsigned NOT NULL DEFAULT '0',
  `kind` varchar(32) NOT NULL,
  `arg1` int DEFAULT NULL,
  `arg2` int DEFAULT NULL,
  `arg3` int DEFAULT NULL,
  `op` varchar(2) DEFAULT NULL,
  `negate` tinyint(1) NOT NULL DEFAULT '0',
  `raw` varchar(1024) DEFAULT NULL,
  KEY `idx_bot_condition_id` (`owner`,`cond_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
