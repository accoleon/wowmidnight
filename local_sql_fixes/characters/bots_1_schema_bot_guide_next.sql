CREATE TABLE IF NOT EXISTS `bot_guide_next` (
  `source` varchar(16) NOT NULL,
  `guide` varchar(255) NOT NULL,
  `next_guide` varchar(255) NOT NULL,
  PRIMARY KEY (`source`,`guide`),
  KEY `idx_bot_guide_next_next` (`next_guide`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
