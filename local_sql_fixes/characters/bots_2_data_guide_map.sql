-- The guide selection rows (`bot_guide_map`): which compiled guide a bot of a race, class, faction and level may take, tried in
-- `priority DESC, id ASC` order. 0 is any. The rows are derived from the imported `bot_guide_step`; import-routes.sh applies this file
-- after an import, and it can run any number of times.

-- The race starter guides, for a database without an import; tools/guide-compiler owns the `Starter Guides` rows after one. Their tier
-- (100000) is above the derived priorities, so they win the levels they are for.
INSERT INTO `bot_guide_map` (`race`, `class`, `min_level`, `max_level`, `source`, `guide`, `priority`, `enabled`)
SELECT s.* FROM (
SELECT 1 AS `race`, 0 AS `class`, 1 AS `min_level`, 10 AS `max_level`, 'zygor' AS `source`, 'Leveling Guides\\Starter Guides\\Human Starter' AS `guide`, 100000 AS `priority`, 1 AS `enabled` UNION ALL
SELECT 2, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Orc Starter', 100000, 1 UNION ALL
SELECT 3, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Dwarf Starter', 100000, 1 UNION ALL
SELECT 4, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Night Elf Starter', 100000, 1 UNION ALL
SELECT 5, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Undead Starter', 100000, 1 UNION ALL
SELECT 6, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Tauren Starter', 100000, 1 UNION ALL
SELECT 7, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Gnome Starter', 100000, 1 UNION ALL
SELECT 8, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Troll Starter', 100000, 1 UNION ALL
SELECT 9, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Goblin Starter', 100000, 1 UNION ALL
SELECT 10, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Blood Elf Starter', 100000, 1 UNION ALL
SELECT 11, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Draenei Starter', 100000, 1 UNION ALL
SELECT 22, 0, 1, 10, 'zygor', 'Leveling Guides\\Starter Guides\\Worgen Starter', 100000, 1 UNION ALL
SELECT 24, 0, 1, 15, 'zygor', 'Leveling Guides\\Starter Guides\\Pandaren (1-15)', 100000, 1 UNION ALL
SELECT 25, 0, 1, 15, 'zygor', 'Leveling Guides\\Starter Guides\\Pandaren (1-15)', 100000, 1 UNION ALL
SELECT 26, 0, 1, 15, 'zygor', 'Leveling Guides\\Starter Guides\\Pandaren (1-15)', 100, 1
) s
 WHERE NOT EXISTS (SELECT 1 FROM `bot_guide_map`);

-- One row per compiled leveling guide. The band is the `(<min>-<max>)` label of the guide's last key segment, else the one its steps
-- carry; the faction is the one its steps carry. priority = min_level * 1000 + steps: the guide that starts closest below the bot's
-- level first, then the fullest. Earthen Exploration is the guide of races 84 and 85. The `kind` of a guide is kept across the
-- DELETE and INSERT.
SET @earthen := 'Leveling Guides\\Allied Races\\Earthen Exploration Leveling (10-71)';
SET @bot_guide_map_has_kind := (SELECT COUNT(*) FROM information_schema.columns
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'bot_guide_map' AND COLUMN_NAME = 'kind');

DROP TEMPORARY TABLE IF EXISTS `bot_guide_map_kind_keep`;
SET @bot_guide_map_keep := IF(@bot_guide_map_has_kind > 0,
  'CREATE TEMPORARY TABLE `bot_guide_map_kind_keep` (PRIMARY KEY (`source`, `guide`))
     SELECT `source`, `guide`, MIN(`kind`) AS `kind` FROM `bot_guide_map`
      WHERE `source` = ''zygor''
        AND (`race` = 0 OR `guide` = @earthen)
        AND `guide` NOT LIKE ''Leveling Guides\\\\\\\\Starter Guides\\\\\\\\%''
      GROUP BY `source`, `guide`',
  'DO 0');
PREPARE bot_guide_map_stmt FROM @bot_guide_map_keep;
EXECUTE bot_guide_map_stmt;
DEALLOCATE PREPARE bot_guide_map_stmt;

