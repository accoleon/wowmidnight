--
-- Player bots (local): validated instance/dungeon traversal links (`bot_nav_link`).
--
-- Roadmap item 224's authoring half: emitted by dev-tools/nav-links, which
-- validated every pair below offline against the shipped navmeshes before it
-- wrote anything. The file exists only because the whole set validated.
--
--   candidates  third-party-cores/Voidspark/sql/playerbot_v2/auxiliary/0005_nav_links_data.sql
--   navmeshes   /home/accoleon/wowmidnight/data/mmaps
--   rule        cap 74 polygons (the core's MAX_PATH_LENGTH), mouth tolerance
--               7y (the core's own FARFROMPOLY bound); one poly cap is
--               never raised - raising it froze the reference's world thread
--
-- The table is the schema migration
-- local_sql_fixes/characters/2026_10_07_02_characters_bot_nav_link.sql;
-- this file is the data. `verified` is whatever the candidate carried: the
-- validator proves polygon topology, not that a crossing survives in-game.
--
-- Loaded by: `Bots/BotDungeonMgr::LoadNavLinks` (roadmap item 367) - `verified = 1`
-- rows only, at worldserver start and on `.bots navlinks list|reload`; the crossing
-- hops a bot standing in a link mouth whose path to its own target is refused.
--
-- Idempotent: rows upsert on (map_id + both mouths), the table's unique key, so
-- re-applying an edited file updates the rows it names instead of duplicating
-- them. A link this file later drops is not deleted by re-applying it.
--
-- 1 link row(s):
--
--   map   rollup           verdict         polys   length  link
--     33  NEEDED          NOPATH            289    0.0y  SFK courtyard stairs to route crumb 1: straight-path COMPLETE 25.8y/3pts but bot stepper lip-truncates (campaign RED 2026-07-19, evidence shadowfang_keep_0719_1343) [verified=1]
--

INSERT INTO `bot_nav_link`
  (`map_id`, `from_x`, `from_y`, `from_z`, `to_x`, `to_y`, `to_z`, `radius`, `bidirectional`, `kind`, `comment`, `verified`, `created_by`)
VALUES
  (33, -253.7, 2130.9, 75.3, -256.1, 2117.1, 81.3, 10, 1, 'climb', 'SFK courtyard stairs to route crumb 1: straight-path COMPLETE 25.8y/3pts but bot stepper lip-truncates (campaign RED 2026-07-19, evidence shadowfang_keep_0719_1343)', 1, 'claude-campaign')
AS `new`
ON DUPLICATE KEY UPDATE
  `radius` = `new`.`radius`,
  `bidirectional` = `new`.`bidirectional`,
  `kind` = `new`.`kind`,
  `comment` = `new`.`comment`,
  `verified` = `new`.`verified`,
  `created_by` = `new`.`created_by`;
