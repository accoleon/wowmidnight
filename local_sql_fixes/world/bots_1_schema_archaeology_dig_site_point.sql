CREATE TABLE IF NOT EXISTS `archaeology_dig_site_point` (
  `researchSiteId` int unsigned NOT NULL DEFAULT '0' COMMENT 'ResearchSite.db2 ID',
  `idx` tinyint unsigned NOT NULL DEFAULT '0' COMMENT 'polygon vertex order',
  `posX` float NOT NULL DEFAULT '0',
  `posY` float NOT NULL DEFAULT '0',
  PRIMARY KEY (`researchSiteId`,`idx`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Archaeology dig site boundary polygons (world coords)';
