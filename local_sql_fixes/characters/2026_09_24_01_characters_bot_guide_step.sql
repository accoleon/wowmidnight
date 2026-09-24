-- Schema for the bot guide route data (M2 groundwork).
--
-- The *data* loaded into bot_guide_step is derived from the licensed Zygor /
-- RestedXP guide addons that ship with the game client. It is compiled locally
-- by tools/guide-compiler/compile_guides.py into build/guide-routes/routes.sql
-- and imported by tools/guide-compiler/import-routes.sh. That data is NOT
-- committed to the repository; only this schema is (see
-- docs/bot-questing-strategy.md, licensing rule).
--
-- Idempotent: safe for the worldserver auto-updater to re-apply.

CREATE TABLE IF NOT EXISTS `bot_guide_step` (
  `id`              INT UNSIGNED     NOT NULL,
  `source`          VARCHAR(16)      NOT NULL,
  `guide`           VARCHAR(255)     NOT NULL,
  `faction`         VARCHAR(16)      NOT NULL DEFAULT 'Both',
  `level_min`       SMALLINT UNSIGNED NULL,
  `level_max`       SMALLINT UNSIGNED NULL,
  `step_order`      INT UNSIGNED     NOT NULL,
  `action`          VARCHAR(32)      NOT NULL,
  `quest_id`        INT              NULL,
  `objective_index` INT              NULL,
  `npc_id`          INT UNSIGNED     NULL,
  `npc_name`        VARCHAR(255)     NULL,
  `coord_frame`     VARCHAR(16)      NULL,
  `coord_map`       VARCHAR(64)      NULL,
  `x`               FLOAT            NULL,
  `y`               FLOAT            NULL,
  PRIMARY KEY (`id`),
  KEY `idx_bot_guide_step_guide` (`source`, `guide`, `step_order`),
  KEY `idx_bot_guide_step_quest` (`quest_id`),
  KEY `idx_bot_guide_step_npc`   (`npc_id`),
  KEY `idx_bot_guide_step_action`(`action`),
  KEY `idx_bot_guide_step_level` (`level_min`, `level_max`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