DELETE FROM `bot_guide_map`
 WHERE `source` = 'zygor'
   AND (`race` = 0 OR `guide` = @earthen)
   AND `guide` NOT LIKE 'Leveling Guides\\\\Starter Guides\\\\%';

INSERT INTO `bot_guide_map`
    (`race`, `class`, `faction`, `min_level`, `max_level`, `source`, `guide`, `priority`, `enabled`)
SELECT locked.race, 0,
       banded.faction,
       COALESCE(banded.leaf_min, banded.step_min, 1)   AS min_level,
       COALESCE(banded.leaf_max, banded.step_max, 120) AS max_level,
       banded.source,
       banded.guide,
       COALESCE(banded.leaf_min, banded.step_min, 1) * 1000
           + LEAST(banded.steps, 999) AS priority,
       1
  FROM (
        SELECT guide_rows.source,
               guide_rows.guide,
               guide_rows.faction,
               guide_rows.steps,
               guide_rows.step_min,
               guide_rows.step_max,
               -- Zygor's own label counts when the last key segment carries one
               CASE WHEN guide_rows.leaf_band REGEXP '^[0-9]+-[0-9]+$'
                    THEN CAST(SUBSTRING_INDEX(guide_rows.leaf_band, '-', 1) AS UNSIGNED) END AS leaf_min,
               CASE WHEN guide_rows.leaf_band REGEXP '^[0-9]+-[0-9]+$'
                    THEN CAST(SUBSTRING_INDEX(guide_rows.leaf_band, '-', -1) AS UNSIGNED) END AS leaf_max
          FROM (
                SELECT s.source,
                       s.guide,
                       -- the last path segment, and what it says after its '('
                       SUBSTRING_INDEX(SUBSTRING_INDEX(SUBSTRING_INDEX(s.guide, '\\', -1), '(', -1), ')', 1) AS leaf_band,
                       COALESCE(MIN(s.level_min), 1)   AS step_min,
                       COALESCE(MAX(s.level_max), 120) AS step_max,
                       COUNT(*)                        AS steps,
                       -- The faction the guide really is: shared (`Both`) steps do not
                       -- decide it, a guide with *both* real factions is a dual-faction zone
                       -- guide (Zygor ships one per zone) and stays "any", and a guide whose
                       -- only real faction is Horde/Alliance is exactly that - 15 guides are
                       -- `Both` + `Horde`, and reading them as "any" would hand a Horde zone
                       -- guide to an Alliance bot (the controller would skip every step of it
                       -- as a faction variant).
                       CASE
                           WHEN COUNT(DISTINCT CASE WHEN s.faction <> 'Both' THEN s.faction END) <> 1 THEN 0
                           WHEN MIN(CASE WHEN s.faction <> 'Both' THEN s.faction END) = 'Alliance' THEN 1
                           ELSE 2
                       END AS faction
                  FROM `bot_guide_step` s
                 WHERE s.source = 'zygor'
                   AND s.guide LIKE 'Leveling Guides\\\\%'
                   -- the starter guides are race-specific; the guide compiler owns their rows (routes.sql)
                   AND s.guide NOT LIKE 'Leveling Guides\\\\Starter Guides\\\\%'
                 GROUP BY s.source, s.guide
               ) guide_rows
       ) banded
  JOIN (SELECT 0 AS race UNION ALL SELECT 85 UNION ALL SELECT 84) locked
    ON (banded.guide = @earthen AND locked.race IN (84, 85))
    OR (banded.guide <> @earthen AND locked.race = 0);

