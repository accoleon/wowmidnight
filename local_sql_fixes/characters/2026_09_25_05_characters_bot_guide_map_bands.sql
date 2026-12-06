--
-- Player bots (local): guide *selection* rows for every compiled guide.
--
-- The selection table used to hold only the 13 hand-authored race starter guides,
-- so a bot could only ever reach another guide through Zygor's sparse `next=`
-- metadata (107 links): 57 of the 645 compiled guides were reachable, and a bot
-- that outgrew its starter band fell back to walking a starter zone again.
--
-- Every compiled guide becomes a candidate here, with the level band Zygor itself
-- states for it: the `(<min>-<max>)` label on the guide's last key segment when it
-- has one (86 guides), else the band the guide's own steps carry (94 % of them),
-- else the widest band.
--
-- Known limitation, and why the band is not sharper: Zygor's labels are *wide*
-- (`Westfall (5-70)` and `The Cape of Stranglethorn (10-70)` differ by five levels
-- of entry, not by their content), so among the candidates of one band the fullest
-- route wins and a cursorless bot can be handed a zone later than its own level.
-- The sharper signal - a zone's real level - is not in this database: quest and
-- creature levels are client `ContentTuning` DB2 data, and neither `quest_template`
-- nor `creature_template`/`creature_template_difficulty` carries a level column
-- (checked: `RewardXPDifficulty` is a *player-level* tier, 0-7 across every zone, so
-- it does not separate them either). A bot that has a route cursor - every pool bot
-- - follows Zygor's `next=` chain as before and is unaffected.
--
-- Applied by `tools/guide-compiler/import-routes.sh` *after* the steps are
-- imported (a re-import therefore re-derives it), and by the worldserver
-- auto-updater for a database that already holds the steps.
--
-- Marking and ordering:
--   * a generated row has `race` = 0 (the hand-authored starter rows have a race
--     and are never touched by the DELETE below);
--   * its `priority` is `min_level * 1000 + steps` (capped): the loader sorts by
--     `priority DESC, id ASC`, so a bot gets the guide whose content starts closest
--     *below* its own level and, within that band, the *fullest* route first - a
--     zone guide has hundreds of steps, a side guide (a warfront extra, a follower,
--     a questline) tens, so a side guide cannot win a band by accident;
--   * the hand-authored starter rows sit in their own tier (100000) and therefore
--     win the levels they are for.
--

-- Idempotent: a fresh database has the column from the CREATE TABLE.
SET @bot_guide_map_alter := IF(
  (SELECT COUNT(*) FROM information_schema.columns
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'bot_guide_map' AND COLUMN_NAME = 'faction') = 0,
  'ALTER TABLE `bot_guide_map` ADD COLUMN `faction` TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER `class`',
  'DO 0');
PREPARE bot_guide_map_stmt FROM @bot_guide_map_alter;
EXECUTE bot_guide_map_stmt;
DEALLOCATE PREPARE bot_guide_map_stmt;

-- Items 505/508 (2026-10-13): this file is re-applied as a whole (by import-routes.sh and when the
-- updater re-runs it), so every statement below is idempotent:
--   * the `Leveling Guides\Starter Guides\*` rows belong to the guide compiler (routes.sql deletes and
--     re-inserts all of them, race 0 included: Death Knight, Demon Hunter, Exile's Reach), so the
--     DELETE spares that prefix;
--   * Earthen Exploration is the Earthen race's own guide: it is written for races 85 (Alliance) and
--     84 (Horde) instead of race 0, and its old 84/85 rows are part of what the DELETE clears;
--   * `kind` (2026_10_13_02_characters_bot_guide_map_kind.sql, a later migration that does not
--     re-run with this file) is kept across the DELETE + INSERT: saved per (source, guide) when the
--     column exists, put back after. A guide new since the last kind derivation stays 'zone' until
--     import-routes.sh's kind step runs.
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
