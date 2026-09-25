-- ===========================================================================
-- NPCB Hero / NpcLLM / NPCVilian — database setup (npcbot).
-- Applied by install_patch.py from patch/npcbot/
--
-- Hero-specific tables live in a dedicated `npcbot` database instead of
-- cluttering `characters`. Configurable via NPCBots.DatabaseName in
-- worldserver.conf (default: "npcbot").
--
-- The MySQL user from CharacterDatabaseInfo needs SELECT/INSERT/UPDATE/DELETE
-- on this database. Safe to re-run.
-- ===========================================================================

CREATE DATABASE IF NOT EXISTS `npcbot`
  DEFAULT CHARACTER SET utf8
  DEFAULT COLLATE utf8_general_ci;

USE `npcbot`;

-- ===========================================================================
-- NpcLLM tables
-- ===========================================================================

CREATE TABLE IF NOT EXISTS `creature_llm` (
  `entry`               INT UNSIGNED NOT NULL,
  `enabled`             TINYINT(1)   NOT NULL DEFAULT 1,
  `system_prompt`       TEXT,
  `greeting`            TEXT,
  `talk_gossip_text`    TEXT,
  `max_history`         INT UNSIGNED NOT NULL DEFAULT 10,
  `response_language`   VARCHAR(16)  NOT NULL DEFAULT 'auto',
  `model_override`      VARCHAR(128) NOT NULL DEFAULT '',
  `temperature`         FLOAT        NOT NULL DEFAULT 0.9,
  `max_tokens`          INT UNSIGNED NOT NULL DEFAULT 100,
  `listen_range`        FLOAT        NOT NULL DEFAULT 10.0,
  `reply_type`          VARCHAR(16)  NOT NULL DEFAULT 'say',
  `cooldown_ms`         INT UNSIGNED NOT NULL DEFAULT 2000,
  `can_be_hired`        TINYINT(1)   NOT NULL DEFAULT 0,
  `bot_class`           TINYINT UNSIGNED NOT NULL DEFAULT 1  COMMENT '0=none,1=Warrior,2=Priest,... (default Warrior)',
  `extra`               VARCHAR(256) NOT NULL DEFAULT ''     COMMENT 'comma-separated: slave,morpher,barber,chatter,hero,waiter,vilian,support',
  `current_morph_id`    INT UNSIGNED NOT NULL DEFAULT 0,
  `current_morph_scale` FLOAT        NOT NULL DEFAULT 1.0,
  `current_morph_desc`  TEXT,
  `knowledge`           VARCHAR(512) NOT NULL DEFAULT ''     COMMENT 'comma-separated tags for creature_llm_knowledge',
  `spellsid`            VARCHAR(256) NOT NULL DEFAULT ''     COMMENT 'comma-separated spell IDs the NPC can teach',
  `completed_quests`    TEXT                                  COMMENT 'comma-separated quest IDs completed by hero bot',
  `personality`         TINYINT UNSIGNED NOT NULL DEFAULT 0  COMMENT '0=auto,1=Aggressive,2=Curious,3=Social,4=Loner',
  `faction`             SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'faction template ID for hero bots (0=keep native)',
  `class`               VARCHAR(64)  NULL DEFAULT 'commoner' COMMENT 'hero class preset name -> npchero_class.name',
  PRIMARY KEY (`entry`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NpcLLM: NPC context + dialogue config';

SET @col_exists = (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'creature_llm' AND COLUMN_NAME = 'completed_quests');
SET @sql = IF(@col_exists = 0,
  'ALTER TABLE `creature_llm` ADD COLUMN `completed_quests` TEXT COMMENT ''comma-separated quest IDs completed by hero bot'' AFTER `spellsid`',
  'SELECT ''completed_quests already exists'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @col_exists = (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'creature_llm' AND COLUMN_NAME = 'faction');
SET @sql = IF(@col_exists = 0,
  'ALTER TABLE `creature_llm` ADD COLUMN `faction` SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT ''faction template ID for hero bots (0=keep native)'' AFTER `personality`',
  'SELECT ''faction already exists'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @col_exists = (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'creature_llm' AND COLUMN_NAME = 'class');
SET @sql = IF(@col_exists = 0,
  'ALTER TABLE `creature_llm` ADD COLUMN `class` VARCHAR(64) NULL DEFAULT ''commoner'' COMMENT ''hero class preset name -> npchero_class.name'' AFTER `faction`',
  'SELECT ''class already exists'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- Ensure default bot_class is Warrior (1) for older installs still on DEFAULT 0.
ALTER TABLE `creature_llm` MODIFY COLUMN `bot_class` TINYINT UNSIGNED NOT NULL DEFAULT 1
  COMMENT '0=none,1=Warrior,2=Priest,... (default Warrior)';

CREATE TABLE IF NOT EXISTS `character_llm_dialog` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `character_guid`  INT UNSIGNED NOT NULL,
  `npc_entry`       INT UNSIGNED NOT NULL,
  `role`            VARCHAR(32)  NOT NULL,
  `content`         TEXT NOT NULL,
  `created_at`      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_char_npc` (`character_guid`, `npc_entry`),
  KEY `idx_created` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NpcLLM: player-NPC dialogue history';

CREATE TABLE IF NOT EXISTS `creature_llm_affinity` (
  `character_guid`  INT UNSIGNED NOT NULL,
  `npc_entry`       INT UNSIGNED NOT NULL,
  `affinity`        INT NOT NULL DEFAULT 30  COMMENT '0=hateful, 30=neutral, 100=beloved',
  PRIMARY KEY (`character_guid`, `npc_entry`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NpcLLM: player-NPC affinity';

CREATE TABLE IF NOT EXISTS `creature_llm_knowledge` (
  `tag`          VARCHAR(64)  NOT NULL,
  `name`         VARCHAR(128) NULL DEFAULT NULL COMMENT 'human-readable knowledge title',
  `description`  TEXT NOT NULL,
  PRIMARY KEY (`tag`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NpcLLM: tagged knowledge blocks';

-- Upgrade path for older installs: creature_llm_knowledge without `name`.
SET @col_exists = (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'creature_llm_knowledge' AND COLUMN_NAME = 'name');
SET @sql = IF(@col_exists = 0,
  'ALTER TABLE `creature_llm_knowledge` ADD COLUMN `name` VARCHAR(128) NULL DEFAULT NULL COMMENT ''human-readable knowledge title'' AFTER `tag`',
  'SELECT ''creature_llm_knowledge.name already exists'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- TrinityCore-style updates bookkeeping (present in live npcbot schema).
CREATE TABLE IF NOT EXISTS `updates` (
  `name`      VARCHAR(200) NOT NULL,
  `hash`      CHAR(40)     NOT NULL DEFAULT '',
  `state`     ENUM('RELEASED','ARCHIVED') NOT NULL DEFAULT 'RELEASED',
  `timestamp` TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `speed`     INT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Applied SQL updates bookkeeping';

-- ===========================================================================
-- Hero mod tables
-- ===========================================================================

CREATE TABLE IF NOT EXISTS `npchero_whitelist` (
  `quest_id`    INT UNSIGNED NOT NULL,
  `name`        VARCHAR(256) NOT NULL DEFAULT '',
  `objective`   VARCHAR(512) NOT NULL DEFAULT '',
  PRIMARY KEY (`quest_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NPCB hero mod: quest whitelist';

CREATE TABLE IF NOT EXISTS `npchero_blacklist` (
  `quest_id`    INT UNSIGNED NOT NULL,
  `name`        VARCHAR(256) NOT NULL DEFAULT '',
  `objective`   VARCHAR(512) NOT NULL DEFAULT '',
  PRIMARY KEY (`quest_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NPCB hero mod: quest blacklist';

CREATE TABLE IF NOT EXISTS `npcbots_hero_poi` (
  `id`            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `type`          TINYINT UNSIGNED NOT NULL              COMMENT '0=Inn,1=Grind,2=Patrol,3=Hub,4=Dungeon,5=Resource',
  `mapId`         SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `x`             FLOAT NOT NULL,
  `y`             FLOAT NOT NULL,
  `z`             FLOAT NOT NULL,
  `o`             FLOAT NOT NULL DEFAULT 0,
  `zoneId`        SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `areaId`        SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `faction_team`  TINYINT UNSIGNED NOT NULL DEFAULT 0    COMMENT '0=both,1=Alliance,2=Horde',
  `min_level`     SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `max_level`     SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `radius`        INT UNSIGNED NOT NULL DEFAULT 0,
  `name`          VARCHAR(128) NOT NULL DEFAULT '',
  PRIMARY KEY (`id`),
  KEY `idx_type` (`type`),
  KEY `idx_zone` (`zoneId`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NPCB hero mod: points of interest';

CREATE TABLE IF NOT EXISTS `npcbots_hero_zone_link` (
  `from_zone`        SMALLINT UNSIGNED NOT NULL,
  `to_zone`          SMALLINT UNSIGNED NOT NULL,
  `to_mapId`         SMALLINT UNSIGNED NOT NULL,
  `to_x`             FLOAT NOT NULL,
  `to_y`             FLOAT NOT NULL,
  `to_z`             FLOAT NOT NULL,
  `travel_time_sec`  INT UNSIGNED NOT NULL DEFAULT 30,
  PRIMARY KEY (`from_zone`, `to_zone`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NPCB hero mod: zone travel graph';

-- Persistent hire ownership (used by .npcbot hire / NpcLLM [HIRE:])
CREATE TABLE IF NOT EXISTS `npcbots_owners` (
  `bot_id`            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `bot_guid`          INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'creature spawnId',
  `bot_entry`         INT UNSIGNED NOT NULL DEFAULT 0,
  `player_guid`       INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'character guid low',
  `hire_expiry_time`  BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '0 = permanent',
  PRIMARY KEY (`bot_id`),
  KEY `idx_player` (`player_guid`),
  KEY `idx_bot_guid` (`bot_guid`),
  KEY `idx_bot_entry_player` (`bot_entry`, `player_guid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NPCBots: persistent hire ownership';

-- Hero class presets:
--   creature_llm.class -> npchero_class.name
--   spell_attack / spell_buff / auras / weapons — comma-separated IDs
--   weapons empty => do nothing at init (no SetVirtualItem)
CREATE TABLE IF NOT EXISTS `npchero_class` (
  `name`         VARCHAR(64)  NOT NULL,
  `spell_attack` VARCHAR(255) NOT NULL DEFAULT '' COMMENT 'comma-separated offensive spell IDs',
  `spell_buff`   VARCHAR(255) NOT NULL DEFAULT '' COMMENT 'comma-separated combat buff spell IDs',
  `auras`        VARCHAR(255) NOT NULL DEFAULT '' COMMENT 'comma-separated always-on aura spell IDs',
  `weapons`      VARCHAR(255) NOT NULL DEFAULT '' COMMENT 'comma-separated item IDs for slots 0,1,2 (MH/OH/ranged); empty=skip',
  PRIMARY KEY (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='NPCB hero mod: class combat presets';

-- Upgrade path if an older npchero_class exists without weapons.
SET @col_exists = (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'npchero_class' AND COLUMN_NAME = 'weapons');
SET @sql = IF(@col_exists = 0,
  'ALTER TABLE `npchero_class` ADD COLUMN `weapons` VARCHAR(255) NOT NULL DEFAULT '''' COMMENT ''comma-separated item IDs for slots 0,1,2 (MH/OH/ranged); empty=skip'' AFTER `auras`',
  'SELECT ''weapons already exists'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- Default class preset (empty spells/weapons — safe no-op until customized).
INSERT INTO `npchero_class` (`name`, `spell_attack`, `spell_buff`, `auras`, `weapons`)
VALUES ('commoner', '', '', '', '')
ON DUPLICATE KEY UPDATE `name` = VALUES(`name`);

-- ===========================================================================
-- SEED DATA — sample POIs + zone links for Elwynn Forest / Stormwind.
-- ===========================================================================

INSERT INTO npcbots_hero_poi (type, mapId, x, y, z, o, zoneId, faction_team, name) VALUES
  (0, 0, -8854.6, 651.0, 97.0, 1.5, 1519, 1, 'Goldshire Inn (Elwynn)')  ON DUPLICATE KEY UPDATE name=VALUES(name);
INSERT INTO npcbots_hero_poi (type, mapId, x, y, z, o, zoneId, faction_team, name) VALUES
  (0, 0, -8759.0, 1081.5, 92.0, 0.0, 1519, 1, 'Stormwind Inn (Trade District)')  ON DUPLICATE KEY UPDATE name=VALUES(name);

INSERT INTO npcbots_hero_poi (type, mapId, x, y, z, zoneId, faction_team, min_level, max_level, radius, name) VALUES
  (1, 0, -9470.0, 380.0, 60.0, 12, 1, 3, 8, 50, 'Elwynn Kobolds')  ON DUPLICATE KEY UPDATE name=VALUES(name);
INSERT INTO npcbots_hero_poi (type, mapId, x, y, z, zoneId, faction_team, min_level, max_level, radius, name) VALUES
  (1, 0, -10200.0, -3500.0, 45.0, 40, 1, 14, 20, 60, 'Westfall Harvest Watchers')  ON DUPLICATE KEY UPDATE name=VALUES(name);

INSERT INTO npcbots_hero_poi (type, mapId, x, y, z, zoneId, faction_team, name) VALUES
  (2, 0, -9460.0, 80.0, 60.0, 12, 1, 'Stonefield Farm')  ON DUPLICATE KEY UPDATE name=VALUES(name);
INSERT INTO npcbots_hero_poi (type, mapId, x, y, z, zoneId, faction_team, name) VALUES
  (2, 0, -9100.0, 150.0, 90.0, 12, 1, 'Crystal Lake')  ON DUPLICATE KEY UPDATE name=VALUES(name);

INSERT INTO npcbots_hero_poi (type, mapId, x, y, z, zoneId, faction_team, name) VALUES
  (3, 0, -8830.0, 660.0, 95.0, 12, 1, 'Elwynn Hub (Goldshire)')  ON DUPLICATE KEY UPDATE name=VALUES(name);
INSERT INTO npcbots_hero_poi (type, mapId, x, y, z, zoneId, faction_team, name) VALUES
  (3, 0, -9000.0, 870.0, 100.0, 1519, 1, 'Stormwind Hub (Trade District)')  ON DUPLICATE KEY UPDATE name=VALUES(name);

INSERT INTO npcbots_hero_zone_link (from_zone, to_zone, to_mapId, to_x, to_y, to_z, travel_time_sec) VALUES
  (12, 1519, 0, -9000.0, 870.0, 100.0, 30)  ON DUPLICATE KEY UPDATE to_x=VALUES(to_x);
INSERT INTO npcbots_hero_zone_link (from_zone, to_zone, to_mapId, to_x, to_y, to_z, travel_time_sec) VALUES
  (1519, 12, 0, -8830.0, 660.0, 95.0, 30)  ON DUPLICATE KEY UPDATE to_x=VALUES(to_x);

-- NPCVilian: refresh creature_llm.extra comment (safe re-run).
SET @col_exists = (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'creature_llm' AND COLUMN_NAME = 'extra');
SET @sql = IF(@col_exists > 0,
  'ALTER TABLE `creature_llm` MODIFY COLUMN `extra` VARCHAR(256) NOT NULL DEFAULT '''' COMMENT ''comma-separated: slave,morpher,barber,chatter,hero,waiter,vilian,support''',
  'SELECT ''creature_llm.extra missing'' AS msg');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
