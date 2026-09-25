-- Schema for the Zygor guide chain (M2 continuation).
--
-- Zygor's RegisterGuide metadata carries a `next` guide ("...end of the guide,
-- suggests the next one"). The compiler extracts it into this table so a bot
-- that finishes a route can advance to the successor instead of idling. Like
-- bot_guide_step, this data is derived from the licensed guide addons, compiled
-- locally by tools/guide-compiler/compile_guides.py and imported by
-- tools/guide-compiler/import-routes.sh. Only this schema is committed.
--
-- Idempotent: safe for the worldserver auto-updater to re-apply.

CREATE TABLE IF NOT EXISTS `bot_guide_next` (
  `source`      VARCHAR(16)  NOT NULL,
  `guide`       VARCHAR(255) NOT NULL,
  `next_guide`  VARCHAR(255) NOT NULL,
  PRIMARY KEY (`source`, `guide`),
  KEY `idx_bot_guide_next_next` (`next_guide`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
