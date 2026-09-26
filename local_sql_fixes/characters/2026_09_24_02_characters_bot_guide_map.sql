--
-- Player bots (local): guide route selection table (M2).
--
-- Maps a bot race/class/level band to a compiled guide in
-- `characters.bot_guide_step`. This file is our own hand-maintained data (it
-- contains no licensed guide text) and is applied by the worldserver
-- auto-updater. The step data itself is imported locally by
-- `tools/guide-compiler/import-routes.sh` and is never committed.
--
-- Only Zygor guides are used: they carry explicit NPC/quest/objective ids,
-- unlike the RestedXP speed-runner guides.
--
-- `race`/`class` 0 = any. Rows are evaluated in `priority DESC, id ASC` order.
-- The starter rows below sit in their own priority tier (100000): the band rows
-- derived from the compiled guides (2026_09_25_05_characters_bot_guide_map_bands.sql)
-- score `min_level * 1000 + steps`, so the starters win the levels they are for.
--
-- `faction` (0 = any, 1 = Alliance, 2 = Horde) is what the band rows derived from
-- the compiled guides use instead of one row per race: the guide's own steps carry
-- the faction (`bot_guide_step.faction`). The row above it, `race` != 0, is a
-- race-specific row - the hand-authored starter guides.
--

CREATE TABLE IF NOT EXISTS `bot_guide_map`
(
    `id`        INT UNSIGNED NOT NULL AUTO_INCREMENT,
    `race`      TINYINT UNSIGNED NOT NULL DEFAULT 0,
    `class`     TINYINT UNSIGNED NOT NULL DEFAULT 0,
    `faction`   TINYINT UNSIGNED NOT NULL DEFAULT 0,
    `min_level` TINYINT UNSIGNED NOT NULL DEFAULT 1,
    `max_level` TINYINT UNSIGNED NOT NULL DEFAULT 120,
    `source`    VARCHAR(16) NOT NULL,
    `guide`     VARCHAR(255) NOT NULL,
    `priority`  INT NOT NULL DEFAULT 0,
    `enabled`   TINYINT UNSIGNED NOT NULL DEFAULT 1,
    PRIMARY KEY (`id`),
    KEY `idx_bot_guide_map_band` (`race`, `class`, `min_level`, `max_level`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

DELETE FROM `bot_guide_map`;

-- Racial starting-zone routes (1-10). The runtime skips the class/race
-- conditional variants it cannot take, so one row per race is enough.
INSERT INTO `bot_guide_map` (`race`, `class`, `min_level`, `max_level`, `source`, `guide`, `priority`, `enabled`) VALUES
( 1, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Human Starter',       100000, 1),
( 2, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Orc Starter',         100000, 1),
( 3, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Dwarf Starter',       100000, 1),
( 4, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Night Elf Starter',   100000, 1),
( 5, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Undead Starter',      100000, 1),
( 6, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Tauren Starter',      100000, 1),
( 7, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Gnome Starter',       100000, 1),
( 8, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Troll Starter',       100000, 1),
( 9, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Goblin Starter',      100000, 1),
(10, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Blood Elf Starter',   100000, 1),
(11, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Draenei Starter',     100000, 1),
(22, 0,  1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Worgen Starter',      100000, 1),
(24, 0,  1, 15, 'zygor', 'Leveling Guides\\Starter Guides\\Pandaren (1-15)',     100000, 1),
(25, 0,  1, 15, 'zygor', 'Leveling Guides\\Starter Guides\\Pandaren (1-15)',     100000, 1),
(26, 0,  1, 15, 'zygor', 'Leveling Guides\\Starter Guides\\Pandaren (1-15)',     100, 1);
