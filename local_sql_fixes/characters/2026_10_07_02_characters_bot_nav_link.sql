--
-- Player bots (local): authored instance/dungeon traversal links (`bot_nav_link`).
--
-- Roadmap item 224's authoring/write half. A traversal link is a *"from A you can
-- just MOVE to B"* edge across a real geometric split the navmesh cannot route - a
-- jump, a drop, an unmeshed-but-walkable stretch - and it is the behavioural
-- alternative to baking off-mesh connections into the shipped navmeshes (which
-- stay byte-identical to stock). Voidspark ships the same mechanism as
-- `playerbot_nav_links` + `DungeonNavLinkHop`/`DungeonHonorCross`
-- (docs/history/third-party-cores-voidspark-findings.md §4 and §7 #7); this table
-- is that shape, and the rows are authored offline:
--
--   NAME=$(tools/sql-migration/wow-sql-migration next --db characters --stream local --slug bot_nav_link | head -1)
--   dev-tools/nav-links/bin/nav-links --links CANDIDATES.json --write local_sql_fixes/characters/$NAME
--
-- The tool validates every pair against the shipped `data/mmaps` and *refuses to
-- write a set that is not fully validated* (the item-224 decision r15: report
-- mode first, then only a fully validated set). This file is the SCHEMA only, and
-- it is older than anything the tool emits into this stream, so the table exists
-- by the time a data file applies.
--
-- Loaded by: nothing yet. The runtime consumer - a hot-reloadable loader plus the
-- crossing that commits the hop on the path-failure paths - is the item minted
-- from item 224's residual, so the table ships with its authoring tool.
--
-- Columns mirror the reference so a ported consumer keeps its semantics:
--   kind/comment            the author's own classification and provenance
--   verified                the *author's* in-game confirmation. The offline
--                           validator proves polygon topology, never that a bot
--                           survives the crossing, so it carries this flag
--                           through unchanged (the reference loads only
--                           verified = 1 rows; ours must too).
--   created_by              who authored the row ('owner', a session id, 'nav-links'
--                           for a row the tool emitted from someone else's data)
-- The unique key is the link itself (both mouths), which is what a consumer keys
-- on and what makes the emitted data migration idempotent.
--
CREATE TABLE IF NOT EXISTS `bot_nav_link` (
  `id`            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `map_id`        SMALLINT UNSIGNED NOT NULL COMMENT 'the map both mouths lie on',
  `from_x`        FLOAT NOT NULL COMMENT 'mouth A, world x',
  `from_y`        FLOAT NOT NULL COMMENT 'mouth A, world y',
  `from_z`        FLOAT NOT NULL COMMENT 'mouth A, world z',
  `to_x`          FLOAT NOT NULL COMMENT 'mouth B, world x',
  `to_y`          FLOAT NOT NULL COMMENT 'mouth B, world y',
  `to_z`          FLOAT NOT NULL COMMENT 'mouth B, world z',
  `radius`        FLOAT NOT NULL DEFAULT 12 COMMENT 'how close (3D, yards) a bot must be to a mouth to use the link',
  `bidirectional` TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '1 = usable in both directions',
  `kind`          VARCHAR(16) NOT NULL DEFAULT 'jump' COMMENT 'semantic only: jump | walk | drop | climb',
  `comment`       VARCHAR(255) NOT NULL DEFAULT '' COMMENT 'provenance: where the link came from and how it was verified',
  `verified`      TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'author-confirmed in-game; only verified = 1 may steer a bot',
  `created_by`    VARCHAR(64) NOT NULL DEFAULT '' COMMENT 'author of the row',
  `created_at`    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `link_key` (`map_id`,`from_x`,`from_y`,`from_z`,`to_x`,`to_y`,`to_z`),
  KEY `map_idx` (`map_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Authored traversal links across off-mesh splits (item 224; see dev-tools/nav-links)';
