CREATE TABLE IF NOT EXISTS `bot_gear_itemtype_map` (
  `item_key` varchar(16) NOT NULL,
  `item_class` tinyint unsigned NOT NULL,
  `item_subclass` smallint unsigned NOT NULL,
  `inventory_type` tinyint unsigned NOT NULL DEFAULT '0',
  `comment` varchar(48) NOT NULL DEFAULT '',
  PRIMARY KEY (`item_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
