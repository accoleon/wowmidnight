CREATE TABLE IF NOT EXISTS `archaeology_research_branch` (
  `researchBranchId` smallint unsigned NOT NULL COMMENT 'ResearchBranch.db2 ID',
  `findGameObjectId` int unsigned NOT NULL COMMENT 'Branch-specific archaeology find GameObject',
  PRIMARY KEY (`researchBranchId`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Archaeology server-owned branch policy';
