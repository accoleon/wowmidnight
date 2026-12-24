CREATE TABLE IF NOT EXISTS `bot_gear_itemtype_weight` (
  `spec_id` int unsigned NOT NULL,
  `item_key` varchar(16) NOT NULL,
  `weight` float NOT NULL,
  PRIMARY KEY (`spec_id`,`item_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