SET @bot_guide_map_restore := IF(@bot_guide_map_has_kind > 0,
  'UPDATE `bot_guide_map` m
     JOIN `bot_guide_map_kind_keep` k ON k.`source` = m.`source` AND k.`guide` = m.`guide`
      SET m.`kind` = k.`kind`
    WHERE m.`source` = ''zygor''
      AND m.`guide` NOT LIKE ''Leveling Guides\\\\\\\\Starter Guides\\\\\\\\%''',
  'DO 0');
PREPARE bot_guide_map_stmt FROM @bot_guide_map_restore;
EXECUTE bot_guide_map_stmt;
DEALLOCATE PREPARE bot_guide_map_stmt;
DROP TEMPORARY TABLE IF EXISTS `bot_guide_map_kind_keep`;

-- The kind: a leveling bot is never handed a `side` guide (BotGuideMgr::SelectRoute). First match wins: `(Story Only)` is side; the
-- Legion and Shadowlands zones, which carry no level label, are zone; so are a label at the end of the key, the full zone and
-- starter folders, and a member of a `bot_guide_next` chain; the rest is side. The RestedXP rows are leveling guides and stay zone.
UPDATE `bot_guide_map` m
   SET m.`kind` = CASE
       WHEN m.`guide` LIKE '%(Story Only)%' THEN 'side'
       WHEN REPLACE(m.`guide`, CHAR(92), '/') IN (
            'Leveling Guides/Legion (10-70)/Legion Intro',
            'Leveling Guides/Legion (10-70)/Azsuna',
            'Leveling Guides/Legion (10-70)/Highmountain',
            'Leveling Guides/Legion (10-70)/Stormheim',
            'Leveling Guides/Legion (10-70)/Suramar',
            'Leveling Guides/Legion (10-70)/Val''sharah',
            'Leveling Guides/Shadowlands (50-70)/Shadowlands Intro & Main Story Questline',
            'Leveling Guides/Shadowlands (50-70)/Bastion',
            'Leveling Guides/Shadowlands (50-70)/Maldraxxus',
            'Leveling Guides/Shadowlands (50-70)/Ardenweald',
            'Leveling Guides/Shadowlands (50-70)/Revendreth',
            'Leveling Guides/Shadowlands (50-70)/The Maw',
            'Leveling Guides/Shadowlands (50-70)/Eternity''s End/Zereth Mortis') THEN 'zone'
       WHEN SUBSTRING_INDEX(m.`guide`, CHAR(92), -1) REGEXP '\\([0-9]+-[0-9]+\\)$' THEN 'zone'
       -- LOCATE, not LIKE: a backslash in a LIKE pattern is the escape character
       WHEN LOCATE(CONCAT(CHAR(92), 'Full Zones (Story + Side Quests)', CHAR(92)), m.`guide`) > 0
         OR LEFT(m.`guide`, 31) = CONCAT('Leveling Guides', CHAR(92), 'Starter Guides', CHAR(92)) THEN 'zone'
       WHEN EXISTS (SELECT 1 FROM `bot_guide_next` n
                     WHERE n.`source` = m.`source` AND (n.`guide` = m.`guide` OR n.`next_guide` = m.`guide`)) THEN 'zone'
       ELSE 'side'
   END
 WHERE m.`source` = 'zygor';

-- The `daily` rows, for a bot at the maximum level with no zone guide left: one per `Daily Guides` guide, priority as above, Midnight
-- before the older expansions.
DELETE FROM `bot_guide_map` WHERE `guide` LIKE 'Daily Guides\\\\%';

INSERT INTO `bot_guide_map`
    (`race`, `class`, `faction`, `min_level`, `max_level`, `source`, `guide`, `kind`, `priority`, `enabled`)
SELECT 0, 0,
       CASE
           WHEN COUNT(DISTINCT CASE WHEN s.faction <> 'Both' THEN s.faction END) <> 1 THEN 0
           WHEN MIN(CASE WHEN s.faction <> 'Both' THEN s.faction END) = 'Alliance' THEN 1
           ELSE 2
       END,
       1, 120, s.source, s.guide, 'daily',
       COALESCE(MIN(s.level_min), 1) * 1000 + LEAST(COUNT(*), 999)
           + IF(s.guide LIKE 'Daily Guides\\\\Midnight%', 1000000, 0),
       1
  FROM `bot_guide_step` s
 WHERE s.guide LIKE 'Daily Guides\\\\%'
 GROUP BY s.source, s.guide;
