CREATE TABLE IF NOT EXISTS `bot_talent_build` (
  `spec_id` int unsigned NOT NULL,
  `step_order` smallint unsigned NOT NULL,
  `trait_node_id` int unsigned NOT NULL,
  `trait_node_entry_id` int unsigned NOT NULL,
  PRIMARY KEY (`spec_id`,`step_order`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
